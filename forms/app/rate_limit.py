import asyncio
import logging
import time
from typing import Dict, List

from fastapi import HTTPException, Request, status

import settings
from app.client_ip import extract_client_ip

logger = logging.getLogger(__name__)

_SWEEP_EVERY_SECONDS = 60.0

_buckets: Dict[str, List[float]] = {}
_lock = asyncio.Lock()
_last_sweep = 0.0


def _sweep(now: float, window: float) -> None:
    global _last_sweep
    if now - _last_sweep < _SWEEP_EVERY_SECONDS:
        return
    _last_sweep = now
    for key in [key for key, stamps in _buckets.items() if not stamps or now - stamps[-1] >= window]:
        del _buckets[key]


def reset() -> None:
    _buckets.clear()


async def enforce_submit_rate_limit(request: Request) -> None:
    limit = settings.SUBMIT_RATE_LIMIT_MAX_REQUESTS
    window = settings.SUBMIT_RATE_LIMIT_WINDOW_SECONDS
    if limit <= 0 or window <= 0:
        return

    client_ip = extract_client_ip(request)
    now = time.monotonic()

    async with _lock:
        _sweep(now, window)
        bucket = [stamp for stamp in _buckets.get(client_ip, []) if now - stamp < window]

        if len(bucket) >= limit:
            _buckets[client_ip] = bucket
            retry_after = int(max(1, window - (now - bucket[0])))
            logger.warning("Rate limit exceeded for %s", client_ip)
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many submissions, please try again later.",
                headers={"Retry-After": str(retry_after)},
            )

        bucket.append(now)
        _buckets[client_ip] = bucket
