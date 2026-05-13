"use client";
/**
 * app/page.tsx
 * ------------
 * Root page – two-column layout:
 *   Left  → ConversationList sidebar
 *   Right → ChatWindow (or empty state)
 *
 * Must be "use client" because it uses useState/useEffect/useCallback.
 */

import { useEffect, useState, useCallback } from "react";
import ConversationList from "@/components/ConversationList";
import ChatWindow from "@/components/ChatWindow";
import {
  listConversations,
  createConversation,
  type Conversation,
} from "@/lib/api";
import { MessageSquarePlus } from "lucide-react";

export default function Home() {
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);

  useEffect(() => {
    listConversations()
      .then((convs) => {
        setConversations(convs);
        if (convs.length > 0) setActiveId(convs[0].id);
      })
      .catch(console.error);
  }, []);

  const handleNew = useCallback(async () => {
    const conv = await createConversation();
    setConversations((prev) => [conv, ...prev]);
    setActiveId(conv.id);
  }, []);

  return (
    <div className="flex h-screen overflow-hidden">
      <ConversationList
        conversations={conversations}
        activeId={activeId}
        onSelect={setActiveId}
        onNew={handleNew}
      />

      <main className="flex-1 flex flex-col min-w-0">
        {activeId ? (
          <ChatWindow key={activeId} conversationId={activeId} />
        ) : (
          <div className="flex-1 flex flex-col items-center justify-center text-gray-500 gap-4">
            <MessageSquarePlus size={48} className="text-gray-700" />
            <p className="text-lg font-medium">No conversation selected</p>
            <button
              onClick={handleNew}
              className="px-5 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white text-sm font-medium transition"
            >
              Start new conversation
            </button>
          </div>
        )}
      </main>
    </div>
  );
}