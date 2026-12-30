from __future__ import annotations

import os
from collections.abc import Callable, Iterable
from io import BytesIO
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode

from dotenv import load_dotenv
from flask import Flask, jsonify, request, send_file, send_from_directory

from database import (
    create_project,
    delete_project,
    get_project,
    init_db,
    list_projects,
    update_project,
)
from services.ai_service import (
    MAX_REQUEST_CHARS,
    SAMPLE_REQUESTS,
    analyze_client_request,
    get_gemini_api_key,
    get_gemini_model,
)

load_dotenv(override=False)

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

app = Flask(__name__, static_folder=str(STATIC_DIR), static_url_path="/static")
init_db()


class VercelPathMiddleware:
    def __init__(self, application: Callable[..., Iterable[bytes]]) -> None:
        self.application = application

    def __call__(
        self,
        environ: dict[str, Any],
        start_response: Callable[..., Any],
    ) -> Iterable[bytes]:
        if environ.get("PATH_INFO") == "/api/index":
            query_items = parse_qsl(environ.get("QUERY_STRING", ""), keep_blank_values=True)
            original_path = None
            remaining_query_items = []
            for key, value in query_items:
                if key == "__vercel_path" and original_path is None:
                    original_path = value
                else:
                    remaining_query_items.append((key, value))

            if original_path is not None:
                environ["PATH_INFO"] = original_path
                environ["QUERY_STRING"] = urlencode(remaining_query_items)

        return self.application(environ, start_response)


app.wsgi_app = VercelPathMiddleware(app.wsgi_app)


def _pdf_text(value: Any) -> str:
    text = str(value or "").strip()
    return text.encode("cp1252", "replace").decode("cp1252")


def _wrap_pdf_text(text: str, max_chars: int) -> list[str]:
    words = text.split()
    if not words:
        return [""]

    lines: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if len(candidate) <= max_chars:
            current = candidate
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def _escape_pdf_text(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def build_brief_pdf(brief: dict[str, Any]) -> bytes:
    title = _pdf_text(brief.get("project_title") or "Untitled Project")
    overview = _pdf_text(brief.get("project_overview") or "To be confirmed")
    confirmed = [str(item).strip() for item in (brief.get("confirmed_requirements") or []) if str(item).strip()]
    pending = [str(item).strip() for item in (brief.get("pending_decisions") or []) if str(item).strip()]
    technical = _pdf_text(brief.get("technical_constraints") or "To be confirmed")
    timeline = _pdf_text(brief.get("timeline") or "To be confirmed")
    responsibilities = _pdf_text(brief.get("responsibilities") or "To be confirmed")

    content_lines: list[tuple[str, str, bool]] = []
    content_lines.append((title, "title", False))

    sections = [
        ("Project Overview", overview),
        ("Confirmed Requirements", "\n".join(f"- {item}" for item in confirmed) or "None specified."),
        ("Technical Constraints", technical),
        ("Timeline", timeline),
        ("Responsibilities", responsibilities),
        ("Pending Decisions", "\n".join(f"- {item}" for item in pending) or "None specified."),
    ]
    for heading, text in sections:
        content_lines.append((heading, "heading", False))
        for line in text.split("\n"):
            content_lines.append((line, "body", line.startswith("- ")))

    page_width = 595
    page_height = 842
    margin = 50
    y_start = 790
    line_height = 16
    lines_per_page = 42

    page_streams: list[bytes] = []
    current_stream: list[str] = []
    y = y_start

    for text, style, _bullet in content_lines:
        max_chars = 76 if style != "title" else 55
        wrapped = _wrap_pdf_text(text, max_chars)
        for index, line in enumerate(wrapped):
            if y < margin or len(current_stream) >= lines_per_page:
                page_streams.append("\n".join(current_stream).encode("cp1252", "replace"))
                current_stream = []
                y = y_start
            if style == "title":
                current_stream.append("BT")
                current_stream.append("/F1 22 Tf")
                current_stream.append(f"1 0 0 1 {margin} {y} Tm")
                current_stream.append(f"({_escape_pdf_text(line)}) Tj")
                current_stream.append("ET")
                y -= 34
            elif style == "heading":
                current_stream.append("BT")
                current_stream.append("/F1 12 Tf")
                current_stream.append(f"1 0 0 1 {margin} {y} Tm")
                current_stream.append(f"({_escape_pdf_text(line)}) Tj")
                current_stream.append("ET")
                y -= 24
            else:
                prefix = "  " if index == 0 and line.startswith("- ") else ""
                body = prefix + line
                current_stream.append("BT")
                current_stream.append("/F1 10 Tf")
                current_stream.append(f"1 0 0 1 {margin} {y} Tm")
                current_stream.append(f"({_escape_pdf_text(body)}) Tj")
                current_stream.append("ET")
                y -= line_height

    if current_stream:
        page_streams.append("\n".join(current_stream).encode("cp1252", "replace"))

    if not page_streams:
        page_streams = [b""]

    objects: list[bytes] = []
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    kids = " ".join(str(4 + i * 2) + " 0 R" for i in range(len(page_streams)))
    objects.append(f"<< /Type /Pages /Kids [{kids}] /Count {len(page_streams)} >>".encode("ascii"))
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")

    for index, stream in enumerate(page_streams):
        content_ref = 5 + index * 2
        page_obj = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {page_width} {page_height}] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {content_ref} 0 R >>"
        )
        objects.append(page_obj.encode("ascii"))
        objects.append(
            f"<< /Length {len(stream)} >>\nstream\n".encode("ascii")
            + stream
            + b"\nendstream"
        )

    output = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for number, obj in enumerate(objects, start=1):
        offsets.append(len(output))
        output.extend(f"{number} 0 obj\n".encode("ascii"))
        output.extend(obj)
        output.extend(b"\nendobj\n")

    xref_offset = len(output)
    output.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    output.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        output.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    output.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref_offset}\n%%EOF\n".encode("ascii")
    )
    return bytes(output)


