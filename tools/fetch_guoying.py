#!/usr/bin/env python3
"""國營、公股銀行、捷運招考：到官網找新的招考公告 → docs/guoying/exams.json（考試行事曆的「國營」「公股銀行」「捷運」讀這一份）

用法：python3 fetch_guoying.py --out docs/guoying/exams.json --only post,cht,list,metro,news,teacher,toeic,watch （GitHub 雲端連得上的）
      python3 fetch_guoying.py --out docs/guoying/exams.json --only taipower,moea,tabf,taisugar （會擋國外連線，用自己的 Mac）

來源
  post     中華郵政全球資訊網「最新消息」搜尋「甄試」→ 甄試公告
  list     台灣金融研訓院「受託甄試專區」總表：公股銀行、郵局有沒有開新的招考（雲端連得上，但看不到日期）
  tabf     同一張總表，再打開每一家的專區讀報名時間（會擋國外連線，要用 Mac）；報名時間以這裡為準
  taipower 台電新進僱用人員甄試網站（各年度的筆試日期＋最新公告的報名期間）
  moea     經濟部所屬事業機構新進職員甄試網站（台電、中油、台水、台糖聯招）
  cht      中華電信徵才頁，只收要筆試的「基層從業人員遴選」
  news     台酒、中油、台水、台鐵、港務、農田水利、外貿協會：各自官網的徵才公告（台糖擋國外連線，另外放在 taisugar，用 Mac）
  toeic    多益官網的公開測驗日期表（聽讀、說寫）
  watch    學測、分科、會考、統測、全民英檢：一年公布一次、都是 PDF，日期對過後寫在 tools/yearly_exams.json；這裡只盯官網的日程檔有沒有換，換了就通知
  teacher  教師資格考試網站（各縣市的教師甄試太分散，只放全國教師選聘網的連結）
  metro    臺北、新北、桃園、臺中捷運的甄試網站（高雄捷運是單一職缺零星招，只放連結）

原則：寧可少寫，不要寫錯
  1. 日期只從官網的文字讀；讀不到或不合理（截止早於開始、報名超過 90 天、考試早於報名…）就留空，頁面會寫「看官方公告」
  2. 連不上某一家，那一家維持原樣，不會變成空的
  3. tools/guoying_fix.json 是人工核對過的資料，永遠蓋過程式讀到的
  4. 有新招考或日期改了，寫到 --report 指定的檔案，排程會拿去開 GitHub issue 通知
"""
import argparse, datetime as dt, html, json, os, re, shutil, subprocess, sys, time
import urllib.parse, urllib.request

