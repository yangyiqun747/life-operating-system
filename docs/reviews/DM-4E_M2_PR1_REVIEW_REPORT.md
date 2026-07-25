# DM-4E — M2 PR-1 CTO Review Report

**Date:** 2026-07-19
**Reviewer:** CTO / Design Authority
**PR:** M2 PR-1 (M2a + M2b — RunnerConfig extension + MemorySeeder + Eval API)
**Files Reviewed:**
- NEW: `backend/evaluation/memory/__init__.py`
- NEW: `backend/evaluation/memory/models.py`
- NEW: `backend/evaluation/memory/client.py`
- NEW: `backend/evaluation/memory/seeder.py`
- NEW: `backend/tests/test_memory/test_seeder.py`
- MODIFIED: `backend/evaluation/runner/pipeline.py`
- MODIFIED: `backend/api/memory.py`
- MODIFIED: `backend/api/router.py`

**Review Basis:** [DM-4D_M2_REVIEW_CHECKLIST.md](DM-4D_M2_REVIEW_CHECKLIST.md) · [DM-4_MILESTONE_EXECUTION_PLAN.md](../implementation/DM-4_MILESTONE_EXECUTION_PLAN.md) §5 · [10_MEMORY_EVALUATION.md](../architecture/10_MEMORY_EVALUATION.md) §1–§3 · [DM-4A_ARCHITECTURE_LOCK.md](../architecture/DM-4A_ARCHITECTURE_LOCK.md) §11

---

## VERDICT

# ❌ BLOCKED

**3 blocking issues, 4 non-blocking issues, 3 required fixes.**

This PR cannot be merged. The eval API endpoints (`/api/v1/eval/memory/seed`, `/api/v1/eval/memory/seed/{user_id}`) do not exist, security gating is entirely absent, and the `MemoryEvaluationClient` hits the wrong API endpoints. These are contract violations against DM-4A §11.

---

## Blocking Criteria Assessment

### B-1: `memory_enabled=False` Produces Identical Behavior — ✅ PASS

| Check | Result |
|-------|--------|
| `memory_enabled: bool = False` default | ✅ |
| `_seed()` gates on `self.config.memory_enabled` | ✅ |
| `_cleanup_seed_memories()` gates on `self.config.memory_enabled and self._memory_seeder` | ✅ |
| All 9 memory fields have safe defaults | ✅ |
| Validation gated in `__post_init__` via `if self.memory_enabled` | ✅ |
| A/B comparison test run | ⚠️ NOT VERIFIED — need actual benchmark run |

**Note:** The code structure is correct — the gate pattern is properly implemented. However, actual A/B byte-for-byte comparison against pre-M2 output was not performed. Run `pytest backend/tests/` with `memory_enabled=False` and diff against baseline.

### B-2: HTTP-Only Boundary — ✅ PASS

| Check | Result |
|-------|--------|
| `grep -rn "from services\." backend/evaluation/` | ✅ ZERO |
| `grep -rn "from engine\." backend/evaluation/` | ✅ ZERO |
| `grep -rn "from db\." backend/evaluation/` | ✅ ZERO |
| Uses `httpx.AsyncClient` (same as EvaluationExecutor) | ✅ |
| All imports are within `evaluation/memory/` or standard library | ✅ |

**Verdict:** Clean. Zero boundary violations. The `MemoryEvaluationClient` is a well-structured HTTP client following the same pattern as `EvaluationExecutor`. The `MemorySeeder` imports only from `.client` and `.models` — both within the evaluation package.

### B-3: Eval API Security Gating — ❌ BLOCKED

| Check | Result |
|-------|--------|
| `ENABLE_EVAL_API` config setting exists | ❌ NOT FOUND — zero matches in entire backend |
| `X-Eval-API-Key` header check | ❌ NOT FOUND — zero matches |
| `eval-user-*` namespace enforcement | ❌ NOT FOUND — zero matches |
| `api/eval.py` with seed/cleanup endpoints | ❌ NOT FOUND — file does not exist |
| 403 response when eval API disabled | ❌ NOT IMPLEMENTED |

**Evidence:**
```bash
$ grep -rn "ENABLE_EVAL_API\|EVAL_API_KEY\|X-Eval-API-Key" backend/
# → No matches

$ grep -rn "eval-user-" backend/
# → No matches

$ ls backend/api/eval*.py
# → No such file
```

