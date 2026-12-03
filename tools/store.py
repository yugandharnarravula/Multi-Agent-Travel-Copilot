"""SQLite persistence for runs and user feedback.

Every served plan is persisted (request + final payload + trace id) so a bad
itinerary can be replayed (``python -m tools.replay <trace_id>``), and feedback
is stored against the trace id so low-rated runs can become eval scenarios
(``evaluation/from_feedback.py``).
"""

from __future__ import annotations

import json
import os
import sqlite3
import time
from pathlib import Path
from typing import Any

DB_PATH = Path(os.getenv("ATLAS_DB", "atlas.sqlite3"))

_SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    trace_id TEXT,
    request_id TEXT,
    ts REAL,
    question TEXT,
    duration_days INTEGER,
    request_json TEXT,
    payload_json TEXT
);
CREATE TABLE IF NOT EXISTS feedback (
    trace_id TEXT,
    ts REAL,
    rating INTEGER,
    comment TEXT,
    issue_type TEXT
);
CREATE INDEX IF NOT EXISTS idx_runs_trace ON runs(trace_id);
CREATE INDEX IF NOT EXISTS idx_feedback_trace ON feedback(trace_id);
"""


def _conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with _conn() as conn:
        conn.executescript(_SCHEMA)


def save_run(trace_id: str, request_id: str, request: dict[str, Any], payload: dict[str, Any]) -> None:
    init_db()
    with _conn() as conn:
        conn.execute(
            "INSERT INTO runs (trace_id, request_id, ts, question, duration_days, request_json, payload_json)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                trace_id,
                request_id,
                time.time(),
                request.get("question", ""),
                int(request.get("duration_days", 0) or 0),
                json.dumps(request),
                json.dumps(payload),
            ),
        )


def get_run(trace_id: str) -> dict[str, Any] | None:
    init_db()
    with _conn() as conn:
        row = conn.execute("SELECT * FROM runs WHERE trace_id = ? ORDER BY ts DESC LIMIT 1", (trace_id,)).fetchone()
    if not row:
        return None
    return {
        "trace_id": row["trace_id"],
        "request_id": row["request_id"],
        "ts": row["ts"],
        "request": json.loads(row["request_json"]),
        "payload": json.loads(row["payload_json"]),
    }


def save_feedback(trace_id: str, rating: int, comment: str = "", issue_type: str = "") -> None:
    init_db()
    with _conn() as conn:
        conn.execute(
            "INSERT INTO feedback (trace_id, ts, rating, comment, issue_type) VALUES (?, ?, ?, ?, ?)",
            (trace_id, time.time(), rating, comment, issue_type),
        )


def bad_runs(max_rating: int = 0) -> list[dict[str, Any]]:
    """Runs with feedback rating <= max_rating (thumbs-down), joined to the run."""
    init_db()
    with _conn() as conn:
        rows = conn.execute(
            "SELECT r.trace_id, r.request_json, r.payload_json, f.rating, f.comment, f.issue_type "
            "FROM feedback f JOIN runs r ON r.trace_id = f.trace_id WHERE f.rating <= ?",
            (max_rating,),
        ).fetchall()
    return [
        {
            "trace_id": r["trace_id"],
            "request": json.loads(r["request_json"]),
            "payload": json.loads(r["payload_json"]),
            "rating": r["rating"],
            "comment": r["comment"],
            "issue_type": r["issue_type"],
        }
        for r in rows
    ]
