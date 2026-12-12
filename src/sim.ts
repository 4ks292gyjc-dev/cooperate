// Deterministic simulation: no Three.js, no Math.random, no trig. Same inputs => same result on every device.
import data from './rooms.json' with { type: 'json' };

export const TICK_HZ = 60;
export const DT = 1 / TICK_HZ;
/** buffers are this long; each room's turn is `loopTicks(room)` */
export const MAX_LOOP_TICKS = 60 * TICK_HZ;
type BoxDef = { id: string; c: number[]; s: number[]; invisible?: boolean };
export type RoomDef = {
  id: string; name: string; event?: string; seconds: number; size: number[]; spawn: number[];
  /** how many people (live + ghosts) the room takes */
  need: number;
  cam: { pos: number[]; target: number[] };
  solids: BoxDef[]; levers: BoxDef[]; exit: BoxDef;
  /** weighted: only a crate is heavy enough to press it */
  plates: (BoxDef & { weighted?: boolean })[];
  /** pushable furniture; heavy = how many must push the same way at once */
  crates: (BoxDef & { heavy?: number; style: string })[];
  doors: (BoxDef & { by: string[]; all?: boolean; latch?: boolean; style: string; hinge?: number[] })[];
  lifts: (BoxDef & { rise: number; speed: number; by: string[]; all?: boolean })[];
};
export const ROOMS = data.rooms as RoomDef[];
export const loopTicks = (r: RoomDef) => r.seconds * TICK_HZ;

/** Who plays each loop of a room: whoever has played least goes first, ties broken by a per-game shuffle.
 *  Pure, so every client derives the same order from the same action log. */
export function turnOrder(players: number, played: number[], seed: number, room: number): number[] {
  const mix = (p: number) => { let h = Math.imul(seed ^ Math.imul(room + 1, 0x9e3779b1) ^ Math.imul(p + 1, 0x85ebca6b), 0xc2b2ae35); h ^= h >>> 15; return Math.imul(h, 0x27d4eb2f) >>> 0; };
  return Array.from({ length: players }, (_, p) => p).sort((a, b) => (played[a] ?? 0) - (played[b] ?? 0) || mix(a) - mix(b));
}

export const IN_UP = 1, IN_DOWN = 2, IN_LEFT = 4, IN_RIGHT = 8, IN_JUMP = 16;

const SPEED = 4.5;
const GRAVITY = 25;
const JUMP_V = 8.7; // ~1.5m: the floor can't reach 2.2m ledges, the top of a crate can
const PUSH = 2.0, PUSH_HEAVY = 1.2;
export const HALF_W = 0.3, HEIGHT = 1.0;

type Box = { minX: number; minY: number; minZ: number; maxX: number; maxY: number; maxZ: number };
const toBox = (b: { c: number[]; s: number[] }, dy = 0): Box => ({
  minX: b.c[0] - b.s[0] / 2, maxX: b.c[0] + b.s[0] / 2,
  minY: b.c[1] - b.s[1] / 2 + dy, maxY: b.c[1] + b.s[1] / 2 + dy,
  minZ: b.c[2] - b.s[2] / 2, maxZ: b.c[2] + b.s[2] / 2,
});
const EPS = 1e-6; // touching faces don't count as overlap (float rounding would otherwise push actors through walls)
const overlap = (a: Box, b: Box) =>
  a.minX < b.maxX - EPS && a.maxX > b.minX + EPS && a.minY < b.maxY - EPS && a.maxY > b.minY + EPS && a.minZ < b.maxZ - EPS && a.maxZ > b.minZ + EPS;

export type Crate = { x: number; y: number; z: number; vy: number }; // x,z centre, y bottom
export type Actor = { x: number; y: number; z: number; vy: number; grounded: boolean; facing: number; out: boolean };

export type World = {
  room: RoomDef;
  tick: number;
  actors: Actor[];              // index order = loop order; the live player is always last
  on: Record<string, boolean>;  // trigger states (plates held, levers pulled)
  open: Record<string, boolean>;
  latched: Record<string, boolean>;
  lift: Record<string, number>; // current rise of each lift
  crates: Crate[];              // same order as room.crates
  cleared: boolean;
};

const actorBox = (a: Actor): Box => ({
  minX: a.x - HALF_W, maxX: a.x + HALF_W, minY: a.y, maxY: a.y + HEIGHT, minZ: a.z - HALF_W, maxZ: a.z + HALF_W,
});

