"""ReAct-style LangGraph agent: agent node <-> tool node with checkpointing.

The graph is built manually (rather than via a prebuilt helper) so the tool
node can integrate the registry's timeouts and OpenTelemetry spans, and so the
control flow stays easy to extend.
"""

from __future__ import annotations

import logging
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, SystemMessage, ToolMessage
from langchain_core.runnables import RunnableConfig
from langchain_core.tools import BaseTool
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, MessagesState, StateGraph

from app.observability.otel import get_tracer

logger = logging.getLogger(__name__)
tracer = get_tracer(__name__)


def build_agent_graph(
    model: BaseChatModel,
    tools: list[BaseTool],
    checkpointer: BaseCheckpointSaver,
    system_prompt: str = "",
):
    tools_by_name = {t.name: t for t in tools}
    bound_model = model.bind_tools(tools) if tools else model

    async def agent_node(state: MessagesState, config: RunnableConfig) -> dict[str, Any]:
        messages = list(state["messages"])
        if system_prompt and not isinstance(messages[0], SystemMessage):
            messages = [SystemMessage(content=system_prompt), *messages]
        with tracer.start_as_current_span("agent.llm") as span:
            span.set_attribute("agent.message_count", len(messages))
            response = await bound_model.ainvoke(messages, config)
            span.set_attribute("agent.tool_calls", len(getattr(response, "tool_calls", []) or []))
        return {"messages": [response]}

    async def tools_node(state: MessagesState, config: RunnableConfig) -> dict[str, Any]:
        last = state["messages"][-1]
        results: list[ToolMessage] = []
        for tool_call in getattr(last, "tool_calls", []) or []:
            name = tool_call["name"]
            tool = tools_by_name.get(name)
            with tracer.start_as_current_span("agent.tool") as span:
                span.set_attribute("tool.name", name)
                if tool is None:
                    logger.warning("Agent requested unknown tool %r", name)
                    results.append(
                        ToolMessage(
                            content=f"Error: tool '{name}' is not available.",
                            tool_call_id=tool_call["id"],
                            name=name,
                            status="error",
                        )
                    )
                    span.set_attribute("tool.error", "unknown_tool")
                    continue
                try:
                    # Invoking with the full tool_call dict returns a ToolMessage
                    # with the matching tool_call_id; passing config propagates
                    # callbacks so tool start/end stream as SSE events.
                    result = await tool.ainvoke(tool_call, config)
                    results.append(result)
                except Exception as exc:  # noqa: BLE001 - tool errors go to the model
                    logger.warning("Tool %r failed: %s", name, exc)
                    span.set_attribute("tool.error", str(exc))
                    results.append(
                        ToolMessage(
                            content=f"Error running tool '{name}': {exc}",
                            tool_call_id=tool_call["id"],
                            name=name,
                            status="error",
                        )
                    )
        return {"messages": results}

    def should_continue(state: MessagesState) -> str:
        last = state["messages"][-1]
        if isinstance(last, AIMessage) and last.tool_calls:
            return "tools"
        return END

    graph = StateGraph(MessagesState)
    graph.add_node("agent", agent_node)
    graph.add_node("tools", tools_node)
    graph.add_edge(START, "agent")
    graph.add_conditional_edges("agent", should_continue, {"tools": "tools", END: END})
    graph.add_edge("tools", "agent")
    return graph.compile(checkpointer=checkpointer)
