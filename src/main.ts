import * as THREE from 'three';
import { renderer, camera, render, grade, bloom, BLOOM, scene } from './render.ts';
import { makeDoll, setGhost, disposeDoll, COLORS, type Doll } from './characters.ts';
import { loadRoom, animateRoom, disposeRoom, preload, type RoomView } from './room.ts';
import { newWorld, step, turnOrder, ROOMS, DT, MAX_LOOP_TICKS, loopTicks, IN_UP, IN_DOWN, IN_LEFT, IN_RIGHT, IN_JUMP, type World } from './sim.ts';
import { pollPad, padConnected } from './pad.ts';
import { touchBits, showTouch, isTouch } from './touch.ts';
import { connect, newCode, encodeInputs, decodeInputs, type Net, type NetEvents, type Member, type Action } from './net.ts';

const NAMES = ['플레이어 1', '플레이어 2', '플레이어 3', '플레이어 4'];
const hex = (c: number) => '#' + c.toString(16).padStart(6, '0');
const $ = (id: string) => document.getElementById(id)!;

// ---------------------------------------------------------------- input
const held = new Set<string>();
addEventListener('keydown', e => {
  if (['ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight', 'Space', 'Backspace', 'Enter'].includes(e.code)) e.preventDefault();
  if (!e.repeat) onKey(e.code);
  held.add(e.code);
});
addEventListener('keyup', e => held.delete(e.code));
addEventListener('blur', () => held.clear());
let padBits = 0, touchShown = false;
const readInput = () => padBits | touchBits() |
  ((held.has('KeyW') || held.has('ArrowUp')) ? IN_UP : 0) |
  ((held.has('KeyS') || held.has('ArrowDown')) ? IN_DOWN : 0) |
  ((held.has('KeyA') || held.has('ArrowLeft')) ? IN_LEFT : 0) |
  ((held.has('KeyD') || held.has('ArrowRight')) ? IN_RIGHT : 0) |
  (held.has('Space') ? IN_JUMP : 0);

// ---------------------------------------------------------------- game state
// Everything below `players`..`over` changes only through actions (see accept/mutate), so every client that
// applies the same action log ends up in the same state. The rest is presentation.
type Phase = 'menu' | 'lobby' | 'loading' | 'ready' | 'play' | 'watch' | 'sent' | 'outro' | 'failed' | 'ending';
let phase: Phase = 'menu';
let players = 2;
let roomIndex = 0;
let recordings: Uint8Array[] = [];
let startN = 0;          // turns started so far this game; names the live input stream
let turnOpen = false;
let over = false;
let seed = 0;
let played: number[] = []; // turns each player has had this game
let order: number[] = [];  // who plays each loop of this room
const stats = { loops: 0, ticks: 0 };

let live = new Uint8Array(MAX_LOOP_TICKS);
let world: World = newWorld(ROOMS[0], 1);
let dolls: Doll[] = [];
let view: RoomView | null = null;
let eventDone = new Set<string>();
const startRoom = Number(new URLSearchParams(location.search).get('room') ?? 0);

/** which player plays loop k in this room: reshuffled every room so nobody is always left waiting */
const playerOf = (k: number) => order[k % players];
/** loops this room allows: everyone once, or more when the room needs more people than are playing */
const maxLoops = () => Math.max(players, ROOMS[roomIndex]?.need ?? 2);
const reorder = () => { order = turnOrder(players, played, seed, roomIndex); };

// ---------------------------------------------------------------- online
let net: Net | null = null;
let mySeat = 0;
let members: Member[] = [];
let epoch = 0;
let applied = 0;          // log entries of this epoch already queued
const streams = new Map<string, { d: Uint8Array; len: number }>();
const turnTag = () => `${epoch}.${startN}`;
const mine = (k = recordings.length) => !net || playerOf(k) === mySeat;
let sentIn = 0, pendingIn: number[] = [];
let pendingEnd: Action | null = null; // re-sent after a reconnect until the server has it

const newSeed = () => Math.floor(Math.random() * 2 ** 31);
function act(a: Action) { if (net) net.act(a); else dispatch(a, -1); }

function accept(a: Action, from: number): boolean {
  const owner = from < 0 || from === playerOf(recordings.length);
  switch (a.t) {
    case 'begin': return true;
    case 'start': return !over && !turnOpen && a.n === startN && owner && recordings.length < maxLoops();
    case 'end': case 'abort': return turnOpen && a.n === startN - 1 && owner;
    case 'retry': return a.k === recordings.length && recordings.length > 0 && (!turnOpen || owner);
    case 'restart': return a.k === recordings.length && (!turnOpen || owner);
  }
  return false;
}

