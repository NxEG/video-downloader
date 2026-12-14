#!/usr/bin/env python3
"""
محرّك تحميل الفيديو المحلي
=========================
سيرفر صغير (مكتبة Python القياسية فقط) فوق yt-dlp:
  • يقدّم نفس واجهة index.html اللي على GitHub Pages
  • يفحص الرابط ويرجّع العنوان والمدة والجودات المتاحة
  • ينزّل الفيديو بالجودة المطلوبة (ويدمج الصوت مع الصورة بـ ffmpeg)
  • يحفظ سجل آخر التحميلات

التشغيل:
    python3 engine/app.py                 # يفتح http://127.0.0.1:8765
    python3 engine/app.py --port 9000 --out ~/Videos
"""

import argparse
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
INDEX = os.path.join(ROOT, "index.html")

DEFAULT_OUT = os.path.join(os.path.expanduser("~"), "Downloads", "VideoDownloader")
HISTORY_LIMIT = 30

JOBS = {}
JOBS_LOCK = threading.Lock()
HISTORY_LOCK = threading.Lock()

QUALITY_CHOICES = [
    ("best", "أفضل جودة متاحة (صورة + صوت)"),
    ("2160", "2160p — 4K"),
    ("1440", "1440p — 2K"),
    ("1080", "1080p — Full HD"),
    ("720", "720p — HD"),
    ("480", "480p"),
    ("360", "360p"),
    ("audio", "صوت فقط — MP3 192k"),
]


# ───────────────────────────── أدوات ─────────────────────────────

def have(cmd):
    return shutil.which(cmd) is not None


def yt_dlp_version():
    try:
        import yt_dlp  # noqa: F401
        return getattr(yt_dlp.version, "__version__", "unknown")
    except Exception:
        return None


def fmt_bytes(n):
    try:
        n = float(n)
    except (TypeError, ValueError):
        return "—"
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return ("%.1f %s" % (n, unit)) if unit != "B" else ("%d B" % n)
        n /= 1024.0


def probe(path):
    """يرجّع (duration, width, height, codec) من ffprobe لو موجود."""
    out = {"duration": None, "width": None, "height": None, "vcodec": None, "acodec": None}
    if not have("ffprobe"):
        return out
    try:
        raw = subprocess.run(
            ["ffprobe", "-v", "error", "-print_format", "json",
             "-show_format", "-show_streams", path],
            capture_output=True, text=True, timeout=60,
        ).stdout
        d = json.loads(raw or "{}")
        fmt = d.get("format") or {}
        if fmt.get("duration"):
            out["duration"] = float(fmt["duration"])
        for s in d.get("streams") or []:
            if s.get("codec_type") == "video" and out["width"] is None:
                out["width"] = s.get("width")
                out["height"] = s.get("height")
                out["vcodec"] = s.get("codec_name")
            elif s.get("codec_type") == "audio" and out["acodec"] is None:
                out["acodec"] = s.get("codec_name")
    except Exception:
        pass
    return out


def friendly_error(msg):
    """يحوّل رسائل yt-dlp الطويلة لرسالة عربية مفهومة مع سببها الأصلي."""
    m = " ".join(str(msg).split())
    m = re.sub(r"^ERROR:\s*", "", m)
    low = m.lower()

    if "sign in to confirm you" in low or "bot" in low and "sign in" in low:
        return ("الموقع طلب تأكيد إنك مش بوت (حماية ضد التحميل الآلي). "
                "الحل: اختار متصفحك من «كوكيز المتصفح» وانت مسجّل دخول فيه، "
                "أو جرّب من شبكة تانية. السبب الأصلي: " + m)
    if "drm" in low:
        return ("الرابط محمي بـ DRM (تشفير). الأداة مش بتتخطى DRM ومش هتنزّل الملف ده. "
                "السبب الأصلي: " + m)
    if "private video" in low or "video is unavailable" in low or "not available in your country" in low:
        return "الفيديو مش متاح للعامة (خاص أو محذوف أو مقيّد جغرافيًا). السبب الأصلي: " + m
    if "unsupported url" in low:
        return "الرابط ده مش مدعوم. جرّب رابط الفيديو الأصلي من صفحة الموقع. السبب الأصلي: " + m
    if "unexpected response from webpage request" in low or "failed to parse json" in low:
        return ("الموقع ردّ برد غير متوقع (غالبًا بيحجب التحميل الآلي من شبكات السيرفرات). "
                "جرّب من شبكة جهازك العادية، أو اختار متصفحك من «كوكيز المتصفح». "
                "السبب الأصلي: " + m)
    if "http error 403" in low:
        return "الموقع رفض الطلب (403). غالبًا محتاج كوكيز من المتصفح. السبب الأصلي: " + m
    if "timed out" in low or "connection" in low:
        return "مشكلة شبكة أثناء الاتصال بالموقع. السبب الأصلي: " + m
    return m


