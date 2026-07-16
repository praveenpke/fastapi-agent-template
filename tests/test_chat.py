"""Chat round-trip and checkpointer persistence tests (fake model, no API key)."""

from __future__ import annotations

from tests.conftest import parse_sse


async def test_health(client):
    resp = await client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["llm_provider"] == "fake"
    assert "calculator" in body["tools"]


async def test_chat_streams_tokens_and_tool_events(client):
    resp = await client.post("/api/chat", json={"message": "What is 6 * 7?"})
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/event-stream")

    events = parse_sse(resp.text)
    kinds = [e for e, _ in events]

    assert kinds[0] == "session"
    assert kinds[-1] == "done"
    assert "tool_start" in kinds and "tool_end" in kinds

    tool_start = next(d for e, d in events if e == "tool_start")
    assert tool_start["name"] == "calculator"

    tool_end = next(d for e, d in events if e == "tool_end")
    assert tool_end["output"] == "42"

    text = "".join(d["text"] for e, d in events if e == "token")
    assert "42" in text


async def test_chat_plain_message_streams_answer(client):
    resp = await client.post("/api/chat", json={"message": "hello there"})
    events = parse_sse(resp.text)
    text = "".join(d["text"] for e, d in events if e == "token")
    assert "hello there" in text
    assert not any(e == "tool_start" for e, _ in events)


async def test_chat_validation_error_is_structured(client):
    resp = await client.post("/api/chat", json={"message": ""})
    assert resp.status_code == 422
    body = resp.json()
    assert body["error"]["code"] == "validation_error"


async def test_session_persists_across_requests(client):
    # First turn creates the session.
    resp1 = await client.post("/api/chat", json={"message": "What is 2 + 3?"})
    events1 = parse_sse(resp1.text)
    session_id = events1[0][1]["session_id"]

    # Second turn resumes the same thread via the checkpointer.
    resp2 = await client.post(
        "/api/chat", json={"message": "What is 10 - 4?", "session_id": session_id}
    )
    assert parse_sse(resp2.text)[0][1]["session_id"] == session_id

    # History contains both user turns plus assistant/tool messages, in order.
    resp = await client.get(f"/api/sessions/{session_id}/history")
    assert resp.status_code == 200
    history = resp.json()
    user_turns = [m for m in history["messages"] if m["role"] == "user"]
    assert [m["content"] for m in user_turns] == ["What is 2 + 3?", "What is 10 - 4?"]
    tool_turns = [m for m in history["messages"] if m["role"] == "tool"]
    assert {m["content"] for m in tool_turns} >= {"5", "6"}

    # The session shows up in the listing with a title from the first message.
    resp = await client.get("/api/sessions")
    sessions = resp.json()
    assert any(s["id"] == session_id and "2 + 3" in s["title"] for s in sessions)


async def test_history_unknown_session_404(client):
    resp = await client.get("/api/sessions/does-not-exist/history")
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "not_found"


async def test_separate_sessions_are_isolated(client):
    r1 = await client.post("/api/chat", json={"message": "first conversation"})
    r2 = await client.post("/api/chat", json={"message": "second conversation"})
    s1 = parse_sse(r1.text)[0][1]["session_id"]
    s2 = parse_sse(r2.text)[0][1]["session_id"]
    assert s1 != s2

    h1 = (await client.get(f"/api/sessions/{s1}/history")).json()
    contents = [m["content"] for m in h1["messages"]]
    assert any("first conversation" in c for c in contents)
    assert not any("second conversation" in c for c in contents)
