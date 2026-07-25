/**
 * Sprint 5.2 PR-5 — Frontend Memory Panel component tests (§16.7).
 *
 * Verifies the 5 required frontend behaviors against the frozen spec:
 *   1. MemoryList renders MemoryCards for each memory
 *   2. CandidateCard shows Approve / Edit+Approve / Reject actions
 *   3. Empty state message renders when no data is available
 *   4. MemorySettings renders the memory toggle switch
 *   5. MemoryExport triggers a download when the button is clicked
 *
 * Per §12.6: no business logic in the frontend. These tests verify
 * rendering and that user interactions delegate to the API client —
 * they do NOT test business rules (those live in the backend).
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor, fireEvent } from "@testing-library/react";

// ── Mock the API module ────────────────────────────────────────────
// Each test picks the functions it needs to stub. importActual keeps
// the real type definitions and ApiError class available.

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual("@/lib/api");
  return {
    ...actual,
    listMemories: vi.fn(),
    deleteMemory: vi.fn(),
    archiveMemory: vi.fn(),
    unarchiveMemory: vi.fn(),
    updateMemory: vi.fn(),
    getMemory: vi.fn(),
    listCandidates: vi.fn(),
    approveCandidate: vi.fn(),
    rejectCandidate: vi.fn(),
    getMemorySettings: vi.fn(),
    updateMemorySettings: vi.fn(),
    exportMemories: vi.fn(),
  };
});

import {
  listMemories,
  listCandidates,
  approveCandidate,
  rejectCandidate,
  getMemorySettings,
  exportMemories,
  type MemoryItem,
  type CandidateItem,
  type MemorySettingsResponse,
} from "@/lib/api";

const mockListMemories = vi.mocked(listMemories);
const mockListCandidates = vi.mocked(listCandidates);
const mockApproveCandidate = vi.mocked(approveCandidate);
const mockRejectCandidate = vi.mocked(rejectCandidate);
const mockGetMemorySettings = vi.mocked(getMemorySettings);
const mockExportMemories = vi.mocked(exportMemories);

// ── Shared mock data ───────────────────────────────────────────────

const TEST_USER = "test-user-id";

function makeMemory(overrides: Partial<MemoryItem> = {}): MemoryItem {
  return {
    id: "mem-1",
    user_id: TEST_USER,
    content: "用户持续担心让父母失望",
    memory_type: "concern",
    memory_tier: "core",
    importance: 0.82,
    confidence: 0.75,
    status: "active",
    user_approved: true,
    user_edited: false,
    source_tier: "conversation",
    source_session_ids: ["sess-1"],
    retrieval_count: 5,
    created_at: "2026-07-05T10:00:00Z",
    updated_at: "2026-07-12T10:00:00Z",
    ...overrides,
  };
}

function makeCandidate(overrides: Partial<CandidateItem> = {}): CandidateItem {
  return {
    id: "cand-1",
    user_id: TEST_USER,
    proposed_content: "用户对失败的认知正在发生变化",
    proposed_type: "growth",
    proposed_tier: "core",
    source_text: "我以前觉得失败就是没达到别人期望",
    reason: "重要的认知转变",
    importance: 0.85,
    confidence: 0.7,
    status: "pending_review",
    safety_flag: false,
    source_session_ids: ["sess-1"],
    created_at: "2026-07-24T10:00:00Z",
    expires_at: "2026-07-31T10:00:00Z",
    ...overrides,
  };
}

function makeSettings(
  overrides: Partial<MemorySettingsResponse> = {},
): MemorySettingsResponse {
  return {
    memory_enabled: true,
    injection_budget: { l1: 200, l2: 300, l3: 400, total: 900 },
    limits: { l2_expiry_days: 30, l3_max_count: 100, l2_max_count: 150 },
    extraction: { l2_frequency: 1, l3_frequency: 5 },
    stats: { core_count: 18, pending_candidates: 3 },
    ...overrides,
  };
}

beforeEach(() => {
  vi.clearAllMocks();
});

// ── 1. MemoryList renders MemoryCards ──────────────────────────────

describe("MemoryList — rendering", () => {
  it("should render a MemoryCard for each memory", async () => {
    const { MemoryList } = await import("../MemoryList");
    mockListMemories.mockResolvedValueOnce({
      memories: [
        makeMemory({ id: "m1", content: "担心让父母失望", memory_type: "concern" }),
        makeMemory({
          id: "m2",
          content: "找到有意义的工作",
          memory_type: "goal",
          importance: 0.9,
        }),
      ],
      total: 2,
      limit: 200,
      offset: 0,
    });

    render(<MemoryList userId={TEST_USER} />);

    // Wait for the memories to load and render.
    await waitFor(() => {
      expect(screen.getByText("担心让父母失望")).toBeInTheDocument();
      expect(screen.getByText("找到有意义的工作")).toBeInTheDocument();
    });

    // Type group headers render (concern → 关切, goal → 目标).
    // Note: the type label also appears in the filter dropdown, so we
    // assert via getAllByText (≥1 match means the header rendered).
    expect(screen.getAllByText("关切").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("目标").length).toBeGreaterThanOrEqual(1);

    // listMemories was called with the core tier filter (§4.3 — L2
    // temporary memories are user-invisible).
    expect(mockListMemories).toHaveBeenCalledWith(
      TEST_USER,
      expect.objectContaining({ tier: "core" }),
    );
  });
});

// ── 2. CandidateCard shows approve/reject actions ──────────────────

describe("CandidateCard — actions", () => {
  it("should render Approve, Edit+Approve, and Reject buttons", async () => {
    const { CandidateCard } = await import("../CandidateCard");
    render(
      <CandidateCard
        candidate={makeCandidate()}
        userId={TEST_USER}
        onChange={vi.fn()}
      />,
    );

    // Three action buttons per §12.3.
    expect(screen.getByText("✓ 确认")).toBeInTheDocument();
    expect(screen.getByText("✎ 编辑后确认")).toBeInTheDocument();
    expect(screen.getByText("✗ 拒绝")).toBeInTheDocument();

    // Proposed content + source text render.
    expect(
      screen.getByText("用户对失败的认知正在发生变化"),
    ).toBeInTheDocument();
  });

  it("should call approveCandidate when the Approve button is clicked", async () => {
    const { CandidateCard } = await import("../CandidateCard");
    const onChange = vi.fn();
    mockApproveCandidate.mockResolvedValueOnce({
      status: "approved",
      candidate_id: "cand-1",
      memory_id: "new-mem-1",
    });

    render(
      <CandidateCard
        candidate={makeCandidate()}
        userId={TEST_USER}
        onChange={onChange}
      />,
    );

    fireEvent.click(screen.getByText("✓ 确认"));

    await waitFor(() => {
      expect(mockApproveCandidate).toHaveBeenCalledWith(
        "cand-1",
        TEST_USER,
        undefined,
      );
    });
  });

  it("should call rejectCandidate when the Reject button is clicked", async () => {
    const { CandidateCard } = await import("../CandidateCard");
    const onChange = vi.fn();
    mockRejectCandidate.mockResolvedValueOnce({
      status: "rejected",
      candidate_id: "cand-1",
    });

    render(
      <CandidateCard
        candidate={makeCandidate()}
        userId={TEST_USER}
        onChange={onChange}
      />,
    );

    fireEvent.click(screen.getByText("✗ 拒绝"));

    await waitFor(() => {
      expect(mockRejectCandidate).toHaveBeenCalledWith("cand-1", TEST_USER);
    });
  });
});

// ── 3. Empty state message ─────────────────────────────────────────

describe("Empty states", () => {
  it("should render the empty-state message when there are no candidates", async () => {
    const { CandidateList } = await import("../CandidateList");
    mockListCandidates.mockResolvedValueOnce({
      candidates: [],
      total: 0,
      pending_count: 0,
    });

    render(<CandidateList userId={TEST_USER} />);

    await waitFor(() => {
      expect(screen.getByText("暂无待确认记忆。")).toBeInTheDocument();
    });
  });

  it("should render the empty-state message when there are no memories", async () => {
    const { MemoryList } = await import("../MemoryList");
    mockListMemories.mockResolvedValueOnce({
      memories: [],
      total: 0,
      limit: 200,
      offset: 0,
    });

    render(<MemoryList userId={TEST_USER} />);

    await waitFor(() => {
      expect(
        screen.getByText("暂无记忆。继续对话，Hope 会逐渐了解你。"),
      ).toBeInTheDocument();
    });
  });
});

// ── 4. Memory toggle switch renders ────────────────────────────────

describe("MemorySettings — toggle switch", () => {
  it("should render the memory toggle switch with the correct aria state", async () => {
    const { MemorySettings } = await import("../MemorySettings");
    mockGetMemorySettings.mockResolvedValueOnce(makeSettings());

    render(<MemorySettings userId={TEST_USER} />);

    // The toggle is a button with role="switch" (§12.3).
    const toggle = await screen.findByRole("switch");
    expect(toggle).toBeInTheDocument();
    // memory_enabled=true in the mock → aria-checked should be true.
    expect(toggle).toHaveAttribute("aria-checked", "true");
    // Label reflects the enabled state.
    expect(screen.getByText("已启用")).toBeInTheDocument();
  });
});

// ── 5. Export button triggers download ─────────────────────────────

describe("MemoryExport — download", () => {
  it("should call exportMemories and start a download when the button is clicked", async () => {
    const { MemoryExport } = await import("../MemoryExport");

    // exportMemories returns a Blob; jsdom supports Blob.
    const blob = new Blob(["# Hope Memories"], { type: "text/markdown" });
    mockExportMemories.mockResolvedValueOnce(blob);

    // jsdom does not implement URL.createObjectURL — stub it.
    const createObjectURL = vi.fn(() => "blob:test-url");
    const revokeObjectURL = vi.fn();
    Object.defineProperty(URL, "createObjectURL", {
      value: createObjectURL,
      configurable: true,
    });
    Object.defineProperty(URL, "revokeObjectURL", {
      value: revokeObjectURL,
      configurable: true,
    });

    render(<MemoryExport userId={TEST_USER} />);

    const button = screen.getByText("↓ 下载");
    fireEvent.click(button);

    await waitFor(() => {
      expect(mockExportMemories).toHaveBeenCalledWith(
        TEST_USER,
        "json",
        "core",
      );
    });

    // The download flow creates an object URL from the blob.
    await waitFor(() => {
      expect(createObjectURL).toHaveBeenCalledWith(blob);
    });
  });
});
