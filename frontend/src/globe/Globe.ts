import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import type { Snapshot } from "../types";
import { MarkerLayer } from "./markers";
import { globePoint, project, toVector } from "./picking";
import { attachSelection } from "./selection";
import { StormLayer } from "./storms";
import { proceduralMars } from "./texture";
import { SkyPlanets } from "./planets";

export interface GlobeEvents {
  pickUnits(ids: string[]): void;
  pickSettlement(id: string): void;
  pickGround(lat: number, lon: number): void;
  orderMove(lat: number, lon: number): void;
}

const PICK_PX = 16;

const planetShader = {
  vertexShader: `
    varying vec2 vUv;
    varying vec3 vNormalW;
    varying vec3 vView;
    void main() {
      vUv = uv;
      vec4 world = modelMatrix * vec4(position, 1.0);
      vNormalW = normalize(mat3(modelMatrix) * normal);
      vView = cameraPosition - world.xyz;
      gl_Position = projectionMatrix * viewMatrix * world;
    }`,
  // Daylight follows cos(zenith), the same quantity that drives solar output.
  fragmentShader: `
    uniform sampler2D map;
    uniform vec3 sun;
    uniform sampler2D fogMap;
    uniform bool fogEnabled;
    varying vec2 vUv;
    varying vec3 vNormalW;
    varying vec3 vView;
    void main() {
      vec3 n = normalize(vNormalW);
      float c = dot(n, sun);
      vec3 base = texture2D(map, vUv).rgb;
      float day = smoothstep(-0.08, 0.18, c);
      vec3 lit = base * (0.35 + 0.85 * max(c, 0.0));
      vec3 night = base * vec3(0.045, 0.06, 0.1);
      vec3 color = mix(night, lit, day);
      color += vec3(0.35, 0.14, 0.06) * exp(-pow(c * 11.0, 2.0)) * 0.35;
      float rim = pow(1.0 - max(dot(n, normalize(vView)), 0.0), 3.0);
      color += vec3(0.8, 0.45, 0.3) * rim * (0.08 + 0.5 * day);
      if (fogEnabled) {
        vec2 fogUv = vec2((atan(-n.z, n.x) + 3.14159265) / 6.2831853,
                          (asin(clamp(n.y, -1.0, 1.0)) + 1.5707963) / 3.14159265);
        float sight = texture2D(fogMap, fogUv).r;
        color *= sight > 0.75 ? 1.0 : sight > 0.25 ? 0.42 : 0.09;
      }
      gl_FragColor = vec4(color, 1.0);
      #include <colorspace_fragment>
    }`,
};

export class Globe {
  private renderer = new THREE.WebGLRenderer({ antialias: true });
  private scene = new THREE.Scene();
  private camera = new THREE.PerspectiveCamera(40, 1, 0.01, 100);
  private controls: OrbitControls;
  private planet: THREE.ShaderMaterial;
  private sunLight = new THREE.DirectionalLight(0xfff1e0, 2.2);
  private sunDisc = new THREE.Mesh(new THREE.SphereGeometry(0.28, 32, 16),
    new THREE.MeshBasicMaterial({ color: 0xffedb3 }));
  private sunHalo = new THREE.Sprite(new THREE.SpriteMaterial({
    map: sunGlow(), transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
  }));
  private sun = new THREE.Vector3(1, 0, 0);
  private sunGoal = new THREE.Vector3(1, 0, 0);
  private markers = new MarkerLayer();
  private storms = new StormLayer();
  private skyPlanets = new SkyPlanets();
  private snapshot: Snapshot | null = null;
  private fog = new THREE.DataTexture(new Uint8Array(180 * 90), 180, 90, THREE.RedFormat);
  private fogCells = "";
  private clock = new THREE.Clock();
  private animationTime = 0;
  private cleanup: (() => void)[] = [];

  constructor(private host: HTMLElement, private events: () => GlobeEvents) {
    const canvas = this.renderer.domElement;
    this.renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
    host.appendChild(canvas);

    this.planet = new THREE.ShaderMaterial({
      uniforms: { map: { value: proceduralMars() }, sun: { value: this.sun },
        fogMap: { value: this.fog }, fogEnabled: { value: false } },
      ...planetShader,
    });
    // A real Mars map replaces the generated one when public/textures/mars.jpg exists.
    new THREE.TextureLoader().load("/textures/mars.jpg", (texture) => {
      texture.colorSpace = THREE.SRGBColorSpace;
      texture.anisotropy = 8;
      this.planet.uniforms.map.value = texture;
    }, undefined, () => {});
    this.scene.add(new THREE.Mesh(new THREE.SphereGeometry(1, 128, 96), this.planet));
    this.scene.add(this.sunLight, new THREE.AmbientLight(0x8899bb, 0.35));
    this.sunHalo.scale.setScalar(2.5);
    this.scene.add(this.sunDisc, this.sunHalo);
    this.scene.add(this.markers.group, this.storms.group, this.skyPlanets.group, starField());

    this.camera.position.copy(toVector(15, -20, 3.2));
    this.controls = new OrbitControls(this.camera, canvas);
    this.controls.enablePan = false;
    this.controls.enableDamping = true;
    this.controls.minDistance = 1.25;
    this.controls.maxDistance = 30;
    this.controls.mouseButtons = { LEFT: THREE.MOUSE.ROTATE, MIDDLE: THREE.MOUSE.DOLLY };

    this.cleanup.push(attachSelection(host, canvas, {
      click: (x, y) => this.click(x, y),
      command: (x, y) => {
        const p = globePoint(x, y, canvas, this.camera);
        if (p) this.events().orderMove(p.lat, p.lon);
      },
      box: (x0, y0, x1, y1) => this.boxSelect(x0, y0, x1, y1),
    }));

    const observer = new ResizeObserver(() => this.resize());
    observer.observe(host);
    this.cleanup.push(() => observer.disconnect());
    this.resize();
    this.renderer.setAnimationLoop(() => this.frame());
  }

