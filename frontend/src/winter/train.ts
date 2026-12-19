import * as THREE from "three";
import { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";
import { railHeight, trackPoint } from "./landscape";

// Bake the static parts of each vehicle and wheel into one draw per material.
function batchParts(groups: THREE.Group[]) {
  const unused = new Set<THREE.BufferGeometry>();
  for (const group of groups) {
    const parts = new Map<THREE.Material, THREE.Mesh[]>();
    for (const object of group.children) {
      if (!(object instanceof THREE.Mesh) || Array.isArray(object.material)) continue;
      const meshes = parts.get(object.material) ?? [];
      meshes.push(object);
      parts.set(object.material, meshes);
    }
    for (const [material, meshes] of parts) {
      if (meshes.length < 2) continue;
      const shapes = meshes.map((mesh) => {
        mesh.updateMatrix();
        return mesh.geometry.clone().applyMatrix4(mesh.matrix);
      });
      const merged = mergeGeometries(shapes);
      shapes.forEach((shape) => shape.dispose());
      if (!merged) continue;
      for (const mesh of meshes) {
        group.remove(mesh);
        unused.add(mesh.geometry);
      }
      group.add(new THREE.Mesh(merged, material));
    }
  }
  for (const group of groups) {
    for (const object of group.children) {
      if (object instanceof THREE.Mesh) unused.delete(object.geometry);
    }
  }
  unused.forEach((geometry) => geometry.dispose());
}

export function addTrain(scene: THREE.Scene, glow: THREE.Texture, compact: boolean) {
  const engine = new THREE.Group();
  const carriage = new THREE.Group();
  const wheels: THREE.Group[] = [];
  const base = new THREE.MeshStandardMaterial({ color: "#172a41", roughness: 0.58 });
  const enamel = new THREE.MeshStandardMaterial({ color: "#285b7c", roughness: 0.48 });
  const boiler = new THREE.MeshStandardMaterial({
    color: "#1b3b59",
    roughness: 0.47,
    metalness: 0.22,
  });
  const stripe = new THREE.MeshStandardMaterial({
    color: "#dca161",
    roughness: 0.52,
    metalness: 0.32,
  });
  const ice = new THREE.MeshStandardMaterial({ color: "#bfdcf1", roughness: 0.92 });
  const windows = new THREE.MeshStandardMaterial({
    color: "#ffdfa0",
    emissive: "#ff9a38",
    emissiveIntensity: 0.8,
    roughness: 0.65,
  });
  const lamp = new THREE.MeshBasicMaterial({ color: "#ffe4ae", fog: false });
  const wheelFace = new THREE.CylinderGeometry(1, 1, 1, 14).rotateX(Math.PI / 2);
  const lantern = new THREE.SphereGeometry(0.14, 12, 8);

  function box(
    group: THREE.Group,
    size: [number, number, number],
    position: [number, number, number],
    material: THREE.Material,
  ) {
    const mesh = new THREE.Mesh(new THREE.BoxGeometry(...size), material);
    mesh.position.set(...position);
    group.add(mesh);
    return mesh;
  }

  function cylinder(
    group: THREE.Group,
    radiusTop: number,
    radiusBottom: number,
    height: number,
    position: [number, number, number],
    material: THREE.Material,
    horizontal = false,
  ) {
    const mesh = new THREE.Mesh(
      new THREE.CylinderGeometry(radiusTop, radiusBottom, height, 16),
      material,
    );
    mesh.position.set(...position);
    if (horizontal) mesh.rotation.z = -Math.PI / 2;
    group.add(mesh);
    return mesh;
  }

  function wheel(group: THREE.Group, x: number, z: number, radius: number) {
    const wheel = new THREE.Group();
    wheel.position.set(x, 0.05 + radius, z);
    const tire = new THREE.Mesh(wheelFace, base);
    tire.scale.set(radius, radius, 0.12);
    const rim = new THREE.Mesh(wheelFace, stripe);
    rim.scale.set(radius * 0.76, radius * 0.76, 0.02);
    rim.position.z = Math.sign(z) * 0.065;
    const hub = new THREE.Mesh(wheelFace, boiler);
    hub.scale.set(radius * 0.63, radius * 0.63, 0.025);
    hub.position.z = Math.sign(z) * 0.078;
    wheel.add(tire, rim, hub);
    for (let i = 0; i < 3; i++) {
      const spoke = box(wheel, [radius * 1.24, 0.025, 0.03], [0, 0, Math.sign(z) * 0.092], stripe);
      spoke.rotation.z = (i * Math.PI) / 3;
    }
    group.add(wheel);
    wheels.push(wheel);
  }

  box(engine, [2.47, 0.23, 0.89], [0, 0.58, 0], base);
  box(engine, [2.53, 0.075, 0.94], [0, 0.7, 0], enamel);
  box(engine, [0.92, 0.91, 0.86], [-0.73, 1.12, 0], enamel);
  box(engine, [0.99, 0.12, 1.0], [-0.73, 1.62, 0], base);
  box(engine, [0.92, 0.055, 0.9], [-0.76, 1.7, 0], ice);
  cylinder(engine, 0.405, 0.405, 1.57, [0.49, 1.06, 0], boiler, true);
  cylinder(engine, 0.427, 0.427, 0.055, [0.97, 1.06, 0], stripe, true);
  cylinder(engine, 0.427, 0.427, 0.052, [0.22, 1.06, 0], stripe, true);
  const front = cylinder(engine, 0.367, 0.367, 0.08, [1.29, 1.06, 0], base, true);
  front.rotation.x = Math.PI / 12;
  cylinder(engine, 0.14, 0.1, 0.35, [0.91, 1.61, 0], base);
  cylinder(engine, 0.17, 0.17, 0.059, [0.91, 1.8, 0], stripe);
  cylinder(engine, 0.13, 0.16, 0.16, [0.27, 1.52, 0], stripe);
  for (const side of [-1, 1]) {
    for (const x of [-0.91, -0.57]) {
      box(engine, [0.23, 0.29, 0.026], [x, 1.3, side * 0.439], windows);
    }
    for (const x of [-0.81, 0.12, 0.91]) wheel(engine, x, side * 0.49, x < 0.7 ? 0.3 : 0.24);
  }
  const headlight = new THREE.Mesh(lantern, lamp);
  headlight.position.set(1.4, 1.27, 0);
  headlight.scale.set(0.63, 0.9, 0.9);
  engine.add(headlight);
  const lanternGlow = new THREE.Sprite(
    new THREE.SpriteMaterial({
      map: glow,
      color: "#ffc875",
      transparent: true,
      opacity: 0.58,
      depthWrite: false,
    }),
  );
  lanternGlow.scale.set(0.85, 0.85, 1);
  lanternGlow.position.set(1.49, 1.27, 0);
  engine.add(lanternGlow);
  box(engine, [0.22, 0.12, 0.9], [1.34, 0.5, 0], stripe);

  box(carriage, [1.78, 0.19, 0.92], [0, 0.56, 0], base);
  box(carriage, [1.64, 0.62, 0.81], [0, 0.96, 0], enamel);
  box(carriage, [1.74, 0.095, 0.91], [0, 1.31, 0], base);
  box(carriage, [1.62, 0.048, 0.8], [0, 1.38, 0], ice);
  for (const side of [-1, 1]) {
    box(carriage, [1.58, 0.036, 0.026], [0, 0.76, side * 0.417], stripe);
    for (const x of [-0.52, 0, 0.52]) {
      box(carriage, [0.28, 0.25, 0.022], [x, 1.045, side * 0.419], windows);
    }
    for (const x of [-0.58, 0.58]) wheel(carriage, x, side * 0.47, 0.24);
  }
  batchParts([engine, carriage, ...wheels]);
  scene.add(engine, carriage);

  const shadowMaterial = new THREE.MeshBasicMaterial({
    color: "#172d46",
    map: glow,
    transparent: true,
    depthWrite: false,
    opacity: 0.42,
  });
  const shadowGeometry = new THREE.PlaneGeometry(1, 1).rotateX(-Math.PI / 2);
  const shadows = [engine, carriage].map(() => {
    const shadow = new THREE.Mesh(shadowGeometry, shadowMaterial);
    shadow.scale.set(3.4, 1, 1.55);
    scene.add(shadow);
    return shadow;
  });
  const steam = Array.from({ length: compact ? 6 : 11 }, () => {
    const puff = new THREE.Sprite(
      new THREE.SpriteMaterial({
        map: glow,
        color: "#d6edfb",
        transparent: true,
        opacity: 0,
        depthWrite: false,
      }),
    );
    puff.renderOrder = 2;
    scene.add(puff);
    return puff;
  });

  function place(group: THREE.Group, t: number) {
    const position = trackPoint(t);
    const direction = trackPoint(t + 0.001).sub(position);
    group.position.copy(position);
    group.position.y -= 0.12;
    group.rotation.y = -Math.atan2(direction.z, direction.x);
  }

  return (time: number) => {
    const speed = 0.036;
    const timeOnTrack = 0.218 + time * speed;
    place(engine, timeOnTrack);
    place(carriage, timeOnTrack - 0.058);
    [engine, carriage].forEach((group, i) => {
      shadows[i].position.set(group.position.x, -0.038, group.position.z);
      shadows[i].rotation.y = group.rotation.y;
    });
    for (const wheel of wheels) wheel.rotation.z = -time * 5.7;
    steam.forEach((puff, i) => {
      const age = (time + i * (3.1 / steam.length)) % 3.1;
      const t = timeOnTrack - age * speed;
      const position = trackPoint(t);
      const direction = trackPoint(t + 0.001)
        .sub(position)
        .normalize();
      puff.position.set(
        position.x + direction.x * 0.91 + age * 0.18,
        railHeight + 1.69 + age * 0.55,
        position.z + direction.z * 0.91 - age * 0.13,
      );
      const size = 0.19 + age * 0.53;
      puff.scale.set(size, size * 0.81, 1);
      puff.material.opacity = Math.min(age * 4, 1) * (1 - age / 3.1) * 0.47;
      puff.material.rotation = i * 1.7 + age * 0.36;
    });
  };
}
