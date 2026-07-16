"""Rate limiter: unit tests for the sliding window + middleware integration."""

from __future__ import annotations

import pytest
from asgi_lifespan import LifespanManager
from httpx import ASGITransport, AsyncClient

from app.main import create_app
from app.middleware.rate_limit import RateLimiter
from tests.conftest import make_settings


def test_sliding_window_allows_up_to_limit():
    limiter = RateLimiter(limit=3, window=60.0)
    assert limiter.check("a", now=0.0) == (True, 0.0)
    assert limiter.check("a", now=1.0) == (True, 0.0)
    assert limiter.check("a", now=2.0) == (True, 0.0)
    allowed, retry_after = limiter.check("a", now=3.0)
    assert not allowed
    assert retry_after == pytest.approx(57.0)


def test_sliding_window_frees_slots_as_time_passes():
    limiter = RateLimiter(limit=2, window=10.0)
    assert limiter.check("a", now=0.0)[0]
    assert limiter.check("a", now=5.0)[0]
    assert not limiter.check("a", now=9.0)[0]
    # First hit (t=0) expires at t=10.
    assert limiter.check("a", now=10.5)[0]


def test_identities_are_independent():
    limiter = RateLimiter(limit=1, window=60.0)
    assert limiter.check("a", now=0.0)[0]
    assert limiter.check("b", now=0.0)[0]
    assert not limiter.check("a", now=1.0)[0]


@pytest.fixture
async def limited_client(tmp_path):
    settings = make_settings(tmp_path, rate_limit_enabled=True, rate_limit_per_minute=3)
    app = create_app(settings)
    async with (
        LifespanManager(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c,
    ):
        yield c


async def test_middleware_returns_429_over_limit(limited_client):
    for _ in range(3):
        assert (await limited_client.get("/api/sessions")).status_code == 200

    resp = await limited_client.get("/api/sessions")
    assert resp.status_code == 429
    assert resp.json()["error"]["code"] == "rate_limited"
    assert int(resp.headers["Retry-After"]) >= 1


async def test_health_not_rate_limited(limited_client):
    for _ in range(10):
        assert (await limited_client.get("/health")).status_code == 200
