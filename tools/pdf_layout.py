"""
版面：把附圖上的字跟題目分開、把表格一列一列讀出來。

考卷 PDF 只記「哪個字印在哪裡、哪裡畫了線」。照高度一行一行讀的話，電路圖上的 5Ω 會接到旁邊的選項後面，
表格的每一格會全部擠在同一行。這裡先看線和圖畫在哪裡：
・圖（圖片、斜線、曲線、連在一起的線）旁邊的字是圖上的字，不是題目，拿掉；題目會標成要看原始試卷。
・表格一列一行，格子中間用「｜」隔開。
"""
import re

CELL = 6                                                      # 圖的範圍用 6 點見方的格子記
BAR = '｜'
OPTS = '\ue18c\ue18d\ue18e\ue18f\ue190'                       # 選項代號 (A)～(E) 是自造字
MARK = re.compile('[\ue000-\ue013\ue063-\ue06e\ue0c6-\ue0d9\ue129-\ue137\ue18c-\ue190\ue1a6-\ue1aa\ue1c0-\ue1c9]')      # 印成一個字的編號（①、(1)、(A)…）；其他自造字是罕用字
CAPTION = re.compile(r'[（(]?圖\s*[（(]?[一二三四五六七八九十甲乙丙丁\da-zA-Z]{1,3}[）)]?(?:\s*[（(：:]?[^（()）：:。，]{1,12}[）)]?)?|[（(][a-zA-Z\dIVXⅠ-Ⅹ甲乙丙丁]{1,3}[）)]')
ROW = '\ue7fe'                                                # 記號：這一行是表格的一列（解析程式接行的時候換行，最後拿掉）


def strokes(G):
    """畫出來的東西 → 橫線 [x0, x1, y]、直線 [x, y0, y1]、斜線和曲線 (x0, y0, x1, y1, 點)、有顏色的色塊 (x0, y0, x1, y1)"""
    hs, vs, bent, fills = [], [], [], []

    def seg(a, b):
        (x0, y0), (x1, y1) = a, b
        w, h = abs(x1 - x0), abs(y1 - y0)
        if h < 1.3 and w >= 1.3:
            hs.append([min(x0, x1), max(x0, x1), (y0 + y1) / 2])
        elif w < 1.3 and h >= 1.3:
            vs.append([(x0 + x1) / 2, min(y0, y1), max(y0, y1)])
        elif w >= 1.3:
            bent.append((min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1), a, b))

    for kind, stroke, fill, lw, path, *more in G:
        if kind == 'r':
            x0, y0, x1, y1 = path
            w, h = x1 - x0, y1 - y0
            if w < 2.3 and h < 2.3:
                continue
            if h < 2.3:
                hs.append([x0, x1, (y0 + y1) / 2])
            elif w < 2.3:
                vs.append([(x0 + x1) / 2, y0, y1])
            else:
                if stroke:
                    hs += [[x0, x1, y0], [x0, x1, y1]]
                    vs += [[x0, y0, y1], [x1, y0, y1]]
                c = more[0] if more else None
                c = c if isinstance(c, (list, tuple)) else [c] if c is not None else []
                c = [k for k in c if isinstance(k, (int, float))]
                if fill and c and not (len(c) in (1, 3) and min(c) > .97 or len(c) == 4 and max(c) < .03):
                    fills.append((x0, y0, x1, y1))
            continue
        at = first = None
        for cmd, *pts in path:
            if cmd == 'm':
                at = first = pts[0]
            elif cmd == 'l' and at:
                seg(at, pts[0]); at = pts[0]
            elif cmd in 'cvy' and at:
                xs, ys = [p[0] for p in [at] + pts], [p[1] for p in [at] + pts]
                if max(max(xs) - min(xs), max(ys) - min(ys)) >= 1.3:
                    bent.append((min(xs), min(ys), max(xs), max(ys), at, pts[-1]))
                at = pts[-1]
            elif cmd == 'h' and at and first:
                seg(at, first); at = first
    return joined(hs), [[y, a, b] for a, b, y in joined([[a, b, x] for x, a, b in vs])], bent, fills


def joined(L):
    """同一個高度、頭尾相接（或虛線）的橫線接成一條"""
    out = []
    for a, b, y in sorted(L, key=lambda k: (round(k[2]), k[0])):
        for k in reversed(out[-12:]):
            if abs(k[2] - y) < 1.1 and a - k[1] < 3.2 and b - k[0] > -3.2:
                k[0], k[1] = min(k[0], a), max(k[1], b)
                break
        else:
            out.append([a, b, y])
    return out


def runs(chars, gap=1.0):
    """同一行、中間沒有大空格的字 → 一段一段：{'cs', 'x0', 'y0', 'x1', 'y1', 't', 'row'}"""
    rows = []
    for c in sorted(chars, key=lambda c: (c['top'], c['x0'])):
        if rows and c['top'] - rows[-1][0] <= 4:
            rows[-1][1].append(c)
        else:
            rows.append([c['top'], [c]])
    out = []
    for n, (_, cs) in enumerate(rows):
        cs.sort(key=lambda c: c['x0'])
        cur = None
        for c in cs:
            if cur and c['x0'] - cur[-1]['x1'] < gap * max(c['size'], cur[-1]['size'], 6) and not MARK.match(c['text']) and cur[-1]['text'] not in OPTS:
                cur.append(c)
            else:
                cur = [c]
                out.append((n, cur))
    R = []
    for n, cs in out:
        R.append({'cs': cs, 'row': n, 't': ''.join(c['text'] for c in cs), 'x0': cs[0]['x0'], 'x1': max(c['x1'] for c in cs),
                  'y0': min(c['base'] - .8 * c['size'] for c in cs), 'y1': max(c['base'] + .15 * c['size'] for c in cs), 'size': max(c['size'] for c in cs)})
    return R


HEADBOX = re.compile('代號[:：]|頁次[:：]')


def uniq(v, tol=2.6):
    """差不多的座標併成一個"""
    out = []
    for a in sorted(v):
        if out and a - out[-1][-1] <= tol:
            out[-1].append(a)
        else:
            out.append([a])
    return [sum(k) / len(k) for k in out]


