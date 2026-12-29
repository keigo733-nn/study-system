#!/usr/bin/env python3
"""經濟部所屬事業機構（台電、中油、台糖、台水）新進職員、台電新進僱用人員甄試試題 PDF → 白紙六法題庫（docs/exams/moea/）
來源：台灣電力公司「歷年新進職員試題解答」「歷年新進僱用人員(養成班)試題解答」（試題依著作權法第 9 條不受著作權保護）
用法：python3 build_moea.py PDF資料夾 docs/exams/moea 法規索引(laws/index.json)
產生：p/<id>.json（跟考選部試卷同格式）、index.json；artfreq.json 由 exam_pipeline.write_artfreq 產生"""
import sys, os, re, json, glob, hashlib, datetime, unicodedata
import pdfplumber
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from parse_exam import glue

SRC_PAGE = {'職員': 'https://www.taipower.com.tw/2289/2544/2554/2556/', '僱用': 'https://www.taipower.com.tw/2289/2544/2554/2557/'}
FOOT = re.compile(r'第\s*\d+\s*頁\s*[，,]\s*共\s*\d+\s*頁|【\s*請\s*翻\s*頁.*】|^\s*【.*作答】\s*$')
CJK = r'[㐀-鿿＀-￯，。、；：「」（）！？]'
def tidy(s):
    s = re.sub(rf'(?<={CJK})[ \t]+(?={CJK})', '', s)
    s = re.sub(rf'(?<={CJK})[ \t]+(?=[A-Za-z0-9])|(?<=[A-Za-z0-9])[ \t]+(?={CJK})', lambda m: m.group(0) if False else '', s) if False else s
    s = re.sub(r'○\s*([1-9])', lambda m: '①②③④⑤⑥⑦⑧⑨'[int(m.group(1)) - 1], s)
    return re.sub(r'[ \t]{2,}', ' ', s).strip()

def lines_of(path):
    with pdfplumber.open(path) as pdf:
        txt = '\n'.join((p.extract_text() or '') for p in pdf.pages)
    txt = ''.join(unicodedata.normalize('NFKC', c) if '\uf900' <= c <= '\ufaff' else c for c in txt)   # 相容字（例如 U+F9D0「類」）轉回一般字
    txt = txt.translate({0xf081 + i: chr(0x2460 + i) for i in range(10)})                                         # Wingdings 字型的 ①～⑩
    out = []
    for l in txt.split('\n'):
        if not l.strip() or FOOT.search(l): continue
        if re.fullmatch(r'\s*送分\s*\]+\s*', l) and out: out[-1] = out[-1]; continue      # 「[一律35. …」下一行的「送分]」
        l = re.sub(r'^\s*\[一律\s*(?=\d)', '[一律送分] ', l)                       # 「[一律35.」（送分] 掉到下一行）
        out.append(l)
    return out

def header(lines, fname):
    head = '\n'.join(lines[:12])
    y = int(re.search(r'(\d{3})\s*年', head).group(1)) if re.search(r'(\d{3})\s*年', head) else int(re.match(r'(\d{3})', fname).group(1))
    staff = '新進職員' in head or '新進職員' in fname
    m = re.search(r'類\s*別\s*[:：]\s*(.+?)\s*節', head)
    c = re.sub(r'\s', '', m.group(1)) if m else ''
    cls = ['全類組'] if not c or '全部' in c else [x for x in re.split(r'[、,，]', c) if x]
    m = re.search(r'科\s*目\s*[:：]\s*(.+)', head)
    subj = m.group(1) if m else ''
    subj = re.sub(r'^專業科目\s*[A-Z]?\s*[（(](.*)[）)]\s*$', r'\1', subj.strip())
    subj = re.sub(r'^共同科目\s*[（(](.*)[）)]$', r'\1', subj)
    subj = re.sub(r'\d\.\s*', '', subj); subj = re.sub(r'\s+', '、', subj.strip()); subj = subj.replace('、、', '、').strip('、')
    if '國文' in subj and '英文' in subj: subj = '國文及英文'
    if cls == ['全類組'] and staff:                                              # 標頭沒讀到類別：用檔名「科目A_法務_…」
        m = re.search(r'科目[AB]?_([^_]+)_', fname)
        if m: cls = [m.group(1)]
    return y, staff, cls, subj

