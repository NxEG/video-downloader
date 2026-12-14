#!/usr/bin/env python3
"""
تحميل فيديو من الطرفية — سطر واحد.

أمثلة:
    python3 engine/dl.py "https://www.youtube.com/watch?v=XXXX" -q 1080
    python3 engine/dl.py "https://www.tiktok.com/@user/video/123" -q 720
    python3 engine/dl.py "https://example.com/clip.mp4" -o ~/Videos
    python3 engine/dl.py "https://www.youtube.com/watch?v=XXXX" --list
    python3 engine/dl.py "https://www.youtube.com/watch?v=XXXX" -q 1080 --cookies chrome
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app import (  # noqa: E402
    DEFAULT_OUT, QUALITY_CHOICES, base_opts, detect_orientation, friendly_error,
    have, pick_format, probe, yt_dlp_version,
)


def human(n):
    try:
        n = float(n)
    except (TypeError, ValueError):
        return "—"
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return ("%.1f %s" % (n, unit)) if unit != "B" else ("%d B" % n)
        n /= 1024.0


def main():
    ap = argparse.ArgumentParser(description="تحميل فيديو من أي رابط عبر yt-dlp")
    ap.add_argument("url", help="رابط الفيديو")
    ap.add_argument("-q", "--quality", default="best",
                    help="الجودة: best | 2160 | 1440 | 1080 | 720 | 480 | 360 | audio  (افتراضي best)")
    ap.add_argument("-o", "--out", default=DEFAULT_OUT, help="مجلد التنزيل")
    ap.add_argument("--cookies", default=None,
                    help="اسم المتصفح لجلب الكوكيز منه: chrome | edge | firefox | brave | safari")
    ap.add_argument("--list", action="store_true", help="اعرض الجودات المتاحة وانزل مفيش")
    args = ap.parse_args()

    if yt_dlp_version() is None:
        sys.stderr.write("[!] yt-dlp مش متثبّت. ثبّته: python3 -m pip install -U yt-dlp\n")
        return 2

    import yt_dlp

    out_dir = os.path.abspath(os.path.expanduser(args.out))
    os.makedirs(out_dir, exist_ok=True)

    if args.list:
        try:
            with yt_dlp.YoutubeDL(base_opts(out_dir, args.cookies)) as ydl:
                info = ydl.extract_info(args.url, download=False)
            if info.get("_type") == "playlist":
                info = next((e for e in (info.get("entries") or []) if e), info)
            print("العنوان: %s" % info.get("title"))
            print("المدة:   %s ثانية" % info.get("duration"))
            print("\nالجودات المتاحة:")
            seen = set()
            for f in info.get("formats") or []:
                if f.get("vcodec") in (None, "none"):
                    continue
                h = f.get("height")
                if not h or h in seen:
                    continue
                seen.add(h)
                print("  %4dp  %-6s  %s" % (h, f.get("ext") or "", human(f.get("filesize") or f.get("filesize_approx") or 0)))
            print("\nاختصارات الجودة: %s" % ", ".join(k for k, _ in QUALITY_CHOICES))
            return 0
        except Exception as exc:  # noqa: BLE001
            sys.stderr.write("\n[!] %s\n" % friendly_error(exc))
            return 1

    def hook(d):
        if d.get("status") == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            done = d.get("downloaded_bytes") or 0
            pct = (done * 100.0 / total) if total else 0
            speed = d.get("speed")
            eta = d.get("eta")
            sys.stderr.write("\r  %5.1f%%  %s  %s%s   " % (
                pct, human(done),
                ("%s/ث" % human(speed)) if speed else "",
                ("  باقي %ds" % eta) if eta else ""))
            sys.stderr.flush()
        elif d.get("status") == "finished":
            sys.stderr.write("\r  اكتمل التنزيل، جارٍ الدمج…                                        \n")
            sys.stderr.flush()

    portrait = detect_orientation(args.url, args.cookies)
    opts = base_opts(out_dir, args.cookies)
    opts["format"] = pick_format(args.quality, portrait)
    opts["progress_hooks"] = [hook]
    if str(args.quality) == "audio":
        opts["postprocessors"] = [{"key": "FFmpegExtractAudio",
                                   "preferredcodec": "mp3", "preferredquality": "192"}]

    before = set(os.listdir(out_dir))
    formats_to_try = [opts["format"]]
    if str(args.quality).isdigit():
        formats_to_try.append("bv*+ba/b")   # لو الجودة المطلوبة مش متاحة

    info = None
    for fmt in formats_to_try:
        opts["format"] = fmt
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(args.url, download=True)
            if fmt != formats_to_try[0]:
                print("\n  ملاحظة: الجودة المطلوبة مش متاحة للرابط ده — نزّلنا أفضل جودة متاحة.")
            break
        except Exception as exc:  # noqa: BLE001
            if "requested format is not available" in str(exc).lower():
                continue
            sys.stderr.write("\n[!] فشل التحميل: %s\n" % friendly_error(exc))
            return 1
    if info is None:
        sys.stderr.write("\n[!] مفيش فورمات مناسب للرابط ده.\n")
        return 1

    after = set(os.listdir(out_dir))
    new = [os.path.join(out_dir, f) for f in (after - before)
           if not f.endswith(".part") and not f.startswith(".")]
    if not new:
        cands = [os.path.join(out_dir, f) for f in after
                 if not f.endswith(".part") and not f.startswith(".")]
        new = cands
    if not new:
        sys.stderr.write("\n[!] مفيش ملف ظهر في مجلد التنزيل.\n")
        return 1
    path = max(new, key=os.path.getmtime)
    meta = probe(path)

    print("\n  تم ✓")
    print("  الملف:  %s" % path)
    print("  الحجم:  %s" % human(os.path.getsize(path)))
    if meta["duration"]:
        print("  المدة:  %.1f ثانية" % meta["duration"])
    if meta["width"]:
        print("  الدقة:  %dx%d (%s%s)" % (
            meta["width"], meta["height"], meta["vcodec"],
            ("/" + meta["acodec"]) if meta["acodec"] else ""))
    if not have("ffmpeg"):
        print("\n  تنبيه: ffmpeg مش مثبّت — الدمج/تحويل الصوت محتاج ffmpeg.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
