"""
把考卷 PDF 裡的上標、下標、分數、根號放回原位。

PDF 只記「哪個字印在哪裡」。照高度一行一行讀的話，PaCO₂ 的 2、10⁻³ 的 -3 會跑到句尾，
分數的分子、分母會各自變成一行。這裡先把它們接回原來的字旁邊，換成一行就印得出來的寫法：
10⁻³、H₂O、HCO₃⁻、⁹⁹ᵐTc、Σᵢ₌₁ⁿ、(a+b)/2、√(2gh)。
看不懂的算式會留下 HARD 記號，解析程式看到就標成「看原始試卷」。
"""
import bisect
import re

HARD = '\ue7ff'

_D = '0123456789'
SUP = {**dict(zip(_D, '⁰¹²³⁴⁵⁶⁷⁸⁹')), **dict.fromkeys('-−–－‑‐—', '⁻'), **dict.fromkeys('+＋', '⁺'), '=': '⁼', '(': '⁽', ')': '⁾',
       **dict(zip('abcdefghijklmnoprstuvwxyz', 'ᵃᵇᶜᵈᵉᶠᵍʰⁱʲᵏˡᵐⁿᵒᵖʳˢᵗᵘᵛʷˣʸᶻ')), **dict(zip('ABDEGHIJKLMNOPRTUVWCSXZ', 'ᴬᴮᴰᴱᴳᴴᴵᴶᴷᴸᴹᴺᴼᴾᴿᵀᵁⱽᵂᶜˢˣᶻ'))}      # C、S、X、Z 沒有大寫的上標：大小寫形狀一樣，用小寫的
SUB = {**dict(zip(_D, '₀₁₂₃₄₅₆₇₈₉')), **dict.fromkeys('-−–－‑‐', '₋'), **dict.fromkeys('+＋', '₊'), '=': '₌', '(': '₍', ')': '₎',
       **dict(zip('aehijklmnoprstuvx', 'ₐₑₕᵢⱼₖₗₘₙₒₚᵣₛₜᵤᵥₓ'))}
SCRIPT = set(SUP.values()) | set(SUB.values())

# Symbol 字型的字讀出來是自訂字碼：換成一般的字
SYMBOL = {chr(0xf000 + a): b for a, b in {
    0x20: ' ', 0x21: '!', 0x22: '∀', 0x23: '#', 0x24: '∃', 0x25: '%', 0x26: '&', 0x27: '∋', 0x28: '(', 0x29: ')', 0x2a: '*', 0x2b: '+', 0x2c: ',', 0x2d: '−', 0x2e: '.', 0x2f: '/',
    **{0x30 + i: _D[i] for i in range(10)}, 0x3a: ':', 0x3b: ';', 0x3c: '<', 0x3d: '=', 0x3e: '>', 0x3f: '?', 0x40: '≅',
    **dict(zip(range(0x41, 0x5b), 'ΑΒΧΔΕΦΓΗΙϑΚΛΜΝΟΠΘΡΣΤΥςΩΞΨΖ')), 0x5b: '[', 0x5c: '∴', 0x5d: ']', 0x5e: '⊥', 0x5f: '_',
    **dict(zip(range(0x61, 0x7b), 'αβχδεφγηιϕκλμνοπθρστυϖωξψζ')), 0x7b: '{', 0x7c: '|', 0x7d: '}', 0x7e: '~',
    0xa1: 'ϒ', 0xa2: '′', 0xa3: '≤', 0xa4: '/', 0xa5: '∞', 0xa6: 'ƒ', 0xab: '↔', 0xac: '←', 0xad: '↑', 0xae: '→', 0xaf: '↓', 0xb0: '°', 0xb1: '±', 0xb2: '″', 0xb3: '≥', 0xb4: '×', 0xb5: '∝',
    0xb6: '∂', 0xb7: '•', 0xb8: '÷', 0xb9: '≠', 0xba: '≡', 0xbb: '≈', 0xbc: '…', 0xc4: '⊗', 0xc5: '⊕', 0xc6: '∅', 0xc7: '∩', 0xc8: '∪', 0xc9: '⊃', 0xca: '⊇', 0xcb: '⊄', 0xcc: '⊂', 0xcd: '⊆',
    0xce: '∈', 0xcf: '∉', 0xd0: '∠', 0xd1: '∇', 0xd2: '®', 0xd3: '©', 0xd4: '™', 0xd5: '∏', 0xd6: '√', 0xd7: '·', 0xd8: '¬', 0xd9: '∧', 0xda: '∨', 0xdb: '⇔', 0xdc: '⇐', 0xdd: '⇑', 0xde: '⇒', 0xdf: '⇓',
    0xe1: '⟨', 0xe5: '∑', 0xf1: '⟩', 0xf2: '∫', 0x60: '¯', 0xbe: '⎯'}.items()}
SYMBOL['\uf8e7'] = '⎯'                                      # 長箭頭的橫線：另一種編號
SYMBOL.update(zip(map(chr, range(0xf8eb, 0xf8ff)), '⎛⎜⎝⎡⎢⎣⎧⎨⎩⎪⎮⎞⎟⎠⎤⎥⎦⎫⎬⎭'))      # 高括號的零件：另一種編號

# 有些檔案的 Symbol 字型沒附對照表，讀出來是同一個編號的英文字母、標點：10 W 其實是 10 Ω、s 是 σ、ﬁ 是 →。長得一樣的（A、B、M…）不用換
RAW = dict(zip("’@CDFGJLPQRSUVWXY^abcdefghijklmnpqrstuvwxyz¡¢£⁄¥«‹›ﬁﬂ–†‡·¶‚„”»˜¯˘˙¨˚¸˝˛ˇ—ÆŁØŒºæłøœß",
               '∋≅ΧΔΦΓϑΛΠΘΡΣΥςΩΞΨ⊥αβχδεφγηιϕκλμνπθρστυϖωξψζϒ′≤/∞↔←↑→↓±″≥×∂÷≠≡≈⊗⊕∅∩∪⊇⊄⊆∈∉∠⟨⎝⎡⎢⎣⟩⎠⎤⎥⎦'))
RAW_SIGN = re.compile('[A-Za-z¢£¥ﬁﬂ¶‡†„»«‹›]')               # 出現這些字，表示這個字型沒附對照表

# 數學編輯器的 MT Extra 字型：讀出來是英文字母，印出來是別的符號
EXTRA = {'K': '…', 'L': '…', 'M': '⋮', 'l': 'ℓ', 'o': '°', 'I': '∩', 'U': '∪', 'i': '·', '\uf04b': '…', '\uf04c': '…', '\uf04d': '⋮', '\uf06c': 'ℓ', '\uf06f': '°', '\uf0d1': '∮', '\uf053': '∢', '\uf0a1': 'ℝ',
         '\uf066': '≻', '\uf03f': '≫', '\uf083': '⇌', '\uf086': '⇌', '\uf087': '⇌', '\uf088': '⇌', '(cid:65)': 'ℓ', '(cid:68)': '°',
         '\uf03d': '≪', '\uf040': '≜', '\uf052': '∡', '\uf056': '△', '\uf068': 'ℏ', '\uf080': '⇄', '\uf0d2': '∯', '\uf0b0': '˜', '\uf029': 'ˆ', '\uf0bc': '⌒',
         **dict.fromkeys(('\uf031', '\uf032', '\uf033', '\uf034', '\uf07b'), ''),      # 橫的大括號（算式下面標 A、B、C）的零件
         '\uf024': 'ˆ', '\uf0b5': 'ˆ', '\uf0b6': 'ˆ', '\uf0b7': 'ˆ', '\uf025': '˜', '\uf026': '˙', '&': '˙', '(cid:5)': '˙'}
EUCLID = {'L': 'ℒ', 'R': 'ℝ', '\uf069': 'ε', '\uf07b': '{'}         # Euclid Math 的花體字
ABOVE = {'ˆ': '\u0302', '˜': '\u0303', '˙': '\u0307', '¯': '\u0304'}                # 印在字母正上方的記號：θ̂、P̃、V̇
ARROW = {'v', 'r', 'u', '\uf072', '\uf075', '\uf076'}                             # 印在字母上面的向量箭頭

FLAT = set('®™°℃*＊\'’‘′″†‡ºª”“"©ﾟ。．、，,.;；:：~～^·•#＃')      # 本來就印在上面、下面的記號：不用換
TALL = set('∑Σ∏Π∫∮√()[]{}|')                                       # 會跟著算式放大的符號
PUNCT = set('.．,，。、:：;；?？!！…=＝<>＜＞≤≥≦≧≠≈+＋−－×÷±→←↔⇌/／~～"“”‘’')   # 標點、運算符號後面不會接上標、下標
LABEL = re.compile(r'(?:[A-E]|\d{1,3})[.．]')                     # 題號、選項代號
OPTION = re.compile('[\ue000-\uefff⎛-⏐]')                      # 選項代號、圈號、大括號的零件


def script(t, up, before='', after=''):
    """一串上標（up）或下標 → 印得出來的字。沒有對應字的上標寫成 e^(-2.5t)；下標照平常的寫法（HbA1c、Vmax）"""
    t = ''.join(chr(ord(c) - 0xfee0) if '\uff10' <= c <= '\uff5a' else c for c in t)      # 全形的英文、數字
    a = before[-1:]
    if up and len(t) > 1 and t[-1] == '/' and '/' not in t[:-1]:      # 音標 /pʰ/
        return script(t[:-1], up, before, '/') + '/'
    for i, o in ((-1, '(') if t.count('(') > t.count(')') else (0, ')'),):
        if len(t) > 1 and t.count('(') != t.count(')') and t[i] == o:      # 括號只有一半縮小
            return script(t[:-1], up, before) + '(' if i else ')' + script(t[1:], up, before)
    if re.fullmatch(r'[()\[\]{}|]+', t):                      # 只有括號：字級小一點而已
        return t
    if re.search('[\u2460-\u24ff\u2e80-\u9fff\uff21-\uffef]', t) or all(c in FLAT for c in t) or up and (t in ('st', 'nd', 'rd', 'th', 'ème', 'ère') and a.isdigit() or t in ('Δ', '△')):
        return t                                              # 圈號、中文、序數（1st）、眼鏡的稜鏡度（2Δ）照原樣
    if up and t in 'oO' and not after.startswith('/') and (a.isdigit() or a in tuple('EGHSθφ') or not a and after[:1] in ('C', 'F', '℃')):      # 角度、溫度、標準電位的 °
        return '°'
    if not up and re.fullmatch('[0-9]+[A-Za-z]{2,}', t):       # VO₂max
        n = len(re.match('[0-9]+', t)[0])
        return script(t[:n], False) + t[n:]
    if not up:
        ok = all(c in SUB or c in ',./|' for c in t) and (len(t) == 1 or not t.isalpha() or not t.strip('ijk') or t in ('mn', 'nm', 'nn'))
        return ''.join(SUB.get(c, c) for c in t) if ok else t
    if all(c in SUP for c in t) or re.fullmatch('[-−–－+＋]/[-−–－+＋]', t):
        return ''.join(SUP.get(c, c) for c in t)
    if len(t) == 1 and not t.isalnum() and t != '∞' or '\u4e00' <= a <= '\u9fff':
        return t
    return '^' + t if len(t) == 1 or re.fullmatch(r'\([^()]*\)', t) else '^(' + t + ')'