**What exists:** `backend/api/memory.py` has standard user-facing CRUD endpoints (`POST /memory`, `GET /memory`, `DELETE /memory/{id}`) — these are Sprint 5.1 production endpoints, NOT the eval endpoints required by DM-4A §11.

**What's missing:** `backend/api/eval.py` with:
- `POST /api/v1/eval/memory/seed` — gated behind `ENABLE_EVAL_API=True`, `X-Eval-API-Key` header, `eval-user-*` user_id validation
- `DELETE /api/v1/eval/memory/seed/{user_id}` — same security gating, batch deletes all seeded memories for a user

### B-4: Cleanup Endpoint Contract — ❌ BLOCKED

**Required (DM-4A §11):**
```
DELETE /api/v1/eval/memory/seed/{user_id}
→ 200 OK {deleted_count: N}
Security: [ENABLE_EVAL_API=true, X-Eval-API-Key, eval-user-*]
```

**Actual implementation:**

[`backend/evaluation/memory/seeder.py:88-120`](backend/evaluation/memory/seeder.py#L88-L120) — `MemorySeeder.cleanup()` iterates individual deletes:
```python
for memory_id in self._created_memory_ids:
    await client.delete_memory(memory_id, hard=True)  # DELETE /memory/{id}
```

[`backend/evaluation/memory/client.py:207-229`](backend/evaluation/memory/client.py#L207-L229) — `cleanup_memories()` also iterates:
```python
for memory in memories:
    await self.delete_memory(memory_id, hard=True)  # DELETE /memory/{id}
```

**Problems:**
1. Uses `DELETE /memory/{id}` per-memory — should use `DELETE /api/v1/eval/memory/seed/{user_id}` batch endpoint
2. No batch cleanup endpoint exists on the server side
3. Iterative deletion is fragile — partial failure leaves orphaned memories
4. Both `MemorySeeder.cleanup()` and `MemoryEvaluationClient.cleanup_memories()` have this issue

### B-5: Existing Test Suite Passes — ✅ CONDITIONAL PASS

Seeder tests exist and cover core paths:
- `test_seeder.py` — 8 tests across 4 test classes
- Tests cover: load, disabled path, create L2/L3, track IDs, cleanup, error handling, result models

**Pending:** Full suite run (`pytest backend/tests/ -x -q`) not performed in this review.

---

## Acceptance Criteria Assessment (DM-4 M2 §5)

| AC | Description | Status |
|----|-------------|--------|
| AC-1 | `RunnerConfig` has all 9 memory fields with safe defaults | ✅ PASS |
| AC-2 | `memory_enabled=False` pipeline identical | ✅ PASS (structural) |
| AC-3 | `POST /api/v1/eval/memory/seed` returns 201/403 | ❌ BLOCKED — endpoint doesn't exist |
| AC-4 | `DELETE /api/v1/eval/memory/seed/{user_id}` cleans up | ❌ BLOCKED — endpoint doesn't exist |
| AC-5 | `MemorySeeder.load()` parses seed JSON | ⚠️ PARTIAL — `_load_seed_profile()` exists but returns `MemorySeedProfile`, not `MemorySeedFile` |
| AC-6 | `MemorySeeder.seed()` calls eval API | ❌ BLOCKED — calls `/memory` not `/eval/memory/seed` |
| AC-7 | `EvaluationExecutor` supports session modes | ❌ NOT IN PR-1 — deferred to PR-3 |
| AC-8 | `EvaluationResult.memory_context` populated | ✅ EXISTS — already in M1 |
| AC-9 | `RunReport` includes `memory_summary` | ❌ NOT IN PR-1 — deferred to PR-4 |
| AC-10 | SEED phase skipped when disabled | ✅ PASS |
| AC-11 | All existing tests pass | ⚠️ NOT VERIFIED |

---

## Deep Review — Focus Areas

### FA-1: Memory Seeder Architecture

#### Strengths
- Clean separation: `_load_seed_profile()` (file I/O) → `_apply_seed_profile()` (API calls) → `seed()` (orchestrator)
- Proper error handling: individual creation failures don't crash the batch
- Accurate tracking: `_created_memory_ids` maintained for cleanup
- Good logging: phase markers, counts, error details

#### Issues

**FA-1.1: Missing `load()` method returning `MemorySeedFile`**

The spec (10 §3.1, DM-4D FA-1.1) expects:
```
MemorySeeder.load(path) → MemorySeedFile (validated dataclass)
MemorySeeder.seed(seed_file, profile, user_id) → MemorySeedResult
```

Actual API:
```
MemorySeeder.seed(user_id, seed_path, profile_name) → MemorySeedResult
  # internally calls _load_seed_profile() — file I/O + API calls are coupled
```

**Why this matters:** The seed file should be loadable and validatable independently of the API seeding step. This enables:
- Pre-flight validation ("is my seed file well-formed?")
- Reusing a loaded `MemorySeedFile` across multiple seeding attempts
- Testing seed file parsing in isolation from API calls

**Fix:** Add a `load(seed_path: str) -> MemorySeedFile` method. `seed()` should accept either a path OR a pre-loaded `MemorySeedFile`.

**FA-1.2: Seed file validation is minimal**

`_load_seed_profile()` validates:
- ✅ path exists
- ✅ profile name exists in JSON
- ❌ No `seed_version` validation
- ❌ No `seed_name` validation
- ❌ No `memory_type` enum validation (any string accepted)
- ❌ No `memory_tier` validation (any string accepted)
- ❌ No `importance`/`confidence` range validation [0.0, 1.0]
- ❌ No `content` non-empty validation

---

### FA-2: HTTP Boundary

#### Strengths
- ✅ **Zero violation.** Grep audit confirms no service/engine/db imports
- ✅ Consistent use of `httpx.AsyncClient` matching `EvaluationExecutor` pattern
- ✅ Same retry + exponential backoff pattern
- ✅ Same timeout configuration

#### Issues

**FA-2.1: Client hits wrong API endpoints**

`MemoryEvaluationClient` calls:
- `POST /memory` — user-facing CRUD endpoint
- `GET /memory?user_id=X` — user-facing list endpoint
- `DELETE /memory/{id}` — user-facing delete

**Should call (per DM-4A §11):**
- `POST /api/v1/eval/memory/seed` — eval seed endpoint
- `DELETE /api/v1/eval/memory/seed/{user_id}` — eval cleanup endpoint

This is not a minor naming issue — the eval endpoints have different security (gated by `ENABLE_EVAL_API`, require `X-Eval-API-Key`) and different semantics (batch seed, batch cleanup).

**FA-2.2: No `X-Eval-API-Key` header**

Neither `MemoryEvaluationClient` nor `MemorySeeder` include `X-Eval-API-Key` in requests. Per DM-4A §11, this header is mandatory for eval endpoints.

**FA-2.3: No `eval-user-*` user_id enforcement**

`MemorySeeder.seed()` accepts any `user_id` string. Per DM-4A §11, eval API must reject non-`eval-user-*` user IDs.

---

### FA-3: SEED Phase Lifecycle

#### Strengths
- ✅ `_seed()` properly gated: `if not self.config.memory_enabled: return`
- ✅ Lazy import: `from evaluation.memory.seeder import MemorySeeder` — only imported when needed
- ✅ Pipeline ordering: LOAD → SEED → EXECUTE → EVALUATE → REPORT → CLEANUP

#### Issues

**FA-3.1: No `finally` block for cleanup — CRITICAL**

```python
# pipeline.py:329-355 — current code
async def run_async(self) -> RunReport:
    self._cases = self._load()
    await self._seed()                          # Phase 1.5
    self._results = await self._execute(self._cases)  # Phase 2
    self._results = self._evaluate(self._results)     # Phase 3
    report = self._report(self._results)              # Phase 4
    await self._cleanup_seed_memories()               # Cleanup
    return report
```

**Problem:** If `_execute()`, `_evaluate()`, or `_report()` raises, cleanup is skipped. Seeded memories leak.

**Required fix (DM-4D MISTAKE-5):**
```python
async def run_async(self) -> RunReport:
    self._cases = self._load()
    await self._seed()
    try:
        self._results = await self._execute(self._cases)
        self._results = self._evaluate(self._results)
        report = self._report(self._results)
        return report
    finally:
        await self._cleanup_seed_memories()
```

**FA-3.2: Session mode lifecycles not implemented**

All three session modes (isolated/persistent/sequential) are deferred to PR-3 (EvaluationExecutor extension). This is acceptable for PR-1 scope but must be tracked.

**FA-3.3: `memory_mode="disabled"` not handled**

The `_seed()` method gates on `memory_enabled` only:
```python
if not self.config.memory_enabled:
    return
```

Per 10 §2.2 and DM-4D MISTAKE-3, it should also check `memory_mode`:
```python
if not self.config.memory_enabled or self.config.memory_mode == "disabled":
    return
```

Note: `"disabled"` is not in `_VALID_MEMORY_MODES`, which is correct — it's handled via `memory_enabled=False` OR `memory_mode="disabled"` escape hatch.

---

### FA-4: MemorySeed Data Model

#### Strengths
- ✅ `MemorySeed` — frozen, well-documented
- ✅ `MemorySeedProfile` — correct field names (`l2_injected`, `l3_injected`, `l1_context`)
- ✅ `MemorySeedResult` — mutable (accumulates state), proper defaults
- ✅ Canonical field names used: `l3_injected`, `l2_injected`, `l1_context`

#### Issues

**FA-4.1: Missing required models from spec (10 §3.1)**

The architecture defines 6 dataclasses. PR-1 implements 3:

| Model | Spec (10 §3.1) | PR-1 | Status |
|-------|---------------|------|--------|
| `MemorySeedEntry` | Stable ID, all 9 memory types, tags, expires_in_days | — | ❌ Missing |
| `MemorySeedProfile` | profile_name, l3_core_ids, l2_temporary_ids (ID refs) | profile_name, l3_injected, l2_injected, l1_context | ⚠️ Different structure |
| `MemorySessionPlan` | description, sessions: list[MemorySessionStep] | — | ❌ Missing (OK for PR-1) |
| `MemorySessionStep` | session_id, label, simulated_date, case_ids, pre_seed, expected_extractions | — | ❌ Missing (OK for PR-1) |
| `MemorySeedFile` | seed_version, seed_name, user_profile, profiles, memories, session_plan | — | ❌ Missing |
| `MemorySeedResult` | seed_name, profile_used, l3_seeded, l2_seeded, seed_errors, seeded_ids, seed_duration_ms | user_id, created_memory_ids, l1_context, l2_injected_count, l3_injected_count, success, error_message | ⚠️ Different structure |

**Key structural difference:** The spec (10 §3.1) uses a two-level model:
- `MemorySeedFile` contains `memories: Dict[str, List[MemorySeedEntry]]` (keyed by `"l3_core"` / `"l2_temporary"`) and `profiles: Dict[str, MemorySeedProfile]`
- `MemorySeedProfile` references memory entries by ID (`l3_core_ids: List[str]`) — ID-based indirection

PR-1 uses a flat model:
- `MemorySeedProfile` directly contains `l3_injected: List[MemorySeed]` — no ID-based indirection
- No `MemorySeedFile` wrapper at all

**Assessment:** The PR-1 model is simpler and functional, but diverges from the spec. The spec's ID-based indirection enables multiple profiles to share memory definitions without duplication. If multi-profile seed files are not needed, the simpler model is acceptable. However, this deviation must be acknowledged and either the spec updated or the implementation aligned.

**FA-4.2: Missing seed file validation**

`_load_seed_profile()` does not validate:
- `seed_version` field at top level
- `seed_name` field at top level
- Memory `id` field (stable cross-reference ID)
- `memory_type` against canonical 9 types
- `memory_tier` against {"core", "temporary"}
- `importance` and `confidence` ranges [0.0, 1.0]

**FA-4.3: `MemorySeed` missing `id` field**

Per 10 §3.1, each memory entry needs a stable `id` for cross-reference in profiles and session plans. The current `MemorySeed` has no `id` field.

---

### FA-5: Backward Compatibility

#### Strengths
- ✅ All 9 memory fields have `False`/`""`/`[]`/`{}` defaults
- ✅ `_validate_memory_config()` only called when `memory_enabled=True`
- ✅ `'baseline'` is NOT in `_VALID_MEMORY_PROFILES`
- ✅ Existing `RunnerConfig(dataset_path="test.json")` still works

#### Issues

**FA-5.1: NB-1 fix NOT applied — REQUIRED**

[`backend/services/conversation_service.py:131`](backend/services/conversation_service.py#L131):
```python
return MessageResponse(reply=reply, session_id=session_id, memory_context=memory_context)
```

`memory_context` is a `RetrievalResult` dataclass. Pydantic v2 rejects non-dict values. The fix:
```python
from dataclasses import asdict
mc_dict = asdict(memory_context) if memory_context else None
return MessageResponse(reply=reply, session_id=session_id, memory_context=mc_dict)
```

This was identified in DM-4C M1 Final Review as NB-1 and assigned to M2 PR-1. It's a 1-line + 1-import fix.

**FA-5.2: `memory_user_id` format**

[`backend/evaluation/runner/pipeline.py:430-433`](backend/evaluation/runner/pipeline.py#L430-L433):
```python
def _generate_memory_user_id(self) -> str:
    import uuid
    return f"eval_{uuid.uuid4().hex[:8]}"
```

Produces: `eval_a1b2c3d4`
Should be: `eval-user-a1b2c3d4` (per DM-4A §11 `eval-user-*` namespace)

**FA-5.3: `memory_summary` in RunReport not implemented**

Deferred to PR-4 — acceptable for PR-1 scope. Track for PR-4 review.

---

### FA-6: API Contract Compliance

#### Issues

**FA-6.1: Eval endpoints do not exist — BLOCKING**

Per DM-4A §11 frozen contract:

| Endpoint | Method | Path | Status |
|----------|--------|------|--------|
| Seed | POST | `/api/v1/eval/memory/seed` | ❌ NOT IMPLEMENTED |
| Cleanup | DELETE | `/api/v1/eval/memory/seed/{user_id}` | ❌ NOT IMPLEMENTED |

What exists in `backend/api/memory.py`:
- `POST /memory` — standard CRUD create
- `GET /memory` — standard CRUD list
- `GET /memory/{id}` — standard CRUD get
- `DELETE /memory/{id}` — standard CRUD delete

These are Sprint 5.1 user-facing endpoints — not the eval endpoints.

**FA-6.2: Client calls wrong endpoints**

`MemoryEvaluationClient` routes:
- `create_memory()` → `POST /memory` — should be `POST /api/v1/eval/memory/seed`
- `list_memories()` → `GET /memory?user_id=X` — acceptable as verification helper
- `delete_memory()` → `DELETE /memory/{id}` — should be `DELETE /api/v1/eval/memory/seed/{user_id}`
- `cleanup_memories()` → iterates `DELETE /memory/{id}` — should call batch endpoint

**FA-6.3: Security gating absent**

DM-4A §11 requires three-layer security:
1. `ENABLE_EVAL_API` config flag (default `False`)
2. `X-Eval-API-Key` header validation
3. `eval-user-*` user_id namespace check

None of these are implemented.

**FA-6.4: Canonical field name compliance — ✅ PASS**

- `l3_injected` ✅ (used in `MemorySeedProfile`)
- `l2_injected` ✅ (used in `MemorySeedProfile`)
- `l1_context` ✅ (used in `MemorySeedProfile`)
- No deprecated names found in evaluation/ code

---

## M1 Carry-Over Items Status

| ID | Description | Status |
|----|-------------|--------|
| **NB-1** | `dataclasses.asdict(memory_context)` fix in `conversation_service.py:131` | ❌ NOT FIXED |
| **NB-2** | Canonical field name mapping `l3_memories→l3_injected` | ⚠️ DEFERRED to PR-2 |
| **NB-3** | `"mock"` backend — resolve or remove from `_VALID_MEMORY_BACKENDS` | ⚠️ NOT ADDRESSED |

---

## Common Mistakes Check (DM-4D §10)

| # | Mistake | Status |
|---|---------|--------|
| 1 | Direct DB/Service import | ✅ CLEAN |
| 2 | Wrong cleanup endpoint | ❌ HIT — uses `DELETE /memory/{id}` not `/eval/memory/seed/{user_id}` |
| 3 | Seed phase not gated on `memory_mode` | ❌ HIT — only gates on `memory_enabled`, not `memory_mode != "disabled"` |
| 4 | Sequential mode without session_plan validation | N/A — not in PR-1 scope |
| 5 | Cleanup not in `finally` block | ❌ HIT — sequential calls, no try/finally |
| 6 | Hardcoded API key/URL | ✅ CLEAN — uses `api_base_url` from config |
| 7 | Mutable default in dataclass | ✅ CLEAN — `MemorySeedResult` uses `field(default_factory=list)` |
| 8 | Missing `asdict()` for RetrievalResult | ❌ HIT — NB-1 unfixed |
| 9 | Wrong field names in API response | ✅ CLEAN — uses canonical `l3_injected`/`l2_injected`/`l1_context` |
| 10 | Validation runs when memory disabled | ✅ CLEAN — gated in `__post_init__` |

---

## Required Fixes

### Fix 1 (BLOCKING): Create `backend/api/eval.py` with security-gated endpoints

```python
# backend/api/eval.py — NEW FILE
"""
Evaluation API endpoints — Memory seeding and cleanup.

Security (DM-4A §11):
  - ENABLE_EVAL_API must be True (production default: False)
  - X-Eval-API-Key header required
  - Only eval-user-* user_ids accepted
"""

import os
from fastapi import APIRouter, HTTPException, Header, Request
from pydantic import BaseModel

router = APIRouter(prefix="/eval/memory", tags=["eval"])

EVAL_API_KEY = os.environ.get("EVAL_API_KEY", "")
ENABLE_EVAL_API = os.environ.get("ENABLE_EVAL_API", "false").lower() == "true"


def _check_eval_access(user_id: str, x_eval_api_key: str | None) -> None:
    if not ENABLE_EVAL_API:
        raise HTTPException(status_code=403, detail="Eval API is disabled")
    if not EVAL_API_KEY or x_eval_api_key != EVAL_API_KEY:
        raise HTTPException(status_code=403, detail="Invalid or missing X-Eval-API-Key")
    if not user_id.startswith("eval-user-"):
        raise HTTPException(status_code=403, detail="Only eval-user-* user_ids are accepted")


class SeedMemoryRequest(BaseModel):
    user_id: str
    id: str
    memory_type: str
    memory_tier: str
    content: str
    source_text: str | None = None
    importance: float = 0.5
    confidence: float = 0.5
    source_context: str | None = None
    tags: list[str] = []
    expires_in_days: int | None = None


@router.post("/seed", status_code=201)
async def seed_memory(
    request: SeedMemoryRequest,
    x_eval_api_key: str | None = Header(None, alias="X-Eval-API-Key"),
):
    """Seed a memory for evaluation. Security-gated."""
    _check_eval_access(request.user_id, x_eval_api_key)
    # ... delegate to memory_service with source="eval_seed", status="active"
    return {"memory_id": "...", "status": "created"}


@router.delete("/seed/{user_id}")
async def cleanup_seed_memories(
    user_id: str,
    x_eval_api_key: str | None = Header(None, alias="X-Eval-API-Key"),
):
    """Batch delete all seeded memories for an eval user."""
    _check_eval_access(user_id, x_eval_api_key)
    # ... delete all memories with source="eval_seed" for this user_id
    return {"deleted_count": 0}
```

Then register in `backend/api/router.py`:
```python
from api.eval import router as eval_router  # NEW
api_router.include_router(eval_router)       # NEW
```

### Fix 2 (BLOCKING): Update `MemoryEvaluationClient` to use eval endpoints

```python
# client.py — change create_memory() route
# OLD: POST /memory
# NEW: POST /eval/memory/seed  (with X-Eval-API-Key header)

# client.py — add batch cleanup method
async def cleanup_seed_memories(self, user_id: str) -> int:
    """Delete all seeded memories for a user via eval cleanup endpoint."""
    url = f"/eval/memory/seed/{user_id}"
    response = await self._client.delete(
        url, headers={"X-Eval-API-Key": self._eval_api_key}
    )
    response.raise_for_status()
    return response.json().get("deleted_count", 0)
```

### Fix 3 (BLOCKING): Wrap cleanup in `finally` block

```python
# pipeline.py:329-355 — wrap execution + evaluation + reporting
async def run_async(self) -> RunReport:
    self._cases = self._load()
    await self._seed()
    try:
        self._results = await self._execute(self._cases)
        self._results = self._evaluate(self._results)
        report = self._report(self._results)
        return report
    finally:
        await self._cleanup_seed_memories()
```

---

## Non-Blocking Issues

### NB-PR1-1: Apply NB-1 fix (`asdict` in conversation_service.py)

1 line + 1 import. Assigned to M2 PR-1 per DM-4C. Not blocking because it's a pre-existing issue, but fix it now.

### NB-PR1-2: Fix `memory_user_id` format

Change `eval_` prefix to `eval-user-` per DM-4A §11 namespace convention:
```python
# pipeline.py:433
return f"eval-user-{uuid.uuid4().hex[:8]}"  # was: eval_{uuid...}
```

### NB-PR1-3: Gate SEED phase on `memory_mode != "disabled"`

Per 10 §2.2, add the escape hatch:
```python
async def _seed(self) -> None:
    if not self.config.memory_enabled:
        return
    if self.config.memory_mode == "disabled":
        return
    # ... seed logic
```

### NB-PR1-4: Add `memory_type` enum validation

Validate against canonical 9 types in `MemorySeed.__post_init__`:
```python
VALID_MEMORY_TYPES = frozenset({
    "identity", "value", "concern", "situation", "preference",
    "relationship", "goal", "pattern", "growth",
})
```

---

## M3 Readiness Assessment

| Dimension | Status | Notes |
|-----------|--------|-------|
| M2 data models in place | ⚠️ PARTIAL | Missing `MemorySeedFile` wrapper; `MemorySessionPlan` not needed yet |
| Eval API endpoints | ❌ BLOCKED | Must exist before M3 metrics can seed/cleanup |
| `memory_context` captured in results | ✅ | Already in M1 |
| `memory_summary` in RunReport | ❌ | Must exist for M3 metrics to report into |
| Session mode support | ❌ | PR-3 dependency |
| Security gating | ❌ | Must exist before any eval API usage |

**M3 cannot start until the eval API endpoints exist and security gating is in place.** The metrics (M3) depend on being able to seed memories before runs and verify cleanup after runs.

---

## PR Scope Assessment

The PR scope as described ("M2 PR-1") spans both M2a and M2b from the milestone plan:

| M2 Subtask | Description | Files | Status |
|------------|-------------|-------|--------|
| M2a (PR #4) | RunnerConfig + seed models | `pipeline.py`, `evaluation/memory/models.py` | ✅ Complete |
| M2b (PR #5) | Eval API + MemorySeeder | `api/eval.py`, `evaluation/memory/seeder.py`, `router.py` | ❌ `api/eval.py` missing |

**Recommendation:** Split this PR or complete M2b. The `api/eval.py` endpoint is the critical missing piece.

---

## Summary

### What's Good
1. **HTTP-only boundary is pristine.** Zero service/engine/db imports in evaluation code. The `MemoryEvaluationClient` is a clean httpx wrapper matching `EvaluationExecutor` patterns.
2. **Backward compatibility is correctly gated.** `memory_enabled=False` → no new code paths execute. All 9 memory fields have safe defaults. Validation is properly deferred.
3. **Test coverage for seeder is solid.** 8 tests covering load, seed, cleanup, tracking, error handling, and result models.
4. **Canonical field names are correct.** `l3_injected`, `l2_injected`, `l1_context` used consistently. No deprecated names.
5. **Profile values are correct.** `minimal`/`balanced`/`saturated` — no `"baseline"`.

### What's Missing (Blocking)
1. **`api/eval.py` does not exist.** The eval endpoints (`POST /eval/memory/seed`, `DELETE /eval/memory/seed/{user_id}`) required by DM-4A §11 are not implemented.
2. **Security gating is absent.** No `ENABLE_EVAL_API`, no `X-Eval-API-Key`, no `eval-user-*` enforcement.
3. **`MemoryEvaluationClient` hits wrong endpoints.** Uses `/memory` CRUD instead of `/eval/memory/seed`.
4. **Cleanup not in `finally` block.** Pipeline crash → memory leak.

### What Needs Attention (Non-Blocking)
1. NB-1 (`asdict` fix) still not applied
2. `memory_user_id` uses `eval_` prefix, should be `eval-user-`
3. `memory_mode="disabled"` escape hatch not implemented in `_seed()`
4. Missing `MemorySeedFile` wrapper model from spec

---

## Review Sign-off

```
DM-4E M2 PR-1 Review — Sign-off

Verdict: ❌ BLOCKED

CTO / Design Authority
Date: 2026-07-19

Conditions for re-review:
  ☐ api/eval.py created with POST /eval/memory/seed and DELETE /eval/memory/seed/{user_id}
  ☐ Security gating implemented (ENABLE_EVAL_API, X-Eval-API-Key, eval-user-*)
  ☐ MemoryEvaluationClient updated to call eval endpoints with auth headers
  ☐ Cleanup wrapped in try/finally in run_async()
  ☐ NB-1 fix applied in conversation_service.py
  ☐ memory_user_id format changed to eval-user-*
```

---

> A blocked PR is not a failed PR.
>
> It's an incomplete PR reviewed against a frozen contract.
>
> Every blocking issue above is a mismatch between
> what was implemented and what was promised.
>
> Close the gaps. Resubmit.

---
