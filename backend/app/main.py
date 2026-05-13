"""
app/main.py
-----------
FastAPI application factory and lifespan handler.

Responsibilities:
  • Create all DB tables on startup via init_db()
  • Pre-warm the LangGraph graph so the first request isn't slow
  • Mount routers (conversations, chat)
  • Configure CORS so the Next.js frontend can reach the API
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.db.database import init_db
from app.graph.graph_builder import get_graph
from app.api import conversations, chat

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup / shutdown logic."""
    logger.info("Starting up – initialising database…")
    await init_db()

    logger.info("Pre-warming LangGraph…")
    await get_graph()

    logger.info("Ready ✓")
    yield

    logger.info("Shutting down…")


app = FastAPI(
    title="HITL Chatbot API",
    description="LangGraph-powered chatbot with Human-in-the-Loop tool approval",
    version="1.0.0",
    lifespan=lifespan,
)

# ── CORS ──────────────────────────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_url, "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Routers ───────────────────────────────────────────────────────────────────
app.include_router(conversations.router)
app.include_router(chat.router)


@app.get("/health", tags=["meta"])
async def health():
    return {"status": "ok"}