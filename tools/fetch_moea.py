#!/usr/bin/env python3
"""自動更新國營題庫：從台電「歷年新進職員試題解答」「歷年新進僱用人員(養成班)試題解答」抓 PDF → build_moea.py → docs/exams/moea/

用法：python3 fetch_moea.py --out docs/exams/moea --laws laws/index.json [--min-year 108] [--force]

做的事：
1. 讀兩個列表頁的「各年度」篩選，逐年列出所有 PDF（含畫面上的檔名）
2. 和 docs/exams/moea/seen.json 比對；沒有新檔案就直接結束（不改任何東西）
3. 有新檔案：把所有 PDF 下載到暫存資料夾，用 build_moea.build 轉成試卷
4. 只留法科相關的類組：科目名稱有「法」的類組整組都收（例如企管的管理學、經濟學也收），
   加上全類組共同科目（國文及英文、行政學概要與法律常識…）；純工程類組（電機、機械…）不收
5. 收進 docs/exams/moea/p/，重建 index.json 和 artfreq.json；原本已有的試卷不會被刪掉

台電網站擋住時（例如 403），印出警告並正常結束，不會弄壞現有題庫。
"""
import argparse, datetime, glob, hashlib, html, json, os, re, shutil, subprocess, sys, tempfile, time
import urllib.request, urllib.parse

HOST = 'https://www.taipower.com.tw'
PAGES = {'職員': '/2289/2544/2554/2556/', '僱用': '/2289/2544/2554/2557/'}
UA = 'Mozilla/5.0 (compatible; baizhi-liufa-bot/1.0; +https://keigo733-nn.github.io/study-system/)'
LAW = re.compile(r'法')

def get(url, binary=False, tries=3):
    """先用系統的 curl（Mac 內建的 curl 會自動補齊台電網站缺的中繼憑證；一樣會檢查憑證），不行再用 Python"""
    url = urllib.parse.quote(url, safe=':/?&=%#')     # 檔名有中文
    err = None
    for i in range(tries):
        if shutil.which('curl'):
            r = subprocess.run(['curl', '-fsSL', '--max-time', '90', '-H', 'Accept-Language: zh-TW,zh;q=0.9', url], capture_output=True)   # 用 curl 預設的身分，跟手動在終端機下載時一樣
            if r.returncode == 0:
                return r.stdout if binary else r.stdout.decode('utf-8', 'replace')
            err = RuntimeError(f'curl 失敗（{r.returncode}）：{r.stderr.decode("utf-8", "replace").strip()[:200]}')
        try:
            req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept-Language': 'zh-TW,zh;q=0.9'})
            with urllib.request.urlopen(req, timeout=60) as r:
                b = r.read()
                return b if binary else b.decode('utf-8', 'replace')
        except Exception as e:
            err = e
        time.sleep(3 * (i + 1))
    raise err

def year_filters(page_html, base):
    """列表頁上的「115年度、114年度…」篩選連結 → {年: 網址}"""
    out = {}
    for href, text in re.findall(r'href="([^"]*q_attribute=\d+[^"]*)"[^>]*>\s*(\d{2,3})年度\s*<', page_html):
        href = html.unescape(href)
        if not href.startswith(base): continue
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(href).query))
        out[int(text)] = f"{base}?Page=1&PageSize=1000&q_attribute={q['q_attribute']}"
    return out

def pdf_links(page_html):
    """[(網址, 畫面上的檔名)]；僱用人員的檔名常是一串數字，所以用畫面上的名字"""
    out = []
    for block in re.split(r'<span class="name">', page_html)[1:]:
        name = html.unescape(re.sub(r'<[^>]+>', '', block.split('</span>', 1)[0])).strip()
        for href in re.findall(r'href="(/media/[^"]+?\.pdf[^"]*)"', block.split('<span class="name">', 1)[0]):
            out.append((HOST + html.unescape(href), name))
    seen, uniq = set(), []
    for u, n in out:
        if u not in seen: seen.add(u); uniq.append((u, n))
    return uniq

def safe(name):
    return re.sub(r'[\\/:*?"<>|\s]+', '_', name)[:120] or 'file'

