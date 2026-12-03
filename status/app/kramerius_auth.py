import hashlib
import threading
import time
from dataclasses import dataclass
from typing import Dict, FrozenSet, Optional, Tuple

import httpx

import settings


@dataclass(frozen=True)
class KrameriusUser:
    uid: str
    name: str
    roles: FrozenSet[str]


_CACHE: Dict[str, Tuple[float, Optional[KrameriusUser]]] = {}
_LOCK = threading.Lock()
_CACHE_LIMIT = 1000


def _cache_key(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _fetch_user(token: str) -> Optional[KrameriusUser]:
    response = httpx.get(
        f"{settings.KRAMERIUS_API_URL}/user",
        headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
        timeout=10.0,
    )
    if response.status_code in (401, 403):
        return None
    response.raise_for_status()
    body = response.json()
    if not isinstance(body, dict) or not body.get("authenticated"):
        return None
    roles = body.get("roles") or []
    return KrameriusUser(
        uid=str(body.get("uid") or ""),
        name=str(body.get("name") or ""),
        roles=frozenset(role for role in roles if isinstance(role, str)),
    )


def kramerius_user(token: str) -> Optional[KrameriusUser]:
    key = _cache_key(token)
    now = time.monotonic()
    with _LOCK:
        cached = _CACHE.get(key)
        if cached and cached[0] > now:
            return cached[1]
    user = _fetch_user(token)
    with _LOCK:
        if len(_CACHE) >= _CACHE_LIMIT:
            for stale in [k for k, (expires, _) in _CACHE.items() if expires <= now]:
                del _CACHE[stale]
            if len(_CACHE) >= _CACHE_LIMIT:
                _CACHE.clear()
        _CACHE[key] = (now + settings.KRAMERIUS_AUTH_CACHE_SEC, user)
    return user


def clear_cache() -> None:
    with _LOCK:
        _CACHE.clear()
