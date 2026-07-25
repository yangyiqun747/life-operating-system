import "@testing-library/jest-dom/vitest";
import { vi, afterEach } from "vitest";
import { cleanup } from "@testing-library/react";

// Cleanup after each test
afterEach(() => {
  cleanup();
});

// Mock next/navigation
const mockPush = vi.fn();
const mockReplace = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({
    push: mockPush,
    replace: mockReplace,
    back: vi.fn(),
    forward: vi.fn(),
    refresh: vi.fn(),
    prefetch: vi.fn(),
  }),
  useSearchParams: () => ({
    get: vi.fn((key: string) => {
      if (key === "session_id") return "test-session-id";
      return null;
    }),
  }),
  usePathname: () => "/chat",
}));

// Mock fetch
global.fetch = vi.fn();

// jsdom does not implement Element.prototype.scrollIntoView — stub it
// so components that auto-scroll on mount (e.g. ChatContainer) don't
// throw during tests.
if (!Element.prototype.scrollIntoView) {
  Element.prototype.scrollIntoView = vi.fn();
}

export { mockPush, mockReplace };
