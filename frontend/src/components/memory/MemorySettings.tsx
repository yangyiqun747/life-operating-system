"use client";

/**
 * MemorySettings — memory toggle switch + stats summary (§12.3, §4.4).
 *
 * The toggle calls PUT /api/v1/settings/memory, which flips the runtime
 * MEMORY_ENABLED flag in the backend. When OFF: all extraction stops,
 * all injection stops. Existing data is preserved — no deletion on
 * disable (architecture §7.5, C.16).
 *
 * Stats (core count + pending candidates) and budget info are
 * read-only displays of the backend's current configuration.
 */

import { useState, useEffect, useCallback } from "react";
import {
  getMemorySettings,
  updateMemorySettings,
  ApiError,
  MemorySettingsResponse,
} from "@/lib/api";

interface MemorySettingsProps {
  userId: string;
}

export function MemorySettings({ userId }: MemorySettingsProps) {
  const [settings, setSettings] = useState<MemorySettingsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [toggling, setToggling] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await getMemorySettings(userId);
      setSettings(res);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? `加载设置失败 (${err.status})`
          : "无法加载设置。",
      );
    } finally {
      setLoading(false);
    }
  }, [userId]);

  useEffect(() => {
    void load();
  }, [load]);

  const handleToggle = useCallback(async () => {
    if (!settings) return;
    setToggling(true);
    setError(null);
    setMessage(null);
    const next = !settings.memory_enabled;
    try {
      const res = await updateMemorySettings(userId, next);
      setSettings((prev) =>
        prev ? { ...prev, memory_enabled: res.memory_enabled } : prev,
      );
      setMessage(res.message);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? `切换失败 (${err.status})`
          : "切换失败，请稍后再试。",
      );
    } finally {
      setToggling(false);
    }
  }, [settings, userId]);

  if (loading) {
    return (
      <div className="flex justify-center py-8">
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

  if (!settings) {
    return (
      <div className="p-4 rounded-lg border border-stone-200">
        {error ? (
          <p className="text-sm text-red-500">{error}</p>
        ) : (
          <p className="text-sm text-stone-400">无法加载设置。</p>
        )}
      </div>
    );
  }

  const enabled = settings.memory_enabled;

  return (
    <section className="p-4 rounded-lg border border-stone-200">
      <h2 className="text-sm font-medium text-stone-700 mb-1">记忆系统</h2>
      <p className="text-xs text-stone-500 mb-4">
        关闭后，Hope 将停止提取和注入记忆，但已保存的数据会被完整保留。
        重新开启后会立即恢复。
      </p>

      {/* Toggle */}
      <div className="flex items-center justify-between py-2">
        <div>
          <p className="text-sm text-stone-700">
            {enabled ? "已启用" : "已关闭"}
          </p>
          {message && (
            <p className="text-xs text-stone-500 mt-1">{message}</p>
          )}
          {error && (
            <p className="text-xs text-red-500 mt-1">{error}</p>
          )}
        </div>
        <button
          type="button"
          role="switch"
          aria-checked={enabled}
          onClick={handleToggle}
          disabled={toggling}
          className={
            "relative inline-flex h-6 w-11 items-center rounded-full transition-colors disabled:opacity-50 " +
            (enabled ? "bg-stone-700" : "bg-stone-300")
          }
        >
          <span
            className={
              "inline-block h-4 w-4 transform rounded-full bg-white transition-transform " +
              (enabled ? "translate-x-6" : "translate-x-1")
            }
          />
        </button>
      </div>

      {/* Stats summary */}
      <div className="grid grid-cols-2 gap-4 mt-6 pt-4 border-t border-stone-200">
        <Stat label="核心记忆 (L3)" value={settings.stats.core_count} />
        <Stat label="待确认候选" value={settings.stats.pending_candidates} />
      </div>

      {/* Budget info (read-only) */}
      <div className="mt-6 pt-4 border-t border-stone-200">
        <h3 className="text-xs font-medium text-stone-500 mb-2">
          注入预算 (只读)
        </h3>
        <dl className="grid grid-cols-2 gap-y-1 text-xs">
          <dt className="text-stone-400">L1 当前会话</dt>
          <dd className="text-stone-700">
            {settings.injection_budget.l1} tokens
          </dd>
          <dt className="text-stone-400">L2 跨会话</dt>
          <dd className="text-stone-700">
            {settings.injection_budget.l2} tokens
          </dd>
          <dt className="text-stone-400">L3 长期核心</dt>
          <dd className="text-stone-700">
            {settings.injection_budget.l3} tokens
          </dd>
          <dt className="text-stone-400">总预算上限</dt>
          <dd className="text-stone-700">
            {settings.injection_budget.total} tokens
          </dd>
        </dl>
      </div>
    </section>
  );
}

function Stat({ label, value }: { label: string; value: number }) {
  return (
    <div>
      <p className="text-xs text-stone-400">{label}</p>
      <p className="text-2xl font-light text-stone-700 tabular-nums">
        {value}
      </p>
    </div>
  );
}
