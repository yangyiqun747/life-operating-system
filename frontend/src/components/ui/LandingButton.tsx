"use client";

/**
 * LandingButton — Client Component
 *
 * The "开始你的旅程" button on the landing page.
 * Creates a session via the backend API, then navigates to /chat.
 *
 * Uses "use client" because it needs:
 * - onClick handler
 * - useState for loading state
 * - useRouter for navigation
 */

import { useState, useCallback } from "react";
import { useRouter } from "next/navigation";
import { createSession } from "@/lib/api";

export function LandingButton() {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const router = useRouter();

  const handleBegin = useCallback(async () => {
    setLoading(true);
    setError(null);

    try {
      const session = await createSession();
      router.push(`/chat?session_id=${session.session_id}`);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "无法连接到服务器，请稍后再试。",
      );
      setLoading(false);
    }
  }, [router]);

  return (
    <div className="mt-12">
      <button
        onClick={handleBegin}
        disabled={loading}
        className="px-8 py-3 rounded-full border border-stone-300 text-stone-600 text-sm
                   bg-transparent hover:bg-stone-50 hover:border-stone-400
                   transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
      >
        {loading ? "连接中..." : "开始你的旅程"}
      </button>

      {error && (
        <p className="mt-3 text-sm text-red-400 max-w-xs mx-auto">{error}</p>
      )}
    </div>
  );
}