export function newWorld(room: RoomDef, actorCount: number): World {
  const sp = room.spawn;
  return {
    room, tick: 0, cleared: false, on: {}, open: {}, latched: {},
    lift: Object.fromEntries(room.lifts.map(l => [l.id, 0])),
    crates: room.crates.map(c => ({ x: c.c[0], y: c.c[1] - c.s[1] / 2, z: c.c[2], vy: 0 })),
    // each loop starts a step beside the last, so ghosts don't stand inside each other (by index only: replays stay exact)
    actors: Array.from({ length: actorCount }, (_, i) => ({ x: sp[0] + (i % 2) * 0.75, y: sp[1], z: sp[2] + (i >> 1) * 0.75, vy: 0, grounded: true, facing: 8, out: false })),
  };
}

function stepActor(a: Actor, input: number, solids: Box[]) {
  let dx = ((input & IN_RIGHT) ? 1 : 0) - ((input & IN_LEFT) ? 1 : 0);
  let dz = ((input & IN_DOWN) ? 1 : 0) - ((input & IN_UP) ? 1 : 0);
  if (dx && dz) { dx *= Math.SQRT1_2; dz *= Math.SQRT1_2; }
  if (dx || dz) a.facing = (dx > 0 ? 1 : dx < 0 ? 3 : 0) + (dz < 0 ? 4 : dz > 0 ? 8 : 0);

  if ((input & IN_JUMP) && a.grounded) { a.vy = JUMP_V; a.grounded = false; }
  a.vy -= GRAVITY * DT;

  // X then Z then Y, each resolved against solids
  a.x += dx * SPEED * DT;
  if (dx) for (const s of solids) if (overlap(actorBox(a), s)) a.x = dx > 0 ? s.minX - HALF_W : s.maxX + HALF_W;
  a.z += dz * SPEED * DT;
  if (dz) for (const s of solids) if (overlap(actorBox(a), s)) a.z = dz > 0 ? s.minZ - HALF_W : s.maxZ + HALF_W;

  a.y += a.vy * DT;
  a.grounded = false;
  for (const s of solids) {
    if (!overlap(actorBox(a), s)) continue;
    if (a.vy <= 0) { a.y = s.maxY; a.grounded = true; } else a.y = s.minY - HEIGHT;
    a.vy = 0;
  }
}

// trigger ids: 'Plate_A' held, '!Plate_A' not held, '@12-18' between 12 and 18 seconds, '~3' every other 3 seconds (off first)
const isOn = (w: World, id: string): boolean => {
  if (id[0] === '!') return !isOn(w, id.slice(1));
  if (id[0] === '@') { const [a, b] = id.slice(1).split('-').map(Number); return w.tick >= a * TICK_HZ && w.tick < b * TICK_HZ; }
  if (id[0] === '~') return Math.floor(w.tick / (Number(id.slice(1)) * TICK_HZ)) % 2 === 1;
  return !!w.on[id];
};
const triggered = (w: World, by: string[], all?: boolean) =>
  by.length > 0 && (all ? by.every(id => isOn(w, id)) : by.some(id => isOn(w, id)));