UA = 'Mozilla/5.0 (compatible; baizhi-calendar-bot/1.0; +https://keigo733-nn.github.io/calendar/)'
POST = 'https://www.post.gov.tw/post/internet/Message/index.jsp'
TABF = 'https://svc.tabf.org.tw'
TPC = 'https://service.taipower.com.tw/recruit/'
MOEA = 'https://service.taipower.com.tw/Exam/'
CHT = 'https://www.cht.com.tw/zh-tw/home/cht/recruit-and-training/recruit/portal-careerjob'
# 每一家：還沒公告新的一次時，頁面列在「還沒公告」，附上一次的日期參考（last；程式自己讀到新的之後，會改用讀到的）
def org(group, name, source, kw, last=None): return dict(group=group, name=name, source=source, keywords=kw.split(), last=last)
def L(y, a, b, x): return dict(y=y, signup=[a, b] if a else None, exam=x)
EX = 'https://www.tabf.org.tw/Exam.aspx'
ORGS = {
    'post': org('國營', '郵局 職階人員甄試', 'https://www.post.gov.tw/post/internet/Group/index.jsp?ID=1467343194090', '郵局 中華郵政 郵差 國營'),
    'taipower': org('國營', '台電 新進僱用人員甄試', TPC, '台電 台灣電力 僱員 雇員 養成班 國營'),
    'moea': org('國營', '國營聯招（台電、中油、台水、台糖）新進職員甄試', MOEA, '國營聯招 經濟部 台電 中油 台水 自來水 台糖 職員 國營', L(115, '2026-06-25', '2026-07-13', '2026-10-18')),
    'cht': org('國營', '中華電信 基層從業人員遴選', CHT, '中華電信 基層 國營', L(115, '2026-01-02', '2026-02-02', '2026-03-14')),
    'taisugar': org('國營', '台糖 新進工員甄試', 'https://www.taisugar.com.tw/chinese/News_Index.aspx?p=3&n=10080', '台糖 台灣糖業 工員 國營', L(115, '2026-02-12', '2026-03-10', '2026-04-18')),
    'cpc': org('國營', '中油 僱用人員甄試', 'https://www.cpc.com.tw/', '中油 台灣中油 僱員 雇員 國營', L(114, '2025-10-13', '2025-10-27', '2025-12-13')),
    'water': org('國營', '台水 評價職位人員甄試', 'https://www.water.gov.tw/ch/Subject?nodeId=715', '台水 自來水 評價人員 國營', L(115, None, None, '2026-05-23')),
    'ttl': org('國營', '台酒 從業職員、評價職位人員甄試', 'https://www.ttl.com.tw/02news/news_list.aspx?sn=13', '台酒 台灣菸酒 臺灣菸酒 菸酒 評價人員 國營', L(115, '2026-10-27', '2026-11-16', '2026-12-20')),
    'rail': org('國營', '台鐵 從業人員甄試', 'https://www.trc.com.tw/tra-tip-web/adr/about-recruit-1', '台鐵 臺鐵 鐵路 國營', L(115, '2026-01-15', '2026-02-05', '2026-03-22')),
    'port': org('國營', '港務公司 新進從業人員甄試', 'https://www.twport.com.tw/recruiting/Articles?a=86', '港務 臺灣港務 國營'),
    'ia': org('國營', '農田水利 新進事業人員甄試', 'https://exam.isdi.org.tw/news', '農田水利會 農田水利署 水利會 農水署 灌溉', L(115, '2026-06-26', '2026-07-15', '2026-08-29')),
    'taitra': org('國營', '外貿協會 新進人員甄試', 'https://www.taitra.org.tw/recruit.htm', '貿協 外貿協會', L(115, '2026-03-13', '2026-03-25', '2026-04-25')),
    'bot': org('銀行', '臺灣銀行 新進人員甄試', EX, '台灣銀行 台銀 公股銀行', L(115, '2026-08-06', '2026-08-26', '2026-09-12')),
    'land': org('銀行', '土地銀行 新進人員甄試', EX, '土銀 公股銀行', L(115, '2026-06-25', '2026-07-08', '2026-08-22')),
    'tcb': org('銀行', '合作金庫 新進人員甄試', EX, '合庫 公股銀行', L(116, '2026-11-05', '2026-11-18', '2026-12-05')),
    'first': org('銀行', '第一銀行 新進人員甄選', EX, '一銀 公股銀行', L(115, '2026-10-01', '2026-10-20', '2026-11-07')),
    'hncb': org('銀行', '華南銀行 新進人員甄試', EX, '華銀 公股銀行', L(116, '2026-10-22', '2026-11-25', None)),
    'chb': org('銀行', '彰化銀行 新進人員甄選', EX, '彰銀 公股銀行'),
    'mega': org('銀行', '兆豐銀行 新進人員甄選', EX, '兆豐 公股銀行', L(115, '2026-10-08', '2026-12-23', None)),
    'tbb': org('銀行', '臺灣企銀 新進人員甄試', EX, '台企銀 臺灣中小企業銀行 公股銀行'),
    'trtc': org('捷運', '臺北捷運 新進人員甄試', 'https://ssl.metro.taipei/workerdataV2/', '北捷 台北捷運', L(115, '2026-03-10', '2026-03-24', '2026-05-10')),
    'ntmc': org('捷運', '新北捷運 公開招考', 'https://www.ntmetro.com.tw/basic/?node=10002', '新北捷', L(115, '2026-07-06', '2026-07-19', '2026-07-25')),
    'tymc': org('捷運', '桃園捷運 新進人員甄試', 'https://www.tymetro.com.tw/tymetro-new/tw/_pages/news/21', '桃捷 機場捷運', L(115, '2025-12-29', '2026-01-12', '2026-01-31')),
    'tmrt': org('捷運', '臺中捷運 新進人員甄試', 'https://recruit.tmrt.com.tw/recruit', '中捷 台中捷運', L(115, '2026-11-13', '2026-11-26', None)),
    'tqa': org('教師', '教師資格考試', 'https://tqa.rcpet.edu.tw/TEA_Exam/TEA01.aspx', '教檢 教師檢定 教資 教資考 教師甄試 教甄'),
    'tsn': org('教師', '各縣市教師甄試（多在 4～7 月，各縣市自己辦）', 'https://tsn.moe.edu.tw/', '教甄 教師甄選 國小教師 國中教師 高中教師 代理教師'),
    'toeic': org('語言', '多益 TOEIC', 'https://www.toeic.com.tw/toeic/listening-reading/registration/test-dates/', '多益 TOEIC 英文 英語'),
    'gept': org('語言', '全民英檢 GEPT', 'https://www.gept.org.tw/', '英檢 全民英檢 GEPT 英文 英語'),
    'gsat': org('升學', '學測', 'https://www.ceec.edu.tw/', '學科能力測驗 大學 升學'),
    'ast': org('升學', '分科測驗（以前的指考）', 'https://www.ceec.edu.tw/', '指考 分科 大學 升學'),
    'hslc': org('升學', '高中英聽', 'https://www.ceec.edu.tw/', '英聽 英語聽力測驗 升學', dict(L(115, '2026-09-03', '2026-09-10', '2026-10-17'), more='第二次 11/4～11/10 報名，12/12 考試')),
    'cap': org('升學', '國中教育會考', 'https://cap.rcpet.edu.tw/', '會考 國三 升學'),
    'tve': org('升學', '四技二專統測', 'https://www.tcte.edu.tw/', '統測 四技二專 升學'),
    'krtc': org('捷運', '高雄捷運 徵才（單一職缺，不定期）', 'https://corp.krtc.com.tw/News/recruit', '高捷 輕軌'),
}
BANK = [('bot', r'^(?:臺灣|台灣)銀行'), ('land', r'土地銀行'), ('tcb', r'合作金庫'), ('first', r'第一(?:商業)?銀行'), ('hncb', r'華南(?:商業)?銀行'), ('chb', r'彰化(?:商業)?銀行'), ('mega', r'兆豐'), ('tbb', r'(?:臺灣|台灣)(?:中小)?企(?:業)?銀')]
TODAY = dt.date.today()

def get(url, tries=3):
    """先用系統的 curl（Mac 的 curl 會自己補齊台電缺的中繼憑證，一樣會檢查憑證），不行再用 Python"""
    err = None
    for i in range(tries):
        if shutil.which('curl'):
            r = subprocess.run(['curl', '-fsSL', '--max-time', '60', '-b', '', '-H', 'Accept-Language: zh-TW,zh;q=0.9', url], capture_output=True)
            if r.returncode == 0: return r.stdout.decode('utf-8', 'replace')
            err = RuntimeError(f'curl {r.returncode}：{r.stderr.decode("utf-8", "replace").strip()[:160]}')
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': UA, 'Accept-Language': 'zh-TW,zh;q=0.9'}), timeout=60) as r:
                return r.read().decode('utf-8', 'replace')
        except Exception as e: err = e
        if i < tries - 1: time.sleep(4 * (i + 1))
    raise err

