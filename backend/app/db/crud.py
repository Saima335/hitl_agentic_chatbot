"""
app/db/crud.py
--------------
All database read/write operations live here (repository pattern).
No raw SQL leaks into routers or service layers.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import select, update, desc
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.database import Conversation, Message, PendingApproval


# ── Conversations ─────────────────────────────────────────────────────────────

async def create_conversation(db: AsyncSession, title: str | None = None) -> Conversation:
    conv = Conversation(id=str(uuid.uuid4()), title=title)
    db.add(conv)
    await db.flush()
    await db.refresh(conv)
    return conv


async def get_conversation(db: AsyncSession, conversation_id: str) -> Conversation | None:
    result = await db.execute(
        select(Conversation)
        .where(Conversation.id == conversation_id)
        .options(selectinload(Conversation.messages))
    )
    return result.scalar_one_or_none()


async def list_conversations(db: AsyncSession, limit: int = 50) -> list[Conversation]:
    result = await db.execute(
        select(Conversation).order_by(desc(Conversation.updated_at)).limit(limit)
    )
    return list(result.scalars().all())


async def update_conversation_title(
    db: AsyncSession, conversation_id: str, title: str
) -> None:
    await db.execute(
        update(Conversation)
        .where(Conversation.id == conversation_id)
        .values(title=title, updated_at=datetime.now(timezone.utc))
    )


# ── Messages ──────────────────────────────────────────────────────────────────

async def add_message(
    db: AsyncSession,
    conversation_id: str,
    role: str,
    content: str,
    extra: dict | None = None,
) -> Message:
    msg = Message(
        id=str(uuid.uuid4()),
        conversation_id=conversation_id,
        role=role,
        content=content,
        extra=extra,
    )
    db.add(msg)
    await db.flush()
    # bump conversation updated_at
    await db.execute(
        update(Conversation)
        .where(Conversation.id == conversation_id)
        .values(updated_at=datetime.now(timezone.utc))
    )
    return msg


async def get_messages(db: AsyncSession, conversation_id: str) -> list[Message]:
    result = await db.execute(
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.created_at)
    )
    return list(result.scalars().all())


# ── PendingApprovals ──────────────────────────────────────────────────────────

async def create_approval(
    db: AsyncSession,
    conversation_id: str,
    tool_name: str,
    tool_args: dict,
    call_id: str | None = None,
) -> PendingApproval:
    approval = PendingApproval(
        id=str(uuid.uuid4()),
        conversation_id=conversation_id,
        tool_name=tool_name,
        tool_args=tool_args,
        call_id=call_id,
        status="pending",
    )
    db.add(approval)
    await db.flush()
    await db.refresh(approval)
    return approval


async def get_approval(
    db: AsyncSession, approval_id: str
) -> PendingApproval | None:
    result = await db.execute(
        select(PendingApproval).where(PendingApproval.id == approval_id)
    )
    return result.scalar_one_or_none()


async def resolve_approval(
    db: AsyncSession,
    approval_id: str,
    status: str,  # "approved" | "rejected"
    result: dict | None = None,
) -> PendingApproval | None:
    approval = await get_approval(db, approval_id)
    if not approval:
        return None
    approval.status = status
    approval.result = result
    approval.resolved_at = datetime.now(timezone.utc)
    await db.flush()
    return approval


async def get_pending_approvals(
    db: AsyncSession, conversation_id: str
) -> list[PendingApproval]:
    result = await db.execute(
        select(PendingApproval)
        .where(
            PendingApproval.conversation_id == conversation_id,
            PendingApproval.status == "pending",
        )
        .order_by(PendingApproval.created_at)
    )
    return list(result.scalars().all())