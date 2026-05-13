"""
app/api/schemas.py
------------------
All Pydantic v2 models used for request validation and response serialisation.
Keeping them in one file makes it easy to see the API surface at a glance.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Optional
from pydantic import BaseModel, Field


# ── Conversations ─────────────────────────────────────────────────────────────

class ConversationCreate(BaseModel):
    title: Optional[str] = None


class ConversationOut(BaseModel):
    id: str
    title: Optional[str]
    created_at: Optional[datetime]
    updated_at: Optional[datetime]

    model_config = {"from_attributes": True}


# ── Messages ──────────────────────────────────────────────────────────────────

class MessageOut(BaseModel):
    id: str
    role: str
    content: str
    extra: Optional[dict[str, Any]] = None
    created_at: Optional[str] = None


# ── Chat ──────────────────────────────────────────────────────────────────────

class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    conversation_id: Optional[str] = None  # if None a new conversation is created


class HITLInfo(BaseModel):
    approval_id: str
    tool_name: str
    tool_args: dict[str, Any]
    description: str


class ChatResponse(BaseModel):
    conversation_id: str
    reply: Optional[str] = None
    hitl: Optional[HITLInfo] = None
    background: bool = False


# ── Approvals ─────────────────────────────────────────────────────────────────

class ApprovalRequest(BaseModel):
    approved: bool


class ApprovalResponse(BaseModel):
    conversation_id: str
    reply: Optional[str] = None
    hitl: Optional[HITLInfo] = None
    background: bool = False