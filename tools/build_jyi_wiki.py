#!/usr/bin/env python3
"""
大法官解釋（釋字第 1～813 號）：維基文庫版 → 白紙六法用的資料（格式跟 build_jyi.py 一樣）

來源：維基文庫「司法院釋字第 n 號解釋」（依著作權法第 9 條屬公共領域；文字為司法院公布之原文轉錄）。
官方原文連結仍指向憲法法庭網站。

輸入：維基文庫 API 回傳的 JSON（一個或多個檔案，query.pages[].revisions[0].slots.main.content）
輸出（--out，預設 docs/jyi）：c/<k>.json（每 50 號一包，網站讀這個）、index.json、report.md；t/<號次>.json 是本機暫存

用法：python3 tools/build_jyi_wiki.py --laws laws/index.json --out docs/jyi 釋字維基/batch_*.json
"""
import argparse, json, os, re, sys, time, glob
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from jyi_refs import JYI_MAX                       # noqa: E402

PARSER_VERSION = 'w1'
OFFICIAL = 'https://cons.judicial.gov.tw/docdata.aspx?fid=100&id={}'
ID_BASE = 310181
CN = '〇一二三四五六七八九'
# 維基文庫頁面被改壞的號次（394 號的字號、日期、爭點欄被誤植成別號）
FIX = {394: {'date': '0850105', 'issue': '營造業管理規則及內政部函釋就營造業之裁罰規定，未經法律具體明確授權，違憲？'}}

def clean(s):
    """維基語法 → 純文字；<br> 換段"""
    s = re.sub(r'<ref[^>]*>.*?</ref>|<ref[^>]*/>', '', s, flags=re.S)
    s = re.sub(r'<!--.*?-->', '', s, flags=re.S)
    s = re.sub(r'\{\{\s*(?:Textquality|PD-[^}]*|footer[^}]*)[^{}]*\}\}', '', s, flags=re.I)
    for _ in range(3): s = re.sub(r'\{\{[^{}]*\}\}', '', s)
    s = re.sub(r'\[\[(?:[^\[\]|]*\|)?([^\[\]]*)\]\]', r'\1', s)
    s = re.sub(r'\[https?://\S+\s+([^\]]*)\]', r'\1', s)
    s = re.sub(r"'''?", '', s)
    s = re.sub(r'<br\s*/?>', '\n', s, flags=re.I)
    s = re.sub(r'</?(?:p|div|span|center|small|big|sup|sub|u|b|i|font|poem|table|tr|td|th)[^>]*>', '\n', s, flags=re.I)
    s = re.sub(r'<[^>]+>', '', s)
    s = s.replace('&nbsp;', ' ').replace('&lt;', '<').replace('&gt;', '>').replace('&amp;', '&')
    lines = [re.sub(r'^[\s　]+|[\s　]+$', '', l) for l in s.split('\n')]
    out = []
    for l in lines:
        if not l or re.match(r'^[\-=|{}:;*#]+$', l): continue
        out.append(l)
    return '\n'.join(out)

def sections(raw):
    sec, cur = {}, None
    for line in raw.split('\n'):
        m = re.match(r'^\s*==+\s*([^=]+?)\s*==+\s*$', line)
        if m: cur = m.group(1).strip(); sec[cur] = []; continue
        if cur is not None: sec[cur].append(line)
    return {k: '\n'.join(v) for k, v in sec.items()}

def roc_date(s):
    m = re.search(r'(\d{2,3})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日', s or '')
    return f'{int(m.group(1)):03d}{int(m.group(2)):02d}{int(m.group(3)):02d}' if m else ''

def parse(n, raw):
    sec = sections(raw)
    pick = lambda *ks: next((sec[k] for k in ks if k in sec), '')
    text = re.sub(r'^解釋全文[\s　]*', '', clean(pick('解釋文')))
    reason = clean(pick('理由書', '解釋理由書'))
    issue = clean(pick('解釋爭點')).replace('\n', '')
    if not issue:   # 新版頁面沒有「解釋爭點」，改用解釋字號後面的案名【…】
        m = re.search(r'【([^】]+)】', pick('解釋字號'))
        if m: issue = m.group(1).strip()
    # 先用內文的「解釋日期」（頁首偶有填錯，例如 52、726 號），沒有才用頁首
    date = roc_date(pick('解釋日期', '解釋公布日期', '解釋公布院令'))
    # 頁首：|y=2012|m=7|d=6、|year=..|month=..|day=..（西元）或 | 民=108 |月=10 |日=25（民國）
    m = None if date else re.search(r'\|\s*(?:y|year)\s*=\s*(\d{4})\s*\|\s*(?:m|month)\s*=\s*(\d{1,2})\s*\|\s*(?:d|day)\s*=\s*(\d{1,2})', raw)
    if m: date = f'{int(m.group(1)) - 1911:03d}{int(m.group(2)):02d}{int(m.group(3)):02d}'
    m = None if date else re.search(r'\|\s*民\s*=\s*(\d{2,3})\s*\|\s*月\s*=\s*(\d{1,2})\s*\|\s*日\s*=\s*(\d{1,2})', raw)
    if m: date = f'{int(m.group(1)):03d}{int(m.group(2)):02d}{int(m.group(3)):02d}'
    if n in FIX:   # 維基頁面內容有誤，手動修正
        date = FIX[n].get('date', date); issue = FIX[n].get('issue', issue)
    if not text: raise ValueError('找不到解釋文')
    return {'no': n, 'date': date, 'issue': issue, 'text': text, 'reason': reason,
            'url': OFFICIAL.format(ID_BASE + n), 'src': 'wikisource', 'pv': PARSER_VERSION}

