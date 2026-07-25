# DM-4F — M2 PR-1 Final CTO Re-Review

**Date:** 2026-07-21
**Reviewer:** CTO / Design Authority
**PR:** M2 PR-1 (post-DM-4E fixes)
**Previous Verdict:** ❌ BLOCKED (DM-4E, 2026-07-19)
**Review Basis:** [DM-4D_M2_REVIEW_CHECKLIST.md](DM-4D_M2_REVIEW_CHECKLIST.md) · [DM-4E_M2_PR1_REVIEW_REPORT.md](DM-4E_M2_PR1_REVIEW_REPORT.md) · [DM-4A_ARCHITECTURE_LOCK.md](../architecture/DM-4A_ARCHITECTURE_LOCK.md) §11

---

## VERDICT

# ⚠️ REQUEST CHANGES

**1 blocking issue, 5 non-blocking issues, 1 required fix.**

Three of the four blocking issues from DM-4E are fully resolved. The eval API endpoints exist with proper security gating, the client uses the correct base URLs, and cleanup is wrapped in `try/finally`. One remaining bug: `MemorySeeder.cleanup()` iterates individual `client.delete_memory()` calls using a URL format that doesn't match the server's eval cleanup endpoint — cleanup silently fails. The correct batch method (`client.cleanup_memories()`) already exists and works; the seeder just doesn't call it.

---

## DM-4E Blocking Issues — Resolution Status

| # | DM-4E Blocker | Status | Evidence |
|---|--------------|--------|----------|
| **B-3** | `api/eval.py` doesn't exist | ✅ **FIXED** | `backend/api/eval.py` — 119 lines, both endpoints |
| **B-3** | No security gating | ✅ **FIXED** | `ENABLE_EVAL_API`, `EVAL_API_KEY`, `X-Eval-API-Key`, `eval-user-*` |
| **B-4** | Client hits `/memory` CRUD | ⚠️ **PARTIAL** | `create_memory()` fixed; `delete_memory()` URL format wrong; seeder cleanup broken |
| **B-4** | No `try/finally` in cleanup | ✅ **FIXED** | `pipeline.py:344-358` — `try/finally` wraps execute→evaluate→report |

---

## Detailed Issue Verification

### B-1: Evaluation API Endpoints — ✅ RESOLVED

**`backend/api/eval.py`** exists (119 lines):

| Endpoint | Method | Route | Status |
|----------|--------|-------|--------|
| Seed | POST | `/eval/memory/seed` | ✅ Implemented (line 62-89) |
| Cleanup | DELETE | `/eval/memory/seed/{user_id}` | ✅ Implemented (line 92-119) |

