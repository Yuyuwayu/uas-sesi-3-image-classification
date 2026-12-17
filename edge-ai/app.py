from contextlib import contextmanager
import json
import os
import platform
import socket
from datetime import datetime, timezone
from threading import Lock

try:
    import fcntl
except ImportError:  # Windows fallback saat dev/syntax check lokal
    fcntl = None

import cv2
import numpy as np
from flask import Flask, Response, jsonify, request

from classifier import MobileNetClassifier

app = Flask(__name__)

MAX_UPLOAD_MB = int(os.environ.get("MAX_UPLOAD_MB", "10"))
app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_MB * 1024 * 1024

EDGE_TOKEN = os.environ.get("EDGE_TOKEN", "").strip()
WORKER_ID = os.environ.get("WORKER_ID", "").strip() or socket.gethostname()
DATA_DIR = os.environ.get("DATA_DIR", os.path.join(os.path.dirname(__file__), "data"))
ARCHIVE_FILE = os.path.join(DATA_DIR, "archive.json")
LOCK_FILE = os.path.join(DATA_DIR, "archive.lock")
MODEL_PATH = os.environ.get(
    "MODEL_PATH",
    os.path.join(os.path.dirname(__file__), "models", "mobilenetv2-12.onnx"),
)
LABELS_PATH = os.environ.get(
    "LABELS_PATH",
    os.path.join(os.path.dirname(__file__), "models", "imagenet_classes.txt"),
)

_archive_lock = Lock()
_classifier = None


def get_classifier() -> MobileNetClassifier:
    global _classifier
    if _classifier is None:
        _classifier = MobileNetClassifier(MODEL_PATH, LABELS_PATH)
    return _classifier


def read_soc_temp_c():
    for path in (
        "/sys/devices/virtual/thermal/thermal_zone0/temp",
        "/sys/class/thermal/thermal_zone0/temp",
    ):
        if os.path.isfile(path):
            try:
                raw = float(open(path, "r", encoding="utf-8").read().strip())
                return round(raw / 1000.0 if raw > 200 else raw, 1)
            except Exception:
                pass
    return None


def get_system_info():
    return {
        "worker_id": WORKER_ID,
        "hostname": socket.gethostname(),
        "architecture": platform.machine(),
        "kernel": platform.release(),
        "soc_temp_c": read_soc_temp_c(),
    }


def verify_edge_token():
    if not EDGE_TOKEN:
        return jsonify({
            "error": "EDGE_TOKEN belum dikonfigurasi pada environment server Edge AI."
        }), 500
    incoming = request.headers.get("X-Edge-Token", "").strip()
    if incoming != EDGE_TOKEN:
        return jsonify({
            "error": "Unauthorized: header X-Edge-Token tidak valid atau tidak ditemukan."
        }), 401
    return None


def _default_archive():
    return {
        "total_predictions": 0,
        "worker_counts": {},
        "records": [],
    }


