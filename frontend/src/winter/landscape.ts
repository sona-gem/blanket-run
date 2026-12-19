import * as THREE from "three";

const tau = Math.PI * 2;
export const railHeight = 0.2;
const trackZ = 1.05;
const trackXRadius = 7.8;
const trackZRadius = 4.45;

export function trackPoint(t: number, offset = 0) {
  const angle = t * tau;
  return new THREE.Vector3(
    (trackXRadius + offset) * Math.cos(angle),
    railHeight,
    trackZ + (trackZRadius + offset) * Math.sin(angle),
  );
}

class TrackCurve extends THREE.Curve<THREE.Vector3> {
  constructor(private offset: number) {
    super();
  }

  getPoint(t: number, target = new THREE.Vector3()) {
    return target.copy(trackPoint(t, this.offset));
  }
}

export function seededRandom(seed: number) {
  return () => {
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
    return seed / 4294967296;
  };
}

export function radialTexture() {
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = 64;
  const context = canvas.getContext("2d")!;
  const glow = context.createRadialGradient(32, 32, 0, 32, 32, 32);
  glow.addColorStop(0, "rgba(255,255,255,1)");
  glow.addColorStop(0.36, "rgba(255,255,255,.7)");
  glow.addColorStop(1, "rgba(255,255,255,0)");
  context.fillStyle = glow;
  context.fillRect(0, 0, 64, 64);
  return new THREE.CanvasTexture(canvas);
}

