# Sprint 5.2 PR-2 — Storage Layer Engineering Specification

**Status:** FROZEN — Engineering Specification
**Author:** CTO / Design Authority
**Date:** 2026-07-24
**Sprint:** Sprint 5.2 — Real Memory Layer
**Depends On:** PR-1 (Memory Models) ✅ APPROVED
**Spec Basis:** [08_MEMORY_SYSTEM_DESIGN.md §3, §6.2.1, §9.3](../architecture/08_MEMORY_SYSTEM_DESIGN.md)
**Est. Hours:** 8h

---

## Objective

Implement the Memory Storage Layer — the single data-access surface that every other component uses to interact with memory data. PR-2 is a **pure storage layer**: CRUD operations, transaction management, change logging, source tracking, and state machine enforcement. It contains ZERO retrieval logic, ZERO extraction logic, ZERO LLM calls, and ZERO Hope Engine integration.

The existing `backend/services/memory_service.py` (created during Sprint 5.1 prototyping) contains extraction logic, LLM agent calls, and import violations. It must be **replaced entirely** with a clean storage-only implementation.

---

## Table of Contents

1. [Starting State — What Exists Today](#1-starting-state--what-exists-today)
2. [Scope Boundaries](#2-scope-boundaries)
3. [Exact File Changes](#3-exact-file-changes)
4. [Repository Architecture](#4-repository-architecture)
5. [Storage Service Architecture](#5-storage-service-architecture)
6. [CRUD Behavior — Detailed Specifications](#6-crud-behavior--detailed-specifications)
7. [Candidate Management](#7-candidate-management)
8. [Change Log Behavior](#8-change-log-behavior)
9. [Retrieval Logging](#9-retrieval-logging)
10. [Session Summary Persistence](#10-session-summary-persistence)
11. [Seed Alignment](#11-seed-alignment)
12. [Transaction Rules](#12-transaction-rules)
13. [State Machine Enforcement](#13-state-machine-enforcement)
14. [Count Cap Enforcement](#14-count-cap-enforcement)
15. [Dependency Direction](#15-dependency-direction)
16. [Interface Contract](#16-interface-contract)
17. [Acceptance Criteria](#17-acceptance-criteria)
18. [Required Tests](#18-required-tests)
19. [Explicit Out-of-Scope Items](#19-explicit-out-of-scope-items)
20. [Frozen Architecture Constraints](#20-frozen-architecture-constraints)

---

## 1. Starting State — What Exists Today

### 1.1 `backend/services/memory_service.py` (EXISTS — MUST BE REPLACED)

The current file was created during Sprint 5.1 prototyping. It contains the following issues that PR-2 must resolve:

| Issue | Description | Severity |
|-------|-------------|----------|
| **Dependency violation** | Imports `MemoryManagerAgent` from `engine.memory.agent` | 🔴 Blocker |
| **Scope creep** | Contains `process_session_end()` with L2/L3 extraction + LLM calls | 🔴 Blocker |
| **Scope creep** | Contains `load_memories_for_user()` — retrieval hot-path (PR-3 scope) | 🔴 Blocker |
| **Scope creep** | Contains `get_previous_summary()` — engine integration (PR-4 scope) | 🔴 Blocker |
| **Wrong status value** | `_store_candidate()` uses `status="pending"` — should be `"pending_review"` | 🟡 Bug |
| **JSON serialization bug** | `_store_summary()` uses `str()` on list fields instead of storing lists directly | 🟡 Bug |
| **No change logging** | ZERO writes to `memory_change_log` table on any operation | 🔴 Missing |
| **No retrieval logging** | ZERO writes to `memory_retrieval_log` table | 🔴 Missing |
| **No state machine validation** | Status changes applied directly without `is_valid_memory_status_transition()` | 🔴 Missing |
| **No version chain** | `update_memory()` does in-place mutation — should create new version | 🔴 Wrong behavior |
| **No candidate approval flow** | Missing `approve_candidate()` / `reject_candidate()` | 🔴 Missing |
| **No archive/unarchive** | Missing per §2.8 user rights | 🔴 Missing |
| **No soft-delete restore** | `delete_memory()` has no `restore_memory()` counterpart | 🔴 Missing |
| **No count cap enforcement** | Missing L2/L3 max count checks per settings | 🟡 Missing |

**Decision:** The existing file is a prototype. PR-2 replaces it entirely with a clean storage-only implementation. The extraction/summarization logic in `process_session_end()` will be re-implemented correctly in PR-4 (Engine Integration).

### 1.2 Other Existing Artifacts

| Artifact | File | Status |
|----------|------|--------|
| ORM Models (all 5) | `backend/db/models/memory*.py`, `session_summary.py` | ✅ Correct — PR-1 verified |
| Memory Constants | `backend/db/models/memory_constants.py` | ✅ Correct — PR-1 verified |
| Domain Dataclasses | `backend/engine/memory/models.py` | ✅ Correct — PR-1 verified |
| Migration 004 | `backend/db/migrations/versions/004_retrieval_log.py` | ✅ Fixed — PR-1 approved |
| Test Conftest | `backend/tests/test_db/conftest.py` | ✅ Correct — uses `Base.metadata.create_all` |
| Evaluation Seeder | `backend/evaluation/memory/seeder.py` | ✅ Exists — creates memories via HTTP API |
| Config Settings | `backend/config/settings.py` | ✅ Correct — memory settings present |
| DB Session Factory | `backend/db/session.py` | ✅ Correct — async_session_factory pattern |
| Engine Memory Stubs | `backend/engine/memory/retriever.py`, etc. | ✅ Stubs untouched |

---

## 2. Scope Boundaries

### 2.1 What PR-2 DOES

```
┌─────────────────────────────────────────────────────────────────┐
│                     PR-2 STORAGE LAYER                           │
│                                                                 │
│  ✅ Memory CRUD                                                  │
│     · create_memory()          — create with source tracking    │
│     · get_memory()             — single memory by ID             │
│     · list_memories()          — filtered list                   │
│     · update_memory()          — edit → new version              │
│     · delete_memory()          — soft delete                     │
│     · hard_delete_memory()     — permanent removal               │
│     · restore_memory()         — recover from soft delete        │
│                                                                 │
│  ✅ Memory Lifecycle                                             │
│     · archive_memory()         — active → archived               │
│     · unarchive_memory()       — archived → active               │
│                                                                 │
│  ✅ Candidate Management                                         │
│     · create_candidate()       — store pending_review candidate  │
│     · approve_candidate()      — pending_review → approved → Memory │
│     · reject_candidate()       — pending_review → rejected       │
│     · expire_candidates()      — timeout pending → expired       │
│                                                                 │
│  ✅ Change Logging                                               │
│     · Every mutation writes to memory_change_log                │
│     · Captures old_value / new_value snapshots                  │
│                                                                 │
│  ✅ Retrieval Logging                                            │
│     · log_retrieval()           — write to memory_retrieval_log │
│                                                                 │
│  ✅ Session Summary Persistence                                  │
│     · store_summary()           — persist SessionSummary         │
│     · get_latest_summary()      — load most recent unused        │
│     · mark_summary_used()       — consume for next session       │
│                                                                 │
│  ✅ Validation                                                   │
│     · State machine enforcement on all status transitions       │
│     · Memory type/tier validation                               │
│     · Count cap enforcement                                     │
│     · Foreign key integrity                                     │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

### 2.2 What PR-2 Does NOT Do

```
┌─────────────────────────────────────────────────────────────────┐
│              EXPLICITLY OUT OF SCOPE                             │
│                                                                 │
│  ❌ Retrieval Logic                                              │
│     · No keyword matching                                       │
│     · No tier priority scoring                                  │
│     · No recency weighting                                      │
│     · No type-priority re-rank                                  │
│     · No budget enforcement                                     │
│     · No L1 context extraction                                  │
│     · load_memories_for_user() is REMOVED (PR-3 scope)          │
│                                                                 │
│  ❌ Extraction Logic                                             │
│     · No L1/L2/L3 extraction                                    │
│     · No LLM calls                                              │
│     · No importance evaluation                                  │
│     · process_session_end() is REMOVED (PR-4 scope)             │
│                                                                 │
│  ❌ Hope Engine Integration                                      │
│     · No coordinator.py changes                                 │
│     · No Prompt Builder changes                                 │
│     · No state manager changes                                  │
│     · No ConversationService changes                            │
│                                                                 │
│  ❌ API Endpoints                                                │
│     · No FastAPI route handlers                                 │
│     · No HTTP request validation                                │
│     · No frontend data formatting                               │
│                                                                 │
│  ❌ CQE Changes                                                  │
│     · No evaluation pipeline changes                            │
│     · No benchmark modification                                 │
│     · No metric calculation changes                             │
│                                                                 │
│  ❌ Frontend                                                     │
│     · No UI components                                          │
│     · No page changes                                           │
│                                                                 │
│  ❌ LLM / Provider                                               │
│     · No model calls                                            │
│     · No prompt templates                                       │
│     · No token counting                                         │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

---

## 3. Exact File Changes

```
REWRITE (replace entire file):
  backend/services/memory_service.py       ← ~550 lines, pure storage layer

MODIFY:
  backend/services/__init__.py             ← Verify memory_service import

VERIFY-ONLY (no changes needed):
  backend/db/models/memory.py              ← PR-1 verified, correct
  backend/db/models/memory_candidate.py    ← PR-1 verified, correct
  backend/db/models/memory_change_log.py   ← PR-1 verified, JSON columns correct
  backend/db/models/memory_retrieval_log.py ← PR-1 verified, correct
  backend/db/models/session_summary.py     ← PR-1 verified, JSON columns correct
  backend/db/models/memory_constants.py    ← PR-1 verified, all frozen
  backend/db/models/__init__.py            ← PR-1 verified, all models registered
  backend/engine/memory/models.py          ← PR-1 verified, all dataclasses present
  backend/engine/memory/__init__.py        ← Stubs intact
  backend/engine/memory/retriever.py       ← Stub, untouched
  backend/engine/memory/extractor.py       ← Stub, untouched
  backend/engine/memory/evaluator.py       ← Stub, untouched
  backend/engine/memory/summarizer.py      ← Stub, untouched
  backend/engine/memory/agent.py           ← Stub, untouched
  backend/config/settings.py               ← PR-1 verified, memory settings present
  backend/db/session.py                    ← Unchanged
  backend/evaluation/memory/seeder.py      ← Unchanged (uses HTTP API, not direct service)
```

**Total: 1 file rewritten, 1 file verified, 15 files verified-only.**

---

## 4. Repository Architecture

### 4.1 Single-Service Pattern

PR-2 follows the existing service pattern established by `SessionService` and `ConversationService`:

```
MemoryService
    │
    ├── Uses async_session_factory() for all DB access
    ├── Each public method opens its own session
    ├── No shared session state between calls
    ├── Module-level singleton: memory_service = MemoryService()
    │
    └── Imports ONLY from:
        ├── db.models.memory          (Memory ORM)
        ├── db.models.memory_candidate (MemoryCandidate ORM)
        ├── db.models.memory_change_log (MemoryChangeLog ORM)
        ├── db.models.memory_retrieval_log (MemoryRetrievalLog ORM)
        ├── db.models.session_summary  (SessionSummary ORM)
        ├── db.models.memory_constants (validators + frozen lists)
        ├── db.session                 (async_session_factory)
        └── config.settings            (memory settings)
```

### 4.2 What MemoryService Does NOT Import

```
❌ engine.memory.agent          — No agent, no orchestrator
❌ engine.memory.retriever      — No retrieval logic
❌ engine.memory.extractor      — No extraction logic
❌ engine.memory.evaluator      — No importance scoring
❌ engine.memory.summarizer     — No summarization
❌ engine.memory.models         — No domain dataclasses (service returns dicts/ORMs)
❌ engine.provider.*            — No LLM provider
❌ engine.prompt.*              — No prompt building
❌ engine.coordinator           — No hope engine
❌ api.*                        — No HTTP layer
```

---

## 5. Storage Service Architecture

### 5.1 Class Structure

```python
class MemoryService:
    """Memory Storage Layer — pure CRUD + lifecycle + logging.

    This is the SINGLE data-access surface for all memory operations.
    It contains zero business logic beyond storage concerns:
    validation, change logging, state machine enforcement, and
    count cap enforcement.

    All methods are async. Each method opens its own DB session.
    """

    # ── Memory CRUD ────────────────────────────────────────────

    async def create_memory(self, *, user_id, content, memory_type,
        memory_tier, importance, confidence, source_text, source_session_ids,
        source_message_ids, source_context, source_tier, user_approved,
        previous_version_id, expires_at) -> str:
        """Create a memory. Returns the new memory ID."""

    async def get_memory(self, memory_id: str) -> dict | None:
        """Get a single memory by ID. Returns None if not found or deleted."""

    async def list_memories(self, user_id: str, *,
        tier: str | None = None,
        status: str | None = None,
        memory_type: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[dict]:
        """List memories with optional filters. Excludes soft-deleted."""

    async def update_memory(self, memory_id: str, *,
        content: str | None = None,
        importance: float | None = None,
        confidence: float | None = None,
        user_id: str | None = None,
    ) -> str | None:
        """Edit a memory → creates NEW version. Old → superseded.
        Returns the NEW memory ID. Returns None if original not found."""

    async def delete_memory(self, memory_id: str) -> bool:
        """Soft-delete: sets deleted_at = now(). Returns True if found."""

    async def hard_delete_memory(self, memory_id: str) -> bool:
        """Permanently remove a memory row. Returns True if found.
        Requires the memory to already be soft-deleted (safety gate)."""

    async def restore_memory(self, memory_id: str) -> bool:
        """Restore from soft delete: clears deleted_at. Returns True if found."""

    # ── Memory Lifecycle ───────────────────────────────────────

    async def archive_memory(self, memory_id: str) -> bool:
        """active → archived. Returns True if transition valid."""

    async def unarchive_memory(self, memory_id: str) -> bool:
        """archived → active. Returns True if transition valid."""

    # ── Candidate Management (§2.10) ───────────────────────────

    async def create_candidate(self, *, user_id, session_id,
        proposed_content, proposed_type, proposed_tier,
        source_text, reason, importance, confidence) -> str:
        """Create a pending_review candidate. Returns candidate ID."""

    async def approve_candidate(self, candidate_id: str) -> str | None:
        """Approve candidate → creates Memory, candidate → approved.
        Returns the new Memory ID. Returns None if candidate not found."""

    async def reject_candidate(self, candidate_id: str) -> bool:
        """Reject candidate → status = rejected. Returns True if found."""

    async def expire_candidates(self, user_id: str) -> int:
        """Expire all pending_review candidates past their expires_at.
        Returns count of expired candidates."""

    # ── Retrieval Logging (§5.5) ───────────────────────────────

    async def log_retrieval(self, *, session_id, user_id,
        message_id, query_text, l3_retrieved_all, l2_retrieved_all,
        l3_injected, l2_injected, l1_context, total_tokens_used,
        retrieval_stage) -> str:
        """Write a retrieval log entry. Returns the log ID."""

    # ── Session Summary Persistence (§3.8) ─────────────────────

    async def store_summary(self, *, session_id, user_id,
        summary_text, key_topics, emotional_arc, decisions_mentioned,
        unresolved_questions, continuity_hooks) -> str:
        """Persist a session summary. Returns summary ID."""

    async def get_latest_summary(self, user_id: str) -> dict | None:
        """Get the most recent unused summary ≤ 7 days old.
        Does NOT mark as used — caller must call mark_summary_used()."""

    async def mark_summary_used(self, summary_id: str, session_id: str) -> bool:
        """Mark a summary as consumed by a future session."""

    # ── Maintenance ────────────────────────────────────────────

    async def expire_l2_memories(self, user_id: str) -> int:
        """Expire L2 temporary memories past their expires_at.
        Status: active → expired. Returns count of expired."""

    async def count_by_tier(self, user_id: str) -> dict:
        """Return {'core': N, 'temporary': M} count of active memories."""
```

### 5.2 Singleton Pattern

```python
# Module-level singleton — follows SessionService / ConversationService pattern
memory_service = MemoryService()
```

Registered in `backend/services/__init__.py`:
```python
from services.memory_service import memory_service
```

### 5.3 Session Management

Each method follows the same session pattern:

```python
async def get_memory(self, memory_id: str) -> dict | None:
    async with async_session_factory() as session:
        result = await session.execute(
            select(MemoryModel).where(
                MemoryModel.id == memory_id,
                MemoryModel.deleted_at.is_(None),
            )
        )
        row = result.scalar_one_or_none()
        if row is None:
            return None
        return _model_to_dict(row)
```

No shared sessions. No session reuse across calls. This is the established pattern in this codebase.

---

## 6. CRUD Behavior — Detailed Specifications

### 6.1 create_memory()

```
create_memory(
    user_id: str,              # Required — FK to users.id
    content: str,              # Required — Describe-Don't-Label
    memory_type: str,          # Required — 1 of 9 canonical types
    memory_tier: str,          # Required — "temporary" or "core"
    importance: float = 0.5,   # 0.0–1.0
    confidence: float = 0.5,   # 0.0–1.0
    source_text: str | None = None,
    source_session_ids: list[str] | None = None,
    source_message_ids: list[str] | None = None,
    source_context: str | None = None,
    source_tier: str = "conversation",
    user_approved: bool = False,
    previous_version_id: str | None = None,
    expires_at: datetime | None = None,
) -> str:  # Returns new memory ID
```

**Behavior:**
1. Validate `memory_type` via `validate_memory_type()` — raise `ValueError` if invalid
2. Validate `memory_tier` via `validate_memory_tier()` — raise `ValueError` if invalid
3. Validate `source_tier` via `validate_source_tier()` — raise `ValueError` if invalid
4. Generate UUID for `id`
5. Set `status = "active"`
6. Set `created_at = updated_at = now()`
7. Set `retrieval_count = 0`
8. If `memory_tier == "temporary"` and `expires_at` is None: set `expires_at = now() + 30 days`
9. If `memory_tier == "core"`: `expires_at = None` (permanent)
10. INSERT into `memories` table
11. Write change log entry: `change_type = "created"`, `new_value = {full memory snapshot}`
12. Enforce count cap (see §14)
13. Return memory ID

**Change log entry for creation:**
```python
MemoryChangeLog(
    id=str(uuid.uuid4()),
    memory_id=memory_id,
    user_id=user_id,
    change_type="created",
    old_value=None,
    new_value={
        "content": content,
        "memory_type": memory_type,
        "memory_tier": memory_tier,
        "importance": importance,
        "confidence": confidence,
        "source_tier": source_tier,
        "user_approved": user_approved,
    },
    changed_by="system",
)
```

### 6.2 get_memory()

```
get_memory(memory_id: str) -> dict | None
```

**Behavior:**
1. SELECT from `memories` WHERE `id = memory_id` AND `deleted_at IS NULL`
2. Return dict with all fields (use `_model_to_dict()`) or None
3. Does NOT increment `retrieval_count` (that's a retrieval concern, PR-3)

**Response dict format:**
```python
{
    "id": str,
    "user_id": str,
    "memory_type": str,
    "memory_tier": str,
    "content": str,
    "source_text": str | None,
    "importance": float,
    "confidence": float,
    "status": str,
    "user_approved": bool,
    "user_edited": bool,
    "previous_version_id": str | None,
    "source_session_ids": list[str],
    "source_message_ids": list[str],
    "source_context": str | None,
    "source_tier": str,
    "expires_at": str | None,      # ISO format
    "retrieval_count": int,
    "last_retrieved_at": str | None,  # ISO format
    "created_at": str,             # ISO format
    "updated_at": str,             # ISO format
    "deleted_at": str | None,      # ISO format (always None from this method)
    "extra_metadata": dict | None,
}
```

### 6.3 list_memories()

```
list_memories(
    user_id: str,
    tier: str | None = None,        # "temporary" | "core"
    status: str | None = None,      # "active" | "expired" | ...
    memory_type: str | None = None, # "identity" | "value" | ...
    limit: int = 100,
    offset: int = 0,
) -> list[dict]
```

**Behavior:**
1. Build WHERE clause: `user_id = user_id AND deleted_at IS NULL`
2. Add optional filters: `tier`, `status`, `memory_type`
3. ORDER BY `importance DESC`, `created_at DESC`
4. Apply LIMIT and OFFSET
5. Return list of dicts
6. Filters are AND-combined (not OR)
7. If a filter value is invalid (not in frozen list), raise `ValueError`

### 6.4 update_memory() — EDIT = NEW VERSION

```
update_memory(
    memory_id: str,
    content: str | None = None,
    importance: float | None = None,
    confidence: float | None = None,
    user_id: str | None = None,
) -> str | None:  # Returns NEW memory ID, or None if original not found
```

**Critical behavior — per §2.8 and §3.3:**

Editing a memory does NOT modify the existing row. It creates a NEW memory and marks the old one as `superseded`.

```
Step 1: Load original memory
        SELECT * FROM memories WHERE id = memory_id AND deleted_at IS NULL
        If not found → return None

Step 2: Validate status transition
        is_valid_memory_status_transition(original.status, "superseded")
        If invalid → raise ValueError

Step 3: Mark original as superseded
        UPDATE memories SET status = "superseded", updated_at = now()
        WHERE id = memory_id

Step 4: Write change log for original
        change_type = "superseded"
        old_value = {original content/importance/confidence}
        new_value = None (will be filled when new version is created)

Step 5: Create new memory
        Same as create_memory() but with:
        - user_approved = True (inherited from edit action)
        - user_edited = True
        - previous_version_id = original.id
        - source_session_ids = original.source_session_ids (preserved)
        - source_message_ids = original.source_message_ids (preserved)
        - source_context = original.source_context (preserved)
        - source_tier = original.source_tier (preserved)
        - source_text = original.source_text (preserved)
        - Fields provided in kwargs override original values
        - Fields NOT provided inherit from original

Step 6: Write change log for new version
        change_type = "user_edited"
        old_value = {original fields that were changed}
        new_value = {new field values}
        changed_by = "user"

Step 7: Return new memory ID
```

**Version chain:**
```
Original (id=A, content="v1", status=active)
    │
    │ user edits content → "v2"
    ▼
Original (id=A, content="v1", status=superseded)
New      (id=B, content="v2", status=active, previous_version_id=A)
    │
    │ user edits again → "v3"
    ▼
Original (id=A, content="v1", status=superseded)
Middle   (id=B, content="v2", status=superseded)
New      (id=C, content="v3", status=active, previous_version_id=B)
```

### 6.5 delete_memory() — SOFT DELETE

```
delete_memory(memory_id: str) -> bool
```

**Behavior:**
1. SELECT memory WHERE `id = memory_id AND deleted_at IS NULL`
2. If not found → return False
3. UPDATE `deleted_at = now()`, `updated_at = now()`
4. Write change log: `change_type = "deleted"`, `old_value = {status before delete}`
5. Return True

**Soft-deleted memories are:** excluded from `get_memory()`, `list_memories()`, and all retrieval queries. They remain in the database for 30 days.

### 6.6 hard_delete_memory() — PERMANENT DELETION

```
hard_delete_memory(memory_id: str) -> bool
```

**Safety gate:** Only permits hard-delete on memories that are ALREADY soft-deleted (`deleted_at IS NOT NULL`). This prevents accidental permanent data loss.

**Behavior:**
1. SELECT memory WHERE `id = memory_id`
2. If not found → return False
3. If `deleted_at IS NULL` → raise `ValueError("Must soft-delete before hard-delete")`
4. Physically DELETE the row from `memories`
5. Return True

### 6.7 restore_memory() — RECOVER FROM SOFT DELETE

```
restore_memory(memory_id: str) -> bool
```

**Behavior:**
1. SELECT memory WHERE `id = memory_id AND deleted_at IS NOT NULL`
2. If not found → return False
3. UPDATE `deleted_at = NULL`, `updated_at = now()`, `status = "active"`
4. Write change log: `change_type = "status_changed"`, `old_value = {"status": previous_status, "deleted_at": ...}`, `new_value = {"status": "active", "deleted_at": null}`
5. Return True

---

### 6.8 archive_memory() / unarchive_memory()

```
archive_memory(memory_id: str) -> bool
```

**Behavior:**
1. SELECT memory WHERE `id = memory_id AND deleted_at IS NULL`
2. If not found → return False
3. Validate transition: `is_valid_memory_status_transition(current.status, "archived")`
4. If invalid → raise `ValueError`
5. UPDATE `status = "archived"`, `updated_at = now()`
6. Write change log: `change_type = "status_changed"`, `old_value = {"status": "active"}`, `new_value = {"status": "archived"}`

```
unarchive_memory(memory_id: str) -> bool
```

**Behavior:**
1. SELECT memory WHERE `id = memory_id AND deleted_at IS NULL AND status = "archived"`
2. If not found → return False
3. Validate transition: `is_valid_memory_status_transition("archived", "active")`
4. UPDATE `status = "active"`, `updated_at = now()`
5. Write change log: `change_type = "status_changed"`

---

## 7. Candidate Management

### 7.1 create_candidate()

```
create_candidate(
    user_id: str,
    session_id: str | None = None,
    proposed_content: str,
    proposed_type: str,
    proposed_tier: str = "core",
    source_text: str | None = None,
    reason: str | None = None,
    importance: float = 0.5,
    confidence: float = 0.5,
) -> str:  # Returns candidate ID
```

**Behavior:**
1. Validate `proposed_type` via `validate_memory_type()`
2. Validate `proposed_tier` via `validate_memory_tier()`
3. Generate UUID for `id`
4. Set `status = "pending_review"` (NOT "pending" — the frozen constant is `"pending_review"`)
5. Set `created_at = now()`
6. Set `expires_at = now() + 7 days`
7. INSERT into `memory_candidates`
8. Return candidate ID

### 7.2 approve_candidate()

```
approve_candidate(candidate_id: str) -> str | None
```

**Behavior:**
1. SELECT candidate WHERE `id = candidate_id AND status = "pending_review"`
2. If not found → return None
3. Validate transition: `is_valid_candidate_transition("pending_review", "approved")`
4. Create a new Memory from the candidate:
   ```
   create_memory(
       user_id=candidate.user_id,
       content=candidate.proposed_content,
       memory_type=candidate.proposed_type,
       memory_tier=candidate.proposed_tier,
       importance=candidate.importance,
       confidence=candidate.confidence,
       source_text=candidate.source_text,
       source_session_ids=[candidate.session_id] if candidate.session_id else [],
       source_tier="conversation",
       user_approved=True,
   )
   ```
5. UPDATE candidate:
   - `status = "approved"`
   - `decided_at = now()`
   - `created_memory_id = <new memory ID>`
6. Return the new memory ID

### 7.3 reject_candidate()

```
reject_candidate(candidate_id: str) -> bool
```

**Behavior:**
1. SELECT candidate WHERE `id = candidate_id AND status = "pending_review"`
2. If not found → return False
3. Validate transition: `is_valid_candidate_transition("pending_review", "rejected")`
4. UPDATE `status = "rejected"`, `decided_at = now()`
5. Return True

### 7.4 expire_candidates()

```
expire_candidates(user_id: str) -> int
```

**Behavior:**
1. SELECT candidates WHERE:
   - `user_id = user_id`
   - `status = "pending_review"`
   - `expires_at < now()`
2. For each: UPDATE `status = "expired"`, `decided_at = now()`
3. Return count of expired candidates

This method is called by the maintenance scheduler (PR-4) but the implementation is in PR-2 since it's a pure storage operation.

---

## 8. Change Log Behavior

### 8.1 When Change Logs Are Written

| Operation | change_type | old_value | new_value | changed_by |
|-----------|-------------|-----------|-----------|------------|
| `create_memory()` | `"created"` | None | Full memory snapshot | `"system"` |
| `update_memory()` — old version | `"superseded"` | Previous content/importance/confidence | None | `"system"` |
| `update_memory()` — new version | `"user_edited"` | Changed fields (old values) | Changed fields (new values) | `"user"` |
| `delete_memory()` | `"deleted"` | Status before delete | `{"deleted_at": ...}` | `"user"` |
| `restore_memory()` | `"status_changed"` | `{"status": ..., "deleted_at": ...}` | `{"status": "active", "deleted_at": null}` | `"user"` |
| `archive_memory()` | `"status_changed"` | `{"status": "active"}` | `{"status": "archived"}` | `"user"` |
| `unarchive_memory()` | `"status_changed"` | `{"status": "archived"}` | `{"status": "active"}` | `"user"` |
| `approve_candidate()` | (no change log — candidate status change is its own audit trail) | — | — | — |
| `reject_candidate()` | (no change log — candidate status change is its own audit trail) | — | — | — |

### 8.2 Change Log Entry Format

```python
MemoryChangeLog(
    id=str(uuid.uuid4()),           # Auto-generated
    memory_id=memory_id,            # Which memory
    user_id=user_id,                # Owner
    change_type="created",          # 1 of 8 types
    old_value=None,                 # Pre-change snapshot (dict or None)
    new_value={...},                # Post-change snapshot (dict or None)
    changed_by="system",            # "system" or "user"
)
# changed_at is auto-set by server_default=func.now()
```

### 8.3 What old_value / new_value Contain

These are structured dicts, not full memory dumps. They capture ONLY the fields that are relevant to the change:

**For `change_type = "created"`:**
```python
new_value = {
    "content": str,
    "memory_type": str,
    "memory_tier": str,
    "importance": float,
    "confidence": float,
    "source_tier": str,
    "user_approved": bool,
}
```

**For `change_type = "user_edited"`:**
```python
old_value = {"content": "v1 content", "importance": 0.8}
new_value = {"content": "v2 content", "importance": 0.85}
# Only fields that actually changed
```

**For `change_type = "superseded"`:**
```python
old_value = {"content": str, "status": "active"}
new_value = None  # Filled in by the new version's "user_edited" entry
```

**For `change_type = "status_changed"`:**
```python
old_value = {"status": "active"}
new_value = {"status": "archived"}
```

---

## 9. Retrieval Logging

### 9.1 log_retrieval()

```
log_retrieval(
    session_id: str,
    user_id: str,
    message_id: str | None = None,
    query_text: str | None = None,
    l3_retrieved_all: list[dict] | None = None,
    l2_retrieved_all: list[dict] | None = None,
    l3_injected: list[dict] | None = None,
    l2_injected: list[dict] | None = None,
    l1_context: list[str] | None = None,
    total_tokens_used: int | None = None,
    retrieval_stage: str | None = None,
) -> str:  # Returns log entry ID
```

**Behavior:**
1. Truncate `query_text` to 500 characters if longer
2. Validate `retrieval_stage` via `validate_retrieval_stage()` if provided
3. Generate UUID for `id`
4. INSERT into `memory_retrieval_log`
5. Return log ID

**Note:** This method is CALLED from PR-3 (Retrieval Engine) — it is DEFINED in PR-2 because it's a pure storage operation. PR-3 calls `memory_service.log_retrieval(...)` after completing the retrieval pipeline.

**JSON structure for retrieved/injected entries:**
```json
[
  {
    "memory_id": "uuid",
    "content": "用户持续担心让父母失望...",
    "memory_type": "concern",
    "memory_tier": "core",
    "importance": 0.82,
    "match_score": 0.76,
    "match_reasons": ["keyword:父亲", "keyword:压力"]
  }
]
```

---

## 10. Session Summary Persistence

### 10.1 store_summary()

```
store_summary(
    session_id: str,
    user_id: str,
    summary_text: str,
    key_topics: list[str] | None = None,
    emotional_arc: str | None = None,
    decisions_mentioned: list[str] | None = None,
    unresolved_questions: list[str] | None = None,
    continuity_hooks: list[str] | None = None,
) -> str:  # Returns summary ID
```

**Behavior:**
1. Generate UUID for `id`
2. Set `created_at = now()`
3. INSERT into `session_summaries`
4. **Store list fields as actual Python lists** — NOT as `str(list)`. The ORM's JSON column type handles serialization.
5. `expires_at = now() + 7 days` (auto-cleanup)
6. Return summary ID

**Critical fix from Sprint 5.1:** The old `_store_summary()` used `str(summary.key_topics)` which produces string representations like `"['topic1', 'topic2']"` instead of proper JSON arrays `["topic1", "topic2"]`. PR-2 stores native Python lists.

### 10.2 get_latest_summary()

```
get_latest_summary(user_id: str) -> dict | None
```

**Behavior:**
1. SELECT from `session_summaries` WHERE:
   - `user_id = user_id`
   - `used_in_session_id IS NULL` (not yet consumed)
   - `created_at >= now() - 7 days`
2. ORDER BY `created_at DESC` LIMIT 1
3. Return dict or None
4. **Does NOT mark as used** — caller must separately call `mark_summary_used()`

### 10.3 mark_summary_used()

```
mark_summary_used(summary_id: str, session_id: str) -> bool
```

**Behavior:**
1. UPDATE `session_summaries` SET `used_in_session_id = session_id` WHERE `id = summary_id`
2. Return True if row was updated, False if not found

---

## 11. Seed Alignment

### 11.1 Requirement

Per §9.3 exit criteria: "Seed alignment: 71 seed memories → 71 stored. 0 missing, 0 orphan. All 9 types."

The evaluation seeder (`backend/evaluation/memory/seeder.py`) creates memories via HTTP API (`POST /api/v1/memory`). This API endpoint (PR-5) calls `MemoryService.create_memory()`.

**PR-2's responsibility:** Ensure `create_memory()` correctly handles all fields that the seeder sends:

| Seeder Field | create_memory() Parameter | Type |
|-------------|--------------------------|------|
| `content` | `content` | str |
| `memory_type` | `memory_type` | str — must be 1 of 9 |
| `memory_tier` | `memory_tier` | str — "temporary" or "core" |
| `importance` | `importance` | float |
| `confidence` | `confidence` | float |
| `source_text` | `source_text` | str or None |

### 11.2 Verification

After PR-2 implementation, verify seed alignment by running:

```python
# Manual verification (not a test — just a sanity check)
from services.memory_service import memory_service

user_id = "eval-user-test"
seeds = load_seed_data()  # 71 seeds across L2 + L3

for seed in seeds:
    memory_id = await memory_service.create_memory(
        user_id=user_id,
        content=seed.content,
        memory_type=seed.memory_type,
        memory_tier=seed.memory_tier,
        importance=seed.importance,
        confidence=seed.confidence,
        source_text=seed.source_text,
    )
    assert memory_id is not None

memories = await memory_service.list_memories(user_id)
assert len(memories) == 71
# Check all 9 types present
types_found = {m["memory_type"] for m in memories}
assert types_found == set(MEMORY_TYPES)
```

---

## 12. Transaction Rules

### 12.1 Atomicity

Each public method is a self-contained transaction:

1. Open session
2. Execute all SQL operations
3. Commit ONCE at the end
4. If any exception occurs → session rolls back automatically (context manager)

### 12.2 Multi-Table Operations

Operations that touch multiple tables run in a SINGLE transaction:

| Operation | Tables Touched |
|-----------|---------------|
| `create_memory()` | `memories` + `memory_change_log` |
| `update_memory()` | `memories` (×2: supersede old + create new) + `memory_change_log` (×2) |
| `approve_candidate()` | `memory_candidates` + `memories` |

**If any step fails, all changes in that transaction roll back.** For example, if `update_memory()` successfully supersedes the old version but fails to create the new version, the old version's status change is also rolled back.

### 12.3 No Nested Transactions

This codebase uses SQLite. SQLite does not support nested transactions. Do NOT call `session.begin_nested()`. Do NOT use savepoints.

### 12.4 No Cross-Method Transactions

Each public method is its own transaction boundary. There is no mechanism for the caller to group multiple MemoryService method calls into a single transaction. If a caller needs atomicity across multiple operations (e.g., approve 5 candidates atomically), that is the caller's responsibility to implement at a higher level.

---

## 13. State Machine Enforcement

### 13.1 Memory Status Transitions

Every status change MUST pass `is_valid_memory_status_transition(from_status, to_status)` from `memory_constants.py`.

**Enforcement points:**
- `update_memory()` — original: active → superseded
- `archive_memory()` — active → archived
- `unarchive_memory()` — archived → active
- `expire_l2_memories()` — active → expired
- `restore_memory()` — (any) → active

**If validation fails:** raise `ValueError(f"Invalid memory status transition: {from_status} -> {to_status}")`.

### 13.2 Candidate Status Transitions

Every candidate status change MUST pass `is_valid_candidate_transition(from_status, to_status)`.

**Enforcement points:**
- `approve_candidate()` — pending_review → approved
- `reject_candidate()` — pending_review → rejected
- `expire_candidates()` — pending_review → expired

**If validation fails:** raise `ValueError(f"Invalid candidate transition: {from_status} -> {to_status}")`.

### 13.3 Validation Functions Used

All validation functions are imported from `db.models.memory_constants`:

```python
from db.models.memory_constants import (
    validate_memory_type,
    validate_memory_tier,
    validate_memory_status,
    validate_candidate_status,
    validate_source_tier,
    validate_change_type,
    validate_retrieval_stage,
    is_valid_memory_status_transition,
    is_valid_candidate_transition,
)
```

---

## 14. Count Cap Enforcement

### 14.1 Rule

Per `config/settings.py`:
- `MEMORY_L3_MAX_COUNT = 100` — maximum active core memories per user
- `MEMORY_L2_MAX_COUNT = 150` — maximum active temporary memories per user

### 14.2 Enforcement

On `create_memory()`:
1. Count current active memories for the user + tier
2. If count ≥ cap:
   - For L3: raise `ValueError(f"L3 memory cap reached: {cap}")`
   - For L2: expire the OLDEST L2 memory (by `created_at`), then proceed

**L2 auto-expiry on cap:** When L2 count hits the cap, the oldest L2 memory (lowest `created_at`) is expired (`status → "expired"`) to make room. This is logged in `memory_change_log` with `change_type = "status_changed"` and `changed_by = "system"`.

### 14.3 Count Query

```python
async def count_by_tier(self, user_id: str) -> dict:
    """Return {'core': N, 'temporary': M} active memory counts."""
    async with async_session_factory() as session:
        result = await session.execute(
            select(MemoryModel.memory_tier, func.count(MemoryModel.id))
            .where(
                MemoryModel.user_id == user_id,
                MemoryModel.status == "active",
                MemoryModel.deleted_at.is_(None),
            )
            .group_by(MemoryModel.memory_tier)
        )
        rows = result.all()
        counts = {"core": 0, "temporary": 0}
        for tier, count in rows:
            counts[tier] = count
        return counts
```

---

## 15. Dependency Direction

### 15.1 Import Graph (Enforced)

```
config/settings.py ──────────────┐
db/session.py ───────────────────┤
db/models/memory_constants.py ───┤
db/models/memory.py ─────────────┤  ← ORM models (PR-1)
db/models/memory_candidate.py ───┤
db/models/memory_change_log.py ──┤
db/models/memory_retrieval_log.py┤
db/models/session_summary.py ────┘
        │
        │  imported by
        ▼
services/memory_service.py        ← PR-2 (THIS FILE)
        │
        │  imported by (future PRs only)
        ▼
engine/memory/retriever.py        ← PR-3
engine/coordinator.py             ← PR-4
api/memory.py                     ← PR-5
```

### 15.2 Forbidden Imports in memory_service.py

```python
# ❌ These MUST NOT appear in memory_service.py:
from engine.memory.agent import ...           # PR-4 scope
from engine.memory.retriever import ...       # PR-3 scope
from engine.memory.extractor import ...       # PR-4 scope
from engine.memory.evaluator import ...       # PR-4 scope
from engine.memory.summarizer import ...      # PR-4 scope
from engine.provider import ...               # LLM — never in storage layer
from engine.prompt import ...                 # Prompt — never in storage layer
from engine.coordinator import ...            # Hope Engine — never in storage layer
from api import ...                           # HTTP — never in storage layer
```

### 15.3 Allowed Imports in memory_service.py

```python
# ✅ Only these imports are allowed:
from datetime import datetime, timedelta, timezone
from typing import Optional
import uuid

from sqlalchemy import select, update, func, and_

from config.settings import settings
from db.session import async_session_factory
from db.models.memory import Memory as MemoryModel
from db.models.memory_candidate import MemoryCandidate as CandidateModel
from db.models.memory_change_log import MemoryChangeLog as ChangeLogModel
from db.models.memory_retrieval_log import MemoryRetrievalLog as RetrievalLogModel
from db.models.session_summary import SessionSummary as SummaryModel
from db.models.memory_constants import (
    MEMORY_TYPES, MEMORY_TIERS, MEMORY_STATUSES,
    CANDIDATE_STATUSES, SOURCE_TIERS, CHANGE_TYPES, RETRIEVAL_STAGES,
    validate_memory_type, validate_memory_tier, validate_memory_status,
    validate_candidate_status, validate_source_tier,
    validate_change_type, validate_retrieval_stage,
    is_valid_memory_status_transition, is_valid_candidate_transition,
)
```

---

## 16. Interface Contract

### 16.1 Method Signatures (Complete)

```python
class MemoryService:
    """Memory Storage Layer — pure CRUD + lifecycle + logging."""

    # ── Memory CRUD ────────────────────────────────────────────

    async def create_memory(
        self,
        *,
        user_id: str,
        content: str,
        memory_type: str,
        memory_tier: str,
        importance: float = 0.5,
        confidence: float = 0.5,
        source_text: str | None = None,
        source_session_ids: list[str] | None = None,
        source_message_ids: list[str] | None = None,
        source_context: str | None = None,
        source_tier: str = "conversation",
        user_approved: bool = False,
        previous_version_id: str | None = None,
        expires_at: datetime | None = None,
    ) -> str: ...

    async def get_memory(self, memory_id: str) -> dict | None: ...

    async def list_memories(
        self,
        user_id: str,
        *,
        tier: str | None = None,
        status: str | None = None,
        memory_type: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[dict]: ...

    async def update_memory(
        self,
        memory_id: str,
        *,
        content: str | None = None,
        importance: float | None = None,
        confidence: float | None = None,
        user_id: str | None = None,
    ) -> str | None: ...

    async def delete_memory(self, memory_id: str) -> bool: ...

    async def hard_delete_memory(self, memory_id: str) -> bool: ...

    async def restore_memory(self, memory_id: str) -> bool: ...

    # ── Memory Lifecycle ───────────────────────────────────────

    async def archive_memory(self, memory_id: str) -> bool: ...

    async def unarchive_memory(self, memory_id: str) -> bool: ...

    # ── Candidate Management ───────────────────────────────────

    async def create_candidate(
        self,
        *,
        user_id: str,
        session_id: str | None = None,
        proposed_content: str,
        proposed_type: str,
        proposed_tier: str = "core",
        source_text: str | None = None,
        reason: str | None = None,
        importance: float = 0.5,
        confidence: float = 0.5,
    ) -> str: ...

    async def approve_candidate(self, candidate_id: str) -> str | None: ...

    async def reject_candidate(self, candidate_id: str) -> bool: ...

    async def expire_candidates(self, user_id: str) -> int: ...

    # ── Retrieval Logging ──────────────────────────────────────

    async def log_retrieval(
        self,
        *,
        session_id: str,
        user_id: str,
        message_id: str | None = None,
        query_text: str | None = None,
        l3_retrieved_all: list[dict] | None = None,
        l2_retrieved_all: list[dict] | None = None,
        l3_injected: list[dict] | None = None,
        l2_injected: list[dict] | None = None,
        l1_context: list[str] | None = None,
        total_tokens_used: int | None = None,
        retrieval_stage: str | None = None,
    ) -> str: ...

    # ── Session Summary Persistence ────────────────────────────

    async def store_summary(
        self,
        *,
        session_id: str,
        user_id: str,
        summary_text: str,
        key_topics: list[str] | None = None,
        emotional_arc: str | None = None,
        decisions_mentioned: list[str] | None = None,
        unresolved_questions: list[str] | None = None,
        continuity_hooks: list[str] | None = None,
    ) -> str: ...

    async def get_latest_summary(self, user_id: str) -> dict | None: ...

    async def mark_summary_used(
        self, summary_id: str, session_id: str,
    ) -> bool: ...

    # ── Maintenance ────────────────────────────────────────────

    async def expire_l2_memories(self, user_id: str) -> int: ...

    async def count_by_tier(self, user_id: str) -> dict: ...
```

### 16.2 Return Value Conventions

| Return Type | Meaning |
|-------------|---------|
| `str` | ID of the created entity |
| `str \| None` | ID if successful, None if source entity not found |
| `bool` | True if operation affected rows, False if entity not found |
| `dict \| None` | Entity data if found, None if not found |
| `list[dict]` | List of entity dicts (empty list if none found) |
| `int` | Count of affected rows |

### 16.3 Exception Conventions

| Exception | When |
|-----------|------|
| `ValueError` | Invalid enum value, invalid state transition, cap reached, hard-delete without soft-delete |
| No other exceptions | Storage operations should not raise other exception types. DB errors propagate as SqlAlchemy exceptions. |

---

## 17. Acceptance Criteria

### AC-PR2-1: CRUD Completeness
- [ ] `create_memory()` creates a memory with all fields and returns its ID
- [ ] `get_memory()` returns full dict for existing memory, None for missing/deleted
- [ ] `list_memories()` returns filtered list with correct pagination
- [ ] `update_memory()` creates new version, supersedes old, returns new ID
- [ ] `delete_memory()` sets `deleted_at`, memory excluded from get/list
- [ ] `hard_delete_memory()` physically removes row, refuses non-soft-deleted memories
- [ ] `restore_memory()` clears `deleted_at`, sets status to active

### AC-PR2-2: Lifecycle Operations
- [ ] `archive_memory()` transitions active → archived
- [ ] `unarchive_memory()` transitions archived → active
- [ ] `expire_l2_memories()` expires L2 past `expires_at`
- [ ] All status transitions pass state machine validation
- [ ] Invalid transitions raise `ValueError`

### AC-PR2-3: Candidate Management
- [ ] `create_candidate()` creates with `status = "pending_review"` (NOT "pending")
- [ ] `approve_candidate()` creates Memory, updates candidate, returns memory ID
- [ ] `reject_candidate()` sets status = "rejected"
- [ ] `expire_candidates()` expires overdue pending_review candidates
- [ ] Approving a non-existent candidate returns None
- [ ] Approving an already-rejected candidate raises ValueError

### AC-PR2-4: Change Logging
- [ ] `create_memory()` writes one change log entry (type="created")
- [ ] `update_memory()` writes two change log entries (superseded + user_edited)
- [ ] `delete_memory()` writes one change log entry (type="deleted")
- [ ] `archive_memory()` writes one change log entry (type="status_changed")
- [ ] `restore_memory()` writes one change log entry (type="status_changed")
- [ ] All change log entries have correct `changed_by` ("system" or "user")
- [ ] `old_value` and `new_value` are proper dicts (not strings)

### AC-PR2-5: Retrieval Logging
- [ ] `log_retrieval()` writes to `memory_retrieval_log` with all 13 columns
- [ ] `query_text` truncated to 500 chars if longer
- [ ] JSON arrays (l3_retrieved_all, etc.) preserve structure on round-trip
- [ ] `retrieval_stage` validated against RETRIEVAL_STAGES

### AC-PR2-6: Session Summary Persistence
- [ ] `store_summary()` persists with native Python lists (not `str(list)`)
- [ ] `get_latest_summary()` returns most recent unused summary ≤ 7 days old
- [ ] `mark_summary_used()` sets `used_in_session_id`
- [ ] JSON list fields (key_topics, etc.) are actual lists on read-back

### AC-PR2-7: Seed Alignment
- [ ] 71 seed memories can be created without errors
- [ ] All 9 canonical memory types present in created memories
- [ ] L2 memories get `expires_at` auto-set to now() + 30 days
- [ ] L3 memories have `expires_at = None`

### AC-PR2-8: Count Cap Enforcement
- [ ] L3 cap (100) enforced — raises ValueError when exceeded
- [ ] L2 cap (150) enforced — oldest L2 auto-expired when exceeded
- [ ] `count_by_tier()` returns accurate counts

### AC-PR2-9: Dependency Direction
- [ ] ZERO imports from `engine/` in `memory_service.py`
- [ ] ZERO imports from `api/` in `memory_service.py`
- [ ] ZERO imports from `evaluation/` in `memory_service.py`
- [ ] All imports are from `db/` or `config/` or stdlib

### AC-PR2-10: No Scope Creep
- [ ] ZERO retrieval logic (no keyword matching, scoring, ranking)
- [ ] ZERO extraction logic (no L1/L2/L3 extraction)
- [ ] ZERO LLM calls
- [ ] ZERO Hope Engine imports
- [ ] ZERO Prompt Builder imports
- [ ] ZERO API route handlers
- [ ] ZERO frontend code

---

## 18. Required Tests

### 18.1 Test File: test_memory_service.py (NEW)

**Location:** `backend/tests/test_services/test_memory_service.py` (CREATE)

All tests use the existing `db_session` fixture (in-memory SQLite). Tests are `pytest-asyncio` async functions.

#### Memory CRUD Tests (≥ 15 tests)

| # | Test | What It Verifies |
|---|------|-----------------|
| 1 | `test_create_memory_minimal` | Create with only required fields, verify all defaults |
| 2 | `test_create_memory_all_fields` | Create with every optional field populated |
| 3 | `test_create_memory_returns_id` | Return value is a valid UUID string |
| 4 | `test_create_memory_change_log` | Change log entry written with type="created" |
| 5 | `test_create_memory_invalid_type` | Invalid memory_type raises ValueError |
| 6 | `test_create_memory_invalid_tier` | Invalid memory_tier raises ValueError |
| 7 | `test_create_memory_l2_auto_expiry` | L2 memory gets expires_at = now() + 30 days |
| 8 | `test_create_memory_l3_no_expiry` | L3 memory has expires_at = None |
| 9 | `test_get_memory_exists` | Returns dict with all expected keys |
| 10 | `test_get_memory_not_found` | Returns None for non-existent ID |
| 11 | `test_get_memory_soft_deleted` | Returns None for soft-deleted memory |
| 12 | `test_list_memories_all` | Returns all active memories for user |
| 13 | `test_list_memories_filter_by_tier` | Only returns matching tier |
| 14 | `test_list_memories_filter_by_status` | Only returns matching status |
| 15 | `test_list_memories_filter_by_type` | Only returns matching type |
| 16 | `test_list_memories_pagination` | limit + offset work correctly |
| 17 | `test_list_memories_empty` | Returns empty list when no memories |
| 18 | `test_list_memories_excludes_deleted` | Soft-deleted memories not in results |

#### Edit = New Version Tests (≥ 8 tests)

| # | Test | What It Verifies |
|---|------|-----------------|
| 19 | `test_update_memory_creates_new_version` | Returns new ID different from original |
| 20 | `test_update_memory_supersedes_original` | Original status = "superseded" after edit |
| 21 | `test_update_memory_preserves_unchanged_fields` | Fields not in kwargs inherited from original |
| 22 | `test_update_memory_version_chain` | new.previous_version_id == original.id |
| 23 | `test_update_memory_user_edited_flag` | New version has user_edited = True |
| 24 | `test_update_memory_user_approved_flag` | New version has user_approved = True |
| 25 | `test_update_memory_not_found` | Returns None for non-existent ID |
| 26 | `test_update_memory_two_change_logs` | Both superseded + user_edited entries written |

#### Delete / Restore Tests (≥ 6 tests)

| # | Test | What It Verifies |
|---|------|-----------------|
| 27 | `test_soft_delete_sets_deleted_at` | deleted_at is set to a timestamp |
| 28 | `test_soft_delete_change_log` | Change log entry with type="deleted" |
| 29 | `test_soft_delete_excluded_from_get` | get_memory returns None after soft delete |
| 30 | `test_restore_clears_deleted_at` | deleted_at becomes None, status becomes "active" |
| 31 | `test_restore_change_log` | Change log entry with type="status_changed" |
| 32 | `test_hard_delete_requires_soft_delete_first` | Raises ValueError if not soft-deleted |
| 33 | `test_hard_delete_removes_row` | Memory physically gone after hard delete |

#### Archive / Unarchive Tests (≥ 4 tests)

| # | Test | What It Verifies |
|---|------|-----------------|
| 34 | `test_archive_active_memory` | status → "archived", change log written |
| 35 | `test_unarchive_archived_memory` | status → "active", change log written |
| 36 | `test_archive_invalid_transition` | Archived → archived raises ValueError |
| 37 | `test_archive_not_found` | Returns False for non-existent ID |

#### Candidate Management Tests (≥ 7 tests)

| # | Test | What It Verifies |
|---|------|-----------------|
| 38 | `test_create_candidate_pending_review` | status = "pending_review" (not "pending") |
| 39 | `test_create_candidate_expires_at` | expires_at = now() + 7 days |
| 40 | `test_approve_candidate_creates_memory` | Returns memory ID, candidate linked to memory |
| 41 | `test_approve_candidate_status_change` | candidate.status = "approved", decided_at set |
| 42 | `test_approve_candidate_not_found` | Returns None |
| 43 | `test_reject_candidate` | status = "rejected", decided_at set |
| 44 | `test_expire_candidates` | Overdue pending_review → expired, returns count |
| 45 | `test_approve_already_rejected_candidate` | Raises ValueError |

#### Retrieval Logging Tests (≥ 5 tests)

| # | Test | What It Verifies |
|---|------|-----------------|
| 46 | `test_log_retrieval_full` | All 13 fields written and read back correctly |
| 47 | `test_log_retrieval_budget_trimming` | l3_retrieved_all has 5, l3_injected has 3 — discrepancy recorded |
| 48 | `test_log_retrieval_query_truncation` | query_text > 500 chars truncated |
| 49 | `test_log_retrieval_invalid_stage` | Invalid retrieval_stage raises ValueError |
| 50 | `test_log_retrieval_defaults` | Optional fields default to None / [] |

#### Session Summary Tests (≥ 5 tests)

| # | Test | What It Verifies |
|---|------|-----------------|
| 51 | `test_store_summary_json_arrays` | key_topics stored as list, read back as list (not string) |
| 52 | `test_get_latest_summary_returns_most_recent` | Most recent unused summary returned |
| 53 | `test_get_latest_summary_excludes_used` | Used summaries not returned |
| 54 | `test_mark_summary_used` | used_in_session_id set correctly |
| 55 | `test_get_latest_summary_none_when_empty` | Returns None when no summaries exist |

#### Count Cap Tests (≥ 3 tests)

| # | Test | What It Verifies |
|---|------|-----------------|
| 56 | `test_count_by_tier_accurate` | Returns correct counts for core and temporary |
| 57 | `test_l3_cap_enforcement` | Raises ValueError when L3 ≥ 100 |
| 58 | `test_l2_cap_auto_expiry` | Oldest L2 expired when cap reached |

#### State Machine Tests (≥ 4 tests)

| # | Test | What It Verifies |
|---|------|-----------------|
| 59 | `test_status_transition_active_to_archived_valid` | Valid transition succeeds |
| 60 | `test_status_transition_superseded_to_active_invalid` | Invalid transition raises ValueError |
| 61 | `test_candidate_transition_pending_to_approved_valid` | Valid candidate transition |
| 62 | `test_candidate_transition_rejected_to_approved_invalid` | Invalid candidate transition raises ValueError |

#### Dependency Direction Test (≥ 1 test)

| # | Test | What It Verifies |
|---|------|-----------------|
| 63 | `test_memory_service_no_engine_imports` | grep memory_service.py — no "from engine" or "import engine" |

### 18.2 Test Count Summary

| Category | Tests |
|----------|-------|
| Memory CRUD | 18 |
| Edit = New Version | 8 |
| Delete / Restore | 7 |
| Archive / Unarchive | 4 |
| Candidate Management | 8 |
| Retrieval Logging | 5 |
| Session Summary | 5 |
| Count Cap | 3 |
| State Machine | 4 |
| Dependency Direction | 1 |
| **Total** | **≥ 63** |

### 18.3 Test Infrastructure

All tests use the existing infrastructure:
- **Fixture:** `db_session` from `backend/tests/test_db/conftest.py`
- **Database:** In-memory SQLite (`sqlite+aiosqlite:///:memory:`)
- **Table creation:** `Base.metadata.create_all` (NOT Alembic migrations)
- **Runner:** `pytest-asyncio` auto mode
- **Pattern:** Each test creates its own User, then calls MemoryService methods directly

---

## 19. Explicit Out-of-Scope Items

These items are listed here so there is zero ambiguity about what PR-2 does NOT touch:

| # | Out-of-Scope Item | Why | Which PR |
|---|------------------|-----|----------|
| 1 | `load_memories_for_user()` | Retrieval hot-path — loads all active memories for in-memory scoring | PR-3 |
| 2 | `retrieve()` method | Keyword matching, scoring, ranking, budget enforcement | PR-3 |
| 3 | `extract_l1_context()` | LLM call for L1 extraction | PR-4 |
| 4 | `extract_l2_candidates()` | LLM call for L2 extraction | PR-4 |
| 5 | `extract_l3_candidates()` | LLM call for L3 extraction | PR-4 |
| 6 | `summarize_session()` | LLM call for session summary generation | PR-4 |
| 7 | `process_session_end()` | Orchestrates summary + L2 + L3 extraction | PR-4 |
| 8 | `evaluate_importance()` | Composite importance scoring | PR-4 |
| 9 | `should_store_l2()` / `should_propose_l3()` | Threshold decisions | PR-4 |
| 10 | Context Coordinator integration | Hope Engine memory query call | PR-4 |
| 11 | Prompt Builder memory section | Memory injection format in prompt | PR-4 |
| 12 | ConversationService L1 context dict | Per-session in-memory context | PR-4 |
| 13 | API endpoints (`GET/POST/PUT/DELETE /api/v1/memory`) | HTTP handlers | PR-5 |
| 14 | Candidate review API | `GET /api/v1/memory/candidates` | PR-5 |
| 15 | Export API | `GET /api/v1/memory/export` | PR-5 |
| 16 | Safety classifier | Content safety at extraction time | PR-5 |
| 17 | Anti-creepiness rules | Injection safety filter | PR-5 |
| 18 | Frontend Memory Panel | UI components | PR-5 |
| 19 | CQE benchmark validation | Full pipeline run | PR-6 |
| 20 | Retrieval signal weight tuning | M1/M2 optimization | PR-6 |
| 21 | `increment_retrieval_count()` | Updating `retrieval_count` + `last_retrieved_at` | PR-3 |

---

## 20. Frozen Architecture Constraints

These constraints CANNOT be violated by PR-2:

| # | Constraint | Source |
|---|------------|--------|
| C1 | 9 canonical memory types — no additions | [§2.4](../architecture/08_MEMORY_SYSTEM_DESIGN.md#24-memory-types--the-9-canonical-types) |
| C2 | Three-tier architecture: L1/L2/L3 | [§4.1](../architecture/08_MEMORY_SYSTEM_DESIGN.md#41-the-three-tier-architecture) |
| C3 | L3 requires user_approved; L2 does not | [§4.4](../architecture/08_MEMORY_SYSTEM_DESIGN.md#44-l3--core-memory) |
| C4 | HTTP boundary: evaluation never imports backend | [10_MEMORY_EVALUATION.md](../architecture/10_MEMORY_EVALUATION.md) |
| C6 | Describe-Don't-Label for all content | [§2.4](../architecture/08_MEMORY_SYSTEM_DESIGN.md#24-memory-types--the-9-canonical-types) |
| C7 | Source tracking for all L3 memories | [§2.7](../architecture/08_MEMORY_SYSTEM_DESIGN.md#27-source-tracking--the-transparency-chain) |
| C9 | No circular deps: services don't import engine (for storage) | [§6.3](../architecture/08_MEMORY_SYSTEM_DESIGN.md#63-dependency-direction-no-circular-dependencies) |
| C10 | `eval-user-*` prefix for evaluation user IDs | [DM-6 Contract](../architecture/DM-6_MEMORY_BENCHMARK_CONTRACT.md) |

---

## Appendix A: Implementation Order

Files should be created/modified in this sequence:

```
1. Read and understand the existing memory_service.py            (understand current bugs)
2. Write backend/services/memory_service.py                      (REWRITE — ~550 lines)
3. Write backend/tests/test_services/__init__.py                 (CREATE if missing)
4. Write backend/tests/test_services/test_memory_service.py      (CREATE — ≥ 63 tests)
5. Verify backend/services/__init__.py                           (ensure import works)
6. Run test suite
7. Manual seed alignment verification
```

## Appendix B: Verification Commands

After implementation, run these in order:

```bash
# 1. Import check (no circular deps, no forbidden imports)
cd backend && python -c "from services.memory_service import memory_service; print('OK')"

# 2. Verify no engine imports in memory_service.py
cd backend && grep -n "from engine\|import engine" services/memory_service.py
# Expected output: (nothing — zero matches)

# 3. Verify no api imports in memory_service.py
cd backend && grep -n "from api\|import api" services/memory_service.py
# Expected output: (nothing — zero matches)

# 4. Run all memory service tests
cd backend && python -m pytest tests/test_services/test_memory_service.py -v --tb=short

# 5. Run full DB test suite (ensure no regressions)
cd backend && python -m pytest tests/test_db/ -v --tb=short

# 6. Count tests
cd backend && python -m pytest tests/test_services/test_memory_service.py --co
# Expected: ≥ 63 tests collected
```

## Appendix C: Migration from Old memory_service.py

The old `memory_service.py` contains methods used by other files:

| Old Method | Used By | Migration Path |
|------------|---------|---------------|
| `load_memories_for_user()` | Nothing yet (PR-3) | Will be re-implemented in PR-3's retriever |
| `get_previous_summary()` | Nothing yet (PR-4) | Replaced by `get_latest_summary()` |
| `mark_summary_used()` | Nothing yet (PR-4) | Preserved, cleaned up |
| `process_session_end()` | Nothing yet (PR-4) | Removed; will be re-implemented in PR-4 |
| `get_memories()` | Nothing yet (PR-5) | Renamed to `list_memories()` |
| `get_memory()` | Nothing yet (PR-5) | Preserved, cleaned up |
| `create_memory()` | Evaluation seeder (via HTTP API in PR-5) | Preserved, enhanced with validation + change logging |
| `update_memory()` | Nothing yet (PR-5) | Rewritten: edit = new version |
| `delete_memory()` | Nothing yet (PR-5) | Preserved, added restore + hard_delete |
| `_store_memory()` | Internal | Merged into `create_memory()` |
| `_store_candidate()` | Internal | Replaced by `create_candidate()` with correct status |
| `_store_summary()` | Internal | Replaced by `store_summary()` with proper JSON |
| `_get_l2_summaries()` | Internal | Removed (retrieval concern, PR-3) |
| `_get_l3_summaries()` | Internal | Removed (retrieval concern, PR-3) |
| `agent` property | Internal | Removed (no agent dependency) |

**Breaking change note:** No other files currently call MemoryService methods. The evaluation seeder calls the HTTP API (which in turn calls MemoryService in PR-5). The ConversationService does not yet call MemoryService (that integration happens in PR-4). Therefore, replacing the entire `memory_service.py` is safe — there are zero external callers to update.

---

**FROZEN.** This document is the implementation specification for Sprint 5.2 PR-2.
Trae shall implement the exact changes described in §3-§18.
Deviations require CTO approval with rationale.

**— CTO / Design Authority**
**Project Hope · Sprint 5.2**