/** replays one finished turn; deterministic, so every client gets the same result */
function simulate(inputs: Uint8Array) {
  const w = newWorld(ROOMS[roomIndex], recordings.length + 1);
  while (w.tick < loopTicks(ROOMS[roomIndex]) && !w.cleared) step(w, [...recordings.map(r => r[w.tick]), inputs[w.tick]]);
  return w;
}

function mutate(a: Action): World | null {
  switch (a.t) {
    case 'begin':
      players = a.players as number; roomIndex = (a.room as number) ?? 0; recordings = [];
      startN = 0; turnOpen = false; over = false; stats.loops = 0; stats.ticks = 0;
      seed = (a.seed as number) ?? 0; played = Array(players).fill(0); reorder();
      return null;
    case 'start': startN++; turnOpen = true; return null;
    case 'abort': turnOpen = false; return null;
    case 'retry': recordings.pop(); turnOpen = false; return null;
    case 'restart': recordings = []; turnOpen = false; return null;
    case 'end': {
      const inputs = decodeInputs(a.inputs as string);
      const w = simulate(inputs);
      turnOpen = false; stats.loops++; played[playerOf(recordings.length)]++;
      if (w.cleared) { stats.ticks += w.tick; roomIndex++; recordings = []; over = roomIndex >= ROOMS.length; if (!over) reorder(); }
      else recordings.push(inputs);
      live = inputs;
      return w;
    }
  }
  return null;
}

// actions are applied strictly one after another; room transitions are awaited before the next one
const queue: { a: Action; from: number }[] = [];
let busy = false;
function dispatch(a: Action, from: number) { queue.push({ a, from }); if (!busy) void pump(); }
async function pump() {
  busy = true;
  while (queue.length) {
    const { a, from } = queue.shift()!;
    try { await apply(a, from); } catch (e) { console.error(e); }
  }
  busy = false;
}

async function apply(a: Action, from: number) {
  if (!accept(a, from)) return;
  const before = { room: roomIndex, k: recordings.length };
  const w = mutate(a);
  switch (a.t) {
    case 'begin': eventDone = new Set(); await enterRoom(roomIndex); break;
    case 'start': beginTurn(); break;
    case 'end': {
      pendingEnd = null;
      world = w!; // the turn's final frame, the same on every screen
      streams.delete(`${epoch}.${startN}`);
      if (roomIndex !== before.room) {
        phase = 'outro';
        if (over) { await ending(); break; }
        await new Promise(r => setTimeout(r, 1200)); // a beat on the escape before the next room
        await enterRoom(roomIndex);
      } else { rewindFx(); ready(); }
      break;
    }
    case 'abort': case 'retry': case 'restart': rewindFx(); ready(); break;
  }
}

/** a (re)joining player rebuilds the game from the log without playing every transition */
async function catchUp(log: { a: Action; from: number }[]) {
  queue.length = 0;
  for (const { a, from } of log) if (accept(a, from)) mutate(a);
  applied = log.length;
  hidePanel();
  if (over) { await ending(); return; }
  eventDone = new Set();
  await enterRoom(roomIndex);
  if (turnOpen) {
    // my own half-played turn died with the old page: drop it; someone else's we just watch
    if (mine()) act({ t: 'abort', n: startN - 1 }); else beginTurn();
  }
}

