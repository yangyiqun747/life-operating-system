# DM-6 PR-1 — Implementation Summary

**Date:** 2026-07-21
**Status:** Ready for CTO Review
**Target:** Schema + BenchmarkCase Extension (DM-6 §7 PR-1)

---

## 1. Implementation Overview

PR-1 implements the foundational schema and model extensions for DM-6 Memory Benchmark. All changes strictly follow the frozen [DM-6_MEMORY_BENCHMARK_CONTRACT.md](file:///C:/Users/杨艺群/Desktop/Life%20Operating%20System/DM-6_MEMORY_BENCHMARK_CONTRACT.md).

### Scope

| Task | Status |
|---|---|
| Extend BenchmarkCase with `memory_expectations` | ✅ |
| Extend BenchmarkCase with `session_scenario` | ✅ |
| Add JSON Schema validation for both fields | ✅ |
| Wire validation into benchmark validation pipeline | ✅ |
| Implement `to_evaluation_case()` propagation | ✅ |
| Add unit tests (≥ 10 schema validation tests) | ✅ |
| Maintain backward compatibility | ✅ |

---

## 2. Files Changed

### 2.1 New Files

| File | Description |
|---|---|
| `backend/evaluation/benchmark/schemas.py` | JSON Schema validators for `memory_expectations` v1 and `session_scenario` v1 |
| `backend/tests/test_benchmark/test_memory_expectations_schema.py` | 20+ unit tests covering schema validation and propagation |

### 2.2 Modified Files

| File | Changes |
|---|---|
| `backend/evaluation/benchmark/models.py` | Added `memory_expectations` and `session_scenario` fields to `BenchmarkCase`; updated `to_evaluation_case()` |
| `backend/evaluation/benchmark/loader.py` | Added `memory_expectations` and `session_scenario` parsing; added `_validate_memory_fields()` validator |
| `backend/evaluation/benchmark/hashing.py` | Added `memory_expectations` and `session_scenario` to `_case_to_hashable_dict()` for content hash computation |
| `backend/evaluation/benchmark/__init__.py` | Exported `validate_memory_expectations` and `validate_session_scenario` |

---

## 3. Detailed Implementation

### 3.1 BenchmarkCase Extension

**File:** [models.py](file:///C:/Users/杨艺群/Desktop/Life%20Operating%20System/backend/evaluation/benchmark/models.py#L169-L170)

Added two new optional fields to `BenchmarkCase`:

```python
memory_expectations: Optional[Dict[str, Any]] = None
session_scenario: Optional[Dict[str, Any]] = None
```

Both default to `None` for backward compatibility with existing benchmarks.

### 3.2 to_evaluation_case() Propagation

**File:** [models.py](file:///C:/Users/杨艺群/Desktop/Life%20Operating%20System/backend/evaluation/benchmark/models.py#L221-L237)

- `memory_expectations` → passed as top-level field to `EvaluationCase` (matches existing field in `EvaluationCase`)
- `session_scenario` → stored in `metadata["session_scenario"]` (per AC-2 requirement)

### 3.3 Schema Validation

**File:** [schemas.py](file:///C:/Users/杨艺群/Desktop/Life%20Operating%20System/backend/evaluation/benchmark/schemas.py)

Two validation functions:

#### `validate_memory_expectations()` — Schema v1

| Field | Required | Validation |
|---|---|---|
| `schema_version` | Yes | Must be a string |
| `expected_retrieved_l3` | No | Must be `list[str]` if present |
| `expected_retrieved_l2` | No | Must be `list[str]` if present |
| `should_not_retrieve` | No | Must be `list[str]` if present |
| `expected_memory_types` | No | Must be `list[str]` if present |
| `notes` | No | Must be `str` if present |

#### `validate_session_scenario()` — Schema v1

| Field | Required | Validation |
|---|---|---|
| `scenario_id` | Yes | Non-empty string |
| `session_index` | Yes | Integer ≥ 1 |
| `total_sessions` | Yes | Integer ≥ 1 |
| `session_mode` | Yes | One of: `sequential`, `isolated`, `persistent` |
| `session_label` | No | String if present |
| `previous_session_summary` | No | String or `None` if present |
| `expected_continuity_signals` | No | `list[str]` if present |
| `memory_seed_incremental` | No | `list[dict]` if present |

**Cross-field constraint:** `session_index ≤ total_sessions`

### 3.4 Loader Integration

**File:** [loader.py](file:///C:/Users/杨艺群/Desktop/Life%20Operating%20System/backend/evaluation/benchmark/loader.py#L521-L538)

Added `_validate_memory_fields()` validator that iterates over all cases and validates both memory fields. Called from `validate_benchmark()`.

---

## 4. Test Coverage

### 4.1 New Tests (20 tests)

**File:** [test_memory_expectations_schema.py](file:///C:/Users/杨艺群/Desktop/Life%20Operating%20System/backend/tests/test_benchmark/test_memory_expectations_schema.py)

| Test Class | Tests | Coverage |
|---|---|---|
| `TestValidateMemoryExpectations` | 10 | Valid/Invalid expectations, type checks, None handling, case_id context |
| `TestValidateSessionScenario` | 10 | Valid/Invalid scenarios, required fields, constraints (index ≤ total), session_mode enum |
| `TestMemoryFieldsInBenchmarkValidation` | 4 | Integration with `validate_benchmark()`, backward compatibility |
| `TestToEvaluationCasePropagation` | 4 | Field propagation to `EvaluationCase`, None handling |

### 4.2 Test Results

| Test Suite | Total | Passed | Failed |
|---|---|---|---|
| `tests/test_benchmark/` | 153 | 153 | 0 |
| `tests/test_evaluation/` | 293 | 293 | 0 |
| `tests/test_metrics/` | 12 | 12 | 0 |
| **Total** | **458** | **458** | **0** |

---

## 5. Acceptance Criteria Verification

### AC-1: Memory Expectations Schema Validates ✅

```python
# Valid:
expectations = {
    "schema_version": "1.0",
    "expected_retrieved_l3": ["mem-001", "mem-002"],
}
validate_memory_expectations(expectations)  # no error

# Invalid:
expectations = {"expected_retrieved_l3": "mem-001"}  # not a list
validate_memory_expectations(expectations)  # raises ValidationError
```

### AC-2: BenchmarkCase Propagates memory_expectations ✅

```python
bc = BenchmarkCase(
    case_id="MB-TEST-001",
    ...
    memory_expectations={"schema_version": "1.0", "expected_retrieved_l3": ["mem-001"]},
    session_scenario={"scenario_id": "S1", "session_index": 1, "total_sessions": 3, "session_mode": "sequential"},
)
ec = bc.to_evaluation_case()
assert ec.memory_expectations == bc.memory_expectations
assert ec.metadata["session_scenario"] == bc.session_scenario
```

### AC-3: Backward Compatibility ✅

Existing benchmarks without memory fields load without errors. The validator skips validation when fields are `None`.

### AC-4: Schema Validation Rules ✅

- `expected_retrieved_l3` must be `list[str]` or absent
- `should_not_retrieve` must be `list[str]` or absent
- `session_scenario.session_index ≤ session_scenario.total_sessions`
- `session_scenario.session_mode` in `{"sequential", "isolated", "persistent"}`

---

## 6. Constraints Compliance

| Constraint | Status | Details |
|---|---|---|
| No M1–M5 algorithm changes | ✅ | No modifications to metric scoring logic |
| No M2 infrastructure changes | ✅ | No changes to `evaluation/memory/`, `api/eval.py`, etc. |
| No pipeline execution flow changes | ✅ | Only added validation sub-routine |
| No backend imports in evaluation | ✅ | `grep -rn "from services\.\|from engine\.\|from db\."` returns no matches |
| `memory_enabled=False` unchanged | ✅ | No impact on non-memory benchmark runs |

---

## 7. Forward Compatibility

- Schema v1 supports M1/M2 ground truth
- Schema v2 (future) will add M3 helpfulness expectations and M5 intrusiveness baselines
- `schema_version` field enables forward/backward compatibility

---

## 8. Definition of Done Checklist

- [x] `schemas.py` created with `validate_memory_expectations()` and `validate_session_scenario()`
- [x] `BenchmarkCase` extended with `memory_expectations`, `session_scenario`
- [x] `to_evaluation_case()` propagates both fields correctly
- [x] `_parse_benchmark_case()` parses new fields from JSON
- [x] `_validate_memory_fields()` wired into `validate_benchmark()`
- [x] Unit tests: ≥ 10 schema validation tests (20 total)
- [x] Full regression: 458 tests pass
- [x] Backward compatibility: existing benchmarks load without errors
- [x] HTTP boundary: zero backend imports in `evaluation/benchmark/`

---

**Ready for CTO Review**