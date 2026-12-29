#!/usr/bin/env python3
"""白紙六法 0.21.0：收錄施行細則、規則、辦法（命令）。
法條頁上方加「母法／施行細則」互相跳轉的按鈕；法規名稱旁標出「施行細則」「命令」；統計列分開顯示法律和命令。
已經加過就跳過。用法：python3 tools/patch_orders.py docs/index.html"""
import sys

PATCHES = [
    # 0. 內建法規比線上舊：一打開就查「消防法施行細則」時，線上目錄還沒抓回來 → 等它抓完再查一次
    ('''const EMB_D = {};                     // 內建（打包時）版本的最新異動日期
let remoteTried = false;''',
     '''const EMB_D = {};                     // 內建（打包時）版本的最新異動日期
let remoteTried = false, remoteP = null;'''),
    ('''      refreshRemote();
      return INDEX;''',
     '''      remoteP = refreshRemote();
      return INDEX;'''),
    ('''  const q = parseQuery(raw), r = resolveLaw(q.lawText);
  if (r.err) return { err: r.err };''',
     '''  const q = parseQuery(raw); let r = resolveLaw(q.lawText);
  if (r.err && remoteP) { await remoteP; r = resolveLaw(q.lawText); }   // 內建沒有（例如新收的施行細則）：等線上目錄
  if (r.err) return { err: r.err };'''),
    # 1. 互相連結的小工具（放在 badge 定義後面）
    ('''const badge = law => ({ cache: '<span class="badge ok">已存本機</span>', updated: '<span class="badge">已更新為最新版</span>', stale: '<span class="badge gray">離線：本機舊版</span>' }[law._from] || '');''',
     '''const badge = law => ({ cache: '<span class="badge ok">已存本機</span>', updated: '<span class="badge">已更新為最新版</span>', stale: '<span class="badge gray">離線：本機舊版</span>' }[law._from] || '');
/* ---------- 施行細則・規則・辦法（命令）：和母法互相跳轉 ---------- */
const isOrder = law => (L.lawEntry(law.p)?.kind || law.kind) === '命令';
const orderTag = law => isOrder(law) ? `<span class="badge gray">${/施行細則$/.test(law.n) ? '施行細則' : '命令'}</span>` : '';
function relLinks(law) {
  const ix = L.INDEX; if (!ix) return '';
  const up = L.lawEntry(law.p)?.up || law.up, parent = up && L.lawEntry(up);
  const kids = ix.laws.filter(l => l.up === law.p && !l.x);
  if (!parent && !kids.length) return '';
  const chip = l => `<button type="button" class="chip" data-rel="${esc(l.n)}">${esc(l.n.replace(/^中華民國/, ''))}</button>`;
  return `<div class="hints rel-l" style="margin:6px 0 4px">${parent ? `<span class="muted small">母法</span>${chip(parent)}` : ''}${kids.length ? `<span class="muted small">${kids.every(l => /施行細則$/.test(l.n)) ? '施行細則' : '相關施行細則・規則'}</span>${kids.map(chip).join('')}` : ''}</div>`;
}
function bindRel(box) { $$('[data-rel]', box).forEach(b => b.onclick = () => run(b.dataset.rel)); }'''),
    # 2. 條文頁
    ('''    <div class="art-head"><span class="law">${esc(law.n)}</span><span class="no">${L.artLabel(a.no)}</span>${law.x ? '<span class="badge gray">已廢止</span>' : ''}${badge(law)}</div>
    ${(() => {''',
     '''    <div class="art-head"><span class="law">${esc(law.n)}</span><span class="no">${L.artLabel(a.no)}</span>${orderTag(law)}${law.x ? '<span class="badge gray">已廢止</span>' : ''}${badge(law)}</div>
    ${relLinks(law)}
    ${(() => {'''),
    ('''  $('[data-toc]').onclick = () => toc(law);
  $('[data-read]').onclick = () => readFrom(law, idx);''',
     '''  $('[data-toc]').onclick = () => toc(law);
  bindRel($('#lout'));
  $('[data-read]').onclick = () => readFrom(law, idx);'''),
    # 3. 目錄頁
    ('''  $('#lout').innerHTML = `<article class="card"><div class="art-head"><span class="law">${esc(law.n)}</span>${law.x ? '<span class="badge gray">已廢止</span>' : ''}${badge(law)}</div>
    <div class="meta" style="border:0;margin:0 0 8px;padding:0">最新異動日期：${L.fmtD(law.d)}｜共 ${law.arts.length} 條｜直接輸入條號即可查詢</div>''',
     '''  $('#lout').innerHTML = `<article class="card"><div class="art-head"><span class="law">${esc(law.n)}</span>${orderTag(law)}${law.x ? '<span class="badge gray">已廢止</span>' : ''}${badge(law)}</div>
    <div class="meta" style="border:0;margin:0 0 8px;padding:0">最新異動日期：${L.fmtD(law.d)}｜共 ${law.arts.length} 條｜直接輸入條號即可查詢</div>
    ${relLinks(law)}'''),
    ('''  $$('[data-tm]').forEach(b => b.onclick = () => { tocMode = b.dataset.tm; tocView(law); });''',
     '''  $$('[data-tm]').forEach(b => b.onclick = () => { tocMode = b.dataset.tm; tocView(law); });
  bindRel($('#lout'));'''),
    # 4. 統計列：法律、命令分開算
    ('''$('#lStat').textContent = `${L.INDEX.laws.filter(l => !l.x).length} 部法規・資料日期''',
     '''$('#lStat').textContent = `${(() => { const live = L.INDEX.laws.filter(l => !l.x), o = live.filter(l => l.kind === '命令').length; return o ? `${live.length - o} 部法律＋${o} 部施行細則等命令` : `${live.length} 部法規`; })()}・資料日期'''),
    # 5. 版本與更新紀錄
    ('''window.LIUFA_VERSION = '0.20.0・2026-12-19';
window.LIUFA_LOG = [
''',
     '''window.LIUFA_VERSION = '0.21.0・2026-12-19';
window.LIUFA_LOG = [
  ['12/19 下午', ['收錄最常考的 30 部施行細則（消防法、災害防救法、兩岸人民關係條例、警察法、審計法…），以及建築技術規則、土地登記規則、旅行業管理規則等 8 部常考的規則・辦法；直接輸入「消防法施行細則5」就能查','法條頁上方可以在母法和施行細則之間一鍵切換','考古題寫「○○法施行細則第 X 條」時，以前會被誤算成母法的第 X 條，現在會正確算到施行細則，「考過幾次」更準']],
'''),
]


def main(paths):
    for p in paths:
        s = open(p, encoding='utf-8').read()
        if "const orderTag = law =>" in s:
            print(p, '已經加過，跳過'); continue
        for old, new in PATCHES:
            n = s.count(old)
            if n != 1:
                raise SystemExit(f'{p}：找不到（或不只一處）要修改的程式片段：{old[:60]}…（{n} 處）')
            s = s.replace(old, new)
        open(p, 'w', encoding='utf-8').write(s)
        print(p, '完成')


if __name__ == '__main__':
    main(sys.argv[1:])