@app.route("/")
def serve_index() -> Any:
    return send_from_directory(str(STATIC_DIR), "index.html")


@app.route("/health", methods=["GET"])
def health() -> Any:
    has_key = bool(get_gemini_api_key())
    return jsonify(
        {
            "status": "ok",
            "service": "briefready",
            "gemini_configured": has_key,
            "mode": "gemini" if has_key else "demo",
            "model": get_gemini_model() if has_key else "demo-rule-engine",
        }
    )


@app.route("/api/status", methods=["GET"])
def api_status() -> Any:
    has_key = bool(get_gemini_api_key())
    return jsonify(
        {
            "status": "ok",
            "gemini_configured": has_key,
            "mode": "gemini" if has_key else "demo",
            "model": get_gemini_model() if has_key else "demo-rule-engine",
        }
    )


@app.route("/api/samples", methods=["GET"])
def api_samples() -> Any:
    return jsonify({"samples": SAMPLE_REQUESTS})


@app.route("/api/projects/<int:project_id>/pdf", methods=["POST"])
def api_export_project_pdf(project_id: int) -> Any:
    project = get_project(project_id)
    if not project:
        return jsonify({"error": "Project not found."}), 404

    data = request.get_json(silent=True) or {}
    brief = data.get("brief")
    if not isinstance(brief, dict):
        brief = project["brief"]

    pdf_bytes = build_brief_pdf(brief)
    title = str(brief.get("project_title") or project["title"] or "BriefReady Project")
    safe_title = "".join(
        char if char.isalnum() or char in (" ", "-", "_") else "-"
        for char in title
    ).strip()
    safe_title = safe_title or "BriefReady Project"

    return send_file(
        BytesIO(pdf_bytes),
        mimetype="application/pdf",
        as_attachment=True,
        download_name=f"{safe_title}.pdf",
    )


@app.route("/api/analyze", methods=["POST"])
def api_analyze() -> Any:
    data = request.get_json(silent=True) or {}
    title = str(data.get("title") or "").strip() or "Untitled Project"
    client_request = str(data.get("client_request") or "").strip()
    save_to_history = bool(data.get("save", True))

    if not client_request:
        return jsonify({"error": "Client request text cannot be empty."}), 400
    if len(client_request) > MAX_REQUEST_CHARS:
        return jsonify(
            {"error": f"Client request exceeds {MAX_REQUEST_CHARS} characters."}
        ), 400

    result = analyze_client_request(title, client_request)

    saved_project = None
    if save_to_history:
        saved_project = create_project(
            title=title,
            client_request=client_request,
            analysis=result["analysis"],
            brief=result["brief"],
            questions=result["questions"],
            deliverables=result["deliverables"],
            mode=result.get("mode", "demo"),
        )

    return jsonify(
        {
            "project": saved_project,
            "analysis": result["analysis"],
            "brief": result["brief"],
            "questions": result["questions"],
            "deliverables": result["deliverables"],
            "mode": result.get("mode", "demo"),
            "model": result.get("model", "demo-rule-engine"),
            "banner_message": result.get("banner_message"),
        }
    )


@app.route("/api/projects", methods=["GET"])
def api_list_projects() -> Any:
    search = request.args.get("search", "")
    status = request.args.get("status", "")
    projects = list_projects(search=search, status=status)
    return jsonify({"projects": projects})


@app.route("/api/projects/<int:project_id>", methods=["GET"])
def api_get_project(project_id: int) -> Any:
    project = get_project(project_id)
    if not project:
        return jsonify({"error": "Project not found."}), 404
    return jsonify({"project": project})


@app.route("/api/projects/<int:project_id>", methods=["PUT"])
def api_update_project(project_id: int) -> Any:
    data = request.get_json(silent=True) or {}
    updated = update_project(project_id, data)
    if not updated:
        return jsonify({"error": "Project not found."}), 404
    return jsonify({"project": updated})


@app.route("/api/projects/<int:project_id>", methods=["DELETE"])
def api_delete_project(project_id: int) -> Any:
    ok = delete_project(project_id)
    if not ok:
        return jsonify({"error": "Project not found."}), 404
    return jsonify({"deleted": True, "id": project_id})


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
