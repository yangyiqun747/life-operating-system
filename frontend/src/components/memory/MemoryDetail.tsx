"use client";

/**
 * MemoryDetail — full detail view + edit form (§12.4).
 *
 * Two modes:
 *   · "view" — read-only display with source trace, version chain,
 *              metadata, and action buttons (Edit · Archive · Delete).
 *   · "edit" — inline edit form (content, importance, confidence).
 *              Submitting calls onSubmit; the parent persists via the
 *              API and refreshes the list.
 *
 * Source trace (§2.7) and version chain (§2.8) come from the
 * GET /memory/{id} response — they are already attached by the API.
 * If the parent passes a memory without them (e.g. from a list
 * response), this component fetches the full detail on mount.
 */

import { useState, useEffect } from "react";
import {
  getMemory,
  getMemoryHistory,
  getMemorySources,
  deleteMemory,
  archiveMemory,
  unarchiveMemory,
  MemoryItem,
  MemoryVersion,
  MemorySourcesResponse,
  ApiError,
} from "@/lib/api";
import { memoryTypeMeta } from "./MemoryCard";

interface MemoryDetailProps {
  memory: MemoryItem;
  userId: string;
  mode: "view" | "edit";
  onClose: () => void;
  onEdited?: () => void;
  onSubmit?: (data: {
    content?: string;
    importance?: number;
    confidence?: number;
  }) => void | Promise<void>;
}

