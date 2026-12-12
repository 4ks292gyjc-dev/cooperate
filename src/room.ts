// Loads a room model exported from Blender, turns its light markers into real lights, and animates its mechanisms.
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { scene } from './render.ts';
import { loopTicks, TICK_HZ, type RoomDef, type World } from './sim.ts';

const loader = new GLTFLoader();
const cache = new Map<string, Promise<THREE.Group>>();
export const preload = (id: string) => {
  if (!cache.has(id)) cache.set(id, loader.loadAsync(`/assets/rooms/${id}.gltf`).then(g => g.scene));
  return cache.get(id)!;
};

const LIGHT_COLORS: Record<string, number> = { warm: 0xffa256, fire: 0xff6a24, bulb: 0xffc07a, green: 0x4dff8a, cold: 0xb8ffe0, fill: 0x8c96b4, spark: 0x99c4ff };
// tints the Blender exporter clamps away (it can't store colour factors above 1)
const TINTS: Record<string, [number, number, number]> = { M_wood_mid: [1.6, 1.45, 1.3], M_wood_red: [1.7, 1.0, 0.9], M_attic_wall: [1.5, 1.3, 1.1] };

const OUTDOOR = /^M_(grass|gravel|hedge|bark|slate|lake|stone_out)$/;
const mattes = new Map<string, THREE.MeshLambertMaterial>();
function matte(src: THREE.MeshStandardMaterial) {
  let m = mattes.get(src.name);
  if (!m) {
    m = new THREE.MeshLambertMaterial({ name: src.name, color: src.color, map: src.map, normalMap: src.normalMap, emissive: src.emissive, emissiveIntensity: src.emissiveIntensity });
    mattes.set(src.name, m);
  }
  return m;
}

type Flick = { light: THREE.PointLight; base: number; seed: number; kind: string };

export type RoomView = {
  def: RoomDef; group: THREE.Group; flicks: Flick[]; moon: THREE.DirectionalLight | null;
  anim: ((w: World, dt: number, t: number) => void)[]; dim: number; coil: THREE.Object3D | null; bolt: THREE.Line | null;
  /** camera shake and screen flash the room asks for (thunder, bells); main.ts applies and decays them */
  shake: number; flash: number; ghosts: number;
};

