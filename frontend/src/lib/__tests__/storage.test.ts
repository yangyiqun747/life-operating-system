/**
 * Anonymous User Identity — Storage Tests
 *
 * Verifies:
 * - First visit generates anonymous_user_id
 * - Subsequent visits return same ID
 * - ID persists across browser restart (localStorage)
 * - Clear removes the ID
 */

import { describe, it, expect, beforeEach, vi } from "vitest";
import {
  getAnonymousUserId,
  ensureAnonymousUserId,
  clearAnonymousUserId,
} from "../storage";

describe("Anonymous User Identity — Storage", () => {
  beforeEach(() => {
    localStorage.clear();
  });

  it("should return null when no ID exists (first visit)", () => {
    expect(getAnonymousUserId()).toBeNull();
  });

  it("should generate and store an ID on first ensure", () => {
    const id = ensureAnonymousUserId();

    expect(id).toBeTruthy();
    expect(typeof id).toBe("string");
    expect(id.length).toBeGreaterThan(10);

    // Should be stored in localStorage
    expect(localStorage.getItem("hope_anonymous_user_id")).toBe(id);
  });

  it("should return same ID on subsequent calls (browser restart)", () => {
    const id1 = ensureAnonymousUserId();
    const id2 = ensureAnonymousUserId();

    expect(id1).toBe(id2);
  });

  it("should persist ID in localStorage", () => {
    ensureAnonymousUserId();

    // Simulate browser restart by clearing memory but keeping localStorage
    const stored = localStorage.getItem("hope_anonymous_user_id");
    expect(stored).toBeTruthy();

    // New call should return the stored value
    const id = ensureAnonymousUserId();
    expect(id).toBe(stored);
  });

  it("should clear ID when clearAnonymousUserId is called", () => {
    ensureAnonymousUserId();
    expect(localStorage.getItem("hope_anonymous_user_id")).toBeTruthy();

    clearAnonymousUserId();

    expect(localStorage.getItem("hope_anonymous_user_id")).toBeNull();
    expect(getAnonymousUserId()).toBeNull();
  });

  it("should generate unique IDs for different browsers", () => {
    // Simulate browser 1
    localStorage.clear();
    const id1 = ensureAnonymousUserId();

    // Simulate browser 2 (clear and generate new)
    localStorage.clear();
    const id2 = ensureAnonymousUserId();

    expect(id1).not.toBe(id2);
  });

  it("should generate UUID-like format when crypto.randomUUID is available", () => {
    // crypto.randomUUID is available in jsdom
    const id = ensureAnonymousUserId();

    // UUID v4 format: 8-4-4-4-12 hex chars
    expect(id).toMatch(
      /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i,
    );
  });
});
