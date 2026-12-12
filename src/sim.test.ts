// Self-check: every room is solvable with 2 players, not with 1, and replays are exact. Run: npm test
import assert from 'node:assert/strict';
import { newWorld, step, turnOrder, ROOMS, loopTicks, IN_UP, IN_DOWN, IN_LEFT, IN_RIGHT, IN_JUMP, type Actor, type World } from './sim.ts';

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
// keep walking into a crate until it has moved far enough
const push = (bits: number, done: (w: World) => boolean): Cmd => (_a, w) => (done(w) ? null : bits);
const crate = (w: World, i = 0) => w.crates[i];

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
  const rec = new Uint8Array(loopTicks(room));
  for (let t = 0; t < loopTicks(room) && !w.cleared; t++) {
    rec[t] = b(w.actors[n - 1], w);
    step(w, [...recordings.map(r => r[t]), rec[t]]);
  }
  return { w, rec };
}

const solutions: Record<string, Cmd[][]> = {
  foyer: [[go(-4.8, -1.8), hold], [until(120), go(0, -3), go(0, -6.5)]],
  corridor: [[go(-9, -1.6), until(400), go(-9, 1.5), hold], [until(60), go(2, 0), until(430), go(11.5, 0)]],
  // one holds the hearthstone; the other rolls the book trolley under the balcony, climbs and walks through the shelf
  library: [[go(-4.2, 0.5), go(-5.25, -0.45), hold],
    [go(-2.35, -1.5), push(IN_RIGHT, w => crate(w).x >= 2.5), climb(2.5, -1.5, 0.9), climb(2.5, -3.0, 2.2), go(6, -3.5), go(8.3, -3.5)]],
  // lever and alcove plate, the drain grate, and a rider
  basement: [[go(6.5, 3.1), go(-4.75, -0.5), go(-4.75, -3.0), hold], [go(-0.7, -0.3), hold],
    [go(5.5, -3.6), waitFor(a => a.y > 2.79), go(5.5, -5.8)]],
  dining: [[until(330), go(-6, -2.2), go(-1.1, -3.7), hold],
    [go(5, 2.5), go(5, -2.8), go(7.1, -2.8), waitFor(a => a.y > 2.39), go(9.2, -2.8)]],
  conservatory: [[go(-2, 2.3), push(IN_UP, w => crate(w).z <= -2.5), climb(-2, -2.55, 0.9), climb(-2, -4, 2.1), go(-2, -4), hold],
    [waitFor((_a, w) => !!w.open.Door_Exit), go(4, -2.5), go(4, -6.4)]],
  attic: [[go(-4.5, -0.5), go(-5.6, -1.1), hold],
    [go(-4.5, -1.8), go(-6.65, -1.8), go(-6.65, -2.55), push(IN_RIGHT, w => crate(w).x >= 0), climb(0, -2.55, 0.7), climb(0, -3.9, 2.1),
      waitFor((_a, w) => !!w.latched.Door_Exit), go(1.6, -3.9), go(6.5, 1.8), go(8.2, 1.8)]],
  // two ride the music up to the stage stars, the third holds the floor star; then rides up and out
  ballroom: [[go(0, -2), go(0, -4), waitFor(a => a.y > 2.39), go(2.5, -4), hold],
    [go(0, -2), go(0, -4), waitFor(a => a.y > 2.39), go(-2.5, -4), hold],
    [go(6.5, 2.5), waitFor((_a, w) => !!w.latched.Door_Exit), go(0, -2), go(0, -4), waitFor(a => a.y > 2.39), go(0, -6.4)]],
  // the counterweight only moves with three on it: two ghosts lean on it, the third joins and then holds the floor plate;
  // the fourth rolls the parts crate to the landing and leaves while the bell strikes
  clocktower: [[go(-1.6, 3.2), go(-1.6, 2.0), go(-2.2, 2.0), () => IN_LEFT], [go(-1.6, 3.2), go(-1.6, 2.0), go(-2.2, 2.0), () => IN_LEFT],
    [go(-1.6, 3.2), go(-1.6, 2.0), go(-2.2, 2.0), push(IN_LEFT, w => crate(w).x <= -6.45), go(5, 3), hold],
    [go(0.2, 3.5), go(0.2, -2.55), push(IN_RIGHT, w => crate(w, 1).x >= 3.5),
      climb(3.55, -2.55, 0.9), climb(4.8, -2.55, 2.0), go(5.4, -3.2), waitFor((_a, w) => w.tick >= 20 * 60), go(8.2, -3.2)]],
  // four switches: three ghosts on the floor, the last climbs the cart to the platform
  lab: [[go(5, 2.5), hold], [go(-5.1, -1.7), hold], [go(3.5, 1.5), go(3.5, -1.5), hold],
    [go(-3, 1.2), push(IN_UP, w => crate(w).z <= -2.1), climb(-3, -2.15, 0.9), climb(-3, -3.5, 2.2), go(-3, -3.8),
      waitFor((_a, w) => !!w.latched.Door_Exit), go(-3, -1.5), go(5.7, -4.5), go(5.7, -6.5)]],
};

