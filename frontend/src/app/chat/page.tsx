"use client";

/**
 * Chat Page — The conversation experience.
 *
 * Receives the session_id from the landing page via query params.
 * Renders the ChatContainer which manages the full chat experience.
 */

import { useSearchParams, useRouter } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { ChatContainer } from "@/components/chat/ChatContainer";

/**
 * Inner component that uses useSearchParams.
 * Must be wrapped in Suspense for Next.js.
 */
function ChatContent() {
  const searchParams = useSearchParams();
  const router = useRouter();
  const sessionId = searchParams.get("session_id");
  const [ready, setReady] = useState(false);

  useEffect(() => {
    if (!sessionId) {
      router.replace("/");
      return;
    }
    setReady(true);
  }, [sessionId, router]);

  if (!ready) {
    return (
      <div className="flex-1 flex items-center justify-center">
        <p className="text-stone-400 text-sm">Loading...</p>
      </div>
    );
  }

  return (
    <div className="flex flex-col h-screen bg-[#fafaf8]">
      {/* Chat header — minimal, quiet */}
      <header className="border-b border-stone-100 bg-white px-4 py-3">
        <div className="max-w-2xl mx-auto flex items-center gap-3">
          <button
            onClick={() => router.push("/")}
            className="text-stone-400 hover:text-stone-600 transition-colors text-sm"
          >
            ← 离开
          </button>
          <span className="text-xs text-stone-300">|</span>
          <span className="text-xs text-stone-400">Hope</span>
        </div>
      </header>

      {/* Conversation area */}
      <div className="flex-1 overflow-hidden">
        <ChatContainer sessionId={sessionId!} />
      </div>
    </div>
  );
}

/**
 * Chat page with Suspense boundary for useSearchParams.
 */
export default function ChatPage() {
  return (
    <Suspense
      fallback={
        <div className="flex-1 flex items-center justify-center min-h-screen bg-[#fafaf8]">
          <p className="text-stone-400 text-sm">Loading...</p>
        </div>
      }
    >
      <ChatContent />
    </Suspense>
  );
}
