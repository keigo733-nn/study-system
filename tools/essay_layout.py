"""
申論題的文字：照字印的位置重讀一次，換掉原本照檔案順序抓的文字。

照檔案順序抓的文字有兩個毛病：算式的符號是亂碼、上下標和分數跑掉；題目跨頁時，
「（請接背面）」和下一頁的考試名稱、類科、科目會混進題目中間。
這裡只換文字，題號、配分照原本切好的；跟原本對不起來的不動。
"""
import re
import unicodedata

from pdf_layout import ROW, loose

HEAD = re.compile(r'^(?:等別|類科|類[（(]科[）)]別|科目|考試別|考試時間|組別|系所|頁次|代號|全[一二三四五六七八九十\d]+[張頁]|[（(][正背]面[）)]|第[一二三四五六七八九十\d]+[張頁]$)[：:（(]?')
NAME = re.compile(r'^\d{2,3}年.*(?:考試|試題)|考試試題|^考試|試題$|代號[：:]\d|^\d{5}(?:[、,，\-－]\d{5})*$|^\d+[-－−]\d+$')
FOOT = re.compile(r'^[（(]?(?:請(?:接|續|翻)|背面|正面|尚有|後面還有|試題(?:完|結束)|以下空白)[^。？]{0,14}[）)]?$')
ENUM = re.compile(r'^(?:[①-⑳⑴-⒇㈠-㈩\ue129-\ue137\ue063-\ue06e\ue000-\ue013\ue0c6-\ue0d9]|[（(][一二三四五六七八九十\d]{1,2}[）)]|\d{1,2}[.．、](?!\d)|[一二三四五六七八九十]{1,2}、)')
CN = '一二三四五六七八九十'
KEEP = re.compile(r'[\u3400-\u9fff\U00020000-\U0003ffffA-Za-z0-9\u3040-\u30ff\uac00-\ud7a3]')      # 對位置用的字：中文、英文、數字


def key(t):
    """對照用：只留中文、英文、數字，全形半形、相容字算一樣"""
    return ''.join(KEEP.findall(unicodedata.normalize('NFKC', re.sub('[①-⓿㈠-㈩㊀-㊉]', '', t))))


def body_rows(rows):
    """拿掉每一頁的頁首（考試名稱、等別、類科、科目）和頁尾（請接背面）"""
    pages = {}
    for r in rows:
        if re.search('[\uf900-\ufaff\u2f00-\u2fdf]', r[1]):        # 相容字（六、不、理…另一個編碼）換回一般字：一個字換一個字，位置不變
            r = (r[0], ''.join(unicodedata.normalize('NFKC', c) if '\uf900' <= c <= '\ufaff' or '\u2f00' <= c <= '\u2fdf' else c for c in r[1]), *r[2:])
        pages.setdefault(r[3], []).append(r)
    out = []
    for no in sorted(pages):
        rs, cut = sorted(pages[no], key=lambda r: r[4]), 0
        bare = [re.sub(r'\s', '', r[1]) for r in rs]
        for i, t in enumerate(bare):
            if rs[i][4] > (430 if no == min(pages) else 330) or re.match(f'[{CN}]{{1,3}}、', t) and not re.search('注意', bare[i - 1] if i else ''):
                break
            if HEAD.search(t) or i - cut < 4 and NAME.search(t) or no == min(pages) and re.search('座號|^※|注意：|不予計分|不必抄題|電子計算器|本國文字作答|鋼筆|鉛筆', t):
                cut = i + 1
        while 0 < cut < len(rs) and rs[cut][0] > 115 and rs[cut][4] - rs[cut - 1][4] < 25 and not ENUM.match(bare[cut]) and rs[cut][0] >= rs[cut - 1][0] + 20:      # 類科、科目名稱太長換行
            cut += 1
        for r, t in zip(rs[cut:], bare[cut:]):
            if FOOT.match(t) or re.fullmatch(r'(?:代號|頁次)[：:][\d\-－−、,，（）()正背面全一二三四五六七八九十張頁第]*', t) or re.fullmatch(r'[\d、\-－−]{5,}', t) and r[0] > 380:
                continue
            out.append(r)
    return out


