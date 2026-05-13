"use client";
/**
 * components/ApprovalCard.tsx
 * ----------------------------
 * Renders the Approve / Reject buttons when the backend returns a HITL event.
 * Calls the parent's onResolve callback with the user's decision.
 */

import { useState } from "react";
import { CheckCircle, XCircle, Loader2, Terminal } from "lucide-react";
import type { HITLInfo } from "@/lib/api";

interface Props {
  hitl: HITLInfo;
  onResolve: (approved: boolean) => Promise<void>;
}

export default function ApprovalCard({ hitl, onResolve }: Props) {
  const [loading, setLoading] = useState(false);
  const [decided, setDecided] = useState<"approved" | "rejected" | null>(null);

  async function handle(approved: boolean) {
    setLoading(true);
    setDecided(approved ? "approved" : "rejected");
    await onResolve(approved);
    setLoading(false);
  }

  return (
    <div className="my-2 rounded-xl border border-amber-500/40 bg-amber-950/30 p-4 max-w-lg">
      {/* Header */}
      <div className="flex items-center gap-2 mb-2">
        <Terminal size={16} className="text-amber-400" />
        <span className="text-amber-400 font-semibold text-sm">
          Tool Approval Required
        </span>
      </div>

      {/* Tool info */}
      <p className="text-gray-300 text-sm mb-1">
        The assistant wants to run:{" "}
        <code className="bg-gray-800 px-1 rounded text-amber-300">
          {hitl.tool_name}
        </code>
      </p>
      <p className="text-gray-400 text-xs mb-3">{hitl.description}</p>

      {/* Args preview */}
      <pre className="text-xs bg-gray-900 rounded p-2 mb-4 overflow-x-auto text-gray-300">
        {JSON.stringify(hitl.tool_args, null, 2)}
      </pre>

      {/* Buttons */}
      {decided ? (
        <p
          className={`text-sm font-medium ${
            decided === "approved" ? "text-green-400" : "text-red-400"
          }`}
        >
          {decided === "approved" ? "✅ Approved" : "❌ Rejected"}
          {loading && (
            <Loader2 size={14} className="inline ml-2 animate-spin" />
          )}
        </p>
      ) : (
        <div className="flex gap-3">
          <button
            onClick={() => handle(true)}
            disabled={loading}
            className="flex items-center gap-1.5 px-4 py-1.5 rounded-lg bg-green-700 hover:bg-green-600 text-white text-sm font-medium transition disabled:opacity-50"
          >
            <CheckCircle size={15} />
            Approve
          </button>
          <button
            onClick={() => handle(false)}
            disabled={loading}
            className="flex items-center gap-1.5 px-4 py-1.5 rounded-lg bg-red-800 hover:bg-red-700 text-white text-sm font-medium transition disabled:opacity-50"
          >
            <XCircle size={15} />
            Reject
          </button>
        </div>
      )}
    </div>
  );
}