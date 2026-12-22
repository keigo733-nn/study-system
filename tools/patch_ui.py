#!/usr/bin/env python3
"""白紙六法 0.22.0：介面整理（只動版面樣式和首頁幾行標記，不動資料與功能）。用法：python3 tools/patch_ui.py docs/index.html"""
import sys
p = sys.argv[1]; s = open(p, encoding='utf-8').read()
if 'UI-0220-START' in s: sys.exit('已經套用過')
def rep(a, b):
    global s
    assert s.count(a) == 1, (s.count(a), a[:70]); s = s.replace(a, b)

CSS = r'''/* ==UI-0220-START== 介面整理：層次、對齊、手機版面。只影響螢幕，不影響列印 */
@media screen{
/* 頁首 */
.page-h h1{font-size:1.75rem;letter-spacing:.03em}
.ph-date{color:var(--sub);font-variant-numeric:tabular-nums}
.view:has(#hPlan:not([hidden]) .pl-top) .ph-cd{display:none}
body[data-page=cards] .view{max-width:var(--readw,900px);margin-inline:auto}
body[data-page=cards] .cd-card{max-width:none}
/* 左側選單 */
.nav-a{transition:background .12s,color .12s}
.nav-a:not(.on){color:color-mix(in srgb,var(--ink) 82%,var(--sub))}
.nav-a:not(.on):hover{background:color-mix(in srgb,var(--red-soft) 50%,transparent)}
.nav-n{background:var(--seal-soft);color:var(--ink);min-width:1.9em;text-align:center;font-variant-numeric:tabular-nums}
/* 選單、勾選 */
select:not([multiple]):not([size]){appearance:none;-webkit-appearance:none;padding-right:32px;background-image:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 12 12' fill='none' stroke='%23888' stroke-width='1.6' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M2.5 4.5 6 8l3.5-3.5'/%3E%3C/svg%3E");background-repeat:no-repeat;background-position:right 11px center;background-size:12px;text-overflow:ellipsis}
input[type=radio],input[type=checkbox]{flex:none;width:17px;height:17px;padding:0}
/* 首頁：一張主卡，其他安靜 */
body[data-page=home] #view .card{border-top:var(--bw) solid var(--line)}
body[data-page=home] #view .card>h2::before{content:none}
#view .plan-main{border:var(--bw) solid color-mix(in srgb,var(--red) 30%,var(--line));padding:24px 28px}
.pl-top{display:flex;justify-content:space-between;align-items:center;gap:20px}
.pl-top h2{font-family:var(--display);font-size:1.35rem;margin:0 0 4px}
.pl-left{flex:none;text-align:right;color:var(--sub);font-size:.85rem;line-height:1.4}
.pl-left b{font-family:var(--serif);font-size:2.6rem;line-height:1;color:var(--seal);margin:0 4px;font-variant-numeric:tabular-nums}
.pl-left span{display:block}
.plan-main .pl-prog{display:grid;gap:8px;margin:16px 0 6px;color:var(--sub)}
.plan-main .pl-prog b{color:var(--ink)}
.plan-main .wm-bar{width:100%;margin:0;height:8px}
.plan-main .wm-bar i.hi{background:var(--red)}
.plan-main .pl-list{list-style:none;padding:0;counter-reset:pl}
.plan-main .pl-list li{counter-increment:pl;position:relative;margin:0;padding:12px 0 12px 42px;border-top:1px solid var(--line);line-height:1.7}
.plan-main .pl-list li:first-child{border-top:0}
.plan-main .pl-list li:last-child{padding-bottom:0}
.plan-main .pl-list li::before{content:counter(pl);position:absolute;left:0;top:12px;width:28px;height:28px;border-radius:50%;display:grid;place-items:center;background:var(--red-soft);color:var(--red);font-weight:700;font-size:.88rem}
.plan-main .pl-list a{font-weight:700;text-decoration:none;white-space:nowrap;margin-left:6px}
.plan-main .pl-list a:hover{text-decoration:underline}
/* 兩週 */
.strip-h{margin-bottom:12px}.strip-h h2{margin:0}
.sd{border-color:transparent;background:var(--bg);min-height:78px;padding:8px 10px;transition:border-color .12s}
.sd:hover{border-color:var(--red)}
.sd.has{border-color:transparent;background:color-mix(in srgb,var(--red-soft) 62%,var(--card))}
.sd.mini,.sd.mini.has{background:transparent;border:1px dashed var(--line)}
.sd.today{border:2px solid var(--red);background:var(--card)}
.sd-bar{background:color-mix(in srgb,var(--red) 14%,transparent)}
/* 「怎麼讀書」收成一行 */
.card.loop{background:transparent;box-shadow:none;padding:12px 24px}
.card.loop summary{margin:0}.card.loop details[open] summary{margin-bottom:8px}
/* 首頁小卡：按鈕貼齊底部 */
.home-grid .card:not([hidden]){display:flex;flex-direction:column;align-items:stretch}
.home-grid .card>.btn:last-child{align-self:flex-start;margin-top:auto}
.home-grid .card>p{margin-top:0}
.big-n{font-family:var(--serif);font-size:2.4rem;line-height:1.1;font-variant-numeric:tabular-nums}
/* 考古題分頁：連成一條 */
.exam-tabs{display:flex;gap:2px;padding:4px;background:color-mix(in srgb,var(--ink) 7%,transparent);border-radius:calc(var(--r-sm) + 4px)}
.exam-tabs .btn{background:transparent;border-color:transparent;font-weight:500!important;padding:4px 14px}
.exam-tabs .btn.primary{background:var(--card);color:var(--red);font-weight:700!important;box-shadow:0 1px 3px rgba(0,0,0,.14)}
.exam-tabs .btn.primary:hover{color:var(--red);filter:none}
/* 選項：字母放進圓圈 */
.opt{align-items:center;gap:12px}
.opt b{flex:0 0 28px;height:28px;border-radius:50%;display:grid;place-items:center;background:var(--bg);font-size:.88rem;line-height:1;align-self:flex-start}
.opt:hover:not(:disabled) b,.opt.chosen b{background:var(--red);color:var(--on-accent)}
.opt.right b{background:var(--ok);color:var(--card)}
.opt.wrong b{background:var(--no);color:var(--card)}
.opt.missed b{color:var(--ok);box-shadow:inset 0 0 0 1.5px var(--ok)}
/* 法條頁：說明在左、按鈕在右 */
#mustHot:has(#mustOpen),#enHot:has(#enOpen){display:grid;grid-template-columns:minmax(0,1fr) auto;column-gap:24px;align-items:center}
#mustHot:has(#mustOpen) h2,#enHot:has(#enOpen) h2{margin-bottom:2px}
#mustHot:has(#mustOpen) p,#enHot:has(#enOpen) p{margin:0;grid-column:1}
#mustHot:has(#mustOpen) #mustL,#enHot:has(#enOpen) #enHotL{grid-column:2;grid-row:1/3}
.art-head{margin-bottom:14px}.art-head .law,.art-head .no{font-size:1.6rem}
.cd-notes .btn{flex:none}
}
@media screen and (max-width:700px){
.page-h h1{font-size:1.55rem}
.page-h{row-gap:6px;margin-bottom:14px}
/* 底部選單：數字放圖示右上角 */
.side{background:var(--card);padding:4px 4px calc(4px + env(safe-area-inset-bottom));box-shadow:0 -4px 16px rgba(0,0,0,.05)}
.nav-a{position:relative;gap:2px;min-height:50px;justify-content:center;padding:4px 0;white-space:nowrap}
.nav-a.on{background:transparent}
.nav-a svg{box-sizing:content-box;padding:3px 9px;border-radius:999px}
.nav-a.on svg{background:var(--red-soft)}
.nav-n{position:absolute;top:1px;left:calc(50% + 5px);margin:0;min-width:17px;padding:0 4px;font-size:.62rem;line-height:16px;background:var(--seal);color:var(--on-accent);box-shadow:0 0 0 2px var(--card)}
.score{bottom:calc(59px + env(safe-area-inset-bottom))}
/* 首頁 */
#view .plan-main{padding:18px 16px}
.pl-top{gap:12px}.pl-left b{font-size:2.1rem}.pl-left{font-size:.78rem}
.sgrid{grid-template-columns:repeat(7,minmax(0,1fr));gap:4px}
.sd{padding:7px 2px;gap:4px;align-items:center;text-align:center;min-height:86px;font-size:.7rem}
.sd.mini{min-height:62px}
.sd-h small{display:block;margin:0;font-size:.66rem}
.sd-bar{width:70%}
.sd-l b{display:block;font-size:.95rem;line-height:1.25}.sd-l .muted{font-size:.66rem}
.card.loop{padding:10px 16px}
.sd-l b+br,.sd-l:has(.sd-due)>.muted:first-child,.sd-l:has(.sd-due)>.muted:first-child+br{display:none}.sd-due{display:block}
#toast{bottom:calc(74px + env(safe-area-inset-bottom))}
/* 考古題 */
.page-h:has(.exam-tabs){padding-right:0}.page-h:has(.exam-tabs) h1{padding-right:46px}
.exam-tabs{width:100%;flex-wrap:nowrap;overflow-x:auto;scrollbar-width:none}
.exam-tabs::-webkit-scrollbar{display:none}
.exam-tabs .btn{flex:1 0 auto;padding:4px 7px}
.prow{row-gap:2px}.pr-n{display:flex;gap:10px}.pr-n br{display:none}
/* 考點：出處移到內容下面，內容用滿整行 */
.pt{grid-template-columns:1.4em minmax(0,1fr) auto}
.pt>.psrc{grid-column:2;grid-row:2;margin:0;white-space:normal}
.pt>.pdel{grid-column:3;grid-row:1;padding:4px 8px}
/* 搜尋提示：一行左右滑 */
.hints{flex-wrap:nowrap;overflow-x:auto;scrollbar-width:none;margin-inline:-12px;padding-inline:12px}
.hints::-webkit-scrollbar{display:none}.hints .chip{flex:none}
}
@media screen and (max-width:480px){#mustHot:has(#mustOpen),#enHot:has(#enOpen){column-gap:14px}}
/* ==UI-0220-END== */
'''
rep('/* ==BZ-BIG-START== */', CSS + '/* ==BZ-BIG-START== */')
rep("""<span class="muted">${dateStr().replace(/-/g, '/')}${n != null && n >= 0 ? `・距離${esc(s.examName || '考試')}還有 <b class="cd-inline">${n}</b> 天` : ''}</span></header>""",
    """<span class="ph-date">${dateStr().replace(/-/g, '/')}（${wd(dateStr())}）${n != null && n >= 0 ? `<span class="ph-cd">・距離${esc(s.examName || '考試')}還有 <b class="cd-inline">${n}</b> 天</span>` : ''}</span></header>""")