QRE = re.compile(r'^\[+\s*(一律(?:送分)?|[A-D#＃*]?(?:\s*[、,或]\s*[A-D])*|[^\]]{0,6})\s*\]+\s*(\d{1,2})\s*[.．、]\s*(.*)$')
def unlines(ls):
    """PDF 換行的幾行接回去：中文直接接，英文要補空格（不然會變成 studyin）"""
    out = ''
    for l in ls: out = glue(out, l.strip())
    return tidy(out)

def mostly_en(t):
    return len(t) >= 120 and sum(c.isascii() for c in t) > len(t) * .8

def split_passage(q):
    """第二篇以後的短文緊接在前一題的 (D) 後面：把它從選項裡拿出來。回傳短文（沒有就是空字串）。
    克漏字看有沒有下一題的空格編號，例如 (31)；閱讀測驗看後面是不是還有一大段英文"""
    k = next((i for i, l in enumerate(q['raw']) if '(D)' in l), None)
    rest = q['raw'][k + 1:] if k is not None else []
    t = unlines(rest)
    if not mostly_en(t) or not (re.search(rf"[（(]\s*{q['no'] + 1}\s*[)）]", t) or len(rest) >= 5 and len(t) >= 350): return ''
    q['raw'] = q['raw'][:k + 1]
    return t

def parse_mcq(lines):
    qs, cur, ctx, group = [], None, [], ''
    for l in lines:
        m = QRE.match(l.strip())
        if m:
            more = split_passage(qs[-1]) if qs and cur is not None else ''
            if more: group = more
            elif cur is None: group = unlines(ctx)                                 # 分段標題後面、題目前面的文字＝這一段的短文
            ctx = []
            cur = {'no': int(m.group(2)), 'ans': m.group(1), 'raw': [m.group(3)]}; qs.append(cur)
            blanks = [int(n) for n in re.findall(r'[（(]\s*(\d{1,2})\s*[)）]', group)]
            if cur['no'] - 1 in blanks and cur['no'] not in blanks: group = ''        # 克漏字的空格編號用完了：後面的題目不是這一篇
            if mostly_en(group): cur['passage'] = group                            # 短文都在英文科；國文、法科的說明文字不算
            continue
        if re.match(r'^[一二三四五六七八九十]+、\S{1,12}$', l.strip()) or re.match(r'^[壹貳參肆]、', l.strip()):   # 分段標題（例如「二、文法及慣用語」）
            if cur is not None or ctx: cur, ctx, group = None, [], ''
            continue
        if cur is None: ctx.append(l); continue
        cur['raw'].append(l)
    out = []
    for q in qs:
        t = '\n'.join(q['raw'])
        pos = [t.find(f'({c})') for c in 'ABCD']
        if any(p < 0 for p in pos) or pos != sorted(pos):
            out.append({'no': q['no'], 'q': unlines(q['raw']), 'opts': [], 'ans': '', 'broken': True}); continue
        stem = unlines(t[:pos[0]].split('\n'))
        psg = {'passage': q['passage']} if q.get('passage') else {}
        if psg and not stem: stem = f'（題組第 {q["no"]} 題：依上方短文作答）'
        opts = [tidy(t[pos[i] + 3:(pos[i + 1] if i < 3 else len(t))].replace('\n', ' ')) for i in range(4)]
        a = re.sub(r'\s', '', q['ans']).replace(',', '、')
        letters = re.findall(r'[A-D]', a)
        if '一律' in a or '送分' in a: out.append({'no': q['no'], 'q': stem, 'opts': opts, 'ans': '一律送分', **psg}); continue
        ans = '或'.join(letters) if len(letters) > 1 else (letters[0] if letters else ('#' if a else ''))
        out.append({'no': q['no'], 'q': stem, 'opts': opts, 'ans': ans, **psg})
    return out

