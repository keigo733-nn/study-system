# 每個類科一頁靜態網頁（給搜「普考一般行政考古題」的人找得到）：docs/c/<類科>/index.html、docs/c/index.html（全部類科）、docs/sitemap.xml
# 什麼時候跑：更新考古題題庫的排程，抓完新試卷之後接著跑（python3 tools/pages.py）。內容沒變的頁不會重寫，sitemap 的日期也不變
# 資料來源：data/ExamQandA_Csv.csv.gz（考選部清單：哪個類科考哪幾份）、docs/exams/（題數、題目、考過幾次）、docs/laws/（條文）
#           行事曆網站的 exam-calendar-NNN.json（考期；讀不到就用上次存在 data/exam-calendar.json 的那一份）
# 配色和節日主題直接從 docs/index.html 抓，兩邊才會一樣
import argparse, collections, csv, datetime, glob, gzip, hashlib, html, json, os, re, shutil, sys, urllib.parse, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = 'https://keigo733-nn.github.io/study-system/'
HOME = 'https://keigo733-nn.github.io/'
CAL = HOME + 'calendar/'
MIN_YEARS = 3        # 至少有幾個年度的試卷才做一頁：太少的頁對考生沒有用，搜尋引擎也會當成湊數
RECENT = 3           # 最近幾年內辦過才做（停辦的考試不做）
NEW_CHIPS = 5        # 每一科先列最近幾年，其他收在「更早」裡
ORDER = ['初等考試', '普通考試', '高考三級', '五等考試地方特考', '四等考試地方特考', '三等考試地方特考']   # 先做這幾種考試和專技；其他特考（司法、警察、關務…）的考期、分試、選試還沒整理，要加再放進來
LATER = r'（[一二]）$|^(?:律師|大地工程技師|國防法務官|甲種引水人)$'                                  # 專技裡分階段、分試、分港口的：第一試和第二試會混在同一張科目表，先不做
e = html.escape
u = lambda t: urllib.parse.quote(t, safe='')

# ---------- 名稱 ----------
def norm_cls(c):     # 跟網站的 normCls 同一套
    c = re.sub(r'\s', '', c or '').replace('(', '（').replace(')', '）')
    return re.sub(r'(?:類科|科別|類別|類)$', '', c)
def norm_subj(t): return re.sub(r'\s', '', re.sub(r'[（(][^）)]*[）)]', '', t or ''))
def full_subj(t): return re.sub(r'\s', '', t or '').replace('(', '（').replace(')', '）')
def base_cls(c):     # 「關稅會計（選試英文）」「監獄官（男）」→ 同一個類科做一頁
    c = re.sub(r'（(?:選試[^）]*|[男女]|[^）]*港)）', '', norm_cls(c))
    c = re.sub(r'(?:考試分階段考試|第[一二]階段考試).*$', '', c); return '大地工程技師' if c.startswith('大地工程技師') else re.sub(r'(?:類科|類別|人員類科)(?=.)', '', c) if not c.startswith('外交') else c.replace('類科', '')

# 考試別：(看「考試及等別」和考試名稱的規則, 頁面上的名稱, 考生常打的簡稱, 網站類組選單用的考試名稱)
FAM = [(r'地方政府|^地方', '地方特考', '地特', '地方政府'), (r'離島', '離島特考', '離島特考', '離島地區'), (r'司法', '司法特考', '司法特考', '司法人員'), (r'調查', '調查局特考', '調查局特考', '法務部調查局調查人員'),
       (r'海巡|海岸巡防', '海巡特考', '海巡特考', '海岸巡防人員'), (r'移民', '移民特考', '移民特考', '移民行政人員'), (r'國家安全', '國安特考', '國安特考', '國家安全局國家安全情報人員'),
       (r'一般警察', '一般警察特考', '一般警察特考', '一般警察人員'), (r'警察', '警察特考', '警察特考', '警察人員'), (r'關務', '關務特考', '關務特考', '關務人員'), (r'身心障礙|身障', '身心障礙特考', '身障特考', '身心障礙人員'),
       (r'原住民', '原住民族特考', '原住民特考', '原住民族'), (r'外交', '外交特考', '外交特考', '外交領事人員及外交行政人員'), (r'國際經濟', '國際經濟商務特考', '國經特考', '國際經濟商務人員'),
       (r'民航', '民航特考', '民航特考', '民航人員'), (r'退除役', '退除役特考', '退除役特考', '退除役軍人轉任')]
PLAIN = {'高考三級': ('高考三級', '高考', ''), '普通考試': ('普考', '普考', ''), '初等考試': ('初考', '初考', '')}
PRO = {'社會工作師': '社工師', '醫事檢驗師': '醫檢師', '醫事放射師': '醫放師', '物理治療師': '物治師', '職能治療師': '職治師', '呼吸治療師': '呼治師', '公共衛生師': '公衛師'}
def exam_parts(name):
    return [x for x in re.split(r'、|及(?=\d+年)', name) if x]
def family(level, sub, name):
    """這一列是哪一種考試 → (種類代號, 頁面名稱, 簡稱, 網站用的考試名稱)；不做頁面的回傳 None"""
    if level in PLAIN: a, b, c = PLAIN[level]; return (level, a, b, c)
    if level in ('專技高考', '專技普考'): return ('專技', '', '', '')
    m = re.match(r'([三四五]等)考試$', level)
    if not m: return None
    # 113 年以後清單會寫清楚是哪一種；以前只寫「三等」，要看考試名稱，幾種合辦又分不出來的那幾年就不收（不能猜）
    txts = [sub] if re.sub(r'[一二三四五]等(?:考試)?', '', sub) else exam_parts(name)
    hit = {f[1:]: 1 for t in txts for f in [next((f for f in FAM if re.search(f[0], t)), None)] if f}
    if len(hit) != 1: return None
    n, s, app = next(iter(hit)); return (level + n, n + m[1], s + m[1], app)

# ---------- 讀資料 ----------
def J(*p):
    with open(os.path.join(ROOT, *p), encoding='utf-8') as f: return json.load(f)
