#!/usr/bin/env python3
"""
把考選部「考畢試題」PDF（試題＋測驗式試題標準答案）轉成題庫 JSON。

用法：python3 parse_exam.py 試題.pdf 答案.pdf laws/index.json 輸出.json
需要：poppler 的 pdftotext（Ubuntu: apt install poppler-utils）

輸出：
{ year, exam, subject, code, title,
  essays: [{no, text, score, refs}],
  mcq:    [{no, q, opts:[A,B,C,D], ans, refs}] }
refs = 題目中出現的法條，例如 {"q":"行政程序法102", "law":"行政程序法", "art":"102"}
"""
import json, os, re, subprocess, sys, unicodedata

import pdf_layout as layout
from pdf_layout import BAR, ROW
from pdf_math import HARD, SCRIPT, drawing, restore

# 解析程式版本：改版後，先前解析失敗的試卷會自動重試
PARSER_VERSION = 11         # 11：申論題裡列出 A. B. C. 的項目不再當成選擇題；8：加上試題／答案檔交叉比對；9：答案檔科目被截斷或黏著類科名稱時也能配對（只重試先前失敗的）；10：題目後面附的參考法條不再被切成另一題
ESSAY_FIX = 1               # 申論題切題改版時加 1：已上架、而且可能受影響的申論試卷會重新解析
REFS_VERSION = 3            # 法條辨識改版時加 1：已上架的試卷會用存好的文字重新辨識（不用重新下載）

SUB_MARKS = {'\ue129': '①', '\ue12a': '②', '\ue12b': '③', '\ue12c': '④', '\ue12d': '⑤', '\ue12e': '⑥', '\ue12f': '⑦', '\ue130': '⑧', '\ue131': '⑨', '\ue132': '⑩',
             '\ue133': '⑪', '\ue134': '⑫', '\ue135': '⑬', '\ue136': '⑭', '\ue137': '⑮'}   # 子題、注意事項的圈號

EUDC = {chr(0xe000 + i): chr(0x2460 + i) for i in range(20)}            # 自造字的 ①～⑳
# 考選部的自造字（罕用字、甲乙丙丁、箭頭）：照考卷上印的樣子一個一個認的。空的是不印東西的控制字
GAIJI = dict(zip(''.join(map(chr, (
    0xe2c6, 0xe2c9, 0xef46, 0xe2f7, 0xea1b, 0xe2cc, 0xe2e6, 0xe2c8, 0xe2ce, 0xe2fd, 0xe2f8, 0xeb81, 0xeb74, 0xf5b5, 0xe2e2, 0xe947, 0xeed8, 0xe2c7, 0xeec8, 0xeb54,
    0xe2d8, 0xea86, 0xe4cf, 0xe2e0, 0xeed7, 0xe2fe, 0xe2d9, 0xef08, 0xea2e, 0xe306, 0xeecc, 0xe377, 0xe724, 0xefc5, 0xea99, 0xe9a1, 0xe2bb, 0xe875, 0xea2c, 0xe9af,
    0xea62, 0xe968, 0xef0a, 0xe957, 0xe2e4, 0xef07, 0xeecf, 0xe2f1, 0xe2fa, 0xeb8a, 0xeb79, 0xeab1, 0xe2eb, 0xeb04, 0xe4ba, 0xef9d, 0xefc9, 0xefa0, 0xf5db, 0xe3bf,
    0xef84, 0xf616, 0xe511, 0xeecd, 0xe4b6, 0xeec1, 0xe2b9, 0xefb0, 0xe9b4, 0xeee7, 0xf0e0, 0xf0cd, 0xf044, 0xf0c1, 0xf0c2, 0xf0c7, 0xf06c, 0xf09f, 0x89, 0x84))),
    '酶鈎鈎脇国疱苷腭嵴髎牀迹効若骶瘻鞕贗㾦眦峯脲銹吡㿉衂骺䪼叙𩩲㿗陞彙㿌蟎蒽醌凃癯縧堦俥窰皋腈憹痹尫麯疎妬郄稉祕冗鼈寘䯒廣涵䐢滇縝椶隙皶㿠䘌硓𧿹→×⇆ℑℜ＋●•‰„'))
GAIJI.update({chr(0xe1c0 + i): f'({c})' for i, c in enumerate('甲乙丙丁')}, **{chr(0xe1c6 + i): f'({c})' for i, c in enumerate('甲乙丙丁')},
             **{chr(0xe18c + i): f'({c})' for i, c in enumerate('ABCDE')}, **{chr(0xe1a6 + i): f'({c})' for i, c in enumerate('abcdefgh')},
             **{chr(0xe0c6 + i): f'{i + 1}.' for i in range(20)}, **{chr(0xe063 + i): chr(0x2474 + i) for i in range(12)}, **{'\ue929': '裡', '\ueb61': '熵', '\ue489': '𦬸', '\uf096': '·', '\uf09e': '·'},
             **dict.fromkeys('\uf082\uf8f8\uf6b1\uf020\uf87d\x81\x8d\x8e\x8f', ''))
OPT_MARKS = {'': 'A', '': 'B', '': 'C', '': 'D', '': 'E'}
CN = {'零': 0, '〇': 0, '一': 1, '二': 2, '兩': 2, '三': 3, '四': 4, '五': 5, '六': 6, '七': 7, '八': 8, '九': 9}


def cn2num(s):
    if s.isdigit():
        return int(s)
    sec = num = 0
    for ch in s:
        if ch in CN:
            num = CN[ch]
        elif ch == '十':
            sec += (num or 1) * 10; num = 0
        elif ch == '百':
            sec += (num or 1) * 100; num = 0
        elif ch == '千':
            sec += (num or 1) * 1000; num = 0
    return sec + num


def pdftext(path, layout=False):
    args = ['pdftotext'] + (['-layout'] if layout else []) + [path, '-']
    return subprocess.run(args, capture_output=True, check=True).stdout.decode('utf-8')


def _west(c):
    """西文字：半形字、帶符號的拉丁字母、俄文字母、彎引號"""
    return c.isascii() or '\u00c0' <= c <= '\u024f' or '\u0400' <= c <= '\u052f' or '\u1e00' <= c <= '\u1eff' or c in '“”‘’…–«»'


# 看起來一樣、電腦當成不同字的：相容字（U+F95A 的讀）、部首（⽤、⻑）
SAME = {a: n for a in (*range(0xf900, 0xfb00), *range(0x2f00, 0x2fe0), *range(0x2e80, 0x2f00)) for n in [unicodedata.normalize('NFKC', chr(a))] if len(n) == 1 and n != chr(a)}
SAME.update({0x2ec4: '西', 0x2ed1: '長', 0x2ea0: '民', 0x2ed8: '青', 0x2edd: '食', 0x2ee4: '鬼', 0x2ec6: '角', 0x2ec1: '虎'})


def cjk(t):
    """PDF 裡有些字看起來一樣、編碼不同：轉回一般字，不然搜尋和法條比對會漏掉"""
    return t.translate(SAME)


def need_space(a, b):
    """PDF 換行的兩段接起來時，中間要不要補空格：中文不用；兩邊都是西文字就要，不然會變成 studyin、theCustoms"""
    if not a or not b or a[-1].isspace() or b[0].isspace() or not (_west(a[-1]) and _west(b[0])):
        return False
    if a[-1] in '-—–/([{“‘«' or b[0] in ',.;:!?)]}%”»':       # 行尾是連字號（同一個字）、行首是標點
        return False
    return not re.search(r'(?:https?://|www\.)\S*$', a[-200:])   # 網址換行


def in_table(a, b):
    """a 的最後一行、或 b 是表格的一列：中間要換行"""
    return b.startswith(ROW) or a.rsplit('\n', 1)[-1].startswith(ROW)


def glue(a, b):
    if a and in_table(a, b):
        return a + '\n' + b
    return a + (' ' if need_space(a, b) else '') + b


KEEP_NL = r'(?![「①②③④⑤⑥]|[（(][一二三四五六七八九十]+[）)])'   # 子題、引文前面的換行要留著


def unwrap(t):
    """申論題：把 PDF 的換行接回去"""
    return re.sub(r'\n+' + KEEP_NL, lambda m: ' ' if need_space(t[max(0, m.start() - 200):m.start()], t[m.end():m.end() + 1]) else '', t)


def tidy_en(t):
    """英文裡的彎引號在 PDF 是全形字，看起來有空，實際上沒有空格：the word“fire”means、students’ability"""
    t = cjk(t)
    if 'ㄧ' in t and not re.search('[\u3105-\u3126\u3128\u3129ˊˇˋ˙]|注音|韻母|聲母|[母子介元輔]音|發音|國語|語音|音標|構音|音節', t):
        t = re.sub('(?<=[\u4e00-\u9fff])ㄧ(?=[\u4e00-\u9fff])', '一', t)      # 用注音的ㄧ打的「一」
    t = re.sub(r'(?<=[A-Za-z,;:])(?=“[A-Za-z])', ' ', t)
    t = re.sub(r'(?<=[A-Za-z,.?!]”)(?=[A-Za-z])', ' ', t)
    return re.sub(r'\b([A-Za-z]{2,}s’)(?=[A-Za-z]{3,})', r'\1 ', t)


def strip_page_headers(text):
    """移除每頁上方重複的「代號：…／頁次：…」區塊。"""
    out, skipping = [], False
    lines = text.split('\n')
    for i, ln in enumerate(lines):
        s = ln.strip()
        if re.match(r'^代號：[\d\-、]+$', s) and not skipping and \
                any(l.strip().startswith('頁次：') for l in lines[i + 1:i + 10]):
            skipping = True
            continue
        if skipping:
            if s.startswith('頁次：'):
                skipping = False
            continue
        out.append(ln)
    return '\n'.join(out)


def parse_questions(path, essay_only=False):
    raw = pdftext(path)
    head = re.sub(r'[ \u3000]', '', raw[:1500])
    meta = {}
    m = re.search(r'(\d{2,3})年(.+?)試題', head)
    if m:
        meta['year'] = int(m.group(1)); meta['title'] = m.group(1) + '年' + m.group(2)
    m = re.search(r'科\s*目(?:名稱)?：\s*(\S+)', head)
    if m:
        meta['subject'] = m.group(1)
    m = re.search(r'代號：(\d{3,5})(?!\d)', head)
    if m:
        meta['code'] = m.group(1)
    # 試題上出現的所有代號（頁首的類科代號、測驗部分的試題代號），用來跟答案檔交叉比對
    meta['codes'] = sorted({c for m in re.finditer(r'代\s*號\s*[:：]\s*((?:\d[\d\s\-、,，]*\n?)+)', unicodedata.normalize('NFKC', raw))
                            for c in re.findall(r'\d{4,5}', m.group(1))})
    text = strip_page_headers(raw.replace('\f', '\n'))

    essays, mcq = [], []
    i_mcq = re.search(r'(?:[乙丙丁]|[二三四])、\s*測驗(?:題)?(?:部分)?\s*[：:（(\n]', text)
    i_essay = re.search(r'(?:[甲乙]|[一二])、\s*(?:申論|作文|公文|翻譯)(?:題)?(?:部分)?\s*[：:（(\n]', text)
    end = i_mcq.start() if i_mcq else len(text)
    # 「甲、作文與公文部分」：大標題寫了兩種題型，上面那行會跳過它，把「一、作文：（60 分）」當成大標題，第一題就不見了
    big = re.search(r'甲、(?!\s*測驗)[^\n：:（(]{2,14}部分\s*[：:（(\n]', text[:end])
    if big and (not i_essay or big.start() < i_essay.start()):
        i_essay = big
    start = i_essay.end() if i_essay else 0
    if i_essay and i_essay.group().startswith('一') and re.search(r'\n\s*二、', text[start:end]):
        start = i_essay.start()                    # 沒有大標題，「一、作文」自己就是第一題
    essay_txt = text[start:end] if i_essay else ''
    mcq_txt = text[i_mcq.end():] if i_mcq else ''
    if not i_essay and not i_mcq:          # 純測驗或純申論的試卷
        # 官方清單說是申論題、也真的有「一、」和配分：題目裡列出 A. B. C. 或 (A)(B)(C) 的項目，不是選擇題的選項
        if essay_only and re.search(r'(?m)^\s*一、', text) and re.search(r'[（(]\s*\d+\s*分\s*[）)]', text):
            essay_txt = text
        elif any(c in text for c in OPT_MARKS) or len(re.findall(r'(?m)^\s*[A-D][.．]', text)) >= 8 \
                or (re.search(r'選擇題', head) and not re.search(r'(?m)^\s*一、', text)):
            mcq_txt = text
        else:
            essay_txt = text

    # 申論題：「一、」「二、」開頭
    if essay_txt:
        essay_txt = essay_txt.translate(str.maketrans(SUB_MARKS))
        parts = re.split(r'\n(?=[一二三四五六七八九十]+、)', '\n' + essay_txt)
        pre = strip_notices(parts[0]) if parts else ''
        by_heading = False
        for p in parts:
            m = re.match(r'([一二三四五六七八九十]+)、(.*)', p.strip(), re.S)
            if not m:
                continue
            body = unwrap(m.group(2)).strip()
            sm = re.search(r'（(\d+)\s*分）\s*$', body)
            essays.append({'no': cn2num(m.group(1)), 'text': body, 'score': int(sm.group(1)) if sm else None, '_mk': m.group(1)})
        by_heading = bool(essays)
        essays = merge_appendix(essays)
        if not essays:
            parts = re.split(r'\n(?=\d{1,2}[.．])', '\n' + strip_notices(essay_txt))
            for p in parts:
                m = re.match(r'(\d{1,2})[.．](.*)', p.strip(), re.S)
                if not m:
                    continue
                body = unwrap(m.group(2)).strip()
                sm = re.search(r'（(\d+)\s*分）\s*$', body)
                essays.append({'no': int(m.group(1)), 'text': body, 'score': int(sm.group(1)) if sm else None})
            if not all(e['score'] for e in essays):
                essays = []
        if not essays:
            essays = split_essays_by_score(essay_txt)
        if not essays and i_essay:
            body = strip_notices(essay_txt)
            if len(body) > 20:
                hm = re.search(r'[（(](\d+)\s*分[）)]', text[i_essay.start():i_essay.start() + 40])
                essays = [{'no': 1, 'text': unwrap(body), 'score': int(hm.group(1)) if hm else None}]
        if by_heading and len(pre) > 60:          # 多題共用的引文（作文題常見）
            essays[0]['passage'] = re.sub(r'\n', '', unwrap(pre))

    # 測驗題：用每個字的座標重組成行（不同試卷的文字順序不一定可靠）
    if mcq_txt:
        cm = re.search(r'代\s*號：\s*(\d+)\s*\n', mcq_txt)
        if cm and not meta.get('code'):
            meta['code'] = cm.group(1)
        elif cm and i_mcq:
            meta['code'] = cm.group(1)
        mcq = parse_mcq_by_position(path, has_essay=bool(i_essay))
    for e in essays:                               # 配分：子題分數加總
        sc = [int(x) for x in re.findall(r'[（(](\d+)\s*分[）)]', e['text'])]
        tot = re.search(r'[（(][^（()）]*共\s*(\d+)\s*分\s*[）)]', e['text'])
        if len(sc) > 1:
            e['score'] = sum(sc) if sum(sc) <= 100 else sc[-1]     # 考績「乙等（79 分）」這種不是配分
        elif not sc and not e.get('score') and tot:  # 「每小題 10 分，共 30 分」
            e['score'] = int(tot.group(1))
        elif len(sc) == 1 and not e.get('score'):    # 配分在題目中間（後面還接著參考法條）
            e['score'] = sc[0]
        if re.search(r'(?<![（(\d])\d+\s*分[）)]', e['text']):   # 子題文字是圖片，只剩「15 分）」
            e['broken'] = True
    meta['essays'] = reread_essays(path, essays, bool(mcq)) if essays else essays
    meta['mcq'] = mcq
    return meta


