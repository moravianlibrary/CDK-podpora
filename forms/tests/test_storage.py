import asyncio
import logging
import shutil
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

import settings
from app import content, storage


def journal_mode() -> str:
    with closing(sqlite3.connect(storage.DB_PATH)) as conn:
        return conn.execute("PRAGMA journal_mode").fetchone()[0]


def sidecar(suffix: str) -> Path:
    return Path(f"{storage.DB_PATH}{suffix}")


def record(submission_id: str) -> dict:
    return {"submission_id": submission_id, "form": "technical-error", "data": {"note": "x"}}


@pytest.mark.parametrize(
    "raw, expected",
    [
        (None, "DELETE"),
        ("", "DELETE"),
        ("  ", "DELETE"),
        ("truncate", "DELETE"),
        ("delete", "DELETE"),
        ("wal", "WAL"),
        (" WAL ", "WAL"),
    ],
)
def test_journal_mode_setting_parsing(monkeypatch, raw, expected):
    if raw is None:
        monkeypatch.delenv("SQLITE_JOURNAL_MODE", raising=False)
    else:
        monkeypatch.setenv("SQLITE_JOURNAL_MODE", raw)
    assert settings._env_choice("SQLITE_JOURNAL_MODE", "DELETE", settings.SQLITE_JOURNAL_MODES) == expected


def test_default_is_delete():
    assert settings.SQLITE_JOURNAL_MODE == "DELETE"
    storage.initialize_storage()
    assert journal_mode() == "delete"
    assert not sidecar("-wal").exists()


def test_delete_mode_uses_full_synchronous():
    with closing(storage.connect()) as conn:
        assert conn.execute("PRAGMA synchronous").fetchone()[0] == 2


def test_wal_mode_when_configured(monkeypatch):
    monkeypatch.setattr(settings, "SQLITE_JOURNAL_MODE", "WAL")
    storage.initialize_storage()
    assert journal_mode() == "wal"
    with closing(storage.connect()) as conn:
        assert conn.execute("PRAGMA synchronous").fetchone()[0] == 1


def test_unknown_mode_falls_back_to_delete(monkeypatch):
    monkeypatch.setattr(settings, "SQLITE_JOURNAL_MODE", "x; DROP TABLE submissions")
    storage.initialize_storage()
    assert journal_mode() == "delete"


def test_existing_wal_database_is_switched_to_delete(monkeypatch):
    monkeypatch.setattr(settings, "SQLITE_JOURNAL_MODE", "WAL")
    storage.initialize_storage()
    asyncio.run(storage.store_submission(record("kept")))
    assert journal_mode() == "wal"

    monkeypatch.setattr(settings, "SQLITE_JOURNAL_MODE", "DELETE")
    storage.initialize_storage()

    assert journal_mode() == "delete"
    assert not sidecar("-wal").exists()
    assert not sidecar("-shm").exists()
    stored = asyncio.run(storage.read_submissions())
    assert [item["submission_id"] for item in stored] == ["kept"]


def test_wal_left_by_a_killed_process_is_merged_on_switch(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "SQLITE_JOURNAL_MODE", "WAL")
    storage.initialize_storage()
    holder = sqlite3.connect(storage.DB_PATH)
    try:
        holder.execute("SELECT COUNT(1) FROM submissions").fetchone()
        asyncio.run(storage.store_submission(record("in-wal")))
        assert sidecar("-wal").stat().st_size > 0
        shutil.copy(storage.DB_PATH, tmp_path / "crashed.db")
        shutil.copy(sidecar("-wal"), tmp_path / "crashed.db-wal")
    finally:
        holder.close()
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "crashed.db")

    monkeypatch.setattr(settings, "SQLITE_JOURNAL_MODE", "DELETE")
    storage.initialize_storage()

    assert journal_mode() == "delete"
    assert not sidecar("-wal").exists()
    assert not sidecar("-shm").exists()
    assert asyncio.run(storage.submission_exists("in-wal"))


def test_warns_when_switch_is_blocked(monkeypatch, caplog):
    monkeypatch.setattr(settings, "SQLITE_JOURNAL_MODE", "WAL")
    storage.initialize_storage()
    monkeypatch.setattr(settings, "SQLITE_JOURNAL_MODE", "DELETE")
    monkeypatch.setattr(settings, "DB_TIMEOUT_SECONDS", 0.1)

    holder = sqlite3.connect(storage.DB_PATH)
    try:
        holder.execute("SELECT COUNT(1) FROM submissions").fetchone()
        with caplog.at_level(logging.WARNING, logger=storage.logger.name):
            storage.initialize_storage()
            asyncio.run(storage.store_submission(record("still-works")))
    finally:
        holder.close()

    assert "journal mode is WAL, expected DELETE" in caplog.text
    assert asyncio.run(storage.submission_exists("still-works"))
    assert journal_mode() == "delete"


def test_content_uses_the_shared_connection(monkeypatch):
    storage.initialize_storage()
    content.init_content_storage()
    content._publish(0, content.EMPTY_CONTENT, "Kurátor Test", "")
    assert journal_mode() == "delete"
    assert not sidecar("-wal").exists()

    monkeypatch.setattr(settings, "SQLITE_JOURNAL_MODE", "WAL")
    content._current()
    assert journal_mode() == "wal"
