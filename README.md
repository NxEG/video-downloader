# مُحمِّل الفيديو — Video Downloader

واجهة عربية (RTL) + محرّك تحميل حقيقي مبني على [yt-dlp](https://github.com/yt-dlp/yt-dlp).
الصق أي رابط فيديو، اختار الجودة، والملف ينزل على جهازك.

- **الصفحة:** https://nxeg.github.io/video-downloader/
- **الكود:** https://github.com/nxeg/video-downloader

---

## التشغيل المحلي (سطرين)

```bash
git clone https://github.com/nxeg/video-downloader.git && cd video-downloader
bash run-mac-linux.sh        # على ويندوز: run-windows.bat
```

السكربت بيعمل بيئة افتراضية، يثبّت yt-dlp، يشغّل المحرّك، ويفتح المتصفح على
`http://127.0.0.1:8765` — والصفحة بتتحوّل لوضع **«المحرّك متصل»** والتحميل يشتغل.

من غير سكربت:

```bash
python3 -m venv .venv && . .venv/bin/activate && pip install -U yt-dlp
python3 engine/app.py
```

### من الطرفية مباشرة

```bash
python3 engine/dl.py "https://www.youtube.com/watch?v=XXXX" -q 1080
python3 engine/dl.py "https://www.tiktok.com/@user/video/123" -q 720
python3 engine/dl.py "https://example.com/clip.mp4" -o ~/Videos
python3 engine/dl.py "https://www.youtube.com/watch?v=XXXX" --list      # الجودات المتاحة
python3 engine/dl.py "https://www.youtube.com/watch?v=XXXX" --cookies chrome
```

الجودات: `best | 2160 | 1440 | 1080 | 720 | 480 | 360 | audio` (صوت MP3 ‏192k).
الملفات بتنزل في `~/Downloads/VideoDownloader` افتراضيًا (غيّرها بـ `--out` أو `-o`).

---

## المتطلبات

| المتطلب | ليه |
|---|---|
| Python 3.9+ | المحرّك مكتوب بمكتبة Python القياسية |
| yt-dlp | بيتثبّت تلقائيًا من `requirements.txt` |
| ffmpeg | دمج الصوت مع الصورة (محتاجه يوتيوب للجودات العالية) + تحويل MP3 |

- macOS: `brew install python ffmpeg`
- Ubuntu/Debian: `sudo apt install python3 python3-venv ffmpeg`
- Windows: `winget install Python.Python.3.12` ثم `winget install Gyan.FFmpeg`

---

## إيه اللي اتحقّق منه فعلًا، وإيه اللي لأ

التفاصيل الكاملة مع الأوامر والمخرجات في **[VERIFIED.md](VERIFIED.md)**.

| الحالة | النتيجة |
|---|---|
| تحميل فيديو حقيقي (PeerTube، 1080x1920، صوت+صورة مدموجين) | ✅ اتحمّل وفتح: 13.7 MB · 33.4 ثانية · h264/aac |
| تحميل ملف MP4 مباشر (1280x720، 10 ثواني) | ✅ اتحمّل وفتح: 946 KB · h264 |
| قراءة معلومات رابط (العنوان/المدة/الجودات) | ✅ اشتغل على PeerTube وarchive.org وملف مباشر |
| الواجهة العربية على GitHub Pages | ✅ شغالة، وبتتصل بالمحرّك المحلي |
| **يوتيوب** من بيئة الاختبار | ❌ الموقع ردّ «تأكيد إنك مش بوت» على كل العملاء (web / tv / android_vr / web_safari / mweb) |
| **تيك توك** من بيئة الاختبار | ❌ الموقع ردّ برد غير متوقع (بيحجب التحميل الآلي من شبكات السيرفرات) |

يعني: يوتيوب وتيك توك **مدعومين في المحرّك** (ده شغل yt-dlp نفسه)، لكن مش قادرين
نثبت التحميل منهما من شبكة سيرفرات — المنصتين بتحجب IP السيرفرات. على جهازك بشبكتك
العادية المسار ده هو الاستخدام العادي لـ yt-dlp. ولو يوتيوب طلب تأكيد، الحل المدعوم
رسميًا هو إنك تختار متصفحك من «كوكيز المتصفح» في الواجهة (أو `--cookies chrome`)
وانت مسجّل دخول فيه — بيستخدم جلستك انت، ومش بيتخطى أي حماية.

---

## حدود الاستضافة (مهم)

**GitHub Pages استضافة ثابتة:** بتقدّم HTML/CSS/JS بس. مفيش سيرفر، مفيش Python،
مفيش ffmpeg، والمتصفح ممنوع يقرأ بث فيديو من موقع تاني (CORS). فأي «تحميل» من
الصفحة المستضافة لوحدها مستحيل تقنيًا. الصفحة بتقول ده بصراحة وبتوجّهك للمحرّك المحلي.

**مسار سحابي مجاني (اختياري):** ملف `.github/workflows/download.yml` بيخلّي
GitHub Actions ينزّل رابط ويرفع الملف كـ artifact (تبويب Actions → Run workflow).
اتحقّقنا منه فعليًا: نزّل فيديو PeerTube ورفعه كـ artifact (3.4 MB، h264/aac).
لكن: بينفّذ على شبكة GitHub، وبياخد دقيقة أو أكتر، والملف بيتحفظ 7 أيام كـ artifact.
ويوتيوب بيمنع شبكة GitHub كمان (اختبرناه وطلع نفس رد «تأكيد إنك مش بوت»).

---

## استكشاف الأخطاء

| الرسالة | المعنى والحل |
|---|---|
| «تأكيد إنك مش بوت» | اختار متصفحك من «كوكيز المتصفح» وانت مسجّل دخول، أو جرّب شبكة تانية |
| `Requested format is not available` | الرابط مش فيه الجودة دي؛ المحرّك بينزّل أفضل جودة متاحة ويقولك |
| الدمج فشل / مفيش صوت | ffmpeg مش مثبّت — ثبّته وأعد المحاولة |
| `No supported JavaScript runtime` | بعض جودات يوتيوب بتحتاج JS runtime: ثبّت [Deno](https://deno.com/) (اختياري) |
| تحميل بطيء أو بيفصل | حدّث yt-dlp: `pip install -U yt-dlp` |

---

## الحدود القانونية والأخلاقية

- استخدم الأداة في المحتوى اللي **ليك حق تحميله**: محتواك، أو محتوى مرخّص (زي
  Creative Commons)، أو محتوى مسموح بتحميله من المنصة نفسها.
- الأداة **مش بتتخطى DRM** ولا بتكسر أي حماية تقنية، ولو الرابط محمي بـ DRM
  بترفض وتقولك.
- المشروع مش بيستضيف ولا بيوزّع أي محتوى محمي؛ كل ملف بينزل على جهاز المستخدم.
- احترام شروط استخدام كل منصة مسؤولية المستخدم.

---

## بنية المشروع

```
index.html                  الواجهة العربية (نفسها على GitHub Pages والمحرّك المحلي)
engine/app.py               المحرّك: سيرفر HTTP صغير + yt-dlp + ffmpeg
engine/dl.py                تحميل من الطرفية بسطر واحد
run-mac-linux.sh            تشغيل بأمر واحد (ماك/لينكس)
run-windows.bat             تشغيل بأمر واحد (ويندوز)
requirements.txt            yt-dlp
.github/workflows/download.yml   مسار سحابي اختياري عبر GitHub Actions
VERIFIED.md                 سجل الاختبارات الفعلية
```

الترخيص: MIT — شوف [LICENSE](LICENSE).