def read_groups(I):
    ids = {r[0]: r for r in I['papers']}; G = {}
    with gzip.open(os.path.join(ROOT, 'data', 'ExamQandA_Csv.csv.gz'), 'rt', encoding='utf-8-sig') as f:
        rows = list(csv.reader(f))[1:]
    miss = set(); first = {}; state = J('docs', 'exams', 'state.json') if os.path.exists(os.path.join(ROOT, 'docs', 'exams', 'state.json')) else {}   # missing＝考選部給的不是 PDF，原卷連結也打不開
    for r in rows:
        year, code, name, level, sub, cls, sess, link, kind = int(r[0]), r[1], r[2], r[4], r[5], r[7], r[8], r[11], r[10]
        m = re.search(r'[?&]s=([^&]+)', link)
        if year < 101 or not m: continue
        pid = f'{code}-{m[1]}'; t = r[9].strip()                               # 試卷編號要跟 exam_pipeline.py 的 load_papers 算法一樣：醫事類考試好幾科共用同一個科目代碼，要加科目名稱的雜湊
        if first.get(pid, t) != t: pid += '-' + hashlib.md5(t.encode()).hexdigest()[:4]
        first.setdefault(pid, t); fam = family(level, sub, name)
        if not fam: continue
        b = base_cls(cls); to = [(fam, level, b)]
        if re.match('司法官|律師', b):                                          # 司法官、律師合考同一份：兩邊的頁都放
            to = [x for x in (((('三等考試司法特考', '司法特考三等', '司法特考三等', '司法官考試（第一試）'), '三等考試', '司法官') if '司法官' in b else None), ((('專技', '', '', ''), '專技高考', '律師') if '律師' in b else None)) if x]
        for fam, level, b in to:
            g = G.setdefault((fam[0] if fam[0] != '專技' else level, b), dict(fam=fam, level=level, cls=b, papers={}, raw=collections.Counter(), gone={}))
            if pid not in ids: miss.add(pid); x = g['gone'].setdefault(pid, dict(id=pid, y=year, sess=sess, subj=full_subj(r[9]), kind=kind, url=link, dead=state.get(pid, {}).get('status') == 'missing', raws=set()))
            else:
                x = g['papers'].setdefault(pid, dict(id=pid, y=year, code=code, name=name, sess=sess, subj=ids[pid][2], nm=ids[pid][3], ne=ids[pid][4], fx=ids[pid][5], raws=set()))
                g['raw'][(year, norm_cls(cls))] += 1
            x['raws'].add(norm_cls(cls))
    return {k: g for k, g in G.items() if g['papers']}, miss
def label(g):
    """→ (標題用的短名, 大標題)"""
    kind, long, short, _ = g['fam']; c = g['cls']
    if kind == '專技':
        c = re.sub(r'（[^）]*階段[^）]*）|第[一二]階段考試', '', c); s = PRO.get(c, c); return s, (f'{s}（{c}）' if s != c else c)
    return short + c, f'{long} {c}'

def subjects(g):
    """最近一年考哪幾科、每一科歷年的試卷；最近一年沒有考的另外放"""
    P = sorted(g['papers'].values(), key=lambda p: (-p['y'], -int(p['code']), p['sess']))
    dup = collections.defaultdict(set)
    for p in P: dup[(p['code'], norm_subj(p['subj']))].add(p['id'])
    split = {k[1] for k, v in dup.items() if len(v) > 1}                       # 「綜合法學（一）（刑法…）」拿掉括號會全部變成同一科：這種留全名
    cut = lambda t: re.sub(r'（(?:包括|含)(?:[^（）]|（[^（）]*）)*）', '', full_subj(t)); same = collections.defaultdict(set)
    for p in P: same[(p['code'], cut(p['subj']))].add(p['id'])
    long = {k[1] for k, v in same.items() if len(v) > 1}
    codes = collections.defaultdict(list)
    for p in P:
        if p['code'] not in codes[p['y']]: codes[p['y']].append(p['code'])
    S = {}
    for p in P:
        k = norm_subj(p['subj']); c = cut(p['subj']); key = (full_subj(p['subj']) if c in long else c) if k in split else re.sub(r'^國文.*', '國文', k)
        s = S.setdefault(key, dict(key=key, app=k, part=k in split, y=p['y'], sess=p['sess'], ps=[])); n = codes[p['y']]
        p['lab'] = f"{p['y']}" + (f'-{len(n) - n.index(p["code"])}' if len(n) > 1 else ''); s['ps'].append(p)
    top = max(p['y'] for p in P)
    now = sorted((s for s in S.values() if s['y'] == top), key=lambda s: s['sess'])
    return top, now, sorted((s for s in S.values() if s['y'] < top), key=lambda s: -s['y'])

# ---------- 考過幾次：跟網站「我的必讀 100 條」同一套算法（全部考試合計） ----------
class Freq:
    def __init__(self, I, LX):
        self.F = J('docs', 'exams', 'artfreq.json'); self.laws = collections.defaultdict(lambda: collections.defaultdict(list)); cut = {}
        self.I = I; self.by = {}; self.old = set()
        for l in LX['laws']:
            if l.get('x'): continue
            self.by.setdefault(l['n'], l)
            for t, a in l.get('am') or []:
                if a == '*': cut[l['n']] = max(cut.get(l['n'], 0), int(t[:4]) - 1911)
        ids = list(self.F['ids'])
        def add(src, off, main):
            for law, arts in (src or {}).items():
                y = cut.get(law, 0) if main else 0                              # 全文修正以前的舊條號不算
                for a, arr in arts.items():
                    for i in range(0, len(arr), 2):
                        pid = ids[arr[i] + off]
                        if y and int(re.match(r'\d{3}', pid)[0] if re.match(r'\d{3}', pid) else 999) < y: self.old.add((pid, arr[i + 1])); continue
                        self.laws[law][a].append((pid, arr[i + 1]))
        add(self.F['laws'], 0, True); add(self.F.get('inf'), 0, False)
        for d in ('post', 'moea'):
            p = os.path.join(ROOT, 'docs', 'exams', d, 'artfreq.json')
            if not os.path.exists(p): continue
            x = J('docs', 'exams', d, 'artfreq.json'); off = len(ids); ids += x['ids']
            add(x.get('laws'), off, True); add(x.get('inf'), off, False)
        self.am = {l['n']: [(int(t[:4]) - 1911, a) for t, a in l.get('am') or []] for l in LX['laws'] if not l.get('x')}
        nm = {l['n']: l['n'] for l in LX['laws'] if not l.get('x')}; byp = {l['p']: l['n'] for l in LX['laws'] if not l.get('x')}
        for k, q in LX['alias'].items():
            if len(k) > 1 and q in byp: nm.setdefault(k, byp[q])
        self.nm = nm; self.nmrx = re.compile('|'.join(map(re.escape, sorted(nm, key=len, reverse=True))))
        self.rev = collections.defaultdict(list)                               # 題目 → 法條
        for law, arts in self.laws.items():
            for a, L in arts.items():
                for pid, no in L: self.rev[pid].append((no, law, a))
    def stale(self, pid, y, q):
        """這題考的條文在考試那年或之後修過（比網站的「舊法題」提醒更嚴：同一年修的也算）。題目提到某部法、又看不出是哪一條時，那部法有修過就不用"""
        if (pid, q['no']) in self.old: return True
        hit = [(l, str(a)) for no, l, a in self.rev.get(pid, ()) if no == q['no']]
        if any(t >= y and (a == '*' or x in a) for l, x in hit for t, a in self.am.get(l, ())): return True
        named = {self.nm[m] for m in self.nmrx.findall(q['q'] + '｜'.join(q['opts']))} | {x['law'] for x in q['refs']}
        return any(t >= y for l in named - {l for l, _ in hit} for t, _ in self.am.get(l, ()))
    def top(self, pids, n, k):
        """這個類科自己歷年的試卷，最常考到哪幾部法（一題算一次、至少 3 題、分在 2 份以上的試卷），每部列這些試卷考過的條文裡、全部考試合計最多次的幾條。
        只用科目名稱去找法規，會混進別的考試（交通工程技師會跑出郵政法），所以看自己的試卷；條文的次數跟網站一樣，是全部考試合計"""
        lq = collections.defaultdict(set); la = collections.defaultdict(set)
        for pid in pids:
            for no, law, a in self.rev.get(pid, ()): lq[law].add((pid, no)); la[law].add(a)
        tot = sum(map(len, lq.values())); out = []
        keep = sorted((l for l, q in lq.items() if len(q) >= max(3, tot * .01) and len({x[0] for x in q}) > 1 and l in self.by), key=lambda l: (-len(lq[l]), l))
        keep = [l for l in keep if any(len(self.laws[l][a]) > 1 for a in la[l])]                       # 只考過 1 次的不算「常考」
        for law in keep[:n]: out.append((law, sorted(((len(self.laws[law][a]), a) for a in la[law] if len(self.laws[law][a]) > 1), key=lambda r: (-r[0], r[1]))[:k]))
        return out

