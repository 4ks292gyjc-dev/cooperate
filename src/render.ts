// Renderer, camera and the post-processing stack (AO, bloom, colour grade, vignette, film grain).
import * as THREE from 'three';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { GTAOPass } from 'three/addons/postprocessing/GTAOPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { ShaderPass } from 'three/addons/postprocessing/ShaderPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';

export const canvas = document.getElementById('game') as HTMLCanvasElement;
export const renderer = new THREE.WebGLRenderer({ canvas, antialias: false, powerPreference: 'high-performance' });
// resolution adapts to the device: start a bit under native, then follow the measured frame time
const MAX_RATIO = Math.min(devicePixelRatio, 1.5), MIN_RATIO = 0.6;
let ratio = Math.min(MAX_RATIO, 1.25);
renderer.setPixelRatio(ratio);
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.3;
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFShadowMap;

export const scene = new THREE.Scene();
scene.background = new THREE.Color(0x07080f);
// a dark haze swallows the far corners; the lamps cut pools out of it
scene.fog = new THREE.FogExp2(0x0c0b10, 0.026);

// soft image-based fill so wood, metal and fabric read naturally even away from the lamps
scene.environment = new THREE.PMREMGenerator(renderer).fromScene(new RoomEnvironment(), 0.04).texture;
scene.environmentIntensity = 0.1;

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

// Final grade: light shadow tint, vignette, film grain, chromatic fringe, and a rewind glitch.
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
      col = mix(col, col * vec3(0.82, 0.92, 1.0), smoothstep(0.3, 0.0, l));      // cold, green-grey shadows
      col = mix(col, col * vec3(1.1, 1.0, 0.86), smoothstep(0.35, 0.85, l));    // lamp-warm highlights
      col = mix(vec3(l), col, 0.8);                                              // muted, storybook colour
      col = col * col * (3.0 - 2.0 * col) * 0.35 + col * 0.65;                   // a touch more contrast
      col *= 1.0 - smoothstep(0.3, 0.9, length(d * vec2(1.15, 1.0))) * 0.5;     // dark frame
      col += (rand(uv * 900.0 + time) - 0.5) * 0.03;                            // film grain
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