def text(h):
    h = re.sub(r'<(script|style)\b.*?</\1>|<!--.*?-->', ' ', h, flags=re.S | re.I)
    h = re.sub(r'</?(?:span|b|strong|em|i|u|font|sup|sub)\b[^>]*>', '', h, flags=re.I)     # 有的網頁把「初(筆)試」「115年」拆成好幾段 <span>，不能當成空格
    t = html.unescape(re.sub(r'<[^>]+>', ' ', h)).translate(str.maketrans('０１２３４５６７８９（）：～', '0123456789():~'))
    return re.sub(r'\s+', ' ', t)

# ---------- 日期 ----------
Y = r'(?:(\d{3,4})\s*年|(明年|今年))'
MD = r'\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日'
JUNK = r'\s*(?:\([^)]{1,4}\))?\s*(?:(?:上午|下午|中午)?\s*\d{1,2}(?::\d{2}|\s*時(?:\s*\d{1,2}\s*分)?))?\s*(?:起|開始)?\s*'
RANGE = re.compile(Y + MD + JUNK + r'(?:至|到|~|-)\s*(?:' + Y + r')?\s*(?:(\d{1,2})\s*月)?\s*(\d{1,2})\s*日')

def mk(y, rel, m, d, base):
    """base：公告那天，「明年／今年」以它為準"""
    if y: y = int(y); y += 1911 if y < 1000 else 0
    elif rel: y = base.year + (rel == '明年')
    else: return None
    try: return dt.date(y, int(m), int(d))
    except ValueError: return None

def find_range(t, base, must):
    """離「報名」最近的一段起訖日期；must：這段日期前後要出現的字"""
    for m in RANGE.finditer(t):
        near = t[max(0, m.start() - 16):m.end() + 14]
        if not re.search(must, near): continue
        a = mk(m[1], m[2], m[3], m[4], base)
        if not a: continue
        b = mk(m[5], m[6], m[7] or a.month, m[8], base) if m[5] or m[6] else mk(str(a.year), None, m[7] or a.month, m[8], base)
        if b and a <= b <= a + dt.timedelta(90): return a, b
    return None

def find_ranges(t, base, must):
    """每一段報名期間（合庫會分「筆試類別」「書審類別」兩段）"""
    out = []; i = 0
    for m in RANGE.finditer(t):
        r = find_range(t[max(0, m.start() - 16):m.end() + 14], base, must)
        if r and r not in out: out.append(r)
    return out

def find_exam(t, base, label=r'(?:初\s*\(筆\)\s*試|第一試\s*\(筆試\)|第一試筆試|筆試|初試)'):
    """「筆試日期：116年5月9日」「第一試筆試日期訂於116年3月21日」「明年5月9日於…舉行初試」"""
    for rx in (label + r'\s*(?:日期|時間)?\s*(?:預定|暫定)?\s*(?:訂於|定於|為|:|於)\s*' + Y + MD, Y + MD + r'[^。;0-9]{0,40}舉行' + label):
        m = re.search(rx, t)
        if m:
            d = mk(m[1], m[2], m[3], m[4], base)
            if d: return d
    return None

def entry(org, key, y, name, source, signup=None, exam=None, note='', rank=1, close=None, stages=None):
    s = {'from': signup[0].isoformat(), 'to': signup[1].isoformat()} if signup else None
    if s and close: s['close'] = close
    if exam and signup and not signup[1] < exam <= signup[1] + dt.timedelta(270): exam = None     # 考試一定在截止後、而且不會隔太久
    e = dict(id=f'gy-{key}', org=org, y=y, name=name, group=ORGS[org]['group'], signup=s, exam={'from': exam.isoformat(), 'to': exam.isoformat()} if exam else None,
             tentative=False, auto=True, source=source, keywords=ORGS[org]['keywords'], rank=rank)
    if note: e['note'] = note
    if stages: e['stages'] = stages
    return e

def closing(t):
    """報名截止是幾點：只認得出下午 5 點、半夜 12 點，其他不寫"""
    return 24 if re.search(r'24:00|23:59', t) else 17 if re.search(r'17:00|下午\s*5\s*[時點]', t) else None

# ---------- 各來源 ----------
def rocdate(s):
    y, m, d = map(int, re.split(r'[/-]', s)); return dt.date(y + 1911 if y < 1000 else y, m, d)

def post_key(y, title):
    k = f'post-{y}'
    if re.search(r'內勤', title): return k + '-nei', '郵局 專業職（二）內勤甄試'
    if re.search(r'外勤', title): return k + '-wai', '郵局 專業職（二）外勤甄試'
    return k, '郵局 職階人員甄試'

def src_post(fetch=get):
    lst = fetch(POST + '?' + urllib.parse.urlencode({'ID': '150101', 'news_type': 'latest_news', 'news_kw': '甄試'})); out = []
    if '最新消息' not in text(lst): raise RuntimeError('郵局最新消息的頁面跟以前不一樣')
    for a, b in re.findall(r'<a\b([^>]*news_no[^>]*)>(.*?)</a>', lst, re.S):
        no = re.search(r'news_no=(\d+)', html.unescape(a)); t = text(b); d = re.search(r'(\d{3}/\d{1,2}/\d{1,2})', t); y = re.search(r'(\d{3})\s*年\s*職階人員', t)
        if not (no and d and y) or '甄試' not in t: continue
        day = rocdate(d[1])
        if (TODAY - day).days > 300 or re.search(r'放榜|錄取名單|成績', t[:60]): continue
        url = f'{POST}?ID=150101&news_no={no[1]}&control_type=page&news_cat=6&group_name=post&news_type=latest_news'
        full = text(fetch(url)); i = full.find('發布時間'); body = full[max(0, i - 80):i + 1500]
        title = re.search(r'中華郵政股份有限公司[^。]{0,60}?甄試(?:公告)?', body); key, name = post_key(y[1], title[0] if title else t[:60])
        seats = re.search(r'正取\s*([\d,]+)\s*名(?:、備取\s*([\d,]+)\s*名)?', body)
        out.append(entry('post', key, int(y[1]), name, url, find_range(body, day, '報名'), find_exam(body, day), note=f'正取 {seats[1]} 名' + (f'、備取 {seats[2]} 名' if seats[2] else '') if seats else ''))
    return out

