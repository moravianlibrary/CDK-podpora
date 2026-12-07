import os
from pathlib import Path
from zoneinfo import ZoneInfo


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


def _env_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None or not value.strip():
        return default
    return value.strip().lower() in {"1", "true", "yes"}


def _env_choice(name: str, default: str, allowed: frozenset[str]) -> str:
    value = (os.getenv(name) or "").strip().upper()
    return value if value in allowed else default


def _env_set(name: str, default: str = "") -> frozenset[str]:
    return frozenset(part.strip() for part in os.getenv(name, default).split(",") if part.strip())


LOCAL_TIMEZONE = ZoneInfo("Europe/Prague")

DATA_DIR = Path(os.getenv("DATA_DIR") or Path(__file__).resolve().parent / "submissions")
DB_TIMEOUT_SECONDS = _env_float("DB_TIMEOUT_SECONDS", 30.0)
SQLITE_JOURNAL_MODES = frozenset({"DELETE", "WAL"})
SQLITE_JOURNAL_MODE = _env_choice("SQLITE_JOURNAL_MODE", "DELETE", SQLITE_JOURNAL_MODES)
MIGRATE_SUBMISSIONS_JSON = _env_bool("MIGRATE_SUBMISSIONS_JSON", True)

KRAMERIUS_API_URL = os.getenv("KRAMERIUS_API_URL", "").strip().rstrip("/")
KRAMERIUS_ADMIN_ROLES = _env_set("KRAMERIUS_ADMIN_ROLES", "kramerius_admin,k4_admins")
KRAMERIUS_AUTH_CACHE_SECONDS = _env_float("KRAMERIUS_AUTH_CACHE_SECONDS", 60.0)

TRUSTED_PROXY_HOPS = max(0, _env_int("TRUSTED_PROXY_HOPS", 1))

CORS_ALLOW_ORIGINS = sorted(_env_set("CORS_ALLOW_ORIGINS"))

SUBMIT_RATE_LIMIT_MAX_REQUESTS = _env_int("SUBMIT_RATE_LIMIT_MAX_REQUESTS", 20)
SUBMIT_RATE_LIMIT_WINDOW_SECONDS = _env_int("SUBMIT_RATE_LIMIT_WINDOW_SECONDS", 300)

MAX_SUBMISSION_BYTES = _env_int("MAX_SUBMISSION_BYTES", 65536)
MAX_SUBMISSION_FIELDS = _env_int("MAX_SUBMISSION_FIELDS", 50)
MAX_SUBMISSION_LIST_ITEMS = _env_int("MAX_SUBMISSION_LIST_ITEMS", 30)
MAX_SUBMISSION_STRING_LENGTH = _env_int("MAX_SUBMISSION_STRING_LENGTH", 2000)

SLACK_WEBHOOK_URL = os.getenv("SLACK_WEBHOOK_URL", "").strip() or None