def pick_format(quality, portrait=False):
    """نص اختيار الفورمات لـ yt-dlp.

    الجودة محسوبة على الضلع الأصغر (min width/height) عشان الفيديو الرأسي
    (تيك توك / ريلز) يتعامل صح: 1080p في فيديو 1080x1920 معناه العرض 1080.
    """
    q = str(quality or "best")
    if q == "audio":
        return "ba/b"
    if q.isdigit():
        n = int(q)
        key = "width" if portrait else "height"
        return "bv*[%s<=%d]+ba/b[%s<=%d]" % (key, n, key, n)
    return "bv*+ba/b"


def _dims(f):
    """(width, height) من حقول الفورمات أو من نص resolution."""
    w, h = f.get("width"), f.get("height")
    m = re.match(r"^(\d+)x(\d+)$", str(f.get("resolution") or ""))
    if m:
        w = w or int(m.group(1))
        h = h or int(m.group(2))
    try:
        return (int(w) if w else None, int(h) if h else None)
    except (TypeError, ValueError):
        return (None, None)


def _video_formats(formats):
    """الفورمات اللي فيها صورة فعلًا (بيتجاهل الصوت فقط والفورمات المجهولة الأبعاد)."""
    out = []
    for f in formats:
        if f.get("vcodec") == "none":
            continue
        w, h = _dims(f)
        if w and h:
            out.append((f, w, h))
    return out


def base_opts(out_dir, cookies=None):
    opts = {
        "outtmpl": os.path.join(out_dir, "%(title).120B [%(id)s].%(ext)s"),
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "retries": 3,
        "fragment_retries": 3,
        "concurrent_fragment_downloads": 4,
        "merge_output_format": "mp4",
        "restrictfilenames": False,
        "windowsfilenames": False,
        "overwrites": False,
        "nocheckcertificate": False,
    }
    if cookies:
        opts["cookiesfrombrowser"] = (cookies,)
    return opts


# ───────────────────────────── سجل ─────────────────────────────

def history_path(out_dir):
    return os.path.join(out_dir, ".history.json")


