#!/usr/bin/env python3
"""白紙六法 0.18.0：加上「卡片」分頁。用法：python3 patch_cards.py docs/index.html docs/demo.html（已經加過就跳過）"""
import sys, os
HERE = os.path.dirname(os.path.abspath(__file__))
CARDS = open(os.path.join(HERE, 'cards.js'), encoding='utf-8').read()
CSS = '.cd-bar{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin:0 0 12px}\n.cd-card{max-width:760px}\n.cd-src{display:flex;justify-content:space-between;gap:10px;font-size:.85rem;color:var(--sub);margin-bottom:10px}\n.cd-q{font-family:var(--serif);font-size:1.15rem;line-height:2.1;padding:6px 2px 4px}\n.cd-q b,.cd-q strong{font-weight:700}\n.cdb{display:inline-block;min-height:1.5em;line-height:1.5;vertical-align:baseline;margin:0 3px;padding:0 6px;border-bottom:2px solid var(--red);background:var(--red-soft);border-radius:4px 4px 0 0;cursor:pointer;text-align:center;color:transparent}\n.cdb.on{color:var(--red);font-weight:700;cursor:default}\n.cd-tip{margin:10px 0}\n.cd-act{gap:8px;flex-wrap:wrap}\n.cd-how{text-align:left;display:inline-block;margin:0 0 8px;line-height:1.9}\n.cd-notes{list-style:none;margin:0;padding:0}\n.cd-notes li{display:flex;justify-content:space-between;align-items:center;gap:10px;padding:8px 0;border-top:1px solid var(--line)}'
REPS = [
  ('/* ===== app.js ===== */', CARDS + '/* ===== app.js ===== */'),
  ('const review = __M["review"];\n', 'const review = __M["review"];\nconst cards = __M["cards"];\n'),
  ('const PAGES = { home, notes, laws: lawpage, exam, review, points, print, settings: settingsPage };', 'const PAGES = { home, notes, laws: lawpage, exam, review, cards, points, print, settings: settingsPage };'),
  ('  review.badge();\n  try { await current.mount(view, param); }', '  review.badge(); cards.badge();\n  try { await current.mount(view, param); }'),
  ('<b class="nav-n" id="rvN" hidden></b></a>\n', '<b class="nav-n" id="rvN" hidden></b></a>\n    <a class="nav-a" data-page="cards" href="#cards"><svg viewBox="0 0 24 24"><path d="M4 7h12v13H4z M8 4h12v13"/><path d="M7 12h6 M7 15h4"/></svg><span>卡片</span><b class="nav-n" id="cdN" hidden></b></a>\n'),
  ("['bold', '<b>B</b>', '粗體（背誦卡列印時會變成填空）Ctrl+B'],", "['bold', '<b>B</b>', '挖空：粗體字會變成「卡片」和背誦卡的填空 Ctrl+B'],"),
  ('.done-card{text-align:center}', '.done-card{text-align:center}\n' + CSS),
  ('<br>粗體的關鍵字在列印「背誦卡」時會變成填空。</p>', '<br>粗體或用【】括起來的字會變成填空，自動做成「卡片」排複習，也能列印成背誦卡。</p>'),
  ('        <button class="btn small" type="button" id="nPrint">列印</button>', '        <button class="btn small" type="button" id="nCards" title="粗體字、【】括起來的字會變成填空卡">練卡片</button>\n        <button class="btn small" type="button" id="nPrint">列印</button>'),
  ("  $('#nPrint').onclick = async () => {", """  $('#nCards').onclick = async () => {
    await flush();
    if (!__M["cards"].countOf(n)) { toast('這則筆記還沒有填空：選取關鍵字按 B（Ctrl+B），或用【】括起來'); return; }
    location.hash = '#cards?note=' + encodeURIComponent(n.id);
  };
  $('#nPrint').onclick = async () => {"""),
  ("window.LIUFA_VERSION = '0.17.2・2026-12-06';", "window.LIUFA_VERSION = '0.18.0・2026-12-10';"),
  ("window.LIUFA_LOG = [\n", "window.LIUFA_LOG = [\n  ['12/10', ['新增「卡片」：筆記裡的粗體字、用【】括起來的字會自動變成填空卡，照 1→3→7→14→30→60 天排複習；想不起來的明天再考','筆記頁多一顆「練卡片」，可以只練這一則筆記']],\n"),
]
for f in sys.argv[1:]:
    s = open(f, encoding='utf-8').read()
    if '/* ===== cards.js ===== */' in s: print(f, '已經有卡片了，跳過'); continue
    for a, b in REPS:
        if s.count(a) != 1: sys.exit(f'{f}：找不到（或不只一處）：{a[:60]}')
        s = s.replace(a, b, 1)
    open(f, 'w', encoding='utf-8').write(s); print(f, 'OK')