const netEvents: NetEvents = {
  hello(h) {
    mySeat = h.seat; members = h.members;
    if (!h.started) { epoch = h.epoch; applied = 0; queue.length = 0; lobby(); return; }
    if (h.epoch !== epoch) { epoch = h.epoch; void catchUp(h.log); return; }
    for (let i = applied; i < h.log.length; i++) dispatch(h.log[i].a, h.log[i].from);
    applied = Math.max(applied, h.log.length);
    if (pendingEnd) net?.act(pendingEnd); // a duplicate is harmless: accept() drops it
  },
  members(m) { members = m; if (phase === 'lobby') lobby(); else renderTurns(); },
  seat(s) { mySeat = s; if (phase === 'lobby') lobby(); },
  act(ep, i, a, from) {
    if (ep !== epoch || i > applied) { net?.resync(); return; } // missed something: rejoin and get the log
    if (i < applied) return;
    applied++;
    dispatch(a, from);
  },
  input(tag, at, d) {
    let s = streams.get(tag);
    if (!s) { streams.set(tag, s = { d: new Uint8Array(MAX_LOOP_TICKS), len: 0 }); if (streams.size > 4) streams.delete(streams.keys().next().value!); }
    for (let i = 0; i < d.length && at + i < MAX_LOOP_TICKS; i++) s.d[at + i] = d[i];
    if (at <= s.len) s.len = Math.max(s.len, Math.min(MAX_LOOP_TICKS, at + d.length));
  },
  status(st, why) {
    const el = $('net-status');
    if (why === 'started' || why === 'full') {
      leave();
      showPanel('온라인', why === 'full' ? '방이 꽉 찼어요' : '이미 시작한 방이에요', '다른 방 코드로 참가하거나 새 방을 만들어 주세요.', [['처음으로', menu]]);
      return;
    }
    el.hidden = st === 'open';
    el.textContent = st === 'connecting' ? '서버에 연결하는 중…' : '연결이 끊겼어요. 다시 연결하는 중…';
  },
};

function joinRoom(code: string) {
  leave();
  history.replaceState(null, '', `?code=${code}`);
  epoch = 0; applied = 0;
  net = connect(code, netEvents);
  showPanel('온라인', '연결하는 중…', `방 코드 ${code}`, []);
}
function leave() {
  net?.close(); net = null;
  $('net-status').hidden = true;
  history.replaceState(null, '', location.pathname + (startRoom ? `?room=${startRoom}` : ''));
}

// ---------------------------------------------------------------- ui
const panel = $('panel'), hud = $('hud'), turns = $('turns'), skipBtn = $('skip') as HTMLButtonElement;
function showPanel(kicker: string, title: string, text: string, buttons: [string, () => void][], extra?: HTMLElement) {
  panel.hidden = false;
  panel.classList.remove('title');
  $('panel-kicker').textContent = kicker;
  $('panel-title').textContent = title;
  $('panel-title').style.color = '';
  $('panel-text').textContent = text;
  $('panel-extra').replaceChildren(...(extra ? [extra] : []));
  $('panel-buttons').replaceChildren(...buttons.map(([label, fn], i) => {
    const b = document.createElement('button');
    if (i === 0) b.className = 'primary';
    b.textContent = label;
    b.onclick = () => { b.blur(); fn(); };
    return b;
  }));
  ($('panel-buttons').firstElementChild as HTMLButtonElement | null)?.focus();
  renderKeys();
}

/** controls legend for whatever the player is holding */
function renderKeys() {
  const rows: [string, string][] = padConnected
    ? [['왼쪽 스틱', '이동'], ['A', '점프'], ['Y', '차례 넘기기'], ['십자키 + A', '메뉴 고르기']]
    : isTouch
      ? [['화면 왼쪽을 끌기', '이동'], ['점프 버튼', '점프'], ['오른쪽 위 버튼', '차례 넘기기']]
      : [['WASD', '이동'], ['Space', '점프'], ['Enter', '차례 넘기기'], ['R', '방 다시'], ['Backspace', '직전 차례 다시']];
  $('keys').replaceChildren(...rows.map(([k, what]) => {
    const d = document.createElement('div');
    d.innerHTML = `<dt><kbd></kbd></dt><dd></dd>`;
    d.querySelector('kbd')!.textContent = k; d.querySelector('dd')!.textContent = what;
    return d;
  }));
  $('skip-key').textContent = padConnected ? 'Y' : 'Enter';
}
addEventListener('padchange', renderKeys);
const hidePanel = () => { panel.hidden = true; };

function titleCard(title: string) {
  const c = $('card');
  c.hidden = true; void c.offsetWidth; c.hidden = false;
  $('card-title').textContent = title;
}

const seatName = (p: number) => NAMES[p] + (net && p === mySeat ? ' (나)' : '');
function renderTurns() {
  const k = recordings.length;
  turns.replaceChildren(...Array.from({ length: maxLoops() }, (_, i) => {
    const p = playerOf(i);
    const el = document.createElement('div');
    const off = net && members.find(m => m.seat === p)?.online === false;
    el.className = 'turn' + (i === k && phase !== 'failed' ? ' now' : i < k ? ' done' : '') + (off ? ' off' : '');
    el.style.setProperty('--c', hex(COLORS[p]));
    el.innerHTML = `<i>${p + 1}</i><span>${i < k ? '유령' : seatName(p) + (off ? ' · 연결 끊김' : '')}</span>`;
    return el;
  }));
}

