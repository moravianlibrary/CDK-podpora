import asyncio
import json
import re
import sqlite3
from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel

import settings
from app import storage
from app.auth import require_admin_token

LOCALES = ("cs", "en")
MAX_CONTENT_BYTES = 512 * 1024
MAX_STRING_LENGTH = 2000
MAX_BLOCK_LENGTH = 20000
MAX_TOPICS = 30
HISTORY_LIMIT = 100

STRING_KEY = re.compile(r"^[A-Za-z0-9_.-]{1,120}$")
BLOCK_KEY = re.compile(r"^[a-z0-9-]{1,80}\.md#[A-Za-z0-9_-]{1,60}$")
TOPIC_KEY = re.compile(r"^[a-z0-9-]{1,40}$")
ICON_NAME = re.compile(r"^[a-z-]{1,30}$")
INTERNAL_PATH = re.compile(r"^/[A-Za-z0-9/_.~%?=&-]{0,200}$")
EXTERNAL_URL = re.compile(r"^https://[^\s<>\"']{1,500}$")
FORBIDDEN_TOPIC_PREFIXES = ("/admin",)

EMPTY_CONTENT: Dict[str, Any] = {
    "strings": {locale: {} for locale in LOCALES},
    "blocks": {locale: {} for locale in LOCALES},
    "topics": None,
}

router = APIRouter()


def _bad(detail: str) -> HTTPException:
    return HTTPException(status_code=400, detail=detail)


def _validate_locale_map(
    value: Any, name: str, key_pattern: re.Pattern, max_length: int
) -> Dict[str, Dict[str, str]]:
    if value is None:
        value = {}
    if not isinstance(value, dict):
        raise _bad(f"{name} must be an object")
    unknown = set(value) - set(LOCALES)
    if unknown:
        raise _bad(f"{name}: unknown locale {sorted(unknown)[0]}")
    result: Dict[str, Dict[str, str]] = {}
    for locale in LOCALES:
        entries = value.get(locale) or {}
        if not isinstance(entries, dict):
            raise _bad(f"{name}.{locale} must be an object")
        cleaned: Dict[str, str] = {}
        for key, text in entries.items():
            if not isinstance(key, str) or not key_pattern.match(key):
                raise _bad(f"{name}.{locale}: invalid key {key!r}")
            if not isinstance(text, str):
                raise _bad(f"{name}.{locale}.{key} must be a string")
            if len(text) > max_length:
                raise _bad(f"{name}.{locale}.{key} is longer than {max_length} characters")
            cleaned[key] = text
        result[locale] = cleaned
    return result


def _validate_topics(value: Any) -> Optional[List[Dict[str, Any]]]:
    if value is None:
        return None
    if not isinstance(value, list):
        raise _bad("topics must be a list or null")
    if len(value) > MAX_TOPICS:
        raise _bad(f"at most {MAX_TOPICS} topics")
    seen = set()
    topics: List[Dict[str, Any]] = []
    for index, item in enumerate(value):
        if not isinstance(item, dict):
            raise _bad(f"topics[{index}] must be an object")
        key = item.get("key")
        icon = item.get("icon")
        to = item.get("to")
        hidden = item.get("hidden", False)
        if not isinstance(key, str) or not TOPIC_KEY.match(key):
            raise _bad(f"topics[{index}].key is invalid")
        if key in seen:
            raise _bad(f"topics: duplicate key {key}")
        seen.add(key)
        if not isinstance(icon, str) or not ICON_NAME.match(icon):
            raise _bad(f"topics[{index}].icon is invalid")
        if not isinstance(to, str) or not (INTERNAL_PATH.match(to) or EXTERNAL_URL.match(to)):
            raise _bad(f"topics[{index}].to must be a site path or an https:// link")
        if to.startswith(FORBIDDEN_TOPIC_PREFIXES) or to.startswith("//"):
            raise _bad(f"topics[{index}].to is not allowed")
        if not isinstance(hidden, bool):
            raise _bad(f"topics[{index}].hidden must be true or false")
        topics.append({"key": key, "icon": icon, "to": to, "hidden": hidden})
    return topics


def validate_content(data: Any) -> Dict[str, Any]:
    if not isinstance(data, dict):
        raise _bad("content must be an object")
    unknown = set(data) - {"strings", "blocks", "topics"}
    if unknown:
        raise _bad(f"unknown content field {sorted(unknown)[0]}")
    content = {
        "strings": _validate_locale_map(data.get("strings"), "strings", STRING_KEY, MAX_STRING_LENGTH),
        "blocks": _validate_locale_map(data.get("blocks"), "blocks", BLOCK_KEY, MAX_BLOCK_LENGTH),
        "topics": _validate_topics(data.get("topics")),
    }
    if len(json.dumps(content, ensure_ascii=False).encode("utf-8")) > MAX_CONTENT_BYTES:
        raise HTTPException(status_code=413, detail="Content is too large")
    return content


