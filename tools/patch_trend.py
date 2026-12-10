#!/usr/bin/env python3
"""白紙六法 0.19.0：近年冷熱、跨考試共同考點。
用法：python3 patch_trend.py docs/index.html docs/demo.html（已經加過就跳過）"""
import sys

MARK = '/* ---------- 冷熱與跨考試'


def rep(s, old, new, label):
    if s.count(old) != 1:
        raise SystemExit(f'找不到（或不只一處）：{label}')
    return s.replace(old, new)


FREQ_ADD = r'''/* ---------- 冷熱與跨考試：從每一題的年份、考試別算出來 ---------- */
const FAMS = ['高普考', '地特', '初等', '司法特考', '警察特考', '關務特考', '其他特考', '升官等', '專技', '郵局', '國營'];
function famOf(name, pid) {
  if (/POST/.test(pid)) return '郵局';
  if (/MOEA/.test(pid)) return '國營';
  name = String(name || '');
  if (name.includes('專門職業')) return '專技';
  if (/升官等|升資|晉/.test(name)) return '升官等';
  if (name.includes('初等')) return '初等';
  if (name.includes('地方政府')) return '地特';
  if (name.includes('高等考試')) return '高普考';
  if (/司法|法務官/.test(name)) return '司法特考';
  if (/警察|消防/.test(name)) return '警察特考';
  if (name.includes('關務')) return '關務特考';
  return '其他特考';
}
const isMain = pid => /^\d{6}-/.test(pid);           // 考選部題庫；郵局、國營只有近幾年，不拿來算冷熱
let TB = null;
async function trendBase() {
  if (TB) return TB;
  const idx = await bankIndex(), ex = {}, per = {};
  for (const r of idx.papers) { const e = idx.exams[r[1]]; if (!e) continue; ex[r[0]] = e; if (isMain(r[0])) per[+e[1]] = (per[+e[1]] || 0) + 1; }
  const ys = Object.keys(per).map(Number), maxY = Math.max(...ys);
  const r0 = maxY - 4, e0 = maxY - 14, sum = (a, b) => ys.filter(y => y >= a && y <= b).reduce((t, y) => t + per[y], 0);
  return (TB = { ex, maxY, r0, e0, pRec: sum(r0, maxY) || 1, pEar: sum(e0, r0 - 1) || 1 });
}
/** 一條法條的冷熱：{rec 近五年次數, ear 之前十年次數, by {年: 次數}, hot, cold, fams [考試別]} */
async function trendOf(items) {
  const B = await trendBase(), by = {}, fams = new Set();
  let rec = 0, ear = 0;
  for (const x of items || []) {
    const e = B.ex[x.pid]; if (!e) continue;
    fams.add(famOf(e[2], x.pid));
    if (!isMain(x.pid)) continue;
    const y = +e[1]; by[y] = (by[y] || 0) + 1;
    if (y >= B.r0) rec++; else if (y >= B.e0) ear++;
  }
  const rr = rec / B.pRec, er = ear / B.pEar;          // 依每年試卷數校正後再比
  return { rec, ear, by, hot: rec >= 6 && rr >= 2.5 * er, cold: ear >= 10 && rr <= 0.25 * er, fams: FAMS.filter(f => fams.has(f)), B };
}
/** 每年考幾次的小長條（近五年顏色深） */
function spark(t) {
  const ys = []; for (let y = t.B.e0; y <= t.B.maxY; y++) ys.push(y);
  const mx = Math.max(1, ...ys.map(y => t.by[y] || 0));
  return `<span class="fq-spark" aria-hidden="true">${ys.map(y => `<i class="${y >= t.B.r0 ? 'r' : ''}" style="height:${Math.max(6, Math.round((t.by[y] || 0) / mx * 100))}%${t.by[y] ? '' : ';opacity:.18'}" title="${y} 年 ${t.by[y] || 0} 次"></i>`).join('')}</span>`;
}
const trendTag = t => t.hot ? '<span class="mr-tag hot">🔥 近年變熱</span>' : t.cold ? '<span class="mr-tag cold">🧊 近年少考</span>' : '';
function trendHtml(t) {
  const span = `${t.B.r0}～${t.B.maxY}`;
  return `<p class="fq-trend small">${trendTag(t)}近 5 年（${span}）考 <b>${t.rec}</b> 次・之前 10 年考 <b>${t.ear}</b> 次（每年 ${(t.rec / 5).toFixed(1)} 次 vs ${(t.ear / 10).toFixed(1)} 次）${spark(t)}</p>`
    + (t.fams.length >= 2 ? `<p class="fq-fam small"><b>${t.fams.length} 種考試</b>都考過：${t.fams.join('、')}</p>` : '')
    + (t.cold ? '<p class="muted small">之前常考、近年很少考：可能修法後條號變了、條文刪了，或出題方向轉了，先看修正沿革。</p>' : '');
}

/* ---------- 法條頁：考過幾次＋依法條刷題 ---------- */'''

