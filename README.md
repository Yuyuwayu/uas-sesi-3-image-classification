# Sesi 3 — Starter Code: Edge AI Klasifikasi Gambar & Pengamanan Gateway

Folder ini hanya berisi **kode aplikasi mentah** dan **script/folder model AI** (tanpa `Dockerfile`, `docker-compose.yml`, konfigurasi Nginx, maupun `.env`).

## Struktur Folder

```text
sesi-3-image-classification/
├── edge-ai/                  # Aplikasi Edge AI (dijalankan di NVIDIA Jetson)
│   ├── app.py                # Flask API Klasifikasi Gambar + arsip persisten
│   ├── classifier.py         # Engine ONNX Runtime MobileNetV2 (Top-3 ImageNet)
│   ├── requirements.txt      # Dependensi Python (termasuk gunicorn)
│   └── models/
│       └── download_model.py # Unduh MobileNetV2 ONNX & label ImageNet
└── dashboard/                # Aplikasi Dashboard Web (dijalankan di Azure VPS)
    ├── app.py                # Flask Web UI (Publik & halaman arsip /archive)
    ├── templates/
    │   ├── index.html        # Halaman publik upload & Top-3 prediksi
    │   └── archive.html      # Halaman arsip riwayat (wajib Basic Auth di Nginx)
    └── requirements.txt      # Dependensi Python (termasuk gunicorn)
```

## Ringkasan Teknis (Baca Kode untuk Detail Lengkap)

1. **Edge AI (`edge-ai/app.py`)**
   - WSGI Entrypoint: `app:app`
   - Port default: `5000` (variabel lingkungan: `PORT`)
   - Variabel lingkungan penting:
     - `DATA_DIR` — direktori penyimpanan arsip prediksi persisten (`archive.json`), default `./data`
     - `MODEL_PATH` — path model MobileNetV2 ONNX, default `./models/mobilenetv2-12.onnx`
     - `LABELS_PATH` — path daftar label ImageNet, default `./models/imagenet_classes.txt`
     - `MAX_UPLOAD_MB` — batas ukuran upload aplikasi dalam MB, default `10`
   - Endpoint:
     - `GET /health` — *healthcheck*
     - `POST /api/classify` — menerima *multipart form-data* field `image`, mengembalikan Top-3 kelas prediksi + *confidence* + `inference_ms` + info server
     - `GET /api/archive` — mengembalikan arsip riwayat prediksi persisten (wajib dikunci dengan *HTTP Basic Auth* di Nginx Azure)

2. **Dashboard (`dashboard/app.py`)**
   - WSGI Entrypoint: `app:app`
   - Port default: `8000` (variabel lingkungan: `PORT`)
   - Endpoint:
     - `GET /` — halaman utama publik (lindungi dengan *Rate Limiting* `2r/s` -> status `429` pada Nginx Azure)
     - `GET /archive` — halaman arsip riwayat klasifikasi (wajib dikunci dengan *HTTP Basic Auth* pada Nginx Azure)
     - `GET /health` — *healthcheck*