# ---------- 考期 ----------
def calendar():
    path = os.path.join(ROOT, 'data', 'exam-calendar.json'); now = datetime.date.today(); y = now.year - 1911
    old = J('data', 'exam-calendar.json') if os.path.exists(path) else {}; got = dict(old)
    for n in (y, y + 1):
        if n < 116: continue
        try:
            with urllib.request.urlopen(f'{CAL}exam-calendar-{n}.json', timeout=15) as r: got[str(n)] = json.load(r)
        except Exception: pass
    if got != old:
        with open(path, 'w', encoding='utf-8') as f: json.dump(got, f, ensure_ascii=False, separators=(',', ':'))
    out = []
    for k, j in got.items():
        for x in j.get('exams', []):
            ex = x.get('exam') or {}
            if x.get('group') == '技檢' or not re.match(r'\d{4}-\d\d-\d\d$', ex.get('from') or ''): continue
            st = [s for s in x.get('stages', []) if s['label'] in ('普考', '高考三級')]
            for s in st or [dict(label=x['name'], **{'from': ex['from'], 'to': ex.get('to') or ex['from']})]:
                out.append(dict(y=j['rocYear'], label=s['label'], d=s['from'], to=s.get('to') or s['from'], sign=x.get('signup') or {}, ten=x.get('tentative'), kw=x.get('keywords', []), group=x['group']))
    return sorted(out, key=lambda x: x['d'])
CAL_RX = {'高考三級': r'^高考三級$', '普通考試': r'^普考$', '初等考試': r'^初等', '地方特考': '地方特考', '離島特考': '地方特考', '司法特考': '^司法人員', '調查局特考': '^司法人員', '海巡特考': '^司法人員', '移民特考': '國安局', '國安特考': '國安局',
          '一般警察特考': '警察特考', '警察特考': '警察特考', '關務特考': '^關務', '身心障礙特考': '^關務', '原住民族特考': '^外交', '外交特考': '^外交', '國際經濟商務特考': '^外交', '民航特考': '^外交', '退除役特考': '退除役'}
WD = '一二三四五六日'
def when(g, C):
    today = datetime.date.today().isoformat(); kind = g['fam'][0]; key = re.sub(r'^[三四五]等考試', '', kind); s = label(g)[0]
    if kind == '專技': hit = [x for x in C if x['group'] == '專技' and (s in x['kw'] or g['cls'] in x['kw'] or s in x['label'] or any(len(k) > 2 and k in s for k in x['kw']) or s.endswith('技師') and s != '食品技師' and '技師' in x['kw'])]
    else: hit = [x for x in C if re.search(CAL_RX.get(key, r'^$'), x['label']) and '口試' not in x['label']]
    hit = [x for x in hit if x['d'] >= today]; odd = '這個類科不是每年都考，報名前先看當年的考試公告。' if g['odd'] else ''
    if not hit or odd and kind == '專技': return f'<p class="when">{odd}上一次是 {g["top"]} 年。</p>' if odd else ''
    x = hit[0]; D = datetime.date.fromisoformat; md = lambda d: f'{D(d).month}/{D(d).day}'; w = lambda d: f'{md(d)}（{WD[D(d).weekday()]}）'
    nm = {'高考三級': '高考', '普通考試': '普考', '初等考試': '初考', '專技': '專技考試'}.get(kind) or ( re.sub('[三四五]等$', '', g['fam'][1]))
    t = f'<b>{x["y"]} 年{e(nm)}：{w(x["d"])}{"～" + w(x["to"]) if x["to"] != x["d"] else ""}</b>'
    sg = x['sign']
    if sg.get('from') and sg.get('to') and sg['to'] >= today: t += f'，報名 {md(sg["from"])}～{md(sg["to"])}'
    return f'<p class="when">{t}{"（預定）" if x["ten"] else ""} <a href="{CAL}" target="_blank" rel="noopener">考試行事曆 ↗</a>{"<br>" + odd if odd else ""}</p>'

# ---------- 題目範例 ----------
def usable(q):
    """手機上看得完、不用看圖、文字完整的四選一；送分、更正成兩個答案的不用"""
    o = q['opts']; t = q['q'] + '｜'.join(o)
    return (not (q.get('fig') or q.get('passage') or q.get('multi')) and re.fullmatch('[A-D]', q.get('ans') or '') and len(o) == 4 and len({x.strip() for x in o}) == 4 and all(x.strip() for x in o)
            and 10 <= len(q['q']) <= 90 and max(map(len, o)) <= 48 and '\n' not in t and len(re.findall('[一-鿿]', q['q'])) >= 6                                       # 英文題多半要看整段文章
            and not re.search(r'[\^_]\{|[\ue000-\uf8ff\ufffd□√∫∑]|承上|上題|前題|題組|[上下附左右]圖|圖[一二三四示中]|如圖|[上下附]表|表[一二三四]|底線|[劃畫]線|粗體|框|現任|目前|最近|截至|今年', t))
