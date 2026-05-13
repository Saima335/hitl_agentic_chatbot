"""
app/db/database.py
------------------
Async SQLAlchemy engine + session factory.  All DB access in the application
goes through `get_db()` (a FastAPI dependency) or the `AsyncSession` directly.

Tables created here:
  • conversations  – one row per chat session
  • messages       – every human/AI message in a conversation
  • pending_approvals – HITL tool-call approval requests
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Column, String, Text, DateTime, Boolean, ForeignKey, JSON
)
from sqlalchemy.ext.asyncio import (
    AsyncSession, async_sessionmaker, create_async_engine
)
from sqlalchemy.orm import DeclarativeBase, relationship

from app.core.config import settings


# ── Engine & Session ──────────────────────────────────────────────────────────

# engine = create_async_engine(
#     settings.database_url,
#     echo=False,
#     connect_args={"check_same_thread": False}
#     if "sqlite" in settings.database_url else {},
# )

from sqlalchemy import event

engine = create_async_engine(
    settings.database_url,
    echo=False,
    connect_args={"check_same_thread": False, "timeout": 30}
    if "sqlite" in settings.database_url else {},
)

# Enable WAL mode so multiple connections can read/write without locking
@event.listens_for(engine.sync_engine, "connect")
def set_wal_mode(dbapi_conn, connection_record):
    dbapi_conn.execute("PRAGMA journal_mode=WAL")
    dbapi_conn.execute("PRAGMA busy_timeout=30000")

AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
    autocommit=False,
)


# ── Base ORM class ────────────────────────────────────────────────────────────

class Base(DeclarativeBase):
    pass


# ── ORM Models ────────────────────────────────────────────────────────────────

def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Conversation(Base):
    __tablename__ = "conversations"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    title = Column(String(255), nullable=True)
    created_at = Column(DateTime(timezone=True), default=_utcnow)
    updated_at = Column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)

    messages = relationship(
        "Message", back_populates="conversation",
        cascade="all, delete-orphan", order_by="Message.created_at"
    )
    approvals = relationship(
        "PendingApproval", back_populates="conversation",
        cascade="all, delete-orphan"
    )


class Message(Base):
    __tablename__ = "messages"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    conversation_id = Column(
        String(36), ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False
    )
    role = Column(String(20), nullable=False)          # "user" | "assistant" | "system"
    content = Column(Text, nullable=False)
    extra = Column(JSON, nullable=True)                # store tool calls etc.
    created_at = Column(DateTime(timezone=True), default=_utcnow)

    conversation = relationship("Conversation", back_populates="messages")


class PendingApproval(Base):
    __tablename__ = "pending_approvals"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    conversation_id = Column(
        String(36), ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False
    )
    tool_name = Column(String(100), nullable=False)
    tool_args = Column(JSON, nullable=False)
    call_id = Column(String(200), nullable=True)   # original LLM tool_call_id
    status = Column(String(20), default="pending")
    result = Column(JSON, nullable=True)               # filled after execution
    created_at = Column(DateTime(timezone=True), default=_utcnow)
    resolved_at = Column(DateTime(timezone=True), nullable=True)

    conversation = relationship("Conversation", back_populates="approvals")


# ── Helpers ───────────────────────────────────────────────────────────────────

async def init_db() -> None:
    """Create all tables (called once at startup)."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def get_db():
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()   # no-op if already committed manually
        except Exception:
            await session.rollback()
            raise