def tabf_sites(fetch):
    """研訓院總表 → [(專區代號, 標題, 哪一家)]，只留公股銀行和郵局"""
    h = fetch(EX); out = []
    for code, t in re.findall(r'<a\b[^>]*href=["\']https://svc\.tabf\.org\.tw/(\w+)/?["\'][^>]*>(.*?)</a>', h, re.S):
        t = re.sub(r'^報名中\s*', '', text(t).strip()); o = 'post' if '中華郵政' in t else next((k for k, rx in BANK if re.search(rx, t)), None)
        if o and code not in [x[0] for x in out]: out.append((code, t, o))
    if 'svc.tabf.org.tw' not in h: raise RuntimeError('研訓院的受託甄試專區跟以前不一樣')
    return out

def tabf_entry(code, title, o, signup=None, note='', close=None, rank=2):
    y = re.search(r'(\d{3})\s*年', title); y = int(y[1]) if y else TODAY.year - 1911; url = f'{TABF}/{code}/'
    if o == 'post': key, name = post_key(y, title)
    else:
        key = f'tabf-{code}'; short = ORGS[o]['name'].split(' ')[0]
        rest = re.sub(r'^.*?(?:銀行|金庫|企銀)(?:股份有限公司)?', '', re.sub(r'\d{3}\s*年度?', '', title.replace('合作金庫商業銀行', '合作金庫'))).strip(); name = f'{short} {rest or "新進人員甄試"}'
    return entry(o, key, y, name, url, signup, None, note=note, rank=rank, close=close)

SEEN = set()        # 看過的專區代號：總表上會留著報名已經截止的，沒看過的才算新的
def src_list(fetch=get):
    out = [tabf_entry(c, t, o, rank=0) for c, t, o in tabf_sites(fetch) if c not in SEEN]; return out

def src_tabf(fetch=get):
    out = []; sites = tabf_sites(fetch); ok = 0
    for code, title, o in sites:
        try: h = fetch(f'{TABF}/{code}/Home/Index')
        except Exception as e: print(f'  {code} 沒有讀到：{e}'); continue
        t = text(h)
        if '最新公告' not in t: continue
        ok += 1; SEEN.add(code); r = find_ranges(t, TODAY, r'報名期間|報名'); note = ''
        if not r: out.append(tabf_entry(code, title, o)); continue
        a, b = min(x[0] for x in r), min(x[1] for x in r); late = max(x[1] for x in r)
        if late > b: note = f'有的類別報名到 {late.month}/{late.day}，看簡章'     # 倒數用最早截止的，免得有人錯過
        out.append(tabf_entry(code, title, o, (a, b), note, closing(t[t.find('報名期間'):][:90])))
    if sites and not ok: raise RuntimeError('研訓院的專區都連不上')
    return out

def src_taipower(fetch=get):
    home = text(fetch(TPC + 'default.aspx')); out = []
    years = re.findall(r'(\d{3})\s*年度新進僱用人員甄試\s*筆試日期:\s*(\d{3}年\s*\d{1,2}月\s*\d{1,2}日)?', home)
    if not years: raise RuntimeError('台電僱員甄試首頁跟以前不一樣')
    for y, d in years:
        if int(y) < TODAY.year - 1911: continue
        exam = find_exam('筆試日期:' + d, TODAY) if d else None
        if exam and exam < TODAY: continue
        url = f'{TPC}Announce.aspx?DataYear={y}'
        t = text(fetch(url)); day = min([rocdate(x) for x in re.findall(r'20\d\d-\d\d-\d\d', t)] or [TODAY]); sign = None; stages = []; note = ''
        for part in re.split(r'(?=\[ )', t):                 # 一則公告一則公告看，「明年」以那一則的公告日為準
            p = re.search(r'20\d\d-\d\d-\d\d', part); base = rocdate(p[0]) if p else day
            sign = sign or find_range(part, base, '報名'); exam = exam or find_exam(part, base)
            s = re.search(r'共\s*(\d+)\s*類\s*([\d,]+)\s*個名額', part); note = note or (f'{s[1]} 類，共 {s[2]} 名；高中職畢業就能報考' if s and '高中職畢業即可報考' in part else f'{s[1]} 類，共 {s[2]} 名' if s else '')
            for lab, rx in (('初試成績公告', r'初試成績預定' + Y + MD + r'公告'), ('複試', r'複試預[計定]' + Y + MD)):
                m = re.search(rx, part); d2 = m and mk(m[1], m[2], m[3], m[4], base)
                if d2 and not any(x['label'] == lab for x in stages): stages.append({'label': lab, 'from': d2.isoformat(), 'to': d2.isoformat()})
        out.append(entry('taipower', f'taipower-{y}', int(y), '台電 新進僱用人員甄試', url, sign, exam, note=note, stages=stages))
    return out

