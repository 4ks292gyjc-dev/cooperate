// Deterministic simulation: no Three.js, no Math.random, no trig. Same inputs => same result on every device.
import data from './rooms.json' with { type: 'json' };

export const TICK_HZ = 60;
export const DT = 1 / TICK_HZ;
export const LOOP_TICKS = data.loopSeconds * TICK_HZ;
type BoxDef = { id: string; c: number[]; s: number[]; invisible?: boolean };
export type RoomDef = {
  id: string; name: string; subtitle: string; event?: string; size: number[]; spawn: number[];
  cam: { pos: number[]; target: number[] };
  solids: BoxDef[]; plates: BoxDef[]; levers: BoxDef[]; exit: BoxDef;
  doors: (BoxDef & { by: string[]; all?: boolean; latch?: boolean; style: string; hinge?: number[] })[];
  lifts: (BoxDef & { rise: number; speed: number; by: string[] })[];
};
export const ROOMS = data.rooms as RoomDef[];

export const IN_UP = 1, IN_DOWN = 2, IN_LEFT = 4, IN_RIGHT = 8, IN_JUMP = 16;

const SPEED = 4.5;
const GRAVITY = 25;
const JUMP_V = 8.7; // ~1.5m: the floor can't reach 2.2m ledges, a ghost's head can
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

export type Actor = { x: number; y: number; z: number; vy: number; grounded: boolean; facing: number; out: boolean };

export type World = {
  room: RoomDef;
  tick: number;
  actors: Actor[];              // index order = loop order; the live player is always last
  on: Record<string, boolean>;  // trigger states (plates held, levers pulled)
  open: Record<string, boolean>;
  latched: Record<string, boolean>;
  lift: Record<string, number>; // current rise of each lift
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
    actors: Array.from({ length: actorCount }, () => ({ x: sp[0], y: sp[1], z: sp[2], vy: 0, grounded: true, facing: 8, out: false })),
  };
}

function stepActor(a: Actor, input: number, solids: Box[], heads: Box[]) {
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

  const prevY = a.y;
  a.y += a.vy * DT;
  a.grounded = false;
  for (const s of solids) {
    if (!overlap(actorBox(a), s)) continue;
    if (a.vy <= 0) { a.y = s.maxY; a.grounded = true; } else a.y = s.minY - HEIGHT;
    a.vy = 0;
  }
  // earlier players' heads are one-way platforms: only landable from above
  if (a.vy <= 0) for (const h of heads) {
    if (overlap(actorBox(a), h) && prevY >= h.maxY - 1e-6) { a.y = h.maxY; a.vy = 0; a.grounded = true; }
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

  // triggers: plates are held while someone stands on them, levers latch once touched
  for (const p of r.plates) { const b = toBox(p); b.maxY += 0.1; w.on[p.id] = present.some(a => overlap(actorBox(a), b)); }
  for (const l of r.levers) if (!w.on[l.id]) w.on[l.id] = present.some(a => overlap(actorBox(a), toBox(l)));
  for (const d of r.doors) {
    const t = triggered(w, d.by, d.all);
    if (t && d.latch) w.latched[d.id] = true;
    w.open[d.id] = d.by.length === 0 || t || !!w.latched[d.id];
  }

  // lifts move first and carry whoever stands on them
  for (const l of r.lifts) {
    const target = triggered(w, l.by) ? l.rise : 0;
    const prev = w.lift[l.id];
    const next = prev < target ? Math.min(target, prev + l.speed * DT) : Math.max(target, prev - l.speed * DT);
    const top = toBox(l, prev);
    for (const a of present) {
      const b = actorBox(a);
      if (Math.abs(a.y - top.maxY) < 0.02 && b.minX < top.maxX && b.maxX > top.minX && b.minZ < top.maxZ && b.maxZ > top.minZ) a.y += next - prev;
    }
    w.lift[l.id] = next;
  }

  const solids = [
    ...r.solids.map(b => toBox(b)),
    ...r.doors.filter(d => !w.open[d.id]).map(d => toBox(d)),
    ...r.lifts.map(l => toBox(l, w.lift[l.id])),
  ];
  w.actors.forEach((a, i) => {
    if (a.out) return;
    // actor i only stands on actors before it, so a recording never depends on players who came later
    const heads = w.actors.slice(0, i).filter(o => !o.out).map(o => { const b = actorBox(o); return { ...b, minY: b.maxY - 0.15 }; });
    stepActor(a, inputs[i] ?? 0, solids, heads);
    if (a.y < -5) Object.assign(a, { x: r.spawn[0], y: r.spawn[1], z: r.spawn[2], vy: 0 }); // safety net
  });

  const exit = toBox(r.exit);
  for (const a of present) if (overlap(actorBox(a), exit)) a.out = true;
  w.cleared = w.actors.some(a => a.out);
  w.tick++;
}
