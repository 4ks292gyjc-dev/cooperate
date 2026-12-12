import { MAX_LOOP_TICKS } from './sim.ts';

// Socket to a room on the Cloudflare worker (server/worker.ts). Reconnects on its own;
// the server answers every (re)join with `hello`, carrying the whole action log.
export type Member = { seat: number; online: boolean };
export type Action = Record<string, unknown> & { t: string };
export type Hello = { seat: number; members: Member[]; log: { a: Action; from: number }[]; started: boolean; epoch: number };

export type NetEvents = {
  hello(h: Hello): void;
  members(m: Member[]): void;
  seat(s: number): void;
  act(epoch: number, i: number, a: Action, from: number): void;
  input(tag: string, at: number, d: number[]): void;
  status(s: 'connecting' | 'open' | 'closed', why?: string): void;
};

const CODE_CHARS = 'ABCDEFGHJKLMNPQRSTUVWXYZ'; // no I/O, easy to read aloud
export const newCode = () => Array.from({ length: 4 }, () => CODE_CHARS[Math.floor(Math.random() * CODE_CHARS.length)]).join('');

function clientId() {
  let id = sessionStorage.getItem('coop-id'); // per tab, so two tabs on one computer are two players
  if (!id) { id = Array.from(crypto.getRandomValues(new Uint8Array(12)), b => (b % 36).toString(36)).join(''); sessionStorage.setItem('coop-id', id); }
  return id;
}

export function connect(code: string, on: NetEvents) {
  let ws: WebSocket | null = null, closed = false, tries = 0, fatal = '';
  const open = () => {
    on.status('connecting');
    ws = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/ws/${code}`);
    ws.onopen = () => { tries = 0; ws!.send(JSON.stringify({ t: 'join', id: clientId() })); on.status('open'); };
    ws.onmessage = e => {
      let m: Record<string, unknown>;
      try { m = JSON.parse(e.data as string); } catch { return; }
      if (m.t === 'hello') on.hello(m as unknown as Hello);
      else if (m.t === 'members') on.members(m.members as Member[]);
      else if (m.t === 'seat') on.seat(m.seat as number);
      else if (m.t === 'act') on.act(m.epoch as number, m.i as number, m.a as Action, m.from as number);
      else if (m.t === 'in') on.input(m.tag as string, m.at as number, m.d as number[]);
      else if (m.t === 'err') fatal = m.msg as string;
    };
    ws.onclose = () => {
      on.status('closed', fatal);
      if (closed || fatal) return;
      setTimeout(open, Math.min(5000, 400 * 2 ** tries++));
    };
  };
  open();
  const send = (m: unknown) => { if (ws?.readyState === WebSocket.OPEN) ws.send(JSON.stringify(m)); };
  return {
    code,
    act: (a: Action) => send({ t: 'act', a }),
    input: (tag: string, at: number, d: number[]) => send({ t: 'in', tag, at, d }),
    /** drop the socket so it reconnects and the server re-sends the full log */
    resync: () => ws?.close(),
    close: () => { closed = true; ws?.close(); },
  };
}
export type Net = ReturnType<typeof connect>;

// inputs are 5-bit masks, one byte per tick
export const encodeInputs = (u: Uint8Array) => btoa(String.fromCharCode(...u));
export const decodeInputs = (s: string) => {
  const out = new Uint8Array(MAX_LOOP_TICKS);
  const b = atob(s);
  for (let i = 0; i < Math.min(b.length, out.length); i++) out[i] = b.charCodeAt(i) & 31;
  return out;
};
