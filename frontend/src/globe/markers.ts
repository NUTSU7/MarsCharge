import * as THREE from "three";
import type { Snapshot, UnitType } from "../types";
import { toVector } from "./picking";
import { ModelLibrary, type ModelInstance } from "./models";

const UP = new THREE.Vector3(0, 1, 0);
const ORBIT_RADIUS = 1.12;

const unitGeometry: Record<UnitType, THREE.BufferGeometry> = {
  infantry: new THREE.SphereGeometry(0.006, 10, 8),
  drone: new THREE.OctahedronGeometry(0.009),
  tank: new THREE.BoxGeometry(0.016, 0.008, 0.012),
  pioneer: new THREE.ConeGeometry(0.008, 0.018, 10),
};
const baseGeometry = new THREE.CylinderGeometry(0.018, 0.022, 0.008, 6);
const ringGeometry = new THREE.TorusGeometry(1, 0.025, 6, 48).rotateX(Math.PI / 2);
const satelliteGeometry = new THREE.SphereGeometry(0.0045, 8, 6);
const satelliteMaterial = new THREE.MeshBasicMaterial({ color: 0xe8f4ff });
const selectionMaterial = new THREE.MeshBasicMaterial({ color: 0xffffff });

/** Self-lit enough to stay readable on the night side. */
const bodyMaterial = (color: string) =>
  new THREE.MeshStandardMaterial({ color, emissive: color, emissiveIntensity: 0.45, roughness: 0.6 });

function label(text: string): THREE.Sprite {
  const canvas = document.createElement("canvas");
  canvas.width = 256;
  canvas.height = 64;
  const ctx = canvas.getContext("2d")!;
  ctx.font = "bold 36px system-ui";
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.lineWidth = 6;
  ctx.strokeStyle = "#000";
  ctx.strokeText(text, 128, 32);
  ctx.fillStyle = "#fff";
  ctx.fillText(text, 128, 32);
  const sprite = new THREE.Sprite(
    new THREE.SpriteMaterial({ map: new THREE.CanvasTexture(canvas), depthWrite: false }),
  );
  sprite.scale.set(0.12, 0.03, 1);
  return sprite;
}

interface Marker {
  root: THREE.Group;
  ring: THREE.Mesh;
  goal: THREE.Vector3;
  model?: ModelInstance;
  heading: number;
}

export class MarkerLayer {
  readonly group = new THREE.Group();
  readonly settlements = new Map<string, Marker>();
  readonly units = new Map<string, Marker>();
  private ghosts = new Map<string, Marker>();
  private landings = new Map<string, Marker>();
  private satellites = new Map<string, { meshes: THREE.Mesh[]; axis: THREE.Vector3; anchor: THREE.Vector3 }>();
  private paths = new THREE.Group();
  private models = new ModelLibrary();

  constructor() {
    this.group.add(this.paths);
  }

  update(snap: Snapshot, selectedUnits: Set<string>, selectedSettlement: string | null) {
    const colors = new Map(snap.players.map((p) => [p.id, p.color]));
    this.sync(this.settlements, snap.settlements, 1.004, (s) => {
      const color = colors.get(s.owner) ?? "#ffffff";
      const body = new THREE.Group();
      const model = this.models.create("base", color, new THREE.Mesh(baseGeometry, bodyMaterial(color)));
      body.add(model.group, this.teamRing(color, 0.045));
      if (s.duel) {
        const tag = label(s.duel.toUpperCase());
        tag.position.y = 0.075;
        body.add(tag);
      }
      return { body, model, ringSize: 0.052 };
    }, (id) => id === selectedSettlement);

    this.sync(this.units, snap.units, 1.002, (u) => {
      const color = colors.get(u.owner) ?? "#ffffff";
      const model = this.models.create(u.type, color, new THREE.Mesh(unitGeometry[u.type], bodyMaterial(color)));
      if (u.type === "drone") model.group.position.y = 0.015;
      const body = new THREE.Group();
      body.add(model.group, this.teamRing(color, 0.022));
      return { body, model, ringSize: 0.028 };
    }, (id) => selectedUnits.has(id));
    for (const unit of snap.units) this.units.get(unit.id)?.model?.setMoving(unit.moving);

    this.sync(this.ghosts, snap.ghosts, 1.004, () => ({
      body: new THREE.Mesh(baseGeometry, new THREE.MeshBasicMaterial({ color: "#98a1b1", transparent: true, opacity: 0.35 })),
      ringSize: 0.034,
    }), () => false);
    this.sync(this.landings, !snap.lobby.started && snap.you.landing ? [{ id: "landing", lat: snap.you.landing[0], lon: snap.you.landing[1] }] : [], 1.006, () => ({
      body: new THREE.Mesh(baseGeometry, bodyMaterial(snap.you.color)), ringSize: 0.04,
    }), () => true);
    this.updateSatellites(snap.orbits);
    this.updatePaths(snap, selectedUnits);
  }

  private teamRing(color: string, size: number) {
    const ring = new THREE.Mesh(ringGeometry, new THREE.MeshBasicMaterial({ color }));
    ring.scale.set(size, size * 0.3, size);
    ring.position.y = 0.001;
    return ring;
  }

