import * as THREE from "three";
import { radialTexture, seededRandom } from "./landscape";

export function snowflakeTexture() {
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = 128;
  const context = canvas.getContext("2d")!;
  context.translate(64, 64);
  context.strokeStyle = "#ffffff";
  context.lineCap = "round";
  context.lineJoin = "round";
  context.lineWidth = 4.3;
  for (let arm = 0; arm < 6; arm++) {
    context.beginPath();
    context.moveTo(0, 0);
    context.lineTo(0, -53);
    for (const [y, width, rise] of [
      [-18, 7, 7],
      [-30, 10, 10],
      [-42, 7, 7],
    ]) {
      context.moveTo(-width, y - rise);
      context.lineTo(0, y);
      context.lineTo(width, y - rise);
    }
    context.stroke();
    context.rotate(Math.PI / 3);
  }
  return new THREE.CanvasTexture(canvas);
}

export function addWeather(scene: THREE.Scene, compact: boolean) {
  const random = seededRandom(2688);
  const sprite = radialTexture();
  const time = { value: 0 };
  const pixelRatio = { value: 1 };

  const starCount = compact ? 54 : 112;
  const stars = new Float32Array(starCount * 3);
  const starSeeds = new Float32Array(starCount);
  for (let i = 0; i < starCount; i++) {
    stars.set([(random() - 0.5) * 80, 6 + random() * 30, -46 - random() * 10], i * 3);
    starSeeds[i] = random();
  }
  const starGeometry = new THREE.BufferGeometry();
  starGeometry.setAttribute("position", new THREE.BufferAttribute(stars, 3));
  starGeometry.setAttribute("phase", new THREE.BufferAttribute(starSeeds, 1));
  const starMaterial = new THREE.ShaderMaterial({
    uniforms: { time, pixelRatio, glow: { value: sprite } },
    transparent: true,
    depthWrite: false,
    vertexShader: `
      attribute float phase;
      uniform float time;
      uniform float pixelRatio;
      varying float brightness;
      void main() {
        brightness = .31 + .44 * phase + .19 * sin(time * (.45 + phase * .8) + phase * 73.);
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.);
        gl_PointSize = (1.5 + phase * phase * 3.3) * pixelRatio;
      }`,
    fragmentShader: `
      uniform sampler2D glow;
      varying float brightness;
      void main() {
        gl_FragColor = vec4(.78, .9, 1., texture2D(glow, gl_PointCoord).a * brightness);
      }`,
  });
  scene.add(new THREE.Points(starGeometry, starMaterial));

  const moon = new THREE.Sprite(
    new THREE.SpriteMaterial({
      map: sprite,
      color: "#bbdfff",
      opacity: 0.53,
      transparent: true,
      depthWrite: false,
    }),
  );
  moon.position.set(-1.4, 14.1, -28);
  moon.scale.set(7, 7, 1);
  const moonDisc = new THREE.Mesh(
    new THREE.CircleGeometry(0.77, 32),
    new THREE.MeshBasicMaterial({ color: "#d9eefc", fog: false }),
  );
  moonDisc.position.copy(moon.position).z += 0.08;
  scene.add(moon, moonDisc);

  for (const [x, y, z, tilt, tint, opacity] of [
    [-4, 13.2, -31, 0.115, "#65e9d6", 0.64],
    [-2, 14.6, -32, 0.067, "#7b9efa", 0.44],
  ] as const) {
    const material = new THREE.ShaderMaterial({
      uniforms: { time, tint: { value: new THREE.Color(tint) }, intensity: { value: opacity } },
      transparent: true,
      depthWrite: false,
      vertexShader: `
        varying vec2 coords;
        void main() {
          coords = uv;
          gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.);
        }`,
      fragmentShader: `
        uniform float time;
        uniform vec3 tint;
        uniform float intensity;
        varying vec2 coords;
        void main() {
          float x = coords.x;
          float y = coords.y;
          float crest = .44 + .14*sin(x * 7.5 + time*.18) + .07*sin(x * 17. - time*.22);
          float height = y - crest;
          float spine = exp(-abs(height) * 23.) * .45;
          float veil = exp(-max(height,0.) * 7.) * smoothstep(-.10,.045,height);
          float bands = .56 + .31*sin(x*62. + sin(x*17. + time*.22)*2.);
          float ends = smoothstep(0., .16, x) * (1.-smoothstep(.78, 1., x));
          float pulse = .81 + .15*sin(time*.3 + x*6.);
          float alpha = (spine + veil * bands) * ends * pulse * intensity;
          gl_FragColor = vec4(tint, alpha);
          #include <colorspace_fragment>
        }`,
    });
    const aurora = new THREE.Mesh(new THREE.PlaneGeometry(57, 11), material);
    aurora.position.set(x, y, z);
    aurora.rotation.z = tilt;
    scene.add(aurora);
  }

  const flakeCount = compact ? 140 : 254;
  const flakes = new Float32Array(flakeCount * 3);
  const flakeSeeds = new Float32Array(flakeCount * 3);
  const depths = new Float32Array(flakeCount);
  for (let i = 0; i < flakeCount; i++) {
    const front = i < flakeCount * 0.28;
    const near = front ? 8 : -16;
    const far = front ? (compact ? 15 : 17) : 8;
    const z = near + random() * (far - near);
    const x = (random() - 0.5) * (front ? 15 : 35) + z * 0.34;
    flakes.set([x, random() * (front ? 17 : 21), z], i * 3);
    depths[i] = front ? 1 : 0;
    flakeSeeds.set([random(), random(), random()], i * 3);
  }
  const flakeGeometry = new THREE.BufferGeometry();
  flakeGeometry.setAttribute("position", new THREE.BufferAttribute(flakes, 3));
  flakeGeometry.setAttribute("variation", new THREE.BufferAttribute(flakeSeeds, 3));
  flakeGeometry.setAttribute("foreground", new THREE.BufferAttribute(depths, 1));
  const flakeMaterial = new THREE.ShaderMaterial({
    uniforms: { time, pixelRatio, flake: { value: snowflakeTexture() }, glow: { value: sprite } },
    transparent: true,
    depthWrite: false,
    vertexShader: `
      uniform float time;
      uniform float pixelRatio;
      attribute vec3 variation;
      attribute float foreground;
      varying float rotation;
      varying float alpha;
      varying float pattern;
      void main() {
        vec3 moved = position;
        moved.y = mod(position.y - time * (.45 + variation.x * 1.25), mix(21., 17., foreground)) - 2.;
        moved.x += sin(time * (.4 + variation.z * .4) + variation.y * 35.) * (.27 + variation.x * .85);
        vec4 view = modelViewMatrix * vec4(moved, 1.);
        gl_Position = projectionMatrix * view;
        float size = (45. + 275. * pow(variation.y, 2.2)) / max(3., -view.z);
        gl_PointSize = clamp(size, 1.4, 47.) * pixelRatio;
        rotation = variation.z * 13. + time * (.14 - .28 * variation.x);
        alpha = (.35 + variation.z * .5) * smoothstep(1.1, 4., -view.z);
        pattern = smoothstep(3.7, 12., size) * step(.30, variation.x);
      }`,
    fragmentShader: `
      uniform sampler2D flake;
      uniform sampler2D glow;
      varying float rotation;
      varying float alpha;
      varying float pattern;
      void main() {
        vec2 delta = gl_PointCoord - .5;
        float s = sin(rotation);
        float c = cos(rotation);
        vec2 coords = mat2(c, -s, s, c) * delta + .5;
        float inBounds = step(0.,coords.x) * step(coords.x,1.) * step(0.,coords.y) * step(coords.y,1.);
        float bokeh = texture2D(glow, gl_PointCoord).a * .66;
        float crystal = texture2D(flake, coords).a * inBounds;
        gl_FragColor = vec4(.77, .91, 1., mix(bokeh, crystal, pattern) * alpha);
      }`,
  });
  const snowfall = new THREE.Points(flakeGeometry, flakeMaterial);
  snowfall.frustumCulled = false;
  snowfall.renderOrder = 3;
  scene.add(snowfall);

  return { time, pixelRatio, sprite };
}