@contextmanager
def _file_lock():
    """Sinkronisasi baca/tulis archive.json lintas container replica & gunicorn worker."""
    os.makedirs(DATA_DIR, exist_ok=True)
    with _archive_lock:
        if fcntl is None:
            yield
            return
        with open(LOCK_FILE, "a+", encoding="utf-8") as lf:
            fcntl.flock(lf.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(lf.fileno(), fcntl.LOCK_UN)


def _read_archive_unlocked():
    if not os.path.isfile(ARCHIVE_FILE):
        return _default_archive()
    try:
        with open(ARCHIVE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return _default_archive()
        data.setdefault("total_predictions", 0)
        data.setdefault("worker_counts", {})
        data.setdefault("records", [])
        return data
    except Exception:
        return _default_archive()


def _write_archive_atomic_unlocked(data: dict):
    os.makedirs(DATA_DIR, exist_ok=True)
    tmp_path = os.path.join(DATA_DIR, f"archive.json.tmp.{os.getpid()}")
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp_path, ARCHIVE_FILE)


def load_archive():
    with _file_lock():
        return _read_archive_unlocked()


def save_record(record: dict):
    with _file_lock():
        data = _read_archive_unlocked()
        data["total_predictions"] = int(data.get("total_predictions", 0)) + 1
        worker_counts = data.get("worker_counts") or {}
        worker_counts[WORKER_ID] = int(worker_counts.get(WORKER_ID, 0)) + 1
        data["worker_counts"] = worker_counts
        records = data.get("records", [])
        records.insert(0, record)
        data["records"] = records[:200]
        _write_archive_atomic_unlocked(data)
        return data


def clear_archive_data():
    with _file_lock():
        empty = _default_archive()
        _write_archive_atomic_unlocked(empty)
        return empty


@app.get("/health")
def health():
    return jsonify({
        "status": "healthy",
        "service": "sesi-3-edge-image-classification",
        "model_ready": os.path.isfile(MODEL_PATH),
        **get_system_info(),
    }), 200


@app.post("/api/classify")
def classify():
    auth_err = verify_edge_token()
    if auth_err is not None:
        return auth_err

    if "image" not in request.files:
        return jsonify({"error": "Field file 'image' wajib dikirim (multipart/form-data)."}), 400

    file_storage = request.files["image"]
    raw_bytes = file_storage.read()
    if not raw_bytes:
        return jsonify({"error": "File gambar kosong."}), 400

    arr = np.frombuffer(raw_bytes, np.uint8)
    image_bgr = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if image_bgr is None:
        return jsonify({"error": "Format gambar tidak valid."}), 400

    try:
        clf = get_classifier()
        predictions, inference_ms = clf.predict(image_bgr, top_k=3)
    except Exception as exc:
        return jsonify({"error": f"Gagal menjalankan klasifikasi: {exc}"}), 500

    sys_info = get_system_info()
    forwarded_for = (request.headers.get("X-Forwarded-For") or "").split(",")[0].strip()
    client_ip = request.headers.get("X-Real-IP") or forwarded_for or request.remote_addr
    record = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "filename": file_storage.filename or "upload.jpg",
        "file_size_kb": round(len(raw_bytes) / 1024.0, 1),
        "top1_label": predictions[0]["label"],
        "top1_confidence_pct": predictions[0]["confidence_pct"],
        "top3": predictions,
        "inference_ms": inference_ms,
        "handled_by": WORKER_ID,
        "client_ip": client_ip,
        "soc_temp_c": sys_info["soc_temp_c"],
    }
    archive = save_record(record)

    return jsonify({
        "status": "ok",
        "inference_ms": inference_ms,
        "predictions": predictions,
        "server": sys_info,
        "total_predictions": archive["total_predictions"],
        "worker_counts": archive["worker_counts"],
    }), 200


@app.get("/api/archive")
def get_archive():
    auth_err = verify_edge_token()
    if auth_err is not None:
        return auth_err
    data = load_archive()
    return jsonify({
        "status": "ok",
        "server": get_system_info(),
        **data,
    }), 200


@app.route("/api/archive/clear", methods=["POST", "DELETE"])
def clear_archive():
    auth_err = verify_edge_token()
    if auth_err is not None:
        return auth_err
    clear_archive_data()
    return jsonify({
        "status": "ok",
        "message": "Seluruh arsip klasifikasi berhasil dibersihkan.",
        "server": get_system_info(),
    }), 200


@app.get("/api/archive/export")
def export_archive():
    auth_err = verify_edge_token()
    if auth_err is not None:
        return auth_err
    data = load_archive()
    payload = {
        "status": "ok",
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "server": get_system_info(),
        **data,
    }
    return Response(
        json.dumps(payload, indent=2, ensure_ascii=False),
        status=200,
        mimetype="application/json",
        headers={"Content-Disposition": 'attachment; filename="classification_archive.json"'},
    )


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    app.run(host="0.0.0.0", port=port)
