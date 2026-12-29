# 下載技能檢定中心「學科測試參考資料」所有學科題庫 PDF，產生 manifest.json
import json, re, sys, os, time, urllib.request, hashlib
BASE = 'https://owinform.wdasec.gov.tw/'
UA = {'User-Agent': 'Mozilla/5.0 (baizhi-jijian; +https://keigo733-nn.github.io/)'}
out = sys.argv[1] if len(sys.argv) > 1 else 'raw'
os.makedirs(out, exist_ok=True)
def get(url, data=None, tries=4):
    for i in range(tries):
        try:
            h = dict(UA)
            if data is not None: h['Content-Type'] = 'application/json;charset=UTF-8'
            req = urllib.request.Request(url, data=data, headers=h)
            with urllib.request.urlopen(req, timeout=60) as r: return r.read()
        except Exception as e:
            print('retry', url, e, flush=True); time.sleep(3 * (i + 1))
    raise SystemExit('failed: ' + url)
html = get(BASE).decode('utf-8', 'replace')
args = re.findall(r"ShowKnowdiv\('(\d+)','(\d+)','(\d+)'\)", html)
print('jobs', len(set(a[1:] for a in args)), flush=True)
files, jobs, seen = {}, [], set()
for d, pid, lv in args:
    if (pid, lv) in seen: continue
    seen.add((pid, lv))
    r = json.loads(get(BASE + 'inc/ExtAjaxFgetList.ashx', json.dumps({'sPLACRTDAY': d, 'sPROFID': pid, 'sMYLEVEL': lv}).encode()))
    fs = []
    for j in r.get('Jsondt', []):
        if j.get('PLAFILETYPE') != '1' or not j['PLAFILE'].lower().endswith('.pdf'): continue
        files[j['PLAFILE']] = {'pid': j['PROFID'], 'name': j['ROFNAME'], 'lv': j['MYLEVEL'], 'remark': j.get('PLAREMARK', '')}
        fs.append(j['PLAFILE'])
    jobs.append({'pid': pid, 'lv': lv, 'files': fs})
    time.sleep(0.2)
print('pdfs', len(files), flush=True)
for i, f in enumerate(sorted(files)):
    p = os.path.join(out, f)
    if not os.path.exists(p):
        b = get(BASE + 'owInform/DLowFile/' + f)
        if not b.startswith(b'%PDF'): print('not pdf', f, flush=True); continue
        open(p, 'wb').write(b); time.sleep(0.3)
    files[f]['sha'] = hashlib.sha256(open(p, 'rb').read()).hexdigest()[:16]
    if i % 25 == 0: print(i, f, flush=True)
json.dump({'fetched': time.strftime('%Y-%m-%d'), 'files': files, 'jobs': jobs}, open(os.path.join(out, 'manifest.json'), 'w'), ensure_ascii=False, indent=0)
print('done', flush=True)
