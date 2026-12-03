import os
from ipaddress import ip_address, ip_network


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


DATA_DIR = os.getenv("DATA_DIR", "data")
BASELINE_DIR = os.path.join(DATA_DIR, "baselines")
LIBRARIES_CONFIG_PATH = os.getenv(
    "LIBRARIES_CONFIG_PATH",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "config", "libraries.json"),
)

ALLOW_ORIGINS = [
    o.strip()
    for o in os.getenv(
        "ALLOW_ORIGINS",
        "http://127.0.0.1:5173,http://localhost:5173",
    ).split(",")
    if o.strip()
]

_WHITELIST_RAW = [
    ip.strip() for ip in os.getenv("WHITELISTED_IPS", "127.0.0.1").split(",") if ip.strip()
]
WHITELISTED_IPS = [ip_address(ip) for ip in _WHITELIST_RAW if "/" not in ip]
WHITELISTED_NETS = [ip_network(ip) for ip in _WHITELIST_RAW if "/" in ip]
ADMIN_TOKEN = os.getenv("ADMIN_TOKEN") or None
TRUSTED_PROXY_HOPS = _env_int("TRUSTED_PROXY_HOPS", 0)
KRAMERIUS_API_URL = os.getenv("KRAMERIUS_API_URL", "").strip().rstrip("/") or None
KRAMERIUS_ADMIN_ROLES = frozenset(
    role.strip()
    for role in os.getenv("KRAMERIUS_ADMIN_ROLES", "kramerius_admin,k4_admins").split(",")
    if role.strip()
)
KRAMERIUS_AUTH_CACHE_SEC = _env_float("KRAMERIUS_AUTH_CACHE_SEC", 60.0)

PROBE_USER_AGENT = os.getenv(
    "PROBE_USER_AGENT",
    "CDK-Monitor/1.0 (Ceska digitalni knihovna - availability monitoring; "
    "+https://ceskadigitalniknihovna.cz/podpora/stav; info@ceskadigitalniknihovna.cz)",
)
PROBE_FROM = os.getenv("PROBE_FROM", "info@ceskadigitalniknihovna.cz")

FAST_TICK_SEC = _env_float("FAST_TICK_SEC", 10.0)
FAST_TICK_BUDGET_SEC = _env_float("FAST_TICK_BUDGET_SEC", 9.0)
FAST_MAX_CONCURRENCY = _env_int("FAST_MAX_CONCURRENCY", 12)
PROBE_CONNECT_TIMEOUT = _env_float("PROBE_CONNECT_TIMEOUT", 3.0)
PROBE_READ_TIMEOUT = _env_float("PROBE_READ_TIMEOUT", 8.0)
SEARCH_PROBE_INTERVAL_SEC = _env_float("SEARCH_PROBE_INTERVAL_SEC", 60.0)
INDEX_FACET_INTERVAL_SEC = _env_float("INDEX_FACET_INTERVAL_SEC", 300.0)
INDEX_FACET_RETRY_SEC = _env_float("INDEX_FACET_RETRY_SEC", 60.0)
SEARCH_PROBE_TIMEOUT_SEC = _env_float("SEARCH_PROBE_TIMEOUT_SEC", 30.0)
BROWSER_SEARCH_INTERVAL_SEC = _env_float("BROWSER_SEARCH_INTERVAL_SEC", 120.0)

VISUAL_ENABLED = os.getenv("VISUAL_ENABLED", "1") not in ("0", "false", "no")
VISUAL_TTL_SEC = _env_float("VISUAL_TTL_SEC", 360.0)
SLOW_METRIC_CONFIRM = _env_int("SLOW_METRIC_CONFIRM", 2)
VISUAL_TIMEOUT_SEC = _env_float("VISUAL_TIMEOUT_SEC", 30.0)
VISUAL_POLL_SEC = _env_float("VISUAL_POLL_SEC", 0.5)
BASELINE_SETTLE_SEC = _env_float("BASELINE_SETTLE_SEC", 15.0)
BASELINE_KEEP = _env_int("BASELINE_KEEP", 5)
BASELINE_MAX_AGE_DAYS = _env_int("BASELINE_MAX_AGE_DAYS", 7)

RECYCLE_INTERVAL_SEC = _env_int("RECYCLE_INTERVAL_SEC", 3600)
PREEMPT_COOLDOWN_SEC = _env_float("PREEMPT_COOLDOWN_SEC", 60.0)
MAX_CONSECUTIVE_PREEMPTS = _env_int("MAX_CONSECUTIVE_PREEMPTS", 3)
MAX_CONSECUTIVE_LANE_FAILURES = _env_int("MAX_CONSECUTIVE_LANE_FAILURES", 5)

LOW_VISUAL_SEC = _env_float("LOW_VISUAL_SEC", 0.5)
LOW_VISUAL_CONSECUTIVE = _env_int("LOW_VISUAL_CONSECUTIVE", 5)
GLOBAL_TEST_FAIL_ROTATIONS = _env_int("GLOBAL_TEST_FAIL_ROTATIONS", 2)

HISTORY_MAX_ENTRIES = _env_int("HISTORY_MAX_ENTRIES", 720)
MAX_ALLOWED_INTERVAL_SEC = _env_int("MAX_ALLOWED_INTERVAL_SEC", 30 * 60)
UPTIME_BUCKET_MS = _env_int("UPTIME_BUCKET_MS", 30 * 60 * 1000)
UPTIME_BUCKET_COUNT = _env_int("UPTIME_BUCKET_COUNT", 48)
LOG_RETENTION_DAYS = _env_int("LOG_RETENTION_DAYS", 90)
LOG_GZIP_AFTER_DAYS = _env_int("LOG_GZIP_AFTER_DAYS", 3)

SLACK_WEBHOOK_URL = os.getenv("SLACK_WEBHOOK_URL") or None
SLACK_WEBHOOK_URL_CRITICAL = os.getenv("SLACK_WEBHOOK_URL_CRITICAL") or None
SLACK_TIMEOUT_SEC = _env_float("SLACK_TIMEOUT_SEC", 10.0)
SLACK_DIGEST_WINDOW_SEC = _env_float("SLACK_DIGEST_WINDOW_SEC", 120.0)
SLACK_ENTITY_COOLDOWN_SEC = _env_float("SLACK_ENTITY_COOLDOWN_SEC", 900.0)
SLACK_BOOT_QUIET_SEC = _env_float("SLACK_BOOT_QUIET_SEC", 300.0)
SLACK_STORM_THRESHOLD = _env_int("SLACK_STORM_THRESHOLD", 3)

VIEWPORT_WIDTH = _env_int("VIEWPORT_WIDTH", 1920)
VIEWPORT_HEIGHT = _env_int("VIEWPORT_HEIGHT", 1080)
