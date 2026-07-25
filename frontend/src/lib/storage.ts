/**
 * Anonymous User Identity — localStorage-based persistence.
 *
 * Generates a unique anonymous_user_id on first visit and persists
 * it in localStorage so sessions can be resumed across browser restarts.
 *
 * This is NOT authentication — it's a lightweight identity for
 * associating sessions with a browser without requiring login.
 */

const STORAGE_KEY = "hope_anonymous_user_id";

/**
 * Get the anonymous user ID from localStorage.
 * Returns null if not set (first visit).
 */
export function getAnonymousUserId(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(STORAGE_KEY);
}

/**
 * Ensure an anonymous user ID exists in localStorage.
 * If it doesn't exist, generate one and store it.
 * Returns the ID (existing or newly created).
 */
export function ensureAnonymousUserId(): string {
  if (typeof window === "undefined") {
    // SSR fallback — should not be used, but prevents crashes
    return "ssr-fallback";
  }

  let id = localStorage.getItem(STORAGE_KEY);
  if (!id) {
    id = generateAnonymousUserId();
    localStorage.setItem(STORAGE_KEY, id);
  }
  return id;
}

/**
 * Generate a new anonymous user ID.
 * Uses crypto.randomUUID if available, falls back to a timestamp-based ID.
 */
function generateAnonymousUserId(): string {
  if (typeof crypto !== "undefined" && crypto.randomUUID) {
    return crypto.randomUUID();
  }

  // Fallback for older browsers
  const timestamp = Date.now().toString(36);
  const random = Math.random().toString(36).substring(2, 10);
  return `anon-${timestamp}-${random}`;
}

/**
 * Clear the anonymous user ID from localStorage.
 * Used for testing or when user explicitly resets identity.
 */
export function clearAnonymousUserId(): void {
  if (typeof window === "undefined") return;
  localStorage.removeItem(STORAGE_KEY);
}
