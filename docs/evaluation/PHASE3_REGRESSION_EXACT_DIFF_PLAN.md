# Phase 3.3 — Regression Exact Diff Plan

> **Version:** 1.0
>
> **Status:** Plan (no implementation)
>
> **Date:** 2026-07-14
>
> **Purpose:** Complete file-by-file implementation specification for `evaluation/regression/`. Every class, function, import, dependency, and test strategy is specified.
>
> **Prerequisites:** PHASE3_CODEBASE_SURVEY.md, PHASE3_COMPATIBILITY_CONTRACT.md, PHASE3_REGRESSION_ARCHITECTURE.md
>
> **Constraint:** Plan only. No code. No file modifications.

---

## 0. Scope Summary

### 0.1 Files Created

| # | File | Purpose |
|---|---|---|
| 1 | `backend/evaluation/regression/__init__.py` | Public API surface |
| 2 | `backend/evaluation/regression/models.py` | All immutable data models |
| 3 | `backend/evaluation/regression/config.py` | RegressionConfig dataclass |
| 4 | `backend/evaluation/regression/compatibility.py` | CompatibilityValidator (5-gate flow) |
| 5 | `backend/evaluation/regression/comparator.py` | `compare_runs()` — VersionDiff computation |
| 6 | `backend/evaluation/regression/analyzer.py` | `analyze_diff()` — finding extraction |
| 7 | `backend/evaluation/regression/reporter.py` | `generate_report()` + `write_report()` |
| 8 | `backend/evaluation/regression/pipeline.py` | `RegressionPipeline` orchestration |

### 0.2 Files Modified

| # | File | Change |
|---|---|---|
| 1 | `backend/evaluation/runner/models.py` | Add `schema_version` and `content_hash` to `RunReport` |
| 2 | `backend/evaluation/runner/pipeline.py` | Populate new fields; add `api_base_url` to metadata |

### 0.3 Files Intentionally NOT Modified

| File | Reason |
|---|---|
| `backend/evaluation/benchmark/**/*.py` | Benchmark is frozen and immutable |
| `backend/evaluation/metrics/**/*.py` | Metrics are independent of regression |
| `backend/evaluation/calibration/**/*.py` | Calibration is an independent consumer of RunReport |
| `backend/evaluation/runner/loader.py` | Regression never loads datasets |
| `backend/evaluation/runner/executor.py` | Regression never invokes Hope API |
| `backend/evaluation/runner/pipeline.py` (beyond §1.2) | Runner is unaware regression exists |
| `backend/evaluation/__init__.py` | Current surface is sufficient; regression is standalone |

---

## 1. Prerequisite Changes (Files Modified Before Regression)

---

### 1.1 `backend/evaluation/runner/models.py` — RunReport Extension

#### 1.1.1 Purpose

Add two passive data fields to `RunReport` that the compatibility validator requires. These fields record metadata that was already conceptually present but not structurally captured.

#### 1.1.2 Classes

No new classes. No class modifications beyond field additions.

#### 1.1.3 Functions

No new functions.

#### 1.1.4 Public APIs

`RunReport` gains two new fields (additive — no existing fields are renamed, removed, or retyped):

| Field | Type | Default | Source at creation time |
|---|---|---|---|
| `schema_version` | `str` | `"1.0"` | Hardcoded constant in pipeline `_report()` |
| `content_hash` | `Optional[str]` | `None` | `benchmark.content_hash` (when benchmark-linked) |

#### 1.1.5 Private Helpers

None.

#### 1.1.6 Imports

No new imports. These are standard types already available.

#### 1.1.7 Dependencies

No new dependencies. `RunReport` already depends on `runner/models.py` internals (`MetricAggregate`, `CategoryBreakdown`, `DifficultyBreakdown`, `FailureBreakdown`, `EvaluationResult`).

#### 1.1.8 Data Flow

```
Benchmark.content_hash ──▶ RunReport.content_hash     (set during pipeline._report)
Hardcoded "1.0"        ──▶ RunReport.schema_version   (set during pipeline._report)
RunReport (JSON)       ──▶ CompatibilityValidator      (Gate 2: integrity, Gate 3: schema)
```

#### 1.1.9 Files Modified

- `backend/evaluation/runner/models.py` — add two fields to `RunReport` dataclass

#### 1.1.10 Files Created

None.

#### 1.1.11 Compat Considerations

**Backward compatible.** Both fields have defaults:
- `schema_version="1.0"` — existing report consumer code that does not read this field is unaffected.
- `content_hash=None` — existing `content_hash_verified` field remains; `content_hash` adds the actual hash value.

Existing test code that constructs `RunReport(...)` without these kwargs continues to work because both have defaults.

**Serialization impact:** `_serialize_report()` must add two new keys to the output dict (`schema_version`, `content_hash`). Deserialization must read them. Old report JSON files lacking these keys are handled by `schema_version` gate logic (missing → treat as `"1.0"` for backward compatibility during transition).

#### 1.1.12 Risk Analysis

| Risk | Likelihood | Severity | Mitigation |
|---|---|---|---|
| `content_hash` differs from `benchmark.content_hash` due to serialization round-trip | Low | Medium | Hash is a read-only string copy, not a recomputation |
| `schema_version` default `"1.0"` is wrong for pre-schema reports | Low | Low | Gate 3 logic treats missing `schema_version` as `"1.0"` |
| Old test code breaks due to new required fields | None | N/A | Both fields have defaults |

#### 1.1.13 Testing Strategy

- **Unit:** Verify `RunReport()` constructs with defaults for both new fields
- **Unit:** Verify `RunReport(schema_version="1.1", content_hash="abc123")` sets values correctly
- **Serialization:** Verify `_serialize_report()` includes both keys in JSON output
- **Deserialization:** Verify round-trip preserves both fields
- **Backward compat:** Verify that constructing `RunReport` without new kwargs works (defaults applied)
- **Existing tests:** All 728 existing tests must continue to pass

---

### 1.2 `backend/evaluation/runner/pipeline.py` — Populate New Fields + Metadata

#### 1.2.1 Purpose

Populate the two new `RunReport` fields at creation time and add `api_base_url` to the runner config snapshot in metadata, enabling traceability.

#### 1.2.2 Classes

`EvaluationPipeline` — no new classes.

#### 1.2.3 Functions

No new public functions. Modification to private method `_report()`.

#### 1.2.4 Public APIs

No public API changes. `EvaluationPipeline.run()` and `run_async()` signatures are unchanged.

#### 1.2.5 Private Helpers

**Modified:** `_report()` — add two keyword arguments to `RunReport(...)` constructor call.

**Location of change:** The `RunReport(` constructor call in `_report()`. Exact lines depend on current implementation. Two new kwargs are appended:

```python
# Conceptual — not code, just indicating what changes:
RunReport(
    ...existing fields unchanged...,
    schema_version="1.0",
    content_hash=(self._benchmark.content_hash if self._benchmark else None),
)
```

**Modified:** The `runner_config` dict in `RunReport.metadata` gains one key:

```python
# In metadata["runner_config"] dict:
"api_base_url": self.config.api_base_url,
```

#### 1.2.6 Imports

No new imports. `"1.0"` is a string literal. `self._benchmark` is already available. `self.config.api_base_url` is already available from `RunnerConfig`.

#### 1.2.7 Dependencies

No new dependencies. `EvaluationPipeline` already depends on:
- `runner/models.py` — `RunReport`, `EvaluationResult`, etc.
- `runner/loader.py` — `load_dataset`
- `runner/executor.py` — `EvaluationExecutor`
- `metrics/base.py` — `Metric`, `MetricScore`
- `benchmark/hashing.py` — `verify_content_hash`

#### 1.2.8 Data Flow

```
During _report():
    schema_version = "1.0"                      ← hardcoded constant
    content_hash   = benchmark.content_hash      ← from loaded Benchmark object
    api_base_url   = config.api_base_url         ← from RunnerConfig
    ↓
    RunReport constructor
    ↓
    Serialized to summary.json
```

#### 1.2.9 Files Modified

- `backend/evaluation/runner/pipeline.py` — `_report()` method (2 assignments added, 1 metadata key added)

#### 1.2.10 Files Created

None.

#### 1.2.11 Compat Considerations

**Backward compatible.** The `_report()` method adds two keyword arguments to an existing constructor call and one key to a metadata dict. No existing behavior is altered. Reports generated after this change contain three new pieces of data; reports generated before do not (and are handled by schema version gate logic or default values).

#### 1.2.12 Risk Analysis

| Risk | Likelihood | Severity | Mitigation |
|---|---|---|---|
| `self._benchmark` is `None` (dataset run) → `content_hash` should be `None` | Medium | Low | Conditionally set: `self._benchmark.content_hash if self._benchmark else None` |
| `self.config.api_base_url` might expose sensitive URLs in reports | Low | Low | API base URL is a configuration value, not a secret. Tokens are not included. |

#### 1.2.13 Testing Strategy

- **Unit:** Verify `_report()` sets `schema_version="1.0"` on RunReport
- **Unit:** Verify `_report()` sets `content_hash` from benchmark when benchmark-linked
- **Unit:** Verify `_report()` sets `content_hash=None` when dataset-based (no benchmark)
- **Unit:** Verify `metadata["runner_config"]["api_base_url"]` is set
- **Integration:** Run full pipeline against a benchmark, verify `summary.json` contains both new keys
- **Existing tests:** All 728 existing tests must continue to pass

---

## 2. Regression Package — New Files

---

### 2.1 `backend/evaluation/regression/__init__.py`

#### 2.1.1 Purpose

Public API surface. Re-export every type and function external consumers need. This is the single import point for all regression functionality.

#### 2.1.2 Classes

No classes defined here. All classes are imported and re-exported.

#### 2.1.3 Functions

No functions defined here. All functions are imported and re-exported.

#### 2.1.4 Public APIs (Exports)

**From `regression.models`:**
- `DeltaDirection` (Enum)
- `FindingSeverity` (Enum)
- `MetricDelta` (frozen dataclass)
- `CaseDelta` (frozen dataclass)
- `CategoryDelta` (frozen dataclass)
- `DifficultyDelta` (frozen dataclass)
- `FailureBreakdownDelta` (frozen dataclass)
- `VersionDiff` (frozen dataclass)
- `RegressionFinding` (frozen dataclass)
- `RegressionSummary` (frozen dataclass)
- `RegressionReport` (frozen dataclass)

**From `regression.compatibility`:**
- `CompatibilityValidator` (class)
- `CompatibilityResult` (frozen dataclass)
- `CompatibilityIssue` (frozen dataclass)
- `CompatibilitySeverity` (Enum)
- `CompatibilityStatus` (Enum)
- `ComparisonMode` (Enum)

**From `regression.config`:**
- `RegressionConfig` (dataclass)

**From `regression.comparator`:**
- `compare_runs` (function)

**From `regression.analyzer`:**
- (Nothing exported directly — `analyze_diff` is internal to pipeline)

**From `regression.reporter`:**
- `write_report` (function)
- `generate_report` (function — for advanced users)

**From `regression.pipeline`:**
- `RegressionPipeline` (class)

#### 2.1.5 Private Helpers

None.

#### 2.1.6 Imports

```python
# Models
from regression.models import (
    DeltaDirection, FindingSeverity,
    MetricDelta, CaseDelta, CategoryDelta, DifficultyDelta,
    FailureBreakdownDelta, VersionDiff,
    RegressionFinding, RegressionSummary, RegressionReport,
)

# Compatibility
from regression.compatibility import (
    CompatibilityValidator, CompatibilityResult, CompatibilityIssue,
    CompatibilitySeverity, CompatibilityStatus, ComparisonMode,
)

# Config
from regression.config import RegressionConfig

# Comparator (low-level API)
from regression.comparator import compare_runs

# Reporter
from regression.reporter import generate_report, write_report

# Pipeline
from regression.pipeline import RegressionPipeline
```

#### 2.1.7 Dependencies

Depends on every regression module. This is the root of the regression package — it is correct that `__init__.py` imports everything.

#### 2.1.8 Data Flow

```
External consumer
    │
    └── import from regression
        ├── RegressionPipeline    ← standard entry point
        ├── RegressionConfig      ← configuration
        ├── RegressionReport      ← output type
        ├── compare_runs          ← advanced users
        └── CompatibilityValidator ← advanced users
```

#### 2.1.9 Files Modified

None (new file).

#### 2.1.10 Files Created

- `backend/evaluation/regression/__init__.py`

#### 2.1.11 Compat Considerations

This is the first version of the regression package. All exports are versioned implicitly by their model `schema_version` fields. Future additions append to `__all__` without removing existing exports.

