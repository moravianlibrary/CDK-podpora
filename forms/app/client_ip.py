from fastapi import Request

import settings


def extract_client_ip(request: Request) -> str:
    peer = request.client.host if request.client else "unknown"
    hops = settings.TRUSTED_PROXY_HOPS
    if hops == 0:
        return peer
    forwarded = [
        part.strip()
        for part in request.headers.get("x-forwarded-for", "").split(",")
        if part.strip()
    ]
    if not forwarded:
        return peer
    return forwarded[-min(hops, len(forwarded))]
