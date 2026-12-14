// مُحمِّل الفيديو — popup
const $ = (id) => document.getElementById(id);
const ENGINE = 'http://127.0.0.1:8765';

const fmtBytes = (b) => {
  if (!b && b !== 0) return '—';
  const u = ['B', 'KB', 'MB', 'GB']; let i = 0, n = b;
  while (n >= 1024 && i < u.length - 1) { n /= 1024; i++; }
  return n.toFixed(i ? 1 : 0) + ' ' + u[i];
};
const fmtDur = (s) => {
  if (!s && s !== 0) return '';
  s = Math.round(s);
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), sec = s % 60;
  return (h ? h + ':' + String(m).padStart(2, '0') : m) + ':' + String(sec).padStart(2, '0');
};
const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

function send(msg) {
  return new Promise((resolve) => {
    chrome.runtime.sendMessage(msg, (res) => {
      if (chrome.runtime.lastError) { resolve({ ok: false, error: chrome.runtime.lastError.message }); return; }
      resolve(res || { ok: false, error: 'مفيش رد.' });
    });
  });
}

let info = null;
let jobId = null;
let timer = null;

function setStatus(on, text) {
  $('dot').className = 'dot ' + (on ? 'on' : 'off');
  $('statusText').textContent = text;
}

function offline(err) {
  setStatus(false, 'المحرّك مش شغّال');
  $('infoRow').innerHTML = `
    <div class="box err"><b>المحرّك المحلي مش شغّال</b><br>
      ${err ? esc(err) + '<br>' : ''}
      التحميل بيتم على جهازك عبر yt-dlp. شغّله الأول:</div>
    <div class="box"><code>cd video-downloader</code><br><code>python3 engine/app.py</code>
      <div class="muted" style="margin-top:6px">ويندوز: <code>run-windows.bat</code> ·
      <a href="https://github.com/nxeg/video-downloader" target="_blank" rel="noopener">المشروع على GitHub</a></div></div>
    <button class="ghost" id="retry">جرّب تاني</button>`;
  $('retry').onclick = boot;
}

async function boot() {
  const health = await send({ type: 'health' });
  if (!health.ok) { offline(health.error); return; }
  setStatus(true, 'متصل · yt-dlp ' + (health.data.yt_dlp || ''));
  loadHistory();
  const url = $('url').value.trim();
  if (url) loadInfo(url);
}

async function loadInfo(url) {
  $('infoRow').innerHTML = '<div class="muted">بيجيب معلومات الفيديو…</div>';
  const res = await send({ type: 'info', url });
  if (!res.ok) {
    $('infoRow').innerHTML = `<div class="box err">${esc(res.error)}</div>`;
    return;
  }
  info = res.data;
  const opts = (info.qualities || []).map((q) => `<option value="${q.key}">${esc(q.label)}</option>`).join('')
    || '<option value="best">أفضل جودة متاحة</option>';
  $('infoRow').innerHTML = `
    <div style="font-size:12.5px;font-weight:700;margin-bottom:4px">${esc(info.title || '')}</div>
    <div class="muted" style="margin-bottom:8px">${[info.extractor, fmtDur(info.duration), info.uploader].filter(Boolean).map(esc).join(' · ')}</div>
    <select id="quality">${opts}</select>
    <button id="go">تحميل</button>`;
  $('go').onclick = () => download(url);
}

async function download(url) {
  const quality = $('quality') ? $('quality').value : 'best';
  $('go').disabled = true;
  $('prog').innerHTML = `<div class="bar"><i id="fill"></i></div>
    <div class="stats"><span id="stage">بيبدأ…</span><span id="nums"></span></div>`;
  const res = await send({ type: 'download', url, quality, portrait: !!(info && info.portrait) });
  if (!res.ok) {
    $('prog').innerHTML = `<div class="box err">${esc(res.error)}</div>`;
    if ($('go')) $('go').disabled = false;
    return;
  }
  jobId = res.data.job_id;
  poll();
}

async function poll() {
  clearTimeout(timer);
  const res = await send({ type: 'job', id: jobId });
  if (!res.ok) {
    $('prog').innerHTML = `<div class="box err">${esc(res.error)}</div>`;
    if ($('go')) $('go').disabled = false;
    return;
  }
  const j = res.data;
  if (j.status === 'downloading') {
    if ($('fill')) $('fill').style.width = (j.progress || 0) + '%';
    if ($('stage')) $('stage').textContent = 'بيحمّل…';
    if ($('nums')) $('nums').textContent = [(j.progress || 0).toFixed(1) + '%', j.speed ? fmtBytes(j.speed) + '/ث' : '', j.eta ? 'باقي ' + fmtDur(j.eta) : ''].filter(Boolean).join(' · ');
  } else if (j.status === 'processing') {
    if ($('fill')) $('fill').style.width = '100%';
    if ($('stage')) $('stage').textContent = 'بيدمج…';
  } else if (j.status === 'finished') {
    $('prog').innerHTML = `<div class="box ok"><b>تم ✓</b><br>${esc(j.filename || '')}<br>
      <span class="muted">${[fmtBytes(j.filesize), j.resolution].filter(Boolean).join(' · ')}</span></div>`;
    if ($('go')) $('go').disabled = false;
    loadHistory();
    return;
  } else if (j.status === 'error') {
    $('prog').innerHTML = `<div class="box err">${esc(j.error || 'فشل')}</div>`;
    if ($('go')) $('go').disabled = false;
    return;
  }
  timer = setTimeout(poll, 1000);
}

async function loadHistory() {
  const res = await send({ type: 'history' });
  if (!res.ok) return;
  const items = (res.data.items || []).slice(0, 5);
  $('hist').innerHTML = items.length
    ? items.map((it) => `<li><b title="${esc(it.title || '')}">${esc(it.title || it.filename || '')}</b><span>${fmtBytes(it.filesize)}</span></li>`).join('')
    : '<li class="muted">لا يوجد سجل بعد.</li>';
}

chrome.tabs.query({ active: true, currentWindow: true }, (tabs) => {
  const tab = tabs && tabs[0];
  if (tab && tab.url && /^https?:/.test(tab.url)) {
    $('url').value = tab.url;
    boot();
  } else {
    setStatus(false, 'افتح صفحة فيديو');
  }
});

$('url').addEventListener('keydown', (e) => {
  if (e.key === 'Enter' && $('url').value.trim()) loadInfo($('url').value.trim());
});

chrome.storage.sync.get({ showOnAnyVideo: true }, (s) => { $('anyVideo').checked = s.showOnAnyVideo !== false; });
$('anyVideo').addEventListener('change', (e) => {
  chrome.storage.sync.set({ showOnAnyVideo: e.target.checked });
});