def grids(hs, vs, tol=2.8):
    """橫線、直線互相碰到的連成一組：[{'hs', 'vs', 'box'}]"""
    L = [('h', *k) for k in hs if k[1] - k[0] > 5] + [('v', *k) for k in vs if k[2] - k[1] > 5]
    own = list(range(len(L)))

    def root(i):
        while own[i] != i:
            own[i] = own[own[i]]
            i = own[i]
        return i

    H = [i for i, k in enumerate(L) if k[0] == 'h']
    V = sorted((i for i, k in enumerate(L) if k[0] == 'v'), key=lambda i: L[i][1])
    for i in H:
        _, x0, x1, y = L[i]
        for j in V:
            _, x, y0, y1 = L[j]
            if x > x1 + tol:
                break
            if x >= x0 - tol and y0 - tol <= y <= y1 + tol:
                a, b = root(i), root(j)
                if a != b:
                    own[a] = b
    g = {}
    for i, k in enumerate(L):
        g.setdefault(root(i), []).append(k)
    out = []
    for ks in g.values():
        h, v = [k[1:] for k in ks if k[0] == 'h'], [k[1:] for k in ks if k[0] == 'v']
        xs, ys = [a for k in h for a in k[:2]] + [k[0] for k in v], [k[2] for k in h] + [a for k in v for a in k[1:]]
        out.append({'hs': h, 'vs': v, 'box': (min(xs), min(ys), max(xs), max(ys))})
    return out


def cells(g):
    """一組線 → 格子：xs、ys 是分界，owner[列][欄] 是併起來的格子編號（中間沒有線隔開的併成一格）"""
    x0, y0, x1, y1 = g['box']
    xs = uniq([k[0] for k in g['vs'] if k[2] - k[1] > .1 * (y1 - y0) or k[2] - k[1] > 9] + [x0, x1])
    ys = uniq([k[2] for k in g['hs'] if k[1] - k[0] > 9] + [y0, y1])
    nr, nc = len(ys) - 1, len(xs) - 1
    if nr < 1 or nc < 1 or nr * nc > 4000:
        return None

    def wall_v(x, a, b):                                      # x 這條直線有沒有擋在 a～b 之間
        return sum(max(0, min(b, k[2]) - max(a, k[1])) for k in g['vs'] if abs(k[0] - x) < 3) > .5 * (b - a)

    def wall_h(y, a, b):
        return sum(max(0, min(b, k[1]) - max(a, k[0])) for k in g['hs'] if abs(k[2] - y) < 3) > .5 * (b - a)

    own = [[r * nc + c for c in range(nc)] for r in range(nr)]
    flat = list(range(nr * nc))

    def root(i):
        while flat[i] != i:
            i = flat[i]
        return i

    for r in range(nr):
        for c in range(nc):
            if c + 1 < nc and not wall_v(xs[c + 1], ys[r], ys[r + 1]):
                flat[root(r * nc + c + 1)] = root(r * nc + c)
            if r + 1 < nr and not wall_h(ys[r + 1], xs[c], xs[c + 1]):
                flat[root((r + 1) * nc + c)] = root(r * nc + c)
    own = [[root(own[r][c]) for c in range(nc)] for r in range(nr)]
    return xs, ys, own


def margins(pages):
    """整份考卷的左邊界：很多行都從這裡開始（題目、選項、選項換行）"""
    n, total = {}, 0
    for P in pages:
        last = num = None
        for r in P['runs']:
            if r['row'] == last and not num:
                continue
            last, num = r['row'], r['row'] != last and re.fullmatch(r'\d{1,3}[.．]?|[\ue0c6-\ue0d9]', r['t'])
            if (len(r['t']) >= 14 or r['t'][:1] in OPTS) and r['x0'] < .6 * P['w']:
                k = round(r['x0']); n[k] = n.get(k, 0) + 1; total += 1
            m = re.match(r'(?:\d{1,3}[.．]?|[A-E][.．]|[' + OPTS + r'])(?=\D)', r['t'])      # 題號、選項代號後面的字從哪裡開始
            if m and r['x0'] < .3 * P['w']:
                c = next((c for i, c in enumerate(r['cs']) if sum(len(k['text']) for k in r['cs'][:i]) >= m.end()), None)
                if c:
                    k = round(c['x0']); n[k] = n.get(k, 0) + 1; total += 1
    nums, last = {}, None                                    # 題號的位置
    for P in pages:
        last = None
        for r in P['runs']:
            if r['row'] != last and re.match(r'\d{1,3}(?!\d)', r['t']) and r['x0'] < .3 * P['w']:
                nums[round(r['x0'])] = nums.get(round(r['x0']), 0) + 1
            last = r['row']
    num = max(nums, key=nums.get) if nums and max(nums.values()) > 4 else None
    ends = sorted(r['x1'] for P in pages for r in P['runs'] if len(r['t']) > 20)
    Left.right = ends[int(len(ends) * .95)] if ends else 9e9
    return Left(sorted(k for k, v in n.items() if sum(n.get(k + d, 0) for d in (-1, 0, 1)) >= max(3, .02 * total)), num)


class Left(list):
    """左邊界的位置；num：題號的位置；right：右邊界"""
    right = 9e9

    def __init__(self, xs, num):
        super().__init__(xs)
        self.num = num


def is_mark(t):
    return t[:1] in OPTS or bool(re.match(r'[A-E][.．]', t))


def inside(b, x, y, pad=0):
    return b[0] - pad <= x <= b[2] + pad and b[1] - pad <= y <= b[3] + pad


def table_like(g, k, P, bent, ims):
    """這組線是不是表格：格子裡有字、沒有斜線曲線（表頭的對角線除外）"""
    xs, ys, own = k
    x0, y0, x1, y1 = g['box']
    nr, nc = len(ys) - 1, len(xs) - 1
    if nr * nc < 2 or x1 - x0 < 30 or y1 - y0 < 12:
        return False
    inner = [b for b in bent if x0 - 4 < (b[0] + b[2]) / 2 < x1 + 4 and y0 - 4 < (b[1] + b[3]) / 2 < y1 + 4 and max(b[2] - b[0], b[3] - b[1]) > 2.5]
    diag = [b for b in inner if b[0] < x0 + 6 and b[1] < y0 + 6 and b[2] - b[0] > 12]      # 左上角表頭的對角線
    if len(inner) - len(diag) > 2:                            # 電阻、箭頭、剖面線
        rest = [b for b in inner if b not in diag and not any(r['y0'] - 3 < (b[1] + b[3]) / 2 < r['y1'] + 3 and r['x0'] - 4 < (b[0] + b[2]) / 2 < r['x1'] + 4 for r in P['runs'])]      # 格子裡的算式（根號）不算
        if len(rest) > 2:
            return False
    if any(im[2] - im[0] > 16 and im[3] - im[1] > 16 and inside(g['box'], (im[0] + im[2]) / 2, (im[1] + im[3]) / 2) for im in ims):
        return False
    owners = {o for r in own for o in r}
    if len(owners) < 2:
        return False
    full, cross, seen = set(), 0, 0
    for r in P['chars']:
        x, y = (r['x0'] + r['x1']) / 2, r['base'] - .3 * r['size']
        if not inside(g['box'], x, y):
            continue
        seen += 1
        c = sum(x >= a for a in xs) - 1; j = sum(y >= a for a in ys) - 1
        full.add(own[min(max(j, 0), nr - 1)][min(max(c, 0), nc - 1)])
        cross += any(r['x0'] + 1.5 < v[0] < r['x1'] - 1.5 and v[1] < y < v[2] for v in g['vs'])      # 字壓在線上
    form = nr > 1 and nc > 1 and not cross and ys[1] - ys[0] < 50 and all(own[0][c] in full for c in range(nc)) and len({own[0][c] for c in range(nc)}) > 1 and full <= {*own[0], *(r[0] for r in own)}      # 只印了標題、要考生自己填的空白表格
    return len(full) >= 2 and (len(full) >= .3 * len(owners) or form) and cross <= .1 * seen


