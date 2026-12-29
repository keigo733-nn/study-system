#!/usr/bin/env python3
"""六法設定頁接上白紙考試行事曆（https://keigo733-nn.github.io/calendar/）。
1. 設定頁「我的考試」多一顆「從考試行事曆選 ↗」。
2. 行事曆的「帶到白紙六法」會開 #settings?examName=…&examDate=…，設定頁先填好欄位，按儲存才記住。
用法：python3 tools/patch_calendar.py docs/index.html docs/demo.html（已經改過就不會重複改）"""
import sys
MARK = '/* calendar-prefill */'
for p in sys.argv[1:]:
    s = open(p, encoding='utf-8').read()
    if MARK in s:
        print(p, 'already'); continue
    a = "async function mount(view) {\n  const s = await settings();\n  view.innerHTML = `<header class=\"page-h\"><h1>設定與備份</h1></header>"
    assert s.count(a) == 1, p + ': mount not found'
    s = s.replace(a, a.replace('mount(view)', 'mount(view, p)'))
    b = '<button class="btn" id="sToSf" type="button" title="在白紙書房開啟，書房會先問你要不要換成這些科目">把考科帶到白紙書房 ↗</button></div>'
    assert s.count(b) == 1, p + ': sToSf not found'
    s = s.replace(b, b[:-6] + '\n      <a class="btn" href="https://keigo733-nn.github.io/calendar/" target="_blank" rel="noopener" title="國考和技檢的報名日、考試日">從考試行事曆選日期 ↗</a></div>')
    c = "    toast('已儲存');\n  };\n"
    i = s.find(c, s.find("$('#sSave').onclick = async () => {"))
    assert i > 0, p + ': sSave not found'
    i += len(c)
    s = s[:i] + ("  " + MARK + "\n"
        "  if (p && typeof p === 'object' && (p.examName || p.examDate)) {\n"
        "    if (p.examName) $('#sExam').value = String(p.examName).slice(0, 80);\n"
        "    if (/^\\d{4}-\\d{2}-\\d{2}$/.test(p.examDate || '')) $('#sDate').value = p.examDate;\n"
        "    toast('已帶入行事曆的考試，確認後按「儲存」');\n"
        "  }\n") + s[i:]
    open(p, 'w', encoding='utf-8').write(s)
    print(p, 'patched')