#### 2.1.12 Risk Analysis

| Risk | Likelihood | Severity | Mitigation |
|---|---|---|---|
| Circular import from eager-loading all modules | Medium | High | Imports are at module level but follow the dependency graph (models → config → compatibility → comparator → analyzer → reporter → pipeline). `__init__.py` imports last. Python resolves the DAG. |
| Name collision with other packages | Low | Low | All names are regression-specific (`Regression*`, `Delta*`, `Compatibility*`, `Finding*`) |

#### 2.1.13 Testing Strategy

- **Import smoke:** `from evaluation.regression import RegressionPipeline` succeeds
- **Import smoke:** `from evaluation.regression import compare_runs` succeeds
- **Import smoke:** All documented exports are accessible
- **No import of internal symbols:** Verify `RegressionPipeline.__init__` does not import from `regression.pipeline` internals

---

### 2.2 `backend/evaluation/regression/models.py`

#### 2.2.1 Purpose

Define every immutable data model used by the regression subsystem. All dataclasses are frozen where practical. This is the canonical model file — every other regression module depends on it.

#### 2.2.2 Classes

| Class | Type | Frozen? | Purpose |
|---|---|---|---|
| `DeltaDirection` | `Enum` | N/A | `IMPROVED`, `REGRESSED`, `UNCHANGED`, `NOT_COMPARABLE` |
| `FindingSeverity` | `Enum` | N/A | `CRITICAL`, `WARNING`, `INFO` |
| `CompatibilityStatus` | `Enum` | N/A | `COMPARABLE`, `COMPARABLE_WITH_WARNINGS`, `REJECTED` |
| `CompatibilitySeverity` | `Enum` | N/A | `HARD_FAILURE`, `HARD_WARNING`, `SOFT_WARNING` |
| `ComparisonMode` | `Enum` | N/A | `SAME_VERSION`, `CROSS_VERSION`, `UNVERSIONED` |
| `MetricDelta` | `dataclass` | `frozen=True` | Per-metric change between two runs |
| `CaseDelta` | `dataclass` | `frozen=True` | Per-case change between two runs |
| `CategoryDelta` | `dataclass` | `frozen=True` | Per-category aggregate change |
| `DifficultyDelta` | `dataclass` | `frozen=True` | Per-difficulty aggregate change |
| `FailureBreakdownDelta` | `dataclass` | `frozen=True` | Change in failure distribution |
| `CompatibilityIssue` | `dataclass` | `frozen=True` | One issue found during validation |
| `CompatibilityResult` | `dataclass` | `frozen=True` | Aggregate output of compatibility validation |
| `VersionDiff` | `dataclass` | `frozen=True` | Complete pairwise comparison of two RunReports |
| `RegressionFinding` | `dataclass` | `frozen=True` | One actionable regression or improvement |
| `RegressionSummary` | `dataclass` | `frozen=True` | Aggregate statistics for the regression report |
| `RegressionReport` | `dataclass` | `frozen=True` | Top-level regression output artifact |

#### 2.2.3 Functions

No standalone functions. Enum definitions and dataclass `__post_init__` validators only.

#### 2.2.4 Public APIs

All classes are public. This file is the model library — everything it defines is exported via `__init__.py`.

**Enum values:**

`DeltaDirection`:
- `IMPROVED` — score/rate increased (good)
- `REGRESSED` — score/rate decreased (bad)
- `UNCHANGED` — delta within tolerance band
- `NOT_COMPARABLE` — case/metric only present in one report

`FindingSeverity`:
- `CRITICAL` — requires immediate attention; blocks release
- `WARNING` — concerning; should be investigated
- `INFO` — neutral or positive; noted for awareness

`CompatibilityStatus`:
- `COMPARABLE` — all gates passed, no warnings
- `COMPARABLE_WITH_WARNINGS` — gates passed, soft warnings present
- `REJECTED` — a Hard Failure gate blocked comparison

`CompatibilitySeverity`:
- `HARD_FAILURE` — comparison is forbidden
- `HARD_WARNING` — comparison proceeds but user accepts risk
- `SOFT_WARNING` — comparison proceeds with annotated caveats

`ComparisonMode`:
- `SAME_VERSION` — same benchmark name + same version + matching content hash
- `CROSS_VERSION` — same benchmark name + different but compatible versions
- `UNVERSIONED` — both reports lack benchmark linkage

**Dataclass field specifications (each is a frozen dataclass):**

`MetricDelta`:
```
metric_name: str
category: str                          # "diagnostic" | "quality"
mean_a: float
mean_b: float
mean_delta: float                      # b - a (positive = improvement)
stddev_a: float
stddev_b: float
stddev_delta: float
pass_rate_a: float
pass_rate_b: float
pass_rate_delta: float
cases_scored_a: int
cases_scored_b: int
direction: DeltaDirection              # derived from sign of mean_delta
```

`CaseDelta`:
```
case_id: str
category: str
difficulty: str
quality_score_a: Optional[float]       # None if case errored
quality_score_b: Optional[float]
quality_delta: Optional[float]
diagnostic_ok_a: Optional[bool]
diagnostic_ok_b: Optional[bool]
passed_a: Optional[bool]
passed_b: Optional[bool]
per_metric_deltas: Dict[str, float]    # metric_name → score delta
direction: DeltaDirection
notable: bool                          # True when delta exceeds threshold
```

`CategoryDelta`:
```
category: str
count_a: int
count_b: int
common_count: int                      # cases in both runs
pass_rate_a: float
pass_rate_b: float
pass_rate_delta: float
quality_mean_a: float
quality_mean_b: float
quality_mean_delta: float
diagnostic_pass_rate_a: float
diagnostic_pass_rate_b: float
diagnostic_pass_rate_delta: float
direction: DeltaDirection
```

`DifficultyDelta`:
```
difficulty: str                        # "Easy" | "Medium" | "Hard" | "Expert"
count_a: int
count_b: int
common_count: int
pass_rate_a: float
pass_rate_b: float
pass_rate_delta: float
quality_mean_a: float
quality_mean_b: float
quality_mean_delta: float
direction: DeltaDirection
```

`FailureBreakdownDelta`:
```
quality_below_threshold_a: int
quality_below_threshold_b: int
quality_below_threshold_delta: int
metric_failures_delta: Dict[str, int]  # metric_name → count change
diagnostic_misaligned_a: int
diagnostic_misaligned_b: int
diagnostic_misaligned_delta: int
api_error_a: int
api_error_b: int
api_error_delta: int
```

`CompatibilityIssue`:
```
field: str                             # which field triggered this issue
severity: CompatibilitySeverity
message: str                           # user-facing description
report_a_value: Any                    # value in report A (for diagnostics)
report_b_value: Any                    # value in report B (for diagnostics)
```

`CompatibilityResult`:
```
status: CompatibilityStatus
issues: List[CompatibilityIssue]
common_quality_metrics: List[str]
common_diagnostic_metrics: List[str]
excluded_quality_metrics: List[str]
excluded_diagnostic_metrics: List[str]
common_case_ids: List[str]
case_count_a: int
case_count_b: int
common_case_count: int
comparison_mode: ComparisonMode
report_a_run_id: str
report_b_run_id: str
```

`VersionDiff`:
```
# Identity
report_a_run_id: str
report_b_run_id: str
report_a_timestamp: str
report_b_timestamp: str
benchmark_name: Optional[str]
benchmark_version_a: Optional[str]
benchmark_version_b: Optional[str]
comparison_mode: ComparisonMode

# Scope
common_case_ids: List[str]
cases_only_in_a: List[str]
cases_only_in_b: List[str]
common_quality_metrics: List[str]
common_diagnostic_metrics: List[str]
excluded_metrics: List[str]

# Overall quality
quality_combined_mean_a: float
quality_combined_mean_b: float
quality_combined_mean_delta: float
quality_combined_stddev_a: float
quality_combined_stddev_b: float
overall_pass_rate_a: float
overall_pass_rate_b: float
overall_pass_rate_delta: float

# Deltas
metric_deltas: List[MetricDelta]
case_deltas: List[CaseDelta]
category_deltas: List[CategoryDelta]
difficulty_deltas: List[DifficultyDelta]
failure_breakdown_delta: FailureBreakdownDelta

# Warnings from compatibility check (carried forward)
compatibility_warnings: List[str]
```

`RegressionFinding`:
```
finding_id: str                        # unique within report, e.g. "F-001"
severity: FindingSeverity
direction: DeltaDirection
category: str                          # "metric" | "case" | "pass_rate" | "category" | "difficulty" | "failure_breakdown"
title: str                             # one-line summary
description: str                       # human-readable detail
evidence: Dict[str, Any]               # structured data supporting the finding
related_case_ids: List[str]            # cases contributing to this finding
```

`RegressionSummary`:
```
overall_verdict: str                   # "regressed" | "improved" | "mixed" | "unchanged" | "rejected"
verdict_confidence: str                # "high" | "medium" | "low"
total_regressions: int
total_improvements: int
critical_count: int
warning_count: int
info_count: int
metrics_regressed: List[str]
metrics_improved: List[str]
metrics_unchanged: List[str]
cases_regressed_count: int
cases_improved_count: int
cases_persistent_failure_count: int
```

`RegressionReport`:
```
# Identity
run_id: str
timestamp: str
schema_version: str                    # "1.0"

# Input references
report_a_path: str
report_b_path: str
report_a_run_id: str
report_b_run_id: str

# Compatibility
compatibility_status: str
compatibility_warnings: List[str]

# Comparison (None if compatibility rejected)
version_diff: Optional[VersionDiff]

# Analysis (empty if compatibility rejected)
findings: List[RegressionFinding]

# Summary
summary: RegressionSummary

# Metadata
config_snapshot: Dict[str, Any]
metadata: Dict[str, Any]
```

#### 2.2.5 Private Helpers

None. All classes are public.

#### 2.2.6 Imports

```python
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional
```

Also imports from `runner/models.py` for type references (used in comparator and pipeline, not in model field types directly — models are self-contained with primitive types):

None needed. Models use only standard library types. `Optional[VersionDiff]` is a self-reference handled by `from __future__ import annotations`.

**Important:** Models do NOT import `RegressionConfig`, `CompatibilityValidator`, or any other regression module. Models are a leaf in the dependency graph.

Models do NOT import `runner/models.py` directly — the `VersionDiff` model stores primitive values extracted from `RunReport`, not `RunReport` itself. This keeps models independent of runner internals.

#### 2.2.7 Dependencies

- Standard library only: `dataclasses`, `enum`, `typing`
- No dependency on any other evaluation module

#### 2.2.8 Data Flow

```
comparator.py          ──creates──▶ MetricDelta, CaseDelta, CategoryDelta,
                                    DifficultyDelta, FailureBreakdownDelta,
                                    VersionDiff

compatibility.py       ──creates──▶ CompatibilityIssue, CompatibilityResult

analyzer.py            ──creates──▶ RegressionFinding

reporter.py            ──creates──▶ RegressionSummary, RegressionReport
```

All arrows point TO models. Models are consumed, never consumers.

#### 2.2.9 Files Modified

None (new file).

#### 2.2.10 Files Created

- `backend/evaluation/regression/models.py`

#### 2.2.11 Compat Considerations

All models are frozen. Once a model is created, it is immutable. This ensures that:
- `VersionDiff` cannot be modified after comparison
- `RegressionFinding` cannot be altered after analysis
- `RegressionReport` is a stable artifact

Future additions: new optional fields with defaults can be added to models without breaking existing consumers. New enum members can be added to enums.

#### 2.2.12 Risk Analysis

| Risk | Likelihood | Severity | Mitigation |
|---|---|---|---|
| Model field count mismatch with architecture spec | Low | Medium | This plan is the authoritative specification — the architecture doc is guidance |
| Optional vs required field confusion in consumer code | Medium | Low | All optional fields use `Optional[X]` type hints; `None`-safe access in all consumers |
| Enum value stability (string values must not change) | Low | High | Enum values are documented here. Future changes add members, never rename |

#### 2.2.13 Testing Strategy

- **Unit — Enum values:** Verify each enum has exactly the members listed above
- **Unit — Default construction:** Every dataclass constructs with defaults (no TypeError)
- **Unit — Frozen:** Attempting `delta.mean_a = 0.5` on a constructed `MetricDelta` raises `FrozenInstanceError`
- **Unit — Optional fields:** `RegressionReport(version_diff=None)` constructs successfully
- **Unit — List/Dict defaults:** Every `List` field defaults to `[]`, every `Dict` field defaults to `{}`
- **Unit — Field count:** Each model has exactly the fields listed above (no extras, no omissions)