rep("""<h2>🗓 今天的份 <span class="muted small">距離${esc(s.examName || '考試')} ${left} 天</span></h2>""",
    """<div class="pl-top"><h2>今天的份</h2><div class="pl-left"><span>${esc(s.examName || '考試')}</span>還有<b>${left}</b>天</div></div>""")
rep("`・照這個速度，考前 14 天練完`", "todo.length ? '・照這個速度，考前 14 天練完' : '・全部練過一輪了'")
rep('<h2>🗓 今天的份</h2>', '<h2>今天的份</h2>')
rep('<div class="row"><button class="btn small" id="tList"', '<div class="exam-tabs"><button class="btn small" id="tList"')
rep('type="button">✎ 作文・申論</button>', 'type="button">作文・申論</button>')
rep("window.LIUFA_VERSION = '0.21.0・2026-12-19';\nwindow.LIUFA_LOG = [\n", """window.LIUFA_VERSION = '0.22.0・2026-12-22';
window.LIUFA_LOG = [
  ['12/22', ['介面整理：首頁「今天的份」放大成主卡，倒數天數和進度一眼看到；兩週日曆在手機上改成一週一排','手機底部選單的待複習數字移到圖示右上角；考點頁的內容不再被擠成窄窄一欄；考古題分頁排成一條','選擇題的 A、B、C、D 放進圓圈，答對答錯更好認；下拉選單、勾選框統一樣式']],
""")
open(p, 'w', encoding='utf-8').write(s); print('ok')
