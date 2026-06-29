"""Document Translation Tool — Flask Application

Translates English documents to Chinese while preserving original formatting.
Supports: PDF, DOCX, Markdown, TXT.
"""

import os
import json
import uuid
import threading
from datetime import datetime
from pathlib import Path

from flask import (
    Flask, render_template, request, jsonify,
    send_file, url_for, session
)

from translators import get_translator
from parsers import TxtParser, DocxParser, MarkdownParser, PdfParser

# ---------------------------------------------------------------------------
# App setup
# ---------------------------------------------------------------------------

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "doc-translator-secret-key-2024")

BASE_DIR = Path(__file__).resolve().parent
UPLOAD_DIR = BASE_DIR / "uploads"
OUTPUT_DIR = BASE_DIR / "outputs"
CONFIG_PATH = BASE_DIR / "config.json"

UPLOAD_DIR.mkdir(exist_ok=True)
OUTPUT_DIR.mkdir(exist_ok=True)


def load_config() -> dict:
    """Load configuration from config.json."""
    if CONFIG_PATH.exists():
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


# In-memory progress tracking: {task_id: {"progress": int, "status": str, "output": str}}
_progress = {}
_progress_lock = threading.Lock()

# ---------------------------------------------------------------------------
# Parser registry
# ---------------------------------------------------------------------------

PARSERS = {
    "txt": TxtParser(),
    "docx": DocxParser(),
    "md": MarkdownParser(),
    "pdf": PdfParser(),
}

CONTENT_TYPES = {
    "txt": "text/plain; charset=utf-8",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "md": "text/markdown; charset=utf-8",
    "pdf": "application/pdf",
}

# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@app.route("/")
def index():
    """Main page with upload form."""
    return render_template("index.html")


@app.route("/translate", methods=["POST"])
def translate():
    """Handle file upload and start translation."""
    config = load_config()

    # Validate file
    if "file" not in request.files:
        return jsonify({"error": "No file uploaded"}), 400

    file = request.files["file"]
    if file.filename == "":
        return jsonify({"error": "No file selected"}), 400

    # Check extension
    ext = file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ""
    allowed = config.get("upload", {}).get(
        "allowed_extensions", ["pdf", "docx", "md", "txt"]
    )
    if ext not in allowed:
        return jsonify({
            "error": f"Unsupported format '.{ext}'. "
                     f"Allowed: {', '.join(allowed)}"
        }), 400

    # Check file size
    max_size_mb = config.get("upload", {}).get("max_file_size_mb", 20)
    file.seek(0, os.SEEK_END)
    file_size = file.tell()
    file.seek(0)
    if file_size > max_size_mb * 1024 * 1024:
        return jsonify({
            "error": f"File too large. Maximum: {max_size_mb} MB"
        }), 400

    # Save uploaded file
    task_id = uuid.uuid4().hex[:12]
    original_name = file.filename.rsplit(".", 1)[0]
    input_filename = f"{task_id}.{ext}"
    input_path = UPLOAD_DIR / input_filename
    file.save(str(input_path))

    # Determine output path
    output_filename = f"{original_name}_zh.{ext}"
    output_path = OUTPUT_DIR / f"{task_id}_{ext}" / output_filename
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # Initialize progress
    with _progress_lock:
        _progress[task_id] = {
            "progress": 0,
            "total": 100,
            "status": "starting",
            "output_name": output_filename,
            "output_path": str(output_path),
            "error": None,
        }

    # Run translation in background thread
    thread = threading.Thread(
        target=_run_translation,
        args=(task_id, ext, str(input_path), str(output_path), config),
        daemon=True,
    )
    thread.start()

    return jsonify({
        "task_id": task_id,
        "status": "started",
    })


@app.route("/progress/<task_id>")
def progress(task_id: str):
    """Poll translation progress."""
    with _progress_lock:
        data = _progress.get(task_id)
    if data is None:
        return jsonify({"error": "Task not found"}), 404
    return jsonify(data)


@app.route("/download/<task_id>")
def download(task_id: str):
    """Download translated file."""
    with _progress_lock:
        data = _progress.get(task_id)

    if data is None:
        return "Task not found", 404

    if data["status"] != "completed":
        return "Translation not complete yet", 400

    output_path = data["output_path"]
    if not os.path.exists(output_path):
        return "Output file not found", 404

    output_name = data["output_name"]
    ext = output_name.rsplit(".", 1)[-1].lower()
    content_type = CONTENT_TYPES.get(ext, "application/octet-stream")

    return send_file(
        output_path,
        mimetype=content_type,
        as_attachment=True,
        download_name=output_name,
    )


# ---------------------------------------------------------------------------
# Translation runner (background thread)
# ---------------------------------------------------------------------------


def _run_translation(task_id: str, ext: str, input_path: str,
                     output_path: str, config: dict):
    """Run translation in background, updating progress dict."""

    def update_progress(current: int, total: int):
        pct = int(current / max(total, 1) * 100)
        with _progress_lock:
            _progress[task_id]["progress"] = pct
            _progress[task_id]["total"] = 100
            _progress[task_id]["status"] = "translating"

    try:
        # Initialize translator
        with _progress_lock:
            _progress[task_id]["status"] = "initializing"

        translator = get_translator(config)

        # Get the appropriate parser
        parser = PARSERS.get(ext)
        if parser is None:
            raise ValueError(f"No parser for extension: .{ext}")

        # Run translation
        parser.translate_file(
            input_path=input_path,
            output_path=output_path,
            translator=translator,
            progress_callback=update_progress,
        )

        # Done
        with _progress_lock:
            _progress[task_id]["progress"] = 100
            _progress[task_id]["status"] = "completed"

    except Exception as e:
        with _progress_lock:
            _progress[task_id]["status"] = "error"
            _progress[task_id]["error"] = str(e)


# ---------------------------------------------------------------------------
# Cleanup (optional — remove old files)
# ---------------------------------------------------------------------------

@app.route("/health")
def health():
    """Health check endpoint."""
    return jsonify({"status": "ok", "time": datetime.now().isoformat()})


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    print("=" * 60)
    print("  Document Translation Tool")
    print("  English → Chinese | Format-preserving")
    print("=" * 60)
    print()
    print(f"  Open: http://127.0.0.1:5000")
    print(f"  Uploads: {UPLOAD_DIR}")
    print(f"  Outputs: {OUTPUT_DIR}")
    print()
    print("  Supported formats: PDF, DOCX, Markdown, TXT")
    print("  Default translator: Google Translate (free)")
    print("=" * 60)

    app.run(debug=True, host="0.0.0.0", port=5000)