**Router registration** ([router.py:13-22](backend/api/router.py#L13-L22)):
```python
from api.eval import router as eval_router
api_router.include_router(eval_router)
```
✅ Correct.

### B-2: Security Gating — ✅ RESOLVED

**Three-layer security per DM-4A §11:**

| Layer | Implementation | Location |
|-------|---------------|----------|
| `ENABLE_EVAL_API` gate | `settings.ENABLE_EVAL_API: bool = False` | [settings.py:94](backend/config/settings.py#L94) |
| `X-Eval-API-Key` validation | `_validate_api_key()` — compares against `settings.EVAL_API_KEY` | [eval.py:35-38](backend/api/eval.py#L35-L38) |
| `eval-user-*` enforcement | `_validate_user_id()` — rejects non-`eval-user-*` prefixes | [eval.py:41-46](backend/api/eval.py#L41-L46) |

**Default-deny posture:**
- `ENABLE_EVAL_API=False` in settings → 403 on all eval endpoints
- `EVAL_API_KEY=""` → empty key match fails → 403
- All three checks run on both endpoints

✅ Full compliance with DM-4A §11 security contract.

### B-3: MemoryEvaluationClient Endpoints — ⚠️ PARTIALLY RESOLVED

`client.py` endpoint usage audit:

| Method | URL | Server Handler? | Status |
|--------|-----|-----------------|--------|
| `create_memory()` | `POST /api/v1/eval/memory/seed` | ✅ Yes, `POST /seed` | ✅ **FIXED** |
| `cleanup_memories()` | `DELETE /api/v1/eval/memory/seed/{user_id}` | ✅ Yes, `DELETE /seed/{user_id}` | ✅ **FIXED** |
| `delete_memory()` | `DELETE /api/v1/eval/memory/seed/{memory_id}` | ❌ Server expects `{user_id}`, validates `eval-user-*` | ❌ **BROKEN** |
| `list_memories()` | `GET /api/v1/eval/memory/seed` | ❌ No GET handler on server | ❌ **BROKEN** |

`delete_memory()` failure chain:
```
client.delete_memory("mem-abc-123")
  → DELETE /api/v1/eval/memory/seed/mem-abc-123
  → server: _validate_user_id("mem-abc-123")
  → user_id doesn't start with "eval-user-" → HTTP 400
```

✅ `X-Eval-API-Key` header present in client — line 54: `headers["X-Eval-API-Key"] = self._api_key`

### B-4: Cleanup Lifecycle — ⚠️ PARTIALLY RESOLVED

**`try/finally` block** — ✅ FIXED

```python
# pipeline.py:329-358
async def run_async(self) -> RunReport:
    self._cases = self._load()
    await self._seed()
    try:
        self._results = await self._execute(self._cases)
        self._results = self._evaluate(self._results)
        report = self._report(self._results)
        return report
    finally:
        await self._cleanup_seed_memories()  # Guaranteed execution
```

**BUT: `MemorySeeder.cleanup()` is broken** — ❌

```python
# seeder.py:90-123
async def cleanup(self, user_id: str) -> int:
    ...
    async with MemoryEvaluationClient(...) as client:
        for memory_id in self._created_memory_ids:
            try:
                await client.delete_memory(memory_id, hard=True)  # ← WRONG URL
                deleted_count += 1
            except Exception as exc:
                logger.warning("Failed to delete memory %s: %s", memory_id, exc)
    ...
```

**Problem:** `client.delete_memory(memory_id)` calls `DELETE /eval/memory/seed/{memory_id}`. The server validates `{memory_id}` as a `user_id` (`eval-user-*` check fails → 400). Every deletion fails silently (exception caught and logged as warning). `deleted_count` stays 0. **Seed memories leak.**

**The fix already exists:** `client.cleanup_memories(user_id)` does `DELETE /api/v1/eval/memory/seed/{user_id}` — the correct batch endpoint. The seeder should call this instead of iterating individual `delete_memory()` calls.

---

## Blocking Criteria — Final Assessment

| Criterion | DM-4E | DM-4F | Notes |
|-----------|-------|-------|-------|
| B-1: `memory_enabled=False` backward compat | ✅ | ✅ | No change — already passed |
| B-2: HTTP-only boundary | ✅ | ✅ | Zero forbidden imports confirmed |
| B-3: Eval API + security | ❌ | ✅ | Endpoints exist, security gating in place |
| B-4: Cleanup contract | ❌ | ⚠️ | `try/finally` fixed; seeder cleanup broken |
| B-5: Test suite passes | ⚠️ | ⚠️ | Not verified in this review |

---

## Acceptance Criteria — Final Assessment

| AC | Description | DM-4E | DM-4F |
|----|-------------|-------|-------|
| AC-1 | RunnerConfig has 9 memory fields with safe defaults | ✅ | ✅ |
| AC-2 | `memory_enabled=False` pipeline identical | ✅ | ✅ |
| AC-3 | `POST /api/v1/eval/memory/seed` returns 201/403 | ❌ | ✅ |
| AC-4 | `DELETE /api/v1/eval/memory/seed/{user_id}` cleans up | ❌ | ⚠️ Endpoint exists; seeder doesn't call it correctly |
| AC-5 | MemorySeeder loads seed JSON | ⚠️ | ⚠️ Still no `MemorySeedFile` wrapper |
| AC-6 | MemorySeeder calls eval API | ❌ | ⚠️ `create` correct; `delete` broken |
| AC-7 | EvaluationExecutor session modes | ❌ | ❌ Deferred to PR-3 |
| AC-8 | EvaluationResult.memory_context populated | ✅ | ✅ |
| AC-9 | RunReport includes memory_summary | ❌ | ❌ Deferred to PR-4 |
| AC-10 | SEED phase skipped when disabled | ✅ | ✅ |
| AC-11 | All existing tests pass | ⚠️ | ⚠️ Not verified |

---

## DM-4E Non-Blocking Issues — Status

| ID | Issue | DM-4E Status | DM-4F Status |
|----|-------|-------------|-------------|
| **NB-1** | `asdict()` fix in `conversation_service.py:131` | ❌ | ❌ **STILL NOT FIXED** |
| **NB-PR1-2** | `memory_user_id` prefix `eval_` → `eval-user-` | ❌ | ❌ **STILL NOT FIXED** |
| **NB-PR1-3** | `memory_mode="disabled"` escape hatch | ❌ | ❌ **STILL NOT FIXED** |
| **NB-PR1-4** | `memory_type` enum validation | ❌ | ❌ **STILL NOT FIXED** |

---

## HTTP Boundary Audit — ✅ STILL CLEAN

```
$ grep -rn "from services\.\|from engine\.\|from db\." backend/evaluation/
→ No matches
```

Zero boundary violations. The evaluation layer remains a pure black-box HTTP consumer.

---

## Field Name Compliance — ✅ PASS

- `l1_context` — used consistently across models, seeder, client
- `l2_injected` — used consistently
- `l3_injected` — used consistently
- `l3_memories` / `l2_memories` — zero occurrences in evaluation code
- `"baseline"` — zero occurrences in evaluation code

---

## Common Mistakes Re-Check (DM-4D §10)

| # | Mistake | DM-4E | DM-4F |
|---|---------|-------|-------|
| 1 | Direct DB/Service import | ✅ | ✅ |
| 2 | Wrong cleanup endpoint | ❌ | ⚠️ Endpoint correct; seeder doesn't call it |
| 3 | Seed not gated on `memory_mode` | ❌ | ❌ Still only gates on `memory_enabled` |
| 4 | Sequential mode without session_plan | N/A | N/A |
| 5 | Cleanup not in `finally` | ❌ | ✅ |
| 6 | Hardcoded API key/URL | ✅ | ✅ |
| 7 | Mutable default in dataclass | ✅ | ✅ |
| 8 | Missing `asdict()` for RetrievalResult | ❌ | ❌ |
| 9 | Wrong field names in API response | ✅ | ✅ |
| 10 | Validation runs when memory disabled | ✅ | ✅ |

---

## Required Fix

### Fix 1 (BLOCKING): Update `MemorySeeder.cleanup()` to use batch endpoint

**File:** `backend/evaluation/memory/seeder.py`, lines 90-123

**Current code (broken):**
```python
async def cleanup(self, user_id: str) -> int:
    if not self._created_memory_ids:
        logger.info("No seed memories to cleanup")
        return 0

    logger.info("--- MEMORY CLEANUP phase ---")
    logger.info("Cleaning up %d memories for user: %s",
                len(self._created_memory_ids), user_id)

    deleted_count = 0
    async with MemoryEvaluationClient(
        api_base_url=self._api_base_url,
        timeout_ms=self._timeout_ms,
        max_retries=self._max_retries,
        api_key=self._api_key,
    ) as client:
        for memory_id in self._created_memory_ids:
            try:
                await client.delete_memory(memory_id, hard=True)  # ← WRONG URL, always 400
                deleted_count += 1
            except Exception as exc:
                logger.warning("Failed to delete memory %s: %s", memory_id, exc)

    self._created_memory_ids.clear()
    logger.info("CLEANUP complete: %d memories deleted", deleted_count)
    return deleted_count
```

**Fixed code:**
```python
async def cleanup(self, user_id: str) -> int:
    """Clean up all seed memories for the given user via batch eval endpoint.

    Uses DELETE /api/v1/eval/memory/seed/{user_id} — single batch call.
    """
    if not self._created_memory_ids:
        logger.info("No seed memories to cleanup")
        return 0

    logger.info("--- MEMORY CLEANUP phase ---")
    logger.info("Cleaning up %d memories for user: %s",
                len(self._created_memory_ids), user_id)

    deleted_count = 0
    async with MemoryEvaluationClient(
        api_base_url=self._api_base_url,
        timeout_ms=self._timeout_ms,
        max_retries=self._max_retries,
        api_key=self._api_key,
    ) as client:
        deleted_count = await client.cleanup_memories(user_id)

    self._created_memory_ids.clear()
    logger.info("CLEANUP complete: %d memories deleted", deleted_count)
    return deleted_count
```

**Change:** 1 method call — `client.delete_memory(id)` loop → `client.cleanup_memories(user_id)`. The batch method already exists in `client.py:215-244` and uses the correct `DELETE /api/v1/eval/memory/seed/{user_id}` endpoint.

---

## Non-Blocking Issues (carried from DM-4E)

### NB-1: Apply NB-1 fix (`asdict` in conversation_service.py)

[`backend/services/conversation_service.py:131`](backend/services/conversation_service.py#L131):
```python
# CURRENT (broken):
return MessageResponse(reply=reply, session_id=session_id, memory_context=memory_context)

# FIXED:
from dataclasses import asdict
mc_dict = asdict(memory_context) if memory_context else None
return MessageResponse(reply=reply, session_id=session_id, memory_context=mc_dict)
```

### NB-2: Fix `memory_user_id` prefix

[`backend/evaluation/runner/pipeline.py:433-436`](backend/evaluation/runner/pipeline.py#L433-L436):
```python
# CURRENT:
return f"eval_{uuid.uuid4().hex[:8]}"       # → eval_a1b2c3d4

# FIXED:
return f"eval-user-{uuid.uuid4().hex[:8]}"  # → eval-user-a1b2c3d4
```

### NB-3: Gate `_seed()` on `memory_mode != "disabled"`

[`backend/evaluation/runner/pipeline.py:410-412`](backend/evaluation/runner/pipeline.py#L410-L412):
```python
# CURRENT:
async def _seed(self) -> None:
    if not self.config.memory_enabled:
        return

# FIXED:
async def _seed(self) -> None:
    if not self.config.memory_enabled:
        return
    if self.config.memory_mode == "disabled":
        return
```

### NB-4: `client.list_memories()` and `client.delete_memory()` have no server handlers

- `list_memories()` → `GET /api/v1/eval/memory/seed` — no GET endpoint on server
- `delete_memory()` → `DELETE /api/v1/eval/memory/seed/{memory_id}` — server expects `{user_id}`

These utility methods are not called by the seeder or pipeline, so they don't break the critical path. Either add corresponding server endpoints or remove the methods.

### NB-5: Missing `MemorySeed.id` field

Per 10 §3.1, each `MemorySeedEntry` needs a stable `id` for cross-reference in profiles. The current `MemorySeed` dataclass has no `id` field. Not blocking for PR-1 scope but the spec gap should be acknowledged.

---

## M3 Readiness Assessment

| Dimension | DM-4E | DM-4F | Notes |
|-----------|-------|-------|-------|
| M2 data models | ⚠️ PARTIAL | ⚠️ PARTIAL | `MemorySeedFile` still missing |
| Eval API endpoints | ❌ BLOCKED | ✅ READY | Both endpoints exist with security |
| `memory_context` in results | ✅ | ✅ | In place since M1 |
| `memory_summary` in RunReport | ❌ | ❌ | Deferred to PR-4 |
| Session mode support | ❌ | ❌ | Deferred to PR-3 |
| Security gating | ❌ | ✅ | Three-layer security implemented |
| Cleanup reliability | ❌ | ⚠️ | `try/finally` fixed; seeder wiring broken |

**M3 can start once the seeder cleanup fix is applied.** The eval API infrastructure exists and is correctly secured. M3's metrics depend on being able to seed memories before runs and clean up after — the seed path works, the cleanup path needs the 1-line fix above.

---

## M2 Merge Decision

### Merge: CONDITIONAL — after Fix 1 applied

The PR can be merged after one targeted fix to `MemorySeeder.cleanup()`. The architecture is correct:

1. ✅ Eval API endpoints exist at the right paths with proper security
2. ✅ Client uses correct endpoints for `create_memory()` and `cleanup_memories()`
3. ✅ `try/finally` guarantees cleanup execution
4. ✅ HTTP boundary remains pristine
5. ✅ Backward compatibility properly gated
6. ⚠️ Seeder cleanup wiring uses wrong client method (1-line fix)

The three DM-4E non-blocking items (NB-1, NB-PR1-2, NB-PR1-3) should be addressed in M2 PR-2 alongside the NB-2 field name mapping work, rather than holding this PR.

---

## Summary

### What Was Fixed (since DM-4E)

1. ✅ **`backend/api/eval.py`** — 119 lines, both eval endpoints with request/response models
2. ✅ **Security gating** — `ENABLE_EVAL_API`, `EVAL_API_KEY`, `X-Eval-API-Key`, `eval-user-*` all implemented
3. ✅ **Router registration** — `eval_router` registered in `api/router.py`
4. ✅ **Client base URLs** — `create_memory()` and `cleanup_memories()` use correct `/eval/memory/seed` paths
5. ✅ **`X-Eval-API-Key` header** — client includes it when `api_key` is set
6. ✅ **`try/finally` block** — cleanup guaranteed even on pipeline crash

### What's Still Broken

1. ❌ **`MemorySeeder.cleanup()`** — iterates `client.delete_memory()` which uses wrong URL format; cleanup silently fails (1-line fix to call `client.cleanup_memories()` instead)

### What Remains Unfixed (from DM-4E NB list)

1. ❌ NB-1: `asdict()` in `conversation_service.py:131`
2. ❌ NB-PR1-2: `memory_user_id` prefix `eval_` → `eval-user-`
3. ❌ NB-PR1-3: `memory_mode="disabled"` escape hatch

---

## Review Sign-off

```
DM-4F M2 PR-1 Final Re-Review — Sign-off

Verdict: ⚠️ REQUEST CHANGES

CTO / Design Authority
Date: 2026-07-21

Condition for merge:
  ☐ Fix 1: Update MemorySeeder.cleanup() to use client.cleanup_memories(user_id)

Recommended for M2 PR-2:
  ☐ NB-1: Apply asdict() fix in conversation_service.py
  ☐ NB-2: Change memory_user_id prefix to eval-user-*
  ☐ NB-3: Add memory_mode="disabled" gate in _seed()
```

---

> From BLOCKED (DM-4E) to REQUEST CHANGES (DM-4F).
>
> The architecture is now correct. The eval API is real. Security is gated.
> Three of four blockers are resolved. One wiring bug remains.
>
> Fix the cleanup call chain. Merge. Move forward.