const ticksG = $('ticks');
for (let i = 0; i < 12; i++) {
  const a = (i / 12) * Math.PI * 2, l = document.createElementNS('http://www.w3.org/2000/svg', 'line');
  const r1 = i % 3 ? 49 : 45;
  l.setAttribute('x1', String(60 + Math.cos(a) * r1)); l.setAttribute('y1', String(60 + Math.sin(a) * r1));
  l.setAttribute('x2', String(60 + Math.cos(a) * 52)); l.setAttribute('y2', String(60 + Math.sin(a) * 52));
  ticksG.appendChild(l);
}
function renderClock(left: number) {
  // hand at angle `gone` (clockwise from 12); the wedge still to go runs from the hand on to 12
  const gone = (1 - left) * Math.PI * 2, R = 50;
  const hx = 60 + Math.sin(gone) * R, hy = 60 - Math.cos(gone) * R;
  $('clock-sweep').setAttribute('d', left <= 0 ? '' : left >= 1 ? `M60 10 A${R} ${R} 0 1 1 59.99 10 Z` :
    `M60 60 L${hx.toFixed(2)} ${hy.toFixed(2)} A${R} ${R} 0 ${left > 0.5 ? 1 : 0} 1 60 10 Z`);
  const hand = $('clock-hand');
  hand.setAttribute('x2', String(60 + Math.sin(gone) * 46)); hand.setAttribute('y2', String(60 - Math.cos(gone) * 46));
  $('time').textContent = String(Math.ceil(left * loopTicks(ROOMS[roomIndex]) * DT));
  $('clock').classList.toggle('low', left < 0.2);
}

skipBtn.onclick = () => { skipBtn.blur(); skipTurn(); };

// ---------------------------------------------------------------- effects
type Tween = { t: number; dur: number; fn: (k: number) => void; done?: () => void };
const tweens: Tween[] = [];
const tween = (dur: number, fn: (k: number) => void) => new Promise<void>(res => tweens.push({ t: 0, dur, fn, done: res }));
const rewindFx = () => tween(0.9, k => { grade.uniforms.glitch.value = 1 - k; });
const fade = (to: number, dur = 0.6) => { const from = grade.uniforms.dark.value; return tween(dur, k => { grade.uniforms.dark.value = from + (to - from) * k; }); };

async function runEvent(kind: string) {
  if (!view || eventDone.has(kind)) return;
  eventDone.add(kind);
  if (kind === 'blackout') {
    // the bulbs stutter, then die; everyone lights a lantern
    await tween(1.6, k => { if (view) view.dim = Math.random() < 0.5 - k * 0.3 ? 0.05 : 1 - k * 0.5; });
    grade.uniforms.flash.value = 0;
    await tween(0.5, k => { if (view) view.dim = 0.5 * (1 - k) + 0.3; });
  } else if (kind === 'storm') {
    // the first lightning of the night: a white flash, a beat, the thunder
    grade.uniforms.flashColor.value.set(0.8, 0.88, 1);
    await tween(0.12, k => { grade.uniforms.flash.value = k * 0.7; });
    await tween(0.9, k => { grade.uniforms.flash.value = 0.7 * (1 - k); });
    if (view) view.shake = 0.25;
  } else if (kind === 'waltz') {
    // the lights come up one by one and the old guests start to dance
    if (view) view.dim = 0.08;
    await tween(2.4, k => { if (view) { view.dim = 0.08 + Math.floor(k * 6) / 6 * 0.92; view.ghosts = k; } });
  } else if (kind === 'bells') {
    grade.uniforms.flashColor.value.set(1, 0.85, 0.6);
    for (let i = 0; i < 3; i++) {
      if (view) view.shake = 0.2;
      await tween(0.2, k => { grade.uniforms.flash.value = k * 0.18; bloom.strength = BLOOM + k * 0.5; });
      await tween(0.7, k => { grade.uniforms.flash.value = 0.18 * (1 - k); bloom.strength = BLOOM + 0.5 * (1 - k); });
    }
  } else if (kind === 'surge') {
    grade.uniforms.flashColor.value.set(0.75, 0.88, 1);
    await tween(0.25, k => { grade.uniforms.flash.value = k * 0.9; bloom.strength = BLOOM + k * 1.2; });
    await tween(1.2, k => { grade.uniforms.flash.value = 0.9 * (1 - k); bloom.strength = BLOOM + 1.2 * (1 - k); if (view) view.dim = 1.6 - k * 0.6; });
  }
}