/** Advance one tick. inputs[i] = input bits of actor i this tick. */
export function step(w: World, inputs: number[]) {
  if (w.cleared) return;
  const r = w.room;
  const present = w.actors.filter(a => !a.out);

  const crateBoxes = () => w.crates.map((c, i) => crateBox(c, r.crates[i].s));
  // triggers: plates are held while someone (or a crate) is on them, levers latch once touched
  for (const p of r.plates) {
    const b = toBox(p); b.maxY += 0.1;
    w.on[p.id] = (!p.weighted && present.some(a => overlap(actorBox(a), b))) || crateBoxes().some(c => overlap(c, b));
  }
  for (const l of r.levers) if (!w.on[l.id]) w.on[l.id] = present.some(a => overlap(actorBox(a), toBox(l)));
  for (const d of r.doors) {
    const t = triggered(w, d.by, d.all);
    if (t && d.latch) w.latched[d.id] = true;
    w.open[d.id] = d.by.length === 0 || t || !!w.latched[d.id];
  }

  // lifts move first and carry whoever stands on them
  for (const l of r.lifts) {
    const target = triggered(w, l.by, l.all) ? l.rise : 0;
    const prev = w.lift[l.id];
    const next = prev < target ? Math.min(target, prev + l.speed * DT) : Math.max(target, prev - l.speed * DT);
    const top = toBox(l, prev);
    const rides = (o: { y: number }, b: Box) => Math.abs(o.y - top.maxY) < 0.02 && b.minX < top.maxX && b.maxX > top.minX && b.minZ < top.maxZ && b.maxZ > top.minZ;
    for (const a of present) if (rides(a, actorBox(a))) a.y += next - prev;
    w.crates.forEach((c, i) => { if (rides(c, crateBox(c, r.crates[i].s))) c.y += next - prev; });
    w.lift[l.id] = next;
  }

  const fixed = [
    ...r.solids.map(b => toBox(b)),
    ...r.doors.filter(d => !w.open[d.id]).map(d => toBox(d)),
    ...r.lifts.map(l => toBox(l, w.lift[l.id])),
  ];
  stepCrates(w, inputs, fixed);
  const solids = [...fixed, ...crateBoxes()];
  w.actors.forEach((a, i) => {
    if (a.out) return;
    stepActor(a, inputs[i] ?? 0, solids);
    if (a.y < -5) Object.assign(a, { x: r.spawn[0], y: r.spawn[1], z: r.spawn[2], vy: 0 }); // safety net
  });

  const exit = toBox(r.exit);
  for (const a of present) if (overlap(actorBox(a), exit)) a.out = true;
  w.cleared = w.actors.some(a => a.out);
  w.tick++;
}

const crateBox = (c: Crate, s: number[]): Box => ({
  minX: c.x - s[0] / 2, maxX: c.x + s[0] / 2, minY: c.y, maxY: c.y + s[1], minZ: c.z - s[2] / 2, maxZ: c.z + s[2] / 2,
});

/** Crates slide while enough actors walk into one face of them (one, or two for heavy ones), then fall under gravity. */
function stepCrates(w: World, inputs: number[], fixed: Box[]) {
  const r = w.room;
  w.crates.forEach((c, ci) => {
    const def = r.crates[ci];
    const others = () => [...fixed, ...w.crates.flatMap((o, j) => (j === ci ? [] : [crateBox(o, r.crates[j].s)]))];
    for (const axis of ['x', 'z'] as const) {
      for (const sign of [1, -1]) {
        const b = crateBox(c, def.s);
        let n = 0;
        w.actors.forEach((a, i) => {
          if (a.out) return;
          const inp = inputs[i] ?? 0;
          const wants = axis === 'x' ? (sign > 0 ? inp & IN_RIGHT : inp & IN_LEFT) : (sign > 0 ? inp & IN_DOWN : inp & IN_UP);
          if (!wants || a.y >= b.maxY - 0.2 || a.y + HEIGHT <= b.minY + 0.1) return; // standing on top, or below it
          const ab = actorBox(a);
          const flush = axis === 'x'
            ? Math.abs(sign > 0 ? ab.maxX - b.minX : b.maxX - ab.minX) < 0.05 && ab.maxZ > b.minZ + 0.1 && ab.minZ < b.maxZ - 0.1
            : Math.abs(sign > 0 ? ab.maxZ - b.minZ : b.maxZ - ab.minZ) < 0.05 && ab.maxX > b.minX + 0.1 && ab.minX < b.maxX - 0.1;
          if (flush) n++;
        });
        if (n < (def.heavy ?? 1)) continue;
        c[axis] += sign * (def.heavy ? PUSH_HEAVY : PUSH) * DT;
        for (const s of others()) {
          const nb = crateBox(c, def.s);
          if (!overlap(nb, s)) continue;
          if (axis === 'x') c.x = sign > 0 ? s.minX - def.s[0] / 2 : s.maxX + def.s[0] / 2;
          else c.z = sign > 0 ? s.minZ - def.s[2] / 2 : s.maxZ + def.s[2] / 2;
        }
      }
    }
    c.vy -= GRAVITY * DT;
    c.y += c.vy * DT;
    for (const s of others()) {
      if (!overlap(crateBox(c, def.s), s)) continue;
      if (c.vy <= 0) c.y = s.maxY; else c.y = s.minY - def.s[1];
      c.vy = 0;
    }
  });
}
