// 울산 · 알림 (게임을 꺼도 채팅방 새 글·입장 알림). 서버가 내용 없이 깨우면 무엇을 띄울지 물어본다.
const API = 'https://api.faceforking.com';
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(self.clients.claim()));
self.addEventListener('fetch', () => {});   // lets the browser offer 「앱 설치」; requests go to the network as usual
self.addEventListener('push', e => {
  e.waitUntil((async () => {
    let d = { title: '울산소통', text: '새 소식이 있어요', room: '' };
    try {
      const sub = await self.registration.pushManager.getSubscription();
      const r = await fetch(API + '/ul/push/peek', { method: 'POST', headers: { 'Content-Type': 'text/plain' }, body: JSON.stringify({ endpoint: sub ? sub.endpoint : '' }) });
      d = await r.json();
    } catch (x) {}
    await self.registration.showNotification(d.title || '울산소통', { body: d.text, tag: 'ul-' + (d.room || 'all'), renotify: true, icon: 'icon-v2.png', badge: 'icon-v2.png', data: { room: d.room }, vibrate: [120, 60, 120] });
  })());
});
self.addEventListener('notificationclick', e => {
  e.notification.close();
  const url = new URL('./' + (e.notification.data && e.notification.data.room ? '?room=' + e.notification.data.room : ''), self.registration.scope).href;
  e.waitUntil((async () => {
    const all = await self.clients.matchAll({ type: 'window', includeUncontrolled: true });
    for (const c of all) if (c.url.startsWith(self.registration.scope)) { c.postMessage({ room: e.notification.data && e.notification.data.room }); return c.focus(); }
    return self.clients.openWindow(url);
  })());
});