HAS_SCORE = re.compile(r'[（(]\s*(?:(?:每\s*[小子]?\s*題|各|共|合計)[^（()）]{0,25}?)?\d+\s*分\s*[）)]')     # （25 分）、（每小題 5 分，共 25 分）
ASKS = re.compile(r'[？?]|試問|試述|試說明|試分析|試論|試就|請(?:問|說明|分析|論|回答|附理由|就|依)')


def reread_essays(path, essays, mixed=False):
    """申論題照字印的位置重讀一次：算式的符號、上下標、表格放回原位，換頁的頁首、頁尾不混進題目。切得沒有比較好、或讀的時候出錯，就用原本的"""
    try:
        import pdfplumber
        import essay_layout as EL
        fix_circled()
        with pdfplumber.open(path) as pdf:
            pages = [page_data(pg) for pg in pdf.pages]
        got = EL.questions(pages, rows_of(pages, False, []), glue, tidy_en, str.maketrans({**SUB_MARKS, **GAIJI, **EUDC}), mixed)
        if got and EL.choose(essays, got[1]):
            return [{**e, **({'_mk': next((o['_mk'] for o in essays if o['no'] == e['no'] and '_mk' in o), EL.numeral(e['no']))} if any('_mk' in o for o in essays) else {})} for e in EL.build(essays, *got, tidy_en)]
    except Exception as e:                                    # 沒裝 pdfplumber、檔案怪怪的：不影響原本的結果
        print('申論重讀失敗，用原本的文字：', os.path.basename(str(path)), repr(e)[:120])
    return essays


def merge_appendix(essays):
    """司律二試等試卷，題目後面常附「參考法條」，條文裡的「一、二、」會被誤當成新的一題。
    有配分的才是題目；沒有配分、又接在題目後面的，是附錄條文的一部分，接回上一題。"""
    if essays and any(HAS_SCORE.search(e['text']) for e in essays) and not all(HAS_SCORE.search(e['text']) for e in essays):
        out = []
        for e in essays:
            if out and not HAS_SCORE.search(e['text']) and not ASKS.search(e['text']):   # 沒配分、也沒在問問題 → 附錄條文
                out[-1]['text'] += '\n' + e['_mk'] + '、' + e['text']
                out[-1]['appx'] = True
            else:
                out.append(e)
        if not HAS_SCORE.search(out[0]['text']):   # 題號是圖片、只抓到附錄條文的「一、二、」：放棄用題號切，改用配分切
            return []
        essays = out
    for e in essays:
        e.pop('_mk', None)
    return essays


def strip_notices(txt):
    """去掉開頭的考試資訊、注意事項。"""
    cut = 0
    for kw in ('應使用本國文字作答', '不予計分', '禁止使用電子計算器', '座號', '橫式作答', '姓名或座號', '作答內容'):
        for m in re.finditer(re.escape(kw), txt[:2500]):
            cut = max(cut, txt.find('\n', m.end()) + 1)
    return txt[cut:].strip()


def split_essays_by_score(txt):
    """題號是圖片、文字裡沒有「一、」的試卷：以每題結尾的「（25 分）」切開；①② 子題併回上一題。"""
    # 去掉開頭的考試資訊與注意事項
    body = strip_notices(txt)
    parts = re.split(r'(?<=分）)\s*\n', body)
    essays = []
    for part in parts:
        part = part.strip()
        if not part or not re.search(r'分）$', part):
            continue
        text = unwrap(part).strip()
        if essays and re.match(r'^[①②③④⑤⑥]|^[（(][一二三四五六七八九十]+[）)]', text):
            essays[-1]['text'] += '\n' + text
            sm = re.search(r'（(\d+)\s*分）$', text)
            if sm and essays[-1]['score']:
                essays[-1]['score'] += int(sm.group(1))
            continue
        sm = re.search(r'（(\d+)\s*分）$', text)
        essays.append({'no': len(essays) + 1, 'text': text, 'score': int(sm.group(1)) if sm else None})
    return essays


ALONE = re.compile(r'^(?:\d{1,3}[.．]?|[A-E][.．]|[' + ''.join(OPT_MARKS) + ']+)$')


def merge_marks(rows):
    """rows：同一頁的 [[top, [字, …]], …]。題號或選項代號單獨成一行、旁邊的文字只差幾點（字型不同，基線沒對齊）時，
    其實是同一行：併回去再依左右排序，題目、選項才不會跑到別題去。
    選項是分數的（代號在分數線的高度，上下都有字）不併，不然只會接到分子或分母。"""
    order = lambda cs: sorted(cs, key=lambda c: c['x0'])
    text = lambda r: ''.join(c['text'] for c in order(r[1]))
    left = lambda r: min(c['x0'] for c in r[1])
    out = []
    for i, r in enumerate(rows):
        t = text(r)
        if ALONE.match(t):
            side = [k for k in out[-1:] + rows[i + 1:i + 2] if abs(k[0] - r[0]) < 13 and not ALONE.match(text(k))]
            near = [k for k in side if abs(k[0] - r[0]) < 8]
            beside = [k for k in side if any(-1 <= c['x0'] - max(min(m['x1'], m['x0'] + 13) for m in r[1]) < 16 for c in k[1])]
            if t in OPT_MARKS and len(beside) == 1 and abs(beside[0][0] - r[0]) < 11 and not any(c['text'] in OPT_MARKS for c in beside[0][1]):
                near = beside                                 # 只有一個代號，右邊緊接著算式
            elif t[0].isdigit():                              # 題號：在最左邊，文字在它右邊
                near = [k for k in near if left(r) < 80 and left(k) > left(r) + 5]
            elif len(side) != 1 or re.search('[' + ''.join(OPT_MARKS) + ']{2}|[' + ''.join(OPT_MARKS) + ']$', ''.join(c['text'] for c in order(r[1] + side[0][1]))):
                near = []                                     # 上下都有字，或併起來有代號後面是空的
            if near:
                min(near, key=lambda k: abs(k[0] - r[0]))[1].extend(r[1])
                continue
        out.append(r)
    return out


def _word(c):
    """單字之間會空一格的文字：西文、帶符號的拉丁字母、希臘和俄文字母，還有夾在裡面的標點"""
    return c.isascii() or c in '“”‘’…–—«»¿¡€' or c in SCRIPT or c.isalpha() and ('\u00c0' <= c <= '\u024f' or '\u0370' <= c <= '\u052f' or '\u1e00' <= c <= '\u1eff')


def _thai(c):
    return '\u0e01' <= c <= '\u0e5b' or '\uf700' <= c <= '\uf71a'


def _hangul(c):
    return '\uac00' <= c <= '\ud7a3' or '\u3131' <= c <= '\u318e'


THAI_MARK = re.compile('[\u0e31\u0e34-\u0e3a\u0e47-\u0e4e\uf701-\uf70e\uf710-\uf71a]')     # 泰文疊在子音上下的母音、聲調


# 舊的泰文字型把移了位置的聲調、母音放在自訂字碼：換回標準泰文
THAI_PUA = dict(zip(range(0xf700, 0xf71b), '\u0e10\u0e34\u0e35\u0e36\u0e37\u0e48\u0e49\u0e4a\u0e4b\u0e4c\u0e48\u0e49\u0e4a\u0e4b\u0e4c\u0e0d\u0e31\u0e4d\u0e47\u0e48\u0e49\u0e4a\u0e4b\u0e4c\u0e38\u0e39\u0e3a'))


def thai(t):
    if not re.search('[\u0e01-\u0e5b]', t):
        return t
    t = t.translate(THAI_PUA)
    return re.sub('\u0e4d([\u0e48-\u0e4b]?)\u0e32', '\\1\u0e33', re.sub('([\u0e48-\u0e4b])\u0e4d\u0e32', '\\1\u0e33', t))      # ํ＋า 是同一個字 ำ


def _glyphs():
    """檔案沒寫是什麼字、只有字型裡的編號：{字型: {編號: (字, 上緣, 下緣)}}。上下緣是放大的括號實際的高度（字級的倍數，從基線算）"""
    m, az = {}, 'abcdefghijklmnopqrstuvwxyz'
    for a, t in ((1775, az.upper() + az), (1827, az.upper() + az), (2009, 'αβγδεζηθικλμνξοπρσςτυφχψω∂ϵ'), (2036, 'ϑϰϕϱϖ'), (2183, az), (2235, 'αβγδεζηθικλμνξοπρσςτυφχψω'), (2288, 'V'), (2745, 'αβγδεζηθικλμνξοπρσςτυφχψω'),
                 (4, az.upper()), (131, az), (882, '0123456789'), (3159, az), (3250, az.upper() + az), (2778, '1'), (2868, '0123456789+−='), (2885, az.upper() + az), (2937, 'ΑΒΓ'), (2976, 'π'), (2998, '∞'),
                 (3002, az.upper() + az), (3080, 'αβγδεζηθικλμνξοπρσςτυφχψω∂'), (3116, '0123456789+−='), (3338, 'λ'), (4593, '′'), (1741, '⎡⎢⎣⎤⎥⎦⎧⎨⎩⎪'), (3397, '+−±×'), (3404, '='), (3408, '>'), (3505, '∫'), (4662, '˙')):
        m.update((a + i, (c,)) for i, c in enumerate(t))
    m.update(dict.fromkeys((3364, 3365), ('¯',)), **{})
    m.update(dict.fromkeys((3548, 3549, 3552, 3553, 3554, 3555, 4632), ('ˆ',)))
    m.update(dict.fromkeys((1318, 3377, 4652), ('\u20d7',)))      # 蓋在字母上的向量箭頭
    for t, a in (('[', 3427), (']', 3431), ('(', 3435), (')', 3439)):
        for i, (u, d) in enumerate(((.88, .32), (1.26, .71), (1.75, 1.2), (2.41, 1.84))):
            m[a + i] = (t, u, d)
    m.update({k: (v,) for k, v in {481: ',', 484: '.', 512: '/', 521: '·', 573: 'α', 574: 'β', 580: 'η', 581: 'θ', 586: 'μ', 588: 'ξ', 592: 'σ', 596: 'φ', 600: 'ω', 817: '~', 932: '/', 936: '%', 942: '·', 953: '°', 954: 'ℓ', 955: '∞',
                                   958: '√', 959: 'Δ', 963: '∑', 1372: '→', 1500: '°', 1517: '∬', 1553: '≒', 2298: 'h', 2302: 'm', 2308: 't', 2312: 'x', 3409: '≤', 3410: '≥', 3495: '√', 3544: '\u030c', 4663: '\u0308'}.items()})
    m.update({3415: ('/',), 3416: ('/',), 3420: ('{', 1.26, .71), 3421: ('{', 1.75, 1.2), 3459: ('⌈',), 3463: ('⌉',), 3493: ('√',), 3533: ('∑',), 3627: ('|',), 4666: ('(',), 4667: (')',), 4670: ('[',), 4671: (']',),
              4672: ('(', 1.1, .54), 4673: (')', 1.1, .54), 4674: ('[', 1.1, .54), 4675: (']', 1.1, .54), 4676: ('{', 1.1, .54), 4677: ('}', 1.1, .54), 4678: ('(', 1.56, .99), 4679: (')', 1.56, .99), 4684: ('(', 2.12, 1.58), 4685: (')', 2.12, 1.58),
              4686: ('[', 2.12, 1.55), 4687: (']', 2.12, 1.55), 4688: ('{', 2.13, 1.56)})
    one = lambda d: {k: (v,) for k, v in d.items()}
    tone = one({201 + i: chr(0xe48 + i) for i in range(5)})       # 移了位置的泰文聲調
    return {'CambriaMath': m, 'Cambria': one({1284: 'ϕ', 1671: '⋈', 1672: '⋉', 3409: '≤'}), 'FreesiaUPC': tone, 'FreesiaUPCBold': tone, 'FreesiaUPC,Bold': tone, 'AngsanaNew': tone,
            'Wingdings-Regular': one({198: '→', 131: '▪', 57: '✓', 47: '☹', 82: '↕', 120: '·', 122: '●', 197: '←', 206: '→', **{99 + i: chr(0x2460 + i) for i in range(10)}, **{110 + i: chr(0x2776 + i) for i in range(10)}}),
            'Wingdings': one({198: '→', 122: '●', 132: '■', 82: '↕', 138: '◆', 190: '➢', 197: '←'}), 'Wingdings2': one({53: '☑', 133: '□', 175: '×'}),
            'Wingdings3': one({39: '⇆', 168: '→', 82: '↕', 5: '→', 85: '△', 108: '→', 128: '→', 132: '→'}), 'MTExtra': one({34: '⋯', 35: '⋮', 68: '°', 71: '\u20d7', 72: '\u20d7'}), 'MT-Extra': one({0: '·'}),
            'Symbol': one({176: '°', 190: '⎯', 209: '∇', 215: '·'}), 'MingLiU': one({0: '□', 1: ' '}), 'PMingLiU-ExtB': one({183: '′', 9770: '彙', 19490: '𤩝', 27414: '臼', 30659: '衡', 34098: '轉'}),
            'Gulim': one(dict(zip((                           # 韓文字型印的漢字
                          32633, 32646, 32650, 32651, 32661, 32678, 32683, 32707, 32708, 32736, 32737, 32746, 32923, 33178, 33203, 33610, 33704, 33752, 33885, 33906,
                          33952, 33959, 34465, 34478, 34499, 34505, 34541, 34543, 34549, 34564, 34581, 34608, 34615, 34619, 34627, 34631, 34648, 34690, 34726, 34804,
                          34814, 34820, 34827, 35013, 35022, 35041, 35042, 35049, 35062, 35065, 35130, 35133, 35147, 35180, 35199, 35204, 35206, 35281, 35702, 35868,
                          35939, 36133, 36167, 36296, 36317, 36426, 36427, 36495), '螺卵爛蘭濫來冷路露淚漏肋讀率異便復不數參塞省若兩良量勵女濾力年練連列說念令例惡了尿料療流留類六倫律率理痢離鱗臨立粒狀識刺切度糖暴輻行降見'))),
            'X7C509CC1': one({368: '×', 863: '日', 3121: '貨', 4826: '銷', 8083: '祛'}), 'Helvetica': one({31: ' '})}


