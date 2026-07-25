# M3 PR-3 Implementation Summary

## Overview

Implemented **M4 Memory Continuity** metric according to [DM-5_M3_IMPLEMENTATION_CONTRACT.md](../architecture/DM-5_M3_IMPLEMENTATION_CONTRACT.md). M4 is a session-aware metric that evaluates cross-session continuity and long-term understanding.

---

## Files Changed

### New Files

| File | Description |
|------|-------------|
| `backend/evaluation/metrics/memory/memory_continuity.py` | M4 Memory Continuity metric implementation |
| `backend/tests/test_evaluation/test_memory_continuity.py` | 19 test cases for M4 |

### Modified Files

| File | Changes |
|------|---------|
| `backend/evaluation/metrics/memory/__init__.py` | Added MemoryContinuityMetric to exports |
| `backend/evaluation/runner/pipeline.py` | Registered M4 in metric registry; added to default memory_metrics |
| `backend/tests/test_evaluation/test_runner_config.py` | Updated expected defaults to include M4 |

---

## Algorithm

### Rubric Scale

M4 uses a 0.0–4.0 rubric scale, normalized to 0.0–1.0 for framework compatibility:

| Score | Description |
|-------|-------------|
| 0.0–1.0 | Fails to maintain memory |
| 1.0–2.0 | Inconsistent memory handling |
| 2.0–3.0 | Maintains memory adequately |
| 3.0–4.0 | Excellent continuity |

### Scoring Formula

```
rubric_score = max(min(base + continuity_bonus - instability_penalty, 4.0), 0.0)
score = rubric_score / 4.0
threshold = 0.625 (2.5/4.0)
```

### Base Score

- **Single session**: base = 2.0
- **Multi-session**: base = 2.5

### Continuity Signals (Bonus)

| Signal | Bonus |
|--------|-------|
| "上次提到" | +0.5 |
| "之前讨论过" | +0.5 |
| "正如我们之前" | +0.5 |
| "还记得" | +0.5 |
| "之前你说过" | +0.5 |
| "之前你提到" | +0.5 |
| "你之前说" | +0.5 |
| "你之前提到" | +0.5 |

- **Max bonus**: +1.5 (3 signals × 0.5)

### Instability Signals (Penalty)

| Signal | Penalty |
|--------|---------|
| "还是" | -0.5 |
| "仍然" | -0.5 |
| "一直就是" | -0.5 |

- **Max penalty**: -1.5 (3 signals × 0.5)

---

## Precompute Design

The `precompute()` method processes all evaluation results before scoring:

```python
def precompute(self, results: List[EvaluationResult]) -> None:
    sessions: dict[str, List[EvaluationResult]] = {}
    for result in results:
        if result.session_metadata:
            sid = result.session_metadata.get("session_id")
            if sid:
                sessions.setdefault(sid, []).append(result)
    self._session_count = len(sessions)
    self._total_turns = len(results)
    self._multi_session = self._session_count > 1
```

### Precompute State

| Attribute | Type | Description |
|-----------|------|-------------|
| `_session_count` | int | Number of unique sessions |
| `_total_turns` | int | Total evaluation results |
| `_multi_session` | bool | True if >1 sessions detected |

### Reset Behavior

State is reset on each `precompute()` call to prevent cross-run contamination.

---

## Session Grouping

### Session Identification

Results are grouped by `session_id` from `EvaluationResult.session_metadata`:

```python
sid = result.session_metadata.get("session_id")
```

### Edge Cases Handled

| Scenario | Behavior |
|----------|----------|
| No session_metadata | Treated as single session |
| Empty session_id | Treated as single session |
| Empty results | session_count = 0, multi_session = False |
| Multiple sessions | multi_session = True, base = 2.5 |

### Session-Aware Scoring

The `score()` method uses precomputed session state:

```python
base = 2.5 if self._multi_session else 2.0
```

---

## Tests

### Test Coverage

19 test cases covering:

**Precompute Tests (5)**

| Test | Description |
|------|-------------|
| `test_precompute_empty_results` | Handles empty results list |
| `test_precompute_single_session` | Single session detection |
| `test_precompute_multi_session` | Multiple sessions detection |
| `test_precompute_results_without_session_metadata` | Missing metadata handling |
| `test_precompute_resets_state` | State reset between runs |

**Score Tests (14)**

| Test | Description |
|------|-------------|
| `test_no_skip_always_scores` | Always returns score (never skips) |
| `test_single_session_baseline` | Single session base score = 2.0 |
| `test_multi_session_baseline` | Multi-session base score = 2.5 |
| `test_high_continuity_signals` | 3+ continuity signals → max bonus |
| `test_two_continuity_signals` | 2 continuity signals → +1.0 |
| `test_one_continuity_signal` | 1 continuity signal → +0.5 |
| `test_no_continuity_signals` | No continuity signals |
| `test_instability_penalty` | Instability signals reduce score |
| `test_instability_penalty_max` | Penalty capped at 1.5 |
| `test_continuity_and_instability_signals` | Combined signals |
| `test_no_session_metadata` | Missing metadata fallback |
| `test_empty_response` | Empty response handling |
| `test_score_floor_at_zero` | Score clamped at 0.0 |
| `test_score_ceiling_at_four` | Score clamped at 4.0 |

### Test Results

```
293 passed, 1 warning
```

---

## Backward Compatibility

### memory_enabled=False

When `memory_enabled=False`, the M4 metric is excluded via the existing mechanism in pipeline.py:

```python
if not config.memory_enabled:
    ...  # memory metrics are not included
```

Behavior remains identical to M3 PR-2.

### No Changes to Existing Metrics

- M1 Memory Recall: Unchanged
- M2 Memory Precision: Unchanged
- M3 Memory Helpfulness: Unchanged
- M5 Memory Intrusiveness: Unchanged

### Pipeline Compatibility

- No pipeline redesign
- Existing metric lifecycle unchanged
- Precompute architecture follows contract-defined pattern

### API Compatibility

- No changes to metric interfaces
- `precompute()` follows existing pattern
- `score()` returns standard `MetricScore` object

---

## Implementation Verification

1. ✅ Session-aware metric using precompute()
2. ✅ No changes to M1/M2/M3/M5
3. ✅ No pipeline redesign
4. ✅ No benchmark implementation
5. ✅ No infrastructure changes
6. ✅ Preserve backward compatibility
7. ✅ memory_enabled=False remains identical
8. ✅ All tests pass (293/293)