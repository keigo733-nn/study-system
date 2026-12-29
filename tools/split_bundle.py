#!/usr/bin/env python3
"""
一次性：把「資料全包在裡面」的 docs/index.html（約 9.5MB）拆成
  docs/index.html          只有程式（約 0.5MB）
  docs/bundle/law-<雜湊>.json.gz     內建法規
  docs/bundle/exam-<雜湊>.json.gz    內建題庫
  docs/bundle/demoseed-<雜湊>.json.gz 示範版的虛構考生紀錄
  docs/demo.html           很小的轉址頁 → ./?demo=1（示範版改成共用 index.html 的程式）
  docs/sw.js               service worker：斷網也打得開

資料沒變時，檔名（雜湊）就不變；以後只改程式，git 每次只多存 index.html。
下載版（file:// 直接打開）用 tools/build_offline.py 把資料再包回去，產生單一檔。

用法：python3 tools/split_bundle.py docs/index.html docs/demo.html docs
"""
import base64, gzip, hashlib, json, os, re, sys

LOADER = r"""<script id="bzLoader">
/* 網站版：內建法規、題庫放在 bundle/ 的檔案裡（檔名帶雜湊，資料沒變就不用重新下載）。
   先把資料抓下來，再依序執行後面的程式（<script type="text/x-liufa">）。下載版由 tools/build_offline.py 包回單一檔。 */
(function () {
  var cfg = JSON.parse(document.getElementById('bzBundle').textContent);
  function gz(url) {
    return fetch(url).then(function (r) { if (!r.ok) throw new Error(url + ' ' + r.status); return r.arrayBuffer(); }).then(function (b) {
      var u = new Uint8Array(b);
      if (u[0] === 0x1f && u[1] === 0x8b) return new Response(new Blob([u]).stream().pipeThrough(new DecompressionStream('gzip'))).text();
      return new TextDecoder().decode(u);            // 伺服器已經幫忙解壓了
    });
  }
  function put(id, type, text) { var s = document.createElement('script'); s.id = id; s.type = type; s.textContent = text; document.body.appendChild(s); }
  var jobs = [
    gz(cfg.law).then(function (t) { window.__LAWTEXT = t; put('lawdata', 'application/octet-stream', ''); }),
    gz(cfg.exam).then(function (t) { put('examdata', 'application/json', t); })
  ];
  if (window.DEMO && cfg.seed) jobs.push(gz(cfg.seed).then(function (t) { put('demoseed', 'application/json', t); }));
  /* 程式要等整個網頁都收完才能跑。內建資料存過以後很快就讀好，網頁本身卻可能還在下載；太早跑會拿到只有半截的程式，畫面就一直停在「正在打開」 */
  var parsed = new Promise(function (ok) { if (document.readyState !== 'loading') ok(); else document.addEventListener('DOMContentLoaded', ok); });
  var SLOW = '今天開得比較慢。等太久的話可以重新載入，你的作答和筆記都還在。';
  function ask(t) {                                  // 還在「正在打開」的畫面：說明一下，給一顆重新載入的按鈕
    var m = document.getElementById('bootMsg'); if (!m || document.getElementById('bootRe')) return;
    var d = document.createElement('div'), b = document.createElement('button'); d.id = 'bootRe'; d.style.marginTop = '1.4em'; d.textContent = t;
    b.type = 'button'; b.className = 'btn primary'; b.textContent = '重新載入'; b.style.cssText = 'display:block;margin:.8em auto 0'; b.onclick = function () { location.reload(); };
    d.appendChild(b); m.appendChild(d);
  }
  setTimeout(function () { ask(SLOW); }, 25000);
  function again() {                                 // 網頁下載到一半斷線：自動再載入一次，還是不行就請使用者按
    var n = 9; try { n = +sessionStorage.getItem('bootTry') || 0; sessionStorage.setItem('bootTry', n + 1); } catch (e) {}
    if (n < 1) location.reload(); else ask('網頁只下載到一半就斷線了。你的作答和筆記都還在。');
  }
  var last = -1, same = 0, watch = setInterval(function () {   // 斷線時瀏覽器不會通知：8 秒都沒有再收到東西，就當作斷了
    if (document.readyState !== 'loading') return clearInterval(watch);
    var n = document.getElementsByTagName('*').length; document.querySelectorAll('script[type="text/x-liufa"]').forEach(function (s) { n += s.textContent.length; });
    if (n !== last) { last = n; same = 0; } else if (++same >= 8) { clearInterval(watch); again(); }
  }, 1000);
  function run() {
    if (!document.getElementById('bzEnd')) return again();
    try { sessionStorage.removeItem('bootTry'); } catch (e) {}
    setTimeout(function () { ask(SLOW); }, 10000);
    document.querySelectorAll('script[type="text/x-liufa"]').forEach(function (s) {
      var n = document.createElement('script'); n.textContent = s.textContent; s.replaceWith(n);
    });
    if ('serviceWorker' in navigator && /^https?:/.test(location.protocol)) navigator.serviceWorker.register('sw.js').catch(function () {});
  }
  Promise.all(jobs.map(function (p) { return p.catch(function (e) { console.warn('內建資料載入失敗，改用線上資料', e); }); })).then(function () { return parsed; }).then(run);
})();
</script>"""

