import threading
import time
from collections import defaultdict, deque
from collections.abc import Callable
from math import ceil

from fastapi import HTTPException, Request


class RateLimiter:
    """Thread-safe in-memory sliding-window rate limiter keyed by bucket and client."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str, limit: int, window_seconds: int = 60) -> tuple[bool, int, int]:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            entries = self._hits[key]
            while entries and entries[0] <= cutoff:
                entries.popleft()
            if len(entries) >= limit:
                retry_after = max(1, ceil(entries[0] + window_seconds - now))
                return False, 0, retry_after
            entries.append(now)
            remaining = max(0, limit - len(entries))
            return True, remaining, 0


def client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        first = forwarded.split(",")[0].strip()
        if first:
            return first
    return request.client.host if request.client else "unknown"


def rate_limit(bucket: str, limit_attr: str, window_seconds: int = 60) -> Callable[[Request], None]:
    """Return a FastAPI dependency enforcing a per-IP sliding-window rate limit."""

    def _check(request: Request) -> None:
        settings = request.app.state.settings
        if not settings.rate_limit_enabled:
            return
        limit = int(getattr(settings, limit_attr))
        limiter: RateLimiter = request.app.state.rate_limiter
        key = f"{bucket}:{client_ip(request)}"
        allowed, remaining, retry_after = limiter.check(key, limit, window_seconds)
        if not allowed:
            raise HTTPException(
                status_code=429,
                detail="Rate limit exceeded. Please try again shortly.",
                headers={
                    "Retry-After": str(retry_after),
                    "X-RateLimit-Limit": str(limit),
                    "X-RateLimit-Remaining": str(remaining),
                },
            )

    return _check
