import datetime
import json
import os
import threading
import uuid
from typing import Optional


def _now() -> str:
    return datetime.datetime.now().replace(microsecond=0).isoformat()


def _atomic_write(path: str, payload: dict) -> None:
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


class AdminMessageStore:
    def __init__(self, data_dir: str):
        os.makedirs(data_dir, exist_ok=True)
        self.path = os.path.join(data_dir, "admin_message.json")
        self._lock = threading.RLock()

    def get(self) -> Optional[dict]:
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                message = json.load(f)
        except (ValueError, OSError):
            return None
        return message if isinstance(message, dict) and message.get("message") else None

    def set(self, text: str) -> dict:
        message = {
            "id": str(uuid.uuid4()),
            "message": text.strip(),
            "timestamp": _now(),
        }
        with self._lock:
            _atomic_write(self.path, message)
        return message

    def clear(self) -> bool:
        with self._lock:
            if os.path.exists(self.path):
                os.remove(self.path)
                return True
        return False
