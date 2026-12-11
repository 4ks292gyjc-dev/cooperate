// Gamepad (standard mapping: Xbox / PlayStation / Switch Pro in a browser). Polled once per frame.
import { IN_UP, IN_DOWN, IN_LEFT, IN_RIGHT, IN_JUMP } from './sim.ts';

export type PadButton = 'a' | 'b' | 'y' | 'start' | 'up' | 'down' | 'left' | 'right';
const MAP: [number, PadButton][] = [[0, 'a'], [1, 'b'], [3, 'y'], [9, 'start'], [12, 'up'], [13, 'down'], [14, 'left'], [15, 'right']];
const DEAD = 0.35;

let prev = new Set<PadButton>();
let stickPrev = { x: 0, y: 0 };
export let padConnected = false;
addEventListener('gamepadconnected', () => { padConnected = true; dispatchEvent(new Event('padchange')); });
addEventListener('gamepaddisconnected', () => { padConnected = navigator.getGamepads().some(Boolean); dispatchEvent(new Event('padchange')); });

/** movement bits held right now, and the buttons pressed since the last poll (stick flicks count as d-pad presses) */
export function pollPad(): { bits: number; pressed: PadButton[] } {
  const pad = navigator.getGamepads?.().find(Boolean);
  if (!pad) { prev = new Set(); return { bits: 0, pressed: [] }; }
  const down = new Set<PadButton>();
  for (const [i, name] of MAP) if (pad.buttons[i]?.pressed) down.add(name);
  const x = pad.axes[0] ?? 0, y = pad.axes[1] ?? 0;
  let bits = 0;
  if (x < -DEAD || down.has('left')) bits |= IN_LEFT;
  if (x > DEAD || down.has('right')) bits |= IN_RIGHT;
  if (y < -DEAD || down.has('up')) bits |= IN_UP;
  if (y > DEAD || down.has('down')) bits |= IN_DOWN;
  if (down.has('a')) bits |= IN_JUMP;
  const pressed = [...down].filter(b => !prev.has(b));
  // a stick flick navigates menus like the d-pad
  if (y < -0.6 && stickPrev.y >= -0.6) pressed.push('up');
  if (y > 0.6 && stickPrev.y <= 0.6) pressed.push('down');
  prev = down; stickPrev = { x, y };
  return { bits, pressed };
}
