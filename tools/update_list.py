#!/usr/bin/env python3
"""
更新考選部的「考畢試題連結網址」清單（政府資料開放平臺 https://data.gov.tw/dataset/170565，每天更新）。

  python3 tools/update_list.py --csv data/ExamQandA_Csv.csv.gz [--url 另外指定的下載網址] [--file 測試用的本機檔案]

新清單要通過檢查才會換上，不然沿用舊的，不會讓題庫的試卷變少：
  欄位要齊、列數不能少於舊的 98%、舊清單有的考試一場都不能少。
成功的日期記在 data/list_checked.txt（清單有變、或隔了 6 天以上才改寫，免得每次都多一筆紀錄）。
超過 21 天都沒有成功，加 --alarm 會讓工作顯示失敗，GitHub 會寄信通知，才不會默默停在舊清單。
"""
import argparse, csv, datetime, gzip, io, os, sys, time, urllib.request

URL = 'https://wwwc.moex.gov.tw/main/Exam/wHandExamQandA_CSV.ashx'
UA = 'Mozilla/5.0 (study-system exam bank; contact via repository issues)'
NEED = ('考試年度', '考試代碼', '考試名稱', '等級分類', '類科組別', '科目全名', '試題型態', '試題網址', '測驗式試題答案網址')


def download(url, tries=3):
    err = None
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': UA}), timeout=180) as r:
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


def summary(text):
    rd = csv.DictReader(io.StringIO(text))
    miss = [k for k in NEED if k not in (rd.fieldnames or [])]
    if miss:
        raise RuntimeError('清單缺少欄位：' + '、'.join(miss) + '（考選部可能改了格式）')
    n, codes, names = 0, set(), {}
    for r in rd:
        if not (r['考試代碼'] or '').strip() or not (r['試題網址'] or '').strip():
            continue
        n += 1; codes.add(r['考試代碼']); names[r['考試代碼']] = r['考試名稱']
    return n, codes, names


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--csv', required=True)
    ap.add_argument('--url', default='')
    ap.add_argument('--file')
    ap.add_argument('--alarm', action='store_true')
    ap.add_argument('--today')                        # 測試用
    a = ap.parse_args()
    stamp = os.path.join(os.path.dirname(a.csv) or '.', 'list_checked.txt')
    today = datetime.date.fromisoformat(a.today) if a.today else datetime.date.today()
    last = None
    try:
        last = datetime.date.fromisoformat(open(stamp, encoding='utf-8').read().strip()[:10])
    except (OSError, ValueError):
        pass
    if a.alarm:
        days = (today - last).days if last else 0
        if days > 21:
            print(f'::error::考選部的試題清單已經 {days} 天沒有更新成功，新的考試不會進題庫。請看「更新考選部清單」那一步寫的原因。'); sys.exit(1)
        print(f'清單上次更新成功：{last}'); return
    try:
        text = decode(open(a.file, 'rb').read() if a.file else download(a.url or URL))
        n, codes, names = summary(text)
        old = decode(open(a.csv, 'rb').read()) if os.path.exists(a.csv) else ''
        on, ocodes, onames = summary(old) if old else (0, set(), {})
        if n < on * 0.98:
            raise RuntimeError(f'新清單只有 {n} 列，舊的有 {on} 列，可能沒有下載完整')
        gone = sorted(ocodes - codes)
        if gone:
            raise RuntimeError(f'新清單少了 {len(gone)} 場考試：' + '、'.join(onames[c][:20] for c in gone[:5]))
    except Exception as e:
        print(f'::warning::考選部清單這次沒有更新，沿用舊的。原因：{e}'); return
    rows = lambda t: sorted(tuple(r) for r in csv.reader(io.StringIO(t.lstrip('\ufeff'))))       # 只是排列順序不同不算有變
    changed = rows(text) != rows(old)
    if changed:
        with open(a.csv, 'wb') as f:
            f.write(gzip.compress(('\ufeff' + text.lstrip('\ufeff')).encode('utf-8'), 9, mtime=0))
        new = sorted(codes - ocodes)
        print(f'清單已更新：{on} 列 → {n} 列' + (f'，新增 {len(new)} 場：' + '、'.join(names[c][:30] for c in new[:8]) if new else ''))
    else:
        print(f'清單沒有變動（{n} 列）')
    if changed or not last or (today - last).days >= 6:
        open(stamp, 'w', encoding='utf-8').write(today.isoformat() + '\n')


if __name__ == '__main__':
    main()