def src_moea(fetch=get):
    t = text(fetch(MOEA))
    if '新進職員甄試' not in t: raise RuntimeError('國營聯招網站跟以前不一樣')
    ys = [int(x) for x in re.findall(r'經濟部所屬事業機構\s*(\d{3})\s*年', t)] + [int(x) for x in re.findall(r'(\d{3})\s*年度?\s*(?:統籌辦理|新進職員甄試)', t)]
    if not ys: raise RuntimeError('國營聯招網站找不到年度')
    y = max(ys); yy = str(y); sign = exam = None; note = ''
    for part in re.split(r'(?=\[ )', t):
        if yy not in part: continue
        r = find_range(part, TODAY, '報名'); x = find_exam(part, TODAY)
        if r and r[0].year == y + 1911: sign = sign or r
        if x and x.year == y + 1911: exam = exam or x
        s = re.search(r'總名額:\s*(?:暫定)?\s*([\d,]+)\s*名', part); note = note or (f'暫定 {s[1]} 名' if s else '')
    k = re.search(r'報名系統開放時間[^)]*\)|網路報名\(開放時間[^)]*\)', t)
    return [entry('moea', f'moea-{y}', y, ORGS['moea']['name'], MOEA, sign, exam, note=note, close=closing(k[0].split('至')[-1]) if k else None)]

def src_cht(fetch=get):
    h = fetch(CHT); cards = re.split(r'data-recruit-details', h)[1:]; out = []
    if len(cards) < 3: raise RuntimeError('中華電信徵才頁跟以前不一樣')
    for c in cards:
        t = text(c); title = re.search(r'<div class="card-title">(.*?)</div>', c, re.S); title = text(title[1]).strip() if title else ''
        if '基層' not in title or '遴選' not in title: continue        # 「具工作經驗」一年三十幾次、不用筆試，不收
        d = re.search(r'徵才日期:\s*(\d{4}/\d\d/\d\d)\s*(\d\d):\d\d\s*-\s*(\d{4}/\d\d/\d\d)\s*(\d\d):(\d\d)', t); y = re.search(r'(\d{3})\s*年', title)
        if not d: continue
        a, b = rocdate(d[1]), rocdate(d[3]); y = int(y[1]) if y else b.year - 1911; n = re.search(r'總錄取名額:\s*([\d,]+)', t)
        out.append(entry('cht', f'cht-{y}', y, ORGS['cht']['name'], CHT, (a, b) if a <= b <= a + dt.timedelta(90) else None, None, note=f'錄取 {n[1]} 名' if n else '', close=int(d[4]) if d[4] == '17' else None))
    return out

SKIP = re.compile(r'志工|工讀|實習|錄取|放榜|成績|名單|試題|考古題|入場|延期|疑義|備取|分發|複試|增列|增額|命題|複查|約聘|約僱|契約人員|審查|志願|經濟部所屬')
def notices(o, mark, want, fetch, yearly=False):
    """徵才公告列表 → 每一則招考。yearly：一年一次的，同一年的好幾則公告（預告、簡章）算同一場"""
    src = ORGS[o]['source']; h = fetch(src); out = {}; h = re.sub(r'<!--.*?-->', '', h, flags=re.S)
    if mark not in h: raise RuntimeError('徵才公告頁跟以前不一樣')
    for m in re.finditer(r'<a\b([^>]*)>(.*?)</a>', h, re.S):
        href = re.search(r'href\s*=\s*["\']([^"\']+)', m[1]); t = text(m[2]).strip(); y = re.search(r'(1[1-9]\d)\s*年', t)
        head = re.split(r'\s20\d\d[-/]\d\d[-/]\d\d', t)[0][:60]       # 只看標題，摘要裡的「暫定錄取 33 人」不算錄取公告
        if not href or not re.search(want, head) or SKIP.search(head) or not re.search(r'\d{2,}|pkOmpNews', href[1]): continue
        if yearly and not y: continue
        u = urllib.parse.urljoin(src, html.unescape(href[1])); n = re.search(r'pkOmpNews=(\w+)|show-(\d+)|(?:news_id|node|s)=(\d+)|/(?:Detail|details|News_Content/29)/(\d+)', u); n = next((x for x in n.groups() if x), None) if n else None
        if not n or len(out) > 12: continue
        try: full = text(fetch(u))
        except Exception: full = t
        # 標題在頁首、內文、頁尾附件都會出現，從讀得到最多日期的那一個開始讀
        at = [m2.start() for m2 in re.finditer(re.escape(t[:14]), full)][:12] or [0]; score = lambda i: sum(map(bool, (find_range(full[i:i + 2500], TODAY, '報名'), find_exam(full[i:i + 2500], TODAY))))
        i = max(at, key=score); body = t + ' ' + full[i:i + 2500]
        d = re.search(r'20\d\d[-/]\d\d[-/]\d\d', t) or re.search(r'20\d\d[-/]\d\d[-/]\d\d', text(h[m.end():m.end() + 200])) or re.search(r'20\d\d[-/]\d\d[-/]\d\d', body); day = rocdate(d[0]) if d else TODAY
        if (TODAY - day).days > 300: continue
        yy = int(y[1]) if y else day.year - 1911; key = f'{o}-{yy}' if yearly else f'{o}-{n}'
        sign, exam = find_range(body, day, '報名'), find_exam(body, day)
        if not sign and not exam and f'{o}:{n}' in SEEN: continue                 # 沒寫日期的公告，看過一次就好
        if not sign and not exam: NEWSEEN.setdefault(o, set()).add(f'{o}:{n}')
        name = ORGS[o]['name'] if yearly or o in ('tymc', 'ntmc') else '台鐵 ' + re.sub(r'^國營臺灣鐵路股份有限公司|\d{3}\s*年度?|(?:簡章)?公告$', '', t).strip()[:40]
        e = entry(o, key, yy, name, u, sign, exam, note=(lambda k: f'錄取 {k[1]} 名' if k else '')(re.search(r'(?:暫定|預計)錄取\s*([\d,]+)\s*[人名]', body)), close=closing(body[:body.find('止') + 1] if '止' in body else ''))
        x = re.search(r'第二試\s*(?:\([^)]*\))?\s*(?:日期|時間)?\s*(?:訂於|定於|於|:)\s*' + Y + MD, body); d2 = x and mk(x[1], x[2], x[3], x[4], day)
        if d2: e['stages'] = [{'label': '第二試', 'from': d2.isoformat(), 'to': d2.isoformat()}]
        p = out.get(key)
        if not p or sum(map(bool, (sign, exam))) > sum(map(bool, (p['signup'], p['exam']))): out[key] = e
    return list(out.values())
