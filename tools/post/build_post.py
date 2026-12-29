"""郵局試題 PDF → 白紙六法題庫（獨立資料夾 docs/exams/post/）
用法：python3 build_post.py PDF資料夾 輸出資料夾(docs/exams/post) [來源網址清單.txt]
產生：index.json（跟主題庫同格式，app 讀取時合併）、artfreq.json（明文 laws＋推定 inf）、p/<id>.json"""
import sys, os, re, json, hashlib, glob, datetime
sys.path.insert(0, os.path.dirname(__file__))
import parse_post as P, match_art as M

ORG = '中華郵政職階人員甄試'
LETTER = 'ABCD'
CANON = [  # 郵局的科目很固定：認關鍵字對應成標準名稱（PDF 標頭有時會夾到別的文字）
    (r'郵政三法概要', '郵政三法概要及金融科技知識'),
    (r'郵政三法大意.*邏輯推理', '郵政三法大意及金融科技知識及邏輯推理'),
    (r'郵政三法大意', '郵政三法大意及金融科技知識'),
    (r'郵政三法', '郵政三法及金融科技知識'),
    (r'企業管理大意', '企業管理大意及洗錢防制法大意'),
    (r'資訊規劃與管理大意', '資訊規劃與管理大意及洗錢防制法大意'),
    (r'郵政法規大意|郵政法大意', '郵政法規大意及交通安全常識'),
    (r'臺灣自然及人文地理|台灣自然及人文地理', '臺灣自然及人文地理'),
    (r'^國文.*英文|國文\(.*\)及英文', '國文及英文'),
]
def clean_subj(s):
    for pat, name in CANON:
        if re.search(pat, s): return name
    s = re.split(r'注意|【', s)[0]
    s = re.sub(r'[（(][^）)]*[）)]', '', s)
    s = re.sub(r'[（(]註\d+[）)]', '', s)
    return re.sub(r'\s+', '', s).strip('：:')
def level_of(cls):
    for k in ('專業職(二)內勤', '專業職(二)外勤', '專業職(一)', '營運職'):
        if k.replace('(', '').replace(')', '') in cls.replace('(', '').replace(')', '').replace('（', '').replace('）', ''): return '郵局' + k
    return '郵局'
def classes_of(cls):
    t = re.sub(r'【[^】]*】', '|', cls)
    t = re.sub(r'^.*?[／/\-－]', '', t, count=1) if '／' in t or '/' in t else re.sub(r'^.*?-', '', t, count=1)
    out = []
    for x in re.split(r'[|、]', t):
        x = re.sub(r'[\-－]?[（(]?限身心障礙人士(報考)?[）)]?', '', x.strip(' 、-－'))
        x = re.sub(r'類科$', '', x)
        if x and x not in out: out.append(x)
    return out or ['全類組']

def pdfs_to_papers(pdf_dir, out_dir, url_list=None):
    """新抓到的 PDF → p/<id>.json；已經有的試卷不覆蓋（研訓院會移除舊檔，題庫只增不減）"""
    urls = {}
    if url_list and os.path.exists(url_list):
        for u in open(url_list, encoding='utf-8'):
            u = u.strip(); m = re.search(r'/Download/([^/]+)/HistoryPaper/([^/?]+)', u)
            if m: urls[m.group(1) + '_' + m.group(2)] = u
    os.makedirs(os.path.join(out_dir, 'p'), exist_ok=True)
    added = 0
    for f in sorted(glob.glob(os.path.join(pdf_dir, '*.pdf'))):
        with open(f, 'rb') as fh:
            if fh.read(4) != b'%PDF': continue
        try: r = P.parse(f)
        except Exception as e: print('解析失敗', os.path.basename(f), e); continue
        qs = r['qs']
        good = [q for q in qs if len(q['opts']) == 4 and q['q'] and re.fullmatch(r'[1-4]', q['ans'])]
        if len(qs) < 20 or len(good) < len(qs) * 0.9:
            print('略過（解析不完整）', os.path.basename(f), len(good), '/', len(qs)); continue
        subj = clean_subj(r['subject']); lv = level_of(r['cls']); cl = classes_of(r['cls']); y = r['year']
        key = f'{y}|{lv}|{subj}'
        pid = f'{y}POST-' + hashlib.md5(key.encode()).hexdigest()[:4].upper()
        dst = os.path.join(out_dir, 'p', pid + '.json')
        if os.path.exists(dst): continue
        base = os.path.basename(f)[:-4]
        mcq = []
        for q in qs:
            ok = re.fullmatch(r'[1-4]', q['ans'])
            extra = {}
            if q.get('passage'): extra['passage'] = q['passage']
            if q.get('fig'): extra['fig'] = True
            if len(q['opts']) != 4 or not q['q']: extra['broken'] = True
            mcq.append({**extra, 'no': q['no'], 'q': q['q'], 'opts': q['opts'], 'ans': LETTER[int(q['ans']) - 1] if ok else q['ans'],
                        'multi': False, 'pts': (1.5 if q['no'] <= 40 else 2.0) if len(qs) == 60 else round(100 / len(qs), 2), 'refs': []})
        p = {'id': pid, 'year': y, 'exam': f'{y}年{ORG}', 'level': lv, 'subject': subj, 'code': '', 'type': '測驗題', 'fixed': False,
             'classes': cl, 'source': urls.get(base + '.pdf') or urls.get(base) or '', 'org': ORG + '（台灣金融研訓院公告）',
             'essays': [{'no': e['no'], 'text': e['text'], 'score': None} for e in r.get('essays', [])], 'mcq': mcq}
        json.dump(p, open(dst, 'w', encoding='utf-8'), ensure_ascii=False)
        added += 1; print('＋ 新增', pid, y, lv, subj, len(mcq), '題')
    return added