// the old one-trick answer must no longer work: the ballroom needs both stars at once
const tooEasy: Record<string, [Cmd[], Cmd[]]> = {
  ballroom: [[go(0, -2), go(0, -4), waitFor(a => a.y > 2.39), go(2.5, -4), hold],
    [go(6.5, 2.5), waitFor((_a, w) => !!w.latched.Door_Exit), go(0, -2), go(0, -4), waitFor(a => a.y > 2.39), go(0, -6.4)]],
};
// a lone player with the crate must still fail: the crate can't be in two places, and the counterweight needs two
const soloCrate: Record<string, Cmd[]> = {
  library: [go(-2.35, -1.5), push(IN_RIGHT, w => crate(w).x >= 2.5), climb(2.5, -1.5, 0.9), climb(2.5, -3.0, 2.2), go(6, -3.5), go(8.3, -3.5)],
  conservatory: [go(-2, 2.3), push(IN_UP, w => crate(w).z <= -2.5), climb(-2, -2.55, 0.9), climb(-2, -4, 2.1), go(-2, -4), go(-2, -2.0), go(4, -2.5), go(4, -6.4)],
  attic: [go(-4.5, -1.8), go(-6.65, -1.8), go(-6.65, -2.55), push(IN_RIGHT, w => crate(w).x >= 0), climb(0, -2.55, 0.7), climb(0, -3.9, 2.1), go(0, -3.9), until(600), go(1.6, -3.9), go(6.5, 1.8), go(8.2, 1.8)],
  clocktower: [go(-1.6, 3.2), go(-1.6, 2.0), go(-2.2, 2.0), push(IN_LEFT, w => w.tick > 300), go(0.2, -2.55), push(IN_RIGHT, w => crate(w, 1).x >= 3.5), climb(3.55, -2.55, 0.9), climb(4.8, -2.55, 2.0), go(5.4, -3.2), waitFor((_a, w) => w.tick >= 20 * 60), go(8.2, -3.2)],
  lab: [go(-3, 1.2), push(IN_UP, w => crate(w).z <= -2.1), climb(-3, -2.15, 0.9), climb(-3, -3.5, 2.2), go(-3, -3.8), until(600), go(-3, -1.5), go(5.7, -4.5), go(5.7, -6.5)],
};
for (const [id, cmds] of Object.entries(soloCrate)) {
  const room = ROOMS.find(r => r.id === id)!;
  // track the highest point reached, so a bot that just got stuck can't pass this check
  let top = 0; const b = bot(cmds);
  const run = play(room, [], (a, w) => { top = Math.max(top, a.y); return b(a, w); });
  assert.equal(run.w.cleared, false, `${id}: one player with the crate must not clear`);
  assert.ok(top > 1.9, `${id}: the lone player should still reach the high ledge (got ${top.toFixed(2)})`);
}
for (const [id, [e1, e2]] of Object.entries(tooEasy)) {
  const room = ROOMS.find(r => r.id === id)!;
  const l1 = play(room, [], bot(e1));
  assert.equal(play(room, [l1.rec], bot(e2)).w.cleared, false, `${id}: the old easy answer still works`);
}

for (const room of ROOMS) {
  // nobody starts inside furniture, whichever loop they are
  const start = newWorld(room, 4);
  step(start, [0, 0, 0, 0]);
  for (const [i, a] of start.actors.entries()) assert.ok(Math.abs(a.y) < 0.02 && a.grounded, `${room.id}: spawn ${i} is blocked (${a.x}, ${a.y}, ${a.z})`);

  const sol = solutions[room.id];
  assert.equal(sol.length, room.need, `${room.id}: the solution should use exactly ${room.need} people`);
  const recs: Uint8Array[] = [];
  let last = play(room, [], bot(sol[0]));
  for (const [i, cmds] of sol.entries()) {
    last = play(room, recs, bot(cmds));
    if (i < sol.length - 1) assert.equal(last.w.cleared, false, `${room.id}: ${i + 1} of ${room.need} people must not clear`);
    recs.push(last.rec);
  }
  assert.ok(last.w.cleared, `${room.id}: ${room.need} loops should clear (at ${JSON.stringify(last.w.actors.map(a => [a.x.toFixed(2), a.y.toFixed(2), a.z.toFixed(2)]))})`);
  // a lone player rushing straight for the exit must fail
  const rush = play(room, [], bot([go(room.exit.c[0], room.exit.c[2] + (room.exit.c[2] < -3 ? 1.5 : 0)), go(room.exit.c[0], room.exit.c[2])]));
  assert.equal(rush.w.cleared, false, `${room.id}: rushing alone must fail`);

  // replay determinism
  const r = newWorld(room, recs.length);
  for (let t = 0; t < last.w.tick; t++) step(r, recs.map(x => x[t]));
  assert.deepEqual(r.actors, last.w.actors, `${room.id}: replay must match`);
  console.log(`ok ${room.id}: ${room.need} people, cleared at ${(last.w.tick / 60).toFixed(1)}s of ${room.seconds}s`);
}

// turn order: with 4 players and 2-person rooms, everyone gets the same number of turns, and the order isn't a fixed rotation
{
  const played = [0, 0, 0, 0]; const firsts: number[] = [];
  for (let room = 0; room < 8; room++) {
    const o = turnOrder(4, played, 12345, room);
    assert.deepEqual([...o].sort(), [0, 1, 2, 3], 'order is a permutation');
    firsts.push(o[0]); played[o[0]]++; played[o[1]]++;
  }
  assert.deepEqual(played, [4, 4, 4, 4], `turns should be shared evenly (${played})`);
  assert.deepEqual(turnOrder(3, [0, 0, 0], 7, 2), turnOrder(3, [0, 0, 0], 7, 2), 'same inputs, same order');
  console.log('ok turn order: even and shuffled', firsts.join(''));
}
