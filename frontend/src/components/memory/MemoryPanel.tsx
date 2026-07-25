"use client";

/**
 * MemoryPanel — the tabbed container for the Memory Panel (§12.3).
 *
 * Three tabs:
 *   · 记忆 (Memories)   — MemoryList grouped by type, with sort/filter
 *   · 待确认 (Candidates) — CandidateList with pending review cards
 *   · 设置 (Settings)    — MemorySettings + MemoryExport
 *
 * The panel is a pure container — it manages tab state and renders the
 * active sub-component. Each sub-component loads its own data and
 * handles its own loading/empty/error states.
 *
 * No business logic: the panel does not validate, transform, or
 * compute anything. It only routes user clicks to sub-components,
 * which in turn call the API client.
 */

import { useState, useCallback } from "react";
import { MemoryList } from "./MemoryList";
import { CandidateList } from "./CandidateList";
import { MemorySettings } from "./MemorySettings";
import { MemoryExport } from "./MemoryExport";
import { listCandidates } from "@/lib/api";

type Tab = "memories" | "candidates" | "settings";

interface MemoryPanelProps {
  userId: string;
}

export function MemoryPanel({ userId }: MemoryPanelProps) {
  const [tab, setTab] = useState<Tab>("memories");
  const [pendingCount, setPendingCount] = useState<number>(0);

  // Lightweight badge refresh — called when the Candidates tab is
  // selected so the badge reflects the latest pending count. The
  // CandidateList component owns its own full data; this is just for
  // the tab label.
  const refreshPendingCount = useCallback(async () => {
    try {
      const res = await listCandidates(userId, { limit: 1 });
      setPendingCount(res.pending_count);
    } catch {
      // Badge is non-critical — leave the previous value.
    }
  }, [userId]);

  // Refresh badge on mount and whenever the user navigates to the
  // candidates tab (approve/reject may have changed the count).
  // useState initializer is fine here because refreshPendingCount is
  // stable (useCallback with [userId]).

  return (
    <div className="bg-white rounded-lg border border-stone-200 overflow-hidden">
      {/* Tab bar */}
      <nav
        className="flex border-b border-stone-200"
        role="tablist"
        aria-label="Memory panel sections"
      >
        <TabButton
          label="记忆"
          active={tab === "memories"}
          onClick={() => setTab("memories")}
        />
        <TabButton
          label="待确认"
          badge={pendingCount > 0 ? pendingCount : undefined}
          active={tab === "candidates"}
          onClick={() => {
            setTab("candidates");
            void refreshPendingCount();
          }}
        />
        <TabButton
          label="设置"
          active={tab === "settings"}
          onClick={() => setTab("settings")}
        />
      </nav>

      {/* Tab content */}
      <div className="p-6">
        {tab === "memories" && <MemoryList userId={userId} />}
        {tab === "candidates" && (
          <CandidateList
            userId={userId}
            onChange={refreshPendingCount}
          />
        )}
        {tab === "settings" && (
          <div className="space-y-8">
            <MemorySettings userId={userId} />
            <MemoryExport userId={userId} />
          </div>
        )}
      </div>
    </div>
  );
}

// ── Tab button (internal) ──────────────────────────────────────────

interface TabButtonProps {
  label: string;
  active: boolean;
  onClick: () => void;
  badge?: number;
}

function TabButton({ label, active, onClick, badge }: TabButtonProps) {
  return (
    <button
      type="button"
      role="tab"
      aria-selected={active}
      onClick={onClick}
      className={
        "flex-1 px-4 py-3 text-sm transition-colors border-b-2 " +
        (active
          ? "border-stone-700 text-stone-700 font-medium"
          : "border-transparent text-stone-400 hover:text-stone-600")
      }
    >
      {label}
      {badge !== undefined && (
        <span className="ml-2 inline-flex items-center justify-center min-w-5 h-5 px-1.5 text-xs rounded-full bg-stone-700 text-white">
          {badge}
        </span>
      )}
    </button>
  );
}
