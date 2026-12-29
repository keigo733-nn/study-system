#!/usr/bin/env python3
"""白紙六法 0.19.2：風格多一套「聖誕小屋」（雪白、松綠、聖誕紅、金色）。預設風格不變，記在這台裝置。
用法：python3 patch_xmas.py docs/index.html docs/demo.html（已經加過就跳過）"""
import sys

SKIN_OLD = '''{"id": "matcha", "name": "抹茶和室", "desc": "和紙米白、抹茶綠與朱紅印", "sw": ["#F2F0E4", "#5E7D3E", "#C9B48A", "#C0533A"]}];'''
SKIN_NEW = '''{"id": "matcha", "name": "抹茶和室", "desc": "和紙米白、抹茶綠與朱紅印", "sw": ["#F2F0E4", "#5E7D3E", "#C9B48A", "#C0533A"]}, {"id": "xmas", "name": "聖誕小屋", "desc": "雪白、松綠、聖誕紅與金色燈串", "sw": ["#F7F3EC", "#1F6B45", "#C9A24A", "#C62D3A"]}];'''

CSS_ANCHOR = ':root{--ok:light-dark(#2E7D4A,#9CD3A8);'
CSS_NEW = (':root[data-skin="xmas"]{color-scheme:light;--bg:#F7F3EC;--card:#FFFDF9;--field:#FFFFFF;--ink:#1F2A22;--sub:#5E6A60;--line:#E5DCCB;'
           '--red:#1F6B45;--red-soft:#E0EEE4;--on-accent:#FFFFFF;--seal:#C62D3A;--seal-soft:#F9E0E1;'
           '--bg-img:radial-gradient(circle,rgba(31,107,69,.10) 0 1.6px,transparent 2.2px),radial-gradient(circle,rgba(198,45,58,.09) 0 1.4px,transparent 2px),linear-gradient(180deg,#E2EEE5 0,rgba(247,243,236,0) 360px);'
           '--r:12px;--r-sm:8px;--bw:1px;--shadow:0 1px 2px rgba(30,60,40,.06),0 6px 18px rgba(30,60,40,.08);'
           '--display:"Noto Serif TC","Songti TC",serif;--body:"Noto Sans TC","PingFang TC","Microsoft JhengHei",system-ui,sans-serif;--wood:#C9A24A}\n'
           ':root[data-skin="xmas"] body{background-size:44px 44px,44px 44px,100% 360px;background-position:0 0,22px 22px,0 0;background-repeat:repeat,repeat,no-repeat}\n'
           ':root[data-skin="xmas"] body::before{content:"";position:fixed;top:0;left:0;right:0;height:4px;z-index:100;pointer-events:none;'
           'background:repeating-linear-gradient(90deg,#C62D3A 0 16px,#FFFDF9 16px 22px,#1F6B45 22px 38px,#FFFDF9 38px 44px,#C9A24A 44px 52px,#FFFDF9 52px 58px)}\n'
           '@media print{:root[data-skin="xmas"] body::before{display:none}}\n')

for p in sys.argv[1:]:
    s = open(p, encoding='utf-8').read()
    if '"id": "xmas"' in s: print(p, '已經加過，跳過'); continue
    assert s.count(SKIN_OLD) == 1, p
    s = s.replace(SKIN_OLD, SKIN_NEW)
    assert s.count(CSS_ANCHOR) == 1, p
    s = s.replace(CSS_ANCHOR, CSS_NEW + CSS_ANCHOR)
    s = s.replace('白紙系列共用的風格，挑出最適合長時間讀條文的幾套。', '白紙系列共用的風格，挑出最適合長時間讀條文的幾套，12 月多一套聖誕小屋。', 1)
    assert s.count("window.LIUFA_VERSION = '0.19.1・2026-12-10';") == 1, p
    s = s.replace("window.LIUFA_VERSION = '0.19.1・2026-12-10';", "window.LIUFA_VERSION = '0.19.2・2026-12-15';")
    s = s.replace("window.LIUFA_LOG = [\n", "window.LIUFA_LOG = [\n  ['12/15', ['風格多一套「🎄 聖誕小屋」：雪白底、松綠和聖誕紅，上面掛一條燈串。在設定頁「風格」或電腦版左下角挑，想換回來隨時可以換']],\n", 1)
    open(p, 'w', encoding='utf-8').write(s); print(p, 'OK')
