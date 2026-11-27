import * as THREE from "three";
import { GLTFLoader, type GLTF } from "three/examples/jsm/loaders/GLTFLoader.js";
import { clone } from "three/examples/jsm/utils/SkeletonUtils.js";
import type { UnitType } from "../types";

// Colour assignments are stable across reconnects and match restarts.
const CHARACTERS: Record<string, string> = {
  "#4fc3f7": "FinnTheFrog",
  "#81c784": "BarbaraTheBee",
  "#ffd54f": "FernandoTheFlamingo",
  "#ba68c8": "RaeTheRedPanda",
};
const SIZE = { infantry: 0.025, tank: 0.037, drone: 0.035, pioneer: 0.034, base: 0.075 };
export type ModelKind = UnitType | "base";

export class ModelInstance {
  readonly group = new THREE.Group();
  private mixer?: THREE.AnimationMixer;
  private clips: THREE.AnimationClip[] = [];
  private action?: THREE.AnimationAction;
  private moving = false;
  private disposed = false;
  private scene?: THREE.Object3D;
  private fallback?: THREE.Object3D;

  constructor(template: Promise<GLTF>, kind: ModelKind, fallback: THREE.Object3D) {
    this.group.add(fallback);
    this.fallback = fallback;
    void template.then((gltf) => {
      if (this.disposed) return;
      const scene = clone(gltf.scene);
      scene.updateMatrixWorld(true);
      const bounds = new THREE.Box3().setFromObject(scene);
      const size = bounds.getSize(new THREE.Vector3());
      const scale = SIZE[kind] / Math.max(size.x, size.y, size.z, 1e-6);
      const centre = bounds.getCenter(new THREE.Vector3());
      // Preserve the original rig transforms; centre and ground through a separate pivot.
      const pivot = new THREE.Group();
      pivot.scale.setScalar(scale);
      scene.position.add(new THREE.Vector3(-centre.x, -bounds.min.y, -centre.z));
      pivot.add(scene);
      this.group.clear();
      this.releaseFallback();
      this.group.add(pivot);
      this.scene = scene;
      this.clips = gltf.animations;
      this.mixer = new THREE.AnimationMixer(scene);
      this.play();
    }).catch((error: unknown) => console.error("Could not load game model", error));
  }

  setMoving(moving: boolean) {
    if (this.moving === moving) return;
    this.moving = moving;
    this.play();
  }

  private play() {
    if (!this.mixer) return;
    const names = this.moving ? ["Run", "Walk", "Run_Gun"] : ["Idle", "Idle_Gun"];
    const clip = names.map((name) => this.clips.find((c) => c.name === name)).find(Boolean);
    if (!clip) return;
    const next = this.mixer.clipAction(clip);
    if (this.action === next) return;
    this.action?.fadeOut(0.15);
    next.reset().fadeIn(0.15).play();
    this.action = next;
  }

  update(dt: number) { this.mixer?.update(dt); }

  private releaseFallback() {
    this.fallback?.traverse((node) => {
      if (!(node instanceof THREE.Mesh)) return;
      for (const material of Array.isArray(node.material) ? node.material : [node.material]) material.dispose();
    });
    this.fallback = undefined;
  }

  dispose() {
    this.disposed = true;
    this.releaseFallback();
    this.mixer?.stopAllAction();
    if (this.scene) {
      this.mixer?.uncacheRoot(this.scene);
      this.scene.traverse((node) => {
        if (node instanceof THREE.SkinnedMesh) node.skeleton.dispose();
      });
    }
  }
}

export class ModelLibrary {
  private loader = new GLTFLoader();
  private templates = new Map<string, Promise<GLTF>>();

  create(kind: ModelKind, color: string, fallback: THREE.Object3D): ModelInstance {
    const character = CHARACTERS[color] ?? "FinnTheFrog";
    const filename = kind === "pioneer" ? "Rover_1" : kind === "base" ? "Base_Large"
      : `${kind === "infantry" ? "Astronaut" : kind === "tank" ? "Mech" : "Spaceship"}_${character}`;
    let template = this.templates.get(filename);
    if (!template) {
      template = this.loader.loadAsync(`/models/${filename}.gltf`).then((gltf) => {
        gltf.scene.traverse((node) => {
          if (!(node instanceof THREE.Mesh)) return;
          // A little self-light keeps the texture readable on Mars's night side.
          const materials = Array.isArray(node.material) ? node.material : [node.material];
          for (const material of materials) {
            if (material instanceof THREE.MeshStandardMaterial) {
              material.emissive.set(0xffffff);
              material.emissiveMap = material.map;
              material.emissiveIntensity = 0.16;
            }
          }
        });
        return gltf;
      });
      this.templates.set(filename, template);
    }
    return new ModelInstance(template, kind, fallback);
  }

  private release(gltf: GLTF) {
    const resources = new Set<THREE.BufferGeometry | THREE.Material | THREE.Texture>();
    gltf.scene.traverse((node) => {
      if (!(node instanceof THREE.Mesh)) return;
      resources.add(node.geometry);
      for (const mat of Array.isArray(node.material) ? node.material : [node.material]) {
        resources.add(mat);
        for (const value of Object.values(mat)) if (value instanceof THREE.Texture) resources.add(value);
      }
    });
    resources.forEach((resource) => resource.dispose());
  }

  dispose() {
    for (const template of this.templates.values()) void template.then((gltf) => this.release(gltf)).catch(() => {});
  }
}
