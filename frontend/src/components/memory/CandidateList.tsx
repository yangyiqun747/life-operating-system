"use client";

/**
 * CandidateList — pending L3 candidate memories awaiting review (§12.3).
 *
 * Loads candidates via GET /memory/candidates and renders one
 * CandidateCard per item. Calls onChange after approve/reject so the
 * parent (MemoryPanel) can refresh the pending-count badge.
 *
 * Empty state: "暂无待确认记忆。"
 */

import { useState, useEffect, useCallback } from "react";
import {
  listCandidates,
  ApiError,
  CandidateItem,
} from "@/lib/api";
import { CandidateCard } from "./CandidateCard";

interface CandidateListProps {
  userId: string;
  onChange?: () => void | Promise<void>;
}

export function CandidateList({ userId, onChange }: CandidateListProps) {
  const [candidates, setCandidates] = useState<CandidateItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await listCandidates(userId, { limit: 100 });
      setCandidates(res.candidates);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? `加载失败 (${err.status})`
          : "无法加载待确认记忆。",
      );
    } finally {
      setLoading(false);
    }
  }, [userId]);

  useEffect(() => {
    void load();
  }, [load]);

  const handleChange = useCallback(async () => {
    await load();
    if (onChange) await onChange();
  }, [load, onChange]);

  if (loading) {
    return (
      <div className="flex justify-center py-12">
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
    );
  }

  return (
    <div>
      {error && (
        <div className="mb-4 p-3 rounded-md bg-red-50 text-sm text-red-600">
          {error}
        </div>
      )}

      {candidates.length === 0 && !error ? (
        <div className="py-12 text-center">
          <p className="text-stone-400 text-sm">暂无待确认记忆。</p>
        </div>
      ) : (
        <div className="grid gap-3">
          {candidates.map((c) => (
            <CandidateCard
              key={c.id}
              candidate={c}
              userId={userId}
              onChange={handleChange}
            />
          ))}
        </div>
      )}
    </div>
  );
}
