import time
from collections import defaultdict, deque
from threading import Lock
from fastapi import HTTPException, Request


class SlidingWindowRateLimiter:
    """Simple in-memory per-IP sliding window rate limiter."""

    def __init__(self, max_requests_per_minute: int = 30) -> None:
        self.max_requests = max(1, max_requests_per_minute)
        self.window_seconds = 60.0
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def check(self, request: Request) -> None:
        forwarded = request.headers.get("x-forwarded-for", "")
        client_ip = (
            forwarded.split(",")[0].strip()
            if forwarded
            else (request.client.host if request.client else "unknown")
        )
        now = time.monotonic()
        cutoff = now - self.window_seconds

        with self._lock:
            bucket = self._hits[client_ip]
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if len(bucket) >= self.max_requests:
                raise HTTPException(
                    status_code=429,
                    detail="Too many requests. Please wait a moment and try again.",
                )
            bucket.append(now)
