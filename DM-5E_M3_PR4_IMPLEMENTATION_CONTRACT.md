# DM-5E — M3 PR-4 Integration — Final Implementation Contract

**Date:** 2026-07-21
**Author:** CTO / Design Authority
**Status:** FROZEN — Implementation Contract
**Predecessors:** DM-5 (Architecture) · DM-5B (PR-1) · DM-5C (PR-2) · DM-5D (PR-3)
**Budget:** 3h · 2 SP

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [Pre-Implementation State](#2-pre-implementation-state)
3. [Task 1: Fix NB-J-1 — Divergent User ID](#3-task-1-fix-nb-j-1--divergent-user-id)
4. [Task 2: Wire memory_thresholds to Metric Constructors](#4-task-2-wire-memory_thresholds-to-metric-constructors)
5. [Task 3: MemorySummary Enrichment](#5-task-3-memorysummary-enrichment)
6. [Task 4: Integration Tests](#6-task-4-integration-tests)
7. [Task 5: Final Validation](#7-task-5-final-validation)
8. [File Manifest](#8-file-manifest)
9. [Definition of Done](#9-definition-of-done)
10. [Deferred Items](#10-deferred-items)
11. [Frozen Contract](#11-frozen-contract)

---

## 1. Executive Summary

**M3 PR-4 objective:** Wire the final integration points, fix remaining tracked issues, and validate that all 5 memory quality metrics score correctly in a full pipeline run.

**What PR-4 does:**
- Fix NB-J-1: divergent user_id between `_seed()`, `_cleanup_seed_memories()`, and `_build_memory_summary()`
- Wire `RunnerConfig.memory_thresholds` overrides through to metric constructors
- Add memory-specific metric stats to `MemorySummary`
- Create integration tests exercising the full M1–M5 pipeline
- Validate all 8 DM-5 acceptance criteria

**What PR-4 does NOT do:**
- Change any M1–M5 scoring algorithm
- Change any M2 infrastructure (executor, seeder, client, eval API, models)
- Add new metric classes
- Redesign the pipeline control flow
- Fix NB-3, NB-4, NB-5, NB-H-1 (deferred to Sprint 5.2 / Future)
- Create benchmark datasets

**Estimated time:** 3h
**Story points:** 2 SP
**Risk:** Low — wiring only. No algorithmic changes.

---

## 2. Pre-Implementation State

### Completed (PRs 1–3)

| Item | Status |
|------|--------|
| `memory/` subpackage with `__init__.py` | ✅ |
| M1 MemoryRecallMetric | ✅ DM-5B |
| M2 MemoryPrecisionMetric | ✅ DM-5B |
| M3 MemoryHelpfulnessMetric | ✅ DM-5C |
| M4 MemoryContinuityMetric (★ decisive) | ✅ DM-5D |
| M5 MemoryIntrusivenessMetric | ✅ DM-5C |
| Pipeline registry (`_build_registry()`) all 5 entries | ✅ |
| `memory_metrics` defaults include all 5 | ✅ |
| `_resolve_metrics()` gates on `memory_enabled` | ✅ |
| 58 unit tests passing | ✅ |
| HTTP boundary clean | ✅ |
| `memory_enabled=False` backward compatible | ✅ |

### Remaining for PR-4

| # | Item | Origin | Priority |
|---|------|--------|----------|
| T1 | NB-J-1: Fix divergent user_id | DM-4J | P3 → **IN SCOPE** |
| T2 | `memory_thresholds` not wired to metrics | DM-5 AC-6 | **IN SCOPE** |
| T3 | `MemorySummary` missing per-metric stats | DM-5 §4 PR-4 | **IN SCOPE** |
| T4 | Integration tests | DM-5 §4 PR-4 | **IN SCOPE** |
| T5 | Final AC validation | DM-5 §6 | **IN SCOPE** |
| NB-3 | `memory_mode="disabled"` escape hatch | DM-4D | Deferred → Sprint 5.2 |
| NB-4 | `client.list_memories()` no server handler | DM-4D | Deferred → Sprint 5.2 |
| NB-5 | `MemorySeed` missing stable `id` field | DM-4D | Deferred → Sprint 5.2 |
| NB-H-1 | `RetrievalResult` field name distinction | DM-4H | Deferred → Future |

---

## 3. Task 1: Fix NB-J-1 — Divergent User ID

**Problem (DM-4J §NB-J-1):**

`_seed()` (line 472), `_cleanup_seed_memories()` (line 499), and `_build_memory_summary()` (line 998) each independently call `self.config.memory_user_id or self._generate_memory_user_id()`. When `memory_user_id` is not set in config, `_generate_memory_user_id()` produces a new random UUID each call — three different IDs for seed, cleanup, and report.

**Impact:** Report metadata inaccuracy — the `memory_summary.user_id` does not match the actual seeding user ID. Cleanup could attempt cleanup with a different ID than was used for seeding.

### Fix

**File:** `backend/evaluation/runner/pipeline.py`

**Store the resolved user_id on `self` during `_seed()`:**

```python
# In _seed() — after line 472:
# BEFORE:
user_id = self.config.memory_user_id or self._generate_memory_user_id()

# AFTER:
user_id = self.config.memory_user_id or self._generate_memory_user_id()
self._memory_user_id = user_id  # Store for reuse
```

**Reuse in `_cleanup_seed_memories()` — line 499:**

```python
# BEFORE:
user_id = self.config.memory_user_id or self._generate_memory_user_id()

# AFTER:
if not hasattr(self, "_memory_user_id") or not self._memory_user_id:
    return
user_id = self._memory_user_id
```

**Reuse in `_build_memory_summary()` — line 998:**

```python
# BEFORE:
user_id = self.config.memory_user_id or self._generate_memory_user_id()

# AFTER:
user_id = getattr(self, "_memory_user_id", "") or self.config.memory_user_id
```

**Verification:** A pipeline run with `memory_enabled=True` and no `memory_user_id` in config produces a report where `memory_summary.user_id` matches the ID used for seeding.

**Estimated effort:** 15 min. 3 lines changed.

---

## 4. Task 2: Wire memory_thresholds to Metric Constructors

**Problem:**

`RunnerConfig.memory_thresholds` accepts per-metric threshold overrides (e.g., `{"memory_recall": 0.80}`), but `_resolve_metrics()` creates metric instances with `cls()` — never passing the override. Each metric uses its hardcoded class-level `threshold`. AC-6 is unsatisfied.

### Design

All 5 metrics already use `self.threshold` in their `score()` methods and define `threshold` as a class attribute. The fix requires:

1. Add an optional `threshold` parameter to each metric's constructor
2. Wire `memory_thresholds` overrides through `_resolve_metrics()`

**No algorithm code changes.** The `score()` methods are untouched. Only constructors gain an optional parameter — existing behavior (no override) is preserved via default=None.

### 4.1 Metric Constructor Pattern

Each metric file receives an identical minimal constructor addition. Example for M1:

```python
# File: backend/evaluation/metrics/memory/memory_recall.py

class MemoryRecallMetric(Metric):
    name = "memory_recall"
    threshold = 0.70  # class default (frozen)

    def __init__(self, threshold: float | None = None) -> None:
        super().__init__()
        if threshold is not None:
            self.threshold = threshold
```

**Files to modify:**

| File | Current `threshold` | Constructor note |
|------|---------------------|------------------|
| `memory/memory_recall.py` | `0.70` | Add `__init__` |
| `memory/memory_precision.py` | `0.65` | Add `__init__` |
| `memory/memory_helpfulness.py` | `0.625` | Add `__init__` |
| `memory/memory_continuity.py` | `0.625` | Merge with existing `__init__` |
| `memory/memory_intrusiveness.py` | `0.70` | Add `__init__` |

**M4 merge pattern** (existing `__init__` initializes precompute state):

```python
# memory_continuity.py — BEFORE:
def __init__(self) -> None:
    super().__init__()
    self._session_count = 0
    self._total_turns = 0
    self._multi_session = False

# memory_continuity.py — AFTER:
def __init__(self, threshold: float | None = None) -> None:
    super().__init__()
    if threshold is not None:
        self.threshold = threshold
    self._session_count = 0
    self._total_turns = 0
    self._multi_session = False
```

### 4.2 Pipeline Wiring

**File:** `backend/evaluation/runner/pipeline.py` — `_resolve_metrics()` (lines 605–642)

```python
def _resolve_metrics(self) -> List[Metric]:
    global _METRIC_REGISTRY
    if not _METRIC_REGISTRY:
        _METRIC_REGISTRY = _build_registry()

    metrics: List[Metric] = []
    all_names = (
        self.config.diagnostic_metrics + self.config.quality_metrics
    )

    if self.config.memory_enabled:
        all_names += self.config.memory_metrics

    for name in all_names:
        cls = _METRIC_REGISTRY.get(name)
        if cls is None:
            logger.warning(...)
            continue

        try:
            # --- NEW: resolve threshold override ---
            kwargs: dict = {}
            if name in self.config.memory_metrics:
                override = self.config.memory_thresholds.get(name)
                if override is not None:
                    kwargs["threshold"] = override
            # Also support general thresholds dict for non-memory metrics:
            elif name in self.config.thresholds:
                kwargs["threshold"] = self.config.thresholds[name]
            # --- end new ---

            instance = cls(**kwargs)
            metrics.append(instance)
        except Exception:
            logger.exception(...)

    return metrics
```

**Key behaviors:**

| Config | Behavior |
|--------|----------|
| `memory_thresholds={}` (default) | All metrics use class defaults (frozen values) |
| `memory_thresholds={"memory_recall": 0.80}` | M1 uses 0.80; others use defaults |
| `memory_enabled=False` | memory_metrics not resolved; overrides ignored |
| Invalid override value (e.g., `"invalid"`) | `cls(**kwargs)` → TypeError → caught by try/except → skipped |

**Verification:**

```python
config = RunnerConfig(
    dataset_path="test.json",
    memory_enabled=True,
    memory_seed_path="seeds/test.json",
    memory_thresholds={"memory_recall": 0.80, "memory_continuity": 0.75}
)
pipeline = EvaluationPipeline(config)
# M1 threshold = 0.80 (override)
# M4 threshold = 0.75 (override)
# M2, M3, M5 thresholds = class defaults (0.65, 0.625, 0.70)
```

**Guarantee:** `memory_thresholds={}` (default) → all 5 metrics use frozen taxonomy values (DM-4A §8). Overrides are opt-in only.

**Estimated effort:** 30 min. 5 metric files (1-liner each) + 5 lines in pipeline.py.

---

## 5. Task 3: MemorySummary Enrichment

**Problem:**

`MemorySummary` reports seed metadata (counts, profile, user_id) but does not include memory-specific evaluation results. The report cannot answer "how did memory metrics score?" without digging into per-case results.

### 5.1 Model Changes

**File:** `backend/evaluation/runner/models.py` — `MemorySummary` dataclass (lines 354–379)

Add three fields:

```python
@dataclass
class MemorySummary:
    # ... existing fields ...

    # --- NEW (M3 PR-4) ---
    memory_metrics_total: int = 0
    """Number of memory metrics that scored (non-skipped)."""

    memory_metrics_passed: int = 0
    """Number of memory metrics that passed their threshold."""

    memory_metrics_names: list[str] = field(default_factory=list)
    """Names of memory metrics included in this run."""
```

### 5.2 Pipeline Changes

**File:** `backend/evaluation/runner/pipeline.py` — `_build_memory_summary()` (lines 987–1009)

Modify signature to accept results for computing memory stats:

```python
def _build_memory_summary(
    self, results: list[EvaluationResult] | None = None,
) -> Optional["MemorySummary"]:
    if not self.config.memory_enabled:
        return None

    from evaluation.runner.models import MemorySummary

    seed_result = getattr(self, "_seed_result", None)
    user_id = getattr(self, "_memory_user_id", "") or self.config.memory_user_id

    # --- NEW: compute memory metric stats ---
    memory_names = set(self.config.memory_metrics)
    memory_scores: list[MetricScore] = []
    memory_passed = 0
    if results:
        for result in results:
            for name, score in result.quality_scores.items():
                if name in memory_names:
                    memory_scores.append(score)
                    if score.passed:
                        memory_passed += 1

    # Count non-skipped only
    memory_total = sum(
        1 for s in memory_scores
        if not s.details.get("skipped", False)
    )
    # --- end new ---

    return MemorySummary(
        enabled=True,
        user_id=user_id,
        session_mode=self.config.memory_session_mode,
        l1_context_count=len(seed_result.l1_context) if seed_result else 0,
        l2_injected_count=seed_result.l2_injected_count if seed_result else 0,
        l3_injected_count=seed_result.l3_injected_count if seed_result else 0,
        seed_path=self.config.memory_seed_path,
        profile_name=self.config.memory_profile,
        # --- NEW ---
        memory_metrics_total=memory_total,
        memory_metrics_passed=memory_passed,
        memory_metrics_names=self.config.memory_metrics,
    )
```

### 5.3 Call Site Update

**File:** `backend/evaluation/runner/pipeline.py` — `_report()` (line 771)

```python
# BEFORE:
memory_summary=self._build_memory_summary(),

# AFTER:
memory_summary=self._build_memory_summary(results=results),
```

### 5.4 Report JSON Output

```json
{
  "memory_summary": {
    "enabled": true,
    "user_id": "eval-user-a1b2c3d4",
    "session_mode": "isolated",
    "l1_context_count": 3,
    "l2_injected_count": 5,
    "l3_injected_count": 8,
    "seed_path": "seeds/test.json",
    "profile_name": "balanced",
    "memory_metrics_total": 4,
    "memory_metrics_passed": 3,
    "memory_metrics_names": [
      "memory_recall",
      "memory_precision",
      "memory_helpfulness",
      "memory_continuity",
      "memory_intrusiveness"
    ]
  }
}
```

Note: `memory_metrics_total` may be less than `len(memory_metrics_names)` when M1/M2 skip (no benchmark expectations) — they're excluded from the non-skipped count.

**Estimated effort:** 30 min. 3 points of change.

---

## 6. Task 4: Integration Tests

### File

**NEW:** `backend/tests/test_metrics/test_memory_integration.py`

Contract minimum: ≥ 4 test cases (DM-5 §8).

### Test Cases

#### TI-1: All 5 metrics resolve when memory_enabled=True

```python
def test_all_memory_metrics_resolve():
    """All 5 memory metrics resolve from the registry."""
    from evaluation.runner.pipeline import _build_registry
    registry = _build_registry()

    for name in ["memory_recall", "memory_precision", "memory_helpfulness",
                 "memory_continuity", "memory_intrusiveness"]:
        assert name in registry
        metric = registry[name]()
        assert metric.category == "quality"
        assert metric.type == "rule"
```

#### TI-2: memory_enabled=False excludes memory metrics

```python
def test_memory_disabled_excludes_metrics():
    """When memory_enabled=False, no memory metrics resolve."""
    config = RunnerConfig(dataset_path="test.json", memory_enabled=False)
    pipeline = EvaluationPipeline(config)
    metrics = pipeline._resolve_metrics()
    memory_names = {m.name for m in metrics}

    assert "memory_recall" not in memory_names
    assert "memory_continuity" not in memory_names
    # ... none of M1–M5 present
```

#### TI-3: memory_thresholds override flows through

```python
def test_memory_threshold_override():
    """memory_thresholds overrides propagate to metric instances."""
    config = RunnerConfig(
        dataset_path="test.json",
        memory_enabled=True,
        memory_seed_path="seeds/test.json",
        memory_thresholds={"memory_recall": 0.85, "memory_precision": 0.75}
    )
    pipeline = EvaluationPipeline(config)
    metrics = pipeline._resolve_metrics()
    metric_map = {m.name: m for m in metrics}

    assert metric_map["memory_recall"].threshold == 0.85
    assert metric_map["memory_precision"].threshold == 0.75
    # Others use defaults:
    assert metric_map["memory_helpfulness"].threshold == 0.625
```

#### TI-4: Default thresholds match frozen taxonomy

```python
def test_default_thresholds_frozen():
    """Without overrides, thresholds match DM-4A §8 frozen values."""
    config = RunnerConfig(
        dataset_path="test.json",
        memory_enabled=True,
        memory_seed_path="seeds/test.json",
    )
    pipeline = EvaluationPipeline(config)
    metrics = pipeline._resolve_metrics()
    metric_map = {m.name: m for m in metrics}

    assert metric_map["memory_recall"].threshold == 0.70
    assert metric_map["memory_precision"].threshold == 0.65
    assert metric_map["memory_helpfulness"].threshold == 0.625
    assert metric_map["memory_continuity"].threshold == 0.625
    assert metric_map["memory_intrusiveness"].threshold == 0.70
```

#### TI-5: NB-J-1 user_id consistency

```python
def test_memory_user_id_consistent():
    """Seed user_id matches report user_id (NB-J-1 fix)."""
    # This test verifies the stored _memory_user_id pattern.
    # Without config override, _seed stores _memory_user_id,
    # _build_memory_summary reuses it.
    # This is structural — actual pipeline run would require
    # a running API. Tests the code path, not the API.
    pipeline = EvaluationPipeline(RunnerConfig(
        dataset_path="tests/fixtures/sample_dataset.json",
        memory_enabled=True,
        memory_seed_path="tests/fixtures/memory_seed.json",
        memory_profile="minimal",
        dry_run=True,
    ))

    # Verify _generate_memory_user_id format
    uid = pipeline._generate_memory_user_id()
    assert uid.startswith("eval-user-")
    assert len(uid) == len("eval-user-") + 8  # 8 hex chars
```

#### TI-6: All 5 metrics score on mock results (smoke test)

```python
def test_all_metrics_score_with_mock_data():
    """Each metric produces a valid MetricScore on mock data."""
    from evaluation.metrics.memory import (
        MemoryRecallMetric, MemoryPrecisionMetric,
        MemoryHelpfulnessMetric, MemoryContinuityMetric,
        MemoryIntrusivenessMetric,
    )
    from evaluation.runner.models import EvaluationCase, EvaluationResult, ExecutionMetadata

    case = EvaluationCase(
        case_id="TEST-1", category="Test", intent="Test",
        user_profile={}, user_message="Hello",
        expected_state="EXPRESSION", expected_strategy="LISTENING",
        expected_response_characteristics=[], difficulty="Easy",
        memory_expectations={
            "expected_retrieved_l3": ["mem1"],
            "expected_retrieved_l2": [],
            "should_not_retrieve": [],
        }
    )
    result = EvaluationResult(
        case_id="TEST-1",
        generated_response="记得你之前说过喜欢画画，和之前相比进步很大。",
        execution=ExecutionMetadata(status="ok"),
        memory_context={
            "l3_memories": [{"id": "mem1", "content": "test"}],
            "l2_memories": [],
            "l1_context": [],
        },
        session_metadata={"session_id": "S1"},
    )

    for MetricCls in [MemoryRecallMetric, MemoryPrecisionMetric,
                       MemoryHelpfulnessMetric, MemoryContinuityMetric,
                       MemoryIntrusivenessMetric]:
        metric = MetricCls()
        # M4 needs precompute
        if hasattr(metric, 'precompute') and MetricCls == MemoryContinuityMetric:
            metric.precompute([result])
        score = metric.score(case, result)
        assert 0.0 <= score.score <= 1.0
        assert score.category == "quality"
```

#### TI-7: MemorySummary populated correctly with enriched fields

```python
def test_memory_summary_enriched():
    """MemorySummary includes metric counts after scoring."""
    # Verify the dataclass accepts new fields
    from evaluation.runner.models import MemorySummary

    summary = MemorySummary(
        enabled=True,
        user_id="eval-user-test1234",
        session_mode="sequential",
        memory_metrics_total=4,
        memory_metrics_passed=3,
        memory_metrics_names=[
            "memory_recall", "memory_precision",
            "memory_helpfulness", "memory_continuity",
            "memory_intrusiveness",
        ],
    )
    assert summary.memory_metrics_total == 4
    assert summary.memory_metrics_passed == 3
    assert len(summary.memory_metrics_names) == 5
```

**Estimated effort:** 45 min. 7 test cases, 1 new file.

---

## 7. Task 5: Final Validation

### 7.1 Run Full Test Suite

```bash
pytest backend/tests/test_evaluation/test_memory_metrics.py \
       backend/tests/test_evaluation/test_memory_helpfulness.py \
       backend/tests/test_evaluation/test_memory_intrusiveness.py \
       backend/tests/test_evaluation/test_memory_continuity.py \
       backend/tests/test_metrics/test_memory_integration.py \
       -v
```

**Expected:** 65 tests pass (58 existing + 7 new).

### 7.2 Regression Check

```bash
pytest backend/tests/test_evaluation/ -v -x
```

**Expected:** All previously passing tests still pass.

### 7.3 AC Verification

Verify all 8 DM-5 §6 acceptance criteria:

| AC | Requirement | Verification Method |
|----|-----------|-------------------|
| AC-1 | All 5 implement Metric interface | `test_all_memory_metrics_resolve` (TI-1) |
| AC-2 | Skip gracefully without benchmark data | Existing M1/M2 skip tests |
| AC-3 | Thresholds frozen | `test_default_thresholds_frozen` (TI-4) |
| AC-4 | memory_enabled=False unchanged | `test_memory_disabled_excludes_metrics` (TI-2) |
| AC-5 | memory_enabled=True resolves memory metrics | `test_all_memory_metrics_resolve` (TI-1) |
| AC-6 | memory_thresholds overrides work | `test_memory_threshold_override` (TI-3) |
| AC-7 | Scale normalization correct | Existing M3/M4 normalization tests |
| AC-8 | M4 precompute groups by session | Existing M4 precompute tests |

### 7.4 Boundary Checks

```bash
# HTTP boundary
grep -rn "from services\.\|from engine\.\|from db\." backend/evaluation/metrics/memory/
# Expected: No matches

# No M2 infrastructure changes
git diff --stat main -- backend/evaluation/memory/ backend/api/eval.py backend/evaluation/runner/executor.py backend/config/settings.py
# Expected: Zero changes to M2 infrastructure files
```

**Estimated effort:** 20 min.

---

## 8. File Manifest

### Modified Files

| File | Changes | Effort |
|------|---------|--------|
| `backend/evaluation/metrics/memory/memory_recall.py` | Add `__init__(self, threshold=None)` | 5 min |
| `backend/evaluation/metrics/memory/memory_precision.py` | Add `__init__(self, threshold=None)` | 5 min |
| `backend/evaluation/metrics/memory/memory_helpfulness.py` | Add `__init__(self, threshold=None)` | 5 min |
| `backend/evaluation/metrics/memory/memory_continuity.py` | Add `threshold` param to existing `__init__` | 5 min |
| `backend/evaluation/metrics/memory/memory_intrusiveness.py` | Add `__init__(self, threshold=None)` | 5 min |
| `backend/evaluation/runner/pipeline.py` | Fix NB-J-1 + threshold wiring + `_build_memory_summary()` enrichment | 35 min |
| `backend/evaluation/runner/models.py` | Add 3 fields to `MemorySummary` | 5 min |

### New Files

| File | Purpose | Effort |
|------|---------|--------|
| `backend/tests/test_metrics/__init__.py` | Package init | 1 min |
| `backend/tests/test_metrics/test_memory_integration.py` | 7 integration tests | 45 min |

### Untouched (Verified by Contract)

| Component | Files |
|-----------|-------|
| M2 infrastructure | `evaluation/memory/models.py`, `client.py`, `seeder.py` |
| Eval API | `api/eval.py`, `api/router.py` |
| Executor | `evaluation/runner/executor.py` |
| Config | `config/settings.py` |
| M1–M5 scoring algorithms | `score()` methods in all 5 metric files |
| Existing tests | All 58 tests in `test_evaluation/` directory |

### Total: 7 modified files + 2 new files. 3h estimated.

---

## 9. Definition of Done

### Code

- [ ] NB-J-1 fixed: `_memory_user_id` stored in `_seed()`, reused in `_cleanup_seed_memories()` and `_build_memory_summary()`
- [ ] All 5 metrics accept optional `threshold` constructor parameter
- [ ] `_resolve_metrics()` wires `memory_thresholds` overrides to memory metrics
- [ ] `_resolve_metrics()` wires `thresholds` overrides to general metrics (existing capability; ensure not broken)
- [ ] `MemorySummary` has `memory_metrics_total`, `memory_metrics_passed`, `memory_metrics_names` fields
- [ ] `_build_memory_summary()` accepts optional `results` parameter and computes memory metric stats
- [ ] `_report()` passes `results` to `_build_memory_summary()`
- [ ] All imports clean — no backend module imports in evaluation code
- [ ] `memory_thresholds={}` (default) → all 5 metrics use frozen taxonomy thresholds

### Tests

- [ ] `backend/tests/test_metrics/__init__.py` created
- [ ] `backend/tests/test_metrics/test_memory_integration.py` with ≥ 7 test cases
- [ ] TI-1: All 5 metrics resolve from registry
- [ ] TI-2: memory_enabled=False excludes memory metrics
- [ ] TI-3: memory_thresholds override flows through
- [ ] TI-4: Default thresholds match frozen taxonomy
- [ ] TI-5: NB-J-1 user_id consistency (or structural verification)
- [ ] TI-6: All 5 metrics score on mock data
- [ ] TI-7: MemorySummary enriched fields accepted

### Verification

- [ ] `pytest backend/tests/test_evaluation/test_memory_*.py backend/tests/test_metrics/test_memory_integration.py -v` — all pass
- [ ] `pytest backend/tests/test_evaluation/ -v -x` — zero regression
- [ ] HTTP boundary: `grep -rn "from services\.\|from engine\.\|from db\." backend/evaluation/metrics/memory/` → no matches
- [ ] M2 infrastructure: zero changes to `evaluation/memory/`, `api/eval.py`, `executor.py`, `settings.py`
- [ ] All 8 DM-5 acceptance criteria verified
- [ ] `memory_enabled=False` pipeline run produces zero memory metrics in report
- [ ] `memory_thresholds={}` (default) → frozen taxonomy thresholds used

---

## 10. Deferred Items

These are explicitly excluded from M3 PR-4 scope. They remain tracked for future sprints:

| ID | Issue | Priority | Target |
|----|-------|----------|--------|
| NB-3 | `memory_mode="disabled"` escape hatch in `_seed()` | P2 | Sprint 5.2 |
| NB-4 | `client.list_memories()` calls `GET /eval/memory/seed` — no server handler | P3 | Sprint 5.2 |
| NB-5 | `MemorySeed` missing stable `id` field per 10 §3.1 | P3 | Sprint 5.2 |
| NB-H-1 | `RetrievalResult` uses `l3_memories`/`l2_memories` (not `l3_injected`/`l2_injected`) | P4 | Future |
| — | Benchmark dataset with `memory_expectations` | — | DM-6+ |
| — | LLM Judge scoring for M3, M4 | — | v1.0 |
| — | A/B comparison for M3 | — | v1.0 |

---

## 11. Frozen Contract

### Non-Negotiable

| Item | Constraint |
|------|-----------|
| No M1–M5 algorithm changes | `score()` methods untouched |
| No M2 infrastructure changes | `evaluation/memory/`, `api/eval.py`, `executor.py`, `settings.py` — zero changes |
| No pipeline redesign | Same `_build_registry()` + `_resolve_metrics()` + `_evaluate()` flow |
| Frozen thresholds as defaults | `memory_thresholds={}` → class defaults (0.70/0.65/0.625/0.625/0.70) |
| HTTP boundary | Zero backend imports in evaluation code |
| `memory_enabled=False` unchanged | Identical behavior to pre-M3 |
| NB-J-1 fixed | No divergent user_id |
| MetricScore 0.0–1.0 | All scores pass base class validation |

### Configurable (Team Discretion)

| Item | Default | Notes |
|------|---------|-------|
| Test fixture data | Per mock specs in §6 | Add edge cases; must cover all 5 metrics |
| Integration test count | ≥ 7 | More is better |
| MemorySummary field ordering | As in §5.1 | Add debug fields if helpful |

---

## Sign-off

```
DM-5E M3 PR-4 Integration — Final Implementation Contract

Status: FROZEN — Ready for Implementation

PR-4 scope:
  T1: NB-J-1 fix (3 lines)
  T2: Threshold wiring (5 metrics + pipeline)
  T3: MemorySummary enrichment (model + pipeline)
  T4: Integration tests (7 cases)
  T5: Final validation

Estimated: 3h · 7 modified files · 2 new files

CTO / Design Authority
Date: 2026-07-21

PR-4: Authorized
```

---

> M3 began with a frozen contract and five metrics on paper.
> After three PRs and fifty-eight tests, four metrics live.
> The fifth — M4 Continuity ★ — is ready to answer the question.
>
> PR-4 is the final wire: thresholds, summary, integration, validation.
> No new algorithms. No infrastructure redesign. Just making sure
> everything connects and the report tells the full story.
>
> Three hours. Seven files. The last piece of Sprint 5.1.
