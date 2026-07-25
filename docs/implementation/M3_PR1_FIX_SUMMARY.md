# M3 PR-1 DM-5A Fix Summary

## Overview
This document summarizes the fixes applied to M3 PR-1 to resolve DM-5A contract violations.

---

## Files Changed

### New Files Created
| File | Description |
|------|-------------|
| `backend/evaluation/metrics/memory/__init__.py` | Module init with exports |
| `backend/evaluation/metrics/memory/memory_recall.py` | M1 Memory Recall metric implementation |
| `backend/evaluation/metrics/memory/memory_precision.py` | M2 Memory Precision metric implementation |

### Modified Files
| File | Changes |
|------|---------|
| `backend/evaluation/runner/pipeline.py` | Updated `_build_registry()` imports and `_resolve_metrics()` to include memory_metrics when enabled |
| `backend/tests/test_evaluation/test_memory_metrics.py` | Rewritten tests using correct runtime schema |

### Deleted Files
| File | Reason |
|------|--------|
| `backend/evaluation/metrics/quality/memory_metrics.py` | Consolidated into separate files in memory/ directory |

---

## Algorithm Compliance

### M1 Memory Recall (memory_recall.py)
**Implementation:**
- l3_recall = expected_retrieved_l3 IDs found in l3_memories / expected_l3 count
- l2_recall = expected_retrieved_l2 IDs found in l2_memories / expected_l2 count  
- score = l3_recall * 0.6 + l2_recall * 0.4

**Required Details:**
- `l3_found`: List of L3 memory IDs found in retrieved memories
- `l2_found`: List of L2 memory IDs found in retrieved memories
- `l3_missing`: List of expected L3 memory IDs not found
- `l2_missing`: List of expected L2 memory IDs not found
- `l3_recall`: L3 recall ratio (0.0-1.0)
- `l2_recall`: L2 recall ratio (0.0-1.0)

**Threshold:** 0.70

### M2 Memory Precision (memory_precision.py)
**Implementation:**
- all_injected = l3_memories + l2_memories
- wrongly_injected = count(memory.id in should_not_retrieve)
- precision = (total - wrong) / total
- count_penalty = 0.1 if total > 8 else 0
- score = max(precision - count_penalty, 0)

**Required Details:**
- `total_count`: Total number of injected memories
- `wrongly_injected_count`: Count of wrongly injected memories
- `wrongly_injected`: List of wrongly injected memory IDs
- `precision`: Precision ratio (0.0-1.0)
- `count_penalty`: Penalty applied (0 or 0.1)

**Threshold:** 0.65

---

## Raw Score Handling
For ratio metrics:
- `raw_score == score` (no rubric conversion, no multiplication by 5)

---

## Pipeline Registration
**File:** `backend/evaluation/runner/pipeline.py`

**Changes to `_resolve_metrics()`:**
```python
all_names = self.config.diagnostic_metrics + self.config.quality_metrics

if self.config.memory_enabled:
    all_names += self.config.memory_metrics
```

- When `memory_enabled=True`: includes `config.memory_metrics`
- When `memory_enabled=False`: behavior unchanged (backward compatible)

---

## Runtime Schema Compliance
**Old (incorrect):**
```python
memory_context["retrieved_memories"]
```

**New (actual runtime schema):**
```python
{
  "l3_memories": [...],
  "l2_memories": [...],
  "l1_context": [...]
}
```

---

## Tests
### Test Coverage
| Metric | Tests | Description |
|--------|-------|-------------|
| MemoryRecall | 8 | Skip behavior, full/partial/no recall, L3-only, L2-only, edge cases |
| MemoryPrecision | 8 | Skip behavior, full/partial/zero precision, count penalty, floor at zero |

### Test Schema
All tests use the correct runtime schema:
```python
memory_context={
    "l3_memories": [...],
    "l2_memories": [...],
    "l1_context": [...]
}
```

### Test Results
- 16/16 memory metric tests passed
- 251/251 evaluation tests passed

---

## Backward Compatibility
| Scenario | Behavior |
|----------|----------|
| `memory_enabled=False` | Memory metrics are not included in pipeline (unchanged) |
| `memory_expectations=None` | Metrics return skipped result with score=1.0 |
| Existing evaluation cases | Continue to work without modification |
| Existing pipeline config | No breaking changes |

---

## Checklist
- [x] Replace runtime memory_context access with correct schema
- [x] Rewrite M1 Memory Recall according to DM-5 contract
- [x] Rewrite M2 Memory Precision according to DM-5 contract
- [x] Fix thresholds (M1: 0.70, M2: 0.65)
- [x] Fix raw_score (equal to score for ratio metrics)
- [x] Fix pipeline registration to include memory_metrics when enabled
- [x] Move implementation to `backend/evaluation/metrics/memory/`
- [x] Rewrite tests with correct runtime schema
- [x] All tests pass (251/251)