"use client";
import { useEffect, useRef, useState, useCallback } from "react";
import { Send, Loader2 } from "lucide-react";
import MessageBubble from "./MessageBubble";
import ApprovalCard from "./ApprovalCard";
import {
  getMessages,
  sendMessage,
  resolveApproval,
  type ChatMessage,
  type HITLInfo,
} from "@/lib/api";

interface Props {
  conversationId: string;
}

interface PendingHITL {
  info: HITLInfo;
  messageIndex: number;
}

export default function ChatWindow({ conversationId }: Props) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [pendingHITL, setPendingHITL] = useState<PendingHITL | null>(null);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);       // blocks input during send
  const [isPolling, setIsPolling] = useState(false);   // background tool running
  const [initialLoading, setInitialLoading] = useState(true);
  // Number of DB messages at the moment we kicked off background execution.
  // Polling stops when DB has more messages than this beyond non-hitl assistant ones.
  const pollingBaseRef = useRef<number | null>(null);
  const pollingTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);
  const mountedRef = useRef(true);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      if (pollingTimerRef.current) clearTimeout(pollingTimerRef.current);
    };
  }, []);

  // ── Load history ──────────────────────────────────────────────────────────
  useEffect(() => {
    let cancelled = false;
    setInitialLoading(true);
    setPendingHITL(null);
    setMessages([]);
    setIsPolling(false);
    pollingBaseRef.current = null;
    if (pollingTimerRef.current) clearTimeout(pollingTimerRef.current);

    getMessages(conversationId)
      .then((msgs) => { if (!cancelled) setMessages(msgs); })
      .catch(console.error)
      .finally(() => { if (!cancelled) setInitialLoading(false); });

    return () => { cancelled = true; };
  }, [conversationId]);

  // ── Auto-scroll ───────────────────────────────────────────────────────────
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, pendingHITL, sending, isPolling]);

  // ── Polling logic ─────────────────────────────────────────────────────────
  // Uses a ref for the base count so it's immune to stale closures.
  const schedulePoll = useCallback(() => {
    if (pollingTimerRef.current) clearTimeout(pollingTimerRef.current);
    pollingTimerRef.current = setTimeout(async () => {
      if (!mountedRef.current) return;
      const base = pollingBaseRef.current;
      if (base === null) return;

      try {
        const fresh = await getMessages(conversationId);
        if (!mountedRef.current) return;

        // Filter out system messages the same way the list renders them
        const visible = fresh.filter((m) => !m.extra?.system);

        // Look for any assistant message that isn't a HITL prompt and
        // appears after our baseline count in the raw (unfiltered) list.
        const newResult = fresh
          .slice(base)
          .find((m) => m.role === "assistant" && !m.extra?.hitl);

        if (newResult) {
          setMessages(visible);
          setIsPolling(false);
          pollingBaseRef.current = null;
        } else {
          // Not here yet — update messages anyway (user may have new msgs)
          setMessages(visible);
          schedulePoll(); // keep going
        }
      } catch {
        schedulePoll(); // retry on transient error
      }
    }, 1500);
  }, [conversationId]);

  // ── Send message ──────────────────────────────────────────────────────────
  const handleSend = useCallback(async () => {
    const text = input.trim();
    if (!text || sending) return;

    const userMsg: ChatMessage = {
      id: crypto.randomUUID(),
      role: "user",
      content: text,
      created_at: new Date().toISOString(),
    };
    setMessages((prev) => [...prev, userMsg]);
    setInput("");
    setSending(true);
    setPendingHITL(null);

    try {
      const resp = await sendMessage(text, conversationId);

      if (resp.hitl) {
        const assistantPrompt: ChatMessage = {
          id: crypto.randomUUID(),
          role: "assistant",
          content: `I need to use the **${resp.hitl.tool_name}** tool. ${resp.hitl.description}\n\nDo you approve?`,
          created_at: new Date().toISOString(),
        };
        setMessages((prev) => {
          setPendingHITL({ info: resp.hitl!, messageIndex: prev.length + 1 });
          return [...prev, assistantPrompt];
        });
      } else if (resp.reply) {
        setMessages((prev) => [
          ...prev,
          {
            id: crypto.randomUUID(),
            role: "assistant",
            content: resp.reply!,
            created_at: new Date().toISOString(),
          },
        ]);
      }
    } catch {
      setMessages((prev) => [
        ...prev,
        {
          id: crypto.randomUUID(),
          role: "assistant",
          content: "⚠️ Something went wrong. Please try again.",
          created_at: new Date().toISOString(),
        },
      ]);
    } finally {
      setSending(false);
    }
  }, [input, sending, conversationId]);

  // ── Approve / reject ──────────────────────────────────────────────────────
  const handleResolve = useCallback(
    async (approved: boolean) => {
      if (!pendingHITL) return;
      setSending(true);
      try {
        const resp = await resolveApproval(pendingHITL.info.approval_id, approved);
        setPendingHITL(null);

        if (!approved || !resp.background) {
          if (resp.reply) {
            setMessages((prev) => [
              ...prev,
              {
                id: crypto.randomUUID(),
                role: "assistant",
                content: resp.reply!,
                created_at: new Date().toISOString(),
              },
            ]);
          }
          setSending(false);
          return;
        }

        // Approved + background:
        // 1. Fetch current DB message count — this is our polling baseline.
        //    We want messages AFTER this point, so slice(dbCount).
        const currentDbMessages = await getMessages(conversationId);
        pollingBaseRef.current = currentDbMessages.length;

        // 2. Add the interim optimistic bubble
        const interimMsg: ChatMessage = {
          id: crypto.randomUUID(),
          role: "assistant",
          content: "✅ Approved! Running the tool in the background — feel free to keep chatting…",
          created_at: new Date().toISOString(),
        };
        setMessages((prev) => [...prev, interimMsg]);

        // 3. Unlock input immediately — user can chat while tool runs
        setSending(false);
        setIsPolling(true);

        // 4. Start polling
        schedulePoll();
      } catch {
        setSending(false);
      }
    },
    [pendingHITL, conversationId, schedulePoll]
  );

  function handleKey(e: React.KeyboardEvent) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  }

  // ── Render ────────────────────────────────────────────────────────────────
  return (
    <div className="flex flex-col h-full">
      <div className="flex-1 overflow-y-auto px-4 py-4 chat-scroll">
        {initialLoading && (
          <div className="flex justify-center mt-8">
            <Loader2 className="animate-spin text-gray-500" />
          </div>
        )}

        {!initialLoading && messages.length === 0 && (
          <div className="flex flex-col items-center justify-center h-full text-gray-500 gap-2">
            <p className="text-lg">👋 Start chatting!</p>
            <p className="text-sm">
              Ask me to search GitHub or look up a LinkedIn profile.
            </p>
          </div>
        )}

        {messages.map((msg) => (
          <MessageBubble key={msg.id} message={msg} />
        ))}

        {pendingHITL && (
          <ApprovalCard hitl={pendingHITL.info} onResolve={handleResolve} />
        )}

        {sending && !pendingHITL && (
          <div className="flex items-center gap-2 text-gray-400 text-sm mt-2">
            <div className="w-7 h-7 rounded-full bg-indigo-600 flex items-center justify-center text-xs font-bold flex-shrink-0">
              AI
            </div>
            <span className="animate-pulse">Thinking…</span>
          </div>
        )}

        {isPolling && (
          <div className="flex items-center gap-2 text-amber-400/70 text-xs mt-2 ml-9">
            <Loader2 size={12} className="animate-spin flex-shrink-0" />
            <span>Tool running in background — you can keep chatting…</span>
          </div>
        )}

        <div ref={bottomRef} />
      </div>

      {/* Input is only blocked during an active send, never during background polling */}
      <div className="border-t border-gray-800 p-4 flex gap-3 items-end">
        <textarea
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={handleKey}
          placeholder="Message… (Enter to send, Shift+Enter for newline)"
          rows={1}
          disabled={sending}
          className="flex-1 resize-none bg-gray-800 rounded-xl px-4 py-2.5 text-sm text-gray-100 placeholder-gray-500 focus:outline-none focus:ring-2 focus:ring-indigo-500 disabled:opacity-50 max-h-36 overflow-y-auto"
          style={{ lineHeight: "1.5" }}
          onInput={(e) => {
            const el = e.currentTarget;
            el.style.height = "auto";
            el.style.height = `${Math.min(el.scrollHeight, 144)}px`;
          }}
        />
        <button
          onClick={handleSend}
          disabled={sending || !input.trim()}
          className="p-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white transition disabled:opacity-40 flex-shrink-0"
        >
          {sending ? (
            <Loader2 size={18} className="animate-spin" />
          ) : (
            <Send size={18} />
          )}
        </button>
      </div>
    </div>
  );
}