NEWSEEN = {}      # 這次第一次看到、又沒寫日期的公告

def src_taisugar(fetch=get): return notices('taisugar', '人才招募', r'新進工員', fetch, True)

def src_news(fetch=get):
    out = []; bad = []
    def taitra():
        t = text(fetch(ORGS['taitra']['source'])); t = re.sub(r'(?<=\d)\s+(?=\d)', '', t)
        if '外貿協會' not in t: raise RuntimeError('徵才頁跟以前不一樣')
        i = t.find('報名期間'); part = t[i:i + 160]; r = find_range(part, TODAY, '報名')
        if r: out.append(entry('taitra', f'taitra-{r[0].year - 1911}', r[0].year - 1911, ORGS['taitra']['name'], ORGS['taitra']['source'], r, find_exam(part, TODAY)))
    def port():      # 簡章是 PDF 附件，只看得到檔名：出現新一年的簡章就先放上去，日期看簡章
        h = urllib.parse.unquote(fetch(ORGS['port']['source'])); ys = {int(y) for y in re.findall(r'(\d{3})\s*年度?新進從業人員甄試簡章', h)}
        if '甄試簡章' not in h: raise RuntimeError('甄試簡章頁跟以前不一樣')
        for y in ys:
            if f'port:{y}' not in SEEN: NEWSEEN.setdefault('port', set()).add(f'port:{y}'); out.append(entry('port', f'port-{y}', y, ORGS['port']['name'], ORGS['port']['source'], note='簡章已經公告，日期看官方簡章'))
    N = lambda *a: lambda: out.extend(notices(*a))
    jobs = (('台酒', N('ttl', '最新消息', r'從業職員.*甄試|評價職位人員甄試', fetch, True)), ('中油', N('cpc', '台灣中油', r'僱用人員甄試|僱員甄試', fetch, True)), ('台水', N('water', '就業資訊', r'評價職位人員甄試', fetch, True)),
            ('台鐵', N('rail', '人員招募', r'甄試', fetch)), ('農田水利', N('ia', '農田水利', r'事業人員甄試', fetch, True)), ('外貿協會', taitra), ('港務公司', port))
    for name, f in jobs:
        try: f()
        except Exception as e: bad.append(name); print(f'::warning::{name}這次沒有讀到：{e}')
    if len(bad) >= 4: raise RuntimeError('、'.join(bad) + ' 都沒有讀到')
    return out

def src_teacher(fetch=get):
    base = 'https://tqa.rcpet.edu.tw/TEA_Exam/'; news = text(fetch(base + 'TEA01.aspx')); sch = text(fetch(base + 'TEA02.aspx')); out = []
    if '教師資格考試' not in news: raise RuntimeError('教師資格考試網站跟以前不一樣')
    i = sch.find('線上報名'); sign = find_range(sch[i:i + 120], TODAY, '報名') if i >= 0 else None; k = re.search(r'列印准考證 自.*?至\s*' + Y + MD, sch); shown = k and mk(k[1], k[2], k[3], k[4], TODAY)     # 准考證印到考試那天
    got = {}
    for m in re.finditer(r'(\d{3})\s*年度(第\s*[2二]\s*次)?[^【】]{0,40}?(?:考試)?[^【】]{0,8}?(?:訂於|日期為)\s*(?:(\d{3})\s*年)?\s*(\d{1,2})\s*[月/]\s*(\d{1,2})', news):
        d = mk(m[3] or m[1], None, m[4], m[5], TODAY)
        if d: got[(int(m[1]), 2 if m[2] else 1)] = d
    for (y, n), d in got.items():
        out.append(entry('tqa', f'tqa-{y}-{n}', y, f'教師資格考試 第 {n} 次', ORGS['tqa']['source'], sign if shown == d else None, d))
    return out

def src_toeic(fetch=get):
    out = []; D1 = r'(20\d\d/\d\d/\d\d)'
    for kind, label in (('listening-reading', '聽讀'), ('speaking-writing', '說寫')):
        url = f'https://www.toeic.com.tw/toeic/{kind}/registration/test-dates/'; t = text(fetch(url)); n = 0
        for m in re.finditer(r'(20\d\d)\s+(\d\d)\s*/\s*(\d\d)\s+' + D1 + r'\s*~\s*' + D1 + r'(?:\s+' + D1 + r'\s*~\s*' + D1 + r')?\s+' + D1 + r'\s+' + D1 + r'\s*~', t):
            x, a, b = dt.date(int(m[1]), int(m[2]), int(m[3])), rocdate(m[4]), rocdate(m[5])
            if not (a <= b < x): continue
            e = entry('toeic', f'toeic-{kind[:1]}-{x:%Y%m%d}', x.year - 1911, f'多益 TOEIC {label}', url, (a, b), x); e['series'] = 'toeic-' + kind[:1]; n += 1
            e['stages'] = ([{'label': '追加報名（要加錢）', 'from': rocdate(m[6]).isoformat(), 'to': rocdate(m[7]).isoformat()}] if m[6] else []) + [{'label': '網路查成績', 'from': rocdate(m[9]).isoformat(), 'to': rocdate(m[9]).isoformat()}]
            out.append(e)
        if not n: raise RuntimeError(f'多益{label}日期表跟以前不一樣')
    return out

