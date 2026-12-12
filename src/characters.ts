// The player dolls: the model sculpted in tools/build_doll.py (public/assets/doll.glb), coloured per player.
// Until it has loaded (or if it fails to) a doll is built from primitives with the same joints.
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { scene } from './render.ts';

let template: THREE.Object3D | null = null;
export const dollReady = new GLTFLoader().loadAsync('/assets/doll.glb').then(g => {
  g.scene.traverse(o => { const m = o as THREE.Mesh; if (m.isMesh) m.geometry.userData.shared = true; });
  template = g.scene;
}, err => console.warn('doll model failed to load, using primitives', err));

export const COLORS = [0xff8a6b, 0x5fd3c4, 0xf2c14e, 0xb79cff];

export type Doll = {
  root: THREE.Group; body: THREE.Group; legs: THREE.Object3D[]; arms: THREE.Object3D[];
  mats: THREE.MeshStandardMaterial[]; ring: THREE.Mesh; lantern: THREE.PointLight; yaw: number; walk: number;
};

const HAIR = [0x2b1d17, 0x4a2f1c, 0x15151a, 0x6b4a2a];
const SKIN = [0xf0cfb4, 0xe2b896, 0xf3d9c4, 0xd9a983];

export function makeDoll(i: number): Doll {
  const color = COLORS[i];
  const mats: THREE.MeshStandardMaterial[] = [];
  const mk = (c: number, r = 0.75) => { const m = new THREE.MeshStandardMaterial({ color: c, roughness: r }); mats.push(m); return m; };
  const coat = mk(0x2a2733), skin = mk(SKIN[i]), hair = mk(HAIR[i], 0.6), accent = mk(color, 0.55), dark = mk(0x15131a), eye = mk(0x101014, 0.3), shine = mk(0xffffff, 0.2);

  const root = new THREE.Group();
  const body = new THREE.Group();
  body.scale.setScalar(0.84); // top of the head at 1.0 m, the collision height, so whoever stands on it stands on hair, not inside it
  root.add(body);
  const mesh = (g: THREE.BufferGeometry, m: THREE.Material, x = 0, y = 0, z = 0) => { const o = new THREE.Mesh(g, m); o.position.set(x, y, z); o.castShadow = true; return o; };

  const blush = (head: THREE.Object3D) => {
    for (const s of [-1, 1]) {
      const b = mesh(new THREE.CircleGeometry(0.035, 10), new THREE.MeshBasicMaterial({ color: 0xff8f8f, transparent: true, opacity: 0.35 }), s * 0.15, -0.08, 0.215);
      b.rotation.y = s * 0.5; b.castShadow = false; head.add(b);
    }
  };
  let legs: THREE.Object3D[], arms: THREE.Object3D[];
  if (template) {
    const t = template.clone(true); body.add(t);
    const role: Record<string, THREE.Material> = { doll_coat: coat, doll_skin: skin, doll_hair: hair, doll_accent: accent, doll_dark: dark, doll_eye: eye, doll_shine: shine };
    t.traverse(o => { const m = o as THREE.Mesh; if (m.isMesh) { m.material = role[(m.material as THREE.Material).name] ?? coat; m.castShadow = true; } });
    legs = ['Leg_L', 'Leg_R'].map(n => t.getObjectByName(n)!);
    arms = ['Arm_L', 'Arm_R'].map(n => t.getObjectByName(n)!);
    t.getObjectByName('Hat')!.visible = i % 2 === 0; // a low bowler for half of them: flat enough to stand on
    blush(t.getObjectByName('Head')!);
  } else {
    // legs (pivot at the hip so they can swing)
    legs = [-1, 1].map(s => {
      const p = new THREE.Group(); p.position.set(s * 0.09, 0.32, 0);
      p.add(mesh(new THREE.CapsuleGeometry(0.065, 0.18, 4, 8), dark, 0, -0.15, 0));
      p.add(mesh(new THREE.BoxGeometry(0.12, 0.07, 0.2), dark, 0, -0.29, 0.03));
      body.add(p); return p;
    });
    // coat: flared body
    const coatGeo = new THREE.LatheGeometry([new THREE.Vector2(0.0, 0), new THREE.Vector2(0.24, 0), new THREE.Vector2(0.2, 0.2), new THREE.Vector2(0.17, 0.36), new THREE.Vector2(0.12, 0.42), new THREE.Vector2(0.0, 0.43)], 14);
    body.add(mesh(coatGeo, coat, 0, 0.24, 0));
    for (const yy of [0.33, 0.43, 0.53]) body.add(mesh(new THREE.SphereGeometry(0.018, 6, 4), accent, 0, yy, 0.19 - (yy - 0.33) * 0.15));
    // arms
    arms = [-1, 1].map(s => {
      const p = new THREE.Group(); p.position.set(s * 0.2, 0.6, 0);
      p.add(mesh(new THREE.CapsuleGeometry(0.055, 0.2, 4, 8), coat, s * 0.02, -0.14, 0));
      p.add(mesh(new THREE.SphereGeometry(0.05, 8, 6), skin, s * 0.02, -0.3, 0));
      body.add(p); return p;
    });
    // scarf in the player colour, with a tail
    const scarf = mesh(new THREE.TorusGeometry(0.13, 0.05, 8, 18), accent, 0, 0.66, 0); scarf.rotation.x = Math.PI / 2; body.add(scarf);
    body.add(mesh(new THREE.BoxGeometry(0.08, 0.22, 0.04), accent, 0.08, 0.55, -0.14));
    // head
    const head = new THREE.Group(); head.position.y = 0.9; body.add(head);
    head.add(mesh(new THREE.SphereGeometry(0.25, 20, 16), skin));
    const hairCap = mesh(new THREE.SphereGeometry(0.265, 20, 12, 0, Math.PI * 2, 0, Math.PI * 0.55), hair, 0, 0.02, -0.02); hairCap.rotation.x = -0.35; head.add(hairCap);
    const fringe = mesh(new THREE.BoxGeometry(0.4, 0.08, 0.12), hair, 0, 0.14, 0.16); fringe.rotation.x = 0.4; head.add(fringe);
    for (const s of [-1, 1]) head.add(mesh(new THREE.SphereGeometry(0.032, 8, 6), eye, s * 0.09, -0.02, 0.225));
    blush(head);
    if (i % 2 === 0) { // a low bowler for half of them: flat enough to stand on
      head.add(mesh(new THREE.CylinderGeometry(0.29, 0.29, 0.022, 24), dark, 0, 0.16, 0));
      const crown = mesh(new THREE.SphereGeometry(0.2, 20, 10, 0, Math.PI * 2, 0, Math.PI / 2), dark, 0, 0.165, 0); crown.scale.y = 0.5; head.add(crown);
      head.add(mesh(new THREE.CylinderGeometry(0.203, 0.203, 0.035, 20), accent, 0, 0.185, 0));
    }
  }

  const ring = new THREE.Mesh(new THREE.RingGeometry(0.34, 0.42, 32), new THREE.MeshBasicMaterial({ color, transparent: true, opacity: 0.75, depthWrite: false }));
  ring.rotation.x = -Math.PI / 2; ring.position.y = 0.02; ring.renderOrder = 2;
  root.add(ring);

  const lantern = new THREE.PointLight(0xffb066, 0, 8, 1.5);
  lantern.position.set(0.25, 0.9, 0.2);
  root.add(lantern);

  scene.add(root);
  return { root, body, legs, arms, mats, ring, lantern, yaw: 0, walk: 0 };
}

export function setGhost(d: Doll, ghost: boolean, color: number) {
  for (const m of d.mats) {
    m.transparent = ghost; m.depthWrite = !ghost;
    m.opacity = ghost ? 0.45 : 1;
    m.emissive.setHex(ghost ? color : 0x000000);
    m.emissiveIntensity = ghost ? 0.5 : 0;
  }
  d.root.traverse(o => { if ((o as THREE.Mesh).isMesh && o !== d.ring) o.castShadow = !ghost; });
  (d.ring.material as THREE.MeshBasicMaterial).opacity = ghost ? 0.3 : 0.8;
}

export function disposeDoll(d: Doll) {
  scene.remove(d.root);
  d.root.traverse(o => { const m = o as THREE.Mesh; if (m.isMesh && !m.geometry.userData.shared) m.geometry.dispose(); });
}
