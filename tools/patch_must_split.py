#!/usr/bin/env python3
"""白紙六法 0.19.1：必讀 100 條——考科名稱是好幾科合在一起（例如公職社工師的「行政法、社會福利政策與法規」）
而且那幾份試卷幾乎對不到法條時，改用拆開後的每一科（行政法…）去找。已經加過就跳過。"""
import sys
OLD = '''  const rev = await FQ.reverse(), lc = {};
  for (const [k, refs] of Object.entries(rev)) if (mine.has(k.split(':')[0])) for (const [law] of refs) lc[law] = (lc[law] || 0) + 1;'''
NEW = '''  const rev = await FQ.reverse(), lc = {};
  for (const [k, refs] of Object.entries(rev)) if (mine.has(k.split(':')[0])) for (const [law] of refs) lc[law] = (lc[law] || 0) + 1;
  if (!Object.values(lc).some(v => v >= 5)) {   // 合併的考科（「行政法、社會福利政策與法規」）都是申論題、對不到法條：拆開每一科再找
    const parts = [...new Set(subj.flatMap(x => x.split(/[、，,]/)).map(x => x.replace(/[（(].*$/, '')).filter(x => x.length >= 2 && !subj.includes(x)))];
    for (const r of idx.papers) if (parts.some(x => String(r[2]).replace(/\\s/g, '').includes(x))) mine.add(r[0]);
    for (const [k, refs] of Object.entries(rev)) if (mine.has(k.split(':')[0])) for (const [law] of refs) lc[law] = (lc[law] || 0) + 1;
  }'''
OLD2 = '''function classFamilies(level, cls) {
  const m = new Map();'''
NEW2 = '''function classFamilies(level, cls) {
  if (/^(專技|相當)/.test(level || '')) return [];   // 專技常是十幾種醫事、社工考試合辦一場，類科本身就分得出來，不用再選考試
  const m = new Map();'''
for p in sys.argv[1:]:
    s = open(p, encoding='utf-8').read()
    if '合併的考科（' in s: print(p, '已經加過，跳過'); continue
    assert s.count(OLD) == 1, p
    s = s.replace(OLD, NEW)
    assert s.count(OLD2) == 1, p
    s = s.replace(OLD2, NEW2)
    s = s.replace("window.LIUFA_VERSION = '0.19.0・2026-12-10';", "window.LIUFA_VERSION = '0.19.1・2026-12-10';")
    s = s.replace("window.LIUFA_LOG = [\n  ['12/10', [", "window.LIUFA_LOG = [\n  ['12/10', ['必讀 100 條：公職社工師、公職護理師、公職心理師這類考科合在一起又都是申論題的類組，改用拆開後的科目（例如行政法）找出常考條文','設定類組：選專技類科（護理師、社工師、心理師等）不會再跳出一長串「選考試」的選單',", 1)
    open(p, 'w', encoding='utf-8').write(s); print(p, 'OK')
