#!/usr/bin/env python3
"""
產生「下載版」白紙六法：把網站版 docs/index.html 和 docs/bundle/ 的內建資料包回單一個 HTML 檔，
使用者在自己電腦用 file:// 直接打開也能用（file:// 下 Chrome 不能 fetch 旁邊的檔案，所以資料要包在裡面）。

用法：python3 tools/build_offline.py docs 輸出.html [--zip]
  --zip  另外產生 白紙六法_<版本>.zip（裡面是 白紙六法.html）
"""
import base64, gzip, json, os, re, sys, zipfile


def build(docs, out):
    s = open(os.path.join(docs, 'index.html'), encoding='utf-8').read()
    m = re.search(r'<script id="bzBundle" type="application/json">([^<]*)</script>\n', s)
    if not m: raise SystemExit('index.html 裡找不到 bzBundle（是不是已經是單一檔？）')
    cfg = json.loads(m.group(1))
    law_gz = open(os.path.join(docs, cfg['law']), 'rb').read()
    exam_text = gzip.decompress(open(os.path.join(docs, cfg['exam']), 'rb').read()).decode()
    assert law_gz[:2] == b'\x1f\x8b'
    data = (f'<script id="lawdata" type="application/octet-stream">{base64.b64encode(law_gz).decode()}</script>\n'
            f'<script id="examdata" type="application/json">{exam_text}</script>\n')
    i = m.start()
    j = s.index('</script>', s.index('<script id="bzLoader">', i)) + len('</script>\n')
    s = s[:i] + data + s[j:].replace('<script type="text/x-liufa">', '<script>')
    assert 'bzBundle' not in s and 'text/x-liufa' not in s
    open(out, 'w', encoding='utf-8').write(s)
    ver = (re.search(r"window\.LIUFA_VERSION = '([^'・]+)", s) or [None, 'x'])[1]
    print(f'完成：{out}（{os.path.getsize(out) / 1e6:.1f} MB，版本 {ver}）')
    return ver


if __name__ == '__main__':
    docs, out = sys.argv[1], sys.argv[2]
    ver = build(docs, out)
    if '--zip' in sys.argv:
        z = os.path.join(os.path.dirname(os.path.abspath(out)), f'白紙六法_{ver}.zip')
        with zipfile.ZipFile(z, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as f:
            f.write(out, '白紙六法.html')
        print('壓縮檔：', z, f'{os.path.getsize(z) / 1e6:.1f} MB')
