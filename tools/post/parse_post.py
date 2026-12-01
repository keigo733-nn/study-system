"""郵局（中華郵政職階人員甄試）試題 PDF → 題目 JSON
版面：A3 橫式雙欄；題號格式「【答】題號.」；選項開頭是 Wingdings 圓圈數字。
題組：「一、」「二、閱讀測驗」「第一篇：」這類標題後面的文章，接到後面的題目上（passage）；
「短文寫作」的題目另外收成 essays。"""
import pdfplumber, re, sys

def is_wd(c): return 'Wingdings' in c['fontname']
ASC = re.compile(r'[A-Za-z0-9’\'",.;:!?)(\-_/%$]')
def join(a, b):
    if a and b and re.match(r'[A-Za-z0-9(“"]', b[0]) and re.match(r'[A-Za-z0-9,.;:!?)’”"_]', a[-1]): return a + ' ' + b
    return a + b

def col_split(page):
    W = page.width
    # 只認題號的「【數字】」（說明文字裡也有【…】，不能拿來判斷）
    cs = page.chars; xs = []
    for i, c in enumerate(cs):
        if c['text'] == '【' and c['x0'] > W * 0.42:
            nx = [d for d in cs[i + 1:i + 4] if abs(d['top'] - c['top']) < 3]
            if nx and nx[0]['text'] in '1234#＊*': xs.append(c['x0'])
    return (min(xs) - 6) if xs else W / 2

def lines_of(page, x0, x1):
    cs = [c for c in page.chars if x0 <= c['x0'] < x1 and c['text'].strip() != '']
    cs.sort(key=lambda c: c['top'])
    out, cur, top = [], [], None
    for c in cs:
        if top is None or c['top'] - top > 4:
            if cur: out.append(sorted(cur, key=lambda z: z['x0']))
            cur, top = [c], c['top']
        else: cur.append(c)
    if cur: out.append(sorted(cur, key=lambda z: z['x0']))
    return out

def text_of(ln):
    """一行的文字；Wingdings 選項記號換成 \\x00；英文字之間依字距補空白"""
    s, prev = '', None
    for c in ln:
        t = '\x00' if is_wd(c) else c['text']
        if prev is not None and t != '\x00' and s and s[-1] != '\x00':
            gap = c['x0'] - prev['x1']
            if gap > prev['size'] * 0.18 and (ASC.match(t) or ASC.match(s[-1])): s += ' '
        s += t; prev = c
    return s

def head_info(pdf):
    p0 = pdf.pages[0]
    qtops = [c['top'] for c in p0.chars if c['text'] == '【' and c['x0'] < col_split(p0)]
    # 標頭可能橫跨兩欄：取第一題以上、整頁寬度的文字（再加上左欄，保險）
    lim = min([t for t in qtops if t > 80] or [260])
    top = [ln for ln in lines_of(p0, 0, p0.width + 1) if ln[0]['top'] < lim - 2]
    def contiguous(ln):              # 從左邊開始，字與字之間沒有大空隙才算同一句（避免抓到右欄的題目）
        out = [ln[0]]
        for c in ln[1:]:
            if c['x0'] - out[-1]['x1'] > 40: break
            out.append(c)
        return out
    t = ''.join(text_of(contiguous(ln)).replace(' ', '') for ln in top if ln[0]['x0'] < col_split(p0))
    if '入場' not in t: t = ''.join(text_of(ln).replace(' ', '') for ln in lines_of(p0, 0, col_split(p0)))
    m = re.search(r'(\d{2,3})年', t); year = int(m.group(1)) if m else 0
    cls = re.search(r'職階[／/]甄[選試]類科【代碼】：(.*?)第[一二三四五]節', t)
    subj = re.search(r'第[一二三四五]節[／/](.*?)[：:](.*?)[＊*●]?入場', t)
    return year, (cls.group(1) if cls else ''), (subj.group(2) if subj else ''), (subj.group(1) if subj else '')

