"""下載中華郵政職階人員甄試「考古題」PDF（台灣金融研訓院官方檔案），給 build_post.py 轉成題庫
用法：python3 fetch_post.py 輸出資料夾
做法：研訓院每一屆甄試有一個專區（例如 116post01），只有「目前開放中」的專區能進去；
      專區的「考古題年度選取」頁（/Paper/Year）列出幾個年度，每個年度一頁（/Paper/History?EPID=…），頁面裡就是試題 PDF。
      舊專區關閉後，PDF 檔通常還在，所以已知的網址也一併下載。"""
import os, re, sys, time, urllib.request, urllib.error

BASE = 'https://svc.tabf.org.tw'
UA = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36'

def get(url, binary=False, timeout=25):
    try:
        req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept-Language': 'zh-TW,zh;q=0.9'})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = r.read()
            return data if binary else data.decode('utf-8', 'replace')
    except Exception as e:
        return None

def pdf_links(html, site):
    out = []
    for h in re.findall(r'href="([^"]+\.pdf[^"]*)"', html or '', re.I):
        h = h.replace('&amp;', '&')
        out.append(h if h.startswith('http') else BASE + h if h.startswith('/') else f'{BASE}/{site}/{h}')
    return [u for u in out if 'HistoryPaper' in u]

def main(out):
    os.makedirs(out, exist_ok=True)
    known = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'known_urls.txt')
    urls = set(l.strip() for l in open(known, encoding='utf-8') if l.strip()) if os.path.exists(known) else set()
    log = []
    # 找開放中的專區：從今年、明年往回試
    y0 = time.localtime().tm_year - 1911
    open_sites = []
    for y in (y0 + 1, y0, y0 - 1):
        for n in range(1, 8):
            site = f'{y}post{n:02d}'
            h = get(f'{BASE}/{site}//Paper/Year')
            if h and 'EPID=' in h:
                open_sites.append(site)
                for e in sorted(set(re.findall(r'History\?EPID=(\d+)', h))):
                    page = get(f'{BASE}/{site}//Paper/History?EPID={e}')
                    found = pdf_links(page, site)
                    log.append(f'{site} EPID={e}：{len(found)} 個 PDF')
                    urls.update(found)
    print('開放中的專區：', ', '.join(open_sites) or '（找不到，可能連線被擋）')
    for l in log: print('  ', l)
    ok = 0
    with open(os.path.join(out, 'urls.txt'), 'w', encoding='utf-8') as f:
        for u in sorted(urls):
            f.write(u + '\n')
            m = re.search(r'/Download/([^/]+)/HistoryPaper/([^/?]+)', u)
            if not m: continue
            dst = os.path.join(out, f'{m.group(1)}_{m.group(2)}')
            if os.path.exists(dst) and os.path.getsize(dst) > 1000: ok += 1; continue
            data = get(u, binary=True, timeout=60)
            if data and data[:4] == b'%PDF':
                open(dst, 'wb').write(data); ok += 1
            time.sleep(0.5)
    print(f'試題 PDF：{ok} / {len(urls)} 個下載成功')
    # 把找到的網址存回清單，下次就算專區關了也知道檔案在哪
    if urls and os.path.exists(os.path.dirname(known)):
        open(known, 'w', encoding='utf-8').write('\n'.join(sorted(urls)) + '\n')
    return ok

if __name__ == '__main__':
    n = main(sys.argv[1] if len(sys.argv) > 1 else 'post_pdf')
    sys.exit(0 if n > 0 else 2)
