// Self-check: every room is solvable with 2 players, not with 1, and replays are exact. Run: npm test
import assert from 'node:assert/strict';
import { newWorld, step, ROOMS, LOOP_TICKS, IN_UP, IN_DOWN, IN_LEFT, IN_RIGHT, IN_JUMP, type Actor, type World } from './sim.ts';

type Cmd = (a: Actor, w: World) => number | null; // input bits, or null when done
const steer = (a: Actor, x: number, z: number) => {
  let i = 0;
  if (x - a.x > 0.08) i |= IN_RIGHT; else if (a.x - x > 0.08) i |= IN_LEFT;
  if (z - a.z > 0.08) i |= IN_DOWN; else if (a.z - z > 0.08) i |= IN_UP;
  return i;
};
const go = (x: number, z: number): Cmd => a => (Math.abs(a.x - x) < 0.1 && Math.abs(a.z - z) < 0.1 ? null : steer(a, x, z));
const until = (tick: number): Cmd => (_a, w) => (w.tick >= tick ? null : 0);
const waitFor = (f: (a: Actor, w: World) => boolean): Cmd => (a, w) => (f(a, w) ? null : 0);
// jump toward (x,z) until standing at height >= y
const climb = (x: number, z: number, y: number): Cmd => a => (a.grounded && a.y >= y - 0.01 ? null : steer(a, x, z) | (a.grounded ? IN_JUMP : 0));
const hold: Cmd = () => 0;

function bot(cmds: Cmd[]) {
  let k = 0;
  return (a: Actor, w: World) => {
    while (k < cmds.length) { const i = cmds[k](a, w); if (i !== null) return i; k++; }
    return 0;
  };
}

function play(room: (typeof ROOMS)[number], recordings: Uint8Array[], b: (a: Actor, w: World) => number) {
  const n = recordings.length + 1;
  const w = newWorld(room, n);
  const rec = new Uint8Array(LOOP_TICKS);
  for (let t = 0; t < LOOP_TICKS && !w.cleared; t++) {
    rec[t] = b(w.actors[n - 1], w);
    step(w, [...recordings.map(r => r[t]), rec[t]]);
  }
  return { w, rec };
}

const solutions: Record<string, [Cmd[], Cmd[]]> = {
  foyer: [[go(-4.8, -1.8), hold], [until(120), go(0, -3), go(0, -6.5)]],
  corridor: [[go(-9, -1.6), until(400), go(-9, 1.5), hold], [until(60), go(2, 0), until(430), go(11.5, 0)]],
  library: [[go(2.5, -1.4), hold], [until(200), go(2.5, -1.0), climb(2.5, -1.4, 1.0), climb(2.5, -3.0, 2.2), go(6, -3.5), go(8.3, -3.5)]],
  basement: [[go(6.5, 3.1), go(-4.75, -0.5), go(-4.75, -3.0), hold],
    [go(5.5, -3.6), waitFor(a => a.y > 2.79), go(5.5, -5.8)]],
  dining: [[go(-4.1, 2.0), until(360), climb(-4.1, 0, 0.8), go(-4.1, 0), hold],
    [go(5, 2.5), go(5, -2.8), go(7.1, -2.8), waitFor(a => a.y > 2.39), go(9.2, -2.8)]],
  conservatory: [[go(-2, -2.5), until(420), go(4, -2.5), go(4, -6.4)],
    [go(-2, -1.6), climb(-2, -2.5, 1.0), climb(-2, -4, 2.1), go(-2, -4), hold]],
  attic: [[go(0, -2.7), hold],
    [until(90), go(0, -1.6), climb(0, -2.7, 1.0), climb(0, -3.9, 2.1), waitFor((_a, w) => !!w.latched.Door_Exit), go(1.6, -3.9), go(6.5, 1.8), go(8.2, 1.8)]],
  ballroom: [[go(6.5, 2.5), hold],
    [go(0, -4), waitFor(a => a.y > 2.39), go(0, -6.4)]],
  clocktower: [[go(-4, 2), hold],
    [go(0.4, -2.3), climb(1.5, -2.3, 0.5), climb(2.5, -2.3, 1.0), climb(3.5, -2.3, 1.5), climb(4.6, -2.3, 2.0), go(5.4, -3.2),
      waitFor((_a, w) => w.tick >= 12 * 60), go(8.2, -3.2)]],
  lab: [[go(-3, -2.2), until(300), go(-3, -1.2), go(5, 2.5), hold],
    [until(30), go(-3, -1.6), climb(-3, -2.2, 1.0), climb(-3, -3.5, 2.2), go(-3, -3.8),
      waitFor((_a, w) => !!w.latched.Door_Exit), go(-3, -1.5), go(5.7, -4.5), go(5.7, -6.5)]],
};

for (const room of ROOMS) {
  const [s1, s2] = solutions[room.id];
  const l1 = play(room, [], bot(s1));
  assert.equal(l1.w.cleared, false, `${room.id}: player 1 alone must not clear`);
  const l2 = play(room, [l1.rec], bot(s2));
  assert.ok(l2.w.cleared, `${room.id}: 2 loops should clear (at ${JSON.stringify(l2.w.actors.map(a => [a.x.toFixed(2), a.y.toFixed(2), a.z.toFixed(2)]))})`);

  // a lone player rushing straight for the exit must fail
  const rush = play(room, [], bot([go(room.exit.c[0], room.exit.c[2] + (room.exit.c[2] < -3 ? 1.5 : 0)), go(room.exit.c[0], room.exit.c[2])]));
  assert.equal(rush.w.cleared, false, `${room.id}: rushing alone must fail`);

  // replay determinism
  const r = newWorld(room, 2);
  for (let t = 0; t < l2.w.tick; t++) step(r, [l1.rec[t], l2.rec[t]]);
  assert.deepEqual(r.actors, l2.w.actors, `${room.id}: replay must match`);
  console.log(`ok ${room.id}: cleared on loop 2 at ${(l2.w.tick / 60).toFixed(1)}s`);
}