def parse_essays(lines):
    start = next((i for i, l in enumerate(lines) if re.match(r'^(一、|壹、|寫作題目)', l.strip())), None)
    if start is None: return []
    es, cur = [], None
    for l in lines[start:]:
        s = l.strip()
        if re.match(r'^貳、', s): break                                          # 共同科目：貳、英文 之後是選擇題
        m = re.match(r'^([一二三四五六七八九十]+)、(.*)$', s)
        if m and (cur is None or re.search(r'[（(]\s*\d+\s*分\s*[）)]', cur['t'][-1] if cur['t'] else '') or len(cur['t']) > 1):
            cur = {'no': len(es) + 1, 't': [m.group(2)]}; es.append(cur); continue
        if s.startswith('寫作題目'): cur = {'no': len(es) + 1, 't': []}; es.append(cur); continue
        if cur is not None: cur['t'].append(s)
    def para(ls):                                                                 # PDF 每行斷開：只在小題「(一)」前換行
        out = ''
        for l in ls: out += ('\n' if out and re.match(r'^[（(][一二三四五六七八九十]+[)）]', l) else '') + l
        return out
    return [{'no': e['no'], 'text': tidy(para(e['t'])), 'score': None} for e in es if ''.join(e['t']).strip()]

def build(pdf_dir, out_dir, laws_index):
    from parse_exam import build_law_matcher
    find0 = build_law_matcher(laws_index)
    ABBR = [(r'(?<!政府)採購法(?!規)', '政府採購法'), (r'勞基法', '勞動基準法'), (r'職安法', '職業安全衛生法'), (r'個資法', '個人資料保護法'),
            (r'行程法', '行政程序法'), (r'國賠法', '國家賠償法'), (r'公服法', '公務員服務法'), (r'土登規則', '土地登記規則')]
    def find(t):                                                                  # 國營考題常用簡稱：只在比對時展開，題目原文不改
        for a, b in ABBR: t = re.sub(a, b, t)
        return find0(t)
    os.makedirs(os.path.join(out_dir, 'p'), exist_ok=True)
    papers = {}
    for f in sorted(glob.glob(os.path.join(pdf_dir, '*.pdf'))):
        with open(f, 'rb') as fh:
            if fh.read(4) != b'%PDF': continue
        name = os.path.basename(f)[:-4]
        try: lines = lines_of(f)
        except Exception as e: print('讀不出來', name, e); continue
        y, staff, cls, subj = header(lines, name)
        mcq = parse_mcq(lines)
        mcq = [q for q in mcq if q['ans'] or q.get('broken')] if any(q['ans'] for q in mcq) else []
        essays = [] if mcq and not re.search(r'國文.*論文寫作|作文', '\n'.join(lines[:30])) else parse_essays(lines)
        if mcq and essays: essays = essays[:1]                                     # 共同科目：國文作文 1 篇＋英文選擇題
        if not mcq and not essays: print('沒有題目', name); continue
        lv = '國營聯招職員' if staff else '台電僱用人員'
        key = f'{y}|{lv}|{subj}'
        pid = f'{y}MOEA-' + hashlib.md5(key.encode()).hexdigest()[:4].upper()
        good = [q for q in mcq if not q.get('broken') and q['ans']]
        score = len(good) * 10 + len(essays)
        if pid in papers and papers[pid]['_score'] >= score: continue
        n = len(mcq)
        papers[pid] = {'_score': score, 'id': pid, 'year': y, 'exam': f'{y}年經濟部所屬事業機構新進職員甄試' if staff else f'{y}年台灣電力公司新進僱用人員甄試',
            'level': lv, 'subject': subj, 'code': '', 'type': '測驗題' if mcq and not essays else ('申論題' if not mcq else '混合'), 'fixed': False,
            'classes': cls, 'source': SRC_PAGE['職員' if staff else '僱用'], 'org': '經濟部所屬事業機構甄試（台灣電力公司公告）',
            'essays': [{**e, 'refs': find(e['text'])} for e in essays],
            'mcq': [{**({'broken': True} if q.get('broken') else {}), **({'passage': q['passage']} if q.get('passage') else {}), 'no': q['no'], 'q': q['q'], 'opts': q['opts'], 'ans': q['ans'] or '#', 'multi': False,
                     'pts': round(100 / n, 2) if n else 0, 'refs': find(q['q'] + ' ' + ' '.join(q['opts']))} for q in mcq],
            '_file': name}
    for pid, p in papers.items():
        bad = sum(1 for q in p['mcq'] if q.get('broken'))
        print(f"{pid} {p['year']} {p['level']} {p['subject']}｜{'、'.join(p['classes'])}｜選擇 {len(p['mcq'])}（壞 {bad}）申論 {len(p['essays'])}｜{p['_file']}")
        p = {k: v for k, v in p.items() if not k.startswith('_')}
        json.dump(p, open(os.path.join(out_dir, 'p', pid + '.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    rebuild(out_dir, os.path.dirname(laws_index))

def rebuild(out_dir, laws_dir=None):
    exams, classes, levels, rows = [], [], [], []
    for f in sorted(glob.glob(os.path.join(out_dir, 'p', '*.json')), key=os.path.basename, reverse=True):
        p = json.load(open(f, encoding='utf-8')); y = p['year']; ek = f"{y}MOEA{'S' if p['level'] == '國營聯招職員' else 'E'}"
        if not any(e[0] == ek for e in exams): exams.append([ek, y, p['exam'], '經濟部所屬事業機構甄試'])
        for c in p['classes']:
            if c not in classes: classes.append(c)
        if p['level'] not in levels: levels.append(p['level'])
        rows.append([p['id'], [e[0] for e in exams].index(ek), p['subject'], len(p['mcq']), len(p['essays']), 0, [classes.index(c) for c in p['classes']], [levels.index(p['level'])]])
    json.dump({'updated': datetime.datetime.now().strftime('%Y-%m-%d %H:%M'), 'source': '經濟部所屬事業機構甄試（台灣電力公司公告）',
               'fields': ['id', 'exam', 'subject', 'nMcq', 'nEssay', 'fixed', 'classes', 'levels'], 'exams': exams, 'classes': classes, 'levels': levels, 'papers': rows},
              open(os.path.join(out_dir, 'index.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    ids = [r[0] for r in rows]
    load = lambda pid: json.load(open(os.path.join(out_dir, 'p', pid + '.json'), encoding='utf-8'))
    from exam_pipeline import artfreq_of
    out = {'v': 3, 'updated': datetime.datetime.now().strftime('%Y-%m-%d %H:%M'), 'ids': ids, 'laws': artfreq_of(ids, load)}
    if laws_dir and os.path.exists(os.path.join(laws_dir, 'index.json')):
        try:
            from infer_articles import infer_freq
            out['inf'] = infer_freq(ids, load, laws_dir)
        except Exception as e: print('推定條文略過：', e)
    json.dump(out, open(os.path.join(out_dir, 'artfreq.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print('明文條號', sum(len(v) // 2 for a in out['laws'].values() for v in a.values()), '題次；推定', sum(len(v) // 2 for a in out.get('inf', {}).values() for v in a.values()), '題次')
    print(f'題庫：{len(rows)} 份試卷、{sum(r[3] for r in rows)} 題選擇、{sum(r[4] for r in rows)} 題申論')

if __name__ == '__main__':
    build(sys.argv[1], sys.argv[2], sys.argv[3])
