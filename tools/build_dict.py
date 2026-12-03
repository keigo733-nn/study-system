#!/usr/bin/env python3
"""
法律百科「法律辭典」→ 白紙六法的小辭典資料
來源：法律百科 https://www.legis-pedia.com/dictionary（CC BY-NC 3.0 台灣，2026-05-01 起停止更新）
輸入：每個名詞頁面的 HTML（檔名＝名詞編號.html）
輸出（--out，預設 docs/dict）：index.json（名詞清單）、c/<k>.json（每 100 個一包的解釋）
"""
import argparse, glob, html, json, os, re, time

def text_of(frag):
    frag = re.sub(r'<img[^>]*>', '', frag)
    frag = re.sub(r'<sup[^>]*>.*?</sup>', '', frag, flags=re.S)                 # 註腳標記 [1]
    refs = []
    def link(m):
        i = m.group(1); refs.append(int(i)); return '\x01' + i + '\x02' + m.group(2) + '\x03'
    frag = re.sub(r'<a[^>]*href="/dictionary/(\d+)"[^>]*>(.*?)</a>', link, frag, flags=re.S)
    frag = re.sub(r'<(?:p|li|h\d|div|br|tr)[^>]*>', '\n', frag)
    frag = re.sub(r'<[^>]+>', '', frag)
    t = html.unescape(frag).replace('\xa0', ' ')
    t = re.sub(r'<[^>\n]*>?', '', t)                                                   # 原文裡被跳脫的殘留標籤（例如 &lt;div class=…）
    t = re.sub(r'[ \t　]+\n', '\n', t); t = re.sub(r'\n[ \t　]+', '\n', t); t = re.sub(r'\n{2,}', '\n', t).strip()
    t = '\n'.join(x for x in t.split('\n') if not re.match(r'^(圖\s*\d+[\u3000 ]|資料來源[：:])', x))   # 圖說（圖不收）；有些頁面把內文誤包在圖說裡，所以只拿掉「圖1」「資料來源」這兩行
    t = t.strip()
    t = re.sub(r'\x01(\d+)\x02(.*?)\x03', lambda m: '〔' + m.group(1) + '|' + re.sub(r'\s+', '', m.group(2)) + '〕', t)   # 內部連結：〔編號|文字〕
    return t, sorted(set(refs))

def parse(path):
    s = open(path, encoding='utf-8').read()
    tid = int(os.path.basename(path).split('.')[0])
    m = re.search(r'<h1[^>]*>(.*?)</h1>', s, re.S)
    title = re.sub(r'\s+', '', html.unescape(re.sub(r'<[^>]+>', '', m.group(1)))) if m else ''
    names = dict(re.findall(r'id="([^"]+)-tab"\s+data-toggle="tab"\s+href="#[^"]*"[^>]*>\s*([^<]+?)\s*</a>', s))
    tabs = []
    starts = [m for m in re.finditer(r'<div class="tab-pane[^"]*"\s+id="([^"]+)"', s)]
    for i, m in enumerate(starts):
        seg = s[m.end(): starts[i + 1].start() if i + 1 < len(starts) else len(s)]
        c = re.search(r'<div class="one-dict-content[^"]*">', seg)
        if not c: continue
        body = seg[c.end():]
        cut = min([x for x in (body.find('<section class="footnotes">'), body.find('one-dict-refer'), body.find('<div class="tab-pane')) if x >= 0] or [len(body)])
        t, refs = text_of(body[:cut])
        if t: tabs.append({'n': names.get(m.group(1), '通用'), 'x': t, 'r': refs})
    ref = s[s.find('one-dict-refer'):] if 'one-dict-refer' in s else ''
    ref = ref[:ref.find('page-right-col')] if ref else ''
    by = [re.sub(r'[\s．.]+$', '', re.sub(r'\s+', '', html.unescape(x))) for x in re.findall(r"<a class='btn[^>]*>\s*([^<]+?)\s*<span", ref)]
    return {'id': tid, 't': title, 'tabs': tabs, 'by': [x for x in dict.fromkeys(by) if x]}

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--out', default='docs/dict'); ap.add_argument('files', nargs='+'); a = ap.parse_args()
    items, bad = [], []
    for f in sorted(set(x for p in a.files for x in glob.glob(p)), key=lambda x: int(os.path.basename(x).split('.')[0])):
        try:
            d = parse(f)
            if d['t'] and d['tabs']: items.append(d)
            else: bad.append(os.path.basename(f))
        except Exception as e: bad.append(os.path.basename(f) + ' ' + str(e))
    items.sort(key=lambda d: d['id'])
    os.makedirs(os.path.join(a.out, 'c'), exist_ok=True)
    for k in range(0, len(items), 100):
        json.dump({str(d['id']): d for d in items[k:k + 100]}, open(os.path.join(a.out, 'c', f'{k // 100}.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    idx = [{'id': d['id'], 't': d['t'], 'c': i // 100, 'f': [t['n'] for t in d['tabs']]} for i, d in enumerate(items)]
    json.dump({'updated': time.strftime('%Y-%m-%d'), 'source': '法律百科・法律辭典（CC BY-NC 3.0 台灣，2026 年 5 月起停止更新）', 'url': 'https://www.legis-pedia.com/dictionary/',
               'count': len(idx), 'items': idx}, open(os.path.join(a.out, 'index.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print('名詞', len(items), '略過', len(bad), bad[:10])

if __name__ == '__main__': main()