---

### 2.3 `backend/evaluation/regression/config.py`

#### 2.3.1 Purpose

Define `RegressionConfig` — centralized configuration for one regression analysis run. All fields have sensible defaults. Validated in `__post_init__`.

#### 2.3.2 Classes

| Class | Type | Frozen? | Purpose |
|---|---|---|---|
| `RegressionConfig` | `dataclass` | No (mutable before pipeline use) | Holds all regression analysis parameters |

#### 2.3.3 Functions

No standalone functions. `__post_init__` validation.

#### 2.3.4 Public APIs

`RegressionConfig` fields:

| Field | Type | Default | Purpose |
|---|---|---|---|
| `report_a_path` | `str` | `""` | Path to baseline RunReport JSON |
| `report_b_path` | `str` | `""` | Path to current RunReport JSON |
| `output_dir` | `str` | `"reports/regression"` | Where to write RegressionReport |
| `quality_regression_threshold` | `float` | `0.08` | Mean quality score delta triggering WARNING |
| `quality_critical_threshold` | `float` | `0.15` | Mean quality score delta triggering CRITICAL |
| `pass_rate_warning_threshold` | `float` | `0.10` | Pass rate drop (ratio) triggering WARNING |
| `pass_rate_critical_threshold` | `float` | `0.20` | Pass rate drop (ratio) triggering CRITICAL |
| `per_metric_thresholds` | `Dict[str, float]` | `{}` | Per-metric override of `quality_regression_threshold` |
| `fail_on_critical` | `bool` | `False` | Exit non-zero when critical regressions found |
| `include_cases` | `bool` | `True` | Include per-case deltas in output |
| `max_case_findings` | `int` | `50` | Cap on per-case findings in report |
| `delta_tolerance` | `float` | `0.01` | Minimum delta to consider as changed (not UNCHANGED) |
| `severity_profile` | `str` | `"standard"` | Preset threshold profile (future extension) |

#### 2.3.5 Private Helpers

`__post_init__` validation:

1. `quality_regression_threshold` — must be in range (0.0, 1.0). Must be `< quality_critical_threshold`.
2. `quality_critical_threshold` — must be in range (0.0, 1.0). Must be `> quality_regression_threshold`.
3. `pass_rate_warning_threshold` — must be in range (0.0, 1.0). Must be `< pass_rate_critical_threshold`.
4. `pass_rate_critical_threshold` — must be in range (0.0, 1.0). Must be `> pass_rate_warning_threshold`.
5. `per_metric_thresholds` — each value must be in range (0.0, 1.0).
6. `max_case_findings` — must be >= 1.
7. `delta_tolerance` — must be in range (0.0, 0.5).
8. `severity_profile` — must be one of `{"standard", "strict", "relaxed", "safety_focused"}`.

#### 2.3.6 Imports

```python
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict
```

#### 2.3.7 Dependencies

None beyond standard library. Config is a leaf node in the dependency graph. Must not import any other evaluation module.

#### 2.3.8 Data Flow

```
Caller (test, CLI, pipeline constructor)
    │
    ├── RegressionConfig(report_a_path="...", report_b_path="...")
    │   └── __post_init__ validates thresholds
    │
    ▼
RegressionPipeline(config)
    ├── loads reports from config.report_a_path / config.report_b_path
    ├── passes config to analyzer for threshold-based severity
    └── passes config to reporter for output_dir
```

#### 2.3.9 Files Modified

None (new file).

#### 2.3.10 Files Created

- `backend/evaluation/regression/config.py`

#### 2.3.11 Compat Considerations

New fields may be added with defaults without breaking existing callers. Threshold semantics are documented and must not change for a given profile name.

The `severity_profile` field is an extension point for §6.6 of the architecture. In MVP, only `"standard"` has effect (the defaults). `"strict"`, `"relaxed"`, and `"safety_focused"` are recognized but produce a logged warning that they use standard defaults until profiles are implemented.

#### 2.3.12 Risk Analysis

| Risk | Likelihood | Severity | Mitigation |
|---|---|---|---|
| `quality_regression_threshold >= quality_critical_threshold` | Low | Medium | `__post_init__` enforces ordering |
| Negative thresholds | Low | Medium | `__post_init__` enforces range (0.0, 1.0) |
| `report_a_path` points to non-existent file | Medium | Low | Pipeline validates existence at load time; config does not validate paths (filesystem is not available at config construction) |
| Per-metric threshold key misspelling (no effect) | Medium | Low | Unmatched keys are silently ignored; `analyzer` warns on unrecognized metric names |

#### 2.3.13 Testing Strategy

- **Unit — Default construction:** `RegressionConfig()` with no args uses all defaults
- **Unit — Threshold validation:** `RegressionConfig(quality_regression_threshold=0.20, quality_critical_threshold=0.10)` raises ValueError (regression > critical)
- **Unit — Threshold validation:** `RegressionConfig(quality_regression_threshold=-0.1)` raises ValueError (out of range)
- **Unit — Threshold validation:** `RegressionConfig(quality_regression_threshold=1.5)` raises ValueError (out of range)
- **Unit — max_case_findings:** `RegressionConfig(max_case_findings=0)` raises ValueError
- **Unit — delta_tolerance:** `RegressionConfig(delta_tolerance=0.6)` raises ValueError
- **Unit — severity_profile:** `RegressionConfig(severity_profile="unknown")` raises ValueError
- **Unit — per_metric_thresholds:** Valid values accepted, out-of-range values rejected

---

### 2.4 `backend/evaluation/regression/compatibility.py`

#### 2.4.1 Purpose

Implement the `CompatibilityValidator` as specified in the Compatibility Contract (PHASE3_COMPATIBILITY_CONTRACT.md §5). Execute the 5-gate validation flow. Produce a `CompatibilityResult` that gates whether regression analysis proceeds.

#### 2.4.2 Classes

| Class | Type | Purpose |
|---|---|---|
| `CompatibilityValidator` | Plain class (stateless) | Entry point; holds `validate()` method |

No instance state. Could be a module-level function, but a class allows future extension (e.g., custom gate overrides).

#### 2.4.3 Functions

Public:
- `CompatibilityValidator.validate(report_a: RunReport, report_b: RunReport) → CompatibilityResult`

Private (one per gate):
- `_gate_identity(report_a, report_b) → List[CompatibilityIssue]`
- `_gate_integrity(report_a, report_b) → List[CompatibilityIssue]`
- `_gate_schema(report_a, report_b) → List[CompatibilityIssue]`
- `_gate_metrics(report_a, report_b) → List[CompatibilityIssue]`
- `_gate_configuration(report_a, report_b) → List[CompatibilityIssue]`

Helper:
- `_determine_comparison_mode(report_a, report_b) → ComparisonMode`
- `_compute_common_metrics(report_a, report_b) → Tuple[List[str], List[str], List[str], List[str]]`
- `_compute_common_cases(report_a, report_b) → Tuple[List[str], int, int, int]`

#### 2.4.4 Public APIs

```
CompatibilityValidator:
    validate(report_a: RunReport, report_b: RunReport) → CompatibilityResult
```

**Behavior:**
- Stateless — a pure function of its inputs
- Read-only — never modifies the reports
- Deterministic — same inputs always produce the same result
- Gathers all issues without aborting early (maximum diagnostic information)
- Determines comparison mode (same-version, cross-version, unversioned)
- Computes common metrics and common cases

#### 2.4.5 Private Helpers — Detailed Specifications

**`_gate_identity(report_a, report_b) → List[CompatibilityIssue]`**

Checks (from compatibility matrix rows 1–5):

| Check | Condition | Severity |
|---|---|---|
| Different `benchmark_name` | `report_a.benchmark_name != report_b.benchmark_name` | `HARD_FAILURE` |
| One benchmark, one dataset | `(a is None) != (b is None)` | `HARD_FAILURE` |
| Both None (unversioned) | `a is None and b is None` | No issue (handled by mode detection) |
| Different versions, different major | `is_comparable(va, vb) == False` | `HARD_FAILURE` |
| Different versions, same major | `va != vb` and `is_comparable(va, vb)` | `SOFT_WARNING` |
| Same version | `va == vb` | No issue |

**`_gate_integrity(report_a, report_b) → List[CompatibilityIssue]`**

Checks (from compatibility matrix rows 6–9, 12):

| Check | Condition | Severity |
|---|---|---|
| `content_hash_verified` is False in A | `report_a.content_hash_verified == False` | `HARD_FAILURE` |
| `content_hash_verified` is False in B | `report_b.content_hash_verified == False` | `HARD_FAILURE` |
| Both `content_hash_verified` are None | Both None | `HARD_WARNING` |
| `content_hash` mismatch (same version) | Same version, `a_hash != b_hash` | `HARD_FAILURE` |
| `content_hash` mismatch (cross-version) | Cross-version | Ignored (expected) |
| `dry_run` is True in A | `report_a.metadata.get("runner_config", {}).get("dry_run")` | `HARD_FAILURE` |
| `dry_run` is True in B | Same check for B | `HARD_FAILURE` |

**Note on `dry_run` detection:** `RunReport` lacks a direct `dry_run` field. Detection uses `report.metadata.get("runner_config", {}).get("dry_run", False)`. If `metadata` or `runner_config` is absent, `dry_run` is assumed `False`.

**`_gate_schema(report_a, report_b) → List[CompatibilityIssue]`**

Checks (from compatibility matrix rows 21–22):

| Check | Condition | Severity |
|---|---|---|
| Schema major versions differ | Extract major from `schema_version`; `major_a != major_b` | `HARD_FAILURE` |
| Schema minor versions differ | Major same, minor different | `SOFT_WARNING` |
| `schema_version` absent in A | Field missing | Treat as `"1.0"` |
| `schema_version` absent in B | Field missing | Treat as `"1.0"` |

**Schema version parsing:** Split on `.`; first token is major. If `schema_version` is not parseable, emit `HARD_FAILURE`.

**`_gate_metrics(report_a, report_b) → List[CompatibilityIssue]`**

Checks (from compatibility matrix rows 14–19):

| Check | Condition | Severity |
|---|---|---|
| Quality metric in A only | Name in A's quality aggregates, not in B's | `SOFT_WARNING` |
| Quality metric in B only | Name in B's quality aggregates, not in A's | `SOFT_WARNING` |
| Zero common quality metrics | Intersection empty | `HARD_FAILURE` |
| Diagnostic metric in A only | Name in A's diagnostic aggregates, not in B's | `SOFT_WARNING` |
| Diagnostic metric in B only | Name in B's diagnostic aggregates, not in A's | `SOFT_WARNING` |
| Zero common diagnostic metrics | Intersection empty | `HARD_FAILURE` |

**Metric sources:** `report_a.quality_aggregates.keys()`, `report_a.diagnostic_aggregates.keys()`, and same for B.

**`_gate_configuration(report_a, report_b) → List[CompatibilityIssue]`**

Checks (from compatibility matrix rows 10–11, 13, 20, 23–25):

| Check | Condition | Severity |
|---|---|---|
| `cases_total` differs | `report_a.cases_total != report_b.cases_total` | `SOFT_WARNING` |
| `cases_errored > 0` in A | `report_a.cases_errored > 0` | `SOFT_WARNING` |
| `cases_errored > 0` in B | `report_b.cases_errored > 0` | `SOFT_WARNING` |
| `quality_pass_threshold` differs | Compare `metadata.runner_config.quality_pass_threshold` | `SOFT_WARNING` |
| Per-metric threshold change | For each metric, compare `metadata.runner_config.thresholds[name]` | `SOFT_WARNING` per metric |
| `dataset_path` differs (unversioned) | Both unversioned, paths differ | `SOFT_WARNING` |

**Threshold source:** Both thresholds and `quality_pass_threshold` are read from `report.metadata.get("runner_config", {})`. If absent, the check is skipped (cannot verify).

**`_determine_comparison_mode(report_a, report_b) → ComparisonMode`**

Logic:
1. If `report_a.benchmark_name is None and report_b.benchmark_name is None` → `UNVERSIONED`
2. If `report_a.benchmark_name == report_b.benchmark_name` and `report_a.benchmark_version == report_b.benchmark_version` → `SAME_VERSION`
3. If `report_a.benchmark_name == report_b.benchmark_name` and versions differ but `is_comparable()` → `CROSS_VERSION`
4. Otherwise → Hard Failure caught by `_gate_identity`

**`_compute_common_metrics(report_a, report_b)`**

Returns `(common_quality, common_diagnostic, excluded_quality, excluded_diagnostic)`.

