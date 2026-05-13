"""
app/graph/state.py
------------------
Defines the single shared TypedDict that flows through every node in the
LangGraph conversation graph.  Using a typed state keeps each node's
contract explicit and makes the graph easy to reason about.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal, TypedDict

from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages


class GraphState(TypedDict):
    # ── Conversation identity ─────────────────────────────────────────────
    conversation_id: str

    # ── Message history ───────────────────────────────────────────────────
    # `add_messages` reducer appends new messages rather than replacing them
    messages: Annotated[list[BaseMessage], add_messages]

    # ── HITL bookkeeping ──────────────────────────────────────────────────
    # When the LLM wants to call a HITL tool, we store the request here
    # and pause the graph until the user approves or rejects.
    pending_tool_call: dict[str, Any] | None   # {name, args, call_id}
    approval_id: str | None                    # PendingApproval DB row id
    approval_status: Literal["pending", "approved", "rejected"] | None

    # ── Tool result ───────────────────────────────────────────────────────
    tool_result: dict[str, Any] | None         # filled after approved exec

    # ── Flow control ─────────────────────────────────────────────────────
    # Signals the router where to go next
    next_action: Literal[
        "chat",
        "detect_tool",
        "request_approval",
        "wait_approval",
        "execute_tool",
        "summarise_tool",
        "end",
    ] | None