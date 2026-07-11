/**
 * Project Hope — API Client
 *
 * Central place for all backend API calls.
 * Each endpoint has a typed function.
 */

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

/**
 * Base fetch wrapper for the Project Hope API.
 */
async function apiFetch<T>(path: string, options?: RequestInit): Promise<T> {
  const url = `${API_BASE_URL}${path}`;
  const response = await fetch(url, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...options?.headers,
    },
  });

  if (!response.ok) {
    const errorText = await response.text();
    throw new Error(errorText || `API error: ${response.status}`);
  }

  return response.json() as Promise<T>;
}

// ---------------------------------------------------------------------------
// Health
// ---------------------------------------------------------------------------

export interface HealthResponse {
  status: string;
  app: string;
  version: string;
}

export async function checkHealth(): Promise<HealthResponse> {
  return apiFetch<HealthResponse>("/api/v1/health");
}

// ---------------------------------------------------------------------------
// Session
// ---------------------------------------------------------------------------

export interface SessionResponse {
  session_id: string;
  created_at: string;
}

export async function createSession(): Promise<SessionResponse> {
  return apiFetch<SessionResponse>("/api/v1/conversation/session", {
    method: "POST",
  });
}

// ---------------------------------------------------------------------------
// Conversation
// ---------------------------------------------------------------------------

export interface MessageResponse {
  reply: string;
  session_id: string;
}

export async function sendMessage(
  sessionId: string,
  message: string,
): Promise<MessageResponse> {
  return apiFetch<MessageResponse>("/api/v1/conversation/message", {
    method: "POST",
    body: JSON.stringify({ session_id: sessionId, message }),
  });
}

export interface ChatMessage {
  role: "user" | "assistant";
  content: string;
}

export async function getHistory(
  sessionId: string,
): Promise<{ session_id: string; messages: ChatMessage[] }> {
  return apiFetch(`/api/v1/conversation/${sessionId}/history`);
}
