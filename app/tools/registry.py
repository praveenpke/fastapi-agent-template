"""Decorator-based tool registry with per-tool timeouts and an allowlist.

Usage:

    from app.tools.registry import registry

    @registry.register(timeout=5.0)
    def my_tool(x: int) -> str:
        \"\"\"Description shown to the model.\"\"\"
        return str(x * 2)

Registered functions are converted to LangChain ``StructuredTool`` objects via
``registry.build_tools(...)``. Sync functions run in a worker thread; both sync
and async tools are cancelled (from the caller's perspective) when they exceed
their timeout, and the agent receives a structured error ToolMessage instead of
hanging.
"""

from __future__ import annotations

import asyncio
import functools
import inspect
from collections.abc import Callable
from dataclasses import dataclass

from langchain_core.tools import StructuredTool


class ToolTimeoutError(TimeoutError):
    """Raised when a tool exceeds its configured timeout."""


@dataclass(frozen=True)
class RegisteredTool:
    name: str
    description: str
    func: Callable
    timeout: float | None  # None -> use the registry-wide default


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, RegisteredTool] = {}

    def register(
        self,
        func: Callable | None = None,
        *,
        name: str | None = None,
        description: str | None = None,
        timeout: float | None = None,
    ) -> Callable:
        """Register a function as an agent tool. Usable bare or with kwargs."""

        def decorator(fn: Callable) -> Callable:
            tool_name = name or fn.__name__
            if tool_name in self._tools:
                raise ValueError(f"Tool '{tool_name}' is already registered")
            desc = description or inspect.getdoc(fn)
            if not desc:
                raise ValueError(
                    f"Tool '{tool_name}' needs a docstring or description= "
                    "(the model reads it to decide when to call the tool)"
                )
            self._tools[tool_name] = RegisteredTool(
                name=tool_name, description=desc, func=fn, timeout=timeout
            )
            return fn

        if func is not None:  # used as bare @registry.register
            return decorator(func)
        return decorator

    def names(self) -> list[str]:
        return sorted(self._tools)

    def get(self, name: str) -> RegisteredTool | None:
        return self._tools.get(name)

    def clear(self) -> None:
        self._tools.clear()

    def build_tools(
        self,
        allowlist: set[str] | None = None,
        default_timeout: float = 10.0,
    ) -> list[StructuredTool]:
        """Materialize registered functions as LangChain tools.

        ``allowlist=None`` exposes every registered tool; otherwise only tools
        whose name is in the allowlist are built.
        """
        tools: list[StructuredTool] = []
        for rt in self._tools.values():
            if allowlist is not None and rt.name not in allowlist:
                continue
            tools.append(_to_structured_tool(rt, default_timeout))
        return tools


def _to_structured_tool(rt: RegisteredTool, default_timeout: float) -> StructuredTool:
    timeout = rt.timeout if rt.timeout is not None else default_timeout
    fn = rt.func

    if inspect.iscoroutinefunction(fn):

        @functools.wraps(fn)
        async def arun(*args, **kwargs):
            try:
                return await asyncio.wait_for(fn(*args, **kwargs), timeout)
            except TimeoutError as exc:
                raise ToolTimeoutError(
                    f"Tool '{rt.name}' timed out after {timeout}s"
                ) from exc

        sync_fn = None
    else:

        @functools.wraps(fn)
        async def arun(*args, **kwargs):
            try:
                # Note: on timeout the worker thread is abandoned, not killed;
                # keep sync tools short and side-effect free.
                return await asyncio.wait_for(asyncio.to_thread(fn, *args, **kwargs), timeout)
            except TimeoutError as exc:
                raise ToolTimeoutError(
                    f"Tool '{rt.name}' timed out after {timeout}s"
                ) from exc

        sync_fn = fn

    return StructuredTool.from_function(
        func=sync_fn,
        coroutine=arun,
        name=rt.name,
        description=rt.description,
    )


# Global registry used by the application. Tests may build their own.
registry = ToolRegistry()
