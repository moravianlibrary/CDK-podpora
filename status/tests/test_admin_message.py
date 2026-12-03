import json

from app.admin_message import AdminMessageStore


def test_admin_message_lifecycle(tmp_path):
    store = AdminMessageStore(str(tmp_path))

    assert store.get() is None
    message = store.set("  Probíhá údržba  ")

    assert message["message"] == "Probíhá údržba"
    assert store.get() == message
    assert store.clear() is True
    assert store.get() is None
    assert store.clear() is False


def test_existing_admin_message_file_remains_readable(tmp_path):
    existing = {
        "id": "legacy-id",
        "message": "Dříve uložené sdělení",
        "timestamp": "2026-09-24T12:00:00",
    }
    (tmp_path / "admin_message.json").write_text(
        json.dumps(existing, ensure_ascii=False), encoding="utf-8"
    )

    assert AdminMessageStore(str(tmp_path)).get() == existing