def five(g, now, FQ, n=5, back=5):
    """頁面上直接作答的 5 題：這個類科自己考過的、盡量每一科都有，最近兩年優先，不夠才往前找。
    有更正答案的試卷整份不用。同一年度裡挑哪一題由頁名決定（固定的雜湊），所以平常不會變，新試卷進來才會換；共用同一份試卷的類科也不會都一樣"""
    h = lambda k: hashlib.md5((g['slug'] + k).encode()).hexdigest(); pool = []
    for s in now:
        c = []
        for p in s['ps']:
            if p['y'] <= g['top'] - back or not p['nm'] or p['fx']: continue
            c += [(max(0, g['top'] - 1 - p['y']), h(f"{p['id']}:{q['no']}"), p, q) for q in J('docs', 'exams', 'p', p['id'] + '.json')['mcq'] if usable(q) and not FQ.stale(p['id'], p['y'], q)]
        if c: pool.append(((2 if s['key'].startswith('國文') else 1 if re.search('英文|公民|^憲法$', s['key']) else 0, s['sess']), s, sorted(c, key=lambda x: x[:2])))
    pool.sort(key=lambda x: x[0]); main = [x for x in pool if x[0][0] < 2]; out = []
    for ps in (main, [x for x in pool if x[0][0] == 2]):                       # 專業科目先，國文最後才用
        i = 0
        while len(out) < n and any(len(c) > i for _, _, c in ps):
            out += [(s, c[i][2], c[i][3]) for _, s, c in ps if len(c) > i][:n - len(out)]; i += 1
    if len(out) < n and back < 10: return five(g, now, FQ, n, 10)
    return sorted(out, key=lambda x: [y[1] for y in pool].index(x[0]))
def essays(now, k=1):
    out = []
    for s in now:
        p = s['ps'][0]
        if s['key'].startswith('國文') or p['nm'] or not p['ne'] or len(out) >= k: continue
        E = [q for q in J('docs', 'exams', 'p', p['id'] + '.json')['essays'] if not q.get('broken') and not q.get('passage') and 30 <= len(q['text']) <= 260]
        if E: out.append((s, p, E[0]))
    return out

# ---------- 版面 ----------
def art_label(a): x, _, b = a.partition('-'); return f'第 {x} 條{"之" + b if b else ""}'
def law_text(law, art, cap=260):
    L = J('docs', 'laws', 'law', law['p'] + '.json'); a = next((x for x in L['arts'] if str(x['no']) == art), None)
    if not a: return ''
    T = [t.strip() for t in a['lines'] if t.strip()]; out = []; n = 0
    for t in T:
        if n and n + len(t) > cap: out.append('…'); break
        out.append(t); n += len(t)
    return ''.join(f'<p>{e(t)}</p>' for t in out)
