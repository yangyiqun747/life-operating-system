"use client";

/**
 * MemoryCard — single memory display (§12.3).
 *
 * Shows: type icon + label, content preview (first 120 chars),
 * importance bar (visual 0–1), and actions: Detail · Edit · Archive · Delete.
 *
 * Visual only — all actions are delegated to the parent via callbacks
 * so the parent (MemoryList) can coordinate state and refresh data.
 */

import { MemoryItem } from "@/lib/api";

// ── Type metadata — shared by MemoryCard and CandidateCard (§12.6) ──
// Emoji icons per the frozen spec. These are the canonical display
// labels for the 9 frozen memory types (architecture §2.4 / C1).

export const MEMORY_TYPE_META: Record<
  string,
  { icon: string; label: string }
> = {
  identity: { icon: "🪪", label: "身份认同" },
  value: { icon: "💎", label: "价值观" },
  situation: { icon: "📍", label: "处境" },
  concern: { icon: "💭", label: "关切" },
  goal: { icon: "🎯", label: "目标" },
  event: { icon: "📅", label: "经历" },
  relationship: { icon: "👥", label: "关系" },
  pattern: { icon: "🔄", label: "模式" },
  growth: { icon: "🌱", label: "成长" },
};

export function memoryTypeMeta(type: string): { icon: string; label: string } {
  return MEMORY_TYPE_META[type] || { icon: "📝", label: type };
}

interface MemoryCardProps {
  memory: MemoryItem;
  onDetail: (memory: MemoryItem) => void;
  onEdit: (memory: MemoryItem) => void;
  onArchive: (memory: MemoryItem) => void;
  onDelete: (memory: MemoryItem) => void;
}

export function MemoryCard({
  memory,
  onDetail,
  onEdit,
  onArchive,
  onDelete,
}: MemoryCardProps) {
  const { icon, label } = memoryTypeMeta(memory.memory_type);
  const preview =
    memory.content.length > 120
      ? memory.content.slice(0, 120) + "…"
      : memory.content;
  const importancePct = Math.round(
    Math.max(0, Math.min(1, memory.importance)) * 100,
  );

  return (
    <div className="p-4 rounded-lg border border-stone-200 hover:border-stone-300 transition-colors bg-white">
      {/* Header: type + importance */}
      <div className="flex items-center justify-between mb-2">
        <div className="flex items-center gap-2 text-sm text-stone-600">
          <span aria-hidden>{icon}</span>
          <span>{label}</span>
          {memory.user_edited && (
            <span className="text-xs text-stone-400">· 已编辑</span>
          )}
          {memory.safety_flag && (
            <span
              className="text-xs px-1.5 py-0.5 rounded bg-amber-50 text-amber-700"
              title="敏感内容 — 仅在你主动提及相关话题时才会被引用"
            >
              敏感
            </span>
          )}
        </div>
        <div className="flex items-center gap-2 text-xs text-stone-400">
          <span>重要性</span>
          <div className="w-16 h-1.5 rounded-full bg-stone-200 overflow-hidden">
            <div
              className="h-full bg-stone-500"
              style={{ width: `${importancePct}%` }}
            />
          </div>
          <span className="tabular-nums">{importancePct}%</span>
        </div>
      </div>

      {/* Content preview */}
      <button
        type="button"
        onClick={() => onDetail(memory)}
        className="block w-full text-left text-sm text-stone-700 leading-relaxed hover:text-stone-900 transition-colors"
      >
        {preview}
      </button>

      {/* Actions */}
      <div className="flex items-center gap-3 mt-3 text-xs">
        <button
          type="button"
          onClick={() => onDetail(memory)}
          className="text-stone-500 hover:text-stone-700 transition-colors"
        >
          详情
        </button>
        <button
          type="button"
          onClick={() => onEdit(memory)}
          className="text-stone-500 hover:text-stone-700 transition-colors"
        >
          编辑
        </button>
        {memory.status === "archived" ? (
          <button
            type="button"
            onClick={() => onArchive(memory)}
            className="text-stone-500 hover:text-stone-700 transition-colors"
          >
            取消归档
          </button>
        ) : (
          <button
            type="button"
            onClick={() => onArchive(memory)}
            className="text-stone-500 hover:text-stone-700 transition-colors"
          >
            归档
          </button>
        )}
        <button
          type="button"
          onClick={() => onDelete(memory)}
          className="text-stone-500 hover:text-red-500 transition-colors ml-auto"
        >
          删除
        </button>
      </div>
    </div>
  );
}
