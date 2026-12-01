#!/usr/bin/env python3
"""
憲法法庭判決（111 年起的憲判字）：維基文庫版 → 白紙六法用的資料

來源：維基文庫「憲法法庭○年憲判字第○號判決」（裁判書依著作權法第 9 條不受著作權保護）。
只收判決本文（主文、理由）；意見書、裁定不收。

輸入：維基文庫 API 回傳的 JSON（query.pages[].revisions[0].slots.main.content）
輸出（--out，預設 docs/jyi）：xp.json
  {updated, source, count, items: {"111-1": {y, n, date, name, main, reason, r, r2, url}}}
  r＝主文提到的條文、r2＝理由另外提到的條文（格式跟釋字一樣：「法規名|條號」）

用法：python3 tools/build_xp_wiki.py --laws laws/index.json --out docs/jyi 憲判字維基/x_*.json
"""
import argparse, json, os, re, sys, time, glob
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_jyi_wiki import clean, ref_keys      # noqa: E402

WIKI = 'https://zh.wikisource.org/wiki/{}'
TITLE = re.compile(r'^憲法法庭(\d{3})年憲判字第(\d+)號判決$')
# 判決本文結束的地方：日期獨立一行、審判長簽名、主筆記載、立場表
END = re.compile(r'^\s*(?:中\s*華\s*民\s*國[\s0-9０-９年月日]+|.*憲法法庭\s*審判長.*|本判決由.*主筆.*|大法官就主文所採立場.*|<p style.*|\{\{\s*(?:right|align|letter-spacing).*)$', re.M)


def param(raw, k):
    m = re.search(r'\|\s*' + k + r'\s*=\s*([^\n|}]*)', raw)
    return m.group(1).strip() if m else ''


def block(raw, name):
    """從「== 名稱 ==」到下一個同層（==）標題；底下的 === 小標 === 保留成一般段落"""
    m = re.search(r'^==\s*' + name + r'\s*==\s*$', raw, re.M)
    if not m:
        return ''
    rest = raw[m.end():]
    nxt = re.search(r'^==[^=].*?[^=]==\s*$', rest, re.M)
    body = rest[:nxt.start()] if nxt else rest
    e = END.search(body)
    if e:
        body = body[:e.start()]
    body = re.sub(r'^=+\s*(.*?)\s*=+\s*$', r'\1', body, flags=re.M)   # 小標變段落
    body = re.sub(r'\{\|.*?\|\}', '', body, flags=re.S)                # 表格（附表）不收
    return clean(body)


def parse(raw):
    y, n = param(raw, '案年'), param(raw, '案號')
    yy, mm, dd = param(raw, '年'), param(raw, '月'), param(raw, '日')
    date = f'{int(yy):03d}{int(mm):02d}{int(dd):02d}' if yy.isdigit() and mm.isdigit() and dd.isdigit() else ''
    main, reason = block(raw, '主文'), block(raw, '理由')
    if not main:
        raise ValueError('找不到主文')
    return {'y': int(y), 'n': int(n), 'date': date, 'name': param(raw, '案名'), 'main': main, 'reason': reason}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--laws', default='laws/index.json')
    ap.add_argument('--out', default='docs/jyi')
    ap.add_argument('files', nargs='+')
    a = ap.parse_args()
    from parse_exam import build_law_matcher
    find = build_law_matcher(a.laws)
    items, bad = {}, []
    for f in sorted(set(x for p in a.files for x in glob.glob(p))):
        try:
            d = json.load(open(f, encoding='utf-8'))
        except ValueError:
            print('略過（不是 JSON，可能被限流）', os.path.basename(f)); continue
        for p in d.get('query', {}).get('pages', []):
            m = TITLE.match(p.get('title', ''))
            if not m or 'revisions' not in p:
                continue
            try:
                x = parse(p['revisions'][0]['slots']['main']['content'])
            except Exception as e:
                bad.append((p['title'], str(e))); continue
            k = f"{m.group(1)}-{m.group(2)}"
            x['y'], x['n'] = int(m.group(1)), int(m.group(2))
            r1 = ref_keys(find(x['main'])); x['r'] = r1
            x['r2'] = [k2 for k2 in ref_keys(find(x['reason'])) if k2 not in r1]
            x['url'] = WIKI.format(p['title'])
            items[k] = x
    keys = sorted(items, key=lambda k: tuple(map(int, k.split('-'))))
    os.makedirs(a.out, exist_ok=True)
    json.dump({'updated': time.strftime('%Y-%m-%d %H:%M'), 'source': '憲法法庭判決（文字取自維基文庫轉錄之原文）',
               'count': len(keys), 'items': {k: items[k] for k in keys}},
              open(os.path.join(a.out, 'xp.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    by = {}
    for k in keys:
        by.setdefault(k.split('-')[0], []).append(int(k.split('-')[1]))
    print(f'憲判字：{len(keys)} 號')
    for y, ns in by.items():
        miss = [i for i in range(1, max(ns) + 1) if i not in ns]
        print(f'  {y} 年：第 1～{max(ns)} 號' + (f'，缺 {miss}' if miss else ''))
    for t, e in bad:
        print('  ✗', t, e)


if __name__ == '__main__':
    main()