// ---------------------------------------------------------------- screens
function resetWorld() {
  for (const d of dolls) disposeDoll(d);
  const k = recordings.length;
  world = newWorld(ROOMS[roomIndex], k + 1);
  prevSnap = null;
  dolls = world.actors.map((_, i) => makeDoll(playerOf(i)));
  dolls.forEach((d, i) => setGhost(d, i < k, COLORS[playerOf(i)]));
  live = new Uint8Array(MAX_LOOP_TICKS);
  renderTurns();
}

function menu() {
  leave();
  phase = 'menu';
  hud.hidden = true; turns.hidden = true;
  showPanel('2~4명 협동', '30초 전의 나',
    '해가 막 진 저택에서 같은 시간이 되풀이됩니다. 한 명씩 차례로 움직이고, 앞사람은 유령이 되어 자기 차례를 그대로 반복해요. 유령을 발판 삼고 문을 붙잡게 해서 저택을 빠져나가세요. 어려운 방일수록 차례가 길어집니다.',
    [['방 만들기', () => joinRoom(newCode())], ['코드로 참가', askCode], ['한 기기에서', localMenu]]);
  panel.classList.add('title');
}

function localMenu() {
  showPanel('한 기기에서', '몇 명이서 할까요?', '키보드나 패드 하나를 돌아가며 씁니다.',
    [...[2, 3, 4].map(n => [`${n}명`, () => act({ t: 'begin', players: n, room: startRoom, seed: newSeed() })] as [string, () => void]), ['뒤로', menu]]);
}

function askCode() {
  const input = document.createElement('input');
  input.maxLength = 4; input.placeholder = 'ABCD'; input.autocomplete = 'off'; input.spellcheck = false;
  const go = () => { const c = input.value.toUpperCase().replace(/[^A-Z]/g, ''); if (c.length === 4) joinRoom(c); else input.focus(); };
  input.onkeydown = e => { e.stopPropagation(); if (e.key === 'Enter') go(); };
  showPanel('온라인', '방 코드 입력', '친구가 알려 준 네 글자 코드를 넣어 주세요.', [['참가', go], ['뒤로', menu]], input);
  input.focus();
}

function lobby() {
  phase = 'lobby';
  hud.hidden = true; turns.hidden = true;
  const box = document.createElement('div');
  const code = document.createElement('p'); code.className = 'code'; code.textContent = net!.code;
  const list = document.createElement('div'); list.className = 'members';
  for (const m of members) {
    const row = document.createElement('div');
    row.className = 'member' + (m.online ? '' : ' off');
    row.style.setProperty('--c', hex(COLORS[m.seat]));
    row.innerHTML = `<i></i>${seatName(m.seat)}${m.online ? '' : ' · 연결 끊김'}`;
    list.appendChild(row);
  }
  box.append(code, list);
  const canStart = members.length >= 2 && members.every(m => m.online);
  const link = `${location.origin}${location.pathname}?code=${net!.code}`;
  showPanel('대기실', `${members.length}명 모였어요`,
    canStart ? '모두 모이면 아무나 시작을 눌러 주세요.' : '친구에게 코드나 링크를 보내 주세요. 2명부터 시작할 수 있어요.',
    [...(canStart ? [['시작', () => net?.act({ t: 'begin', room: startRoom, seed: newSeed() })] as [string, () => void]] : []),
      ['링크 복사', () => { void navigator.clipboard?.writeText(link); }], ['나가기', menu]], box);
}

async function enterRoom(i: number) {
  phase = 'loading';
  hidePanel();
  await fade(1, 0.6);
  const def = ROOMS[i];
  const next = await loadRoom(def);
  if (view) disposeRoom(view);
  view = next;
  view.group.visible = true;
  if (ROOMS[i + 1]) preload(ROOMS[i + 1].id);
  camBase.pos.set(...(def.cam.pos as [number, number, number]));
  camBase.target.set(...(def.cam.target as [number, number, number]));
  camera.position.copy(camBase.pos).add(new THREE.Vector3(0, 2.5, 4));
  camLook.copy(camBase.target);
  resetWorld();
  hud.hidden = false; turns.hidden = false;
  $('room-no').innerHTML = ROOMS.map((_, j) => `<i class="${j < i ? 'done' : j === i ? 'now' : ''}"></i>`).join('');
  $('room-no').setAttribute('aria-label', `방 ${ROOMS.length}개 중 ${i + 1}번째`);
  $('room-name').textContent = def.name;
  titleCard(def.name);
  await fade(0, 1.4);
  if (def.event) await runEvent(def.event);
  ready();
}

