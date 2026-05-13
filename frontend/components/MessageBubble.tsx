"use client";
/**
 * components/MessageBubble.tsx
 * -----------------------------
 * Renders a single chat message with role-based styling.
 * Assistant messages support basic markdown via react-markdown.
 */

import ReactMarkdown from "react-markdown";
import type { ChatMessage } from "@/lib/api";

interface Props {
  message: ChatMessage;
}

export default function MessageBubble({ message }: Props) {
  const isUser = message.role === "user";
  const isSystem = message.extra?.system;

  if (isSystem) return null; // hide internal system messages

  return (
    <div className={`flex ${isUser ? "justify-end" : "justify-start"} mb-3`}>
      {/* Avatar dot */}
      {!isUser && (
        <div className="w-7 h-7 rounded-full bg-indigo-600 flex items-center justify-center text-xs font-bold mr-2 mt-1 flex-shrink-0">
          AI
        </div>
      )}

      <div
        className={`max-w-[75%] rounded-2xl px-4 py-2.5 text-sm leading-relaxed ${
          isUser
            ? "bg-indigo-600 text-white rounded-tr-sm"
            : "bg-gray-800 text-gray-100 rounded-tl-sm"
        }`}
      >
        {isUser ? (
          <p className="whitespace-pre-wrap">{message.content}</p>
        ) : (
          <ReactMarkdown
            components={{
              code: ({ children }) => (
                <code className="bg-gray-900 px-1 rounded text-amber-300 text-xs">
                  {children}
                </code>
              ),
              pre: ({ children }) => (
                <pre className="bg-gray-900 rounded p-2 my-1 overflow-x-auto text-xs">
                  {children}
                </pre>
              ),
              a: ({ href, children }) => (
                <a
                  href={href}
                  target="_blank"
                  rel="noreferrer"
                  className="text-indigo-400 underline"
                >
                  {children}
                </a>
              ),
            }}
          >
            {message.content}
          </ReactMarkdown>
        )}
      </div>

      {isUser && (
        <div className="w-7 h-7 rounded-full bg-gray-600 flex items-center justify-center text-xs font-bold ml-2 mt-1 flex-shrink-0">
          You
        </div>
      )}
    </div>
  );
}