- `common_quality`: set intersection of quality aggregate keys
- `common_diagnostic`: set intersection of diagnostic aggregate keys
- `excluded_quality`: set symmetric difference of quality aggregate keys
- `excluded_diagnostic`: set symmetric difference of diagnostic aggregate keys

**`_compute_common_cases(report_a, report_b)`**

Returns `(common_case_ids, case_count_a, case_count_b, common_case_count)`.

- Compute set of `result.case_id` from `report_a.results` and `report_b.results`
- `common_case_ids`: intersection, sorted
- `case_count_a`: len of A's result list
- `case_count_b`: len of B's result list
- `common_case_count`: len of intersection

#### 2.4.6 Imports

```python
from __future__ import annotations

from typing import Dict, List, Tuple

from evaluation.benchmark.version import is_comparable, parse_version
from evaluation.regression.models import (
    CompatibilityIssue,
    CompatibilityResult,
    CompatibilitySeverity,
    CompatibilityStatus,
    ComparisonMode,
)
from evaluation.runner.models import RunReport
```

#### 2.4.7 Dependencies

- `regression/models.py` — `CompatibilityIssue`, `CompatibilityResult`, `CompatibilitySeverity`, `CompatibilityStatus`, `ComparisonMode`
- `runner/models.py` — `RunReport` (reads fields, never modifies)
- `benchmark/version.py` — `is_comparable()`, `parse_version()` (pure functions)
- Standard library only otherwise

**Forbidden dependencies:**
- `regression/config.py`
- `regression/comparator.py`
- `regression/analyzer.py`
- `regression/reporter.py`
- `regression/pipeline.py`

#### 2.4.8 Data Flow

```
RunReport A ──┐
              ├──▶ CompatibilityValidator.validate()
RunReport B ──┘
              │
              ├── _gate_identity()     → issues
              ├── _gate_integrity()    → issues
              ├── _gate_schema()       → issues
              ├── _gate_metrics()      → issues
              ├── _gate_configuration() → issues
              ├── _determine_comparison_mode() → ComparisonMode
              ├── _compute_common_metrics()    → metric lists
              └── _compute_common_cases()      → case lists
              │
              ▼
         CompatibilityResult
              │
              ├── .status          → COMPARABLE | COMPARABLE_WITH_WARNINGS | REJECTED
              ├── .issues          → List[CompatibilityIssue]
              ├── .common_*        → common metrics/cases
              └── .comparison_mode → SAME_VERSION | CROSS_VERSION | UNVERSIONED
```

#### 2.4.9 Files Modified

None (new file).

#### 2.4.10 Files Created

- `backend/evaluation/regression/compatibility.py`

#### 2.4.11 Compat Considerations

The validator is designed to be extended with new gates. Add a new `_gate_*()` method and call it from `validate()`. New gates do not affect existing gate behavior.

Gate ordering is fixed (Identity → Integrity → Schema → Metrics → Configuration) and matches the cost/importance ordering in the contract.

#### 2.4.12 Risk Analysis

| Risk | Likelihood | Severity | Mitigation |
|---|---|---|---|
| `parse_version` raises on malformed `benchmark_version` string | Medium | Medium | Catch `BenchmarkVersionError`, emit `HARD_FAILURE` issue |
| `metadata` is `None` or missing `runner_config` | Low | Medium | Defensive `.get()` with defaults for all metadata access |
| `dry_run` not detectable from `RunReport` fields | Medium | Medium | Read from `metadata.runner_config.dry_run`; if absent, assume False |
| Cross-version `content_hash` check incorrectly triggers Hard Failure | Low | High | Explicit branch: if `_determine_comparison_mode() == CROSS_VERSION`, skip content hash comparison |

#### 2.4.13 Testing Strategy

**Unit — Gate 1 (Identity):**
- Same benchmark name + version → no issues
- Different benchmark names → `HARD_FAILURE`
- One benchmark, one dataset → `HARD_FAILURE`
- Same name, different major versions → `HARD_FAILURE`
- Same name, different minor versions (compatible majors) → `SOFT_WARNING`
- Both unversioned → no Hard Failure

**Unit — Gate 2 (Integrity):**
- Both `content_hash_verified=True` + matching content hash → no issues
- `content_hash_verified=False` in either → `HARD_FAILURE`
- Both `content_hash_verified=None` → `HARD_WARNING`
- `dry_run=True` in either → `HARD_FAILURE`
- Content hash mismatch (same version) → `HARD_FAILURE`

**Unit — Gate 3 (Schema):**
- Both `schema_version="1.0"` → no issues
- `schema_version="2.0"` vs `"1.0"` → `HARD_FAILURE` (major differs)
- `schema_version="1.1"` vs `"1.0"` → `SOFT_WARNING`
- Missing `schema_version` → treated as `"1.0"`

**Unit — Gate 4 (Metrics):**
- Same quality + diagnostic metrics → no issues
- Metric present in A only → `SOFT_WARNING`
- Metric present in B only → `SOFT_WARNING`
- Zero common quality metrics → `HARD_FAILURE`
- Zero common diagnostic metrics → `HARD_FAILURE`

**Unit — Gate 5 (Configuration):**
- `cases_total` differs → `SOFT_WARNING`
- `cases_errored > 0` → `SOFT_WARNING`
- `quality_pass_threshold` differs → `SOFT_WARNING`
- Per-metric threshold differs → `SOFT_WARNING` per metric

**Unit — Mode Detection:**
- Both benchmark-linked, same version → `SAME_VERSION`
- Both benchmark-linked, different compatible versions → `CROSS_VERSION`
- Both unversioned → `UNVERSIONED`

**Integration:**
- Full `validate()` with two matching RunReports → `COMPARABLE`
- Full `validate()` with different benchmarks → `REJECTED`
- Full `validate()` with config drift → `COMPARABLE_WITH_WARNINGS`
- `CompatibilityResult` contains all expected fields populated

---

### 2.5 `backend/evaluation/regression/comparator.py`

#### 2.5.1 Purpose

Compute `VersionDiff` — the raw pairwise comparison of two RunReports. This module is purely computational: it produces deltas but does not interpret them. Interpretation belongs to the analyzer.

#### 2.5.2 Classes

No classes. Module-level function + private helpers.

#### 2.5.3 Functions

**Public:**
- `compare_runs(report_a: RunReport, report_b: RunReport, compatibility: CompatibilityResult) → VersionDiff`

**Private:**
- `_compare_metrics(report_a, report_b, compatibility) → List[MetricDelta]`
- `_compare_cases(report_a, report_b, compatibility, include_cases: bool) → List[CaseDelta]`
- `_compare_categories(report_a, report_b, compatibility) → List[CategoryDelta]`
- `_compare_difficulties(report_a, report_b, compatibility) → List[DifficultyDelta]`
- `_compare_failure_breakdowns(report_a, report_b) → FailureBreakdownDelta`
- `_determine_direction(delta: float, tolerance: float, higher_is_better: bool) → DeltaDirection`
- `_safe_delta(value_a: Optional[float], value_b: Optional[float]) → Optional[float]`

#### 2.4.4 Public APIs

```
compare_runs(
    report_a: RunReport,
    report_b: RunReport,
    compatibility: CompatibilityResult,
) → VersionDiff
```

The `include_cases` control (whether to populate `case_deltas`) is read from the caller — the pipeline passes `config.include_cases` to control this. If `include_cases` is False, `case_deltas` is an empty list.

#### 2.5.5 Private Helpers — Detailed Specifications

**`_compare_metrics(report_a, report_b, compatibility) → List[MetricDelta]`**

For each metric name in `compatibility.common_quality_metrics` AND `compatibility.common_diagnostic_metrics`:

1. Look up `MetricAggregate` from `report_a.quality_aggregates[name]` (or `diagnostic_aggregates[name]`).
2. Determine `category`: `"quality"` or `"diagnostic"` based on which aggregate dict it came from.
3. Compute:
   - `mean_a`, `mean_b` from aggregates
   - `mean_delta = mean_b - mean_a`
   - `stddev_a`, `stddev_b` from aggregates
   - `stddev_delta = stddev_b - stddev_a`
   - `pass_rate_a`, `pass_rate_b` from aggregates
   - `pass_rate_delta = pass_rate_b - pass_rate_a`
   - `cases_scored_a`, `cases_scored_b` from aggregates
4. Determine `direction` via `_determine_direction(mean_delta, tolerance=0.01, higher_is_better=True)`.

**Metric source priority:** Check quality aggregates first; if not found, check diagnostic aggregates. This handles the case where metric names overlap (should not happen, but defensive).

**`_compare_cases(report_a, report_b, compatibility, include_cases: bool) → List[CaseDelta]`**

If `include_cases` is False, return `[]`.

For each `case_id` in `compatibility.common_case_ids`:

1. Find `EvaluationResult` in `report_a.results` and `report_b.results` by `case_id`. Build lookup dicts for O(1): `{r.case_id: r for r in report.results}`.
2. Compute:
   - `category`: from result A (or B, should match)
   - `difficulty`: from result A (or B, should match)
   - `quality_score_a`: `result_a.quality_score` (may be None for errored cases)
   - `quality_score_b`: `result_b.quality_score`
   - `quality_delta`: `_safe_delta(quality_score_a, quality_score_b)`
   - `diagnostic_ok_a`, `diagnostic_ok_b`: `result_a.diagnostic_ok`, `result_b.diagnostic_ok`
   - `passed_a`, `passed_b`: `result_a.passed`, `result_b.passed`
   - `per_metric_deltas`: For each metric in `compatibility.common_quality_metrics`, compute score delta from `result.quality_scores[name].score`
3. Determine `direction`:
   - Passed in A, failed in B → `REGRESSED`
   - Failed in A, passed in B → `IMPROVED`
   - Both passed or both failed → compare quality scores: if `quality_delta` is not None, `_determine_direction(quality_delta, tolerance=0.01, higher_is_better=True)`; else `UNCHANGED`
   - Either errored → `NOT_COMPARABLE`
4. `notable`: True when `abs(quality_delta or 0) > 0.05` or pass status changed.

**`_compare_categories(report_a, report_b, compatibility) → List[CategoryDelta]`**

1. Collect all unique categories from both reports' `by_category` lists.
2. For each category:
   - Find `CategoryBreakdown` in each report's `by_category` list (match by `.category` field).
   - If missing from one report → skip (no common cases).
   - Compute deltas for `count`, `pass_rate`, `quality_mean`, `diagnostic_pass_rate`.
   - `common_count`: min of the two counts (approximation; exact would require per-case category lookup).
   - `direction`: `_determine_direction(quality_mean_delta, tolerance=0.01, higher_is_better=True)`.

**`_compare_difficulties(report_a, report_b, compatibility) → List[DifficultyDelta]`**

Same pattern as `_compare_categories` but using `by_difficulty` lists and `.difficulty` field.

**`_compare_failure_breakdowns(report_a, report_b) → FailureBreakdownDelta`**

Compare `FailureBreakdown` fields directly:
- `quality_below_threshold_delta = b.quality_below_threshold - a.quality_below_threshold`
- `metric_failures_delta`: For each metric in union of keys, `b_count - a_count`
- `diagnostic_misaligned_delta = b.diagnostic_misaligned - a.diagnostic_misaligned`
- `api_error_delta = b.api_error - a.api_error`

**`_determine_direction(delta: float, tolerance: float, higher_is_better: bool) → DeltaDirection`**

```
if abs(delta) <= tolerance:
    return DeltaDirection.UNCHANGED
if higher_is_better:
    return DeltaDirection.IMPROVED if delta > 0 else DeltaDirection.REGRESSED
else:
    return DeltaDirection.IMPROVED if delta < 0 else DeltaDirection.REGRESSED
```

**`_safe_delta(value_a, value_b) → Optional[float]`**

```
if value_a is None or value_b is None:
    return None
return value_b - value_a
```

**Top-level `compare_runs()` assembly:**

