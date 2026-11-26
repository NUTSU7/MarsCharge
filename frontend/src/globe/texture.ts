import * as THREE from "three";

/** Generated stand-in for a Mars map: layered 3D value noise (seamless) plus polar caps. */
export function proceduralMars(width = 1024, height = 512): THREE.Texture {
  const hash = (x: number, y: number, z: number) => {
    let h = Math.imul(x, 374761393) ^ Math.imul(y, 668265263) ^ Math.imul(z, 1274126177);
    h = Math.imul(h ^ (h >>> 13), 1103515245);
    return ((h ^ (h >>> 16)) >>> 0) / 4294967295;
  };
  const mix = (a: number, b: number, t: number) => a + (b - a) * t;
  const noise = (x: number, y: number, z: number) => {
    const xi = Math.floor(x), yi = Math.floor(y), zi = Math.floor(z);
    const s = (t: number) => t * t * (3 - 2 * t);
    const u = s(x - xi), v = s(y - yi), w = s(z - zi);
    const plane = (k: number) =>
      mix(
        mix(hash(xi, yi, k), hash(xi + 1, yi, k), u),
        mix(hash(xi, yi + 1, k), hash(xi + 1, yi + 1, k), u),
        v,
      );
    return mix(plane(zi), plane(zi + 1), w);
  };
  const fbm = (x: number, y: number, z: number, scale: number, octaves: number) => {
    let sum = 0, amp = 0.5;
    for (let i = 0; i < octaves; i++) {
      sum += amp * noise(x * scale, y * scale, z * scale);
      scale *= 2.1;
      amp *= 0.5;
    }
    return sum / (1 - amp * 2);
  };

  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext("2d")!;
  const image = ctx.createImageData(width, height);
  for (let j = 0; j < height; j++) {
    const lat = Math.PI / 2 - ((j + 0.5) / height) * Math.PI;
    for (let i = 0; i < width; i++) {
      const lon = ((i + 0.5) / width) * Math.PI * 2;
      const x = Math.cos(lat) * Math.cos(lon), y = Math.sin(lat), z = Math.cos(lat) * Math.sin(lon);
      const dark = THREE.MathUtils.smoothstep(fbm(x + 3, y, z, 1.8, 5), 0.48, 0.66);
      const grain = fbm(x, y + 7, z, 14, 4) - 0.5;
      let r = mix(196, 108, dark) + grain * 70;
      let g = mix(104, 62, dark) + grain * 45;
      let b = mix(62, 48, dark) + grain * 30;
      const cap = THREE.MathUtils.smoothstep(Math.abs(y) + grain * 0.08, 0.94, 0.965);
      [r, g, b] = [mix(r, 232, cap), mix(g, 226, cap), mix(b, 220, cap)];
      image.data.set([r, g, b, 255], (j * width + i) * 4);
    }
  }
  ctx.putImageData(image, 0, 0);
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  return texture;
}
