"""API-key authentication middleware.

Clients must send ``X-API-Key: <key>`` matching the ``API_KEY`` env setting.
Auth is skipped entirely when ``dev_mode`` is true or no API key is configured,
so local development needs no setup. ``/health`` and the docs endpoints are
always public.
"""

from __future__ import annotations

import hmac

from starlette.datastructures import Headers
from starlette.types import ASGIApp, Receive, Scope, Send

from app.config import Settings

PUBLIC_PATHS = {"/health", "/docs", "/redoc", "/openapi.json"}


class ApiKeyAuthMiddleware:
    def __init__(self, app: ASGIApp, settings: Settings) -> None:
        self.app = app
        self.settings = settings

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            scope["type"] != "http"
            or not self.settings.auth_enabled
            or scope["path"] in PUBLIC_PATHS
        ):
            await self.app(scope, receive, send)
            return

        provided = Headers(scope=scope).get("x-api-key", "")
        expected = self.settings.api_key or ""
        if not provided or not hmac.compare_digest(provided, expected):
            from app.api.errors import error_response

            response = error_response(401, "Invalid or missing X-API-Key header")
            await response(scope, receive, send)
            return

        await self.app(scope, receive, send)