/** shows whose turn it is, or the out-of-turns dialog */
function ready() {
  resetWorld();
  renderClock(1);
  skipBtn.hidden = true;
  const k = recordings.length;
  if (k >= maxLoops()) {
    phase = 'failed';
    renderTurns();
    showPanel(ROOMS[roomIndex].name, '시간이 다 됐어요', '모든 차례가 끝났지만 아무도 빠져나가지 못했습니다.', [
      ['마지막 차례만 다시', () => act({ t: 'retry', k })],
      ['이 방 처음부터', () => act({ t: 'restart', k })],
    ]);
    return;
  }
  phase = 'ready';
  const p = playerOf(k);
  const ghosts = k === 0 ? '아직 유령이 없습니다. 뒷사람이 쓸 길을 만들어 주세요.' : `유령 ${k}명이 지난 ${ROOMS[roomIndex].seconds}초를 그대로 반복합니다.`;
  const where = `${ROOMS[roomIndex].name}, ${k + 1}번째 차례`;
  if (mine()) showPanel(where, seatName(p), ghosts, [['시작', requestStart]]);
  else showPanel(where, `${NAMES[p]} 차례`, `${ghosts}\n${NAMES[p]}이(가) 시작하면 함께 지켜봐요.`, []);
  $('panel-title').style.color = hex(COLORS[p]);
}

function requestStart() { if (phase === 'ready' && mine()) act({ t: 'start', n: startN }); }

function beginTurn() {
  hidePanel();
  phase = mine() ? 'play' : 'watch';
  skipBtn.hidden = phase !== 'play';
  acc = 0; sentIn = 0; pendingIn = [];
}

function flushInput() {
  if (net && pendingIn.length) net.input(turnTag(), sentIn, pendingIn);
  sentIn += pendingIn.length; pendingIn = [];
}

/** the live player's turn is over (time, exit, or skip): hand the full input record to everyone */
function submitEnd() {
  if (phase !== 'play') return;
  flushInput();
  phase = 'sent';
  skipBtn.hidden = true;
  pendingEnd = { t: 'end', n: startN - 1, inputs: encodeInputs(live) };
  act(pendingEnd);
}
// skipping = the rest of the loop is standing still, which is what the zero-filled record already says
const skipTurn = submitEnd;

async function ending() {
  phase = 'ending';
  grade.uniforms.flashColor.value.set(1, 0.85, 0.6);
  await tween(1.2, k => { grade.uniforms.flash.value = k; });
  hud.hidden = true; turns.hidden = true;
  await tween(1.5, k => { grade.uniforms.flash.value = 1 - k * 0.6; });
  showPanel('', '저택을 빠져나왔습니다',
    `${ROOMS.length}개의 방, ${stats.loops}번의 되감기.\n실제로 흐른 시간 ${(stats.ticks * DT).toFixed(1)}초.`,
    [['처음으로', () => { grade.uniforms.flash.value = 0; if (net) net.act({ t: 'menu' }); else menu(); }]]);
}

function onKey(code: string) {
  const k = recordings.length;
  const mid = phase === 'play' || phase === 'ready' || phase === 'failed';
  if (code === 'Space' && phase === 'ready') requestStart();
  else if (code === 'Enter' && phase === 'play') skipTurn();
  else if (code === 'KeyR' && mid) act({ t: 'restart', k });
  else if (code === 'Backspace' && mid && k > 0) act({ t: 'retry', k });
}

// ---------------------------------------------------------------- loop
let acc = 0;
let last = performance.now();
const camBase = { pos: new THREE.Vector3(), target: new THREE.Vector3() };
const camLook = new THREE.Vector3();

// the sim runs at 60 Hz but screens don't: remember the tick before so drawing can sit between the two
let prevSnap: { pos: number[][]; lift: Record<string, number>; crates: World['crates'] } | null = null;
const stepWorld = () => {
  prevSnap = { pos: world.actors.map(a => [a.x, a.y, a.z]), lift: { ...world.lift }, crates: world.crates.map(c => ({ ...c })) };
  step(world, [...recordings.map(r => r[world.tick]), live[world.tick]]);
};

