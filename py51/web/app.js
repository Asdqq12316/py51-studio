/* py51 Studio 远程 Web IDE —— 零外部依赖，全部通过同源 API 与内置服务器通信 */
(function () {
'use strict';

const $ = (id) => document.getElementById(id);
let META = null;
let TOKEN = sessionStorage.getItem('py51_token') || '';
let tabs = [];
let active = 0;
let lastHex = '';
let lastResult = null;
let currentLib = null;
let libSourceCache = {};
let eventSource = null;

const KEYWORDS = new Set('False None True and as assert async await break class continue def del elif else except finally for from global if import in is lambda nonlocal not or pass raise return try while with yield'.split(' '));
const BUILTINS = new Set('abs all any bool chr dict divmod enumerate filter float format frozenset getattr hasattr hex id int isinstance iter len list map max min ord pow print range repr reversed round set slice sorted str sum super tuple type zip bytearray'.split(' '));

function esc(s) {
  return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}
function now() {
  const d = new Date();
  return d.toTimeString().slice(0, 8);
}
function status(msg, kind) {
  $('statusMsg').textContent = '[' + now() + '] ' + msg;
  const c = $('statusConn');
  c.textContent = kind === 'err' ? '● 异常' : '● 在线';
  c.className = kind === 'err' ? 'status-err' : 'status-ok';
}
function out(text, append) {
  const el = $('tab-output');
  el.textContent = (append ? el.textContent : '') + text;
  showBottom('output');
}
function showBottom(name) {
  document.querySelectorAll('.btab').forEach((b) => b.classList.toggle('active', b.dataset.tab === name));
  document.querySelectorAll('.btab-page').forEach((p) => p.classList.toggle('active', p.id === 'tab-' + name));
}
function showSide(name) {
  document.querySelectorAll('.act').forEach((b) => b.classList.toggle('active', b.dataset.side === name));
  document.querySelectorAll('.side-page').forEach((p) => p.classList.toggle('active', p.id === 'side-' + name));
}

/* ---------------- 与服务器的统一通信 ---------------- */
async function api(path, opts) {
  opts = opts || {};
  const headers = Object.assign({}, opts.headers || {});
  if (TOKEN) headers['X-Py51-Token'] = TOKEN;
  if (opts.body) headers['Content-Type'] = 'application/json';
  const resp = await fetch(path, Object.assign({}, opts, { headers: headers }));
  if (resp.status === 401) {
    askToken();
    throw new Error('需要访问口令');
  }
  let data;
  try { data = await resp.json(); } catch (e) { throw new Error('服务器响应格式错误'); }
  if (!resp.ok || data.ok === false) throw new Error(data.error || ('HTTP ' + resp.status));
  return data;
}

function modal(title, bodyHtml, footHtml) {
  $('modalTitle').textContent = title;
  $('modalBody').innerHTML = bodyHtml;
  $('modalFoot').innerHTML = footHtml || '<button class="btn" id="modalOk">关闭</button>';
  $('modalMask').hidden = false;
  const ok = $('modalOk');
  if (ok) ok.onclick = closeModal;
}
function closeModal() { $('modalMask').hidden = true; }
$('modalClose').onclick = closeModal;
$('modalMask').addEventListener('click', (e) => { if (e.target === $('modalMask')) closeModal(); });

function askToken() {
  modal('访问口令',
    '<p>此服务已启用访问保护，请输入服务器配置的口令（<code>--token</code>）：</p>' +
    '<input id="tokenInput" type="password" placeholder="访问口令">',
    '<button class="btn" id="tokCancel">取消</button><button class="btn primary" id="tokOk">确定</button>');
  $('tokCancel').onclick = closeModal;
  $('tokOk').onclick = () => {
    TOKEN = $('tokenInput').value.trim();
    sessionStorage.setItem('py51_token', TOKEN);
    closeModal();
    location.reload();
  };
  setTimeout(() => $('tokenInput').focus(), 50);
}

/* ---------------- 标签与编辑器 ---------------- */
function cur() { return tabs[active] || null; }
function renderTabs() {
  const box = $('tabs');
  box.innerHTML = '';
  tabs.forEach((t, i) => {
    const d = document.createElement('div');
    d.className = 'tab' + (i === active ? ' active' : '');
    d.innerHTML = '<span>' + esc(t.name) + '</span><span class="x" title="关闭">✕</span>';
    d.onclick = (e) => {
      if (e.target.classList.contains('x')) { closeTab(i); return; }
      active = i; renderTabs(); syncEditor();
    };
    box.appendChild(d);
  });
}
function openTab(name, source) {
  const exist = tabs.findIndex((t) => t.name === name);
  if (exist >= 0) {
    active = exist;
    if (source !== undefined) tabs[exist].source = source;
  } else {
    tabs.push({ name: name, source: source || '' });
    active = tabs.length - 1;
  }
  renderTabs(); syncEditor(); $('code').focus();
}
function closeTab(i) {
  tabs.splice(i, 1);
  if (!tabs.length) { tabs = [{ name: 'untitled.py', source: '' }]; active = 0; }
  else if (active >= tabs.length) active = tabs.length - 1;
  renderTabs(); syncEditor();
}
function syncEditor() {
  const t = cur();
  const code = $('code');
  if (t && code.value !== t.source) code.value = t.source;
  highlight();
}
function highlight() {
  const src = $('code').value;
  const t = cur();
  if (t) t.source = src;
  const lines = src.split('\n');
  $('gutter').textContent = lines.map((_, i) => i + 1).join('\n');
  const RE = /(#.*$)|("""[\s\S]*?"""|'''[\s\S]*?'''|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')|\b(\d+(?:\.\d+)?)\b|\b([A-Za-z_]\w*)\b/gm;
  let html = '', last = 0, m;
  while ((m = RE.exec(src)) !== null) {
    html += esc(src.slice(last, m.index));
    if (m[1]) html += '<span class="tk-com">' + esc(m[1]) + '</span>';
    else if (m[2]) html += '<span class="tk-str">' + esc(m[2]) + '</span>';
    else if (m[3]) html += '<span class="tk-num">' + esc(m[3]) + '</span>';
    else if (m[4]) {
      const word = m[4];
      const after = src.slice(RE.lastIndex).match(/^\s*\(/);
      if (KEYWORDS.has(word)) html += '<span class="tk-kw">' + word + '</span>';
      else if (BUILTINS.has(word)) html += '<span class="tk-bi">' + word + '</span>';
      else if (after) html += '<span class="tk-fn">' + word + '</span>';
      else html += esc(word);
    }
    last = RE.lastIndex;
  }
  html += esc(src.slice(last));
  $('highlight').innerHTML = html + '\n';
  const pos = $('code').selectionStart;
  const before = src.slice(0, pos).split('\n');
  $('statusPos').textContent = '行 ' + before.length + ', 列 ' + before[before.length - 1].length + 1;
}
function syncScroll() {
  $('highlight').scrollTop = $('code').scrollTop;
  $('highlight').scrollLeft = $('code').scrollLeft;
  $('gutter').scrollTop = $('code').scrollTop;
}
function insertText(text) {
  const el = $('code');
  let ok = false;
  try { ok = document.execCommand('insertText', false, text); } catch (e) { ok = false; }
  if (!ok) {
    const s = el.selectionStart, e = el.selectionEnd;
    el.value = el.value.slice(0, s) + text + el.value.slice(e);
    el.selectionStart = el.selectionEnd = s + text.length;
  }
  syncEditor();
}
function indentLine(el) {
  const s = el.selectionStart;
  const lineStart = el.value.lastIndexOf('\n', s - 1) + 1;
  return (el.value.slice(lineStart, s).match(/^[ \t]*/) || [''])[0];
}
$('code').addEventListener('input', syncEditor);
$('code').addEventListener('scroll', syncScroll);
$('code').addEventListener('click', highlight);
$('code').addEventListener('keyup', highlight);
$('code').addEventListener('keydown', (e) => {
  const el = e.target;
  if (e.key === 'Tab') {
    e.preventDefault(); insertText('    ');
  } else if (e.key === 'Enter') {
    e.preventDefault();
    const ind = indentLine(el);
    const s = el.selectionStart;
    const prev = el.value.slice(0, s).trimEnd();
    const extra = prev.endsWith(':') ? '    ' : '';
    insertText('\n' + ind + extra);
  } else if (e.key === '/' && (e.ctrlKey || e.metaKey)) {
    e.preventDefault();
    const s = el.selectionStart, epos = el.selectionEnd;
    const lstart = el.value.lastIndexOf('\n', s - 1) + 1;
    const lend = el.value.indexOf('\n', epos);
    const end = lend < 0 ? el.value.length : lend;
    const block = el.value.slice(lstart, end);
    const lines = block.split('\n');
    const allCommented = lines.every((l) => !l.trim() || l.trim().startsWith('#'));
    const next = lines.map((l) => allCommented ? l.replace(/^(\s*)# ?/, '$1') : (l.trim() ? '# ' + l : l)).join('\n');
    el.value = el.value.slice(0, lstart) + next + el.value.slice(end);
    el.selectionStart = lstart; el.selectionEnd = lstart + next.length;
    syncEditor();
  } else if (e.key === 'F5') { e.preventDefault(); runSim(); }
  else if (e.key === 'F6' || ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's')) { e.preventDefault(); runBuild(); }
  else if (e.key === 'F7') { e.preventDefault(); openFlash(); }
});

/* ---------------- 编译 / 仿真 / HEX / 烧录 ---------------- */
function payload() {
  const p = { source: $('code').value, chip: $('chipSelect').value, backend: 'vm' };
  const clk = $('clockInput').value.trim();
  if (clk) p.clock = parseFloat(clk);
  const baud = $('baudInput').value.trim();
  if (baud) p.baud = parseInt(baud, 10);
  return p;
}
function setBusy(busy) {
  ['btnSim', 'btnBuild', 'btnFlash', 'btnDownload'].forEach((id) => { $(id).disabled = busy; });
  status(busy ? '正在处理，请稍候…' : '就绪');
}
function renderResource(res, isSim) {
  const flashPct = res.flash_usage_pct, xramPct = res.ram_usage_pct;
  const meter = (label, used, limit, pct) =>
    '<span class="meter">' + label + ' ' + used + '/' + limit + ' (' + pct + '%)' +
    '<span class="meter-bar"><span class="meter-fill' + (pct > 85 ? ' high' : '') +
    '" style="width:' + Math.min(pct, 100) + '%"></span></span></span>';
  $('resourceBar').innerHTML = meter('Flash', res.code_size, res.code_limit, flashPct) +
    meter('XRAM', res.xram_used, res.xram_limit, xramPct) +
    (isSim ? '<span>机器周期 ' + res.cycles + ' · ' + (res.halted ? '已停机' : '达到周期上限') + '</span>' :
             '<span>' + esc(res.chip) + ' · ' + (res.clock_mhz) + ' MHz · ' + res.baud + ' bps</span>');
  $('statusFlash').textContent = 'Flash ' + flashPct + '%';
  $('statusXram').textContent = 'XRAM ' + xramPct + '%';
}
function showProblems(list) {
  $('problemList').innerHTML = '';
  const errs = list.filter((x) => x.kind === 'err');
  $('problemCount').textContent = errs.length ? String(errs.length) : '';
  list.forEach((it) => {
    const d = document.createElement('div');
    d.className = 'problem ' + it.kind;
    d.innerHTML = '<span class="loc">' + (it.line ? '第 ' + it.line + ' 行：' : '') + '</span>' + esc(it.text);
    if (it.line) d.onclick = () => gotoLine(it.line);
    $('problemList').appendChild(d);
  });
  if (list.length) showBottom('problems');
}
function gotoLine(n) {
  const lines = $('code').value.split('\n');
  let pos = 0;
  for (let i = 0; i < Math.min(n - 1, lines.length); i++) pos += lines[i].length + 1;
  $('code').focus(); $('code').selectionStart = $('code').selectionEnd = pos;
  $('code').scrollTop = Math.max(0, (n - 4) * 21);
  syncScroll(); highlight();
}
function parseErrorLine(text) {
  const m = String(text).match(/第\s*(\d+)\s*行|line\s*(\d+)/i);
  return m ? parseInt(m[1] || m[2], 10) : 0;
}
async function runBuild() {
  setBusy(true);
  try {
    const res = await api('/api/build', { method: 'POST', body: JSON.stringify(payload()) });
    lastHex = res.hex_text;
    lastResult = res;
    renderResource(res, false);
    $('tab-hex').textContent = res.hex_text;
    showProblems((res.warnings || []).map((w) => ({ kind: 'warn', text: w, line: 0 })));
    out('编译成功：' + res.chip + ' · Flash ' + res.code_size + '/' + res.code_limit +
        ' 字节 (' + res.flash_usage_pct + '%) · XRAM ' + res.xram_used + '/' + res.xram_limit +
        ' 字节 (' + res.ram_usage_pct + '%)\n' + (res.warnings || []).map((w) => '提示：' + w).join('\n') +
        '\nHEX 已生成，可点击「↓ HEX」下载。\n', false);
    status('编译成功');
  } catch (e) {
    const line = parseErrorLine(e.message);
    showProblems([{ kind: 'err', text: e.message, line: line }]);
    out('编译失败：' + e.message + '\n', false);
    status('编译失败', 'err');
  } finally { setBusy(false); }
}
async function runSim() {
  setBusy(true);
  try {
    const res = await api('/api/simulate', { method: 'POST', body: JSON.stringify(payload()) });
    renderResource(res, true);
    showProblems((res.warnings || []).map((w) => ({ kind: 'warn', text: w, line: 0 })));
    out('---- 仿真输出（' + res.chip + '）----\n' + res.output +
        '\n---- 结束：' + (res.halted ? '已停机' : '达到周期上限') + '，机器周期 ' + res.cycles +
        '，Flash ' + res.code_size + '/' + res.code_limit + '，XRAM ' + res.xram_used + '/' + res.xram_limit + ' ----\n', false);
    status('仿真完成');
  } catch (e) {
    const line = parseErrorLine(e.message);
    showProblems([{ kind: 'err', text: e.message, line: line }]);
    out('仿真失败：' + e.message + '\n', false);
    status('仿真失败', 'err');
  } finally { setBusy(false); }
}
function downloadHex() {
  if (!lastHex) { out('请先编译生成 HEX。\n', true); return; }
  const blob = new Blob([lastHex], { type: 'text/plain;charset=ascii' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = (cur() ? cur().name.replace(/\.py$/i, '') : 'py51') + '.hex';
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  status('HEX 已下载');
}
async function openFlash() {
  let ports = [];
  try { ports = (await api('/api/ports')).ports || []; } catch (e) { /* 忽略 */ }
  const opts = ports.map((p) => '<option value="' + esc(p) + '">' + esc(p) + '</option>').join('');
  modal('ISP 串口烧录（服务器主机串口）',
    '<p>烧录通过<b>服务器所在主机</b>的串口完成，目标板请连接到服务器主机。</p>' +
    '<label>串口</label><select id="flashPort">' + (opts || '<option value="">（未检测到串口）</option>') + '</select>' +
    '<label>ISP 波特率</label><input id="flashBaud" type="text" value="115200">' +
    '<label>协议</label><select id="flashProto"><option value="auto">自动识别</option><option value="stc89">STC89/90</option><option value="stc12">STC12/15/8</option></select>' +
    '<label>烧录内容</label><select id="flashSrc"><option value="hex">最近一次编译的 HEX</option><option value="source">当前编辑器源码（重新编译）</option></select>' +
    '<pre id="flashLog">点击「开始烧录」开始；请先将目标单片机断电并进入 ISP 下载状态。</pre>',
    '<button class="btn" id="flashCancel">取消</button><button class="btn primary" id="flashGo">开始烧录</button>');
  $('flashCancel').onclick = closeModal;
  $('flashGo').onclick = async () => {
    const p = { chip: $('chipSelect').value, port: $('flashPort').value,
                baud: parseInt($('flashBaud').value, 10) || 115200,
                protocol: $('flashProto').value };
    if ($('flashSrc').value === 'hex') {
      if (!lastHex) { $('flashLog').textContent = '尚无编译好的 HEX，请先编译。'; return; }
      p.hex_text = lastHex;
    } else { p.source = $('code').value; }
    const clk = $('clockInput').value.trim();
    if (clk) p.clock = parseFloat(clk);
    $('flashGo').disabled = true;
    $('flashLog').textContent = '正在烧录，请保持目标板连接…';
    try {
      const res = await api('/api/flash', { method: 'POST', body: JSON.stringify(p) });
      $('flashLog').textContent = '烧录完成（' + res.image_bytes + ' 字节）\n' + res.log;
      status('烧录完成');
    } catch (e) {
      $('flashLog').textContent = '烧录失败：' + e.message;
      status('烧录失败', 'err');
    } finally { $('flashGo').disabled = false; }
  };
}

/* ---------------- 侧栏：示例 / 草稿 / 内置库 ---------------- */
function renderExamples() {
  const box = $('exampleList');
  box.innerHTML = '';
  (META.examples || []).forEach((name) => {
    const d = document.createElement('div');
    d.className = 'side-item';
    d.textContent = '▤ ' + name;
    d.onclick = async () => {
      try { const r = await api('/api/example?name=' + encodeURIComponent(name)); openTab(name, r.source); }
      catch (e) { status('读取示例失败：' + e.message, 'err'); }
    };
    box.appendChild(d);
  });
}
function loadDrafts() {
  try { return JSON.parse(localStorage.getItem('py51_drafts') || '{}'); } catch (e) { return {}; }
}
function saveDrafts(d) { localStorage.setItem('py51_drafts', JSON.stringify(d)); }
function renderDrafts() {
  const d = loadDrafts(), box = $('draftList');
  box.innerHTML = '';
  Object.keys(d).forEach((name) => {
    const row = document.createElement('div');
    row.className = 'side-item';
    row.innerHTML = '<span class="flex">' + esc(name) + '</span><span class="x" title="删除">✕</span>';
    row.onclick = (e) => {
      if (e.target.classList.contains('x')) { delete d[name]; saveDrafts(d); renderDrafts(); return; }
      openTab(name, d[name]);
    };
    box.appendChild(row);
  });
}
$('btnNew').onclick = () => openTab('untitled.py', '# 新文件\n');
$('btnSaveDraft').onclick = () => {
  const t = cur(); if (!t) return;
  const d = loadDrafts();
  const name = t.name === 'untitled.py' ? prompt('草稿名称：', 'draft.py') : t.name;
  if (!name) return;
  d[name] = t.source; t.name = name; saveDrafts(d); renderDrafts(); renderTabs();
  status('已保存到浏览器草稿：' + name);
};

function renderLibTree(filter) {
  const q = (filter || '').trim().toLowerCase();
  const box = $('libTree');
  box.innerHTML = '';
  const groups = {};
  (META.libraries || []).forEach((lib) => {
    if (q && !(lib.name + ' ' + lib.title + ' ' + lib.category + ' ' + lib.summary).toLowerCase().includes(q)) return;
    (groups[lib.category] = groups[lib.category] || []).push(lib);
  });
  (META.categories || Object.keys(groups)).forEach((cat) => {
    const items = groups[cat];
    if (!items || !items.length) return;
    const h = document.createElement('div');
    h.className = 'lib-cat'; h.textContent = cat + ' (' + items.length + ')';
    box.appendChild(h);
    items.forEach((lib) => {
      const d = document.createElement('div');
      d.className = 'side-item' + (currentLib === lib.name ? ' active' : '');
      d.textContent = '◈ ' + lib.name + (lib.title !== lib.name ? ' · ' + lib.title : '');
      d.onclick = () => selectLibrary(lib);
      box.appendChild(d);
    });
  });
}
async function selectLibrary(lib) {
  currentLib = lib.name;
  $('libTitle').textContent = lib.title;
  $('libMeta').textContent = lib.category + ' · ' + lib.name + '.py';
  $('libSummary').textContent = lib.summary;
  $('libExample').textContent = lib.example;
  $('libExports').textContent = '加载函数列表…';
  renderLibTree($('libSearch').value);
  try {
    let src = libSourceCache[lib.name];
    if (src === undefined) {
      src = (await api('/api/library?name=' + encodeURIComponent(lib.name + '.py'))).source;
      libSourceCache[lib.name] = src;
    }
    const names = [];
    src.split('\n').forEach((ln) => {
      const m = ln.match(/^def\s+(\w+)\s*\(/);
      if (m && !m[1].startsWith('_')) names.push(m[1] + '()');
    });
    $('libExports').textContent = names.length ? '函数：' + names.join('  ') : '';
  } catch (e) { $('libExports').textContent = ''; }
}
$('libSearch').addEventListener('input', () => renderLibTree($('libSearch').value));
$('btnLibInsert').onclick = () => {
  const lib = (META.libraries || []).find((x) => x.name === currentLib);
  if (!lib) return;
  const code = $('code');
  const prefix = code.value && !code.value.endsWith('\n') ? '\n' : '';
  insertText(prefix + '\n# ---- ' + lib.title + '（' + lib.name + '）----\n' + lib.example + '\n');
  showSide('files'); status('已插入 ' + lib.name + ' 示例代码');
};
$('btnLibNew').onclick = () => {
  const lib = (META.libraries || []).find((x) => x.name === currentLib);
  if (lib) openTab(lib.name + '_demo.py', lib.example + '\n');
};
$('btnLibSource').onclick = async () => {
  if (!currentLib) return;
  try {
    const r = await api('/api/library?name=' + encodeURIComponent(currentLib + '.py'));
    openTab(currentLib + '.py', r.source);
  } catch (e) { status('读取库源码失败：' + e.message, 'err'); }
};

/* ---------------- 串口监视器 ---------------- */
function stopSerial() {
  if (eventSource) { eventSource.close(); eventSource = null; }
  $('serialState').textContent = '已断开';
  $('btnSerialStart').disabled = false;
}
async function refreshPorts() {
  try {
    const r = await api('/api/ports');
    const cur = $('serialPort').value;
    $('serialPort').innerHTML = (r.ports || []).map((p) => '<option value="' + esc(p) + '">' + esc(p) + '</option>').join('') ||
      '<option value="">（服务器未检测到串口）</option>';
    if (cur) $('serialPort').value = cur;
  } catch (e) { /* 忽略 */ }
}
$('btnSerialStart').onclick = () => {
  const port = $('serialPort').value;
  if (!port) { status('请选择服务器串口', 'err'); return; }
  stopSerial();
  $('serialText').textContent = '';
  const baud = encodeURIComponent($('serialBaud').value || '115200');
  const url = '/api/serial/stream?port=' + encodeURIComponent(port) + '&baud=' + baud +
              (TOKEN ? '&token=' + encodeURIComponent(TOKEN) : '');
  eventSource = new EventSource(url);
  $('serialState').textContent = '监听 ' + port + ' @ ' + baud;
  $('btnSerialStart').disabled = true;
  eventSource.onmessage = (e) => {
    try { $('serialText').textContent += JSON.parse(e.data).text; } catch (err) { /* 忽略 */ }
    $('serialText').scrollTop = $('serialText').scrollHeight;
  };
  eventSource.addEventListener('error', (e) => {
    if (e.data) { try { status('串口错误：' + JSON.parse(e.data).message, 'err'); } catch (err) {} }
    stopSerial();
  });
};
$('btnSerialStop').onclick = stopSerial;

/* ---------------- 主题 / 帮助 / 事件绑定 ---------------- */
function applyTheme(name) {
  document.documentElement.dataset.theme = name;
  localStorage.setItem('py51_theme', name);
}
$('btnTheme').onclick = () => {
  const cur = document.documentElement.dataset.theme || 'dark';
  applyTheme(cur === 'dark' ? 'light' : cur === 'light' ? 'hc' : 'dark');
  status('主题：' + document.documentElement.dataset.theme);
};
function showHelp() {
  const host = location.host;
  modal('使用与部署说明',
    '<p><b>py51 Studio 内网远程开发环境</b>：所有编译、仿真与烧录均在服务器完成，浏览器无需安装任何软件或 Python 环境。</p>' +
    '<h4>访问方式</h4><pre>http://' + esc(host) + '/</pre>' +
    '<p>在<b>同一内网</b>的任意设备用现代浏览器打开即可；若启用了访问口令，首次访问会提示输入。服务器主机需放行端口 ' + esc(location.port || '8765') + '。</p>' +
    '<h4>服务器部署</h4><p>在部署机上运行自带 Python 环境的一体化程序：<br><code>py51Studio.exe --server --host 0.0.0.0 --port 8765 [--token 口令]</code><br>也可用便携版中的 <code>start_server.bat</code> 一键启动。前端与 54 个内置库全部随程序内置，<b>无需外网、无需另装依赖</b>。</p>' +
    '<h4>快捷键</h4><p><code>F5</code> 仿真 · <code>F6 / Ctrl+S</code> 编译 HEX · <code>F7</code> ISP 烧录 · <code>Tab</code> 缩进 · <code>Ctrl+/</code> 注释</p>' +
    '<h4>注意事项</h4><p>ISP 烧录与串口监视器使用<b>服务器主机</b>的串口，目标板需连接到服务器主机；源码仅在本工具的编译器与 8051 模拟器中解释执行，不会在服务器执行任意 Python 代码。</p>',
    '<button class="btn primary" id="helpOk">知道了</button>');
  $('helpOk').onclick = closeModal;
}
$('btnHelp').onclick = showHelp;
$('btnSim').onclick = runSim;
$('btnBuild').onclick = runBuild;
$('btnDownload').onclick = downloadHex;
$('btnFlash').onclick = openFlash;
$('btnClearOutput').onclick = () => { $('tab-output').textContent = ''; showProblems([]); };
document.querySelectorAll('.act').forEach((b) => { b.onclick = () => showSide(b.dataset.side); });
document.querySelectorAll('.btab').forEach((b) => { b.onclick = () => showBottom(b.dataset.tab); });

/* ---------------- 初始化 ---------------- */
async function init() {
  applyTheme(localStorage.getItem('py51_theme') || 'dark');
  try {
    META = await api('/api/meta');
  } catch (e) {
    out('无法连接服务器：' + e.message + '\n', false);
    status('连接失败', 'err'); return;
  }
  $('verBadge').textContent = META.version;
  $('statusLibs').textContent = '内置库 ' + META.library_count;
  $('libCount').textContent = '(' + META.library_count + ')';
  const sel = $('chipSelect');
  sel.innerHTML = META.devices.map((d) =>
    '<option value="' + esc(d.name) + '"' + (d.name === META.default_device ? ' selected' : '') + '>' +
    esc(d.name) + (d.supported ? '' : ' (仅参数)') + '</option>').join('');
  renderExamples(); renderDrafts(); renderLibTree('');
  $('aboutBox').innerHTML =
    '<p><b>服务地址</b><br><code>' + esc(location.origin) + '/</code></p>' +
    '<p><b>版本</b> py51 Studio ' + esc(META.version) + '<br>' +
    '<b>STC 型号</b> ' + META.device_count + ' 个<br>' +
    '<b>内置库</b> ' + META.library_count + ' 个<br>' +
    '<b>访问保护</b> ' + (TOKEN ? '已启用' : '未启用（仅限可信内网）') + '</p>' +
    '<p>编译、仿真、烧录、内置库全部由服务器提供。浏览器只是显示与编辑界面，无需安装运行环境。</p>' +
    '<p><button class="btn small" id="aboutHelp">查看部署与访问说明</button></p>';
  $('aboutHelp').onclick = showHelp;
  refreshPorts();
  const first = (META.examples || []).indexOf('hello.py') >= 0 ? 'hello.py' : (META.examples || [])[0];
  if (first) {
    try { openTab(first, (await api('/api/example?name=' + encodeURIComponent(first))).source); }
    catch (e) { openTab('untitled.py', ''); }
  } else openTab('untitled.py', '');
  status('已连接 py51 Studio ' + META.version + ' 内网服务');
}
init();
})();
