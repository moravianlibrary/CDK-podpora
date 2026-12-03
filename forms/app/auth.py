import hashlib
import logging
import time
from dataclasses import dataclass
from typing import Dict, FrozenSet, Optional, Tuple

import httpx
from fastapi import HTTPException, Request, status

import settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class KrameriusUser:
    name: str
    roles: FrozenSet[str]


_cache: Dict[str, Tuple[float, Optional[KrameriusUser]]] = {}
_CACHE_LIMIT = 1000


def clear_cache() -> None:
    _cache.clear()


def _bearer_token(request: Request) -> Optional[str]:
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        return header[7:].strip() or None
    return None


async def _fetch_user(token: str) -> Optional[KrameriusUser]:
    async with httpx.AsyncClient(timeout=10) as client:
        response = await client.get(
            f"{settings.KRAMERIUS_API_URL}/user",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
        )
    if response.status_code in (401, 403):
        return None
    response.raise_for_status()
    body = response.json()
    if not isinstance(body, dict) or not body.get("authenticated"):
        return None
    return KrameriusUser(
        name=str(body.get("name") or body.get("uid") or ""),
        roles=frozenset(role for role in body.get("roles") or [] if isinstance(role, str)),
    )


async def _kramerius_user(token: str) -> Optional[KrameriusUser]:
    key = hashlib.sha256(token.encode("utf-8")).hexdigest()
    now = time.monotonic()
    cached = _cache.get(key)
    if cached and cached[0] > now:
        return cached[1]

    try:
        user = await _fetch_user(token)
    except (httpx.HTTPError, ValueError) as exc:
        logger.exception("Kramerius login check failed")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Kramerius login check is unavailable",
        ) from exc

    if len(_cache) >= _CACHE_LIMIT:
        for stale in [k for k, (expires, _) in _cache.items() if expires <= now]:
            del _cache[stale]
        if len(_cache) >= _CACHE_LIMIT:
            _cache.clear()
    _cache[key] = (now + settings.KRAMERIUS_AUTH_CACHE_SECONDS, user)
    return user


async def require_admin_token(request: Request) -> str:
    if not settings.KRAMERIUS_API_URL:
        logger.error("KRAMERIUS_API_URL is not set; admin API is disabled")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Admin auth is not configured",
        )
    token = _bearer_token(request)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unauthorized",
            headers={"WWW-Authenticate": "Bearer"},
        )
    user = await _kramerius_user(token)
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
    if not user.roles & settings.KRAMERIUS_ADMIN_ROLES:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden")
    return user.name
