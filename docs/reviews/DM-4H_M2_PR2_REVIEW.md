# DM-4H — M2 PR-2 Final CTO Review

**Date:** 2026-07-21
**Reviewer:** CTO / Design Authority
**PR:** M2 PR-2 (NB-1 fix + NB-2 prefix fix + PromptBuilder verification)
**Review Basis:** [DM-4G_M2_FINAL_APPROVAL.md](DM-4G_M2_FINAL_APPROVAL.md) · [DM-4A_ARCHITECTURE_LOCK.md](../architecture/DM-4A_ARCHITECTURE_LOCK.md) §11 · [10_MEMORY_EVALUATION.md](../architecture/10_MEMORY_EVALUATION.md)

---

## VERDICT

# ✅ APPROVED

**Zero blocking issues. 1 non-blocking observation.**

The two targeted fixes are correctly applied. The PromptBuilder memory_context integration was already in place and requires no changes. All boundaries and contracts remain intact.

---

## Review Item 1: NB-1 — `asdict()` for RetrievalResult

### ✅ FIXED

[`backend/services/conversation_service.py`](backend/services/conversation_service.py)

**Before (DM-4G):**
```python
# Line 131 — passes raw dataclass to Pydantic model → v2 rejection
return MessageResponse(reply=reply, session_id=session_id, memory_context=memory_context)
```

**After (DM-4H):**
```python
# Line 22 — import added
from dataclasses import asdict

# Lines 132-133 — converts to dict before Pydantic ingestion
memory_context_dict = asdict(memory_context) if memory_context else None
return MessageResponse(reply=reply, session_id=session_id, memory_context=memory_context_dict)
```

**Verification:**
- `from dataclasses import asdict` present at line 22 ✅
- `asdict()` applied before `MessageResponse` construction at line 132 ✅
- `None`-safe: `asdict(memory_context) if memory_context else None` ✅
- Original `memory_context` variable preserved for engine/logging use ✅

**Impact:** Prevents Pydantic v2 `ValidationError` when `memory_context` (a `RetrievalResult` dataclass) is passed to `MessageResponse`. This was the oldest open M1 carry-over issue (identified in DM-4C, assigned to M2 PR-1, deferred to PR-2). Now resolved.

---

## Review Item 2: NB-2 — `memory_user_id` Frozen Naming Convention

### ✅ FIXED

