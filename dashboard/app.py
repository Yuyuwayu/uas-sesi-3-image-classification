
import os
import platform
import socket
from io import BytesIO

import requests
from flask import Flask, jsonify, render_template, request, Response

app = Flask(__name__)

EDGE_API_URL = os.environ.get("EDGE_API_URL", "http://edge-lb:8080").rstrip("/")
EDGE_TOKEN = os.environ.get("EDGE_TOKEN", "")
REQUEST_TIMEOUT = int(os.environ.get("REQUEST_TIMEOUT", "120"))


def edge_headers():
    return {"X-Edge-Token": EDGE_TOKEN}


def edge_request(method, path, **kwargs):
    if not EDGE_TOKEN:
        return None, (jsonify({"error": "Konfigurasi EDGE_TOKEN belum tersedia."}), 500)

    try:
        response = requests.request(
            method,
            f"{EDGE_API_URL}{path}",
            headers={**edge_headers(), **kwargs.pop("headers", {})},
            timeout=REQUEST_TIMEOUT,
            **kwargs,
        )
        return response, None
    except requests.RequestException:
        return None, (jsonify({"error": "Layanan Edge AI tidak dapat dihubungi."}), 502)


@app.get("/")
def index():
    return render_template("index.html")


@app.get("/archive")
def archive_page():
    return render_template("archive.html")


@app.get("/health")
def health():
    return jsonify({
        "status": "healthy",
        "service": "sesi-3-cloud-dashboard",
        "hostname": socket.gethostname(),
        "architecture": platform.machine(),
        "kernel": platform.release(),
    }), 200


@app.post("/api/classify")
def classify():
    if "image" not in request.files:
        return jsonify({"error": "File gambar wajib dikirim."}), 400

    image = request.files["image"]

    if not image.filename:
        return jsonify({"error": "Nama file gambar kosong."}), 400

    response, error = edge_request(
        "POST",
        "/api/classify",
        files={
            "image": (
                image.filename,
                image.stream,
                image.mimetype or "application/octet-stream",
            )
        },
    )

    if error:
        return error

    return Response(
        response.content,
        status=response.status_code,
        content_type=response.headers.get("Content-Type", "application/json"),
    )


@app.get("/api/archive")
def get_archive():
    response, error = edge_request("GET", "/api/archive")
    if error:
        return error

    return Response(
        response.content,
        status=response.status_code,
        content_type=response.headers.get("Content-Type", "application/json"),
    )


@app.post("/api/archive/clear")
def clear_archive():
    response, error = edge_request("POST", "/api/archive/clear")
    if error:
        return error

    return Response(
        response.content,
        status=response.status_code,
        content_type=response.headers.get("Content-Type", "application/json"),
    )


@app.get("/api/archive/export")
def export_archive():
    response, error = edge_request("GET", "/api/archive/export")
    if error:
        return error

    return Response(
        response.content,
        status=response.status_code,
        content_type=response.headers.get(
            "Content-Type", "application/json"
        ),
        headers={
            "Content-Disposition": response.headers.get(
                "Content-Disposition",
                'attachment; filename="classification_archive.json"',
            )
        },
    )


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8000"))
    app.run(host="0.0.0.0", port=port)
