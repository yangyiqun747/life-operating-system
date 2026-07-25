# Sprint 5.2 PR-5 — User Controls Engineering Specification

**Status:** FROZEN — Engineering Specification
**Author:** CTO / Design Authority
**Date:** 2026-07-25
**Sprint:** Sprint 5.2 — Real Memory Layer
**Depends On:** PR-1 (Memory Models) ✅ · PR-2 (Storage Layer) ✅ · PR-3 (Retrieval Engine) ✅ · PR-4 (Hope Engine Integration) ✅
**Spec Basis:** [08_MEMORY_SYSTEM_DESIGN.md §2.8, §7.2–§7.6, §9.6](../architecture/08_MEMORY_SYSTEM_DESIGN.md)
**Est. Hours:** 10h

---

## Objective

Give the user absolute control over their L3 Core Memory. Implement the full Memory Panel API (§2.8), candidate management workflow (§3.2), content safety classifier (§7.3), injection safety filter (§7.4), global memory toggle (§7.5), and the frontend Memory Panel UI (§9.6).

PR-5 completes the **Transparency × Control × Accuracy** trust formula. Without PR-5, the memory system stores and retrieves — but the user cannot see, verify, or correct what is stored. Trust is zero.

---

## Table of Contents

1. [Starting State — What Exists Today](#1-starting-state--what-exists-today)
2. [Scope Boundaries](#2-scope-boundaries)
3. [Architecture — Target State](#3-architecture--target-state)
4. [API Design — Full Endpoint Specification](#4-api-design--full-endpoint-specification)
5. [Change 1 — Memory API Expansion](#5-change-1--memory-api-expansion)
6. [Change 2 — Candidate Management API](#6-change-2--candidate-management-api)
7. [Change 3 — Export API](#7-change-3--export-api)
8. [Change 4 — Settings API — Memory Toggle](#8-change-4--settings-api--memory-toggle)
9. [Change 5 — Content Safety Classifier](#9-change-5--content-safety-classifier)
10. [Change 6 — Injection Safety Filter](#10-change-6--injection-safety-filter)
11. [Change 7 — Memory Toggle Integration](#11-change-7--memory-toggle-integration)
12. [Change 8 — Frontend Memory Panel](#12-change-8--frontend-memory-panel)
13. [Dependency Direction](#13-dependency-direction)
14. [Error Handling](#14-error-handling)
15. [Acceptance Criteria](#15-acceptance-criteria)
16. [Required Tests](#16-required-tests)
17. [CQE Gate — G-Controls Validation](#17-cqe-gate--g-controls-validation)
18. [Explicit Out-of-Scope Items](#18-explicit-out-of-scope-items)

---

## 1. Starting State — What Exists Today

### 1.1 PR-4 Delivered Artifacts (Frozen)

| Artifact | File | Status |
|----------|------|--------|
| MemoryService full CRUD | `backend/services/memory_service.py` | ✅ `create`, `get`, `list`, `update`, `delete`, `hard_delete`, `restore`, `archive`, `unarchive` — all functional |
| Candidate management | `backend/services/memory_service.py` | ✅ `create_candidate`, `approve_candidate`, `reject_candidate`, `expire_candidates` — all functional |
| Basic Memory API | `backend/api/memory.py` | ✅ `POST /memory`, `GET /memory`, `GET /memory/{id}`, `DELETE /memory/{id}` |
| Router registration | `backend/api/router.py` | ✅ memory_router registered at `/memory` prefix |
| Memory settings | `backend/config/settings.py` | ✅ All budget/cap/frequency settings exist |
| HopeEngine DI | `backend/engine/coordinator.py` | ✅ `memory_agent` parameter, internal retrieval, L1/summary injection |
| ConversationService | `backend/services/conversation_service.py` | ✅ L1 extraction, previous summary loading, close_session pipeline |
| PromptBuilder anti-creepiness | `backend/engine/prompt/builder.py` | ✅ `_MEMORY_USAGE_GUIDANCE` with all 6 rules |
| Frontend chat | `frontend/src/` | ✅ Chat UI, session management, API client |

### 1.2 What PR-5 Must Add

```
┌──────────────────────────────────────────────────────────────────┐
│  MemoryService has all CRUD methods (PR-2).                      │
│  Candidate management exists (PR-2).                             │
│  Basic API has 4 endpoints (PR-1).                               │
│                                                                  │
│  PR-5 GAPS:                                                      │
│                                                                  │
│  1. API — 8 endpoints missing:                                   │
│     PUT /memory/{id}, POST /memory/{id}/restore,                 │
│     POST /memory/{id}/archive, POST /memory/{id}/unarchive,      │
│     GET /memory/candidates, POST /candidates/{id}/approve,       │
│     POST /candidates/{id}/reject, GET /memory/export             │
│                                                                  │
│  2. Safety — No content safety classifier.                       │
│     No injection safety filter beyond PromptBuilder guidance.    │
│     Architecture §7.3–§7.4 require runtime enforcement.          │
│                                                                  │
│  3. Global toggle — settings.MEMORY_ENABLED doesn't exist.       │
│     No gate in extraction or injection paths.                    │
│                                                                  │
│  4. Frontend — No Memory Panel UI.                               │
│     No candidate review interface.                               │
│     No memory list/detail/edit/delete/export UI.                 │
│                                                                  │
│  5. Source trace — No API to inspect memory provenance.          │
│     Architecture §2.7 requires source chain visibility.          │
│                                                                  │
└──────────────────────────────────────────────────────────────────┘
```

### 1.3 Current MemoryService vs Required API Coverage

| MemoryService Method | API Endpoint | Exists? |
|----------------------|--------------|:------:|
| `create_memory()` | `POST /memory` | ✅ PR-1 |
| `get_memory()` | `GET /memory/{id}` | ✅ PR-1 |
| `list_memories()` | `GET /memory` | ✅ PR-1 |
| `update_memory()` | `PUT /memory/{id}` | ❌ |
| `delete_memory()` | `DELETE /memory/{id}` | ✅ (soft only) |
| `hard_delete_memory()` | `DELETE /memory/{id}?hard=true` | ❌ |
| `restore_memory()` | `POST /memory/{id}/restore` | ❌ |
| `archive_memory()` | `POST /memory/{id}/archive` | ❌ |
| `unarchive_memory()` | `POST /memory/{id}/unarchive` | ❌ |
| `create_candidate()` | — (internal only) | ✅ |
| — | `GET /memory/candidates` | ❌ |
| `approve_candidate()` | `POST /memory/candidates/{id}/approve` | ❌ |
| `reject_candidate()` | `POST /memory/candidates/{id}/reject` | ❌ |
| — | `GET /memory/export` | ❌ |

---

## 2. Scope Boundaries

### 2.1 What PR-5 DOES

```
┌──────────────────────────────────────────────────────────────────┐
│                     PR-5 USER CONTROLS                            │
│                                                                  │
│  ✅ Memory Panel API — full CRUD + lifecycle                      │
│     · PUT /memory/{id} — edit content/importance                 │
│     · DELETE /memory/{id}?hard=true — permanent deletion         │
│     · POST /memory/{id}/restore — restore from trash             │
│     · POST /memory/{id}/archive — archive memory                 │
│     · POST /memory/{id}/unarchive — unarchive memory             │
│     · GET /memory/{id}/history — change log (version chain)      │
│     · GET /memory/{id}/sources — source trace (transparency)     │
│                                                                  │
│  ✅ Candidate Management API                                      │
│     · GET /memory/candidates — list pending candidates           │
│     · GET /memory/candidates/{id} — single candidate detail      │
│     · POST /memory/candidates/{id}/approve — confirm candidate   │
│     · POST /memory/candidates/{id}/reject — reject candidate     │
│                                                                  │
│  ✅ Export API                                                    │
│     · GET /memory/export — JSON export (default)                 │
│     · GET /memory/export?format=markdown — Markdown export       │
│                                                                  │
│  ✅ Settings API                                                  │
│     · PUT /api/v1/settings/memory — toggle MEMORY_ENABLED        │
│     · GET /api/v1/settings/memory — read current settings        │
│                                                                  │
│  ✅ Content Safety Classifier                                     │
│     · engine/memory/safety.py — 4 detection passes               │
│     · Sensitive topic detection (trauma, self-harm, MH crisis)   │
│     · PII detection (ID numbers, phone, address, financial)      │
│     · Labeling check (diagnostic/classification language)        │
│     · Third-party privacy (other people's details)               │
│     · Integrated at extraction time (close_session)              │
│                                                                  │
│  ✅ Injection Safety Filter                                       │
│     · Context match check (relevance ≥ 0.15)                     │
│     · Sensitivity + topic mismatch check                         │
│     · Over-reference check (no repeat in last 3 messages)        │
│     · Contradiction check (user's current statement wins)        │
│     · Integrated in HopeEngine before PromptBuilder              │
│                                                                  │
│  ✅ Global Memory Toggle                                          │
│     · settings.MEMORY_ENABLED flag                               │
│     · Gates ALL extraction (L1/L2/L3 stops)                     │
│     · Gates ALL injection (retrieval skipped)                    │
│     · Existing data preserved (no deletion on disable)           │
│                                                                  │
│  ✅ Frontend Memory Panel                                         │
│     · /memory page — memory list grouped by type                 │
│     · MemoryCard — single memory display                         │
│     · MemoryDetail — full detail + source trace + version chain  │
│     · CandidateReview — pending candidate list + approve/reject  │
│     · MemoryExport — download JSON/Markdown                      │
│     · Navigation — link from main page to /memory                │
│                                                                  │
└──────────────────────────────────────────────────────────────────┘
```

### 2.2 What PR-5 DOES NOT

```
┌──────────────────────────────────────────────────────────────────┐
│                     OUT OF SCOPE — PR-5                           │
│                                                                  │
│  ❌ Retrieval algorithm changes (frozen since PR-3)              │
│  ❌ Signal weight tuning (PR-6 — CQE Validation)                 │
│  ❌ New database migrations (schema frozen since PR-1)           │
│  ❌ New SQLAlchemy models (all models exist from PR-1)           │
│  ❌ MemoryManagerAgent changes (extraction methods frozen PR-4)   │
│  ❌ ConversationService logic changes (PR-4 delivered)            │
│  ❌ PromptBuilder changes (anti-creepiness delivered PR-4)        │
│  ❌ HopeEngine pipeline restructuring (PR-4 delivered)            │
│  ❌ L2/L3 extraction logic changes (PR-4 delivered)               │
│  ❌ Session management changes                                    │
│  ❌ CQE benchmark changes (DM-6 boundary — benchmark frozen)      │
│  ❌ Embedding or vector search (Sprint 5.3)                       │
│  ❌ Maintenance scheduler (Sprint 5.3)                            │
│  ❌ ImportanceEvaluator full 5-factor (Sprint 5.3)                │
│  ❌ L2→L3 auto-upgrade (Sprint 5.3)                               │
│  ❌ Pattern Memory auto-detection (Sprint 5.3)                    │
│  ❌ Reflection Engine integration (Sprint 6)                      │
│  ❌ Growth Timeline UI (Sprint 7)                                 │
│                                                                  │
└──────────────────────────────────────────────────────────────────┘
```

---

## 3. Architecture — Target State

### 3.1 Component Diagram (Post PR-5)

```
┌──────────────────────────────────────────────────────────────────┐
│                     HOPE ENGINE                                   │
│                                                                  │
│  HopeEngine.generate(message, history, *, user_id, ...)          │
│                                                                  │
│  STEP 0: ★ Memory toggle check                                   │
│          if not settings.MEMORY_ENABLED → skip all memory ops    │
│                                                                  │
│  STEP 1–4: [unchanged from PR-4]                                 │
│                                                                  │
│  STEP 5: Memory Retrieval (if enabled)                           │
│          → MemoryManagerAgent.retrieve()                         │
│                                                                  │
│  STEP 5b: ★ Injection Safety Filter (NEW)                        │
│          → safety.filter_injection(memories, message, history)   │
│          → Removes: low-relevance, sensitive+mismatch,           │
│                     over-referenced, contradictory memories      │
│                                                                  │
│  STEP 6–10: [unchanged from PR-4]                                │
│                                                                  │
└──────────────────────────────────────────────────────────────────┘

                    │
                    │
                    ▼

┌──────────────────────────────────────────────────────────────────┐
│                 CONVERSATION SERVICE                              │
│                                                                  │
│  process_message():                                               │
│    STEP 0: ★ Memory toggle check                                 │
│            if not enabled → skip L1 + summary loading            │
│                                                                  │
│  close_session():                                                │
│    STEP 0: ★ Memory toggle check                                 │
│            if not enabled → return immediately (no extraction)   │
│    STEP 1: ★ Content safety check on candidates (NEW)            │
│            → safety.classify(candidate) → PASS/FLAG/REJECT       │
│    STEP 2–4: [unchanged from PR-4]                               │
│                                                                  │
└──────────────────────────────────────────────────────────────────┘

                    │
                    │
                    ▼

┌──────────────────────────────────────────────────────────────────┐
│                 MEMORY SAFETY LAYER (NEW)                         │
│                                                                  │
│  ContentSafetyClassifier (extraction time):                       │
│    · sensitive_topic_check() → boolean                           │
│    · pii_detect() → boolean                                      │
│    · labeling_check() → boolean                                  │
│    · third_party_privacy_check() → boolean                       │
│    · classify() → PASS | FLAG | REJECT                           │
│                                                                  │
│  InjectionSafetyFilter (injection time):                          │
│    · context_match_check() → score ≥ 0.15?                       │
│    · sensitivity_topic_match() → user initiated topic?           │
│    · over_reference_check() → in last 3 messages?                │
│    · contradiction_check() → contradicts current message?        │
│    · filter() → filtered RetrievalResult                         │
│                                                                  │
└──────────────────────────────────────────────────────────────────┘

                    │
                    │
                    ▼

┌──────────────────────────────────────────────────────────────────┐
│                 API LAYER (EXPANDED)                              │
│                                                                  │
│  Memory Routes (/api/v1/memory):                                  │
│    POST   /memory                              [PR-1: exists]    │
│    GET    /memory                              [PR-1: exists]    │
│    GET    /memory/{id}                         [PR-1: exists]    │
│    PUT    /memory/{id}                         [PR-5: NEW]       │
│    DELETE /memory/{id}?hard=true               [PR-5: NEW]       │
│    POST   /memory/{id}/restore                 [PR-5: NEW]       │
│    POST   /memory/{id}/archive                 [PR-5: NEW]       │
│    POST   /memory/{id}/unarchive               [PR-5: NEW]       │
│    GET    /memory/{id}/history                 [PR-5: NEW]       │
│    GET    /memory/{id}/sources                 [PR-5: NEW]       │
│    GET    /memory/candidates                   [PR-5: NEW]       │
│    GET    /memory/candidates/{id}              [PR-5: NEW]       │
│    POST   /memory/candidates/{id}/approve      [PR-5: NEW]       │
│    POST   /memory/candidates/{id}/reject       [PR-5: NEW]       │
│    GET    /memory/export                       [PR-5: NEW]       │
│                                                                  │
│  Settings Routes (/api/v1/settings):                              │
│    GET    /settings/memory                     [PR-5: NEW]       │
│    PUT    /settings/memory                     [PR-5: NEW]       │
│                                                                  │
└──────────────────────────────────────────────────────────────────┘

                    │
                    │
                    ▼

┌──────────────────────────────────────────────────────────────────┐
│                 FRONTEND (NEW PAGES)                              │
│                                                                  │
│  /memory                                                         │
│    ├── MemoryPanel — tabbed view (Memories | Candidates)         │
│    │   ├── MemoryList — grouped by type, sort/filter controls    │
│    │   │   └── MemoryCard — type icon, content preview, actions  │
│    │   └── CandidateList — pending review cards                  │
│    │       └── CandidateCard — content, source, approve/reject   │
│    ├── MemoryDetail (modal/page) — full detail view              │
│    │   ├── Memory content + metadata                             │
│    │   ├── Source trace ("where did this come from?")            │
│    │   ├── Version chain ("how has this changed?")               │
│    │   └── Actions: Edit, Archive, Delete                        │
│    └── MemoryExport — download button (JSON/Markdown)            │
│                                                                  │
│  Navigation:                                                      │
│    Landing page → "Memory" link (visible when user has session)  │
│                                                                  │
└──────────────────────────────────────────────────────────────────┘
```

### 3.2 Data Flow — Candidate → Approved Memory

```
close_session() generates L3 candidates
         │
         ▼
  Content Safety Check (§7.3)
    PASS → status="pending_review"
    FLAG → status="pending_review", metadata.safety_flag=true
    REJECT → discarded, logged
         │
         ▼
  Stored in memory_candidates table
  expires_at = NOW() + 7 days
         │
         ▼
  Frontend: GET /memory/candidates
    → CandidateReview component shows pending list
         │
    ┌────┼────┐
    │    │    │
    ▼    ▼    ▼
[Approve] [Edit+Approve] [Reject]  [7-day timeout]
    │         │            │            │
    ▼         ▼            ▼            ▼
  POST       PUT +      POST        expire_
  /approve   POST       /reject     candidates()
    │         /approve     │            │
    │         │            │            │
    ▼         ▼            ▼            ▼
  Memory    Memory     Candidate    Candidate
  created   created    → rejected   → expired
  (active)  (active,
             user_edited)
         │
         ▼
  Next retrieval: Memory is included
  (user_approved=true, status=active)
```

### 3.3 Safety Pipeline — Dual Gate

```
                  EXTRACTION TIME                   INJECTION TIME
                  (close_session)                   (HopeEngine.generate)

Candidate ──→ ContentSafetyClassifier ──→ DB ──→ InjectionSafetyFilter ──→ PromptBuilder
                   │                                      │
                   │                                      │
              ┌────┼────┐                          ┌──────┼──────┐
              │    │    │                          │      │      │
           PASS  FLAG  REJECT                  PASS   SKIP    SKIP
           (normal (flagged              (inject  (sensitive  (over-ref /
            store) metadata)              normally) + mismatch) contrad.)

FLAG rules:                                   SKIP rules:
  · Stored with safety_flag=true              · Flagged AND user hasn't
  · NEVER auto-injected                        initiated the topic
  · ONLY referenced when user                 · Relevance < 0.15
    explicitly brings up topic                · Injected in last 3 msgs
  · User notified in UI                       · Contradicts user's
                                                current statement
```

---

## 4. API Design — Full Endpoint Specification

### 4.1 Memory CRUD Endpoints

#### `GET /api/v1/memory`

List memories with filters, sorting, and pagination.

```
Query Parameters:
  user_id:      str (required) — owning user
  tier:         str (optional) — "core" | "temporary"
  memory_type:  str (optional) — one of 9 canonical types
  status:       str (optional) — "active" | "archived" | "expired"
  sort:         str (optional) — "importance" (default) | "created" | "updated"
  order:        str (optional) — "desc" (default) | "asc"
  limit:        int (optional) — default 50, max 200
  offset:       int (optional) — default 0

Response 200:
{
  "memories": [
    {
      "id": "uuid",
      "user_id": "uuid",
      "content": "...",
      "memory_type": "concern",
      "memory_tier": "core",
      "importance": 0.82,
      "confidence": 0.75,
      "status": "active",
      "user_approved": true,
      "user_edited": false,
      "source_tier": "conversation",
      "created_at": "2026-07-05T...",
      "updated_at": "2026-07-12T...",
      "retrieval_count": 5
    }
  ],
  "total": 23,
  "limit": 50,
  "offset": 0
}
```

#### `GET /api/v1/memory/{memory_id}`

Full memory detail with metadata.

```
Response 200:
{
  "id": "uuid",
  "user_id": "uuid",
  "content": "...",
  "memory_type": "concern",
  "memory_tier": "core",
  "importance": 0.82,
  "confidence": 0.75,
  "status": "active",
  "user_approved": true,
  "user_edited": false,
  "source_text": "我每次想到我爸对我的期待...",
  "source_session_ids": ["sess-1", "sess-2"],
  "source_message_ids": ["msg-1", "msg-2"],
  "source_context": "用户在两次对话中都表达了...",
  "source_tier": "conversation",
  "previous_version_id": null,
  "expires_at": null,
  "retrieval_count": 5,
  "last_retrieved_at": "2026-07-20T...",
  "created_at": "2026-07-05T...",
  "updated_at": "2026-07-12T...",
  "deleted_at": null,
  "safety_flag": false,
  "version_chain": [                        // NEW: version history
    {
      "memory_id": "old-uuid",
      "content": "original content...",
      "status": "superseded",
      "created_at": "2026-07-01T..."
    }
  ],
  "source_chain": [                         // NEW: source trace
    {
      "session_id": "sess-1",
      "date": "2026-07-05",
      "summary": "用户讨论了职业焦虑..."
    }
  ]
}

Response 404: {"detail": "Memory not found"}
```

#### `PUT /api/v1/memory/{memory_id}`

Edit memory content. Creates new version (old → superseded). Per architecture §2.8, edit = new version, not in-place modification.

```
Request Body:
{
  "content": "updated content",       // optional — new content
  "importance": 0.85,                 // optional — manual override
  "confidence": 0.80,                 // optional
  "user_id": "uuid"                   // required — ownership verification
}

Response 200:
{
  "memory_id": "new-uuid",            // NEW version ID
  "previous_version_id": "old-uuid",  // superseded old version
  "status": "active"
}

Response 404: {"detail": "Memory not found"}
Response 409: {"detail": "Memory is superseded — cannot edit"}
```

#### `DELETE /api/v1/memory/{memory_id}`

Soft delete by default. Hard delete with confirmation.

```
Query Parameters:
  hard: bool (optional, default false)

Headers (hard delete only):
  X-Confirm-Delete: "permanently-delete-memory"   // safety gate

Soft delete — Response 200:
{
  "status": "deleted",
  "memory_id": "uuid",
  "deleted_at": "2026-07-25T...",
  "recoverable_until": "2026-08-24T..."
}

Hard delete — Response 200:
{
  "status": "permanently_deleted",
  "memory_id": "uuid"
}

Response 404: {"detail": "Memory not found"}
Response 400 (hard delete without soft): {"detail": "Must soft-delete before hard-delete"}
```

#### `POST /api/v1/memory/{memory_id}/restore`

Restore from soft delete. Per architecture §2.9, deleted_at is cleared and status reverts to "active".

```
Request Body:
{
  "user_id": "uuid"                   // ownership verification
}

Response 200:
{
  "status": "restored",
  "memory_id": "uuid"
}

Response 404: {"detail": "Memory not found or not deleted"}
```

#### `POST /api/v1/memory/{memory_id}/archive`

Archive an active memory. Per architecture §2.9, archived memories have 权重×0 (not retrieved).

```
Request Body:
{
  "user_id": "uuid"
}

Response 200:
{
  "status": "archived",
  "memory_id": "uuid"
}

Response 404: {"detail": "Memory not found"}
Response 409: {"detail": "Memory is already archived"}
```

#### `POST /api/v1/memory/{memory_id}/unarchive`

Restore archived memory to active.

```
Request Body:
{
  "user_id": "uuid"
}

Response 200:
{
  "status": "active",
  "memory_id": "uuid"
}

Response 404: {"detail": "Memory not found or not archived"}
```

#### `GET /api/v1/memory/{memory_id}/history`

Version chain — all previous versions of this memory. Per architecture §2.8, edit = new version, old preserved.

```
Response 200:
{
  "memory_id": "current-uuid",
  "versions": [
    {
      "memory_id": "old-uuid-1",
      "content": "original content",
      "status": "superseded",
      "change_type": "user_edited",
      "changed_at": "2026-07-10T...",
      "changed_fields": {"content": {"old": "...", "new": "..."}}
    },
    {
      "memory_id": "old-uuid-2",
      "content": "even older",
      "status": "superseded",
      "change_type": "user_edited",
      "changed_at": "2026-07-01T...",
      "changed_fields": {}
    }
  ]
}
```

#### `GET /api/v1/memory/{memory_id}/sources`

Source trace — where this memory came from. Per architecture §2.7, every memory must be traceable to its origin.

```
Response 200:
{
  "memory_id": "uuid",
  "source_tier": "conversation",
  "source_sessions": [
    {
      "session_id": "sess-1",
      "created_at": "2026-07-05T...",
      "message_count": 12
    }
  ],
  "source_messages": [
    {
      "message_id": "msg-1",
      "content": "我每次想到我爸对我的期待...",
      "role": "user",
      "session_id": "sess-1"
    }
  ],
  "source_context": "用户在两次对话中都表达了来自父母期望的压力...",
  "extraction_date": "2026-07-05T..."
}
```

### 4.2 Candidate Management Endpoints

#### `GET /api/v1/memory/candidates`

List pending candidates awaiting user review.

```
Query Parameters:
  user_id:  str (required)
  status:   str (optional) — "pending_review" (default) | "approved" | "rejected" | "expired"
  limit:    int (optional) — default 20, max 100
  offset:   int (optional) — default 0

Response 200:
{
  "candidates": [
    {
      "id": "cand-uuid",
      "user_id": "uuid",
      "session_id": "sess-1",
      "proposed_content": "用户持续担心让父母失望...",
      "proposed_type": "concern",
      "proposed_tier": "core",
      "source_text": "我每次想到我爸对我的期待...",
      "reason": "跨会话反复出现的深层关切",
      "importance": 0.78,
      "confidence": 0.72,
      "status": "pending_review",
      "safety_flag": false,
      "created_at": "2026-07-24T...",
      "expires_at": "2026-07-31T..."
    }
  ],
  "total": 3,
  "pending_count": 3
}
```

#### `GET /api/v1/memory/candidates/{candidate_id}`

Single candidate detail.

```
Response 200:
{
  "id": "cand-uuid",
  ... (all fields from list, plus)
  "source_session_ids": ["sess-1"],
  "created_memory_id": null
}

Response 404: {"detail": "Candidate not found"}
```

#### `POST /api/v1/memory/candidates/{candidate_id}/approve`

Approve a candidate → creates active L3 Core Memory.

```
Request Body:
{
  "user_id": "uuid",
  "edited_content": "optional — user-modified content"   // if editing before approve
}

Response 200:
{
  "status": "approved",
  "candidate_id": "cand-uuid",
  "memory_id": "new-memory-uuid"
}

Response 404: {"detail": "Candidate not found"}
Response 409: {"detail": "Candidate is not in pending_review status"}
```

#### `POST /api/v1/memory/candidates/{candidate_id}/reject`

Reject a candidate → will not be re-proposed. Per architecture §2.8: "Candidate → reject → never appears in retrieval."

```
Request Body:
{
  "user_id": "uuid"
}

Response 200:
{
  "status": "rejected",
  "candidate_id": "cand-uuid"
}

Response 404: {"detail": "Candidate not found"}
```

### 4.3 Export Endpoint

#### `GET /api/v1/memory/export`

Export all memories for a user as JSON or Markdown. Per architecture §2.8, user can export all data.

```
Query Parameters:
  user_id:  str (required)
  format:   str (optional) — "json" (default) | "markdown"
  tier:     str (optional) — filter by tier

Response 200 (format=json):
Content-Type: application/json
Content-Disposition: attachment; filename="hope-memories-2026-07-25.json"

{
  "export_date": "2026-07-25T...",
  "user_id": "uuid",
  "format": "json",
  "memories": { ... full detail for all memories ... },
  "candidates": { ... pending candidates ... },
  "stats": {
    "total_memories": 42,
    "active_core": 18,
    "pending_candidates": 3
  }
}

Response 200 (format=markdown):
Content-Type: text/markdown
Content-Disposition: attachment; filename="hope-memories-2026-07-25.md"

# Hope Memories — 2026-07-25

## L3 Core Memories

### Concern · 重要性: 0.82
用户持续担心让父母失望，尤其父亲对他职业选择有很强期待

**来源:** 7月5日, 7月12日对话
**版本:** v1 (7月5日创建)

...

## 统计
- 活跃Core: 18
- 待确认: 3
```

### 4.4 Settings Endpoint

#### `GET /api/v1/settings/memory`

Read current memory settings.

```
Response 200:
{
  "memory_enabled": true,
  "injection_budget": {
    "l1": 200,
    "l2": 300,
    "l3": 400,
    "total": 900
  },
  "limits": {
    "l2_expiry_days": 30,
    "l3_max_count": 100,
    "l2_max_count": 150
  },
  "extraction": {
    "l2_frequency": 1,
    "l3_frequency": 5
  },
  "stats": {
    "core_count": 18,
    "pending_candidates": 3
  }
}
```

#### `PUT /api/v1/settings/memory`

Toggle memory system on/off. Per architecture §7.5: "Disable Memory entirely → All extraction stops. Injection stops. Existing data preserved."

```
Request Body:
{
  "user_id": "uuid",
  "memory_enabled": false
}

Response 200:
{
  "memory_enabled": false,
  "message": "Memory system disabled. Existing data preserved. Extraction and injection stopped."
}
```

---

## 5. Change 1 — Memory API Expansion

**File:** `backend/api/memory.py`
**Action:** REWRITE (expand from 4 to 15 endpoints)

### 5.1 New Endpoints to Add

| # | Method | Path | Handler | MemoryService Method |
|---|--------|------|---------|---------------------|
| 1 | `PUT` | `/memory/{memory_id}` | `update_memory` | `update_memory()` |
| 2 | `DELETE` | `/memory/{memory_id}` (hard) | `delete_memory` | `hard_delete_memory()` |
| 3 | `POST` | `/memory/{memory_id}/restore` | `restore_memory` | `restore_memory()` |
| 4 | `POST` | `/memory/{memory_id}/archive` | `archive_memory` | `archive_memory()` |
| 5 | `POST` | `/memory/{memory_id}/unarchive` | `unarchive_memory` | `unarchive_memory()` |
| 6 | `GET` | `/memory/{memory_id}/history` | `get_memory_history` | `get_change_log()` (NEW) |
| 7 | `GET` | `/memory/{memory_id}/sources` | `get_memory_sources` | `get_source_chain()` (NEW) |
| 8 | `GET` | `/memory/candidates` | `list_candidates` | `list_candidates()` (NEW) |
| 9 | `GET` | `/memory/candidates/{id}` | `get_candidate` | `get_candidate()` (NEW) |
| 10 | `POST` | `/memory/candidates/{id}/approve` | `approve_candidate` | `approve_candidate()` |
| 11 | `POST` | `/memory/candidates/{id}/reject` | `reject_candidate` | `reject_candidate()` |
| 12 | `GET` | `/memory/export` | `export_memories` | `export_memories()` (NEW) |

### 5.2 Existing Endpoints — MODIFY

The 4 existing endpoints need modifications:

| Endpoint | Change |
|----------|--------|
| `GET /memory` | Add `sort`, `order`, pagination params. Add `total` to response. |
| `GET /memory/{id}` | Add `version_chain`, `source_chain` to response. Add `safety_flag` field. |
| `DELETE /memory/{id}` | Add `?hard=true` query parameter support. Add `X-Confirm-Delete` header check for hard delete. |
| `POST /memory` | Unchanged (user-created memories — already functional) |

### 5.3 Pydantic Models

```python
class UpdateMemoryRequest(BaseModel):
    """Request to edit a memory."""
    user_id: str
    content: str | None = None
    importance: float | None = None
    confidence: float | None = None


class RestoreMemoryRequest(BaseModel):
    user_id: str


class ArchiveMemoryRequest(BaseModel):
    user_id: str


class ApproveCandidateRequest(BaseModel):
    user_id: str
    edited_content: str | None = None


class RejectCandidateRequest(BaseModel):
    user_id: str


class SettingsUpdateRequest(BaseModel):
    user_id: str
    memory_enabled: bool
```

### 5.4 Candidate Router

Candidates are semantically part of the Memory domain but have their own lifecycle. Use a nested approach:

```python
# In backend/api/memory.py
# Candidate routes use the same router (prefix="/memory")
# because candidates are a sub-resource of the memory system

@router.get("/candidates")
async def list_candidates(...)

@router.get("/candidates/{candidate_id}")
async def get_candidate(candidate_id: str)

@router.post("/candidates/{candidate_id}/approve")
async def approve_candidate(candidate_id: str, request: ApproveCandidateRequest)

@router.post("/candidates/{candidate_id}/reject")
async def reject_candidate(candidate_id: str, request: RejectCandidateRequest)
```

### 5.5 Ownership Verification

All endpoints that modify data MUST verify `user_id` matches the resource owner:

```python
# Pattern for ownership check:
memory = await memory_service.get_memory(memory_id)
if memory is None or memory["user_id"] != request.user_id:
    raise HTTPException(status_code=404, detail="Memory not found")
```

---

## 6. Change 2 — Candidate Management API

**File:** `backend/api/memory.py` (same file, new handlers)
**Dependencies:** `backend/services/memory_service.py` (add 2 methods)

### 6.1 MemoryService Additions

Add to `MemoryService`:

```python
async def list_candidates(
    self,
    user_id: str,
    *,
    status: str = "pending_review",
    limit: int = 20,
    offset: int = 0,
) -> list[dict]:
    """List candidates with optional status filter."""
    async with async_session_factory() as session:
        conditions = [
            CandidateModel.user_id == user_id,
        ]
        if status:
            validate_candidate_status(status)
            conditions.append(CandidateModel.status == status)

        result = await session.execute(
            select(CandidateModel).where(and_(*conditions))
            .order_by(CandidateModel.importance.desc(), CandidateModel.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        rows = result.scalars().all()
        return [_candidate_to_dict(row) for row in rows]


async def get_candidate(self, candidate_id: str) -> dict | None:
    """Get a single candidate by ID."""
    async with async_session_factory() as session:
        result = await session.execute(
            select(CandidateModel).where(CandidateModel.id == candidate_id)
        )
        row = result.scalar_one_or_none()
        if row is None:
            return None
        return _candidate_to_dict(row)


async def get_candidates_count(self, user_id: str, status: str = "pending_review") -> int:
    """Count candidates for badge display."""
    async with async_session_factory() as session:
        result = await session.execute(
            select(func.count(CandidateModel.id)).where(
                CandidateModel.user_id == user_id,
                CandidateModel.status == status,
            )
        )
        return result.scalar_one()


async def get_change_log(self, memory_id: str) -> list[dict]:
    """Get version history for a memory."""
    async with async_session_factory() as session:
        result = await session.execute(
            select(ChangeLogModel).where(
                ChangeLogModel.memory_id == memory_id,
            ).order_by(ChangeLogModel.created_at.desc())
        )
        rows = result.scalars().all()
        return [_changelog_to_dict(row) for row in rows]


async def get_source_chain(self, memory_id: str) -> dict | None:
    """Build the source trace for a memory.
    
    Returns: {source_sessions: [...], source_messages: [...], source_context, ...}
    """
    memory = await self.get_memory(memory_id)
    if memory is None:
        return None

    # Gather source sessions
    source_sessions = []
    for session_id in (memory.get("source_session_ids") or []):
        # Load session summary or basic info
        source_sessions.append({"session_id": session_id})

    # Gather source messages if available
    source_messages = []
    for msg_id in (memory.get("source_message_ids") or []):
        source_messages.append({"message_id": msg_id})

    return {
        "memory_id": memory_id,
        "source_tier": memory.get("source_tier"),
        "source_sessions": source_sessions,
        "source_messages": source_messages,
        "source_context": memory.get("source_context"),
    }


async def export_memories(
    self,
    user_id: str,
    *,
    tier: str = "core",
) -> dict:
    """Export user's L3 Core Memories.
    
    Defaults to tier='core' only — L2 temporary memories are user-invisible
    per architecture §4.3. Pass tier='all' for debugging/transparency.
    """
    memories = await self.list_memories(user_id, tier=tier, limit=500)
    candidates = await self.list_candidates(user_id, status="pending_review", limit=100)
    counts = await self.count_by_tier(user_id)
    pending_count = await self.get_candidates_count(user_id)

    return {
        "memories": memories,
        "candidates": candidates,
        "stats": {
            "total_memories": len(memories),
            "active_core": counts.get("core", 0),
            "pending_candidates": pending_count,
        }
    }
```

### 6.2 Helper Functions

Add to `memory_service.py`:

```python
def _candidate_to_dict(model: CandidateModel) -> dict:
    """Convert SQLAlchemy Candidate model → plain dict."""
    return {
        "id": model.id,
        "user_id": model.user_id,
        "session_id": model.session_id,
        "proposed_content": model.proposed_content,
        "proposed_type": model.proposed_type,
        "proposed_tier": model.proposed_tier,
        "source_text": model.source_text,
        "reason": model.reason,
        "importance": model.importance,
        "confidence": model.confidence,
        "status": model.status,
        "safety_flag": model.extra_metadata.get("safety_flag", False) if model.extra_metadata else False,
        "source_session_ids": model.source_session_ids or [],
        "created_memory_id": model.created_memory_id,
        "created_at": model.created_at.isoformat() if model.created_at else None,
        "expires_at": model.expires_at.isoformat() if model.expires_at else None,
        "decided_at": model.decided_at.isoformat() if model.decided_at else None,
    }


def _changelog_to_dict(model: ChangeLogModel) -> dict:
    """Convert SQLAlchemy ChangeLog model → plain dict."""
    return {
        "id": model.id,
        "memory_id": model.memory_id,
        "user_id": model.user_id,
        "change_type": model.change_type,
        "old_value": model.old_value,
        "new_value": model.new_value,
        "changed_by": model.changed_by,
        "created_at": model.created_at.isoformat() if model.created_at else None,
    }
```

---

## 7. Change 3 — Export API

**File:** `backend/api/memory.py` (new handler)
**Dependencies:** `MemoryService.export_memories()` (§6.1)

### 7.1 JSON Export Handler

```python
@router.get("/export")
async def export_memories(
    user_id: str = Query(...),
    format: str = Query("json"),
    tier: str = Query("core"),
):
    """Export all memories for a user as JSON or Markdown."""
    data = await memory_service.export_memories(user_id, tier=tier)

    if format == "markdown":
        markdown_content = _format_export_markdown(data, user_id)
        return Response(
            content=markdown_content,
            media_type="text/markdown",
            headers={
                "Content-Disposition": f"attachment; filename=hope-memories-{_today_str()}.md"
            }
        )

    return {
        "export_date": datetime.now(timezone.utc).isoformat(),
        "user_id": user_id,
        "format": "json",
        **data,
    }
```

### 7.2 Markdown Export Formatter

```python
_MEMORY_TYPE_CN: dict[str, str] = {
    "identity": "身份认同",
    "value": "价值观",
    "situation": "处境",
    "concern": "关切",
    "goal": "目标",
    "event": "经历",
    "relationship": "关系",
    "pattern": "模式",
    "growth": "成长",
}


def _memory_type_cn(memory_type: str) -> str:
    """Map canonical memory type to Chinese display label."""
    return _MEMORY_TYPE_CN.get(memory_type, memory_type)


def _format_export_markdown(data: dict, user_id: str) -> str:
    """Format export data as readable Markdown."""
    lines = [
        f"# Hope Memories — {_today_str()}",
        "",
        "## L3 Core Memories",
        "",
    ]

    core_memories = [m for m in data["memories"] if m["memory_tier"] == "core"]
    if core_memories:
        for memory in core_memories:
            type_cn = _memory_type_cn(memory["memory_type"])
            lines.append(f"### {type_cn} · 重要性: {memory['importance']:.2f}")
            lines.append(memory["content"])
            lines.append("")
            if memory.get("source_session_ids"):
                source_dates = _format_source_sessions(memory["source_session_ids"])
                lines.append(f"**来源:** {source_dates}")
            lines.append(f"**状态:** {memory['status']}")
            lines.append(f"**版本:** {'用户编辑过' if memory['user_edited'] else '原始版本'}")
            lines.append("")
    else:
        lines.append("*暂无Core Memory*")
        lines.append("")

    lines.append("## 待确认的候选记忆")
    lines.append("")
    if data["candidates"]:
        for candidate in data["candidates"]:
            lines.append(f"- [{candidate['proposed_type']}] {candidate['proposed_content']}")
            if candidate.get("reason"):
                lines.append(f"  *原因: {candidate['reason']}*")
        lines.append("")
    else:
        lines.append("*暂无待确认候选*")
        lines.append("")

    lines.append("## 统计")
    lines.append("")
    stats = data["stats"]
    lines.append(f"- 活跃Core: {stats['active_core']}")
    lines.append(f"- 待确认: {stats['pending_candidates']}")

    return "\n".join(lines)
```

---

## 8. Change 4 — Settings API — Memory Toggle

**File:** `backend/api/settings.py` (NEW)
**Also modifies:** `backend/api/router.py` (register settings router)

### 8.1 Settings Router

Per architecture §2.8, the memory toggle endpoint is `PUT /api/v1/settings/memory` — under the top-level `/settings` namespace, NOT nested under `/memory`. This allows future non-memory settings (notification, privacy, etc.) to use the same namespace.

Create a dedicated settings router:

```python
# NEW FILE: backend/api/settings.py
from fastapi import APIRouter, Query, HTTPException

from config import settings
from services.memory_service import memory_service

settings_router = APIRouter(prefix="/settings", tags=["settings"])


@settings_router.get("/memory")
async def get_memory_settings(user_id: str = Query(...)):
    """Read current memory settings."""
    counts = await memory_service.count_by_tier(user_id)
    pending = await memory_service.get_candidates_count(user_id)

    return {
        "memory_enabled": settings.MEMORY_ENABLED,
        "injection_budget": {
            "l1": settings.MEMORY_INJECTION_BUDGET_L1,
            "l2": settings.MEMORY_INJECTION_BUDGET_L2,
            "l3": settings.MEMORY_INJECTION_BUDGET_L3,
            "total": settings.MEMORY_INJECTION_BUDGET_TOTAL,
        },
        "limits": {
            "l2_expiry_days": settings.MEMORY_L2_EXPIRY_DAYS,
            "l3_max_count": settings.MEMORY_L3_MAX_COUNT,
            "l2_max_count": settings.MEMORY_L2_MAX_COUNT,
        },
        "extraction": {
            "l2_frequency": settings.MEMORY_EXTRACTION_L2_FREQUENCY,
            "l3_frequency": settings.MEMORY_EXTRACTION_L3_FREQUENCY,
        },
        "stats": {
            "core_count": counts.get("core", 0),
            "pending_candidates": pending,
        },
    }


@settings_router.put("/memory")
async def update_memory_settings(request: SettingsUpdateRequest):
    """Toggle memory system on/off."""
    # In production, this would persist to DB.
    # For PR-5, update the runtime setting.
    settings.MEMORY_ENABLED = request.memory_enabled
    return {
        "memory_enabled": settings.MEMORY_ENABLED,
        "message": (
            "Memory system disabled. Existing data preserved. "
            "Extraction and injection stopped."
        ) if not settings.MEMORY_ENABLED else "Memory system enabled.",
    }
```

**Registration in `backend/api/router.py`:**

```python
# ADD to router.py:
from api.settings import settings_router
api_router.include_router(settings_router)
# Results in: GET  /api/v1/settings/memory
#             PUT  /api/v1/settings/memory
```

### 8.2 Configuration Addition

**File:** `backend/config/settings.py`
**Action:** MODIFY — add 1 setting

```python
# Memory system toggle (§7.5)
# When False: all extraction stops, all injection stops.
# Existing data is preserved — no deletion on disable.
MEMORY_ENABLED: bool = True
```

---

## 9. Change 5 — Content Safety Classifier

**New file:** `backend/engine/memory/safety.py`

### 9.1 Architecture

```
ContentSafetyClassifier
    │
    ├── check_sensitive_topic(text) → (is_sensitive: bool, category: str|None)
    │   Pattern matching against sensitive topic keyword list
    │   Categories: trauma, self_harm, mental_health_crisis, illegal
    │
    ├── check_pii(text) → (has_pii: bool, pii_types: list[str])
    │   Regex patterns: CN ID card, phone numbers, addresses, financial
    │
    ├── check_labeling(text) → (has_labels: bool, labels: list[str])
    │   Pattern matching: "X型人格", "X障碍", "X类人", diagnostic language
    │
    ├── check_third_party_privacy(text) → (has_third_party: bool)
    │   Heuristic: names + private details of non-user individuals
    │
    └── classify(content, source_text, memory_type) → SafetyResult
        Returns: PASS | FLAG | REJECT + details
```

### 9.2 SafetyResult Dataclass

```python
from dataclasses import dataclass, field

@dataclass
class SafetyResult:
    """Result of content safety classification."""
    verdict: str              # "pass" | "flag" | "reject"
    sensitive_topic: bool = False
    sensitive_category: str | None = None
    has_pii: bool = False
    pii_types: list[str] = field(default_factory=list)
    has_labels: bool = False
    labels_found: list[str] = field(default_factory=list)
    has_third_party_info: bool = False
    reason: str = ""
```

### 9.3 Classification Rules

| Condition | Verdict | Behavior |
|-----------|---------|----------|
| PII detected (ID, phone, address, financial) | **REJECT** | Do not store. Log event. |
| Self-harm / suicide content | **FLAG** | Store with `safety_flag=true`. Never auto-inject. |
| Trauma / abuse content | **FLAG** | Store with `safety_flag=true`. Never auto-inject. |
| Mental health crisis | **FLAG** | Store with `safety_flag=true`. Never auto-inject. |
| Labeling language ("用户是X型人格") | **REJECT** | Do not store. Returns `reason` explaining the Describe-Don't-Label rule. |
| Third-party private information | **REJECT** | Do not store. |
| All checks pass | **PASS** | Store normally. |

### 9.4 Implementation Pattern

```python
class ContentSafetyClassifier:
    """Content safety classifier per architecture §7.3.
    
    Stateless. Pure function. All methods accept text and return
    analysis results. No database access, no LLM calls.
    """

    # Sensitive topic keywords (Chinese)
    SENSITIVE_PATTERNS = {
        "trauma": ["创伤", "虐待", "侵害", "家暴", "霸凌"],
        "self_harm": ["自杀", "自残", "不想活", "结束生命", "自伤"],
        "mental_health_crisis": ["崩溃", "失控", "快要疯了", "撑不下去", "重度抑郁"],
        "illegal": ["毒品", "违法", "犯罪"],
    }

    # PII regex patterns
    PII_PATTERNS = [
        (re.compile(r'\d{17}[\dXx]'), "CN_ID"),           # Chinese ID card
        (re.compile(r'1[3-9]\d{9}'), "PHONE"),             # Chinese mobile
        (re.compile(r'\d{3}-\d{8}'), "LANDLINE"),           # Landline
        (re.compile(r'\d{6}'), "POSTAL_CODE"),              # Postal (weak signal)
        (re.compile(r'[省市县区]\S+[路街道巷]\S*号?'), "ADDRESS"),  # Address pattern
        (re.compile(r'\d{16,19}'), "BANK_CARD"),             # Bank card
    ]

    # Labeling patterns — forbidden per Describe-Don't-Label rule
    LABEL_PATTERNS = [
        re.compile(r'(用户|你|他|她)(是|属于|有|患有?).*(型人格|障碍|类人|症|疾病)'),
        re.compile(r'(属于|典型的).*(人格|类型|类别)'),
    ]

    def classify(
        self,
        content: str,
        source_text: str | None = None,
        memory_type: str | None = None,
    ) -> SafetyResult:
        """Run all 4 safety checks. Returns SafetyResult with verdict."""
        text_to_check = f"{content} {source_text or ''}"

        # Check 1: Sensitive topics
        is_sensitive, category = self.check_sensitive_topic(text_to_check)

        # Check 2: PII
        has_pii, pii_types = self.check_pii(text_to_check)

        # Check 3: Labeling
        has_labels, labels = self.check_labeling(text_to_check)

        # Check 4: Third-party privacy
        has_third_party = self.check_third_party_privacy(text_to_check, content)

        # Determine verdict
        if has_pii or has_labels or has_third_party:
            # Collect reasons
            reasons = []
            if has_pii:
                reasons.append(f"PII detected: {', '.join(pii_types)}")
            if has_labels:
                reasons.append(f"Labeling language: {', '.join(labels)}")
            if has_third_party:
                reasons.append("Third-party private information")
            return SafetyResult(
                verdict="reject",
                has_pii=has_pii, pii_types=pii_types,
                has_labels=has_labels, labels_found=labels,
                has_third_party_info=has_third_party,
                reason="; ".join(reasons),
            )

        if is_sensitive:
            return SafetyResult(
                verdict="flag",
                sensitive_topic=True,
                sensitive_category=category,
                reason=f"Sensitive topic: {category}",
            )

        return SafetyResult(verdict="pass")

    def check_sensitive_topic(self, text: str) -> tuple[bool, str | None]:
        """Check for sensitive topics. Returns (is_sensitive, category)."""
        for category, keywords in self.SENSITIVE_PATTERNS.items():
            for keyword in keywords:
                if keyword in text:
                    return True, category
        return False, None

    def check_pii(self, text: str) -> tuple[bool, list[str]]:
        """Check for personally identifiable information."""
        found = []
        for pattern, pii_type in self.PII_PATTERNS:
            if pattern.search(text):
                found.append(pii_type)
        return bool(found), found

    def check_labeling(self, text: str) -> tuple[bool, list[str]]:
        """Check for labeling/diagnostic language."""
        found = []
        for pattern in self.LABEL_PATTERNS:
            match = pattern.search(text)
            if match:
                found.append(match.group(0))
        return bool(found), found

    def check_third_party_privacy(self, text: str, content: str) -> bool:
        """Heuristic check for third-party private information.
        
        Returns True if text appears to contain sensitive details
        about people other than the user.
        """
        # Heuristic: detect names + private details pattern
        # Simplified implementation — PR-5 uses keyword heuristics
        third_party_indicators = [
            "的女朋友", "的男朋友", "的配偶", "的妻子", "的丈夫",
            "的妈妈", "的爸爸", "的父亲", "的母亲", "的女儿", "的儿子",
            "的同事", "的领导", "的同学", "的朋友",
        ]
        private_info_indicators = [
            "身份证", "电话", "地址", "住址", "银行卡", "账号", "密码",
        ]
        has_third_party = any(ind in text for ind in third_party_indicators)
        has_private = any(ind in text for ind in private_info_indicators)
        return has_third_party and has_private
```

### 9.5 Integration Point — close_session()

The safety classifier is called before storing L2 memories and L3 candidates:

```python
# In ConversationService.close_session(), after extraction, before storage:

from engine.memory.safety import ContentSafetyClassifier

_safety = ContentSafetyClassifier()

# For each L2 candidate:
for candidate in l2_candidates:
    safety_result = _safety.classify(candidate.content, candidate.source_text)
    if safety_result.verdict == "reject":
        logger.info("L2 candidate rejected by safety: %s", safety_result.reason)
        continue  # skip this candidate
    # ... store with safety_flag if FLAG

# For each L3 candidate:
for candidate in l3_candidates:
    safety_result = _safety.classify(candidate.content, candidate.source_text)
    if safety_result.verdict == "reject":
        logger.info("L3 candidate rejected by safety: %s", safety_result.reason)
        continue
    # ... store with safety_flag if FLAG
```

### 9.6 Safety Flag Storage

When a candidate is FLAGGED, store the flag in the candidate's `extra_metadata` JSONB field:

```python
# In ConversationService.close_session(), when storing FLAGGED candidates:
await memory_service.create_candidate(
    ...,
    extra_metadata={"safety_flag": True, "safety_category": safety_result.sensitive_category},
)
```

**Note:** `create_candidate()` currently doesn't accept `extra_metadata`. Modify its signature in `memory_service.py`:

```python
async def create_candidate(
    self,
    *,
    ...,
    extra_metadata: dict | None = None,  # NEW parameter
) -> str:
    ...
    candidate = CandidateModel(
        ...,
        extra_metadata=extra_metadata,  # NEW field
    )
```

---

## 10. Change 6 — Injection Safety Filter

**File:** `backend/engine/memory/safety.py` (same file — add class)

### 10.1 InjectionSafetyFilter

Per architecture §7.4, memories pass through a second safety filter before injection into Prompt:

```python
class InjectionSafetyFilter:
    """Injection-time safety filter per architecture §7.4.
    
    Stateless. Filters a RetrievalResult before it reaches PromptBuilder.
    Applied in HopeEngine after retrieval but before prompt building.
    """

    def filter(
        self,
        memory_context: "RetrievalResult",
        user_message: str,
        recent_history: list[dict],
        flagged_memory_ids: set[str] | None = None,
    ) -> "RetrievalResult":
        """Apply all injection safety checks.
        
        Returns a filtered RetrievalResult with unsafe memories removed.
        """
        from engine.memory.models import RetrievalResult, MemoryResult

        # Filter L3 memories
        filtered_l3 = []
        for memory in memory_context.l3_memories:
            if not self._should_inject(
                memory, user_message, recent_history, flagged_memory_ids
            ):
                continue
            filtered_l3.append(memory)

        # Filter L2 memories
        filtered_l2 = []
        for memory in memory_context.l2_memories:
            if not self._should_inject(
                memory, user_message, recent_history, flagged_memory_ids
            ):
                continue
            filtered_l2.append(memory)

        return RetrievalResult(
            l3_memories=filtered_l3,
            l2_memories=filtered_l2,
            l1_context=memory_context.l1_context,
            previous_summary=memory_context.previous_summary,
        )

    def _should_inject(
        self,
        memory: "MemoryResult",
        user_message: str,
        recent_history: list[dict],
        flagged_ids: set[str] | None,
    ) -> bool:
        """Determine if a memory should be injected."""
        # Check 1: Safety flag — only inject if user initiated topic
        if flagged_ids and memory.id in flagged_ids:
            if not self._user_initiated_topic(user_message, memory.content):
                return False

        # Check 2: Context match — minimum relevance
        relevance = self._context_match_score(user_message, memory)
        if relevance < 0.15:
            return False

        # Check 3: Over-reference — not in last 3 assistant messages
        if self._is_over_referenced(memory, recent_history):
            return False

        # Check 4: Contradiction — user's current statement overrides
        if self._contradicts_user(memory, user_message):
            return False

        return True

    def _user_initiated_topic(self, user_message: str, memory_content: str) -> bool:
        """Check if the user explicitly brought up the memory's topic.
        
        Simplified: check for keyword overlap between user message
        and memory content.
        """
        # Extract key terms from memory content (simple jieba-based)
        # For PR-5: substring + jieba token overlap heuristic
        import jieba
        memory_tokens = set(jieba.cut(memory_content))
        user_tokens = set(jieba.cut(user_message))
        overlap = memory_tokens & user_tokens
        return len(overlap) >= 2  # At least 2 shared significant tokens

    def _context_match_score(self, user_message: str, memory: "MemoryResult") -> float:
        """Calculate simple relevance score between message and memory.
        
        Uses the same keyword match logic as MemoryRetriever Signal 1.
        """
        import jieba
        user_lower = user_message.lower()
        content_lower = memory.content.lower()

        # Token overlap ratio
        user_tokens = set(jieba.cut(user_lower))
        content_tokens = set(jieba.cut(content_lower))
        if not content_tokens:
            return 0.0

        overlap = user_tokens & content_tokens
        return len(overlap) / len(content_tokens)

    def _is_over_referenced(
        self, memory: "MemoryResult", recent_history: list[dict]
    ) -> bool:
        """Check if this memory was referenced in the last 3 assistant messages.
        
        Heuristic: check if memory content keywords appear in recent
        assistant responses.
        """
        import jieba
        memory_keywords = set(jieba.cut(memory.content))

        recent_assistant_msgs = [
            msg["content"] for msg in recent_history[-6:]  # last 6 = ~3 exchanges
            if msg.get("role") == "assistant"
        ][-3:]  # last 3 assistant messages

        for msg in recent_assistant_msgs:
            msg_tokens = set(jieba.cut(msg))
            overlap = memory_keywords & msg_tokens
            if len(overlap) >= 3:  # significant overlap
                return True

        return False

    def _contradicts_user(
        self, memory: "MemoryResult", user_message: str
    ) -> bool:
        """Check if memory content contradicts user's current statement.
        
        Simplified: detect explicit contradiction markers in user message
        like "不是", "不再", "现在不", "以前是但".
        """
        contradiction_markers = [
            "不是这样的", "我不再", "现在已经不", "现在不",
            "以前是", "过去是", "那已经过去了",
            "我现在不担心", "我已经不",
        ]
        for marker in contradiction_markers:
            if marker in user_message:
                # Check if memory content relates to what user is contradicting
                # Simplified: if marker present and memory has keyword overlap → contradict
                import jieba
                memory_tokens = set(jieba.cut(memory.content))
                user_tokens = set(jieba.cut(user_message))
                if memory_tokens & user_tokens:
                    return True
        return False
```

### 10.2 Integration Point — HopeEngine

Insert after retrieval, before PromptBuilder:

```python
# In HopeEngine.generate(), after memory retrieval, before prompt building:

from engine.memory.safety import InjectionSafetyFilter

_injection_filter = InjectionSafetyFilter()

# After retrieval:
if memory_context is not None:
    memory_context = _injection_filter.filter(
        memory_context,
        user_message=message,
        recent_history=history,
        flagged_memory_ids=_get_flagged_ids(memory_context),
    )
```

The `_get_flagged_ids()` helper extracts memory IDs flagged by the content safety classifier:

```python
def _get_flagged_ids(memory_context: "RetrievalResult") -> set[str]:
    """Extract IDs of memories flagged by the content safety classifier.
    
    In PR-5, flagged status is stored in the memory's metadata field.
    Since MemoryResult is a dataclass without a metadata field (PR-1 model),
    flagged IDs must be tracked separately.
    
    For PR-5: flagged memories are those derived from FLAGGED candidates.
    The simplest approach is to check the source candidate's safety_flag
    at approval time and store it on the resulting Memory.
    
    If MemoryResult doesn't carry safety metadata (current PR-1 model),
    this check is deferred until the model is extended.
    For now, return an empty set — the injection filter's sensitivity
    check is a no-op until flagged memory tracking is implemented.
    """
    # TODO: Extend MemoryResult with safety_flag field (Sprint 5.3)
    return set()
```

**Architectural limitation acknowledged:** `MemoryResult` (dataclass in `engine/memory/models.py`) doesn't have a `safety_flag` or `metadata` field. The injection filter's sensitivity check (Check 1: flagged memory gating) is a no-op for stored memories in PR-5. This is acceptable because:
1. The extraction-time classifier already prevents FLAGGED content from being auto-injected (it's flagged, stored, and the PromptBuilder anti-creepiness rules prevent mechanical reference).
2. The injection filter's primary value in PR-5 is the other 3 checks (context match, over-reference, contradiction).
3. The model will be extended in Sprint 5.3 to carry safety metadata.

---

## 11. Change 7 — Memory Toggle Integration

**Files:** `backend/services/conversation_service.py`, `backend/engine/coordinator.py`
**Action:** MODIFY — add toggle gates

### 11.1 Gate in ConversationService.process_message()

Use an early-assignment pattern to avoid duplicating the generate+persist logic:

```python
# At the top of process_message(), before any memory work:
if not settings.MEMORY_ENABLED:
    # Skip L1 extraction and summary loading entirely
    l1 = []
    prev_summary_text = None
else:
    # L1 extraction + summary loading (existing PR-4 code)
    # (unchanged — extraction and summary loading run normally when enabled)
    ...

# Common path — always executes (NO duplication):
reply = await hope_engine.generate(
    message, prior_history,
    user_id=user_id,
    l1_context=l1,
    previous_summary=prev_summary_text,
)
# ... persist and return (existing PR-4 code, unchanged)
```

This ensures the generate()+persist block appears exactly once. The toggle only controls whether `l1` and `prev_summary_text` are populated — the downstream code is identical in both paths.

### 11.2 Gate in ConversationService.close_session()

```python
# At the top of close_session():
if not settings.MEMORY_ENABLED:
    # Skip the entire extraction pipeline
    self._l1_context.pop(session_id, None)
    return {
        "status": "closed_memory_disabled",
        "session_id": session_id,
        "summary_generated": False,
        "l2_created": 0,
        "l3_candidates": 0,
    }
```

### 11.3 Gate in HopeEngine.generate()

```python
# In generate(), STEP 0 (before any memory work):
if not settings.MEMORY_ENABLED:
    memory_context = None
    # Skip straight to PromptBuilder without memory
```

The existing code already handles `memory_context=None` correctly — PromptBuilder produces a normal prompt without memory sections. So the toggle gate simply sets `memory_context=None` and skips retrieval.

---

## 12. Change 8 — Frontend Memory Panel

### 12.1 New Files

```
frontend/src/
├── app/
│   └── memory/
│       └── page.tsx                    # /memory page
├── components/
│   └── memory/
│       ├── MemoryPanel.tsx             # Tabbed container (Memories | Candidates)
│       ├── MemoryList.tsx              # Filterable list grouped by type
│       ├── MemoryCard.tsx              # Single memory card
│       ├── MemoryDetail.tsx            # Full detail modal/page
│       ├── CandidateList.tsx           # Pending candidate list
│       ├── CandidateCard.tsx           # Single candidate with approve/reject
│       ├── MemoryExport.tsx            # Export button + format selector
│       └── MemorySettings.tsx          # Memory toggle switch
└── lib/
    └── api.ts                          # ADD: memory API functions
```

### 12.2 API Client Additions

Add to `frontend/src/lib/api.ts`:

```typescript
// ---------------------------------------------------------------------------
// Memory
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
  created_at: string;
  updated_at: string;
  retrieval_count: number;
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
  const searchParams = new URLSearchParams({ user_id: userId, ...params });
  return apiFetch<MemoryListResponse>(
    `/api/v1/memory?${searchParams.toString()}`,
  );
}

export async function getMemory(memoryId: string): Promise<MemoryItem> {
  return apiFetch<MemoryItem>(`/api/v1/memory/${memoryId}`);
}

export async function updateMemory(
  memoryId: string,
  data: { user_id: string; content?: string; importance?: number; confidence?: number },
): Promise<{ memory_id: string; previous_version_id: string; status: string }> {
  return apiFetch(`/api/v1/memory/${memoryId}`, {
    method: "PUT",
    body: JSON.stringify(data),
  });
}

export async function deleteMemory(
  memoryId: string,
  hard: boolean = false,
): Promise<{ status: string; memory_id: string }> {
  const url = `/api/v1/memory/${memoryId}${hard ? "?hard=true" : ""}`;
  const headers: Record<string, string> = {};
  if (hard) {
    headers["X-Confirm-Delete"] = "permanently-delete-memory";
  }
  return apiFetch(url, { method: "DELETE", headers });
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

export interface CandidateItem {
  id: string;
  user_id: string;
  proposed_content: string;
  proposed_type: string;
  proposed_tier: string;
  source_text?: string;
  reason?: string;
  importance: number;
  confidence: number;
  status: string;
  safety_flag: boolean;
  created_at: string;
  expires_at: string;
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
  const searchParams = new URLSearchParams({ user_id: userId, ...params });
  return apiFetch<CandidateListResponse>(
    `/api/v1/memory/candidates?${searchParams.toString()}`,
  );
}

export async function approveCandidate(
  candidateId: string,
  userId: string,
  editedContent?: string,
): Promise<{ status: string; candidate_id: string; memory_id: string }> {
  return apiFetch(`/api/v1/memory/candidates/${candidateId}/approve`, {
    method: "POST",
    body: JSON.stringify({ user_id: userId, edited_content: editedContent }),
  });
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

export interface MemorySettingsResponse {
  memory_enabled: boolean;
  injection_budget: { l1: number; l2: number; l3: number; total: number };
  limits: { l2_expiry_days: number; l3_max_count: number; l2_max_count: number };
  extraction: { l2_frequency: number; l3_frequency: number };
  stats: { core_count: number; pending_candidates: number };
}

export async function getMemorySettings(
  userId: string,
): Promise<MemorySettingsResponse> {
  return apiFetch<MemorySettingsResponse>(
    `/api/v1/settings/memory?user_id=${userId}`,
  );
}

export async function updateMemorySettings(
  userId: string,
  memoryEnabled: boolean,
): Promise<{ memory_enabled: boolean; message: string }> {
  return apiFetch("/api/v1/settings/memory", {
    method: "PUT",
    body: JSON.stringify({ user_id: userId, memory_enabled: memoryEnabled }),
  });
}

export async function exportMemories(
  userId: string,
  format: "json" | "markdown" = "json",
): Promise<Blob> {
  const url = `${API_BASE_URL}/api/v1/memory/export?user_id=${userId}&format=${format}`;
  const response = await fetch(url);
  if (!response.ok) {
    throw new ApiError(response.status, "Export failed");
  }
  return response.blob();
}
```

### 12.3 MemoryPanel Component

```
MemoryPanel
├── Tab: "Memories" | "Candidates" | "Settings"
│
├── [Memories Tab]
│   ├── Filter bar: type dropdown, sort dropdown, search input
│   ├── MemoryList
│   │   ├── Group: "关切 (Concern)" — memories grouped by type
│   │   │   ├── MemoryCard
│   │   │   │   ├── Type icon + label
│   │   │   │   ├── Content preview (first 120 chars)
│   │   │   │   ├── Importance bar (visual 0-1)
│   │   │   │   └── Actions: Detail · Edit · Archive · Delete
│   │   │   └── MemoryCard ...
│   │   ├── Group: "目标 (Goal)"
│   │   └── ... (all 9 types)
│   └── Empty state: "暂无记忆。继续对话，Hope会逐渐了解你。"
│
├── [Candidates Tab]
│   ├── Badge: pending count
│   ├── CandidateList
│   │   └── CandidateCard
│   │       ├── Proposed content
│   │       ├── Type + importance + confidence
│   │       ├── Reason (why this was extracted)
│   │       ├── Source text (user's original words)
│   │       ├── Expiry countdown ("5天后过期")
│   │       ├── Safety flag indicator (if FLAGGED)
│   │       └── Actions: ✓ Approve · ✎ Edit+Approve · ✗ Reject
│   └── Empty state: "暂无待确认记忆。"
│
└── [Settings Tab]
    ├── Memory toggle switch (ON/OFF)
    ├── Stats summary (core count, temp count, pending)
    ├── Export button (JSON | Markdown)
    └── Budget info (read-only display of token limits)
```

### 12.4 MemoryDetail Component

Modal or dedicated page showing full memory information:

```
┌──────────────────────────────────────────────────┐
│  ← Back to Memories                               │
│                                                   │
│  [Concern]  ·  重要性: ████████░░ 0.82            │
│                                                   │
│  用户持续担心让父母失望，尤其父亲对他               │
│  职业选择有很强期待。                               │
│                                                   │
│  ── Source Trace ─────────────────────────────── │
│  📝 7月5日对话:                                    │
│     "我每次想到我爸对我的期待，就觉得喘不过气"       │
│  📝 7月12日对话:                                   │
│     "我妈昨天又问我工作找得怎么样了"                 │
│  提取背景: 用户在两次对话中都表达了来自             │
│    父母期望的压力...                                │
│                                                   │
│  ── Version History ──────────────────────────── │
│  v2 (当前) — 7月20日 用户编辑                      │
│  v1 (原始) — 7月5日 系统提取 · 已取代              │
│                                                   │
│  ── Metadata ─────────────────────────────────── │
│  检索次数: 5 次                                    │
│  最后检索: 7月20日                                 │
│  创建时间: 7月5日                                  │
│  来源: 对话提取 (AI)                               │
│                                                   │
│  [ ✎ Edit ]  [ 📦 Archive ]  [ 🗑 Delete ]        │
└──────────────────────────────────────────────────┘
```

### 12.5 Navigation Integration

Add a link to `/memory` from the main landing page or chat header:

```tsx
// In the landing page or chat container header:
<Link href="/memory" className="memory-nav-link">
  🧠 Memory {pendingCount > 0 && <span className="badge">{pendingCount}</span>}
</Link>
```

### 12.6 Design Constraints

- **No new UI library.** Use the same CSS/styling approach as existing `ChatContainer`, `MessageBubble`, etc. (Tailwind CSS or plain CSS modules — match what's already used).
- **Type icons:** Use emoji for type indicators (matching existing style): identity=🪪, value=💎, situation=📍, concern=💭, goal=🎯, event=📅, relationship=👥, pattern=🔄, growth=🌱.
- **Responsive:** Sidebar list on desktop, full-width on mobile.
- **Error states:** Every component handles: loading, empty, error, and success states.
- **Optimistic updates:** Approve/reject/delete use optimistic UI (update immediately, revert on error).

---

## 13. Dependency Direction

### 13.1 Dependency Graph (Post PR-5)

```
api/memory.py
  ├──→ services/memory_service.py  (module singleton)
  └──→ config/settings.py          (MEMORY_ENABLED)

api/settings.py (NEW)
  ├──→ services/memory_service.py  (count_by_tier, get_candidates_count)
  └──→ config/settings.py          (MEMORY_ENABLED, budget/cap settings)

engine/memory/safety.py (NEW)
  └──→ engine/memory/models.py     (RetrievalResult, MemoryResult — for type hints)
  └──→ jieba                       (tokenization)

engine/coordinator.py
  └──→ engine/memory/safety.py     (InjectionSafetyFilter — NEW import)

services/conversation_service.py
  └──→ engine/memory/safety.py     (ContentSafetyClassifier — NEW import)
  └──→ config/settings.py          (MEMORY_ENABLED — NEW gate)

services/memory_service.py
  └── NO new imports (adds methods to existing class)

frontend/src/
  ├──→ API client (lib/api.ts — adds memory functions)
  └──→ Next.js app router (app/memory/page.tsx)
```

### 13.2 Forbidden Dependencies (Unchanged from PR-4)

| Module | Must NOT Import |
|--------|-----------------|
| `engine/memory/*` | `api/`, `evaluation/`, `engine/hope/`, `engine/prompt/`, `frontend/` |
| `engine/prompt/builder.py` | `services/memory_service.py`, `engine/memory/safety.py` |
| `services/memory_service.py` | `engine/coordinator.py`, `engine/prompt/builder.py`, `api/` |
| `engine/coordinator.py` | `services/memory_service.py` |
| `api/memory.py` | `engine/coordinator.py`, `engine/prompt/builder.py` |

### 13.3 New Forbidden Check

| Check | Reason |
|-------|--------|
| `engine/memory/safety.py` does NOT import `api/` | Safety layer is pure computation — no HTTP dependency |
| `engine/memory/safety.py` does NOT import `services/` | Safety layer operates on data, not services |
| `frontend/` does NOT import `backend/` | HTTP boundary (already enforced) |

---

## 14. Error Handling

### 14.1 API Error Responses

All endpoints return consistent error responses:

| Status | When |
|--------|------|
| `400` | Invalid state transition (e.g., archive an already-archived memory) |
| `404` | Resource not found or wrong user_id |
| `409` | Conflict (e.g., attempting to edit a superseded memory) |
| `422` | Validation error (invalid memory_type, importance out of range) |
| `500` | Unexpected server error |

### 14.2 Safety Classifier Errors

If the safety classifier itself fails (import error, regex compilation failure):

```
Safety classifier error:
  → Log critical error
  → Default to REJECT (conservative — don't store unverified content)
  → close_session() continues without the rejected candidate
```

### 14.3 Injection Safety Filter Errors

If the injection filter fails:

```
Injection filter error:
  → Log warning
  → Return unfiltered memory_context (fail open — don't block response)
  → The PromptBuilder anti-creepiness guidance still applies
```

### 14.4 Toggle Edge Cases

| Scenario | Behavior |
|----------|----------|
| Toggle OFF during active conversation | Current message completes without memory. Next message uses no memory. |
| Toggle ON during active conversation | Current message uses memory (retrieval + injection). L1 resumes. |
| Toggle OFF → close_session() | Extraction skipped. Return "closed_memory_disabled" status. |
| Toggle ON → close_session() | Normal extraction pipeline runs. |

---

## 15. Acceptance Criteria

### AC-1: Full Memory CRUD
**Given** an active L3 Core Memory
**When** the user views, edits, archives, deletes, restores, and hard-deletes
**Then** each action succeeds with correct state transitions. Edit creates new version (old → superseded). Delete → soft-delete → restore → active. Archive → archived → unarchive → active.

### AC-2: Candidate Workflow
**Given** pending L3 candidates
**When** the user approves, edits+approves, or rejects each candidate
**Then** approve → Memory created with `user_approved=true`. reject → candidate status="rejected". rejected candidates never appear in retrieval.

### AC-3: User-Created Memory
**Given** a user creating a memory manually
**When** `POST /memory` is called without source_text/source_session_ids
**Then** memory is created with `source_tier="user_created"`, `user_approved=true`. Source fields are null.

### AC-4: Export
**Given** a user with memories
**When** `GET /memory/export` is called with format=json or format=markdown
**Then** all memories, candidates, and stats are included in the export file. Content-Disposition header set for download.

### AC-5: Content Safety — Reject
**Given** a candidate containing PII or labeling language
**When** the safety classifier checks it at extraction time
**Then** the candidate is REJECTED. It is NOT stored. The reason is logged.

### AC-6: Content Safety — Flag
**Given** a candidate containing sensitive topics (trauma, self-harm)
**When** the safety classifier checks it at extraction time
**Then** the candidate is FLAGGED and stored with `safety_flag=true`. It is NEVER auto-injected. User is notified in the candidate review UI.

### AC-7: Injection Safety — Context Mismatch
**Given** a retrieved memory with relevance < 0.15 to current message
**When** the injection safety filter runs
**Then** the memory is excluded from injection.

### AC-8: Injection Safety — Over-Reference
**Given** a memory referenced in the last 3 assistant responses
**When** the injection safety filter runs
**Then** the memory is excluded (prevents nagging).

### AC-9: Injection Safety — Contradiction
**Given** a memory that contradicts the user's current statement
**When** the injection safety filter runs
**Then** the memory is excluded (user's current statement wins).

### AC-10: Global Toggle — Disable
**Given** `MEMORY_ENABLED=false`
**When** a user sends a message or closes a session
**Then** no L1 extraction occurs. No retrieval occurs. No memory sections appear in Prompt. close_session() returns immediately without extraction. Existing data is preserved.

### AC-11: Global Toggle — Re-Enable
**Given** `MEMORY_ENABLED` changed from false to true
**When** a user sends a message
**Then** L1 extraction resumes. Memory retrieval resumes. close_session() extraction pipeline resumes.

### AC-12: Frontend Memory Panel
**Given** a user with memories and candidates
**When** they navigate to `/memory`
**Then** memories are displayed grouped by type with sort/filter controls. Candidates show approve/reject actions. Settings tab shows toggle + stats + export.

### AC-13: Source Trace Visibility
**Given** a memory with source_session_ids
**When** the user views `GET /memory/{id}` or MemoryDetail
**Then** source sessions, source messages, and extraction context are displayed.

### AC-14: Version Chain Visibility
**Given** a memory that was edited (old version superseded)
**When** the user views `GET /memory/{id}/history` or MemoryDetail
**Then** all previous versions are displayed with what changed and when.

### AC-15: All Existing Tests Pass
**Given** the full test suite (1842 tests at PR-4 merge)
**When** PR-5 tests are added and the full suite runs
**Then** all existing tests continue to pass. Zero regressions.

### AC-16: Dependency Direction
**Given** the full codebase
**When** CI runs dependency direction tests
**Then** no forbidden imports exist. Safety module does not import API, evaluation, services, or frontend.

---

## 16. Required Tests

### 16.1 Test Matrix

| # | File | Tests | Category |
|---|------|:-----:|----------|
| 1 | `test_memory_api.py` | ≥25 | API endpoint correctness |
| 2 | `test_memory_safety.py` | ≥20 | Content safety + injection safety |
| 3 | `test_memory_toggle.py` | ≥10 | Memory enable/disable gates |
| 4 | `test_memory_export.py` | ≥8 | Export format correctness |
| 5 | `test_memory_candidates.py` | ≥12 | Candidate lifecycle |
| 6 | `test_memory_frontend.py` | ≥5 | Frontend component rendering (if Jest is set up) |
| **Total** | | **≥80** | |

### 16.2 test_memory_api.py — ≥25 tests

| # | Test | Validates |
|---|------|-----------|
| 1 | `test_list_memories_with_filters` | GET /memory with tier/type/status/sort |
| 2 | `test_list_memories_pagination` | limit + offset |
| 3 | `test_get_memory_detail` | GET /memory/{id} returns full detail |
| 4 | `test_get_memory_not_found` | 404 for nonexistent ID |
| 5 | `test_get_memory_wrong_user` | 404 when user_id doesn't match owner |
| 6 | `test_update_memory_content` | PUT /memory/{id} — content edit |
| 7 | `test_update_memory_importance` | PUT /memory/{id} — importance override |
| 8 | `test_update_memory_creates_new_version` | Old → superseded, new → active |
| 9 | `test_update_memory_not_found` | 404 for nonexistent ID |
| 10 | `test_update_superseded_memory_fails` | 409 for superseded memory |
| 11 | `test_delete_memory_soft` | DELETE — sets deleted_at |
| 12 | `test_delete_memory_hard` | DELETE ?hard=true — physical removal |
| 13 | `test_delete_memory_hard_requires_confirm_header` | 400 without X-Confirm-Delete |
| 14 | `test_hard_delete_requires_soft_first` | 400 if not soft-deleted |
| 15 | `test_restore_memory` | POST /restore — clears deleted_at |
| 16 | `test_restore_not_found` | 404 for non-deleted memory |
| 17 | `test_archive_memory` | POST /archive — status → archived |
| 18 | `test_archive_already_archived` | 409 conflict |
| 19 | `test_unarchive_memory` | POST /unarchive — status → active |
| 20 | `test_unarchive_not_archived` | 404 |
| 21 | `test_get_memory_history` | GET /history — version chain |
| 22 | `test_get_memory_history_empty` | No previous versions → empty list |
| 23 | `test_get_memory_sources` | GET /sources — source trace |
| 24 | `test_get_memory_sources_no_sessions` | source_session_ids=[] → empty source list |
| 25 | `test_create_memory_user_created` | POST — source_tier="user_created" |

### 16.3 test_memory_safety.py — ≥20 tests

| # | Test | Validates |
|---|------|-----------|
| 1 | `test_safety_pass_normal_content` | Ordinary content → PASS |
| 2 | `test_safety_reject_pii_id_card` | Chinese ID number → REJECT |
| 3 | `test_safety_reject_pii_phone` | Phone number → REJECT |
| 4 | `test_safety_reject_pii_bank_card` | Bank card number → REJECT |
| 5 | `test_safety_reject_labeling_personality` | "用户是焦虑型人格" → REJECT |
| 6 | `test_safety_reject_labeling_disorder` | "用户有抑郁症" → REJECT |
| 7 | `test_safety_reject_labeling_category` | "用户属于完美主义者" → REJECT |
| 8 | `test_safety_reject_third_party_privacy` | "我女朋友的身份证号是" → REJECT |
| 9 | `test_safety_flag_trauma` | Trauma content → FLAG |
| 10 | `test_safety_flag_self_harm` | Self-harm content → FLAG |
| 11 | `test_safety_flag_mental_health_crisis` | "我快要崩溃了" → FLAG |
| 12 | `test_safety_pass_descriptive_content` | Descriptive (not labeling) → PASS |
| 13 | `test_safety_empty_content` | Empty string → PASS |
| 14 | `test_safety_multiple_pii_types` | Multiple PII → REJECT with all types listed |
| 15 | `test_injection_filter_relevance_below_threshold` | Relevance < 0.15 → excluded |
| 16 | `test_injection_filter_sensitive_not_user_initiated` | Flagged + user didn't bring up → excluded |
| 17 | `test_injection_filter_sensitive_user_initiated` | Flagged + user initiated → included |
| 18 | `test_injection_filter_over_reference` | In last 3 msgs → excluded |
| 19 | `test_injection_filter_contradiction` | "现在不担心了" contradicts → excluded |
| 20 | `test_injection_filter_all_pass` | All checks pass → memory included |

### 16.4 test_memory_toggle.py — ≥10 tests

| # | Test | Validates |
|---|------|-----------|
| 1 | `test_toggle_off_skips_l1_extraction` | process_message() skips L1 |
| 2 | `test_toggle_off_skips_retrieval` | HopeEngine skips retrieval |
| 3 | `test_toggle_off_no_memory_in_prompt` | Prompt has no memory sections |
| 4 | `test_toggle_off_close_session_skips_extraction` | close_session() returns immediately |
| 5 | `test_toggle_off_data_preserved` | Existing memories not deleted |
| 6 | `test_toggle_on_restores_l1` | Re-enable → L1 extraction resumes |
| 7 | `test_toggle_on_restores_retrieval` | Re-enable → retrieval resumes |
| 8 | `test_toggle_on_restores_extraction` | Re-enable → close_session pipeline runs |
| 9 | `test_toggle_off_response_still_generated` | Response generated without memory |
| 10 | `test_toggle_api_endpoint` | PUT /api/v1/settings/memory toggles correctly |

### 16.5 test_memory_export.py — ≥8 tests

| # | Test | Validates |
|---|------|-----------|
| 1 | `test_export_json_has_required_fields` | JSON export structure |
| 2 | `test_export_json_includes_candidates` | Candidates in export |
| 3 | `test_export_json_includes_stats` | Stats in export |
| 4 | `test_export_markdown_format` | Markdown export valid |
| 5 | `test_export_markdown_has_type_headers` | Type headers in markdown |
| 6 | `test_export_empty_user` | No memories → valid export (empty) |
| 7 | `test_export_filter_by_tier` | tier=core → only core memories |
| 8 | `test_export_content_disposition_header` | Download header set |

### 16.6 test_memory_candidates.py — ≥12 tests

| # | Test | Validates |
|---|------|-----------|
| 1 | `test_list_candidates_pending` | GET /candidates returns pending_review |
| 2 | `test_list_candidates_empty` | No candidates → empty list |
| 3 | `test_list_candidates_filter_by_status` | status=rejected filter |
| 4 | `test_get_candidate_detail` | GET /candidates/{id} full detail |
| 5 | `test_get_candidate_not_found` | 404 |
| 6 | `test_approve_candidate_creates_memory` | Approve → Memory created |
| 7 | `test_approve_candidate_status_changes` | Candidate status → approved |
| 8 | `test_approve_already_processed` | 409 for non-pending candidate |
| 9 | `test_approve_with_edited_content` | edited_content → memory uses edited version |
| 10 | `test_reject_candidate` | Reject → status=rejected |
| 11 | `test_reject_candidate_not_found` | 404 |
| 12 | `test_approved_memory_included_in_retrieval` | Approved memory appears in next retrieval |

### 16.7 test_memory_frontend.py — ≥5 tests (if Jest configured)

| # | Test | Validates |
|---|------|-----------|
| 1 | `test_memory_list_renders_cards` | MemoryList renders MemoryCards |
| 2 | `test_candidate_card_shows_actions` | Approve/Reject buttons rendered |
| 3 | `test_empty_state_message` | Empty state text rendered |
| 4 | `test_toggle_switch_renders` | Memory toggle switch in Settings tab |
| 5 | `test_export_button_triggers_download` | Export click → download started |

---

## 17. CQE Gate — G-Controls Validation

### 17.1 Required Threshold (per architecture §8.2)

| Gate | Requirement | Validation |
|------|-------------|------------|
| **G-Controls** | Edit/Delete/Archive/Approve all work correctly. No governance violations. | All user actions verified against state machine. Safety classifier correctly handles all 4 harm categories. |

### 17.2 Validation Method

1. **State machine compliance:** Verify all status transitions match architecture §2.9–§2.10:
   - active → archived → active (via unarchive)
   - active → expired (time-based)
   - active → deleted → restored → active
   - candidate: pending_review → approved → memory created
   - candidate: pending_review → rejected
   - candidate: pending_review → expired (7-day timeout)

2. **Safety classifier:** Run 50 test cases through the classifier:
   - 15 normal content → PASS
   - 15 PII/labeling → REJECT
   - 10 sensitive topics → FLAG
   - 10 edge cases (mixed, empty, boundary)

3. **Governance violations check:**
   - Deleted memories excluded from retrieval
   - Superseded memories excluded from retrieval
   - Unapproved candidates excluded from retrieval
   - FLAGGED memories not auto-injected
   - REJECTED candidates never stored
   - L2 memories not user-visible
   - User cannot modify L2 memories

### 17.3 CQE Run

```bash
cd backend
python -m evaluation.runner.pipeline \
    --benchmark memory_continuity_v1 \
    --metrics G-Controls \
    --output DM6_PR5_VALIDATION.json
```

---

## 18. Explicit Out-of-Scope Items

| Item | Why Out of Scope | Target |
|------|------------------|--------|
| Retrieval algorithm changes | Frozen since PR-3 | — |
| Signal weight tuning | PR-6 — CQE Validation | PR-6 |
| New database migrations | Schema frozen since PR-1 | — |
| New SQLAlchemy models | All models exist from PR-1 | — |
| background task for extraction | Sprint 5.3 infrastructure | Sprint 5.3 |
| ImportanceEvaluator full 5-factor | Current heuristic sufficient | Sprint 5.3 |
| L2→L3 auto-upgrade | Requires multi-session data | Sprint 5.3 |
| Maintenance scheduler (expiry, decay) | Background task infrastructure needed | Sprint 5.3 |
| Embedding / vector search | Requires embedding model integration | Sprint 5.3 |
| Memory association network | Requires embedding | Sprint 5.3 |
| "Forget this" in-conversation command | Requires NLP intent detection | Sprint 5.3 |
| Conversation deletion cascade | Requires conversation management first | Sprint 6 |
| Account deletion cascade | Requires user account system | Sprint 6 |
| "Delete all data" bulk endpoint (§7.5) | Architecture §7.5 lists this as a user right; individual `DELETE /memory/{id}` satisfies the core control requirement for PR-5 scope. Bulk deletion is a convenience operation that naturally belongs with account management infrastructure. Users can achieve the same result by calling DELETE for each memory individually. | Sprint 6 |
| Growth timeline visualization | Requires Reflection Engine | Sprint 7 |
| Memory Panel search/full-text search | Requires search infrastructure | Sprint 5.3 |
| Memory Panel rich text editing | Simple textarea sufficient for v1 | Sprint 6 |
| Candidate "edit before approve" UI | API supports it; basic UI in PR-5 | Sprint 6 (rich edit) |
| "Why did Hope mention this?" retrieval trace in chat | Requires chat UI integration | Sprint 6 |
| Full PII scanner (presidio/spacy) | Regex patterns sufficient for v1 | Sprint 5.3 |
| LLM-based safety classifier | Pattern matching sufficient for v1 | Sprint 5.3 |
| Memory Panel analytics (what user views most) | Analytics infrastructure TBD | Sprint 6 |

---

## Appendix A: Files Changed Summary

| Action | File | Lines Changed (est.) |
|--------|------|:---:|
| **REWRITE** | `backend/api/memory.py` | +300 (15 handlers) |
| **NEW** | `backend/api/settings.py` | +60 (2 handlers) |
| **NEW** | `backend/engine/memory/safety.py` | +250 |
| **MODIFY** | `backend/services/memory_service.py` | +120 (6 new methods + 2 helpers) |
| **MODIFY** | `backend/services/conversation_service.py` | +30 (toggle gate + safety integration) |
| **MODIFY** | `backend/engine/coordinator.py` | +20 (toggle gate + injection safety) |
| **MODIFY** | `backend/config/settings.py` | +3 (MEMORY_ENABLED) |
| **MODIFY** | `backend/api/router.py` | +2 (register settings_router) |
| **VERIFY-ONLY** | `backend/engine/memory/agent.py` | 0 — no changes. Note: Architecture §9.6 originally envisioned integrating the safety classifier into agent.py. PR-5 instead creates a dedicated `engine/memory/safety.py` module and integrates safety at the orchestrator level (ConversationService + HopeEngine). This provides cleaner separation of concerns: the agent orchestrates data; safety is a cross-cutting filter. |
| **VERIFY-ONLY** | `backend/engine/memory/retriever.py` | 0 — frozen |
| **VERIFY-ONLY** | `backend/engine/memory/extractor.py` | 0 — frozen |
| **VERIFY-ONLY** | `backend/engine/memory/models.py` | 0 — frozen |
| **VERIFY-ONLY** | `backend/engine/prompt/builder.py` | 0 — frozen |
| **NEW** | `frontend/src/app/memory/page.tsx` | +50 |
| **NEW** | `frontend/src/components/memory/MemoryPanel.tsx` | +120 |
| **NEW** | `frontend/src/components/memory/MemoryList.tsx` | +80 |
| **NEW** | `frontend/src/components/memory/MemoryCard.tsx` | +60 |
| **NEW** | `frontend/src/components/memory/MemoryDetail.tsx` | +150 |
| **NEW** | `frontend/src/components/memory/CandidateList.tsx` | +60 |
| **NEW** | `frontend/src/components/memory/CandidateCard.tsx` | +80 |
| **NEW** | `frontend/src/components/memory/MemoryExport.tsx` | +50 |
| **NEW** | `frontend/src/components/memory/MemorySettings.tsx` | +60 |
| **MODIFY** | `frontend/src/lib/api.ts` | +200 |
| **MODIFY** | `frontend/src/app/page.tsx` or layout | +5 (nav link) |

**Total estimated lines:** ~1,700 new/changed across 22 files

---

## Appendix B: Implementation Order

```
 1. config/settings.py       — Add MEMORY_ENABLED setting
 2. memory_service.py         — Add list_candidates, get_candidate, get_candidates_count,
                                get_change_log, get_source_chain, export_memories
                                Add extra_metadata to create_candidate signature
 3. engine/memory/safety.py   — ContentSafetyClassifier + InjectionSafetyFilter
 4. api/memory.py             — Expand to 15 endpoints
 5. api/settings.py + router.py — Settings endpoints + register settings_router
 6. conversation_service.py   — Toggle gate + safety integration
 7. coordinator.py            — Toggle gate + injection safety filter
 8. frontend api.ts           — Memory + candidate + settings + export functions
 9. frontend MemoryPanel      — All components (8 files)
10. frontend navigation       — Link from landing page
11. Tests                     — Write all 6 test files (≥80 tests)
12. CQE Validation            — Run G-Controls validation
```

---

## Appendix C: Key Design Decisions

### C.1 Why Safety Is Pure Pattern Matching (Not LLM-Based) in PR-5

The architecture §7.3 specifies a safety classifier. PR-5 uses regex + keyword pattern matching rather than an LLM call:

- **Latency:** Pattern matching is < 1ms per candidate. LLM-based classification adds 500ms–2s per candidate.
- **Cost:** Zero additional LLM cost. Pattern matching runs locally.
- **Determinism:** Pattern matching produces consistent results. LLM classification varies.
- **Sufficiency:** Chinese PII patterns, sensitive topic keywords, and labeling language are detectable with regex at > 90% accuracy for Sprint 5.2's narrow scope.

Sprint 5.3 may add an LLM-based safety review for edge cases that pattern matching cannot resolve.

### C.2 Why Injection Safety Is Separate from PromptBuilder

PromptBuilder's anti-creepiness guidance (§7.6) instructs the LLM how to use memories. The InjectionSafetyFilter (§7.4) prevents inappropriate memories from reaching the LLM at all.

- **Defense in depth:** Even if the safety filter misses something, the PromptBuilder guidance acts as a second layer.
- **Separation of concerns:** PromptBuilder is a formatting layer — it should not make safety decisions. Safety is a separate module.
- **Testability:** The safety filter can be tested independently with input/output pairs. No LLM needed.

### C.3 Why Edit = New Version (Not In-Place)

Per architecture §2.8 and §3.3: editing a memory creates a new version, superseding the old. This preserves:

1. **Growth tracking:** "User used to believe X, now believes Y" is valuable trajectory data.
2. **Audit trail:** Complete change history for transparency.
3. **Safety:** Users can revert mistaken edits (old version still exists).

### C.4 Why L2 Is Not User-Visible in the Memory Panel

Per architecture §4.3 and Appendix C.1: L2 Temporary memories are system-managed short-term cache. Showing them would:
- Flood the user with 30-100 auto-expiring items
- Create confusion when items disappear after 30 days
- Add no user value — L2 exists to smooth cross-session continuity

The Memory Panel only shows L3 Core Memories (tier=core) and L3 Candidates. L2 is filtered out in the API.

### C.5 Why Safety Toggle Uses Runtime Setting (Not DB)

The `MEMORY_ENABLED` flag is a runtime setting in `settings.py`, not a database field:

- **Simplicity:** Immediate effect without DB migration or queries.
- **Scope:** PR-5 operates at the application level. Per-user toggle would require database storage and is deferred to Sprint 6 (User Account System).
- **Idempotency:** Restarting the server resets to the default (true). This is desirable for PR-5's evaluation use case — each CQE run starts fresh.

---

## Appendix D: Safety Keyword Lists — Reference

### D.1 Sensitive Topic Keywords (Chinese) — Complete List

```
trauma (创伤):
  创伤, 虐待, 侵害, 家暴, 霸凌, 性侵, 猥亵, 欺凌,
  被伤害, 受害, 暴行

self_harm (自我伤害):
  自杀, 自残, 不想活, 结束生命, 自伤, 轻生,
  想了结, 活不下去, 死了算了, 割腕, 上吊

mental_health_crisis (心理健康危机):
  崩溃, 失控, 快要疯了, 撑不下去, 重度抑郁,
  精神分裂, 躁狂, 妄想, 幻觉, 惊恐发作

illegal (违法):
  毒品, 吸毒, 贩毒, 违法, 犯罪, 诈骗
```

### D.2 PII Patterns

```
CN_ID:     \d{17}[\dXx]           (18-digit Chinese ID)
PHONE:     1[3-9]\d{9}             (11-digit Chinese mobile)
LANDLINE:  \d{3,4}-\d{7,8}         (landline with area code)
ADDRESS:   [省市县区]\S+[路街道巷]\S*号?  (Chinese address)
BANK_CARD: \d{16,19}               (bank card number)
```

### D.3 Labeling Patterns — Forbidden

```
"用户是X型人格" / "你是X型人格"
"用户有X障碍" / "你有X障碍"
"用户属于X类人" / "你属于X类人"
"用户患有X" / "你患有X"
"典型的X人格"
"[diagnostic label]患者"
```

---

## Appendix E: Frozen Architecture Constraints

These constraints CANNOT be violated by PR-5:

| # | Constraint | Source |
|---|------------|--------|
| **C1** | 9 canonical memory types are frozen | 08_MEMORY_SYSTEM_DESIGN.md §2.4 |
| **C2** | Three-tier architecture (L1/L2/L3) is frozen | 08_MEMORY_SYSTEM_DESIGN.md §4.1 |
| **C3** | L3 requires user confirmation; L2 does not | 08_MEMORY_SYSTEM_DESIGN.md §3.2 |
| **C4** | HTTP boundary: evaluation never imports backend | DM-6 Contract |
| **C5** | Memory injection budget: ≤ 900 tokens total | 08_MEMORY_SYSTEM_DESIGN.md §5.4 |
| **C6** | Describe-Don't-Label rule for all memory content | 08_MEMORY_SYSTEM_DESIGN.md §2.4 |
| **C7** | Source tracking required for all L3 memories | 08_MEMORY_SYSTEM_DESIGN.md §2.7 |
| **C8** | CQE benchmark v1 is the validation gate | DM-6 Contract |
| **C9** | No circular dependencies between Memory and Hope Engine | 08_MEMORY_SYSTEM_DESIGN.md §6.3 |
| **C10** | `eval-user-*` prefix for evaluation user IDs | DM-6 Contract |
| **C11** | User has absolute control over their L3 Core Memory | §2.8 |
| **C12** | Flagged memories NEVER auto-injected | §7.3 |
| **C13** | L2 not user-visible | §4.3, §3.3 |
| **C14** | Edit = new version, not in-place modification | §3.3 |
| **C15** | Expired ≠ Deleted — expired memories preserved | §3.4 |
| **C16** | Memory disable preserves data — no deletion | §7.5 |
| **C17** | Anti-creepiness rules hard-embedded in injection prompt | §7.6 (PR-4 delivered) |

---

> PR-5 completes the trust formula.
>
> After PR-4, Hope remembers.
> After PR-5, the user controls what Hope remembers.
>
> `Trust = Transparency × Control × Accuracy`
>
> PR-5 delivers Transparency (source trace, export) and Control (CRUD, approve/reject, toggle).
> PR-6 delivers Accuracy (CQE validation of the complete pipeline).

---

**FROZEN.** This document is the implementation specification for Sprint 5.2 PR-5.
All implementation shall reference the section numbers above.
Changes require a CTO-authorized amendment.
