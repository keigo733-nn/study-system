#!/usr/bin/env python3
"""
從維基文庫抓憲法法庭判決（憲判字）原始碼，存成 build_xp_wiki.py 讀得懂的 JSON。

憲法法庭官網常維護、也會擋國外主機，所以改用維基文庫（GitHub 雲端就能抓，不用開 Mac）。
用法：python3 tools/fetch_xp_wiki.py /tmp/xp_wiki   → 產生 /tmp/xp_wiki/x_01.json、x_02.json…
"""
import json, os, re, sys, time, urllib.parse, urllib.request

API = 'https://zh.wikisource.org/w/api.php'
UA = 'baizhi-liufa/1.0 (https://keigo733-nn.github.io/study-system/)'
TITLE = re.compile(r'^憲法法庭\d{3}年憲判字第\d+號判決$')


def get(params):
    params = dict(params, format='json', formatversion='2')
    url = API + '?' + urllib.parse.urlencode(params)
    for i in range(6):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': UA}), timeout=60) as r:
                return json.load(r)
        except Exception as e:
            wait = 30 * (i + 1)
            ra = getattr(e, 'headers', None) and e.headers.get('Retry-After')
            if ra and ra.isdigit():
                wait = max(wait, int(ra))
            print(f'  連線失敗，{wait} 秒後重試：{e}', flush=True)
            time.sleep(wait)
    raise SystemExit('維基文庫連不上，這次先不更新')


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else '/tmp/xp_wiki'
    os.makedirs(out, exist_ok=True)
    titles, cont = [], {}
    while True:
        d = get(dict({'action': 'query', 'list': 'allpages', 'apprefix': '憲法法庭', 'aplimit': '500'}, **cont))
        titles += [p['title'] for p in d['query']['allpages'] if TITLE.match(p['title'])]
        if 'continue' not in d:
            break
        cont = d['continue']
    print(f'維基文庫上有 {len(titles)} 號憲判字', flush=True)
    if not titles:
        raise SystemExit('一號都沒找到，可能維基文庫改版了，這次先不更新')
    for i in range(0, len(titles), 10):
        batch = titles[i:i + 10]
        d = get({'action': 'query', 'prop': 'revisions', 'rvprop': 'content', 'rvslots': 'main', 'titles': '|'.join(batch)})
        with open(os.path.join(out, f'x_{i // 10 + 1:02d}.json'), 'w', encoding='utf-8') as f:
            json.dump(d, f, ensure_ascii=False)
        time.sleep(5)
    print('抓完了', flush=True)


if __name__ == '__main__':
    main()
