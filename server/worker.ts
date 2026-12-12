// One Durable Object per room code. It seats up to 4 players, keeps the ordered log of game actions
// (so everyone applies the same actions in the same order, and a reconnecting player can catch up),
// and relays the live player's input stream to the others. The game itself runs on every client.
import { DurableObject } from 'cloudflare:workers';

export interface Env { ROOMS: DurableObjectNamespace<Room>; ASSETS: Fetcher }

const MAX_SEATS = 4, MAX_MSG = 16_384, MAX_LOG = 5_000, LOOP_TICKS = 3600, LAST_ROOM = 9; // longest turn: 60 s at 60 Hz
type Act = { a: Record<string, unknown>; from: number };
type Saved = { ids: string[]; log: Act[]; started: boolean; epoch: number };
const isInt = (v: unknown, lo: number, hi: number): v is number => Number.isInteger(v) && (v as number) >= lo && (v as number) <= hi;

export default {
  async fetch(req: Request, env: Env) {
    const m = new URL(req.url).pathname.match(/^\/ws\/([A-Z]{4})$/);
    if (!m) return env.ASSETS.fetch(req);
    if (req.headers.get('Upgrade') !== 'websocket') return new Response('expected websocket', { status: 426 });
    return env.ROOMS.get(env.ROOMS.idFromName(m[1])).fetch(req);
  },
} satisfies ExportedHandler<Env>;

export class Room extends DurableObject<Env> {
  s: Saved = { ids: [], log: [], started: false, epoch: 1 };

  constructor(ctx: DurableObjectState, env: Env) {
    super(ctx, env);
    ctx.blockConcurrencyWhile(async () => { this.s = (await ctx.storage.get<Saved>('s')) ?? this.s; });
  }
  // shortcut: rooms are never deleted; add a storage alarm that wipes idle rooms if storage ever matters.
  save() { return this.ctx.storage.put('s', this.s); }

  async fetch(): Promise<Response> {
    const pair = new WebSocketPair();
    this.ctx.acceptWebSocket(pair[1]);
    return new Response(null, { status: 101, webSocket: pair[0] });
  }

  idOf(ws: WebSocket) { return (ws.deserializeAttachment() as { id?: string } | null)?.id; }
  online() { return new Set(this.ctx.getWebSockets().map(w => this.idOf(w)).filter(Boolean)); }
  members() { const on = this.online(); return this.s.ids.map((id, seat) => ({ seat, online: on.has(id) })); }
  send(ws: WebSocket, m: unknown) { try { ws.send(JSON.stringify(m)); } catch { /* socket already gone */ } }
  all(m: unknown, except?: WebSocket) { for (const w of this.ctx.getWebSockets()) if (w !== except && this.idOf(w)) this.send(w, m); }

  async webSocketMessage(ws: WebSocket, raw: string | ArrayBuffer) {
    if (typeof raw !== 'string' || raw.length > MAX_MSG) return;
    let m: Record<string, unknown>;
    try { m = JSON.parse(raw); } catch { return; }
    if (!m || typeof m !== 'object') return;

    if (m.t === 'join') {
      const id = m.id;
      if (typeof id !== 'string' || !/^[a-z0-9]{8,32}$/.test(id)) return ws.close(1008, 'bad id');
      if (!this.s.ids.includes(id)) {
        if (this.s.started) { this.send(ws, { t: 'err', msg: 'started' }); return ws.close(1000, 'started'); }
        if (this.s.ids.length >= MAX_SEATS) { this.send(ws, { t: 'err', msg: 'full' }); return ws.close(1000, 'full'); }
        this.s.ids.push(id);
        await this.save();
      }
      ws.serializeAttachment({ id });
      const { log, started, epoch } = this.s;
      this.send(ws, { t: 'hello', seat: this.s.ids.indexOf(id), members: this.members(), log, started, epoch });
      this.all({ t: 'members', members: this.members() }, ws);
      return;
    }

    const id = this.idOf(ws);
    const seat = id ? this.s.ids.indexOf(id) : -1;
    if (seat < 0) return;

    if (m.t === 'in') {
      // live input stream of the player whose turn it is; not logged, just relayed
      const d = m.d;
      if (typeof m.tag !== 'string' || m.tag.length > 32 || !isInt(m.at, 0, LOOP_TICKS) || !Array.isArray(d) || d.length > 120
        || !d.every(v => isInt(v, 0, 31))) return;
      this.all({ t: 'in', tag: m.tag, at: m.at, d }, ws);
      return;
    }

    if (m.t !== 'act' || !m.a || typeof m.a !== 'object') return;
    const a = m.a as Record<string, unknown>;
    // shortcut: the server checks shapes, not whose turn it is; clients drop out-of-turn actions themselves.
    switch (a.t) {
      case 'begin':
        if (this.s.started || this.s.ids.length < 2 || this.online().size < this.s.ids.length) return;
        this.s.started = true;
        this.s.log = [];
        this.push({ t: 'begin', players: this.s.ids.length, room: isInt(a.room, 0, LAST_ROOM) ? a.room : 0, seed: isInt(a.seed, 0, 2 ** 31) ? a.seed : 0 }, seat);
        break;
      case 'start': if (isInt(a.n, 0, 1e6)) this.push({ t: 'start', n: a.n }, seat); break;
      case 'end': if (typeof a.inputs === 'string' && a.inputs.length <= 4800 && isInt(a.n, 0, 1e6)) this.push({ t: 'end', n: a.n, inputs: a.inputs }, seat); break;
      case 'retry': case 'restart': if (isInt(a.k, 0, MAX_SEATS)) this.push({ t: a.t, k: a.k }, seat); break;
      case 'menu': {
        // back to the lobby: new epoch, empty log, and players who left give up their seats
        const on = this.online();
        this.s = { ids: this.s.ids.filter(i => on.has(i)), log: [], started: false, epoch: this.s.epoch + 1 };
        await this.save();
        for (const w of this.ctx.getWebSockets()) {
          const wid = this.idOf(w);
          if (wid) this.send(w, { t: 'hello', seat: this.s.ids.indexOf(wid), members: this.members(), log: [], started: false, epoch: this.s.epoch });
        }
        return;
      }
      default: return;
    }
    await this.save();
  }

  push(a: Record<string, unknown>, from: number) {
    if (this.s.log.length >= MAX_LOG) return;
    this.s.log.push({ a, from });
    this.all({ t: 'act', epoch: this.s.epoch, i: this.s.log.length - 1, a, from });
  }

  async webSocketClose(ws: WebSocket) {
    const id = this.idOf(ws);
    ws.serializeAttachment(null);
    if (!id) return;
    // in the lobby a player who leaves frees the seat; mid-game the seat waits for them to come back
    if (!this.s.started && !this.online().has(id)) {
      this.s.ids = this.s.ids.filter(i => i !== id);
      await this.save();
      for (const w of this.ctx.getWebSockets()) {
        const wid = this.idOf(w);
        if (wid) this.send(w, { t: 'seat', seat: this.s.ids.indexOf(wid) });
      }
    }
    this.all({ t: 'members', members: this.members() });
  }
  async webSocketError(ws: WebSocket) { await this.webSocketClose(ws); }
}
