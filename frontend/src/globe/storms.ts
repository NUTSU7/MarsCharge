import * as THREE from "three";
import type { Storm } from "../types";
import { toVector } from "./picking";

const RINGS = 10;
const SEGMENTS = 48;
const UP = new THREE.Vector3(0, 1, 0);

/** A translucent spherical cap around the north pole, later rotated onto the storm centre. */
function capGeometry(angle: number): THREE.BufferGeometry {
  const positions: number[] = [];
  const radial: number[] = [];
  const index: number[] = [];
  for (let i = 0; i <= RINGS; i++) {
    const theta = (angle * i) / RINGS;
    for (let j = 0; j <= SEGMENTS; j++) {
      const phi = (j / SEGMENTS) * Math.PI * 2;
      positions.push(
        1.006 * Math.sin(theta) * Math.cos(phi),
        1.006 * Math.cos(theta),
        1.006 * Math.sin(theta) * Math.sin(phi),
      );
      radial.push(i / RINGS);
    }
  }
  const row = SEGMENTS + 1;
  for (let i = 0; i < RINGS; i++) {
    for (let j = 0; j < SEGMENTS; j++) {
      const a = i * row + j;
      index.push(a, a + 1, a + row, a + 1, a + row + 1, a + row);
    }
  }
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute("position", new THREE.Float32BufferAttribute(positions, 3));
  geometry.setAttribute("radial", new THREE.Float32BufferAttribute(radial, 1));
  geometry.setIndex(index);
  return geometry;
}

const DUST = new THREE.Color(0.93, 0.72, 0.46);
const DUEL_DUST = new THREE.Color(0.62, 0.55, 0.95);

const material = (color: THREE.Color) =>
  new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    side: THREE.DoubleSide,
    uniforms: {
      opacity: { value: 0 },
      time: { value: 0 },
      sun: { value: new THREE.Vector3(1, 0, 0) },
      color: { value: color },
    },
    vertexShader: `
      attribute float radial;
      varying float vRadial;
      varying vec3 vWorld;
      void main() {
        vRadial = radial;
        vWorld = (modelMatrix * vec4(position, 1.0)).xyz;
        gl_Position = projectionMatrix * viewMatrix * vec4(vWorld, 1.0);
      }`,
    fragmentShader: `
      uniform float opacity;
      uniform float time;
      uniform vec3 sun;
      uniform vec3 color;
      varying float vRadial;
      varying vec3 vWorld;
      void main() {
        float swirl = 0.85 + 0.15 * sin(vWorld.x * 23.0 + vWorld.z * 11.0 + time * 0.6) * sin(vWorld.y * 31.0 - vWorld.x * 7.0 - time * 0.4);
        float edge = 1.0 - smoothstep(0.6, 1.0, vRadial);
        float light = 0.3 + 0.7 * smoothstep(-0.15, 0.4, dot(normalize(vWorld), sun));
        gl_FragColor = vec4(color * light, opacity * edge * swirl);
        #include <colorspace_fragment>
      }`,
  });

export class StormLayer {
  readonly group = new THREE.Group();
  private discs = new Map<number, THREE.Mesh<THREE.BufferGeometry, THREE.ShaderMaterial>>();

  update(storms: Storm[], marsRadiusKm: number) {
    const seen = new Set<number>();
    for (const storm of storms) {
      seen.add(storm.id);
      let disc = this.discs.get(storm.id);
      if (!disc) {
        // Duel storms are tinted: they run on the duel's clock and touch only the duel sites.
        disc = new THREE.Mesh(capGeometry(storm.radius_km / marsRadiusKm), material(storm.duel ? DUEL_DUST : DUST));
        this.discs.set(storm.id, disc);
        this.group.add(disc);
      }
      disc.quaternion.setFromUnitVectors(UP, toVector(storm.lat, storm.lon));
      disc.material.uniforms.opacity.value = Math.min(0.9, storm.intensity * 1.1);
    }
    for (const [id, disc] of this.discs) {
      if (seen.has(id)) continue;
      this.group.remove(disc);
      disc.geometry.dispose();
      disc.material.dispose();
      this.discs.delete(id);
    }
  }

  animate(time: number, sun: THREE.Vector3) {
    for (const disc of this.discs.values()) {
      disc.material.uniforms.time.value = time;
      disc.material.uniforms.sun.value.copy(sun);
    }
  }
}