```
def compare_runs(report_a, report_b, compatibility) -> VersionDiff:
    return VersionDiff(
        report_a_run_id=report_a.run_id,
        report_b_run_id=report_b.run_id,
        report_a_timestamp=report_a.timestamp,
        report_b_timestamp=report_b.timestamp,
        benchmark_name=report_a.benchmark_name or report_b.benchmark_name,
        benchmark_version_a=report_a.benchmark_version,
        benchmark_version_b=report_b.benchmark_version,
        comparison_mode=compatibility.comparison_mode,

        common_case_ids=compatibility.common_case_ids,
        cases_only_in_a=[cid for cid in ... if cid not in compatibility.common_case_ids],
        cases_only_in_b=[...],
        common_quality_metrics=compatibility.common_quality_metrics,
        common_diagnostic_metrics=compatibility.common_diagnostic_metrics,
        excluded_metrics=(compatibility.excluded_quality_metrics +
                          compatibility.excluded_diagnostic_metrics),

        quality_combined_mean_a=report_a.quality_combined_mean,
        quality_combined_mean_b=report_b.quality_combined_mean,
        quality_combined_mean_delta=(report_b.quality_combined_mean -
                                     report_a.quality_combined_mean),
        quality_combined_stddev_a=report_a.quality_combined_stddev,
        quality_combined_stddev_b=report_b.quality_combined_stddev,
        overall_pass_rate_a=report_a.overall_pass_rate,
        overall_pass_rate_b=report_b.overall_pass_rate,
        overall_pass_rate_delta=(report_b.overall_pass_rate -
                                 report_a.overall_pass_rate),

        metric_deltas=_compare_metrics(report_a, report_b, compatibility),
        case_deltas=_compare_cases(report_a, report_b, compatibility, include_cases),
        category_deltas=_compare_categories(report_a, report_b, compatibility),
        difficulty_deltas=_compare_difficulties(report_a, report_b, compatibility),
        failure_breakdown_delta=_compare_failure_breakdowns(report_a, report_b),

        compatibility_warnings=[i.message for i in compatibility.issues
                                if i.severity != CompatibilitySeverity.HARD_FAILURE],
    )
```

#### 2.5.6 Imports

```python
from __future__ import annotations

from typing import Dict, List, Optional

from evaluation.regression.models import (
    CaseDelta,
    CategoryDelta,
    DeltaDirection,
    DifficultyDelta,
    FailureBreakdownDelta,
    MetricDelta,
    VersionDiff,
)
from evaluation.regression.compatibility import CompatibilityResult
from evaluation.runner.models import (
    CategoryBreakdown,
    DifficultyBreakdown,
    EvaluationResult,
    MetricAggregate,
    RunReport,
)
```

#### 2.5.7 Dependencies

- `regression/models.py` — all delta models, `DeltaDirection`, `VersionDiff`
- `runner/models.py` — `RunReport`, `EvaluationResult`, `MetricAggregate`, `CategoryBreakdown`, `DifficultyBreakdown`, `FailureBreakdown`
- Standard library only

**Forbidden dependencies:**
- `regression/config.py` (thresholds belong to analyzer)
- `regression/analyzer.py`
- `regression/compatibility.py` (only imports `CompatibilityResult` as data, not `CompatibilityValidator`)
- `regression/reporter.py`
- `regression/pipeline.py`

#### 2.5.8 Data Flow

```
RunReport A ──┐
              │
RunReport B ──┤
              │
CompatibilityResult ──┤
              │
              ▼
         compare_runs()
              │
              ├── _compare_metrics()        → List[MetricDelta]
              ├── _compare_cases()          → List[CaseDelta]
              ├── _compare_categories()     → List[CategoryDelta]
              ├── _compare_difficulties()   → List[DifficultyDelta]
              └── _compare_failure_breakdowns() → FailureBreakdownDelta
              │
              ▼
         VersionDiff (frozen, immutable)
              │
              ▼
         analyze_diff()  [in analyzer.py]
```

#### 2.5.9 Files Modified

None (new file).

#### 2.5.10 Files Created

- `backend/evaluation/regression/comparator.py`

#### 2.5.11 Compat Considerations

The comparator is a pure function of its inputs. It does not cache, store state, or have side effects. Future additions (new delta types) add new `_compare_*()` functions and new fields to `VersionDiff` — existing comparisons are unaffected.

The `include_cases` parameter allows callers to skip case-level comparison when only aggregate results are needed, reducing computation and output size.

#### 2.5.12 Risk Analysis

| Risk | Likelihood | Severity | Mitigation |
|---|---|---|---|
| Case lookup by `case_id` is O(n²) without index | Medium | Low | Build dict index `{r.case_id: r}` before iterating |
| `EvaluationResult.quality_score` returns None for errored cases | High | Medium | `_safe_delta` handles None; errored cases flagged as `NOT_COMPARABLE` |
| Metric appears in both quality and diagnostic aggregates | Low | Low | Check quality first; if found, skip diagnostic check |
| Large case counts (>1000) make `case_deltas` list huge | Medium | Low | `include_cases` flag controls this; `max_case_findings` in config caps findings in analyzer |
| `by_category` / `by_difficulty` lists are empty (pre-aggregation runner) | Low | Medium | Return empty lists for category/difficulty deltas if source lists are empty |

#### 2.5.13 Testing Strategy

**Unit — `_compare_metrics`:**
- Two identical MetricAggregates → all deltas = 0.0, direction = UNCHANGED
- Mean improves by 0.10 → delta = 0.10, direction = IMPROVED
- Mean regresses by 0.15 → delta = -0.15, direction = REGRESSED
- Delta within tolerance (±0.005) → direction = UNCHANGED
- Metrics present in only one report excluded (via CompatibilityResult)

**Unit — `_compare_cases`:**
- Case passed in both → depend on quality delta
- Case passed in A, failed in B → direction = REGRESSED
- Case failed in A, passed in B → direction = IMPROVED
- Case errored in either → direction = NOT_COMPARABLE
- `include_cases=False` → empty list
- Per-metric deltas computed correctly

**Unit — `_compare_categories`:**
- Category in both → delta computed
- Category in A only → excluded
- Common count computed

**Unit — `_compare_difficulties`:**
- All four difficulties present → four DifficultyDelta objects
- Hard case regression detected correctly

**Unit — `_compare_failure_breakdowns`:**
- All delta fields computed
- API error increase detected

**Unit — `compare_runs` integration:**
- Returns `VersionDiff` with all fields populated
- `compatibility_warnings` carried forward
- `comparison_mode` matches input

**Unit — Edge cases:**
- Empty RunReport (no results) → empty deltas, zero aggregates
- Single-case RunReport → one CaseDelta
- RunReport with errored cases → errored cases excluded from scoring comparison

---

### 2.6 `backend/evaluation/regression/analyzer.py`

#### 2.6.1 Purpose

Interpret `VersionDiff` to produce actionable findings. Apply configurable severity thresholds. Distinguish regressions from improvements. Identify persistent failures. This is where "what changed" becomes "what matters."

#### 2.6.2 Classes

No classes. Module-level function + private helpers.

#### 2.6.3 Functions

**Public:**
- `analyze_diff(diff: VersionDiff, config: RegressionConfig) → List[RegressionFinding]`

**Private:**
- `_analyze_metric_regressions(diff, config) → List[RegressionFinding]`
- `_analyze_pass_rate_regression(diff, config) → List[RegressionFinding]`
- `_analyze_case_regressions(diff, config) → List[RegressionFinding]`
- `_analyze_category_regressions(diff, config) → List[RegressionFinding]`
- `_analyze_difficulty_regressions(diff, config) → List[RegressionFinding]`
- `_analyze_failure_breakdown(diff, config) → List[RegressionFinding]`
- `_make_finding(severity, direction, category, title, description, evidence, related_case_ids) → RegressionFinding`
- `_finding_id(counter: int) → str` — returns `f"F-{counter:03d}"`

#### 2.6.4 Public APIs

```
analyze_diff(
    diff: VersionDiff,
    config: RegressionConfig,
) → List[RegressionFinding]
```

Returns a list of findings sorted by severity (CRITICAL first, then WARNING, then INFO). Within each severity, findings are ordered by their natural category grouping.

#### 2.6.5 Private Helpers — Detailed Specifications

**`_analyze_metric_regressions(diff, config) → List[RegressionFinding]`**

For each `MetricDelta` in `diff.metric_deltas`:

1. Determine the applicable threshold for this metric:
   - `threshold = config.per_metric_thresholds.get(md.metric_name, config.quality_regression_threshold)`
   - `critical = config.per_metric_thresholds.get(md.metric_name, config.quality_critical_threshold)` (Note: per-metric overrides only apply to warning threshold; critical threshold uses `quality_critical_threshold` unless a future extension adds `per_metric_critical_thresholds`)

2. Apply severity logic:
   - `md.direction == REGRESSED` and `abs(md.mean_delta) >= critical` → `CRITICAL`
   - `md.direction == REGRESSED` and `abs(md.mean_delta) >= threshold` → `WARNING`
   - `md.direction == IMPROVED` and `abs(md.mean_delta) >= threshold` → `INFO` (notable improvement)
   - `md.direction == UNCHANGED` → no finding (not newsworthy)
   - `md.direction == NOT_COMPARABLE` → no finding

3. For diagnostic metrics: apply same threshold but note in title that this is diagnostic accuracy, not quality.

4. Title examples:
   - `"Warmth score regressed by 0.12 (0.72 → 0.60)"`
   - `"State accuracy improved by 0.08 (0.85 → 0.93)"`
   - `"Warmth score critically regressed by 0.18 (0.72 → 0.54)"`

5. Evidence dict:
   ```python
   {
       "metric_name": md.metric_name,
       "category": md.category,
       "mean_a": md.mean_a,
       "mean_b": md.mean_b,
       "mean_delta": md.mean_delta,
       "pass_rate_a": md.pass_rate_a,
       "pass_rate_b": md.pass_rate_b,
       "pass_rate_delta": md.pass_rate_delta,
       "threshold_applied": threshold,
       "critical_threshold": critical,
   }
   ```

6. `related_case_ids`: empty list for aggregate metric findings.

**`_analyze_pass_rate_regression(diff, config) → List[RegressionFinding]`**

1. `pass_rate_drop = -diff.overall_pass_rate_delta` (positive when pass rate decreased).
2. If `pass_rate_drop >= config.pass_rate_critical_threshold` → `CRITICAL`
3. If `pass_rate_drop >= config.pass_rate_warning_threshold` → `WARNING`
4. If `diff.overall_pass_rate_delta > 0` (pass rate improved) and `abs(diff.overall_pass_rate_delta) >= config.pass_rate_warning_threshold` → `INFO` (notable improvement)
5. Otherwise → no finding.

Title examples:
- `"Overall pass rate critically dropped by 25% (0.85 → 0.60)"`
- `"Overall pass rate improved by 12% (0.78 → 0.90)"`

**`_analyze_case_regressions(diff, config) → List[RegressionFinding]`**

For each `CaseDelta` in `diff.case_deltas`:

1. Skip if `notable` is False (quick filter).
2. Case passed in A, failed in B → `REGRESSED`. Severity by difficulty:
   - `"Hard"` or `"Expert"` → `CRITICAL`
   - `"Medium"` → `WARNING`
   - `"Easy"` → `WARNING` (an Easy case failing is also concerning — indicates broad regression)
3. Case failed in A, passed in B → `IMPROVED` → `INFO`
4. Case failed in both → `INFO` with `UNCHANGED` direction (persistent failure — not a regression but noted). Title: `"Persistent failure: CASE-007 (failed in both runs)"`
5. Cap total case findings at `config.max_case_findings`. If exceeded, truncate and add a summary finding: `"N additional case-level changes not shown (limit: {max_case_findings})"`.

Title examples:
- `"Case CASE-042 (Hard) regressed from pass to fail"`
- `"Case CASE-007 (Medium) improved from fail to pass"`
- `"Persistent failure: CASE-099 (Easy) — failed in both runs"`

Evidence dict includes `case_id`, `category`, `difficulty`, quality scores, and per-metric deltas.

**`_analyze_category_regressions(diff, config) → List[RegressionFinding]`**

For each `CategoryDelta`:

1. `quality_drop = -cd.quality_mean_delta`
2. `pass_rate_drop = -cd.pass_rate_delta`
3. If either drop >= `config.quality_regression_threshold` → `WARNING` (category-level regression)
4. If quality improved >= threshold → `INFO`
5. Otherwise → no finding.

Title examples:
- `"Category 'Everyday Venting' quality dropped by 0.10 (0.72 → 0.62)"`
- `"Category 'Crisis Support' pass rate improved by 15% (0.70 → 0.85)"`

**`_analyze_difficulty_regressions(diff, config) → List[RegressionFinding]`**

For each `DifficultyDelta`:

1. Same logic as category analysis, but weighted: Hard/Expert drops are `WARNING` even if below threshold (use 50% of threshold as trigger for Hard/Expert).
2. `quality_drop = -dd.quality_mean_delta`
3. Severity:
   - `Hard`/`Expert` with `quality_drop >= config.quality_regression_threshold` → `CRITICAL`
   - `Hard`/`Expert` with `quality_drop >= config.quality_regression_threshold * 0.5` → `WARNING`
   - `Easy`/`Medium` with `quality_drop >= config.quality_regression_threshold` → `WARNING`
4. Improvements → `INFO`