def _change_count(content: Dict[str, Any]) -> int:
    count = sum(len(content[kind][locale]) for kind in ("strings", "blocks") for locale in LOCALES)
    return count + (1 if content.get("topics") is not None else 0)


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(storage.DB_PATH, timeout=settings.DB_TIMEOUT_SECONDS, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_content_storage() -> None:
    conn = _connect()
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS content_versions (
                version INTEGER PRIMARY KEY AUTOINCREMENT,
                data_json TEXT NOT NULL,
                author TEXT NOT NULL DEFAULT '',
                note TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            )
            """
        )
    finally:
        conn.close()


def _load(row: Optional[sqlite3.Row]) -> Dict[str, Any]:
    if row is None:
        return {"version": 0, "data": EMPTY_CONTENT, "author": "", "created_at": None}
    return {
        "version": row["version"],
        "data": json.loads(row["data_json"]),
        "author": row["author"],
        "created_at": row["created_at"],
    }


def _current() -> Dict[str, Any]:
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT * FROM content_versions ORDER BY version DESC LIMIT 1"
        ).fetchone()
    finally:
        conn.close()
    return _load(row)


def _version(version: int) -> Optional[Dict[str, Any]]:
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT * FROM content_versions WHERE version = ?", (version,)
        ).fetchone()
    finally:
        conn.close()
    return _load(row) if row else None


def _history() -> List[Dict[str, Any]]:
    conn = _connect()
    try:
        rows = conn.execute(
            "SELECT * FROM content_versions ORDER BY version DESC LIMIT ?", (HISTORY_LIMIT,)
        ).fetchall()
    finally:
        conn.close()
    return [
        {
            "version": row["version"],
            "author": row["author"],
            "note": row["note"],
            "created_at": row["created_at"],
            "changes": _change_count(json.loads(row["data_json"])),
        }
        for row in rows
    ]


def _publish(base_version: int, content: Dict[str, Any], author: str, note: str) -> Dict[str, Any]:
    conn = _connect()
    try:
        conn.execute("BEGIN IMMEDIATE")
        latest = conn.execute("SELECT MAX(version) FROM content_versions").fetchone()[0] or 0
        if latest != base_version:
            conn.execute("ROLLBACK")
            raise HTTPException(
                status_code=409,
                detail=f"Content changed meanwhile (current version {latest})",
            )
        created_at = datetime.now(settings.LOCAL_TIMEZONE).isoformat(timespec="seconds")
        cursor = conn.execute(
            "INSERT INTO content_versions (data_json, author, note, created_at) VALUES (?, ?, ?, ?)",
            (json.dumps(content, ensure_ascii=False), author, note, created_at),
        )
        conn.execute("COMMIT")
        return {"version": cursor.lastrowid, "data": content, "author": author, "created_at": created_at}
    except HTTPException:
        raise
    except sqlite3.Error as exc:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise HTTPException(status_code=500, detail="Unable to save content") from exc
    finally:
        conn.close()


class PublishRequest(BaseModel):
    base_version: int
    data: Dict[str, Any]
    note: str = ""


@router.get("/content")
async def get_content(response: Response) -> Dict[str, Any]:
    response.headers["Cache-Control"] = "no-cache"
    current = await asyncio.to_thread(_current)
    return {"version": current["version"], "data": current["data"]}


@router.get("/admin/content/history")
async def content_history(_: str = Depends(require_admin_token)) -> Dict[str, Any]:
    return {"versions": await asyncio.to_thread(_history)}


@router.get("/admin/content/versions/{version}")
async def content_version(version: int, _: str = Depends(require_admin_token)) -> Dict[str, Any]:
    found = await asyncio.to_thread(_version, version)
    if not found:
        raise HTTPException(status_code=404, detail="Version not found")
    return found


@router.post("/admin/content")
async def publish_content(
    payload: PublishRequest, author: str = Depends(require_admin_token)
) -> Dict[str, Any]:
    content = validate_content(payload.data)
    note = payload.note.strip()[:200]
    saved = await asyncio.to_thread(_publish, payload.base_version, content, author, note)
    return {"version": saved["version"], "data": saved["data"]}
