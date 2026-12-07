import asyncio
import json
import logging
import sqlite3
import uuid
from contextlib import closing
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

from fastapi import HTTPException

import settings
from app.constants import DEFAULT_STATUS, VALID_STATUSES

logger = logging.getLogger(__name__)

DB_PATH: Path = settings.DATA_DIR / "submissions.db"
SUBMISSIONS_FILE: Path = settings.DATA_DIR / "submissions.json"


def _journal_mode() -> str:
    mode = settings.SQLITE_JOURNAL_MODE
    return mode if mode in settings.SQLITE_JOURNAL_MODES else "DELETE"


def connect(**kwargs: Any) -> sqlite3.Connection:
    mode = _journal_mode()
    conn = sqlite3.connect(DB_PATH, timeout=settings.DB_TIMEOUT_SECONDS, **kwargs)
    conn.row_factory = sqlite3.Row
    try:
        effective = conn.execute(f"PRAGMA journal_mode={mode}").fetchone()[0]
    except sqlite3.OperationalError:
        effective = conn.execute("PRAGMA journal_mode").fetchone()[0]
    conn.execute(f"PRAGMA synchronous={'NORMAL' if effective.upper() == 'WAL' else 'FULL'}")
    return conn


def _check_journal_mode() -> None:
    with closing(connect()) as conn:
        effective = conn.execute("PRAGMA journal_mode").fetchone()[0]
    if effective.upper() != _journal_mode():
        logger.warning(
            "SQLite journal mode is %s, expected %s (is another process holding the database open?)",
            effective.upper(),
            _journal_mode(),
        )


def _init_db() -> None:
    with closing(connect()) as conn, conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS submissions (
                submission_id TEXT PRIMARY KEY,
                form TEXT NOT NULL,
                submitted_at TEXT NOT NULL,
                data_json TEXT NOT NULL,
                status TEXT NOT NULL,
                resolved_at TEXT,
                resolver TEXT,
                resolution_method TEXT
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_submissions_status ON submissions(status)"
        )


def _normalize_submission(record: Dict[str, Any]) -> Dict[str, Any]:
    normalized = dict(record)
    if not normalized.get("submission_id"):
        normalized["submission_id"] = uuid.uuid4().hex
    if not normalized.get("form"):
        normalized["form"] = "unknown-form"
    if not normalized.get("submitted_at"):
        normalized["submitted_at"] = datetime.now(settings.LOCAL_TIMEZONE).isoformat()
    status = normalized.get("status")
    if status not in VALID_STATUSES:
        normalized["status"] = DEFAULT_STATUS
    normalized.setdefault("resolved_at", None)
    normalized.setdefault("resolver", None)
    normalized.setdefault("resolution_method", None)
    data = normalized.get("data")
    normalized["data"] = data if isinstance(data, dict) else {}
    return normalized


def _serialize_submission(record: Dict[str, Any]) -> tuple:
    normalized = _normalize_submission(record)
    data_json = json.dumps(normalized["data"], ensure_ascii=False)
    return (
        normalized["submission_id"],
        normalized["form"],
        normalized["submitted_at"],
        data_json,
        normalized["status"],
        normalized.get("resolved_at"),
        normalized.get("resolver"),
        normalized.get("resolution_method"),
    )


def _row_to_submission(row: sqlite3.Row) -> Dict[str, Any]:
    try:
        data = json.loads(row["data_json"]) if row["data_json"] else {}
    except json.JSONDecodeError:
        data = {}
    return {
        "submission_id": row["submission_id"],
        "form": row["form"],
        "submitted_at": row["submitted_at"],
        "data": data,
        "status": row["status"],
        "resolved_at": row["resolved_at"],
        "resolver": row["resolver"],
        "resolution_method": row["resolution_method"],
    }


