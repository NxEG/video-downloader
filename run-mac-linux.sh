#!/usr/bin/env bash
# تشغيل محرّك تحميل الفيديو — macOS / Linux
# الاستخدام:  bash run-mac-linux.sh
set -euo pipefail
cd "$(dirname "$0")"

PY="${PYTHON:-python3}"

if ! command -v "$PY" >/dev/null 2>&1; then
  echo ""
  echo "  [!] Python 3 مش موجود."
  echo "      macOS:  brew install python"
  echo "      Ubuntu: sudo apt update && sudo apt install -y python3 python3-venv ffmpeg"
  echo ""
  exit 1
fi

if [ ! -d .venv ]; then
  echo "  … بنجهّز بيئة افتراضية (مرة واحدة بس)"
  "$PY" -m venv .venv
fi

# shellcheck disable=SC1091
. .venv/bin/activate

echo "  … بنتأكد من yt-dlp"
python -m pip install --quiet --upgrade pip
python -m pip install --quiet --upgrade -r requirements.txt

if ! command -v ffmpeg >/dev/null 2>&1; then
  echo ""
  echo "  تنبيه: ffmpeg مش مثبّت. التحميل هيشتغل، لكن دمج الصوت مع الصورة"
  echo "         (اللي يوتيوب محتاجه للجودات العالية) مش هينفع."
  echo "         ثبّته:  macOS: brew install ffmpeg   |   Ubuntu: sudo apt install ffmpeg"
  echo ""
fi

exec python engine/app.py "$@"