SW = r"""/* 白紙六法 service worker：讓網站版斷網也打得開
   - 網頁（index.html、demo.html）：先連網拿最新的，連不上就用上次存的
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
  e.respondWith((async () => {
    const c = await caches.open(CACHE);
    try {
      const r = await fetch(req);
      if (r.ok) {
        await c.put(key, r.clone());
        if (key === 'index.html') e.waitUntil(r.clone().text().then(keep));
      }
      return r;
    } catch (err) {
      return (await c.match(key)) || (await c.match('index.html')) || Response.error();
    }
  })());
});
"""

DEMO_PAGE = """<!DOCTYPE html>
<html lang="zh-Hant"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>白紙六法（示範版）</title>
<script>location.replace('./?demo=1' + location.hash);</script>
<meta http-equiv="refresh" content="0;url=./?demo=1">
</head><body><p><a href="./?demo=1">打開白紙六法示範版 →</a></p></body></html>
"""


def sub1(s, a, b, what):
    n = s.count(a)
    if n != 1: raise SystemExit(f'{what}：找到 {n} 處（應該剛好 1 處）')
    return s.replace(a, b)


def grab(s, start, end_marker, what):
    i = s.find(start)
    if i < 0: raise SystemExit(f'{what}：找不到開頭')
    j = s.index(end_marker, i) + len(end_marker)
    return s[i:j]


def save(outdir, kind, data):
    h = hashlib.sha256(data).hexdigest()[:12]
    name = f'{kind}-{h}.json.gz'
    os.makedirs(os.path.join(outdir, 'bundle'), exist_ok=True)
    p = os.path.join(outdir, 'bundle', name)
    if not os.path.exists(p): open(p, 'wb').write(data)
    return 'bundle/' + name


