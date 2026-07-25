# DM-4B — PR-1 Review Report

**Date:** 2026-07-19
**Author:** CTO / Design Authority
**Review Target:** PR-1 (claimed: "M1 — IMP-1 and IMP-2")
**Baseline:** DM-4A Architecture Lock (Frozen Contract §11)
**Verdict:** ⛔ **REQUEST CHANGES** — 2 blocking findings

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [Scope Audit: Claimed vs. Actual](#2-scope-audit-claimed-vs-actual)
3. [Criterion 1: DM-4A Frozen Contract Compliance](#3-criterion-1-dm-4a-frozen-contract-compliance)
4. [Criterion 2: memory_enabled=False Identical Behavior](#4-criterion-2-memory_enabledfalse-identical-behavior)
5. [Criterion 3: Backward Compatibility of New Fields](#5-criterion-3-backward-compatibility-of-new-fields)
6. [Criterion 4: Hidden Coupling Audit](#6-criterion-4-hidden-coupling-audit)
7. [Finding Summary](#7-finding-summary)
8. [Required Changes](#8-required-changes)
9. [Verdict](#9-verdict)

---

## 1. Executive Summary

PR-1 delivers 23 well-tested changes to `RunnerConfig` and `EvaluationCase`, adding memory-aware evaluation fields. The implementation correctly preserves `memory_enabled=False` backward compatibility and uses safe defaults throughout. All 23 new tests pass, and the existing 235-test suite is green.

However, the PR has two categories of problems:

| Category | Severity | Count |
|----------|----------|-------|
| M1 Scope Not Addressed (IMP-1 through IMP-4) | **BLOCKING** | 4 missing |
| PR Label Misalignment | HIGH | 1 |
| Hidden Coupling with Incomplete Contracts | HIGH | 1 |
| Minor Spec Deviations | LOW | 2 |

The PR's actual work (RunnerConfig memory fields + EvaluationCase.memory_expectations) is solid M2 foundational work. But it does **not** deliver the M1 architecture compliance fixes (IMP-1 through IMP-4) required by the DM-4 Milestone Execution Plan.

---

## 2. Scope Audit: Claimed vs. Actual

### 2.1 PR-1's Own Claims

Per [PR_SUMMARY_M1_PR1.md](../implementation/PR_SUMMARY_M1_PR1.md):

| PR Label | What PR Does | File |
|----------|-------------|------|
| "IMP-1" | Extend `RunnerConfig` with 9 memory fields | `pipeline.py` |
| "IMP-2" | Extend `EvaluationCase` with `memory_expectations` | `models.py` |

### 2.2 DM-4 M1 Actual Requirements

Per [DM-4_MILESTONE_EXECUTION_PLAN.md](../implementation/DM-4_MILESTONE_EXECUTION_PLAN.md) §4 Part A:

| ID | File | Required Change | Status |
|----|------|----------------|--------|
| **IMP-1** | `backend/db/models/memory_candidate.py:34` | `server_default="pending"` → `"pending_review"` | ❌ NOT DONE |
| **IMP-2** | `backend/db/migrations/versions/004_memory_governance.py` | Canonical field names for `memory_retrieval_log` | ❌ NOT DONE (file doesn't exist) |
| **IMP-3** | `backend/models/conversation.py` | `MessageResponse` gains `memory_context: Optional[Dict[str, Any]] = None` | ❌ NOT DONE |
| **IMP-4** | `backend/evaluation/runner/models.py` | `EvaluationResult` gains `memory_context` + `session_metadata` | ❌ NOT DONE |
| **A-1/A-2** | `backend/evaluation/regression/analyzer.py` + tests | DM-4 Analyzer (65 tests) | ❌ NOT STARTED |

### 2.3 What PR-1's Changes Map To

| PR-1 Change | Actual Source | In DM-4 Plan |
|-------------|---------------|--------------|
| RunnerConfig memory fields | Task 5.1.01 (Phase 1) | **M2** scope, not M1 |
| EvaluationCase.memory_expectations | Task 5.1.02 (Phase 1) | **M2** scope, not M1 |

### 2.4 Scope Verdict

**PR-1 is M2 foundational work labeled as M1.** The actual M1 architecture compliance fixes (IMP-1 through IMP-4) plus the DM-4 Analyzer (A-1, A-2) remain unaddressed. The PR should either:

- (a) Be re-labeled as "M2-PR0: Evaluation Infrastructure Foundation" and a separate M1 PR deliver IMP-1 through IMP-4 + Analyzer, or
- (b) Have IMP-1 through IMP-4 added before merge

---

## 3. Criterion 1: DM-4A Frozen Contract Compliance

### 3.1 Field Names and Enums Audit

| Frozen Item (§11) | PR-1 Value | Match? |
|-------------------|-----------|--------|
| `memory_profile` ∈ {`minimal`, `balanced`, `saturated`} | `_VALID_MEMORY_PROFILES = frozenset({"minimal", "balanced", "saturated"})` | ✅ Exact match |
| `"baseline"` is NOT valid | Not in valid set | ✅ Compliant |
| `memory_session_mode` ∈ {`isolated`, `persistent`, `sequential`} | `_VALID_SESSION_MODES = frozenset({"isolated", "persistent", "sequential"})` | ✅ Exact match |
| `memory_backend` = `"api"` | `_VALID_MEMORY_BACKENDS = frozenset({"api", "mock"})` | ⚠️ `"mock"` not in frozen contract |
| `memory_mode` = `"seeded"` or `"accumulated"` | `_VALID_MEMORY_MODES = frozenset({"seeded", "accumulated"})` | ✅ Matches ADR-006 |
| `memory_metrics` names use D1 display names | Default: `["memory_recall", "memory_precision"]` | ✅ Matches M1/M2 |

### 3.2 IMP-1: `pending_review` Fix — NOT DONE

**Evidence:** `backend/db/models/memory_candidate.py:34`

```python
# CURRENT (wrong):
status = Column(
    String(16), nullable=False, server_default="pending",
)
# pending / auto_stored / approved / rejected / expired
```

DM-4A §11 Status Enums:
```yaml
memory_candidates.status: [pending_review, approved, rejected, expired, auto_stored]
```

The `server_default="pending"` is a DM-3A/3B compliance failure. Every new row inserted without an explicit status will get `"pending"` instead of the canonical `"pending_review"`. The comment on line 36 also lists the old enum without `pending_review`.

**This is a blocking finding.** PR-1 claims to deliver IMP-1 but does not.

### 3.3 IMP-2: Migration Field Names — NOT CHECKABLE

Migration `004_memory_governance.py` does not exist. No file found at `backend/db/migrations/versions/004_*.py`.

### 3.4 IMP-3: `MessageResponse.memory_context` — NOT DONE

**Evidence:** `backend/models/conversation.py:17-20`

```python
class MessageResponse(BaseModel):
    """Hope's response to the user."""
    reply: str
    session_id: str
```

No `memory_context` field. DM-4A §11 requires:
```yaml
POST /conversation/message response extended with:
  memory_context: null | { l3_injected, l2_injected, l1_context, ... }
```

**Without this field, the CQE pipeline cannot capture memory injection data from API responses.** All M1-M5 metric scoring depends on `EvaluationResult.memory_context` being populated from the API response. This is a blocking finding.

### 3.5 IMP-4: `EvaluationResult.memory_context` + `session_metadata` — NOT DONE

**Evidence:** `backend/evaluation/runner/models.py:199-228`

```python
@dataclass
class EvaluationResult:
    case_id: str
    generated_response: str = ""
    generated_state: str = ""
    generated_strategy: str = ""
    execution: ExecutionMetadata = field(default_factory=ExecutionMetadata)
    diagnostic_scores: Dict[str, MetricScore] = field(default_factory=dict)
    quality_scores: Dict[str, MetricScore] = field(default_factory=dict)
    passed: Optional[bool] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
```

No `memory_context` field. No `session_metadata` field.

DM-4A §11 (Implementation Files Governed):
> `Eval Models`: `backend/evaluation/runner/models.py` (EvaluationResult)

DM-4 M1 Acceptance Criterion 4:
> `EvaluationResult` has `memory_context` and `session_metadata` optional fields — existing serialization unchanged

This is a blocking finding. All downstream metric scoring code references `EvaluationResult.memory_context` (verified via grep: 14+ references across architecture docs and test files), but the field doesn't exist.

### 3.6 What PR-1 Got Right (Frozen Contract)

| Check | Detail | Status |
|-------|--------|--------|
| CF-1: `"pending"` bare default eliminated | Not addressed by PR-1 | ⬜ |
| CF-2: `"baseline"` not in valid profiles | `_VALID_MEMORY_PROFILES` excludes it | ✅ |
| CF-3: Three valid profiles only | `minimal`, `balanced`, `saturated` | ✅ |
| CF-4: `memory_enabled=False` is default | Confirmed in code + tests | ✅ |
| CF-5: Validation gated on `memory_enabled` | Only runs when `True` | ✅ |
| CF-6: Memory tier budget constants match | `MEMORY_INJECTION_BUDGET_L1=200, L2=300, L3=400, TOTAL=900` in `settings.py` | ✅ |

---

## 4. Criterion 2: `memory_enabled=False` Identical Behavior

### 4.1 Validation

| Test | What It Verifies | Status |
|------|-----------------|--------|
| `test_memory_disabled_by_default` | `RunnerConfig(dataset_path="test.json").memory_enabled is False` | ✅ PASS |
| `test_no_validation_when_memory_disabled` | Config with `memory_enabled=False` + `memory_mode="invalid_mode"` does NOT raise | ✅ PASS |
| `test_backward_compatible_without_memory_fields` | Old-style config (no memory fields) works exactly as before | ✅ PASS |
| `test_memory_expectations_default_is_none` | `EvaluationCase(...)` without `memory_expectations` gets `None` | ✅ PASS |

### 4.2 Code-Level Verification

```python
# pipeline.py:163-164
if self.memory_enabled:
    self._validate_memory_config()
```

The validation gate is correctly placed. When `memory_enabled=False`:
- No validation of memory fields occurs
- Invalid memory values in config are silently accepted (by design)
- The pipeline execution path is unchanged (though the pipeline execution code isn't in this PR)

### 4.3 Verdict

✅ **PASS** — `memory_enabled=False` behavior is identical. The default is safe. Validation is correctly gated.

---

## 5. Criterion 3: Backward Compatibility of New Fields

### 5.1 RunnerConfig Fields

| Field | Type | Default | Old Code Impact |
|-------|------|---------|----------------|
| `memory_enabled` | `bool` | `False` | Feature-gated; old configs work |
| `memory_mode` | `str` | `"seeded"` | Ignored when disabled |
| `memory_seed_path` | `str` | `""` | Ignored when disabled |
| `memory_profile` | `str` | `"balanced"` | Ignored when disabled |
| `memory_user_id` | `str` | `""` | Ignored when disabled |
| `memory_session_mode` | `str` | `"isolated"` | Ignored when disabled |
| `memory_metrics` | `List[str]` | `["memory_recall", "memory_precision"]` | Ignored when disabled |
| `memory_thresholds` | `Dict[str, float]` | `{}` | Ignored when disabled |
| `memory_backend` | `str` | `"api"` | Ignored when disabled |

### 5.2 EvaluationCase Field

```python
memory_expectations: Optional[Dict[str, Any]] = None
```

- `frozen=True` — immutable, no mutation risk
- `None` default — existing cases serialize identically
- Tested: `test_memory_expectations_default_is_none` confirms

### 5.3 Verdict

✅ **PASS** — All new fields are additive with safe defaults. Existing callers, serialization, and tests are unaffected.

---

## 6. Criterion 4: Hidden Coupling Audit

### 6.1 Finding HC-1: `memory_context` Present in Engine but Absent from API Contract

**Severity:** HIGH

The working tree contains code that passes `memory_context` through the full pipeline:

```
ConversationService (line 87-111)
  → MemoryService.agent.retrieve(...) → memory_context (RetrievalResult)
  → HopeEngine.generate(message, history, memory_context=...)  (coordinator.py:202)
  → PromptBuilder.build(..., memory_context=...)               (builder.py:128-130)
  → _append_memory_context(system_prompt, memory_context)      (builder.py:186)
```

But the `MessageResponse` model (`conversation.py:17-20`) has **no** `memory_context` field. The response returned to the API caller is:

```python
# conversation_service.py — no explicit return shown but pattern implies:
MessageResponse(reply=reply, session_id=session_id)
# memory_context is LOST — it's consumed internally but never exposed
```

**Impact:** The CQE evaluation pipeline calls `POST /conversation/message` and expects `memory_context` in the response (per ADR-002, 09 App C, 10 §3.2). Without it, `EvaluationResult.memory_context` can never be populated, and all M1-M5 memory quality metrics cannot score.

**Required fix:**
1. Add `memory_context: Optional[Dict[str, Any]] = None` to `MessageResponse` (IMP-3)
2. Return `memory_context` from `conversation_service.py` in the `MessageResponse`
3. Add `memory_context: Optional[Dict[str, Any]] = None` to `EvaluationResult` (IMP-4)
4. Pipeline executor populates `EvaluationResult.memory_context` from API response

### 6.2 Finding HC-2: `memory_service` Import in `conversation_service.py` Creates Circular Dependency Risk

**Severity:** LOW

`conversation_service.py` imports from `memory_service`:

```python
from services.memory_service import memory_service
```

`memory_service.py` likely imports from engine components. If any engine component ever imports from `conversation_service`, a circular import results. Currently safe, but worth documenting as a constraint.

### 6.3 Finding HC-3: `"mock"` Backend Has No Specification

**Severity:** LOW

`_VALID_MEMORY_BACKENDS` includes `"mock"` — but DM-4A §11 only specifies `"api"`. The `"mock"` backend has no behavior specification in any architecture document. If it's intended for testing, it should be documented. If it's not intended, it adds an untested code path.

### 6.4 Finding HC-4: Module-Level Side Effects in `db/__init__.py`

**Severity:** LOW

[`backend/db/__init__.py`](backend/db/__init__.py) now imports `Base`, `engine`, `async_session_factory`, and `get_session` at module level. This means importing `db` triggers database engine initialization. While likely from Sprint 5.1 (not PR-1), this is a coupling concern — any import of `db` will attempt to create SQLAlchemy engine connections.

### 6.5 Verdict

⚠️ **CONDITIONAL PASS** — The PR-1 changes themselves (pipeline.py + models.py ± tests) have no hidden coupling. But HC-1 is a critical gap in the broader codebase that blocks PR-1's intended use case (memory evaluation). PR-1 adds the config to enable memory evaluation, but the API response contract needed to actually run it is missing.

---

## 7. Finding Summary

| ID | Severity | Category | Description |
|----|----------|----------|-------------|
| **F1** | 🔴 BLOCKING | Frozen Contract | IMP-1: `memory_candidate.py:34` `server_default="pending"` not changed to `"pending_review"` |
| **F2** | 🔴 BLOCKING | Frozen Contract | IMP-3: `MessageResponse` missing `memory_context` field — CQE pipeline cannot capture memory injection data |
| **F3** | 🔴 BLOCKING | Frozen Contract | IMP-4: `EvaluationResult` missing `memory_context` + `session_metadata` — all M1-M5 metrics blocked |
| **F4** | 🟡 HIGH | Scope | PR claims to deliver M1's IMP-1/IMP-2 but delivers M2's 5.1.01/5.1.02 — scope label is wrong |
| **F5** | 🟡 HIGH | Completeness | IMP-2: Migration `004_memory_governance.py` doesn't exist — canonical field names not applied |
| **F6** | 🟡 MEDIUM | Completeness | A-1/A-2: DM-4 Analyzer (`analyze_diff()`) not implemented — M1 Part B completely missing |
| **F7** | 🔵 LOW | Spec | `"mock"` backend not in frozen contract — add to spec or remove |
| **F8** | 🔵 LOW | Coupling | `db/__init__.py` now has module-level side effects (engine init) |

### Positive Findings

| ID | Description |
|----|-------------|
| **P1** | `memory_profile` values exactly match frozen contract — `"baseline"` correctly excluded |
| **P2** | `memory_enabled=False` is default; all memory validation gated behind the flag |
| **P3** | 23 new tests, all passing; 235 regression tests green |
| **P4** | All new fields optional with safe defaults; no breaking API changes |
| **P5** | `memory_session_mode` values match architecture spec |
| **P6** | `memory_mode` validation correctly enforces `seeded` requires `seed_path` |
| **P7** | `memory_injection_budget` constants match §5.4 spec in `settings.py` |
| **P8** | `memory_expectations` supports governance setup (G1-G4 metrics) |
| **P9** | Validation constants (`_VALID_*`) use `frozenset` — immutable, no mutation risk |

---

## 8. Required Changes

### 8.1 Before Merge (BLOCKING)

```
☐ FIX F1: Change memory_candidate.py:34 server_default="pending" → "pending_review"
           Also update the comment on line 36 from
           "# pending / auto_stored / approved / rejected / expired"
           to
           "# pending_review / auto_stored / approved / rejected / expired"

☐ FIX F2: Add to backend/models/conversation.py MessageResponse:
           memory_context: Optional[Dict[str, Any]] = None
           Update conversation_service.py to populate it in the response.

☐ FIX F3: Add to backend/evaluation/runner/models.py EvaluationResult:
           memory_context: Optional[Dict[str, Any]] = None
           session_metadata: Optional[Dict[str, Any]] = None
```

### 8.2 Before Next Milestone Merge (HIGH)

```
☐ FIX F4: Rename PR to "M2-PR0: Evaluation Infrastructure Foundation"
           OR add IMP-1 through IMP-4 + Analyzer to this PR.

☐ FIX F5: Create migration 004_memory_governance.py with canonical field names
           (l3_retrieved_all, l3_injected, l2_injected, l1_context)

☐ FIX F6: Implement DM-4 Analyzer (analyze_diff + 65 tests) —
           either as PR-2 in M1 or as part of M6 integration
```

### 8.3 Recommended (LOW)

```
☐ FIX F7: Either add "mock" to memory_backend spec in architecture docs,
           or remove "mock" from _VALID_MEMORY_BACKENDS.

☐ FIX F8: Consider lazy init pattern in db/__init__.py to avoid
           engine creation at import time.
```

---

## 9. Verdict

| Dimension | Score | Detail |
|-----------|-------|--------|
| Frozen Contract Compliance | ⛔ **FAIL** | IMP-1, IMP-3, IMP-4 not done |
| Backward Compatibility | ✅ **PASS** | Safe defaults, gated validation |
| Test Coverage | ✅ **PASS** | 23 new + 235 regression, all green |
| Code Quality | ✅ **PASS** | Clean, well-tested, follows patterns |
| Scope Accuracy | ⚠️ **MISALIGNED** | Delivers M2 work under M1 label |
| Hidden Coupling | ⚠️ **CONDITIONAL** | HC-1 blocks downstream consumption |

### Verdict: ⛔ REQUEST CHANGES

**The PR-1 changes (RunnerConfig + EvaluationCase) are well-implemented and would be approved if this were M2. But as M1, the architecture compliance fixes required by DM-4A are missing.**

**Required for re-review:**
1. Add FIX F1 (`pending_review`), FIX F2 (`MessageResponse.memory_context`), and FIX F3 (`EvaluationResult.memory_context` + `session_metadata`).
2. Decide on scope: either relabel this PR as M2 foundational work with a new M1 PR handling IMP-1 through IMP-4 + Analyzer, or add all M1 scope to this PR.

**After F1-F3 are addressed, the PR's own code (RunnerConfig + EvaluationCase) is approved as-is.** The 23 tests, validation gating, and backward compatibility are all correctly implemented against the frozen contract.

---

*DM-4B PR-1 Review — Architecture Board*
*Next step: CTO decision on scope strategy (re-label vs. expand), then implement F1-F3.*