def _load_submissions_from_json() -> List[Dict[str, Any]]:
    submissions: List[Dict[str, Any]] = []
    if not SUBMISSIONS_FILE.exists():
        return submissions

    try:
        with SUBMISSIONS_FILE.open("r", encoding="utf-8") as fp:
            loaded = json.load(fp)
        if isinstance(loaded, list):
            submissions = loaded
        else:
            logger.warning("Submissions file is not a list; skipping migration")
    except json.JSONDecodeError:
        logger.exception("Submissions file is corrupted; skipping migration")
    except OSError:
        logger.exception("Failed to read submissions store for migration")

    normalized: List[Dict[str, Any]] = []
    for item in submissions:
        if not isinstance(item, dict):
            continue
        normalized.append(_normalize_submission(item))

    return normalized


def _seed_db_from_json() -> None:
    if not SUBMISSIONS_FILE.exists():
        return

    with closing(connect()) as conn, conn:
        current_count = conn.execute("SELECT COUNT(1) FROM submissions").fetchone()[0]
        if current_count:
            return

        submissions = _load_submissions_from_json()
        if not submissions:
            return

        rows = [_serialize_submission(item) for item in submissions]
        conn.executemany(
            """
            INSERT OR IGNORE INTO submissions (
                submission_id,
                form,
                submitted_at,
                data_json,
                status,
                resolved_at,
                resolver,
                resolution_method
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )


def initialize_storage() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    _check_journal_mode()
    _init_db()
    if settings.MIGRATE_SUBMISSIONS_JSON:
        _seed_db_from_json()


def _fetch_submissions(status: str | None) -> List[Dict[str, Any]]:
    with closing(connect()) as conn, conn:
        base_query = (
            "SELECT submission_id, form, submitted_at, data_json, status, resolved_at, "
            "resolver, resolution_method FROM submissions"
        )
        params: tuple = ()
        if status:
            base_query += " WHERE status = ?"
            params = (status,)
        base_query += " ORDER BY submitted_at ASC"
        rows = conn.execute(base_query, params).fetchall()

    return [_row_to_submission(row) for row in rows]


def _insert_submission(record: Dict[str, Any]) -> None:
    row = _serialize_submission(record)
    try:
        with closing(connect()) as conn, conn:
            conn.execute(
                """
                INSERT INTO submissions (
                    submission_id,
                    form,
                    submitted_at,
                    data_json,
                    status,
                    resolved_at,
                    resolver,
                    resolution_method
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                row,
            )
    except sqlite3.Error as exc:
        logger.exception("Failed to persist submission")
        raise HTTPException(status_code=500, detail="Unable to persist submission") from exc


def _ping() -> None:
    with closing(connect()) as conn:
        conn.execute("SELECT 1 FROM submissions LIMIT 1").fetchone()


async def ping() -> None:
    await asyncio.to_thread(_ping)


def _submission_exists(submission_id: str) -> bool:
    if not submission_id:
        return False
    with closing(connect()) as conn, conn:
        row = conn.execute(
            "SELECT 1 FROM submissions WHERE submission_id = ?",
            (submission_id,),
        ).fetchone()
    return row is not None


def _update_submission_status(
    submission_id: str,
    desired_status: str,
    resolved_at: str | None,
    resolver: str | None,
    resolution_method: str | None,
) -> bool:
    try:
        with closing(connect()) as conn, conn:
            cursor = conn.execute(
                """
                UPDATE submissions
                SET status = ?, resolved_at = ?, resolver = ?, resolution_method = ?
                WHERE submission_id = ?
                """,
                (desired_status, resolved_at, resolver, resolution_method, submission_id),
            )
            return cursor.rowcount > 0
    except sqlite3.Error as exc:
        logger.exception("Failed to update submission status")
        raise HTTPException(status_code=500, detail="Unable to update submission") from exc


async def read_submissions(status: str | None = None) -> List[Dict[str, Any]]:
    return await asyncio.to_thread(_fetch_submissions, status)


async def store_submission(record: Dict[str, Any]) -> None:
    await asyncio.to_thread(_insert_submission, record)


async def submission_exists(submission_id: str) -> bool:
    return await asyncio.to_thread(_submission_exists, submission_id)


async def update_submission_status(
    submission_id: str,
    desired_status: str,
    resolved_at: str | None,
    resolver: str | None,
    resolution_method: str | None,
) -> bool:
    return await asyncio.to_thread(
        _update_submission_status,
        submission_id,
        desired_status,
        resolved_at,
        resolver,
        resolution_method,
    )
