/* ===== cards.js ===== */
(() => {
// 白紙卡片：把筆記裡的粗體字、【】括起來的字變成填空卡，照 1→3→7→14→30→60 天排複習
const db = __M["db"];
const { $, $$, esc, toast, dateStr, addDays } = __M["util"];
const QM = __M["qmeta"];

const LOG_KEY = 'cardLog';
const NEW_PER_DAY = 20;                     // 每天最多開始幾張新卡，避免一次塞爆
const STEPS = QM.STEPS;                     // 跟考古題複習用同一套間隔
const today = () => dateStr();

/* ---------- 從筆記做出卡片 ---------- */
const BLOCKS = 'div, p, li, ul, ol, table, h1, h2, h3, h4, blockquote';
function hash(s) { let h = 5381; for (const c of s) h = ((h << 5) + h + c.codePointAt(0)) >>> 0; return h.toString(36); }

/** 把【】括起來的字換成 <b>，跟粗體一樣當填空 */
function bracketsToBold(root) {
  const walk = document.createTreeWalker(root, NodeFilter.SHOW_TEXT), hit = [];
  for (let n; (n = walk.nextNode());) if (/【[^【】]+】/.test(n.nodeValue)) hit.push(n);
  for (const n of hit) {
    const frag = document.createDocumentFragment(); let last = 0; const s = n.nodeValue;
    s.replace(/【([^【】]+)】/g, (m, inner, i) => {
      if (i > last) frag.append(s.slice(last, i));
      const b = document.createElement('b'); b.textContent = inner; frag.append(b); last = i + m.length; return m;
    });
    if (last < s.length) frag.append(s.slice(last));
    n.replaceWith(frag);
  }
}

/** 一則筆記 → 很多張卡：每一段（含至少一個填空）一張 */
function cardsOf(note) {
  if (!note?.html) return [];
  const box = document.createElement('div'); box.innerHTML = note.html;
  box.querySelectorAll('[contenteditable]').forEach(e => e.removeAttribute('contenteditable'));
  bracketsToBold(box);
  // 最小的段落：本身是區塊、裡面沒有其他區塊
  let blocks = [...box.querySelectorAll(BLOCKS)].filter(el => !el.querySelector(BLOCKS));
  // 最外層直接打的字（沒有包在 div 裡）也算一段
  const loose = [...box.childNodes].filter(n => n.nodeType === 3 ? n.nodeValue.trim() : !n.matches?.(BLOCKS));
  if (loose.length) { const d = document.createElement('div'); loose.forEach(n => d.append(n.cloneNode(true))); blocks.push(d); }
  const out = [];
  blocks.forEach(el => {
    const bs = [...el.querySelectorAll('b, strong')].filter(b => b.textContent.trim() && !b.closest('.chip'));
    if (!bs.length) return;
    const answers = bs.map(b => b.textContent.trim());
    const text = el.textContent.replace(/\s+/g, ' ').trim();
    bs.forEach((b, i) => { const s = document.createElement('span'); s.className = 'cdb'; s.dataset.i = i; s.style.minWidth = Math.min(12, Math.max(2.5, [...answers[i]].length * 1.05)) + 'em'; b.replaceWith(s); });
    out.push({ k: note.id + ':' + hash(text + '|' + answers.join('|')), note: note.id, title: note.title || '（未命名）', subject: note.subject || '', html: el.innerHTML, answers, text });
  });
  return out;
}

async function allCards() {
  const notes = (await db.all('notes')).filter(n => n.id !== 'sample-note');
  return notes.flatMap(cardsOf);
}
const getLog = async () => (await db.getSetting(LOG_KEY, {})) || {};
const setLog = log => db.setSetting(LOG_KEY, log);

/** 今天要練的卡：到期的舊卡＋今天開始的新卡（每天最多 NEW_PER_DAY 張） */
async function dueCards(subject) {
  const [cards, log] = await Promise.all([allCards(), getLog()]), t = today();
  const pool = cards.filter(c => !subject || c.subject === subject);
  const old = pool.filter(c => log[c.k] && !log[c.k].done && log[c.k].due <= t)
    .sort((a, b) => log[a.k].due.localeCompare(log[b.k].due));
  const startedToday = Object.values(log).filter(r => r.first === t).length;
  const fresh = pool.filter(c => !log[c.k]).slice(0, Math.max(0, NEW_PER_DAY - startedToday));
  return { cards, pool, log, old, fresh };
}

/* ---------- 畫面 ---------- */
let queue = [], idx = 0, subject = '', mode = 'due', noteOnly = null, done = 0;

async function mount(view, param) {
  noteOnly = typeof param === 'string' && param ? param : (param?.note || null);
  done = 0;
  view.innerHTML = `<header class="page-h"><h1>卡片</h1><span class="muted small" id="cdSt"></span></header>
    <div id="cdTop"></div>
    <div id="cdMain"><p class="muted">整理中…</p></div>
    <section class="card mt" id="cdList"></section>`;
  await build();
}

async function build() {
  const { cards, pool, log, old, fresh } = await dueCards(subject);
  const t = today();
  const subs = [...new Set(cards.map(c => c.subject).filter(Boolean))];
  if (noteOnly) { queue = cards.filter(c => c.note === noteOnly); mode = 'note'; }
  else { queue = [...old, ...fresh]; mode = 'due'; }
  idx = 0;
  const week = pool.filter(c => log[c.k] && !log[c.k].done && log[c.k].due > t && log[c.k].due <= addDays(t, 7)).length;
  const grad = pool.filter(c => log[c.k]?.done).length;
  const st = $('#cdSt'); if (!st) return;
  st.textContent = cards.length ? `共 ${pool.length} 張・今天 ${old.length} 張到期＋${fresh.length} 張新卡・未來 7 天 ${week} 張・已畢業 ${grad} 張` : '';
  $('#cdTop').innerHTML = cards.length ? `<div class="cd-bar">
      ${subs.length > 1 ? `<select id="cdSub" aria-label="科目"><option value="">全部科目</option>${subs.map(s => `<option${s === subject ? ' selected' : ''}>${esc(s)}</option>`).join('')}</select>` : ''}
      ${noteOnly ? `<span class="muted small">只練「${esc(queue[0]?.title || '')}」這則筆記</span><button class="btn small" type="button" id="cdAll">回到今天的卡片</button>` : ''}
    </div>` : '';
  $('#cdSub') && ($('#cdSub').onchange = e => { subject = e.target.value; build(); });
  $('#cdAll') && ($('#cdAll').onclick = () => { noteOnly = null; history.replaceState(null, '', '#cards'); build(); });
  if (!cards.length) { drawEmpty(); $('#cdList').hidden = true; return; }
  $('#cdList').hidden = false;
  drawCard(); drawList(cards, log);
}

function drawEmpty() {
  $('#cdMain').innerHTML = `<div class="empty"><h2>還沒有卡片</h2>
    <p>卡片從你的<b>筆記</b>做出來，不用另外建：</p>
    <ul class="cd-how">
      <li>在筆記裡<b>選取關鍵字，按工具列的 <b>B</b></b>（或 Ctrl+B），那幾個字就會挖空</li>
      <li>或打字時直接用<b>【】</b>括起來，例如：消滅時效【15 年】</li>
    </ul>
    <p>有填空的那一段，就是一張卡。之後照 1 → 3 → 7 → 14 → 30 → 60 天排複習，想不起來的明天再考。</p>
    <a class="btn primary" href="#notes">去寫筆記</a></div>`;
}

function drawCard() {
  const box = $('#cdMain'); if (!box) return;
  if (idx >= queue.length) {
    box.innerHTML = queue.length || done
      ? `<div class="card done-card"><b>${mode === 'note' ? '這則筆記的卡片練完了。' : '今天的卡片完成了。'}</b> <span class="muted">${done ? `練了 ${done} 張。` : ''}明天再來，系統會把該複習的卡排好。</span></div>`
      : `<div class="card done-card"><b>今天沒有要練的卡片 🎉</b> <span class="muted">筆記裡新增粗體或【】，就會多出新卡。</span></div>`;
    return;
  }
  const c = queue[idx];
  box.innerHTML = `<div class="card cd-card">
      <div class="cd-src"><span>${esc(c.subject)}${c.subject ? '・' : ''}${esc(c.title)}</span><span class="muted small">${idx + 1} / ${queue.length}</span></div>
      <div class="cd-q">${c.html}</div>
      <p class="muted small cd-tip" id="cdTip">先在心裡（或紙上）把空格填出來，再按「看答案」。也可以點單一個空格偷看。</p>
      <div class="row cd-act" id="cdAct"><button class="btn primary" type="button" id="cdShow">看答案</button>
        <a class="btn small ghost" href="#notes" id="cdOpen">打開筆記</a></div></div>`;
  const q = box.querySelector('.cd-q');
  q.querySelectorAll('.cdb').forEach(s => s.onclick = () => reveal(s, c));
  $('#cdShow').onclick = () => { q.querySelectorAll('.cdb').forEach(s => reveal(s, c)); grade(c); };
  $('#cdOpen').onclick = e => { e.preventDefault(); dispatchEvent(new CustomEvent('opennote', { detail: c.note })); };
}
function reveal(s, c) { if (s.classList.contains('on')) return; s.classList.add('on'); s.textContent = c.answers[+s.dataset.i]; }
function grade(c) {
  $('#cdTip').textContent = '對一下答案：全部都想得起來嗎？';
  $('#cdAct').innerHTML = `<button class="btn primary" type="button" id="cdOk">都記得</button><button class="btn" type="button" id="cdNo">有忘記</button>`;
  $('#cdOk').onclick = () => answer(c, true);
  $('#cdNo').onclick = () => answer(c, false);
}
async function answer(c, ok) {
  const log = await getLog(), t = today(), r = log[c.k] || { step: -1, lapses: 0, first: t };
  if (ok) {
    const step = r.step + 1;
    log[c.k] = step >= STEPS.length ? { ...r, step, last: t, done: true } : { ...r, step, last: t, due: addDays(t, STEPS[step]), done: false };
  } else log[c.k] = { ...r, step: 0, last: t, due: addDays(t, 1), lapses: (r.lapses || 0) + 1, done: false };
  await setLog(log);
  const nx = log[c.k];
  toast(ok ? (nx.done ? '這張畢業了 🎓' : `記得！${STEPS[nx.step]} 天後再考`) : '明天再考一次');
  done++; idx++; badge(); drawCard(); drawList(await allCards(), log);
}

function drawList(cards, log) {
  const box = $('#cdList'); if (!box) return;
  const by = new Map();
  cards.forEach(c => { if (!by.has(c.note)) by.set(c.note, { title: c.title, subject: c.subject, n: 0, grad: 0, fresh: 0 }); const g = by.get(c.note); g.n++; if (log[c.k]?.done) g.grad++; if (!log[c.k]) g.fresh++; });
  box.innerHTML = `<h2>我的卡片 <small class="muted">（${by.size} 則筆記・${cards.length} 張）</small></h2>
    <p class="muted small">想考前衝刺某一則筆記，按「全部練一次」。</p>
    <ul class="cd-notes">${[...by].map(([id, g]) => `<li><span><b>${esc(g.title)}</b> <span class="muted small">${esc(g.subject)}・${g.n} 張${g.fresh ? `・${g.fresh} 張還沒練` : ''}${g.grad ? `・${g.grad} 張畢業` : ''}</span></span>
      <button class="btn small" type="button" data-nid="${esc(id)}">全部練一次</button></li>`).join('')}</ul>`;
  box.querySelectorAll('[data-nid]').forEach(b => b.onclick = () => { noteOnly = b.dataset.nid; done = 0; build(); scrollTo(0, 0); });
}

/** 側邊選單上的數字：今天要練幾張 */
async function badge() {
  try {
    const { old, fresh } = await dueCards(''), el = document.getElementById('cdN');
    const n = old.length + fresh.length;
    if (el) { el.textContent = n || ''; el.hidden = !n; }
  } catch (e) {}
}
/** 一則筆記有幾張卡（筆記頁用） */
const countOf = note => cardsOf(note).length;

__M["cards"] = { get mount() { return mount; }, get badge() { return badge; }, get cardsOf() { return cardsOf; }, get countOf() { return countOf; }, get dueCards() { return dueCards; } };
})();