  private sync<T extends { id: string; lat: number; lon: number }>(
    markers: Map<string, Marker>,
    items: T[],
    height: number,
    build: (item: T) => { body: THREE.Object3D; ringSize: number; model?: ModelInstance },
    isSelected: (id: string) => boolean,
  ) {
    const seen = new Set<string>();
    for (const item of items) {
      seen.add(item.id);
      const goal = toVector(item.lat, item.lon, height);
      let marker = markers.get(item.id);
      if (!marker) {
        const { body, ringSize, model } = build(item);
        const root = new THREE.Group();
        const ring = new THREE.Mesh(ringGeometry, selectionMaterial);
        ring.scale.setScalar(ringSize);
        root.add(body, ring);
        root.position.copy(goal);
        marker = { root, ring, goal, model, heading: 0 };
        markers.set(item.id, marker);
        this.group.add(root);
      }
      const movement = goal.clone().sub(marker.goal);
      if (marker.model && movement.lengthSq() > 1e-14) {
        const tangent = movement.applyQuaternion(new THREE.Quaternion()
          .setFromUnitVectors(UP, goal.clone().normalize()).invert());
        marker.heading = Math.atan2(tangent.x, tangent.z);
      }
      marker.goal = goal;
      marker.ring.visible = isSelected(item.id);
    }
    for (const [id, marker] of markers) {
      if (seen.has(id)) continue;
      this.group.remove(marker.root);
      this.disposeMarker(marker);
      markers.delete(id);
    }
  }

  private updateSatellites(orbits: Snapshot["orbits"]) {
    const seen = new Set<string>();
    for (const s of orbits) {
      const id = `${s.owner}:${s.duel ?? "match"}`;
      seen.add(id);
      let entry = this.satellites.get(id);
      if (!entry) {
        // Public orbit tracks depend only on the owner, never a hidden ground site.
        const phase = [...s.owner].reduce((n, c) => n + c.charCodeAt(0), 0) % 360;
        const anchor = toVector(20, phase, ORBIT_RADIUS);
        const tilt = toVector(70, phase + 70);
        entry = { meshes: [], anchor, axis: anchor.clone().cross(tilt).normalize() };
        this.satellites.set(id, entry);
      }
      while (entry.meshes.length < s.satellites) {
        const mesh = new THREE.Mesh(satelliteGeometry, satelliteMaterial);
        entry.meshes.push(mesh);
        this.group.add(mesh);
      }
      while (entry.meshes.length > s.satellites) this.group.remove(entry.meshes.pop()!);
    }
    for (const [id, entry] of this.satellites) {
      if (seen.has(id)) continue;
      entry.meshes.forEach((m) => this.group.remove(m));
      this.satellites.delete(id);
    }
  }

  private updatePaths(snap: Snapshot, selected: Set<string>) {
    for (const line of [...this.paths.children] as THREE.Line[]) {
      line.geometry.dispose();
      (line.material as THREE.Material).dispose();
      this.paths.remove(line);
    }
    for (const u of snap.units) {
      if (!u.target || !selected.has(u.id)) continue;
      const a = toVector(u.lat, u.lon);
      const b = toVector(u.target[0], u.target[1]);
      const arc = new THREE.Quaternion().setFromUnitVectors(a, b);
      const points = Array.from({ length: 33 }, (_, i) =>
        a.clone()
          .applyQuaternion(new THREE.Quaternion().slerp(arc, i / 32))
          .multiplyScalar(1.008),
      );
      this.paths.add(new THREE.Line(
        new THREE.BufferGeometry().setFromPoints(points),
        new THREE.LineBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.6 }),
      ));
    }
  }

  animate(time: number, blend: number, dt: number) {
    for (const marker of [...this.settlements.values(), ...this.units.values(), ...this.ghosts.values(), ...this.landings.values()]) {
      marker.root.position.lerp(marker.goal, blend).setLength(marker.goal.length());
      marker.root.quaternion.setFromUnitVectors(UP, marker.root.position.clone().normalize());
      if (marker.model) {
        const rotation = marker.model.group.rotation;
        rotation.y += Math.atan2(Math.sin(marker.heading - rotation.y), Math.cos(marker.heading - rotation.y)) * blend;
        marker.model.update(dt);
      }
    }
    for (const { meshes, axis, anchor } of this.satellites.values()) {
      meshes.forEach((mesh, i) => {
        mesh.position.copy(anchor).applyAxisAngle(axis, time * 0.35 + (i / meshes.length) * Math.PI * 2);
      });
    }
  }

  private disposeMarker(marker: Marker) {
    marker.model?.dispose();
    marker.root.traverse((node) => {
      if (!(node instanceof THREE.Mesh) || node === marker.ring) return;
      // Imported models use shared cached resources, released by ModelLibrary.
      if (marker.model && marker.model.group.getObjectById(node.id)) return;
      for (const material of Array.isArray(node.material) ? node.material : [node.material]) material.dispose();
    });
  }

  dispose() {
    for (const markers of [this.settlements, this.units, this.ghosts, this.landings]) {
      for (const marker of markers.values()) this.disposeMarker(marker);
      markers.clear();
    }
    for (const line of this.paths.children as THREE.Line[]) {
      line.geometry.dispose();
      (line.material as THREE.Material).dispose();
    }
    this.models.dispose();
    this.group.clear();
  }
}
