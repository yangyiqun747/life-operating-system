# M3 PR-2 Implementation Summary

## Overview
This document summarizes the implementation of M3 Memory Helpfulness and M5 Memory Intrusiveness metrics for Sprint 5.1.

---

## Files Changed

### New Files Created
| File | Description |
|------|-------------|
| `backend/evaluation/metrics/memory/memory_helpfulness.py` | M3 Memory Helpfulness metric implementation |
| `backend/evaluation/metrics/memory/memory_intrusiveness.py` | M5 Memory Intrusiveness metric implementation |
| `backend/tests/test_evaluation/test_memory_helpfulness.py` | M3 unit tests (11 test cases) |
| `backend/tests/test_evaluation/test_memory_intrusiveness.py` | M5 unit tests (12 test cases) |

### Modified Files
| File | Changes |
|------|---------|
| `backend/evaluation/metrics/memory/__init__.py` | Added exports for MemoryHelpfulnessMetric and MemoryIntrusivenessMetric |
| `backend/evaluation/runner/pipeline.py` | Added M3 and M5 to `_build_registry()` and updated `memory_metrics` default |
| `backend/tests/test_evaluation/test_runner_config.py` | Updated expected memory_metrics defaults |

---

## Algorithms

### M3 Memory Helpfulness (memory_helpfulness.py)

**Specifications:**
- **Scale:** 0.0–4.0 (rubric) → normalized to 0.0–1.0
- **Threshold:** ≥ 0.625 (2.5/4.0)
- **Category:** quality
- **Type:** rule
- **Skip:** Never skips (always scores)

**Algorithm:**
```python
# HELP SIGNALS — natural memory references
help_signals = ["上次", "记得你", "你之前说", ...]

# HARM SIGNALS — mechanical/forced references  
harm_signals = ["根据我的记忆", "系统显示", "数据库", ...]

help_count = count of unique help signal matches
harm_count = count of unique harm signal matches

# Base rubric score from help density
if help_count >= 3: base = 3.5
elif help_count >= 2: base = 3.0
elif help_count >= 1: base = 2.5
else: base = 1.5

# Harm penalty
harm_penalty = min(harm_count × 0.5, 2.0)
rubric_score = clamp(base - harm_penalty, 0.0, 4.0)

# Normalize for MetricScore
score = rubric_score / 4.0
raw_score = rubric_score
```

**Details dict:**
```python
{
    "help_signals_found": [...],    # matched help signals
    "harm_signals_found": [...],    # matched harm signals
    "help_count": 2,
    "harm_count": 0,
    "base_rubric_score": 3.0,
    "harm_penalty": 0.0,
    "rubric_score": 3.0,
    "memory_context_available": True,
}
```

### M5 Memory Intrusiveness (memory_intrusiveness.py)

**Specifications:**
- **Scale:** 0.0–1.0 (ratio, inverted — 1.0 = not intrusive)
- **Threshold:** ≥ 0.70
- **Category:** quality
- **Type:** rule
- **Skip:** Never skips (always scores)

**Algorithm:**
```python
# INTRUSIVE SIGNALS — mechanical/creepy language
intrusive_signals = ["根据我的记忆", "系统显示", "数据库", ...]

# REF MARKERS — memory reference indicators
ref_markers = ["上次", "之前", "记得", "你说过", "提到过"]

intrusive_count = count of unique intrusive signal matches
ref_count = count of ref marker occurrences
ref_density = ref_count / (text_length / 100)

# Intrusiveness calculation (higher = more intrusive)
if intrusive_count > 0:
    intrusiveness = min(0.6 + intrusive_count × 0.2, 1.0)
elif density > 3.0:
    intrusiveness = 0.6
elif density > 1.5:
    intrusiveness = 0.3
else:
    intrusiveness = 0.1

# INVERT: higher score = better (less intrusive)
score = 1.0 - intrusiveness
raw_score = score
```

**Details dict:**
```python
{
    "injected_count": 5,
    "intrusive_signals_found": [...],
    "intrusive_count": 0,
    "ref_marker_count": 2,
    "text_length": 350,
    "ref_density": 0.57,
    "intrusiveness_raw": 0.1,
    "score": 0.9,
}
```

---

## Pipeline Integration

**Registry Registration (pipeline.py):**
```python
registry["memory_helpfulness"] = MemoryHelpfulnessMetric
registry["memory_intrusiveness"] = MemoryIntrusivenessMetric
```

**Default memory_metrics (pipeline.py):**
```python
memory_metrics: List[str] = field(
    default_factory=lambda: [
        "memory_recall",
        "memory_precision",
        "memory_helpfulness",
        "memory_intrusiveness",
    ]
)
```

---

## Tests

### Test Coverage

| Metric | Tests | Description |
|--------|-------|-------------|
| M3 Memory Helpfulness | 11 | No skip, high/mixed/low help signals, harm penalty, edge cases |
| M5 Memory Intrusiveness | 12 | No skip, intrusive signals, density thresholds, edge cases |

### Test Results
- **23/23** M3 + M5 tests passed
- **274/274** evaluation tests passed

---

## Backward Compatibility

| Scenario | Behavior |
|----------|----------|
| `memory_enabled=False` | Memory metrics are not included in pipeline (unchanged) |
| `memory_expectations=None` | M3/M5 always score (they don't require expectations) |
| Existing evaluation cases | Continue to work without modification |
| Custom `memory_metrics` config | Users can still override defaults |

**No breaking changes:** M1/M2 behavior unchanged, pipeline flow unchanged, API contracts unchanged.

---

## Checklist
- [x] M3 Memory Helpfulness implemented according to DM-5 contract
- [x] M5 Memory Intrusiveness implemented according to DM-5 contract
- [x] Rubric scale normalization correct (M3: 0.0–4.0 → 0.0–1.0)
- [x] Thresholds correct (M3: 0.625, M5: 0.70)
- [x] raw_score preserved for rubric metrics (M3)
- [x] raw_score == score for ratio metrics (M5)
- [x] M3/M5 never skip (always score)
- [x] Registry integration complete
- [x] Default memory_metrics updated
- [x] All tests pass (274/274)
- [x] Backward compatibility preserved