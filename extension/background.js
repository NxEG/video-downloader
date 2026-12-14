// مُحمِّل الفيديو — service worker
// كل الاتصالات بالمحرّك المحلي (yt-dlp) بتمر من هنا.

const ENGINE = 'http://127.0.0.1:8765';

async function callEngine(path, { method = 'GET', body = null, timeout = 15000 } = {}) {
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), timeout);
  try {
    const res = await fetch(ENGINE + path, {
      method,
      headers: body ? { 'Content-Type': 'application/json' } : undefined,
      body: body ? JSON.stringify(body) : undefined,
      signal: ctl.signal,
      cache: 'no-store',
    });
    const text = await res.text();
    let data = {};
    try { data = text ? JSON.parse(text) : {}; } catch (e) { data = { error: text }; }
    if (!res.ok) throw new Error(data.error || ('HTTP ' + res.status));
    return data;
  } catch (err) {
    if (err.name === 'AbortError') throw new Error('المحرّك مبيردّش (مهلة انتهت).');
    if (String(err.message || '').includes('Failed to fetch')) {
      throw new Error('مش قادر أوصل للمحرّك المحلي على 127.0.0.1:8765.');
    }
    throw err;
  } finally {
    clearTimeout(timer);
  }
}

async function handle(msg) {
  switch (msg.type) {
    case 'health':
      return callEngine('/api/health', { timeout: 4000 });
    case 'info':
      return callEngine('/api/info', { method: 'POST', body: { url: msg.url }, timeout: 60000 });
    case 'download':
      return callEngine('/api/download', {
        method: 'POST',
        body: { url: msg.url, quality: msg.quality, portrait: !!msg.portrait },
        timeout: 20000,
      });
    case 'job':
      return callEngine('/api/job/' + encodeURIComponent(msg.id), { timeout: 8000 });
    case 'history':
      return callEngine('/api/history', { timeout: 8000 });
    case 'reveal':
      return callEngine('/api/reveal', { method: 'POST', body: { job_id: msg.id }, timeout: 8000 });
    default:
      throw new Error('طلب غير معروف: ' + msg.type);
  }
}

chrome.runtime.onMessage.addListener((msg, _sender, reply) => {
  handle(msg)
    .then((data) => reply({ ok: true, data }))
    .catch((err) => reply({ ok: false, error: String(err.message || err) }));
  return true; // async reply
});