def refine(essays, rows, glue, tidy, marks, right=None, spans=None):
    """essays：原本切好的 [{'no', 'text', …}]；rows：rows_of 讀出來的。回傳 [(新文字 或 None, 說明)]，跟 essays 一一對應"""
    spans = {} if spans is None else spans
    rows = body_rows(rows)
    xs = sorted(round(r[0]) for r in rows if len(r[1]) > 20)
    rows = gaps(loose(rows, xs[len(xs) // 2] if xs else 89, None, glue, essay=True))
    if not rows:
        return [(None, '沒有字')] * len(essays)
    S, pos = [], []                                           # 全部的字接成一串，記住每個字在第幾行第幾個
    for i, r in enumerate(rows):
        for j, c in enumerate(r[1]):
            k = key(c)
            if k:
                S.append(k); pos += [(i, j)] * len(k)
    S = ''.join(S)
    ends = sorted(r[2] for r in rows if len(r[1]) > 20)
    right = right or (ends[int(len(ends) * .9)] if ends else 9e9)
    CN = '一二三四五六七八九十'
    left = min((r[0] for r in rows if re.match(f'[{CN}]{{1,3}}、', r[1])), default=0)
    first = {i: next((n for n, q in enumerate(pos) if q[0] == i), None) for i, r in enumerate(rows) if r[0] < left + 9 and re.match(f'[{CN}]{{1,3}}、', r[1])}      # 「一、」開頭的行
    starts, at = [], 0
    for e in essays:
        k = key(e['text']); p = -1
        no = e.get('no') or 0
        name = CN[no - 1] if 0 < no < 11 else '十' + CN[no - 11] if 10 < no < 20 else '?'
        for i in sorted(first):                               # 題號對、開頭的字也像
            m = re.match(f'([{CN}]{{1,3}})、', rows[i][1])
            if m.group(1) == name and first[i] is not None and first[i] >= at:
                q = first[i] + len(name)
                if like(k[:16], S[q:q + 16]) > .55 or like(k[:80], S[q:q + 80]) > .6:
                    p = q
                    break
        if p >= 0:
            starts.append(p); at = p + 1
            continue
        for n in (24, 14, 9, 6):
            p = S.find(k[:n], at) if len(k) >= 6 else -1
            if p >= 0:
                break
        if p < 0 and len(k) > 30:                             # 開頭的字不一樣（算式）：往後面的字找，再退回來
            for a in (8, 16, 24):
                q = S.find(k[a:a + 12], at)
                if q >= a:
                    p = q - a
                    break
        starts.append(p); at = max(at, p + 1)
    out = []
    for n, e in enumerate(essays):
        p = starts[n]
        if p < 0:
            out.append((None, '找不到開頭')); continue
        z = next((q for q in starts[n + 1:] if q > p), len(S))
        i, j = pos[p]
        while j and not re.match(r'[\s、.．]', rows[i][1][j - 1]) and not key(rows[i][1][j - 1]):      # 開頭的引號、括號
            j -= 1
        if z < len(S):
            i2, _ = pos[z]                                    # 下一題從那一行的開頭（題號）算
            if i2 == i:
                out.append((None, '跟下一題同一行')); continue
        else:
            i2 = len(rows)
        lines = [(rows[i][0], rows[i][1][j:], *rows[i][2:])] + rows[i + 1:i2]
        text = join(lines, right, glue, marks)
        a, b = key(e['text']), key(text)
        out.append((tidy(text), like(a, b)))
        spans[n] = [(no, min(r[4] for r in rows[i:i2] if r[3] == no), max(r[5] for r in rows[i:i2] if r[3] == no)) for no in sorted({r[3] for r in rows[i:i2]})]
    return out


def like(a, b):
    """兩段文字的字有多少一樣（0～1，照字數算）"""
    from collections import Counter
    x, y = Counter(a), Counter(b)
    return 2 * sum((x & y).values()) / max(1, len(a) + len(b))


def inside(out, s, marks):
    """「請寫出①條件式、②動作程序圖」換行時剛好從②開始：前一個編號①也夾在同一段中間，是接著講的，不是另一個子題"""
    s = s.translate(marks)
    para = out[out.rfind('\n') + 1:]
    m = re.match(r'([（(])(\d{1,2})([）)])', s)
    if m:
        before = f'{m[1]}{int(m[2]) - 1}{m[3]}'
    elif '②' <= s[:1] <= '⑳':
        before = chr(ord(s[0]) - 1)
    else:
        return False
    return para.find(before) > 0


def join(lines, right, glue, marks):
    """把每一行接起來：排到滿才換行的接成一段；沒排滿就換行的（段落結尾、算式、程式）、子題開頭的，換行"""
    out, prev = '', None
    ends = [l[2] if len(l[1]) > 11 else 0 for l in lines]
    for n, (x0, t, x1, *more) in enumerate(lines):
        s = t.strip()
        if prev is None:
            out = s.translate(marks)
        else:
            first = re.match(r'[（(「『“]?[!-~]+', s)
            w = (x1 - x0) / max(len(s), 1) * (len(first.group()) if first else 1)
            full = prev[2] + w > right - 10
            if not full and ends[n - 1] > .6 * right and prev[1][-1:] not in '。？！：；）':      # 右邊有圖，文字排得比較窄：上下幾行都排到同一個地方
                near = [e for e in ends[max(0, n - 3):n + 2] if e]
                full = sum(abs(e - ends[n - 1]) < 9 for e in near) > 1 and ends[n - 1] > max(near) - 9
            if s[:1] == ROW or prev[1][:1] == ROW or not full or ENUM.match(s) and not inside(out, s, marks):
                out += '\n' + s.translate(marks)
            else:
                out = glue(out, s.translate(marks))
        prev = (x0, s, x1)
    return out



def number(s):
    """一～三十九"""
    a, ten, b = s.partition('十')
    if len(a) > 1 or len(b) > 1:
        return 0
    return ((CN.index(a) + 1 if a else 1) * 10 + (CN.index(b) + 1 if b else 0)) if ten else CN.index(s) + 1


def heads(rows, first=False):
    """first：不管配分，照「一、二、三」的順序第一個遇到的就算。
    大題從哪幾行開始：靠著最左邊、照順序的「一、」「二、」。回傳 [(第幾行, 題號, 題號有幾個字)]
    題目後面附的法條也有「一、二、」：每一題都該有配分，挑沒配分的題目最少、題數最多的那一組"""
    H = []
    for i, r in enumerate(rows):
        m = re.match(f'([{CN}]{{1,3}})\\s*、', r[1])
        if m and number(m.group(1)):
            H.append((i, number(m.group(1)), m.end(), r[0]))
    left = min((h[3] for h in H if h[1] == 1), default=0)
    H = [h for h in H if abs(h[3] - left) < 9]
    greedy, want = [], 1
    for h in H:
        if h[1] == want:
            greedy.append(h); want += 1
    text = [re.sub(r'\s', '', r[1]) for r in rows]
    has = [bool(SCORE.search(t) or k + 1 < len(text) and SCORE.search(t[-6:] + text[k + 1][:6])) for k, t in enumerate(text)]
    seg = lambda a, b: any(has[a:b])
    ends = [h[0] for h in greedy[1:]] + [len(rows)]
    if first or len(greedy) < 2 or sum(seg(h[0], e) for h, e in zip(greedy, ends)) * 2 < len(greedy):      # 本來就沒寫每題幾分
        return [h[:3] for h in greedy]
    best = {}                                                 # 每個開頭 → (沒配分的題數, -題數, 前一個)
    for k, (i, n, w, x) in enumerate(H):
        if n == 1:
            best[k] = (int(any(has[:i]) and i > 0 and bool(greedy) and i != greedy[0][0]), -1, None)
            continue
        c = [(best[q][0] + (not seg(H[q][0], i)), best[q][1] - 1, q) for q in best if H[q][1] == n - 1 and H[q][0] < i]
        if c:
            best[k] = min(c, key=lambda t: t[:2])
    k = min(best, key=lambda q: (best[q][0] + (not seg(H[q][0], len(rows))), best[q][1]))
    out = []
    while k is not None:
        out.append(H[k][:3]); k = best[k][2]
    return out[::-1]


HAN = re.compile('[\u3400-\u9fff\u3040-\u30ff\uac00-\ud7a3\u0e00-\u0e7f]')
CODE = re.compile(r'[{};]|//|/\*|#include|\b(?:int|void|char|float|double|return|printf|class|public|private|SELECT|FROM|WHERE|for|while|if|else)\b|^\s*<|</')


def scraps(rows, figs):
    """圖旁邊、沒有中文的零碎字拿掉：結構式的原子、箭頭上的試劑、座標的數字。子題的編號留著；算式、程式、英文句子不動。
    figs：{第幾頁: [圖的範圍 (x0, y0, x1, y1)]}"""
    out = []
    wide = lambda r: r[1].count('＿＿＿') if r[1][:1] != ROW else 0
    same = lambda a, b: a[3] == b[3] and wide(a) > 1 and wide(a) == wide(b) and abs(a[0] - b[0]) < 45 and abs(a[2] - b[2]) < 45 and abs(a[4] - b[4]) < 50
    table = {id(r) for a, b in zip(rows, rows[1:]) if same(a, b) for r in (a, b)}      # 上下兩行欄數一樣、對得齊：沒畫格線的表格
    for r in rows:
        t = r[1].strip()
        m = ENUM.match(t)
        body = t[m.end():].strip() if m else t
        y = (r[4] + r[5]) / 2
        if t[:1] == ROW or id(r) in table or not body or HAN.search(t) or CODE.search(body) or len(re.findall('[A-Za-z]{3,}', body)) > 2 or re.search('[=＝≡≤≥≦≧]', body) and len(body) > 4 \
                or not any(b[1] - 9 < y < b[3] + 9 and r[0] < b[2] + 45 and r[2] > b[0] - 45 for b in figs.get(r[3], ())):
            out.append(r)
        elif m:
            out.append((r[0], t[:m.end()].rstrip(), r[0] + 12, *r[3:]))
    return out


LOST = '\ue7fd'                                              # 句子中間空了一塊、又沒畫底線：印成圖的算式或符號


def gaps(rows):
    """一行中間的大空格：畫了底線的是填空（＿＿＿）；句子講到一半的是印成圖的符號，留記號，之後加「開啟原始試卷」的提示；其他只是排版，空兩格"""
    out = []
    for r in rows:
        t, at = r[1], r[6] if len(r) > 6 else None
        if '＿＿＿' in t and t[:1] == ROW:                         # 表格的框線，不是填空的底線
            out.append((r[0], re.sub('(?<=[^\\s｜_])＿＿＿(?=[^\\s｜_])', '\u3000\u3000', t), *r[2:])); continue
        if '＿＿＿' not in t or not at:
            out.append(r); continue
        s, last, end = '', 0, max(q[2] for q in rows if q[3] == r[3])
        for k in range(1, len(at)):
            i = at[k][0]
            if i - 3 < last or t[i - 3:i] != '＿＿＿':
                continue
            a, b, wide = t[last:i - 3], t[i:].split('＿＿＿')[0], at[k][1] - at[k][2]
            hole = a.rstrip()[-1:] in ('（', '(') and b[:1] in ('）', ')')      # （　　）
            lost = not at[k][4] and not hole and a.strip() and b and wide < 170 and (
                b[0] in '，。、；？」）)' and not re.match(r'[）)]\s*$', b) and len(HAN.findall(t)) > 6
                or a.rstrip()[-1] in '（「：為是=＝' and HAN.match(b) and len(HAN.findall(b)) > 1 and r[2] > end - 60
                or HAN.match(a.rstrip()[-1]) and HAN.match(b) and len(HAN.findall(a)) > 5 and len(HAN.findall(b)) > 3 and r[2] > end - 60 and re.search('[，。；？]', t))
            s += a + ('＿＿＿' if at[k][4] or hole else LOST if lost else '\u3000\u3000'); last = i
        out.append((r[0], s + t[last:], *r[2:6], None))
    return out


def lone(t):
    """只剩編號的子題（內容是圖）：整題都這樣就拿掉，不然寫「（見圖）」"""
    L = t.split('\n')
    bare = [i for i, l in enumerate(L) if re.fullmatch(ENUM.pattern + r'\s*', l)]
    if not bare:
        return t
    full = [i for i, l in enumerate(L) if i not in bare and ENUM.match(l)]
    if len(bare) > 1 and not full:
        return '\n'.join(l for i, l in enumerate(L) if i not in bare)
    return '\n'.join(l + '（見圖）' if i in bare else l for i, l in enumerate(L))


def read(rows, glue, tidy, marks, figs=None):
    """照考卷上的題號重新切題：回傳 (共同引文, [{'no', 'text', 'rows'}])；沒有「一、二、」的回傳 None"""
    rows = body_rows(rows)
    if figs:
        rows = scraps(rows, figs)
    xs = sorted(round(r[0]) for r in rows if len(r[1]) > 20)
    rows = gaps(loose(rows, xs[len(xs) // 2] if xs else 89, None, glue, essay=True))
    H = heads(rows)
    if not H:
        return None
    ends = sorted(r[2] for r in rows if len(r[1]) > 20)
    right = ends[int(len(ends) * .9)] if ends else 9e9

    def cut(H):
        out = []
        for (i, n, w), (j, *_) in zip(H, H[1:] + [(len(rows),)]):
            L = [(rows[i][0], rows[i][1][w:], *rows[i][2:])] + rows[i + 1:j]
            out.append({'no': n, 'text': lone(tidy(join(L, right, glue, marks))), 'rows': rows[i:j]})
        return out

    full = lambda es: sum(k or 0 for k in scores([e['text'] for e in es])) in (100, 200, 300)
    out = cut(H)
    if not full(out):                                         # 有一題的配分讀不出來，被併到前一題去了：照順序切，加起來剛好 100 分就用
        G = heads(rows, True)
        more = cut(G) if G != H else out
        a, b = (scores([e['text'] for e in k]) for k in (out, more))
        if G != H and (full(more) or len(G) > len(H) and b.count(None) == 1 and sum(k or 0 for k in a) <= sum(k or 0 for k in b) < 100):
            H, out = G, more                                  # 或只有一題沒印配分
    return tidy(join(rows[:H[0][0]], right, glue, marks)) if H[0][0] else '', out


SCORE = re.compile(r'[（(]\d+分[）)]|\d分[，,。；;）)]|分[，,]共\d+分')
def whole(rows, glue, tidy, marks, figs=None):
    """整份只有一題（建築設計：「一、題目　二、基地說明　三、……」都是同一題的說明）：不切，整份接成一段文字"""
    rows = body_rows(rows)
    if figs:
        rows = scraps(rows, figs)
    xs = sorted(round(r[0]) for r in rows if len(r[1]) > 20)
    rows = gaps(loose(rows, xs[len(xs) // 2] if xs else 89, None, glue, essay=True))
    ends = sorted(r[2] for r in rows if len(r[1]) > 20)
    return re.sub('^一、', '', lone(tidy(join(rows, ends[int(len(ends) * .9)] if ends else 9e9, glue, marks))))


PART = re.compile(r'[（(]\s*(\d+)\s*分\s*[）)]')
LEAD = re.compile(r'[（(]\s*(\d+)\s*分\s*[，,；;。]')          # （10 分，須有計算過程）
WHOLE = re.compile(r'[共合]計?\s*(\d+)\s*分')


def points(t):
    """一題幾分：每個子題的分數加起來；只寫「每小題 5 分，共 25 分」的用 25"""
    a = [int(x) for x in PART.findall(t)]
    b = [int(x) for x in WHOLE.findall(t)]
    c = [int(x) for x in LEAD.findall(t)]
    d = [int(m[1]) for m in re.findall(r'[（(]([^（()）]*?)(\d+)\s*分\s*[）)]', t) if '每' not in m[0]]      # （約 150 字，25 分）
    return sum(a) if a else sum(b) if b else sum(c) if c else sum(d) if d else None


def scores(texts):
    """整份的配分：有的子題寫（5 分）、有的寫（每一空格 5 分，共 15 分），要不要加在一起，看怎麼加整份剛好 100 分"""
    one = [points(t) for t in texts]
    full = lambda v: sum(x or 0 for x in v) in (100, 200, 300)
    if full(one):
        return one
    both = [i for i, t in enumerate(texts) if PART.search(t) and WHOLE.search(t)][:8]
    for k in range(1, 1 << len(both)):
        v = [x + sum(int(w) for w in WHOLE.findall(texts[i])) if i in both and k >> both.index(i) & 1 else x for i, x in enumerate(one)]
        if full(v):
            return v
    return one


def choose(old, new):
    """照題號重切的（new）比原本切的（old）可靠嗎？每一題都有配分、加起來 100（200、300）分，或不比原本少 → 用新的"""
    if not new:
        return False
    a, b = scores([e['text'] for e in old]), scores([e['text'] for e in new])
    x, y = sum(k or 0 for k in a), sum(k or 0 for k in b)
    none = sum(not k for k in b)
    if not none:
        return y in (100, 200, 300) or y >= x
    if len(new) == len(old):
        return y >= x and none <= sum(not k for k in a)
    return none == 1 and len(new) > len(old) and y >= x and len(new) > 2


S = '⁰¹²³⁴-⁹⁺⁻ⁿ'
FIXES = [(re.compile(a), b) for a, b in (                      # 接錯位置的上標、寫法不一致的離子
    ('\\^(?=[' + S + '])', ''),
    (r'\b(Ca|Mg|Fe|Zn|Cu|Mn|Al|Ba|Sr|Co|Ni|Cr|Pb)([²³⁴⁶])[＋+](?![0-9A-Za-z])', r'\1\2⁺'), (r'\b(Ca|Mg|Fe|Zn|Cu|Mn|Al)([²³⁴⁶])[－﹣_](?![0-9A-Za-z])', r'\1\2⁻'),
    (r'HCO₃[－﹣_](?=\d)', 'HCO₃⁻ '), (r'HCO₃[－﹣_]', 'HCO₃⁻'), (r'PO₄－³', 'PO₄⁻³'), (r'PO₄\^\(2_\) ?', 'PO₄²⁻'),
    (r'(?<![A-Za-z])([A-Za-z]) ([²³ⁿ])(?!√|[' + S + '])', r'\1\2'), (r'ᵐ ᵐ√', 'ᵐᵐ√'), (r'H：([₀₁ₐ]) ?', r'H\1：'), (r'\bt ₁/₂', 't₁/₂'),
    (r'(?<=[=＝])⁻(?=\d)', '−'), (r'^⁻(?=\d+(?:\.\d+)?×)', '−'), (r'Mg2⁻', 'Mg²⁻'), (r'∇2(?=[ (（a-zA-Z])', '∇²'))]
LIGATURE = str.maketrans({'ﬀ': 'ff', 'ﬁ': 'fi', 'ﬂ': 'fl', 'ﬃ': 'ffi', 'ﬄ': 'ffl', '\x87': '‡', '\x98': '˜', '\x81': '', '\xad': '-'})
NOTE = re.compile('不必抄題|不予計分|電子計算器|本國文字|鋼筆|鉛筆|橫式|圖紙作答|於試卷上|計算紙|劃記')
GIVEN = re.compile('參考|附表|常數|假設|公式|註|如下|數值|計算條件')
ODD = re.compile('[\ue000-\uf8ff\x00-\x08\x0b-\x1f\ufffd]|\\(cid:|□')


def neat(t):
    """讀不到的字寫成 □，拿掉只給程式看的記號"""
    t = re.sub(r'\(cid:\d+\)|\x00', '□', t.replace('\ue7ff', '').replace(ROW, ''))
    return '\n'.join(re.sub(' {2,}', ' ', l).strip(' \t') for l in t.split('\n'))


def finish(t, tidy_en):
    """上架前的小整理"""
    if '⑥' in t and '㈦' in t and '⑦' not in t:              # 同一串編號，第七個以後是另一種字：寫成一樣的
        t = t.translate(dict(zip(map(ord, '㈦㈧㈨㈩'), '⑦⑧⑨⑩')))
    out = []
    for l in t.split('\n'):
        l = tidy_en((unicodedata.normalize('NFC', l) if re.search('[\u0302-\u0305]', l) else l).strip())
        for a, b in FIXES:
            l = a.sub(b, l)
        if l.strip():
            out.append(l.translate(LIGATURE))
    return re.sub(r'（\s*([.?!])\s*(\d+\s*分)', r'\1（\2', '\n'.join(out))


def preface(pre, tidy_en):
    """第一題前面的共同引文；注意事項、「甲、申論題部分」不算"""
    L = [l for l in (pre or '').split('\n') if l.strip() and not (NOTE.search(l) and not GIVEN.search(l)) and not re.match(r'^[甲乙丙丁壹貳]、.{0,14}(?:部分|題)', l)]
    t = finish('\n'.join(L), tidy_en).replace(LOST, '＿＿＿')
    return t if len(re.sub(r'\s', '', t)) > 15 else ''


def numeral(n):
    """1～39 → 一～三十九"""
    return ('' if n < 20 else CN[n // 10 - 1]) + ('十' if n > 9 else '') + (CN[n % 10 - 1] if n % 10 else '')


def drawn_heads(pages, rows):
    """有些檔案的「一、」「二、」是小圖片，讀不到字：看左邊界有小圖片的那幾行，照順序補上題號"""
    at = []
    for P in pages:
        for a, b, c, d, said in P['I']:
            y = (b + d) / 2
            if not said and 12 <= c - a <= 42 and 2 <= d - b <= 22 and a < 62 and c < 76:
                i = next((i for i, r in enumerate(rows) if r[3] == P['n'] and r[4] - 3 < y < r[5] + 3 and r[0] > c - 6 and r[0] - c < 30), None)
                if i is not None and i not in at:
                    at.append(i)
    mine = {i: number(m.group(1)) for i, r in enumerate(rows) for m in [re.match(f'([{CN}]{{1,3}})\\s*、', r[1])] if m and r[0] < 62}
    seq = sorted(set(at) | set(mine))
    if not at or len(seq) > 20 or any(mine.get(i, n) != n for n, i in enumerate(seq, 1)):
        return rows
    rows = list(rows)
    for n, i in enumerate(seq, 1):
        if i in at and i not in mine:
            rows[i] = (min(rows[i][0], 34), numeral(n) + '、' + rows[i][1].strip(), *rows[i][2:6], None)
    return rows


def questions(pages, rows, glue, tidy_en, marks, mixed=False):
    """pages、rows：一份考卷讀出來的字和行（rows_of 之後）→ (共同引文, [{'no', 'text', 'lab', 'pic'}])；沒有「一、二、」的回傳 None。
    lab：這一題有幾段圖上的字沒放進文字裡；pic：句子裡有幾個印成圖片的符號。mixed：後面還有測驗題"""
    if mixed:
        i = next((i for i, r in enumerate(rows) if re.search(r'(?:[乙丙丁]|[二三四])、\s*測驗', r[1])), None)
        rows = rows[:i] if i else rows
    figs = {P['n']: [f['box'] for f in P['figs']] for P in pages}
    got = read(rows, glue, neat, marks, figs)
    more = None if got and len(got[1]) > 1 else drawn_heads(pages, rows)
    if more and more != rows:
        got = read(more, glue, neat, marks, figs) or got
    if not got:
        return None
    lab, pic = {}, {}
    for P in pages:
        for r in P.get('label', ()):
            lab.setdefault(P['n'], []).append((r['y0'] + r['y1']) / 2)
        for a, b, c, d, said in P['I']:                       # 夾在句子裡的小圖片：印成圖的符號、算式
            y = (b + d) / 2
            if not said and c - a > 5 and 5 < d - b < 45 and c - a < 300 and not any(f['box'][0] - 3 < (a + c) / 2 < f['box'][2] + 3 and f['box'][1] - 3 < y < f['box'][3] + 3 for f in P['figs']) \
                    and any(b - 2 < (r['y0'] + r['y1']) / 2 < d + 2 and (-14 < a - r['x1'] < 14 or -14 < r['x0'] - c < 14) for r in P['runs']):
                pic.setdefault(P['n'], []).append(y)
    pre, es = got
    for e, nx in zip(es, es[1:] + [None]):
        rs, z = e['rows'], nx['rows'][0] if nx else None
        e['lab'] = e['pic'] = 0
        for no in sorted({r[3] for r in rs} | ({z[3]} if z else set())):
            a = min((r[4] for r in rs if r[3] == no), default=0) - 4 if no == rs[0][3] else 0
            b = z[4] - 4 if z and z[3] == no else 9e9
            e['lab'] += sum(a <= y <= b for y in lab.get(no, ()))
            e['pic'] += sum(a <= y <= b for y in pic.get(no, ()))
    return pre, [{k: v for k, v in e.items() if k != 'rows'} for e in es]


def build(old, pre, new, tidy_en):
    """重讀的題目 → 上架的格式 [{no, text, score, broken?, passage?}]"""
    texts = [finish(e['text'], tidy_en) for e in new]
    was = {e['no']: e.get('score') for e in old} if [e['no'] for e in old] == [e['no'] for e in new] else {}
    out = []
    for e, t, s in zip(new, texts, scores(texts)):
        x = {'no': e['no'], 'text': t.replace(LOST, '＿＿＿'), 'score': was.get(e['no']) if s is None else s}
        if e.get('lab') or e.get('pic') or ODD.search(t):
            x['broken'] = True
        out.append(x)
    p = preface(pre, tidy_en)
    if p and out:
        out[0]['passage'] = p
    return out
