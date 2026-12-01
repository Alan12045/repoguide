"""Sliding-window rate limit on mutating API calls, per client IP.

Cheap insurance for the LLM-backed endpoints: nearly every POST can spend provider
quota or kick off a clone/index. Reads are unlimited. Limits live in Settings;
0 disables the limiter (tests and single-user local runs can opt out)."""
import time
from collections import defaultdict, deque

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, *, max_requests: int, window_s: int) -> None:
        super().__init__(app)
        self._max = max_requests
        self._window = window_s
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    async def dispatch(self, request: Request, call_next):
        if self._max <= 0 or request.method in ("GET", "HEAD", "OPTIONS"):
            return await call_next(request)
        now = time.monotonic()
        key = request.client.host if request.client else "unknown"
        hits = self._hits[key]
        while hits and hits[0] <= now - self._window:
            hits.popleft()
        if len(hits) >= self._max:
            retry = max(1, round(hits[0] + self._window - now))
            return JSONResponse(
                {"detail": f"too many requests right now - try again in {retry} seconds"},
                status_code=429,
                headers={"Retry-After": str(retry)},
            )
        hits.append(now)
        return await call_next(request)