/** the world as it looks `k` of the way from the previous tick to the current one */
function between(k: number): World {
  const p = prevSnap;
  if (!p || p.pos.length !== world.actors.length) return world;
  const actors = world.actors.map((a, i) => {
    const q = p.pos[i];
    if (Math.abs(q[0] - a.x) + Math.abs(q[1] - a.y) + Math.abs(q[2] - a.z) > 1) return a; // a respawn, not a move
    return { ...a, x: q[0] + (a.x - q[0]) * k, y: q[1] + (a.y - q[1]) * k, z: q[2] + (a.z - q[2]) * k };
  });
  const lift = Object.fromEntries(Object.entries(world.lift).map(([id, v]) => [id, (p.lift[id] ?? v) + (v - (p.lift[id] ?? v)) * k]));
  const crates = world.crates.map((c, i) => { const q = p.crates[i] ?? c; return { ...c, x: q.x + (c.x - q.x) * k, y: q.y + (c.y - q.y) * k, z: q.z + (c.z - q.z) * k }; });
  return { ...world, actors, lift, crates };
}

/** gamepad: the stick and A drive the character; in dialogs the d-pad moves between buttons and A presses one */
function handlePad() {
  const { bits, pressed } = pollPad();
  padBits = bits;
  for (const b of pressed) {
    if (!panel.hidden) {
      const btns = [...$('panel-buttons').querySelectorAll('button')];
      if (!btns.length) continue;
      const i = btns.indexOf(document.activeElement as HTMLButtonElement);
      if (b === 'down' || b === 'right') btns[(i + 1) % btns.length].focus();
      else if (b === 'up' || b === 'left') btns[(i - 1 + btns.length) % btns.length].focus();
      else if (b === 'a' || b === 'start') (btns[i] ?? btns[0]).click();
      else if (b === 'b') btns.find(x => /뒤로|나가기|처음으로/.test(x.textContent ?? ''))?.click();
    } else if (phase === 'play' && (b === 'y' || b === 'start')) skipTurn();
  }
}

function frame(now: number) {
  const dt = Math.min(0.1, (now - last) / 1000);
  last = now;
  const t = now / 1000;
  handlePad();
  if ((phase === 'play') !== touchShown) showTouch(touchShown = phase === 'play');
  if (phase === 'play') {
    acc += dt;
    while (acc >= DT && phase === 'play') {
      live[world.tick] = readInput();
      pendingIn.push(live[world.tick]);
      stepWorld();
      acc -= DT;
      if (pendingIn.length >= 6) flushInput(); // ~10 packets a second
      if (world.cleared || world.tick >= loopTicks(world.room)) submitEnd();
    }
  } else if (phase === 'watch') {
    // replay the live player's inputs as they arrive; skip ahead if we fall behind
    const s = streams.get(turnTag());
    const have = s?.len ?? 0;
    acc += dt;
    const behind = have - world.tick > 30;
    while (s && world.tick < have && world.tick < loopTicks(world.room) && !world.cleared && (acc >= DT || (behind && have - world.tick > 6))) {
      live[world.tick] = s.d[world.tick];
      stepWorld();
      acc = Math.max(0, acc - DT);
    }
    if (world.tick >= have) acc = 0;
  }
  for (let i = tweens.length - 1; i >= 0; i--) {
    const tw = tweens[i]; tw.t += dt;
    const k = Math.min(1, tw.t / tw.dur);
    tw.fn(k);
    if (k >= 1) { tweens.splice(i, 1); tw.done?.(); }
  }
  draw(t, dt);
  render(t, dt);
  requestAnimationFrame(frame);
}

