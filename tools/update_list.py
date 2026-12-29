#!/usr/bin/env python3
"""
更新考選部的試卷清單 data/ExamQandA_Csv.csv.gz。

  python3 tools/update_list.py --csv data/ExamQandA_Csv.csv.gz [--full] [--url 整份清單的下載網址] [--pages 測試用的網頁資料夾]

清單原本是從政府資料開放平臺（https://data.gov.tw/dataset/170565）下載的整份 CSV，
但 GitHub 的主機連不到放那份 CSV 的 wwwc.moex.gov.tw，所以平常改從考選部「考畢試題查詢平臺」
（https://wwwq.moex.gov.tw/exam/wFrmExamQandASearch.aspx，試題 PDF 也在那裡）讀：
  每次：看考試選單有沒有新的考試，有就把那一場的試卷加進清單。
  每天一次（或加 --full）：把今年、去年下半年的考試重看一遍，補上後來才公布的答案和更正答案。
只會加新的、換成更正答案，不會刪掉清單原本就有的試卷。網頁的筆數跟它自己寫的「共 N 科目」對不起來，那一場就先不動。
有設定 --url（儲存庫變數 CSV_URL）就先試著下載整份 CSV，成功的話以它為準。

成功的日期記在 data/list_checked.txt（清單有變、或隔了 6 天以上才改寫，免得每次都多一筆紀錄）。
超過 21 天都沒有成功，加 --alarm 會讓工作顯示失敗（一天最多一次），GitHub 會寄信通知，才不會默默停在舊清單。
"""
import argparse, collections, csv, datetime, gzip, html, io, os, re, sys, time, urllib.request

BASE = 'https://wwwq.moex.gov.tw/exam/'
PAGE = BASE + 'wFrmExamQandASearch.aspx'
UA = 'Mozilla/5.0 (study-system exam bank; contact via repository issues)'
FIELDS = ('考試年度', '考試代碼', '考試名稱', '等級代碼', '等級分類', '考試及等別', '類科代碼', '類科組別', '節次', '科目全名',
          '試題型態', '試題網址', '測驗式試題答案網址', '備註')
NEED = ('考試年度', '考試代碼', '考試名稱', '等級分類', '類科組別', '科目全名', '試題型態', '試題網址', '測驗式試題答案網址')
NUM = '一二三四五'


def download(url, tries=3, timeout=60):
    err = None
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': UA}), timeout=timeout) as r:
                return r.read()
        except Exception as e:
            err = e; time.sleep(0 if i == tries - 1 else 10 * (i + 1))
    raise RuntimeError(f'下載失敗：{err}')


def decode(raw):
    if raw[:2] == b'\x1f\x8b':
        raw = gzip.decompress(raw)
    for enc in ('utf-8-sig', 'cp950'):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            pass
    raise RuntimeError('清單的文字編碼認不出來')


def read_rows(text):
    rd = csv.DictReader(io.StringIO(text.lstrip('\ufeff')))
    miss = [k for k in NEED if k not in (rd.fieldnames or [])]
    if miss:
        raise RuntimeError('清單缺少欄位：' + '、'.join(miss) + '（考選部可能改了格式）')
    return [r for r in rd if (r['考試代碼'] or '').strip()]


def dump_rows(rows):
    out = io.StringIO(); w = csv.writer(out, quoting=csv.QUOTE_ALL, lineterminator='\r\n')
    out.write(','.join(FIELDS) + '\r\n')
    for r in rows:
        w.writerow([r.get(k) or '' for k in FIELDS])
    return out.getvalue()


# ---------- 考畢試題查詢平臺的網頁 ----------
clean = lambda s: html.unescape(re.sub(r'<[^>]+>', '', s)).strip()


def exam_codes(page):
    """考試選單：{考試代碼: 簡稱}"""
    return {c: clean(n) for c, n in re.findall(r'<option[^>]*value="(\d{6})"[^>]*>(.*?)</option>', page, re.S)}


