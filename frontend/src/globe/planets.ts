import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { toVector } from "./picking";

/** Decorative distant worlds. Ground picking and the Mars simulation ignore these. */
export class SkyPlanets {
  readonly group = new THREE.Group();
  private disposed = false;
  private worlds: THREE.Object3D[] = [];

  constructor() {
    const loader = new GLTFLoader();
    const sites = [
      [1, 45, 155, 24, 0.9], [3, -35, 150, 26, 1.1],
      [4, 5, 115, 28, 0.65], [5, 30, -135, 30, 0.8],
      [6, -45, -150, 25, 0.7], [7, 65, -20, 32, 1.0],
      [10, -60, 0, 34, 1.2],
    ];
    for (const [id, lat, lon, distance, radius] of sites) {
      void loader.loadAsync(`/models/Planet_${id}.gltf`).then(({ scene }) => {
        if (this.disposed) { this.release(scene); return; }
        const bounds = new THREE.Box3().setFromObject(scene);
        const size = bounds.getSize(new THREE.Vector3());
        scene.position.sub(bounds.getCenter(new THREE.Vector3()));
        const world = new THREE.Group();
        world.add(scene);
        world.scale.setScalar(2 * radius / Math.max(size.x, size.y, size.z));
        world.position.copy(toVector(lat, lon, distance));
        scene.traverse((node) => {
          if (!(node instanceof THREE.Mesh)) return;
          for (const mat of Array.isArray(node.material) ? node.material : [node.material]) {
            if (mat instanceof THREE.MeshStandardMaterial) {
              mat.emissive.set(0xffffff);
              mat.emissiveMap = mat.map;
              mat.emissiveIntensity = 0.2;
            }
          }
        });
        this.worlds.push(world);
        this.group.add(world);
      }).catch((error: unknown) => console.error(`Could not load Planet_${id}`, error));
    }
  }

  animate(dt: number) {
    this.worlds.forEach((world, i) => { world.rotation.y += dt * (0.015 + i * 0.003); });
  }

  private release(root: THREE.Object3D) {
    const resources = new Set<THREE.BufferGeometry | THREE.Material | THREE.Texture>();
    root.traverse((node) => {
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
    this.disposed = true;
    this.release(this.group);
    this.group.clear();
    this.worlds = [];
  }
}
