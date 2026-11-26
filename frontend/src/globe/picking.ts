import * as THREE from "three";

export function toVector(lat: number, lon: number, radius = 1): THREE.Vector3 {
  const p = THREE.MathUtils.degToRad(lat);
  const l = THREE.MathUtils.degToRad(lon);
  return new THREE.Vector3(
    radius * Math.cos(p) * Math.cos(l),
    radius * Math.sin(p),
    -radius * Math.cos(p) * Math.sin(l),
  );
}

export function toLatLon(v: THREE.Vector3): { lat: number; lon: number } {
  const n = v.clone().normalize();
  return {
    lat: THREE.MathUtils.radToDeg(Math.asin(THREE.MathUtils.clamp(n.y, -1, 1))),
    lon: THREE.MathUtils.radToDeg(Math.atan2(-n.z, n.x)),
  };
}

/** Point on the planet under a screen position, or null when it misses the globe. */
export function globePoint(x: number, y: number, el: HTMLElement, camera: THREE.Camera) {
  const rect = el.getBoundingClientRect();
  const ray = new THREE.Raycaster();
  ray.setFromCamera(
    new THREE.Vector2((x / rect.width) * 2 - 1, -(y / rect.height) * 2 + 1),
    camera,
  );
  const hit = ray.ray.intersectSphere(new THREE.Sphere(new THREE.Vector3(), 1), new THREE.Vector3());
  return hit ? toLatLon(hit) : null;
}

/** Screen position of a point above the surface; null if the planet hides it. */
export function project(v: THREE.Vector3, el: HTMLElement, camera: THREE.Camera) {
  // Visible when the point is on the camera's side of the horizon.
  if (v.dot(camera.position) < 0.98) return null;
  const p = v.clone().project(camera);
  return { x: ((p.x + 1) / 2) * el.clientWidth, y: ((1 - p.y) / 2) * el.clientHeight };
}