def parse_exam(page, code):
    """一場考試的網頁 → [{類科代碼、考試及等別、類科組別、科目全名、Q、S、M}]"""
    m = re.search(r'class="link_1Ua"></td><td[^>]*>(.*?)</td>', page, re.S)
    if not m:
        raise RuntimeError('網頁裡找不到考試名稱（可能改版了）')
    exam, cur, out = clean(m.group(1)), None, []
    for m in re.finditer(r'id="[^"]*chk_' + code + r'_(\w+)" type="checkbox"(.*?)</table>', page, re.S):
        key, body = m.groups()
        lab = re.search(r'<label[^>]*>(.*?)</label>', body, re.S)
        if not lab:
            raise RuntimeError(f'{key} 找不到名稱（可能改版了）')
        lab = clean(lab.group(1))
        if '_' not in key:                                      # 「高考三級_一般行政」
            lv, _, cls = lab.partition('_'); cur = (key, lv, cls or lv); continue
        if not cur or key.split('_')[0] != cur[0]:
            raise RuntimeError(f'{key} 不在它的類科底下（可能改版了）')
        r = {'考試名稱': exam, '類科代碼': cur[0], '考試及等別': cur[1], '類科組別': cur[2], '科目全名': lab}
        for t, c, k, s, q in re.findall(r'href="wHandExamQandA_File\.ashx\?t=([QSM])&(?:amp;)?code=(\d{6})&(?:amp;)?c=(\w+)&(?:amp;)?s=(\w+)&(?:amp;)?q=(\w+)"', body):
            if c == code:
                r[t] = f'{BASE}wHandExamQandA_File.ashx?t={t}&code={c}&c={k}&s={s}&q={q}'
        out.append(r)
    m = re.search(r'共\s*\d+\s*考試\s*\d+\s*類科\s*(\d+)\s*科目', page)
    if not m or int(m.group(1)) != len(out) or not out:
        raise RuntimeError(f'網頁寫共 {m.group(1) if m else "？"} 科目，讀到 {len(out)} 科目')
    return out


def level_map(rows):
    """「考試及等別」→（等級分類, 等級代碼）：照清單原本的寫法，近幾年的優先"""
    c = collections.defaultdict(collections.Counter)
    for r in rows:
        c[r['考試及等別'].strip()][(r['等級分類'], r['等級代碼'])] += 100 if int(r['考試年度'] or 0) >= 110 else 1
    return {k: v.most_common(1)[0][0] for k, v in c.items()}


def level_of(name, known):
    if name in known:
        return known[name]
    m = re.search(r'([一二三四五])等(?:考試)?$', name)
    if m:
        return m.group(1) + '等考試', str(NUM.index(m.group(1)) + 1)
    if re.search(r'(高等考試|高考|高等)$', name):
        return '專技高考', '3'
    if re.search(r'(普通考試|普考)$', name):
        return '專技普考', '4'
    print(f'::warning::沒看過的等級「{name}」，先照原文放'); return name, ''


def kind_of(subject, has_answer):
    if not has_answer:
        return '申論題'
    return '混合題' if re.search(r'作文|公文|翻譯|申論|與測驗|簡答', subject) else '測驗題'


def merge(rows, code, found, known):
    """把一場考試讀到的試卷併進清單。回傳（新增幾列, 換答案幾列）"""
    by = collections.defaultdict(list)
    for r in rows:
        if r['考試代碼'] == code:
            by[(r['試題網址'].strip(), r['類科代碼'])].append(r)
    new = upd = 0
    for x in found:
        if 'Q' not in x:
            continue
        ans = x.get('M') or x.get('S') or ''; old = by.get((x['Q'], x['類科代碼']))
        if old:
            for r in old:
                had = r['測驗式試題答案網址'].strip()
                if ans and ans != had and not ('t=M' in had and 't=M' not in ans):     # 已經有更正答案的，不會換回舊的
                    r['測驗式試題答案網址'] = ans; r['備註'] = '更正答案' if 'M' in x else r['備註']; upd += 1
                    if r['試題型態'] == '申論題':
                        r['試題型態'] = kind_of(x['科目全名'], True)
            continue
        lv, n = level_of(x['考試及等別'], known)
        rows.append({'考試年度': str(int(code[:3])), '考試代碼': code, '考試名稱': x['考試名稱'], '等級代碼': n, '等級分類': lv,
                     '考試及等別': x['考試及等別'], '類科代碼': x['類科代碼'], '類科組別': x['類科組別'], '節次': '', '科目全名': x['科目全名'],
                     '試題型態': kind_of(x['科目全名'], bool(ans)), '試題網址': x['Q'], '測驗式試題答案網址': ans, '備註': '更正答案' if 'M' in x else ''})
        new += 1
    return new, upd