[`backend/evaluation/runner/pipeline.py:433-439`](backend/evaluation/runner/pipeline.py#L433-L439)

**Before (DM-4G):**
```python
def _generate_memory_user_id(self) -> str:
    import uuid
    return f"eval_{uuid.uuid4().hex[:8]}"
# Produces: eval_a1b2c3d4  ← does NOT pass eval-user-* validation
```

**After (DM-4H):**
```python
def _generate_memory_user_id(self) -> str:
    """Generate a unique user ID for memory seeding.

    Follows frozen naming convention: eval-user-*
    """
    import uuid
    return f"eval-user-{uuid.uuid4().hex[:8]}"
# Produces: eval-user-a1b2c3d4  ← passes eval-user-* validation
```

**Consistency check across codebase:**

| Location | Value | Status |
|----------|-------|--------|
| `api/eval.py:27` | `_USER_ID_PREFIX = "eval-user-"` | ✅ Server enforcement |
| `api/eval.py:42` | `user_id.startswith(_USER_ID_PREFIX)` | ✅ Server validation |
| `pipeline.py:439` | `f"eval-user-{uuid...}"` | ✅ Client generation |

The generated user IDs now pass the server's `_validate_user_id()` check. End-to-end consistency restored.

---

## Review Item 3: PromptBuilder `memory_context` Integration

### ✅ ALREADY INTEGRATED — NO CHANGES REQUIRED

The complete integration chain was already in place from Sprint 5.1. This review confirms all four connection points are correctly wired.

**Integration chain:**

```
ConversationService.process_message()
  │
  ├─ memory_service.agent.retrieve(message, memories, ...)        ← conversation_service.py:102
  │   └─ returns RetrievalResult (L1 + L2 + L3 + summary)
  │
  ├─ hope_engine.generate(message, history, memory_context=...)   ← conversation_service.py:109-113
  │   └─ accepts memory_context parameter                         ← coordinator.py:148
  │
  └─ prompt_builder.build(message, history, memory_context=...)   ← coordinator.py:197-203
      │
      └─ _append_memory_context(system_prompt, memory_context)    ← builder.py:128-131
          ├─ [Previous Session Summary]                           ← builder.py:212-219
          ├─ [Long-term Memories]   L3 ≤ 400 tokens               ← builder.py:222-237
          ├─ [Recent Context]       L2 ≤ 300 tokens               ← builder.py:240-252
          └─ [Current Context]      L1 ≤ 200 tokens               ← builder.py:255-267
```

**Verification points:**

| Connection | File | Line | Status |
|------------|------|------|--------|
| `build()` accepts `memory_context` param | [builder.py](backend/engine/prompt/builder.py#L79) | 79 | ✅ |
| `_append_memory_context()` implemented | [builder.py](backend/engine/prompt/builder.py#L186-272) | 186-272 | ✅ |
| Budget enforcement (L1≤200, L2≤300, L3≤400, total≤900) | [builder.py](backend/engine/prompt/builder.py#L207-209) | 207-209 | ✅ |
| Truncation strategy (L2 first, then L3, then L1) | [builder.py](backend/engine/prompt/builder.py#L202) | 202 | ✅ |
| `generate()` accepts `memory_context` | [coordinator.py](backend/engine/coordinator.py#L148) | 148 | ✅ |
| `generate()` passes to `prompt_builder.build()` | [coordinator.py](backend/engine/coordinator.py#L197-203) | 202 | ✅ |
| ConversationService passes `memory_context` | [conversation_service.py](backend/services/conversation_service.py#L109-113) | 112 | ✅ |
| Backward compatible (None-safe) | [builder.py](backend/engine/prompt/builder.py#L128) | 128 | ✅ |

**Design assessment:** The PromptBuilder integration follows the established pattern — same parameter structure as `safety_context` and `state/strategy`. The `_append_memory_context()` method is well-structured with clear tier labeling, budget enforcement, and truncation priority. The coordinator's docstring (lines 40-51) accurately documents the 11-step pipeline including memory retrieval. No changes needed.

---

## Boundary & Contract Audits

### HTTP-Only Boundary — ✅ MAINTAINED

```
$ grep -rn "from services\.\|from engine\.\|from db\." backend/evaluation/
→ No matches
```

Zero boundary violations. The evaluation layer remains a pure black-box HTTP consumer.

### Frozen Contract Compliance — ✅ MAINTAINED

| Contract Element (DM-4A §11) | Status |
|------------------------------|--------|
| `POST /api/v1/eval/memory/seed` | ✅ Unchanged |
| `DELETE /api/v1/eval/memory/seed/{user_id}` | ✅ Unchanged |
| `ENABLE_EVAL_API` gate | ✅ Unchanged |
| `X-Eval-API-Key` header | ✅ Unchanged |
| `eval-user-*` enforcement | ✅ Client now generates compliant IDs |
| Canonical field names in evaluation code | ✅ `l1_context`, `l2_injected`, `l3_injected` |
| No deprecated names (`l3_memories`, `l2_memories`, `"baseline"`) | ✅ Zero in evaluation code |

### Backward Compatibility — ✅ MAINTAINED

- `memory_enabled: bool = False` default unchanged ✅
- `_seed()` gates on `memory_enabled` ✅
- `try/finally` cleanup unchanged ✅
- All 9 memory field defaults unchanged ✅
- `RunnerConfig(dataset_path="test.json")` still works ✅

### `memory_enabled=False` — ✅ IDENTICAL BEHAVIOR

No changes to the disabled path. All new code runs inside gates:
- `_seed()`: `if not self.config.memory_enabled: return`
- `_cleanup_seed_memories()`: `if not self.config.memory_enabled or not self._memory_seeder: return`
- PromptBuilder: `if memory_context is not None:` (only reached when `memory_enabled=True`)

---

## Non-Blocking Observation

### NB-H-1: `RetrievalResult` still uses `l3_memories`/`l2_memories` (not `l3_injected`/`l2_injected`)

[`backend/engine/memory/models.py:41-42`](backend/engine/memory/models.py#L41-L42):
```python
class RetrievalResult:
    l3_memories: list[MemoryResult] = ...
    l2_memories: list[MemoryResult] = ...
```

The DM-4A §11 canonical field names (`l3_injected`/`l2_injected`) target the evaluation API. The `RetrievalResult` is an internal engine domain model with different semantics: it represents *retrieved* memories for prompt injection, not *seeded* memories for evaluation.

**Recommendation:** Accept the distinction. The two naming conventions serve different domains:
- **Evaluation (seeding):** `l3_injected` / `l2_injected` — what was injected for this eval run
- **Runtime (retrieval):** `l3_memories` / `l2_memories` — what was retrieved for this conversation turn

If future sprints want alignment, rename `RetrievalResult` fields in a dedicated PR with engine-level test coverage. Not a PR-2 concern.

---

## M2 Completion Status

| M2 Subtask | PR | Description | Status |
|------------|----|-------------|--------|
| M2a | PR-1 | RunnerConfig + seed models | ✅ APPROVED (DM-4G) |
| M2b | PR-1 | Eval API + MemorySeeder | ✅ APPROVED (DM-4G) |
| M2b | PR-2 | NB-1 asdict fix + NB-2 prefix fix | ✅ APPROVED (DM-4H) |
| M2c | PR-3 | EvaluationExecutor session modes | ❌ PENDING |
| M2d | PR-4 | RunReport memory_summary | ❌ PENDING |

**M2 is 60% complete (3 of 5 subtasks approved).**

---

## Remaining M2 Non-Blocking Items (carry-over)

| ID | Issue | Priority | Target |
|----|-------|----------|--------|
| NB-3 | `memory_mode="disabled"` escape hatch in `_seed()` | P2 | PR-3 |
| NB-4 | `client.list_memories()` no server GET handler | P3 | PR-3 |
| NB-5 | `MemorySeed` missing stable `id` field | P3 | PR-3 |
| NB-H-1 | `RetrievalResult` field name distinction | P4 | Future |

---

## Merge Decision

### ✅ APPROVED TO MERGE

The two targeted fixes are correct. The PromptBuilder integration was already complete. All boundaries, contracts, and backward compatibility remain intact.

---

## M3 Readiness

M3 (Memory Evaluation Metrics) depends on:
- ✅ Seed API operational (`POST /eval/memory/seed`)
- ✅ Cleanup API operational (`DELETE /eval/memory/seed/{user_id}`)
- ✅ Client generates compliant `eval-user-*` IDs
- ✅ Security gating in place
- ❌ Session mode support (PR-3)
- ❌ `memory_summary` in RunReport (PR-4)

**M3 development can begin.** The seed/cleanup infrastructure is complete and secure. M3's PR-3 dependency (session modes) and PR-4 dependency (report schema) should be developed in parallel.

---

## Recommended Next

**M2 PR-3** — EvaluationExecutor session mode support:
- Implement `isolated` / `persistent` / `sequential` session modes in `EvaluationExecutor`
- Apply NB-3 (`memory_mode="disabled"` escape hatch)
- Apply NB-4 (add server GET handler or remove `client.list_memories()`)

---

## Review Sign-off

```
DM-4H M2 PR-2 Final Review — Sign-off

Verdict: ✅ APPROVED

CTO / Design Authority
Date: 2026-07-21

Merge authorization: GRANTED
```

---

> Two PRs. Two approvals. One clean trajectory.
>
> NB-1: the oldest M1 bug — fixed.
> NB-2: the naming convention gap — closed.
> PromptBuilder: verified complete, no changes needed.
>
> M2 is 60% complete. PR-3 next.
