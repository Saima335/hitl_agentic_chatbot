"""
app/api/chat.py
---------------
Chat endpoints:

POST /chat                          – send a message (creates conversation if needed)
POST /approvals/{approval_id}       – approve or reject a pending tool call
"""

from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.db import crud
from app.services.chat_service import ChatService
from app.api.schemas import (
    ApprovalRequest,
    ApprovalResponse,
    ChatRequest,
    ChatResponse,
)

router = APIRouter(tags=["chat"])
_svc = ChatService()


@router.post("/chat", response_model=ChatResponse)
async def send_message(
    body: ChatRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    """
    Main chat endpoint.

    • If `conversation_id` is omitted a new conversation is created automatically.
    • Returns either a plain `reply` or a `hitl` block when the graph pauses
      waiting for tool approval.
    """
    # Auto-create conversation when the frontend doesn't pass one
    if not body.conversation_id:
        conv = await crud.create_conversation(db, title=None)
        conversation_id = conv.id
    else:
        conversation_id = body.conversation_id
        # Verify it exists
        conv = await crud.get_conversation(db, conversation_id)
        if not conv:
            raise HTTPException(status_code=404, detail="Conversation not found")

    result = await _svc.send_message(db, conversation_id, body.message)
    return ChatResponse(**result)


@router.post("/approvals/{approval_id}", response_model=ApprovalResponse)
async def resolve_approval(
    approval_id: str,
    body: ApprovalRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    """
    Approve or reject a pending HITL tool call.

    • `approved: true`  → runs the tool in a background task, then resumes
                          the graph to summarise the result.
    • `approved: false` → resumes the graph immediately with a rejection
                          message so the assistant can continue conversing.
    """
    result = await _svc.resolve_approval(
        db,
        approval_id=approval_id,
        approved=body.approved,
        background_tasks_add=background_tasks.add_task,
    )
    if "error" in result:
        raise HTTPException(status_code=400, detail=result["error"])
    return ApprovalResponse(**result)