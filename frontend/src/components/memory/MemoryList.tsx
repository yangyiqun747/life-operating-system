"use client";

/**
 * MemoryList — filterable list of L3 Core Memories grouped by type (§12.3).
 *
 * Shows: filter bar (type dropdown, sort dropdown, status filter) and
 * memories grouped by their 9 canonical types. Each group renders its
 * MemoryCards. Empty state shows a friendly message.
 *
 * Per architecture §4.3 / Appendix C.4, the Memory Panel only shows
 * L3 Core Memories (tier=core) — L2 temporary memories are user-invisible
 * and filtered out at the API layer.
 *
 * Data loading + error/loading/empty states live here. Actions (detail,
 * edit, archive, delete) are delegated to MemoryDetail / inline handlers
 * and refresh the list after completion.
 */

import { useState, useEffect, useCallback, useMemo } from "react";
import {
  listMemories,
  deleteMemory,
  archiveMemory,
  unarchiveMemory,
  updateMemory,
  MemoryItem,
  ApiError,
} from "@/lib/api";
import { MemoryCard, MEMORY_TYPE_META } from "./MemoryCard";
import { MemoryDetail } from "./MemoryDetail";

interface MemoryListProps {
  userId: string;
}

type SortField = "importance" | "created" | "updated";
type StatusFilter = "active" | "archived" | "all";

const TYPE_OPTIONS = [
  { value: "", label: "全部类型" },
  ...Object.entries(MEMORY_TYPE_META).map(([value, { label }]) => ({
    value,
    label,
  })),
];

export function MemoryList({ userId }: MemoryListProps) {
  const [memories, setMemories] = useState<MemoryItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Filter / sort state
  const [typeFilter, setTypeFilter] = useState<string>("");
  const [sortField, setSortField] = useState<SortField>("importance");
  const [statusFilter, setStatusFilter] = useState<StatusFilter>("active");

  // Detail modal state
  const [detailMemory, setDetailMemory] = useState<MemoryItem | null>(null);
  // Edit modal state (reuses MemoryDetail in edit mode)
  const [editMemory, setEditMemory] = useState<MemoryItem | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await listMemories(userId, {
        tier: "core",
        memory_type: typeFilter || undefined,
        status: statusFilter === "all" ? undefined : statusFilter,
        sort: sortField,
        order: "desc",
        limit: 200,
      });
      setMemories(res.memories);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? `加载失败 (${err.status})`
          : "无法加载记忆，请稍后再试。",
      );
    } finally {
      setLoading(false);
    }
  }, [userId, typeFilter, sortField, statusFilter]);

  useEffect(() => {
    void load();
  }, [load]);

  // Group memories by type for display.
  const grouped = useMemo(() => {
    const groups: Record<string, MemoryItem[]> = {};
    for (const m of memories) {
      const key = m.memory_type;
      if (!groups[key]) groups[key] = [];
      groups[key].push(m);
    }
    return groups;
  }, [memories]);

  // ── Actions ──────────────────────────────────────────────────

  const handleArchive = useCallback(
    async (memory: MemoryItem) => {
      try {
        if (memory.status === "archived") {
          await unarchiveMemory(memory.id, userId);
        } else {
          await archiveMemory(memory.id, userId);
        }
        await load();
      } catch (err) {
        setError(
          err instanceof ApiError
            ? `操作失败 (${err.status})`
            : "操作失败，请稍后再试。",
        );
      }
    },
    [userId, load],
  );

  const handleDelete = useCallback(
    async (memory: MemoryItem) => {
      if (!window.confirm("确定要删除这条记忆吗？删除后可在 30 天内恢复。")) {
        return;
      }
      try {
        await deleteMemory(memory.id, userId);
        await load();
      } catch (err) {
        setError(
          err instanceof ApiError
            ? `删除失败 (${err.status})`
            : "删除失败，请稍后再试。",
        );
      }
    },
    [userId, load],
  );

  const handleEditSubmit = useCallback(
    async (
      memory: MemoryItem,
      data: { content?: string; importance?: number; confidence?: number },
    ) => {
      try {
        await updateMemory(memory.id, {
          user_id: userId,
          ...data,
        });
        setEditMemory(null);
        await load();
      } catch (err) {
        setError(
          err instanceof ApiError
            ? `编辑失败 (${err.status})`
            : "编辑失败，请稍后再试。",
        );
      }
    },
    [userId, load],
  );

  // ── Render ───────────────────────────────────────────────────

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
      {/* Filter bar */}
      <div className="flex flex-wrap items-center gap-3 mb-6">
        <select
          value={typeFilter}
          onChange={(e) => setTypeFilter(e.target.value)}
          className="text-sm px-3 py-1.5 rounded-md border border-stone-300 bg-white text-stone-700 focus:outline-none focus:border-stone-500"
          aria-label="按类型筛选"
        >
          {TYPE_OPTIONS.map((opt) => (
            <option key={opt.value} value={opt.value}>
              {opt.label}
            </option>
          ))}
        </select>

        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value as StatusFilter)}
          className="text-sm px-3 py-1.5 rounded-md border border-stone-300 bg-white text-stone-700 focus:outline-none focus:border-stone-500"
          aria-label="按状态筛选"
        >
          <option value="active">活跃</option>
          <option value="archived">已归档</option>
          <option value="all">全部</option>
        </select>

        <select
          value={sortField}
          onChange={(e) => setSortField(e.target.value as SortField)}
          className="text-sm px-3 py-1.5 rounded-md border border-stone-300 bg-white text-stone-700 focus:outline-none focus:border-stone-500"
          aria-label="排序方式"
        >
          <option value="importance">按重要性</option>
          <option value="created">按创建时间</option>
          <option value="updated">按更新时间</option>
        </select>
      </div>

      {error && (
        <div className="mb-4 p-3 rounded-md bg-red-50 text-sm text-red-600">
          {error}
        </div>
      )}

      {/* Empty state */}
      {memories.length === 0 && !error && (
        <div className="py-12 text-center">
          <p className="text-stone-400 text-sm">
            暂无记忆。继续对话，Hope 会逐渐了解你。
          </p>
        </div>
      )}

      {/* Grouped memory lists */}
      <div className="space-y-8">
        {Object.entries(grouped).map(([type, items]) => {
          const { icon, label } =
            MEMORY_TYPE_META[type] || { icon: "📝", label: type };
          return (
            <section key={type}>
              <h2 className="flex items-center gap-2 text-sm text-stone-500 mb-3">
                <span aria-hidden>{icon}</span>
                <span>{label}</span>
                <span className="text-stone-300">·</span>
                <span className="text-stone-400">{items.length}</span>
              </h2>
              <div className="grid gap-3 sm:grid-cols-2">
                {items.map((m) => (
                  <MemoryCard
                    key={m.id}
                    memory={m}
                    onDetail={setDetailMemory}
                    onEdit={setEditMemory}
                    onArchive={handleArchive}
                    onDelete={handleDelete}
                  />
                ))}
              </div>
            </section>
          );
        })}
      </div>

      {/* Detail modal */}
      {detailMemory && (
        <MemoryDetail
          memory={detailMemory}
          userId={userId}
          mode="view"
          onClose={() => setDetailMemory(null)}
          onEdited={() => {
            setDetailMemory(null);
            void load();
          }}
        />
      )}

      {/* Edit modal */}
      {editMemory && (
        <MemoryDetail
          memory={editMemory}
          userId={userId}
          mode="edit"
          onClose={() => setEditMemory(null)}
          onSubmit={(data) => handleEditSubmit(editMemory, data)}
        />
      )}
    </div>
  );
}