def median(v):
    return sorted(v)[len(v) // 2]


def splice(run, text, host, x0, x1, stick):
    """run 這一串字換成 text，放到 host 那一行"""
    for i, c in enumerate(run):
        c.update(text='' if i else text, top=host['top'], base=host['base'], size=host['size'], x0=x0, x1=x1, stick=stick)
    if run[-1].get('sp'):
        run[0]['sp'] = True


def split_runs(cur, big):
    """大小相同、同一條基線、左右相連的字是一串；中間夾著正常大小的字就是兩串"""
    at = [b['base'] for b in big]
    lines, runs = [], []
    for c in sorted(cur, key=lambda c: (c['base'], c['x0'])):
        for ln in reversed(lines[-6:]):
            if abs(ln[-1]['base'] - c['base']) <= .2 * c['size']:
                ln.append(c); break
        else:
            lines.append([c])
    for ln in lines:
        ln.sort(key=lambda c: c['x0'])
        run = [ln[0]]
        for p, c in zip(ln, ln[1:]):
            gap = c['x0'] - p['x1']
            if gap > .6 * c['size'] or gap > .15 * c['size'] and any(
                    b['x0'] > p['x1'] - .1 * b['size'] and b['x1'] < c['x0'] + .1 * b['size'] and -.6 * b['size'] <= b['base'] - c['base'] <= .8 * b['size']
                    for b in big[bisect.bisect_left(at, c['base'] - 24):bisect.bisect_right(at, c['base'] + 30)]):
                runs.append(run); run = [c]
            else:
                run.append(c)
        runs.append(run)
    return runs


def limits(chars, main):
    """Σ、∏、∫ 上面和下面的範圍，還有 lim 下面的趨近值：接在後面。Σᵢ₌₁ⁿ、lim(x→0)"""
    signs = [[c] for c in chars if c['text'] in ('∑', 'Σ', '∏', 'Π', '∫', '∮', '⋃', '⋂') and c['size'] > .88 * main]
    for c in chars:
        if c['text'] in 'lR' and c['size'] > .88 * main:
            w = [c]
            for ch in 'im' if c['text'] == 'l' else 'es':
                n = next((k for k in chars if k['text'] == ch and abs(k['base'] - c['base']) < 1 and -1.5 < k['x0'] - w[-1]['x1'] < 2), None)
                if n:
                    w.append(n)
            if len(w) == 3 and not any(abs(k['base'] - c['base']) < 1 and -1.5 < k['x0'] - w[-1]['x1'] < .12 * c['size'] and k['text'].isalpha() and k is not w[-1] for k in chars):      # 單獨的 lim、Res，不是單字的一部分
                signs.append(w)
    if not signs:
        return chars
    big = sorted((c for c in chars if c['size'] > .86 * main), key=lambda c: c['base'])
    runs = [r for r in split_runs([c for c in chars if c['size'] <= .86 * main and c['text'].strip()], big) if not LABEL.fullmatch(''.join(c['text'] for c in r))]
    full = [c for w in signs for c in big if len(w) == 1 and c is not w[0] and .85 * main < abs(c['base'] - w[0]['base']) < 1.8 * main and abs(c['x0'] - w[0]['x0']) < 9 * main]
    for r in split_runs(list({id(c): c for c in full}.values()), []) if full else []:      # 有時候範圍的字跟內文一樣大：左右沒有別的字才算
        if all(c['text'].isascii() or c['text'] in '∞−' for c in r) and not any(c not in r and abs(c['base'] - r[0]['base']) < 2 and max(c['x0'] - r[-1]['x1'], r[0]['x0'] - c['x1']) < .8 * main for c in big):
            runs.append(r)
    got = {}
    for r in runs:
        size, y, mid = r[0]['size'], r[0]['base'], (r[0]['x0'] + r[-1]['x1']) / 2
        best = None
        if size <= .86 * main and any(-.15 * main <= r[0]['x0'] - b['x1'] <= .25 * main and -.45 * main <= b['base'] - y <= .75 * main and re.search(r'[A-Za-z0-9)\]Α-ω\u0302-\u0308]$', b['text']) for b in big if not any(b is k for w in signs for k in w)):
            continue                                          # 緊跟在別的字後面：是那個字的上標、下標
        if any(c.get('whole') for c in r) and any(abs(b['base'] - y) < .2 * main and -.2 * main < max(b['x0'] - r[-1]['x1'], r[0]['x0'] - b['x1']) < .6 * main for b in big):
            continue                                          # 前後都有同一行的字：是那一行的分數，不是範圍
        for n, w in enumerate(signs):
            x0, x1, h = w[0]['x0'], w[-1]['x1'], w[-1]
            up = h['base'] - y > .5 * main
            if -.1 * main < r[0]['x0'] - x1 < .3 * main and len(w) == 1:      # 寫在右下角、右上角的
                if abs(y - h['base']) < .4 * main:
                    best = (0, n, y < h['base'] - .15 * main)
                    break
                top, low = h.get('ext') or (h['base'] - .77 * h['size'], h['base'] + .23 * h['size'])
                if size < .8 * main and top - .3 * main < y - .3 * size < low + .3 * main:
                    best = (0, n, y - .3 * size < (top + low) / 2)
                    break
            if up and len(w) == 3 or not up and y - h['base'] < .12 * main or not x0 - .35 * main <= mid <= x1 + .5 * main or size > .86 * main and not x0 - .3 * main <= mid <= x1 + .3 * main:
                continue
            far = abs(h['base'] - .25 * main - y)
            if far < (2.1 if up else 2) * main and (best is None or far + abs(mid - (x0 + x1) / 2) < best[0]):
                best = (far + abs(mid - (x0 + x1) / 2), n, up)
        if best and (best[1:] not in got or best[0] < got[best[1:]][0]):
            got[best[1:]] = (best[0], r)
    for (n, up), (_, r) in sorted(got.items(), key=lambda k: k[0]):
        w = signs[n]
        size = r[0]['size']
        tiny = [c for c in chars if c['text'] and c['size'] < .82 * size and any(-.3 * size <= c['x0'] - k['x1'] <= .3 * size and -.6 * size <= k['base'] - c['base'] <= .8 * size for k in r)]
        if tiny:                                              # 範圍裡面還有更小的字：Res 下面的 z₀
            r = sorted(scripts(r + tiny, size), key=lambda c: c['x0'])
        t = ''.join(c['text'] for c in r)
        if up:
            s = script(t, True)
            s = '^' + s if s == t and len(t) == 1 else s
        else:
            s = ''.join(SUB[c] for c in t) if len(w) == 1 and all(c in SUB for c in t) else t if len(t) == 1 and w[-1]['text'] in 'Σ∑Π∏' else '(' + t + ')'
        splice(r, s, w[-1], w[-1]['x0'] + .01 + up * .01, r[-1]['x1'] if r[0]['x0'] > w[-1]['x1'] - .1 * main else w[-1]['x1'], 1)
    return [c for c in chars if c['text']]


def broken(chars, run, main):
    """上標在負號後面換行（e⁻／0.35t、cm⁻／1）：接回上一行"""
    base, x0, x1 = run[0]['base'], run[0]['x0'], run[-1]['x1']
    t = ''.join(c['text'] for c in run)
    if not re.fullmatch(r'[\d.]*[A-Za-zλμ]{0,3}[\d.]*', t) or LABEL.fullmatch(t) or re.match('[A-E][.．]', t):
        return
    host = min((c for c in chars if c['text'] and c['size'] > .88 * main and -1 < c['x0'] - x1 < 8 * main and .15 * main < c['base'] - base < .8 * main), key=lambda c: c['x0'], default=None)
    if not host or any(c['text'] and c['x1'] < x0 + 1 and abs(c['base'] - host['base']) < .3 * main and x0 - c['x1'] < 3 * main for c in chars):      # 前面還有字：不是行首
        return
    line = [c for c in chars if c['text'] and .8 * main < host['base'] - c['base'] < 3.2 * main]
    near = max((c['base'] for c in line if c['size'] > .88 * main), default=None)
    last = max((c for c in line if near is not None and abs(c['base'] - near) < 1.5), key=lambda c: c['x1'], default=None)
    if last and last.get('stick') == 1 and last['text'][-1] == '⁻' and '^' not in last['text']:
        last['text'] = last['text'][:-1] + script('-' + ''.join(c['text'] for c in run), True)
        for c in run:
            c['text'] = ''


def even(small, main):
    """同一串小字，字級差一點點（7 點的括號、8 點的字母）：當成一樣大"""
    rows = []
    for c in sorted(small, key=lambda c: c['base']):
        if rows and c['base'] - rows[-1][-1]['base'] < .1 * main:
            rows[-1].append(c)
        else:
            rows.append([c])
    for r in rows:
        r.sort(key=lambda c: c['x0'])
        i = 0
        while i < len(r):
            j = i + 1
            while j < len(r) and abs(r[j]['base'] - r[j - 1]['base']) < .1 * main and -.4 * main < r[j]['x0'] - r[j - 1]['x1'] < .4 * main:
                j += 1
            top, low = max(c['size'] for c in r[i:j]), min((c['size'] for c in r[i:j] if not c.get('whole')), default=0)
            if j - i > 1 and low * 1.25 >= top:
                for c in r[i:j]:
                    c['size'] = top
            i = j


def scripts(chars, main=None):
    """每一串小字找緊鄰、比較大的那個字當主人，跟主人排在同一行"""
    if not chars:
        return chars
    if main is None:
        main = median([c['size'] for c in chars])
    even([c for c in chars if c['size'] < .88 * main and c.get('upright', True)], main)
    levels = []
    for s in sorted({c['size'] for c in chars}):              # 字的大小分級，從最小的開始（上標裡面可能還有上標）
        if levels and s <= levels[-1][0] * 1.08:
            levels[-1][1] = s
        else:
            levels.append([s, s])
    for lo, hi in levels[:-1]:
        if lo > .92 * main:
            break
        cur = [c for c in chars if lo <= c['size'] <= hi and c.get('upright', True) and not OPTION.match(c['text'])]
        big = sorted((c for c in chars if lo / .88 <= c['size'] <= lo / .36 and c['size'] <= main * 1.3 and not OPTION.match(c['text']) and not '①' <= c['text'][0] <= '⑳'), key=lambda c: c['base'])
        if not cur or not big:
            continue
        runs = [r for r in split_runs(cur, big) if len(r) <= 24 and len(re.findall('[\u4e00-\u9fff]', ''.join(c['text'] for c in r))) < 3]
        stray = []
        for reach in (.3, .3, .3, .55):                       # 先接緊鄰的；接好的上標、下標後面還可以再接（HCO₃⁻ 的 -）
            hosts = sorted((b for b in big if b['text'] and b['text'][-1] not in PUNCT and b['text'][-1] not in '([{（'), key=lambda c: c['base'])
            at = [b['base'] for b in hosts]
            found, rest = [], []
            for run in runs:
                size, base, x0, x1 = max(c['size'] for c in run), median([c['base'] for c in run]), min(c['x0'] for c in run), max(c['x1'] for c in run)
                mass = re.fullmatch(r'\d{1,3}m?|[a-z]', ''.join(c['text'] for c in run))
                best = None
                stop = max((k['x0'] for k in big if k['text'] in PUNCT and -.1 * size <= x0 - k['x1'] < .6 * size and -.3 * k['size'] < k['base'] - base < .7 * k['size']), default=0)      # 選項代號「A.」後面的 99m：中間隔著標點，A 不是主人
                for b in hosts[bisect.bisect_left(at, base - 24):bisect.bisect_right(at, base + 30)]:
                    S = b['size']; dy = (b['base'] - base) / S
                    lo, hi = -.6, 1.05 if any(c.get('whole') for c in run) else .8
                    if 'ext' in b and b['text'][-1] in ')]|}':      # 高的括號：上標、下標在括號的右上角、右下角
                        lo, hi = min(lo, (b['base'] - b['ext'][1]) / S - .2), max(hi, (b['base'] - b['ext'][0]) / S + .2)
                    if size > .9 * S or not lo <= dy <= hi:
                        continue
                    if b['x1'] <= x0 + .35 * S or b['x0'] + .3 * S <= x0 and b['x1'] <= min(x0 + .6 * S, x1 + .1 * S):      # 斜體字的寬度會超出去一點
                        if b['x1'] < stop + .1 * size:
                            continue
                        side, gap = 0, max(0, x0 - b['x1']) / S
                    elif b['x0'] >= x1 - .25 * S:
                        side, gap = 1, max(0, b['x0'] - x1) / S
                    else:
                        continue
                    if side and reach < .5 and not mass:
                        continue
                    latin = re.match(r'[A-Za-z0-9)\]）］}Α-ω\u0302-\u0308]', b['text'][0 if side else -1]) or b.get('stick')
                    cost = gap + (.12 if side else 0) + (0 if latin else .2) + (0 if -.45 <= dy <= .6 else .5)
                    if gap <= reach and (best is None or cost < best[0]):
                        best = (cost, side, dy, b, gap)
                if best:
                    _, side, dy, b, gap = best
                    if side and not any(0 <= x0 - k['x1'] < 1.5 * b['size'] and abs(k['base'] - b['base']) < .15 * b['size'] for k in big) \
                            and not (re.fullmatch(r'\d{1,3}m?', ''.join(c['text'] for c in run)) and 'A' <= b['text'][0] <= 'Z'):      # 行首的小字：只有同位素（⁹⁹ᵐTc）才是上標，題號、選項代號不是
                        stray.append(run)
                        continue
                    up = True if dy > .17 else False if dy < -.045 else None
                    if up is None and not side and size <= .72 * b['size'] and len(run) < 4 and re.search(r'[A-Za-zΑ-ω)\]）₀-ₜ\u0302-\u0308]$', b['text']):      # 只縮小、沒有往下移的下標
                        up = False
                    if up is None or not up and gap > .1 and re.fullmatch('[-−–－‐‑+＋=＝~～]+', ''.join(c['text'] for c in run)):      # 同一條線上、只是字小一點，或是一個減號：不是上標也不是下標
                        continue
                    t = ''.join(c['text'] for c in run)
                    if up and t in ('-', '−', '－', '–', '+', '＋') and re.search('[0-9]$', b['text']) and any(abs(k['base'] - b['base']) < 1 and -.5 < k['x0'] - x1 < .12 * b['size'] and re.match('[0-9A-Za-z(]', k['text']) for k in big):      # 100－4P：減號印得小一點、高一點
                        splice(run, t, b, x0, x1, 0); big.append(run[0])
                        continue
                    found.append((run, x0, x1, up, side, b))
                else:
                    rest.append(run)
            for run, x0, x1, up, side, b in found:
                t = ''.join(c['text'] for c in run)
                mate = next((f for f in found if f[3] != up and abs(f[5]['base'] - b['base']) < 2 and min(f[2], x1) - max(f[1], x0) > .4 * min(f[2] - f[1], x1 - x0)), None)      # 上標、下標疊在一起
                nxt = b if side else min((k for k in big if abs(k['base'] - b['base']) < 2 and -1 < k['x0'] - x1 < .5 * b['size']), key=lambda k: k['x0'], default=None)
                s = script(t, up, '' if side else b['text'], nxt['text'] if nxt else '')
                if mate:
                    X0, X1 = min(x0, mate[1]), max(x1, mate[2]); m = (X0 + X1) / 2
                    x0, x1 = (X0, m) if up == bool(side) else (m, X1)      # 跟在後面的先下標再上標，放在前面的（同位素）先質量數
                splice(run, s, b, x0, x1, side + 1)
                big.append(run[0])
            runs = rest
            if not found and reach > .5 or not runs:
                break
        for run in runs + stray:
            broken(chars, run, main)
        runs = [r for r in runs if r[0]['text']]
        chars = [c for c in chars if c['text']]
    return chars



# 高的括號是好幾塊拼起來的（上、中、下）：每一塊屬於哪個括號
PIECES = {}
for _t, _a, _b in (('(', '\uf0e6\uf0e7\uf0e8', '⎛⎜⎝'), (')', '\uf0f6\uf0f7\uf0f8', '⎞⎟⎠'), ('[', '\uf0e9\uf0ea\uf0eb', '⎡⎢⎣'), (']', '\uf0f9\uf0fa\uf0fb', '⎤⎥⎦'),
                   ('{', '\uf0ec\uf0ed\uf0ee', '⎧⎨⎩'), ('}', '\uf0fc\uf0fd\uf0fe', '⎫⎬⎭')):
    PIECES.update(dict.fromkeys(_a + _b, _t))


def box(c):
    """字實際佔的上下範圍（分數、根號接成一個字以後，還是記著原來的高度）"""
    return c.get('ext') or (c['top'], c['bottom'])


def plain(s):
    """拿掉括號裡面的東西和上標、下標，看外面剩什麼"""
    while re.search(r'\([^()]*\)', s):
        s = re.sub(r'\([^()]*\)', '', s)
    return s


ATOM = re.compile("[\\d.,]+%?|\\|[^|]+\\||[\u4e00-\u9fff]+|√[\\d.]+|√?(?:[d∂]?[A-Za-zΑ-ωℓ∞][\u0302-\u0308]*|\\([^()]*\\))[" + ''.join(sorted(SCRIPT)) + "′'*]*(?:\\^(?:\\([^()]*\\)|\\w))?")


def wrap(s, below, cs=()):
    """分子、分母（below）、根號裡面要不要加括號：一個數字、一個符號（帶上標、下標也算）不用；分子是連乘也不用"""
    main = [c for c in cs if not c.get('stick')]
    if re.fullmatch('（[^（）]*）', s):
        return s
    if main and not any(c.get('whole') for c in main) and (len(main) == 1 or len(main) == 2 and min(main, key=lambda c: c['x0'])['text'] in ('d', '∂', 'Δ')):
        return s
    if ATOM.fullmatch(s) or not below and not re.search(r'[-+−–±＋－=<>≤≥/ ,，]', plain(s)[1:]):
        return s
    return '(' + s + ')'


def inline(cs):
    """排在同一行的字接成一串：算式裡的空隙不留，只有兩個單字之間才空格"""
    cs = sorted(cs, key=lambda c: c['x0'])
    t = cs[0]['text']
    for p, c in zip(cs, cs[1:]):
        if not c.get('stick') == 1 and not p.get('stick') == 2 and c['x0'] - p['x1'] > .2 * c['size'] and re.search('[a-z]{2}$', t) and re.match('[A-Za-z]', c['text']):
            t += ' '
        t += c['text']
    return t


def one_row(cs):
    """剩下的字是不是都在同一行"""
    big = max(c['size'] for c in cs)
    b = median([c['base'] for c in cs if c['size'] > .88 * big])
    return all(abs(c['base'] - b) <= .22 * big for c in cs)


def anchor(chars, skip, x0, x1, base, size, far=3, mark=True):
    """算式左右、同一行的字：拿來對齊"""
    best, tag = None, mark
    mark = None
    for c in chars:
        if id(c) in skip:
            continue
        gap = max(c['x0'] - x1, x0 - c['x1'], 0) / size
        if abs(c['base'] - base) > (.6 if c.get('whole') and gap < .5 else .36) * size:      # 兩個分數連在一起：1/2 IR/V
            if tag and '\ue000' <= c['text'][0] <= '\uefff' and 0 <= x0 - c['x1'] < 1.2 * size and abs(c['base'] - base) < 1.3 * size:      # 整個選項就是一個分數，選項代號沒有對齊分數線
                mark = c
            continue
        if gap <= far and (best is None or gap < best[0]):
            best = (gap, c)
    if mark and any(id(c) not in skip and c is not mark and mark['x1'] - 1 < c['x0'] < x0 - 1 and abs(c['base'] - base) < 1.3 * size for c in chars):      # 代號跟算式中間還有字：e 的 -4/5 次方
        mark = None
    return best[1] if best and not (mark and best[0] > 1.2) else mark


def join_box(chars, used, host, text, x0, x1, size, base, ext):
    """把 used 這些字收成一個字"""
    ids = {id(c) for c in used}
    new = {'text': text, 'size': size, 'x0': x0, 'x1': x1, 'base': base, 'top': base - .8 * size, 'bottom': base + .2 * size, 'ext': ext, 'upright': True, 'whole': True}
    if host:
        new.update(top=host['top'], base=host['base'])
    if any(c.get('sp') and c['x1'] >= x1 - size for c in used):
        new['sp'] = True
    return [c for c in chars if id(c) not in ids] + [new]


def wordy(cs):
    """英文文章：畫底線的空格編號、單字，不是算式"""
    t = ''.join(c['text'] for c in sorted(cs, key=lambda c: (round(c['base'] / 3), c['x0'])))
    return bool(re.search('[a-z]{4}', re.sub('sinh?|cosh?|tanh?|cot|sec|csc|log|ln|exp|max|min|lim|det|sat', ' ', t)) or len(re.findall('[\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7a3]', t)) > 1)


def overbars(chars, lines, roots, main):
    """字母上面的橫線（平均數 x̄、共軛複數、邏輯的 NOT）是另外畫的線：補回字母上，蓋住整個式子的就每個字都加。回傳剩下的線"""
    over, used = [(r[2], r[3]) for r in roots], []
    for line in sorted(lines, key=lambda k: k[1] - k[0]):     # 短的先：裡面的橫線
        x0, x1, y = line
        if not 3 <= x1 - x0 <= 9 * main or any(abs(a - x1) < 1.6 and abs(b - y) < 1.6 for a, b in over):
            continue
        near = [c for c in chars if x0 - .1 * main < (c['x0'] + c['x1']) / 2 < x1 + .1 * main and -.3 * c['size'] < y - c['base'] < .55 * c['size']]
        top = max(near, key=lambda c: c['size'], default=None)
        ref = top['base'] if top else y
        if near and all(y - c['base'] >= .36 * c['size'] for c in near) and any(not any(c is k for k in near) and abs(c['base'] - ref) < 2.2 and abs(c['size'] - top['size']) < .15 * top['size'] and c['text'] not in TALL and max(c['x0'] - max(k['x1'] for k in near), min(k['x0'] for k in near) - c['x1']) < .5 * main for c in chars):
            side = [k for k in lines if abs(k[2] - y) < 1]
            if all(any(k[0] - 1 < (c['x0'] + c['x1']) / 2 < k[1] + 1 for k in side) for c in chars if abs(c['base'] - ref) < 2.2 and max(c['x0'] - x1, x0 - c['x1']) < 2 * main):
                continue                                      # 每個字下面都有線：一整排的分數
            near = []                                         # 上面是一整行字：上一行
        if near:
            continue
        for e in (0, .2):                                     # 先只看線的正下方，不行再放寬一點
            full = [c for c in chars if x0 - e * c['size'] - .5 <= (c['x0'] + c['x1']) / 2 <= x1 + e * c['size'] + .5 and .45 * c['size'] <= c['base'] - y <= 1.3 * c['size']]
            S = max((c['size'] for c in full), default=0)
            full = sorted((c for c in full if c['size'] >= .85 * S), key=lambda c: c['x0'])
            t = ''.join(c['text'] for c in full)
            if not full or len(full) > 12 or max(c['base'] for c in full) - min(c['base'] for c in full) > 1.5:
                continue
            base = full[0]['base']
            tiny = [c for c in chars if c['size'] < .85 * S and x0 - .5 <= (c['x0'] + c['x1']) / 2 <= x1 + .5 and -.8 * S < c['base'] - base < .5 * S]
            a, b = min(c['x0'] for c in full + tiny), max(c['x1'] for c in full + tiny)
            tall = any(c['base'] < base - .2 * S for c in tiny) or '\u0304' in t or '\u0305' in t      # 裡面有上標或橫線，外面這條會高一點
            form = not re.sub('[\u0302-\u0308]', '', t).isalpha()        # 式子，不會是英文單字
            low = all(c['text'][0] in 'acegmnopqrsuvwxyz' for c in full) and base - y > .78 * S or form and base - y > .98 * S      # 矮的字母、線又高：左右要剛好
            if abs(a - x0) > (.3 if low else .4) * S or abs(b - x1) > (.3 if low else .4) * S or base - y > (1.3 if tall else 1.08 if form else .98) * S:
                continue
            if not all(re.fullmatch('[A-Za-zΑ-ω][\u0302-\u0308]*|[-+−·⋅•∙*×⊕()|,′\'0-9]', c['text']) for c in full) or not re.search('[A-Za-zΑ-ω]', t) or t.count('(') != t.count(')'):
                continue
            row = [c for c in chars if abs(c['base'] - base) < 1.5 and not any(c is k for k in full) and max(c['x0'] - x1, x0 - c['x1']) < 2 * S]
            slim = all('Ital' in str(c.get('fontname')) or 'Obli' in str(c.get('fontname')) for c in full if c['text'].isalpha())
            if re.search('[a-z]{2}', t) and (re.search('[a-z]{4}', t) or not slim and not (len(t) == 2 and row and all('\u2e80' < c['text'][0] < '\uff60' for c in row))):      # 單字：是上一行的底線
                continue
            if x1 - x0 > 5 * main and not form or len(full) == 1 and not slim and any(c['text'] == t and -.1 * S < max(c['x0'] - b, a - c['x1']) < .1 * S for c in row):      # mm³：上面是圖的格線
                continue
            under = next((k for k in lines if re.search('[0-9]', t) and abs(k[0] - x0) < 3 and abs(k[1] - x1) < 3 and 0 < k[2] - base < .42 * S), None)
            if under:                                         # 上下都有線：整個分數的橫線（分母也加），不然就是圖上標尺寸的線
                den = sorted((c for c in chars if x0 - .5 <= (c['x0'] + c['x1']) / 2 <= x1 + .5 and .45 * S < c['base'] - under[2] < 1.2 * S), key=lambda c: c['x0'])
                if not den or not all(re.fullmatch('[-A-Za-zΑ-ω+−·⋅()0-9]', c['text']) for c in den):
                    continue
                for c in den:
                    c['text'] += '\u0305'
            for c in full:
                c['text'] += '\u0304' if len(full) == 1 and '\u0304' not in t else '\u0305'
            if len(full) > 1 and not tiny and form:           # 式子：黏成一塊，中間不空格
                full[0].update(text=''.join(c['text'] for c in full), x1=full[-1]['x1'])
                for c in full[1:]:
                    c['text'] = ''
                chars[:] = [c for c in chars if c['text']]
            used.append(line)
            break
    return [k for k in lines if k not in used]


def glued(s, chars, ids, host, x0, x1, S, y):
    """分數前後直接接著別的符號時，整個加括號：1/2 mv² 寫成 (1/2)mv²"""
    row = [c for c in chars if id(c) not in ids and c['text'] and abs(c['base'] - (host or {'base': y})['base']) < 1.5]
    a = max((c for c in row if -.2 * S < x0 - c['x1'] < .5 * S), key=lambda c: c['x1'], default=None)
    b = min((c for c in row if -.2 * S < c['x0'] - x1 < (.9 if c['text'] in '∑∫∮√' else .5) * S), key=lambda c: c['x0'], default=None)
    if a and re.search(r'[A-Za-z0-9Α-ωℓ)∑∫∮₀-ₜ⁰-ⁿ¹²³ᵃ-ᵿ\u0302-\u0308]$', a['text']) or b and re.match(r'[A-Za-z0-9Α-ωℓ(√∑∫∮∂∇]', b['text']):
        return '(' + s + ')'
    return s


def skewed(chars, x0, x1, y0, y1, main, rest=()):
    """斜的分數線：分子在左上、分母在右下。回傳收好的字；不是分數就回傳 None"""
    mid, ym = (x0 + x1) / 2, (y0 + y1) / 2
    ok = [c for c in chars if c['size'] > .55 * main and re.match(r'[\w()√|∂∞]', c['text']) and not re.match('[\u2e80-\u9fff\ue000-\uefff]', c['text'])]
    num = max((c for c in ok if -.5 * c['size'] <= c['x1'] - mid <= .3 * c['size'] and -.4 * c['size'] <= c['base'] - ym <= .2 * c['size']), key=lambda c: (c['size'], c['x1']), default=None)
    den = min((c for c in ok if -.3 * c['size'] <= c['x0'] - mid <= .95 * c['size'] and .35 * c['size'] <= c['base'] - ym <= 1.15 * c['size']), key=lambda c: (-c['size'], c['x0']), default=None)
    if not num or not den:
        return None
    S = max(num['size'], den['size'])
    out = []
    for c, step in ((num, -1), (den, 1)):                     # 同一條基線、左右相連的字都算；括號到成對為止
        g, deep = [c], (c['text'][-1:] == ')') - (c['text'][:1] == '(') if step < 0 else (c['text'][:1] == '(') - (c['text'][-1:] == ')')
        while True:
            e = g[-1]
            n = min((k for k in chars if not any(k is j for j in g) and abs(k['base'] - c['base']) < .12 * S and k['size'] > .88 * c['size'] and not re.match('[\u2e80-\u9fff\uff00-\uff5f\ue000-\uefff]', k['text'])
                      and -.3 * S < ((e['x0'] - k['x1']) if step < 0 else (k['x0'] - e['x1'])) < (.75 if deep else .3) * S), key=lambda k: abs(e['x0'] - k['x1'] if step < 0 else k['x0'] - e['x1']), default=None)
            if not n or len(g) > 1 and not deep and e['text'] in '()':
                break
            g.append(n)
            deep += ((n['text'] == ')') - (n['text'] == '(')) * -step
        g += [k for k in chars if k['size'] < .88 * S and not any(k is j for j in g) and any(-.4 * S <= k['x0'] - j['x1'] <= .3 * S and -.55 * S <= j['base'] - k['base'] <= .85 * S for j in g if j['size'] > .88 * S)]
        out.append(g)
    up, dn = out
    ids = {id(c) for c in up + dn}
    if len(ids) < len(up) + len(dn):
        return None
    a, b = [scripts(limits([dict(c) for c in g], main), main) for g in out]
    if not one_row(a) or not one_row(b) or wordy(up) or wordy(dn):
        return None
    X0, X1 = min(c['x0'] for c in up + dn), max(c['x1'] for c in up + dn)
    host = anchor(chars, ids, X0, X1, ym + .3 * S, S, mark=not any(k[0] != '斜' and k[1] <= X0 + 3 and k[2] >= X1 - 3 and abs(k[3] - ym) < 3 * main for k in rest))
    s = glued(wrap(inline(a), False, a) + '/' + wrap(inline(b), True, b), chars, ids, host, X0, X1, S, ym + .3 * S)
    return join_box(chars, up + dn, host, s, X0, X1, S, ym + .3 * S, (min([y0] + [box(c)[0] for c in up]), max([y1] + [box(c)[1] for c in dn])))


def formulas(chars, lines, roots, main, blanks=(), posts=(), skews=()):
    """分數 → 分子/分母，根號 → √(…)。從最裡面、最短的開始。
    分數線：正上方、正下方都緊跟著字，左右又有同一行的字可以對齊；底線、表格線都不是。"""
    over = {(round(r[2]), round(r[3])) for r in roots}        # 根號上面那條線
    todo = [('線', x0, x1, y, 0) for x0, x1, y in lines if 3 <= x1 - x0 <= 330 and (round(x1), round(y)) not in over]
    grid = {id(t) for t in todo if sum(abs(k[1] - t[1]) < 1.5 and abs(k[2] - t[2]) < 1.5 for k in todo) > 1 and any(min(abs(p[0] - t[1]), abs(p[0] - t[2])) < .8 and p[1] - 2 < t[3] < p[2] + 2 for p in posts if p[0] is not None)
            or any(abs(k[3] - t[3]) < 1.5 and min(abs(k[1] - t[2]), abs(k[2] - t[1])) < 1.2 for k in todo)}      # 表格的格線：頭尾相接，或碰到直線又有一樣長的
    todo += [('根', xs, x1, y, (x0, low)) for x0, xs, x1, y, low in roots]
    todo += [('斜', x0, x1, (y0 + y1) / 2, (y0, y1)) for x0, x1, y0, y1 in skews]
    todo.sort(key=lambda t: t[2] - t[1])
    cases = [(c['x1'], c['ext'][0], c['ext'][1]) for c in chars if c['text'] in '{[(' and 'ext' in c and c['ext'][1] - c['ext'][0] > 1.6 * main]      # 分段函數、矩陣的範圍：左邊那幾行不是帳表的項目
    hard = []
    for turn in range(3):
        left, lone = [], []
        for t in todo:
            kind, x0, x1, y, more = t
            rest = todo[next(i for i, k in enumerate(todo) if k is t) + 1:]
            if kind == '斜':
                if turn < 2 and any(k[0] == '根' and -.3 * main < k[4][0] - (x0 + x1) / 2 < 1.2 * main and more[0] - main < k[3] < more[1] for k in rest):      # 分母的根號還沒收好
                    left.append(t); continue
                chars = skewed(chars, x0, x1, *more, main, rest) or chars
                continue
            if kind == '線' and turn < 2 and any(k[0] == '斜' and x0 - 3 <= k[1] and k[2] <= x1 + 3 and abs(k[3] - y) < 3 * main for k in left):      # 裡面還有斜的分數沒收好
                left.append(t); continue
            ins = [c for c in chars if x0 - 1.5 <= (c['x0'] + c['x1']) / 2 <= x1 + 1.5]
            if kind == '根':
                low = more[1]
                body = [c for c in ins if box(c)[0] > y - .35 * c['size'] and box(c)[1] < low + .5 * c['size'] and c['x0'] < x1 - .1 * c['size']]
                if not body:
                    continue
                a = scripts(limits([dict(c) for c in body], main), main)
                if not one_row(a):
                    hard.append(body[0]); continue
                S = max(c['size'] for c in body)
                if re.match(r'R[az][\d.]', inline(a)):         # 表面粗糙度的記號，長得像根號
                    hard.append(body[0]); continue
                s = wrap(inline(a), True, a if all(not c.get('stick') or set(c['text']) <= SCRIPT for c in a) else ())
                index = [c for c in chars if not (c['x1'] < more[0] + .3 * S and any(k['size'] > .88 * S and -.1 * S <= c['x0'] - k['x1'] < .2 * S and .2 * S < k['base'] - c['base'] < .8 * S and re.search(r'[\w)]$', k['text']) and not '\ue000' <= k['text'][0] <= '\uefff' for k in chars)) and c['size'] < .8 * S and more[0] - .5 * S <= (c['x0'] + c['x1']) / 2 <= x0 and y - .3 * S < c['base'] < low - .25 * S and re.fullmatch('[0-9nmk]', c['text']) and not any(c is k for k in body)]      # ³√2 的 3
                base = median([c['base'] for c in a if c['size'] > .88 * max(k['size'] for k in a)])
                ids = {id(c) for c in body + index}
                mark = None if any(k[0] != '斜' and k[1] <= more[0] + 3 and k[2] >= x1 - 1 and abs(k[3] - y) < 3 * S for k in rest) else anchor(chars, ids, more[0], x1, base, S)
                chars = join_box(chars, body + index, mark if mark and '\ue000' <= mark['text'][0] <= '\uefff' else None, (script(inline(index), True) if index else '') + '√' + s, more[0], x1, S, base, (y, max(low, max(box(c)[1] for c in body))))
                continue
            up = [c for c in ins if -.3 * c['size'] <= y - box(c)[1] <= .42 * c['size']]
            dn = [c for c in ins if -.35 * c['size'] <= box(c)[0] - y <= .42 * c['size']]
            if not up or not dn:
                continue
            for g in (up, dn):                                # 分子是 Σᵢ₌₁ⁿxᵢ：緊鄰分數線的是 i=1，要連上面的 Σ 一起算
                sign = next((c for c in ins if c['text'] in '∑Σ∏Π' and 'ext' in c and not any(c is k for k in g) and all(k['size'] < .88 * main for k in g)
                             and min((max(k['top'] - c['ext'][1], c['ext'][0] - k['bottom']) for k in g if min(k['x1'], c['x1']) > max(k['x0'], c['x0'])), default=99) < .6 * main), None)
                if sign:
                    g += [c for c in ins if not any(c is k for k in g) and (abs(c['base'] - sign['base']) < .7 * main or c['size'] < .88 * main and abs((c['x0'] + c['x1']) / 2 - (sign['x0'] + sign['x1']) / 2) < main and abs(c['base'] - .3 * c['size'] - sum(sign['ext']) / 2) < 1.5 * main)]
            S = max(c['size'] for c in up + dn)
            seen = {id(c) for c in up + dn}
            up = [c for c in ins if box(c)[1] <= y + .3 * S and (id(c) in seen or c['base'] >= y - (1.2 if c.get('whole') else .95) * S)]
            dn = [c for c in ins if box(c)[0] >= y - .35 * S and (id(c) in seen or c['base'] <= y + 1.55 * S)]
            if not up or not dn:
                continue
            for g in (up, dn):                                # 分子、分母裡又有分數時，跟它同一行的字、它的上標下標，會離分數線遠一點
                have = {id(c) for c in up + dn}
                g += [c for c in ins if id(c) not in have and any(k.get('whole') and abs(k['base'] - c['base']) < .2 * S for k in g)]
                have = {id(c) for c in up + dn}
                g += [c for c in ins if id(c) not in have and c['size'] < .88 * S and (box(c)[1] < y if g is up else box(c)[0] > y)
                      and any(-.45 * S <= c['x0'] - k['x1'] <= .3 * S and -.62 * S <= k['base'] - c['base'] <= .85 * S for k in g if k['size'] > .88 * S)]
            ids = {id(c) for c in up + dn}
            a0, a1, b0, b1 = min(c['x0'] for c in up), max(c['x1'] for c in up), min(c['x0'] for c in dn), max(c['x1'] for c in dn)
            if min(a0, b0) < x0 - .45 * S or max(a1, b1) > x1 + .45 * S or x1 - x0 > max(a1 - a0, b1 - b0) + 1.3 * S or max(a1 - a0, b1 - b0) < .25 * (x1 - x0):
                continue
            bars = [k for k in lines if abs(k[2] - y) < 1.5 and (k[0], k[1]) != (x0, x1)]
            if any(abs(k[0] - x1) < 1.2 or abs(k[1] - x0) < 1.2 for k in bars):      # 頭尾相接的線：表格
                continue
            if any(k is not t and k[0] == '線' and k[1] <= x1 and k[2] >= x0 and (0 < k[3] - max(box(c)[1] for c in dn) + .3 * S < .9 * S or 0 < min(box(c)[0] for c in up) - k[3] + .3 * S < .9 * S)
                   and abs(k[1] - x0) < 3 and abs(k[2] - x1) < 3 for k in todo):      # 上下都有一樣長的線：表格
                continue
            ub, db = median([c['base'] for c in up]), median([c['base'] for c in dn])
            cont = [c for c in chars if id(c) not in ids and c['text'] not in PIECES and not ('ext' in c and c['text'] in '()[]{}|') and c['size'] > .88 * S and (abs(c['base'] - ub) < .2 * S or abs(c['base'] - db) < .2 * S) and (-.5 * S < c['x0'] - x1 < .35 * S or -.5 * S < x0 - c['x1'] < .35 * S)
                    and not any(k[0] - 1 <= (c['x0'] + c['x1']) / 2 <= k[1] + 1 for k in bars)]
            mates = [any(id(c) not in ids and c['x1'] < x0 and not any(z <= c['x0'] and p < c['base'] - .27 * S < q for z, p, q in cases) and abs(c['base'] - v) < .15 * S and c['size'] > .8 * S and not any(k[0] - 2 <= (c['x0'] + c['x1']) / 2 <= k[1] + 2 for k in lines if abs(k[2] - y) < .7 * S) for c in chars) for v in (ub, db)]
            if cont or all(mates):                            # 字一直連到線的外面，或上下兩行的左邊都還有字：是底線、表格（帳表的小計）
                continue
            if all(re.fullmatch(r'[$＄(（]*\d{1,3}(,\d{3})+[)）]*|[$＄]?[(（]\d+[)）]|[$＄]\d+', inline(g)) for g in (up, dn)) and not any(id(c) not in ids and abs(c['base'] - y - .3 * S) < .45 * S and max(c['x0'] - x1, x0 - c['x1']) < 1.6 * S and c['text'] in '=＝×÷+＋−－-' for c in chars):
                continue                                      # 帳表上下兩個金額，中間的線是小計的底線
            host = anchor(chars, ids, x0, x1, y + .3 * S, S, mark=not any(k[0] != '斜' and id(k) not in grid and k[1] <= x0 + 1 and k[2] >= x1 - 1 and abs(k[3] - y) < 3 * S for k in rest)) or next(({'top': b - .8 * main, 'base': b, 'size': main, 'text': ' '} for a, z, b in blanks if abs(b - y - .3 * S) < .4 * S and max(a - x1, x0 - z) < 1.5 * S), None)      # 選項代號是圖片時，算式後面還有一個空白字可以對
            if not host and not any(k is not t and id(k) not in grid and k[1] <= x0 + 1 and k[2] >= x1 - 1 and abs(k[3] - y) < 3 * S for k in todo) \
                    and not (S < .88 * main and any(-.2 * main < x0 - c['x1'] < .35 * main and -.6 <= (c['base'] - y - .3 * S) / c['size'] <= .9 for c in chars if c['size'] * .88 >= S and id(c) not in ids)):      # 旁邊沒有字可以對齊，也不在別的分數、根號裡面，也不是上標
                if turn == 2 or len(todo) == len(left) + 1:
                    lone.append((x1 - x0, S, up, dn))
                left.append(t); continue
            if any('\u4e00' <= c['text'][0] <= '\u9fff' for c in up + dn) and not any(
                    id(c) not in ids and abs(c['base'] - y - .3 * S) < .45 * S and max(c['x0'] - x1, x0 - c['x1']) < 1.6 * S and re.match('[=＝×÷+＋−－\\-()（）≤≥≦≧/%％\ue000-\uefff]', c['text']) for c in chars):
                continue
            a, b = [scripts(limits([dict(c) for c in g], main), main) for g in (up, dn)]
            if not one_row(a) or not one_row(b):
                if not wordy(up) and not wordy(dn):
                    hard.append(host or up[0])
                continue
            if wordy(dn) and re.fullmatch(r'[\d.()（）]+', inline(a)) and not '\u4e00' <= inline(b)[0] <= '\u9fff':      # 空格編號畫底線，下一行的字剛好在下面
                continue
            s = wrap(inline(a), False, a) + '/' + wrap(inline(b), True, b)
            s = glued(s, chars, ids, host, x0, x1, S, y + .3 * S)
            chars = join_box(chars, up + dn, host, s, x0, x1, S, y + .3 * S, (min(box(c)[0] for c in up), max(box(c)[1] for c in dn)))
        if not left or len(left) == len(todo):
            break
        todo = left
    for w, S, up, dn in lone:                                 # 像分數，卻找不到它屬於哪一行
        y0, x0 = median([c['base'] for c in dn]), dn[0]['x0']
        if w < 6 * S and not wordy(up) and not wordy([c for c in chars if abs(c['base'] - y0) < .2 * S and abs(c['x0'] - x0) < 9 * S]):
            hard.append(up[0])
    return chars, hard


def brackets(chars, posts, lines, main):
    """高的括號收成一個字：拼起來的、放大的括號，還有畫成直線的絕對值 |…|"""
    parts = sorted((c for c in chars if c['text'] in PIECES or c['text'] in '⎪\uf0ef'), key=lambda c: (round(c['x0'] / 2), c['top']))
    tall, groups = [], []
    for c in parts:
        g = groups[-1] if groups else None
        if c['text'] in '⎪\uf0ef':                            # 大括號中間的直線，左右共用
            if g and abs(g[-1]['x0'] - c['x0']) < 4:
                g[-1]['bottom'] = max(g[-1]['bottom'], c['bottom'])
            continue
        if g and PIECES[g[-1]['text']] == PIECES[c['text']] and abs(g[-1]['x0'] - c['x0']) < 2 and c['top'] - g[-1]['bottom'] < .4 * c['size'] and c['text'] not in '\uf0e6\uf0f6\uf0e9\uf0f9\uf0ec\uf0fc⎛⎞⎡⎤⎧⎫':
            g.append(c)
        else:
            groups.append([c])
    ids = {id(c) for c in parts}
    chars = [c for c in chars if id(c) not in ids]
    for g in groups:
        tall.append(dict(g[0], text=PIECES[g[0]['text']], size=main, ext=(min(c['top'] for c in g), max(c['bottom'] for c in g)), upright=True))
    chars += tall
    for c in chars:
        if c['text'] in TALL and c['size'] > 1.05 * main:      # 字的中間大約在基線上方 0.27 個字高
            mid = c['base'] - .27 * c['size']
            c.update(ext=(mid - .5 * c['size'], mid + .5 * c['size']), size=main)
            tall.append(c)
        elif c['text'] in TALL and c.get('ink') and sum(c['ink']) * c['size'] > 1.35 * main:      # Cambria Math：字級一樣，換一個比較高的括號
            c.update(ext=(c['base'] - c['ink'][0] * c['size'], c['base'] + c['ink'][1] * c['size']), size=main)
            tall.append(c)
    posts = sorted(posts)
    for i, (x, y0, y1) in enumerate(posts):                   # 一左一右、一樣高，中間緊貼著字，上下沒有橫線（那是表格、方框）
        if x is None or y1 - y0 > 8 * main:
            continue
        for k in range(i + 1, len(posts)):
            z, a, b = posts[k]
            if z is None or abs(a - y0) > 1.5 or abs(b - y1) > 1.5 or z - x < .3 * main:
                continue
            ins = [c for c in chars if x < (c['x0'] + c['x1']) / 2 < z and y0 < c['base'] - .27 * c['size'] < y1]
            if ins and z - x < 170 and len(ins) < (26 if y1 - y0 < 2.4 * main else 60) and not re.search('[\u2e80-\uffef]', ''.join(c['text'] for c in ins)) and min(c['x0'] for c in ins) - x < .6 * main and z - max(c['x1'] for c in ins) < .6 * main \
                    and not any(min(abs(n[2] - y0), abs(n[2] - y1)) < 2 and n[0] < z and n[1] > x and (abs(n[0] - x) < 1.2 and abs(n[1] - z) < 1.2 or n[1] - n[0] > z - x + 8 * main) for n in lines):
                S = max(c['size'] for c in ins)
                S = S if S < .88 * main else main
                for t in (x, z):
                    c = {'text': '|', 'size': S, 'x0': t - .5, 'x1': t + .5, 'base': (y0 + y1) / 2 + .27 * main, 'ext': (y0, y1), 'upright': True}
                    chars.append(c); tall.append(c)
                posts[k] = posts[i] = (None, 0, 0)
            break
    for x, y0, y1 in posts:                                   # 括號裡單獨一條直線：P(A|B)
        if x is None or not .7 * main < y1 - y0 < 1.8 * main or any(min(abs(n[2] - y0), abs(n[2] - y1)) < 2 and n[0] - 2 < x < n[1] + 2 for n in lines):
            continue
        row = sorted((c for c in chars if y0 - .2 * main < c['base'] - .3 * main < y1 + .2 * main and c['size'] > .88 * main), key=lambda c: c['x0'])
        i = next((i for i, c in enumerate(row) if c['x0'] > x - .25 * main), len(row))
        if not 0 < i < len(row) or x - row[i - 1]['x1'] > .6 * main or row[i]['x0'] - x > .6 * main or '|' in row[i - 1]['text'] + row[i]['text']:
            continue
        a, b = ''.join(c['text'] for c in row[max(0, i - 14):i]), ''.join(c['text'] for c in row[i:i + 14])
        if re.search(r'[(\[{][^()\[\]{}\u2e80-\uffef]*(?:\([^()]*\)[^()\u2e80-\uffef]*)?$', a) and re.match(r'[^()\[\]{}\u2e80-\uffef]+[)\]}]', b):
            k = row[i - 1]
            chars.append({'text': '|', 'size': k['size'], 'x0': x - .5, 'x1': x + .5, 'base': k['base'], 'top': k['top'], 'bottom': k['bottom'], 'upright': True})
    for c in tall:
        S = c['size']; base = sum(c['ext']) / 2 + .27 * S
        c.update(base=base, top=base - .8 * S, bottom=base + .2 * S)
    return chars, tall


def align(chars, tall, main):
    """高的括號、Σ 對齊它旁邊的那一行"""
    ids = {id(c) for c in tall}
    for c in tall:
        S = c['size']
        h = anchor([k for k in chars if k['size'] > .8 * S and k['size'] < 1.3 * S], ids, c['x0'], c['x1'], sum(c['ext']) / 2 + .27 * S, S, 4)
        if h:
            c.update(top=h['top'], base=h['base'])


def matrices(chars, tall, main):
    """高括號裡面還有好幾行：矩陣、行列式、分段函數。每一行用分號隔開，收成一行：[1 0 3; 0 4 0; 3 0 5]"""
    hard, used = [], set()
    for c in sorted(tall, key=lambda c: (c['ext'][1] - c['ext'][0], c['x0'])):
        if c['text'] not in '([{|' or id(c) in used:
            continue
        y0, y1 = c['ext']
        mate = min((k for k in tall if k['text'] == dict(zip('([{|', ')]}|'))[c['text']] and k is not c and id(k) not in used and k['x0'] > c['x1'] and abs(sum(k['ext']) - y0 - y1) < main and k['x0'] - c['x1'] < 30 * main), key=lambda k: k['x0'], default=None)
        end = mate['x0'] if mate else c['x1'] + 26 * main
        ins = [k for k in chars if k is not c and k is not mate and c['x1'] - .2 * main <= k['x0'] and k['x1'] <= end + .2 * main and y0 - .3 * main <= k['base'] - .27 * k['size'] <= y1 + .3 * main and not '\ue000' <= k['text'][0] <= '\uefff']
        if not mate and c['text'] == '{':                     # 同一行還有另一個大括號：到那裡為止
            end = min((k['x0'] for k in tall if k is not c and k['text'][0] == '{' and k['x0'] > c['x1'] + main and k['ext'][0] < y1 and k['ext'][1] > y0), default=end)
            ins = [k for k in ins if k['x0'] < end]
        rows = []
        for k in sorted(ins, key=lambda k: k['base']):
            if rows and k['base'] - rows[-1][-1]['base'] <= .35 * main:
                rows[-1].append(k)
            else:
                rows.append([k])
        if not mate and c['text'] == '{' and len(rows) > 2:
            edge = 0
            for r in rows:                                    # 每一列到第一個大空隙為止，中間那一列不算
                if abs(r[0]['base'] - c['base']) > .4 * main:
                    r.sort(key=lambda k: k['x0'])
                    n = next((i for i in range(1, len(r)) if r[i]['x0'] - r[i - 1]['x1'] > 5 * main), len(r))
                    edge = max(edge, r[n - 1]['x1'])
            for r in rows:
                if edge and abs(r[0]['base'] - c['base']) <= .4 * main:
                    r.sort(key=lambda k: k['x0'])
                    n = next((i for i, k in enumerate(r) if k['x0'] > edge - .3 * main and (i == 0 or k['x0'] - r[i - 1]['x1'] > main or '\u2e80' <= k['text'][0] <= '\uffef')), len(r))
                    del r[n:]
            rows = [r for r in rows if r]
        if len(rows) < 2 or y1 - y0 < 1.6 * main:
            continue
        out, ends = [], []
        for r in rows:
            r.sort(key=lambda k: k['x0'])
            ends.append(r[next((i for i in range(1, len(r)) if r[i]['x0'] - r[i - 1]['x1'] > 5 * main), len(r)) - 1]['x1'])
        for j, r in enumerate(rows):
            edge = max((e for i, e in enumerate(ends) if i != j), default=0)
            if not mate:                                      # 分段函數沒有右括號：到第一個大空隙或中文標點為止
                n = next((i for i in range(1, len(r)) if r[i]['x0'] - r[i - 1]['x1'] > 5 * main and r[i]['x0'] > edge - main or r[i]['text'] in '，。；？、' and r[i]['size'] >= main * .9 and len(r) - i > 2 and abs(r[i]['base'] - c['base']) < .4 * main), len(r))
                r = r[:n]
            t = r[0]['text']
            for p, k in zip(r, r[1:]):
                t += (' ' if k['x0'] - p['x1'] > .45 * main and k.get('stick') != 1 else '') + k['text']
            if t.strip('，。,;； '):
                out.append((r, t.strip()))
            elif j:
                out.append((r, ''))
        hard.append(c)
        if sum(len(t) for _, t in out) > 160:
            continue
        got = [k for r, _ in out for k in r]
        ids = {id(k) for k in got}
        new = dict(c, text='; '.join(t.rstrip('，。,; ') if c['text'] == '{' and not mate else t for _, t in out if t) + ('' if mate else '}'), x0=c['x1'], x1=max(k['x1'] for k in got), size=main, whole=True, stick=0)
        chars = [k for k in chars if id(k) not in ids] + [new]
        used.add(id(c))
        if mate:
            mate.update(top=c['top'], base=c['base']); used.add(id(mate))
    return chars, hard


def enlarged(chars, main):
    """整條放大印的算式：用它自己的字級找上標、下標"""
    rows = {}
    for c in chars:
        if 1.22 * main < c['size'] < 2.2 * main and c.get('upright', True) and re.fullmatch('[A-Za-z0-9Α-ω=+−(),×]', c['text']):
            rows.setdefault((round(c['size']), round(c['base'])), []).append(c)
    for (S, y), r in rows.items():
        t = ''.join(c['text'] for c in r)
        if len(r) < 3 or not re.search('[A-Za-zΑ-ω]', t) or not re.search('[=+−(]', t):
            continue
        x0, x1 = min(c['x0'] for c in r) - S, max(c['x1'] for c in r) + 14 * S
        part = [c for c in chars if x0 <= c['x0'] <= x1 and y - 1.3 * S <= c['base'] <= y + .8 * S]
        ids = {id(c) for c in part}
        chars = [c for c in chars if id(c) not in ids] + scripts(limits(part, S), S)
    return chars


def level(chars, main):
    """算式是另外貼上去的，有時候比旁邊的字高一點或低一點，差不到半行：其實是同一行，對齊"""
    tags = [c for c in chars if c.get('upright', True) and len(c['text']) == 1 and '\ue000' <= c['text'] <= '\uf0ff' and c['size'] > .7 * main]
    for m in tags:                                            # 選項代號右邊緊接著的算式：跟代號對齊，不然 A、B 會對調
        side = [c for c in chars if c is not m and c.get('upright', True) and -1 <= c['x0'] - m['x1'] < 1.3 * m['size']]
        near = min(side, key=lambda c: abs(c['base'] - m['base']), default=m)
        if not .15 * m['size'] < abs(near['base'] - m['base']) <= .85 * m['size'] or near['size'] < .8 * m['size']:
            continue
        y, S = near['base'], m['size']
        end = min(c['x0'] for c in side if abs(c['base'] - y) <= .3 * S)
        for c in sorted((c for c in chars if c.get('upright', True) and abs(c['base'] - y) <= .3 * S and c['x0'] >= end - 1), key=lambda c: c['x0']):
            if c['x0'] - end > 1.2 * S or any(c is k for k in tags):
                break
            end = max(end, c['x1'])
            c.update(top=m['top'], base=m['base'])
    rows = []
    for c in sorted((c for c in chars if c.get('upright', True)), key=lambda c: c['base']):
        if rows and c['base'] - rows[-1][-1]['base'] <= .12 * main and c['base'] - rows[-1][0]['base'] <= .3 * main:
            rows[-1].append(c)
        else:
            rows.append([c])
    cases = [c for c in chars if c['text'] in '{[(' and 'ext' in c and c['ext'][1] - c['ext'][0] > 1.6 * main]
    inside = [(c, {round(k['base'], 1) for k in chars if 0 <= k['x0'] - c['x1'] + 1 < 3 * main and c['ext'][0] < k['base'] - .27 * main < c['ext'][1] and abs(k['base'] - c['base']) > .2 * main}) for c in cases]
    for i in sorted(range(len(rows)), key=lambda i: len(rows[i])):
        segs = []
        for c in sorted(rows[i], key=lambda c: c['x0']):
            if segs and c['x0'] - segs[-1][-1]['x1'] < 1.2 * main:
                segs[-1].append(c)
            else:
                segs.append([c])
        for g in segs:
            y, x0, x1 = median([c['base'] for c in g]), min(c['x0'] for c in g), max(c['x1'] for c in g)
            zone = next((c for c, at in inside if 0 <= x0 - c['x1'] + 1 < 26 * main and any(abs(y - b) < .15 * main for b in at)), None)      # 分段函數、矩陣的一列：只跟裡面的字對齊
            best = None
            for r in rows[max(0, i - 3):i] + rows[i + 1:i + 4]:
                d = abs(median([c['base'] for c in r]) - y) if len(r) >= len(g) else 99
                alone = len(g) == 1 and '\ue000' <= g[0]['text'][0] <= '\uefff' and any(0 <= c['x0'] - x1 < 1.3 * main for c in r)      # 選項代號沒有跟算式對齊
                if not .15 * main < d <= (1.1 if alone else .62) * main or any(min(c['x1'], k['x1']) - max(c['x0'], k['x0']) > .3 * main for c in g for k in r):
                    continue
                near = min(r, key=lambda k: max(k['x0'] - x1, x0 - k['x1'], 0))
                if zone and (near['x0'] < zone['x1'] - 1 or abs(near['base'] - zone['base']) <= .2 * main):
                    continue
                S = near['size']; t = ''.join(c['text'] for c in g)
                if len(g) < 5 and -.3 * S < x0 - near['x1'] < .15 * S and .28 * S < near['base'] - y and t.isalnum() and t.isascii() and re.search('[A-Za-z0-9)]$', near['text']) and near['text'].isascii():      # 沒有縮小的上標：e 的 z 次方
                    splice(g, script(t, True, near['text']), near, x0, x1, 1)
                    best = None
                    break
                if max(near['x0'] - x1, x0 - near['x1'], 0) < 1.3 * main and near['size'] > .8 * main and max(c['size'] for c in g) > .8 * main and (best is None or d < best[0]):
                    best = (d, near)
            if best:
                for c in g:
                    c.update(top=best[1]['top'], base=best[1]['base'])


def rails(chars):
    """反應式的長箭頭：一節一節的橫線（⎯）接一個箭頭，上面、下面印著小小的速率常數、反應條件 → 「A ─(k₁)→ B」"""
    if not any(c['text'] == '⎯' for c in chars):
        return chars
    runs = []
    for c in sorted((c for c in chars if c['text'] in '⎯→←↔'), key=lambda c: (round(c['base'] / 2), c['x0'])):
        r = next((r for r in runs if abs(r[0]['base'] - c['base']) < 1.6 and -c['size'] < c['x0'] - max(k['x1'] for k in r) < 1.1 * c['size']), None)
        z = r and max(k['x1'] for k in r)
        if r and not any(z - 1 < (k['x0'] + k['x1']) / 2 < c['x0'] + 1 and abs(k['base'] - c['base']) < .3 * c['size'] and k['text'] not in '⎯→←↔' for k in chars):      # A→I→P：中間夾著字的是兩個箭頭
            r.append(c)
        else:
            runs.append([c])
    runs = [r for r in runs if any(c['text'] == '⎯' for c in r) and any(c['text'] != '⎯' for c in r)]
    ids = {id(c) for r in runs for c in r}
    rail = [(min(c['x0'] for c in r), max(c['x1'] for c in r), r[0]['base'], max(c['size'] for c in r)) for r in runs]
    small, notes, gone = [], {}, set()
    for x0, x1, y, S in rail:
        small += [c for c in chars if id(c) not in ids and x0 <= (c['x0'] + c['x1']) / 2 <= x1 and c['size'] < 1.07 * S and .15 * S < abs(c['base'] - y) < 1.5 * S and not any(k is c for k in small)]
    groups = []
    for c in sorted(small, key=lambda c: c['x0']):            # 同一個標示的字：k 和右下角的 1
        g = next((g for g in groups if c['x0'] - max(k['x1'] for k in g) < .6 * c['size'] and any(abs(k['base'] - c['base']) < .6 * max(k['size'], c['size']) for k in g)), None)
        if g:
            g.append(c)
        else:
            groups.append([c])
    for g in groups:
        a, b, m = min(c['x0'] for c in g), max(c['x1'] for c in g), {id(c) for c in g}
        mid = median([c['base'] - .3 * c['size'] for c in g])
        k = min((k for k, (x0, x1, y, S) in enumerate(rail) if x0 <= (a + b) / 2 <= x1), key=lambda k: abs(mid - rail[k][2] + .25 * rail[k][3]), default=None)
        if k is None or abs(mid - rail[k][2] + .25 * rail[k][3]) > 1.15 * rail[k][3]:
            continue
        if any(id(c) not in m and id(c) not in ids and c['size'] > 1.07 * max(n['size'] for n in g) and -.3 * c['size'] < a - c['x1'] < .25 * c['size'] and abs(c['base'] - g[0]['base']) < .7 * c['size'] for c in chars):      # 別的字的上標、下標
            continue
        if max(c['size'] for c in g) > .92 * rail[k][3] and any(id(c) not in m and id(c) not in ids and max(a - c['x1'], c['x0'] - b) < 1.5 * c['size'] and min(abs(c['base'] - n['base']) for n in g) < .3 * c['size'] for c in chars):      # 上一行、下一行的字
            continue
        notes.setdefault(k, []).append((mid, a, inline([c for c in scripts([dict(c) for c in g], max(c['size'] for c in g)) if c['text']])))
        gone |= m
    face = [(bool(re.search('[←↔]', t)), bool(re.search('[→↔]', t))) for t in (''.join(c['text'] for c in r) for r in runs)]
    pair = {}                                                 # 上面一條往右、下面一條往左：可逆反應
    for a, (x0, x1, y, S) in enumerate(rail):
        for b, (u0, u1, v, _) in enumerate(rail):
            if face[a] == (False, True) and face[b] == (True, False) and abs(y - v) < .9 * S and min(x1, u1) - max(x0, u0) > .6 * min(x1 - x0, u1 - u0) and b not in pair.values():
                pair[a] = b
    for a, b in pair.items():
        up, low = (a, b) if rail[a][2] < rail[b][2] else (b, a)
        note = ['，'.join(t for m, _, t in sorted(notes.get(k, []), key=lambda n: n[1])) for k in (up, low)]
        first = min(runs[a] + runs[b], key=lambda c: c['x0'])
        first.update(text='⇄' + (f'({note[0]}／{note[1]})' if all(note) else f'({note[0] or note[1]})' if any(note) else ''), x0=min(rail[a][0], rail[b][0]), x1=max(rail[a][1], rail[b][1]), base=max(rail[a][2], rail[b][2]))
        first['top'] = first['base'] - .8 * first['size']; first['bottom'] = first['base'] + .2 * first['size']
        gone |= {id(c) for c in runs[a] + runs[b] if c is not first}
    for k, r in enumerate(runs):
        if k in pair or k in pair.values():
            continue
        left, right = face[k]
        up = [t for m, a, t in sorted(notes.get(k, []), key=lambda n: n[1]) if m < rail[k][2] - .25 * rail[k][3]]
        note = '，'.join([t for t in (' '.join(up), ' '.join(t for m, a, t in sorted(notes.get(k, []), key=lambda n: n[1]) if m >= rail[k][2] - .25 * rail[k][3])) if t])
        r[0].update(text=('←' if left else '─') + f'({note})' + ('→' if right else '─') if note else '↔' if left and right else '←' if left else '→', x0=rail[k][0], x1=rail[k][1])
        gone |= {id(c) for c in r[1:]}
    return [c for c in chars if id(c) not in gone]


def marks(chars, rings=()):
    """印在字母正上方的記號（θ̂、P̃、V̇）、疊在 ∫ 上面的圓圈（∮）：併進那個字；好幾段拼起來的 ⇌ 收成一個"""
    for m in [c for c in chars if c['text'] in ABOVE or c['text'] == '∮' and c.get('mark')]:
        mid, hit = (m['x0'] + m['x1']) / 2, None
        for c in chars:
            if c is m or not c['x0'] - .15 * c['size'] < mid < c['x1'] + .15 * c['size']:
                continue
            if c['text'] == '∫' and abs(c['base'] - m['base']) < 3 if m['text'] == '∮' else re.fullmatch('[A-Za-zΑ-ωϕϵ]\u0307?', c['text']) and -.1 <= (c['base'] - m['base']) / c['size'] <= .7:
                if not hit or abs(mid - (c['x0'] + c['x1']) / 2) < abs(mid - (hit['x0'] + hit['x1']) / 2):
                    hit = c
        if not hit and m.get('mark') and m['text'] in ABOVE:      # 蓋住好幾個字的大帽子：σ̂²；蓋在中文字上的不留
            hit = next((c for c in sorted(chars, key=lambda c: c['x0']) if c is not m and re.fullmatch('[A-Za-zΑ-ω]', c['text']) and m['x0'] - 1 < (c['x0'] + c['x1']) / 2 < m['x1'] + 1 and -.1 <= (c['base'] - m['base']) / c['size'] <= .9), None) or m
        if hit:
            if hit is not m:
                hit['text'] = '∮' if m['text'] == '∮' else hit['text'][0] + '\u0308' if m['text'] == '˙' and '\u0307' in hit['text'] else hit['text'] + ABOVE[m['text']]      # 兩個點：ÿ
                if m.get('sp'):
                    hit['sp'] = True
            m['text'] = ''
    long = sorted((c for c in chars if c['text'] == '⇌' and c.get('mark')), key=lambda c: c['x0'])
    for i, c in enumerate(long):
        if c['text']:
            for k in long[i + 1:]:
                if k['text'] and k['x0'] - c['x1'] < .5 * c['size'] and abs(k['base'] - c['base']) < .8 * c['size']:
                    c['x1'], k['text'] = max(c['x1'], k['x1']), ''
    for c in chars:                                           # 圓圈裡一個小 R：®
        if c['text'] in '○〇◯':
            k = next((k for k in chars if k['text'] == 'R' and k['size'] < .9 * c['size'] and c['x0'] - .3 * c['size'] < k['x0'] < c['x1'] + .2 * c['size'] and abs(k['base'] - c['base']) < .7 * c['size']), None)
            if k:
                c['text'], k['text'] = '®', ''
                if k.get('sp'):
                    c['sp'] = True
    small = sorted((c for c in chars if c['text'] in ('i', 'd', '.', 'I', 'D')), key=lambda c: c['x0'])
    for c in chars:                                           # 「～」上面的 i.i.d.（獨立同分配）：接在後面
        if c['text'] in '~～∼':
            g = [k for k in small if k['size'] < .85 * c['size'] and c['x0'] - 1.5 * c['size'] < k['x0'] < c['x1'] + 1.5 * c['size'] and .2 * c['size'] < c['base'] - k['base'] < 1.3 * c['size']]
            if re.fullmatch(r'i\.?i\.?d\.?', ''.join(k['text'] for k in g).lower()):
                for k in g:
                    k['text'] = ''
                c['text'] += '(i.i.d.)'
    for x, y in rings:
        for c in chars:
            if c['text'] == '∫' and c['x0'] - 1.5 < x < c['x1'] + 1.5 and .1 * c['size'] < c['base'] - y < .7 * c['size']:
                c['text'] = '∮'
    return [c for c in chars if c['text']]


def restore(chars, lines=(), roots=(), posts=(), slants=(), skews=(), rings=(), blanks=()):
    """一頁的字（text size x0 x1 top bottom base）、畫出來的橫線、根號、直線 → 上標、下標、分數、根號都放回原位的字"""
    raw = {f for f in (str(c.get('fontname')) for c in chars if RAW_SIGN.fullmatch(c['text'])) if 'Symbol' in f and 'Segoe' not in f}
    for i, c in enumerate(chars):
        f = str(c.get('fontname'))
        t = (SYMBOL if 'Symbol' in f else EXTRA if 'xtra' in f else EUCLID if 'EuclidMath' in f else {}).get(c['text'])
        t = RAW.get(c['text']) if t is None and f in raw else t
        if t is not None:
            twin = 'EuclidMath' in f and '\ue000' <= c['text'] <= '\uf8ff' and any(k['text'] == t and abs(k['base'] - c['base']) < 1 and abs(k['x0'] - c['x0']) < .5 * c['size'] for k in chars)
            chars[i] = dict(c, text='' if twin else t, mark='xtra' in f)      # 同一個符號疊著印兩次的，留一個
    chars = [c for c in chars if c['text']]
    arrows = [c for c in chars if c['text'] in ARROW and 'xtra' in str(c.get('fontname')) or c['text'] == '\u20d7']
    ids = {id(c) for c in arrows}
    chars = [c for c in chars if id(c) not in ids]
    if not chars:
        return chars
    chars = marks(chars, rings)
    for c in chars:
        if not .4 < (c['base'] - c['top']) / c['size'] < 1.2 and c.get('upright', True):      # Cambria Math 的外框高得離譜，會跑到下兩行去：照基線算
            c.update(top=c['base'] - .8 * c['size'], bottom=c['base'] + .2 * c['size'])
        c['top0'] = c['top']
    common = {}
    for c in chars:
        common[round(c['size'], 1)] = common.get(round(c['size'], 1), 0) + 1
    main = max(common, key=common.get)                        # 這一頁內文的字級
    chars = rails(chars)
    for x0, x1, y0, y1 in slants:                             # 畫成斜線的除號：1/2
        b = y1 - .2 * main
        tiny = [c for c in chars if c['size'] <= .88 * main and .55 * main < c['size'] and abs(c['base'] - y1 + .2 * main) < .25 * main and min(abs(x0 - c['x1']), abs(c['x0'] - x1)) < .25 * main and c['text'].isalnum()]
        if len(tiny) > 1 and tiny[0]['base'] == tiny[1]['base']:      # 上標裡的 1/2
            k = tiny[0]
            chars.append({'text': '/', 'size': k['size'], 'x0': x0, 'x1': x1, 'base': k['base'], 'top': k['top'], 'bottom': k['bottom'], 'upright': True})
            continue
        side = [min((abs(d(c)) for c in chars if abs(c['base'] - b) < .25 * main and c['size'] > .7 * main and re.match(r'[\w()]', c['text'])), default=99) for d in (lambda c: x0 - c['x1'], lambda c: c['x0'] - x1)]
        side[1] = min([side[1]] + [abs(r[0] - x1) for r in roots if r[3] < b < r[4] + .5 * main])      # 右邊是根號：S/√n
        if max(side) < .45 * main:
            chars.append({'text': '/', 'size': main, 'x0': x0, 'x1': x1, 'base': b, 'top': b - .8 * main, 'bottom': b + .2 * main, 'upright': True})
    roots = list(roots)
    for c in chars[:]:                                        # 根號是一個字，橫線另外畫
        if c['text'] in ('√', '\0') or '(cid:' in c['text']:
            k = next((k for k in lines if abs(k[0] - c['x1']) < 1.8 and k[1] - k[0] > 3 and (.5 if c['text'] == '√' else .75) * c['size'] < c['base'] - k[2] < 1.3 * c['size']), None)
            over = k and [n for n in chars if k[0] < (n['x0'] + n['x1']) / 2 < k[1]]
            if k and (c['text'] == '√' or not any(0 < k[2] - n['base'] < .6 * n['size'] for n in over)) and any(abs(n['base'] - c['base']) < .3 * c['size'] for n in over):
                last = next((n for n in over if n['text'] == '/' and n['x1'] > k[1] + .5), None)      # √2/2：斜線壓到一點點
                roots.append((c['x0'], k[0], last['x0'] - .2 if last else k[1], k[2], c['base']))
                chars.remove(c)
    chars, tall = brackets(chars, posts, lines, main)
    align(chars, tall, main)
    lines = overbars(chars, list(lines), roots, main)
    chars, hard = formulas(chars, lines, list(roots), main, blanks, posts, skews)
    live = {id(c) for c in chars}
    tall = [c for c in tall if id(c) in live]
    align(chars, tall, main)
    chars = enlarged(chars, main)
    chars = limits(chars, main)
    chars = scripts(chars, main)
    level(chars, main)
    chars = [c for c in chars if c['text']]
    chars, more = matrices(chars, [c for c in tall if len(c['text']) == 1], main)
    hard += more
    hard += [c for c in chars if '\0' in c['text'] or '(cid:' in c['text']]      # 字型沒寫是什麼字
    hard += arrows                                            # 向量的箭頭放不進文字
    for c in hard:
        live = c if any(k is c for k in chars) else min(chars, key=lambda k: abs(k['base'] - c['base']) + abs(k['x0'] - c.get('x0', k['x0'])) * .2)
        if HARD not in live['text']:
            live['text'] += HARD
    gaps = {}
    for a, z, b in blanks:
        gaps.setdefault(round(b), []).append(a)
    for c in chars:                                           # 上標、下標後面真的有空格：HCO₃⁻ 24
        if c.get('stick') == 1 and any(-.2 * main < a - c['x1'] < .35 * main for k in (-2, -1, 0, 1, 2) for a in gaps.get(round(c['base']) + k, ())):
            n = min((n for n in chars if n is not c and -.2 * main < n['x0'] - c['x1'] < main and abs(n['base'] - c['base']) < .3 * main), key=lambda n: n['x0'], default=None)
            if n and re.match(r'[\w(+＋=≡<>≤≥→⇌-]', n['text']):
                c['sp'] = True
    body = [c for c in chars if c['size'] > .92 * main and 'top0' in c]
    for c in chars:
        if c['size'] <= .92 * main and not c.get('stick') and 'top0' in c and not any(abs(k['base'] - c['base']) <= 2 for k in body if abs(k['x0'] - c['x1']) < main or abs(c['x0'] - k['x1']) < main):
            k = min((k for k in body if abs(k['top0'] - c['top0']) <= 4), key=lambda k: max(k['x0'] - c['x1'], c['x0'] - k['x1'], 0), default=None)
            if k and max(k['x0'] - c['x1'], c['x0'] - k['x1'], 0) < 6 * main:      # 沒接上的小字（短文裡的 ①②）：照外框的高度排
                c['base'] = k['base']
    for c in chars:                                           # 每種字型的外框高度不一樣：照基線算，同一行的字才會排在一起
        if c.get('upright', True):
            c['top'] = c['base'] - .8 * main
    return chars


def drawing(pg):
    """這一頁畫的橫線、根號、直線、斜線、斜的分數線、小圓圈。根號是「一勾＋一條線」：勾和線可能是同一筆，也可能分開畫"""
    lines, roots, posts, slants, skews = [], [], [], [], []
    for o in pg.lines + pg.rects + pg.curves:
        if o['bottom'] - o['top'] < 2 and o['x1'] - o['x0'] > 2.5:
            k = (round(o['x0'], 1), round(o['x1'], 1), round((o['top'] + o['bottom']) / 2, 1))
            if not any(abs(k[0] - n[0]) < 2 and abs(k[1] - n[1]) < 2 and abs(k[2] - n[2]) < 1.2 for n in lines):      # 同一條線畫兩次
                lines.append(k)
        elif o['x1'] - o['x0'] < 1.3 and 6 <= o['bottom'] - o['top'] <= 90:
            posts.append((round((o['x0'] + o['x1']) / 2, 1), round(o['top'], 1), round(o['bottom'], 1)))
    small = [(o, (o['x0'] + o['x1']) / 2, (o['top'] + o['bottom']) / 2) for o in pg.curves if len(o.get('pts') or []) in (3, 4, 5, 6) and 1.5 < o['x1'] - o['x0'] < 13 and 1.5 < o['bottom'] - o['top'] < 13]
    rings = [(a, b) for o, a, b in small if not o.get('fill') and len(o['pts']) > 4 and abs(o['pts'][0][0] - o['pts'][-1][0]) + abs(o['pts'][0][1] - o['pts'][-1][1]) < .5 and 3 < o['x1'] - o['x0'] < 9 and abs(o['x1'] - o['x0'] - o['bottom'] + o['top']) < 2.5]      # 疊在 ∫ 上面的圓圈：∮
    tips = [(a, b) for o, a, b in small if (a, b) not in rings]
    lines = [k for k in lines if not any(abs(b - k[2]) < 1.6 and min(abs(a - k[0]), abs(a - k[1])) < 7 for a, b in tips)]      # 反應式的箭頭：線的一頭有三角形
    for o in pg.lines + pg.curves:
        p = o.get('pts') or []
        if not 2 <= len(p) <= 5 or o.get('fill') and not o.get('stroke', True) or o['bottom'] - o['top'] < 4:
            continue
        if len(p) >= 3 and abs(p[-1][1] - p[-2][1]) < 1 and p[-1][0] > p[-2][0] > p[-3][0] and p[-3][1] - p[-2][1] > 4:      # 最後一段就是上面那條線
            roots.append((p[0][0] - (0 if len(p) > 3 else 3), p[-2][0], p[-1][0], p[-1][1], p[-3][1]))
            continue
        a, b = p[-2], p[-1]
        if a[0] > b[0]:
            a, b = b, a
        if a[1] - b[1] > 4 and 0 < b[0] - a[0] < .6 * (a[1] - b[1]):      # 往右上的一筆，尾巴接著一條橫線
            k = next((n for n in lines if abs(n[0] - b[0]) < 1.6 and abs(n[2] - b[1]) < 1.6), None)
            if k:
                roots.append((min(q[0] for q in p) - (0 if len(p) > 2 else 4), k[0], k[1], k[2], a[1]))
            elif len(p) == 2 and a[1] - b[1] < 24 and b[0] - a[0] > 2:
                slants.append((a[0], b[0], b[1], a[1]))
        if len(p) == 2 and 12 <= a[1] - b[1] < 30 and .5 * (a[1] - b[1]) < b[0] - a[0] < .95 * (a[1] - b[1]):
            skews.append((a[0], b[0], b[1], a[1]))            # 斜的分數線
    return lines, roots, posts, slants, skews, rings
