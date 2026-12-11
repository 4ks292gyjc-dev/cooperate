// Loads a room model exported from Blender, turns its light markers into real lights, and animates its mechanisms.
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { scene, makeDust } from './render.ts';
import type { RoomDef, World } from './sim.ts';

const loader = new GLTFLoader();
const cache = new Map<string, Promise<THREE.Group>>();
export const preload = (id: string) => {
  if (!cache.has(id)) cache.set(id, loader.loadAsync(`/assets/rooms/${id}.gltf`).then(g => g.scene));
  return cache.get(id)!;
};

const LIGHT_COLORS: Record<string, number> = { warm: 0xffa256, fire: 0xff6a24, bulb: 0xffc07a, green: 0x4dff8a, cold: 0xb8ffe0, fill: 0x8090e0, spark: 0x99c4ff };
// tints the Blender exporter clamps away (it can't store colour factors above 1)
const TINTS: Record<string, [number, number, number]> = { M_wood_mid: [1.6, 1.45, 1.3], M_wood_red: [1.7, 1.0, 0.9] };

type Flick = { light: THREE.PointLight; base: number; seed: number; kind: string };

export type RoomView = {
  def: RoomDef; group: THREE.Group; flicks: Flick[]; moon: THREE.DirectionalLight | null; dust: THREE.Points;
  anim: ((w: World, dt: number, t: number) => void)[]; dim: number; coil: THREE.Object3D | null; bolt: THREE.Line | null;
};

export async function loadRoom(def: RoomDef): Promise<RoomView> {
  const src = await preload(def.id);
  const group = src.clone(true);
  const flicks: Flick[] = [];
  const moonMarkers: THREE.Vector3[] = [];
  group.traverse(o => {
    const m = o as THREE.Mesh;
    if (m.isMesh) {
      const mat = m.material as THREE.MeshStandardMaterial;
      const tint = TINTS[mat.name];
      if (tint && !mat.userData.tinted) { mat.color.setRGB(...tint); mat.userData.tinted = true; }
      const emissive = /flame|ember|bulb|goo|screen|spark|rune|plate_glow|sky/.test(mat.name);
      m.castShadow = !emissive && !/glass|rug|floor|flagstone|lab_tile|sky/.test(mat.name);
      m.receiveShadow = !/sky|flame/.test(mat.name);
      if (/sky/.test(mat.name)) { mat.emissiveIntensity = 1.3; m.castShadow = false; }
      if (/flame|bulb/.test(mat.name)) mat.emissiveIntensity = 1.6;
      if (/glass|bottle/.test(mat.name)) { mat.transparent = true; mat.depthWrite = false; mat.roughness = 0.05; mat.metalness = 0.2; }
    }
    if (o.name.startsWith('L_')) {
      const ex = o.userData as { kind: string; power: number; dist: number; color?: number[] };
      if (ex.kind === 'moon') { moonMarkers.push(o.position.clone()); return; }
      const color = ex.color ? new THREE.Color(...(ex.color as [number, number, number])) : new THREE.Color(LIGHT_COLORS[ex.kind] ?? 0xffffff);
      const l = new THREE.PointLight(color, ex.power, ex.dist, 2);
      l.position.copy(o.position);
      group.add(l);
      flicks.push({ light: l, base: ex.power, seed: Math.random() * 100, kind: ex.kind });
    }
  });

  // moonlight pours in through the windows: one shadow-casting directional light behind the back wall
  let moon: THREE.DirectionalLight | null = null;
  const [w, d] = def.size;
  if (moonMarkers.length) {
    const cx = moonMarkers.reduce((s, p) => s + p.x, 0) / moonMarkers.length;
    moon = new THREE.DirectionalLight(0x9fb4ff, 2.6);
    moon.position.set(cx - 3, 9, -d / 2 - 9);
    moon.target.position.set(cx, 0, d / 4);
    moon.castShadow = true;
    moon.shadow.mapSize.set(2048, 2048);
    const r = Math.max(w, d) * 0.75;
    Object.assign(moon.shadow.camera, { left: -r, right: r, top: r, bottom: -r, near: 1, far: 40 });
    moon.shadow.bias = -0.0004; moon.shadow.normalBias = 0.03;
    group.add(moon, moon.target);
  }
  group.add(new THREE.HemisphereLight(0x6a78c0, 0x2a1a10, def.id === 'basement' ? 0.5 : 1.1));

  const dust = makeDust(def.size as [number, number]);
  group.add(dust);

  // ---- mechanisms
  const anim: RoomView['anim'] = [];
  const get = (n: string) => group.getObjectByName(n);
  const ease = (cur: number, target: number, k: number) => cur + (target - cur) * k;
  for (const door of def.doors) {
    const id = door.id;
    const L = get(`${id}__hingeL`), R = get(`${id}__hingeR`), lift = get(`${id}__lift`), swing = get(`${id}__swing`), slide = get(`${id}__slide`);
    const along = door.s[0] > door.s[2];
    let v = 0;
    const base = { lift: lift?.position.y ?? 0, slideX: slide?.position.x ?? 0, slideZ: slide?.position.z ?? 0 };
    anim.push((world, dt) => {
      v = ease(v, world.open[id] ? 1 : 0, Math.min(1, dt * (door.style === 'portcullis' || door.style === 'bars' ? 3 : 4)));
      // leaves swing away from the room, into the passage
      if (L) L.rotation.y = v * Math.PI * 0.55;
      if (R) R.rotation.y = -v * Math.PI * 0.55;
      if (lift) lift.position.y = base.lift + v * (door.s[1] - 0.2);
      if (swing) swing.rotation.y = -v * Math.PI / 2;
      if (slide) along ? (slide.position.x = base.slideX + v * door.s[0]) : (slide.position.z = base.slideZ + v * door.s[2]);
    });
  }
  for (const p of def.plates) {
    const o = get(p.id); if (!o) continue;
    const y0 = o.position.y;
    anim.push(world => { o.position.y = ease(o.position.y, y0 - (world.on[p.id] ? 0.03 : 0), 0.3); });
  }
  for (const l of def.levers) {
    const o = get(`${l.id}__pivot`); if (!o) continue;
    anim.push(world => { o.rotation.z = ease(o.rotation.z, world.on[l.id] ? -1.1 : 0.6, 0.2); });
  }
  for (const lf of def.lifts) {
    const o = get(`${lf.id}__lift`); if (!o) continue;
    const y0 = o.position.y;
    anim.push(world => { o.position.y = y0 + world.lift[lf.id]; });
  }

  // tesla coil arc
  const coil = get('FX_coil') ?? null;
  let bolt: THREE.Line | null = null;
  if (coil) {
    bolt = new THREE.Line(new THREE.BufferGeometry().setFromPoints(Array.from({ length: 12 }, () => new THREE.Vector3())),
      new THREE.LineBasicMaterial({ color: 0xb8d4ff, transparent: true, opacity: 0 }));
    group.add(bolt);
  }

  group.visible = false;
  scene.add(group);
  return { def, group, flicks, moon, dust, anim, dim: 1, coil, bolt };
}