def main(index, demo, outdir):
    s = open(index, encoding='utf-8').read()
    d = open(demo, encoding='utf-8').read()
    if 'id="bzBundle"' in s: raise SystemExit('index.html 已經拆過了')

    # ---- 1. 資料拆出去 ----
    m = re.search(r'<script id="lawdata" type="application/octet-stream">([^<]*)</script>\n?', s)
    law_gz = base64.b64decode(m.group(1).strip())
    assert law_gz[:2] == b'\x1f\x8b'
    m2 = re.search(r'<script id="examdata" type="application/json">(.*?)</script>\n?', s, re.S)
    exam_text = m2.group(1)
    json.loads(exam_text)
    m3 = re.search(r'<script id="demoseed" type="application/json">(.*?)</script>', d, re.S)
    seed_text = m3.group(1); json.loads(seed_text)
    cfg = {'law': save(outdir, 'law', law_gz),
           'exam': save(outdir, 'exam', gzip.compress(exam_text.encode(), 9, mtime=0)),
           'seed': save(outdir, 'demoseed', gzip.compress(seed_text.encode(), 9, mtime=0))}
    head, tail = s[:m.start()], s[m2.end():]
    assert m.end() == m2.start(), 'lawdata 和 examdata 應該相鄰'
    # 後面的程式全部延後到資料抓好才執行
    n_tail = len(re.findall(r'<script>', tail))
    tail = tail.replace('<script>', '<script type="text/x-liufa">')
    s = head + f'<script id="bzBundle" type="application/json">{json.dumps(cfg)}</script>\n' + LOADER + '\n' + tail

    # ---- 2. 示範版併進來：?demo=1 ----
    s = sub1(s, '<head>\n<meta charset="utf-8">\n',
             '<head>\n<meta charset="utf-8">\n<script>window.DEMO = /[?&]demo=1(&|#|$)/.test(location.search) || !!window.DEMO;</script>\n', 'head')
    s = sub1(s, '<link rel="canonical" href="https://keigo733-nn.github.io/study-system/">\n',
             '<link rel="canonical" href="https://keigo733-nn.github.io/study-system/">\n'
             '<script>if (window.DEMO) { document.title = \'白紙六法（示範版）\'; [\'link[rel=canonical]\', \'link[rel=manifest]\'].forEach(function (q) { var x = document.querySelector(q); if (x) x.remove(); });'
             ' var mr = document.createElement(\'meta\'); mr.name = \'robots\'; mr.content = \'noindex\'; document.head.appendChild(mr); }</script>\n', 'canonical')
    s = sub1(s, '<script>window.goatcounter={path:"白紙六法"}</script>',
             '<script>window.goatcounter={path:window.DEMO?"白紙六法（示範版）":"白紙六法"}</script>', 'goatcounter')
    ci = d.index('.demobar{'); cm = d.index('@media (max-width:700px){.demobar', ci)
    css = d[ci:cm] + d[cm:].split('\n', 1)[0] + '\n'
    s = sub1(s, "  .nav-a{font-size:.72rem}\n}\n", "  .nav-a{font-size:.72rem}\n}\n" + css, 'css 位置')
    seed_fn = grab(d, '/* ---------- 示範版：', '\n}\n', 'seedDemo')
    seed_fn = sub1(seed_fn, "      const seed = JSON.parse(document.getElementById('demoseed').textContent);",
                   "      const sel = document.getElementById('demoseed'); if (!sel) return res();\n      const seed = JSON.parse(sel.textContent);", 'seed guard')
    s = sub1(s, "let dbp = null;\nconst mem = Object.fromEntries(", "let dbp = null;\n" + seed_fn + "const mem = Object.fromEntries(", 'seedDemo 位置')
    s = sub1(s, "indexedDB.open('studydb', 3);", "indexedDB.open(window.DEMO ? 'studydb-demo' : 'studydb', 3);", 'db name')
    s = sub1(s, "      r.onsuccess = () => res(r.result);\n      r.onerror = () => {",
             "      r.onsuccess = () => window.DEMO ? seedDemo(r.result).then(() => res(r.result), () => res(r.result)) : res(r.result);\n      r.onerror = () => {", 'db onsuccess')
    bar = grab(d, "(() => {\n  const bar = document.createElement('div'); bar.className = 'demobar';", '})();', 'demobar')
    bar = bar.replace("(() => {\n  const bar", "(() => {\n  if (!window.DEMO) return;\n  const bar", 1)
    s = sub1(s, "\n\n__M[\"app\"] = {  };\n})();", "\n\n" + bar + "\n\n__M[\"app\"] = {  };\n})();", 'demobar 位置')

    # ---- 3. 法規內建資料改從 bundle 來 ----
    s = sub1(s, "  if (!el) return EMB = false;\n  const r = await fetch('data:application/gzip;base64,'",
             "  if (!el) return EMB = false;\n  if (window.__LAWTEXT) { const t = window.__LAWTEXT; window.__LAWTEXT = null; return EMB = JSON.parse(t); }   // 網站版：bundle 檔已經解好\n  const r = await fetch('data:application/gzip;base64,'", 'embedded()')

    open(os.path.join(outdir, 'index.html'), 'w', encoding='utf-8').write(s)
    open(os.path.join(outdir, 'demo.html'), 'w', encoding='utf-8').write(DEMO_PAGE)
    open(os.path.join(outdir, 'sw.js'), 'w', encoding='utf-8').write(SW)
    print('延後執行的程式', n_tail, '段；bundle', cfg)
    for k, v in cfg.items(): print(' ', v, os.path.getsize(os.path.join(outdir, v)))
    print('index.html', os.path.getsize(os.path.join(outdir, 'index.html')))


if __name__ == '__main__':
    main(*sys.argv[1:4])
