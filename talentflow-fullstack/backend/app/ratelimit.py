"""Fixed-window rate limiting for sign-in and registration.

Uses Redis when it is reachable so limits hold across API instances, and falls back to
an in-process counter otherwise, so a Redis outage never blocks sign-in.
"""

import logging
import threading
import time

from fastapi import HTTPException, Request

from app.core.config import settings

logger = logging.getLogger(__name__)
_local: dict[str, tuple[int, float]] = {}
_lock = threading.Lock()
_redis = None
_redis_checked_at = 0.0


def _redis_client():
    global _redis, _redis_checked_at
    if _redis is not None or time.monotonic() - _redis_checked_at < 30:
        return _redis
    _redis_checked_at = time.monotonic()
    try:
        from redis import Redis
        client = Redis.from_url(settings.redis_url, socket_connect_timeout=0.5, socket_timeout=0.5)
        client.ping()
        _redis = client
    except Exception:
        _redis = None
    return _redis


def _hit(key: str, window: int) -> int:
    client = _redis_client() if settings.redis_url and settings.environment.lower() != "test" else None
    if client is not None:
        try:
            pipe = client.pipeline()
            pipe.incr(key)
            pipe.expire(key, window, nx=True)
            return int(pipe.execute()[0])
        except Exception:
            logger.warning("Rate-limit store unavailable; using in-process counter")
    now = time.monotonic()
    with _lock:
        count, reset = _local.get(key, (0, now + window))
        if now >= reset:
            count, reset = 0, now + window
        count += 1
        _local[key] = (count, reset)
        if len(_local) > 50_000:
            for stale in [k for k, (_, r) in _local.items() if r <= now]:
                del _local[stale]
        return count


def client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    return forwarded.split(",")[0].strip() or (request.client.host if request.client else "unknown")


def check(scope: str, identity: str, limit: int, window_seconds: int) -> None:
    count = _hit(f"talentflow:rl:{scope}:{identity}", window_seconds)
    if count > limit:
        minutes = max(1, window_seconds // 60)
        raise HTTPException(status_code=429, detail=f"Too many attempts. Please wait up to {minutes} minutes and try again.",
                            headers={"Retry-After": str(window_seconds)})


def reset_local() -> None:
    with _lock:
        _local.clear()
