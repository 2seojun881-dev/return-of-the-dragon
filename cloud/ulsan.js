// 울산 · 접속한 사람끼리 위치·전체 채팅·채팅방 (Durable Object, WebSocket) + 웹 푸시 알림
//   wss://api.faceforking.com/ul/ws?tok=...   접속 토큰이 맞아야 들어온다
// 보내기
//   {t:'p', x, z, y, h, f}                 내 위치 (1초에 몇 번)
//   {t:'gps', x, z}                        휴대폰의 실제 위치 (위치 사용에 동의했을 때만)
//   {t:'c', m, loc, addr, room}            채팅. loc=1 이면 방금 받은 실제 위치를 붙인다
//   {t:'rl'}                               채팅방 목록
//   {t:'rc', title, max}                   채팅방 만들기 (만든 사람은 바로 들어감)
//   {t:'rj', id} / {t:'rx', id}            들어가기 / 나가기
//   {t:'rh', id}                           방 대화 기록
//   {t:'vis', h}                           게임 화면이 가려졌는지 (가려져 있으면 알림을 보냄)
// 받기
//   {t:'hi', me, list, recent, mine}  {t:'p', ...}  {t:'c', n, g, m, at, loc}  {t:'bye', n}  {t:'no', why}
//   {t:'rooms', list}  {t:'mine', list}  {t:'rm', id, msg}  {t:'rhist', id, msgs}
// 알림: /ul/push/key → VAPID 공개키, /ul/push/sub {tok, sub} 구독 저장, /ul/push/peek {endpoint} → 알림에 띄울 글
import { hasBad } from './profanity.js';
import { risky } from './watch.js';