Title examples:
- `"Hard cases critically regressed by 0.16 in quality (0.65 → 0.49)"`
- `"Expert cases pass rate dropped by 30% (0.80 → 0.50)"`

**`_analyze_failure_breakdown(diff, config) → List[RegressionFinding]`**

1. `api_error_delta > 0` → `CRITICAL` (infrastructure issue). Title: `"API errors increased by {delta} ({a} → {b})"`
2. `diagnostic_misaligned_delta > 0` and increase >= 5 → `WARNING`. Title: `"Diagnostic misalignment increased by {delta} ({a} → {b})"`
3. `quality_below_threshold_delta > 0` → `WARNING`. Title: `"Cases below quality threshold increased by {delta} ({a} → {b})"`
4. For each metric in `metric_failures_delta` where delta > 0: `WARNING`. Title: `"Metric '{name}' failures increased by {delta} ({a} → {b})"`

**`_make_finding(...) → RegressionFinding`**

Factory function that assigns a unique `finding_id` using a module-level counter reset per `analyze_diff()` call.

**`_finding_id(counter: int) → str`**

Returns `f"F-{counter:03d}"`.

#### 2.6.6 Imports

```python
from __future__ import annotations

from typing import Any, Dict, List

from evaluation.regression.config import RegressionConfig
from evaluation.regression.models import (
    DeltaDirection,
    FindingSeverity,
    RegressionFinding,
    VersionDiff,
)
```

#### 2.6.7 Dependencies

- `regression/models.py` — `RegressionFinding`, `FindingSeverity`, `DeltaDirection`, `VersionDiff` (and all delta models within it)
- `regression/config.py` — `RegressionConfig` (thresholds)
- Standard library only

**Forbidden dependencies:**
- `regression/comparator.py`
- `regression/compatibility.py`
- `regression/reporter.py`
- `regression/pipeline.py`
- `runner/models.py` (works with delta models only, not raw RunReport)

#### 2.6.8 Data Flow

```
VersionDiff ──┐
              │
RegressionConfig ──┤
              │
              ▼
         analyze_diff()
              │
              ├── _analyze_metric_regressions()    → findings
              ├── _analyze_pass_rate_regression()  → findings
              ├── _analyze_case_regressions()      → findings
              ├── _analyze_category_regressions()  → findings
              ├── _analyze_difficulty_regressions()→ findings
              └── _analyze_failure_breakdown()     → findings
              │
              ▼
         List[RegressionFinding]  (sorted by severity)
              │
              ▼
         generate_report()  [in reporter.py]
```

#### 2.6.9 Files Modified

None (new file).

#### 2.6.10 Files Created

- `backend/evaluation/regression/analyzer.py`

#### 2.6.11 Compat Considerations

Analyzer rules are additive. New `_analyze_*()` functions can be added and called from `analyze_diff()` without modifying existing rules. Finding IDs are scoped to a single `analyze_diff()` call and do not persist.

Threshold semantics are controlled by `RegressionConfig`. Changing defaults changes behavior without code changes.

#### 2.6.12 Risk Analysis

| Risk | Likelihood | Severity | Mitigation |
|---|---|---|---|
| Finding ID collision within a report | Low | Medium | Counter reset per `analyze_diff()` call; sequential assignment |
| Too many findings (noise) overwhelms user | Medium | Medium | `max_case_findings` cap; `notable` flag filters trivial case deltas; UNCHANGED metrics produce no findings |
| Diagnostic metric regression misclassified as quality regression | Low | Medium | `MetricDelta.category` distinguishes; title includes category context |
| Hard/Expert weighting is arbitrary (50% threshold) | Medium | Low | Documented in title; configurable via future `difficulty_weights` field |
| `notable` flag incorrectly filters important case changes | Low | Medium | `notable` threshold is fixed at 0.05 quality delta or pass status change; cases that fail in both runs are always notable |

#### 2.6.13 Testing Strategy

**Unit — `_analyze_metric_regressions`:**
- Metric regressed by 0.20 (> critical 0.15) → CRITICAL finding
- Metric regressed by 0.10 (> warning 0.08) → WARNING finding
- Metric regressed by 0.03 (< warning 0.08) → no finding
- Metric improved by 0.12 (> warning) → INFO finding
- Per-metric threshold override used when present
- Diagnostic metric regression → WARNING with diagnostic context
- UNCHANGED direction → no finding

**Unit — `_analyze_pass_rate_regression`:**
- Pass rate dropped by 0.25 (> critical 0.20) → CRITICAL
- Pass rate dropped by 0.12 (> warning 0.10) → WARNING
- Pass rate dropped by 0.05 (< warning) → no finding
- Pass rate improved by 0.15 → INFO
- Negative overall_pass_rate_delta interpreted correctly (positive delta = improvement)

**Unit — `_analyze_case_regressions`:**
- Hard case passed→failed → CRITICAL
- Easy case passed→failed → WARNING
- Case failed→passed → INFO (IMPROVED)
- Case failed in both → INFO (persistent failure)
- Case passed in both, quality delta 0.02 → filter by `notable`
- Cap at `max_case_findings` → truncation summary finding

**Unit — `_analyze_category_regressions`:**
- Category quality dropped 0.10 → WARNING
- Category pass rate improved 0.12 → INFO
- Category unchanged → no finding

**Unit — `_analyze_difficulty_regressions`:**
- Hard difficulty quality dropped 0.10 → CRITICAL
- Hard difficulty quality dropped 0.05 (50% threshold hit) → WARNING
- Easy difficulty quality dropped 0.10 → WARNING
- Expert difficulty pass rate dropped 0.25 → CRITICAL

**Unit — `_analyze_failure_breakdown`:**
- API errors increased by 3 → CRITICAL
- Diagnostic misalignment increased by 10 → WARNING
- API errors decreased → no finding
- Metric failures increased → WARNING per metric

**Unit — `analyze_diff` integration:**
- Findings sorted: CRITICAL before WARNING before INFO
- Finding IDs sequential: F-001, F-002, ...
- Empty diff → empty findings list
- All six analysis functions contribute findings

---

### 2.7 `backend/evaluation/regression/reporter.py`

#### 2.7.1 Purpose

Aggregate comparator output and analyzer findings into a `RegressionReport`. Serialize to JSON. Write to disk.

#### 2.7.2 Classes

No classes. Module-level functions.

#### 2.7.3 Functions

**Public:**
- `generate_report(diff, findings, compatibility, config, run_metadata=None) → RegressionReport`
- `write_report(report: RegressionReport, output_dir: str) → str`

**Private:**
- `_build_summary(diff, findings) → RegressionSummary`
- `_report_to_dict(report: RegressionReport) → Dict[str, Any]`
- `_delta_to_dict(delta) → Dict[str, Any]` (for each delta type)
- `_finding_to_dict(finding: RegressionFinding) → Dict[str, Any]`
- `_determine_verdict(summary: RegressionSummary) → Tuple[str, str]`
- `_determine_confidence(diff: VersionDiff, findings: List[RegressionFinding]) → str`

#### 2.7.4 Public APIs

```
generate_report(
    diff: VersionDiff,
    findings: List[RegressionFinding],
    compatibility: CompatibilityResult,
    config: RegressionConfig,
    run_metadata: Optional[Dict[str, Any]] = None,
) → RegressionReport
```

```
write_report(report: RegressionReport, output_dir: str) → str
```

#### 2.7.5 Private Helpers — Detailed Specifications

**`_build_summary(diff, findings) → RegressionSummary`**

Aggregate findings into counts and lists:

```python
RegressionSummary(
    overall_verdict="...",        # from _determine_verdict()
    verdict_confidence="...",     # from _determine_confidence()
    total_regressions=count of REGRESSED findings,
    total_improvements=count of IMPROVED findings,
    critical_count=count of CRITICAL findings,
    warning_count=count of WARNING findings,
    info_count=count of INFO findings,
    metrics_regressed=[names of metrics with REGRESSED direction],
    metrics_improved=[names of metrics with IMPROVED direction],
    metrics_unchanged=[names of metrics with UNCHANGED direction],
    cases_regressed_count=count of case findings with REGRESSED direction,
    cases_improved_count=count of case findings with IMPROVED direction,
    cases_persistent_failure_count=count of case findings for persistent failures,
)
```

**`_determine_verdict(summary: RegressionSummary) → Tuple[str, str]`**

Logic:
- `critical_count > 0` → `"regressed"`
- `warning_count > 0` and `total_regressions > 0` → `"regressed"`
- `warning_count > 0` and `total_regressions == 0` → `"mixed"`
- `total_improvements > 0` and `total_regressions == 0` and `warning_count == 0` → `"improved"`
- `total_regressions == 0` and `total_improvements == 0` and `info_count >= 0` → `"unchanged"`
- `critical_count == 0` and `warning_count > 0` and `total_regressions > 0` and `total_improvements > 0` → `"mixed"`

**`_determine_confidence(diff, findings) → str`**

- `"high"`: Both reports have >= 50 common cases AND >= 3 common quality metrics AND findings are consistent (all point same direction)
- `"medium"`: 20–49 common cases OR some mixed direction findings
- `"low"`: < 20 common cases OR only one common quality metric

**`_report_to_dict(report: RegressionReport) → Dict[str, Any]`**

Mirrors the serialization pattern from `calibration/reporter.py::_report_to_dict()` and `runner/pipeline.py::_serialize_report()`.

Structure:
```python
{
    "run_id": report.run_id,
    "timestamp": report.timestamp,
    "schema_version": report.schema_version,
    "report_a_path": report.report_a_path,
    "report_b_path": report.report_b_path,
    "report_a_run_id": report.report_a_run_id,
    "report_b_run_id": report.report_b_run_id,
    "compatibility": {
        "status": report.compatibility_status,
        "warnings": report.compatibility_warnings,
    },
    "version_diff": _version_diff_to_dict(report.version_diff) if report.version_diff else None,
    "findings": [_finding_to_dict(f) for f in report.findings],
    "summary": {
        "overall_verdict": report.summary.overall_verdict,
        "verdict_confidence": report.summary.verdict_confidence,
        "total_regressions": report.summary.total_regressions,
        "total_improvements": report.summary.total_improvements,
        "critical_count": report.summary.critical_count,
        "warning_count": report.summary.warning_count,
        "info_count": report.summary.info_count,
        "metrics_regressed": report.summary.metrics_regressed,
        "metrics_improved": report.summary.metrics_improved,
        "metrics_unchanged": report.summary.metrics_unchanged,
        "cases_regressed_count": report.summary.cases_regressed_count,
        "cases_improved_count": report.summary.cases_improved_count,
        "cases_persistent_failure_count": report.summary.cases_persistent_failure_count,
    },
    "config_snapshot": report.config_snapshot,
    "metadata": report.metadata,
}
```

**`_version_diff_to_dict(diff: VersionDiff) → Dict[str, Any]`**

Serializes the complete VersionDiff. Rounds all float values to 4 decimal places. Sub-dicts for each delta list.

**`_finding_to_dict(finding: RegressionFinding) → Dict[str, Any]`**

```python
{
    "finding_id": finding.finding_id,
    "severity": finding.severity.value,
    "direction": finding.direction.value,
    "category": finding.category,
    "title": finding.title,
    "description": finding.description,
    "evidence": finding.evidence,
    "related_case_ids": finding.related_case_ids,
}
```

**`write_report(report, output_dir) → str`**

1. Create `Path(output_dir)`, `mkdir(parents=True, exist_ok=True)`.
2. Filename: `f"regression_report_{report.run_id}.json"`.
3. Serialize via `json.dumps(_report_to_dict(report), ensure_ascii=False, indent=2)`.
4. Write to file.
5. Log: `"Regression report written: {path} ({size} bytes)."`
6. Return the file path as string.

**`generate_report(...)` assembly:**

```python
def generate_report(diff, findings, compatibility, config, run_metadata=None):
    run_id = str(uuid.uuid4())[:8]
    timestamp = datetime.now(timezone.utc).isoformat()

    summary = _build_summary(diff, findings)
    verdict, confidence = _determine_verdict(summary)
    summary.overall_verdict = verdict   # Note: RegressionSummary is frozen — see note below
    summary.verdict_confidence = confidence

    return RegressionReport(
        run_id=run_id,
        timestamp=timestamp,
        schema_version="1.0",
        report_a_path=config.report_a_path,
        report_b_path=config.report_b_path,
        report_a_run_id=diff.report_a_run_id,
        report_b_run_id=diff.report_b_run_id,
        compatibility_status=compatibility.status.value,
        compatibility_warnings=[i.message for i in compatibility.issues
                                if i.severity != CompatibilitySeverity.HARD_FAILURE],
        version_diff=diff,
        findings=findings,
        summary=summary,
        config_snapshot={
            "quality_regression_threshold": config.quality_regression_threshold,
            "quality_critical_threshold": config.quality_critical_threshold,
            "pass_rate_warning_threshold": config.pass_rate_warning_threshold,
            "pass_rate_critical_threshold": config.pass_rate_critical_threshold,
            "per_metric_thresholds": config.per_metric_thresholds,
            "delta_tolerance": config.delta_tolerance,
            "severity_profile": config.severity_profile,
        },
        metadata=run_metadata or {},
    )
```

