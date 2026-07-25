# Sprint 5.2 PR-1 — Memory Core Models Engineering Specification

**Status:** FROZEN — Engineering Specification
**Author:** CTO / Design Authority
**Date:** 2026-07-23
**Sprint:** Sprint 5.2 — Real Memory Layer
**Depends On:** Sprint 5.1 foundation (migration 003, initial models created)
**Spec Basis:** [08_MEMORY_SYSTEM_DESIGN.md §2](../architecture/08_MEMORY_SYSTEM_DESIGN.md#2-memory-object-model)
**Est. Hours:** 6h

---

## Objective

Complete and harden all Memory Core Model artifacts to 100% alignment with the frozen architecture specification (§2). Fix schema discrepancies inherited from Sprint 5.1, add the missing `memory_retrieval_log` table, and establish state machine validation. PR-1 establishes the data foundation — no retrieval logic, no API endpoints, no LLM integration.

---

## Table of Contents

1. [Starting State — What Exists Today](#1-starting-state--what-exists-today)
2. [Exact File Changes](#2-exact-file-changes)
3. [Domain Models](#3-domain-models)
4. [Database Migration Requirements](#4-database-migration-requirements)
5. [Enum Definitions](#5-enum-definitions)
6. [Interfaces](#6-interfaces)
7. [Backward Compatibility Constraints](#7-backward-compatibility-constraints)
8. [Test Requirements](#8-test-requirements)
9. [Acceptance Criteria](#9-acceptance-criteria)

---

## 1. Starting State — What Exists Today

Sprint 5.1 created the following artifacts. PR-1 starts from these — some are complete and frozen, some need fixes.

### 1.1 Migration (exists, 4 of 5 tables)

**File:** [backend/db/migrations/versions/003_memory_system.py](../../backend/db/migrations/versions/003_memory_system.py)

Creates 4 tables: `memories`, `memory_candidates`, `memory_change_log`, `session_summaries`. Contains `downgrade()` that recreates legacy minimal tables.

**Missing:** `memory_retrieval_log` table (required by §5.5 of the architecture spec).

### 1.2 ORM Models (exist, 2 of 4 have type mismatches)

| Model | File | Status |
|-------|------|--------|
| `Memory` | [backend/db/models/memory.py](../../backend/db/models/memory.py) | ✅ Complete — matches migration schema |
| `MemoryCandidate` | [backend/db/models/memory_candidate.py](../../backend/db/models/memory_candidate.py) | ✅ Complete — matches migration schema |
| `MemoryChangeLog` | [backend/db/models/memory_change_log.py](../../backend/db/models/memory_change_log.py) | ⚠️ `old_value` and `new_value` are `String` — must be `JSON` |
| `SessionSummary` | [backend/db/models/session_summary.py](../../backend/db/models/session_summary.py) | ⚠️ `key_topics`, `decisions_mentioned`, `unresolved_questions`, `continuity_hooks` are `String` — must be `JSON` |
| `MemoryRetrievalLog` | — | ❌ Does not exist |

### 1.3 Domain Dataclasses (exist, missing one)

**File:** [backend/engine/memory/models.py](../../backend/engine/memory/models.py)

`MemoryResult`, `RetrievalResult`, `ExtractionCandidate`, `SessionSummaryResult` — all exist and match the architecture spec. Missing: `RetrievalLogEntry` (§5.5).

### 1.4 Model Registration (exists, needs 1 addition)

**File:** [backend/db/models/__init__.py](../../backend/db/models/__init__.py)

All 4 existing models imported. Missing: `MemoryRetrievalLog`.

### 1.5 Tests (exist, use legacy API)

**File:** [backend/tests/test_db/test_memory_model.py](../../backend/tests/test_db/test_memory_model.py)

Uses legacy field names (`importance_reason`, `approved_at`, `is_active`, `life_event`) that no longer exist on the Memory model. These tests currently FAIL. Must be rewritten.

### 1.6 Engine Memory Package (complete)

**Files in** [backend/engine/memory/](../../backend/engine/memory/):
- `__init__.py` — exports ✅
- `models.py` — domain dataclasses ✅
- `retriever.py` — stub (NOT in PR-1 scope)
- `extractor.py` — stub (NOT in PR-1 scope)
- `evaluator.py` — stub (NOT in PR-1 scope)
- `summarizer.py` — stub (NOT in PR-1 scope)
- `agent.py` — stub (NOT in PR-1 scope)

---

## 2. Exact File Changes

```
NEW:
  backend/db/models/memory_retrieval_log.py       ← ~100 lines, SqlAlchemy model
  backend/db/migrations/versions/004_memory_fixes.py  ← Migration: add retrieval_log + fix column types
  backend/tests/test_db/test_memory_retrieval_log_model.py ← ~90 lines, model tests
  backend/tests/test_db/test_memory_state_machines.py ← ~200 lines, state machine tests

REWRITE:
  backend/tests/test_db/test_memory_model.py      ← Replace legacy API with current schema

MODIFY:
  backend/db/models/memory_change_log.py           ← Fix old_value/new_value: String → JSON
  backend/db/models/session_summary.py             ← Fix 4 fields: String → JSON
  backend/db/models/__init__.py                    ← Add MemoryRetrievalLog import + __all__
  backend/engine/memory/models.py                  ← Add RetrievalLogEntry dataclass

VERIFY-ONLY (no changes needed):
  backend/db/models/memory.py                      ← Already correct
  backend/db/models/memory_candidate.py            ← Already correct
  backend/db/models/memory_change_log.py           ← After fix, verify
  backend/db/migrations/versions/003_memory_system.py ← No changes to 003
  backend/engine/memory/__init__.py                ← No changes needed
```

---

## 3. Domain Models

### 3.1 ORM Model: Memory (existing, verified — NO changes)

**File:** [backend/db/models/memory.py](../../backend/db/models/memory.py)

All fields match [08_MEMORY_SYSTEM_DESIGN.md §2.1–2.9](../architecture/08_MEMORY_SYSTEM_DESIGN.md#2-memory-object-model):

| Field | Type | Nullable | Default | References |
|-------|------|----------|---------|------------|
| `id` | `String` | PK | — | — |
| `user_id` | `String` (FK→users.id) | NOT NULL | — | — |
| `memory_type` | `String(32)` | NOT NULL | — | §2.4, 1 of 9 canonical types |
| `memory_tier` | `String(16)` | NOT NULL | `"core"` | §4, `"temporary"` or `"core"` |
| `content` | `Text` | NOT NULL | — | §2.4, Describe-Don't-Label |
| `source_text` | `Text` | nullable | — | §2.7, verbatim user words |
| `importance` | `Float` | NOT NULL | `0.5` | §2.5, composite 0.0–1.0 |
| `confidence` | `Float` | NOT NULL | `0.5` | §2.6, AI self-assessment 0.0–1.0 |
| `status` | `String(16)` | NOT NULL | `"active"` | §2.9, 5 valid values |
| `user_approved` | `Boolean` | NOT NULL | `FALSE` | §2.8, L3 confirmation gate |
| `user_edited` | `Boolean` | NOT NULL | `FALSE` | §2.8, edit tracking |
| `previous_version_id` | `String` (FK→memories.id) | nullable | — | §2.8, version chain |
| `merged_from` | `JSON` | nullable | — | §2.1, merge tracking |
| `source_session_ids` | `JSON` | nullable | `[]` | §2.7, source trace |
| `source_message_ids` | `JSON` | nullable | `[]` | §2.7, source trace |
| `source_context` | `Text` | nullable | — | §2.7, extraction context |
| `source_tier` | `String(16)` | nullable | `"conversation"` | §2.3, 4 valid values |
| `expires_at` | `DateTime(tz=True)` | nullable | — | §3.4, L2 only |
| `retrieval_count` | `Integer` | NOT NULL | `0` | Usage stats |
| `last_retrieved_at` | `DateTime(tz=True)` | nullable | — | Usage stats |
| `created_at` | `DateTime(tz=True)` | NOT NULL | `func.now()` | — |
| `updated_at` | `DateTime(tz=True)` | NOT NULL | `func.now()` | — |
| `deleted_at` | `DateTime(tz=True)` | nullable | — | §3.5, soft delete |
| `embedding` | `LargeBinary` | nullable | — | §5.3 future ext |
| `extra_metadata` | `JSON` | nullable | `{}` | Future ext |

**Frozen constraint:** Do NOT add, remove, rename, or retype any field. This table's schema is the single source of truth for the entire memory system.

### 3.2 ORM Model: MemoryCandidate (existing, verified — NO changes)

**File:** [backend/db/models/memory_candidate.py](../../backend/db/models/memory_candidate.py)

| Field | Type | Nullable | Default |
|-------|------|----------|---------|
| `id` | `String` | PK | — |
| `user_id` | `String` (FK→users.id) | NOT NULL | — |
| `session_id` | `String` | nullable | — |
| `proposed_content` | `Text` | NOT NULL | — |
| `proposed_type` | `String(32)` | NOT NULL | — |
| `proposed_tier` | `String(16)` | NOT NULL | `"core"` |
| `source_text` | `Text` | nullable | — |
| `reason` | `Text` | nullable | — |
| `importance` | `Float` | NOT NULL | `0.5` |
| `confidence` | `Float` | NOT NULL | `0.5` |
| `status` | `String(16)` | NOT NULL | `"pending_review"` |
| `created_memory_id` | `String` (FK→memories.id) | nullable | — |
| `created_at` | `DateTime(tz=True)` | NOT NULL | `func.now()` |
| `decided_at` | `DateTime(tz=True)` | nullable | — |
| `expires_at` | `DateTime(tz=True)` | NOT NULL | SQLite: `datetime('now', '+7 days')` |

### 3.3 ORM Model: MemoryChangeLog (MODIFY — fix column types)

**File:** [backend/db/models/memory_change_log.py](../../backend/db/models/memory_change_log.py)

**Changes required:**

```diff
-    old_value = Column(String, nullable=True)
-    new_value = Column(String, nullable=True)
+    old_value = Column(JSON, nullable=True)
+    new_value = Column(JSON, nullable=True)
```

These fields store structured before/after snapshots (per §2.8 edit versioning). They must be `JSON` type to match the migration `003_memory_system.py` which already uses `sa.JSON()`. The current `String` type is a bug — it causes SqlAlchemy to serialize Python dicts as string representations (`"{'key': 'value'}"`) instead of proper JSON.

Full field listing (after fix):

| Field | Type | Nullable | Default | Description |
|-------|------|----------|---------|-------------|
| `id` | `String` | PK | — | — |
| `memory_id` | `String` (FK→memories.id) | NOT NULL | — | Which memory was changed |
| `user_id` | `String` (FK→users.id) | NOT NULL | — | Owner for permission check |
| `change_type` | `String(32)` | NOT NULL | — | 1 of 8 change types |
| `old_value` | `JSON` | nullable | — | Pre-change snapshot |
| `new_value` | `JSON` | nullable | — | Post-change snapshot |
| `changed_by` | `String(16)` | NOT NULL | `"system"` | `"system"` or `"user"` |
| `changed_at` | `DateTime(tz=True)` | NOT NULL | `func.now()` | When the change occurred |

### 3.4 ORM Model: SessionSummary (MODIFY — fix column types)

**File:** [backend/db/models/session_summary.py](../../backend/db/models/session_summary.py)

**Changes required:**

```diff
-    key_topics = Column(String, nullable=True, server_default="[]")
-    decisions_mentioned = Column(String, nullable=True, server_default="[]")
-    unresolved_questions = Column(String, nullable=True, server_default="[]")
-    continuity_hooks = Column(String, nullable=True, server_default="[]")
+    key_topics = Column(JSON, nullable=True, server_default="[]")
+    decisions_mentioned = Column(JSON, nullable=True, server_default="[]")
+    unresolved_questions = Column(JSON, nullable=True, server_default="[]")
+    continuity_hooks = Column(JSON, nullable=True, server_default="[]")
```

These fields store lists of strings. They must be `JSON` type to match the migration and to allow proper JSON serialization. The current `String` type causes the same serialization bug as the ChangeLog.

Full field listing (after fix):

| Field | Type | Nullable | Default | Description |
|-------|------|----------|---------|-------------|
| `id` | `String` | PK | — | — |
| `session_id` | `String` (FK→sessions.id) | NOT NULL | — | Source session |
| `user_id` | `String` (FK→users.id) | NOT NULL | — | Owner |
| `summary_text` | `Text` | NOT NULL | — | ≤500 tokens |
| `key_topics` | `JSON` | nullable | `[]` | List of topic strings |
| `emotional_arc` | `Text` | nullable | — | Emotional trajectory description |
| `decisions_mentioned` | `JSON` | nullable | `[]` | List of decision strings |
| `unresolved_questions` | `JSON` | nullable | `[]` | List of question strings |
| `continuity_hooks` | `JSON` | nullable | `[]` | List of hook strings |
| `used_in_session_id` | `String` | nullable | — | Which session consumed this |
| `expires_at` | `DateTime(tz=True)` | nullable | — | Auto-cleanup after 7 days |
| `created_at` | `DateTime(tz=True)` | NOT NULL | `func.now()` | — |

### 3.5 ORM Model: MemoryRetrievalLog (NEW)

**File:** `backend/db/models/memory_retrieval_log.py` (CREATE)

Per [08_MEMORY_SYSTEM_DESIGN.md §5.5](../architecture/08_MEMORY_SYSTEM_DESIGN.md#55-retrieval-logging):

```python
"""Memory Retrieval Log model — retrieval audit trail (§5.5)."""

from sqlalchemy import Column, DateTime, ForeignKey, String, Text, Integer, JSON, func

from db.base import Base


class MemoryRetrievalLog(Base):
    __tablename__ = "memory_retrieval_log"

    # ── Primary key ──────────────────────────────────────────────
    id = Column(String, primary_key=True)

    # ── Context ──────────────────────────────────────────────────
    session_id = Column(String, nullable=False)
    user_id = Column(String, ForeignKey("users.id"), nullable=False)
    message_id = Column(String, nullable=True)

    # ── Query ────────────────────────────────────────────────────
    query_text = Column(String(500), nullable=True)
    # User message text, truncated to 500 chars for log compactness

    # ── Retrieval results (before budget trim) ───────────────────
    l3_retrieved_all = Column(JSON, nullable=True, server_default="[]")
    l2_retrieved_all = Column(JSON, nullable=True, server_default="[]")

    # ── Injected results (after budget enforcement) ──────────────
    l3_injected = Column(JSON, nullable=True, server_default="[]")
    l2_injected = Column(JSON, nullable=True, server_default="[]")
    l1_context = Column(JSON, nullable=True, server_default="[]")

    # ── Metrics ──────────────────────────────────────────────────
    total_tokens_used = Column(Integer, nullable=True)

    # ── Retrieval context ────────────────────────────────────────
    retrieval_stage = Column(String(16), nullable=True)
    # ARRIVAL / EXPRESSION / UNDERSTANDING / REFLECTION / GROWTH

    # ── Timestamps ───────────────────────────────────────────────
    created_at = Column(
        DateTime(timezone=True), nullable=False, server_default=func.now(),
    )
```

| Field | Type | Nullable | Default | Description |
|-------|------|----------|---------|-------------|
| `id` | `String` | PK | — | UUID |
| `session_id` | `String` | NOT NULL | — | Active session |
| `user_id` | `String` (FK→users.id) | NOT NULL | — | Owner |
| `message_id` | `String` | nullable | — | Triggering user message |
| `query_text` | `String(500)` | nullable | — | Truncated user text |
| `l3_retrieved_all` | `JSON` | nullable | `[]` | All L3 before budget cut |
| `l2_retrieved_all` | `JSON` | nullable | `[]` | All L2 before budget cut |
| `l3_injected` | `JSON` | nullable | `[]` | L3 that made it into prompt |
| `l2_injected` | `JSON` | nullable | `[]` | L2 that made it into prompt |
| `l1_context` | `JSON` | nullable | `[]` | L1 facts injected |
| `total_tokens_used` | `Integer` | nullable | — | Total memory tokens in prompt |
| `retrieval_stage` | `String(16)` | nullable | — | Conversation stage |
| `created_at` | `DateTime(tz=True)` | NOT NULL | `func.now()` | — |

**JSON format for retrieved/injected arrays:**
```json
[
  {
    "memory_id": "uuid",
    "content": "用户持续担心...",
    "memory_type": "concern",
    "memory_tier": "core",
    "importance": 0.82,
    "match_score": 0.76,
    "match_reasons": ["keyword:父亲", "keyword:压力"]
  }
]
```

### 3.6 Domain Dataclass: RetrievalLogEntry (NEW, add to existing file)

**File:** [backend/engine/memory/models.py](../../backend/engine/memory/models.py) (APPEND)

Add after the existing `SessionSummaryResult` class:

```python
@dataclass(frozen=True)
class RetrievalLogEntry:
    """A single retrieval log record for transparency and CQE analysis (§5.5).

    Records what was retrieved (before budget trim) vs. what was actually
    injected into the prompt (after budget enforcement). This is the primary
    data source for M1 Recall and M2 Precision debugging.
    """

    session_id: str
    user_id: str
    query_text: str | None = None
    message_id: str | None = None
    l3_retrieved_all: list[dict] = field(default_factory=list)
    l2_retrieved_all: list[dict] = field(default_factory=list)
    l3_injected: list[dict] = field(default_factory=list)
    l2_injected: list[dict] = field(default_factory=list)
    l1_context: list[str] = field(default_factory=list)
    total_tokens_used: int | None = None
    retrieval_stage: str | None = None
```

### 3.7 Model Registration (MODIFY)

**File:** [backend/db/models/__init__.py](../../backend/db/models/__init__.py)

**Changes required:** Add `MemoryRetrievalLog` import and `__all__` entry.

```diff
  from db.models.session_summary import SessionSummary
+ from db.models.memory_retrieval_log import MemoryRetrievalLog
  from db.models.message import Message

  __all__ = [
      ...
      "SessionSummary",
+     "MemoryRetrievalLog",
      "Message",
  ]
```

### 3.8 Engine Memory Package (VERIFY — no changes needed)

**File:** [backend/engine/memory/__init__.py](../../backend/engine/memory/__init__.py)

Current exports are correct. No changes required in PR-1. The stubs for retriever, extractor, etc. are placeholders that PR-3 and PR-4 will fill in.

---

## 4. Database Migration Requirements

### 4.1 Migration: 004_memory_fixes.py (NEW)

**File:** `backend/db/migrations/versions/004_memory_fixes.py` (CREATE)

**Revision:** `"004_memory_fixes"`
**Down revision:** `"003_memory_system"`
**Creates:** 1 new table
**Alters:** 2 tables (column type changes)

This migration must:

1. **Create `memory_retrieval_log` table** with all columns per §3.5 above + indexes
2. **Fix `memory_change_log.old_value`** — alter column type from String to JSON (SQLite: DDL is ignored for column types, but we include the `alter_column` for PostgreSQL compatibility and documentation)
3. **Fix `memory_change_log.new_value`** — same as above
4. **Fix `session_summaries.key_topics`** — String → JSON
5. **Fix `session_summaries.decisions_mentioned`** — String → JSON
6. **Fix `session_summaries.unresolved_questions`** — String → JSON
7. **Fix `session_summaries.continuity_hooks`** — String → JSON

**Indexes for `memory_retrieval_log`:**

| Index Name | Columns |
|------------|---------|
| `idx_mrl_user_id` | `user_id` |
| `idx_mrl_session_id` | `session_id` |
| `idx_mrl_created_at` | `created_at` |
| `idx_mrl_user_created` | `user_id, created_at` |

**SQLite note:** SQLite does not support `ALTER COLUMN ... TYPE`. The migration should use `op.alter_column()` with the correct type declaration — on SQLite this is effectively a no-op, but it serves as documentation and ensures PostgreSQL compatibility. The column type in the `create_table` (migration 003) is already `sa.JSON()` — the ORM model fix is the functional change.

**Migration template:**

```python
"""Memory System Fixes — Sprint 5.2 PR-1

Add the memory_retrieval_log table and fix column type mismatches
between ORM models and migration schema.

Revision: 004_memory_fixes
Create Date: 2026-07-23
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "004_memory_fixes"
down_revision: Union[str, None] = "003_memory_system"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ── memory_retrieval_log (§5.5) ──────────────────────────
    op.create_table(
        "memory_retrieval_log",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("session_id", sa.String(), nullable=False),
        sa.Column("user_id", sa.String(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("message_id", sa.String(), nullable=True),
        sa.Column("query_text", sa.String(500), nullable=True),
        sa.Column("l3_retrieved_all", sa.JSON(), nullable=True, server_default="[]"),
        sa.Column("l2_retrieved_all", sa.JSON(), nullable=True, server_default="[]"),
        sa.Column("l3_injected", sa.JSON(), nullable=True, server_default="[]"),
        sa.Column("l2_injected", sa.JSON(), nullable=True, server_default="[]"),
        sa.Column("l1_context", sa.JSON(), nullable=True, server_default="[]"),
        sa.Column("total_tokens_used", sa.Integer(), nullable=True),
        sa.Column("retrieval_stage", sa.String(16), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
    )

    # Indexes
    op.create_index("idx_mrl_user_id", "memory_retrieval_log", ["user_id"])
    op.create_index("idx_mrl_session_id", "memory_retrieval_log", ["session_id"])
    op.create_index("idx_mrl_created_at", "memory_retrieval_log", ["created_at"])
    op.create_index("idx_mrl_user_created", "memory_retrieval_log", ["user_id", "created_at"])


def downgrade() -> None:
    op.drop_index("idx_mrl_user_created")
    op.drop_index("idx_mrl_created_at")
    op.drop_index("idx_mrl_session_id")
    op.drop_index("idx_mrl_user_id")
    op.drop_table("memory_retrieval_log")
```

**Important:** Do NOT modify migration `003_memory_system.py`. All fixes go in `004_memory_fixes.py`.

### 4.2 Post-Migration Verification

After `alembic upgrade head`, verify:

1. `sqlite3 hope_dev.db ".schema memories"` — all 24 columns present
2. `sqlite3 hope_dev.db ".schema memory_candidates"` — all 14 columns present
3. `sqlite3 hope_dev.db ".schema memory_change_log"` — all 8 columns present
4. `sqlite3 hope_dev.db ".schema session_summaries"` — all 12 columns present
5. `sqlite3 hope_dev.db ".schema memory_retrieval_log"` — all 13 columns present
6. All indexes created (verify with `.indices` command or query)
7. Foreign key constraints enforced (verify with `PRAGMA foreign_key_check`)

---

## 5. Enum Definitions

These are NOT Python enums. They are frozen string constants defined in the architecture specification. PR-1 implements them as module-level lists/dicts for validation. No code should import or use `enum.Enum` for these — the string representation is the canonical form.

### 5.1 Memory Status (§2.9)

```python
# Valid memory.status values
MEMORY_STATUSES = [
    "active",       # Normal, participates in retrieval (weight ×1.0)
    "expired",      # Past expiry, reduced weight (×0.3), preserved for growth
    "archived",     # User-removed from active set, weight ×0
    "superseded",   # Replaced by newer version, weight ×0
    "rejected",     # User rejected, weight ×0
]

# Valid transitions:
#   active → expired       (time-based or situation/goal change)
#   active → archived      (user action)
#   active → superseded    (new version created)
#   active → rejected      (user rejects L3 candidate after it was active)
#   archived → active      (user unarchives)
#   expired → active       (L2 refresh extends expiry)
#   any → soft-deleted     (user action, deleted_at set)

INVALID_TRANSITIONS = [
    ("superseded", "active"),    # Superseded cannot become active again
    ("rejected", "active"),      # Rejected cannot become active (new candidate needed)
    ("archived", "expired"),     # Archived is preserved forever
    ("expired", "archived"),     # Expired goes to hard-delete, not archive
]
```

### 5.2 Candidate Status (§2.10)

```python
# Valid memory_candidate.status values
CANDIDATE_STATUSES = [
    "pending_review",   # Waiting for user action
    "auto_stored",      # L2 auto-stored (not awaiting review)
    "approved",         # User approved → Memory created
    "rejected",         # User rejected
    "expired",          # 7-day timeout, no user action
]

# Valid transitions:
#   pending_review → approved   (user confirms)
#   pending_review → rejected   (user declines)
#   pending_review → expired    (7 days without action)
#   auto_stored → approved      (L2 upgraded to L3)
#   auto_stored → expired       (L2 30-day TTL)
```

### 5.3 Memory Types (§2.4 — frozen, 9 canonical types)

```python
# Frozen — no additions without an ADR
MEMORY_TYPES = [
    "identity",       # Who the user is
    "value",          # What the user values
    "situation",      # What the user is going through
    "concern",        # What worries the user
    "goal",           # Where the user wants to go
    "event",          # What happened to the user
    "relationship",   # Who matters to the user
    "pattern",        # What repeats
    "growth",         # How the user is changing
]
```

### 5.4 Memory Tiers (§4)

```python
MEMORY_TIERS = [
    "temporary",      # L2: 30-day, auto-managed, user-invisible
    "core",           # L3: permanent, user-managed, user-visible
]
# Note: L1 "context" is not a persistence tier — it's in-memory only.
```

### 5.5 Source Tiers (§2.3)

```python
SOURCE_TIERS = [
    "conversation",       # AI-extracted from conversation
    "temporary_upgrade",  # Upgraded from L2 to L3
    "user_created",       # User manually created
    "reflection",         # Generated by Reflection Engine (Sprint 6)
]
```

### 5.6 Change Log Types (§2.8)

```python
CHANGE_TYPES = [
    "created",              # Memory created
    "updated",              # Content updated (new version)
    "superseded",           # Old version superseded by new
    "status_changed",       # Status transition
    "user_edited",          # User edited content
    "deleted",              # Soft or hard deleted
    "importance_changed",   # Importance recalculated
    "tier_changed",         # L2 → L3 upgrade
]
```

### 5.7 Retrieval Stages

```python
RETRIEVAL_STAGES = [
    "ARRIVAL",
    "EXPRESSION",
    "UNDERSTANDING",
    "REFLECTION",
    "GROWTH",
]
```

### 5.8 Validation Functions

PR-1 must include these validation functions. They are NOT model methods — they are pure functions in their respective module-level scope, importable by MemoryService (PR-2) and tests.

**Location:** Define these as module-level constants in `backend/db/models/memory.py` (for memory status/types/tiers) and `backend/db/models/memory_candidate.py` (for candidate status). Alternatively, create a single `backend/db/models/memory_constants.py` to avoid circular imports. **Decision:** Use `backend/db/models/memory_constants.py` — clean separation, zero circular import risk.

**File:** `backend/db/models/memory_constants.py` (NEW)

This file is the single source of truth for all memory-related string constants. All other modules import from here.

---

## 6. Interfaces

### 6.1 State Machine Validation Interface

PR-1 defines the valid state transitions. The actual transition execution logic lives in `MemoryService` (PR-2). PR-1 provides:

```python
# backend/db/models/memory_constants.py

def is_valid_memory_status_transition(from_status: str, to_status: str) -> bool:
    """Return True if the transition is allowed per §2.9 state machine.

    Rules:
    - active can transition to any other status
    - expired, archived, superseded, rejected cannot return to active
      (except archived → active via user unarchive)
    - Any status → soft_delete is handled via deleted_at, not status change
    """
    ...

def is_valid_candidate_transition(from_status: str, to_status: str) -> bool:
    """Return True if the transition is allowed per §2.10 candidate state machine."""
    ...

def validate_memory_type(memory_type: str) -> bool:
    """Return True if memory_type is one of the 9 canonical types."""
    return memory_type in MEMORY_TYPES

def validate_memory_tier(memory_tier: str) -> bool:
    """Return True if memory_tier is 'temporary' or 'core'."""
    return memory_tier in MEMORY_TIERS

def validate_memory_status(status: str) -> bool:
    """Return True if status is a valid memory status."""
    return status in MEMORY_STATUSES
```

These are pure functions — no DB access, no side effects. They are the "type system" for memory state.

### 6.2 Domain Dataclass Interface (existing, add RetrievalLogEntry)

**File:** [backend/engine/memory/models.py](../../backend/engine/memory/models.py)

Existing interface (unchanged):

```python
MemoryResult       # (frozen) Single memory for injection
RetrievalResult    # (frozen) Complete retrieval output
ExtractionCandidate  # (frozen) Pre-persistence extraction
SessionSummaryResult  # (frozen) Structured session summary
```

New interface (add):

```python
RetrievalLogEntry  # (frozen) Retrieval audit record
```

All dataclasses are `frozen=True` — immutable after construction. This enforces that the engine layer treats memory data as read-only, with all mutations going through MemoryService (PR-2).

### 6.3 SQLAlchemy Model Interface

Each model exposes:
- `__tablename__` — table name
- Column definitions as class attributes
- No `relationship()` calls — SqlAlchemy relationships are forbidden in this codebase
- No custom `__init__` — use default SqlAlchemy constructor
- No business logic methods — models are pure data descriptors

### 6.4 Dependency Direction (enforced)

```
models (db/models/*.py)
    │
    │  imports from
    ▼
db/base.py (Base, only)

    │
    │  NEVER imports
    ▼
services/  engine/  api/  evaluation/
```

The models layer has ZERO imports from any other application layer. It only depends on `db.base.Base`. This constraint is verified in tests.

---

## 7. Backward Compatibility Constraints

### 7.1 Existing Data

The current `hope_dev.db` may have:
- Legacy `memories` table data (from migration 001, columns: `importance_reason`, `approved_at`, `is_active`, `user_edit`, etc.)
- Legacy `memory_candidates` table data (from migration 001, columns: `importance_reason`, `source_session_id`, `source_turns`, `approved_memory_id`)

Migration 003 drops and recreates these tables. **Any data in the legacy tables is lost when migration 003 runs.** This is acceptable because:
1. The system is pre-production (APP_VERSION: "0.1.0")
2. No real user data exists
3. The legacy schema had no foreign key to sessions or messages

If a developer has run migration 003, the new schema is in place. Migration 004 adds the retrieval_log table without touching existing data.

### 7.2 Existing Tests

The file [backend/tests/test_db/test_memory_model.py](../../backend/tests/test_db/test_memory_model.py) uses legacy field names and MUST be rewritten:

| Legacy Field | Current Field | Migration Path |
|--------------|---------------|----------------|
| `memory_type = "life_event"` | `memory_type = "event"` | Use canonical type (1 of 9) |
| `importance_reason` | (removed, use `importance` + `source_context`) | Not stored as single field |
| `approved_at` | (removed, use `user_approved = True`) | Boolean flag, not timestamp |
| `is_active = True` | `status = "active"` | Status enum |
| `is_active = False` | `status = "expired"` or `deleted_at = NOW()` | Explicit status |

**The rewritten tests must use ONLY the current schema fields.** No reference to legacy column names.

### 7.3 Test Conftest

The existing `backend/tests/test_db/conftest.py` uses `Base.metadata.create_all` to build tables from ORM models. This pattern is correct and must be preserved. The conftest does NOT run Alembic migrations — it creates tables directly from model definitions, which is the correct approach for unit tests.

### 7.4 Model Registration Order

The `backend/db/__init__.py` file re-exports `Base`, `engine`, `async_session_factory`, `get_session`. It does NOT import models directly. Model discovery happens through `backend/db/models/__init__.py`. This pattern is preserved — no changes to `backend/db/__init__.py`.

### 7.5 Engine Memory Package

The existing stubs in `backend/engine/memory/` must remain untouched in PR-1. The stubs exist so that imports in `__init__.py` don't break. PR-3 and PR-4 will fill them in.

---

## 8. Test Requirements

All tests run with `pytest-asyncio` against in-memory SQLite (`sqlite+aiosqlite:///:memory:`). Use the existing `db_session` fixture from `conftest.py`.

### 8.1 Test File: test_memory_model.py (REWRITE)

**Location:** [backend/tests/test_db/test_memory_model.py](../../backend/tests/test_db/test_memory_model.py)

Delete all existing test functions. Write new tests against the current Memory model schema:

| # | Test | What It Verifies |
|---|------|-----------------|
| 1 | `test_create_memory_minimal` | Create memory with only required fields (`id`, `user_id`, `memory_type`, `content`) |
| 2 | `test_create_memory_all_fields` | Create memory with all fields populated |
| 3 | `test_memory_defaults` | Verify defaults: `status="active"`, `importance=0.5`, `confidence=0.5`, `user_approved=False`, `user_edited=False`, `retrieval_count=0`, `source_tier="conversation"`, `source_session_ids=[]`, `source_message_ids=[]`, `extra_metadata={}` |
| 4 | `test_memory_all_nine_types` | Create 9 memories, one for each canonical type. Verify each stores correctly. |
| 5 | `test_memory_tier_temporary` | Create memory with `memory_tier="temporary"`, verify it persists |
| 6 | `test_memory_tier_core` | Create memory with `memory_tier="core"`, verify it persists |
| 7 | `test_memory_soft_delete` | Set `deleted_at`, verify memory still exists in DB but is excluded by query filter |
| 8 | `test_memory_expires_at_l2` | Create L2 with `expires_at` set, verify value persists |
| 9 | `test_memory_l3_no_expiry` | Create L3 with `expires_at=None`, verify null is stored |
| 10 | `test_memory_version_chain` | Create memory A, create memory B with `previous_version_id=A.id`, verify chain |
| 11 | `test_memory_source_tracking_json` | Store `source_session_ids=["s1","s2"]`, read back, verify list preserves order |
| 12 | `test_memory_extra_metadata_dict` | Store dict in `extra_metadata`, read back, verify keys/values preserved |
| 13 | `test_memory_importance_range` | Store `importance=0.0`, `importance=1.0`, `importance=0.735` — all should persist |
| 14 | `test_memory_confidence_range` | Store `confidence=0.0`, `confidence=1.0` — both persist |
| 15 | `test_memory_retrieval_count_default` | Verify new memory has `retrieval_count=0` |
| 16 | `test_memory_fk_constraint_user` | Create memory referencing non-existent user → exception |
| 17 | `test_memory_fk_self_reference_version` | `previous_version_id` references valid memory → OK; references garbage → exception |
| 18 | `test_memory_timestamps_auto_populated` | Verify `created_at` and `updated_at` are set after commit |
| 19 | `test_memory_embedding_nullable` | Create memory with `embedding=None`, verify null stored |
| 20 | `test_memory_source_tier_values` | Verify all 4 `source_tier` values persist correctly |

### 8.2 Test File: test_memory_candidate_model.py (VERIFY)

**Location:** [backend/tests/test_db/test_memory_candidate_model.py](../../backend/tests/test_db/test_memory_candidate_model.py) (check if exists, write if missing)

| # | Test | What It Verifies |
|---|------|-----------------|
| 1 | `test_create_candidate_minimal` | Required fields only |
| 2 | `test_candidate_defaults` | `status="pending_review"`, `proposed_tier="core"`, `importance=0.5`, `confidence=0.5` |
| 3 | `test_candidate_expires_at_default` | Verify default is +7 days |
| 4 | `test_candidate_approve` | status → `"approved"`, `created_memory_id` set, `decided_at` set |
| 5 | `test_candidate_reject` | status → `"rejected"`, `decided_at` set |
| 6 | `test_candidate_status_values` | Verify all 5 status values persist |
| 7 | `test_candidate_fk_user` | Non-existent user → exception |
| 8 | `test_candidate_fk_memory` | `created_memory_id` references valid memory → OK |
| 9 | `test_candidate_reason_field` | Store and retrieve AI explanation text |
| 10 | `test_candidate_source_text` | Verbatim user words stored |

### 8.3 Test File: test_memory_change_log_model.py (VERIFY)

**Location:** backend/tests/test_db/test_memory_change_log_model.py (check if exists, write if missing)

| # | Test | What It Verifies |
|---|------|-----------------|
| 1 | `test_create_change_log` | Create with all fields |
| 2 | `test_change_log_json_values` | `old_value` and `new_value` store/retrieve dicts correctly |
| 3 | `test_change_log_all_types` | One entry for each `change_type` |
| 4 | `test_change_log_changed_by` | `"system"` and `"user"` both persist |
| 5 | `test_change_log_fk_memory` | Valid reference → OK; invalid → exception |

### 8.4 Test File: test_session_summary_model.py (VERIFY)

**Location:** backend/tests/test_db/test_session_summary_model.py (check if exists, write if missing)

| # | Test | What It Verifies |
|---|------|-----------------|
| 1 | `test_create_summary` | Required fields only |
| 2 | `test_summary_json_arrays` | `key_topics`, `decisions_mentioned`, `unresolved_questions`, `continuity_hooks` store/retrieve lists |
| 3 | `test_summary_emotional_arc` | Long text in `emotional_arc` preserves |
| 4 | `test_summary_fk_session` | Must reference valid session |
| 5 | `test_summary_used_in_session` | Set `used_in_session_id`, verify one-time consumption tracking |

### 8.5 Test File: test_memory_retrieval_log_model.py (NEW)

**Location:** `backend/tests/test_db/test_memory_retrieval_log_model.py` (CREATE)

| # | Test | What It Verifies |
|---|------|-----------------|
| 1 | `test_create_retrieval_log` | Required fields: session_id, user_id |
| 2 | `test_retrieval_log_json_arrays` | JSON arrays preserve structure on round-trip |
| 3 | `test_retrieval_log_query_truncation` | Verify query_text accepts ≤500 chars |
| 4 | `test_retrieval_log_stage_values` | All RETRIEVAL_STAGES persist |
| 5 | `test_retrieval_log_token_count` | `total_tokens_used` stores correctly |
| 6 | `test_retrieval_log_fk_user` | Valid → OK; invalid → exception |
| 7 | `test_retrieval_log_before_after_discrepancy` | l3_retrieved_all has 10, l3_injected has 5 — document budget trimming |
| 8 | `test_retrieval_log_l1_context_strings` | L1 context as string array |
| 9 | `test_retrieval_log_json_structure` | Each entry in retrieved/injected has required keys: memory_id, content, memory_type, memory_tier, importance, match_score, match_reasons |

### 8.6 Test File: test_memory_state_machines.py (NEW)

**Location:** `backend/tests/test_db/test_memory_state_machines.py` (CREATE)

| # | Test | What It Verifies |
|---|------|-----------------|
| 1 | `test_valid_memory_transitions` | All valid transitions return True |
| 2 | `test_invalid_memory_transitions` | All INVALID_TRANSITIONS return False |
| 3 | `test_active_to_all_statuses` | Verify which transitions from `active` are valid |
| 4 | `test_terminal_statuses` | `superseded`, `rejected` cannot transition anywhere |
| 5 | `test_valid_candidate_transitions` | All valid candidate transitions |
| 6 | `test_invalid_candidate_transitions` | e.g., `rejected → pending_review` is invalid |
| 7 | `test_validate_memory_type_all_nine` | All 9 types pass validation |
| 8 | `test_validate_memory_type_invalid` | Random strings fail validation |
| 9 | `test_validate_memory_tier` | Only "temporary" and "core" pass |
| 10 | `test_validate_memory_status` | All 5 statuses pass; arbitrary string fails |

### 8.7 Test File: test_model_imports.py (NEW or add to existing)

**Location:** Add to any existing model test file

| # | Test | What It Verifies |
|---|------|-----------------|
| 1 | `test_no_circular_imports` | All models import without error |
| 2 | `test_memory_retrieval_log_importable` | `from db.models.memory_retrieval_log import MemoryRetrievalLog` succeeds |
| 3 | `test_memory_constants_importable` | `from db.models.memory_constants import ...` succeeds |
| 4 | `test_no_services_import_in_models` | ZERO imports from `services/`, `engine/`, `api/`, `evaluation/` |

### 8.8 Test Count Summary

| Test File | Tests | Status |
|-----------|-------|--------|
| `test_memory_model.py` | 20 | REWRITE |
| `test_memory_candidate_model.py` | 10 | VERIFY/WRITE |
| `test_memory_change_log_model.py` | 5 | VERIFY/WRITE |
| `test_session_summary_model.py` | 5 | VERIFY/WRITE |
| `test_memory_retrieval_log_model.py` | 9 | NEW |
| `test_memory_state_machines.py` | 10 | NEW |
| **Total** | **≥ 59** | — |

---

## 9. Acceptance Criteria

### AC-PR1-1: Schema Completeness
- [ ] `memories` table has exactly 24 columns matching §3.1
- [ ] `memory_candidates` table has exactly 14 columns matching §3.2
- [ ] `memory_change_log` table has exactly 8 columns matching §3.3
- [ ] `session_summaries` table has exactly 12 columns matching §3.4
- [ ] `memory_retrieval_log` table has exactly 13 columns matching §3.5

### AC-PR1-2: Column Type Alignment
- [ ] `memory_change_log.old_value` is JSON type (not String)
- [ ] `memory_change_log.new_value` is JSON type (not String)
- [ ] `session_summaries.key_topics` is JSON type (not String)
- [ ] `session_summaries.decisions_mentioned` is JSON type (not String)
- [ ] `session_summaries.unresolved_questions` is JSON type (not String)
- [ ] `session_summaries.continuity_hooks` is JSON type (not String)

### AC-PR1-3: Migration Completeness
- [ ] `alembic upgrade head` succeeds end-to-end (001 → 002 → 003 → 004)
- [ ] `alembic downgrade -1` succeeds for each migration
- [ ] All 5 tables present in SQLite database
- [ ] All indexes created and queryable
- [ ] Foreign key constraints enforced (PRAGMA foreign_keys=ON)

### AC-PR1-4: Model Registration
- [ ] `MemoryRetrievalLog` in `backend/db/models/__init__.py` `__all__`
- [ ] `RetrievalLogEntry` in `backend/engine/memory/models.py`
- [ ] `memory_constants.py` enumerations match frozen types

### AC-PR1-5: Test Validation
- [ ] All ≥ 59 model tests pass
- [ ] State machine tests verify all valid and invalid transitions
- [ ] JSON fields store and retrieve dicts/lists correctly (not strings)
- [ ] Default values are correct for all fields
- [ ] FK constraints fail on invalid references
- [ ] Nullable fields accept None
- [ ] Non-nullable fields reject None

### AC-PR1-6: No Scope Creep
- [ ] ZERO retrieval logic (no keyword matching, no scoring, no ranking)
- [ ] ZERO API endpoint code (no FastAPI routes, no HTTP handlers)
- [ ] ZERO LLM integration (no provider calls, no prompt templates)
- [ ] ZERO frontend code
- [ ] ZERO changes to `backend/engine/memory/retriever.py` (stub)
- [ ] ZERO changes to `backend/engine/memory/extractor.py` (stub)
- [ ] ZERO changes to `backend/services/memory_service.py` (does not exist yet)

### AC-PR1-7: Dependency Direction Clean
- [ ] `db/models/` imports only from `db/base.py`
- [ ] ZERO imports from `services/`, `engine/`, `api/`, `evaluation/`
- [ ] `engine/memory/models.py` has ZERO imports from `db/`
- [ ] No circular imports (verify with `python -c "from db.models import *"`)

### AC-PR1-8: Architecture Specification Alignment
- [ ] Memory object model matches [§2.1-2.9](../architecture/08_MEMORY_SYSTEM_DESIGN.md#2-memory-object-model)
- [ ] 9 canonical types frozen (no 10th type added)
- [ ] 5 memory statuses (active, expired, archived, superseded, rejected)
- [ ] 5 candidate statuses (pending_review, auto_stored, approved, rejected, expired)
- [ ] 4 source tiers (conversation, temporary_upgrade, user_created, reflection)
- [ ] 8 change log types
- [ ] Soft delete via `deleted_at` timestamp (not status change)
- [ ] Version chain via `previous_version_id` (not in-place edit)

---

## Appendix A: Implementation Order

Files should be created/modified in this sequence to avoid broken imports:

```
1. backend/db/models/memory_constants.py              (NEW — zero dependencies)
2. backend/db/models/memory_change_log.py              (MODIFY — String→JSON)
3. backend/db/models/session_summary.py                (MODIFY — String→JSON)
4. backend/db/models/memory_retrieval_log.py           (NEW — imports Base)
5. backend/db/models/__init__.py                       (MODIFY — add import)
6. backend/engine/memory/models.py                     (MODIFY — add RetrievalLogEntry)
7. backend/db/migrations/versions/004_memory_fixes.py  (NEW — migration)
8. backend/tests/test_db/test_memory_model.py          (REWRITE)
9. backend/tests/test_db/test_memory_candidate_model.py (VERIFY/WRITE)
10. backend/tests/test_db/test_memory_change_log_model.py (VERIFY/WRITE)
11. backend/tests/test_db/test_session_summary_model.py  (VERIFY/WRITE)
12. backend/tests/test_db/test_memory_retrieval_log_model.py (NEW)
13. backend/tests/test_db/test_memory_state_machines.py    (NEW)
```

## Appendix B: Verification Commands

After implementation, run these in order:

```bash
# 1. Migration sanity
cd backend && alembic upgrade head
cd backend && alembic downgrade -1   # should revert 004 only
cd backend && alembic upgrade head   # back to head

# 2. Model import check (no circular deps)
cd backend && python -c "from db.models import *; print('OK')"
cd backend && python -c "from engine.memory.models import *; print('OK')"
cd backend && python -c "from db.models.memory_constants import *; print('OK')"

# 3. Test suite
cd backend && python -m pytest tests/test_db/ -v --tb=short

# 4. Verify no scope creep
cd backend && python -m pytest tests/test_db/ -v --tb=short --co  # count tests, expect ≥ 59
```

## Appendix C: Frozen Constraints (PR-1 Scope)

These constraints CANNOT be violated by PR-1:

| # | Constraint | Source |
|---|------------|--------|
| C1 | 9 canonical memory types — no additions | [§2.4](../architecture/08_MEMORY_SYSTEM_DESIGN.md#24-memory-types--the-9-canonical-types) |
| C2 | Three-tier architecture: L1/L2/L3 | [§4.1](../architecture/08_MEMORY_SYSTEM_DESIGN.md#41-the-three-tier-architecture) |
| C3 | L3 requires user_approved; L2 does not | [§4.4](../architecture/08_MEMORY_SYSTEM_DESIGN.md#44-l3--core-memory) |
| C6 | Describe-Don't-Label for all content | [§2.4](../architecture/08_MEMORY_SYSTEM_DESIGN.md#24-memory-types--the-9-canonical-types) |
| C7 | Source tracking for all L3 memories | [§2.7](../architecture/08_MEMORY_SYSTEM_DESIGN.md#27-source-tracking--the-transparency-chain) |
| C9 | No circular deps: models don't import services/engine/api | [§6.3](../architecture/08_MEMORY_SYSTEM_DESIGN.md#63-dependency-direction-no-circular-dependencies) |

---

**FROZEN.** This document is the implementation specification for Sprint 5.2 PR-1.
Trae shall implement the exact changes described in §2-§8.
Deviations require CTO approval with rationale.