const b64u = b => btoa(String.fromCharCode(...new Uint8Array(b))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
const clean = (s, n) => String(s || '').replace(/[\u0000-\u001f\u007f]/g, '').trim().slice(0, n);
const MAX_ROOMS = 1000, KEEP = 100;

export class UlsanRoom {
  constructor(state, env) { this.state = state; this.env = env; this.recent = []; this.rooms = null; }
  async loadRooms() { if (!this.rooms) this.rooms = (await this.state.storage.get('rooms')) || {}; return this.rooms; }
  async saveRooms() { await this.state.storage.put('rooms', this.rooms); }
  sockets(name) { return this.state.getWebSockets().filter(ws => { const a = ws.deserializeAttachment(); return a && a.n === name; }); }
  send(ws, o) { try { ws.send(JSON.stringify(o)); } catch (e) {} }
  broadcast(obj, except) { const s = JSON.stringify(obj); for (const ws of this.state.getWebSockets()) { if (ws === except) continue; try { ws.send(s); } catch (e) {} } }
  roomList() { return Object.entries(this.rooms).map(([id, r]) => ({ id, title: r.title, n: r.members.length, max: r.max, owner: r.owner, lock: r.pw ? 1 : 0, at: r.last || r.created })).sort((a, b) => b.at - a.at); }
  admins() { return this.state.getWebSockets().filter(ws => { const a = ws.deserializeAttachment(); return a && a.adm; }); }
  count() { const s = new Set(); let g = 0; for (const ws of this.state.getWebSockets()) { const a = ws.deserializeAttachment(); if (a && a.guest) g++; else if (a) s.add(a.n); } this._g = g; return s.size; }
  sendCount() { const n = this.count(); for (const ws of this.admins()) this.send(ws, { t: 'cnt', n, guests: this._g || 0 }); }
  mine(name, watch) { return Object.entries(this.rooms).filter(([id, r]) => r.members.includes(name) || (watch && watch.includes(id))).map(([id, r]) => ({ id, title: r.title, n: r.members.length, max: r.max, lock: r.pw ? 1 : 0 })); }
  async addMsg(id, msg) { const k = 'msgs:' + id, msgs = (await this.state.storage.get(k)) || []; msgs.push(msg); while (msgs.length > KEEP) msgs.shift(); await this.state.storage.put(k, msgs); }

  async fetch(req) {
    const u = new URL(req.url);
    if (u.pathname === '/push/key') return Response.json({ key: (await this.vapid()).pub });
    if (u.pathname === '/push/sub') {
      const b = await req.json(); const name = b.name, sub = b.sub;
      if (!name || !sub || typeof sub.endpoint !== 'string' || !/^https:\/\//.test(sub.endpoint) || sub.endpoint.length > 600) return Response.json({ error: 'sub' }, { status: 400 });
      const k = 'subs:' + name, list = ((await this.state.storage.get(k)) || []).filter(s => s.endpoint !== sub.endpoint);
      list.push({ endpoint: sub.endpoint, at: Date.now() }); while (list.length > 4) list.shift();
      await this.state.storage.put(k, list);
      await this.state.storage.put('ep:' + (await this.hash(sub.endpoint)), { name, text: '', at: 0 });
      return Response.json({ ok: true });
    }
    if (u.pathname === '/push/peek') {
      const b = await req.json(); const v = b.endpoint ? await this.state.storage.get('ep:' + (await this.hash(b.endpoint))) : null;
      return Response.json(v && v.text ? { title: v.title || '울산', text: v.text, room: v.room || '' } : { title: '울산', text: '새 소식이 있어요', room: '' });
    }
    if (u.searchParams.get('guest') === '1' && req.headers.get('Upgrade') === 'websocket') {   // guests only watch: world chat and positions, no sending
      const pair = new WebSocketPair(), [client, server] = Object.values(pair);
      this.state.acceptWebSocket(server); server.serializeAttachment({ n: '', guest: 1 });
      const list = []; for (const ws of this.state.getWebSockets()) { const a = ws.deserializeAttachment(); if (a && a.n && a.p && !a.adm) list.push(Object.assign({ n: a.n, g: a.g }, a.p)); }
      await this.loadRooms(); this.send(server, { t: 'hi', me: '', guest: 1, list, recent: this.recent, mine: [] });
      return new Response(null, { status: 101, webSocket: client });
    }
    const name = u.searchParams.get('name'), gender = u.searchParams.get('g') || 'm', adm = u.searchParams.get('adm') === '1';
    if (req.headers.get('Upgrade') !== 'websocket' || !name) return new Response('ws only', { status: 400 });
    await this.loadRooms();
    const pair = new WebSocketPair(), [client, server] = Object.values(pair);
    for (const ws of this.sockets(name)) { this.send(ws, { t: 'no', why: 'dup' }); try { ws.close(4001, 'dup'); } catch (e) {} }   // one connection per character
    this.state.acceptWebSocket(server);
    server.serializeAttachment({ n: name, g: gender, last: 0, msgs: [], hid: 0, adm: adm ? 1 : 0, watch: [] });
    const list = [];
    for (const ws of this.state.getWebSockets()) { const a = ws.deserializeAttachment(); if (a && a.n !== name && a.p && !a.adm) list.push(Object.assign({ n: a.n, g: a.g }, a.p)); }
    const hi = { t: 'hi', me: name, list, recent: this.recent, mine: this.mine(name) };
    if (adm) { hi.adm = 1; hi.alerts = ((await this.state.storage.get('alerts')) || []).slice(-50); }
    this.send(server, hi);
    if (!adm) this.broadcast({ t: 'c', n: '안내', m: name + '님이 들어왔어요', at: Date.now(), sys: 1 }, null);   // the operator comes and goes quietly
    this.sendCount();
    return new Response(null, { status: 101, webSocket: client });
  }

  async webSocketMessage(ws, raw) {
    if (typeof raw !== 'string' || raw.length > 800) return;
    let m; try { m = JSON.parse(raw); } catch (e) { return; }
    const a = ws.deserializeAttachment(); if (!a) return;
    if (a.guest) { if (m.t === 'rl') { await this.loadRooms(); this.send(ws, { t: 'rooms', list: this.roomList() }); } else if (m.t !== 'vis') this.send(ws, { t: 'no', why: 'guest' }); return; }
    const now = Date.now();
    await this.loadRooms();
    if (m.t === 'p') {
      const p = { x: +m.x || 0, z: +m.z || 0, y: +m.y || 0, h: +m.h || 0, f: m.f ? 1 : 0 };
      if (!Object.values(p).every(Number.isFinite) || Math.abs(p.x) > 1e5 || Math.abs(p.z) > 1e5) return;
      if (now - a.last < 150) return;
      a.last = now; a.p = p; ws.serializeAttachment(a);
      if (a.adm) return;   // the operator is not shown to players
      this.broadcast(Object.assign({ t: 'p', n: a.n, g: a.g }, p), ws);   // everyone in the game gets everyone's position
      return;
    }
    if (m.t === 'gps') {   // the phone's real position (sent only after the player agreed to location use)
      const x = Math.round(+m.x), z = Math.round(+m.z); if (!Number.isFinite(x) || !Number.isFinite(z) || Math.abs(x) > 1e5 || Math.abs(z) > 1e5) return;
      a.gps = { x, z, at: now }; ws.serializeAttachment(a); return;
    }
    if (m.t === 'vis') { a.hid = m.h ? 1 : 0; ws.serializeAttachment(a); return; }
    if (m.t === 'c') {
      const text = clean(m.m, 120);
      if (!text && !m.loc) return;
      a.msgs = (a.msgs || []).filter(t => now - t < 10000);
      if (a.msgs.length >= 5) return this.send(ws, { t: 'no', why: 'fast' });
      if (hasBad(text) || (m.addr && hasBad(m.addr))) return this.send(ws, { t: 'no', why: 'bad' });
      let loc = null;
      if (m.loc) { if (!a.gps || now - a.gps.at > 120000) return this.send(ws, { t: 'no', why: 'noloc' }); loc = { x: a.gps.x, z: a.gps.z, a: clean(m.addr, 40) }; }   // only the phone's real position, sent just before
      a.msgs.push(now); ws.serializeAttachment(a);
      const msg = { n: a.n, g: a.g, m: text, at: now }; if (loc) msg.loc = loc;
      if (m.room) {
        const r = this.rooms[m.room]; if (!r || !(r.members.includes(a.n) || a.adm)) return this.send(ws, { t: 'no', why: 'room' });
        if (a.adm) msg.op = 1;
        await this.addMsg(m.room, msg); r.last = now; await this.saveRooms();
        this.toRoom(m.room, { t: 'rm', id: m.room, msg });
        await this.notify(r, m.room, a.n, r.title, (loc ? '📍 ' : '') + a.n + ': ' + (text || loc.a || '위치'));
        if (!a.adm) await this.watchMsg(text, a.n, '모임방 「' + r.title + '」', (await this.state.storage.get('msgs:' + m.room)) || []);
      } else {
        const out = Object.assign({ t: 'c' }, msg); if (a.adm) out.op = 1;
        this.recent.push(out); if (this.recent.length > 30) this.recent.shift();
        this.broadcast(out, null);
        if (!a.adm) await this.watchMsg(text, a.n, '전체 채팅', this.recent);
      }
      return;
    }
    if (m.t === 'rl') return this.send(ws, { t: 'rooms', list: this.roomList() });
    if (m.t === 'rc') {
      const title = clean(m.title, 30), max = Math.max(2, Math.min(100, Math.round(+m.max) || 10));
      if (title.length < 2) return this.send(ws, { t: 'no', why: 'title' });
      if (hasBad(title)) return this.send(ws, { t: 'no', why: 'bad' });
      if (Object.keys(this.rooms).length >= MAX_ROOMS) return this.send(ws, { t: 'no', why: 'full' });
      if (Object.values(this.rooms).filter(r => r.owner === a.n).length >= 3) return this.send(ws, { t: 'no', why: 'many' });
      const id = crypto.randomUUID().slice(0, 8);
      const pw = clean(m.pw, 20);
      this.rooms[id] = { title, max, owner: a.n, members: [a.n], created: now, last: now };
      if (pw) this.rooms[id].pw = await this.hash(id + ':' + pw);
      await this.saveRooms();
      this.send(ws, { t: 'mine', list: this.mine(a.n), open: id });
      this.send(ws, { t: 'rhist', id, msgs: [] });
      this.broadcast({ t: 'rooms', list: this.roomList() }, null);
      return;
    }
    if (m.t === 'rj') {
      const r = this.rooms[m.id]; if (!r) return this.send(ws, { t: 'no', why: 'gone' });
      if (a.adm && !r.members.includes(a.n)) {   // the operator looks in without joining, announcing or counting
        if (!a.watch.includes(m.id)) { a.watch.push(m.id); ws.serializeAttachment(a); }
        this.send(ws, { t: 'mine', list: this.mine(a.n, a.watch), open: m.id });
        return this.send(ws, { t: 'rhist', id: m.id, msgs: (await this.state.storage.get('msgs:' + m.id)) || [] });
      }
      if (!r.members.includes(a.n) && r.pw && (await this.hash(m.id + ':' + clean(m.pw, 20))) !== r.pw) return this.send(ws, { t: 'no', why: m.pw ? 'roompw' : 'needpw', id: m.id });
      if (!r.members.includes(a.n)) {
        if (r.members.length >= r.max) return this.send(ws, { t: 'no', why: 'max' });
        r.members.push(a.n); await this.saveRooms();
        const sys = { n: '안내', m: a.n + '님이 들어왔어요', at: now, sys: 1 };
        await this.addMsg(m.id, sys);
        this.toRoom(m.id, { t: 'rm', id: m.id, msg: sys });
        await this.notify(r, m.id, a.n, r.title, a.n + '님이 들어왔어요');
        this.broadcast({ t: 'rooms', list: this.roomList() }, null);
      }
      this.send(ws, { t: 'mine', list: this.mine(a.n), open: m.id });
      this.send(ws, { t: 'rhist', id: m.id, msgs: (await this.state.storage.get('msgs:' + m.id)) || [] });
      return;
    }
    if (m.t === 'rh') { const r = this.rooms[m.id]; if (!r || !(r.members.includes(a.n) || a.adm)) return; return this.send(ws, { t: 'rhist', id: m.id, msgs: (await this.state.storage.get('msgs:' + m.id)) || [] }); }
    if (m.t === 'rx') {
      const r = this.rooms[m.id]; if (!r) return;
      if (a.adm && !r.members.includes(a.n)) { a.watch = a.watch.filter(x => x !== m.id); ws.serializeAttachment(a); return this.send(ws, { t: 'mine', list: this.mine(a.n, a.watch) }); }
      r.members = r.members.filter(x => x !== a.n);
      if (!r.members.length) { delete this.rooms[m.id]; await this.state.storage.delete('msgs:' + m.id); }
      else { const sys = { n: '안내', m: a.n + '님이 나갔어요', at: now, sys: 1 }; await this.addMsg(m.id, sys); this.toRoom(m.id, { t: 'rm', id: m.id, msg: sys }); }
      await this.saveRooms();
      this.send(ws, { t: 'mine', list: this.mine(a.n) });
      this.broadcast({ t: 'rooms', list: this.roomList() }, null);
    }
  }
  toRoom(id, obj) { const r = this.rooms[id]; if (!r) return; const s = JSON.stringify(obj); for (const ws of this.state.getWebSockets()) { const a = ws.deserializeAttachment(); if (a && (r.members.includes(a.n) || (a.adm && a.watch && a.watch.includes(id)))) try { ws.send(s); } catch (e) {} } }
  /* 마약·불법거래·사기 낱말이 보이면 운영자에게 바로: 게임 안 알림 + 휴대폰 푸시, 앞뒤 대화와 함께 */
  async watchMsg(text, who, where, history) {
    const hit = risky(text); if (!hit) return;
    const ctx = history.slice(-10).map(x => ({ n: x.n, g: x.g, m: x.m, at: x.at, sys: x.sys }));
    const al = { at: Date.now(), cat: hit.cat, word: hit.word, who, where, text, ctx };
    const list = (await this.state.storage.get('alerts')) || []; list.push(al); while (list.length > 300) list.shift(); await this.state.storage.put('alerts', list);
    for (const ws of this.admins()) this.send(ws, { t: 'alert', al });
    const subs = (await this.state.storage.get('subs:' + (this.env.UL_ADMIN || '울산'))) || [];
    for (const s of subs) { const hk = 'ep:' + (await this.hash(s.endpoint)), st = (await this.state.storage.get(hk)) || {}; st.title = '🚨 ' + hit.cat + ' 의심 · ' + where; st.text = who + ': ' + text; st.room = ''; st.at = Date.now(); await this.state.storage.put(hk, st); await this.push(s.endpoint); }
  }

  /* web push: members who are not looking at the game get a notification (payload-less push; the service worker asks /push/peek what to show) */
  async notify(r, roomId, from, title, text) {
    const now = Date.now();
    for (const name of r.members) {
      if (name === from) continue;
      if (this.sockets(name).some(ws => !ws.deserializeAttachment().hid)) continue;   // looking at the game right now: the game itself chimes
      const subs = (await this.state.storage.get('subs:' + name)) || []; if (!subs.length) continue;
      const keep = [];
      for (const s of subs) {
        const hk = 'ep:' + (await this.hash(s.endpoint)), st = (await this.state.storage.get(hk)) || { name };
        st.title = title; st.text = text; st.room = roomId;
        const due = now - (st.at || 0) > 15000;   // at most one push every 15 s per phone
        if (due) st.at = now;
        await this.state.storage.put(hk, st);
        if (!due || (await this.push(s.endpoint))) keep.push(s);
      }
      if (keep.length !== subs.length) await this.state.storage.put('subs:' + name, keep);
    }
  }
  async push(endpoint) {
    try {
      const v = await this.vapid(), aud = new URL(endpoint).origin;
      const enc = o => b64u(new TextEncoder().encode(JSON.stringify(o)));
      const unsigned = enc({ typ: 'JWT', alg: 'ES256' }) + '.' + enc({ aud, exp: Math.floor(Date.now() / 1000) + 12 * 3600, sub: 'https://game.faceforking.com/ulsan/' });
      const key = await crypto.subtle.importKey('jwk', v.jwk, { name: 'ECDSA', namedCurve: 'P-256' }, false, ['sign']);
      const sig = await crypto.subtle.sign({ name: 'ECDSA', hash: 'SHA-256' }, key, new TextEncoder().encode(unsigned));
      const r = await fetch(endpoint, { method: 'POST', headers: { Authorization: 'vapid t=' + unsigned + '.' + b64u(sig) + ', k=' + v.pub, TTL: '86400', Urgency: 'high', 'Content-Length': '0' } });
      return !(r.status === 404 || r.status === 410);   // gone subscriptions are dropped
    } catch (e) { return true; }
  }
  async vapid() {   // generated once, kept only in this object's storage
    if (this._v) return this._v;
    let v = await this.state.storage.get('vapid');
    if (!v) {
      const kp = await crypto.subtle.generateKey({ name: 'ECDSA', namedCurve: 'P-256' }, true, ['sign', 'verify']);
      v = { jwk: await crypto.subtle.exportKey('jwk', kp.privateKey), pub: b64u(await crypto.subtle.exportKey('raw', kp.publicKey)) };
      await this.state.storage.put('vapid', v);
    }
    return (this._v = v);
  }
  async hash(s) { return b64u(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(s))).slice(0, 32); }

  async webSocketClose(ws, code) { const ga = ws.deserializeAttachment(); if (ga && ga.guest) { try { ws.close(1000, 'bye'); } catch (e) {} return this.sendCount(); }
    try { ws.close(code === 1005 || code === 1006 || !code ? 1000 : code, 'bye'); } catch (e) {}   // finish the close handshake so the phone notices at once
    const a = ws.deserializeAttachment(); if (a && !a.adm) this.broadcast({ t: 'bye', n: a.n }, ws); this.sendCount(); }
  async webSocketError(ws) { return this.webSocketClose(ws); }
}