def head(title, desc, url, depth, quiz=False):
    up = '../' * depth
    return f'''<!DOCTYPE html>
<html lang="zh-Hant-TW"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>{e(title)}</title><meta name="description" content="{e(desc)}"><link rel="canonical" href="{url}">
<meta property="og:site_name" content="白紙系列"><meta property="og:type" content="website"><meta property="og:locale" content="zh_TW"><meta property="og:title" content="{e(title)}"><meta property="og:description" content="{e(desc)}"><meta property="og:url" content="{url}"><meta property="og:image" content="{SITE}icon-512.png">
<meta name="theme-color" content="#2F6FA8"><link rel="icon" href="{up}icon-192.png"><link rel="apple-touch-icon" href="{up}icon-192.png"><link rel="stylesheet" href="{up}c/page.css"><script src="{up}c/page.js"></script>{f'<script defer src="{up}c/quiz.js"></script>' if quiz else ''}</head><body>
<header class="top"><div class="in"><a class="brand" href="{HOME}" target="_blank" rel="noopener" title="到白紙系列首頁（開新分頁）"><img src="{up}icon-192.png" width="28" height="28" alt="">白紙六法 <small>by Yellow</small></a><nav class="nv"><a href="{up}">六法首頁</a><a href="{up}c/">全部類科</a></nav></div></header><main class="wrap">'''
FOOT = f'''<p class="foot">試題和答案整理自考選部公開的考畢試題，由程式自動讀取，有疑問以官方為準，每一份都附官方 PDF 連結。條文來自全國法規資料庫。<br>白紙六法是「<a href="{HOME}">白紙系列</a>」的一員，免費、沒有廣告、不用註冊。by <a href="https://www.youtube.com/@YellowDebug" rel="noopener">Yellow思考路徑</a></p></main>
<script>window.goatcounter={{path:"白紙六法・類科頁"}}</script><script data-goatcounter="https://keigo733.goatcounter.com/count" async src="https://gc.zgo.at/count.js"></script></body></html>
'''
# 頁面上直接作答：一次出一題，按了馬上對答案。沒有 JS 時五題都會列出來
QUIZ = '''[].forEach.call(document.querySelectorAll('.q5'),function(B){var Q=[].slice.call(B.querySelectorAll('.qz')),E=B.querySelector('.qend'),i=0,ok=0;B.classList.add('js');
function show(k,mv){i=k;Q.forEach(function(q,j){q.classList.toggle('on',j===k)});E.hidden=k<Q.length;if(k>=Q.length)E.querySelector('b').textContent=Q.length+' 題答對 '+ok+' 題。';if(mv){var t=k<Q.length?Q[k]:E;t.tabIndex=-1;t.focus({preventScroll:true});if(B.getBoundingClientRect().top<0)B.scrollIntoView()}}
Q.forEach(function(q,k){var a=q.dataset.a,O=[].slice.call(q.querySelectorAll('.opt')),r=q.querySelector('.ans');O.forEach(function(o){o.onclick=function(){var y=o.dataset.o===a;ok+=y;O.forEach(function(x){x.disabled=true;if(x.dataset.o===a)x.classList.add('right')});o.classList.add(y?'me':'wrong');r.querySelector('b').textContent=y?'答對了。':'答案是 '+a+'。';r.hidden=false;var n=document.createElement('button');n.type='button';n.className='next';n.textContent=k<Q.length-1?'下一題':'看結果';n.onclick=function(){show(k+1,1)};q.appendChild(n);n.focus({preventScroll:true})}})});
B.querySelector('.again').onclick=function(){ok=0;Q.forEach(function(q){[].forEach.call(q.querySelectorAll('.opt'),function(o){o.disabled=false;o.className='opt'});q.querySelector('.ans').hidden=true;var n=q.querySelector('.next');n&&n.remove()});show(0,1)};show(0)});
'''
CSS = '''
*{box-sizing:border-box}html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg-img,none) no-repeat,var(--bg);color:var(--ink);font:16px/1.75 var(--body)}
a{color:var(--red)}.wrap{max-width:760px;margin:0 auto;padding:0 16px 40px}
header.top{border-bottom:1px solid var(--line)}header.top .in{max-width:760px;margin:0 auto;padding:10px 16px;display:flex;align-items:center;justify-content:space-between;gap:10px}
.brand{font:800 1.15rem var(--display);text-decoration:none;color:var(--ink);display:flex;align-items:center;gap:8px;white-space:nowrap}.brand img{border-radius:7px}.brand small{font:500 .72rem var(--body);color:var(--sub)}
.nv{display:flex;gap:16px;white-space:nowrap}.nv a{padding:8px 0}h1{font:800 1.6rem/1.4 var(--display);margin:22px 0 6px}h2{font:700 1.1rem/1.4 var(--body);margin:0 0 4px}
.lead{margin:0 0 12px}.when{margin:0 0 4px;color:var(--sub);font-size:.94rem}.when b{color:var(--ink)}.when a{white-space:nowrap}
.card{background:var(--card);border:1px solid var(--line);border-radius:var(--r);padding:16px 18px;margin:14px 0}
.go{display:block;text-align:center;background:var(--red);color:var(--on-accent);font-weight:700;font-size:1.1rem;text-decoration:none;border-radius:999px;padding:14px;margin:12px 0 6px}
.note{color:var(--sub);font-size:.88rem;margin:4px 0 0}
.sj{border-top:1px solid var(--line);padding:12px 0}.sj:first-of-type{border-top:0}.sj-h{display:flex;align-items:center;justify-content:space-between;gap:10px}.sj-h b{display:block;line-height:1.45}.sj-h small{color:var(--sub);font-size:.86rem}
.mini{flex:none;border:1px solid var(--red);border-radius:999px;padding:6px 14px;text-decoration:none;font-weight:600;font-size:.92rem;white-space:nowrap}
.yr{display:flex;flex-wrap:wrap;gap:8px;margin-top:8px;align-items:center}.yr a{min-width:52px;text-align:center;background:var(--red-soft);border-radius:var(--r-sm);padding:6px 10px;text-decoration:none;font-weight:600;font-variant-numeric:tabular-nums;color:var(--ink)}.yr a:hover,.mini:hover,.lv a:hover{outline:2px solid var(--red)}
details.old{margin-top:8px}summary{cursor:pointer;color:var(--red);padding:4px 0}details.old summary{font-size:.92rem}
h3{font:700 1rem/1.4 var(--body);margin:14px 0 0}ul.w{list-style:none;margin:0;padding:0}.tx{display:inline-block;padding:6px 0}ul.w>li{border-top:1px solid var(--line)}ul.w>li:first-child{border-top:0}ul.w summary{display:flex;justify-content:space-between;gap:12px;padding:10px 0;color:var(--ink);list-style:none}ul.w summary::-webkit-details-marker{display:none}ul.w summary b{color:var(--red)}ul.w summary b::before{content:"▸ ";font-weight:400}ul.w details[open] summary b::before{content:"▾ "}ul.w summary span{color:var(--sub);white-space:nowrap}
.law{background:var(--bg);border-radius:var(--r-sm);padding:10px 14px;margin:0 0 12px;font-size:.96rem}.law p{margin:0 0 6px}
.q{border-top:1px solid var(--line);padding:12px 0}.q:first-of-type{border-top:0}.q p{margin:2px 0 6px;font-weight:600}.q small{color:var(--sub)}.q ol{margin:0 0 6px;padding-left:1.8em;list-style:upper-alpha}.q details p{font-weight:400}
.qz{padding:2px 0 0}.js .qz:not(.on){display:none}.qz small{color:var(--sub)}.qz p{margin:4px 0 8px;font-weight:600}.opt{display:flex;gap:10px;width:100%;text-align:left;border:1px solid var(--line);background:var(--field);color:var(--ink);border-radius:var(--r-sm);padding:10px 14px;margin:7px 0;font:inherit;line-height:1.6;cursor:pointer;min-height:44px}.opt b{color:var(--sub);flex:0 0 1.2em}.opt span{flex:1}.opt:hover:not(:disabled){border-color:var(--red)}.opt:disabled{cursor:default;color:var(--ink);opacity:1}.opt.right{border-color:var(--ok);background:var(--ok-soft)}.opt.wrong{border-color:var(--no);background:var(--no-soft)}.opt.right::after{content:"✓ 正確答案";color:var(--ok);font-size:.84rem;white-space:nowrap}.opt.right.me::after{content:"✓ 答對"}.opt.wrong::after{content:"✗ 你選的";color:var(--no);font-size:.84rem;white-space:nowrap}.ans{margin:8px 0 2px}.next,.again{display:block;width:100%;font:inherit;font-weight:700;border:1px solid var(--red);border-radius:999px;padding:11px;margin:10px 0 2px;background:var(--card);color:var(--red);cursor:pointer}.again{font-weight:400}.jump{margin:0 0 4px;font-size:.94rem}
.lv{display:flex;flex-wrap:wrap;gap:8px;margin-top:8px}.lv.big a{padding:10px 18px}.lv a,.lv i{border:1px solid var(--red);border-radius:999px;padding:6px 14px;text-decoration:none;font-weight:600;background:var(--card);font-style:normal}.lv i{border-style:dashed;border-color:var(--line);color:var(--sub);font-weight:400}
.sec{padding:2px 18px;margin:8px 0}.sec>summary{display:flex;justify-content:space-between;gap:12px;padding:10px 0;color:var(--ink);list-style:none}.sec>summary::-webkit-details-marker{display:none}.sec>summary b{color:var(--red)}.sec>summary b::before{content:"▸ ";font-weight:400}.sec[open]>summary b::before{content:"▾ "}.sec>summary span{color:var(--sub);white-space:nowrap}.sec .lv{margin:0 0 14px}
.find{width:100%;font:inherit;padding:12px 14px;border:1px solid var(--line);border-radius:var(--r-sm);background:var(--field);color:var(--ink)}
.trial{background:var(--seal-soft);border-radius:var(--r-sm);padding:10px 14px;margin:12px 0 0;font-size:.92rem}
.foot{color:var(--sub);font-size:.84rem;margin-top:26px}a:focus-visible,summary:focus-visible,input:focus-visible,button:focus-visible{outline:3px solid var(--seal);outline-offset:2px}
@media(max-width:480px){.brand small{display:none}.nv{gap:12px;font-size:.94rem}.card{padding:14px}h1{font-size:1.45rem}}
'''
def theme(src):
    """配色、節日主題、大字：照 docs/index.html 的寫法抓，它改了這裡就跟著改"""
    css = re.findall(r'^:root(?:\[data-skin="kraft"\]:not\(\[data-big\]\))?\{--ok:[^\n]*\}$|^:root(?:\[data-skin="\w+"\])?\{color-scheme[^\n]*\}$|^:root\[data-skin="(?:xmas|cny)"\] body(?:::before)?\{[^\n]*\}$|^:root\[data-big(?:="\w+")?\]\{[^\n]*\}$|^:root\[data-big\] body(?:::before)?\{[^\n]*\}$', src, re.M)
    js = re.search(r'<script>\s*(/\* 白紙系列節日主題.*?)</script>\s*<script>(try\{var hh=.*?)</script>', src, re.S); big = re.search(r'<script id="bzBigEarly">(.*?)</script>', src, re.S)
    assert len(css) >= 8 and any('--ok:light-dark' in x for x in css) and js and big, '抓不到 index.html 的配色或節日主題，請看 tools/pages.py 的 theme()'
    return '\n'.join(css) + CSS, js[1].strip() + '\n' + js[2].strip() + '\n' + big[1].strip() + '\n'

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--out', default=os.path.join(ROOT, 'docs')); ap.add_argument('--sample', default='', help='只做這幾頁給人看（用逗號隔開短名），練題連到線上的六法'); a = ap.parse_args()
    I = J('docs', 'exams', 'index.json'); LX = J('docs', 'laws', 'index.json'); G, miss = read_groups(I); FQ = Freq(I, LX); C = calendar()
    alias = collections.defaultdict(list)
    for k, p in LX['alias'].items(): alias[p].append(k)
    want = [x for x in a.sample.split(',') if x]; APP = SITE if want else '../../'; T = ' target="_blank" rel="noopener"' if want else ''
    top = max(x[1] for x in I['exams']); L = []; held = collections.defaultdict(set)
    for g in G.values(): held[g['fam'][0]] |= {p['y'] for p in g['papers'].values()}
    for g in G.values():
        ys = {p['y'] for p in g['papers'].values()}
        if len(ys) < MIN_YEARS or max(ys) <= top - RECENT or not (g['fam'][0] in ORDER or g['fam'][0] == '專技' and not re.search(LATER, g['cls'])): continue
        al = ys | {x['y'] for x in g['gone'].values()}; fy = sorted((y for y in held[g['fam'][0]] if y >= min(al)), reverse=True)[:4]; g['odd'] = any(y not in al for y in fy)   # 最近四次有一次沒開這個類科：不能說明年一定有
        g['short'], g['h1'] = label(g); g['slug'] = re.sub(r'[\\/:*?"<>|\s]', '', g['short']); g['ys'] = ys; g['top'], g['now'], g['past'] = subjects(g); L.append(g)
    seen = collections.Counter(g['slug'] for g in L); assert max(seen.values()) == 1, [k for k, v in seen.items() if v > 1]
    order = ORDER
    by = collections.defaultdict(list)
    for g in L: by[g['cls']].append(g)
    out = {}
    out['c/quiz.js'] = QUIZ
    out['c/page.css'], out['c/page.js'] = theme(open(os.path.join(ROOT, 'docs', 'index.html'), encoding='utf-8').read())
    built = [g for g in L if not want or g['short'] in want]
    if want: assert len(built) == len(want), (want, [g['short'] for g in built])
    for g in built: out[f'c/{g["slug"]}/index.html'] = page(g, by, FQ, C, alias, APP, T, want, order)
    out['c/index.html'] = overview(L, want, order)
    write(a.out, out, [g['slug'] for g in built], want)
    n = collections.Counter(re.sub(r'^[三四五]等考試', '', g['fam'][0]) for g in L)
    print('可以做的類科頁', len(L), dict(n), '；這次做', len(built), '；清單有、題庫沒有的試卷', len(miss))

