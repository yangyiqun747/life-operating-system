"use client";

/**
 * Chat Page — The conversation experience.
 *
 * Session Lifecycle:
 * 1. If session_id exists in URL → load history, never create new session.
 * 2. If session_id is missing (after hydration) → redirect to landing page.
 * 3. Hydration-safe: waits for client mount before checking session_id,
 *    so useSearchParams() returning null during SSR does not trigger redirect.
 */

import { useSearchParams, useRouter } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { ChatContainer } from "@/components/chat/ChatContainer";

/**
 * Inner component that uses useSearchParams.
 * Must be wrapped in Suspense for Next.js.
 */
export function ChatContent() {
  const searchParams = useSearchParams();
  const router = useRouter();
  const sessionId = searchParams.get("session_id");
  const [mounted, setMounted] = useState(false);

  // Mark as mounted on client side — distinguishes SSR from real render
  useEffect(() => {
    setMounted(true);
  }, []);

  // Only redirect to landing if we're mounted (past hydration) and still no session_id
  useEffect(() => {
    if (mounted && !sessionId) {
      router.replace("/");
    }
  }, [mounted, sessionId, router]);

  // During SSR or before hydration completes, show loading
  // This prevents the redirect from firing on a false null
  if (!mounted) {
    return (
      <div className="flex-1 flex items-center justify-center min-h-screen bg-[#fafaf8]">
        <p className="text-stone-400 text-sm">Loading...</p>
      </div>
    );
  }

  // After mount, if no session_id, show loading while redirect happens
  if (!sessionId) {
    return (
      <div className="flex-1 flex items-center justify-center min-h-screen bg-[#fafaf8]">
        <p className="text-stone-400 text-sm">Redirecting...</p>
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
        <ChatContainer sessionId={sessionId} />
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
