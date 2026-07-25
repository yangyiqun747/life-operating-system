"use client";

/**
 * /memory — Memory Panel entry point (§12.1).
 *
 * Renders the MemoryPanel with the current anonymous user's identity.
 * The page itself is a thin shell — all layout, tabs, and data loading
 * live inside MemoryPanel so the panel can be reused (e.g. embedded
 * in a future dashboard).
 *
 * No business logic here. The page only:
 *   1. Ensures an anonymous user ID exists (so memories can be scoped).
 *   2. Hands that ID to MemoryPanel.
 *   3. Provides a back-link to the landing page.
 */

import { useState, useEffect } from "react";
import Link from "next/link";
import { MemoryPanel } from "@/components/memory/MemoryPanel";
import { ensureAnonymousUserId } from "@/lib/storage";

export default function MemoryPage() {
  const [userId, setUserId] = useState<string | null>(null);

  useEffect(() => {
    // ensureAnonymousUserId is gated on window (SSR-safe).
    setUserId(ensureAnonymousUserId());
  }, []);

  return (
    <main className="flex-1 min-h-screen bg-[#fafaf8] text-[#2d2d2a]">
      <div className="max-w-4xl mx-auto px-6 py-8">
        {/* Header with back-link */}
        <header className="flex items-center justify-between mb-8">
          <Link
            href="/"
            className="text-sm text-stone-500 hover:text-stone-700 transition-colors"
          >
            ← 返回
          </Link>
          <h1 className="text-lg font-normal text-stone-700 tracking-wide">
            🧠 我的记忆
          </h1>
          <span className="w-10" />
        </header>

        {/* Panel — only rendered once we have a user ID (client-side). */}
        {userId ? (
          <MemoryPanel userId={userId} />
        ) : (
          <div className="flex justify-center py-16">
            <div className="flex gap-1.5">
              <span className="w-2 h-2 rounded-full bg-stone-300 animate-bounce" />
              <span
                className="w-2 h-2 rounded-full bg-stone-300 animate-bounce"
                style={{ animationDelay: "0.1s" }}
              />
              <span
                className="w-2 h-2 rounded-full bg-stone-300 animate-bounce"
                style={{ animationDelay: "0.2s" }}
              />
            </div>
          </div>
        )}
      </div>
    </main>
  );
}