def load_history(out_dir):
    try:
        with open(history_path(out_dir), "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []


def add_history(out_dir, entry):
    with HISTORY_LOCK:
        items = load_history(out_dir)
        items.insert(0, entry)
        items = items[:HISTORY_LIMIT]
        try:
            os.makedirs(out_dir, exist_ok=True)
            with open(history_path(out_dir), "w", encoding="utf-8") as f:
                json.dump(items, f, ensure_ascii=False, indent=1)
        except Exception:
            pass
        return items


# ───────────────────────────── العمليات ─────────────────────────────

def inspect_url(url, cookies=None):
    import yt_dlp

    opts = base_opts(DEFAULT_OUT, cookies)
    opts["skip_download"] = True
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=False)

    if info.get("_type") == "playlist":
        entries = [e for e in (info.get("entries") or []) if e]
        if not entries:
            raise RuntimeError("الرابط ده قائمة فاضية أو مش فيديو.")
        info = entries[0]

    formats = info.get("formats") or []
    videos = _video_formats(formats)
    portrait = bool(videos) and sum(1 for _, w, h in videos if h > w) > len(videos) / 2.0
    shorts = sorted({min(w, h) for _, w, h in videos}, reverse=True)

    qualities = [{"key": "best", "label": "أفضل جودة متاحة (صورة + صوت)"}]
    for key, label in QUALITY_CHOICES[1:]:
        if key == "audio":
            if any(f.get("acodec") not in (None, "none") for f in formats) or info.get("acodec"):
                qualities.append({"key": key, "label": label})
            continue
        n = int(key)
        if shorts and any(x <= n for x in shorts):
            best = max(x for x in shorts if x <= n)
            qualities.append({
                "key": key,
                "label": label if best == n else "%dp (أقصى متاح)" % best,
            })

    has_drm = bool(info.get("_has_drm")) or any(f.get("has_drm") for f in formats)

    return {
        "title": info.get("title"),
        "duration": info.get("duration"),
        "thumbnail": info.get("thumbnail"),
        "uploader": info.get("uploader") or info.get("channel") or info.get("uploader_id"),
        "extractor": info.get("extractor_key") or info.get("extractor"),
        "webpage_url": info.get("webpage_url"),
        "short_sides": shorts,
        "portrait": portrait,
        "qualities": qualities,
        "drm": has_drm,
    }


def detect_orientation(url, cookies=None):
    try:
        return bool(inspect_url(url, cookies).get("portrait"))
    except Exception:
        return False


