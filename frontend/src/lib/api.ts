/**
 * Project Hope — API Client
 *
 * Central place for all backend API calls.
 * Each endpoint has a typed function.
 */

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

/**
 * ApiError — structured error with HTTP status code.
 *
 * Used to distinguish 404 (not found) from 500 (server error)
 * so the UI can render appropriate states.
 */
export class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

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
    throw new ApiError(
      response.status,
      errorText || `API error: ${response.status}`,
    );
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

/**
 * Create a new conversation session.
 * Optionally associates with an anonymous_user_id for resume.
 */
export async function createSession(
  anonymousUserId?: string,
): Promise<SessionResponse> {
  const body =
    anonymousUserId !== undefined
      ? { anonymous_user_id: anonymousUserId }
      : {};
  return apiFetch<SessionResponse>("/api/v1/conversation/session", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

/**
 * Resume response from GET /conversation/resume.
 * If no session exists, session_id is null.
 */
export interface ResumeResponse {
  session_id: string | null;
  last_activity: string | null;
  has_history: boolean;
}

/**
 * Resume the most recent session for an anonymous user.
 * Returns the latest session, or null if none exists.
 */
export async function resumeSession(
  anonymousUserId: string,
): Promise<ResumeResponse> {
  const params = new URLSearchParams({
    anonymous_user_id: anonymousUserId,
  });
  return apiFetch<ResumeResponse>(
    `/api/v1/conversation/resume?${params.toString()}`,
  );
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

// ---------------------------------------------------------------------------
// Memory — Sprint 5.2 PR-5 (§12.2)
//
// The Memory Panel UI consumes these endpoints. Frontend contains NO
// business logic — it only renders data returned by the API and sends
// user actions (edit/approve/reject/delete) back. All validation,
// state-machine enforcement, and safety checks live in the backend.
// ---------------------------------------------------------------------------

export interface MemoryItem {
  id: string;
  user_id: string;
  content: string;
  memory_type: string;
  memory_tier: string;
  importance: number;
  confidence: number;
  status: string;
  user_approved: boolean;
  user_edited: boolean;
  source_tier: string;
  source_text?: string;
  source_session_ids: string[];
  source_message_ids?: string[];
  source_context?: string;
  previous_version_id?: string | null;
  expires_at?: string | null;
  retrieval_count: number;
  last_retrieved_at?: string | null;
  created_at: string;
  updated_at: string;
  deleted_at?: string | null;
  safety_flag?: boolean;
  version_chain?: Array<{
    memory_id: string;
    content?: string;
    status: string;
    change_type?: string;
    changed_at?: string;
    changed_fields?: Record<string, unknown>;
  }>;
  source_chain?: {
    memory_id?: string;
    source_tier?: string;
    source_sessions?: Array<{ session_id: string }>;
    source_messages?: Array<{ message_id: string }>;
    source_context?: string;
    extraction_date?: string;
  };
}

export interface MemoryListResponse {
  memories: MemoryItem[];
  total: number;
  limit: number;
  offset: number;
}

export async function listMemories(
  userId: string,
  params?: {
    tier?: string;
    memory_type?: string;
    status?: string;
    sort?: string;
    order?: string;
    limit?: number;
    offset?: number;
  },
): Promise<MemoryListResponse> {
  const searchParams = new URLSearchParams({ user_id: userId });
  if (params) {
    for (const [key, value] of Object.entries(params)) {
      if (value !== undefined && value !== null) {
        searchParams.set(key, String(value));
      }
    }
  }
  return apiFetch<MemoryListResponse>(
    `/api/v1/memory?${searchParams.toString()}`,
  );
}

export async function getMemory(memoryId: string): Promise<MemoryItem> {
  return apiFetch<MemoryItem>(`/api/v1/memory/${memoryId}`);
}

export interface UpdateMemoryResponse {
  memory_id: string;
  previous_version_id: string;
  status: string;
}

export async function updateMemory(
  memoryId: string,
  data: {
    user_id: string;
    content?: string;
    importance?: number;
    confidence?: number;
  },
): Promise<UpdateMemoryResponse> {
  return apiFetch<UpdateMemoryResponse>(`/api/v1/memory/${memoryId}`, {
    method: "PUT",
    body: JSON.stringify(data),
  });
}

export interface DeleteMemoryResponse {
  status: string;
  memory_id: string;
  deleted_at?: string;
}

export async function deleteMemory(
  memoryId: string,
  userId: string,
  hard: boolean = false,
): Promise<DeleteMemoryResponse> {
  const url = `/api/v1/memory/${memoryId}?user_id=${encodeURIComponent(userId)}${hard ? "&hard=true" : ""}`;
  const headers: Record<string, string> = {};
  if (hard) {
    headers["X-Confirm-Delete"] = "permanently-delete-memory";
  }
  return apiFetch<DeleteMemoryResponse>(url, { method: "DELETE", headers });
}

export async function restoreMemory(
  memoryId: string,
  userId: string,
): Promise<{ status: string; memory_id: string }> {
  return apiFetch(`/api/v1/memory/${memoryId}/restore`, {
    method: "POST",
    body: JSON.stringify({ user_id: userId }),
  });
}

export async function archiveMemory(
  memoryId: string,
  userId: string,
): Promise<{ status: string; memory_id: string }> {
  return apiFetch(`/api/v1/memory/${memoryId}/archive`, {
    method: "POST",
    body: JSON.stringify({ user_id: userId }),
  });
}

export async function unarchiveMemory(
  memoryId: string,
  userId: string,
): Promise<{ status: string; memory_id: string }> {
  return apiFetch(`/api/v1/memory/${memoryId}/unarchive`, {
    method: "POST",
    body: JSON.stringify({ user_id: userId }),
  });
}

export interface MemoryVersion {
  memory_id: string;
  content?: string;
  status: string;
  change_type?: string;
  changed_at?: string;
  changed_fields?: Record<string, unknown>;
}

export interface MemoryHistoryResponse {
  memory_id: string;
  versions: MemoryVersion[];
}

export async function getMemoryHistory(
  memoryId: string,
): Promise<MemoryHistoryResponse> {
  return apiFetch<MemoryHistoryResponse>(
    `/api/v1/memory/${memoryId}/history`,
  );
}

export interface MemorySourcesResponse {
  memory_id: string;
  source_tier?: string;
  source_sessions?: Array<{ session_id: string }>;
  source_messages?: Array<{ message_id: string }>;
  source_context?: string;
  extraction_date?: string;
}

export async function getMemorySources(
  memoryId: string,
): Promise<MemorySourcesResponse> {
  return apiFetch<MemorySourcesResponse>(
    `/api/v1/memory/${memoryId}/sources`,
  );
}

// ---------------------------------------------------------------------------
// Candidates — §4.2
// ---------------------------------------------------------------------------

export interface CandidateItem {
  id: string;
  user_id: string;
  session_id?: string;
  proposed_content: string;
  proposed_type: string;
  proposed_tier: string;
  source_text?: string;
  reason?: string;
  importance: number;
  confidence: number;
  status: string;
  safety_flag: boolean;
  safety_category?: string | null;
  source_session_ids: string[];
  created_memory_id?: string | null;
  created_at: string;
  expires_at: string;
  decided_at?: string | null;
}

export interface CandidateListResponse {
  candidates: CandidateItem[];
  total: number;
  pending_count: number;
}

export async function listCandidates(
  userId: string,
  params?: { status?: string; limit?: number; offset?: number },
): Promise<CandidateListResponse> {
  const searchParams = new URLSearchParams({ user_id: userId });
  if (params) {
    for (const [key, value] of Object.entries(params)) {
      if (value !== undefined && value !== null) {
        searchParams.set(key, String(value));
      }
    }
  }
  return apiFetch<CandidateListResponse>(
    `/api/v1/memory/candidates?${searchParams.toString()}`,
  );
}

export async function getCandidate(
  candidateId: string,
): Promise<CandidateItem> {
  return apiFetch<CandidateItem>(
    `/api/v1/memory/candidates/${candidateId}`,
  );
}

export interface ApproveCandidateResponse {
  status: string;
  candidate_id: string;
  memory_id: string;
}

export async function approveCandidate(
  candidateId: string,
  userId: string,
  editedContent?: string,
): Promise<ApproveCandidateResponse> {
  return apiFetch<ApproveCandidateResponse>(
    `/api/v1/memory/candidates/${candidateId}/approve`,
    {
      method: "POST",
      body: JSON.stringify({
        user_id: userId,
        edited_content: editedContent,
      }),
    },
  );
}

export async function rejectCandidate(
  candidateId: string,
  userId: string,
): Promise<{ status: string; candidate_id: string }> {
  return apiFetch(`/api/v1/memory/candidates/${candidateId}/reject`, {
    method: "POST",
    body: JSON.stringify({ user_id: userId }),
  });
}

// ---------------------------------------------------------------------------
// Settings — §4.4
// ---------------------------------------------------------------------------

export interface MemorySettingsResponse {
  memory_enabled: boolean;
  injection_budget: {
    l1: number;
    l2: number;
    l3: number;
    total: number;
  };
  limits: {
    l2_expiry_days: number;
    l3_max_count: number;
    l2_max_count: number;
  };
  extraction: { l2_frequency: number; l3_frequency: number };
  stats: { core_count: number; pending_candidates: number };
}

export async function getMemorySettings(
  userId: string,
): Promise<MemorySettingsResponse> {
  return apiFetch<MemorySettingsResponse>(
    `/api/v1/settings/memory?user_id=${encodeURIComponent(userId)}`,
  );
}

export interface UpdateMemorySettingsResponse {
  memory_enabled: boolean;
  previous_state?: boolean;
  message: string;
}

export async function updateMemorySettings(
  userId: string,
  memoryEnabled: boolean,
): Promise<UpdateMemorySettingsResponse> {
  return apiFetch<UpdateMemorySettingsResponse>("/api/v1/settings/memory", {
    method: "PUT",
    body: JSON.stringify({
      user_id: userId,
      memory_enabled: memoryEnabled,
    }),
  });
}

// ---------------------------------------------------------------------------
// Export — §4.3
//
// Returns a Blob so the browser can trigger a file download. Uses raw
// fetch (not apiFetch) because apiFetch parses JSON — export may return
// Markdown (text/markdown) or JSON. Both are non-JSON content types
// when streamed as attachments.
// ---------------------------------------------------------------------------

export async function exportMemories(
  userId: string,
  format: "json" | "markdown" = "json",
  tier: string = "core",
): Promise<Blob> {
  const url = `${API_BASE_URL}/api/v1/memory/export?user_id=${encodeURIComponent(userId)}&format=${format}&tier=${tier}`;
  const response = await fetch(url);
  if (!response.ok) {
    throw new ApiError(response.status, "Export failed");
  }
  return response.blob();
}