export function MemoryDetail({
  memory,
  userId,
  mode,
  onClose,
  onEdited,
  onSubmit,
}: MemoryDetailProps) {
  const [full, setFull] = useState<MemoryItem>(memory);
  const [history, setHistory] = useState<MemoryVersion[]>([]);
  const [sources, setSources] = useState<MemorySourcesResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(memory.version_chain === undefined);
  const [error, setError] = useState<string | null>(null);

  // Edit form state
  const [editContent, setEditContent] = useState(memory.content);
  const [editImportance, setEditImportance] = useState(String(memory.importance));
  const [editConfidence, setEditConfidence] = useState(String(memory.confidence));
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    // If the passed memory already has version_chain, it came from a
    // GET /memory/{id} call — no need to refetch. Otherwise fetch the
    // full detail + history + sources.
    if (memory.version_chain !== undefined) {
      setFull(memory);
      setLoading(false);
      return;
    }
    let cancelled = false;
    async function load() {
      setLoading(true);
      setError(null);
      try {
        const [detail, hist, src] = await Promise.all([
          getMemory(memory.id),
          getMemoryHistory(memory.id),
          getMemorySources(memory.id),
        ]);
        if (cancelled) return;
        setFull(detail);
        setHistory(hist.versions);
        setSources(src);
      } catch (err) {
        if (cancelled) return;
        setError(
          err instanceof ApiError
            ? `加载详情失败 (${err.status})`
            : "无法加载详情。",
        );
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    void load();
    return () => {
      cancelled = true;
    };
  }, [memory]);

  // ── Actions (view mode) ──────────────────────────────────────

  const handleArchive = async () => {
    try {
      if (full.status === "archived") {
        await unarchiveMemory(full.id, userId);
      } else {
        await archiveMemory(full.id, userId);
      }
      onEdited?.();
    } catch (err) {
      setError(
        err instanceof ApiError ? `操作失败 (${err.status})` : "操作失败。",
      );
    }
  };

  const handleDelete = async () => {
    if (!window.confirm("确定要删除这条记忆吗？")) return;
    try {
      await deleteMemory(full.id, userId);
      onEdited?.();
    } catch (err) {
      setError(
        err instanceof ApiError ? `删除失败 (${err.status})` : "删除失败。",
      );
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!onSubmit) return;
    setSubmitting(true);
    setError(null);
    try {
      const data: {
        content?: string;
        importance?: number;
        confidence?: number;
      } = {};
      if (editContent.trim() !== full.content) {
        data.content = editContent.trim();
      }
      const imp = parseFloat(editImportance);
      if (!Number.isNaN(imp) && imp !== full.importance) {
        data.importance = Math.max(0, Math.min(1, imp));
      }
      const conf = parseFloat(editConfidence);
      if (!Number.isNaN(conf) && conf !== full.confidence) {
        data.confidence = Math.max(0, Math.min(1, conf));
      }
      await onSubmit(data);
    } catch (err) {
      setError(
        err instanceof ApiError ? `保存失败 (${err.status})` : "保存失败。",
      );
    } finally {
      setSubmitting(false);
    }
  };

  const { icon, label } = memoryTypeMeta(full.memory_type);
  const importancePct = Math.round(
    Math.max(0, Math.min(1, full.importance)) * 100,
  );

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/30 p-4"
      role="dialog"
      aria-modal="true"
      onClick={onClose}
    >
      <div
        className="bg-white rounded-lg max-w-2xl w-full max-h-[85vh] overflow-y-auto p-6"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center gap-2 text-sm text-stone-600">
            <span aria-hidden>{icon}</span>
            <span>{label}</span>
            <span className="text-stone-300">·</span>
            <span>重要性 {importancePct}%</span>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="text-stone-400 hover:text-stone-600 text-xl leading-none"
            aria-label="关闭"
          >
            ×
          </button>
        </div>

        {error && (
          <div className="mb-4 p-3 rounded-md bg-red-50 text-sm text-red-600">
            {error}
          </div>
        )}

        {loading ? (
          <div className="py-12 text-center text-sm text-stone-400">
            加载中…
          </div>
        ) : mode === "edit" ? (
          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block text-xs text-stone-500 mb-1">
                内容
              </label>
              <textarea
                value={editContent}
                onChange={(e) => setEditContent(e.target.value)}
                rows={5}
                className="w-full text-sm px-3 py-2 rounded-md border border-stone-300 focus:outline-none focus:border-stone-500 resize-y"
              />
            </div>
            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className="block text-xs text-stone-500 mb-1">
                  重要性 (0–1)
                </label>
                <input
                  type="number"
                  step="0.01"
                  min="0"
                  max="1"
                  value={editImportance}
                  onChange={(e) => setEditImportance(e.target.value)}
                  className="w-full text-sm px-3 py-2 rounded-md border border-stone-300 focus:outline-none focus:border-stone-500"
                />
              </div>
              <div>
                <label className="block text-xs text-stone-500 mb-1">
                  置信度 (0–1)
                </label>
                <input
                  type="number"
                  step="0.01"
                  min="0"
                  max="1"
                  value={editConfidence}
                  onChange={(e) => setEditConfidence(e.target.value)}
                  className="w-full text-sm px-3 py-2 rounded-md border border-stone-300 focus:outline-none focus:border-stone-500"
                />
              </div>
            </div>
            <p className="text-xs text-stone-400">
              编辑会创建新版本，旧版本会被保留为历史记录。
            </p>
            <div className="flex justify-end gap-3 pt-2">
              <button
                type="button"
                onClick={onClose}
                className="px-4 py-2 text-sm text-stone-500 hover:text-stone-700"
              >
                取消
              </button>
              <button
                type="submit"
                disabled={submitting}
                className="px-4 py-2 text-sm rounded-full bg-stone-700 text-white hover:bg-stone-800 disabled:opacity-50"
              >
                {submitting ? "保存中…" : "保存"}
              </button>
            </div>
          </form>
        ) : (
          <div className="space-y-6">
            {/* Content */}
            <p className="text-sm text-stone-700 leading-relaxed whitespace-pre-wrap">
              {full.content}
            </p>

            {/* Source trace (§2.7) */}
            <section>
              <h3 className="text-xs font-medium text-stone-500 mb-2 border-b border-stone-200 pb-1">
                来源追溯
              </h3>
              {sources && sources.source_sessions && sources.source_sessions.length > 0 ? (
                <div className="space-y-1 text-sm text-stone-600">
                  {sources.source_sessions.map((s, i) => (
                    <div key={i}>
                      📝 会话 <code className="text-xs">{s.session_id}</code>
                    </div>
                  ))}
                  {sources.source_context && (
                    <p className="text-stone-500 mt-2">
                      提取背景: {sources.source_context}
                    </p>
                  )}
                </div>
              ) : (
                <p className="text-sm text-stone-400">
                  {full.source_tier === "user_created"
                    ? "由你手动创建。"
                    : "无来源记录。"}
                </p>
              )}
            </section>

            {/* Version history (§2.8) */}
            <section>
              <h3 className="text-xs font-medium text-stone-500 mb-2 border-b border-stone-200 pb-1">
                版本历史
              </h3>
              {history.length > 0 ? (
                <ul className="space-y-1 text-sm text-stone-600">
                  <li>
                    <span className="text-stone-700">v{(history.length + 1)} (当前)</span>
                    {full.user_edited && (
                      <span className="text-stone-400"> · 用户编辑</span>
                    )}
                  </li>
                  {history.map((v, i) => (
                    <li key={v.memory_id || i} className="text-stone-500">
                      v{(history.length - i)} · {v.change_type || "变更"}
                      {v.changed_at && (
                        <span className="text-stone-400">
                          {" "}· {new Date(v.changed_at).toLocaleDateString("zh-CN")}
                        </span>
                      )}
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-sm text-stone-400">原始版本，无编辑历史。</p>
              )}
            </section>

            {/* Metadata */}
            <section>
              <h3 className="text-xs font-medium text-stone-500 mb-2 border-b border-stone-200 pb-1">
                元数据
              </h3>
              <dl className="grid grid-cols-2 gap-y-1 text-sm">
                <dt className="text-stone-400">检索次数</dt>
                <dd className="text-stone-700">{full.retrieval_count} 次</dd>
                {full.last_retrieved_at && (
                  <>
                    <dt className="text-stone-400">最后检索</dt>
                    <dd className="text-stone-700">
                      {new Date(full.last_retrieved_at).toLocaleDateString("zh-CN")}
                    </dd>
                  </>
                )}
                <dt className="text-stone-400">创建时间</dt>
                <dd className="text-stone-700">
                  {new Date(full.created_at).toLocaleDateString("zh-CN")}
                </dd>
                <dt className="text-stone-400">来源</dt>
                <dd className="text-stone-700">
                  {full.source_tier === "user_created"
                    ? "用户创建"
                    : full.source_tier === "conversation"
                      ? "对话提取"
                      : full.source_tier}
                </dd>
              </dl>
            </section>

            {/* Actions */}
            <div className="flex items-center gap-3 pt-2 border-t border-stone-200">
              <button
                type="button"
                onClick={handleArchive}
                className="px-4 py-2 text-sm text-stone-600 hover:text-stone-800"
              >
                {full.status === "archived" ? "取消归档" : "📦 归档"}
              </button>
              <button
                type="button"
                onClick={handleDelete}
                className="px-4 py-2 text-sm text-stone-500 hover:text-red-500 ml-auto"
              >
                🗑 删除
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
