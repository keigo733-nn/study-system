/* 白紙六法 service worker：讓網站版斷網也打得開
   - 網頁（index.html、demo.html）：先連網拿最新的；連不上、或訊號太差等超過 4 秒，就用上次存的（新的抓到會存起來，下次打開就是新的）
   - bundle/ 裡的內建資料：檔名帶雜湊、內容不會變，存過就直接用
   - 其他（法規、題庫的 JSON）不經過這裡，程式自己會存在 IndexedDB */
const CACHE = 'liufa-v1';
const bundleUrls = html => {
  const m = html.match(/<script id="bzBundle" type="application\/json">([^<]*)<\/script>/);
  if (!m) return [];
  try { return Object.values(JSON.parse(m[1])).map(u => new URL(u, self.registration.scope).href); } catch (e) { return []; }
};
async function keep(html) {                       // 存好這一版要用的資料，刪掉舊版的
  const c = await caches.open(CACHE), want = bundleUrls(html);
  for (const u of want) if (!(await c.match(u))) { try { const r = await fetch(u); if (r.ok) await c.put(u, r); } catch (e) {} }
  if (!want.length) return;
  for (const k of await c.keys()) if (k.url.includes('/bundle/') && !want.includes(k.url)) await c.delete(k);
}
self.addEventListener('install', e => {
  e.waitUntil((async () => {
    const c = await caches.open(CACHE);
    const r = await fetch('index.html', { cache: 'reload' });
    if (r.ok) { await c.put('index.html', r.clone()); await keep(await r.text()); }
    for (const u of ['demo.html', 'manifest.webmanifest', 'icon-192.png', 'icon-512.png']) { try { await c.add(u); } catch (e) {} }
    self.skipWaiting();
  })());
});
self.addEventListener('activate', e => e.waitUntil(self.clients.claim()));
self.addEventListener('fetch', e => {
  const req = e.request; if (req.method !== 'GET') return;
  const url = new URL(req.url), scope = new URL(self.registration.scope);
  if (url.origin !== scope.origin || !url.pathname.startsWith(scope.pathname)) return;
  const rel = url.pathname.slice(scope.pathname.length);
  if (rel.startsWith('bundle/')) {
    e.respondWith(caches.open(CACHE).then(c => c.match(req).then(hit => hit || fetch(req).then(r => { if (r.ok) c.put(req, r.clone()); return r; }))));
    return;
  }
  if (!(rel === '' || rel === 'index.html' || rel === 'demo.html')) return;   // 只管這兩個網頁
  const key = rel === 'demo.html' ? 'demo.html' : 'index.html';
  const net = (async () => {                     // 從網路拿，順便存起來
    const r = await fetch(req);
    if (r.ok) {
      const c = await caches.open(CACHE), t = key === 'index.html' ? r.clone() : null;
      await c.put(key, r.clone());
      if (t) e.waitUntil(t.text().then(keep));
    }
    return r;
  })();
  e.waitUntil(net.catch(() => {}));
  e.respondWith((async () => {
    const c = await caches.open(CACHE), old = (await c.match(key)) || (await c.match('index.html'));
    if (!old) return net;
    try { return (await Promise.race([net, new Promise(r => setTimeout(r, 4000))])) || old; } catch (err) { return old; }
  })());
});