  update(snap: Snapshot, marsRadiusKm: number, units: Set<string>, settlement: string | null) {
    const first = this.snapshot === null;
    this.snapshot = snap;
    if (snap.fog.cells !== this.fogCells) {
      this.fogCells = snap.fog.cells;
      this.fog.image = { data: Uint8Array.from(snap.fog.cells, (v) => Number(v) * 127), width: snap.fog.width, height: snap.fog.height };
      this.fog.needsUpdate = true;
    }
    this.planet.uniforms.fogEnabled.value = snap.lobby.started && !snap.you.eliminated;
    this.sunGoal = toVector(snap.subsolar_lat, snap.subsolar_lon);
    if (first) this.sun.copy(this.sunGoal);
    this.markers.update(snap, units, settlement);
    this.storms.update(snap.storms, marsRadiusKm);
  }

  focus(lat: number, lon: number) {
    this.camera.position.copy(toVector(lat, lon, 3));
    this.controls.update();
  }

  focusSun() {
    // View perpendicular to the sunlight so both Mars and the Sun fit in the frame.
    this.camera.position.set(-this.sun.z, 0.35, this.sun.x).normalize().multiplyScalar(24);
    this.controls.update();
  }

  dispose() {
    this.renderer.setAnimationLoop(null);
    this.cleanup.forEach((f) => f());
    this.controls.dispose();
    this.markers.dispose();
    this.skyPlanets.dispose();
    this.renderer.dispose();
    this.fog.dispose();
    this.renderer.domElement.remove();
  }

  private resize() {
    const { clientWidth: w, clientHeight: h } = this.host;
    if (!w || !h) return;
    this.renderer.setSize(w, h);
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
  }

  private frame() {
    const delta = this.clock.getDelta();
    const simulationDelta = delta * (this.snapshot?.game_speed ?? 1);
    this.animationTime += simulationDelta;
    const blend = 1 - Math.exp(-delta * 10);
    this.sun.lerp(this.sunGoal, blend).normalize();
    this.sunLight.position.copy(this.sun).multiplyScalar(5);
    this.sunDisc.position.copy(this.sun).multiplyScalar(8);
    this.sunHalo.position.copy(this.sunDisc.position);
    // Rotate more slowly when zoomed in.
    this.controls.rotateSpeed = Math.min(1, (this.camera.position.length() - 1) * 0.5);
    this.controls.update();
    this.markers.animate(this.animationTime, blend, simulationDelta);
    this.skyPlanets.animate(simulationDelta);
    this.storms.animate(this.animationTime, this.sun);
    this.renderer.render(this.scene, this.camera);
  }

  private screenDistance(v: THREE.Vector3, x: number, y: number) {
    const p = project(v, this.renderer.domElement, this.camera);
    return p ? Math.hypot(p.x - x, p.y - y) : Infinity;
  }

  private click(x: number, y: number) {
    const nearest = (markers: Map<string, { root: THREE.Object3D }>, radius: number) => {
      let best: string | null = null;
      for (const [id, m] of markers) {
        const d = this.screenDistance(m.root.position, x, y);
        if (d < radius) [best, radius] = [id, d];
      }
      return best;
    };
    const unit = nearest(this.markers.units, PICK_PX);
    if (unit) return this.events().pickUnits([unit]);
    const settlement = nearest(this.markers.settlements, PICK_PX * 1.5);
    if (settlement) return this.events().pickSettlement(settlement);
    const p = globePoint(x, y, this.renderer.domElement, this.camera);
    if (p) this.events().pickGround(p.lat, p.lon);
  }

  private boxSelect(x0: number, y0: number, x1: number, y1: number) {
    const ids: string[] = [];
    for (const [id, m] of this.markers.units) {
      const p = project(m.root.position, this.renderer.domElement, this.camera);
      if (p && p.x >= x0 && p.x <= x1 && p.y >= y0 && p.y <= y1) ids.push(id);
    }
    this.events().pickUnits(ids);
  }
}

function sunGlow(): THREE.CanvasTexture {
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = 128;
  const ctx = canvas.getContext("2d")!;
  const glow = ctx.createRadialGradient(64, 64, 0, 64, 64, 64);
  glow.addColorStop(0, "rgba(255,245,200,1)");
  glow.addColorStop(0.25, "rgba(255,185,80,0.55)");
  glow.addColorStop(1, "rgba(255,120,30,0)");
  ctx.fillStyle = glow;
  ctx.fillRect(0, 0, 128, 128);
  return new THREE.CanvasTexture(canvas);
}

function starField(): THREE.Points {
  const positions = new Float32Array(1500 * 3);
  const v = new THREE.Vector3();
  for (let i = 0; i < 1500; i++) {
    v.randomDirection().multiplyScalar(30 + Math.random() * 20).toArray(positions, i * 3);
  }
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute("position", new THREE.BufferAttribute(positions, 3));
  return new THREE.Points(geometry, new THREE.PointsMaterial({ color: 0x99a4bb, size: 0.08 }));
}