GLYPHS = _glyphs()
# 符號字型讀出來是自訂字碼（U+F000 起）：{字型: {字碼: 字}}
DINGBATS = {'Wingdings': {**{chr(0xf080 + i): '⓪①②③④⑤⑥⑦⑧⑨⑩'[i] for i in range(11)}, **{chr(0xf08b + i): '⓿❶❷❸❹❺❻❼❽❾❿'[i] for i in range(11)}, '\uf0a4': '⊙', '\uf0a7': '▪', '\uf0a8': '□', '\uf0d8': '➢', '\uf0df': '←', '\uf0e0': '→', '\uf0f0': '⇨', '\uf0fc': '✓'},
            'Wingdings2': {'\uf050': '✓', '\uf052': '☑', '\uf098': '●', '\uf09a': '○', '\uf0a3': '□', '\uf0ce': '×', '\uf0dd': '＊'}, 'Wingdings3': {'\uf022': '→', '\uf072': '△'}}


# Times New Roman 字型裡的編號：英文字母、標點是 ASCII 碼減 29；越南文字母從 1188 開始照順序排
TIMES = {**{i: chr(i + 29) for i in range(4, 98)}, **{1188 + i: chr(0x1ea0 + i) for i in range(90)},
         **dict(zip((105, 106, 107, 109, 112, 114, 116, 117, 121, 122, 123, 126, 131, 148, 200, 238, 255, 259, 264, 304, 305, 306, 458, 525, 533, 537, 540, 541, 545, 550, 1131, 1133), 'áàâãéêíìóòôú°≤Á×đăĐεστũΩβθλμρωơư'))}


def fix_circled():
    """細明體、新細明體的 ①～⑩、Batang 的韓文字：有些檔案寫錯對照表，①②③④ 讀出來全是同一個字。字型裡的編號是固定的，照編號更正。
    對照表寫成 0 的字（泰文聲調）等於沒寫：留下編號，read_chars 再查 GLYPHS"""
    from pdfminer.cmapdb import CMapDB
    from pdfminer.pdfdevice import PDFTextDevice
    from pdfminer.pdffont import PDFCIDFont, PDFUnicodeNotDefined
    from pdfminer.utils import translate_matrix
    real, table = PDFCIDFont.to_unichr, PDFCIDFont.get_cmap_from_spec
    if hasattr(real, 'circled'):
        return

    def get_cmap_from_spec(self, spec, strict):              # 檔案自己附的對照表，pdfminer 看不懂，整個字會不見（圈號、了、年）：照字型的編號讀
        if self._get_cmap_name(spec, strict).startswith('WinCharSetFFFF'):
            return CMapDB.get_cmap('Identity-H')
        return table(self, spec, strict)

    def to_unichr(self, cid):
        name = str(getattr(self, 'basefont', '')) + str(getattr(self, 'fontname', ''))
        if 'MingLiU' in name or '\\xb2\\xd3\\xa9\\xfa' in name:      # 字型名稱寫成 Big5 的「細明」
            if 33627 <= cid <= 33636:
                return chr(0x2460 + cid - 33627)
            if cid == 738:
                return '\u3000'
        if 'Batang' in name and 0x1e56 <= cid <= 0x49f9:         # 韓文字：有些檔案的對照表寫錯，好幾個字都變成同一個（105 年韓語整份）。編號固定，照編號算
            return chr(cid + 0x8daa)
        t = real(self, cid)
        if t == '\0' or not t.strip() and cid != 3 and blank(self):
            if t != '\0' and 'Times' in name and cid in TIMES:
                return TIMES[cid]
            raise PDFUnicodeNotDefined(None, cid)
        return t

    def blank(self):                                         # 有些檔案的對照表把每個字都寫成空白（103、106 年用 Word 打的算式）：不能信，照字型裡的編號查
        if not hasattr(self, 'all_blank'):
            m = list((getattr(self.unicode_map, 'cid2unichr', None) or {}).values())
            self.all_blank = len(m) > 2 and sum(not v.strip() for v in m) > .5 * len(m)
        return self.all_blank

    def render_string_horizontal(self, seq, matrix, pos, font, fontsize, scaling, charspace, wordspace, rise, dxscale, *rest):
        x, y = pos                                             # 設了字距的，每一段最後一個字後面也要加（pdfminer 漏了，同一行後面的字會全部往左跑）
        for obj in seq:
            if isinstance(obj, (int, float)):
                x -= obj * dxscale
                continue
            for cid in font.decode(obj):
                x += self.render_char(translate_matrix(matrix, (x, y)), font, fontsize, scaling, rise, cid, *rest) + charspace
                if cid == 32 and wordspace:
                    x += wordspace
        return x, y

    PDFTextDevice.render_string_horizontal = render_string_horizontal
    to_unichr.circled = True
    PDFCIDFont.to_unichr = to_unichr
    PDFCIDFont.get_cmap_from_spec = get_cmap_from_spec


def pictured(pg, chars=()):
    """印成小圖片的字（選項代號、連著代號的詞）：檔案的結構裡附了文字，照圖片的位置排。chars：這一頁其他的字"""
    ims = [im for im in pg.images if im.get('mcid') is not None and im['bottom'] - im['top'] < 40]
    if not ims:
        return []
    text = {}

    def walk(nodes):
        for e in nodes or []:
            if e.get('actual_text'):
                text.update(dict.fromkeys(e.get('mcids') or [], e['actual_text']))
            walk(e.get('children'))

    try:
        walk(pg.structure_tree)
    except Exception:
        return []
    out = []
    for im in ims:
        t = text.get(im['mcid'], '')
        if not t.strip():
            continue
        pg.said = getattr(pg, 'said', set()) | {(im['x0'], im['top'])}      # 已經讀成文字的圖片，artwork 不再當成圖
        high = im['bottom'] - im['top']
        wide = lambda c: 1.8 if '\ue000' <= c <= '\uf8ff' else 1 if c > '\u2e7f' else .5
        size, x, base = min(high, 12), im['x0'], im['bottom'] - .16 * high
        end, mid = im['x1'], (im['x0'] + im['x1']) / 2       # 圖片的邊常常蓋到旁邊的字：縮到兩邊的字中間，順序才不會亂
        for c in chars:
            if abs(c['base'] - base) < .5 * size and c['x1'] > x and c['x0'] < end:
                if (c['x0'] + c['x1']) / 2 > mid:
                    end = min(end, c['x0'])
                else:
                    x = max(x, c['x1'])
        unit = max(end - x, 1) / sum(map(wide, t))
        for c in t:
            w = wide(c) * unit
            if c.strip():
                out.append({'text': EUDC.get(c, c), 'x0': x, 'x1': x + w, 'top': base - .8 * size, 'bottom': base + .2 * size, 'base': base, 'size': size, 'fontname': '', 'upright': True})
            elif out:
                out[-1]['sp'] = True
            x += w
    return out


def doubled(chars):
    """同一串字錯開一點點印了兩次（用來加粗、做陰影）：第二次印的那些字（id）"""
    seen, hit = {}, []
    for c in chars:
        t = c['text']
        if not t.strip():
            continue
        same = seen.setdefault((t, round(c['size'])), [])
        p = next((p for p in reversed(same[-60:]) if abs(p['x0'] - c['x0']) < .45 * min(c['x1'] - c['x0'], c['size']) and abs(p['top'] - c['top']) < .3 * c['size']), None)
        if p is None:
            same.append(c)
        else:
            hit.append((c, round((c['x0'] - p['x0']) * 2), round((c['top'] - p['top']) * 2)))
    far = [(dx, dy) for c, dx, dy in hit if c['text'].isalnum()]
    near = lambda dx, dy: sum(abs(dx - a) <= 1 and abs(dy - b) <= 1 for a, b in far)
    return {id(c) for c, dx, dy in hit if near(dx, dy) > 2}


def read_chars(pg):
    """一頁裡看得到的字。後面跟著真的空白字元的，記在 sp。
    泰文的聲調和上下母音沒有寬度，只照左右位置排會跑到隔壁字去（ฟุตบอล 變成 ฟตุ บอล），跟著檔案裡前面那個子音走。"""
    out, gaps, base, n, seen, twice = [], [], None, 0, {}, doubled(pg.chars)
    for c in pg.chars:
        if id(c) in twice or 'ZWAdobe' in c['fontname']:                        # 看不見的標記：上標前後各一個 P、下標前後各一個 B
            continue
        same = seen.setdefault((c['text'], round(c['size'])), [])
        if c['text'].strip() and any(abs(x - c['x0']) < .09 * c['size'] and abs(y - c['top']) < .09 * c['size'] for x, y in same):      # 同一個字在同一個位置印了兩次（檔案改過、加粗）：只留一個
            continue
        same.append((c['x0'], c['top']))
        glyph = (GLYPHS.get(c['fontname'].split('+')[-1].replace(' ', '')) or {}).get(int(c['text'][5:-1])) if c['text'].startswith('(cid:') else None
        if glyph:
            c = dict(c, text=glyph[0], ink=glyph[1:])
        if not c['text'].strip():
            gaps.append((c['x0'], c['x1'], c['bottom'] - c['matrix'][5] + c['y0']))
            if out and abs(out[-1]['top'] - c['top']) < 4:
                out[-1]['sp'] = True
            continue
        if '\uf000' <= c['text'][0] <= '\uf0ff':
            font = c['fontname'].split('+')[-1]
            c = dict(c, text=DINGBATS.get(re.sub('[^A-Za-z0-9]|Regular', '', font), {}).get(c['text'], c['text']))
            if c['text'][0] >= '\uf000' and re.search('MingLiU|DFKai|KaiU', font):      # 中文字型裡沒有這個字，印出來是空的或一個方框
                continue
        c = dict(c, text=EUDC.get(c['text'], c['text']))
        if base is not None and (THAI_MARK.match(c['text']) or c['text'] == '\0') and abs(base['top'] - c['top']) < 8 and abs(c['x0'] - base['x1']) < base['size']:
            n += 1
            c['x0'], c['x1'], c['top'] = base['x0'] + n * .001, base['x1'], base['top']
        else:
            base, n = (c if _thai(c['text'][0]) else None), 0
        c['base'] = c['bottom'] - c['matrix'][5] + c['y0']      # 基線的高度
        p = out[-1] if out else None
        if p and 'CambriaMath' in c['fontname'] and c['text'].isalnum() and p['text'].strip('ˆ˜¯˙\u20d7') and abs(p['base'] - c['base']) < .6 * c['size'] \
                and p['x0'] - 2 < c['x0'] < p['x1'] - .3 * p['size'] and c['x1'] > p['x1'] + .1 * p['size']:      # 有些字的左緣記得太靠左，跟前面的字疊在一起，排序會顛倒
            c['x0'] = p['x1'] - .1
        out.append(c)
    return restore(out + pictured(pg, out), *drawing(pg), blanks=gaps)


