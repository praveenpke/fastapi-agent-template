"""API routes: streaming chat, session listing/history, health."""

from __future__ import annotations

import json
import logging
import uuid
from collections.abc import AsyncIterator

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)

from app import __version__
from app.api.schemas import (
    ChatRequest,
    HealthResponse,
    HistoryMessage,
    SessionHistory,
    SessionInfo,
    ToolCallInfo,
)
from app.observability.otel import get_tracer

logger = logging.getLogger(__name__)
tracer = get_tracer(__name__)

router = APIRouter()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, default=str)}\n\n"


def _chunk_text(chunk) -> str:
    """Extract streamed text from an AIMessageChunk (str or Anthropic block list)."""
    content = getattr(chunk, "content", "")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(
            block.get("text", "")
            for block in content
            if isinstance(block, dict) and block.get("type") in (None, "text", "text_delta")
        )
    return ""


def _tool_output_text(output) -> str:
    if isinstance(output, ToolMessage):
        return output.content if isinstance(output.content, str) else str(output.content)
    return str(output)


def _message_to_history(message: BaseMessage) -> HistoryMessage | None:
    if isinstance(message, HumanMessage):
        return HistoryMessage(role="user", content=_content_str(message))
    if isinstance(message, AIMessage):
        tool_calls = [
            ToolCallInfo(id=tc["id"] or "", name=tc["name"], args=dict(tc["args"]))
            for tc in (message.tool_calls or [])
        ]
        content = _content_str(message)
        if not content and not tool_calls:
            return None
        return HistoryMessage(role="assistant", content=content, tool_calls=tool_calls)
    if isinstance(message, ToolMessage):
        return HistoryMessage(role="tool", content=_content_str(message), name=message.name)
    if isinstance(message, SystemMessage):
        return HistoryMessage(role="system", content=_content_str(message))
    return None


def _content_str(message: BaseMessage) -> str:
    content = message.content
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(
            block.get("text", "") if isinstance(block, dict) else str(block)
            for block in content
        )
    return str(content)


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@router.get("/health", response_model=HealthResponse)
async def health(request: Request) -> HealthResponse:
    return HealthResponse(
        version=__version__,
        llm_provider=request.app.state.llm_provider,
        tools=sorted(t.name for t in request.app.state.tools),
    )


@router.get("/api/sessions", response_model=list[SessionInfo])
async def list_sessions(request: Request) -> list[SessionInfo]:
    sessions = await request.app.state.sessions.list()
    return [SessionInfo(**s) for s in sessions]


@router.get("/api/sessions/{session_id}/history", response_model=SessionHistory)
async def session_history(session_id: str, request: Request) -> SessionHistory:
    session = await request.app.state.sessions.get(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail=f"Session '{session_id}' not found")

    graph = request.app.state.graph
    state = await graph.aget_state({"configurable": {"thread_id": session_id}})
    messages = (state.values or {}).get("messages", [])
    history = [h for m in messages if (h := _message_to_history(m)) is not None]
    return SessionHistory(session_id=session_id, title=session["title"], messages=history)


@router.post("/api/chat")
async def chat(payload: ChatRequest, request: Request) -> StreamingResponse:
    graph = request.app.state.graph
    store = request.app.state.sessions

    session_id = payload.session_id or uuid.uuid4().hex[:16]
    await store.touch(session_id, title_seed=payload.message)

    config = {"configurable": {"thread_id": session_id}}
    graph_input = {"messages": [HumanMessage(content=payload.message)]}

    async def event_stream() -> AsyncIterator[str]:
        yield _sse("session", {"session_id": session_id})
        try:
            with tracer.start_as_current_span("agent.chat") as span:
                span.set_attribute("session.id", session_id)
                async for event in graph.astream_events(graph_input, config):
                    kind = event["event"]
                    if kind == "on_chat_model_stream":
                        text = _chunk_text(event["data"]["chunk"])
                        if text:
                            yield _sse("token", {"text": text})
                    elif kind == "on_tool_start":
                        yield _sse(
                            "tool_start",
                            {"name": event["name"], "input": event["data"].get("input")},
                        )
                    elif kind == "on_tool_end":
                        yield _sse(
                            "tool_end",
                            {
                                "name": event["name"],
                                "output": _tool_output_text(event["data"].get("output")),
                            },
                        )
            yield _sse("done", {"session_id": session_id})
        except Exception as exc:  # noqa: BLE001 - stream errors go to the client
            logger.exception("Chat stream failed for session %s", session_id)
            yield _sse("error", {"code": "agent_error", "message": str(exc)})

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