export async function loadRoom(def: RoomDef): Promise<RoomView> {
  const src = await preload(def.id);
  const group = src.clone(true);
  const flicks: Flick[] = [];
  const moonMarkers: THREE.Vector3[] = [];
  group.traverse(o => {
    const m = o as THREE.Mesh;
    if (m.isMesh) {
      // the garden outside is backlit by the moon: PBR specular turned the lawn into a grey sheen, so it goes matte
      if (OUTDOOR.test((m.material as THREE.Material).name)) m.material = matte(m.material as THREE.MeshStandardMaterial);
      const mat = m.material as THREE.MeshStandardMaterial;
      const tint = TINTS[mat.name];
      if (tint && !mat.userData.tinted) { mat.color.setRGB(...tint); mat.userData.tinted = true; }
      const emissive = /flame|ember|bulb|goo|screen|spark|rune|plate_glow|sky|dial/.test(mat.name);
      m.castShadow = !emissive && !/glass|rug|floor|flagstone|lab_tile|sky/.test(mat.name);
      m.receiveShadow = !/sky|flame/.test(mat.name);
      if (/sky/.test(mat.name)) { mat.emissiveIntensity = 1.0; m.castShadow = false; }
      if (/flame|bulb/.test(mat.name)) mat.emissiveIntensity = 1.2;
      if (/goo|screen|plate_glow/.test(mat.name)) mat.emissiveIntensity = 0.55;
      if (/dial/.test(mat.name)) mat.emissiveIntensity = 0.3;
      if (/glass|bottle|water/.test(mat.name)) { mat.transparent = true; mat.depthWrite = false; mat.roughness = 0.05; mat.metalness = 0.2; }
      // window panes: a faint sheen only, so the garden outside shows through instead of a milky film
      if (mat.name === 'M_glass' || mat.name === 'glass') { mat.opacity = 0.1; mat.metalness = 0; mat.envMapIntensity = 0.25; mat.color.setRGB(0.3, 0.36, 0.42); }
    }
    if (o.name.startsWith('L_')) {
      const ex = o.userData as { kind: string; power: number; dist: number; color?: number[] };
      if (ex.kind === 'moon') { moonMarkers.push(o.position.clone()); return; }
      const color = ex.color ? new THREE.Color(...(ex.color as [number, number, number])) : new THREE.Color(LIGHT_COLORS[ex.kind] ?? 0xffffff);
      // lamps throw strong warm pools; the old blue fill lights are kept faint
      const power = ex.power * (ex.kind === 'fill' ? 0.5 : 1.6);
      const l = new THREE.PointLight(color, power, ex.dist, 2);
      l.position.copy(o.position);
      group.add(l);
      flicks.push({ light: l, base: power, seed: Math.random() * 100, kind: ex.kind });
    }
  });

  // keep the strongest 8 lights; forward shading pays for every light on every pixel
  flicks.sort((a, b) => b.base - a.base);
  for (const f of flicks.splice(8)) group.remove(f.light);

  // moonlight pours in through the windows: one shadow-casting directional light behind the back wall
  let moon: THREE.DirectionalLight | null = null;
  const [w, d] = def.size;
  if (moonMarkers.length) {
    const cx = moonMarkers.reduce((s, p) => s + p.x, 0) / moonMarkers.length;
    moon = new THREE.DirectionalLight(0x9fb2dc, 1.8);
    moon.position.set(cx - 3, 9, -d / 2 - 9);
    moon.target.position.set(cx, 0, d / 4);
    moon.castShadow = true;
    moon.shadow.mapSize.set(1024, 1024);
    const r = Math.max(w, d) * 0.75;
    Object.assign(moon.shadow.camera, { left: -r, right: r, top: r, bottom: -r, near: 1, far: 40 });
    moon.shadow.bias = -0.0004; moon.shadow.normalBias = 0.03;
    group.add(moon, moon.target);
  }
  // low, cold fill: the room stays readable in silhouette, the lamps do the real lighting
  group.add(new THREE.HemisphereLight(0x8c96b4, 0x1c1610, def.id === 'basement' ? 0.6 : 0.85));

  // ---- mechanisms
  const anim: RoomView['anim'] = [];
  const get = (n: string) => group.getObjectByName(n);
  const ease = (cur: number, target: number, k: number) => cur + (target - cur) * k;
  for (const door of def.doors) {
    const id = door.id;
    const L = get(`${id}__hingeL`), R = get(`${id}__hingeR`), lift = get(`${id}__lift`), swing = get(`${id}__swing`), slide = get(`${id}__slide`), fold = get(`${id}__fold`);
    const along = door.s[0] > door.s[2];
    let v = 0;
    const base = { lift: lift?.position.y ?? 0, slideX: slide?.position.x ?? 0, slideZ: slide?.position.z ?? 0 };
    anim.push((world, dt) => {
      v = ease(v, world.open[id] ? 1 : 0, Math.min(1, dt * 4));
      // leaves swing away from the room, into the passage
      if (L) L.rotation.y = v * Math.PI * 0.55;
      if (R) R.rotation.y = -v * Math.PI * 0.55;
      if (lift) lift.position.y = base.lift + v * (door.s[1] - 0.2);
      if (swing) swing.rotation.y = -v * Math.PI / 2;
      if (fold) along ? (fold.scale.x = 1 - 0.82 * v) : (fold.scale.z = 1 - 0.82 * v);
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
  for (const [i, c] of def.crates.entries()) {
    const o = get(`${c.id}__crate`); if (!o) continue;
    const p0 = o.position.clone(), y0 = c.c[1] - c.s[1] / 2;
    anim.push(world => { const k = world.crates[i]; o.position.set(p0.x + k.x - c.c[0], p0.y + k.y - y0, p0.z + k.z - c.c[2]); });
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

  const view: RoomView = { def, group, flicks, moon, anim, dim: 1, coil, bolt, shake: 0, flash: 0, ghosts: 0 };

  // clockwork: gears spin, bells and pendulums swing, the tower clock shows the loop's own time
  const spin: [THREE.Object3D, number][] = [], swing: [THREE.Object3D, number][] = [], hands: [THREE.Object3D, string][] = [];
  group.traverse(o => {
    const u = o.userData as { spin?: number; swing?: number; hand?: string };
    if (u.spin) spin.push([o, u.spin]);
    if (u.swing) swing.push([o, u.swing]);
    if (u.hand) hands.push([o, u.hand]);
  });
  if (spin.length || swing.length || hands.length) {
    const strikes = def.doors.flatMap(d => d.by).find(b => b.startsWith('@'));
    const [s0, s1] = strikes ? strikes.slice(1).split('-').map(Number) : [-1, -1];
    anim.push((world, dt, t) => {
      const sec = world.tick / TICK_HZ;
      const ringing = sec >= s0 && sec < s1;
      for (const [o, v] of spin) o.rotation.z += v * dt * (ringing ? 3 : 1);
      for (const [o, a] of swing) o.rotation.z = Math.sin(t * (a > 0.15 ? 2.2 : 3.1)) * a * (ringing && a < 0.15 ? 4 : 1);
      const f = world.tick / loopTicks(def);
      for (const [o, h] of hands) o.rotation.z = h === 'm' ? -f * Math.PI * 2 : -(7 / 12 + f / 12) * Math.PI * 2;
      if (ringing && world.tick % TICK_HZ === 0 && (world.tick / TICK_HZ - s0) % 2 === 0) view.shake = Math.max(view.shake, 0.12);
    });
  }

  if (def.event === 'storm') addStorm(view, w, d);
  if (def.event === 'waltz') addDancers(view);

  group.visible = false;
  scene.add(group);
  return view;
}

/** rain outside the windows and lightning that throws the window shadows across the room */
function addStorm(v: RoomView, w: number, d: number) {
  const n = 900, pos = new Float32Array(n * 6);
  const spot = (i: number) => {
    const back = i % 3 !== 0;
    const x = back ? (Math.random() - 0.5) * (w + 4) : -w / 2 - 0.6 - Math.random() * 3;
    const z = back ? -d / 2 - 0.6 - Math.random() * 3 : (Math.random() - 0.5) * (d + 4);
    return [x, z];
  };
  for (let i = 0; i < n; i++) { const [x, z] = spot(i); const y = Math.random() * 6; pos.set([x, y, z, x + 0.02, y + 0.35, z], i * 6); }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  const rain = new THREE.LineSegments(g, new THREE.LineBasicMaterial({ color: 0x9fb4d8, transparent: true, opacity: 0.35 }));
  v.group.add(rain);
  let next = 2, flashT = -1;
  const base = v.moon?.intensity ?? 0;
  v.anim.push((_w, dt, t) => {
    const a = g.attributes.position as THREE.BufferAttribute;
    for (let i = 0; i < n; i++) {
      let y = a.array[i * 6 + 1] - dt * 11;
      if (y < -0.4) y += 6.4;
      a.array[i * 6 + 1] = y; a.array[i * 6 + 4] = y + 0.35;
    }
    a.needsUpdate = true;
    if (t > next && flashT < 0) { flashT = 0; next = t + 5 + Math.random() * 6; }
    if (flashT >= 0) {
      flashT += dt;
      const k = flashT < 0.08 ? 1 : flashT < 0.16 ? 0.2 : flashT < 0.24 ? 0.9 : Math.max(0, 1 - (flashT - 0.24) * 3);
      if (v.moon) v.moon.intensity = base + k * 14;
      v.flash = Math.max(v.flash, k * 0.12);
      if (flashT > 0.6 && flashT - dt <= 0.6) v.shake = Math.max(v.shake, 0.08); // thunder arrives a moment later
      if (flashT > 1) { flashT = -1; if (v.moon) v.moon.intensity = base; }
    }
  });
}

/** three couples of ghostly dancers waltzing round the floor medallion; v.ghosts fades them in */
function addDancers(v: RoomView) {
  const mat = new THREE.MeshStandardMaterial({ color: 0xcfe0ff, emissive: 0x8fa8e0, emissiveIntensity: 0.5, transparent: true, opacity: 0, depthWrite: false });
  const dress = new THREE.LatheGeometry([[0, 0], [0.38, 0.02], [0.3, 0.35], [0.16, 0.75], [0.12, 0.95], [0.17, 1.15], [0.1, 1.3], [0, 1.32]].map(([x, y]) => new THREE.Vector2(x, y)), 20);
  const coat = new THREE.LatheGeometry([[0, 0], [0.12, 0], [0.13, 0.7], [0.2, 0.8], [0.2, 1.25], [0.1, 1.38], [0, 1.4]].map(([x, y]) => new THREE.Vector2(x, y)), 16);
  const head = new THREE.SphereGeometry(0.12, 16, 12);
  const couples: THREE.Group[] = [];
  for (let i = 0; i < 3; i++) {
    const c = new THREE.Group();
    for (const [geo, dx] of [[dress, 0.22], [coat, -0.22]] as const) {
      const body = new THREE.Mesh(geo, mat); body.position.x = dx;
      const h = new THREE.Mesh(head, mat); h.position.set(dx, geo === dress ? 1.44 : 1.52, 0);
      c.add(body, h);
    }
    v.group.add(c); couples.push(c);
  }
  v.anim.push((_w, _dt, t) => {
    mat.opacity = 0.28 * v.ghosts;
    couples.forEach((c, i) => {
      const a = t * 0.35 + (i * Math.PI * 2) / 3;
      c.position.set(Math.cos(a) * 2.1, 0.02 + Math.abs(Math.sin(t * 3.1 + i)) * 0.05, 1.4 + Math.sin(a) * 2.1);
      c.rotation.y = -a + t * 2.4; // each couple turns as it travels round
    });
  });
}

export function animateRoom(v: RoomView, w: World, dt: number, t: number) {
  for (const a of v.anim) a(w, dt, t);
  for (const f of v.flicks) {
    const n = f.kind === 'bulb' ? (Math.sin(t * 31 + f.seed) > 0.97 ? 0.2 : 1) : 0.86 + 0.09 * Math.sin(t * 9 + f.seed) + 0.05 * Math.sin(t * 23 + f.seed * 2);
    f.light.intensity = f.base * n * (f.kind === 'fill' ? 1 : v.dim);
  }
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