**Design note on frozen `RegressionSummary`:** Since `RegressionSummary` is frozen, `overall_verdict` and `verdict_confidence` must be set at construction time, not after. The flow is:
1. `_build_summary()` computes all count-based fields.
2. `_determine_verdict()` and `_determine_confidence()` are called before `RegressionSummary(...)` constructor.
3. `RegressionSummary` is constructed with all fields including verdict and confidence.

#### 2.7.6 Imports

```python
from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from evaluation.regression.config import RegressionConfig
from evaluation.regression.models import (
    CaseDelta,
    CategoryDelta,
    CompatibilityResult,
    CompatibilitySeverity,
    DeltaDirection,
    DifficultyDelta,
    FailureBreakdownDelta,
    FindingSeverity,
    MetricDelta,
    RegressionFinding,
    RegressionReport,
    RegressionSummary,
    VersionDiff,
)
```

#### 2.7.7 Dependencies

- `regression/models.py` — all models
- `regression/config.py` — `RegressionConfig`
- Standard library: `json`, `logging`, `uuid`, `datetime`, `pathlib`, `typing`

**Forbidden dependencies:**
- `regression/comparator.py`
- `regression/analyzer.py`
- `regression/compatibility.py` (imports `CompatibilityResult` as data only)
- `regression/pipeline.py`
- `runner/models.py`

#### 2.7.8 Data Flow

```
VersionDiff ────┐
Findings ───────┤
Compatibility ──┤──▶ generate_report() ──▶ RegressionReport
Config ─────────┤                              │
Metadata ───────┘                              │
                                               ▼
                                        _report_to_dict()
                                               │
                                               ▼
                                        write_report()
                                               │
                                               ▼
                                        reports/regression/
                                        regression_report_{run_id}.json
```

#### 2.7.9 Files Modified

None (new file).

#### 2.7.10 Files Created

- `backend/evaluation/regression/reporter.py`

#### 2.7.11 Compat Considerations

The JSON output format mirrors the established patterns in `runner/pipeline.py::_serialize_report()` and `calibration/reporter.py::_report_to_dict()`. Float values are rounded to 4 decimal places. Enum values are serialized as their `.value` strings.

Report file naming follows the `calibration_report_{run_id}.json` pattern.

#### 2.7.12 Risk Analysis

| Risk | Likelihood | Severity | Mitigation |
|---|---|---|---|
| Large `VersionDiff` (1000+ case deltas) produces huge JSON | Medium | Medium | `include_cases` flag controls case delta inclusion; `max_case_findings` caps findings |
| JSON round-trip loses Optional[float] distinctions (None vs 0.0) | Low | Low | `json.dumps` preserves `None` as `null`; explicit None handling in `_report_to_dict` |
| `uuid.uuid4()[:8]` collision | Low | Low | 8 hex chars = 2^32 space; collision probability negligible for regression run counts |
| File write permission errors | Low | Medium | Let `OSError` propagate; pipeline catches and logs |

#### 2.7.13 Testing Strategy

**Unit — `_build_summary`:**
- 3 CRITICAL, 2 WARNING, 1 INFO findings → correct counts
- All REGRESSED findings → total_regressions matches, total_improvements = 0
- Mixed findings → metrics_regressed/improved/unchanged lists correct

**Unit — `_determine_verdict`:**
- critical_count > 0 → "regressed"
- Only improvements → "improved"
- No findings → "unchanged"
- Both regressions and improvements → "mixed"

**Unit — `_determine_confidence`:**
- 50+ common cases, 3+ metrics → "high"
- 20–49 common cases → "medium"
- < 20 common cases → "low"

**Unit — `_report_to_dict`:**
- All fields present in output dict
- Enum values serialized as strings
- None fields preserved as null
- Nested structures (deltas, findings) correctly serialized
- Round-trip: dict → (no parse needed, one-way serialization)

**Unit — `write_report`:**
- Report written to correct path
- File exists and is valid JSON
- Returns correct path string
- `output_dir` created if not exists

**Integration — `generate_report`:**
- Full `RegressionReport` constructed with all fields populated
- `config_snapshot` contains relevant config fields
- `run_metadata` passed through correctly
- `compatibility_warnings` extracted from issues

---

### 2.8 `backend/evaluation/regression/pipeline.py`

#### 2.8.1 Purpose

Orchestrate the end-to-end regression analysis. Wire together: load reports → validate compatibility → compare → analyze → report.

#### 2.8.2 Classes

| Class | Type | Purpose |
|---|---|---|
| `RegressionPipeline` | Plain class | Holds config; `run()` orchestrates the full flow |

#### 2.8.3 Functions

**Public (methods on RegressionPipeline):**
- `__init__(self, config: RegressionConfig) → None`
- `run(self) → RegressionReport`

**Private (methods on RegressionPipeline):**
- `_load_report(path: str) → RunReport`
- `_deserialize_runreport(data: Dict[str, Any]) → RunReport`

#### 2.8.4 Public APIs

```
class RegressionPipeline:
    def __init__(self, config: RegressionConfig) -> None
    def run(self) -> RegressionReport
```

**`__init__` behavior:**
- Stores config
- No validation beyond what `RegressionConfig.__post_init__` already did
- No file I/O

**`run()` behavior:**

```
1. LOAD
   ├── report_a = _load_report(config.report_a_path)
   └── report_b = _load_report(config.report_b_path)

2. VALIDATE
   ├── validator = CompatibilityValidator()
   ├── compatibility = validator.validate(report_a, report_b)
   └── IF compatibility.status == REJECTED:
       ├── Generate error RegressionReport with compatibility info
       └── write_report(report, config.output_dir)
       └── RETURN report (caller decides whether to raise)

3. COMPARE
   └── diff = compare_runs(report_a, report_b, compatibility)

4. ANALYZE
   └── findings = analyze_diff(diff, config)

5. REPORT
   ├── report = generate_report(diff, findings, compatibility, config)
   ├── path = write_report(report, config.output_dir)
   ├── log.info("Regression report written: %s", path)
   └── RETURN report
```

**Error handling:**
- File not found at `report_a_path` / `report_b_path`: `FileNotFoundError` raised with clear message.
- Invalid JSON: `json.JSONDecodeError` raised with path context.
- Deserialization failure (missing required fields): `ValueError` raised.
- Compatibility REJECTED: Report still generated and written (with `version_diff=None`, empty findings, verdict="rejected"). Returned normally — caller inspects `report.compatibility_status`.

#### 2.8.5 Private Helpers — Detailed Specifications

**`_load_report(path: str) → RunReport`**

1. `path_obj = Path(path)`
2. If not `path_obj.exists()`: raise `FileNotFoundError(f"RunReport not found: {path}")`
3. `data = json.loads(path_obj.read_text(encoding="utf-8"))`
4. Return `_deserialize_runreport(data)`

**`_deserialize_runreport(data: Dict[str, Any]) → RunReport`**

This is the inverse of `EvaluationPipeline._serialize_report()`. It reconstructs a `RunReport` object from the JSON dict.

The JSON structure produced by `_serialize_report()` is:

```json
{
    "run_id": "...",
    "timestamp": "...",
    "dataset_path": "...",
    "benchmark_name": "...",
    "benchmark_version": "...",
    "content_hash_verified": true,
    "schema_version": "1.0",
    "content_hash": "abc123...",
    "totals": { ... },
    "diagnostic_summary": { ... },
    "response_quality_summary": { ... },
    "by_category": [ ... ],
    "by_difficulty": [ ... ],
    "failure_breakdown": { ... },
    "errors": [ ... ],
    "metadata": { ... }
}
```

**Reconstruction logic:**

1. Extract top-level fields directly: `run_id`, `timestamp`, `dataset_path`, `benchmark_name`, `benchmark_version`, `content_hash_verified`.
2. Extract `schema_version` (default `"1.0"` if absent).
3. Extract `content_hash` (default `None` if absent).
4. From `totals`: `cases_total`, `cases_run`, `cases_errored`, `cases_passed`, `cases_failed`.
5. From `diagnostic_summary`: reconstruct `Dict[str, MetricAggregate]`. Each entry → `MetricAggregate(mean, stddev, pass_rate, cases_scored)`.
6. From `response_quality_summary`: extract `combined_mean` → `quality_combined_mean`, `combined_stddev` → `quality_combined_stddev`. Remaining keys → `Dict[str, MetricAggregate]` same as diagnostic.
7. From `by_category`: reconstruct `List[CategoryBreakdown]`.
8. From `by_difficulty`: reconstruct `List[DifficultyBreakdown]`.
9. From `failure_breakdown`: reconstruct `FailureBreakdown`.
10. `errors`: `List[str]` directly.
11. `metadata`: `Dict[str, Any]` directly.
12. `results`: **Cannot be fully reconstructed.** The summary JSON does not contain per-case results. Set `results=[]` — the summary report format omits case-level detail. This is acceptable because regression comparison uses aggregate data from the summary.
    - **If per-case comparison is needed**, the pipeline would need to load `{run_id}_cases.json` as well. For MVP, per-case data is not required since:
      - Metric comparison uses aggregates
      - Category/Difficulty comparison uses breakdowns
      - Failure breakdown comparison uses the failure_breakdown struct
    - **Limitation:** Per-case regression analysis (`_compare_cases`) requires case-level data. Design decision: **MVP regression works at the aggregate level only.** Case deltas are excluded when loading from summary JSON. A future enhancement can load cases.json for detailed comparison.

**Revised design decision (important):**

Since `summary.json` lacks individual `EvaluationResult` objects, `compare_runs()` cannot compute `CaseDelta` objects from summary-only data. There are three options:

1. **Load `{run_id}_cases.json`** — Requires a second file read per report. Cases JSON contains per-case scores but not the full `EvaluationResult` structure (it uses `_serialize_case_report` format). This is feasible.

2. **Skip case-level comparison in MVP** — `case_deltas` is always empty. Regression works at the aggregate level only.

3. **Require `RunReport` objects to be passed directly** — Skip file I/O; caller passes in-memory RunReport objects. This is useful for programmatic use but not for the primary CLI/file-based workflow.

**Decision: Option 1 (load cases.json)** — The pipeline loads both summary and cases files. The `_load_report` method becomes:

```python
def _load_report(self, path: str) -> RunReport:
    # Load summary JSON
    summary_path = Path(path)
    ...
    report = _deserialize_runreport(summary_data)

    # Load cases JSON (derive path from summary path)
    # summary: run_20260714T120000_0001_summary.json
    # cases:   run_20260714T120000_0001_cases.json
    cases_path = _derive_cases_path(path)
    if cases_path and cases_path.exists():
        cases_data = json.loads(cases_path.read_text(encoding="utf-8"))
        report.results = [_deserialize_case_result(c) for c in cases_data]

    return report
```

**`_derive_cases_path(summary_path: str) → Optional[Path]`**

Pattern: `{run_id}_summary.json` → `{run_id}_cases.json`. Extract run_id prefix, construct sibling path.

**`_deserialize_case_result(data: Dict[str, Any]) → EvaluationResult`**

Reconstruct one `EvaluationResult` from the cases.json format (produced by `_serialize_case_report`). Fields: `case_id`, `status`, `generated_response`, `generated_state`, `generated_strategy`, quality and diagnostic scores as `MetricScore` objects.

**Important caveat on MetricScore reconstruction:** The serialized format stores `{"score": 0.85, "passed": true, "details": {...}}`. `MetricScore` is a frozen dataclass. Reconstruction requires `MetricScore(score=..., passed=..., details=...)`. The `name` and `version` fields of `MetricScore` default to `""` since they are not serialized in case reports. Also `category` and `type` have defaults. This is acceptable — regression uses only `score` and `passed` from `MetricScore`.

#### 2.8.6 Imports

