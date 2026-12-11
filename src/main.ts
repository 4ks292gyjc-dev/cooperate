import * as THREE from 'three';
import { renderer, camera, render, grade, bloom, scene } from './render.ts';
import { makeDoll, setGhost, disposeDoll, COLORS, type Doll } from './characters.ts';
import { loadRoom, animateRoom, disposeRoom, preload, type RoomView } from './room.ts';
import { newWorld, step, ROOMS, DT, LOOP_TICKS, IN_UP, IN_DOWN, IN_LEFT, IN_RIGHT, IN_JUMP, type World } from './sim.ts';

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
const readInput = () =>
  ((held.has('KeyW') || held.has('ArrowUp')) ? IN_UP : 0) |
  ((held.has('KeyS') || held.has('ArrowDown')) ? IN_DOWN : 0) |
  ((held.has('KeyA') || held.has('ArrowLeft')) ? IN_LEFT : 0) |
  ((held.has('KeyD') || held.has('ArrowRight')) ? IN_RIGHT : 0) |
  (held.has('Space') ? IN_JUMP : 0);

// ---------------------------------------------------------------- state
type Phase = 'menu' | 'loading' | 'ready' | 'play' | 'outro' | 'failed' | 'ending';
let phase: Phase = 'menu';
let players = 2;
let roomIndex = 0;
let recordings: Uint8Array[] = [];
let live = new Uint8Array(LOOP_TICKS);
let world: World = newWorld(ROOMS[0], 1);
let dolls: Doll[] = [];
let view: RoomView | null = null;
let eventDone = new Set<string>();
const stats = { loops: 0, ticks: 0 };

/** which player plays loop k in this room (the starting player rotates each room) */
const playerOf = (k: number) => (roomIndex + k) % players;

// ---------------------------------------------------------------- ui
const panel = $('panel'), hud = $('hud'), turns = $('turns');
function showPanel(kicker: string, title: string, text: string, buttons: [string, () => void][]) {
  panel.hidden = false;
  $('panel-kicker').textContent = kicker;
  $('panel-title').textContent = title;
  $('panel-text').textContent = text;
  $('panel-buttons').replaceChildren(...buttons.map(([label, fn]) => {
    const b = document.createElement('button');
    b.textContent = label;
    b.onclick = () => { b.blur(); fn(); };
    return b;
  }));
  ($('panel-buttons').firstElementChild as HTMLButtonElement | null)?.focus();
}
const hidePanel = () => { panel.hidden = true; };

function titleCard(kicker: string, title: string, sub: string) {
  const c = $('card');
  c.hidden = true; void c.offsetWidth; c.hidden = false;
  $('card-kicker').textContent = kicker; $('card-title').textContent = title; $('card-sub').textContent = sub;
}

function renderTurns() {
  const k = recordings.length;
  turns.replaceChildren(...Array.from({ length: players }, (_, i) => {
    const p = playerOf(i);
    const el = document.createElement('div');
    el.className = 'turn' + (i === k && phase !== 'failed' ? ' now' : i < k ? ' done' : '');
    el.style.setProperty('--c', hex(COLORS[p]));
    el.innerHTML = `<i>${p + 1}</i><span>${i < k ? '유령' : NAMES[p]}</span>`;
    return el;
  }));
}

const ticksG = $('ticks');
for (let i = 0; i < 12; i++) {
  const a = (i / 12) * Math.PI * 2, l = document.createElementNS('http://www.w3.org/2000/svg', 'line');
  l.setAttribute('x1', String(60 + Math.cos(a) * 44)); l.setAttribute('y1', String(60 + Math.sin(a) * 44));
  l.setAttribute('x2', String(60 + Math.cos(a) * 49)); l.setAttribute('y2', String(60 + Math.sin(a) * 49));
  ticksG.appendChild(l);
}
function renderClock(left: number) {
  ($('clock-arc') as unknown as SVGCircleElement).style.strokeDashoffset = String(100 * (1 - left));
  ($('clock-hand') as unknown as SVGLineElement).style.transform = `rotate(${(1 - left) * 360}deg)`;
  $('time').textContent = (left * LOOP_TICKS * DT).toFixed(1);
  $('clock').classList.toggle('low', left < 0.2);
}

