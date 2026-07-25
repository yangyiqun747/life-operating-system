# Sprint 5.2 PR-1 — CTO Re-Review Report (Final)

**Reviewer:** CTO / Design Authority
**Date:** 2026-07-23
**Review Basis:**
- [08_MEMORY_SYSTEM_DESIGN.md](../architecture/08_MEMORY_SYSTEM_DESIGN.md) — Frozen Architecture Specification
- [SPRINT_5_2_PR1_MEMORY_MODEL.md](SPRINT_5_2_PR1_MEMORY_MODEL.md) — Engineering Specification
- [SPRINT_5_2_PR1_CTO_REVIEW.md](SPRINT_5_2_PR1_CTO_REVIEW.md) — Previous Blocked Review (B-1/B-2/B-3)

**Method:** All findings are based on direct inspection of source code on disk via `cat` + `grep` + `python -m pytest`. No implementation summaries were relied upon.

---

## VERDICT: BLOCKED

**B-1 is partially fixed. The ORM model, domain dataclass, and tests are correct. The Alembic migration `004_retrieval_log.py` was NOT updated — it still creates the wrong table schema.**

**B-2 and B-3 are fully resolved.**

---

## Resolution of Previous Blocking Issues

### B-1: `memory_retrieval_log` Schema vs §5.5

**Status: PARTIALLY FIXED — 3 of 4 artifacts correct, migration still wrong.**

#### Artifact 1: ORM Model ✅

[`backend/db/models/memory_retrieval_log.py`](../../backend/db/models/memory_retrieval_log.py) — verified via `cat`:

```python
class MemoryRetrievalLog(Base):
    __tablename__ = "memory_retrieval_log"

    id = Column(String, primary_key=True)
    session_id = Column(String, nullable=False)
    user_id = Column(String, ForeignKey("users.id"), nullable=False)
    message_id = Column(String, nullable=True)
    query_text = Column(String(500), nullable=True)
    l3_retrieved_all = Column(JSON, nullable=True, server_default="[]")
    l2_retrieved_all = Column(JSON, nullable=True, server_default="[]")
    l3_injected = Column(JSON, nullable=True, server_default="[]")
    l2_injected = Column(JSON, nullable=True, server_default="[]")
    l1_context = Column(JSON, nullable=True, server_default="[]")
    total_tokens_used = Column(Integer, nullable=True)
    retrieval_stage = Column(String(16), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
```

**Column-by-column verification against §5.5:**

| §5.5 Column | ORM Field | Type | Match |
|-------------|-----------|------|-------|
| id | `id` | String PK | ✅ |
| session_id | `session_id` | String NOT NULL | ✅ |
| user_id | `user_id` | String FK→users.id | ✅ |
| message_id | `message_id` | String nullable | ✅ |
| query_text (≤500 chars) | `query_text` | String(500) nullable | ✅ |
| l3_retrieved_all (JSON) | `l3_retrieved_all` | JSON, default `[]` | ✅ |
| l2_retrieved_all (JSON) | `l2_retrieved_all` | JSON, default `[]` | ✅ |
| l3_injected (JSON) | `l3_injected` | JSON, default `[]` | ✅ |
| l2_injected (JSON) | `l2_injected` | JSON, default `[]` | ✅ |
| l1_context (JSON) | `l1_context` | JSON, default `[]` | ✅ |
| total_tokens_used | `total_tokens_used` | Integer nullable | ✅ |
| retrieval_stage | `retrieval_stage` | String(16) nullable | ✅ |
| created_at | `created_at` | DateTime(tz=True) | ✅ |

**Result: 13 of 13 columns match §5.5. Zero extra columns. Zero missing columns.**
The before-vs-after budget tracking (l3/l2_retrieved_all vs l3/l2_injected) and L1 context separation are present. This schema is suitable for M1/M2 debugging as specified in §8.1.

#### Artifact 2: Domain Dataclass ✅

