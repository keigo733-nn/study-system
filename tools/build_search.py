#!/usr/bin/env python3
"""
題目搜尋的索引：把每一題的文字拆成兩個字、兩個字，記下「這兩個字出現在哪幾題」。
網站是靜態的，沒有主機可以查；手機打「信賴保護」時，只要抓「信賴、賴保、保護」這三個小檔，就知道是哪幾題。

  python3 tools/build_search.py docs/exams [--full]

輸出（docs/exams/s/）：
  index.json          目錄：有哪幾塊（seg）、每塊幾題、太常見所以不收的字
  <塊>/m.json         這一塊有哪些試卷、各幾題（題目的流水號 → 哪份試卷第幾題）
  <塊>/<編號>.bin     兩個字 → 題目流水號（差值，變長整數）
  ../../data/search_state.json.gz   每份試卷的文字指紋，用來判斷哪幾份要重做（網站用不到）

更新：舊的塊不動，只把新試卷、文字改過的試卷放進最後一塊重做，所以每次只多幾百 KB。
最後一塊累積到 SEAL 份就封存，下次開新的一塊。只有改答案（更正答案）不用重做。
"""
import collections, gzip, hashlib, json, os, re, shutil, sys, time, unicodedata

V = 1                                   # 拆字或檔案格式改了就加 1，會整份重做（網頁的 qsearch 也要一起改）
SEAL = 3000                             # 最後一塊滿幾份就封存
DROP = set('的之於及或與')               # 含這些字的不收：太常見，查別的字就夠了（查到後還會核對原文）
STOP_RATE = 0.03                        # 出現在 3% 以上題目裡的（下列、何者…）不收
SHARD = 22000                           # 每個小檔大約多大（bytes）
SAME = str.maketrans('臺佔裏着爲羣啓衆', '台占裡著為群啟眾')
UNIT = re.compile(r'[\u3400-\u9fff]|[a-z]+|[0-9]+|\s+|.', re.S)
BANKS = ('', 'moea', 'post')


def norm(t):
    return unicodedata.normalize('NFKC', t or '').lower().translate(SAME)


def tokens(text, out):
    """中文：相鄰兩個字；英文：整個單字（去掉字尾 s）；數字：跟前後的中文字黏在一起（第184、184條），三位數以上自己也算一個。
    標點會斷開，空白和換行不會。"""
    prev = None
    for u in UNIT.findall(norm(text)):
        c = u[0]
        if '\u3400' <= c <= '\u9fff':
            if prev and prev not in DROP and c not in DROP:
                out.add(prev + c)
            prev = c
        elif 'a' <= c <= 'z':
            if len(u) > 1:
                out.add(u[:-1] if len(u) > 3 and u[-1] == 's' else u)
            prev = None
        elif '0' <= c <= '9':
            if prev and prev not in DROP and not prev[0].isdigit():
                out.add(prev + u)
            if len(u) >= 3:
                out.add(u)
            prev = u
        elif not c.isspace():
            prev = None
    return out


def thash(t):
    """跟網頁裡的同一個算法：前面幾個 bit 決定放哪個檔，後 16 bit 當成這個字的代號"""
    h = 0x811c9dc5
    for c in t:
        h = ((h ^ ord(c)) * 16777619) & 0xffffffff
    h ^= h >> 15; h = (h * 0x2c1b3c6d) & 0xffffffff
    h ^= h >> 12; h = (h * 0x297a2d39) & 0xffffffff
    return h ^ (h >> 15)


def varint(n, out):
    while n > 127:
        out.append(n & 127 | 128); n >>= 7
    out.append(n)


def parts(paper):
    """每一題要收的文字：選擇題在前、申論題在後，順序跟試卷檔一樣"""
    for q in paper.get('mcq', []):
        yield [q.get('q', '')] + list(q.get('opts') or []) + [q.get('passage', '')]
    for e in paper.get('essays', []):
        yield [e.get('text', ''), e.get('passage', '')]


def live_papers(root):
    """題庫目錄裡的每一份試卷 → {id: (檔案, 科目, 年度)}"""
    out = {}
    for b in BANKS:
        f = os.path.join(root, b, 'index.json')
        if not os.path.exists(f):
            continue
        d = json.load(open(f, encoding='utf-8'))
        for r in d['papers']:
            out[r[0]] = (os.path.join(root, b, 'p', r[0] + '.json'), re.sub(r'[（(][^）)]*[）)]|\s', '', r[2]), d['exams'][r[1]][1])
    return out