def ref_keys(refs): return [f"{r['law']}|{r['art']}" for r in refs if r.get('art')]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--laws', default='laws/index.json')
    ap.add_argument('--out', default='docs/jyi')
    ap.add_argument('--force', action='store_true')
    ap.add_argument('files', nargs='+')
    a = ap.parse_args()
    from parse_exam import build_law_matcher
    find = build_law_matcher(a.laws)
    os.makedirs(os.path.join(a.out, 't'), exist_ok=True)
    got, bad, skipped = 0, {}, 0
    for fp in [f for pat in a.files for f in glob.glob(pat)]:
        try: d = json.load(open(fp, encoding='utf-8'))
        except ValueError: print('略過（不是 JSON，可能被限流）', os.path.basename(fp)); continue
        for p in d.get('query', {}).get('pages', []):
            m = re.match(r'司法院釋字第(\d+)號解釋$', p.get('title', ''))
            if not m: continue
            n = int(m.group(1))
            if p.get('missing') or not p.get('revisions'): bad[n] = '維基文庫沒有這一頁'; continue
            f = os.path.join(a.out, 't', f'{n}.json')
            if os.path.exists(f) and not a.force:
                try:
                    if json.load(open(f, encoding='utf-8')).get('pv') in (1, PARSER_VERSION): skipped += 1; continue
                except ValueError: pass
            try:
                x = parse(n, p['revisions'][0]['slots']['main']['content'])
                json.dump(x, open(f, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':')); got += 1
            except Exception as e:  # noqa: BLE001
                bad[n] = str(e)
    items = []
    for n in range(1, JYI_MAX + 1):
        f = os.path.join(a.out, 't', f'{n}.json')
        if not os.path.exists(f): continue
        d = json.load(open(f, encoding='utf-8'))
        r1 = ref_keys(find(d['text'])); r2 = [k for k in ref_keys(find(d.get('reason', ''))) if k not in r1]
        items.append({'no': n, 'd': d['date'], 'i': d['issue'], 'r': r1, 'r2': r2})
    json.dump({'updated': time.strftime('%Y-%m-%d %H:%M'), 'source': '司法院大法官解釋（文字取自維基文庫轉錄之原文）', 'count': len(items), 'items': items},
              open(os.path.join(a.out, 'index.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    # 網站讀的是 c/<k>.json（每 50 號一包，k = (號次-1)//50），t/ 只是本機暫存，不用上傳
    os.makedirs(os.path.join(a.out, 'c'), exist_ok=True); chunks = {}
    for n in range(1, JYI_MAX + 1):
        f = os.path.join(a.out, 't', f'{n}.json')
        if os.path.exists(f): chunks.setdefault((n - 1) // 50, {})[str(n)] = json.load(open(f, encoding='utf-8'))
    for k, v in chunks.items():
        json.dump(v, open(os.path.join(a.out, 'c', f'{k}.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    miss = [n for n in range(1, JYI_MAX + 1) if not os.path.exists(os.path.join(a.out, 't', f'{n}.json'))]
    rep = [f'# 大法官解釋資料（{time.strftime("%Y-%m-%d %H:%M")}，維基文庫）', '', f'- 這次新轉：{got} 號（已有略過 {skipped}）',
           f'- 已有資料：{len(items)} / {JYI_MAX} 號', f'- 沒有爭點的：{sum(1 for x in items if not x["i"])} 號',
           f'- 沒有理由書的：{sum(1 for n in range(1, JYI_MAX + 1) if os.path.exists(os.path.join(a.out, "t", f"{n}.json")) and not json.load(open(os.path.join(a.out, "t", f"{n}.json"), encoding="utf-8")).get("reason"))} 號',
           f'- 解釋文有引用法條的：{sum(1 for x in items if x["r"])} 號', '']
    if bad: rep += ['## 有問題的', ''] + [f'- 第 {n} 號：{e}' for n, e in sorted(bad.items())] + ['']
    if miss: rep += [f'## 還沒有資料：{len(miss)} 號', '', '、'.join(map(str, miss[:120])) + ('…' if len(miss) > 120 else ''), '']
    open(os.path.join(a.out, 'report.md'), 'w', encoding='utf-8').write('\n'.join(rep)); print('\n'.join(rep))

if __name__ == '__main__': main()
