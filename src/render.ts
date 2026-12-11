// Renderer, camera and the post-processing stack (AO, bloom, colour grade, vignette, film grain).
import * as THREE from 'three';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { GTAOPass } from 'three/addons/postprocessing/GTAOPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { ShaderPass } from 'three/addons/postprocessing/ShaderPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';

export const canvas = document.getElementById('game') as HTMLCanvasElement;
export const renderer = new THREE.WebGLRenderer({ canvas, antialias: false, powerPreference: 'high-performance' });
// resolution adapts to the device: start a bit under native, then follow the measured frame time
const MAX_RATIO = Math.min(devicePixelRatio, 1.5), MIN_RATIO = 0.6;
let ratio = Math.min(MAX_RATIO, 1.25);
renderer.setPixelRatio(ratio);
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.4;
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFShadowMap;

export const scene = new THREE.Scene();
scene.background = new THREE.Color(0x07080f);
scene.fog = new THREE.FogExp2(0x0b0d1a, 0.018);

export const camera = new THREE.PerspectiveCamera(34, 1, 0.1, 120);

const composer = new EffectComposer(renderer);
composer.addPass(new RenderPass(scene, camera));
const gtao = new GTAOPass(scene, camera, 1, 1);
gtao.updateGtaoMaterial({ radius: 0.6, distanceExponent: 1.5, thickness: 1.2, scale: 1.2 });
gtao.blendIntensity = 0.85;
composer.addPass(gtao);
// only true highlights (flames, bulbs, glowing liquid) bloom, and only a little: strong bloom washed the rooms out
export const BLOOM = 0.22;
export const bloom = new UnrealBloomPass(new THREE.Vector2(1, 1), BLOOM, 0.22, 0.97);
composer.addPass(bloom);
composer.addPass(new OutputPass());

// Final grade: cool shadows / warm highlights, vignette, film grain, chromatic fringe, and a rewind glitch.
export const grade = new ShaderPass({
  uniforms: {
    tDiffuse: { value: null }, time: { value: 0 }, glitch: { value: 0 }, flash: { value: 0 },
    flashColor: { value: new THREE.Color(1, 1, 1) }, dark: { value: 0 },
  },
  vertexShader: `varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
  fragmentShader: `
    uniform sampler2D tDiffuse; uniform float time, glitch, flash, dark; uniform vec3 flashColor; varying vec2 vUv;
    float rand(vec2 c){ return fract(sin(dot(c, vec2(12.9898, 78.233))) * 43758.5453); }
    void main(){
      vec2 uv = vUv;
      if (glitch > 0.0) {
        float band = floor(uv.y * 40.0 + time * 30.0);
        uv.x += (rand(vec2(band, floor(time * 20.0))) - 0.5) * 0.06 * glitch;
        uv.y += sin(uv.x * 30.0 + time * 50.0) * 0.004 * glitch;
      }
      vec2 d = uv - 0.5;
      float ca = 0.0016 + glitch * 0.01;
      vec3 col = vec3(texture2D(tDiffuse, uv + d * ca).r, texture2D(tDiffuse, uv).g, texture2D(tDiffuse, uv - d * ca).b);
      float l = dot(col, vec3(0.299, 0.587, 0.114));
      col = mix(col, col * vec3(0.86, 0.93, 1.12), smoothstep(0.35, 0.0, l));     // cool shadows
      col = mix(col, col * vec3(1.08, 1.0, 0.9), smoothstep(0.4, 0.9, l));      // warm highlights
      col = mix(vec3(l), col, 0.92);                                             // slight desaturation
      col *= 1.0 - smoothstep(0.35, 0.85, length(d * vec2(1.15, 1.0))) * 0.62;  // vignette
      col += (rand(uv * 900.0 + time) - 0.5) * 0.035;                           // film grain
      col = mix(col, vec3(dot(col, vec3(0.33))) * vec3(0.7, 0.8, 1.2), glitch * 0.5);
      col *= 1.0 - dark;
      col = mix(col, flashColor, flash);
      gl_FragColor = vec4(col, 1.0);
    }`,
});
composer.addPass(grade);

export function resize() {
  const w = innerWidth, h = innerHeight;
  renderer.setSize(w, h, false);
  composer.setSize(w, h);
  camera.aspect = w / h;
  // narrower than 3:2 (tablets, phones held upright): widen the view so the whole room still fits across
  const half = (17 * Math.PI) / 180;
  camera.fov = camera.aspect >= 1.5 ? 34 : (2 * Math.atan(Math.tan(half) * 1.5 / camera.aspect) * 180) / Math.PI;
  camera.updateProjectionMatrix();
}
addEventListener('resize', resize);
resize();

let frames = 0, spent = 0;
export const quality = { ao: true };
export function render(t: number, dt: number) {
  grade.uniforms.time.value = t;
  composer.render();
  // every ~2 s: under ~50 fps drop resolution (and finally AO); comfortably over 58 fps raise it again
  frames++; spent += dt;
  if (spent < 2) return;
  const avg = spent / frames;
  frames = 0; spent = 0;
  let next = ratio;
  if (avg > 1 / 50) next = Math.max(MIN_RATIO, ratio - 0.15);
  else if (avg < 1 / 58 && ratio < MAX_RATIO) next = Math.min(MAX_RATIO, ratio + 0.1);
  if (avg > 1 / 50 && ratio === MIN_RATIO && quality.ao) { quality.ao = false; gtao.enabled = false; }
  if (next !== ratio) { ratio = next; renderer.setPixelRatio(ratio); composer.setPixelRatio(ratio); resize(); }
}

/** Soft floating dust that catches the light. */
export function makeDust(size: [number, number]) {
  const n = 500;
  const pos = new Float32Array(n * 3);
  for (let i = 0; i < n; i++) {
    pos[i * 3] = (Math.random() - 0.5) * size[0];
    pos[i * 3 + 1] = Math.random() * 4.5;
    pos[i * 3 + 2] = (Math.random() - 0.5) * size[1];
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  const sprite = new THREE.CanvasTexture((() => {
    const c = document.createElement('canvas'); c.width = c.height = 32;
    const x = c.getContext('2d')!; const gr = x.createRadialGradient(16, 16, 0, 16, 16, 16);
    gr.addColorStop(0, 'rgba(255,240,220,1)'); gr.addColorStop(1, 'rgba(255,240,220,0)');
    x.fillStyle = gr; x.fillRect(0, 0, 32, 32); return c;
  })());
  const m = new THREE.PointsMaterial({ size: 0.05, map: sprite, transparent: true, opacity: 0.55, depthWrite: false, blending: THREE.AdditiveBlending, color: 0xc8d0ff });
  const p = new THREE.Points(g, m);
  p.userData.tick = (t: number) => {
    const a = g.attributes.position as THREE.BufferAttribute;
    for (let i = 0; i < n; i++) {
      a.array[i * 3 + 1] += Math.sin(t * 0.3 + i) * 0.0008 + 0.0005;
      a.array[i * 3] += Math.cos(t * 0.2 + i * 1.7) * 0.0008;
      if (a.array[i * 3 + 1] > 4.6) a.array[i * 3 + 1] = 0;
    }
    a.needsUpdate = true;
  };
  return p;
}
