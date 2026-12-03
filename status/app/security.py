import secrets
from ipaddress import ip_address
from typing import Optional

import httpx
from fastapi import HTTPException, Request

import settings
from app.kramerius_auth import kramerius_user


def client_ip(request: Request) -> str:
    peer = request.client.host if request.client else ""
    hops = settings.TRUSTED_PROXY_HOPS
    if hops <= 0:
        return peer
    forwarded = [part.strip() for part in request.headers.get("X-Forwarded-For", "").split(",") if part.strip()]
    if len(forwarded) < hops:
        return peer
    return forwarded[-hops]


def ip_allowed(ip: str) -> bool:
    if not settings.WHITELISTED_IPS and not settings.WHITELISTED_NETS:
        return True
    try:
        parsed = ip_address(ip)
    except ValueError:
        return False
    if parsed in settings.WHITELISTED_IPS:
        return True
    return any(parsed in net for net in settings.WHITELISTED_NETS)


def _bearer(request: Request) -> Optional[str]:
    header = request.headers.get("Authorization", "")
    token = header[7:].strip() if header.startswith("Bearer ") else ""
    return token or None


def _kramerius_admin(token: str) -> bool:
    try:
        user = kramerius_user(token)
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(status_code=503, detail="Kramerius login check is unavailable") from exc
    if user is None:
        raise HTTPException(status_code=401, detail="Missing or invalid admin token")
    if not user.roles & settings.KRAMERIUS_ADMIN_ROLES:
        raise HTTPException(status_code=403, detail="This account has no admin role")
    return True


def require_admin(request: Request) -> None:
    if not settings.ADMIN_TOKEN and not settings.KRAMERIUS_API_URL:
        raise HTTPException(status_code=503, detail="Admin API is disabled: ADMIN_TOKEN is not set")
    token = _bearer(request)
    if not token:
        raise HTTPException(status_code=401, detail="Missing or invalid admin token")
    static_ok = bool(settings.ADMIN_TOKEN) and secrets.compare_digest(token, settings.ADMIN_TOKEN)
    if not static_ok:
        if not settings.KRAMERIUS_API_URL:
            raise HTTPException(status_code=401, detail="Missing or invalid admin token")
        _kramerius_admin(token)

    ip = client_ip(request)
    if not ip_allowed(ip):
        raise HTTPException(status_code=403, detail=f"Address {ip} is not allowed")