WATCH = {'ceec': ('大考中心考試簡章（學測、分科測驗、英聽）', 'https://www.ceec.edu.tw/', r'href="([^"]*%e5%ad%b8%e5%b9%b4%e5%ba%a6%e7%b0%a1%e7%ab%a0\.pdf)"'), 'cap': ('國中教育會考重要日程表', 'https://cap.rcpet.edu.tw/', r'href="([^"]*重要日程表\.pdf)"'),
         'gept': ('全民英檢測驗日程', 'https://www.gept.org.tw/', r'(20\d\d)年測驗日期'), 'tve': ('四技二專統測日期', 'https://www.tcte.edu.tw/', r'(\d{3}學年度四技二專統一入學測驗(?:報名自|簡章)[^<]{0,40})')}
SIG = {}; CHANGED = []
def src_watch(fetch=get):
    bad = []
    for k, (name, url, rx) in WATCH.items():
        try:
            m = re.findall(rx, urllib.parse.unquote(fetch(url)) if k == 'cap' else fetch(url), re.I)
            if not m: raise RuntimeError('頁面跟以前不一樣')
            sig = ' '.join(sorted(set(x.strip() for x in m)))[:400]
            if k == 'tve': sig = ' '.join(sorted(set(re.findall(r'(\d{3})學年度', sig))))
            if SIG.get(k) and SIG[k] != sig: CHANGED.append((name, url))
            SIG[k] = sig
        except Exception as e: bad.append(name); print(f'::warning::{name}這次沒有讀到：{e}')
    if len(bad) >= 3: raise RuntimeError('官網大多連不上')
    return []

def src_metro(fetch=get):
    out = []; bad = []
    def trtc():
        t = text(fetch('https://ssl.metro.taipei/workerdataV2/frame_Content.aspx'))
        if '徵才系統' not in t: raise RuntimeError('甄試網站跟以前不一樣')
        if re.search(r'目前無', t): return
        y = re.search(r'(\d{3})\s*年', t); y = int(y[1]) if y else TODAY.year - 1911
        out.append(entry('trtc', f'trtc-{y}', y, ORGS['trtc']['name'], ORGS['trtc']['source'], find_range(t, TODAY, '報名'), find_exam(t, TODAY), close=closing(t)))
    def tmrt():
        h = fetch(ORGS['tmrt']['source']); rows = re.findall(r'<h3[^>]*>\s*(\d{3})\s*年度?\s*([^<]*?)\s*</h3>.*?<h4[^>]*>\s*(\d{4}/\d\d/\d\d)\s*\d\d:\d\d\s*~\s*(\d{4}/\d\d/\d\d)\s*(\d\d):\d\d.*?PeriodId=(\d+)', h, re.S)
        if '考試資訊' not in h: raise RuntimeError('甄試網站跟以前不一樣')
        for y, name, a, b, hh, pid in rows: out.append(entry('tmrt', f'tmrt-{pid}', int(y), '臺中捷運 ' + html.unescape(name), ORGS['tmrt']['source'], (rocdate(a), rocdate(b)), None, close=17 if hh == '17' else None))
    for name, f in (('臺北捷運', trtc), ('臺中捷運', tmrt), ('桃園捷運', lambda: out.extend(notices('tymc', '員工招募', r'甄試|招考|新進人員', fetch))), ('新北捷運', lambda: out.extend(notices('ntmc', '招募公告', r'甄試|招考|新進人員|公開招募', fetch)))):
        try: f()
        except Exception as e: bad.append(name); print(f'::warning::{name}這次沒有讀到：{e}')
    if len(bad) >= 3: raise RuntimeError('、'.join(bad) + ' 都沒有讀到')
    return out

SOURCES = dict(post=src_post, cht=src_cht, list=src_list, metro=src_metro, news=src_news, teacher=src_teacher, toeic=src_toeic, watch=src_watch, taisugar=src_taisugar, tabf=src_tabf, taipower=src_taipower, moea=src_moea)

# ---------- 合併 ----------
def last_day(e):
    return (e.get('exam') or {}).get('to') or (e.get('signup') or {}).get('to') or ''

PAST = {}
def merge(old, new, log):
    """同一場：新的有值才蓋過去；報名日期以研訓院專區（rank 2）為準，不會被比較早的公告蓋回來"""
    t = TODAY.isoformat()
    for e in new:
        o = old.get(e['id'])
        if not o:
            if last_day(e) and last_day(e) < t:                              # 已經過去的不補進行事曆，只記下來當「上一次」的參考
                p = PAST.get(e['org'])
                if not p or (p['signup'] or [''])[0] < (e.get('signup') or {}).get('from', ''): PAST[e['org']] = dict(y=e['y'], signup=[e['signup']['from'], e['signup']['to']] if e.get('signup') else None, exam=(e.get('exam') or {}).get('from'))
                continue
            e['found'] = t; old[e['id']] = e; log.append(('new', e, '')); continue
        for k in ('signup', 'exam', 'note', 'stages', 'source'):
            v = e.get(k)
            if not v or v == o.get(k): continue
            if k in ('signup', 'source') and e['rank'] < o.get('rank', 1): continue
            if k in ('signup', 'exam'):
                same = o.get(k) and (o[k]['from'], o[k]['to']) == (v['from'], v['to'])
                if not same: log.append(('date', e, f'{"報名" if k == "signup" else "考試"}：{fmt(o.get(k))} → {fmt(v)}'))
            o[k] = v
        o['rank'] = max(o.get('rank', 1), e['rank'])
    return old

def fmt(r):
    if not r: return '沒有日期'
    return r['from'] if r['from'] == r['to'] else f'{r["from"]}～{r["to"]}'

