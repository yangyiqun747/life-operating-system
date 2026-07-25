# Sprint 5.2 PR-1 — CTO Contract Compliance Review

**Reviewer:** CTO / Design Authority
**Date:** 2026-07-23
**Review Basis:**
- [08_MEMORY_SYSTEM_DESIGN.md](../architecture/08_MEMORY_SYSTEM_DESIGN.md) — Frozen Architecture Specification
- [SPRINT_5_2_PR1_MEMORY_MODEL.md](SPRINT_5_2_PR1_MEMORY_MODEL.md) — Engineering Specification

**PR Scope:** Memory Core Models only (no retrieval, API, LLM, frontend)

---

## VERDICT: BLOCKED

**3 blocking issues. Must fix before merge.**

---

## Blocking Issues

### B-1: `memory_retrieval_log` Schema Violates §5.5

**Severity:** BLOCKING — Schema does not match frozen architecture specification.

**Specification requires** ([§5.5](../architecture/08_MEMORY_SYSTEM_DESIGN.md#55-retrieval-logging)):

| Column | Type | Purpose |
|--------|------|---------|
| `l3_retrieved_all` | JSON | All L3 results BEFORE budget trim |
| `l2_retrieved_all` | JSON | All L2 results BEFORE budget trim |
| `l3_injected` | JSON | L3 results AFTER budget enforcement |
| `l2_injected` | JSON | L2 results AFTER budget enforcement |
| `l1_context` | JSON | L1 context facts injected |
| `total_tokens_used` | Integer | Token consumption tracking |
| `retrieval_stage` | String(16) | Conversation stage (ARRIVAL/EXPRESSION/...) |
| `query_text` | String(500) | Truncated user input |

**Implementation has:**

| Column | Type |
|--------|------|
| `retrieval_query` | String (unbounded) |
| `retrieval_context` | String (unbounded) |
| `retrieved_memory_ids` | JSON (flat list of IDs only) |
| `retrieved_tiers` | JSON (parallel array — fragile) |
| `retrieved_types` | JSON (parallel array — fragile) |
| `retrieval_score` | Float (single score, no per-memory detail) |
| `retrieval_count` | Integer |
| `used_in_response` | JSON (flat list, no tier separation) |

**Why this matters:**

The specification's design captures the **before-vs-after** budget trimming delta. This is the single most important data source for debugging M1 Recall and M2 Precision failures ([§8.1](../architecture/08_MEMORY_SYSTEM_DESIGN.md#81-mapping-memory-system-behavior-to-metrics)):

- If M1 < 0.70: was the correct memory in `l3_retrieved_all` but trimmed in `l3_injected`? → budget tuning needed. Or was it never retrieved? → keyword extraction issue.
- If M2 < 0.65: how many irrelevant memories passed retrieval but were filtered out? → `len(l3_retrieved_all) - len(l3_injected)` for irrelevant content.

The implementation's flat `retrieved_memory_ids` + `used_in_response` design cannot answer these questions because it doesn't record what was **excluded** by budget enforcement.

The implementation's design collapses per-tier separation — you can't tell whether an L2 memory was retrieved but trimmed, or an L3 memory. The parallel-array approach (`retrieved_memory_ids[i]` → `retrieved_tiers[i]` → `retrieved_types[i]`) is fragile: a single off-by-one error corrupts the entire record silently.

The implementation omits `l1_context` tracking entirely — L1 context injection is invisible to the logging system.

**Required fix:** Redesign `memory_retrieval_log` table and `MemoryRetrievalLog` ORM model to match §5.5 exactly. Each retrieved/injected entry must include `memory_id`, `content`, `memory_type`, `memory_tier`, `importance`, `match_score`, `match_reasons` as a JSON object per the spec's [Appendix entry format](../architecture/08_MEMORY_SYSTEM_DESIGN.md#55-retrieval-logging). Then propagate the same fix to migration 004, `RetrievalLogEntry` dataclass, and tests.

---

### B-2: `LifecycleState` Enum Violates Frozen Constraint C1

**Severity:** BLOCKING — Unauthorized addition to the frozen type system.

**Implementation** ([memory_constants.py:37-40](../../backend/db/models/memory_constants.py#L37-L40)):

```python
class LifecycleState(StrEnum):
    CREATED = auto()
    RELEASED = auto()
    DEPRECATED = auto()
```

**Specification** ([Appendix C](../architecture/08_MEMORY_SYSTEM_DESIGN.md#appendix-c-frozen-constraints)):

> **C1:** 9 canonical memory types are frozen. No new types may be added without an Architecture Decision Record.

The `LifecycleState` enum (`created`, `released`, `deprecated`) does not exist anywhere in the architecture specification:
- No corresponding DB table or column
- No documented purpose in any of the 8 design sections
- No relationship to any of the 5 frozen state machine definitions
- No test coverage that demonstrates its function in the memory system

This is an unauthorized addition. If there is a legitimate need for a lifecycle concept, it must go through an ADR first.

**Required fix:** Remove `LifecycleState` class, `LIFECYCLE_STATE_VALUES`, `validate_lifecycle_state()`, and all tests referencing them. If a lifecycle concept is needed, create an ADR proposing it.

---

### B-3: `StrEnum` + `auto()` Violates §5 Architectural Decision

**Severity:** BLOCKING — Direct violation of explicit specification directive.

**Specification** ([SPRINT_5_2_PR1_MEMORY_MODEL.md §5](SPRINT_5_2_PR1_MEMORY_MODEL.md#5-enum-definitions)):

> These are NOT Python enums. They are frozen string constants defined in the architecture specification. PR-1 implements them as module-level lists/dicts for validation. **No code should import or use `enum.Enum` for these** — the string representation is the canonical form.

**Implementation** uses:

```python
from enum import StrEnum, auto

class MemoryStatus(StrEnum):
    ACTIVE = auto()
    EXPIRED = auto()
    ...
```

**Two problems:**

1. **Architectural compliance.** The specification made a deliberate decision against enums. The rationale: the string value IS the canonical form. Python enums add a layer of indirection where the enum member name is separate from the DB value. The spec's plain-string design ensures that the value stored in the database (`"active"`) is the same token used everywhere in the codebase — no `status.value` conversion needed.

2. **`auto()` fragility.** `auto()` in `StrEnum` derives the string value by lowercasing the member name. If a developer renames `ACTIVE` → `ACTIVE_STATE`, the stored value silently changes from `"active"` → `"active_state"`, breaking all existing database records. The implicit coupling between enum member name and database value is a data integrity risk. Explicit string constants (`"active"`) have no such risk.

**Required fix:** Replace StrEnum classes with module-level list constants and validation functions as specified. The test file [test_memory_constants.py](../../backend/tests/test_db/test_memory_constants.py) must also be updated to test against string constants rather than enum iteration.

**Acceptable alternative (CTO discretion):** If the team strongly prefers enums, they may use `StrEnum` with **explicit string values** (not `auto()`):

```python
class MemoryStatus(StrEnum):
    ACTIVE = "active"
    EXPIRED = "expired"
    ARCHIVED = "archived"
    SUPERSEDED = "superseded"
    REJECTED = "rejected"
```

This eliminates the `auto()` fragility while preserving IDE autocompletion benefits. This requires CTO approval via an amended specification — the current spec as frozen says "NOT Python enums."

---

## Non-blocking Observations

### N-1: State Machine Validation Missing

The specification requires ([SPRINT_5_2_PR1_MEMORY_MODEL.md §6.1](SPRINT_5_2_PR1_MEMORY_MODEL.md#61-state-machine-validation-interface)):

```python
def is_valid_memory_status_transition(from_status: str, to_status: str) -> bool
def is_valid_candidate_transition(from_status: str, to_status: str) -> bool
```

These functions do not exist. The current `validate_memory_status()` only checks membership in the valid set, not whether a specific transition between two valid statuses is permitted per the state machines in [§2.9](../architecture/08_MEMORY_SYSTEM_DESIGN.md#29-memory-status-state-machine) and [§2.10](../architecture/08_MEMORY_SYSTEM_DESIGN.md#210-candidate-state-machine-separate).

For example, `is_valid_memory_status_transition("superseded", "active")` should return `False` — the spec defines this as an INVALID_TRANSITION. Without this check, PR-2 (Storage Layer) could write invalid state transitions to the database.

**Recommendation:** Add state machine validation functions in `memory_constants.py` per the specification. These will be consumed by `MemoryService` in PR-2.

### N-2: Missing Enumerations

The specification requires these frozen string sets ([§5.5–5.7](SPRINT_5_2_PR1_MEMORY_MODEL.md#55-source-tiers-23)):

```python
SOURCE_TIERS = ["conversation", "temporary_upgrade", "user_created", "reflection"]
CHANGE_TYPES = ["created", "updated", "superseded", "status_changed",
                "user_edited", "deleted", "importance_changed", "tier_changed"]
RETRIEVAL_STAGES = ["ARRIVAL", "EXPRESSION", "UNDERSTANDING", "REFLECTION", "GROWTH"]
```

These are absent from `memory_constants.py`. They are referenced by existing columns (`memory.source_tier`, `memory_change_log.change_type`) and will be needed by the retrieval log.

**Recommendation:** Add these three constant sets with validation functions.

### N-3: Test Coverage Below Specification

| Spec Requirement | Expected | Actual | Gap |
|-----------------|----------|--------|-----|
| `test_memory_model.py` | 20 tests | 10 tests | Missing: soft delete, version chain, importance/confidence range (0.0/1.0 endpoints), embedding nullable, all 9 types (only 5 covered), timestamps auto-populated, FK self-reference, all 4 source_tier values |
| `test_memory_state_machines.py` | 10 tests | **0 tests** | Entire file missing |
| `test_memory_retrieval_log.py` | 9 tests | 4 tests | Will need rewrite after B-1 fix |
| **Total** | **≥59** | **43** | **−16 minimum** |

**Recommendation:** After fixing B-1 and B-3, update test files to meet the specified coverage requirements. The missing `test_memory_state_machines.py` (10 tests for valid/invalid transitions) is the highest-value addition — it directly prevents data integrity bugs in PR-2.

### N-4: `RetrievalLogEntry` Dataclass Mirrors Wrong Schema

[engine/memory/models.py:77-93](../../backend/engine/memory/models.py#L77-L93) — The domain dataclass matches the incorrect retrieval log implementation rather than the specification. Fields like `retrieval_score`, `retrieval_count`, `retrieved_tiers`, `retrieved_types` don't exist in the spec. The spec's fields (`l3_retrieved_all`, `l2_retrieved_all`, `l3_injected`, `l2_injected`, `l1_context`, `total_tokens_used`, `retrieval_stage`) are missing.

**Recommendation:** Align `RetrievalLogEntry` with the specification after fixing B-1.

### N-5: Missing `source_tier` Source Enum Constants

The `Memory.source_tier` column stores one of 4 values: `"conversation"`, `"temporary_upgrade"`, `"user_created"`, `"reflection"`. There is no `SOURCE_TIERS` constant or validation function in `memory_constants.py`. The `test_memory_model.py` test `test_memory_with_source_tracking` hardcodes `"conversation"` but doesn't validate against a constant set.

**Recommendation:** Add `SOURCE_TIERS` constant and `validate_source_tier()` function.

---

## Architecture Review

### ✅ Dependency Direction Clean

```
db/models/
    imports: db/base.py ONLY
    zero imports from: services/, engine/, api/, evaluation/
```

Verified via grep: zero `from db.models` or `from engine.memory` imports in the `evaluation/` package. The HTTP boundary is preserved.

### ✅ Column Type Fixes Applied

`memory_change_log.py` and `session_summary.py` both correctly use `JSON` type for their structured fields. The migration 003 already created these columns as `sa.JSON()`, so the ORM-migration alignment is now correct.

### ✅ Memory and MemoryCandidate Models Correct

The `Memory` model (24 columns) and `MemoryCandidate` model (14 columns) match the architecture specification §2.1–2.3 exactly. No deviations found.

### ✅ Model Registration Complete

`MemoryRetrievalLog` is properly registered in `backend/db/models/__init__.py`.

### ✅ Zero Scope Creep

PR-1 contains ONLY model-layer code:
- No retrieval logic (keyword matching, scoring, ranking)
- No API endpoints (FastAPI routes, HTTP handlers)
- No LLM integration (provider calls, prompt templates)
- No frontend code
- No changes to engine/memory/ stubs (retriever, extractor, evaluator, summarizer, agent)

### ✅ 9 Canonical Types Verified

The `MemoryType` enum (despite B-3 concerns about enum usage) correctly enumerates all 9 canonical types: identity, value, situation, concern, goal, event, relationship, pattern, growth. The test `test_memory_type_values` confirms the set matches.

### ✅ 59 Tests Pass

All 59 collected tests pass (0 failures, 0 errors). Test execution time: 0.45s. The test infrastructure (in-memory SQLite, async fixtures) is working correctly.

---

## Test Review

### Test Quality Assessment

| File | Tests | Quality | Notes |
|------|-------|---------|-------|
| `test_memory_model.py` | 10 | Good | Tests cover required fields, defaults, FK constraints, status transitions, source tracking, quality scores, user approval. Missing: soft delete, version chain, range boundaries, all 9 types. |
| `test_memory_candidate_model.py` | 7 | Good | Covers creation, status transitions, approved memory link, defaults. Tests `auto_stored` and `rejected` paths. |
| `test_memory_change_log.py` | 4 | Good | JSON round-trip verified. Tests `status_changed`, `updated`, `importance_changed`, `user_edited` change types. |
| `test_session_summary_model.py` | 4 | Good | JSON array round-trip verified. Tests minimal creation, `used_in_session_id` tracking. Properly verifies `isinstance(list)`. |
| `test_memory_retrieval_log.py` | 4 | Good (but will be rewritten) | Current tests are well-structured. Will need complete rewrite after B-1 schema fix. |
| `test_memory_constants.py` | 14 | Good | Both positive and negative validation tested. Enum value sets verified. Will need update per B-3. |

### Test Pattern Compliance

Tests follow the same pattern as other `test_db/` tests:
- `uuid.uuid4()` for IDs ✅
- `pytest.mark.asyncio` ✅
- In-memory SQLite via `db_session` fixture ✅
- `sqlalchemy.select` for queries ✅
- Manual `db_session.add()` + `await db_session.commit()` ✅

### Missing Test File

`backend/tests/test_db/test_memory_state_machines.py` — file does not exist. The specification requires 10 tests validating memory and candidate state transitions.

---

## DM-6 Impact Assessment

### ✅ Zero Impact

Verified via grep: the `evaluation/` package has zero imports from `db.models`, `engine.memory`, or `services.memory`. The evaluation pipeline communicates with the memory system exclusively through HTTP endpoints (`/api/v1/eval/memory/seed`, `/api/v1/eval/memory/summary` per DM-6 ADR-DM6-4).

PR-1 changes only the data model layer. No API endpoints are created, modified, or removed. The HTTP boundary is preserved.

### DM-6 Frozen Constraints Verified

| Constraint | Status |
|-----------|--------|
| Zero M1-M5 algorithm changes | ✅ Not touched |
| Zero M2 infrastructure changes | ✅ Not touched |
| HTTP boundary preserved | ✅ Zero evaluation→backend imports |
| No pipeline redesign | ✅ Not touched |
| `eval-user-*` prefix | ✅ Not affected |
| Content hash stable | ✅ Not affected |

---

## Summary

### Blocking (3 issues — must fix)

| # | Issue | File(s) Affected |
|---|-------|-----------------|
| B-1 | `memory_retrieval_log` schema violates §5.5 — wrong columns, missing before/after budget tracking, missing per-tier separation | `memory_retrieval_log.py`, `004_retrieval_log.py`, `engine/memory/models.py`, `test_memory_retrieval_log.py` |
| B-2 | `LifecycleState` enum violates C1 — unauthorized addition to frozen type system | `memory_constants.py`, `test_memory_constants.py` |
| B-3 | `StrEnum` + `auto()` violates §5 — specs says plain string constants only | `memory_constants.py`, `test_memory_constants.py` |

### Non-blocking (5 observations — fix before PR-2)

| # | Issue |
|---|-------|
| N-1 | State machine validation functions missing (`is_valid_memory_status_transition`, `is_valid_candidate_transition`) |
| N-2 | Missing frozen enumerations: `SOURCE_TIERS`, `CHANGE_TYPES`, `RETRIEVAL_STAGES` |
| N-3 | Test coverage: 43 tests vs. ≥59 required. Missing `test_memory_state_machines.py` entirely. |
| N-4 | `RetrievalLogEntry` dataclass mirrors wrong schema (cascading from B-1) |
| N-5 | No `SOURCE_TIERS` constant or validation for `memory.source_tier` field |

### What Is Correct (preserve in fix)

- `Memory` model: 24 columns, all correct
- `MemoryCandidate` model: 14 columns, all correct
- `MemoryChangeLog` model: JSON types fixed, 8 columns correct
- `SessionSummary` model: JSON types fixed, 12 columns correct
- `db/models/__init__.py`: Registration complete
- Test infrastructure: conftest, async patterns, all 59 tests pass
- Dependency direction: clean (models → Base only)
- DM-6: zero impact, HTTP boundary preserved
- Scope: no business logic, no API, no LLM, no frontend

---

## Final Sign-off

**PR-1 is BLOCKED.**

The three blocking issues (B-1: wrong retrieval log schema, B-2: unauthorized LifecycleState addition, B-3: StrEnum+auto() violation) must be resolved before merge. B-1 is the most impactful — the entire retrieval log design needs to be replaced to match §5.5.

The five non-blocking observations should be addressed before PR-2 begins, since N-1 (state machine validation) is a prerequisite for MemoryService and N-3 (test coverage) is an acceptance criterion for PR-1 itself.

Estimated rework: **2–3 hours** (schema redesign + test rewrite). After fixes, re-run the full `tests/test_db/` suite and submit for re-review.

---

**— CTO / Design Authority**
**Project Hope · Sprint 5.2**