def run_download(job_id, url, quality, cookies, out_dir, portrait=None):
    import yt_dlp

    job = JOBS[job_id]

    def set_job(**kw):
        with JOBS_LOCK:
            job.update(kw)

    before = set(os.listdir(out_dir)) if os.path.isdir(out_dir) else set()

    def hook(d):
        if d.get("status") == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            done = d.get("downloaded_bytes") or 0
            pct = (done * 100.0 / total) if total else 0
            set_job(status="downloading", progress=round(pct, 1),
                    speed=d.get("speed"), eta=d.get("eta"),
                    downloaded=done, total=total)
        elif d.get("status") == "finished":
            set_job(status="processing", progress=100, stage="بيدمج الصوت مع الصورة…")

    def pp_hook(d):
        if d.get("status") in ("started", "processing"):
            set_job(status="processing", progress=100, stage="بيدمج الصوت مع الصورة…")

    if portrait is None:
        portrait = detect_orientation(url, cookies)

    opts = base_opts(out_dir, cookies)
    opts["progress_hooks"] = [hook]
    opts["postprocessor_hooks"] = [pp_hook]
    if str(quality) == "audio":
        opts["postprocessors"] = [{
            "key": "FFmpegExtractAudio",
            "preferredcodec": "mp3",
            "preferredquality": "192",
        }]

    # لو الجودة المطلوبة مش متاحة لرابط معيّن (زي ملف MP4 مباشر بلا بيانات أبعاد)
    # بنكمّل بأفضل جودة متاحة بدل ما نفشل، وبنقول للمستخدم إن ده اللي حصل.
    candidates = [pick_format(quality, portrait)]
    if str(quality).isdigit():
        candidates.append("bv*+ba/b")

    try:
        info, used_format, note = None, None, None
        last_exc = None
        for fmt in candidates:
            opts["format"] = fmt
            try:
                with yt_dlp.YoutubeDL(opts) as ydl:
                    info = ydl.extract_info(url, download=True)
                used_format = fmt
                if len(candidates) > 1 and fmt != candidates[0]:
                    note = "الجودة المطلوبة مش متاحة للرابط ده — نزّلنا أفضل جودة متاحة."
                break
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
                if "requested format is not available" not in str(exc).lower():
                    raise
        if info is None:
            raise last_exc or RuntimeError("فشل التحميل.")

        after = set(os.listdir(out_dir)) if os.path.isdir(out_dir) else set()
        new_files = [os.path.join(out_dir, f) for f in (after - before)]
        new_files = [p for p in new_files if os.path.isfile(p) and not p.endswith(".part")
                     and not os.path.basename(p).startswith(".")]
        if not new_files:
            # ممكن الملف كان موجود قبل كده؛ ندوّر على أحدث ملف مطابق للعنوان
            cands = [os.path.join(out_dir, f) for f in after if os.path.isfile(os.path.join(out_dir, f))
                     and not f.startswith(".") and not f.endswith(".part")]
            new_files = cands
        if not new_files:
            raise RuntimeError("التحميل خلص لكن مفيش ملف ظهر في مجلد التنزيل.")
        path = max(new_files, key=lambda p: os.path.getmtime(p))

        meta = probe(path)
        entry = {
            "job_id": job_id,
            "title": (info or {}).get("title") or os.path.basename(path),
            "filename": os.path.basename(path),
            "path": path,
            "filesize": os.path.getsize(path),
            "duration": meta["duration"] or (info or {}).get("duration"),
            "resolution": ("%dx%d" % (meta["width"], meta["height"])) if meta["width"] else None,
            "quality": str(quality),
            "format_used": used_format,
            "note": note,
            "finished_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        }
        add_history(out_dir, entry)
        set_job(status="finished", progress=100, **{k: v for k, v in entry.items() if k != "job_id"})
    except Exception as exc:  # noqa: BLE001
        set_job(status="error", error=friendly_error(exc))


# ───────────────────────────── HTTP ─────────────────────────────

class Handler(BaseHTTPRequestHandler):
    server_version = "VideoDownloader/1.0"
    out_dir = DEFAULT_OUT

    def log_message(self, fmt, *args):
        if os.environ.get("VDL_VERBOSE"):
            sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    # ── helpers ──
    def cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")

    def send_json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.cors()
        self.end_headers()
        self.wfile.write(body)

    def send_file(self, path, download_name=None):
        if not os.path.isfile(path):
            self.send_json({"error": "الملف مش موجود."}, 404)
            return
        size = os.path.getsize(path)
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", str(size))
        if download_name:
            self.send_header("Content-Disposition", 'attachment; filename="%s"' % download_name)
        self.cors()
        self.end_headers()
        with open(path, "rb") as f:
            shutil.copyfileobj(f, self.wfile, 1024 * 512)

    def read_json(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
            if n <= 0:
                return {}
            return json.loads(self.rfile.read(n).decode("utf-8") or "{}")
        except Exception:
            return {}

    # ── routes ──
    def do_OPTIONS(self):
        self.send_response(204)
        self.cors()
        self.end_headers()

    def do_GET(self):
        path = urlparse(self.path).path
        if path in ("/", "/index.html"):
            if os.path.isfile(INDEX):
                with open(INDEX, "rb") as f:
                    body = f.read()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)
            else:
                self.send_json({"error": "index.html مش موجود جنب المحرّك."}, 500)
            return

        if path == "/api/health":
            self.send_json({
                "ok": True,
                "yt_dlp": yt_dlp_version(),
                "ffmpeg": have("ffmpeg"),
                "ffprobe": have("ffprobe"),
                "out_dir": self.out_dir,
                "version": "1.0",
            })
            return

        if path == "/api/history":
            self.send_json({"items": load_history(self.out_dir)})
            return

        if path.startswith("/api/job/"):
            job_id = path.rsplit("/", 1)[-1]
            with JOBS_LOCK:
                job = JOBS.get(job_id)
            if not job:
                self.send_json({"error": "مهمة غير معروفة."}, 404)
                return
            self.send_json(job)
            return

        if path.startswith("/api/file/"):
            job_id = path.rsplit("/", 1)[-1]
            with JOBS_LOCK:
                job = JOBS.get(job_id)
            if not job or not job.get("path"):
                self.send_json({"error": "الملف مش جاهز."}, 404)
                return
            self.send_file(job["path"], os.path.basename(job["path"]))
            return

        self.send_json({"error": "not found"}, 404)

    def do_POST(self):
        path = urlparse(self.path).path
        data = self.read_json()

        if path == "/api/info":
            url = (data.get("url") or "").strip()
            if not re.match(r"^https?://", url):
                self.send_json({"error": "لازم رابط يبدأ بـ http أو https."}, 400)
                return
            try:
                self.send_json(inspect_url(url, data.get("cookies") or None))
            except Exception as exc:  # noqa: BLE001
                self.send_json({"error": friendly_error(exc)}, 400)
            return

        if path == "/api/download":
            url = (data.get("url") or "").strip()
            if not re.match(r"^https?://", url):
                self.send_json({"error": "لازم رابط يبدأ بـ http أو https."}, 400)
                return
            quality = data.get("quality") or "best"
            cookies = data.get("cookies") or None
            os.makedirs(self.out_dir, exist_ok=True)
            job_id = uuid.uuid4().hex[:12]
            with JOBS_LOCK:
                JOBS[job_id] = {"job_id": job_id, "status": "queued", "progress": 0,
                                "url": url, "quality": str(quality)}
            portrait = data.get("portrait")
            threading.Thread(target=run_download,
                             args=(job_id, url, quality, cookies, self.out_dir, portrait),
                             daemon=True).start()
            self.send_json({"job_id": job_id})
            return

        if path == "/api/reveal":
            job_id = data.get("job_id") or ""
            with JOBS_LOCK:
                job = JOBS.get(job_id)
            target = (job or {}).get("path")
            if not target or not os.path.exists(target):
                self.send_json({"error": "الملف مش موجود."}, 404)
                return
            folder = os.path.dirname(target)
            try:
                if sys.platform.startswith("darwin"):
                    subprocess.Popen(["open", folder])
                elif os.name == "nt":
                    os.startfile(folder)  # type: ignore[attr-defined]
                else:
                    subprocess.Popen(["xdg-open", folder])
                self.send_json({"ok": True, "folder": folder})
            except Exception as exc:  # noqa: BLE001
                self.send_json({"error": "مش قادر أفتح المجلد: %s" % exc, "folder": folder}, 500)
            return

        self.send_json({"error": "not found"}, 404)


# ───────────────────────────── main ─────────────────────────────

def port_free(host, port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex((host, port)) != 0


def main():
    ap = argparse.ArgumentParser(description="محرّك تحميل الفيديو المحلي (yt-dlp)")
    ap.add_argument("--host", default="127.0.0.1", help="العنوان (افتراضي 127.0.0.1)")
    ap.add_argument("--port", type=int, default=8765, help="البورت (افتراضي 8765)")
    ap.add_argument("--out", default=DEFAULT_OUT, help="مجلد التنزيل (افتراضي ~/Downloads/VideoDownloader)")
    ap.add_argument("--no-browser", action="store_true", help="ما تفتحش المتصفح تلقائيًا")
    args = ap.parse_args()

    if yt_dlp_version() is None:
        sys.stderr.write(
            "\n[!] yt-dlp مش متثبّت.\n"
            "    ثبّته بأمر:  python3 -m pip install -U yt-dlp\n\n")
        return 2

    out_dir = os.path.abspath(os.path.expanduser(args.out))
    os.makedirs(out_dir, exist_ok=True)
    Handler.out_dir = out_dir

    if not port_free(args.host, args.port):
        sys.stderr.write("\n[!] البورت %d مستخدم بالفعل. جرّب --port 8766\n\n" % args.port)
        return 3

    url = "http://%s:%d" % (args.host, args.port)
    srv = ThreadingHTTPServer((args.host, args.port), Handler)
    srv.daemon_threads = True

    print("\n  محرّك تحميل الفيديو شغال")
    print("  ─────────────────────────────")
    print("  الواجهة:   %s" % url)
    print("  التنزيل في: %s" % out_dir)
    print("  yt-dlp:    %s" % yt_dlp_version())
    print("  ffmpeg:    %s" % ("متاح" if have("ffmpeg") else "غير مثبّت — الدمج هيحتاجه"))
    print("\n  للخروج: Ctrl+C\n")

    if not args.no_browser:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()

    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n  تم الإيقاف.")
    finally:
        srv.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
