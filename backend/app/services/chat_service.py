"""
app/services/chat_service.py
-----------------------------
The chat service is the single orchestration layer between:
  • FastAPI routes (thin HTTP adapters)
  • LangGraph (conversation graph)
  • DB CRUD helpers (persistence)

It owns the "business logic":
  - Starting or resuming conversations
  - Feeding messages into the graph
  - Detecting HITL interrupts and creating DB approval records
  - Resuming the graph after approval / rejection
  - Running approved tools as background tasks
"""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, timezone
from typing import Any

from langchain_core.messages import HumanMessage, AIMessage, ToolMessage
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import crud
from app.db.database import Conversation
from app.graph.graph_builder import get_graph
from app.graph.state import GraphState

logger = logging.getLogger(__name__)


# ── Helpers ───────────────────────────────────────────────────────────────────

def _extract_ai_text(messages: list) -> str:
    """Return the text content of the last AIMessage in a list."""
    for msg in reversed(messages):
        if isinstance(msg, AIMessage):
            if isinstance(msg.content, str):
                return msg.content
            if isinstance(msg.content, list):
                parts = [b.get("text", "") for b in msg.content if isinstance(b, dict)]
                return " ".join(parts)
    return ""


# ── Main service ──────────────────────────────────────────────────────────────

class ChatService:
    """Stateless service; a new instance per request is fine."""

    # ── Send a message ────────────────────────────────────────────────────

    async def send_message(
        self,
        db: AsyncSession,
        conversation_id: str,
        user_text: str,
    ) -> dict[str, Any]:
        """
        Process a user message through the LangGraph graph.

        Returns a dict with:
          • reply        – the assistant's text (if graph completed normally)
          • hitl         – dict with approval_id / tool_name / tool_args if
                           the graph paused for HITL
          • conversation_id
        """
        # Persist user message
        await crud.add_message(db, conversation_id, "user", user_text)

        graph = await get_graph()
        config = {"configurable": {"thread_id": conversation_id}}

        human_msg = HumanMessage(content=user_text)
        input_state: dict[str, Any] = {
            "messages": [human_msg],
            "conversation_id": conversation_id,
            "pending_tool_call": None,
            "approval_id": None,
            "approval_status": None,
            "tool_result": None,
            "next_action": None,
        }

        # Run the graph (may be interrupted for HITL)
        final_state = await graph.ainvoke(input_state, config=config)

        return await self._process_graph_output(db, conversation_id, final_state, config)

    # ── Process graph output / detect HITL interrupt ──────────────────────

    async def _process_graph_output(
        self,
        db: AsyncSession,
        conversation_id: str,
        state: dict[str, Any],
        config: dict,
    ) -> dict[str, Any]:
        graph = await get_graph()

        # Check if graph is suspended waiting for approval
        snapshot = await graph.aget_state(config)
        next_nodes = snapshot.next if snapshot else []

        if "request_approval" in next_nodes:
            # Graph interrupted – surface the HITL request
            pending = state.get("pending_tool_call")
            if pending:
                approval = await crud.create_approval(
                    db,
                    conversation_id=conversation_id,
                    tool_name=pending["name"],
                    tool_args=pending["args"],
                    call_id=pending.get("call_id"),
                )
                # Persist a system message so chat history shows the ask
                description = _tool_description(pending["name"], pending["args"])
                await crud.add_message(
                    db,
                    conversation_id,
                    "assistant",
                    f"I need to use the **{pending['name']}** tool to help you. "
                    f"{description}\n\nDo you approve this action?",
                    extra={"hitl": True, "approval_id": approval.id},
                )
                return {
                    "conversation_id": conversation_id,
                    "reply": None,
                    "hitl": {
                        "approval_id": approval.id,
                        "tool_name": pending["name"],
                        "tool_args": pending["args"],
                        "description": description,
                    },
                }

        # Normal completion
        reply_text = _extract_ai_text(state.get("messages", []))
        if reply_text:
            await crud.add_message(db, conversation_id, "assistant", reply_text)

        return {
            "conversation_id": conversation_id,
            "reply": reply_text or "I'm not sure how to respond to that.",
            "hitl": None,
        }

    # ── Resolve approval ──────────────────────────────────────────────────

    async def resolve_approval(
        self,
        db: AsyncSession,
        approval_id: str,
        approved: bool,
        background_tasks_add,  # FastAPI BackgroundTasks.add_task callable
    ) -> dict[str, Any]:
        """
        Called when the user clicks Approve or Reject in the frontend.

        If approved  → kick off the tool in a background task, then resume.
        If rejected  → resume the graph with rejection status immediately.
        """
        approval = await crud.get_approval(db, approval_id)
        if not approval:
            return {"error": "Approval not found"}
        if approval.status != "pending":
            return {"error": f"Approval already {approval.status}"}

        conversation_id = approval.conversation_id
        config = {"configurable": {"thread_id": conversation_id}}

        if not approved:
            # Reject path: update DB, resume graph with "rejected"
            await crud.resolve_approval(db, approval_id, "rejected")
            await crud.add_message(
                db,
                conversation_id,
                "user",
                "[User rejected the tool call]",
                extra={"system": True},
            )
            graph = await get_graph()
            # OpenAI requires a ToolMessage to follow any AIMessage with tool_calls.
            # Inject a dummy ToolMessage before the rejection notice.
            resume_state = {
                "approval_status": "rejected",
                "messages": [
                    ToolMessage(
                        content="Tool call was rejected by the user.",
                        tool_call_id=approval.call_id or approval_id,
                    ),
                    HumanMessage(
                        content="The user rejected the tool call. "
                        "Please let them know and continue the conversation helpfully."
                    ),
                ],
            }
            final = await graph.ainvoke(resume_state, config=config)
            reply = _extract_ai_text(final.get("messages", []))
            if reply:
                await crud.add_message(db, conversation_id, "assistant", reply)
            return {"conversation_id": conversation_id, "reply": reply, "hitl": None}

        # Approved path: mark as approved, run tool in background
        await crud.resolve_approval(db, approval_id, "approved")
        await crud.add_message(
            db,
            conversation_id,
            "user",
            "[User approved the tool call]",
            extra={"system": True},
        )

        # Flush and commit NOW so the HTTP session releases its write lock
        # before the background task opens its own session and writes to the DB.
        await db.commit()

        # Schedule background execution
        background_tasks_add(
            _execute_approved_tool,
            approval_id,
            conversation_id,
            approval.tool_name,
            approval.tool_args,
            approval.call_id,   # <-- add this
            config,
        )

        return {
            "conversation_id": conversation_id,
            "reply": "✅ Approved! Executing the tool in the background…",
            "hitl": None,
            "background": True,
        }

    # ── Get conversation history ──────────────────────────────────────────

    async def get_history(
        self, db: AsyncSession, conversation_id: str
    ) -> list[dict[str, Any]]:
        messages = await crud.get_messages(db, conversation_id)
        return [
            {
                "id": m.id,
                "role": m.role,
                "content": m.content,
                "extra": m.extra,
                "created_at": m.created_at.isoformat() if m.created_at else None,
            }
            for m in messages
            if not (m.extra or {}).get("system")  # hide internal system msgs
        ]