FREQ_ART_OLD = '''    ${await (async () => { const s = stateOf(c.items.filter(x => x.no > 0), await myState());'''
FREQ_ART_NEW = '''    ${await trendOf(c.items).then(trendHtml).catch(() => '')}
    ${await (async () => { const s = stateOf(c.items.filter(x => x.no > 0), await myState());'''

FREQ_EXP_OLD = '''get mountArticle() { return mountArticle; } };'''
FREQ_EXP_NEW = '''get mountArticle() { return mountArticle; }, get trendOf() { return trendOf; }, get trendTag() { return trendTag; } };'''

# ---- 必讀 100 條：多兩個篩選 ----
MUST_ROW_OLD = '''rows.push({ law, p: by[law].p, art, c, qs, s: FQ.stateOf(qs, st) }); }
  }
  rows.sort((a, b) => b.c - a.c);
  return { rows: rows.slice(0, 100), laws: laws.length, lawSet: laws, subj: s.subjects, cls: s.examClass, st };'''
MUST_ROW_NEW = '''rows.push({ law, p: by[law].p, art, c, qs, s: FQ.stateOf(qs, st), t: await FQ.trendOf(items[art]).catch(() => null) }); }
  }
  rows.sort((a, b) => b.c - a.c);
  const hot = rows.filter(x => x.t?.hot).sort((a, b) => b.t.rec - a.t.rec).slice(0, 50);
  const cross = rows.filter(x => x.t?.fams.length >= 5).sort((a, b) => b.t.fams.length - a.t.fams.length || b.c - a.c).slice(0, 50);
  return { rows: rows.slice(0, 100), hot, cross, laws: laws.length, lawSet: laws, subj: s.subjects, cls: s.examClass, st };'''

CACHE_OLD = '''  for (const x of r.rows) x.s = FQ.stateOf(x.qs, st);'''
CACHE_NEW = '''  for (const x of [...r.rows, ...(r.hot || []), ...(r.cross || [])]) x.s = FQ.stateOf(x.qs, st);'''

DRAW_POOL_OLD = '''  let f = 'all';
  /** 目前篩選的條文考過的選擇題：依排名、同題去重；「還沒練過」只出沒做過的題，「做錯過」只出做錯的題 */
  const pool = () => {
    const seen = new Set(), out = [];
    for (const x of r.rows) {'''
DRAW_POOL_NEW = '''  let f = 'all';
  const base = () => f === 'hot' ? (r.hot || []) : f === 'cross' ? (r.cross || []) : r.rows;
  /** 目前篩選的條文考過的選擇題：依排名、同題去重；「還沒練過」只出沒做過的題，「做錯過」只出做錯的題 */
  const pool = () => {
    const seen = new Set(), out = [];
    for (const x of base()) {'''

DRAW_ROWS_OLD = '''    const rows = r.rows.map((x, i) => ({ ...x, i: i + 1 })).filter(x => f === 'all' || (f === 'new' ? !x.s.done : x.s.wrong));'''
DRAW_ROWS_NEW = '''    const rows = base().map((x, i) => ({ ...x, i: i + 1 })).filter(x => f === 'all' || f === 'hot' || f === 'cross' || (f === 'new' ? !x.s.done : x.s.wrong));
    const lead = f === 'hot' ? `近 5 年考的次數，比之前 10 年明顯變多的條文（已依每年試卷多寡校正），共 ${(r.hot || []).length} 條，依近 5 年次數排。多半跟修法、新議題有關。`
      : f === 'cross' ? `高普考、地特、初等、各種特考、專技、郵局、國營裡，至少 5 種考試都考過的條文，共 ${(r.cross || []).length} 條。同時準備好幾種考試的人，先讀這些最划算。`
      : `從「${esc(r.cls || r.subj.join('、'))}」會考到的 ${r.laws} 部法規裡，挑出全國考試考過最多次的 100 條。排名用全部考試的次數，題目夠多才準。`;'''

DRAW_LEAD_OLD = '''    box.innerHTML = `<p class="muted small">從「${esc(r.cls || r.subj.join('、'))}」會考到的 ${r.laws} 部法規裡，挑出全國考試考過最多次的 100 條。排名用全部考試的次數，題目夠多才準。</p>
      <div class="hints"><button type="button" class="chip${f === 'all' ? ' on' : ''}" data-mf="all">全部 100 條</button><button type="button" class="chip${f === 'new' ? ' on' : ''}" data-mf="new">還沒練過（${nNew}）</button><button type="button" class="chip${f === 'wrong' ? ' on' : ''}" data-mf="wrong">做錯過（${nW}）</button></div>
      <div class="mr-go">${pool().length ? `<button type="button" class="btn primary small" data-mgo>▶ 練這${f === 'all' ? ' 100 條' : f === 'new' ? '些還沒練過的條文' : '些做錯過的條文'}考過的題（${pool().length} 題）</button>'''
