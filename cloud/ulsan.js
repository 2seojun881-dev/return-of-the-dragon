// 울산 드라이브 · 접속한 사람끼리 보는 위치와 채팅 (Durable Object, WebSocket)
//   wss://api.faceforking.com/ul/ws?tok=...   접속 토큰이 맞아야 들어온다
//   보내기: {t:'p', x, z, y, h, f}   위치(1초에 몇 번)   {t:'c', m}  채팅
//   받기  : {t:'hi', me, list}  {t:'p', n, x, z, y, h, f, g}  {t:'c', n, m, at}  {t:'bye', n}  {t:'no', why}
import { hasBad } from './profanity.js';

export class UlsanRoom {
  constructor(state, env) { this.state = state; this.env = env; this.recent = []; }
  async fetch(req) {
    const u = new URL(req.url), name = u.searchParams.get('name'), gender = u.searchParams.get('g') || 'm';
    if (req.headers.get('Upgrade') !== 'websocket' || !name) return new Response('ws only', { status: 400 });
    const pair = new WebSocketPair(), [client, server] = Object.values(pair);
    for (const ws of this.state.getWebSockets()) {   // one connection per character
      const a = ws.deserializeAttachment(); if (a && a.n === name) { try { ws.send(JSON.stringify({ t: 'no', why: 'dup' })); ws.close(4001, 'dup'); } catch (e) {} }
    }
    this.state.acceptWebSocket(server);
    server.serializeAttachment({ n: name, g: gender, last: 0, msgs: [] });
    const list = [];
    for (const ws of this.state.getWebSockets()) { const a = ws.deserializeAttachment(); if (a && a.n !== name && a.p) list.push(Object.assign({ n: a.n, g: a.g }, a.p)); }
    server.send(JSON.stringify({ t: 'hi', me: name, list, recent: this.recent }));
    this.broadcast({ t: 'c', n: '안내', m: name + '님이 들어왔어요', at: Date.now(), sys: 1 }, null);
    return new Response(null, { status: 101, webSocket: client });
  }
  broadcast(obj, except) { const s = JSON.stringify(obj); for (const ws of this.state.getWebSockets()) { if (ws === except) continue; try { ws.send(s); } catch (e) {} } }
  async webSocketMessage(ws, raw) {
    if (typeof raw !== 'string' || raw.length > 600) return;
    let m; try { m = JSON.parse(raw); } catch (e) { return; }
    const a = ws.deserializeAttachment(); if (!a) return;
    const now = Date.now();
    if (m.t === 'p') {
      const p = { x: +m.x || 0, z: +m.z || 0, y: +m.y || 0, h: +m.h || 0, f: m.f ? 1 : 0 };
      if (!Object.values(p).every(Number.isFinite)) return;
      if (now - a.last < 150) return;            // at most ~6 updates a second
      a.last = now; a.p = p; ws.serializeAttachment(a);
      this.broadcast(Object.assign({ t: 'p', n: a.n, g: a.g }, p), ws);
    } else if (m.t === 'c') {
      let text = String(m.m || '').replace(/[\u0000-\u001f\u007f]/g, '').trim().slice(0, 80);
      if (!text) return;
      a.msgs = (a.msgs || []).filter(t => now - t < 10000);
      if (a.msgs.length >= 5) { ws.send(JSON.stringify({ t: 'no', why: 'fast' })); return; }   // 5 messages / 10 s
      if (hasBad(text)) { ws.send(JSON.stringify({ t: 'no', why: 'bad' })); return; }          // 욕설·비속어는 아예 보내지 않는다
      a.msgs.push(now); ws.serializeAttachment(a);
      const msg = { t: 'c', n: a.n, m: text, at: now };
      this.recent.push(msg); if (this.recent.length > 30) this.recent.shift();
      this.broadcast(msg, null);
    }
  }
  async webSocketClose(ws) { const a = ws.deserializeAttachment(); if (a) this.broadcast({ t: 'bye', n: a.n }, ws); }
  async webSocketError(ws) { return this.webSocketClose(ws); }
}
