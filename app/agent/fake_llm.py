"""Deterministic fake chat model used when no ANTHROPIC_API_KEY is set.

It emits scripted tool calls so the full agent loop (LLM -> tool -> LLM) can be
exercised offline: arithmetic in the user message triggers the ``calculator``
tool, asking about the time triggers ``current_time``, and anything else gets a
deterministic echo. Token streaming is implemented so SSE works end to end.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import AsyncIterator, Iterator
from typing import Any

from langchain_core.callbacks import (
    AsyncCallbackManagerForLLMRun,
    CallbackManagerForLLMRun,
)
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import (
    AIMessage,
    AIMessageChunk,
    BaseMessage,
    ToolMessage,
)
from langchain_core.outputs import ChatGeneration, ChatGenerationChunk, ChatResult

_MATH_RE = re.compile(
    r"(?<![\w.])(\(?-?\d+(?:\.\d+)?(?:\s*(?:[-+*/%]|\*\*)\s*\(?-?\d+(?:\.\d+)?\)?)+)"
)


def _text_of(message: BaseMessage) -> str:
    content = message.content
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(
            block.get("text", "") if isinstance(block, dict) else str(block)
            for block in content
        )
    return str(content)


def _call_id(seed: str) -> str:
    return "call_" + hashlib.sha256(seed.encode()).hexdigest()[:12]


class FakeToolCallingChatModel(BaseChatModel):
    """Offline, deterministic stand-in for a tool-calling chat model."""

    bound_tools: list[Any] = []

    @property
    def _llm_type(self) -> str:
        return "fake-tool-calling"

    def bind_tools(self, tools: Any, **kwargs: Any) -> FakeToolCallingChatModel:
        return self.model_copy(update={"bound_tools": list(tools)})

    # ------------------------------------------------------------------
    # Deterministic "reasoning"
    # ------------------------------------------------------------------

    def _plan(self, messages: list[BaseMessage]) -> AIMessage:
        last = messages[-1]

        if isinstance(last, ToolMessage):
            return AIMessage(
                content=(
                    f"The `{last.name}` tool returned: {_text_of(last)}. "
                    "(offline fake model — set ANTHROPIC_API_KEY for real answers)"
                )
            )

        text = _text_of(last)
        tool_names = {getattr(t, "name", "") for t in self.bound_tools}

        math = _MATH_RE.search(text)
        if math and "calculator" in tool_names:
            expression = math.group(1).strip()
            return AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "calculator",
                        "args": {"expression": expression},
                        "id": _call_id(f"{len(messages)}:{expression}"),
                        "type": "tool_call",
                    }
                ],
            )

        if re.search(r"\btime\b|\bdate\b|\btoday\b", text, re.IGNORECASE) and (
            "current_time" in tool_names
        ):
            return AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "current_time",
                        "args": {},
                        "id": _call_id(f"{len(messages)}:time"),
                        "type": "tool_call",
                    }
                ],
            )

        return AIMessage(
            content=(
                f'You said: "{text}". I am the offline fake model; try asking me '
                "to calculate something (e.g. 12 * 34) or for the current time, "
                "or set ANTHROPIC_API_KEY to chat with Claude."
            )
        )

    # ------------------------------------------------------------------
    # BaseChatModel plumbing
    # ------------------------------------------------------------------

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        return ChatResult(generations=[ChatGeneration(message=self._plan(messages))])

    def _iter_chunks(self, messages: list[BaseMessage]) -> Iterator[ChatGenerationChunk]:
        message = self._plan(messages)
        if message.tool_calls:
            tc = message.tool_calls[0]
            chunk = AIMessageChunk(
                content="",
                tool_call_chunks=[
                    {
                        "name": tc["name"],
                        "args": json.dumps(tc["args"]),
                        "id": tc["id"],
                        "index": 0,
                        "type": "tool_call_chunk",
                    }
                ],
            )
            yield ChatGenerationChunk(message=chunk)
            return

        words = str(message.content).split(" ")
        for i, word in enumerate(words):
            piece = word if i == len(words) - 1 else word + " "
            yield ChatGenerationChunk(message=AIMessageChunk(content=piece))

    def _stream(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> Iterator[ChatGenerationChunk]:
        for chunk in self._iter_chunks(messages):
            if run_manager:
                run_manager.on_llm_new_token(str(chunk.message.content), chunk=chunk)
            yield chunk

    async def _astream(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: AsyncCallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> AsyncIterator[ChatGenerationChunk]:
        for chunk in self._iter_chunks(messages):
            if run_manager:
                await run_manager.on_llm_new_token(str(chunk.message.content), chunk=chunk)
            yield chunk