def page(g, by, FQ, C, alias, APP, T, want, order):
    s, top, now = g['short'], g['top'], g['now']; url = f'{SITE}c/{u(g["slug"])}/'; lo = min(g['ys'])
    gone = {}                                                                  # 今年有考、題庫還沒有的科目
    for x in sorted((x for x in g['gone'].values() if x['y'] == top), key=lambda x: x['sess']): gone.setdefault(x['subj'], x)
    gone = list(gone.values()); raws = sorted({v for y, v in g['raw'] if y == top} | {v for x in gone for v in x['raws']}, key=lambda v: (-g['raw'][(top, v)], '英' not in v, v))
    mine = lambda v: [x for x in now if any(p['y'] == top and v in p['raws'] for p in x['ps'])]          # 選考不同（選試英文、選試日文…），科目就不同
    kd = lambda x: 'm' if x['ps'][0]['nm'] and not x['ps'][0]['ne'] else 'b' if x['ps'][0]['nm'] else 'e'
    raw = raws[0]; kind = [kd(x) for x in mine(raw)] + [{'測驗題': 'm', '混合題': 'b', '申論題': 'e'}.get(x['kind'], 'p') for x in gone if raw in x['raws']]; nm, n, np = kind.count('m'), len(kind), kind.count('p')
    same = [x for x in now if all(any(p['y'] == top and v in p['raws'] for p in x['ps']) for v in raws)]; opt = n - len(same) - sum(all(v in x['raws'] for v in raws) for x in gone) if len(raws) > 1 else 0
    names = [x['key'] for x in (same if opt else now)] + [x['subj'] for x in gone if not opt or len(x['raws']) == len(raws)]
    quiz = any(x['ps'][0]['nm'] for x in now); pr = f'，{np} 科是實地考試' if np else ''
    wr = '（申論或作文）' if any(x['key'].startswith('國文') for x in now) else '（申論）'
    how = '全部是選擇題' if nm == n else '每一科都是選擇題加申論' if kind.count('b') == n else (f'{nm} 科全是選擇題' + (f'，{n - nm - np} 科要動筆寫{wr}' if n > nm + np else '') if nm else '全部要動筆寫' + wr if 'b' not in kind and not np else '都要動筆寫' + wr + '，有的也考選擇題' if 'b' in kind else f'{n - np} 科要動筆寫{wr}') + pr
    subs = lambda v: list(dict.fromkeys(x['app'] for x in mine(v)))
    start = lambda v: f'{APP}#start?' + '&'.join(f'{k}={u(t)}' for k, t in (('lv', g['level']), ('cls', v), ('fam', g['fam'][3]), ('sub', '|'.join(subs(v)))) if t)
    quick = [x for x in now if x['ps'][0]['nm'] and not x['key'].startswith('國文')] or [x for x in now if x['ps'][0]['nm']]
    first = max(quick, key=lambda x: (bool(re.search('(?<!方)法', x['key'])) and '英文' not in x['key'], x['ps'][0]['nm']), default=None)
    if want: go = f'{APP}#today?subject={u(first["app"])}' if first else f'{APP}#exam?paper={now[0]["ps"][0]["id"]}'
    else: go = start(raw) if quiz else f'{APP}#exam?paper={now[0]["ps"][0]["id"]}'
    def chips(ps): return ''.join(f'<a href="{APP}#exam?paper={p["id"]}"{T} aria-label="{p["lab"]} 年 {e(norm_subj(p["subj"]))}">{p["lab"]}</a>' for p in ps)
    pick = lambda v: re.sub(r'專業(.文)及', r'\1＋', '、'.join(re.findall(r'（選試(.*?)）', v))) or '其他'
    nq = len(mine(raw)); note = f'會帶入{"這" if nq == n else "題庫裡有的"} {nq} 科，{"" if nm == n else "選擇題"}一題一題出，其他考試同一科的題目也會拿來練。做錯的自動收進錯題本。免費、不用註冊。'
    if not quiz: btn = f'<a class="go" href="{go}"{T}>▶ 從 {top} 年的試題開始寫</a><p class="note">這個類科沒有選擇題。打開試題，就能在申論試卷上直接寫，寫完存在你的瀏覽器裡。免費、不用註冊。</p>'
    elif opt and not want: btn = f'<div class="card"><h2>▶ 開始練，先選你選考的</h2><div class="lv big">{"".join("<a href=" + chr(34) + start(v) + chr(34) + ">" + e(pick(v)) + "</a>" for v in raws)}</div><p class="note">{note}</p></div>'
    else: btn = f'<a class="go" href="{go}"{T}>▶ 開始練{e(s)}</a><p class="note">{note}</p>'
    old = {x['app']: x for x in g['past'] if x['app'] in {norm_subj(t['subj']) for t in gone}}; g['past'] = [x for x in g['past'] if x['app'] not in old]     # 今年那份還沒有，以前的有：放在一起
    lack = ''.join(f'<div class="sj"><div class="sj-h"><div><b>{e(x["subj"])}</b><small>{"實地考試，" if x["kind"] == "實地考試" else ""}題庫還沒有 {top} 年這一份{"，考選部網站也還打不開" if x["dead"] else ""}</small></div>{"" if x["dead"] else f'<a class="mini" href="{e(x["url"])}" target="_blank" rel="noopener">考選部原卷 ↗</a>'}</div>{f'<div class="yr">{chips(old[norm_subj(x["subj"])]["ps"])}</div>' if norm_subj(x["subj"]) in old else ""}</div>' for x in gone)
    def block(x, mini=True):
        p = x['ps'][0]; k = NEW_CHIPS + (1 if '-' in p['lab'] else 0); new, old = x['ps'][:k], x['ps'][k:]
        if len(old) <= 2: new, old = x['ps'], []
        sub = re.findall(r'（(?:包括|含)((?:[^（）]|（[^（）]*）)*)）', full_subj(p['subj'])) if '包括' not in x['key'] else []
        info = '＋'.join(t for t in (f'選擇 {p["nm"]} 題' if p['nm'] else '', f'{"作文" if x["key"].startswith("國文") else "申論"} {p["ne"]} 題' if p['ne'] else '') if t)
        b = f'<a class="mini" href="{APP}#today?subject={u(x["app"])}"{T}>▶ 刷{e(x["app"]) if x["part"] else "這一科"}</a>' if mini and p['nm'] else ''
        more = f'<details class="old"><summary>更早的 {len(old)} 份（{old[0]["y"]}～{old[-1]["y"]} 年）</summary><div class="yr">{chips(old)}</div></details>' if old else ''
        return f'<div class="sj"><div class="sj-h"><div><b>{e(x["key"])}</b><small>{info}{"。包括" + e(sub[0] if len(sub[0]) < 46 else sub[0][:44] + "…") if sub else ""}</small></div>{b}</div><div class="yr">{chips(new)}</div>{more}</div>'
    twice = any('-' in p['lab'] for x in now + g['past'] for p in x['ps'])
    past = f'<details class="old"><summary>以前的科目（{top} 年改名、合併或不考了）：{e("、".join(x["key"] if len(x["key"]) < 26 else x["key"][:24] + "…" for x in g["past"]))}</summary>{"".join(block(x, False) for x in g["past"])}</details>' if g['past'] else ''
    rows = FQ.top(g['papers'], 4, 3); laws = ''
    for law, arts in rows:
        l = FQ.by[law]; al = sorted(alias.get(l['p'], []), key=len); nmq = al[0] if al else law
        laws += f'<h3>{e(law)}</h3><ul class="w">' + ''.join(f'<li><details><summary><b>{art_label(a)}</b><span>考過 {c:,} 次</span></summary><div class="law">{law_text(l, a)}<a class="tx" href="{APP}#laws?q={u(nmq + a)}"{T}>看考過的題目 →</a></div></details></li>' for c, a in arts) + '</ul>'
    Q = ''; F = five(g, [x for x in (same if opt else now) if x['ps'][0]['nm']], FQ); B = ''     # 今年還有考選擇題的科目才拿來出題
    for i, (x, p, m) in enumerate(F, 1):
        r = next((r for r in m['refs'] if r.get('art')), None)
        ref = f' <a href="{APP}#laws?q={u(re.sub("^中華民國", "", r["law"]) + str(r["art"]))}"{T}>看{e(re.sub("^中華民國", "", r["law"]))}{art_label(str(r["art"]))}</a>' if r else ''
        B += f'''<div class="qz" data-k="{p["id"]}:{m["no"]}" data-a="{m["ans"]}"><small>{i}／{len(F)}｜{p["y"]} 年 {e(x["key"])} 第 {m["no"]} 題</small><p>{e(m["q"])}</p>{"".join(f'<button type="button" class="opt" data-o="{l}"><b>{l}</b><span>{e(o)}</span></button>' for l, o in zip("ABCD", m["opts"]))}<div class="ans" role="status" hidden><b></b>{ref}</div></div>'''
    quizbox = f'''<section class="card q5"><h2>先做 {len(F)} 題試試</h2>{B}<div class="qend" hidden><p><b></b>要繼續練，按下面的{"選考科目" if opt and not want else f"「開始練{e(s)}」"}。</p><p class="note">這 {len(F)} 題不留紀錄。到六法裡練，做錯的才會收進錯題本。</p><button type="button" class="again">再做一次</button></div></section>
''' if F else ''
    if nm * 2 < n:
        for x, p, m in essays(now): Q += f'<div class="q"><small>{p["y"]} 年 {e(x["key"])} 申論第 {"一二三四五六七八九十"[m["no"] - 1]} 題</small><p>{e(m["text"])}</p><a class="tx" href="{APP}#exam?paper={p["id"]}"{T}>看整份，自己寫一次 →</a></div>'
    sb = sorted((x for x in by[g['cls']] if x is not g and x['fam'][0] != '專技'), key=lambda x: (order.index(x['fam'][0]) if x['fam'][0] in order else 9, x['short'])) if g['fam'][0] != '專技' else []
    a1, a2 = [x for x in sb if x['fam'][0] in order], [x for x in sb if x['fam'][0] not in order]; lk = lambda v: f'<div class="lv">{"".join(link(x, want) for x in v)}</div>'
    sib = (lk(a1) + (f'<details class="old"><summary>其他特考（{len(a2)} 種）</summary>{lk(a2)}</details>' if a2 else '')) if a1 else lk(a2) if a2 else ''
    cmp_ = f'<p class="note">還在想要不要考這個類科？<a href="{HOME}salary/categories.html" target="_blank" rel="noopener">高普考類科比較</a>可以看錄取人數、錄取標準和起薪。</p>' if g['fam'][0] in PLAIN else ''
    trial = f'<p class="trial"><b>樣本，還沒上線。</b>各科的「刷這一科」、年度和法條都能點，會開啟現在的白紙六法。{f"下面的大按鈕要等上線後才會把 {n} 科一起帶進去，現在先用{e(first['key'])}代替。" if first else ""}</p>' if want else ''
    desc = f'{s}考 {n} 科：{"、".join(names)}{f"，另外 {opt} 科選考" if opt else ""}。民國 {lo} 到 {top} 年的考古題都能線上做{"、馬上對答案" if quiz else "、直接在申論試卷上寫"}，題目裡的條號點了就看得到法條。免費、不用註冊。'
    return head(f'{s}考古題、考試科目｜{lo}～{top} 年{"線上測驗" if quiz else "歷屆試題"}｜白紙六法', desc, url, 2, bool(F)) + f'''{trial}
<h1>{e(g["h1"])} 考古題</h1><p class="lead">{top} 年考 {n} 科{f"（其中 {opt} 科選考）" if opt else ""}，{how}。民國 {lo} 到 {top} 年的考古題，點年度就能做{"" if not quiz else "，馬上對答案" if nm == n else "，選擇題馬上對答案"}。</p>
{when(g, C)}{'<p class="jump"><a href="#subj">考試科目和歷屆試題 ↓</a></p>' if F else ''}
{quizbox}<div id="go">{btn}</div>
<div class="card" id="subj"><h2>考試科目和歷屆試題</h2><p class="note">點年度，就能做那一年的整份試題。{"-1、-2 是那一年的第一次、第二次考試。" if twice else ""}沒列出的年度，是那一年沒考，或題庫還沒有那一份。</p>{"".join(block(x) for x in now)}{lack}{past}</div>
{f'<div class="card"><h2>這幾科最常考的法條</h2><p class="note">時間不夠，先讀這幾條。次數是民國 101 年以來所有考試加起來的。</p>{laws}</div>' if rows else ''}
{f'<div class="card"><h2>申論題長這樣</h2>{Q}</div>' if Q else ''}
{f'<div class="card"><h2>也考{e(g["cls"])}的其他考試</h2><p class="note">科目相近，考古題可以一起練。</p>{sib}</div>' if sib else ''}{cmp_}
''' + FOOT