def from_platform(rows, get, today, full):
    """回傳（有沒有全部讀成功, 說明）"""
    y = today.year; index = {}
    for yy in (y, y - 1):
        index.update({c: n for c, n in exam_codes(get(f'{PAGE}?y={yy}')).items() if int(c[:3]) == yy - 1911})
    if not index:
        raise RuntimeError('考試選單是空的（可能改版了）')
    have, known, ok, notes = {r['考試代碼'] for r in rows}, level_map(rows), True, []
    todo = [c for c in index if c not in have]
    if full or todo:                                            # 今年全部，去年只看下半年（更正答案大約考完一兩個月公布）
        todo += [c for c in index if c in have and (int(c[:3]) == y - 1911 or int(c[3:]) >= 100)]
    for c in sorted(todo):
        try:
            n, u = merge(rows, c, parse_exam(get(f'{PAGE}?y={int(c[:3]) + 1911}&e={c}'), c), known)
            if n or u:
                notes.append(f'{index[c][:28]}：' + '、'.join(([f'新增 {n} 筆'] if n else []) + ([f'換成新公布的答案 {u} 筆'] if u else [])))
        except Exception as e:
            ok = False; print(f'::warning::{c} {index[c][:24]} 這次沒有讀到：{e}')
    print(f'考試選單 {len(index)} 場，這次看了 {len(todo)} 場')
    return ok, notes


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--csv', required=True)
    ap.add_argument('--url', default='')
    ap.add_argument('--full', action='store_true')
    ap.add_argument('--alarm', action='store_true')
    ap.add_argument('--pages')                       # 測試用：index-西元年.html、考試代碼.html
    ap.add_argument('--now')                         # 測試用
    a = ap.parse_args()
    now = datetime.datetime.fromisoformat(a.now) if a.now else datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
    today = (now + datetime.timedelta(hours=8)).date()
    stamp = os.path.join(os.path.dirname(a.csv) or '.', 'list_checked.txt'); last = None
    try:
        last = datetime.date.fromisoformat(open(stamp, encoding='utf-8').read().strip()[:10])
    except (OSError, ValueError):
        pass
    if a.alarm:
        days = (today - last).days if last else 0
        if days > 21 and now.hour < 6:               # 一天跑四次，只有第一次顯示失敗，不要一天寄四封信
            print(f'::error::考選部的試卷清單已經 {days} 天沒有更新成功，新的考試不會進題庫。請看「更新考選部清單」那一步寫的原因。'); sys.exit(1)
        print(f'清單上次更新成功：{last}'); return

    def get(url):
        if a.pages:
            q = dict(re.findall(r'(\w)=(\d+)', url.split('?', 1)[-1])); f = os.path.join(a.pages, (q.get('e') or 'index-' + q['y']) + '.html')
            if not os.path.exists(f):
                raise RuntimeError('測試資料沒有 ' + f)
            return open(f, encoding='utf-8').read()
        time.sleep(1.5)
        return download(url).decode('utf-8')

    old = read_rows(decode(open(a.csv, 'rb').read())); rows = [dict(r) for r in old]; ok, notes = False, []
    if a.url:
        try:
            got = read_rows(decode(download(a.url, tries=1, timeout=180))); codes = {r['考試代碼'] for r in got}
            gone = sorted({r['考試代碼'] for r in old} - codes)
            if len(got) < len(old) * 0.98:
                raise RuntimeError(f'新清單只有 {len(got)} 列，舊的有 {len(old)} 列，可能沒有下載完整')
            if gone:
                raise RuntimeError(f'新清單少了 {len(gone)} 場考試：' + '、'.join(gone[:5]))
            rows, ok = got, True; notes.append(f'整份清單：{len(old)} 列 → {len(got)} 列')
        except Exception as e:
            print(f'::warning::CSV_URL 的整份清單沒有下載成功，改看查詢平臺。原因：{e}')
    try:
        good, more = from_platform(rows, get, today, a.full or 6 <= now.hour < 12); ok = ok or good; notes += more
    except Exception as e:
        print(f'::warning::考畢試題查詢平臺這次讀不到，沿用舊的清單。原因：{e}')
    key = lambda rs: sorted(tuple(r.get(k) or '' for k in FIELDS) for r in rs)       # 只是排列順序不同不算有變
    changed = key(rows) != key(old)
    if changed:
        with open(a.csv, 'wb') as f:
            f.write(gzip.compress(('\ufeff' + dump_rows(rows)).encode('utf-8'), 9, mtime=0))
        print(f'清單已更新：{len(old)} 列 → {len(rows)} 列'); print('\n'.join('- ' + n for n in notes))
    else:
        print(f'清單沒有變動（{len(old)} 列）')
    if ok and (changed or not last or (today - last).days >= 6):
        open(stamp, 'w', encoding='utf-8').write(today.isoformat() + '\n')


if __name__ == '__main__':
    main()
