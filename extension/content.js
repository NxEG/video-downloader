// مُحمِّل الفيديو — content script
// بيحط زرار «تحميل» في صفحات الفيديو ويفتح لوحة صغيرة (shadow DOM، معزولة عن CSS الموقع).
(() => {
  if (window.__vdlInjected) return;
  window.__vdlInjected = true;

  const KNOWN_HOSTS = [
    'youtube.com', 'youtu.be', 'm.youtube.com',
    'tiktok.com', 'vm.tiktok.com',
    'instagram.com', 'facebook.com', 'fb.watch',
    'vimeo.com', 'twitter.com', 'x.com',
    'dailymotion.com', 'soundcloud.com', 'twitch.tv',
  ];
  const isKnownHost = () => KNOWN_HOSTS.some((h) => location.hostname === h || location.hostname.endsWith('.' + h));

  let showOnAnyVideo = true;
  try {
    chrome.storage.sync.get({ showOnAnyVideo: true }, (s) => {
      showOnAnyVideo = s.showOnAnyVideo !== false;
      syncMount();
    });
    chrome.storage.onChanged.addListener((ch) => {
      if (ch.showOnAnyVideo) { showOnAnyVideo = ch.showOnAnyVideo.newValue !== false; syncMount(); }
    });
  } catch (e) { /* مش مشكلة */ }

  const PAGE_URL = () => {
    const u = new URL(location.href);
    ['list', 'index', 'start_radio', 't', 'si', 'is_from_webapp', 'sender_device'].forEach((k) => u.searchParams.delete(k));
    return u.toString();
  };

  // ────────────── بناء الواجهة ──────────────
  const host = document.createElement('div');
  host.id = 'vdl-root';
  host.style.cssText = 'position:fixed;bottom:18px;left:18px;z-index:2147483000;';
  const root = host.attachShadow({ mode: 'open' });

  root.innerHTML = `
  <style>
    :host, * { box-sizing: border-box; }
    .wrap { font-family: 'Cairo','Segoe UI',Tahoma,sans-serif; direction: rtl; color:#e8eefc; }
    .fab {
      display:flex; align-items:center; gap:8px; border:0; cursor:pointer;
      padding:11px 16px; border-radius:999px; font-size:14px; font-weight:700; font-family:inherit;
      background:linear-gradient(135deg,#0ea5e9,#22d3ee); color:#04121f;
      box-shadow:0 10px 26px -10px rgba(56,189,248,.85);
    }
    .fab:hover { filter:brightness(1.07); }
    .fab svg { width:17px; height:17px; }
    .panel {
      display:none; width:330px; max-width:88vw; max-height:72vh; overflow-y:auto;
      background:#0f1a2e; border:1px solid #24375a;
      border-radius:16px; padding:16px; box-shadow:0 24px 60px -20px rgba(0,0,0,.85); margin-bottom:10px;
    }
    .panel.open { display:block; }
    .head { display:flex; align-items:center; gap:8px; margin-bottom:10px; }
    .head b { font-size:14px; }
    .head .x { margin-inline-start:auto; background:transparent; border:0; color:#93a4c4; font-size:18px; cursor:pointer; line-height:1; padding:2px 4px; }
    .head .x:hover { color:#e8eefc; }
    .dot { width:8px; height:8px; border-radius:50%; background:#93a4c4; }
    .dot.on { background:#34d399; box-shadow:0 0 0 4px rgba(52,211,153,.18); }
    .dot.off { background:#fbbf24; }
    .muted { color:#93a4c4; font-size:12px; line-height:1.7; }
    .title { font-size:13px; font-weight:700; margin:6px 0 2px; line-height:1.5;
      display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden; }
    select, button.act {
      width:100%; font-family:inherit; font-size:13px; border-radius:10px; padding:10px 12px; margin-top:8px;
    }
    select { background:#0c1729; color:#e8eefc; border:1px solid #24375a; }
    button.act { border:0; cursor:pointer; font-weight:700; background:linear-gradient(135deg,#0ea5e9,#22d3ee); color:#04121f; }
    button.act.ghost { background:#16233c; color:#e8eefc; border:1px solid #24375a; }
    button.act:disabled { opacity:.55; cursor:not-allowed; }
    .bar { height:8px; border-radius:999px; background:#0a1526; border:1px solid #24375a; overflow:hidden; margin-top:10px; }
    .bar > i { display:block; height:100%; width:0%; background:linear-gradient(90deg,#0ea5e9,#22d3ee); transition:width .3s; }
    .stats { display:flex; justify-content:space-between; font-size:11.5px; color:#93a4c4; margin-top:6px; }
    .box { background:#0c1729; border:1px solid #24375a; border-radius:10px; padding:10px; margin-top:10px; font-size:12px; line-height:1.8; }
    .box.err { border-color:#7b2c3b; background:rgba(251,113,133,.09); color:#ffd0d8; }
    .box.ok { border-color:#1f6f56; background:rgba(52,211,153,.09); color:#c9f7e5; }
    code { direction:ltr; display:inline-block; background:rgba(0,0,0,.35); padding:2px 6px; border-radius:6px; font-size:11.5px; }
    .hist { margin:8px 0 0; padding:0; list-style:none; }
    .hist li { font-size:11.5px; color:#93a4c4; padding:5px 0; border-top:1px solid #1c2c48; display:flex; gap:6px; }
    .hist li:first-child { border-top:0; }
    .hist b { color:#c3d2ec; font-weight:600; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; max-width:200px; }
    a { color:#38bdf8; text-decoration:none; }
    a:hover { text-decoration:underline; }
  </style>
  <div class="wrap">
    <div class="panel" id="panel">
      <div class="head">
        <span class="dot" id="dot"></span>
        <b>مُحمِّل الفيديو</b>
        <button class="x" id="close" title="إغلاق">×</button>
      </div>
      <div id="body"><div class="muted">بيفحص المحرّك…</div></div>
    </div>
    <button class="fab" id="fab" title="تحميل الفيديو ده">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M12 4v10m0 0 4-4m-4 4-4-4M5 18h14"/></svg>
      <span>تحميل</span>
    </button>
  </div>`;

  const $ = (id) => root.getElementById(id);
  const panel = $('panel');
  const body = $('body');
  const dot = $('dot');

  let jobId = null;
  let pollTimer = null;
  let info = null;
  let busy = false;

  function send(msg) {
    return new Promise((resolve) => {
      try {
        chrome.runtime.sendMessage(msg, (res) => {
          if (chrome.runtime.lastError) { resolve({ ok: false, error: chrome.runtime.lastError.message }); return; }
          resolve(res || { ok: false, error: 'مفيش رد من الخلفية.' });
        });
      } catch (e) {
        resolve({ ok: false, error: String(e.message || e) });
      }
    });
  }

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

  function offlineBox(err) {
    dot.className = 'dot off';
    body.innerHTML = `
      <div class="box err"><b>المحرّك المحلي مش شغّال</b><br>
        ${err ? '<span class="muted">' + escapeHtml(err) + '</span><br>' : ''}
        التحميل بيتم على جهازك عبر yt-dlp، فلازم تشغّل المحرّك الأول:
      </div>
      <div class="box">
        <code>cd video-downloader</code><br>
        <code>python3 engine/app.py</code>
        <div class="muted" style="margin-top:6px">على ويندوز: <code>run-windows.bat</code> — ولو المشروع مش عندك:
        <a href="https://github.com/nxeg/video-downloader" target="_blank" rel="noopener">نزّله من GitHub</a>.</div>
      </div>
      <button class="act" id="retry">جرّب تاني</button>`;
    $('retry').onclick = () => open(true);
  }

  function escapeHtml(s) {
    return String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  }

  async function open(force) {
    panel.classList.add('open');
    if (busy && !force) return;
    dot.className = 'dot';
    body.innerHTML = '<div class="muted">بيفحص المحرّك…</div>';

    const health = await send({ type: 'health' });
    if (!health.ok) { offlineBox(health.error); return; }
    dot.className = 'dot on';

    body.innerHTML = '<div class="muted">بيجيب معلومات الفيديو…</div>';
    const res = await send({ type: 'info', url: PAGE_URL() });
    if (!res.ok) {
      body.innerHTML = `<div class="box err">${escapeHtml(res.error)}</div>
        <button class="act ghost" id="retry2">جرّب تاني</button>`;
      $('retry2').onclick = () => open(true);
      return;
    }
    info = res.data;
    renderReady();
  }

  function renderReady() {
    const q = (info.qualities || []).map((x) => `<option value="${x.key}">${escapeHtml(x.label)}</option>`).join('');
    body.innerHTML = `
      <div class="title">${escapeHtml(info.title || 'بدون عنوان')}</div>
      <div class="muted">${[info.extractor, fmtDur(info.duration), info.uploader].filter(Boolean).map(escapeHtml).join(' · ')}</div>
      <select id="q">${q || '<option value="best">أفضل جودة متاحة</option>'}</select>
      <button class="act" id="go">تحميل</button>
      <div id="prog"></div>`;
    $('go').onclick = startDownload;
  }

  async function startDownload() {
    if (!info) return;
    const quality = $('q') ? $('q').value : 'best';
    busy = true;
    $('go').disabled = true;
    $('prog').innerHTML = `<div class="bar"><i id="fill"></i></div>
      <div class="stats"><span id="stage">بيبدأ…</span><span id="nums"></span></div>`;
    const res = await send({ type: 'download', url: PAGE_URL(), quality, portrait: !!info.portrait });
    if (!res.ok) {
      busy = false;
      $('prog').innerHTML = `<div class="box err">${escapeHtml(res.error)}</div>`;
      if ($('go')) $('go').disabled = false;
      return;
    }
    jobId = res.data.job_id;
    poll();
  }

  async function poll() {
    clearTimeout(pollTimer);
    const res = await send({ type: 'job', id: jobId });
    if (!res.ok) {
      busy = false;
      $('prog').innerHTML = `<div class="box err">${escapeHtml(res.error)}</div>`;
      if ($('go')) $('go').disabled = false;
      return;
    }
    const j = res.data;
    const fill = $('fill'); const stage = $('stage'); const nums = $('nums');
    if (j.status === 'downloading') {
      if (fill) fill.style.width = (j.progress || 0) + '%';
      if (stage) stage.textContent = 'بيحمّل…';
      if (nums) nums.textContent = [(j.progress || 0).toFixed(1) + '%', j.speed ? fmtBytes(j.speed) + '/ث' : '', j.eta ? 'باقي ' + fmtDur(j.eta) : ''].filter(Boolean).join(' · ');
    } else if (j.status === 'processing') {
      if (fill) fill.style.width = '100%';
      if (stage) stage.textContent = 'بيدمج الصوت مع الصورة…';
      if (nums) nums.textContent = '';
    } else if (j.status === 'finished') {
      busy = false;
      $('prog').innerHTML = `<div class="box ok"><b>تم ✓</b><br>${escapeHtml(j.filename || '')}<br>
        <span class="muted">${[fmtBytes(j.filesize), j.resolution, j.duration ? fmtDur(j.duration) : ''].filter(Boolean).join(' · ')}</span></div>
        <button class="act ghost" id="openfolder">افتح المجلد</button>`;
      $('openfolder').onclick = () => send({ type: 'reveal', id: jobId });
      if ($('go')) $('go').disabled = false;
      return;
    } else if (j.status === 'error') {
      busy = false;
      $('prog').innerHTML = `<div class="box err">${escapeHtml(j.error || 'فشل التحميل')}</div>`;
      if ($('go')) $('go').disabled = false;
      return;
    }
    pollTimer = setTimeout(poll, 1000);
  }

  async function loadHistory() {
    const res = await send({ type: 'history' });
    if (!res.ok || !$('hist')) return;
    const items = (res.data.items || []).slice(0, 3);
    if (!items.length) { $('hist').innerHTML = ''; return; }
    $('hist').innerHTML = '<ul class="hist">' + items.map((it) =>
      `<li><b title="${escapeHtml(it.title || '')}">${escapeHtml(it.title || it.filename || '')}</b>
       <span>${fmtBytes(it.filesize)}</span></li>`).join('') + '</ul>';
  }

  // ────────────── التركيب على الصفحة ──────────────
  let mounted = false;
  function pageHasVideo() {
    return !!document.querySelector('video, iframe[src*="youtube.com/embed"], iframe[src*="player"]');
  }
  function syncMount() {
    const want = isKnownHost() || (showOnAnyVideo && pageHasVideo());
    if (want && !mounted) {
      document.documentElement.appendChild(host);
      mounted = true;
    } else if (!want && mounted) {
      host.remove();
      mounted = false;
    }
  }

  $('fab').addEventListener('click', () => {
    if (panel.classList.contains('open')) { panel.classList.remove('open'); return; }
    open();
  });
  $('close').addEventListener('click', () => panel.classList.remove('open'));

  syncMount();
  const timer = setInterval(syncMount, 2500);

  // تنقّل داخل الموقع من غير إعادة تحميل (يوتيوب) → نصفّر الحالة
  let lastUrl = location.href;
  setInterval(() => {
    if (location.href !== lastUrl) {
      lastUrl = location.href;
      info = null; busy = false; jobId = null;
      clearTimeout(pollTimer);
      panel.classList.remove('open');
      syncMount();
    }
  }, 1200);
})();
