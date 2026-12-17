
import os
import platform
import socket
import secrets

import requests
from flask import Flask, jsonify, render_template, request, Response

app = Flask(__name__)

EDGE_API_URL = os.environ.get("EDGE_API_URL", "http://edge-lb:8080").rstrip("/")
REQUEST_TIMEOUT = int(os.environ.get("REQUEST_TIMEOUT", "120"))
ARCHIVE_USERNAME = os.environ.get("ARCHIVE_USERNAME", "")
ARCHIVE_PASSWORD = os.environ.get("ARCHIVE_PASSWORD", "")


@app.before_request
def require_archive_auth():
    protected_paths = {
        "/archive",
        "/api/archive",
        "/api/archive/clear",
        "/api/archive/export",
    }

    if request.path not in protected_paths:
        return None

    auth = request.authorization

    valid = (
        bool(ARCHIVE_USERNAME)
        and bool(ARCHIVE_PASSWORD)
        and auth is not None
        and secrets.compare_digest(auth.username or "", ARCHIVE_USERNAME)
        and secrets.compare_digest(auth.password or "", ARCHIVE_PASSWORD)
    )

    if not valid:
        return Response(
            "Autentikasi diperlukan.",
            401,
            {"WWW-Authenticate": 'Basic realm="Arsip Prediksi"'},
        )

    return None


def edge_request(method, path, **kwargs):
    try:
        response = requests.request(
            method,
            f"{EDGE_API_URL}{path}",
            headers=kwargs.pop("headers", {}),
            timeout=REQUEST_TIMEOUT,
            **kwargs,
        )
        return response, None
    except requests.RequestException:
        return None, (
            jsonify({"error": "Layanan Edge AI tidak dapat dihubungi."}),
            502,
        )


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


@app.after_request
def add_group_header(response):
    response.headers["X-UAS-Group"] = (
        "Kelompok X - 2505110043, 2505110026"
    )
    return response


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8000"))
    app.run(host="0.0.0.0", port=port)
