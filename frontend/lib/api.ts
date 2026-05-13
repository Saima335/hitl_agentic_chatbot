/**
 * lib/api.ts
 * ----------
 * Thin typed wrapper around the FastAPI backend.
 * All fetch calls go through /api/* which Next.js rewrites to localhost:8000
 * in development (see next.config.ts).
 */

const BASE = "/api";

// ── Types ─────────────────────────────────────────────────────────────────────

export interface Conversation {
  id: string;
  title: string | null;
  created_at: string;
  updated_at: string;
}

export interface HITLInfo {
  approval_id: string;
  tool_name: string;
  tool_args: Record<string, unknown>;
  description: string;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant" | "system";
  content: string;
  extra?: {
    hitl?: boolean;
    approval_id?: string;
    system?: boolean;
  } | null;
  created_at: string | null;
}

export interface ChatResponse {
  conversation_id: string;
  reply: string | null;
  hitl: HITLInfo | null;
  background: boolean;
}

// ── Helpers ───────────────────────────────────────────────────────────────────

async function request<T>(
  path: string,
  options?: RequestInit
): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!res.ok) {
    const body = await res.text();
    throw new Error(`API ${res.status}: ${body}`);
  }
  return res.json() as Promise<T>;
}

// ── Conversations ─────────────────────────────────────────────────────────────

export const listConversations = () =>
  request<Conversation[]>("/conversations");

export const createConversation = (title?: string) =>
  request<Conversation>("/conversations", {
    method: "POST",
    body: JSON.stringify({ title: title ?? null }),
  });

export const getMessages = (conversationId: string) =>
  request<ChatMessage[]>(`/conversations/${conversationId}/messages`);

// ── Chat ──────────────────────────────────────────────────────────────────────

export const sendMessage = (
  message: string,
  conversationId: string
): Promise<ChatResponse> =>
  request<ChatResponse>("/chat", {
    method: "POST",
    body: JSON.stringify({ message, conversation_id: conversationId }),
  });

// ── Approvals ─────────────────────────────────────────────────────────────────

export const resolveApproval = (
  approvalId: string,
  approved: boolean
): Promise<ChatResponse> =>
  request<ChatResponse>(`/approvals/${approvalId}`, {
    method: "POST",
    body: JSON.stringify({ approved }),
  });