export function animateRoom(v: RoomView, w: World, dt: number, t: number) {
  for (const a of v.anim) a(w, dt, t);
  for (const f of v.flicks) {
    const n = f.kind === 'bulb' ? (Math.sin(t * 31 + f.seed) > 0.97 ? 0.2 : 1) : 0.86 + 0.09 * Math.sin(t * 9 + f.seed) + 0.05 * Math.sin(t * 23 + f.seed * 2);
    f.light.intensity = f.base * n * (f.kind === 'fill' ? 1 : v.dim);
  }
  (v.dust.userData.tick as (t: number) => void)(t);
  if (v.coil && v.bolt) {
    const on = Math.sin(t * 2.3) > 0.55 || Math.sin(t * 7.1) > 0.97;
    const mat = v.bolt.material as THREE.LineBasicMaterial;
    mat.opacity = on ? 0.9 : 0;
    if (on) {
      const a = v.coil.position, ang = t * 13;
      const end = new THREE.Vector3(a.x + Math.cos(ang) * 1.6, a.y - 0.6 + Math.sin(t * 9) * 0.4, a.z + Math.sin(ang) * 1.6);
      const pts = (v.bolt.geometry.attributes.position as THREE.BufferAttribute);
      for (let i = 0; i < 12; i++) {
        const k = i / 11;
        pts.setXYZ(i, a.x + (end.x - a.x) * k + (Math.random() - 0.5) * 0.25 * Math.sin(k * Math.PI),
          a.y + (end.y - a.y) * k + (Math.random() - 0.5) * 0.25 * Math.sin(k * Math.PI), a.z + (end.z - a.z) * k + (Math.random() - 0.5) * 0.25 * Math.sin(k * Math.PI));
      }
      pts.needsUpdate = true;
    }
    const spark = v.flicks.find(f => f.kind === 'spark');
    if (spark) spark.light.intensity = on ? 12 : 0;
  }
}

export function disposeRoom(v: RoomView) {
  scene.remove(v.group);
}