# ── Background task ────────────────────────────────────────────────────────────

async def _execute_approved_tool(
    approval_id: str,
    conversation_id: str,
    tool_name: str,
    tool_args: dict,
    call_id: str | None,   # <-- add this
    config: dict,
) -> None:
    """
    Background task: execute the approved tool, then resume the LangGraph
    graph so it can summarise the result for the user.
    This runs outside an HTTP request – create its own DB session.
    """
    from app.db.database import AsyncSessionLocal
    from app.tools.external_tools import TOOL_EXECUTORS

    logger.info("Background tool execution: %s %s", tool_name, tool_args)

    executor = TOOL_EXECUTORS.get(tool_name)
    if not executor:
        result = {"error": f"Unknown tool: {tool_name}"}
    else:
        try:
            result = await executor(**tool_args)
        except Exception as exc:
            logger.exception("Background tool error: %s", exc)
            result = {"error": str(exc)}

    # Persist result and resume graph
    async with AsyncSessionLocal() as db:
        await crud.resolve_approval(db, approval_id, "approved", result=result)

        graph = await get_graph()
        resume_state: dict[str, Any] = {
            "approval_status": "approved",
            "tool_result": result,
            "messages": [
                ToolMessage(
                    content=json.dumps(result, ensure_ascii=False),
                    tool_call_id=call_id or approval_id,  # use real LLM call_id
                )
            ],
        }
        try:
            final = await graph.ainvoke(resume_state, config=config)
            reply = _extract_ai_text(final.get("messages", []))
            if reply:
                await crud.add_message(db, conversation_id, "assistant", reply)
                logger.info("Background tool result summarised for %s", conversation_id)
        except Exception as exc:
            logger.exception("Graph resume error: %s", exc)
        await db.commit()


# ── Tool description helper ───────────────────────────────────────────────────

def _tool_description(name: str, args: dict) -> str:
    if name == "github_crawl_repo":
        return f"This will crawl the GitHub repository: **{args.get('repo_url', '')}**"
    if name == "github_search_repos":
        return f"This will search GitHub for: **{args.get('query', '')}**"
    if name == "linkedin_get_profile":
        return f"This will fetch the LinkedIn profile: **{args.get('profile_url', '')}**"
    return f"Args: {args}"