def linked(items):
    """items：每一個佔了哪些格子。有共同格子的連成一組，回傳 [[第幾個, …], …]"""
    cell, owner = {}, list(range(len(items)))

    def root(i):
        while owner[i] != i:
            owner[i] = owner[owner[i]]
            i = owner[i]
        return i

    for i, cells in enumerate(items):
        for c in cells:
            j = root(cell.setdefault(c, i))
            if j != root(i):
                owner[root(i)] = j
    groups = {}
    for i in range(len(items)):
        groups.setdefault(root(i), []).append(i)
    return list(groups.values())


def around(boxes):
    """好幾個方框外面的大框"""
    return min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)


def near(x0, y0, x1, y1):
    return [(x, y) for x in range(int(x0) - 1, int(x1) + 2) for y in range(int(y0) - 1, int(y1) + 2)]


def artwork(pg):
    """這一頁的圖片（寬、高、中間的高度）、斜線、曲線、線段連成的圖形（中間的高度）"""
    said = getattr(pg, 'said', ())
    ims = [(im['x0'], im['top'], im['x1'], im['bottom']) for im in pg.images if (im['x0'], im['top']) not in said]
    thin = [b for b in ims if min(b[2] - b[0], b[3] - b[1]) < 3]
    if len(thin) > 2:                                         # 有些圖在檔案裡切成一條一條（每條不到 3 點高）：拼回一張
        ims = [b for b in ims if min(b[2] - b[0], b[3] - b[1]) >= 3] + [around([thin[i] for i in g]) for g in linked([near(*b) for b in thin])]
    pics = [(x1 - x0, y1 - y0, (y0 + y1) / 2) for x0, y0, x1, y1 in ims]
    slant, curve, segs = [], [], []
    for o in pg.lines + pg.curves:
        at = None
        for cmd, *pts in o.get('path') or [('m', o['pts'][0])] + [('l', p) for p in o['pts'][1:]]:
            if at and pts:
                xs, ys = [p[0] for p in [at] + pts], [p[1] for p in [at] + pts]
                w, h, y = max(xs) - min(xs), max(ys) - min(ys), (max(ys) + min(ys)) / 2
                bent = cmd == 'l' and w > 1.2 and h > 1.2 or cmd == 'c' and max(w, h) > 2
                if bent:
                    (slant if cmd == 'l' else curve).append(y)
                if cmd in 'lc':
                    segs.append((min(xs), min(ys), max(xs), max(ys), bent, at, pts[-1]))
            at = pts[-1] if pts else at
    shape = []
    for g in linked([near(*a, *a) + near(*b, *b) for *_, a, b in segs]) if any(s[4] for s in segs) else ():      # 頭尾相接的線段：五角環、平行四邊形、銲接符號
        x0, y0, x1, y1 = around([segs[i] for i in g])
        if sum(segs[i][4] for i in g) > 1 and x1 - x0 >= 14 and y1 - y0 >= 10:
            shape.append((y0 + y1) / 2)
    return pg.width, pg.height, pics, slant, curve, shape


def mark_figures(rows, mcq, art):
    """題目的範圍裡有圖（圖片、電路、結構式），或有符號印成小圖片、文字抓不到的：標成要看原始試卷。
    每個選項前面都有的小圖片是選項代號，不算；根號的一勾也是斜線，要扣掉"""
    if any(len(r) < 6 for r in rows):
        return
    size = [(w, h) for a in art for w, h, _ in a[2]]
    mark = {(w, h) for w, h in set(size) if w <= 40 and h <= 24 and sum(abs(w - a) <= 2 and abs(h - b) <= 2 for a, b in size) >= 24}
    for k, q in enumerate(mcq):
        own, nxt = rows[q['_i']:mcq[k + 1]['_i'] if k + 1 < len(mcq) else q['_o'] + 1], rows[mcq[k + 1]['_i']] if k + 1 < len(mcq) else None
        if nxt and mcq[k + 1].get('passage') and mcq[k + 1]['passage'] != q.get('passage'):      # 下一題是新的題組：中間那段說明和圖是題組的，不是這一題的
            bare = lambda t: re.sub(r'\s', '', t)
            j = next((j for j in range(q['_o'] + 1, mcq[k + 1]['_i']) if bare(rows[j][1]).startswith(bare(mcq[k + 1]['passage'])[:6])), None)
            if j:
                own, nxt = rows[q['_i']:j], rows[j]
        pics = slant = curve = shape = 0
        for no in range(own[0][3], (nxt or own[-1])[3] + 1):
            wide, high, im, sl, cu, sh, lab = art[no - 1]
            here = [r for r in own if r[3] == no]
            top = min(r[4] for r in here) - 4 if no == own[0][3] else 0      # 換頁了：圖常常印在下一頁最上面，選項的前面
            if nxt and nxt[3] == no:
                low = max([nxt[4] - 3] + [r[5] + 2 for r in here])
            elif nxt:
                low = high - 40                               # 後面還有題目：到這一頁的底
            else:
                low = max(r[5] for r in here) + 4
            pics += sum(top <= y <= low for y in lab)           # 圖上的字拿掉了
            pics += sum(1 for w, h, y in im if top <= y <= low and min(w, h) >= 3 and (w, h) not in mark and not (w > .9 * wide and h > .6 * high))
            slant += sum(top <= y <= low for y in sl)
            curve += sum(top <= y <= low for y in cu)
            shape += sum(top <= y <= low for y in sh)
        root = (q['q'] + ''.join(q['opts'])).count('√')
        if pics or curve > 5 or slant - 6 * root > 5 or shape > 2 * root:
            q['fig'] = True


def page_data(pg):
    """一頁的字、圖片、畫的線"""
    chars, art = read_chars(pg), artwork(pg)
    said, G = getattr(pg, 'said', ()), []
    for o in pg.lines + pg.curves:
        path = o.get('path') or [('m', o['pts'][0])] + [('l', p) for p in o['pts'][1:]]
        G.append(('l' if o['object_type'] == 'line' else 'c', bool(o.get('stroke')), bool(o.get('fill')), o.get('linewidth') or 0, path))
    for o in pg.rects:
        G.append(('r', bool(o.get('stroke')), bool(o.get('fill')), o.get('linewidth') or 0, (o['x0'], o['top'], o['x1'], o['bottom']), o.get('non_stroking_color') if o.get('fill') else None))
    I = [(im['x0'], im['top'], im['x1'], im['bottom'], (im['x0'], im['top']) in said) for im in pg.images]
    return {'n': pg.page_number, 'w': pg.width, 'h': pg.height, 'chars': chars, 'G': G, 'I': I, 'art': art}


def positioned_rows(path, img_marks=False, art=None):
    """把考卷讀成一行一行，見 rows_of"""
    import pdfplumber
    fix_circled()
    with pdfplumber.open(path) as pdf:
        return rows_of([page_data(pg) for pg in pdf.pages], img_marks, art)


def common_marks(art):
    """每個選項前面都有的小圖片：選項代號"""
    size = [(w, h) for a in art for w, h, _ in a[2]]
    return {(w, h) for w, h in set(size) if w <= 40 and h <= 24 and sum(abs(w - a) <= 2 and abs(h - b) <= 2 for a, b in size) >= 24}


def rows_of(pages, img_marks=False, art=None):
    """回傳 [(x0, 文字, x1, 頁, 上緣, 下緣, 每個字的位置)]：同一基線（±4pt）的字合成一行，依 x 排序；字距過大處補空格。x0、x1 是這行的左緣、右緣。
    韓文、泰文換行時不一定在字的中間，行尾有真的空白就留著，接回去的時候才知道要不要空格。
    附圖上的字不放進來；格線畫出來的表格一列一行。
    img_marks：選項符號是小圖片的試卷（例如 115 高考三級），把小圖片當成選項符號補進去。
    art：給一個清單的話，把每一頁畫了什麼放進去（mark_figures 用）。"""
    out = []
    layout.analyse(pages, common_marks([P['art'] for P in pages]))
    for P in pages:
        if art is not None:
            art.append(P['art'] + ([((r['y0'] + r['y1']) / 2) for r in P.get('label', ())],))
        real = sum(1 for c in P['chars'] if c.get('sp')) > 20      # 這一頁的空格是真的空白字元（不是只靠字距）
        tabs, used = layout.table_rows(P, glue)
        chars = [c for c in P['chars'] if id(c) not in used and id(c) not in P['drop']]
        if img_marks:
            for x0, y0, x1, y1, _ in P['I']:
                if 15 <= x1 - x0 <= 36 and 8 <= y1 - y0 <= 16:
                    chars.append({'text': next(iter(OPT_MARKS)), 'x0': x0, 'x1': x1, 'top': y0 + 1, 'size': y1 - y0})
        hs = P['strokes'][0]
        chars = sorted(chars, key=lambda c: (c['top'], c['x0']))
        rows = []
        for c in chars:
            if rows and c['top'] - rows[-1][0] <= 4:
                rows[-1][1].append(c)
            else:
                rows.append([c['top'], [c]])
        page = []
        for _, cs in merge_marks(rows):
            cs.sort(key=lambda c: c['x0'])
            t, prev, wide, at = '', None, [], []
            for c in cs:
                line = False
                if prev is not None:
                    gap = c['x0'] - prev['x1']
                    size = max(prev['size'], 1)
                    if c['text'] in OPT_MARKS or c.get('stick') == 1 or prev.get('stick') == 2:      # 上標、下標跟主人之間不空格
                        pass
                    elif gap > size * 2.5:
                        t += '＿＿＿'          # 填空用的空白格
                        y = c.get('base', c['top'] + .8 * c['size'])
                        line = any(min(k[1], c['x0']) - max(k[0], prev['x1']) > .4 * gap and k[0] > prev['x1'] - 3 * size and k[1] < c['x0'] + 3 * size and -2 < k[2] - y < .5 * size for k in hs)      # 空格有畫底線（表格的框線比空格長得多）
                    elif prev['text'] in '“‘' or c['text'] in '”’':       # 引號裡面不空格
                        t += ' ' if gap > size * .3 else ''
                    elif real and not prev.get('sp') and re.search('(?:^|[^A-Za-z\u00c0-\u024f\u1e00-\u1eff])[\u00c0-\u024f\u1e00-\u1eff]$', t) and t[-1].isupper() and c['text'].islower():
                        pass                      # 字首的 Ú、Ä、Ç 換了另一種字型，後面的字距是假的（Ú nicamente）
                    elif gap > size * (.12 if _word(prev['text'][-1]) and _word(c['text'][0]) else .3) \
                            or prev.get('sp') and gap > size * .05 and any(_thai(k['text'][0]) or _hangul(k['text'][0]) for k in (prev, c)) \
                            or prev.get('sp') and gap > -size * .2 and _word(prev['text'][-1]) and _word(c['text'][0]) and any(k['text'][0].isalpha() and not k['text'][0].isascii() for k in (prev, c)):      # 帶符號的字母換了字型、字寬算不準：看真的空白字元
                        t += ' '; wide.append(prev.get('sp'))
                at.append((len(t), c['x0'], prev['x1'] if prev else None, c['size'], line))
                t += c['text']; prev = c
            if prev.get('sp') and re.search('[\u0e01-\u0e5b\uac00-\ud7a3\uf700-\uf71a]', t) \
                    or _hangul(t[-1]) and len(wide) > 2 and not any(wide):      # 韓文整行的空格都只是字距：換行的地方也當成空格
                t += ' '
            page.append((cs[0]['x0'], thai(t), cs[-1]['x1'], P['n'], min(c['top'] for c in cs), max(c['top'] + c['size'] for c in cs), at if thai(t) == t else None))
        for x0, cells, x1, y0, y1 in tabs:
            page.append((min(x0, 300), layout.as_text(cells), x1, P['n'], y0 + 2, y1 - 2, None))
        if tabs:
            page.sort(key=lambda r: r[4])
        out += page
    return drop_corner(out)


CORNER = re.compile(r'[\d\s、，,\-－–−‒—~～|｜∣│]+')


def drop_corner(rows):
    """每頁上方角落印著「代號：50140 ｜ 51140」「頁次：4－3」：中間那幾行（其他代號、一條直線）不是題目，不然會接在上一頁最後一個選項後面"""
    foot = [r for r in rows if r[1].replace(' ', '').startswith('頁次：')]
    return [r for r in rows if not (CORNER.fullmatch(r[1]) and any(f[3] == r[3] and 0 < f[4] - r[4] < 75 and -8 <= r[0] - f[0] < 110 for f in foot))]