export function addLandscape(scene: THREE.Scene, compact: boolean) {
  const random = seededRandom(182);
  const snow = new THREE.MeshStandardMaterial({ color: "#aecfe7", roughness: 0.92 });
  const ground = new THREE.PlaneGeometry(82, 60, 42, 38).rotateX(-Math.PI / 2);
  const positions = ground.attributes.position;
  for (let i = 0; i < positions.count; i++) {
    const x = positions.getX(i);
    const z = positions.getZ(i);
    const beyondTrack = THREE.MathUtils.smoothstep(Math.hypot(x / 1.2, z - trackZ), 5.1, 13);
    positions.setY(
      i,
      -0.27 +
        beyondTrack * (0.36 * Math.sin(x * 0.31 + z * 0.16) + 0.22 * Math.cos(z * 0.62 - x * 0.19)),
    );
  }
  ground.computeVertexNormals();
  scene.add(new THREE.Mesh(ground, snow));

  const mountainMaterial = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.98 });
  const peaks: [number, number, number, number, number][] = [
    [-19, -24, 9.6, 8.5, 0.8],
    [-11.5, -25, 12.8, 10.5, 1.4],
    [-2.8, -28, 11, 10, -1.6],
    [8, -25, 13.7, 10, -0.8],
    [17, -25, 11, 8, 1.4],
    [24, -24, 11, 8, -0.8],
    [-14, -13, 7.3, 6.9, -0.5],
    [-7.5, -17, 9.5, 7, 1.3],
    [-0.2, -19, 6.8, 6.3, -0.6],
    [6, -16.5, 10.6, 7.2, 1.2],
    [13.4, -14.5, 8.6, 7.5, -1.8],
    [20, -14, 7.6, 7, -0.7],
  ];
  const shaded = new THREE.Color("#3b608a");
  const icy = new THREE.Color("#83b3d2");
  const frost = new THREE.Color("#d2e9f8");
  for (const [x, z, height, radius, lean] of peaks) {
    const sides = 9;
    const vertices: number[] = [];
    const colors: number[] = [];
    const ring = Array.from({ length: sides }, (_, i) => {
      const angle = (i / sides) * tau;
      const spread = 0.83 + random() * 0.34;
      return new THREE.Vector3(
        Math.cos(angle) * radius * spread,
        -0.42,
        Math.sin(angle) * radius * spread * 0.7,
      );
    });
    const tip = new THREE.Vector3(lean, height, -radius * 0.15);
    const belt = ring.map((vertex) => vertex.clone().lerp(tip, 0.46 + random() * 0.24));
    function face(a: THREE.Vector3, b: THREE.Vector3, c: THREE.Vector3, color: THREE.Color) {
      vertices.push(...a, ...b, ...c);
      for (let i = 0; i < 3; i++) colors.push(color.r, color.g, color.b);
    }
    for (let i = 0; i < sides; i++) {
      const j = (i + 1) % sides;
      const shade = 0.27 + random() * 0.45;
      const rock = shaded.clone().lerp(icy, shade);
      const cap = icy.clone().lerp(frost, shade);
      face(ring[i], belt[i], ring[j], rock);
      face(ring[j], belt[i], belt[j], rock);
      face(belt[i], tip, belt[j], cap);
    }
    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute("position", new THREE.Float32BufferAttribute(vertices, 3));
    geometry.setAttribute("color", new THREE.Float32BufferAttribute(colors, 3));
    geometry.computeVertexNormals();
    const mesh = new THREE.Mesh(geometry, mountainMaterial);
    mesh.position.set(x, 0, z);
    scene.add(mesh);
  }

  const rock = new THREE.MeshStandardMaterial({ color: "#809cba", roughness: 1 });
  const rail = new THREE.MeshStandardMaterial({
    color: "#3a5670",
    roughness: 0.62,
    metalness: 0.25,
  });
  const wood = new THREE.MeshStandardMaterial({ color: "#55718b", roughness: 0.88 });
  const bed = new THREE.Mesh(new THREE.TubeGeometry(new TrackCurve(0), 120, 0.52, 7, true), rock);
  bed.position.y = -0.35;
  bed.scale.y = 0.62;
  scene.add(bed);
  for (const offset of [-0.33, 0.33]) {
    scene.add(
      new THREE.Mesh(new THREE.TubeGeometry(new TrackCurve(offset), 140, 0.043, 6, true), rail),
    );
  }

  const sleeperCount = compact ? 82 : 114;
  const sleepers = new THREE.InstancedMesh(
    new THREE.BoxGeometry(0.16, 0.09, 1.06),
    wood,
    sleeperCount,
  );
  const dummy = new THREE.Object3D();
  for (let i = 0; i < sleeperCount; i++) {
    const t = i / sleeperCount;
    dummy.position.copy(trackPoint(t));
    dummy.position.y -= 0.07;
    const tangent = trackPoint(t + 0.001).sub(dummy.position);
    dummy.rotation.y = -Math.atan2(tangent.z, tangent.x);
    dummy.updateMatrix();
    sleepers.setMatrixAt(i, dummy.matrix);
  }
  scene.add(sleepers);

  const pineLocations: THREE.Vector3[] = [];
  for (let i = 0; i < 170 && pineLocations.length < (compact ? 40 : 68); i++) {
    const x = (random() - 0.5) * 41;
    const z = -11.5 + random() * 21;
    const radius = Math.hypot(x / trackXRadius, (z - trackZ) / trackZRadius);
    if (radius > 0.81 && radius < 1.24) continue;
    if (z > 4.5 && Math.abs(x) < 5.5) continue;
    pineLocations.push(new THREE.Vector3(x, -0.25, z));
  }
  const pine = new THREE.ConeGeometry(0.66, 1.25, 7);
  const pineDark = new THREE.MeshStandardMaterial({ color: "#233f58", roughness: 1 });
  const pineWhite = new THREE.MeshStandardMaterial({ color: "#bddbf0", roughness: 1 });
  const count = pineLocations.length * 3;
  const branches = new THREE.InstancedMesh(pine, pineDark, count);
  const snowcaps = new THREE.InstancedMesh(pine, pineWhite, count);
  pineLocations.forEach((position, i) => {
    const scale = 0.55 + random() * 0.9;
    const rotation = random() * tau;
    for (let tier = 0; tier < 3; tier++) {
      const width = scale * (1 - tier * 0.19);
      dummy.position.copy(position);
      dummy.position.y += (0.77 + tier * 0.49) * scale;
      dummy.rotation.y = rotation;
      dummy.scale.set(width, scale, width);
      dummy.updateMatrix();
      branches.setMatrixAt(i * 3 + tier, dummy.matrix);
      dummy.position.y += 0.22 * scale;
      dummy.scale.set(width * 0.87, scale * 0.85, width * 0.87);
      dummy.updateMatrix();
      snowcaps.setMatrixAt(i * 3 + tier, dummy.matrix);
    }
  });
  scene.add(branches, snowcaps);

  const mound = new THREE.SphereGeometry(1, 18, 9);
  for (const [x, z, w, h, depth] of [
    [-9, 6, 3.3, 0.7, 1.9],
    [7.3, 7.6, 3.8, 0.9, 2.1],
    [-10.2, 0.3, 2.2, 0.48, 1.6],
    [2, 8.1, 3.9, 0.46, 1.4],
  ]) {
    const hill = new THREE.Mesh(mound, snow);
    hill.position.set(x, -0.37, z);
    hill.scale.set(w, h, depth);
    scene.add(hill);
  }
}
