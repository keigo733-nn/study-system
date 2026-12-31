#!/usr/bin/env python3
"""考試行事曆 → 可以訂閱的 .ics（手機行事曆會自己定時回來看有沒有更新）

用法：python3 make_ics.py docs/guoying/exams.json docs/guoying/ics
國考、技檢讀行事曆網站的 exam-calendar-NNN.json；讀不到就用 data/exam-calendar.json 那一份；兩邊都沒有，原本的檔案不動。
"""
import datetime as dt, json, os, re, sys, urllib.request
CAL = 'https://keigo733-nn.github.io/calendar/'
FILES = {'公務': ('gongwu', '國考（公務人員）'), '專技': ('zhuanji', '國考（專技人員）'), '國營': ('guoying', '國營招考'), '銀行': ('bank', '公股銀行招考'), '捷運': ('metro', '捷運招考'), '教師': ('teacher', '教師考試'), '技檢': ('jijian', '技能檢定'), '升學': ('school', '升學考試'), 'toeic': ('toeic', '多益'), 'gept': ('gept', '全民英檢')}
SPLIT = ('普考', '高考三級')

def esc(s): return re.sub(r'([\\;,])', r'\\\1', str(s)).replace('\n', '\\n')
def fold(line):
    """一行最多 75 個位元組，中文字不能切一半"""
    out, cur, n = [], '', 0
    for ch in line:
        b = len(ch.encode())
        if n + b > 73: out.append(cur); cur, n = ' ', 1
        cur += ch; n += b
    return '\r\n'.join(out + [cur])

def events(e):
    s, gy = e.get('signup') or {}, e['group'] in ('國營', '銀行', '捷運'); L = []
    if s.get('from'):
        end = s.get('close') or (0 if gy or e['group'] in ('教師', '升學', '語言') else 17); L.append(('s', '開始報名', s['from'], s['from']))
        if s['to'] != s['from']: L.append(('t', '報名截止' + {17: '（下午 5 點）', 24: '（半夜 12 點）'}.get(end, ''), s['to'], s['to']))
    own = [x for x in e.get('stages') or [] if x['label'] in SPLIT]; x = e.get('exam') or {}
    if own: L += [('x' + str(i), o['label'] + ' 考試', o['from'], o['to']) for i, o in enumerate(own)]
    elif x.get('from'): L.append(('x', '筆試' if gy else '學科測試' if e['group'] == '技檢' else '考試', x['from'], x.get('to') or x['from']))
    return L

def ics(name, exams, stamp):
    L = ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//baizhi//exam calendar//ZH-TW', 'CALSCALE:GREGORIAN', 'METHOD:PUBLISH', 'X-WR-CALNAME:' + esc('白紙行事曆：' + name), 'X-WR-TIMEZONE:Asia/Taipei', 'REFRESH-INTERVAL;VALUE=DURATION:PT12H', 'X-PUBLISHED-TTL:PT12H']
    for e in exams:
        for k, what, a, b in events(e):
            end = (dt.date.fromisoformat(b) + dt.timedelta(1)).strftime('%Y%m%d'); note = ('（預定）日期還可能調整。' if e.get('tentative') else '') + '報名前請看官方公告：' + e['source'] + '\n白紙行事曆：' + CAL
            L += ['BEGIN:VEVENT', f'UID:{e["id"]}-{k}@baizhi-calendar', 'DTSTAMP:' + stamp, 'DTSTART;VALUE=DATE:' + a.replace('-', ''), 'DTEND;VALUE=DATE:' + end, 'SUMMARY:' + esc(f'{e["y"]} 年 {e["name"]}　{what}'), 'DESCRIPTION:' + esc(note), 'URL:' + e['source'], 'TRANSP:TRANSPARENT']
            if k in ('s', 't'): L += ['BEGIN:VALARM', 'ACTION:DISPLAY', 'DESCRIPTION:' + esc(f'{e["name"]} {what}'), 'TRIGGER:-PT15H', 'END:VALARM']     # 前一天早上 9 點提醒
            L.append('END:VEVENT')
    if not any(x == 'BEGIN:VEVENT' for x in L):      # 空的行事曆有些手機不給訂閱，放一則說明
        d = dt.date(int(stamp[:4]), int(stamp[4:6]), int(stamp[6:8]))
        L += ['BEGIN:VEVENT', 'UID:empty@baizhi-calendar', 'DTSTAMP:' + stamp, 'DTSTART;VALUE=DATE:' + d.strftime('%Y%m%d'), 'DTEND;VALUE=DATE:' + (d + dt.timedelta(1)).strftime('%Y%m%d'), 'SUMMARY:' + esc(f'{name}：目前沒有新的，有了會自動出現在這裡'), 'URL:' + CAL, 'TRANSP:TRANSPARENT', 'END:VEVENT']
    return '\r\n'.join(map(fold, L + ['END:VCALENDAR'])) + '\r\n'

def main(src, out):
    G = json.load(open(src, encoding='utf-8')); y = dt.date.today().year - 1911; files = []
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); back = os.path.join(root, 'data', 'exam-calendar.json'); B = json.load(open(back, encoding='utf-8')) if os.path.exists(back) else {}
    for n in (y - 1, y, y + 1):
        if n < 116: continue
        try:
            with urllib.request.urlopen(f'{CAL}exam-calendar-{n}.json', timeout=20) as r: files.append(json.load(r))
        except Exception:
            if str(n) in B: files.append(B[str(n)])
    exams = [dict(e, y=f['rocYear']) for f in files for e in f['exams']] + G['exams']; os.makedirs(out, exist_ok=True)
    stamp = max([G.get('updated') or '2026-12-31'] + [f['updated'] for f in files]).replace('-', '') + 'T000000Z'
    old = (dt.date.today() - dt.timedelta(120)).isoformat()
    for g, (fn, name) in FILES.items():
        L = [e for e in exams if (e['group'] == g or g in e.get('also', []) or e.get('org') == g) and max([d for _, _, _, d in events(e)] or ['']) >= old]
        if not files and g in ('公務', '專技', '技檢'): continue                     # 沒讀到國考資料，不要蓋成空的
        t = ics(name, L, stamp); p = os.path.join(out, fn + '.ics'); print(f'{name}：{len(L)} 場')
        if not os.path.exists(p) or re.sub('DTSTAMP.*', '', open(p, encoding='utf-8', newline='').read()) != re.sub('DTSTAMP.*', '', t):
            with open(p, 'w', encoding='utf-8', newline='') as f: f.write(t)

if __name__ == '__main__': main(*sys.argv[1:3])
