"use client";
/**
 * components/ConversationList.tsx
 * --------------------------------
 * Sidebar that lists all conversations and lets the user start a new one.
 * Calls the parent-supplied callbacks; contains no direct API calls.
 */

import { Plus, MessageSquare } from "lucide-react";
import type { Conversation } from "@/lib/api";

interface Props {
  conversations: Conversation[];
  activeId: string | null;
  onSelect: (id: string) => void;
  onNew: () => void;
}

function fmt(iso: string) {
  const d = new Date(iso);
  return d.toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

export default function ConversationList({
  conversations,
  activeId,
  onSelect,
  onNew,
}: Props) {
  return (
    <aside className="w-64 bg-gray-900 border-r border-gray-800 flex flex-col h-full">
      {/* Header */}
      <div className="p-4 border-b border-gray-800 flex items-center justify-between">
        <h1 className="font-semibold text-white">HITL Chatbot</h1>
        <button
          onClick={onNew}
          className="p-1.5 rounded-lg hover:bg-gray-700 text-gray-400 hover:text-white transition"
          title="New conversation"
        >
          <Plus size={18} />
        </button>
      </div>

      {/* List */}
      <nav className="flex-1 overflow-y-auto py-2">
        {conversations.length === 0 && (
          <p className="text-gray-500 text-xs text-center mt-6 px-4">
            No conversations yet.
            <br />
            Click + to start one.
          </p>
        )}
        {conversations.map((conv) => (
          <button
            key={conv.id}
            onClick={() => onSelect(conv.id)}
            className={`w-full text-left px-4 py-3 flex items-start gap-2 transition ${
              activeId === conv.id
                ? "bg-indigo-900/50 text-white"
                : "text-gray-400 hover:bg-gray-800 hover:text-white"
            }`}
          >
            <MessageSquare size={15} className="mt-0.5 flex-shrink-0" />
            <div className="flex-1 min-w-0">
              <p className="text-sm truncate">
                {conv.title ?? "New conversation"}
              </p>
              <p className="text-xs text-gray-500">{fmt(conv.updated_at)}</p>
            </div>
          </button>
        ))}
      </nav>

      {/* Footer hint */}
      <div className="p-4 border-t border-gray-800">
        <p className="text-xs text-gray-600 leading-relaxed">
          Try: "Search GitHub for LangGraph examples" or "Crawl
          github.com/langchain-ai/langgraph"
        </p>
      </div>
    </aside>
  );
}