def link(x, want, pre='../'):
    if want and x['short'] not in want: return f'<i>{e(x["short"])}</i>'
    return f'<a href="{pre}{u(x["slug"])}/">{e(x["short"])}</a>'
SEC = ['司法特考', '調查局特考', '海巡特考', '警察特考', '一般警察特考', '關務特考', '移民特考', '外交特考', '國際經濟商務特考', '民航特考', '國安特考', '身心障礙特考', '原住民族特考', '退除役特考', '離島特考']
def overview(L, want, order):
    sec = collections.defaultdict(list)
    for g in L: sec[(order.index(g['fam'][0]) if g['fam'][0] in order else 7 if g['fam'][0] == '專技' else 8, 0 if g['fam'][0] in order else SEC.index(re.sub('[三四五]等$', '', g['fam'][1])) if g['fam'][0] != '專技' else 0, g['fam'][1] if g['fam'][0] in order else re.sub('[三四五]等$', '', g['fam'][1]) or '專技人員（社工師、護理師、地政士、技師…）')].append(g)
    H = ''.join(f'<details class="card sec"><summary><b>{e(k[2])}</b><span>{len(v)} 個類科</span></summary><div class="lv">{"".join(link(x, want, "") for x in sorted(v, key=lambda x: (-len(x["papers"]), x["short"])))}</div></details>' for k, v in sorted(sec.items()))
    if want: H = f'<div class="card"><h2>先做好的 {len(want)} 頁</h2><div class="lv">{"".join(link(next(g for g in L if g["short"] == w), want, "") for w in want)}</div></div>' + H
    trial = '<p class="trial"><b>樣本，還沒上線。</b>藍框的可以點，虛線的是全部做完會有的。</p>' if want else ''
    return head(f'國考各類科考古題、考試科目｜{len(L)} 個類科線上測驗｜白紙六法', f'初考、普考、高考、地方特考和專技考試，{len(L)} 個類科的考試科目和歷屆試題，線上刷題、選擇題馬上對答案。免費、不用註冊。', SITE + 'c/', 1) + f'''{trial}
<h1>你要考哪一個類科？</h1><p class="lead">點進去，看考哪幾科、歷屆試題，直接開始練。</p>
<input class="find" type="search" placeholder="打類科找，例如：一般行政、社工" aria-label="找類科">{H}<p class="note" id="none" hidden>這裡還沒有這個類科的頁。</p><p class="note">司法、警察、關務這些特考，還有律師、醫師、藥師，題庫裡也有，還沒做成一頁。直接到<a href="../#exam">白紙六法的考古題</a>選考試和科目就能練。</p>
<script>(function(){{var i=document.querySelector('.find'),c=[].slice.call(document.querySelectorAll('.sec')),n=document.getElementById('none');i.oninput=function(){{var q=i.value.replace(/\\s/g,''),any=0;c.forEach(function(d){{var h=0,t=d.querySelector('b').textContent.replace(/（.*/,'');[].forEach.call(d.querySelectorAll('.lv>*'),function(a){{var x=a.textContent+t,ok=!q||x.indexOf(q)>=0||x.indexOf(q.replace('社工','社會工作'))>=0;a.hidden=!ok;a.style.display=ok?'':'none';h+=ok}});d.hidden=!h;d.open=!!q&&h>0;any+=h}});n.hidden=!!any}}}})()</script>
''' + FOOT

