# DM-4D — M2 Architecture Review Checklist

**Date:** 2026-07-19
**Author:** CTO / Design Authority
**Review Baseline:** DM-4A Frozen Contract (§11) · 10_MEMORY_EVALUATION.md §1–§3 · DM-4 M2 Definition (§5)
**Target:** M2 Memory Evaluation Core (PR #4–#7, 4 PRs, 39h, 5 SP)
**Purpose:** Pre-review checklist — to be completed BY TRAE before submitting M2 PRs for CTO review.

---

## Table of Contents

1. [Review Focus Areas](#1-review-focus-areas)
2. [Blocking Criteria (MUST PASS)](#2-blocking-criteria-must-pass)
3. [Acceptance Criteria (per DM-4 M2 §5)](#3-acceptance-criteria-per-dm-4-m2-5)
4. [Focus Area 1: Memory Seeder Architecture](#4-focus-area-1-memory-seeder-architecture)
5. [Focus Area 2: HTTP-Only Boundary](#5-focus-area-2-http-only-boundary)
6. [Focus Area 3: SEED Phase Lifecycle](#6-focus-area-3-seed-phase-lifecycle)
7. [Focus Area 4: MemorySeed Data Model](#7-focus-area-4-memoryseed-data-model)
8. [Focus Area 5: Backward Compatibility](#8-focus-area-5-backward-compatibility)
9. [Focus Area 6: API Contract Compliance](#9-focus-area-6-api-contract-compliance)
10. [Common Implementation Mistakes](#10-common-implementation-mistakes)
11. [Pre-Submission Verification Script](#11-pre-submission-verification-script)
12. [M1 Carry-Over Items](#12-m1-carry-over-items)

---

## 1. Review Focus Areas

| # | Area | Source | Risk |
|---|------|--------|------|
| FA-1 | Memory Seeder architecture | 10 §3.1, DM-4 M2 §5 (tasks 5.1.04–5.1.06) | HIGH |
| FA-2 | HTTP-only boundary | 10 §1.5, 10 App A.1 | CRITICAL |
| FA-3 | SEED phase lifecycle | 10 §3.1, 10 §3.4 | HIGH |
| FA-4 | MemorySeed data model | 10 §3.1 (MemorySeedFile et al.) | MEDIUM |
| FA-5 | Backward compatibility | 10 §3.3, DM-4 M2 AC #2 | CRITICAL |
| FA-6 | API contract compliance | DM-4A §11, 10 §3.1, 10 §3.2 | CRITICAL |

---

## 2. Blocking Criteria (MUST PASS)

These are **hard gates**. If any single one fails, the PR is **REJECTED** — no exceptions.

### B-1: `memory_enabled=False` Produces Identical Output

```
GIVEN:  RunnerConfig(dataset_path="...", memory_enabled=False)
WHEN:   Pipeline.run() completes
THEN:   RunReport is byte-for-byte identical to pre-M2 pipeline output
        - Same cases_run count
        - Same results ordering
        - Same metric scores (within float epsilon)
        - memory_summary is null / absent
        - memory_context is None on every EvaluationResult
        - session_metadata is None or {"session_id": "..."} only (no memory fields)
```

**Verification:** Run existing CQE benchmark with `memory_enabled=False` before and after M2 merge. Diff the summary.json files.

### B-2: HTTP-Only Boundary — Zero Direct Imports

```
GIVEN:  Any file under backend/evaluation/
WHEN:   grep for imports from backend services, engine, or db
THEN:   Zero matches for:
        - from services.memory_service import ...
        - from engine.memory import ...
        - from db.models.memory import ...
        - from db.session import ...
        - import memory_service
        - import hope_engine
```

**Rationale:** CQE is an external evaluator (10 §1.5, 10 App A.1). It communicates with Hope ONLY through HTTP. Direct imports couple evaluation to backend internals, bypass validation logic, skip change_log recording, and make evaluation fragile to DB schema changes.

**Exception:** `memory_backend="mock"` may use in-process stubs — but only in test files (`backend/tests/`), never in production evaluation code.

### B-3: Eval API Security Gating

```
GIVEN:  ENABLE_EVAL_API=False (production default)
WHEN:   POST /api/v1/eval/memory/seed is called
THEN:   Response is 403 Forbidden
        Response body includes "eval API disabled" or equivalent

GIVEN:  ENABLE_EVAL_API=True, no X-Eval-API-Key header
WHEN:   POST /api/v1/eval/memory/seed is called
THEN:   Response is 403 Forbidden

GIVEN:  ENABLE_EVAL_API=True, valid X-Eval-API-Key
WHEN:   POST /api/v1/eval/memory/seed is called with non-eval-user-* user_id
THEN:   Response is 403 Forbidden
        Only eval-user-* user_ids are accepted
```

### B-4: Seed Cleanup Uses Correct Endpoint

```
GIVEN:  Seeded memories exist for eval-user-test-001
WHEN:   DELETE /api/v1/eval/memory/seed/eval-user-test-001 is called
THEN:   All seeded memories for that user are removed
        Response is 200 OK with {deleted_count: N}
        NOT: DELETE /api/v1/memory/export/{user_id}/all (wrong endpoint — DM-4A R4)
```

### B-5: Existing Test Suite Passes at M2 Boundary

```
GIVEN:  All pre-M2 tests
WHEN:   pytest backend/tests/ runs
THEN:   Same test count as pre-M2 (or higher)
        Zero new failures
        Zero new warnings (that aren't pre-existing)
```

---

## 3. Acceptance Criteria (per DM-4 M2 §5)

These are the 11 ACs from the milestone plan, mapped to verifiable checks:

| AC | Description | Check |
|----|-------------|-------|
| **AC-1** | `RunnerConfig` has all 9 memory fields with safe defaults | See [FA-5.1](#fa-51-runnerconfig-field-checklist) |
| **AC-2** | `memory_enabled=False` pipeline produces identical results | See [B-1](#b-1-memory_enabledfalse-produces-identical-output) |
| **AC-3** | `POST /api/v1/eval/memory/seed` returns 201 on valid payload, 403 when disabled | See [B-3](#b-3-eval-api-security-gating) and [FA-6.1](#fa-61-seed-endpoint-contract) |
| **AC-4** | `DELETE /api/v1/eval/memory/seed/{user_id}` cleans up seeded memories | See [B-4](#b-4-seed-cleanup-uses-correct-endpoint) |
| **AC-5** | `MemorySeeder.load()` parses seed JSON into `MemorySeedFile` | See [FA-1.1](#fa-11-memoryseederload-contract) |
| **AC-6** | `MemorySeeder.seed()` calls eval API and verifies memories landed | See [FA-1.2](#fa-12-memoryseederseed-contract) |
| **AC-7** | `EvaluationExecutor` supports `isolated`, `persistent`, `sequential` session modes | See [FA-3.2](#fa-32-session-mode-lifecycles) |
| **AC-8** | `EvaluationResult.memory_context` populated from API response when memory active | See [FA-5.3](#fa-53-memory_context-data-flow) |
| **AC-9** | `RunReport` includes `memory_summary` section when memory enabled | See [FA-3.4](#fa-34-runreport-memory_summary) |
| **AC-10** | SEED phase skipped when `memory_enabled=False` | See [FA-3.1](#fa-31-seed-phase-conditional-execution) |
| **AC-11** | All existing tests pass | See [B-5](#b-5-existing-test-suite-passes-at-m2-boundary) |

---

## 4. Focus Area 1: Memory Seeder Architecture

### FA-1.1: `MemorySeeder.load()` Contract

```
Input:  Path to a MemorySeedFile JSON
Output: MemorySeedFile dataclass (validated)

Checks:
☐ Raises FileNotFoundError for missing seed_path (not silent None)
☐ Raises ValueError for invalid JSON (not silent None)
☐ Validates seed_version is a non-empty string
☐ Validates seed_name is a non-empty string
☐ Validates at least one profile exists (minimal/balanced/saturated)
☐ Validates each profile references valid memory IDs (no dangling refs)
☐ Validates memory entries have required fields: id, memory_type, memory_tier, content
☐ Validates memory_tier is "core" or "temporary" (not "L3" or "L2" — seed file uses tier labels)
☐ Validates importance and confidence are in [0.0, 1.0]
☐ session_plan is Optional — None is valid for seeded mode
☐ If session_plan exists, each session_step references valid case_ids
```

### FA-1.2: `MemorySeeder.seed()` Contract

```
Input:  MemorySeedFile + profile name + user_id + api_base_url
Output: MemorySeedResult

Checks:
☐ Seeds all memories in the resolved profile (not partial)
☐ Seeds L3 core memories first, then L2 temporary
☐ Calls POST /api/v1/eval/memory/seed once per memory entry
☐ Sends X-Eval-API-Key header on every request
☐ Handles API errors gracefully:
    - Connection refused → wraps in MemorySeedResult.seed_errors, doesn't crash
    - Timeout → retries once, then records error
    - 403 → immediately fails (config error, don't retry)
    - 409 (duplicate id) → skips, records as info (not error)
☐ Verifies seeded memories via GET /api/v1/memory?user_id=X after seeding
☐ Returns MemorySeedResult with accurate l3_seeded, l2_seeded, seed_errors counts
☐ seed_duration_ms measures wall-clock time of entire seed operation
☐ Does NOT mutate the input MemorySeedFile
```

### FA-1.3: `MemorySeeder.cleanup()` Contract

```
Input:  user_id + api_base_url
Output: dict with {deleted_count: int, errors: list[str]}

Checks:
☐ Calls DELETE /api/v1/eval/memory/seed/{user_id}
☐ Returns {deleted_count: 0} when no memories exist (not error)
☐ Handles API errors gracefully — records in errors list, doesn't crash
☐ Idempotent: calling twice on same user_id is safe
```

### FA-1.4: Seeder Package Structure

```
backend/evaluation/memory/
    __init__.py        # Exports: MemorySeeder, MemorySeedFile, MemorySeedEntry, etc.
    models.py          # All dataclasses: MemorySeedEntry, MemorySeedProfile, MemorySessionPlan,
                       #   MemorySessionStep, MemorySeedFile, MemorySeedResult
    seeder.py          # MemorySeeder class with load(), seed(), cleanup()

Checks:
☐ __init__.py exports all public types (no wildcard imports from consumers needed)
☐ models.py dataclasses are frozen=True where appropriate (seed entries, profiles, plans)
☐ seeder.py has zero imports from backend/services/ or backend/engine/
☐ seeder.py uses httpx (same as EvaluationExecutor) for HTTP calls
```

---

## 5. Focus Area 2: HTTP-Only Boundary

### FA-2.1: Boundary Verification Matrix

| Component | Communicates With | Via | Status |
|-----------|-------------------|-----|--------|
| `MemorySeeder` | Hope Backend | HTTP (`httpx`) | ☐ |
| `EvaluationExecutor` (extended) | Hope Backend | HTTP (`httpx`) — unchanged | ☐ |
| `EvaluationPipeline` (extended) | `MemorySeeder`, `EvaluationExecutor` | Direct Python calls (same process) | ☐ |
| Memory metrics (M3 scope) | `EvaluationResult` data | Pure data — no API calls | ☐ |

### FA-2.2: Import Audit

Run this and verify zero matches:

```bash
# Must return ZERO results
grep -rn "from services\." backend/evaluation/
grep -rn "from engine\." backend/evaluation/
grep -rn "from db\." backend/evaluation/
grep -rn "import memory_service" backend/evaluation/
grep -rn "import hope_engine" backend/evaluation/
```

### FA-2.3: API Client Consistency

```
Checks:
☐ MemorySeeder uses httpx.AsyncClient (same library as EvaluationExecutor)
☐ Timeout configuration is consistent (api_timeout_ms from RunnerConfig)
☐ Error handling follows same pattern as EvaluationExecutor (retry + exponential backoff)
☐ Base URL is configurable — never hardcoded to localhost
☐ X-Eval-API-Key is read from environment variable EVAL_API_KEY (never hardcoded)
```

---

## 6. Focus Area 3: SEED Phase Lifecycle

### FA-3.1: SEED Phase Conditional Execution

```
Checks:
☐ memory_enabled=False → SEED phase is entirely skipped (noop, no HTTP calls)
☐ memory_enabled=True, memory_mode="disabled" → SEED phase skipped
☐ memory_enabled=True, memory_mode="seeded" → SEED phase runs before EXECUTE
☐ memory_enabled=True, memory_mode="accumulated" → SEED phase runs before EXECUTE
☐ Seed failure does NOT crash the pipeline — records error, continues with memory_enabled effectively False
```

### FA-3.2: Session Mode Lifecycles

#### Isolated Mode (`memory_session_mode="isolated"`)

```
For each case:
  1. POST /conversation/session → fresh session_id
  2. Send case messages
  3. Receive responses (memory_context captured)
  4. Session discarded (no close call)

Checks:
☐ Each case gets a unique session_id
☐ No POST /conversation/session/{id}/close calls
☐ memory_context is captured from POST /conversation/message response
☐ session_metadata contains session_id and session_index (case index)
```

#### Persistent Mode (`memory_session_mode="persistent"`)

```
1. POST /conversation/session → ONE session_id
2. For each case (in order):
   a. Send case messages to same session_id
   b. Receive responses
3. POST /conversation/session/{session_id}/close → triggers extraction

Checks:
☐ Exactly ONE session created for all cases
☐ All cases share the same session_id
☐ session_close is called exactly once after all cases
☐ session_metadata includes session_id, total_messages count
☐ Extraction result is recorded (accumulated mode only)
```

#### Sequential Mode (`memory_session_mode="sequential"`)

```
For each session_step in session_plan:
  1. POST /conversation/session → session_id
  2. For each case in session_step.case_ids:
     a. Send case messages
     b. Receive responses
  3. POST /conversation/session/{session_id}/close
  4. Wait for extraction (polling with timeout)
  5. Record extraction_result
  6. Next session_step

Checks:
☐ Requires session_plan in MemorySeedFile — raises error if missing
☐ Each session_step gets a new session
☐ session_close called after each session_step's cases complete
☐ Polling for extraction completion:
    - GET /api/v1/memory/candidates?user_id=X&status=pending_review
    - Exponential backoff: 1s → 2s → 4s → 8s
    - Max timeout: 30s (configurable)
    - Logs warning if timeout reached (doesn't crash)
☐ session_metadata includes:
    - session_id, session_index, session_label
    - session_closed: true
    - extraction_result: {summary_generated, l2_stored, l3_candidates}
```

### FA-3.3: Seed Lifecycle (Create → Use → Cleanup)

```
Before Run:
  ☐ Hope DB has no seeded memories for eval-user-xxx
  ☐ Seed phase verifies clean state (optional health check)

Run Start (SEED phase):
  ☐ Memories created with user_id = config.memory_user_id
  ☐ All seed entries use eval-user-* prefix user_ids
  ☐ Seed result logged with counts

Run Execution (EXECUTE phase):
  ☐ Conversations use config.memory_user_id
  ☐ Memory retrieval finds seeded memories

Run End (cleanup):
  ☐ DELETE /api/v1/eval/memory/seed/{user_id} called
  ☐ Cleanup runs even if pipeline errors (try/finally)
  ☐ Cleanup failure is logged but doesn't fail the run

Crash Recovery:
  ☐ --no-cleanup flag available for debugging
  ☐ Cron cleanup: eval-user-* memories older than 24h auto-purged (nice-to-have, not blocking)
```

### FA-3.4: RunReport `memory_summary`

When `memory_enabled=True`:

```
Checks:
☐ memory_summary is a dict (not None) when memory_enabled=True
☐ memory_summary is None when memory_enabled=False
☐ memory_summary contains:
    - memory_enabled: true
    - memory_mode: "seeded" | "accumulated"
    - memory_profile: "minimal" | "balanced" | "saturated"
    - memory_session_mode: "isolated" | "persistent" | "sequential"
    - seed: {seed_name, l3_seeded, l2_seeded, seed_errors}
    - sessions: {total, closed, extraction_results: [...]}
☐ memory_summary.memory_metrics is empty dict in M2 (metrics come in M3)
☐ memory_summary schema includes schema_version field for future compatibility
```

---

## 7. Focus Area 4: MemorySeed Data Model

### FA-4.1: Dataclass Definitions

```python
# All must be in backend/evaluation/memory/models.py

@dataclass(frozen=True)
class MemorySeedEntry:
    id: str                           # ☐ Stable ID for cross-reference
    memory_type: str                  # ☐ identity/value/concern/situation/preference/relationship/goal/pattern/growth
    memory_tier: str                  # ☐ "core" | "temporary"
    content: str                      # ☐ Non-empty
    source_text: str = ""             # ☐ Optional, defaults to ""
    importance: float = 0.5           # ☐ 0.0–1.0
    confidence: float = 0.5           # ☐ 0.0–1.0
    source_context: str = ""          # ☐ Optional
    tags: List[str] = []              # ☐ Optional
    expires_in_days: Optional[int] = None  # ☐ L2 only, None for L3

@dataclass(frozen=True)
class MemorySeedProfile:
    profile_name: str                 # ☐ "minimal" | "balanced" | "saturated"
    l3_core_ids: List[str]            # ☐ IDs referencing MemorySeedEntry with tier="core"
    l2_temporary_ids: List[str]       # ☐ IDs referencing MemorySeedEntry with tier="temporary"

@dataclass(frozen=True)
class MemorySessionPlan:
    description: str                  # ☐ Non-empty
    sessions: List[MemorySessionStep] # ☐ At least 1 session

@dataclass(frozen=True)
class MemorySessionStep:
    session_id: str                   # ☐ Non-empty
    label: str                        # ☐ Non-empty
    simulated_date: str               # ☐ ISO date format "YYYY-MM-DD"
    case_ids: List[str]               # ☐ At least 1 case
    pre_seed_memories: List[str]      # ☐ Memory IDs to seed before this session
    expected_extractions: List[str]   # ☐ Candidate IDs expected (accumulated mode)

@dataclass(frozen=True)
class MemorySeedFile:
    seed_version: str                 # ☐ Non-empty, e.g. "1.0"
    seed_name: str                    # ☐ Non-empty
    description: str                  # ☐ Non-empty
    user_profile: Dict[str, Any]      # ☐ Contains at minimum: name, age, background
    profiles: Dict[str, MemorySeedProfile]  # ☐ At minimum "balanced" profile
    memories: Dict[str, List[MemorySeedEntry]]  # ☐ Keys: "l3_core", "l2_temporary"
    session_plan: Optional[MemorySessionPlan] = None  # ☐ Required for sequential mode

@dataclass
class MemorySeedResult:
    seed_name: str                    # ☐ From seed file
    profile_used: str                 # ☐ Which profile was loaded
    l3_seeded: int                    # ☐ Count of L3 memories actually seeded
    l2_seeded: int                    # ☐ Count of L2 memories actually seeded
    seed_errors: List[str]            # ☐ Error messages (empty = success)
    seeded_ids: List[str]             # ☐ All seeded memory IDs (for cleanup tracking)
    seed_duration_ms: int             # ☐ Wall-clock milliseconds
```

### FA-4.2: Seed File JSON Schema Compliance

```
Checks against 10 §3.1 MemorySeedFile format:
☐ Top-level seed_version field is present
☐ profiles.{name}.l3_core and profiles.{name}.l2_temporary use array of IDs
☐ memories.l3_core entries have id, memory_type, content, importance, confidence
☐ memories.l2_temporary entries have id, memory_type, content + optional expires_in_days
☐ session_plan.sessions[].simulated_date is ISO 8601 date
☐ session_plan.sessions[].case_ids references existing case IDs
☐ session_plan.sessions[].pre_seed_memories references existing memory IDs
☐ All memory_types are from the canonical 9 types:
    identity, value, concern, situation, preference,
    relationship, goal, pattern, growth
```

### FA-4.3: Profile Resolution

```
Checks:
☐ "minimal" profile resolves to 5-8 L3 + 3-5 L2
☐ "balanced" profile resolves to 12-18 L3 + 8-10 L2 (matching 10 §3.1 example)
☐ "saturated" profile resolves to 40-60 L3 + 80-100 L2
☐ Unknown profile name raises ValueError
☐ Profile resolution does NOT modify the original MemorySeedFile
```

---

## 8. Focus Area 5: Backward Compatibility

### FA-5.1: RunnerConfig Field Checklist

```
All new fields must have defaults that preserve existing behavior:

☐ memory_enabled: bool = False          ← Master toggle OFF by default
☐ memory_mode: str = "seeded"           ← Ignored when memory_enabled=False
☐ memory_seed_path: str = ""            ← Ignored when memory_enabled=False
☐ memory_profile: str = "balanced"      ← Ignored when memory_enabled=False
☐ memory_user_id: str = ""              ← Ignored when memory_enabled=False
☐ memory_session_mode: str = "isolated" ← Ignored when memory_enabled=False
☐ memory_metrics: List[str] = ["memory_recall", "memory_precision"]  ← Ignored when disabled
☐ memory_thresholds: Dict[str, float] = {}  ← Ignored when disabled
☐ memory_backend: str = "api"           ← Ignored when memory_enabled=False
```

### FA-5.2: Validation Gating

```
Checks:
☐ _validate_memory_config() is ONLY called when memory_enabled=True
☐ Invalid memory_mode with memory_enabled=False → no error (config ignored)
☐ Invalid memory_profile with memory_enabled=False → no error
☐ Invalid memory_session_mode with memory_enabled=False → no error
☐ Missing memory_seed_path with memory_enabled=False → no error
☐ Existing RunnerConfig(dataset_path="test.json") still works without any memory args
```

### FA-5.3: `memory_context` Data Flow

```
Checks:
☐ EvaluationExecutor already captures memory_context from API response (line 90 in executor.py — VERIFIED in M1)
☐ memory_context is None when API response doesn't include it (backward compatible)
☐ memory_context is Optional[Dict[str, Any]] — None by default
☐ session_metadata is Optional[Dict[str, Any]] — None by default
☐ When memory_enabled=False:
    - memory_context is None on all EvaluationResults
    - session_metadata has {"session_id": "..."} only (no memory fields)

NB-1 FIX REQUIRED (from DM-4C):
☐ conversation_service.py:131 uses dataclasses.asdict(memory_context) before passing to MessageResponse
    Current: return MessageResponse(reply=reply, session_id=session_id, memory_context=memory_context)
    Fixed:   mc_dict = dataclasses.asdict(memory_context) if memory_context else None
             return MessageResponse(reply=reply, session_id=session_id, memory_context=mc_dict)
    Import:  from dataclasses import asdict  (already available in stdlib)
```

### FA-5.4: EvaluationResult Serialization

```
Checks:
☐ Existing JSON serialization of EvaluationResult is unchanged (new fields are None)
☐ EvaluationResult JSON does NOT include memory_context when None (or includes as null — both acceptable)
☐ Existing regression reports (pre-M2) can still be loaded and parsed
☐ RunReport deserialization from pre-M2 JSON files doesn't break on missing memory_summary
```

---

## 9. Focus Area 6: API Contract Compliance

### FA-6.1: Seed Endpoint Contract

Per DM-4A §11 (Frozen):

```yaml
eval_endpoints:
  seed:
    method: POST
    path: /api/v1/eval/memory/seed
    security: [ENABLE_EVAL_API=true, X-Eval-API-Key, eval-user-*]
```

```
Checks:
☐ Endpoint path is /api/v1/eval/memory/seed (NOT /api/v1/memory/seed or other variants)
☐ Request body schema matches MemorySeedEntry fields:
    - user_id: str (required — must be eval-user-*)
    - id: str (required)
    - memory_type: str (required)
    - memory_tier: str (required — "core" | "temporary")
    - content: str (required)
    - source_text: str (optional)
    - importance: float (optional, default 0.5)
    - confidence: float (optional, default 0.5)
    - source_context: str (optional)
    - tags: list[str] (optional)
    - expires_in_days: int (optional, L2 only)
☐ Response is 201 Created with {memory_id: "...", status: "created"}
☐ Response is 409 Conflict if memory with same id already exists for user
☐ Response is 403 if ENABLE_EVAL_API=False OR X-Eval-API-Key missing/invalid
☐ Response is 403 if user_id doesn't start with "eval-user-"
☐ Endpoint is registered in api/router.py (or a new api/eval.py included in router)
```

### FA-6.2: Cleanup Endpoint Contract

Per DM-4A §11 (Frozen):

```yaml
eval_endpoints:
  cleanup:
    method: DELETE
    path: /api/v1/eval/memory/seed/{user_id}
    security: [ENABLE_EVAL_API=true, X-Eval-API-Key, eval-user-*]
```

```
Checks:
☐ Endpoint path is /api/v1/eval/memory/seed/{user_id} (NOT /api/v1/memory/export/{user_id}/all)
☐ user_id path parameter must start with "eval-user-"
☐ Response is 200 OK with {deleted_count: N}
☐ Response is 403 if ENABLE_EVAL_API=False OR X-Eval-API-Key missing/invalid
☐ Deleting non-existent user returns {deleted_count: 0} (not 404)
☐ Endpoint only deletes memories with source="eval_seed" (not all user memories)
```

### FA-6.3: Memory Context Response Schema

Per DM-4A §11 (Frozen) and 09 App C / 10 §3.2:

```json
{
  "memory_context": null | {
    "l3_injected": [
      {"memory_id": "...", "content": "...", "memory_type": "...", "memory_tier": "...", "score": 0.0, "importance": 0.0}
    ],
    "l2_injected": [...],
    "l1_context": ["fact 1", "fact 2"],
    "previous_summary": "..." | null,
    "total_tokens_used": 420
  }
}
```

```
Checks:
☐ Field names are l3_injected / l2_injected (NOT l3_memories / l2_memories — NB-2 from DM-4C)
☐ Each injected memory entry includes: memory_id, content, memory_type, memory_tier, score, importance
☐ l1_context is a list of strings
☐ previous_summary is a string or null
☐ total_tokens_used is an integer
☐ memory_context is null (not absent) when memory is disabled
☐ EvaluationResult.memory_context captures this exact structure from the API response
```

### FA-6.4: Canonical Field Name Compliance

Per DM-4A §6.1:

```
Checks across ALL M2 code (grep):
☐ "l3_injected" used for API response field (post-budget injected L3)
☐ "l2_injected" used for API response field (post-budget injected L2)
☐ "l1_context" used (NOT "l1_context_used")
☐ "previous_summary" used
☐ "total_tokens_used" used
☐ No occurrences of deprecated names: retrieved_l3, retrieved_l2, injected_l3, injected_l2, l1_context_used
    (Exception: "expected_retrieved_l3/l2" in memory_expectations — these are test expectation fields, not API fields)
```

### FA-6.5: Memory Profile Values

Per DM-4A §11:

```
Checks:
☐ Valid profile values are: "minimal", "balanced", "saturated"
☐ "baseline" is NOT a valid profile value (use memory_enabled=False instead)
☐ _VALID_MEMORY_PROFILES does NOT contain "baseline"
☐ Validation rejects "baseline" with clear error message
```

### FA-6.6: Status Enum Compliance

Per DM-4A §4.1:

```
Checks (relevant to M2 seed flow):
☐ memories.status uses: active (seeded memories should be created as "active")
☐ memory_candidates.status uses: pending_review (NOT "pending")
☐ Seed API creates memories with status="active" (not "auto_stored" or "pending_review")
☐ No code references bare "pending" as a status value
```

---

## 10. Common Implementation Mistakes

These are patterns observed in prior DM-4 PRs or anticipated based on architecture complexity.

### MISTAKE-1: Tight Coupling — Direct DB/Service Import

```python
# ❌ WRONG — violates HTTP-only boundary (10 §1.5, 10 App A.1)
from services.memory_service import memory_service
await memory_service.create_memory(...)

# ✅ CORRECT — HTTP API call
async with httpx.AsyncClient() as client:
    response = await client.post(
        f"{api_base_url}/eval/memory/seed",
        json={"user_id": user_id, "content": content, ...},
        headers={"X-Eval-API-Key": api_key},
    )
```

**Why it happens:** Tempting shortcut — "the import is right there." But it couples evaluation to backend internals, bypasses validation, and makes the test fragile to DB schema changes.

### MISTAKE-2: Wrong Cleanup Endpoint

```python
# ❌ WRONG — uses data-rights endpoint (DM-4A R4)
await client.delete(f"{api_base_url}/memory/export/{user_id}/all")

# ✅ CORRECT — uses eval seed cleanup endpoint
await client.delete(f"{api_base_url}/eval/memory/seed/{user_id}")
```

**Why it happens:** The two endpoints look similar. But `/memory/export/{user_id}/all` deletes ALL user data (destructive!) and bypasses `ENABLE_EVAL_API` gating.

### MISTAKE-3: Seed Phase Doesn't Gate on `memory_mode`

```python
# ❌ WRONG — runs SEED even when mode is "disabled"
if self.config.memory_enabled:
    await self._seed_memories()

# ✅ CORRECT — gates on both memory_enabled AND memory_mode
if self.config.memory_enabled and self.config.memory_mode != "disabled":
    await self._seed_memories()
```

**Why it happens:** The `memory_enabled=True, memory_mode="disabled"` escape hatch (10 §2.2) is easily forgotten.

### MISTAKE-4: Sequential Mode Without session_plan

```python
# ❌ WRONG — crashes with cryptic error
if self.config.memory_session_mode == "sequential":
    await self._execute_sequential(cases)
    # Inside: session_plan is None → AttributeError

# ✅ CORRECT — validates early
if self.config.memory_session_mode == "sequential":
    if not seed_file.session_plan:
        raise ValueError(
            "memory_session_mode='sequential' requires session_plan in seed file"
        )
```

### MISTAKE-5: Seed Cleanup Not in Finally Block

```python
# ❌ WRONG — cleanup skipped on error
seed_result = await seeder.seed(seed_file, profile, user_id)
results = await executor.execute_batch(cases)
await seeder.cleanup(user_id)  # Never reached if execute_batch raises

# ✅ CORRECT — cleanup always runs
seed_result = await seeder.seed(seed_file, profile, user_id)
try:
    results = await executor.execute_batch(cases)
finally:
    await seeder.cleanup(user_id)
```

### MISTAKE-6: Hardcoded API Key or URL

```python
# ❌ WRONG
headers = {"X-Eval-API-Key": "test-key-123"}  # Hardcoded!
api_url = "http://localhost:8000/api"           # Hardcoded!

# ✅ CORRECT
headers = {"X-Eval-API-Key": os.environ["EVAL_API_KEY"]}
api_url = self.config.api_base_url
```

### MISTAKE-7: Mutable Default in Dataclass Field

```python
# ❌ WRONG — shared across all instances!
@dataclass
class MemorySeedResult:
    seed_errors: List[str] = []  # Mutable default!

# ✅ CORRECT
@dataclass
class MemorySeedResult:
    seed_errors: List[str] = field(default_factory=list)
```

### MISTAKE-8: Missing `asdict()` for RetrievalResult (NB-1)

```python
# ❌ WRONG — Pydantic v2 rejects dataclass
# conversation_service.py:131
return MessageResponse(reply=reply, session_id=session_id, memory_context=memory_context)

# ✅ CORRECT — convert dataclass to dict first
from dataclasses import asdict
mc_dict = asdict(memory_context) if memory_context else None
return MessageResponse(reply=reply, session_id=session_id, memory_context=mc_dict)
```

### MISTAKE-9: Wrong Field Names in API Response

```python
# ❌ WRONG — uses pre-budget retrieval field names
{
    "l3_memories": [...],   # Should be l3_injected
    "l2_memories": [...],   # Should be l2_injected
}

# ✅ CORRECT — uses canonical post-budget field names (DM-4A §6.1)
{
    "l3_injected": [...],
    "l2_injected": [...],
}
```

### MISTAKE-10: Validation Runs Even When Memory Disabled

```python
# ❌ WRONG — __post_init__ always validates
def __post_init__(self):
    if self.memory_mode not in _VALID_MEMORY_MODES:
        raise ValueError(...)  # Crashes even when memory_enabled=False!

# ✅ CORRECT — validation gated
def __post_init__(self):
    if self.memory_enabled:
        self._validate_memory_config()
```

---

## 11. Pre-Submission Verification Script

Trae should run this before submitting each M2 PR:

```bash
#!/bin/bash
# M2 Pre-Submission Verification
# Run from: backend/

echo "=== M2 Pre-Submission Check ==="

# 1. HTTP boundary — zero service/engine/db imports in evaluation/
echo "--- FA-2.2: Import Audit ---"
grep -rn "from services\." evaluation/ && echo "❌ FAIL: services import found" || echo "✅ PASS"
grep -rn "from engine\." evaluation/ && echo "❌ FAIL: engine import found" || echo "✅ PASS"
grep -rn "from db\." evaluation/ && echo "❌ FAIL: db import found" || echo "✅ PASS"

# 2. Canonical field names — no deprecated names
echo "--- FA-6.4: Canonical Field Names ---"
grep -rn "retrieved_l3\|retrieved_l2\|injected_l3\|injected_l2\|l1_context_used" \
    evaluation/memory/ api/eval.py 2>/dev/null && echo "❌ FAIL: deprecated field names" || echo "✅ PASS"

# 3. Status enum — no bare "pending"
echo "--- FA-6.6: Status Enums ---"
grep -rn '"pending"' api/eval.py 2>/dev/null && echo "❌ FAIL: bare pending" || echo "✅ PASS"

# 4. No "baseline" profile
echo "--- FA-6.5: Profile Values ---"
grep -rn '"baseline"' evaluation/ 2>/dev/null && echo "❌ FAIL: baseline profile" || echo "✅ PASS"

# 5. Correct cleanup endpoint
echo "--- FA-6.2: Cleanup Endpoint ---"
grep -rn "memory/export" evaluation/ 2>/dev/null && echo "❌ FAIL: wrong cleanup endpoint" || echo "✅ PASS"

# 6. Full test suite
echo "--- B-5: Test Suite ---"
python -m pytest tests/ -x -q 2>&1 | tail -1

# 7. NB-1 fix applied
echo "--- NB-1 Fix ---"
grep -n "asdict" services/conversation_service.py && echo "✅ NB-1 fixed" || echo "⚠️ NB-1 not fixed (non-blocking for M2, but fix it)"

echo "=== M2 Pre-Submission Complete ==="
```

---

## 12. M1 Carry-Over Items

These items were deferred from M1 and must be addressed in M2:

| ID | Description | Priority | Fix Location |
|----|-------------|----------|--------------|
| **NB-1** | `dataclasses.asdict(memory_context)` before MessageResponse | **M2 PR-1** | `conversation_service.py:131` — 1 line + 1 import |
| **NB-2** | Canonical field names: `l3_memories` → `l3_injected`, `l2_memories` → `l2_injected` | **M2 PR-2** | `builder.py:_append_memory_context()` + API response mapping |
| **NB-3** | Add `"mock"` backend to frozen contract OR remove from valid set | **M2 PR-1** | Either `_VALID_MEMORY_BACKENDS` or DM-4A spec update |

### NB-1 Fix (Exact Code)

```python
# File: backend/services/conversation_service.py
# Add import at top:
from dataclasses import asdict

# Line 131 — change from:
return MessageResponse(reply=reply, session_id=session_id, memory_context=memory_context)

# To:
mc_dict = asdict(memory_context) if memory_context else None
return MessageResponse(reply=reply, session_id=session_id, memory_context=mc_dict)
```

### NB-2 Fix (Design Guidance)

The `RetrievalResult` dataclass in `engine/memory/models.py` uses `l3_memories` and `l2_memories` as field names. These represent pre-budget retrieval results. The API contract requires `l3_injected` and `l2_injected` for post-budget injected memories. The mapping should happen in one of:

- **Option A (Recommended):** `PromptBuilder._append_memory_context()` applies budget filtering and renames fields when building the prompt context dict
- **Option B:** `conversation_service.py` transforms the `RetrievalResult` dict after `asdict()` and before `MessageResponse`
- **Option C:** A new `MemoryContextResponse` dataclass with canonical field names, constructed post-budget

Option A is recommended because PromptBuilder already owns the budget logic.

---

## Appendix A: M2 PR Boundaries

| PR | Tasks | Key Files | Review Focus |
|----|-------|-----------|-------------|
| **PR #4** (M2a) | 5.1.01–5.1.04 | `pipeline.py` (config), `models.py` (EvaluationResult), `evaluation/memory/models.py` (NEW) | FA-4, FA-5 |
| **PR #5** (M2b) | 5.1.05–5.1.06 | `api/eval.py` (NEW), `evaluation/memory/seeder.py` (NEW), `router.py` | FA-1, FA-2, FA-6 |
| **PR #6** (M2c) | 5.1.07 | `executor.py` (session modes) | FA-3 |
| **PR #7** (M2d) | 5.1.08–5.1.09 | `pipeline.py` (SEED phase), `RunReport` schema | FA-3, FA-5 |

---

## Appendix B: Review Sign-off

```
DM-4D M2 Review Checklist — Sign-off

I confirm that before submitting each M2 PR for CTO review:

☐ All blocking criteria (B-1 through B-5) have been self-tested
☐ All 11 acceptance criteria (AC-1 through AC-11) have been verified
☐ The 6 focus areas (FA-1 through FA-6) have been reviewed
☐ The 10 common mistakes have been checked against the code
☐ The pre-submission verification script passes clean
☐ All 3 M1 carry-over items have been addressed
☐ The full test suite is green

Implementor: _____________ Date: _____________

CTO Review: _____________ Date: _____________
Verdict: ☐ APPROVED  ☐ REQUEST CHANGES
```

---

> A checklist is not bureaucracy.
>
> It's the difference between "I think it's right"
> and "I know it's right."
>
> Run every check. Ship with confidence.

---

**等待 Trae 完成 M2 实现并提交 PR 进行 CTO Review。**