NOT_BODY = re.compile(r'^(代號：|頁次：|說明：|本試題為|本測驗試題為|共\d+題|※|須用2B鉛筆|不必抄題)')
GROUP_NOS = re.compile(r'(?:第|questions?)?(\d{1,3})[.．]?(?:題|번(?:문제)?)?(?:至|到|～|~|－|-|—|–|、|及|與|和|to|through|and|에서|부터)(?:第|questions?)?(\d{1,3})(?=題|\D|$)', re.I)   # 第41題至第45題、第42～46題、Questions 41-45
EXAM_INFO = re.compile(r'年(?:第.次)?(?:公務|特種|專門|專技|升官|高等|初等|普通)|考試試題|^考試別|^等別|^類[（(]?科|^科目|^考試時間|座號|單一選擇題|複選作答|不予計分|2B鉛筆|電子計算器|每題[\d.]+分|部分[：:（(]|^代號|^頁次|^\d+[-－]\d+$|請接.{0,3}[面頁]|^[（(](?:背面|正面)[）)]|全[一二三四五六七八九十]+[張頁]')
PAGE_TOP = re.compile(r'代號：|頁次：|[（(]?請接|全.{1,2}[張頁]|\d+[-－]\d+$')      # 換頁的頁首、頁尾：短文可能跨頁，不當成短文的開頭
SECTION_NOTE = re.compile(r'複選題|單選題|每題[\d.]+分|[占佔][\d.]+分|答錯[一二兩三\d]個|得[\d.]+分|零分|選項均|未作答|各題均')   # 「二、複選題（第36題至第45題，每題3分）」這種作答說明
GROUP_ONE = re.compile(r'^[（(]?(?:請|閱讀|依|根據)[^。]{0,16}?第(\d{1,3})題[）)]?[：:。]?$')      # 請依下文回答第34題：（一篇只問一題）
ASK_TEXT = re.compile('[上本此全短引前]文|文[中意]|作者|這[篇段]|詩中|[本這此]詩')
GROUP_CNT = re.compile(r'(?:下列|以下|下面|後面|接續|回答)([二兩三四五六七八九十]|\d{1,2})(?:個|道)?小?題(?!.{0,6}(?:每題|答案|計分))')
GROUP_ONLY = re.compile(r'^[（(]?(?:請|閱讀|依|根據|以下|下列|編號|第)[^。]{0,24}?第?\d{1,3}[.．]?題?(?:至|到|～|~|－|-|—|–|、|及|與|和)第?\d{1,3}[.．]?題(?:為題組)?[：:。.]?[）)]?[：:。.]?$')


def attach_passages(rows, mcq, opt_x):
    """補上題組短文：短文一定印在前一題的選項後面、第一題的題號前面。
    「請回答第 41 題至第 45 題」可能在短文前面或後面，也可能沒寫（看短文裡的空格編號），篇章結構也算。
    前面已經抓到短文的題目不動；沒縮排好、黏在前一題選項後面的第一行也會拿回來。"""
    if not mcq:
        return
    rows = [(r[0], re.sub('第([\ue0c6-\ue0d9])', lambda m: f'第{ord(m.group(1)) - 0xe0c5}', cjk(r[1])), r[2]) for r in rows]      # 「第⒐題」這種做成一個字的題號
    body = sorted(r[2] for r in rows if r[0] < 400)
    right = body[int(len(body) * .97)] if body else 0         # 右邊界
    blocks = []
    for k, q in enumerate(mcq):
        if k == 0:                                            # 第一題前面：從考試名稱、注意事項的下一行算起
            info = [i for i, r in enumerate(rows[:q['_i']]) if EXAM_INFO.search(r[1].replace(' ', '')) and not PAGE_TOP.match(r[1].replace(' ', ''))]
            seg, prev = rows[info[-1] + 1 if info else 0:q['_i']], None
        else:
            seg, prev = rows[mcq[k - 1]['_o'] + 1:q['_i']], rows[mcq[k - 1]['_o']]
        seg = [r for r in seg if re.search(r'\w|[（(]\s*[）)]', r[1]) and not EXAM_INFO.search(r[1].replace(' ', '')) and not SECTION_NOTE.search(r[1].replace(' ', '')) and not NOT_BODY.match(r[1].replace(' ', '')) and not re.fullmatch(r'[\d、\- ]{5,}', r[1].strip())
               and not (r[0] > 400 and re.fullmatch(r'[\d\s、,，()（）\-－]+', r[1]))]
        used = 0
        many = prev is not None and len(re.findall('[' + ''.join(OPT_MARKS) + ']', prev[1])) > 2      # 三、四個選項排在同一行的，每個都很短，不會換行
        while prev is not None and used < len(seg) and not many:           # 前一題最後一個選項換行的部分：上一行要排到滿才會換行，換行後對齊選項文字
            r = seg[used]
            if not opt_x + 5 <= r[0] <= opt_x + 25 or not is_full(prev, r, right):
                break
            prev = r; used += 1
        blocks.append((k, seg[:used], seg[used:]))
    for bi, (k, tail, seg) in enumerate(blocks):
        if not k and seg and len(seg[0][1].strip()) < 5 and seg[0][1].strip().endswith('。'):      # 注意事項最後一行換行剩下的「分。」
            seg = seg[1:]
        if not seg:
            continue
        no, to, keep, only = mcq[k]['no'], None, [], None
        for p, r in zip(seg, seg[1:]):                        # 「……回答下列第56題」換行「至第57題。」：題號範圍斷在兩行
            a, b = p[1].replace(' ', ''), r[1].replace(' ', '')
            m = next((m for m in GROUP_NOS.finditer(a + b) if m.start() < len(a) < m.end() and int(m.group(1)) == no < int(m.group(2)) <= no + 30), None)
            if m and re.search(r'題$|至$|到$|第\d+$', a):
                to = int(m.group(2))
        for r in seg:
            ns = r[1].replace(' ', '')
            m = next((m for m in GROUP_NOS.finditer(ns) if int(m.group(1)) == no and no < int(m.group(2)) <= no + 30), None)
            one = GROUP_ONE.match(ns)
            if not m and one and int(one.group(1)) == no:
                to = to or no
                continue
            if m:
                to = to or int(m.group(2))
                if GROUP_ONLY.match(ns):                      # 整行只是「請回答第…題」：不放進短文
                    only = r if '圖' in ns else None
                    if keep and re.search('(?:請|請?依此|請?依|根據|回答|作答|回答下列|回答以下|條件|情況)$', keep[-1][1].strip()):      # 上一行停在「請依此回答下列」：這行是同一句
                        keep.append(r)
                    if k and len(mcq[k - 1]['opts']) < 4:     # 前一題的選項沒抓到：這行前面的文字是前一題的，不是短文
                        keep = []
                    continue
                cut = re.sub(r'\s*[（(]\s*請[^（()）]*題\s*[）)]\s*$', '', r[1])
                if not cut.strip():
                    continue
                r = (r[0], cut) + tuple(r[2:])
            elif GROUP_ONLY.match(ns) and GROUP_NOS.search(ns):      # 題組說明印的題號跟試卷對不起來（例如英文科自己從 1 編號）
                continue
            keep.append(r)
        if only and (not keep or max(len(r[1]) for r in keep) < 5):      # 「請依下圖回答第22題至第24題」：只有圖，沒有文字
            keep = [only]
        text = join_passage(keep, right)
        cnt = to is None and GROUP_CNT.search(''.join(r[1] for r in seg).replace(' ', ''))
        if cnt and len(text) >= 40:                           # 「下列五題為情境實例題組」：只寫幾題，沒寫題號
            n = int(cnt.group(1)) if cnt.group(1).isdigit() else cn2num(cnt.group(1))
            if 2 <= n <= 10:
                to = min(no + n - 1, mcq[-1]['no'])
        if to is None:                                        # 沒寫範圍：短文裡有空格編號就照編號
            nums = {int(n) for n in re.findall(r'(?<![\d.,:$/-])\d{1,3}(?![\d%]|[.,:]\d)', text)}
            n = no
            while n in nums or n > no and n + 1 in nums:       # 中間可能夾一題問文意、沒有空格的
                n += 1
            to = n - 1 if n - 1 > no or (n - 1 == no and not mcq[k]['q']) else None
            how = 'nums'
            nxt = next((mcq[b[0]]['no'] for b in blocks[bi + 1:] if b[2]), mcq[-1]['no'] + 1)
            if to and nxt - no == 5 and nxt % 5 == 1:          # 導遊、領隊外語固定五題一組（71～75、76～80），最後常是沒有空格的文意題
                to = nxt - 1
        else:
            how = 'head'
        zh = sum('\u4e00' <= c <= '\u9fff' for c in text) > len(text) * .5 and not re.search('[\u3040-\u30ff]', text)
        if how != 'head' and k and len(mcq[k - 1]['opts']) < 4 and (zh or len(text) < 300 or len(re.findall('[\u4e00-\u9fff]', text)) > 60 and not re.search('[\u3040-\u30ff]', text)):   # 前一題的選項沒抓齊：這些文字多半是前一題的
            continue
        wide = sum(c > '\u2e80' for c in text) > len(text) * .5       # 日文、韓文：字少一點也算
        if to is None and (k or zh and ASK_TEXT.search(mcq[0]['q'])) and len(text) >= (60 if zh else 100 if wide else 200):   # 閱讀測驗沒寫範圍：到下一段短文為止
            nxt = next((mcq[b[0]]['no'] for b in blocks[bi + 1:] if b[2]), mcq[-1]['no'] + 1)
            to, how = (nxt - 1, 'open') if zh or nxt - no <= 6 else (None, '')
        if how == 'open' and zh and not any(ASK_TEXT.search(q['q']) for q in mcq[k:] if q['no'] <= to):   # 沒有一題提到「上文、作者」：是換頁的類科名稱，不是短文
            continue
        if to is None or len(text) < (15 if how == 'head' and to > no and (zh or len(re.findall('[\u4e00-\u9fff]', text)) > 9) else 60) or how != 'head' and sum(c.isalpha() for c in text) < len(text) * .6:   # 太短，或都是數字、算式的不是短文
            continue
        got = False
        for q in mcq[k:]:
            if q['no'] > to or how == 'open' and zh and q['no'] > no and (not ASK_TEXT.search(q['q']) or re.search('「[^」]{15,}', q['q'])):   # 國文沒寫範圍：緊接的那題一定是，後面的要題目有提到「上文、作者」
                break
            if not q.get('passage'):
                q['passage'] = text; got = True
                if not q['q']:
                    q['q'] = f'（題組第 {q["no"]} 題：依上方短文作答）'
        if got and k:                                         # 前一題的最後一個選項：把黏上去的短文拿掉
            p = mcq[k - 1]
            if p['opts']:
                last = rows[p['_o']][1].strip().translate(str.maketrans(SUB_MARKS))
                m = re.split('[' + ''.join(OPT_MARKS) + ']', last) if last[:1] in OPT_MARKS or any(c in last for c in OPT_MARKS) else re.split(r'(?:^|\s+)[A-E][.．]\s*', last)
                o = m[-1].strip()
                for r in tail:
                    o = glue(o, r[1].strip().translate(str.maketrans(SUB_MARKS)))
                p['opts'][-1] = o


STEM_NO = re.compile('^[\ue0c6-\ue0d9]')                      # 「1.」到「20.」做成一個字的題號
IN_STEM = re.compile(r'(?:請)?(?:依|閱讀|根據)([上下])文[，,]?(?:請)?回答第(\d{1,3}|[\ue0c6-\ue0d9])題?至第(\d{1,3}|[\ue0c6-\ue0d9])題[：:。]?')


def split_stem_passage(mcq):
    """題號是特殊字的考卷，題組說明和整篇短文會留在第一題的題幹裡：短文分給整組，題幹只留題目"""
    num = lambda c: int(c) if c.isdigit() else ord(c) - 0xe0c5
    by = {q['no']: q for q in mcq}
    for q in mcq:
        s = cjk(q['q'])
        m = IN_STEM.search(s)
        if not m or q.get('passage') or num(m.group(2)) != q['no'] or not 0 < num(m.group(3)) - q['no'] <= 10:
            continue
        a, b = s[:m.start()], s[m.end():]
        if m.group(1) == '下':                                 # 依下文回答：說明、短文、題號、題目
            a, _, b = b.partition(chr(0xe0c5 + q['no']))
        a, b = a.strip(), STEM_NO.sub('', b.strip()).strip()
        p = by.get(q['no'] - 1)
        if m.group(1) == '上' and p and '_cut' in p:           # 短文開頭幾行黏在前一題最後一個選項後面
            p['opts'][-1] = p['_cut'][0]
            for r in reversed(p['_cut'][1]):
                a = glue(r[1].strip().translate(str.maketrans(SUB_MARKS)), a)
        if len(a) < 30 or len(b) < 4:
            continue
        q['q'] = b
        for n in range(q['no'], num(m.group(3)) + 1):
            if n in by and not by[n].get('passage'):
                by[n]['passage'] = a
                by[n]['q'] = STEM_NO.sub('', by[n]['q']).strip()


CASE = re.compile(r'(?:回答|作答|試作|完成)(?:(?:下列|以下)?第?(\d{1,3})題?(?:至|到|～|~|〜|－|-|—|–|、|及|與|和)第?(\d{1,3})題|(?:下列|以下|下面|後面|接續|後續|接下來|隨後)?的?([一二兩三四五六七八九十]|\d{1,2})(?:個|道)?(?:小|子)?問?題目?)[）)]?[：:。]?')
CASE_FIG = re.compile(r'附圖|(?<!天)下圖|(?:下列|所附)[^，。]{0,5}圖(?!書)|如圖|右圖|左圖|上圖|圖中|附表|下表|如表|圖示|圖所示|圖例|圖為|依此X光|所見如下|結果表|所附')