def write(out, files, slugs, want):
    """只寫有變的檔；sitemap 的日期＝那一頁內容真的變了的那天"""
    today = datetime.date.today().isoformat(); sm = os.path.join(out, 'sitemap.xml'); old = {}; changed = set()
    if os.path.exists(sm): old = dict(re.findall(r'<loc>([^<]+)</loc><lastmod>([^<]+)</lastmod>', open(sm, encoding='utf-8').read()))
    for p, t in files.items():
        f = os.path.join(out, p); os.makedirs(os.path.dirname(f), exist_ok=True)
        if os.path.exists(f) and open(f, encoding='utf-8').read() == t: continue
        with open(f, 'w', encoding='utf-8') as h: h.write(t)
        changed.add(p)
    for d in glob.glob(os.path.join(glob.escape(os.path.join(out, 'c')), '*', '')):          # 不再有的類科：整頁拿掉
        if os.path.basename(d.rstrip('/')) not in slugs: shutil.rmtree(d)
    if want: return
    U = [(SITE, '')] + [(SITE + 'c/', 'c/index.html')] + [(f'{SITE}c/{u(s)}/', f'c/{s}/index.html') for s in sorted(slugs)]
    t = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + '\n'.join(f'<url><loc>{l}</loc><lastmod>{today if p in changed or l not in old else old[l]}</lastmod></url>' for l, p in U) + '\n</urlset>\n'
    if not os.path.exists(sm) or open(sm, encoding='utf-8').read() != t:
        with open(sm, 'w', encoding='utf-8') as h: h.write(t)
if __name__ == '__main__': main()
