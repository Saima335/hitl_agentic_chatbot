from __future__ import annotations
import logging
from typing import Literal

import aiosqlite
from langgraph.graph import StateGraph, END, START
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from app.graph.state import GraphState
from app.graph.nodes import (
    chat_node, detect_tool_node, request_approval_node,
    execute_tool_node, summarise_tool_node,
)

logger = logging.getLogger(__name__)

_graph_instance = None
_saver_instance = None
_conn_instance = None


def _route_after_detect(state: GraphState) -> Literal["request_approval", "chat", "__end__"]:
    action = state.get("next_action")
    if action == "request_approval":
        return "request_approval"
    if action == "chat":
        return "chat"
    return END


def _route_after_approval(state: GraphState) -> Literal["execute_tool", "chat", "__end__"]:
    status = state.get("approval_status")
    if status == "approved":
        return "execute_tool"
    if status == "rejected":
        return "chat"
    return END


# async def build_graph(db_path: str = "chatbot.db") -> StateGraph:
async def build_graph(db_path: str = "langgraph_checkpoint.db") -> StateGraph:
    global _saver_instance, _conn_instance

    builder = StateGraph(GraphState)
    builder.add_node("chat", chat_node)
    builder.add_node("detect_tool", detect_tool_node)
    builder.add_node("request_approval", request_approval_node)
    builder.add_node("execute_tool", execute_tool_node)
    builder.add_node("summarise_tool", summarise_tool_node)

    builder.add_edge(START, "chat")
    builder.add_edge("chat", "detect_tool")
    builder.add_conditional_edges(
        "detect_tool", _route_after_detect,
        {"request_approval": "request_approval", "chat": "chat", END: END},
    )
    builder.add_conditional_edges(
        "request_approval", _route_after_approval,
        {"execute_tool": "execute_tool", "chat": "chat", END: END},
    )
    builder.add_edge("execute_tool", "summarise_tool")
    builder.add_edge("summarise_tool", END)

    # Open raw aiosqlite connection — stays alive for entire app lifetime
    _conn_instance = await aiosqlite.connect(db_path)
    await _conn_instance.execute("PRAGMA journal_mode=WAL")
    await _conn_instance.execute("PRAGMA busy_timeout=30000")  # add this line
    _saver_instance = AsyncSqliteSaver(_conn_instance)

    graph = builder.compile(
        checkpointer=_saver_instance,
        interrupt_before=["request_approval"],
    )
    logger.info("LangGraph compiled with SQLite checkpointer at %s", db_path)
    return graph


async def get_graph() -> StateGraph:
    global _graph_instance
    if _graph_instance is None:
        _graph_instance = await build_graph()
    return _graph_instance