HEAD = re.compile(r'^\s*(?:[壹貳參肆伍陸]、|[一二三四五六七八九十]+、|第[一二三四五六七八九十]+篇[：:]?|【第\s*\d)')
def parse(path):
    pdf = pdfplumber.open(path)
    year, cls, subject, part = head_info(pdf)
    qs, essays, cur, mode, ctx, ess = [], [], None, None, '', None
    started = False
    def flush_ess():
        nonlocal ess
        if ess and ess.strip(): essays.append({'no': len(essays) + 1, 'text': ess.strip()})
        ess = None
    for page in pdf.pages:
        W = page.width; sp = col_split(page)
        for x0, x1 in ((0, sp), (sp, W + 1)):
            segs = []
            for ln in lines_of(page, x0, x1):
                t = text_of(ln).strip()
                # 圖、表標籤（【圖 29】、【表 40】）抽掉，記下這題有附圖
                t = re.sub(r'【\s*\.?\s*([圖表])\s*(\d+)\s*】', lambda m: '\x01', t)
                t = re.sub(r'(【\s*[1-4]\s*】\s*\d{1,3})\s*\x01\s*[\.．]?', lambda m: m.group(1) + '.\x01', t)
                # 同一行裡夾到下一題的題號：從題號切開
                for k, piece in enumerate(re.split(r'(?=【\s*[1-4#＊*]\s*】\s*\d{1,3}\s*[\.．])|(?=【第\s*\d)', t)):
                    if piece.strip(): segs.append(piece.strip())
            for s in segs:
                fig = '\x01' in s; s = s.replace('\x01', '').strip()
                if fig and cur is not None: cur['fig'] = True
                if not s or re.match(r'^【請接續背面】', s) or re.match(r'^第[一二三四]部分', s): continue
                m = re.match(r'^【\s*([1-4#＊*]|[1-4](?:[,，、或][1-4])*)\s*】\s*(\d{1,3})\s*[\.．]\s*(.*)$', s)
                if m:
                    flush_ess(); started = True
                    if cur: qs.append(cur)
                    cur = {'no': int(m.group(2)), 'ans': m.group(1), 'q': '', 'opts': []}
                    if fig: cur['fig'] = True
                    if ctx: cur['passage'] = ctx
                    s = m.group(3); mode = 'q'
                elif HEAD.match(s) and '\x00' not in s:
                    # 段落標題：開始收集題組文章；「短文寫作／作文」則收成申論（作文）題
                    flush_ess(); started = True
                    if cur: qs.append(cur); cur = None
                    if re.search(r'短文寫作|作文|寫作', s) and not re.search(r'閱讀', s): ess = re.sub(r'【[^】]*】', '', HEAD.sub('', s)); mode = 'e'
                    else: ctx = ''; mode = 'p'
                    continue
                if mode == 'e': ess = join(ess, s); continue
                if mode == 'p' or (cur is None and started):
                    if cur is None: ctx = join(ctx, s) if ctx else s; mode = 'p'; continue
                if cur is None: continue
                parts = s.split('\x00')
                head, rest = parts[0], parts[1:]
                if head.strip():
                    if mode == 'q' or not cur['opts']: cur['q'] = join(cur['q'], head.strip())
                    else: cur['opts'][-1] = join(cur['opts'][-1], head.strip())
                for r in rest:
                    cur['opts'].append(r.strip()); mode = 'o'
    if cur: qs.append(cur)
    flush_ess()
    for q in qs:
        if re.search(r'【\s*[圖表]|如圖|下圖|上圖|附圖|圖中|甲[-~～－]?[丁戊]圖|下表|上表|表中', q['q']): q['fig'] = True
        if not q['q'] and q.get('passage'): q['q'] = f'依上文，選出第 {q["no"]} 題空格最適當的答案'
    return {'year': year, 'cls': cls, 'subject': subject, 'part': part, 'qs': qs, 'essays': essays}

if __name__ == '__main__':
    for f in sys.argv[1:]:
        r = parse(f); qs = r['qs']
        bad = [q['no'] for q in qs if len(q['opts']) != 4 or not q['q']]
        nos = [q['no'] for q in qs]
        print(f.split('/')[-1], r['year'], r['subject'][:30], '| 題數', len(qs), '| 連續', nos == list(range(1, len(qs) + 1)), '| 不完整', bad[:8], '| 題組', sum(1 for q in qs if q.get('passage')), '| 作文', len(r['essays']))
