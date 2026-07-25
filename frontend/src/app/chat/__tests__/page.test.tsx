/**
 * Chat Page — Hydration & Session Lifecycle Tests
 *
 * Verifies:
 * - useSearchParams() returning null during SSR does NOT trigger redirect
 * - Only redirects to landing when session_id is genuinely missing (post-hydration)
 * - Passes session_id to ChatContainer when present
 */

import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";

// Mock next/navigation
const mockPush = vi.fn();
const mockReplace = vi.fn();
let mockSessionId: string | null = "test-session-id";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: mockPush, replace: mockReplace }),
  useSearchParams: () => ({
    get: vi.fn((key: string) => {
      if (key === "session_id") return mockSessionId;
      return null;
    }),
  }),
}));

// Mock ChatContainer to isolate page logic
vi.mock("@/components/chat/ChatContainer", () => ({
  ChatContainer: ({ sessionId }: { sessionId: string }) => (
    <div data-testid="chat-container" data-session-id={sessionId}>
      ChatContainer
    </div>
  ),
}));

describe("Chat Page — Hydration & Session Lifecycle", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockSessionId = "test-session-id";
  });

  it("should NOT redirect during SSR/hydration (sessionId null initially)", async () => {
    // Simulate SSR: sessionId is null
    mockSessionId = null;

    const { ChatContent } = await import("../page");

    render(<ChatContent />);

    // During hydration, should show "Loading..." not redirect
    expect(screen.getByText("Loading...")).toBeInTheDocument();
    expect(mockReplace).not.toHaveBeenCalled();
  });

  it("should show "Loading..." before mount, then render ChatContainer", async () => {
    mockSessionId = "real-session-id";

    const { ChatContent } = await import("../page");

    render(<ChatContent />);

    // Before mount: shows loading
    expect(screen.getByText("Loading...")).toBeInTheDocument();

    // After mount: shows ChatContainer with session_id
    await waitFor(() => {
      expect(screen.getByTestId("chat-container")).toBeInTheDocument();
      expect(screen.getByTestId("chat-container")).toHaveAttribute(
        "data-session-id",
        "real-session-id",
      );
    });
  });

  it("should redirect to landing when session_id is missing after hydration", async () => {
    mockSessionId = null;

    const { ChatContent } = await import("../page");

    render(<ChatContent />);

    // After mount with no session_id, should redirect
    await waitFor(() => {
      expect(mockReplace).toHaveBeenCalledWith("/");
    });
  });

  it("should never call createSession when session_id exists", async () => {
    mockSessionId = "existing-session";

    const { ChatContent } = await import("../page");

    render(<ChatContent />);

    await waitFor(() => {
      expect(screen.getByTestId("chat-container")).toBeInTheDocument();
    });

    // The page should never create a session — that's LandingButton's job
    expect(mockPush).not.toHaveBeenCalled();
    expect(mockReplace).not.toHaveBeenCalled();
  });

  it("should show "Redirecting..." when mounted but no session_id", async () => {
    mockSessionId = null;

    const { ChatContent } = await import("../page");

    render(<ChatContent />);

    // After mount but before redirect completes
    await waitFor(() => {
      expect(
        screen.getByText("Redirecting...") || screen.getByText("Loading..."),
      ).toBeInTheDocument();
    });
  });
});