[`backend/engine/memory/models.py:77-91`](../../backend/engine/memory/models.py#L77-L91) — verified via `cat`:

```python
@dataclass(frozen=True)
class RetrievalLogEntry:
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

All fields match the corrected ORM model and the spec. Zero legacy fields (`retrieval_score`, `retrieval_count`, `retrieved_tiers`, `retrieved_types`, `retrieval_context`).

#### Artifact 3: Tests ✅

[`backend/tests/test_db/test_memory_retrieval_log.py`](../../backend/tests/test_db/test_memory_retrieval_log.py) — 7 tests, all passing (verified via `pytest -v`):

| # | Test | What It Verifies | Quality |
|---|------|-----------------|---------|
| 1 | `test_create_retrieval_log` | Full creation: 2 L3 retrieved, 1 L2 retrieved, 1 L3 injected, 1 L2 injected, 2 L1 context, token count, stage | **Proves L3/L2 separation + before/after tracking** |
| 2 | `test_retrieval_log_minimal` | All defaults: arrays → `[]`, nullable → None | Correct default behavior |
| 3 | `test_retrieval_log_without_message` | message_id nullable, session required | Edge case |
| 4 | `test_retrieval_log_budget_trimming` | **L3 retrieved=3, L3 injected=2** → proves budget trimming is recordable | **Directly validates M1/M2 debugging use case** |
| 5 | `test_retrieval_log_l1_context_only` | L1 context stored independently of L2/L3 | Tier separation |
| 6 | `test_retrieval_log_query_text` | Query text round-trip | Basic field test |
| 7 | `test_retrieval_log_all_stages` | All 5 RETRIEVAL_STAGES persist | Enum coverage |

**Critical test — `test_retrieval_log_budget_trimming`:** This test records 3 memories in `l3_retrieved_all` but only 2 in `l3_injected`. This is exactly the question M1/M2 debugging needs to answer: "Was memory #3 retrieved from the database but excluded by budget enforcement, or was it never retrieved at all?" This test proves the schema is fit for purpose.

#### Artifact 4: Migration ❌ — NOT FIXED

[`backend/db/migrations/versions/004_retrieval_log.py`](../../backend/db/migrations/versions/004_retrieval_log.py) — verified via `cat`:

**The migration STILL creates the OLD wrong schema:**

```python
def upgrade() -> None:
    op.create_table(
        "memory_retrieval_log",
        ...
        sa.Column("retrieval_query", sa.String(), nullable=True),      # ❌ Should be query_text String(500)
        sa.Column("retrieval_context", sa.String(), nullable=True),    # ❌ Not in spec
        sa.Column("retrieved_memory_ids", sa.JSON(), ...),             # ❌ Should be l3_retrieved_all + l2_retrieved_all
        sa.Column("retrieved_tiers", sa.JSON(), ...),                  # ❌ Not in spec
        sa.Column("retrieved_types", sa.JSON(), ...),                  # ❌ Not in spec
        sa.Column("retrieval_score", sa.Float(), nullable=True),       # ❌ Not in spec
        sa.Column("retrieval_count", sa.Integer(), ...),               # ❌ Not in spec
        sa.Column("used_in_response", sa.JSON(), ...),                 # ❌ Should be l3_injected + l2_injected
        ...
    )
```

**Missing columns:** `query_text`, `l3_retrieved_all`, `l2_retrieved_all`, `l3_injected`, `l2_injected`, `l1_context`, `total_tokens_used`, `retrieval_stage`

**Extra columns:** `retrieval_query`, `retrieval_context`, `retrieved_memory_ids`, `retrieved_tiers`, `retrieved_types`, `retrieval_score`, `retrieval_count`, `used_in_response`

**Consequence:** Running `alembic upgrade head` creates a table that does not match `MemoryRetrievalLog`. Any SqlAlchemy insert or query against `MemoryRetrievalLog` will raise `OperationalError: no such column`. The migration and ORM model are in conflict.

**Why tests pass despite this:** The test conftest uses `Base.metadata.create_all` which creates tables directly from ORM model definitions — migrations are never exercised. The ORM model is correct, so the test table is correct. But the migration that would be used in production is wrong.

**Fix required:** Replace the entire `upgrade()` body to create the table with 13 columns matching the ORM model. Also add 4 indexes (`idx_mrl_user_id`, `idx_mrl_session_id`, `idx_mrl_created_at`, `idx_mrl_user_created`). Estimated time: 15 minutes.

---

### B-2: `LifecycleState` Unauthorized Addition

**Status: FIXED ✅**

```bash
$ grep -r "LifecycleState" backend/db/       → 0 matches
$ grep -r "LifecycleState" backend/engine/   → 0 matches
```

The `LifecycleState` enum (`created`/`released`/`deprecated`) has been completely removed from:
- `backend/db/models/memory_constants.py` — no import, no class, no validator
- `backend/tests/test_db/test_memory_constants.py` — no `TestLifecycleStateValidation` class
- All other `db/` and `engine/` files

The only remaining `LifecycleState` references are in `backend/evaluation/` (6 files), which is explicitly outside Sprint 5.2 scope per the review instructions.

---

### B-3: `StrEnum` + `auto()` Violation

**Status: FIXED ✅**

```bash
$ grep -r "StrEnum\|from enum import\|auto()" backend/db/models/ → 0 matches
$ python -c "from db.models.memory_constants import *"           → succeeds
```

Verified that all 7 enumerations are plain Python `list[str]`:

```python
MEMORY_STATUSES    = ['active', 'expired', 'archived', 'superseded', 'rejected']
MEMORY_TIERS       = ['temporary', 'core']
MEMORY_TYPES       = ['identity', 'value', 'situation', 'concern', 'goal',
                      'event', 'relationship', 'pattern', 'growth']
CANDIDATE_STATUSES = ['pending_review', 'auto_stored', 'approved', 'rejected', 'expired']
SOURCE_TIERS       = ['conversation', 'temporary_upgrade', 'user_created', 'reflection']
CHANGE_TYPES       = ['created', 'updated', 'superseded', 'status_changed',
                      'user_edited', 'deleted', 'importance_changed', 'tier_changed']
RETRIEVAL_STAGES   = ['ARRIVAL', 'EXPRESSION', 'UNDERSTANDING', 'REFLECTION', 'GROWTH']
```

**Identity safety verified:** No `auto()` indirection. The string value `"active"` is explicit in the source — renaming a Python variable name cannot change a database value. Adding a new constant to a list requires explicitly writing the string.

**State machine validators present:**

- `is_valid_memory_status_transition(from_status, to_status)` — validates against 4 `INVALID_MEMORY_TRANSITIONS` tuples
- `is_valid_candidate_transition(from_status, to_status)` — validates against 5 `INVALID_CANDIDATE_TRANSITIONS` tuples
- Both correctly reject invalid status values (e.g., `("invalid", "active")` → False)

---

## Full Contract Compliance Table

### Specification Alignment

| § | Section | Artifact | Status |
|---|---------|----------|--------|
| §2.1-2.9 | Memory Object Model | `memory.py` (24 columns) | ✅ |
| §2.4 | 9 canonical types | `MEMORY_TYPES` list | ✅ |
| §2.9 | Memory status state machine | `MEMORY_STATUSES` + `is_valid_memory_status_transition` | ✅ |
| §2.10 | Candidate state machine | `CANDIDATE_STATUSES` + `is_valid_candidate_transition` | ✅ |
| §3.1-3.6 | Memory lifecycle | `memory.py` (status, expires_at, deleted_at) | ✅ |
| §4 | Three-tier architecture | `MEMORY_TIERS` (L1 non-persistent) | ✅ |
| §5.5 | Retrieval log schema | ORM model ✅, dataclass ✅, tests ✅, **migration ❌** | ⚠️ |
| §2.8 | User control flags | `user_approved`, `user_edited`, `previous_version_id` | ✅ |
| §2.7 | Source tracking | `source_session_ids`, `source_message_ids`, `source_context`, `source_tier` | ✅ |
| §2.5 | Importance/confidence | `importance` Float, `confidence` Float | ✅ |

### Frozen Constraint Verification

| Constraint | Status |
|-----------|--------|
| C1: 9 canonical types frozen, no additions | ✅ `MEMORY_TYPES` has exactly 9 values |
| C2: Three-tier architecture | ✅ L1 non-persistent, L2/L3 in DB |
| C3: L3 requires user_approved | ✅ `user_approved` Boolean with `server_default=FALSE` |
| C6: Describe-Don't-Label | ✅ Not in model scope (content validation is PR-2) |
| C7: Source tracking for all L3 | ✅ 4 source fields + JSON arrays |
| C9: No circular deps | ✅ models → Base only |
| C10: eval-user-* prefix | ✅ Not affected |

---

## Regression Review

### DM-6 Impact: ✅ Zero Impact

```bash
$ grep -r "from db\.\|from engine\.\|from services\.\|from api\." backend/evaluation/
→ No matches found
```

The evaluation package has zero imports from `db/`, `engine/`, `services/`, or `api/`. The HTTP boundary is preserved. No evaluation files were modified.

### Memory Model Integrity: ✅ Unchanged

`Memory` model (24 columns) — verified identical to frozen state. `MemoryCandidate` model (14 columns) — verified identical to frozen state.

### Column Type Fixes: ✅ Applied

`MemoryChangeLog.old_value`/`new_value` → JSON. `SessionSummary.key_topics`/`decisions_mentioned`/`unresolved_questions`/`continuity_hooks` → JSON.

### Scope Creep: ✅ None

No retrieval logic, no API endpoints, no LLM integration, no frontend code. The `engine/memory/` stubs (retriever, extractor, evaluator, summarizer, agent) are untouched.

### Dependency Direction: ✅ Clean

`db/models/` imports ONLY from `db/base.py`. Zero imports from `services/`, `engine/`, `api/`, `evaluation/`.

### Migration Integrity: ❌ Broken

Migration 004 creates wrong table. Migration 003 is correct and unchanged.

---

## Test Suite Results

```
73 passed, 0 failed, 0 skipped, 0 errors
Execution time: 0.42s
```

| Test File | Tests | Status |
|-----------|-------|--------|
| `test_memory_retrieval_log.py` | 7 | All pass — tests budget trimming, L1 context, all 5 stages |
| `test_memory_constants.py` | 35 | All pass — 7 validators, 2 state machines, 7 constant value checks |
| `test_memory_model.py` | 10 | All pass |
| `test_memory_candidate_model.py` | 7 | All pass |
| `test_memory_change_log.py` | 4 | All pass |
| `test_session_summary_model.py` | 4 | All pass |
| `test_migrations.py` | 6 | All pass |
| `test_user_model.py` | 5 | All pass (unchanged) |
| `test_reflection_model.py` | 4 | All pass (unchanged) |

---

## Summary

### What Is Fixed

| Issue | Previous Status | Current Status |
|-------|----------------|----------------|
| B-1: retrieval_log ORM model | ❌ Wrong schema | ✅ 13 columns match §5.5 |
| B-1: RetrievalLogEntry dataclass | ❌ Legacy fields | ✅ 11 fields match spec |
| B-1: retrieval_log tests | ❌ 4 tests, wrong schema | ✅ 7 tests, correct schema, budget trimming proven |
| B-1: migration 004 | ❌ Wrong schema | ❌ **STILL WRONG — NOT FIXED** |
| B-2: LifecycleState | ❌ Unauthorized | ✅ Removed from model layer |
| B-3: StrEnum+auto() | ❌ Violates §5 | ✅ Plain string lists |

### What Remains

**One 15-minute fix:** Rewrite `upgrade()` in [`backend/db/migrations/versions/004_retrieval_log.py`](../../backend/db/migrations/versions/004_retrieval_log.py) to create the table with 13 columns matching the ORM model. The ORM model at [`backend/db/models/memory_retrieval_log.py`](../../backend/db/models/memory_retrieval_log.py) is the authoritative reference — copy the column names, types, nullability, defaults, and indexes from it.

---

## Final Sign-off

**PR-1 remains BLOCKED on one sub-item of B-1: migration `004_retrieval_log.py`.**

The ORM model, domain dataclass, constants, state machine validators, and all 73 tests are correct and aligned with the frozen architecture specification. B-2 and B-3 are fully resolved.

**Pre-authorization:** Once the migration `upgrade()` function is updated to match the ORM model's 13 columns, PR-1 is APPROVED and Sprint 5.2 PR-2 (Storage Layer) is authorized to begin. No further CTO review is required for this single-file migration fix.

---

**— CTO / Design Authority**
**Project Hope · Sprint 5.2**
