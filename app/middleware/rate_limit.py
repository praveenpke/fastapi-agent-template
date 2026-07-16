"""In-memory sliding-window rate limiter.

Suitable for a single-process deployment; swap for Redis or a gateway limiter
when scaling horizontally. Requests are keyed by API key when present,
otherwise by client IP. Only ``/api/*`` paths are limited.
"""

from __future__ import annotations

import time
from collections import defaultdict, deque

from starlette.datastructures import Headers
from starlette.types import ASGIApp, Receive, Scope, Send

from app.config import Settings


class RateLimiter:
    """Sliding-window counter: at most ``limit`` hits per ``window`` seconds."""

    def __init__(self, limit: int, window: float = 60.0) -> None:
        self.limit = limit
        self.window = window
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str, now: float | None = None) -> tuple[bool, float]:
        """Record a hit; returns (allowed, retry_after_seconds)."""
        now = time.monotonic() if now is None else now
        hits = self._hits[key]
        cutoff = now - self.window
        while hits and hits[0] <= cutoff:
            hits.popleft()
        if len(hits) >= self.limit:
            return False, max(0.0, hits[0] + self.window - now)
        hits.append(now)
        return True, 0.0


class RateLimitMiddleware:
    def __init__(self, app: ASGIApp, settings: Settings) -> None:
        self.app = app
        self.settings = settings
        self.limiter = RateLimiter(limit=settings.rate_limit_per_minute, window=60.0)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            scope["type"] != "http"
            or not self.settings.rate_limit_enabled
            or not scope["path"].startswith("/api/")
        ):
            await self.app(scope, receive, send)
            return

        allowed, retry_after = self.limiter.check(self._identity(scope))
        if not allowed:
            from app.api.errors import error_response

            response = error_response(
                429,
                "Rate limit exceeded, slow down",
                headers={"Retry-After": str(max(1, int(retry_after + 0.999)))},
            )
            await response(scope, receive, send)
            return

        await self.app(scope, receive, send)

    def _identity(self, scope: Scope) -> str:
        api_key = Headers(scope=scope).get("x-api-key")
        if api_key:
            return f"key:{api_key}"
        client = scope.get("client")
        return f"ip:{client[0] if client else 'unknown'}"
