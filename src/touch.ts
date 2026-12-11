// Touch controls for tablets and phones: a floating stick on the left half, a jump button on the right.
// Shown only while it's your turn and only on touch screens.
import { IN_UP, IN_DOWN, IN_LEFT, IN_RIGHT, IN_JUMP } from './sim.ts';

const DEAD = 0.3, RADIUS = 56;
let bits = 0;
export const touchBits = () => bits;
export const isTouch = matchMedia('(pointer: coarse)').matches || navigator.maxTouchPoints > 0;

const root = document.getElementById('touch')!;
const stick = root.querySelector<HTMLElement>('.stick')!;
const knob = root.querySelector<HTMLElement>('.knob')!;
const jump = root.querySelector<HTMLElement>('.jump')!;

let stickId: number | null = null, ox = 0, oy = 0, moveBits = 0, jumpOn = false;
const update = () => { bits = moveBits | (jumpOn ? IN_JUMP : 0); };

root.addEventListener('pointerdown', e => {
  if (e.pointerType === 'mouse') return;
  if (e.target === jump || jump.contains(e.target as Node)) return;
  if (stickId !== null || e.clientX > innerWidth * 0.55) return;
  stickId = e.pointerId; ox = e.clientX; oy = e.clientY;
  stick.style.transform = `translate(${ox}px, ${oy}px)`;
  stick.classList.add('on');
  root.setPointerCapture(e.pointerId);
});
root.addEventListener('pointermove', e => {
  if (e.pointerId !== stickId) return;
  let dx = e.clientX - ox, dy = e.clientY - oy;
  const len = Math.hypot(dx, dy);
  if (len > RADIUS) { dx *= RADIUS / len; dy *= RADIUS / len; }
  knob.style.transform = `translate(${dx}px, ${dy}px)`;
  const nx = dx / RADIUS, ny = dy / RADIUS;
  moveBits = (nx < -DEAD ? IN_LEFT : 0) | (nx > DEAD ? IN_RIGHT : 0) | (ny < -DEAD ? IN_UP : 0) | (ny > DEAD ? IN_DOWN : 0);
  update();
});
const end = (e: PointerEvent) => {
  if (e.pointerId !== stickId) return;
  stickId = null; moveBits = 0; update();
  knob.style.transform = '';
  stick.classList.remove('on');
};
root.addEventListener('pointerup', end);
root.addEventListener('pointercancel', end);

jump.addEventListener('pointerdown', e => { e.preventDefault(); jumpOn = true; update(); jump.classList.add('on'); });
const jumpUp = () => { jumpOn = false; update(); jump.classList.remove('on'); };
jump.addEventListener('pointerup', jumpUp);
jump.addEventListener('pointercancel', jumpUp);
jump.addEventListener('pointerleave', jumpUp);

/** show the controls while the local player is moving */
export function showTouch(on: boolean) {
  root.hidden = !(on && isTouch);
  if (root.hidden) { moveBits = 0; jumpOn = false; update(); stickId = null; stick.classList.remove('on'); }
}