def analyse(pages, mark=()):
    """pages：[{'w', 'h', 'chars', 'G', 'I'}]（一份考卷）→ 每頁加上 'runs'、'tables'（格線畫出來的表格）、'drop'（圖上的字，id）、'figs'（圖的範圍）"""
    for P in pages:
        for i, c in enumerate(P['chars']):
            c['i'] = i                                        # 在檔案裡的先後
        P['runs'] = runs(P['chars'])
    left = margins(pages)
    for P in pages:
        hs, vs, bent, fills = strokes(P['G'])
        ims = [im for im in P['I'] if not im[4] and min(im[2] - im[0], im[3] - im[1]) >= 3 and not (im[2] - im[0] > .9 * P['w'] and im[3] - im[1] > .6 * P['h'])
               and not any(abs(im[2] - im[0] - a) <= 2 and abs(im[3] - im[1] - b) <= 2 for a, b in mark)]
        P['tables'], P['strokes'] = [], (hs, vs, bent, fills, ims)
        loose_h, loose_v = [], []
        for g in grids(hs, vs):
            k = cells(g) if len(g['hs']) + len(g['vs']) > 2 else None
            head = [r for r in P['runs'] if HEADBOX.search(r['t'].replace(' ', '')) and inside(g['box'], r['x0'] + 5, (r['y0'] + r['y1']) / 2, 12)]
            if head:                                          # 右上角「代號、頁次」的框
                continue
            if k and table_like(g, k, P, bent, ims):
                P['tables'].append((g, k))
            elif k and len({o for r in k[2] for o in r}) == 1 and any(inside(g['box'], (r['x0'] + r['x1']) / 2, (r['y0'] + r['y1']) / 2) for r in P['runs']) \
                    and not any(inside(g['box'], (b[0] + b[2]) / 2, (b[1] + b[3]) / 2, 8) for b in bent):
                P.setdefault('boxes', []).append(g['box'])    # 只是把字框起來
            else:
                loose_h += g['hs']; loose_v += g['vs']
        figures(P, loose_h, loose_v, bent, ims, left)
        near = lambda a, b: max(a[0] - b[2], b[0] - a[2], a[1] - b[3], b[1] - a[3], 0)
        more = [b for b in P.get('boxes', []) if any(near(b, f['box']) < 24 for f in P['figs'])]
        if more:                                              # 旁邊就是圖：方框也是圖的一部分（平面圖、方塊圖）
            for g in grids(hs, vs):
                if g['box'] in more:
                    loose_h += g['hs']; loose_v += g['vs']
            P['boxes'] = [b for b in P['boxes'] if b not in more]
            figures(P, loose_h, loose_v, bent, ims, left)
    return pages


