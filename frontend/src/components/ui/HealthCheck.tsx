"use client";

/**
 * HealthCheck — Client Component
 *
 * Calls the backend health endpoint and displays the result.
 * This proves that the frontend and backend are connected.
 *
 * Uses "use client" because it needs:
 * - useState (toggle state, status message)
 * - useEffect (fetch on mount)
 * - onClick handler
 */

import { useState, useEffect, useCallback } from "react";
import { checkHealth, HealthResponse } from "@/lib/api";

export function HealthCheck() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const doCheck = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const result = await checkHealth();
      setHealth(result);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Connection failed");
      setHealth(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    doCheck();
  }, [doCheck]);

  return (
    <div className="mt-8 p-4 rounded-lg border border-stone-200 bg-white/50 max-w-xs mx-auto">
      <div className="text-xs text-stone-400 mb-2 font-medium">
        System Status
      </div>

      {loading && (
        <p className="text-sm text-stone-500">Checking backend connection...</p>
      )}

      {error && (
        <div>
          <p className="text-sm text-red-500 mb-2">⚠ {error}</p>
          <button
            onClick={doCheck}
            className="text-xs text-stone-500 underline hover:text-stone-700"
          >
            Retry
          </button>
        </div>
      )}

      {health && (
        <div className="space-y-1">
          <div className="flex items-center gap-2">
            <span className="w-2 h-2 rounded-full bg-emerald-400 inline-block" />
            <span className="text-sm text-stone-600">
              {health.app} v{health.version}
            </span>
          </div>
          <p className="text-xs text-stone-400">
            Backend: {health.status === "ok" ? "Connected ✓" : "Unknown"}
          </p>
        </div>
      )}

      {!loading && !error && !health && (
        <p className="text-sm text-stone-400">No status available</p>
      )}
    </div>
  );
}
