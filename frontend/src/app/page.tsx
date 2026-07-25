"use client";

/**
 * LandingPage — The entry point with Session Resume.
 *
 * Lifecycle:
 * 1. On mount, check localStorage for anonymous_user_id
 * 2. If exists, call resume API to find previous session
 * 3. If session found → redirect to /chat?session_id=xxx
 * 4. If no session → show "开始新的旅程" button
 *
 * Two buttons:
 * - "继续旅程" (resume): only shown if resume found a session
 * - "开始新的旅程" (new): always available, creates fresh session
 */

import { useState, useEffect, useCallback } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { HealthCheck } from "@/components/ui/HealthCheck";
import {
  createSession,
  resumeSession,
  ApiError,
} from "@/lib/api";
import {
  ensureAnonymousUserId,
  getAnonymousUserId,
} from "@/lib/storage";

type LandingState = "checking" | "resumable" | "fresh";

export default function LandingPage() {
  const router = useRouter();
  const [state, setState] = useState<LandingState>("checking");
  const [resumedSessionId, setResumedSessionId] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Check for existing session on mount
  useEffect(() => {
    let cancelled = false;

    async function checkResume() {
      // Ensure anonymous user ID exists
      const anonymousId = ensureAnonymousUserId();

      try {
        const resume = await resumeSession(anonymousId);
        if (cancelled) return;

        if (resume.session_id) {
          setResumedSessionId(resume.session_id);
          setState("resumable");
        } else {
          setState("fresh");
        }
      } catch (err) {
        // If resume fails, still allow new session
        if (cancelled) return;
        setState("fresh");
      }
    }

    checkResume();
    return () => {
      cancelled = true;
    };
  }, []);

  // Resume previous session
  const handleResume = useCallback(() => {
    if (resumedSessionId) {
      router.push(`/chat?session_id=${resumedSessionId}`);
    }
  }, [resumedSessionId, router]);

  // Start a new journey
  const handleNewSession = useCallback(async () => {
    setLoading(true);
    setError(null);

    try {
      const anonymousId = ensureAnonymousUserId();
      const session = await createSession(anonymousId);
      router.push(`/chat?session_id=${session.session_id}`);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "无法连接到服务器，请稍后再试。",
      );
      setLoading(false);
    }
  }, [router]);

  // Loading state while checking resume
  if (state === "checking") {
    return (
      <main className="flex-1 flex flex-col items-center justify-center min-h-screen px-6 py-16 text-center bg-[#fafaf8]">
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
      </main>
    );
  }

  return (
    <main className="flex-1 flex flex-col items-center justify-center min-h-screen px-6 py-16 text-center bg-[#fafaf8]">
      {/* Memory panel link — top-right (§12.5). Visible to all users so
          they can review, edit, export, or delete what Hope remembers,
          even mid-journey. */}
      <Link
        href="/memory"
        className="absolute top-6 right-6 text-sm text-stone-400 hover:text-stone-600 transition-colors"
      >
        🧠 我的记忆
      </Link>

      {/* Core message */}
      <div className="max-w-lg">
        <h1 className="text-2xl md:text-3xl font-normal leading-relaxed text-stone-700 tracking-wide">
          有时候，我们不是没有答案
        </h1>
        <p className="mt-3 text-lg md:text-xl font-normal leading-relaxed text-stone-500">
          而是还没有真正理解自己
        </p>
      </div>

      {/* Divider */}
      <div className="mt-10 w-16 h-px bg-stone-300" />

      {/* Sub message */}
      <p className="mt-8 max-w-md text-sm leading-relaxed text-stone-400">
        Project Hope 陪你整理想法，理解经历，
        <br />
        慢慢找到属于自己的方向。
      </p>

      {/* Action buttons */}
      <div className="mt-12 flex flex-col items-center gap-4">
        {/* Resume button — only if previous session found */}
        {state === "resumable" && resumedSessionId && (
          <button
            onClick={handleResume}
            className="px-8 py-3 rounded-full border border-stone-400 text-stone-700 text-sm
                       bg-white hover:bg-stone-50 hover:border-stone-500
                       transition-colors"
          >
            继续上次的旅程
          </button>
        )}

        {/* New session button — always available */}
        <button
          onClick={handleNewSession}
          disabled={loading}
          className={
            state === "resumable"
              ? "px-8 py-3 rounded-full text-stone-400 text-sm hover:text-stone-600 transition-colors disabled:opacity-50"
              : "px-8 py-3 rounded-full border border-stone-300 text-stone-600 text-sm bg-transparent hover:bg-stone-50 hover:border-stone-400 transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
          }
        >
          {loading ? "连接中..." : "开始新的旅程"}
        </button>
      </div>

      {error && (
        <p className="mt-3 text-sm text-red-400 max-w-xs mx-auto">{error}</p>
      )}

      {/* Health check widget */}
      <HealthCheck />
    </main>
  );
}