def figures(P, hs, vs, bent, ims, left):
    """把線和圖畫在 6 點見方的格子上，連在一起的是一張圖；貼著圖的字是圖上的字"""
    W, H = int(P['w'] // CELL) + 2, int(P['h'] // CELL) + 2
    ink = {}

    def put(x0, y0, x1, y1, tag):
        for i in range(max(0, int(x0 // CELL)), min(W, int(x1 // CELL) + 1)):
            for j in range(max(0, int(y0 // CELL)), min(H, int(y1 // CELL) + 1)):
                ink.setdefault((i, j), set()).add(tag)

    R = P['runs']
    body, sure = body_runs(R, left, ims)
    is_body = lambda r, *_: id(r) in body
    ims = [im for im in ims if not inline(im, R, body)]
    prims = [('h', k[0], k[2], k[1], k[2]) for k in hs] + [('v', k[0], k[1], k[0], k[2]) for k in vs] + [('i', *im[:4]) for im in ims]
    for b in bent:
        prims.append(('b', *b[:4]))
    for n, p in enumerate(prims):
        if p[0] == 'b' and max(p[3] - p[1], p[4] - p[2]) > 14:      # 長的斜線：沿著線畫，不是整個框
            a, z = bent[n - len(hs) - len(vs) - len(ims)][4:6]
            m = int(max(abs(z[0] - a[0]), abs(z[1] - a[1])) // 4) + 1
            for t in range(m + 1):
                x, y = a[0] + (z[0] - a[0]) * t / m, a[1] + (z[1] - a[1]) * t / m
                put(x, y, x, y, n)
        else:
            put(*p[1:], n)
    comp, groups = {}, []                                     # 相鄰的格子連成一塊
    for s in ink:
        if s in comp:
            continue
        stack, comp[s], g = [s], len(groups), []
        while stack:
            i, j = stack.pop(); g.append((i, j))
            for d in (-1, 0, 1):
                for e in (-1, 0, 1):
                    t = (i + d, j + e)
                    if t in ink and t not in comp:
                        comp[t] = len(groups); stack.append(t)
        groups.append(g)
    first = None
    figs = []
    for g in groups:
        ps = [prims[n] for n in {n for s in g for n in ink[s]}]
        box = (min(p[1] for p in ps), min(p[2] for p in ps), max(p[3] for p in ps), max(p[4] for p in ps))
        w, h = box[2] - box[0], box[3] - box[1]
        kinds = [p[0] for p in ps]
        pic = any(p[0] == 'i' and p[3] - p[1] >= 14 and p[4] - p[2] >= 14 for p in ps)
        nb = sum(p[0] == 'b' and max(p[3] - p[1], p[4] - p[2]) >= 2 for p in ps)
        hv = kinds.count('h') + kinds.count('v')
        if not (pic or nb >= 2 and (w >= 20 and h >= 12 or w >= 12 and h >= 20) or hv >= 4 and kinds.count('v') and w >= 30 and h >= 20):
            continue
        if not pic and nb < 5 and h <= 26 and w <= 60 and any(r['y0'] - 6 < (box[1] + box[3]) / 2 < r['y1'] + 6 and r['x0'] - 10 < box[0] and r['x1'] + 10 > box[2] and len(r['t']) > 2 and is_body(r, first, left) for r in R):
            continue                                          # 夾在文字裡的根號、大括號
        figs.append({'box': box, 'cells': set(g), 'pic': [p[1:] for p in ps if p[0] == 'i'], 'bent': [p[1:] for p in ps if p[0] == 'b' or p[0] == 'h' and p[3] - p[1] < 30], 'n': len(ps)})
    P['figs'], drop = figs, {}
    if not figs:
        P['drop'] = set(); return
    near_ink = {}                                             # 離圖不到一格的地方
    for k, f in enumerate(figs):
        for i, j in f['cells']:
            for d in (-1, 0, 1):
                for e in (-1, 0, 1):
                    near_ink.setdefault((i + d, j + e), k)

    def touch(r):
        for i in range(int((r['x0'] - 3) // CELL), int((r['x1'] + 3) // CELL) + 1):
            for j in range(int((r['y0'] + 1) // CELL), int((r['y1'] - 1) // CELL) + 1):
                if (i, j) in near_ink:
                    return near_ink[i, j]
        return None

    boxed = [g['box'] for g, _ in P['tables']]
    R = [r for r in R if not any(inside(b, (r['x0'] + r['x1']) / 2, (r['y0'] + r['y1']) / 2) for b in boxed)]
    gap = lambda b, r: max(b[0] - r['x1'], r['x0'] - b[2], 0) + max(b[1] - r['y1'], r['y0'] - b[3], 0)
    marked = {}                                               # 緊跟在選項代號後面的一段
    for p, r in zip(R, R[1:]):
        if p['row'] == r['row'] and p['t'] in OPTS:
            marked[id(r)] = p
    alone = {}
    for r in R:
        alone.setdefault(r['row'], []).append(r)
    for rs in alone.values():                                 # 圖旁邊、整行只有一兩個字母的：A、B、C（圖的編號）
        if all(len(r['t']) <= 3 and re.fullmatch('[A-Za-zⅠ-Ⅹ①-⑩甲乙丙丁戊（）()+−＋－-]+', r['t']) for r in rs):
            for r in rs:
                k = next((k for k, f in enumerate(figs) if f['box'][1] - 4 < (r['y0'] + r['y1']) / 2 < f['box'][3] + 4), None)
                if k is not None:
                    drop[id(r)] = k
    ones = {}                                                 # 直的一行字（座標軸的名稱：消、費、支、出）
    for r in R:
        if len(r['t']) == 1 and re.match('[\u4e00-\u9fff]', r['t']):
            ones.setdefault(round(r['x0'] / 3), []).append(r)
    for rs in ones.values():
        if len(rs) > 2 and all(6 < b['y0'] - a['y0'] < 40 for a, b in zip(rs, rs[1:])):
            k = min(range(len(figs)), key=lambda k: gap(figs[k]['box'], rs[1]))
            if gap(figs[k]['box'], rs[1]) < 60:
                drop.update({id(r): k for r in rs})
    for r in R:
        if id(r) in drop:
            continue
        k = touch(r)
        x, y = (r['x0'] + r['x1']) / 2, (r['y0'] + r['y1']) / 2
        if k is None:
            k = next((n for n, f in enumerate(figs) if inside(f['box'], x, y)), None)      # 圖的線中間空的地方
            if k is not None and is_body(r, first, left) and not (is_deep(r, figs[k]) and id(r) not in sure):
                k = None
        elif id(r) in marked and len(r['t']) <= 6 and not re.search('[\u4e00-\u9fff]', r['t']) and any(-3 < p[0] - r['x1'] < 7 and p[1] - 3 < (r['y0'] + r['y1']) / 2 < p[3] + 3 for p in figs[k]['bent']):
            pass                                              # 結構式最左邊的字：(A) HO—
        elif is_body(r, first, left) and not (is_deep(r, figs[k]) and id(r) not in sure):
            k = None
        if k is not None and not is_mark(r['t']):
            drop[id(r)] = k
    tops = sorted(alone.values(), key=lambda rs: rs[0]['y0'])
    grid, chain = set(), []                                   # 圖外面、連續三行以上都有三格以上又對得齊的：沒畫格線的表格，不是圖的說明
    for a, b in zip(tops, tops[1:] + [[]]):
        chain.append(a)
        if not (len(a) == len(b) > 2 and 8 < b[0]['y0'] - a[0]['y0'] < 50 and all(abs(u['x0'] + u['x1'] - v['x0'] - v['x1']) < 30 for u, v in zip(a, b))
                and not any(f['box'][0] < q[-1]['x1'] + 20 and f['box'][2] > q[0]['x0'] - 20 and f['box'][1] < (q[0]['y0'] + q[0]['y1']) / 2 < f['box'][3] for q in (a, b) for f in figs)):
            vals = [r['t'] for r in chain[-1][1:]]
            if (len(chain) > 2 or len(chain) == 2 and len(set(vals)) > 1 and all(re.fullmatch(r'[-－−]?[\d,]+(?:\.\d+)?', t) for t in vals) and any('.' in t for t in vals)) and not all(id(r) in drop for q in chain for r in q):
                grid.update(id(r) for q in chain for r in q)
            chain = []
    for r in list(drop):
        if r in grid:
            del drop[r]
    for _ in range(3):                                        # 圖上的字旁邊接著的字（座標的單位、圖的說明）
        more = []
        L = [r for r in R if id(r) in drop]
        for r in R:
            if id(r) in drop or id(r) in grid or is_mark(r['t']) or is_body(r, first, left) or len(r['t']) > 14:
                continue
            q = next((q for q in L if min(r['x1'], q['x1']) - max(r['x0'], q['x0']) > -9 and min(r['y1'], q['y1']) - max(r['y0'], q['y0']) > -4), None)
            if q:
                more.append((r, drop[id(q)]))
            elif len(r['t']) <= 2 or CAPTION.fullmatch(r['t']):      # 正負號、單一個字母、「圖四」：離圖遠一點的也是
                k = min(range(len(figs)), key=lambda k: gap(figs[k]['box'], r))
                if gap(figs[k]['box'], r) < (40 if CAPTION.fullmatch(r['t']) else 16):
                    more.append((r, k))
        if not more:
            break
        for r, k in more:
            drop[id(r)] = k
    rows = {}
    for r in R:
        rows.setdefault(r['row'], []).append(r)
    for rs in rows.values():                                  # 圖的上下面、整行只有短短幾個字：圖的說明（直接基礎平面圖）
        free = [r for r in rs if id(r) not in drop]
        if not free or id(rs[0]) in grid or any(is_mark(r['t']) or is_body(r, first, left) or len(r['t']) > 10 for r in rs):
            continue
        for r in free:
            x = (r['x0'] + r['x1']) / 2
            k = next((k for k, f in enumerate(figs) if f['box'][0] < x < f['box'][2] and min(abs(r['y0'] - max([f['box'][3]] + [q['y1'] for q in R if drop.get(id(q)) == k])), abs(f['box'][1] - r['y1'])) < 18), None)
            if k is not None:
                drop[id(r)] = k
    P['drop'] = {id(c) for r in R if id(r) in drop for c in r['cs']}
    P['label'] = [r for r in R if id(r) in drop]


def body_runs(R, left, ims):
    """題目、選項的文字（不是圖上的字）：靠著左邊界的、跟在題號和選項代號後面的、同一行接著講下去的"""
    rows, out, sure = {}, set(), set()                        # sure：一定是題目，就算印在圖片的框裡（圖片四周常常留白，壓到上一行）
    for r in R:
        rows.setdefault(r['row'], []).append(r)
    han = lambda t: len(re.findall('[\u4e00-\u9fff]', t))
    for rs in rows.values():
        f = rs[0]
        num = left.num and abs(f['x0'] - left.num) < 9 and (re.fullmatch(r'\d{1,3}[.．]?', f['t']) and f['x1'] < left.num + 22 or re.match(r'\d{1,3}(?:[.．]|(?=[^\d.．\s]{2}))', f['t']) and han(f['t']) > 1)
        ok = is_mark(f['t']) or num or any(abs(f['x0'] - k) <= 2.5 for k in left)
        for r, p, z in zip(rs, [None] + rs[:-1], rs[1:] + [None]):
            goes = p and id(p) in out and abs(r['cs'][0]['base'] - p['cs'][-1]['base']) < 1.5 and abs(r['cs'][0]['size'] - p['cs'][-1]['size']) < .6      # 跟前一段同一行、同樣大小
            if goes and (p['t'][-1] in '（(「『' or LIST.match(r['t']) and LIST.search(p['t']) and len(re.findall('[A-Za-z]', r['t'])) > 2 or re.fullmatch('[①-⑳]', r['t']) and z and z['t'][0] in '，。、；？'
                         or z and '②' <= z['t'][0] <= '⑳' and '①' <= r['t'][0] <= '⑳' and chr(ord(z['t'][0]) - 1) in r['t']):
                out.add(id(r)); sure.add(id(r))               # ①全身性紅斑狼瘡　②……　③Goodpasture's syndrome；損失為　②　。
            elif is_mark(r['t']) or r is f and ok and (num or han(r['t']) > 3 or len(r['t']) > 14) or han(r['t']) > 5 and re.search('第.{1,4}題|回答|如圖|下列|何者|為何', r['t']) \
                    or re.search(r'[（(]\s*\d{1,3}\s*分\s*[）)]|[共占佔]\s*\d{1,3}\s*分\s*[）)]|[（(]\s*每.{0,4}題\s*\d', r['t']) or r is f and (han(r['t']) > 6 or len(r['t']) > 20 and han(r['t']) > 2) and re.search('[，。；？]', r['t']) \
                    or han(r['t']) > 4 and re.search('[。？]|：$', r['t']) or han(r['t']) > 3 and r['t'][0] in '）」，' \
                    or p and id(p) in sure and LIST.match(r['t']) and han(r['t']) > (0 if LIST.search(p['t']) else 3) or re.match('圖.{0,3}：.{3}', r['t']):
                out.add(id(r)); sure.add(id(r))
            elif han(r['t']) >= 14 or r is f and ok:
                out.add(id(r))
            elif p and id(p) in out and re.fullmatch(r'\d{1,3}[.．]?|[A-E][.．]|[\ue0c6-\ue0d9' + OPTS + ']', p['t']) and r['x0'] - p['x1'] < 40:      # 題號、代號單獨一段
                out.add(id(r)); sure.add(id(r))
            elif ok and any(id(q) in out and abs(r['cs'][0]['base'] - q['cs'][-1]['base']) < 1.5 and abs(r['cs'][0]['size'] - q['cs'][-1]['size']) < .6 for q in rs[:rs.index(r)]) and (
                    re.match('[，。、；：）？（「]', r['t']) or re.search('[，。；？]', r['t']) or han(r['t']) >= (5 if is_mark(f['t']) else 6) or LIST.match(r['t']) and han(r['t']) > 2
                    or id(p) in out and any(im[3] - im[1] < 45 and min(im[2], r['x0']) - max(im[0], p['x1']) > .6 * (r['x0'] - p['x1']) and im[1] - 3 < (r['y0'] + r['y1']) / 2 < im[3] + 3 for im in ims)):
                out.add(id(r)); sure.add(id(r))               # 圖夾在題目中間：「銲接符號〔圖〕，此符號……」
    who = {c['i']: r for r in R for c in r['cs']}
    for _ in range(3):
        more = [r for rs in rows.values() for r in rs[:1] if id(r) not in out and wrapped(r, who.get(min(c['i'] for c in r['cs']) - 1), out, left)]
        out.update(map(id, more)); sure.update(map(id, more))
        if not more:
            break
    return out, sure


def wrapped(r, q, body, left):
    """在檔案裡緊接在題目、選項後面，而且上一行排到右邊界：是換行接下去的，不是圖上的字"""
    return bool(q) and id(q) in body and 6 < r['cs'][0]['base'] - q['cs'][-1]['base'] < 45 and abs(r['cs'][0]['size'] - q['cs'][-1]['size']) < .6 and q['x1'] > left.right - 24


def inline(im, R, body):
    """夾在句子裡的小圖片（印成圖的符號）"""
    if im[3] - im[1] > 45 or im[2] - im[0] > 170:
        return False
    band = [r for r in R if id(r) in body and im[1] - 2 < (r['y0'] + r['y1']) / 2 < im[3] + 2]
    return any(-14 < im[0] - r['x1'] < 14 or -14 < r['x0'] - im[2] < 14 for r in band)


def is_deep(r, f):
    """整段都在圖片裡面，或左右兩邊都有線"""
    x0, y0, x1, y1 = r['x0'], r['y0'], r['x1'], r['y1']
    if any(p[0] - 2 <= x0 and p[2] + 2 >= x1 and p[1] - 2 <= y0 and p[3] + 2 >= y1 for p in f['pic']):
        return True
    j = range(int(y0 // CELL), int(y1 // CELL) + 1)
    a = any((i, k) in f['cells'] for k in j for i in range(int((x0 - 60) // CELL), int(x0 // CELL)))
    b = any((i, k) in f['cells'] for k in j for i in range(int(x1 // CELL) + 1, int((x1 + 60) // CELL) + 1))
    return a and b and x1 - x0 < 120


def cell_lines(cs):
    """一格裡的字 → 每一行 [基線, 文字]"""
    lines = []
    for c in sorted(cs, key=lambda c: (c['base'], c['x0'])):
        if lines and c['base'] - lines[-1][0] <= 4:
            lines[-1][1].append(c)
        else:
            lines.append([c['base'], [c]])
    out = []
    for y, l in lines:
        t, prev, w = '', None, []
        for c in sorted(l, key=lambda c: c['x0']):
            if prev is not None and not (c.get('stick') == 1 or prev.get('stick') == 2 or c['text'] in OPTS):
                gap = c['x0'] - prev['x1']
                if gap > prev['size'] * (.12 if west(prev['text'][-1:]) and west(c['text'][:1]) else .5):
                    t += ' '
            if prev is None or c['x0'] - prev['x1'] > .42 * prev['size']:
                w.append([c['x0'], c['x1'], ''])
            w[-1][1:] = [c['x1'], w[-1][2] + c['text']]
            t += c['text']; prev = c
        t = t.strip()
        if re.fullmatch('[\u4e00-\u9fff](?: [\u4e00-\u9fff])+', t) and not set(t) & LABELS:      # 一個標題的字拉開了排
            t = t.replace(' ', ''); w = [[w[0][0], w[-1][1], t]]
        out.append([y, t, prev['x1'], prev['size'], w])
    return out


def same_split(L):
    """同一欄每一行切出來的幾段 [(左, 右, 文字)…] 是不是一樣多、上下對齊、而且有整行都是數字的：其實是好幾欄擠在同一格"""
    return len(L) > 1 and len({len(w) for w in L}) == 1 and all(len(x[2]) < 13 and x[2][-1] not in ',，、:：(（' and x[2] not in ('$', '＄', '=', '+', '-') for w in L for x in w) \
        and any(all(NUM.fullmatch(x[2]) for x in w) for w in L) \
        and all(min(a[1], b[1]) - max(a[0], b[0]) > -3 for u, v in zip(L, L[1:]) for a, b in zip(u, v)) \
        and all(min(a[1], b[1]) - max(a[0], b[0]) < 3 for u, v in zip(L, L[1:]) for a, b in [*zip(u, v[1:]), *zip(v, u[1:])])


def join_cell(L, glue, right=0):
    """一格裡的好幾行接起來：排到格子右邊才換行的接成一句，不然用「／」隔開"""
    out, end = '', None
    for _, t, x1, size, *_ in L:
        out = t if not out else glue(out, t) if end > right - 2.2 * size or t[:1] in '（(' or out[-1:] in '（(，、－-' else out + ' ／ ' + t
        end = x1
    return out


def west(c):
    return bool(c) and (c.isascii() or '\u00c0' <= c <= '\u052f' or '\u1e00' <= c <= '\u1eff')


def table_rows(P, glue):
    """格線畫出來的表格 → [(x0, 文字, x1, 上緣, 下緣)]，一列一個；用到的字的 id"""
    out, used, done = [], set(), []
    for g, (xs, ys, own) in sorted(P['tables'], key=lambda k: (k[0]['box'][0], k[0]['box'][1])):
        start, word = len(out), {}
        nr, nc = len(ys) - 1, len(xs) - 1
        box, where = {}, {}
        for r in range(nr):
            for c in range(nc):
                where.setdefault(own[r][c], (r, c))
        for c in P['chars']:
            x, y = (c['x0'] + c['x1']) / 2, c['base'] - .3 * c['size']
            if id(c) in used or id(c) in P['drop'] or not inside(g['box'], x, y, 1.5):
                continue
            i = min(max(sum(x >= a for a in xs) - 1, 0), nc - 1); j = min(max(sum(y >= a for a in ys) - 1, 0), nr - 1)
            box.setdefault(own[j][i], []).append(c); used.add(id(c))
        for r in range(nr):
            line = [cell_lines(box.get(own[r][c], [])) if where[own[r][c]] == (r, c) else [] for c in range(nc)]
            ends = [max(xs[k + 1] for q in range(nr) for k in range(nc) if own[q][k] == own[r][c]) for c in range(nc)]      # 每一格的右邊
            if not any(line):
                continue
            tall = [l for l in line if len(l) > 1]
            if len(tall) > 1 and len({len(l) for l in tall}) == 1 and all(abs(l[k][0] - tall[0][k][0]) < 3 for l in tall for k in range(len(l))):      # 好幾列印在同一個框裡：照高度拆開
                for y, *_ in tall[0]:
                    word[len(out)] = [next((k[4] for k in l if abs(k[0] - y) < 3), []) for l in line]
                    out.append((xs[0], [next((t for b, t, *_ in l if abs(b - y) < 3), '') for l in line], xs[-1], y - 9, y + 3))
                lost = [t for l in line for b, t, *_ in l if not any(abs(b - k[0]) < 3 for k in tall[0])]
                if not lost:
                    continue
                del out[-len(tall[0]):]
            word[len(out)] = [l[0][4] if len(l) == 1 else [] for l in line]
            out.append((xs[0], [join_cell(l, glue, e) for l, e in zip(line, ends)], xs[-1], ys[r], ys[r + 1]))
        for c in reversed(range(nc)):                         # 中間沒有畫直線的好幾欄：切開
            some = {i: word[i][c] for i in range(start, len(out)) if len(word[i][c]) > 1}
            if same_split(list(some.values())):
                m = len(next(iter(some.values())))
                for i in range(start, len(out)):
                    q = out[i][1]
                    q[c:c + 1] = [x[2] for x in some[i]] if i in some else [q[c]] + [''] * (m - 1)
        b = g['box']                                          # 左右並排的兩個表格：左邊的整個排完，再排右邊的
        beside = [d for d in done if d[2] <= b[0] + 3 and min(d[3], b[3]) - max(d[1], b[1]) > .3 * min(d[3] - d[1], b[3] - b[1])]
        if beside:
            y = max(d[4] for d in beside)
            out[start:] = [(x0, c, x1, y + .02 * i - 2, y + .02 * i + 2) for i, (x0, c, x1, _, _) in enumerate(out[start:], 1)]
            done.append((*b, y + .02 * (len(out) - start + 1)))
        else:
            done.append((*b, b[3]))
    return out, used


def as_text(cells):
    """一列的格子 → 文字。左邊空的格子留一個全形空格；格子裡有選項代號的，代號後面直接接文字"""
    cells = [re.sub(r'\s*\n\s*', ' ', c) for c in cells]
    cells = [c.replace(' ', '') if re.fullmatch('[\u4e00-\u9fff](?: [\u4e00-\u9fff])+', c) and not set(c) & LABELS else c for c in cells]
    while len(cells) > 1 and not cells[-1]:
        cells.pop()
    t = BAR.join(c or '　' for c in cells)
    if any(c in OPTS for c in t):
        t = re.sub(f'([{OPTS}])[　{BAR}]+', r'\1', re.sub(f'[　{BAR}]+(?=[{OPTS}])', ' ', t)).strip()
        return t
    return ROW + t


LIST = re.compile(r'[①-⑳⑴-⒇]|[（(](?:\d{1,2}|[a-zA-Z一二三四五六七八九十甲乙丙丁戊])[)）]|(?:\d{1,2}|[a-zA-Z甲乙丙丁戊己庚辛])[.．、](?!\d)')


NUM = re.compile(r'[@$＄(（±<>-]*[\d,.]+[%％）)*]*|[?？①-⑩]|[(（][?？a-eA-E①-⑩][)）]')


def pieces(r, gap=1.6, more=()):
    """一行裡用大空格隔開的幾段：[(左, 右, 文字)]；有畫底線的空格是填空，不算隔開。more：另外要切開的地方（第幾個字）"""
    t, at = r[1], r[6]
    if not at:
        return [(r[0], r[2], t.strip())]
    cut = sorted({0, len(at), *more, *(i for i, k in enumerate(at) if i and k[1] - k[2] > gap * max(k[3], 6) and not k[4])})
    out = []
    for a, b in zip(cut, cut[1:]):
        s = t[at[a][0]:at[b][0] if b < len(at) else len(t)]
        s = re.sub('＿＿＿$', '', s).strip() if b < len(at) and (not at[b][4] or b in more) else s.strip()
        out.append((at[a][1], at[b][2] if b < len(at) else r[2], s))
    return out


def loose(rows, opt_x, is_opt, glue, no_table=lambda t: False, essay=False):
    """沒有畫格線的表格（會計科目和金額、甲乙兩欄）：題幹裡連續好幾行都用大空格隔開、上下對得齊的，改成一列一行、用「｜」隔開。
    選項排成兩欄的不算；只有一行有空格的、空格畫了底線的（填空）也不算。essay：申論題，沒有選項和阿拉伯數字題號"""
    rows, state, block = list(rows), 'head', []
    todo, gone = [], set()

    def close():
        if len(block) > 0:
            todo.append(block[:])
        block.clear()

    for i, r in enumerate(rows):
        t = r[1].strip()
        if not t or no_table(t.replace(' ', '')):             # 頁首、頁尾、作答說明
            continue
        if essay:
            state = 'stem'
            if re.match('[一二三四五六七八九十]{1,3}、|[\ue129-\ue132①-⑩]', t):
                close()
                continue
        elif is_opt(t) or any(c in OPTS for c in t):
            close(); state = 'opt'
            continue
        elif r[0] < opt_x - 5 and re.match(r'\d{1,3}(?!\d)|[\ue0c6-\ue0d9]', t) and t[0] != ROW:
            close(); state = 'stem'
            continue
        if state != 'stem' or t[0] == ROW:
            close()
            continue
        p = pieces(r)
        kind = 'multi' if len(p) > 1 else 'one' if r[0] > opt_x + 40 and len(t) < 16 else 'short' if len(t) < 16 and r[0] < opt_x + 40 else ''
        if not kind or block and (rows[block[-1][0]][3] != r[3] and r[4] > 160 or rows[block[-1][0]][3] == r[3] and r[4] - rows[block[-1][0]][4] > 42):
            close()
        if kind:
            block.append((i, kind, p))
    close()
    end = max([r[2] for r in rows if r[2] and r[0] < opt_x + 40], default=0)      # 文字的右邊
    for b in todo:
        while b and b[-1][1] != 'multi' and not (b[-1][1] == 'one' and any(k == 'multi' for _, k, _ in b[:-1])):      # 頭尾沒有空格的短行：開頭留靠右的標題，結尾留靠右的合計
            b.pop()
        while b and b[0][1] == 'short':
            b.pop(0)
        many = [k for k in b if k[1] == 'multi']
        if not many or len(b) < 2 or len(many) == 1 and len(many[0][2]) < 3:
            continue
        if len(many) > 1 and not any(lined(u[2], v[2]) for u, v in zip(many, many[1:])):
            continue
        if any(u[2][-1:] in '(（「' and v[2][:1] in ')）」，。、' or v[2][:1] in '，。、；' or u[2][-1:] in '，「' for k in many for u, v in zip(k[2], k[2][1:])) or any(k[2][0][2][:1] in '，。、；' for k in b):      # 文章裡的填空格：「（　　）」、空格後面接「，」
            continue
        if len(many) > 1 and any(len(k[2][0][2]) > 7 and re.search('[，。／]', k[2][0][2]) for k in many) and all(k[2][-1][1] > end - 30 and re.search('[^\\s$＄\\d,.()（）%％-]', k[2][-1][2]) for k in many[:-1]):      # 每一行都寫到右邊界的文章
            continue
        if all(LIST.match(c[2]) for k in many for c in k[2]):      # ①……　②……／③……　④……：條列排成兩欄
            for i, _, p in b:
                rows[i] = (rows[i][0], ROW + '　'.join(c[2] for c in p), *rows[i][2:6], None)
            continue
        for n, (i, kind, p) in enumerate(b):                  # 合計那一行上下畫的線不是填空
            at = rows[i][6]
            more = {k for k in range(1, len(at)) if at[k][4] and at[k][1] - at[k][2] > 2.5 * at[k][3]} if at and len(many) > 1 else ()
            if more:
                b[n] = (i, 'multi', pieces(rows[i], more=more))
        for n, q in enumerate(spread([k[2] for k in b])):     # 「市　　價」：一個標題的字拉開了排
            b[n] = (b[n][0], b[n][1] if len(q) > 1 or b[n][1] != 'multi' else 'one', q)
        if not any(k[1] == 'multi' for k in b):
            continue
        for _ in range(2):                                    # 欄跟欄之間的空格不夠大、沒切開的：照其他行的欄位再切
            cols = columns([k[2] for k in b if k[1] == 'multi'])
            for n, (i, kind, p) in enumerate(b):
                at, more = rows[i][6], set()
                for x0, x1, _ in p if at and kind == 'multi' else ():
                    hit = [c for c in cols if min(x1, c[1]) - max(x0, c[0]) > 3]
                    for u, v in zip(hit, hit[1:]):
                        k = max((k for k in range(1, len(at)) if at[k][1] > x0 + 1 and at[k][2] < x1 - 1 and u[1] - 9 < (at[k][1] + at[k][2]) / 2 < v[0] + 9), key=lambda k: at[k][1] - at[k][2], default=None)
                        if k and at[k][1] - at[k][2] > .42 * at[k][3] and not at[k][4]:
                            more.add(k)
                if more:
                    b[n] = (i, kind, pieces(rows[i], more=more))
        cols = columns([k[2] for k in b if k[1] == 'multi'])
        for c in cols:                                        # 好幾欄擠在同一格（「甲 乙 丙 丁」下面「1200 1000 1500 1100」）：每一行都切得出一樣多段才切
            cut = []
            for n, (i, kind, p) in enumerate(b):
                at = rows[i][6]
                for x0, x1, t in p if at else ():
                    if min(x1, c[1]) - max(x0, c[0]) > .5 * (x1 - x0):
                        k = [k for k in range(1, len(at)) if at[k][1] > x0 + 1 and at[k][2] < x1 - 1 and at[k][1] - at[k][2] > .42 * at[k][3] and not at[k][4]]
                        cut.append((n, k, [x0] + [at[j][1] for j in k], [at[j][2] for j in k] + [x1], t.split()))
            some = [q for q in cut if q[1]]
            if all(len(q[4]) == len(q[1]) + 1 for q in some) and same_split([list(zip(q[2], q[3], q[4])) for q in some]):
                for q in some:
                    i, kind, p = b[q[0]]
                    at = rows[i][6]
                    b[q[0]] = (i, 'multi', pieces(rows[i], more=set(q[1]) | {j for j in range(1, len(at)) if any(abs(at[j][1] - x[0]) < .1 for x in p[1:])}))
        cols = columns([k[2] for k in b if k[1] == 'multi'])
        if all(len(k[2]) == 2 and re.fullmatch(r'\d{1,2}[.．、)）]', k[2][0][2]) for k in b if k[1] == 'multi') and len(many) > 1:      # 「1.　你為何……」：條列，不是表格
            for i, _, p in b:
                rows[i] = (rows[i][0], ROW + ' '.join(c[2] for c in p), *rows[i][2:6], None)
            continue
        if 1 < len(b[0][2]) < 5 and len(b) > 2 and all(re.fullmatch('[\u4e00-\u9fff]', c[2]) for c in b[0][2]) and not re.search('[甲乙丙丁年月日季]', ''.join(c[2] for c in b[0][2])):      # 「產　　品」：一個標題的字拉開了排
            p = b[0][2]
            b[0] = (b[0][0], b[0][1], [(p[0][0], p[-1][1], ''.join(c[2] for c in p))])
        done = {}                                             # 每一行排好的格子
        for m, (i, _, p) in enumerate(b):
            line = done[m] = [''] * len(cols)
            wide = (len(cols) - 1) // len(p)
            if m < 2 and 1 < len(p) < len(cols) - 1 and wide * len(p) == len(cols) - 1 and all(cols[1 + k * wide][0] - 4 < (c[0] + c[1]) / 2 < cols[(k + 1) * wide][1] + 4 for k, c in enumerate(p)):      # 標題平均分給後面幾欄：A產品、B產品
                for k, c in enumerate(p):
                    line[1 + k * wide] = c[2]
                rows[i] = (min(rows[i][0], cols[0][0], 300), as_text(line), rows[i][2], *rows[i][3:6], None)
                continue
            for x0, x1, s in p:
                hit = [n for n in range(len(cols)) if min(x1, cols[n][1]) - max(x0, cols[n][0]) > 0]
                if len(p) < len(cols) and len(hit) != 1 and (hit or cols[0][1] < x0):      # 橫跨好幾欄的標題：放在最左邊那一欄
                    n = hit[0] if hit else max(n for n in range(len(cols)) if cols[n][0] < x0)
                    n = next((m for m in range(n, len(cols)) if not line[m]), n)
                else:
                    n = max(range(len(cols)), key=lambda n: (min(x1, cols[n][1]) - max(x0, cols[n][0]), -abs((x0 + x1) / 2 - (cols[n][0] + cols[n][1]) / 2)))
                line[n] = glue(line[n], s) if line[n] else s
            rows[i] = (min(rows[i][0], cols[0][0], 300), as_text(line), rows[i][2], *rows[i][3:6], None)
        for m in range(1, len(b) - 1):                        # 印在兩行中間的列名（「1」在高分組、低分組中間）：放到上面那一行的第一格
            i, j, k = b[m][0], b[m - 1][0], b[m + 1][0]
            if len(cols) > 2 and done[m][0] and not any(done[m][1:]) and not done[m - 1][0] and not done[m + 1][0] and any(done[m - 1]) and any(done[m + 1]) and rows[i][3] == rows[j][3] == rows[k][3] \
                    and rows[i][4] - rows[j][4] < 13 and rows[k][4] - rows[i][4] < 13:
                done[m - 1][0], done[m] = done[m][0], [''] * len(cols)
                rows[j] = (rows[j][0], as_text(done[m - 1]), *rows[j][2:])
                gone.add(i)
    return [r for i, r in enumerate(rows) if i not in gone]


LABELS = set('甲乙丙丁戊己庚辛壬癸年月日季時分秒男女有無是否一二三四五六七八九十')


def spread(L):
    """L：表格每一行的幾段。連著幾段都只有一個中文字，別的行在同一個地方只有一段（蓋住這兩個字、或剛好在兩個字中間）：是一個標題的字拉開了排，接回去"""
    out = []
    for n, p in enumerate(L):
        q = [list(p[0])] if p else []
        for k in range(1, len(p)):
            u, v = p[k - 1], p[k]
            one = all(len(c[2]) == 1 and '\u4e00' <= c[2] <= '\u9fff' and c[2] not in LABELS for c in (u, v))
            if one:
                a, z = (u[0] + u[1]) / 2, (v[0] + v[1]) / 2
                rest = [(c[0] + c[1]) / 2 for i, c in enumerate(p) if i not in (k - 1, k)]
                both = [w for i, r in enumerate(L) if i != n for w in r if (w[0] - 2 < a and z < w[1] + 2 or u[1] - 1 < (w[0] + w[1]) / 2 < v[0] + 1) and not any(w[0] < c < w[1] for c in rest)]
                apart = any(any(w[0] - 2 < a < w[1] + 2 and not w[0] - 2 < z < w[1] + 2 for w in r) and any(w[0] - 2 < z < w[1] + 2 and not w[0] - 2 < a < w[1] + 2 for w in r) for i, r in enumerate(L) if i != n)
                one = bool(both) and not apart
            if one:
                q[-1] = [q[-1][0], v[1], q[-1][2] + v[2]]
            else:
                q.append(list(v))
        out.append([tuple(c) for c in q])
    return out


def lined(p, q, tol=4):
    """上下兩行有沒有對齊的欄（第一欄以外）：左緣、右緣或中間差不多"""
    return any(abs(a[0] - b[0]) < tol or abs(a[1] - b[1]) < tol or abs(a[0] + a[1] - b[0] - b[1]) < 2 * tol + 4 or max(a[1] - a[0], b[1] - b[0]) < 160 and min(a[1], b[1]) - max(a[0], b[0]) > .6 * min(a[1] - a[0], b[1] - b[0]) for a in p[1:] for b in q[1:])


def columns(L):
    """每一行的幾段 → 有幾欄、各在哪裡"""
    most = max(len(p) for p in L)
    cols = []
    for p in L:
        if len(p) == most:
            for n, c in enumerate(p):
                if len(cols) <= n:
                    cols.append([c[0], c[1]])
                else:
                    cols[n] = [min(cols[n][0], c[0]), max(cols[n][1], c[1])]
    for a, b in zip(cols, cols[1:]):                          # 欄跟欄重疊到：在中間切開
        if a[1] > b[0]:
            a[1] = b[0] = (a[1] + b[0]) / 2
    return cols