def newer(a, b):
    """程式讀到的上一次、程式裡寫的上一次，取比較晚的；同一次就補上考試日"""
    if not a or not b: return a or b
    if a['signup'] == b['signup']: return dict(a, exam=a['exam'] or b['exam'])
    return a if (a['signup'] or [''])[0] > (b['signup'] or [''])[0] else b

def waiting(exams, hints={}):
    out = []; t = TODAY.isoformat()
    for k, g in ORGS.items():
        mine = sorted((e for e in exams if e['org'] == k and last_day(e)), key=last_day); last = mine[-1] if mine else None
        if g['group'] != '銀行' and any(e['org'] == k and (not last_day(e) or last_day(e) >= t) for e in exams) or any(e['org'] == k and (e.get('signup') or {}).get('to', '') >= t for e in exams): continue
        last_ = dict(y=last['y'], signup=[last['signup']['from'], last['signup']['to']] if last.get('signup') else None, exam=(last.get('exam') or {}).get('from')) if last else newer(PAST.get(k), g.get('last'))
        out.append(dict(org=k, name=g['name'], source=g['source'], group=g['group'], keywords=g['keywords'], last=last_, **({'hint': hints[k]['text']} if k in hints and hints[k]['until'] >= t else {})))
    return out

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--out', required=True); ap.add_argument('--only', default=','.join(SOURCES)); ap.add_argument('--fix'); ap.add_argument('--report')
    a = ap.parse_args(); t = TODAY.isoformat()
    D = json.load(open(a.out, encoding='utf-8')) if os.path.exists(a.out) else dict(version=1, updated='', checked={}, exams=[], waiting=[], seen=[], past={})
    before = json.dumps([D['exams'], D['waiting']], ensure_ascii=False, sort_keys=True); SEEN.update(D.get('seen', [])); PAST.update(D.get('past', {})); SIG.update(D.get('watch', {})); sig0 = dict(SIG); seen0 = set(SEEN); old = {e['id']: e for e in D['exams']}; log = []; bad = []
    fixp = a.fix or os.path.join(os.path.dirname(os.path.abspath(__file__)), 'guoying_fix.json'); fix = json.load(open(fixp, encoding='utf-8')) if os.path.exists(fixp) else {}
    stale_check = False
    for s in a.only.split(','):
        try: new = SOURCES[s]()
        except Exception as e: print(f'::warning::{s} 這次沒有讀到，維持原樣：{e}'); bad.append(s); continue
        for o in [x['org'] for x in new] + list(NEWSEEN):                    # 第一次看某一家：沒寫日期的公告是舊的，記下來就好，不放上去
            if o in NEWSEEN and not any(k.startswith(o + ':') for k in seen0): new = [x for x in new if x['org'] != o or x['signup'] or x['exam']]
        for v in NEWSEEN.values(): SEEN.update(v)
        merge(old, new, log); print(f'{s}：讀到 {len(new)} 場'); [print('   ', e['y'], e['name'], '報名', fmt(e['signup']), '考試', fmt(e['exam'])) for e in new]
        if not D['checked'].get(s) or (TODAY - dt.date.fromisoformat(D['checked'][s])).days >= 7: D['checked'][s] = t; stale_check = True
    for i, f in fix.get('exams', {}).items():                              # 人工核對過的
        o = old.setdefault(i, {}); o.update(f); o['id'] = i
        if f.get('signup') and f.get('exam'): o['auto'] = False
    yp = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'yearly_exams.json')
    if os.path.exists(yp):                                                 # 一年一次、人工對過的
        for e in json.load(open(yp, encoding='utf-8'))['exams']: old[e['id']] = e
    for i in fix.get('hide', []): old.pop(i, None)
    keep = (TODAY - dt.timedelta(400)).isoformat()
    D['exams'] = sorted((e for e in old.values() if (last_day(e) >= keep if last_day(e) else e.get('found', t) >= (TODAY - dt.timedelta(60)).isoformat())), key=lambda e: ((e.get('signup') or {}).get('from') or '9', e['id'])); D['waiting'] = waiting(D['exams'], fix.get('hints', {}))
    changed = before != json.dumps([D['exams'], D['waiting']], ensure_ascii=False, sort_keys=True)
    D['seen'] = sorted(SEEN); D['past'] = PAST; D['watch'] = SIG
    if changed: D['updated'] = t
    if changed or stale_check or SEEN != seen0 or SIG != sig0:
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        with open(a.out, 'w', encoding='utf-8') as f: json.dump(D, f, ensure_ascii=False, indent=1); f.write('\n')
    log = [x for x in log if x[1]['id'] not in fix.get('exams', {}) and x[1]['id'] in old]
    if a.report and (log or CHANGED):
        with open(a.report, 'w', encoding='utf-8') as f:
            f.write('行事曆已經自動更新，有空看一下日期對不對：\n\n')
            for kind, e, msg in log:
                f.write(f'- **{e["y"]} 年 {e["name"]}** ' + (f'新招考，報名 {fmt(e["signup"])}，考試 {fmt(e["exam"])}' if kind == 'new' else msg) + f'　[官方公告]({e["source"]})\n')
            for name, url in CHANGED: f.write(f'- **{name}**換新的了，請 Claude 看官網加上新年度的日期　[官網]({url})\n')
            f.write('\n日期不對的話，跟 Claude 說，會改在 `tools/guoying_fix.json`。\n')
    print('有變動' if changed else '沒有變動')
    old_src = [s for s in bad if not D['checked'].get(s) or (TODAY - dt.date.fromisoformat(D['checked'][s])).days > 14]
    if old_src: print(f'::error::{"、".join(old_src)} 超過兩個禮拜沒讀到了，網站可能改版'); return 3
    return 0

if __name__ == '__main__': sys.exit(main())
