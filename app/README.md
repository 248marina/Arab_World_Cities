# واجهة مدن العالم العربي

واجهة ويب لمشروع **Arab World Cities**: خريطة للـ 38 مدينة، ومقارنة بين المدن، وجدول كامل بالترتيب والتصدير.
الواجهة **بتقرا الجداول من `data/processed` وقت كل طلب** — مفيش أرقام مكتوبة جوه الكود، فأي تعديل في الـ CSV يظهر على طول.

- الخادم: FastAPI + uvicorn + pandas.
- الواجهة: Vite + React (من غير أي مكتبة خرائط أو رسوم — الخريطة والرسوم مرسومة SVG بخط اليد).
- مفيش إنترنت وقت التشغيل: حدود الدول (GeoJSON) والخطوط متخزنة جوه `app/frontend/public`.

---

## 1. المتطلبات

| الأداة | الإصدار |
|---|---|
| Python | 3.10 أو أحدث |
| Node.js + npm | 18 أو أحدث |

## 2. التركيب

فك الضغط في **جذر المشروع**، بحيث يبقى الشكل كده:

```
Arab_World_Cities-main/
├── data/processed/cities_transformed.csv
├── data/processed/climate_monthly.csv
└── app/
    ├── backend/
    └── frontend/
```

> لو عندك فولدر `arab-cities-gui/` القديم، امسحه — النسخة الجديدة بقت في `app/`.

## 3. التشغيل (ترمنالين)

**الترمنال الأول — الخادم:**

```bash
cd app/backend
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```

هتلاقي الـ API على <http://127.0.0.1:8000/docs>.

**الترمنال التاني — الواجهة:**

```bash
cd app/frontend
npm install
npm run dev
```

افتح <http://localhost:5173>.

## 4. تشغيل نسخة واحدة (اختياري)

لو مش عايز ترمنالين:

```bash
cd app/frontend
npm run build          # يطلع app/frontend/dist
cd ../backend
uvicorn main:app --port 8000
```

بعد الـ build، الـ FastAPI بيقدّم الواجهة بنفسه على <http://127.0.0.1:8000>.

## 5. لو ظهرت رسالة إن `data/processed` مش موجود

الخادم بيدور على `data/processed` من مكانه لأعلى لحد ما يلاقيه. لو مش لاقيه بيطبع رسالة فيها كل المسارات اللي دوّر فيها. الحلّين:

1. اتأكد إن `app/` جوّه جذر المشروع (جنب `data/`).
2. أو حدّد المكان بنفسك:

```bash
# Windows (PowerShell)
$env:AWC_DATA_DIR="C:\path\to\Arab_World_Cities-main"
uvicorn main:app --reload

# macOS / Linux
AWC_DATA_DIR=/path/to/Arab_World_Cities-main uvicorn main:app --reload
```

ولو `data/processed` نفسه فاضي، شغّل الـ pipeline الأول من جذر المشروع: `python src/pipeline.py`.

## 6. الصفحات

| الصفحة | فيها إيه |
|---|---|
| **نظرة عامة** | 4 مؤشرات محسوبة من الداتا + خريطة الدول والمدن (حجم الدايرة = السكان، لونها = الحرارة، هوفر للتفاصيل، ضغط للاختيار) + كارت المدينة المختارة برسم شهري مصغّر |
| **مقارنة** | اختيار من 2 لـ 4 مدن، رسم خطي للحرارة الشهرية، رسم أعمدة للأمطار الشهرية، وجدول فروق بين المدن |
| **جدول المدن** | الـ 38 مدينة، ترتيب بالضغط على أي عمود، بحث، تصفية بالدولة، وزر تنزيل CSV |

## 7. الـ API

| Endpoint | بيرجّع |
|---|---|
| `GET /api/health` | حالة الخادم + مكان `data/processed` + عدد الصفوف |
| `GET /api/cities` | كل المدن (38 صف، كل الأعمدة) |
| `GET /api/cities/{geoname_id}` | مدينة واحدة |
| `GET /api/cities/{geoname_id}/monthly` | الـ 12 شهر بتاعة المدينة |
| `GET /api/climate?ids=360630,98182` | شهور عدة مدن في طلب واحد |
| `GET /api/export/cities.csv` | تنزيل جدول المدن (UTF-8 مع BOM عشان Excel) |

الجداول بتُقرأ من الديسك وقت كل طلب، وبينطفي الكاش تلقائيًا لما ملف الـ CSV يتغيّر.

## 8. ملاحظات على الداتا

- كل الأرقام (السكان، الحرارة، الأمطار، المؤشرات) جاية من `cities_transformed.csv` و`climate_monthly.csv`.
- `founding_raw` فيه قيم فاضية لبعض المدن (Giza, Omdurman, Sharjah, Karbala, Sadr City, Shubrā al Khaymah, Khartoum North, Salé) وبتظهر "غير معروف".
- أسماء المدن باللاتيني زي ما هي في الداتا، والواجهة عربي RTL.
- حدود الدول: Natural Earth 1:50m (public domain)، مبسّطة ومقلّلة الحجم إلى ~42 كيلوبايت في `public/arab-world.geo.json`.
- الخط: Readex Pro (SIL Open Font License)، متخزّن في `public/fonts/`.