DRAW_LEAD_NEW = '''    box.innerHTML = `<p class="muted small">${lead}</p>
      <div class="hints"><button type="button" class="chip${f === 'all' ? ' on' : ''}" data-mf="all">全部 100 條</button><button type="button" class="chip${f === 'new' ? ' on' : ''}" data-mf="new">還沒練過（${nNew}）</button><button type="button" class="chip${f === 'wrong' ? ' on' : ''}" data-mf="wrong">做錯過（${nW}）</button>${(r.hot || []).length ? `<button type="button" class="chip${f === 'hot' ? ' on' : ''}" data-mf="hot">🔥 近年變熱（${r.hot.length}）</button>` : ''}${(r.cross || []).length ? `<button type="button" class="chip${f === 'cross' ? ' on' : ''}" data-mf="cross">🌐 跨考試必考（${r.cross.length}）</button>` : ''}</div>
      <div class="mr-go">${pool().length ? `<button type="button" class="btn primary small" data-mgo>▶ 練這${f === 'all' ? ' 100 條' : f === 'new' ? '些還沒練過的條文' : f === 'wrong' ? '些做錯過的條文' : f === 'hot' ? '些近年變熱的條文' : '些跨考試必考的條文'}考過的題（${pool().length} 題）</button>'''

DRAW_LI_OLD = '''        <span class="muted small">考過 ${x.c} 次</span>${x.s.wrong'''
DRAW_LI_NEW = '''        <span class="muted small">${f === 'hot' && x.t ? `近 5 年平均每年 ${(x.t.rec / 5).toFixed(1)} 次，之前每年 ${(x.t.ear / 10).toFixed(1)} 次` : f === 'cross' && x.t ? `${x.t.fams.length} 種考試・考過 ${x.c} 次` : `考過 ${x.c} 次`}</span>${f !== 'hot' && x.t?.hot ? '<span class="mr-tag hot">🔥</span>' : ''}${x.s.wrong'''

CSS_ANCHOR = '.mr-tag.wrong{'
CSS_ADD = ('.mr-tag.hot{background:color-mix(in oklab,#E0592A 15%,transparent);color:#C2481E}'
           '.mr-tag.cold{background:color-mix(in oklab,#2F6FA8 14%,transparent);color:#2F6FA8}'
           '.fq-trend .mr-tag{margin:0 6px 0 0}.fq-trend,.fq-fam{margin:2px 0 6px}'
           '.fq-spark{display:inline-flex;align-items:flex-end;gap:2px;height:16px;vertical-align:-3px;margin-left:8px}'
           '.fq-spark i{display:block;width:5px;background:#9aa3ad;border-radius:1px}.fq-spark i.r{background:#E0592A}\n')

VER_OLD = None  # 版本號另外處理


def patch(path):
    s = open(path, encoding='utf-8').read()
    if MARK in s:
        print(path, '已經加過，跳過'); return
    s = rep(s, '/* ---------- 法條頁：考過幾次＋依法條刷題 ---------- */', FREQ_ADD, 'freq 插入點')
    s = rep(s, FREQ_ART_OLD, FREQ_ART_NEW, '法條頁冷熱')
    s = rep(s, FREQ_EXP_OLD, FREQ_EXP_NEW, 'freq 匯出')
    s = rep(s, MUST_ROW_OLD, MUST_ROW_NEW, '必讀資料')
    s = rep(s, CACHE_OLD, CACHE_NEW, '必讀快取')
    s = rep(s, DRAW_POOL_OLD, DRAW_POOL_NEW, '必讀出題')
    s = rep(s, DRAW_ROWS_OLD, DRAW_ROWS_NEW, '必讀清單')
    s = rep(s, DRAW_LEAD_OLD, DRAW_LEAD_NEW, '必讀標題')
    s = rep(s, DRAW_LI_OLD, DRAW_LI_NEW, '必讀每列')
    s = rep(s, "window.LIUFA_VERSION = '0.18.0・2026-12-10';", "window.LIUFA_VERSION = '0.19.0・2026-12-10';", '版本')
    s = rep(s, "window.LIUFA_LOG = [\n  ['12/10', [", "window.LIUFA_LOG = [\n  ['12/10', ['法條頁「考過幾次」多了冷熱：近 5 年和之前 10 年各考幾次、每年的小長條，近年明顯變多標 🔥、近年很少考標 🧊','也列出這一條有幾種考試都考過（高普考、地特、特考、專技、郵局、國營…）','必讀 100 條多兩個篩選：「🔥 近年變熱」和「🌐 跨考試必考」，一樣可以直接練題',", '更新紀錄')
    i = s.index(CSS_ANCHOR)
    s = s[:i] + CSS_ADD + s[i:]
    open(path, 'w', encoding='utf-8').write(s)
    print(path, 'OK')


for p in sys.argv[1:]:
    patch(p)