$('skip').onclick = () => { ($('skip') as HTMLButtonElement).blur(); skipTurn(); };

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
  } else if (kind === 'surge') {
    grade.uniforms.flashColor.value.set(0.75, 0.88, 1);
    await tween(0.25, k => { grade.uniforms.flash.value = k * 0.9; bloom.strength = 0.55 + k * 2; });
    await tween(1.2, k => { grade.uniforms.flash.value = 0.9 * (1 - k); bloom.strength = 2.55 - k * 2; if (view) view.dim = 1.6 - k * 0.6; });
  }
}

// ---------------------------------------------------------------- flow
function resetWorld() {
  for (const d of dolls) disposeDoll(d);
  const k = recordings.length;
  world = newWorld(ROOMS[roomIndex], k + 1);
  dolls = world.actors.map((_, i) => makeDoll(playerOf(i)));
  dolls.forEach((d, i) => setGhost(d, i < k, COLORS[playerOf(i)]));
  live = new Uint8Array(LOOP_TICKS);
  renderTurns();
}

function menu() {
  phase = 'menu';
  hud.hidden = true; turns.hidden = true;
  showPanel('COOPERATIVE · 2–4 PLAYERS', '30초 전의 나',
    '해가 막 진 저택. 같은 30초가 계속 되풀이됩니다.\n한 명씩 차례로 움직이고, 앞사람은 유령이 되어 그 30초를 반복해요.\n유령을 발판 삼고, 문지기로 세우고, 타이밍을 맞춰 저택을 빠져나가세요.',
    [2, 3, 4].map(n => [`${n}명`, () => { players = n; roomIndex = 0; stats.loops = 0; stats.ticks = 0; eventDone = new Set(); enterRoom(Number(new URLSearchParams(location.search).get('room') ?? 0)); }]));
}

async function enterRoom(i: number) {
  phase = 'loading';
  hidePanel();
  await fade(1, 0.6);
  roomIndex = i;
  recordings = [];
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
  $('room-no').textContent = `ROOM ${String(i + 1).padStart(2, '0')} / ${String(ROOMS.length).padStart(2, '0')}`;
  $('room-name').textContent = def.name;
  titleCard(`${i + 1}번째 방`, def.name, def.subtitle);
  await fade(0, 1.4);
  if ('event' in def && def.event) await runEvent(def.event);
  ready();
}

function ready() {
  phase = 'ready';
  resetWorld();
  renderClock(1);
  const k = recordings.length;
  const p = playerOf(k);
  const ghosts = k === 0 ? '아직 유령이 없습니다. 뒷사람이 쓸 길을 만들어 주세요.' : `유령 ${k}명이 지난 30초를 그대로 반복합니다.`;
  showPanel(`${ROOMS[roomIndex].name} · ${k + 1} / ${players}번째 차례`, `${NAMES[p]}`, ghosts, [['시작  (Space)', start]]);
  $('panel-title').style.color = hex(COLORS[p]);
}

function start() {
  if (phase !== 'ready') return;
  $('panel-title').style.color = '';
  phase = 'play';
  hidePanel();
  acc = 0;
}

function skipTurn() {
  if (phase !== 'play') return;
  // the rest of this loop is recorded as standing still
  while (world.tick < LOOP_TICKS && !world.cleared) tick(true);
  if (phase === 'play') endLoop();
}

async function endLoop() {
  stats.loops++;
  if (world.cleared) {
    phase = 'outro';
    stats.ticks += world.tick;
    if (roomIndex + 1 < ROOMS.length) {
      titleCard('통과', ROOMS[roomIndex].name, `${recordings.length + 1}번째 차례, ${(world.tick * DT).toFixed(1)}초`);
      await new Promise(r => setTimeout(r, 1600));
      enterRoom(roomIndex + 1);
    } else ending();
    return;
  }
  recordings.push(live);
  if (recordings.length < players) { rewindFx(); ready(); return; }
  phase = 'failed';
  renderTurns();
  showPanel(ROOMS[roomIndex].name, '시간이 다 됐어요', '모든 차례가 끝났지만 아무도 빠져나가지 못했습니다.', [
    ['마지막 차례만 다시', retryLast],
    ['이 방 처음부터', () => { recordings = []; rewindFx(); ready(); }],
  ]);
}

function retryLast() {
  if (!recordings.length) return;
  recordings.pop();
  rewindFx();
  ready();
}

