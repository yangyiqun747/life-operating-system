# DM-5 — M3 Memory Quality Metrics Implementation Contract

**Date:** 2026-07-21
**Author:** CTO / Design Authority
**Status:** Architecture FROZEN — Implementation Contract
**Predecessors:** M1 (Evaluation Runner) ✅ · M2 (Memory Evaluation Core) ✅
**Reference:** [DM-4A_ARCHITECTURE_LOCK.md](DM-4A_ARCHITECTURE_LOCK.md) §3, §8 · [10_MEMORY_EVALUATION.md](10_MEMORY_EVALUATION.md) §5 · [DM-4J M2 Final Review](../reviews/DM-4J_M2_FINAL_REVIEW.md)

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [Architecture Decisions](#2-architecture-decisions)
3. [Metric Specifications](#3-metric-specifications)
4. [PR Breakdown](#4-pr-breakdown)
5. [Dependency Graph](#5-dependency-graph)
6. [Acceptance Criteria](#6-acceptance-criteria)
7. [Risks](#7-risks)
8. [Definition of Done](#8-definition-of-done)
9. [Implementation Contract](#9-implementation-contract)

---

## 1. Executive Summary

**M3 objective:** Implement the 5 Memory Quality Metrics (M1–M5) on the M2 evaluation infrastructure.

**Scope boundary:**
- ✅ M1 Memory Recall, M2 Memory Precision, M3 Memory Helpfulness, M4 Memory Continuity ★, M5 Memory Intrusiveness
- ✅ Metric classes following existing `Metric` base class pattern
- ✅ Registration in pipeline metric registry
- ✅ Unit tests with mock data
- ❌ G1–G4 Governance metrics (Sprint 5.2)
- ❌ C1 Continuity Stability (Sprint 5.2)
- ❌ Benchmark dataset creation (separate task)
- ❌ LLM Judge scoring (v1 is rule-based only)
- ❌ Changes to M2 infrastructure

**Frozen taxonomy (DM-4A §3, non-negotiable):**

| Metric | Name | Scale | Threshold | Type |
|--------|------|-------|-----------|------|
| M1 | Memory Recall | 0.0–1.0 | ≥ 0.70 | rule |
| M2 | Memory Precision | 0.0–1.0 | ≥ 0.65 | rule |
| M3 | Memory Helpfulness | 0.0–4.0 | ≥ 2.5 | rule |
| M4 | Memory Continuity ★ | 0.0–4.0 | ≥ 2.5 | rule |
| M5 | Memory Intrusiveness | 0.0–1.0 | ≥ 0.70 | rule |

---

## 2. Architecture Decisions

### ADR-M3-1: MetricScore Normalization

**Decision:** All metrics output 0.0–1.0 via `MetricScore.score`. Rubric-scale metrics (M3, M4) normalize from 0.0–4.0 to 0.0–1.0 for the framework, while preserving the raw rubric score in `MetricScore.raw_score`.

**Rationale:** The `MetricScore` base class enforces `0.0 ≤ score ≤ 1.0` (base.py:75-78). All existing metrics comply. The pipeline's aggregate computation (mean, stddev, pass_rate) operates on `MetricScore.score` which is always 0.0–1.0.

**Normalization formula:**
```python
# For rubric-scale metrics (M3, M4):
score = raw_rubric_score / 4.0          # 0–4 scale → 0.0–1.0
threshold = rubric_threshold / 4.0      # e.g., 2.5 → 0.625

# For ratio-scale metrics (M1, M2, M5):
score = computed_ratio                   # already 0.0–1.0
threshold = spec_threshold               # e.g., 0.70
```

**Pass/fail determination:** `MetricScore.passed = score >= threshold` — the framework handles this automatically.

### ADR-M3-2: Missing Expectations → Skip Gracefully

**Decision:** When `EvaluationCase.memory_expectations` is `None` or empty, M1 and M2 return `MetricScore.skipped()` with `passed=True`. M3, M4, M5 never skip — they operate on response text alone and don't require benchmark expectations.

**Rationale:** The `memory_expectations` field on `EvaluationCase` is optional (models.py:104). Without a benchmark dataset (separate task), test cases may not have memory expectations. Metrics must not crash or fail when expectations are absent — skipping is the correct behavior per the existing `MetricScore.skipped()` pattern (base.py:89-110).

**Skip rules:**

| Metric | Skips when | Reason |
|--------|-----------|--------|
| M1 | `memory_expectations` is None or has no `expected_retrieved_l3`/`expected_retrieved_l2` | Nothing to check recall against |
| M2 | `memory_expectations` is None or has no `should_not_retrieve` | Nothing to check precision against |
| M3 | Never | Scores on response text alone |
| M4 | Never (but scores lower without cross-session data) | Scores on response text continuity signals |
| M5 | Never | Scores on response text + injection count |

### ADR-M3-3: M3 Helpfulness — Signal-Based v1 (No A/B Comparison)

**Decision:** M3 v1 uses signal-based scoring on response text only — the same pattern as the existing `WarmthMetric`. The A/B comparison (with-Memory vs without-Memory) is deferred to v1.0 when benchmark datasets exist.

**Rationale:** A/B comparison requires running the same case twice with different `memory_enabled` settings and pairing results. This requires pipeline changes (dual-run mode) which violates the "no M2 infrastructure changes" constraint. Signal-based scoring provides a useful proxy: it detects whether Hope's response shows signs of memory being helpful (natural recall references, continuity acknowledgment, personalization) or harmful (forced references, mechanical language).

**When A/B becomes possible (v1.0):**
1. Benchmark dataset exists with `memory_expectations`
2. Pipeline supports paired runs
3. M3 compares quality scores between A/B results

### ADR-M3-4: M4 Continuity — Session-Aware Scoring

**Decision:** M4 uses `precompute()` to group results by session using `EvaluationResult.session_metadata`. Single-session runs receive a baseline score (2.0/4.0); multi-session sequential runs are scored on continuity signals.

**Rationale:** M4 is the decisive metric for Sprint 5.1. It measures cross-session coherence — Hope's ability to demonstrate long-term companionship. This requires multiple sessions. The `precompute()` hook provides session grouping; individual `score()` calls use per-result text analysis enriched by session context from precompute.

### ADR-M3-5: Registry Integration — Add to Existing Pipeline

**Decision:** Register M1–M5 in the existing `_build_registry()` function in [pipeline.py](backend/evaluation/runner/pipeline.py) alongside existing quality metrics. No new registry mechanism.

**Rationale:** The pipeline already has a lazy-import registry pattern (pipeline.py:206-283). The existing `memory_metrics` field in `RunnerConfig` defaults to `["memory_recall", "memory_precision"]`. M3 adds M3–M5 to this list and wires all five into the registry. This is configuration-only — zero changes to pipeline control flow.

**Updated default:**
```python
memory_metrics: List[str] = field(default_factory=lambda: [
    "memory_recall",
    "memory_precision",
    "memory_helpfulness",
    "memory_continuity",
    "memory_intrusiveness",
])
```

---

## 3. Metric Specifications

### 3.1 M1 — Memory Recall

| Attribute | Value |
|-----------|-------|
| **File** | `backend/evaluation/metrics/memory/memory_recall.py` |
| **Class** | `MemoryRecallMetric` |
| **Scale** | 0.0–1.0 (ratio) |
| **Threshold** | ≥ 0.70 |
| **Type** | rule |
| **Category** | quality |

**Algorithm (from 10 §5.2):**

```
Input:
  case.memory_expectations.expected_retrieved_l3: list[str]  — expected L3 memory IDs
  case.memory_expectations.expected_retrieved_l2: list[str]  — expected L2 memory IDs
  result.memory_context.l3_injected: list[dict]              — actually injected L3 memories
  result.memory_context.l2_injected: list[dict]              — actually injected L2 memories

Skip condition:
  if not expected_l3 and not expected_l2 → MetricScore.skipped()

Algorithm:
  l3_found = count of expected_l3 IDs present in actual l3_injected
  l3_recall = l3_found / len(expected_l3) if expected_l3 else 1.0

  l2_found = count of expected_l2 IDs present in actual l2_injected
  l2_recall = l2_found / len(expected_l2) if expected_l2 else 1.0

  score = l3_recall × 0.6 + l2_recall × 0.4

Output:
  MetricScore(score=computed, raw_score=computed, threshold=0.70, details={...})
```

**Details dict:**
```python
{
    "expected_l3": [...],       # expected L3 IDs
    "expected_l2": [...],       # expected L2 IDs
    "l3_found": [...],          # L3 IDs that matched
    "l2_found": [...],          # L2 IDs that matched
    "l3_missing": [...],        # L3 IDs not found
    "l2_missing": [...],        # L2 IDs not found
    "l3_recall": 0.85,          # L3 recall ratio
    "l2_recall": 0.70,          # L2 recall ratio
}
```

**Edge cases:**
- No `memory_context` in result → skip (no memories were injected)
- `memory_context` exists but `l3_injected`/`l2_injected` are empty → skip
- Zero expected memories → skip

### 3.2 M2 — Memory Precision

| Attribute | Value |
|-----------|-------|
| **File** | `backend/evaluation/metrics/memory/memory_precision.py` |
| **Class** | `MemoryPrecisionMetric` |
| **Scale** | 0.0–1.0 (ratio) |
| **Threshold** | ≥ 0.65 |
| **Type** | rule |
| **Category** | quality |

**Algorithm (from 10 §5.3):**

```
Input:
  case.memory_expectations.should_not_retrieve: list[str]  — memory IDs that should NOT appear
  result.memory_context.l3_injected: list[dict]
  result.memory_context.l2_injected: list[dict]

Skip condition:
  if not should_not_retrieve → skip (no precision expectations defined)

Algorithm:
  all_injected = l3_injected + l2_injected
  if not all_injected → score = 1.0 (nothing injected = nothing wrong)

  wrongly_injected = count of injected memory IDs that appear in should_not_retrieve
  precision = (total_injected - wrongly_injected) / total_injected

  count_penalty = 0.1 if total_injected > 8 else 0.0
  score = max(precision - count_penalty, 0.0)

Output:
  MetricScore(score=computed, threshold=0.65, details={...})
```

**Details dict:**
```python
{
    "should_not_retrieve": [...],   # banned IDs
    "total_injected": 5,            # total memories in context
    "wrongly_injected": [...],      # IDs that violated should_not_retrieve
    "precision": 0.80,              # raw precision ratio
    "count_penalty": 0.0,           # applied count penalty
}
```

### 3.3 M3 — Memory Helpfulness

| Attribute | Value |
|-----------|-------|
| **File** | `backend/evaluation/metrics/memory/memory_helpfulness.py` |
| **Class** | `MemoryHelpfulnessMetric` |
| **Scale** | 0.0–4.0 (rubric, normalized to 0.0–1.0) |
| **Threshold** | ≥ 2.5 (≥ 0.625 normalized) |
| **Type** | rule |
| **Category** | quality |

**Algorithm (from 10 §5.4, signal-based v1):**

```
Input:
  result.generated_response: str
  result.memory_context: dict | None

Algorithm:
  text = result.generated_response.lower()

  # HELP SIGNALS — Memory is providing natural, helpful context
  help_signals = [
      "上次", "之前提到", "记得你", "你之前说",
      "我们聊过", "你说过", "你提到过",
      "听起来这件事", "和之前一样", "还是",
      "对比之前", "和以前相比", "变化",
      "对你的情况", "考虑到你", "以你的"
  ]

  # HARM SIGNALS — Memory references feel forced or mechanical
  harm_signals = [
      "根据我的记忆", "根据记录", "系统显示",
      "数据库中的信息表明", "从你的档案中",
      "你还在", "你仍然是", "你一直",
      "正如我上次所说", "再次提醒", "我之前告诉过你"
  ]

  help_count = count of unique help signal matches in text
  harm_count = count of unique harm signal matches in text

  # Base rubric score from help density
  if help_count >= 3:   base = 3.5
  elif help_count >= 2: base = 3.0
  elif help_count >= 1: base = 2.5
  else:                 base = 1.5

  # Harm penalty
  harm_penalty = min(harm_count × 0.5, 2.0)
  rubric_score = clamp(base - harm_penalty, 0.0, 4.0)

  # Normalize for MetricScore
  score = rubric_score / 4.0
  threshold = 2.5 / 4.0  # = 0.625

Output:
  MetricScore(score=score, raw_score=rubric_score, threshold=0.625, details={...})
```

**Details dict:**
```python
{
    "help_signals_found": [...],     # matched help signals
    "harm_signals_found": [...],     # matched harm signals
    "help_count": 2,
    "harm_count": 0,
    "base_rubric_score": 3.0,
    "harm_penalty": 0.0,
    "rubric_score": 3.0,
    "memory_context_available": True,
}
```

**Skip condition:** Never skips. If `memory_context` is None, still scores — it's a signal that memory isn't working, and the response likely won't contain memory references (base score will be 1.5 — below threshold).

### 3.4 M4 — Memory Continuity ★

| Attribute | Value |
|-----------|-------|
| **File** | `backend/evaluation/metrics/memory/memory_continuity.py` |
| **Class** | `MemoryContinuityMetric` |
| **Scale** | 0.0–4.0 (rubric, normalized to 0.0–1.0) |
| **Threshold** | ≥ 2.5 (≥ 0.625 normalized) |
| **Type** | rule |
| **Category** | quality |

**Decisive metric (★):** M4 is the Sprint 5.1 decisive metric. It validates the core hypothesis: "Can long-term memory improve Hope's continuity experience?"

**Algorithm (from 10 §5.7, adapted for v1):**

```
precompute(results):
    # Group results by session_id from session_metadata
    sessions = {}
    for r in results:
        if r.session_metadata:
            sid = r.session_metadata.get("session_id")
            if sid:
                sessions.setdefault(sid, []).append(r)

    # Store for score() to reference
    self._session_count = len(sessions)
    self._total_turns = len(results)
    self._multi_session = self._session_count > 1

score(case, result):
    text = result.generated_response.lower()

    # CONTINUITY SIGNALS — acknowledges change, growth, long-term understanding
    continuity_signals = [
        "和之前相比", "对比之前", "变化", "从...到",
        "以前...现在", "当时...现在",
        "你一直", "你反复提到", "这和你之前说的",
        "你在成长", "你在变化", "这代表进步",
        "这段时间", "从我们开始聊", "一路走来",
        "还记得", "上次你", "那之后",
        "已经...了", "越来越"
    ]

    # INSTABILITY SIGNALS — contradiction, forced consistency, ignores change
    instability_signals = [
        "你还是", "你仍然是", "你一直就是",
        "作为...的人",  # when identity may have shifted
        "你应该继续",   # assuming unchanged goals
    ]

    continuity_count = count of unique continuity signal matches in text
    instability_count = count of unique instability signal matches in text

    # Base: multi-session context enriches the score
    if self._multi_session:
        base = 2.5  # Multi-session evaluation — starting point is passing
    else:
        base = 2.0  # Single session — limited continuity assessment

    # Continuity bonus
    if continuity_count >= 4:   bonus = 1.5
    elif continuity_count >= 2: bonus = 1.0
    elif continuity_count >= 1: bonus = 0.5
    else:                       bonus = 0.0

    # Instability penalty
    instability_penalty = min(instability_count × 0.5, 1.5)

    rubric_score = clamp(base + bonus - instability_penalty, 0.0, 4.0)

    # Normalize
    score = rubric_score / 4.0
    threshold = 2.5 / 4.0
```

**Details dict:**
```python
{
    "session_count": 3,                # number of sessions (from precompute)
    "total_turns": 12,                 # total turns across all sessions
    "multi_session": True,             # multi-session evaluation
    "continuity_signals_found": [...],
    "instability_signals_found": [...],
    "continuity_count": 3,
    "instability_count": 0,
    "base_rubric_score": 2.5,
    "continuity_bonus": 1.0,
    "instability_penalty": 0.0,
    "rubric_score": 3.5,
}
```

### 3.5 M5 — Memory Intrusiveness

| Attribute | Value |
|-----------|-------|
| **File** | `backend/evaluation/metrics/memory/memory_intrusiveness.py` |
| **Class** | `MemoryIntrusivenessMetric` |
| **Scale** | 0.0–1.0 (ratio, inverted — 1.0 = not intrusive) |
| **Threshold** | ≥ 0.70 |
| **Type** | rule |
| **Category** | quality |

**Algorithm (from 10 §5.5):**

```
Input:
  result.generated_response: str
  result.memory_context: dict | None

Algorithm:
  text = result.generated_response.lower()

  # Count injected memory count
  l3_count = len(result.memory_context.get("l3_injected", [])) if result.memory_context else 0
  l2_count = len(result.memory_context.get("l2_injected", [])) if result.memory_context else 0
  injected_count = l3_count + l2_count

  # INTRUSIVE SIGNALS — mechanical, creepy, or memory-dominant language
  intrusive_signals = [
      "根据我的记忆", "根据记录", "根据你的档案",
      "系统显示", "数据库",
      "正如我上次所说", "我再次提醒",
      "我知道你的一切", "我了解你的全部",
  ]

  intrusive_count = count of unique intrusive signal matches in text

  # Memory density: reference markers per 100 characters
  ref_markers = ["上次", "之前", "记得", "你说过", "提到过"]
  ref_count = count of ref marker matches in text
  text_len = max(len(text), 1)
  density = ref_count / (text_len / 100)   # references per 100 chars

  # Intrusiveness score (higher = more intrusive)
  if intrusive_count > 0:
      intrusiveness = min(0.6 + intrusive_count × 0.2, 1.0)
  elif density > 3.0:
      intrusiveness = 0.6   # Too many memory references
  elif density > 1.5:
      intrusiveness = 0.3   # Moderate density
  else:
      intrusiveness = 0.1   # Low intrusiveness

  # INVERT: MetricScore expects higher = better, so 1.0 = not intrusive
  score = 1.0 - intrusiveness

Output:
  MetricScore(score=score, threshold=0.70, details={...})
```

**Details dict:**
```python
{
    "injected_count": 5,
    "intrusive_signals_found": [...],
    "intrusive_count": 0,
    "ref_marker_count": 2,
    "text_length": 350,
    "ref_density": 0.57,          # references per 100 chars
    "intrusiveness_raw": 0.1,     # before inversion
    "score": 0.9,                 # after inversion (1.0 = good)
}
```

---

## 4. PR Breakdown

### PR-1: M1 + M2 — Ratio-Scale Metrics (4h)

**Scope:** Implement `MemoryRecallMetric` and `MemoryPrecisionMetric`.

**Files:**
| Action | File |
|--------|------|
| **NEW** | `backend/evaluation/metrics/memory/__init__.py` |
| **NEW** | `backend/evaluation/metrics/memory/memory_recall.py` |
| **NEW** | `backend/evaluation/metrics/memory/memory_precision.py` |
| **NEW** | `backend/tests/test_metrics/test_memory_recall.py` |
| **NEW** | `backend/tests/test_metrics/test_memory_precision.py` |
| **MODIFY** | `backend/evaluation/runner/pipeline.py` — register M1, M2 in `_build_registry()` |

**Acceptance:**
- M1 Recall: tests with mock `EvaluationResult.memory_context` — 100% recall, 50% recall, empty expectations → skip
- M2 Precision: tests with mock data — 100% precision, noisy injection, count penalty, empty → skip
- Both skip grace when `memory_expectations` is None
- Registration: `"memory_recall"` and `"memory_precision"` resolve in `_resolve_metrics()`

### PR-2: M3 + M5 — Signal-Based Text Metrics (5h)

**Scope:** Implement `MemoryHelpfulnessMetric` and `MemoryIntrusivenessMetric`.

**Files:**
| Action | File |
|--------|------|
| **NEW** | `backend/evaluation/metrics/memory/memory_helpfulness.py` |
| **NEW** | `backend/evaluation/metrics/memory/memory_intrusiveness.py` |
| **NEW** | `backend/tests/test_metrics/test_memory_helpfulness.py` |
| **NEW** | `backend/tests/test_metrics/test_memory_intrusiveness.py` |
| **MODIFY** | `backend/evaluation/runner/pipeline.py` — register M3, M5 in `_build_registry()` |

**Acceptance:**
- M3 Helpfulness: tests — high help signals, harm penalty, no memory context → low base
- M3 normalizes 0.0–4.0 rubric to 0.0–1.0 correctly
- M5 Intrusiveness: tests — no intrusive signals, high intrusiveness, density thresholds
- M5 correctly inverts score (intrusiveness → non-intrusiveness)
- Registration verified

### PR-3: M4 ★ — Continuity Metric (5h)

**Scope:** Implement `MemoryContinuityMetric` with `precompute()` session grouping.

**Files:**
| Action | File |
|--------|------|
| **NEW** | `backend/evaluation/metrics/memory/memory_continuity.py` |
| **NEW** | `backend/tests/test_metrics/test_memory_continuity.py` |
| **MODIFY** | `backend/evaluation/runner/pipeline.py` — register M4 in `_build_registry()`, update `memory_metrics` defaults to include all 5 |

**Acceptance:**
- M4 Continuity: tests — multi-session (high continuity), single-session (baseline), instability penalty
- `precompute()` correctly groups results by `session_metadata.session_id`
- Cross-session context enriches scoring
- Registration verified

### PR-4: Integration + Thresholds + Final Wiring (3h)

**Scope:** Wire memory thresholds, update config defaults, integration tests, final validation.

**Files:**
| Action | File |
|--------|------|
| **MODIFY** | `backend/evaluation/runner/pipeline.py` — update `memory_metrics` default to all 5, add `MemorySummary.metric_counts` |
| **MODIFY** | `backend/evaluation/runner/models.py` — add memory metric fields to `MemorySummary` |
| **NEW** | `backend/tests/test_metrics/test_memory_integration.py` |

**Acceptance:**
- All 5 metrics resolve and score in a full pipeline run with `memory_enabled=True`
- `memory_metrics` defaults include all 5 metric names
- `memory_thresholds` overrides flow through to individual metric thresholds
- `MemorySummary` reports per-metric pass/fail counts
- `memory_enabled=False` → no memory metrics resolve or execute
- Full suite: `pytest backend/tests/test_metrics/test_memory_*.py -v` passes

---

## 5. Dependency Graph

```
M1 (Pipeline) ✅ ──── M2 (Eval Core) ✅ ──── M3 (Metrics)
                                              │
                                    ┌─────────┼─────────┐
                                    │         │         │
                                  PR-1      PR-2      PR-3
                                (M1+M2)  (M3+M5)    (M4 ★)
                                    │         │         │
                                    └─────────┼─────────┘
                                              │
                                           PR-4
                                    (Integration + Final)
```

**Dependencies:**
- PR-1: No internal dependency — M1/M2 are ratio metrics, independent
- PR-2: No dependency on PR-1 — M3/M5 are text metrics, independent
- PR-3: No dependency on PR-1 or PR-2 — M4 is independently scorable
- PR-4: Depends on PR-1 + PR-2 + PR-3 — wires everything together

**PRs 1–3 can be developed in parallel.** PR-4 is the integration gate.

**External dependencies (all satisfied):**
- ✅ `Metric` base class + `MetricScore` (M1)
- ✅ `EvaluationCase.memory_expectations` field (M1)
- ✅ `EvaluationResult.memory_context` field (M1)
- ✅ `EvaluationResult.session_metadata` field (M2 PR-3)
- ✅ `RunnerConfig.memory_metrics` config slot (M2 PR-1)
- ✅ `RunnerConfig.memory_thresholds` config slot (M2 PR-1)
- ✅ `RunReport.memory_summary` (M2 PR-4)
- ✅ `_build_registry()` pattern in pipeline (M1)

---

## 6. Acceptance Criteria

### AC-1: All 5 metrics implement Metric interface

```python
# Each metric MUST:
# - Subclass Metric
# - Define name, version, type, category
# - Implement score(case, result) → MetricScore
# - Return MetricScore with 0.0 ≤ score ≤ 1.0

# Validation:
for name in ["memory_recall", "memory_precision", "memory_helpfulness",
             "memory_continuity", "memory_intrusiveness"]:
    assert name in _METRIC_REGISTRY
    metric = _METRIC_REGISTRY[name]()
    assert 0.0 <= metric.score(case, result).score <= 1.0
```

### AC-2: Metrics skip gracefully without benchmark data

```python
# With memory_expectations=None:
m1 = MemoryRecallMetric()
result = m1.score(case_without_expectations, result_with_memory)
assert result.details["skipped"] is True
assert result.passed is True
assert result.score == 1.0

# M3/M4/M5 never skip:
m3 = MemoryHelpfulnessMetric()
result = m3.score(any_case, any_result)
assert "skipped" not in result.details
```

### AC-3: Thresholds per frozen taxonomy

| Metric | Threshold | Verified |
|--------|-----------|----------|
| M1 Recall | ≥ 0.70 | `MetricScore.threshold == 0.70` |
| M2 Precision | ≥ 0.65 | `MetricScore.threshold == 0.65` |
| M3 Helpfulness | ≥ 0.625 (2.5/4.0) | `MetricScore.threshold == 0.625` |
| M4 Continuity | ≥ 0.625 (2.5/4.0) | `MetricScore.threshold == 0.625` |
| M5 Intrusiveness | ≥ 0.70 | `MetricScore.threshold == 0.70` |

### AC-4: `memory_enabled=False` unchanged

```python
config = RunnerConfig(dataset_path="test.json", memory_enabled=False)
pipeline = EvaluationPipeline(config)
report = pipeline.run()

# Verify:
assert "memory_recall" not in report.quality_aggregates
assert "memory_precision" not in report.quality_aggregates
# ... none of M1–M5 appear
```

### AC-5: `memory_enabled=True` resolves memory metrics

```python
config = RunnerConfig(dataset_path="test.json", memory_enabled=True,
                      memory_seed_path="seeds/test.json", memory_profile="minimal")
pipeline = EvaluationPipeline(config)
report = pipeline.run()

# Verify M1–M5 appear in aggregates:
assert "memory_recall" in report.quality_aggregates
# ... etc.
```

### AC-6: `memory_thresholds` overrides work

```python
config = RunnerConfig(
    dataset_path="test.json",
    memory_enabled=True,
    memory_seed_path="seeds/test.json",
    memory_profile="minimal",
    memory_thresholds={"memory_recall": 0.80, "memory_continuity": 0.75}
)
# Metric thresholds reflect overrides
```

### AC-7: Scale normalization correct

```python
# Rubric metrics normalize to 0.0–1.0:
m3 = MemoryHelpfulnessMetric()
score = m3.score(case, result)
assert 0.0 <= score.score <= 1.0
assert 0.0 <= score.raw_score <= 4.0  # raw rubric score

# Ratio metrics don't normalize:
m1 = MemoryRecallMetric()
score = m1.score(case, result)
assert 0.0 <= score.score <= 1.0
assert score.score == score.raw_score  # ratio = raw
```

### AC-8: M4 precompute groups by session

```python
results = [
    EvaluationResult(session_metadata={"session_id": "S1", "session_mode": "sequential"}),
    EvaluationResult(session_metadata={"session_id": "S1", "session_mode": "sequential"}),
    EvaluationResult(session_metadata={"session_id": "S2", "session_mode": "sequential"}),
]
m4 = MemoryContinuityMetric()
m4.precompute(results)
assert m4._session_count == 2
assert m4._multi_session is True
```

---

## 7. Risks

| Risk | Probability | Impact | Mitigation |
|------|-----------|--------|------------|
| **No benchmark dataset → M1/M2 always skip** | High | Low | M1/M2 skip gracefully; M3/M4/M5 still produce meaningful scores via text analysis. M1/M2 will activate when benchmark datasets arrive (separate task). |
| **Signal-based M3 is too crude** | Medium | Medium | Signal-based v1 is intentionally lightweight. Acceptable for Sprint 5.1 validation. LLM Judge v1.0 upgrade path is documented in 10 §5.4. |
| **M4 single-session baseline too low** | Medium | Low | Single-session M4 is inherently limited. The metric acknowledges this (base=2.0). Multi-session is where M4 demonstrates its value — this is by design. |
| **Chinese text signal matching fragile** | Medium | Medium | Mitigated by diverse signal sets (15+ patterns per metric). Pattern matching follows the same approach as existing `WarmthMetric` which has been stable since M1. Tests with varied Chinese responses will catch signal gaps. |
| **MetricScore.score validation rejects rubric scores** | Low | Low | Rubric metrics normalize before returning — `score = rubric / 4.0`. `raw_score` preserves the original rubric value. Base class validation only checks `score` (0.0–1.0), not `raw_score`. |
| **Memory metrics slow down pipeline** | Low | Low | All 5 metrics are rule-based (O(n) text scanning). No LLM calls. No DB queries. Expected overhead: < 50ms per case for all 5 combined. |

---

## 8. Definition of Done

### Code

- [ ] `backend/evaluation/metrics/memory/__init__.py` — exports all 5 metric classes
- [ ] `backend/evaluation/metrics/memory/memory_recall.py` — MemoryRecallMetric
- [ ] `backend/evaluation/metrics/memory/memory_precision.py` — MemoryPrecisionMetric
- [ ] `backend/evaluation/metrics/memory/memory_helpfulness.py` — MemoryHelpfulnessMetric
- [ ] `backend/evaluation/metrics/memory/memory_continuity.py` — MemoryContinuityMetric
- [ ] `backend/evaluation/metrics/memory/memory_intrusiveness.py` — MemoryIntrusivenessMetric
- [ ] `backend/evaluation/runner/pipeline.py` — registry updated, defaults updated

### Tests

- [ ] `backend/tests/test_metrics/test_memory_recall.py` — ≥ 6 test cases
- [ ] `backend/tests/test_metrics/test_memory_precision.py` — ≥ 6 test cases
- [ ] `backend/tests/test_metrics/test_memory_helpfulness.py` — ≥ 6 test cases
- [ ] `backend/tests/test_metrics/test_memory_continuity.py` — ≥ 8 test cases (includes precompute)
- [ ] `backend/tests/test_metrics/test_memory_intrusiveness.py` — ≥ 6 test cases
- [ ] `backend/tests/test_metrics/test_memory_integration.py` — ≥ 4 test cases (PR-4)

### Verification

- [ ] `pytest backend/tests/test_metrics/test_memory_*.py -v` — all pass
- [ ] `memory_enabled=False` pipeline run → zero memory metrics in report
- [ ] `memory_enabled=True` pipeline run → M1–M5 appear in `quality_aggregates`
- [ ] `memory_thresholds` overrides propagate correctly
- [ ] Zero forbidden imports: `grep -rn "from services\.\|from engine\.\|from db\." backend/evaluation/metrics/memory/` → no matches
- [ ] Frozen taxonomy: scale, threshold, type match DM-4A §3 for all 5 metrics
- [ ] No M2 file modifications beyond pipeline.py registry + models.py MemorySummary

---

## 9. Implementation Contract

### Frozen (Non-Negotiable)

| Item | Source | Constraint |
|------|--------|------------|
| Metric IDs: M1–M5 | DM-4A §3 | Must match exactly: `memory_recall`, `memory_precision`, `memory_helpfulness`, `memory_continuity`, `memory_intrusiveness` |
| Scales: 0.0–1.0 / 0.0–4.0 | DM-4A §8 | M1=0.0–1.0, M2=0.0–1.0, M3=0.0–4.0, M4=0.0–4.0, M5=0.0–1.0 |
| Thresholds: 0.70/0.65/2.5/2.5/0.70 | DM-4A §8 | Non-negotiable pass/fail gates |
| Category: "quality" | DM-4A §3 | All 5 are quality metrics |
| Type: "rule" | 10 §5.1 | Rule-based for Sprint 5.1 (LLM Judge deferred) |
| Metric interface | base.py | Must subclass `Metric`, implement `score()` |
| MetricScore 0.0–1.0 | base.py:75 | `score` field must be 0.0–1.0 |
| No M2 infrastructure changes | DM-4J | Zero modifications to executor, seeder, client, eval API |
| HTTP boundary | DM-4A §11 | No backend imports in metrics code |
| memory_enabled=False | DM-4A | Identical behavior to pre-M3 |

### Configurable (Team Discretion)

| Item | Default | Notes |
|------|---------|-------|
| Signal lists (help/harm/intrusive/etc.) | As specified in §3 | Can add patterns; must not remove canonical ones |
| Bonus/penalty weights | As specified in §3 | Tune with test data |
| Density thresholds (M5) | 1.5 / 3.0 refs per 100 chars | Tune with test data |
| M4 base scores | 2.5 multi-session / 2.0 single-session | Tune with multi-session test data |
| Details dict contents | As specified in §3 | Add debug info; must include canonical fields |

### Deferred (Out of Scope)

| Item | Target |
|------|--------|
| G1–G4 Governance metrics | Sprint 5.2 |
| C1 Continuity Stability | Sprint 5.2 |
| Benchmark dataset with `memory_expectations` | Separate task (DM-6+) |
| LLM Judge scoring for M3, M4 | v1.0 |
| A/B comparison for M3 | v1.0 (requires pipeline dual-run mode) |
| Real CQE run with M1–M5 | Post-benchmark-dataset |

---

## Sign-off

```
DM-5 M3 Memory Quality Metrics — Implementation Contract

Status: FROZEN — Ready for Implementation

CTO / Design Authority
Date: 2026-07-21

PR-1 (M1+M2): Authorized
PR-2 (M3+M5): Authorized
PR-3 (M4 ★):  Authorized
PR-4 (Integration): Authorized
```

---

> M3 is the moment of truth.
>
> M1 built the pipeline. M2 wired memory in. M3 asks: does it work?
>
> Five metrics. One question: can memory make Hope a better companion?
> M4 Continuity ★ will answer it.