function draw(t: number, dt: number) {
  const k = recordings.length;
  const dark = view?.def.event === 'blackout';
  const shown = phase === 'play' || phase === 'watch' ? between(Math.min(1, acc / DT)) : world;
  shown.actors.forEach((a, i) => {
    const d = dolls[i];
    if (!d) return;
    const prev = d.root.position.clone();
    d.root.position.set(a.x, a.y, a.z);
    d.root.visible = !a.out;
    const fx = (a.facing & 3) === 1 ? 1 : (a.facing & 3) === 3 ? -1 : 0;
    const fz = a.facing & 4 ? -1 : a.facing & 8 ? 1 : 0;
    if (fx || fz) {
      let diff = Math.atan2(fx, fz) - d.yaw;
      diff = Math.atan2(Math.sin(diff), Math.cos(diff));
      d.yaw += diff * Math.min(1, dt * 14);
    }
    d.root.rotation.y = d.yaw;
    const speed = Math.hypot(d.root.position.x - prev.x, d.root.position.z - prev.z) / Math.max(dt, 1e-3);
    const moving = speed > 0.5 && a.grounded;
    d.walk += moving ? dt * 13 : 0;
    const sw = moving ? Math.sin(d.walk) : 0;
    d.legs[0].rotation.x = sw * 0.7; d.legs[1].rotation.x = -sw * 0.7;
    d.arms[0].rotation.x = -sw * 0.6; d.arms[1].rotation.x = sw * 0.6;
    d.body.position.y = moving ? Math.abs(Math.sin(d.walk)) * 0.05 : Math.sin(t * 2 + i) * 0.008;
    if (!a.grounded) { d.arms[0].rotation.z = -0.9; d.arms[1].rotation.z = 0.9; } else { d.arms[0].rotation.z = 0; d.arms[1].rotation.z = 0; }
    // the live player always carries a faint glow so they never vanish in the gloom
    d.lantern.intensity += ((dark ? (i < k ? 2.5 : 5) : i === k ? 2 : 0) - d.lantern.intensity) * Math.min(1, dt * 3);
    if (i < k) {
      // older ghosts fade and glitch a little more
      const age = k - 1 - i;
      const glitch = Math.sin(t * 37 + i * 11) > 0.97 - age * 0.03;
      for (const m of d.mats) m.opacity = (glitch ? 0.1 : Math.max(0.2, 0.48 - age * 0.09)) + Math.sin(t * 3 + i) * 0.04;
      d.body.position.x = glitch ? Math.sin(t * 91) * 0.06 : 0;
    }
  });

  if (view) animateRoom(view, shown, dt, t);

  // camera: a slow drift toward the live player, never losing the room
  const me = shown.actors[shown.actors.length - 1] ?? { x: 0, y: 0, z: 0 };
  const active = phase === 'play' || phase === 'ready' || phase === 'watch' || phase === 'sent';
  const roomW = view?.def.size[0] ?? 14;
  const follow = active ? 0.18 : 0;
  const followX = active ? Math.min(0.7, Math.max(0.18, (roomW - 12) / roomW)) : 0; // long rooms pan sideways
  const wantPos = camBase.pos.clone().add(new THREE.Vector3(me.x * followX, me.y * 0.3 * follow, me.z * follow * 0.5));
  const wantLook = camBase.target.clone().add(new THREE.Vector3(me.x * followX * 1.2, me.y * 0.5 * follow, me.z * follow));
  if (phase === 'ending') { wantPos.add(new THREE.Vector3(0, 4, 6)); }
  camera.position.lerp(wantPos, Math.min(1, dt * 2.2));
  camLook.lerp(wantLook, Math.min(1, dt * 2.6));
  camera.lookAt(camLook);
  if (view && view.shake > 0.002) {
    const s = view.shake;
    camera.position.add(new THREE.Vector3(Math.sin(t * 71) * s, Math.sin(t * 53 + 1) * s * 0.6, 0));
    view.shake *= Math.exp(-dt * 6);
  }
  if (view && view.flash > 0.002 && active) {
    grade.uniforms.flashColor.value.set(0.8, 0.88, 1);
    grade.uniforms.flash.value = view.flash;
    view.flash *= Math.exp(-dt * 8);
    if (view.flash <= 0.002) grade.uniforms.flash.value = 0;
  }

  if (active) renderClock(1 - world.tick / loopTicks(world.room));
}

renderer.setAnimationLoop(null);
// read-only peek for testing in the browser console
(window as unknown as { __scene: unknown }).__scene = scene;
(window as unknown as { __game: () => unknown }).__game = () => ({ phase, roomIndex, recordings: recordings.length, world, mySeat, epoch, applied, startN });
const joinCode = new URLSearchParams(location.search).get('code');
if (joinCode && /^[A-Z]{4}$/.test(joinCode)) joinRoom(joinCode); else menu();
// show the foyer behind the menu
loadRoom(ROOMS[0]).then(v => {
  if (view) return;
  view = v; v.group.visible = true;
  camBase.pos.set(...(ROOMS[0].cam.pos as [number, number, number]));
  camBase.target.set(...(ROOMS[0].cam.target as [number, number, number]));
  camera.position.copy(camBase.pos); camLook.copy(camBase.target);
  world = newWorld(ROOMS[0], 0);
});
requestAnimationFrame(frame);
