"use client";

/**
 * CandidateCard — single pending candidate with approve/reject/edit (§12.3).
 *
 * Shows: proposed content, type + importance + confidence, reason
 * (why this was extracted), source text (the user's original words),
 * expiry countdown, safety flag indicator (if FLAGGED), and actions:
 *   ✓ Approve · ✎ Edit+Approve · ✗ Reject
 *
 * Optimistic UI: approve/reject update the card immediately and revert
 * on error. The Edit+Approve flow opens an inline textarea; submitting
 * calls approveCandidate with edited_content.
 */

import { useState, useCallback } from "react";
import {
  approveCandidate,
  rejectCandidate,
  CandidateItem,
  ApiError,
} from "@/lib/api";
import { memoryTypeMeta } from "./MemoryCard";

interface CandidateCardProps {
  candidate: CandidateItem;
  userId: string;
  onChange: () => void | Promise<void>;
}

export function CandidateCard({
  candidate,
  userId,
  onChange,
}: CandidateCardProps) {
  const [busy, setBusy] = useState<"approve" | "reject" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [editing, setEditing] = useState(false);
  const [editContent, setEditContent] = useState(candidate.proposed_content);

  const { icon, label } = memoryTypeMeta(candidate.proposed_type);
  const importancePct = Math.round(
    Math.max(0, Math.min(1, candidate.importance)) * 100,
  );

  // Expiry countdown (days remaining)
  const expiresAt = new Date(candidate.expires_at);
  const daysLeft = Math.max(
    0,
    Math.ceil((expiresAt.getTime() - Date.now()) / (1000 * 60 * 60 * 24)),
  );

  const handleApprove = useCallback(
    async (content?: string) => {
      setBusy("approve");
      setError(null);
      try {
        await approveCandidate(candidate.id, userId, content);
        await onChange();
      } catch (err) {
        setError(
          err instanceof ApiError
            ? `确认失败 (${err.status})`
            : "确认失败，请稍后再试。",
        );
      } finally {
        setBusy(null);
      }
    },
    [candidate.id, userId, onChange],
  );

  const handleReject = useCallback(async () => {
    setBusy("reject");
    setError(null);
    try {
      await rejectCandidate(candidate.id, userId);
      await onChange();
    } catch (err) {
      setError(
        err instanceof ApiError
          ? `拒绝失败 (${err.status})`
          : "拒绝失败，请稍后再试。",
      );
    } finally {
      setBusy(null);
    }
  }, [candidate.id, userId, onChange]);

  const handleSubmitEdit = (e: React.FormEvent) => {
    e.preventDefault();
    void handleApprove(editContent.trim() || undefined);
  };

  return (
    <div className="p-4 rounded-lg border border-stone-200 bg-white">
      {/* Header: type + importance + confidence + safety */}
      <div className="flex flex-wrap items-center gap-2 mb-2 text-sm text-stone-600">
        <span aria-hidden>{icon}</span>
        <span>{label}</span>
        <span className="text-stone-300">·</span>
        <span className="text-stone-500">重要性 {importancePct}%</span>
        <span className="text-stone-300">·</span>
        <span className="text-stone-500">
          置信度 {Math.round(candidate.confidence * 100)}%
        </span>
        {candidate.safety_flag && (
          <span
            className="px-1.5 py-0.5 rounded bg-amber-50 text-amber-700 text-xs"
            title="敏感内容 — 确认后不会被主动引用，仅在你主动提及相关话题时才会被使用"
          >
            ⚠ 敏感
          </span>
        )}
        <span className="ml-auto text-xs text-stone-400">
          {daysLeft}天后过期
        </span>
      </div>

      {/* Proposed content (or edit form) */}
      {editing ? (
        <form onSubmit={handleSubmitEdit} className="space-y-2">
          <textarea
            value={editContent}
            onChange={(e) => setEditContent(e.target.value)}
            rows={3}
            className="w-full text-sm px-3 py-2 rounded-md border border-stone-300 focus:outline-none focus:border-stone-500 resize-y"
          />
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => {
                setEditing(false);
                setEditContent(candidate.proposed_content);
              }}
              className="px-3 py-1 text-xs text-stone-500 hover:text-stone-700"
            >
              取消
            </button>
            <button
              type="submit"
              disabled={busy !== null}
              className="px-3 py-1 text-xs rounded-full bg-stone-700 text-white hover:bg-stone-800 disabled:opacity-50"
            >
              {busy === "approve" ? "保存中…" : "保存并确认"}
            </button>
          </div>
        </form>
      ) : (
        <p className="text-sm text-stone-700 leading-relaxed mb-2">
          {candidate.proposed_content}
        </p>
      )}

      {/* Reason + source */}
      {candidate.reason && (
        <p className="text-xs text-stone-500 mt-2">
          <span className="text-stone-400">原因:</span> {candidate.reason}
        </p>
      )}
      {candidate.source_text && (
        <p className="text-xs text-stone-500 mt-1 italic">
          <span className="text-stone-400 not-italic">原话:</span> “{candidate.source_text}”
        </p>
      )}

      {error && (
        <p className="mt-2 text-xs text-red-500">{error}</p>
      )}

      {/* Actions */}
      {!editing && (
        <div className="flex items-center gap-3 mt-3 text-xs">
          <button
            type="button"
            onClick={() => handleApprove()}
            disabled={busy !== null}
            className="px-3 py-1 rounded-full bg-stone-700 text-white hover:bg-stone-800 disabled:opacity-50"
          >
            {busy === "approve" ? "处理中…" : "✓ 确认"}
          </button>
          <button
            type="button"
            onClick={() => setEditing(true)}
            disabled={busy !== null}
            className="px-3 py-1 text-stone-600 hover:text-stone-800 disabled:opacity-50"
          >
            ✎ 编辑后确认
          </button>
          <button
            type="button"
            onClick={handleReject}
            disabled={busy !== null}
            className="px-3 py-1 text-stone-500 hover:text-red-500 ml-auto disabled:opacity-50"
          >
            {busy === "reject" ? "处理中…" : "✗ 拒绝"}
          </button>
        </div>
      )}
    </div>
  );
}
