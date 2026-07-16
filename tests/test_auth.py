"""API-key auth middleware behavior."""

from __future__ import annotations

import pytest
from asgi_lifespan import LifespanManager
from httpx import ASGITransport, AsyncClient

from app.main import create_app
from tests.conftest import make_settings


@pytest.fixture
async def secured_client(tmp_path):
    settings = make_settings(tmp_path, dev_mode=False, api_key="secret-key-123")
    app = create_app(settings)
    async with (
        LifespanManager(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c,
    ):
        yield c


async def test_dev_mode_skips_auth(client):
    resp = await client.get("/api/sessions")
    assert resp.status_code == 200


async def test_missing_key_rejected(secured_client):
    resp = await secured_client.get("/api/sessions")
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "unauthorized"


async def test_wrong_key_rejected(secured_client):
    resp = await secured_client.get("/api/sessions", headers={"X-API-Key": "nope"})
    assert resp.status_code == 401


async def test_correct_key_accepted(secured_client):
    resp = await secured_client.get("/api/sessions", headers={"X-API-Key": "secret-key-123"})
    assert resp.status_code == 200


async def test_chat_requires_key(secured_client):
    resp = await secured_client.post("/api/chat", json={"message": "hi"})
    assert resp.status_code == 401


async def test_health_is_public(secured_client):
    resp = await secured_client.get("/health")
    assert resp.status_code == 200


async def test_prod_mode_without_key_configured_allows_requests(tmp_path):
    # api_key unset -> auth disabled even outside dev mode (documented behavior).
    settings = make_settings(tmp_path, dev_mode=False, api_key=None)
    app = create_app(settings)
    async with (
        LifespanManager(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c,
    ):
        assert (await c.get("/api/sessions")).status_code == 200
