"""題目 → 法條：用「題目＋正確答案」的字詞，跟指定法規每一條比對（雙字詞、加權 IDF），找出最相符的條文"""
import json, re, math
LAWS = {'郵政法': 'K0050001', '郵政儲金匯兌法': 'K0050015', '簡易人壽保險法': 'K0050011', '洗錢防制法': 'G0380131'}
STOP = set('依規定下列何者正確錯誤敘述有關關於之其應得為者於與及或並如以由對在下列何種多久何者為非屬何項選項'.replace('', ' ').split())
def load():
    import os
    src = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'post_laws.json'), encoding='utf-8'))['laws']
    return [(name, no, t) for name, arts in src.items() for no, t in arts if t.strip() and '（刪除）' not in t[:6]]
def grams(t):
    t = re.sub(r'[\s，。、；：「」（）()？?！!．.《》〈〉【】]', '', t)
    t = re.sub(r'依[^，]{0,12}?(法|辦法)規定', '', t)
    return {t[i:i + 2] for i in range(len(t) - 1) if not (t[i] in STOP and t[i + 1] in STOP)}
ARTS = load()
AG = [grams(t) for _, _, t in ARTS]
DF = {}
for g in AG:
    for x in g: DF[x] = DF.get(x, 0) + 1
N = len(ARTS)
def idf(x): return math.log((N + 1) / (DF.get(x, 0) + 0.5))
def law_hint(t):
    hits = [n for n in LAWS if n in t]
    if '洗錢' in t and '洗錢防制法' not in hits: hits.append('洗錢防制法')
    return hits
def match(q):
    """回傳主要條文；「敘述何者錯誤」這類題目，四個選項常常各考一條，另外在 extra 列出各選項對到的條文"""
    r = match1(q)
    if not r or r['how'] == 'cited': return r
    if re.search(r'敘述|何者正確|何者錯誤', q['q']):
        laws = law_hint(q['q'] + ''.join(q['opts'])); ex = []
        for o in q['opts']:
            m = match1({'q': o, 'opts': [o], 'ans': '1'}, laws)
            if m and m.get('ok') and (m['law'], m['art']) not in ex: ex.append((m['law'], m['art']))
        if ex: r['extra'] = ex; r['ok'] = True
    return r
def match1(q, force_laws=None):
    k = int(q['ans'][0]) - 1 if q['ans'][:1].isdigit() else -1
    neg = re.search(r'錯誤|非屬|不屬|不包括|不得|非為|何者非|不正確|不是', q['q'])
    # 問「何者錯誤／非屬」：正確答案是那句錯的話，改用其他三個（對的）選項來比對
    t = q['q'] + ' ' + (' '.join(o for i, o in enumerate(q['opts']) if i != k) if neg else (q['opts'][k] if 0 <= k < len(q['opts']) else ''))
    laws = force_laws or law_hint(q['q'] + ''.join(q['opts']))
    if not laws: return None
    m = re.search(r'第\s*([0-9]+(?:-[0-9]+)?)\s*條', q['q'])
    if m and len(laws) == 1: return {'law': laws[0], 'art': m.group(1), 'how': 'cited', 'score': 1.0}
    qg = grams(t); tot = sum(idf(x) for x in qg) or 1
    sc = []
    for i, (n, no, _) in enumerate(ARTS):
        if n not in laws: continue
        s = sum(idf(x) for x in qg & AG[i]) / tot
        sc.append((s, n, no))
    if not sc: return None
    sc.sort(reverse=True)
    best = sc[0]; second = sc[1][0] if len(sc) > 1 else 0
    conf = best[0] >= 0.22 and best[0] - second >= 0.04
    return {'law': best[1], 'art': best[2], 'how': 'match', 'score': round(best[0], 3), 'gap': round(best[0] - second, 3), 'ok': conf, 'alt': [(round(s, 3), n, no) for s, n, no in sc[1:3]]}
