import json
import os
import platform
import socket
from datetime import datetime, timezone
from threading import Lock

import cv2
import numpy as np
from flask import Flask, jsonify, request

from classifier import MobileNetClassifier

app = Flask(__name__)

MAX_UPLOAD_MB = int(os.environ.get("MAX_UPLOAD_MB", "10"))
app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_MB * 1024 * 1024

DATA_DIR = os.environ.get("DATA_DIR", os.path.join(os.path.dirname(__file__), "data"))
ARCHIVE_FILE = os.path.join(DATA_DIR, "archive.json")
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
        "hostname": socket.gethostname(),
        "architecture": platform.machine(),
        "kernel": platform.release(),
        "soc_temp_c": read_soc_temp_c(),
    }


def load_archive():
    if not os.path.isfile(ARCHIVE_FILE):
        return {"total_predictions": 0, "records": []}
    try:
        with open(ARCHIVE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"total_predictions": 0, "records": []}


def save_record(record: dict):
    os.makedirs(DATA_DIR, exist_ok=True)
    with _archive_lock:
        data = load_archive()
        data["total_predictions"] = int(data.get("total_predictions", 0)) + 1
        records = data.get("records", [])
        records.insert(0, record)
        data["records"] = records[:200]
        with open(ARCHIVE_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        return data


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
    client_ip = request.headers.get("X-Real-IP") or request.headers.get("X-Forwarded-For") or request.remote_addr
    record = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "filename": file_storage.filename or "upload.jpg",
        "file_size_kb": round(len(raw_bytes) / 1024.0, 1),
        "top1_label": predictions[0]["label"],
        "top1_confidence_pct": predictions[0]["confidence_pct"],
        "top3": predictions,
        "inference_ms": inference_ms,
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
    }), 200


@app.get("/api/archive")
def get_archive():
    with _archive_lock:
        data = load_archive()
    return jsonify({
        "status": "ok",
        "server": get_system_info(),
        **data,
    }), 200


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    app.run(host="0.0.0.0", port=port)