def split_case(rows, mcq, is_opt):
    """「林先生45歲，……。請依序回答下列三題。下列何者……？」：情境敘述印在第一題的題幹裡，後面兩題就看不到了。
    把敘述（連同「請回答下列幾題」那句）抽出來分給整組，第一題的題幹只留題目。"""
    by = {q['no']: q for q in mcq}
    body = sorted(r[2] for r in rows if r[0] < 400)
    right = body[int(len(body) * .97)] if body else 0
    for q in mcq:
        if q.get('passage') or not q['q'] or '_i' not in q:
            continue
        ls = []
        for r in rows[q['_i']:q['_o'] + 1]:                   # 題幹的每一行
            if is_opt(r[1].strip()) and len(ls):
                break
            if r[0] > 400 or NOT_BODY.match(r[1].replace(' ', '')) or re.fullmatch(r'[\d、\-]{5,}', r[1].strip()):
                continue
            t = r[1].strip()
            if not ls:
                t = re.sub(r'^\d{1,3}[.．]?\s*', '', t)
            cut = next((i for i, c in enumerate(t) if c in OPT_MARKS), None)
            if t[:cut].strip():
                ls.append([r[0], t[:cut].strip(), r[2]])
            if cut is not None:
                break
        if not ls:
            continue
        if len(ls) > 1:
            ls[0][0] = min(r[0] for r in ls[1:])
        pos = [(i, j) for i, r in enumerate(ls) for j, c in enumerate(r[1]) if not c.isspace()]
        flat = ''.join(ls[i][1][j] for i, j in pos)
        m = CASE.search(flat)
        if not m:
            continue
        if m.group(1):
            n = int(m.group(2)) - int(m.group(1)) + 1 if int(m.group(1)) == q['no'] else 0
        else:
            n = cn2num(m.group(3)) if not m.group(3).isdigit() else int(m.group(3))
        n = min(n, mcq[-1]['no'] - q['no'] + 1)
        group = [by.get(k) for k in range(q['no'], q['no'] + n)]
        if not 2 <= n <= 10 or not all(group) or any(g.get('passage') for g in group):
            continue
        core = re.sub(r'[（(，,]|請|試|依序|依此|依|根據|分別|就', '', flat[:m.start()])
        end = m.end()
        if len(core) < 6:                                     # 說明印在最前面：敘述在後面，到最後一個句點為止
            k = flat.rfind('。', end, len(flat) - 6)
            if k > 0:
                end = k + 1
            elif not CASE_FIG.search(flat[:end]) and '定義' not in core:      # 只有「請回答下列兩題」，沒有共用的敘述
                continue
        if len(flat) - end < 4:                               # 說明印在題目後面，分不出哪裡是敘述
            continue
        i, j = pos[end - 1]
        head = [tuple(r) for r in ls[:i]] + [(ls[i][0], ls[i][1][:j + 1], ls[i][2] if j + 1 >= len(ls[i][1]) else ls[i][0] + (ls[i][2] - ls[i][0]) * (j + 1) / len(ls[i][1]))]
        rest = [r[1] for r in ls[i + 1:]]
        if ls[i][1][j + 1:].strip():
            rest.insert(0, ls[i][1][j + 1:].strip())
        stem = ''
        for t in rest:
            t = t.translate(str.maketrans(SUB_MARKS))
            stem = stem + '\n' + t if stem and (t.startswith('「') or stem.endswith('」')) else glue(stem, t)
        text = join_passage(head, right)
        q['q'] = stem
        for g in group:
            g['passage'] = text
            if CASE_FIG.search(text):
                g['fig'] = True


def is_full(prev, r, right):
    """上一行是不是排到滿才換行：把這一行的第一個字（西文是第一個單字，泰文沒有空格，抓 12 個字母）接上去會不會超出右邊界"""
    t = r[1].strip()
    b = re.match(r'[（(「『“][\x21-\x7e]+', t)               # 括號不會留在上一行的行尾：跟後面的英文字一起算
    w = b.group() if b else re.split('[ ＿]', t)[0] if _west(t[:1]) or _hangul(t[:1] or ' ') or '\u0400' <= t[:1] <= '\u04ff' else t[:12] if '\u0e00' <= t[:1] <= '\u0e7f' else t[:1]
    return prev[2] + (r[2] - r[0]) / max(len(t), 1) * len(w) > right - 8


def join_passage(ls, right):
    """把短文的每一行接起來：排到滿才換行的接成一段，沒排滿就換行的（段落結尾、對話、書信）保留換行"""
    out, prev, head = '', None, True                          # head：上一行是一段的第一行
    if not ls:
        return out
    if len(ls) >= 3:
        m = max(r[2] for r in ls)
        if m > right - 40 or sum(r[2] > m - 8 for r in ls) > 1:      # 只有一行最長、又離右邊界很遠：是條列，不是排滿換行
            right = m
    left = min(r[0] for r in ls)
    for i, r in enumerate(ls):
        s = r[1].strip().translate(str.maketrans(SUB_MARKS))
        if prev is None:
            out = s
        else:
            indent = r[0] - left > 10 and prev[0] - left < r[0] - left - 10
            hang = head and prev[0] - left < 5 and i + 1 < len(ls) and ls[i + 1][0] - left > 10   # 對話那種「第一行靠左、後面縮排」
            if indent and (re.match(r'\d{1,3}(?!\d)', s) or hang     # 行首是空格編號也不是新的一段
                           or is_full(prev, r, right) and '\u4e00' <= prev[1].strip()[-1:] <= '\u9fff' or prev[1].strip()[-1:] in ('，', '、')):      # 上一句還沒講完：「情況：……」第二行縮排
                indent = False
            broke = not is_full(prev, r, right) or s[:1] == ROW or prev[1][:1] == ROW
            if broke and re.match(r'\d{1,3}(?!\d)', s) and re.search(r'[a-z,]$', prev[1].strip()):      # 空格的底線是圖，沒算進寬度
                broke = False
            if re.match('[①-⑩]', s) and re.search('[.。?？!！]$', prev[1].strip()):      # ①②③④ 排序題：每句自己一行
                broke = True
            if prev[1].strip()[-1:] in ('：', ':') and re.match('[^，。：:]{1,8}[：:]', s):      # 「……如下：」後面接「甲老師：……」
                broke = True
            head = broke or indent or bool(re.match(r'第\d+題至第?\d+題', prev[1].replace(' ', '')))      # 作答說明自己一行
            out = out + '\n' + s if head else out + ' ' + s if prev[1].endswith(' ') else glue(out, s)
        prev = r
    return out


def real_options(q):
    """選項代號也會出現在文字裡：「以上(A)、(B)皆是」、「承(A)選項」、題幹的空格用 (A)～(E) 標。
    照 A、B、C、D（、E）的順序挑出真的選項，其他的代號接回文字裡"""
    L, o = q['_l'], q['opts']
    if len(L) < 5 or L == 'ABCDE' or len(set(L)) < 4:
        return
    best = None
    for a in [i for i, c in enumerate(L) if c == 'A']:
        run = [a]
        for i in range(a + 1, len(L)):
            if len(run) < 5 and L[i] == 'ABCDE'[len(run)]:
                run.append(i)
        if len(run) >= 4:
            best = run
    if not best:
        return
    new = []
    for i, (c, t) in enumerate(zip(L, o)):
        if i in best:
            new.append(t)
        elif new:
            new[-1] += f'({c})' + t
        else:
            q['q'] += f'({c})' + t
    q['opts'] = new


def parse_mcq_by_position(path, has_essay, img_marks=False):
    art = []
    rows = positioned_rows(path, img_marks, art)
    if has_essay:                                   # 跳過申論部分
        for i, r in enumerate(rows):
            if re.search(r'(?:[乙丙丁]|[二三四])、\s*測驗', r[1]):
                rows = rows[i + 1:]; break
    lines = [(r[0], r[1]) for r in rows]
    # 選項格式一：特殊符號（多數公務人員考試）；格式二：「A.」「B.」（專技高考等）
    pua = any(t[0] in OPT_MARKS for _, t in lines)
    OPT_RE = re.compile(r'^(?!E[.．]\s*coli\b)([A-E])[.．]\s*')      # E. coli（大腸桿菌）不是選項 E
    if not pua and not any(OPT_RE.match(t) for _, t in lines):
        return parse_mcq_by_position(path, has_essay, img_marks=True) if not img_marks else []
    is_opt = (lambda t: t[0] in OPT_MARKS) if pua else (lambda t: bool(OPT_RE.match(t)))
    opt_xs = [x for x, t in lines if is_opt(t)]
    if not opt_xs:
        return []
    opt_x = min(opt_xs)
    rows = layout.loose(rows, opt_x, is_opt, glue, lambda t: bool(NOT_BODY.match(t) or re.fullmatch(r'[\d、\-]{5,}', t) or re.match('(?:考試別|等別|類科組?|科目|考試時間)[：:]', t)))
    lines = [(r[0], r[1]) for r in rows]
    numbered = any(x < opt_x - 5 and re.match(r'^\d{1,3}[.．]?\s*\S', t.strip()) for x, t in lines)
    if not numbered:
        mcq = parse_unnumbered(rows, opt_x, is_opt, pua, OPT_RE)
        split_stem_passage(mcq)
        by_column(rows, mcq)
        for q in mcq:
            q.pop('_cut', None)
        return unmark(mcq)
    mcq, cur, opt, expect = [], None, None, 1
    group = None                                   # 題組：{'from','to','text'}
    def real_question(i):
        """這行真的是題目嗎：同一行就有選項，或往下先遇到選項、而不是先遇到靠左的其他文字"""
        if any(c in lines[i][1] for c in OPT_MARKS):
            return True
        for x2, t2 in lines[i + 1:i + 40]:
            s2 = t2.strip()
            if not s2 or x2 > 400 or NOT_BODY.match(s2.replace(' ', '')) or re.fullmatch(r'[\d、\-]{5,}', s2):
                continue
            if is_opt(s2):
                return True
            if x2 < opt_x - 5:
                return False
        return False
    def later_real(i, n):                          # 後面還有真正的第 n 題
        return any(x2 < opt_x - 5 and re.match(rf'^{n}(?!\d)', t2.strip()) and real_question(j) for j, (x2, t2) in enumerate(lines[i + 1:], i + 1))
    def goes_on(i, n):
        """這行比選項靠左，但不是題號：往下先遇到選項的，還是這一題的題幹（行首的（「〈 往左突出、靠左的表格）"""
        for x2, t2 in lines[i + 1:i + 40]:
            s2 = t2.strip()
            if not s2 or x2 > 400 or NOT_BODY.match(s2.replace(' ', '')) or re.fullmatch(r'[\d、\-]{5,}', s2):
                continue
            if is_opt(s2):
                return True
            if x2 < opt_x - 5 and (GROUP_ONLY.match(s2.replace(' ', '')) or re.match(rf'^{n}(?!\d)', s2)):
                return False
        return False
    for li, (x, t) in enumerate(lines):
        s = t.strip().translate(str.maketrans(SUB_MARKS))
        gm = re.match(r'^請(?:依|閱讀)下(?:文|列短文|列文章)?.*?回答第\s*(\d+)\s*題(?:至|到|～|~|-)第?\s*(\d+)\s*題', s.replace(' ', ''))
        if gm:
            group = {'from': int(gm.group(1)), 'to': int(gm.group(2)), 'text': ''}
            cur = None
            continue
        ns = re.sub(r'^[①②③④⑤⑥]', '', s.replace(' ', ''))
        if x > 400 or NOT_BODY.match(ns) or re.fullmatch(r'[\d、\-]{5,}', s):
            continue                                # 頁首、說明文字
        if x < opt_x - 5:
            qm = re.match(r'^(\d{1,3})[.．]?\s*(.*)$', s)
            if group and qm and int(qm.group(1)) > group['to']:
                group = None
            # 讀短文時，行首剛好是空格編號（例如「26 speed」）不算題號
            if qm and int(qm.group(1)) == expect and not real_question(li) and later_real(li, expect):
                qm = None
            if group is not None and cur is None and (not qm or int(qm.group(1)) != expect and not re.fullmatch(r'\d+', s)):      # 短文的行首也會是數字（2.7 degrees、13 existing、24-year-old）
                group['text'] += ('' if not group['text'] or group['text'].endswith(('-', '—')) else '\n' if in_table(group['text'], s) else ' ' if s[:1].isascii() and group['text'][-1:].isascii() or need_space(group['text'], s) else '') + s
                continue
            if qm and int(qm.group(1)) == expect:
                stem = qm.group(2).strip()
                cur = {'no': expect, 'q': stem, 'opts': [], '_i': li, '_o': li, '_l': '', '_r': []}   # _i、_o：題號、最後一個選項符號在第幾行；_l：選項代號
                if pua and any(c in stem for c in OPT_MARKS):     # 題號與選項同一行（克漏字）
                    i0 = min(stem.index(c) for c in OPT_MARKS if c in stem)
                    cur['q'] = stem[:i0].strip()
                    cur['_r'].append(li)
                    for piece in re.split('(?=[' + ''.join(OPT_MARKS) + '])', stem[i0:]):
                        if piece and piece[0] in OPT_MARKS:
                            cur['opts'].append(piece[1:].strip()); cur['_l'] += OPT_MARKS[piece[0]]
                    opt = len(cur['opts']) - 1 if cur['opts'] else None
                else:
                    opt = None
                if group and group['from'] <= expect <= group['to']:
                    cur['passage'] = group['text'].strip()
                    if not cur['q']:
                        cur['q'] = f'（題組第 {expect} 題：依上方短文作答）'
                mcq.append(cur); expect += 1
            elif cur and not cur['opts'] and group is None and x > lines[cur['_i']][0] - 12 and not GROUP_ONLY.match(ns) and not SECTION_NOTE.search(ns) and goes_on(li, expect):
                cur['q'] = glue(cur['q'], s)
            else:
                cur = None                          # 「二、複選題」這類段落標題
            continue
        if cur is None:
            if group is not None:                  # 題組短文內容
                group['text'] += ('' if not group['text'] or group['text'].endswith(('-', '—')) else '\n' if in_table(group['text'], s) else ' ' if s[:1].isascii() or need_space(group['text'], s) else '') + s
            continue
        if pua and s[0] in OPT_MARKS:               # 一行可能有好幾個選項
            cur['_o'] = li; cur['_r'].append(li)
            for piece in re.split('(?=[' + ''.join(OPT_MARKS) + '])', s):
                if piece and piece[0] in OPT_MARKS:
                    cur['opts'].append(piece[1:].strip()); opt = len(cur['opts']) - 1; cur['_l'] += OPT_MARKS[piece[0]]
        elif not pua and OPT_RE.match(s) and OPT_RE.match(s).group(1) == 'ABCDE'[len(cur['opts'])]:
            cur['_o'] = li
            for piece in re.split(r'\s+(?=(?!E[.．]\s*coli\b)[A-E][.．])', s):
                m = OPT_RE.match(piece)
                if m and m.group(1) == 'ABCDE'[len(cur['opts'])]:
                    cur['opts'].append(piece[m.end():].strip()); opt = len(cur['opts']) - 1
                elif opt is not None:
                    cur['opts'][opt] = glue(cur['opts'][opt], piece)
        elif opt is None:
            cur['q'] = cur['q'] + '\n' + s if s.startswith('「') or cur['q'].endswith('」') else glue(cur['q'], s)
        else:
            cur['opts'][opt] = glue(cur['opts'][opt], s)
    for q in mcq:
        real_options(q)
    attach_passages(rows, mcq, opt_x)
    split_stem_passage(mcq)
    split_case(rows, mcq, is_opt)
    by_column(rows, mcq)
    mark_figures(rows, mcq, art)
    for q in mcq:
        del q['_i'], q['_o'], q['_l']
        gaiji(q)
    for q in mcq:
        if re.search(r'附圖|下圖|如圖|右圖|左圖|上圖|圖中|附表|下表|如表|如照片|照片箭[頭號]|箭[頭號]所[指示]|[此這]張心電圖', q['q'] + ''.join(q['opts'])) \
                or re.match('圖示(?!法|比例|化)', q['q']) \
                or re.search('附圖|此圖|(?<!天)下圖|(?:下列|所附)[^，。]{0,5}圖(?!書)|如圖|右圖|左圖|圖中', q.get('passage') or '') \
                or any(not o.strip() for o in q['opts']) or re.search('[\ue000-\uf8ff]', (q['q'] + ''.join(q['opts'])).replace(ROW, '')):
            q['fig'] = True                         # 有圖、選項是圖片（空白），或有讀不出來的特殊字、收不成一行的算式
    return unmark(mcq)