def build_seg(root, live, ids, name, stop):
    """做一塊。stop＝None 表示第一次，順便算出太常見的字。回傳 (目錄資料, stop)"""
    ids = sorted(ids, key=lambda i: (live[i][1], live[i][2], i))      # 同科目排在一起：題號的差值小，檔案就小
    post, n, m, e = collections.defaultdict(list), 0, [], []
    for pid in ids:
        paper = json.load(open(live[pid][0], encoding='utf-8'))
        a, b = paper.get('mcq', []), paper.get('essays', [])
        m.append(len(a) if [q['no'] for q in a] == list(range(1, len(a) + 1)) else [q['no'] for q in a])
        e.append(len(b) if [x['no'] for x in b] == list(range(1, len(b) + 1)) else [x['no'] for x in b])
        for ps in parts(paper):
            s = set()
            for t in ps:
                if t:
                    tokens(t, s)
            for x in s:
                post[x].append(n)
            n += 1
    if stop is None:
        stop = sorted(t for t, v in post.items() if len(v) > n * STOP_RATE)
    for t in stop:
        post.pop(t, None)
    enc = {}
    for t, v in post.items():
        o, p = bytearray(), -1
        for x in v:
            varint(x - p - 1, o); p = x
        enc[t] = o
    k = 1
    while k < 4096 and sum(map(len, enc.values())) / k > SHARD:
        k *= 2
    shard = [collections.defaultdict(list) for _ in range(k)]
    for t in enc:
        h = thash(t); shard[h & (k - 1)][h >> 16].append(t)
    d = os.path.join(root, 's', name); shutil.rmtree(d, ignore_errors=True); os.makedirs(d)
    size = 0
    for i, sh in enumerate(shard):
        head, body = bytearray(), bytearray(); varint(len(sh), head)
        for fp in sorted(sh):
            ts = sh[fp]
            if len(ts) == 1:
                o = enc[ts[0]]
            else:                                                    # 兩個字剛好同代號：合在一起，查到後核對原文就會剔掉
                o, p = bytearray(), -1
                for x in sorted(set().union(*(post[t] for t in ts))):
                    varint(x - p - 1, o); p = x
            head += fp.to_bytes(2, 'little'); varint(len(o), head); body += o
        with open(os.path.join(d, f'{i:x}.bin'), 'wb') as f:
            f.write(head + body)
        size += len(head) + len(body)
    with open(os.path.join(d, 'm.json'), 'w', encoding='utf-8') as f:
        json.dump({'p': ids, 'm': m, 'e': e}, f, separators=(',', ':'))
    print(f'  {name}：{len(ids)} 份、{n} 題、{len(enc)} 組字、{k} 個檔，共 {size / 1e6:.1f} MB')
    return {'id': name, 'k': k, 'n': n, 'papers': len(ids)}, stop


def main(root, full=False):
    t0, sdir = time.time(), os.path.join(root, 's')
    mf, sf = os.path.join(sdir, 'index.json'), os.path.join(root, '..', '..', 'data', 'search_state.json.gz')
    try:
        man = json.load(open(mf, encoding='utf-8')); st = json.loads(gzip.open(sf).read())
        if man['v'] != V or set(st) != {s['id'] for s in man['segs']}:
            raise ValueError
    except (OSError, ValueError, KeyError):
        man, st = {'v': V, 'segs': []}, {}
    live, hs = live_papers(root), {}
    for pid, (f, _, _) in list(live.items()):
        try:
            paper = json.load(open(f, encoding='utf-8'))
        except (OSError, ValueError):
            del live[pid]; continue
        hs[pid] = hashlib.md5('\n'.join('\t'.join(p) for p in parts(paper)).encode()).hexdigest()[:10]
    sealed = [s for s in man['segs'] if s.get('sealed')]
    dead = sum(1 for s in sealed for p, h in st[s['id']].items() if hs.get(p) != h)
    if full or not sealed or dead > sum(s['papers'] for s in sealed) * .3:
        man, st, sealed = {'v': V, 'segs': []}, {}, []
        print('題目搜尋：整份重做')
        seg, stop = build_seg(root, live, list(live), 'a' + time.strftime('%y%m%d') + hashlib.md5(json.dumps(hs, sort_keys=True).encode()).hexdigest()[:6], None)
        seg['sealed'] = 1; segs, new = [seg], {seg['id']: hs}
    else:
        stop, segs, new, have = man['stop'], [], {}, set()
        for s in sealed:
            old = st[s['id']]; good = {p for p, h in old.items() if hs.get(p) == h and p not in have}
            have |= good; s = {k: v for k, v in s.items() if k != 'dead'}
            gone = sorted(set(old) - good)
            if gone:
                s['dead'] = gone                                     # 文字改過、下架的：這一塊的不算，改看後面那一塊
            segs.append(s); new[s['id']] = old
        rest = {p: h for p, h in hs.items() if p not in have}
        if rest:
            name = 'b' + hashlib.md5(json.dumps(rest, sort_keys=True).encode()).hexdigest()[:8]
            cur = next((s for s in man['segs'] if s['id'] == name), None)
            if not cur or not os.path.exists(os.path.join(sdir, name, 'm.json')):
                print(f'題目搜尋：新增、改過的 {len(rest)} 份')
                cur, _ = build_seg(root, live, list(rest), name, stop)
            if len(rest) >= SEAL:
                cur['sealed'] = 1
            segs.append(cur); new[name] = rest
    out = {'v': V, 'stop': stop, 'n': sum(s['n'] for s in segs), 'segs': segs}
    text = json.dumps(out, ensure_ascii=False, separators=(',', ':'))
    if not os.path.exists(mf) or open(mf, encoding='utf-8').read() != text or full:
        with open(mf, 'w', encoding='utf-8') as f:
            f.write(text)
        os.makedirs(os.path.dirname(sf), exist_ok=True)
        with open(sf, 'wb') as f:
            f.write(gzip.compress(json.dumps(new, sort_keys=True, separators=(',', ':')).encode(), mtime=0))
        for d in os.listdir(sdir):                                   # 清掉不用的舊塊
            if os.path.isdir(os.path.join(sdir, d)) and d not in {s['id'] for s in segs}:
                shutil.rmtree(os.path.join(sdir, d))
        print(f'題目搜尋：更新完成（{time.time() - t0:.0f} 秒）')
    else:
        print(f'題目搜尋：沒有變動（{time.time() - t0:.0f} 秒）')


if __name__ == '__main__':
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    main(args[0] if args else os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'docs', 'exams'), '--full' in sys.argv)
