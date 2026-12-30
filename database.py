from __future__ import annotations

import json
import sqlite3
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

if os.environ.get("VERCEL"):
    DB_PATH = Path("/tmp/briefready.db")
else:
    DB_PATH = Path(__file__).resolve().parent / "briefready.db"


def get_connection(db_path: Path | str = DB_PATH) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db(db_path: Path | str = DB_PATH) -> None:
    with get_connection(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS projects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                client_request TEXT NOT NULL,
                analysis_json TEXT NOT NULL,
                brief_json TEXT NOT NULL,
                questions_json TEXT NOT NULL,
                deliverables_json TEXT NOT NULL,
                mode TEXT NOT NULL DEFAULT 'demo',
                status TEXT NOT NULL DEFAULT 'Analysed',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.commit()


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "title": row["title"],
        "client_request": row["client_request"],
        "analysis": json.loads(row["analysis_json"]),
        "brief": json.loads(row["brief_json"]),
        "questions": json.loads(row["questions_json"]),
        "deliverables": json.loads(row["deliverables_json"]),
        "mode": row["mode"],
        "status": row["status"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def create_project(
    title: str,
    client_request: str,
    analysis: dict[str, Any],
    brief: dict[str, Any],
    questions: list[dict[str, Any]],
    deliverables: list[dict[str, Any]],
    mode: str = "demo",
    db_path: Path | str = DB_PATH,
) -> dict[str, Any]:
    now = _now_iso()
    with get_connection(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO projects (
                title, client_request, analysis_json, brief_json,
                questions_json, deliverables_json, mode, status, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                title.strip(),
                client_request.strip(),
                json.dumps(analysis),
                json.dumps(brief),
                json.dumps(questions),
                json.dumps(deliverables),
                mode,
                "Analysed",
                now,
                now,
            ),
        )
        conn.commit()
        project_id = cur.lastrowid
    return get_project(project_id, db_path=db_path)  # type: ignore[return-value]


def list_projects(
    search: str = "",
    status: str = "",
    db_path: Path | str = DB_PATH,
) -> list[dict[str, Any]]:
    query = "SELECT * FROM projects WHERE 1=1"
    params: list[Any] = []
    if search.strip():
        query += " AND (LOWER(title) LIKE ? OR LOWER(client_request) LIKE ?)"
        pattern = f"%{search.strip().lower()}%"
        params.extend([pattern, pattern])
    if status.strip() and status.strip().lower() != "all":
        query += " AND LOWER(status) = ?"
        params.append(status.strip().lower())
    query += " ORDER BY updated_at DESC, id DESC"

    with get_connection(db_path) as conn:
        rows = conn.execute(query, params).fetchall()
    return [_row_to_dict(r) for r in rows]


def get_project(project_id: int, db_path: Path | str = DB_PATH) -> Optional[dict[str, Any]]:
    with get_connection(db_path) as conn:
        row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    return _row_to_dict(row) if row else None


def update_project(
    project_id: int,
    updates: dict[str, Any],
    db_path: Path | str = DB_PATH,
) -> Optional[dict[str, Any]]:
    existing = get_project(project_id, db_path=db_path)
    if not existing:
        return None

    title = updates.get("title", existing["title"])
    brief = updates.get("brief", existing["brief"])
    questions = updates.get("questions", existing["questions"])
    deliverables = updates.get("deliverables", existing["deliverables"])
    status = updates.get("status", existing["status"])

    with get_connection(db_path) as conn:
        conn.execute(
            """
            UPDATE projects
            SET title = ?, brief_json = ?, questions_json = ?, deliverables_json = ?,
                status = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                str(title).strip(),
                json.dumps(brief),
                json.dumps(questions),
                json.dumps(deliverables),
                str(status).strip(),
                _now_iso(),
                project_id,
            ),
        )
        conn.commit()
    return get_project(project_id, db_path=db_path)


def delete_project(project_id: int, db_path: Path | str = DB_PATH) -> bool:
    with get_connection(db_path) as conn:
        cur = conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))
        conn.commit()
        return cur.rowcount > 0
