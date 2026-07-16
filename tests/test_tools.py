"""Tool registry behavior: registration, allowlist, timeouts, built-ins."""

from __future__ import annotations

import asyncio
import time

import pytest

from app.tools.registry import ToolRegistry, ToolTimeoutError


def make_registry() -> ToolRegistry:
    return ToolRegistry()


def test_register_and_build():
    reg = make_registry()

    @reg.register
    def shout(text: str) -> str:
        """Uppercase some text."""
        return text.upper()

    tools = reg.build_tools()
    assert [t.name for t in tools] == ["shout"]
    assert tools[0].description == "Uppercase some text."
    assert tools[0].invoke({"text": "hi"}) == "HI"


def test_register_with_custom_name_and_description():
    reg = make_registry()

    @reg.register(name="renamed", description="Custom description.")
    def original(x: int) -> int:
        return x

    assert reg.names() == ["renamed"]
    assert reg.get("renamed").description == "Custom description."


def test_duplicate_registration_rejected():
    reg = make_registry()

    @reg.register
    def tool_a() -> str:
        """A."""
        return "a"

    with pytest.raises(ValueError, match="already registered"):

        @reg.register(name="tool_a")
        def tool_a_again() -> str:
            """A again."""
            return "a"


def test_missing_docstring_rejected():
    reg = make_registry()
    with pytest.raises(ValueError, match="docstring"):

        @reg.register
        def undocumented() -> str:
            return ""


def test_allowlist_filters_tools():
    reg = make_registry()

    @reg.register
    def keep() -> str:
        """Kept."""
        return "k"

    @reg.register
    def drop() -> str:
        """Dropped."""
        return "d"

    names = [t.name for t in reg.build_tools(allowlist={"keep"})]
    assert names == ["keep"]
    assert [t.name for t in reg.build_tools()] == ["keep", "drop"]


async def test_sync_tool_timeout():
    reg = make_registry()

    @reg.register(timeout=0.2)
    def slow() -> str:
        """Sleeps too long."""
        time.sleep(2)
        return "never"

    tool = reg.build_tools()[0]
    with pytest.raises(ToolTimeoutError, match="timed out"):
        await tool.coroutine()


async def test_async_tool_timeout_and_success():
    reg = make_registry()

    @reg.register(timeout=0.2)
    async def sleepy(seconds: float) -> str:
        """Async sleep."""
        await asyncio.sleep(seconds)
        return "done"

    tool = reg.build_tools()[0]
    assert await tool.ainvoke({"seconds": 0.0}) == "done"
    with pytest.raises(ToolTimeoutError):
        await tool.coroutine(seconds=5.0)


# ---------------------------------------------------------------------------
# Built-in tools
# ---------------------------------------------------------------------------


def test_builtin_calculator():
    from app.tools.builtin import calculator

    assert calculator("2 + 2 * 10") == "22"
    assert calculator("(1 + 2) ** 3") == "27"
    assert calculator("7 / 2") == "3.5"
    with pytest.raises(ValueError):
        calculator("__import__('os')")
    with pytest.raises(ValueError):
        calculator("2 ** 999999")


def test_builtin_current_time():
    from app.tools.builtin import current_time

    assert "UTC" in current_time()
    assert "Asia/Kolkata" in current_time("Asia/Kolkata")


def test_builtin_text_stats():
    from app.tools.builtin import text_stats

    assert text_stats("hello world") == "characters=11, words=2, lines=1, longest_word='hello'"


def test_builtin_unit_convert():
    from app.tools.builtin import unit_convert

    assert unit_convert(1, "km", "m") == "1 km = 1000 m"
    assert unit_convert(100, "c", "f") == "100 c = 212 f"
    with pytest.raises(ValueError):
        unit_convert(1, "km", "kg")


def test_app_allowlist_limits_agent_tools(tmp_path):
    from tests.conftest import make_settings

    settings = make_settings(tmp_path, tool_allowlist="calculator,current_time")
    assert settings.allowed_tools == {"calculator", "current_time"}
