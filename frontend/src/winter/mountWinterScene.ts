import * as THREE from "three";
import { addLandscape } from "./landscape";
import { addTrain } from "./train";
import { addWeather } from "./weather";

export interface SceneControls {
  setPaused(paused: boolean): void;
  dispose(): void;
}

export function mountWinterScene(
  host: HTMLDivElement,
  initiallyPaused: boolean,
  onUnavailable: () => void,
): SceneControls | null {
  const canvas = document.createElement("canvas");
  const compact = window.matchMedia("(max-width: 700px), (pointer: coarse)").matches;
  let renderer: THREE.WebGLRenderer;
  try {
    const context = canvas.getContext("webgl2", {
      alpha: true,
      antialias: !compact,
      powerPreference: "low-power",
    });
    if (!context) return null;
    renderer = new THREE.WebGLRenderer({ canvas, context, alpha: true, antialias: !compact });
  } catch {
    return null;
  }

  renderer.setClearColor(0x000000, 0);
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.17;
  const scene = new THREE.Scene();
  scene.fog = new THREE.FogExp2("#3c779e", 0.022);
  const camera = new THREE.PerspectiveCamera(compact ? 45 : 41, 1, 0.2, 105);
  const focus = new THREE.Vector3(0.1, 3.65, -1);
  const rest = new THREE.Vector3(8.6, 8.3, 21.5);

  const skyLight = new THREE.HemisphereLight("#cfeaff", "#6487ac", 2.3);
  const moonlight = new THREE.DirectionalLight("#daeaff", 2.4);
  moonlight.position.set(-7, 12, -8);
  const fill = new THREE.DirectionalLight("#80bbec", 0.65);
  fill.position.set(7, 5, 12);
  scene.add(skyLight, moonlight, fill);
  addLandscape(scene, compact);
  const weather = addWeather(scene, compact);
  const moveTrain = addTrain(scene, weather.sprite, compact);

  const pointer = new THREE.Vector2();
  const cameraOffset = new THREE.Vector2();
  let manualPaused = initiallyPaused;
  let intersects = true;
  let time = 0;
  let last = 0;
  let running = false;
  let unavailable = false;
  const pointerTarget = host.parentElement ?? host;
  const finePointer = window.matchMedia("(pointer: fine)");

  function draw() {
    const roll = Math.sin(time * 0.17) * 0.24;
    camera.position.set(rest.x + roll + cameraOffset.x, rest.y + cameraOffset.y, rest.z);
    camera.lookAt(focus);
    moveTrain(time);
    weather.time.value = time;
    renderer.render(scene, camera);
  }

  function frame(now: number) {
    if (!running || unavailable) return;
    const delta = last ? Math.min((now - last) / 1000, 0.05) : 0;
    last = now;
    time += delta;
    cameraOffset.lerp(pointer, 1 - Math.exp(-delta * 3.4));
    draw();
  }

  function updatePlayback() {
    if (unavailable) return;
    const shouldRun = !manualPaused && intersects && document.visibilityState === "visible";
    if (shouldRun === running) return;
    running = shouldRun;
    last = 0;
    renderer.setAnimationLoop(running ? frame : null);
    canvas.dataset.motion = running ? "playing" : "paused";
  }

  function resize() {
    const width = host.clientWidth;
    const height = host.clientHeight;
    if (unavailable || !width || !height) return;
    const ratio = Math.min(window.devicePixelRatio, compact ? 1 : 1.35);
    renderer.setPixelRatio(ratio);
    renderer.setSize(width, height, false);
    weather.pixelRatio.value = ratio;
    camera.aspect = width / height;
    // Pull back on tall or narrow layouts so the tracks remain in frame.
    rest.z = camera.aspect < 0.92 ? 25.5 : 21.5;
    focus.x = camera.aspect > 1.4 ? -0.65 : 0.1;
    camera.updateProjectionMatrix();
    draw();
  }

  function onPointer(event: PointerEvent) {
    if (!finePointer.matches || manualPaused || event.pointerType === "touch") return;
    const bounds = host.getBoundingClientRect();
    pointer.set(
      ((event.clientX - bounds.left) / bounds.width - 0.5) * 1.05,
      ((event.clientY - bounds.top) / bounds.height - 0.5) * -0.55,
    );
  }

  function resetPointer() {
    pointer.set(0, 0);
  }

  function onContextLost(event: Event) {
    event.preventDefault();
    unavailable = true;
    renderer.setAnimationLoop(null);
    onUnavailable();
  }

  const resizer = new ResizeObserver(resize);
  const visibility = new IntersectionObserver(([entry]) => {
    intersects = entry.isIntersecting;
    updatePlayback();
  });
  canvas.className = "winter-webgl";
  canvas.dataset.motion = "paused";
  canvas.addEventListener("webglcontextlost", onContextLost);
  host.append(canvas);
  resize();
  resizer.observe(host);
  visibility.observe(host);
  document.addEventListener("visibilitychange", updatePlayback);
  pointerTarget.addEventListener("pointermove", onPointer);
  pointerTarget.addEventListener("pointerleave", resetPointer);
  updatePlayback();

  return {
    setPaused(paused) {
      manualPaused = paused;
      updatePlayback();
    },
    dispose() {
      unavailable = true;
      renderer.setAnimationLoop(null);
      resizer.disconnect();
      visibility.disconnect();
      document.removeEventListener("visibilitychange", updatePlayback);
      pointerTarget.removeEventListener("pointermove", onPointer);
      pointerTarget.removeEventListener("pointerleave", resetPointer);
      canvas.removeEventListener("webglcontextlost", onContextLost);
      const geometries = new Set<THREE.BufferGeometry>();
      const materials = new Set<THREE.Material>();
      const textures = new Set<THREE.Texture>();
      scene.traverse((object) => {
        if (object instanceof THREE.InstancedMesh) object.dispose();
        if (object instanceof THREE.Mesh || object instanceof THREE.Points) {
          geometries.add(object.geometry);
          for (const material of [object.material].flat()) materials.add(material);
        }
        if (object instanceof THREE.Sprite) materials.add(object.material);
      });
      for (const material of materials) {
        if ("map" in material && material.map instanceof THREE.Texture) textures.add(material.map);
        if (material instanceof THREE.ShaderMaterial) {
          for (const { value } of Object.values(material.uniforms)) {
            if (value instanceof THREE.Texture) textures.add(value);
          }
        }
        material.dispose();
      }
      textures.forEach((texture) => texture.dispose());
      geometries.forEach((geometry) => geometry.dispose());
      renderer.dispose();
      renderer.forceContextLoss();
      canvas.remove();
    },
  };
}