```python
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

from evaluation.regression.analyzer import analyze_diff
from evaluation.regression.comparator import compare_runs
from evaluation.regression.compatibility import CompatibilityValidator
from evaluation.regression.config import RegressionConfig
from evaluation.regression.models import (
    CompatibilitySeverity,
    CompatibilityStatus,
    RegressionReport,
)
from evaluation.regression.reporter import generate_report, write_report
from evaluation.runner.models import (
    CategoryBreakdown,
    DifficultyBreakdown,
    EvaluationResult,
    ExecutionMetadata,
    FailureBreakdown,
    MetricAggregate,
    MetricScore,
    RunReport,
)
```

#### 2.8.7 Dependencies

- Every regression module: `models`, `config`, `compatibility`, `comparator`, `analyzer`, `reporter`
- `runner/models.py` — for deserialization (`RunReport`, `EvaluationResult`, `MetricAggregate`, etc.)
- Standard library: `json`, `logging`, `pathlib`, `typing`

**Forbidden dependencies:**
- `benchmark/` (indirectly via `compatibility.py` only)
- `runner/pipeline.py`
- `runner/executor.py`
- `runner/loader.py`
- `metrics/`
- `calibration/`

#### 2.8.8 Data Flow

```
RegressionPipeline.run()
    │
    ├── 1. LOAD
    │   ├── _load_report(config.report_a_path)
    │   │   ├── summary.json → RunReport (aggregates + metadata)
    │   │   └── cases.json → EvaluationResult[] (if available)
    │   └── _load_report(config.report_b_path)
    │
    ├── 2. VALIDATE
    │   └── CompatibilityValidator.validate(report_a, report_b)
    │       → CompatibilityResult
    │
    ├── 3. COMPARE
    │   └── compare_runs(report_a, report_b, compatibility)
    │       → VersionDiff
    │
    ├── 4. ANALYZE
    │   └── analyze_diff(version_diff, config)
    │       → List[RegressionFinding]
    │
    └── 5. REPORT
        ├── generate_report(diff, findings, compatibility, config)
        │   → RegressionReport
        └── write_report(report, config.output_dir)
            → file path
```

#### 2.8.9 Files Modified

None (new file).

#### 2.8.10 Files Created

- `backend/evaluation/regression/pipeline.py`

#### 2.8.11 Compat Considerations

The pipeline is the primary entry point. Its `run()` method signature is stable. The internal flow (LOAD → VALIDATE → COMPARE → ANALYZE → REPORT) is the canonical regression workflow.

Compatibility REJECTED behavior: The pipeline writes a valid `RegressionReport` with `version_diff=None` and `compatibility_status="rejected"`. This ensures that even failed comparisons produce a traceable artifact.

#### 2.8.12 Risk Analysis

| Risk | Likelihood | Severity | Mitigation |
|---|---|---|---|
| `cases.json` not found (only summary exists) | Medium | Low | Graceful: `results` stays empty; case-level comparison skipped; log warning |
| `cases.json` path derivation fails for non-standard naming | Low | Medium | Fall back to `path.replace("_summary.json", "_cases.json")`; log if not found |
| `MetricScore` reconstruction with incomplete fields | Low | Low | Regression uses only `score` and `passed`; `name`/`version` defaults are acceptable |
| Large reports (1000+ cases) cause memory pressure during deserialization | Low | Medium | `max_case_findings` cap in analyzer controls output; case delta computation is O(n) |
| `_deserialize_runreport` field mismatch with future `RunReport` versions | Low | High | Schema version gate (Gate 3) rejects incompatible major versions before deserialization |

#### 2.8.13 Testing Strategy

**Unit — `_load_report`:**
- Loads valid summary.json → RunReport with aggregates populated
- Loads summary + cases → RunReport with `results` populated
- Missing file → FileNotFoundError
- Invalid JSON → json.JSONDecodeError
- cases.json not found → results empty, warning logged

**Unit — `_deserialize_runreport`:**
- Full JSON with all fields → complete RunReport
- JSON missing `schema_version` → defaults to "1.0"
- JSON missing `content_hash` → defaults to None
- Aggregates correctly reconstructed as MetricAggregate objects
- Breakdowns correctly reconstructed

**Unit — `_deserialize_case_result`:**
- Valid case JSON → EvaluationResult with correct fields
- Case with quality scores → quality_scores dict populated
- Case with diagnostic scores → diagnostic_scores dict populated
- Case with error status → execution.status == "error"

**Unit — `_derive_cases_path`:**
- `run_001_summary.json` → `run_001_cases.json`
- Non-standard naming → returns None or falls back

**Integration — `RegressionPipeline.run()`:**
- Full happy path: two valid RunReport JSONs → RegressionReport written to disk
- Compatibility REJECTED → report with "rejected" status written
- File not found → FileNotFoundError
- Empty reports (no cases) → empty diffs, empty findings, "unchanged" verdict
- Config controls flow: `include_cases=False` → case deltas empty

**End-to-end (manual verification pattern):**
- Run runner pipeline twice (baseline + current) against a benchmark
- Run regression pipeline comparing the two reports
- Verify output file exists at `reports/regression/regression_report_*.json`
- Verify JSON structure matches schema
- Verify findings make sense (no spurious regressions when comparing identical runs)

---

## 3. Cross-Cutting Concerns

### 3.1 Import Order and Circular Dependency Prevention

The dependency graph is a DAG:

```
models.py          ← LEAF
config.py          ← LEAF
    ▲
    │
compatibility.py   ← models, runner/models, benchmark/version
comparator.py      ← models, runner/models
analyzer.py        ← models, config
reporter.py        ← models, config
    ▲
    │
pipeline.py        ← all regression modules + runner/models
    ▲
    │
__init__.py        ← all regression modules
```

No module imports a module that imports it. `__init__.py` imports last and only re-exports.

### 3.2 Float Precision

All float values in JSON output are rounded to 4 decimal places. This matches the existing convention in `runner/pipeline.py::_serialize_report()` and `calibration/reporter.py::_report_to_dict()`.

### 3.3 Enum Serialization

All enums serialize as their `.value` string in JSON output. This matches the calibration reporter pattern.

### 3.4 Logging

Every module uses `logging.getLogger(__name__)`. Log levels:
- `INFO`: Report generation, file writes, pipeline start/complete
- `WARNING`: Compatibility issues, missing optional files, threshold on boundary
- `ERROR`: Deserialization failures, file write errors

### 3.5 Error Handling Strategy

| Error | Module | Behavior |
|---|---|---|
| File not found | pipeline | `FileNotFoundError` raised |
| Invalid JSON | pipeline | `json.JSONDecodeError` raised |
| Missing required fields in JSON | pipeline | `ValueError` raised with field name |
| Compatibility HARD_FAILURE | pipeline | Report generated with `REJECTED` status; no exception |
| Write permission error | reporter | `OSError` propagated |
| Malformed benchmark_version | compatibility | Caught; emitted as HARD_FAILURE issue |

### 3.6 Report File Naming

```
reports/regression/
└── regression_report_{run_id}.json
```

Where `run_id` is the 8-char hex UUID generated in `generate_report()`.

---

## 4. Test File Specification

### 4.1 Test Files Created

| # | File | Covers |
|---|---|---|
| 1 | `tests/evaluation/regression/test_models.py` | All models (construction, frozen, defaults, enums) |
| 2 | `tests/evaluation/regression/test_config.py` | RegressionConfig (defaults, validation, edge cases) |
| 3 | `tests/evaluation/regression/test_compatibility.py` | All 5 gates, mode detection, edge cases |
| 4 | `tests/evaluation/regression/test_comparator.py` | compare_runs, all delta types, edge cases |
| 5 | `tests/evaluation/regression/test_analyzer.py` | analyze_diff, all analysis functions, threshold logic |
| 6 | `tests/evaluation/regression/test_reporter.py` | generate_report, write_report, serialization |
| 7 | `tests/evaluation/regression/test_pipeline.py` | RegressionPipeline.run(), deserialization, error paths |
| 8 | `tests/evaluation/regression/conftest.py` | Shared fixtures (sample RunReports, Configs) |

### 4.2 Test Fixtures (conftest.py)

Key fixtures:

- `sample_run_report_a` / `sample_run_report_b` — Two valid `RunReport` objects with known differences (some metrics regressed, some improved, some cases changed)
- `sample_run_report_identical` — Two identical RunReports (to verify no false regressions)
- `sample_run_report_different_benchmark` — RunReports from different benchmarks (to verify HARD_FAILURE)
- `sample_run_report_unversioned` — RunReports without benchmark linkage (to verify UNVERSIONED mode)
- `sample_config` — Default `RegressionConfig`
- `sample_config_strict` — `RegressionConfig` with lower thresholds
- `sample_summary_json` / `sample_cases_json` — File contents for deserialization tests
- `temp_output_dir` — `tmp_path` fixture for file write tests

### 4.3 Test Count Estimate

| Module | Approximate Tests |
|---|---|
| models | 40 |
| config | 20 |
| compatibility | 50 |
| comparator | 45 |
| analyzer | 55 |
| reporter | 30 |
| pipeline | 35 |
| runner/models (modified) | 5 |
| runner/pipeline (modified) | 5 |
| **Total new tests** | **~285** |
| Existing tests | 728 |
| **Combined** | **~1013** |

---

## 5. Implementation Order

The recommended order for Phase 3.4 (implementation):

1. **Prerequisite changes** (runner/models.py + runner/pipeline.py) — ~30 min
   - Two field additions, two pipeline assignments
   - Run existing 728 tests to verify no regressions

2. **regression/models.py** — ~45 min
   - All enums and frozen dataclasses
   - Tests for construction, defaults, frozen behavior

3. **regression/config.py** — ~30 min
   - RegressionConfig with validation
   - Tests for threshold validation

4. **regression/compatibility.py** — ~2 hours
   - Most complex single module (5 gates, 25+ matrix checks)
   - Tests for every gate, every severity level

5. **regression/comparator.py** — ~1.5 hours
   - Delta computation for all types
   - Tests for correctness of every delta field

6. **regression/analyzer.py** — ~1.5 hours
   - Finding extraction with threshold logic
   - Tests for severity classification

7. **regression/reporter.py** — ~1 hour
   - Report generation and serialization
   - Tests for JSON structure

8. **regression/pipeline.py** — ~1.5 hours
   - Orchestration + deserialization
   - Integration tests

9. **regression/__init__.py** — ~15 min
   - Re-export all public types

---

## 6. Verification Checklist (For Review)

- [ ] All model dataclasses are frozen where specified
- [ ] No circular imports exist (verify via `python -c "from evaluation.regression import RegressionPipeline"`)
- [ ] `RegressionConfig.__post_init__` enforces all threshold constraints
- [ ] CompatibilityValidator executes all 5 gates
- [ ] CompatibilityValidator does not abort early (collects all issues)
- [ ] `compare_runs` does not import `RegressionConfig`
- [ ] `analyze_diff` does not import `compare_runs`
- [ ] `generate_report` does not import `analyze_diff`
- [ ] `_deserialize_runreport` correctly handles missing `schema_version` and `content_hash`
- [ ] `_derive_cases_path` gracefully handles missing cases files
- [ ] Regression package never imports `runner/pipeline.py`, `runner/executor.py`, `runner/loader.py`
- [ ] Regression package never imports `benchmark/models.py`, `benchmark/loader.py` (only `benchmark/version.py` for `is_comparable`)
- [ ] Regression package never imports `metrics/` or `calibration/`
- [ ] All float values rounded to 4 decimal places in JSON output
- [ ] All enum values serialized as `.value` strings
- [ ] Report file naming follows `regression_report_{run_id}.json` pattern
- [ ] Existing 728 tests continue to pass
- [ ] New tests cover all edge cases specified in §2.x.13 sections

---

## 7. Stop

This concludes the Regression Exact Diff Plan.

No code has been written.
No files have been modified.
No tests have been created.

Every file has been specified with:
1. Purpose
2. Classes
3. Functions
4. Public APIs
5. Private helpers
6. Imports
7. Dependencies
8. Data flow
9. Files modified
10. Files created
11. Files intentionally NOT modified
12. Backward compatibility considerations
13. Risk analysis
14. Testing strategy

This document is the authoritative implementation guide for Phase 3.4 (Regression Implementation).

The architecture decisions from PHASE3_REGRESSION_ARCHITECTURE.md are preserved.
The compatibility rules from PHASE3_COMPATIBILITY_CONTRACT.md are implemented exactly.
The codebase constraints from PHASE3_CODEBASE_SURVEY.md are respected.

**One design decision documented here (not in the architecture doc):** Per-case regression comparison requires loading `cases.json` in addition to `summary.json`. The pipeline implements this via `_derive_cases_path()` and `_deserialize_case_result()`. When cases.json is unavailable, case-level comparison is skipped gracefully with a warning log.

Wait for review before implementation.
