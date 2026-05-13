"""
app/graph/nodes.py
------------------
Every node in the LangGraph graph is defined here as a plain async function
that receives the current GraphState and returns a (partial) state update.

Node inventory
--------------
chat_node          – regular LLM conversation turn
detect_tool_node   – check if the LLM wants to call a HITL tool
request_approval_node – create a PendingApproval DB record, surface to UI
execute_tool_node  – run the approved tool asynchronously
summarise_tool_node – feed tool result back to LLM and get a user-friendly reply
"""

from __future__ import annotations

import json
import logging
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_openai import ChatOpenAI

from app.core.config import settings
from app.tools.external_tools import (
    HITL_TOOL_NAMES,
    LANGCHAIN_TOOL_SCHEMAS,
    TOOL_EXECUTORS,
    get_current_time,
)
from app.graph.state import GraphState

logger = logging.getLogger(__name__)

# ── LLM singleton ─────────────────────────────────────────────────────────────

def _get_llm() -> ChatOpenAI:
    return ChatOpenAI(
        model=settings.model_name,
        api_key=settings.openai_api_key,
        temperature=0.7,
        streaming=False,
    ).bind_tools(
        # Provide both HITL tools and safe tools as JSON schemas
        LANGCHAIN_TOOL_SCHEMAS + [get_current_time],  # type: ignore[list-item]
    )


SYSTEM_PROMPT = """You are a helpful AI assistant with access to GitHub and LinkedIn tools.

When a user asks you to:
- Search, explore, or analyse a GitHub repository → use `github_crawl_repo` or `github_search_repos`
- Look up a LinkedIn profile → use `linkedin_get_profile`
- Ask the current time → use `get_current_time`

For GitHub and LinkedIn tools you MUST call the appropriate tool function.
The system will automatically ask the user for approval before executing those tools.
Do NOT tell the user you cannot do something that the tools can handle.

Be conversational, helpful, and concise in responses.
"""


# ── Node: chat ────────────────────────────────────────────────────────────────

async def chat_node(state: GraphState) -> dict[str, Any]:
    """Standard chat turn.  The LLM decides whether to call a tool."""
    llm = _get_llm()
    messages = [SystemMessage(content=SYSTEM_PROMPT)] + state["messages"]

    response: AIMessage = await llm.ainvoke(messages)
    logger.debug("chat_node response: %s", response)

    return {
        "messages": [response],
        "pending_tool_call": None,
        "approval_id": None,
        "approval_status": None,
        "tool_result": None,
    }


# ── Node: detect_tool ─────────────────────────────────────────────────────────

async def detect_tool_node(state: GraphState) -> dict[str, Any]:
    """
    Inspect the last AIMessage.  If it contains a tool_call for a HITL tool,
    extract it and signal that approval is needed.  Safe tools are executed
    immediately here.
    """
    last_msg = state["messages"][-1]
    if not isinstance(last_msg, AIMessage):
        return {"next_action": "end"}

    tool_calls = getattr(last_msg, "tool_calls", None) or []
    if not tool_calls:
        return {"next_action": "end"}

    call = tool_calls[0]  # handle one tool at a time
    name = call["name"]
    args = call["args"]
    call_id = call["id"]

    # Safe tool: run immediately
    if name == "get_current_time":
        result = get_current_time.invoke({})
        tool_msg = ToolMessage(content=str(result), tool_call_id=call_id)
        return {
            "messages": [tool_msg],
            "next_action": "chat",  # go back to chat to incorporate result
        }

    # HITL tool: needs approval
    if name in HITL_TOOL_NAMES:
        return {
            "pending_tool_call": {"name": name, "args": args, "call_id": call_id},
            "next_action": "request_approval",
        }

    return {"next_action": "end"}


# ── Node: request_approval ────────────────────────────────────────────────────

async def request_approval_node(state: GraphState) -> dict[str, Any]:
    """
    Persist an approval request to the DB (via the service layer, not directly
    here so the node stays pure).  The approval_id is stored in state so that
    the API layer can look it up and notify the frontend.

    NOTE: The actual DB write happens in the service layer (chat_service.py)
    which wraps the graph.  Here we just surface the intent so the graph can
    halt and let the frontend show an Approve / Reject button.
    """
    # We simply signal "waiting" – the service layer creates the DB record
    # and returns a HITL event to the frontend.
    return {
        "next_action": "wait_approval",
        "approval_status": "pending",
    }


# ── Node: execute_tool ────────────────────────────────────────────────────────

async def execute_tool_node(state: GraphState) -> dict[str, Any]:
    """
    Called after the user approves the tool call.
    Runs the tool asynchronously and stores the result in state.
    """
    tool_call = state.get("pending_tool_call")
    if not tool_call:
        return {"next_action": "end"}

    name = tool_call["name"]
    args = tool_call["args"]
    call_id = tool_call["call_id"]

    executor = TOOL_EXECUTORS.get(name)
    if not executor:
        result = {"error": f"No executor found for tool '{name}'"}
    else:
        try:
            result = await executor(**args)
        except Exception as exc:
            logger.exception("Tool execution failed: %s", exc)
            result = {"error": str(exc)}

    tool_msg = ToolMessage(
        content=json.dumps(result, ensure_ascii=False),
        tool_call_id=call_id,
    )
    return {
        "messages": [tool_msg],
        "tool_result": result,
        "next_action": "summarise_tool",
    }


# ── Node: summarise_tool ──────────────────────────────────────────────────────

async def summarise_tool_node(state: GraphState) -> dict[str, Any]:
    """
    After tool execution, ask the LLM to produce a human-friendly summary
    of the result and continue the conversation.
    """
    llm = _get_llm()
    messages = [SystemMessage(content=SYSTEM_PROMPT)] + state["messages"]
    response: AIMessage = await llm.ainvoke(messages)
    return {
        "messages": [response],
        "pending_tool_call": None,
        "approval_id": None,
        "approval_status": None,
        "tool_result": None,
        "next_action": "end",
    }