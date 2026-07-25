"use client";

/**
 * MemoryExport — download button + format selector (§12.3, §4.3).
 *
 * Triggers a browser download of the user's memories as JSON or
 * Markdown. The backend sets Content-Disposition: attachment, so we
 * fetch the blob and hand it to the browser via an object URL.
 *
 * Default export tier is "core" (§6 — L2 temporary memories are only
 * exported when explicitly requested via the tier dropdown). This
 * preserves the §4.3 / C.13 constraint that L2 is not user-visible.
 *
 * No business logic — just a thin wrapper around the exportMemories
 * API client function.
 */

import { useState } from "react";
import { exportMemories, ApiError } from "@/lib/api";

interface MemoryExportProps {
  userId: string;
}

type ExportFormat = "json" | "markdown";
type ExportTier = "core" | "all";

export function MemoryExport({ userId }: MemoryExportProps) {
  const [format, setFormat] = useState<ExportFormat>("json");
  const [tier, setTier] = useState<ExportTier>("core");
  const [downloading, setDownloading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);

  const handleDownload = async () => {
    setDownloading(true);
    setError(null);
    setDone(false);
    try {
      const blob = await exportMemories(userId, format, tier);
      // Trigger a browser download via a synthetic <a> element.
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      const ext = format === "markdown" ? "md" : "json";
      const date = new Date().toISOString().slice(0, 10);
      a.download = `hope-memories-${date}.${ext}`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
      setDone(true);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? `导出失败 (${err.status})`
          : "导出失败，请稍后再试。",
      );
    } finally {
      setDownloading(false);
    }
  };

  return (
    <section className="p-4 rounded-lg border border-stone-200">
      <h2 className="text-sm font-medium text-stone-700 mb-1">导出我的记忆</h2>
      <p className="text-xs text-stone-500 mb-4">
        下载你的全部 L3 核心记忆与待确认候选。Markdown 适合阅读，JSON 适合备份。
      </p>

      <div className="flex flex-wrap items-center gap-3 mb-4">
        <label className="flex items-center gap-2 text-sm text-stone-600">
          <span className="text-xs text-stone-500">格式</span>
          <select
            value={format}
            onChange={(e) => setFormat(e.target.value as ExportFormat)}
            className="px-2 py-1 text-sm rounded-md border border-stone-300 bg-white focus:outline-none focus:border-stone-500"
          >
            <option value="json">JSON</option>
            <option value="markdown">Markdown</option>
          </select>
        </label>

        <label className="flex items-center gap-2 text-sm text-stone-600">
          <span className="text-xs text-stone-500">范围</span>
          <select
            value={tier}
            onChange={(e) => setTier(e.target.value as ExportTier)}
            className="px-2 py-1 text-sm rounded-md border border-stone-300 bg-white focus:outline-none focus:border-stone-500"
          >
            <option value="core">仅核心记忆 (L3)</option>
            <option value="all">全部 (含临时记忆 L2)</option>
          </select>
        </label>

        <button
          type="button"
          onClick={handleDownload}
          disabled={downloading}
          className="ml-auto px-4 py-2 text-sm rounded-full border border-stone-400 text-stone-700 bg-white hover:bg-stone-50 disabled:opacity-50 transition-colors"
        >
          {downloading ? "导出中…" : "↓ 下载"}
        </button>
      </div>

      {error && (
        <p className="text-xs text-red-500">{error}</p>
      )}
      {done && !error && (
        <p className="text-xs text-green-600">✓ 已开始下载。</p>
      )}

      {tier === "all" && (
        <p className="text-xs text-amber-600 mt-2">
          注意：临时记忆 (L2) 通常不会在面板中显示，仅在导出“全部”时包含。
        </p>
      )}
    </section>
  );
}
