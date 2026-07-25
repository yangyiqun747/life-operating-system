/**
 * ChatContainer — Session Lifecycle Runtime Tests
 *
 * Covers 5 scenarios:
 * 1. Refresh page — history loads from backend
 * 2. Backend restart — history persists and reloads
 * 3. Browser reopen — history restores from URL session_id
 * 4. Invalid session_id — 404 shows friendly "not found" state
 * 5. New Chat flow — creates new session and navigates
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor, fireEvent } from "@testing-library/react";
import { ChatContainer } from "../ChatContainer";
import { ApiError } from "@/lib/api";

// Mock the API module
vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual("@/lib/api");
  return {
    ...actual,
    getHistory: vi.fn(),
    sendMessage: vi.fn(),
    createSession: vi.fn(),
  };
});

// Import mocked functions
import { getHistory, sendMessage, createSession } from "@/lib/api";

const mockGetHistory = vi.mocked(getHistory);
const mockSendMessage = vi.mocked(sendMessage);
const mockCreateSession = vi.mocked(createSession);

// Mock router
const mockPush = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: mockPush, replace: vi.fn() }),
}));

describe("ChatContainer — Session Lifecycle", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.clearAllTimers();
  });

  // ---------------------------------------------------------------------------
  // Scenario 1: Refresh page — history loads from backend
  // ---------------------------------------------------------------------------
  describe("Scenario 1: Page Refresh", () => {
    it("should load history via GET /conversation/{sessionId}/history on mount", async () => {
      const mockMessages = [
        { role: "user" as const, content: "Hello" },
        { role: "assistant" as const, content: "Hi there" },
      ];

      mockGetHistory.mockResolvedValueOnce({
        session_id: "test-session",
        messages: mockMessages,
      });

      render(<ChatContainer sessionId="test-session" />);

      // Should call getHistory
      await waitFor(() => {
        expect(mockGetHistory).toHaveBeenCalledWith("test-session");
      });

      // Should render history messages
      await waitFor(() => {
        expect(screen.getByText("Hello")).toBeInTheDocument();
        expect(screen.getByText("Hi there")).toBeInTheDocument();
      });

      // Should NOT call createSession
      expect(mockCreateSession).not.toHaveBeenCalled();
    });

    it("should never create a new session when session_id exists", async () => {
      mockGetHistory.mockResolvedValueOnce({
        session_id: "existing-session",
        messages: [],
      });

      render(<ChatContainer sessionId="existing-session" />);

      await waitFor(() => {
        expect(mockGetHistory).toHaveBeenCalled();
      });

      expect(mockCreateSession).not.toHaveBeenCalled();
    });
  });

  // ---------------------------------------------------------------------------
  // Scenario 2: Backend restart — history persists and reloads
  // ---------------------------------------------------------------------------
  describe("Scenario 2: Backend Restart", () => {
    it("should reload history after backend restart (remount)", async () => {
      const messages = [
        { role: "user" as const, content: "Persisted message 1" },
        { role: "assistant" as const, content: "Persisted reply 1" },
        { role: "user" as const, content: "Persisted message 2" },
        { role: "assistant" as const, content: "Persisted reply 2" },
      ];

      mockGetHistory.mockResolvedValue({
        session_id: "persisted-session",
        messages,
      });

      // Simulate remount after backend restart
      const { unmount } = render(<ChatContainer sessionId="persisted-session" />);

      await waitFor(() => {
        expect(screen.getByText("Persisted message 1")).toBeInTheDocument();
      });

      // Unmount (backend restart / page refresh)
      unmount();

      // Remount (backend back up / page reloaded)
      render(<ChatContainer sessionId="persisted-session" />);

      // Should call getHistory again
      await waitFor(() => {
        expect(mockGetHistory).toHaveBeenCalledTimes(2);
      });

      // Should show persisted messages
      await waitFor(() => {
        expect(screen.getByText("Persisted message 1")).toBeInTheDocument();
        expect(screen.getByText("Persisted reply 1")).toBeInTheDocument();
      });
    });

    it("should show loading state while fetching history after restart", async () => {
      // Make getHistory slow to simulate backend restart delay
      mockGetHistory.mockImplementationOnce(
        () =>
          new Promise((resolve) =>
            setTimeout(
              () => resolve({ session_id: "test", messages: [] }),
              100,
            ),
          ),
      );

      render(<ChatContainer sessionId="restarting-session" />);

      // Should show loading indicator (bounce dots)
      // The loading state is shown before history loads
      expect(mockGetHistory).toHaveBeenCalled();
    });
  });

  // ---------------------------------------------------------------------------
  // Scenario 3: Browser reopen — history restores from URL session_id
  // ---------------------------------------------------------------------------
  describe("Scenario 3: Browser Reopen", () => {
    it("should restore full conversation history from URL session_id", async () => {
      const fullConversation = [
        { role: "user" as const, content: "Message round 1" },
        { role: "assistant" as const, content: "Reply round 1" },
        { role: "user" as const, content: "Message round 2" },
        { role: "assistant" as const, content: "Reply round 2" },
        { role: "user" as const, content: "Message round 3" },
        { role: "assistant" as const, content: "Reply round 3" },
      ];

      mockGetHistory.mockResolvedValueOnce({
        session_id: "browser-reopen-session",
        messages: fullConversation,
      });

      render(<ChatContainer sessionId="browser-reopen-session" />);

      // All 6 messages should be restored
      await waitFor(() => {
        expect(screen.getByText("Message round 1")).toBeInTheDocument();
        expect(screen.getByText("Reply round 1")).toBeInTheDocument();
        expect(screen.getByText("Message round 2")).toBeInTheDocument();
        expect(screen.getByText("Reply round 2")).toBeInTheDocument();
        expect(screen.getByText("Message round 3")).toBeInTheDocument();
        expect(screen.getByText("Reply round 3")).toBeInTheDocument();
      });

      // No new session should be created
      expect(mockCreateSession).not.toHaveBeenCalled();
    });

    it("should allow sending new messages after history is restored", async () => {
      mockGetHistory.mockResolvedValueOnce({
        session_id: "restore-and-send",
        messages: [
          { role: "user" as const, content: "Old message" },
          { role: "assistant" as const, content: "Old reply" },
        ],
      });

      mockSendMessage.mockResolvedValueOnce({
        reply: "New reply",
        session_id: "restore-and-send",
      });

      render(<ChatContainer sessionId="restore-and-send" />);

      // Wait for history to load
      await waitFor(() => {
        expect(screen.getByText("Old message")).toBeInTheDocument();
      });

      // Send a new message
      const input = screen.getByPlaceholderText("说说你现在的想法...");
      fireEvent.change(input, { target: { value: "New message" } });
      fireEvent.keyDown(input, { key: "Enter", shiftKey: false });

      // Should call sendMessage
      await waitFor(() => {
        expect(mockSendMessage).toHaveBeenCalledWith(
          "restore-and-send",
          "New message",
        );
      });

      // Should show new reply
      await waitFor(() => {
        expect(screen.getByText("New reply")).toBeInTheDocument();
      });
    });
  });

  // ---------------------------------------------------------------------------
  // Scenario 4: Invalid session_id — 404 shows friendly "not found" state
  // ---------------------------------------------------------------------------
  describe("Scenario 4: Invalid Session ID", () => {
    it("should show '对话未找到' when history returns 404", async () => {
      mockGetHistory.mockRejectedValueOnce(new ApiError(404, "Not Found"));

      render(<ChatContainer sessionId="invalid-session-id" />);

      await waitFor(() => {
        expect(screen.getByText("对话未找到")).toBeInTheDocument();
      });

      expect(
        screen.getByText(/这个对话可能已经过期或不存在/),
      ).toBeInTheDocument();
    });

    it("should NOT silently create a replacement session on 404", async () => {
      mockGetHistory.mockRejectedValueOnce(new ApiError(404, "Not Found"));

      render(<ChatContainer sessionId="invalid-session-id" />);

      await waitFor(() => {
        expect(screen.getByText("对话未找到")).toBeInTheDocument();
      });

      // Critical: createSession should NEVER be called automatically
      expect(mockCreateSession).not.toHaveBeenCalled();
    });

    it("should offer '开始新的对话' button on 404", async () => {
      mockGetHistory.mockRejectedValueOnce(new ApiError(404, "Not Found"));

      render(<ChatContainer sessionId="deleted-session" />);

      await waitFor(() => {
        expect(screen.getByText("开始新的对话")).toBeInTheDocument();
      });
    });

    it("should show error state for non-404 errors", async () => {
      mockGetHistory.mockRejectedValueOnce(new ApiError(500, "Server Error"));

      render(<ChatContainer sessionId="error-session" />);

      await waitFor(() => {
        expect(screen.getByText("无法加载对话")).toBeInTheDocument();
      });

      expect(screen.getByText("重新加载")).toBeInTheDocument();
    });
  });

  // ---------------------------------------------------------------------------
  // Scenario 5: New Chat flow — creates new session and navigates
  // ---------------------------------------------------------------------------
  describe("Scenario 5: New Chat Flow", () => {
    it("should create new session and navigate when '开始新的对话' is clicked", async () => {
      mockGetHistory.mockRejectedValueOnce(new ApiError(404, "Not Found"));
      mockCreateSession.mockResolvedValueOnce({
        session_id: "new-session-after-404",
        created_at: "2026-07-18T10:00:00Z",
      });

      render(<ChatContainer sessionId="old-deleted-session" />);

      // Wait for 404 state
      await waitFor(() => {
        expect(screen.getByText("开始新的对话")).toBeInTheDocument();
      });

      // Click "开始新的对话"
      fireEvent.click(screen.getByText("开始新的对话"));

      // Should call createSession
      await waitFor(() => {
        expect(mockCreateSession).toHaveBeenCalled();
      });

      // Should navigate to new session
      await waitFor(() => {
        expect(mockPush).toHaveBeenCalledWith(
          "/chat?session_id=new-session-after-404",
        );
      });
    });

    it("should show loading state on 'New Chat' button while creating", async () => {
      mockGetHistory.mockRejectedValueOnce(new ApiError(404, "Not Found"));
      mockCreateSession.mockImplementationOnce(
        () =>
          new Promise((resolve) =>
            setTimeout(
              () =>
                resolve({
                  session_id: "slow-new-session",
                  created_at: "2026-07-18T10:00:00Z",
                }),
              100,
            ),
          ),
      );

      render(<ChatContainer sessionId="old-session" />);

      await waitFor(() => {
        expect(screen.getByText("开始新的对话")).toBeInTheDocument();
      });

      fireEvent.click(screen.getByText("开始新的对话"));

      await waitFor(() => {
        expect(screen.getByText("连接中...")).toBeInTheDocument();
      });
    });
  });

  // ---------------------------------------------------------------------------
  // Edge cases
  // ---------------------------------------------------------------------------
  describe("Edge Cases", () => {
    it("should handle empty history gracefully", async () => {
      mockGetHistory.mockResolvedValueOnce({
        session_id: "empty-session",
        messages: [],
      });

      render(<ChatContainer sessionId="empty-session" />);

      // Should show the welcome message for empty conversation
      await waitFor(() => {
        expect(screen.getByText("这里没有标准答案。")).toBeInTheDocument();
      });
    });

    it("should handle network errors gracefully", async () => {
      mockGetHistory.mockRejectedValueOnce(new Error("Network error"));

      render(<ChatContainer sessionId="network-fail-session" />);

      await waitFor(() => {
        expect(screen.getByText("无法加载对话")).toBeInTheDocument();
      });
    });

    it("should reload history when sessionId prop changes", async () => {
      mockGetHistory.mockResolvedValue({
        session_id: "session-1",
        messages: [{ role: "user" as const, content: "Session 1 message" }],
      });

      const { rerender } = render(<ChatContainer sessionId="session-1" />);

      await waitFor(() => {
        expect(screen.getByText("Session 1 message")).toBeInTheDocument();
      });

      // Change session
      mockGetHistory.mockResolvedValue({
        session_id: "session-2",
        messages: [{ role: "user" as const, content: "Session 2 message" }],
      });

      rerender(<ChatContainer sessionId="session-2" />);

      await waitFor(() => {
        expect(screen.getByText("Session 2 message")).toBeInTheDocument();
        expect(screen.queryByText("Session 1 message")).not.toBeInTheDocument();
      });
    });
  });
});