def by_column(rows, mcq):
    """選項排成兩欄、四欄，一個選項又不只一行（會計分錄、程式、條列）：(A)(B) 下面那一行，左半是 A 的、右半是 B 的，不是都接在 B 後面。
    照左右位置接回自己的選項；所有的字要跟原本抓到的一樣，只是換個選項，對不起來就不動。"""
    sub = str.maketrans(SUB_MARKS)
    bare = lambda t: re.sub(r'[\s＿]', '', t.translate(sub))
    body = sorted(r[2] for r in rows if r[0] < 400)
    right = body[int(len(body) * .97)] if body else 0
    for q in mcq:
        R = q.pop('_r', [])
        if not all(rows[i][6] for i in R):
            continue
        marks = [[(k[0], k[1]) for k in rows[i][6] if rows[i][1][k[0]] in OPT_MARKS] for i in R]
        if max(map(len, marks), default=0) < 2 or sum(map(len, marks)) != len(q['opts']):
            continue
        new, old, ok = [], [], True
        for a, (i, ms) in enumerate(zip(R, marks)):
            t = rows[i][1]; cols = []; edge = {}               # edge：每一欄目前這一行排到哪裡
            for (n, x), (n2, x2) in zip(ms, ms[1:] + [(len(t), 1e4)]):
                cols.append((x, len(new))); edge[len(new)] = max([c[1] + c[3] for c in rows[i][6] if x <= c[1] < x2])
                new.append(t[n + 1:n2].strip().translate(sub)); old.append(bare(new[-1]))
            for j in range(i + 1, R[a + 1] if a + 1 < len(R) else len(rows)):
                x, t, x1, at = rows[j][0], rows[j][1], rows[j][2], rows[j][6]; b = bare(t)
                if not b or x > 400 or not bare(q['opts'][len(old) - 1]).startswith(old[-1] + b):      # 頁首、說明文字；最後一個選項後面的短文
                    if a + 1 < len(R) and b and x <= 400 and not NOT_BODY.match(b) and not re.fullmatch(r'[\d、\-]{5,}', b):
                        ok = False
                    if a + 1 < len(R):
                        continue
                    break
                old[-1] += b
                k = [0]
                for cx, _ in cols[1:]:                         # 每一欄從這一行的第幾個字開始：欄的分界前面要有空，不然是整行的字
                    n = next((n for n, c in enumerate(at or []) if c[1] >= cx - 5), None)
                    k.append(n)
                wrap = len(cols) > 1 and k[1] is None and rows[j - 1][2] > right - 18 and x < cols[0][0] + 25      # 上一行排到右邊界：是最後一個選項換行
                if at is None or len(cols) < 2 or wrap or any(n and at[n][1] - at[n][2] < .8 * at[n][3] for n in k[1:]):
                    new[-1] = glue(new[-1], t.strip().translate(sub))
                    continue
                end, lim = len(at), right + 12
                for (cx, o), n in reversed(list(zip(cols, k))):
                    if n is not None and n < end:
                        piece = t[at[n][0]:at[end][0] if end < len(at) else len(t)].strip('＿ ').translate(sub)
                        if piece:                              # 沒排滿就換行的（借、貸各一行）：空一格
                            new[o] = glue(new[o] + ('' if edge[o] > lim - 1.8 * at[n][3] or not new[o] or new[o][-1] == ' ' else ' '), piece)
                            edge[o] = at[end - 1][1] + at[end - 1][3]
                        end = n
                    lim = cx
        if ok and new != q['opts'] and sorted(bare(''.join(new))) == sorted(bare(''.join(q['opts']))) and any(bare(m) != bare(o) for m, o in zip(new, q['opts'])):
            q['opts'] = new


TURN = re.compile(r'\s*[（(]請(?:接背面|接第?.{1,3}頁|續背面|翻頁)[）)](?:\s*\d{2,3}\s*年.{0,60}(?:考試|全一張).{0,20})?\s*$')   # 印在頁尾、接在最後一個選項後面的字
NOTICE = re.compile(r'^[①②]?\s*(?:本測驗試題為單一選擇題|本試題為單一選擇題)[^。]{0,60}。\s*')      # 題號是圖片的試卷：注意事項接在第 1 題前面


def gaiji(q):
    """自造字換成一般的字。題號做成一個字、放在題目最前面的，拿掉"""
    if q.get('no') == 1:
        q['q'] = NOTICE.sub('', q['q'])
    if STEM_NO.match(q['q']) and ord(q['q'][0]) - 0xe0c5 == q.get('no'):
        q['q'] = q['q'][1:].lstrip()
    swap = lambda s: ''.join(GAIJI.get(c, c) for c in s)
    q['q'], q['opts'] = swap(q['q']), [swap(o) for o in q['opts']]
    q['opts'] = [re.sub(rf'^\({a}\)\s*(?=\S)', '', o) for a, o in zip('ABCDE', q['opts'])] + q['opts'][5:]      # 選項代號印了兩次
    q['opts'] = [TURN.sub('', o) for o in q['opts']]
    if q.get('passage'):
        q['passage'] = swap(q['passage'])


def unmark(mcq):
    """收不成一行的算式留有記號、字型沒寫是什麼字的（寫成 □）：標成要看原始試卷，記號拿掉"""
    lost = re.compile(r'\(cid:\d+\)|\x00')
    for q in mcq:
        gaiji(q)

    def tidy(s):
        s = lost.sub('□', s.replace(HARD, '').replace(ROW, ''))
        return unicodedata.normalize('NFC', s) if re.search('[\u0302-\u0305]', s) else s

    for q in mcq:
        t = q['q'] + ''.join(q['opts']) + (q.get('passage') or '')
        if HARD in t or lost.search(t):
            q['fig'] = True
        q['q'] = tidy(q['q'])
        q['opts'] = [tidy(re.sub(f'\\s*\\n?{ROW}', ' ／ ', o).strip(' ／').replace(BAR, '　') if ROW in o else o) for o in q['opts']]
        if q.get('fig'):                                      # 選項頭尾的大空格是圖的位置
            q['opts'] = [re.sub('^(?:＿＿＿)+|(?:＿＿＿)+$', '', o).strip() for o in q['opts']]
        if q.get('passage'):
            q['passage'] = tidy(q['passage'])
    return mcq


GROUP_RE = re.compile(r'^請(?:依|閱讀)下(?:文|列短文|列文章)?.*?回答第\s*(\d+)\s*題(?:至|到|～|~|-)第?\s*(\d+)\s*題')


def parse_unnumbered(rows, opt_x, is_opt, pua, OPT_RE):
    """題號是圖片的試卷：題幹＝上一題選項之後、下一組選項之前的文字；支援題組（克漏字、閱讀測驗）。"""
    mcq, cur, opt, buf, group = [], None, None, [], None
    body = sorted(r[2] for r in rows if r[0] < 400)
    right, last = body[int(len(body) * .97)] if body else 0, None      # 右邊界、上一行

    def add_opts(s):
        nonlocal opt
        if pua:
            for piece in re.split('(?=[' + ''.join(OPT_MARKS) + '])', s):
                if piece and piece[0] in OPT_MARKS:
                    cur['opts'].append(piece[1:].strip()); opt = len(cur['opts']) - 1
        else:
            for piece in re.split(r'\s+(?=(?!E[.．]\s*coli\b)[A-E][.．])', s):
                m = OPT_RE.match(piece)
                if m:
                    cur['opts'].append(piece[m.end():].strip()); opt = len(cur['opts']) - 1
                elif opt is not None:
                    cur['opts'][opt] = glue(cur['opts'][opt], piece)

    def join(ls):
        out = ''
        for _, t in ls:
            if out and (t.startswith('「') or out.endswith('」') or in_table(out, t)):
                out += '\n' + t
            else:
                out += ('' if not out or out.endswith(('-', '—')) else ' ' if t[:1].isascii() and out[-1:].isascii() or need_space(out, t) else '') + t
        return out

    for ri, r in enumerate(rows):
        x, t = r[0], r[1]
        s = t.strip().translate(str.maketrans(SUB_MARKS))
        ns = re.sub(r'^[①②③④⑤⑥]', '', s.replace(' ', ''))
        if x > 400 or NOT_BODY.match(ns) or re.fullmatch(r'[\d、\-]{5,}', s):
            continue
        prev, last = last, r
        gm = GROUP_RE.match(ns)
        if gm:
            group = {'from': int(gm.group(1)), 'to': int(gm.group(2)), 'text': None}
            buf, cur, opt = [], None, None
            continue
        if is_opt(s):
            starting = cur is None or len(cur['opts']) >= 4 and not (cur['opts'] and s.lstrip()[:1] in ('\ue190', 'E'))
            if starting:
                no = len(mcq) + 1
                if group and no > group['to']:
                    group = None
                stem_ls, passage = buf, None
                if group and group['from'] <= no <= group['to']:
                    if group['text'] is None:                       # 這個題組的第一題：buf 裡是短文（＋題幹）
                        whole = join(buf)
                        if re.search(r'(?<!\d)' + str(group['from']) + r'(?!\d)', whole) or not buf:
                            group['text'], stem_ls = whole, []          # 克漏字：短文裡有空格編號，沒有題幹
                        else:                                         # 閱讀測驗：最後一段是題幹
                            k = max([i for i, (bx, _) in enumerate(buf) if bx >= opt_x - 2] or [0])
                            group['text'], stem_ls = join(buf[:k]), buf[k:]
                    passage = group['text']
                cur = {'no': no, 'q': join(stem_ls) if stem_ls else '', 'opts': [], '_r': []}
                if passage:
                    cur['passage'] = passage
                    if not cur['q']:
                        cur['q'] = f'（題組第 {no} 題：依上方短文作答）'
                mcq.append(cur); buf, opt = [], None
            cur['_r'].append(ri)
            add_opts(s)
            continue
        if cur is not None and opt is not None and len(cur['opts']) < 4 and x > opt_x + 2 and not buf:
            cur['opts'][opt] = glue(cur['opts'][opt], s)            # 選項換行
            continue
        if cur is not None and opt is not None and len(cur['opts']) >= 4 and x > opt_x + 2 and not buf:
            if '_cut' in cur or prev is not None and not is_full(prev, r, right):     # 上一行沒排滿就換行：可能是下一題的短文，先記著
                cur.setdefault('_cut', (cur['opts'][opt], []))[1].append(r)
            cur['opts'][opt] = glue(cur['opts'][opt], s)            # 最後一個選項換行
            continue
        buf.append((x, s))
    return mcq