def rebuild(out_dir):
    """從 p/ 裡所有試卷重新產生 index.json 和 artfreq.json（法條對應每次重算，比對方法改進後舊試卷也會跟著更新）"""
    exams, classes, levels, rows, ids = [], [], [], [], []
    laws, inf = {}, {}
    files = sorted(glob.glob(os.path.join(out_dir, 'p', '*.json')), key=lambda f: os.path.basename(f), reverse=True)
    for f in files:
        p = json.load(open(f, encoding='utf-8')); pid = p['id']; y = p['year']
        if not any(e[0] == f'{y}POST' for e in exams): exams.append([f'{y}POST', y, p['exam'], ORG])
        ei = [e[0] for e in exams].index(f'{y}POST')
        for c in p['classes']:
            if c not in classes: classes.append(c)
        if p['level'] not in levels: levels.append(p['level'])
        for q in p['mcq']:
            if q.get('broken') or q['ans'] not in LETTER: continue
            qq = {'q': q['q'], 'opts': q['opts'], 'ans': str(LETTER.index(q['ans']) + 1)}
            m = M.match(qq)
            if m and (m.get('ok') or m['how'] == 'cited'):
                tgt = laws if m['how'] == 'cited' else inf
                for lw, a in [(m['law'], m['art'])] + [x for x in (m.get('extra') or []) if x != (m['law'], m['art'])]:
                    tgt.setdefault(lw, {}).setdefault(a, []).append((pid, q['no']))
        rows.append([pid, ei, p['subject'], len(p['mcq']), len(p.get('essays', [])), 0, [classes.index(c) for c in p['classes']], [levels.index(p['level'])]])
        ids.append(pid)
    def pack(d): return {lw: {a: [v for pid, no in arr for v in (ids.index(pid), no)] for a, arr in arts.items()} for lw, arts in d.items()}
    json.dump({'updated': datetime.datetime.now().strftime('%Y-%m-%d %H:%M'), 'source': ORG + '（台灣金融研訓院公告）',
               'fields': ['id', 'exam', 'subject', 'nMcq', 'nEssay', 'fixed', 'classes', 'levels'],
               'exams': exams, 'classes': classes, 'levels': levels, 'papers': rows},
              open(os.path.join(out_dir, 'index.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    json.dump({'v': 3, 'ids': ids, 'laws': pack(laws), 'inf': pack(inf)}, open(os.path.join(out_dir, 'artfreq.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    n = sum(len(v) // 2 for a in pack(inf).values() for v in a.values()) + sum(len(v) // 2 for a in pack(laws).values() for v in a.values())
    print(f'題庫：{len(rows)} 份試卷、{sum(r[3] for r in rows)} 題、{sum(r[4] for r in rows)} 題作文；法條對應 {n} 筆')

if __name__ == '__main__':
    # 用法：python3 build_post.py PDF資料夾 docs/exams/post [網址清單.txt]（PDF 資料夾給 - 表示只重產索引）
    pdf_dir, out_dir = sys.argv[1], sys.argv[2]
    if pdf_dir != '-': print('新增', pdfs_to_papers(pdf_dir, out_dir, sys.argv[3] if len(sys.argv) > 3 else None), '份試卷')
    rebuild(out_dir)
