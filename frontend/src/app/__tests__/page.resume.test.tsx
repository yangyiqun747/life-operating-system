/**
 * Session Resume — Frontend Tests
 *
 * Covers 4 scenarios:
 * 1. First visit creates anonymous identity
 * 2. Browser restart restores previous session
 * 3. New journey creates new session
 * 4. Multiple sessions supported
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor, fireEvent } from "@testing-library/react";

// Mock next/navigation
const mockPush = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: mockPush, replace: vi.fn() }),
}));

// Mock API
vi.mock("@/lib/api", () => ({
  createSession: vi.fn(),
  resumeSession: vi.fn(),
  ApiError: class ApiError extends Error {
    status: number;
    constructor(status: number, message: string) {
      super(message);
      this.status = status;
    }
  },
}));

// Mock storage
const mockGetAnonymousUserId = vi.fn();
const mockEnsureAnonymousUserId = vi.fn();

vi.mock("@/lib/storage", () => ({
  getAnonymousUserId: () => mockGetAnonymousUserId(),
  ensureAnonymousUserId: () => mockEnsureAnonymousUserId(),
  clearAnonymousUserId: vi.fn(),
}));

// Mock HealthCheck (no need to test it here)
vi.mock("@/components/ui/HealthCheck", () => ({
  HealthCheck: () => <div data-testid="health-check" />,
}));

import { createSession, resumeSession } from "@/lib/api";

const mockCreateSession = vi.mocked(createSession);
const mockResumeSession = vi.mocked(resumeSession);

describe("Session Resume — Landing Page", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    // Default: ensure returns a stable anonymous ID
    mockEnsureAnonymousUserId.mockReturnValue("anon-test-id-001");
  });

  // ---------------------------------------------------------------------------
  // Scenario 1: First visit creates anonymous identity
  // ---------------------------------------------------------------------------
  describe("Scenario 1: First Visit", () => {
    it("should call ensureAnonymousUserId on mount", async () => {
      mockResumeSession.mockResolvedValueOnce({
        session_id: null,
        last_activity: null,
        has_history: false,
      });

      const { default: LandingPage } = await import("../page");
      render(<LandingPage />);

      await waitFor(() => {
        expect(mockEnsureAnonymousUserId).toHaveBeenCalled();
      });
    });

    it("should call resumeSession with anonymous_user_id", async () => {
      mockEnsureAnonymousUserId.mockReturnValue("anon-first-visit");
      mockResumeSession.mockResolvedValueOnce({
        session_id: null,
        last_activity: null,
        has_history: false,
      });

      const { default: LandingPage } = await import("../page");
      render(<LandingPage />);

      await waitFor(() => {
        expect(mockResumeSession).toHaveBeenCalledWith("anon-first-visit");
      });
    });

    it("should show '开始新的旅程' button when no previous session", async () => {
      mockResumeSession.mockResolvedValueOnce({
        session_id: null,
        last_activity: null,
        has_history: false,
      });

      const { default: LandingPage } = await import("../page");
      render(<LandingPage />);

      await waitFor(() => {
        expect(screen.getByText("开始新的旅程")).toBeInTheDocument();
      });
    });

    it("should NOT show '继续上次的旅程' button on first visit", async () => {
      mockResumeSession.mockResolvedValueOnce({
        session_id: null,
        last_activity: null,
        has_history: false,
      });

      const { default: LandingPage } = await import("../page");
      render(<LandingPage />);

      await waitFor(() => {
        expect(screen.getByText("开始新的旅程")).toBeInTheDocument();
      });

      expect(screen.queryByText("继续上次的旅程")).not.toBeInTheDocument();
    });
  });

  // ---------------------------------------------------------------------------
  // Scenario 2: Browser restart restores previous session
  // ---------------------------------------------------------------------------
  describe("Scenario 2: Browser Restart", () => {
    it("should show '继续上次的旅程' when previous session exists", async () => {
      mockResumeSession.mockResolvedValueOnce({
        session_id: "previous-session-id",
        last_activity: "2026-07-18T10:00:00Z",
        has_history: true,
      });

      const { default: LandingPage } = await import("../page");
      render(<LandingPage />);

      await waitFor(() => {
        expect(screen.getByText("继续上次的旅程")).toBeInTheDocument();
      });
    });

    it("should redirect to previous session when '继续上次的旅程' clicked", async () => {
      mockResumeSession.mockResolvedValueOnce({
        session_id: "previous-session-123",
        last_activity: "2026-07-18T10:00:00Z",
        has_history: true,
      });

      const { default: LandingPage } = await import("../page");
      render(<LandingPage />);

      await waitFor(() => {
        expect(screen.getByText("继续上次的旅程")).toBeInTheDocument();
      });

      fireEvent.click(screen.getByText("继续上次的旅程"));

      expect(mockPush).toHaveBeenCalledWith(
        "/chat?session_id=previous-session-123",
      );
    });

    it("should show both buttons when session is resumable", async () => {
      mockResumeSession.mockResolvedValueOnce({
        session_id: "resumable-session",
        last_activity: "2026-07-18T10:00:00Z",
        has_history: true,
      });

      const { default: LandingPage } = await import("../page");
      render(<LandingPage />);

      await waitFor(() => {
        expect(screen.getByText("继续上次的旅程")).toBeInTheDocument();
        expect(screen.getByText("开始新的旅程")).toBeInTheDocument();
      });
    });
  });

  // ---------------------------------------------------------------------------
  // Scenario 3: New journey creates new session
  // ---------------------------------------------------------------------------
  describe("Scenario 3: New Journey", () => {
    it("should call createSession with anonymous_user_id when '开始新的旅程' clicked", async () => {
      mockEnsureAnonymousUserId.mockReturnValue("anon-new-journey");
      mockResumeSession.mockResolvedValueOnce({
        session_id: null,
        last_activity: null,
        has_history: false,
      });
      mockCreateSession.mockResolvedValueOnce({
        session_id: "new-session-id",
        created_at: "2026-07-18T10:00:00Z",
      });

      const { default: LandingPage } = await import("../page");
      render(<LandingPage />);

      await waitFor(() => {
        expect(screen.getByText("开始新的旅程")).toBeInTheDocument();
      });

      fireEvent.click(screen.getByText("开始新的旅程"));

      await waitFor(() => {
        expect(mockCreateSession).toHaveBeenCalledWith("anon-new-journey");
      });
    });

    it("should redirect to new session after creation", async () => {
      mockResumeSession.mockResolvedValueOnce({
        session_id: null,
        last_activity: null,
        has_history: false,
      });
      mockCreateSession.mockResolvedValueOnce({
        session_id: "brand-new-session",
        created_at: "2026-07-18T10:00:00Z",
      });

      const { default: LandingPage } = await import("../page");
      render(<LandingPage />);

      await waitFor(() => {
        expect(screen.getByText("开始新的旅程")).toBeInTheDocument();
      });

      fireEvent.click(screen.getByText("开始新的旅程"));

      await waitFor(() => {
        expect(mockPush).toHaveBeenCalledWith(
          "/chat?session_id=brand-new-session",
        );
      });
    });

    it("should show '连接中...' while creating session", async () => {
      mockResumeSession.mockResolvedValueOnce({
        session_id: null,
        last_activity: null,
        has_history: false,
      });
      mockCreateSession.mockImplementationOnce(
        () =>
          new Promise((resolve) =>
            setTimeout(
              () =>
                resolve({
                  session_id: "slow-session",
                  created_at: "2026-07-18T10:00:00Z",
                }),
              100,
            ),
          ),
      );

      const { default: LandingPage } = await import("../page");
      render(<LandingPage />);

      await waitFor(() => {
        expect(screen.getByText("开始新的旅程")).toBeInTheDocument();
      });

      fireEvent.click(screen.getByText("开始新的旅程"));

      await waitFor(() => {
        expect(screen.getByText("连接中...")).toBeInTheDocument();
      });
    });
  });

  // ---------------------------------------------------------------------------
  // Scenario 4: Multiple sessions supported
  // ---------------------------------------------------------------------------
  describe("Scenario 4: Multiple Sessions", () => {
    it("should create new session even when previous exists", async () => {
      mockEnsureAnonymousUserId.mockReturnValue("anon-multi");
      mockResumeSession.mockResolvedValueOnce({
        session_id: "old-session",
        last_activity: "2026-07-18T10:00:00Z",
        has_history: true,
      });
      mockCreateSession.mockResolvedValueOnce({
        session_id: "new-session-after-old",
        created_at: "2026-07-18T11:00:00Z",
      });

      const { default: LandingPage } = await import("../page");
      render(<LandingPage />);

      // Both buttons should be visible
      await waitFor(() => {
        expect(screen.getByText("继续上次的旅程")).toBeInTheDocument();
      });

      // Click "开始新的旅程" instead of resume
      fireEvent.click(screen.getByText("开始新的旅程"));

      await waitFor(() => {
        expect(mockCreateSession).toHaveBeenCalledWith("anon-multi");
        expect(mockPush).toHaveBeenCalledWith(
          "/chat?session_id=new-session-after-old",
        );
      });
    });

    it("should NOT call createSession on resume", async () => {
      mockResumeSession.mockResolvedValueOnce({
        session_id: "existing-session",
        last_activity: "2026-07-18T10:00:00Z",
        has_history: true,
      });

      const { default: LandingPage } = await import("../page");
      render(<LandingPage />);

      await waitFor(() => {
        expect(screen.getByText("继续上次的旅程")).toBeInTheDocument();
      });

      fireEvent.click(screen.getByText("继续上次的旅程"));

      // createSession should NOT be called when resuming
      expect(mockCreateSession).not.toHaveBeenCalled();
    });
  });

  // ---------------------------------------------------------------------------
  // Error handling
  // ---------------------------------------------------------------------------
  describe("Error Handling", () => {
    it("should show '开始新的旅程' when resume API fails", async () => {
      mockResumeSession.mockRejectedValueOnce(new Error("Network error"));

      const { default: LandingPage } = await import("../page");
      render(<LandingPage />);

      await waitFor(() => {
        expect(screen.getByText("开始新的旅程")).toBeInTheDocument();
      });

      expect(screen.queryByText("继续上次的旅程")).not.toBeInTheDocument();
    });

    it("should show error when createSession fails", async () => {
      mockResumeSession.mockResolvedValueOnce({
        session_id: null,
        last_activity: null,
        has_history: false,
      });
      mockCreateSession.mockRejectedValueOnce(new Error("Server error"));

      const { default: LandingPage } = await import("../page");
      render(<LandingPage />);

      await waitFor(() => {
        expect(screen.getByText("开始新的旅程")).toBeInTheDocument();
      });

      fireEvent.click(screen.getByText("开始新的旅程"));

      await waitFor(() => {
        expect(screen.getByText("Server error")).toBeInTheDocument();
      });
    });
  });
});
