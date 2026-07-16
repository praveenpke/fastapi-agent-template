"""Pydantic v2 request/response models."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=8000)
    session_id: str | None = Field(
        default=None,
        max_length=64,
        pattern=r"^[A-Za-z0-9_-]+$",
        description="Thread id; omit to start a new session.",
    )


class SessionInfo(BaseModel):
    id: str
    title: str
    created_at: str
    updated_at: str


class ToolCallInfo(BaseModel):
    id: str
    name: str
    args: dict[str, Any]


class HistoryMessage(BaseModel):
    role: Literal["user", "assistant", "tool", "system"]
    content: str
    tool_calls: list[ToolCallInfo] = []
    name: str | None = None  # tool name for role="tool"


class SessionHistory(BaseModel):
    session_id: str
    title: str
    messages: list[HistoryMessage]


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    version: str
    llm_provider: str
    tools: list[str]


class ErrorDetail(BaseModel):
    code: str
    message: str
    detail: Any | None = None


class ErrorResponse(BaseModel):
    error: ErrorDetail