async function ending() {
  phase = 'ending';
  grade.uniforms.flashColor.value.set(1, 0.85, 0.6);
  await tween(1.2, k => { grade.uniforms.flash.value = k; });
  hud.hidden = true; turns.hidden = true;
  await tween(1.5, k => { grade.uniforms.flash.value = 1 - k * 0.6; });
  showPanel('THE END', '저택을 빠져나왔습니다',
    `${ROOMS.length}개의 방, ${stats.loops}번의 30초.\n실제로 흐른 시간 ${(stats.ticks * DT).toFixed(1)}초.`,
    [['처음으로', () => { grade.uniforms.flash.value = 0; menu(); }]]);
}

function onKey(code: string) {
  if (code === 'Space' && phase === 'ready') start();
  else if (code === 'Enter' && phase === 'play') skipTurn();
  else if (code === 'KeyR' && (phase === 'play' || phase === 'ready' || phase === 'failed')) { recordings = []; rewindFx(); ready(); }
  else if (code === 'Backspace' && (phase === 'play' || phase === 'ready' || phase === 'failed')) retryLast();
}

// ---------------------------------------------------------------- loop
let acc = 0;
let last = performance.now();
const camBase = { pos: new THREE.Vector3(), target: new THREE.Vector3() };
const camLook = new THREE.Vector3();

function tick(idle = false) {
  if (world.tick < LOOP_TICKS) live[world.tick] = idle ? 0 : readInput();
  step(world, [...recordings.map(r => r[world.tick]), live[world.tick]]);
  if (phase === 'play' && (world.cleared || world.tick >= LOOP_TICKS) && !idle) endLoop();
}

function frame(now: number) {
  const dt = Math.min(0.1, (now - last) / 1000);
  last = now;
  const t = now / 1000;
  if (phase === 'play') {
    acc += dt;
    while (acc >= DT && phase === 'play') { tick(); acc -= DT; }
  }
  for (let i = tweens.length - 1; i >= 0; i--) {
    const tw = tweens[i]; tw.t += dt;
    const k = Math.min(1, tw.t / tw.dur);
    tw.fn(k);
    if (k >= 1) { tweens.splice(i, 1); tw.done?.(); }
  }
  draw(t, dt);
  render(t);
  requestAnimationFrame(frame);
}

function draw(t: number, dt: number) {
  const k = recordings.length;
  const dark = view?.def.event === 'blackout';
  world.actors.forEach((a, i) => {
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
    d.lantern.intensity += ((dark ? (i < k ? 2.5 : 5) : 0) - d.lantern.intensity) * Math.min(1, dt * 3);
    if (i < k) {
      // older ghosts fade and glitch a little more
      const age = k - 1 - i;
      const glitch = Math.sin(t * 37 + i * 11) > 0.97 - age * 0.03;
      for (const m of d.mats) m.opacity = (glitch ? 0.1 : Math.max(0.2, 0.48 - age * 0.09)) + Math.sin(t * 3 + i) * 0.04;
      d.body.position.x = glitch ? Math.sin(t * 91) * 0.06 : 0;
    }
  });

  if (view) animateRoom(view, world, dt, t);

  // camera: a slow drift toward the live player, never losing the room
  const me = world.actors[world.actors.length - 1] ?? { x: 0, y: 0, z: 0 };
  const active = phase === 'play' || phase === 'ready';
  const roomW = view?.def.size[0] ?? 14;
  const follow = active ? 0.18 : 0;
  const followX = active ? Math.min(0.7, Math.max(0.18, (roomW - 12) / roomW)) : 0; // long rooms pan sideways
  const wantPos = camBase.pos.clone().add(new THREE.Vector3(me.x * followX, me.y * 0.3 * follow, me.z * follow * 0.5));
  const wantLook = camBase.target.clone().add(new THREE.Vector3(me.x * followX * 1.2, me.y * 0.5 * follow, me.z * follow));
  if (phase === 'ending') { wantPos.add(new THREE.Vector3(0, 4, 6)); }
  camera.position.lerp(wantPos, Math.min(1, dt * 2.2));
  camLook.lerp(wantLook, Math.min(1, dt * 2.6));
  camera.lookAt(camLook);

  if (phase === 'play' || phase === 'ready') renderClock(1 - world.tick / LOOP_TICKS);
}

renderer.setAnimationLoop(null);
scene.add(new THREE.AmbientLight(0x101020, 0.4));
// read-only peek for testing in the browser console
(window as unknown as { __game: () => unknown }).__game = () => ({ phase, roomIndex, recordings: recordings.length, world });
menu();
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