def list_all(min_year):
    found = []
    for kind, base in PAGES.items():
        top = get(HOST + base + '?Page=1&PageSize=1000')
        years = year_filters(top, base)
        if not years:
            title = (re.search(r'<title>([^<]*)', top, re.I) or [None, '（沒有標題）'])[1].strip()
            snippet = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', top))[:300]
            print(f'{kind} 列表頁收到的內容：長度 {len(top)}，標題「{title}」，開頭：{snippet}')
            raise RuntimeError(f'{kind} 列表頁找不到年度篩選（收到「{title}」，長度 {len(top)}）')
        for y in sorted(years, reverse=True):
            if y < min_year: continue
            links = pdf_links(get(HOST + years[y]))
            found += [(u, n, kind, y) for u, n in links]
            time.sleep(1)
        print(f'{kind}：{sum(1 for f in found if f[2] == kind)} 個 PDF（{min_year} 年以後）')
    return found

def keep_law(papers):
    """papers: [dict]。科目有「法」的類組整組收，加上全類組；其餘不收"""
    lawcls = set()
    for p in papers:
        if LAW.search(p['subject']):
            for c in p['classes']: lawcls.add((p['year'], p['level'], c))
    return [p for p in papers if LAW.search(p['subject']) or '全類組' in p['classes']
            or any((p['year'], p['level'], c) in lawcls for c in p['classes'])]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default='docs/exams/moea')
    ap.add_argument('--laws', default='laws/index.json')
    ap.add_argument('--min-year', type=int, default=108)
    ap.add_argument('--force', action='store_true', help='就算沒有新檔案也重建')
    a = ap.parse_args()
    seen_path = os.path.join(a.out, 'seen.json')
    seen = json.load(open(seen_path, encoding='utf-8')) if os.path.exists(seen_path) else {}

    try:
        files = list_all(a.min_year)
    except Exception as e:
        print(f'::warning::連不上台電試題頁（{e}），這次略過，現有國營題庫不變'); return 0
    new = [f for f in files if f[0] not in seen]
    print(f'新檔案 {len(new)} 個')
    if not new and not a.force:
        print('沒有新的國營試題'); return 0

    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import build_moea
    tmp = tempfile.mkdtemp(prefix='moea_')
    pdf_dir, out_tmp = os.path.join(tmp, 'pdf'), os.path.join(tmp, 'out')
    os.makedirs(pdf_dir)
    ok = 0
    for u, n, kind, y in files:                     # 全部重下載：同一份試卷的「題目」和「解答」要一起比較，才挑得出最完整的那份
        name = safe(n if re.search(r'\d{2,3}年', n) else f'{y}年度_{kind}_{n}')
        path = os.path.join(pdf_dir, name + '_' + hashlib.md5(u.encode()).hexdigest()[:6] + '.pdf')
        try:
            b = get(u, binary=True)
            if b[:4] != b'%PDF': print('不是 PDF，略過', n); continue
            open(path, 'wb').write(b); ok += 1
        except Exception as e:
            print('下載失敗，略過', n, e)
        time.sleep(0.5)
    print(f'下載 {ok}/{len(files)} 個 PDF')
    if not ok:
        print('::warning::一個 PDF 都沒下載成功，這次略過'); return 0

    build_moea.build(pdf_dir, out_tmp, a.laws)
    built = [json.load(open(f, encoding='utf-8')) for f in glob.glob(os.path.join(out_tmp, 'p', '*.json'))]
    keep = keep_law(built)
    os.makedirs(os.path.join(a.out, 'p'), exist_ok=True)
    added = 0
    for p in keep:
        dst = os.path.join(a.out, 'p', p['id'] + '.json')
        if not os.path.exists(dst): added += 1
        json.dump(p, open(dst, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print(f'解析 {len(built)} 份，法科相關 {len(keep)} 份（新增 {added} 份）')
    build_moea.rebuild(a.out, os.path.dirname(a.laws))

    now = datetime.date.today().isoformat()
    for u, n, kind, y in files: seen.setdefault(u, {'n': n, 'k': kind, 'y': y, 't': now})
    json.dump(seen, open(seen_path, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    shutil.rmtree(tmp, ignore_errors=True)
    return 0

if __name__ == '__main__':
    sys.exit(main())
