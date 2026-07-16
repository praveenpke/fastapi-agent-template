"""Shared fixtures: app with fake LLM + temp SQLite, async HTTP client, SSE parser."""

from __future__ import annotations

import json

import pytest
from asgi_lifespan import LifespanManager
from httpx import ASGITransport, AsyncClient

from app.config import Settings
from app.main import create_app


def make_settings(tmp_path, **overrides) -> Settings:
    defaults = dict(
        dev_mode=True,
        api_key=None,
        anthropic_api_key=None,  # force fake model regardless of local env
        checkpoint_db=str(tmp_path / "test.sqlite"),
        rate_limit_enabled=False,
        otel_enabled=False,
        _env_file=None,  # ignore any developer .env
    )
    defaults.update(overrides)
    return Settings(**defaults)


@pytest.fixture
def settings(tmp_path) -> Settings:
    return make_settings(tmp_path)


@pytest.fixture
async def app(settings):
    application = create_app(settings)
    async with LifespanManager(application):
        yield application


@pytest.fixture
async def client(app):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


def parse_sse(body: str) -> list[tuple[str, dict]]:
    """Parse an SSE body into (event, data) tuples."""
    events: list[tuple[str, dict]] = []
    for block in body.strip().split("\n\n"):
        event, data = None, None
        for line in block.splitlines():
            if line.startswith("event: "):
                event = line[len("event: ") :]
            elif line.startswith("data: "):
                data = json.loads(line[len("data: ") :])
        if event is not None:
            events.append((event, data or {}))
    return events