def answer_notes(note):
    """更正答案的備註 → {題號: 答案}。例如「第3題一律給分，第5題答A或B者均給分，第9題答C給分。」

    每一題只看自己那一句：從「第 N 題」到下一個「第 N 題」為止。不能用逗號切，因為「除未作答者不給分外，其餘均給分」中間也有逗號，
    而且全形逗號轉成半形以後會切不開（以前就是這樣，前面的題會混進後面題的答案）。"""
    note = re.sub(r'\s+', '', unicodedata.normalize('NFKC', note))
    out, refs = {}, list(re.finditer(r'第0*(\d{1,3})題', note))
    wait = []                                               # 「第2題、第5題一律給分」：前面的題號後面沒有說明，跟下一題同一句
    for i, m in enumerate(refs):
        clause = note[m.end():refs[i + 1].start() if i + 1 < len(refs) else len(note)]
        wait.append(int(m.group(1)))
        if not re.search(r'[A-E]|給分', clause):
            continue
        groups = re.findall(r'[A-E]+', clause)
        if not groups:                                      # 一律給分、除未作答者不給分外其餘均給分
            a = '送分'
        elif '複選' in clause:                              # 複選題要整組對，例如「複選ADE或複選AE給分」
            a = '或'.join(dict.fromkeys(groups))
        else:                                               # 單選題「答A或B或AB者均給分」：選 A 或選 B 都算對
            one = [g for g in groups if len(g) == 1]
            a = '或'.join(dict.fromkeys(one or groups))
        for n in wait:
            out[n] = a
        wait = []
    return out


def parse_answers(path):
    t = unicodedata.normalize('NFKC', pdftext(path, layout=True))   # 全形 Ｂ、＃ → B、#
    info = {}
    m = re.search(r'考試名稱：\s*(.+)', t)
    if m:
        info['exam'] = m.group(1).strip()
    m = re.search(r'試題代號[:：]\s*(\d+)', t)
    if m:
        info['code'] = m.group(1)
    head = t[:t.find('類科') if '類科' in t[:800] else 400]  # 考試名稱裡的年度（可能有兩個：「108年…及108年…」）
    info['years'] = sorted({int(y) for y in re.findall(r'(?<!\d)(\d{2,3})\s*年', head)})
    lines0 = t.split('\n')                                  # 科目名稱：排版時可能在標籤的上一行、同一行或跨好幾行
    for i, ln in enumerate(lines0):
        if '科目名稱' in ln:
            j0 = i - 1 if i and lines0[i - 1].strip() and not re.search(r'名稱[:：]', lines0[i - 1]) else i
            blk = []
            for ln2 in lines0[j0:i + 6]:
                if re.search(r'題數|標準答案|題號', ln2):
                    break
                blk.append(re.sub(r'科目名稱[:：]?', '', ln2))
            info['subject'] = ''.join(blk)
            break
    ans = {}
    lines = t.split('\n')
    for i, ln in enumerate(lines):
        st = ln.strip()
        if st.startswith('題號') or st.startswith('題序'):
            nos = [int(x) for x in re.findall(r'第\s*(\d+)\s*題', st)] or [int(x) for x in re.findall(r'\b(\d{1,3})\b', st)]
            for j in range(i + 1, min(i + 3, len(lines))):
                if lines[j].strip().startswith('答案'):
                    toks = lines[j].strip()[2:].split()
                    for n, a in zip(nos, toks):
                        ans[n] = a
                    break
    # 「#」＝有更正，內容在備註，例如「第6題一律給分」「第12題答A或B者均給分」
    nm = list(re.finditer(r'備\s*註\s*[:：]', t))          # 取最後一個「備註：」，避開「詳見備註」
    notes = answer_notes(t[nm[-1].end():]) if nm else {}
    for n in [n for n, a in ans.items() if '#' in a]:
        ans[n] = notes.get(n, '#')
    info['answers'] = ans
    info['ranges'] = []
    for kind, label in (('single', '單選'), ('multi', '複選')):
        m = re.search(label + r'題數[:：]\s*(\d+)題(?:\(第(\d+)~(\d+)題\))?', t)
        pm = re.search(label + r'每題配分[:：]\s*([\d.]+)', t)
        if m:
            lo, hi = (int(m.group(2)), int(m.group(3))) if m.group(2) else (1, int(m.group(1)))
            info['ranges'].append({'kind': kind, 'from': lo, 'to': hi, 'pts': float(pm.group(1)) if pm else None})
    return info


def build_law_matcher(index_path):
    idx = json.load(open(index_path, encoding='utf-8'))
    names = {l['n'] for l in idx['laws'] if not l['x']}
    # 簡稱：「憲法增修條文第10條」不能被當成「憲法第10條」，所以全部名稱一起由長到短排
    extra = {'憲法增修條文': '中華民國憲法增修條文', '增修條文': '中華民國憲法增修條文', '憲法': '中華民國憲法', '刑法': '中華民國刑法'}
    alt = '|'.join(re.escape(n) for n in sorted(names | set(extra), key=len, reverse=True))
    num = r'(\d+|[零〇一二兩三四五六七八九十百千]+)'
    # 法規名稱可省略：「第 21 條」沿用前面最近提到的法規
    rx = re.compile(rf'({alt}|同法|本法)?(?:\s*第\s*{num}\s*條(?:\s*之\s*{num})?(?:\s*第\s*{num}\s*項)?)|({alt})')

    def find(text):
        refs, seen, last = [], set(), None
        for m in rx.finditer(text):
            if m.group(5):                       # 只有法規名稱
                law = extra.get(m.group(5), m.group(5)); last = law
                if law not in seen:
                    seen.add(law); refs.append({'q': law, 'law': law, 'art': None})
                continue
            law = m.group(1) or '同法'
            if law in ('同法', '本法'):
                if not last or not m.group(2):
                    continue
                law = last
            law = extra.get(law, law)
            last = law
            if m.group(2):
                art = str(cn2num(m.group(2))) + ('-' + str(cn2num(m.group(3))) if m.group(3) else '')
                key = law + art
            else:
                art, key = None, law
            if key in seen:
                continue
            seen.add(key)
            refs.append({'q': key, 'law': law, 'art': art})
        # 有具體條號時，就不另外列同一部法的「整部」標籤
        with_art = {r['law'] for r in refs if r['art']}
        return [r for r in refs if r['art'] or r['law'] not in with_art]
    return find


def _norm_subject(s):
    return re.sub(r'[\s（）()\[\]【】、，,・·:：;；]', '', unicodedata.normalize('NFKC', s or ''))


def check_pair(paper, ans, expect_subject=None, expect_year=None):
    """確認答案檔和試題是同一份：年度要相同；再比試題代號，答案檔沒印代號時改比科目名稱。回傳問題說明或 None。"""
    yr, ay = expect_year or paper.get('year'), ans.get('years') or []
    if yr and ay and yr not in ay:
        return f'答案檔是 {"、".join(map(str, ay))} 年的，這份試題是 {yr} 年，可能配錯答案'
    ac, qc = ans.get('code'), set(paper.get('codes') or [])
    if ac and qc:
        return None if ac in qc else f'答案檔的試題代號 {ac} 跟試題上的代號（{"、".join(sorted(qc)[:6])}）對不上，可能配錯答案'
    want, got = _norm_subject(expect_subject), _norm_subject(ans.get('subject'))
    if want and got:
        # 答案檔的科目常被截斷、或前面黏著類科名稱（例如「警察人員航海組 海巡法規概要(包括…」）：
        # 只要官方科目名稱的前 8 個字完整出現在答案檔的科目裡，就當成同一科
        return None if (want in got or (len(got) >= 4 and got in want) or (len(want) >= 8 and want[:8] in got)) else \
            f'答案檔的科目「{(ans.get("subject") or "").strip()[:30]}」跟這份試題不同，可能配錯答案'
    if ac or qc:                                   # 只有一邊有代號、又沒有科目名稱可比：無法確認，但也沒有矛盾
        return None
    return '答案檔沒有試題代號也沒有科目名稱，無法確認是同一份試題'


def balance_scores(essays, mcq_pts):
    """整份加起來不是 100 分時，換一種讀法再加一次：「（10分，需有計算過程）」「（列舉5項，10分）」「（各6分，③8分）」。
    每一題只在讀得出別的分數時才換，而且要剛好湊成 100、只有一種湊法，才會改。"""
    if not essays or sum(e['score'] or 0 for e in essays) + mcq_pts == 100:
        return
    from itertools import product
    cand = []
    for e in essays:
        t = re.sub(r'(?<=\d)\s+(?=分)', '', e['text'])
        c = {e['score'], sum(int(x) for x in re.findall(r'(\d+)分', t))}
        n = 0
        for g in re.findall(r'[（(]([^（()）]*\d+分[^（()）]*)[）)]', t):
            m = re.search(r'共計?(\d+)分', g)
            n += int(m.group(1)) if m else int(re.findall(r'(\d+)分', g)[-1])
        cand.append([x for x in c | {n} if x and x <= 100] or [None])
    if len(essays) > 12 or any(None in c for c in cand):
        return
    ok = [x for x in product(*cand) if sum(x) + mcq_pts == 100]
    if len(set(ok)) == 1:
        for e, x in zip(essays, ok[0]):
            e['score'] = x


def build_paper(qpdf, apdf, find, expect_subject=None, expect_year=None, essay_only=False):
    """解析一份試卷（apdf 可為 None：純申論）。回傳 (paper, problems)。problems 為空代表通過檢查。
    expect_subject：官方清單上的科目名稱，答案檔沒印試題代號時用來確認配對。essay_only：官方清單上是申論題，也沒有答案檔。"""
    paper = parse_questions(qpdf, essay_only)
    ans = parse_answers(apdf) if apdf else {'answers': {}, 'ranges': []}
    problems = []
    if apdf and paper['mcq']:
        why = check_pair(paper, ans, expect_subject, expect_year)
        if why:
            problems.append(why)
    if ans.get('code'):                            # 以答案檔的試題代號為準（試卷上常有多個代號）
        paper['code'] = ans['code']
    paper['exam'] = ans.get('exam', paper.get('title', ''))
    for e in paper['essays']:
        for k in ('text', 'passage'):
            if e.get(k):
                e[k] = tidy_en(e[k])
        e['refs'] = find(e['text'])
    for q in paper['mcq']:
        q['q'], q['opts'] = tidy_en(q['q']), [tidy_en(o) for o in q['opts']]
        if q.get('passage'):
            q['passage'] = tidy_en(q['passage'])
        q['ans'] = ans['answers'].get(q['no'])
        rg = next((r for r in ans['ranges'] if r['from'] <= q['no'] <= r['to']), None)
        q['multi'] = bool(rg and rg['kind'] == 'multi') or bool(q['ans'] and re.fullmatch(r'[A-E]{2,5}', q['ans']))
        q['pts'] = rg['pts'] if rg else None
        q['refs'] = find(q['q'] + ' ' + ' '.join(q['opts']))
    def ans_fits(q):                               # 答案的字母不能超出選項數（例如只有 4 個選項卻答 E）
        return all('ABCDE'.index(c) < len(q['opts']) for c in re.findall(r'[A-E]', q['ans'] or ''))
    bad = [q['no'] for q in paper['mcq']
           if len(q['opts']) not in (4, 5) or (not q['multi'] and len(q['opts']) != 4) or not q['ans'] or q['ans'] == '#'
           or not ans_fits(q)]
    if bad and len(bad) <= max(1, len(paper['mcq']) // 10) and len(paper['mcq']) >= 5:
        for q in paper['mcq']:                     # 一成以內的題目有問題：標示後照樣上架
            if q['no'] in bad:
                q['broken'] = True
                need = 5 if q['multi'] else 4
                q['opts'] = (q['opts'] + ['（選項請看原始試卷）'] * need)[:max(need, len(q['opts']))]
        paper['broken'] = bad
    elif bad:
        problems.append(f'第 {bad[:10]} 題選項或答案不完整')
    # 題號要一一對上（不只是題數相同）：答案檔有第 1～N 題，試題也要剛好是第 1～N 題
    off = set(ans['answers']) ^ {q['no'] for q in paper['mcq']}
    if apdf and off and not (paper.get('broken') and len(off) <= len(paper['broken'])):
        problems.append(f'答案 {len(ans["answers"])} 題，試題解析出 {len(paper["mcq"])} 題'
                        + (f'（題號對不上：{sorted(off)[:8]}）' if len(ans['answers']) == len(paper['mcq']) else ''))
    paper.pop('codes', None)
    if not paper['mcq'] and not paper['essays']:
        problems.append('解析不出任何題目（可能是掃描檔）')
    if essay_only and any(re.search(r'\(A\)\s*\(A\)\s*\(A\)', e['text']) for e in paper['essays']):
        problems.append('題目裡的 (A)(B)(C) 代號在 PDF 裡都是同一個字，分不出來')
    balance_scores(paper['essays'], sum(q.get('pts') or 0 for q in paper['mcq']) if paper['mcq'] else 0)
    return paper, problems


def main(qpdf, apdf, index_path, out):
    find = build_law_matcher(index_path)
    paper, problems = build_paper(qpdf, apdf if apdf not in ('', '-') else None, find)
    with open(out, 'w', encoding='utf-8') as f:
        json.dump(paper, f, ensure_ascii=False, indent=1)
    print(f"{paper.get('title','')} {paper.get('subject','')}：申論 {len(paper['essays'])} 題、測驗 {len(paper['mcq'])} 題"
          + (f"；需人工檢查：{'；'.join(problems)}" if problems else '；全部選項與答案都對上'))


if __name__ == '__main__':
    main(*sys.argv[1:5])
