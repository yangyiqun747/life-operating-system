# Phase 3 — Regression Package Architecture

> **Version:** 1.0
>
> **Status:** Design (no implementation)
>
> **Date:** 2026-07-14
>
> **Purpose:** Complete architecture for `evaluation/regression/` — the subsystem that detects, measures, and reports quality changes between evaluation runs.
>
> **Dependencies:** Codebase Survey (PHASE3_CODEBASE_SURVEY.md), Compatibility Contract (PHASE3_COMPATIBILITY_CONTRACT.md)
>
> **Constraints:** Design only. No code. No file modifications. Preserve benchmark immutability and runner independence.

---

## 1. Package Structure

```
evaluation/
├── regression/                          # NEW PACKAGE
│   ├── __init__.py                      # Public API surface
│   ├── models.py                        # All immutable data models
│   ├── config.py                        # RegressionConfig
│   ├── compatibility.py                 # CompatibilityValidator (from contract)
│   ├── comparator.py                    # VersionDiff computation
│   ├── analyzer.py                      # Severity classification, finding extraction
│   ├── reporter.py                      # RegressionReport generation + JSON output
│   └── pipeline.py                      # End-to-end orchestration
│
├── benchmark/                           # EXISTING — unchanged
├── runner/                              # EXISTING — RunReport gains 2 fields only
├── metrics/                             # EXISTING — unchanged
└── calibration/                         # EXISTING — unchanged
```

### 1.1 Module Responsibilities

#### `regression/__init__.py`

**Responsibility:** Public API surface. Re-exports every type and function that external consumers need.

**Exports:**
- Models: `RegressionReport`, `VersionDiff`, `MetricDelta`, `CaseDelta`, `CategoryDelta`, `DifficultyDelta`, `RegressionFinding`, `FindingSeverity`, `DeltaDirection`
- Compatibility: `CompatibilityValidator`, `CompatibilityResult`, `CompatibilityIssue`, `CompatibilitySeverity`, `ComparisonMode`
- Config: `RegressionConfig`
- Pipeline: `RegressionPipeline`
- Comparator: `compare_runs` (for advanced users who want raw deltas without analysis)
- Analyzer: (internal — not exported directly)
- Reporter: `write_regression_report`

**Does NOT export:** Internal implementation details, helper functions, serialization internals.

---

#### `regression/models.py`

**Responsibility:** Define every immutable data model used by the regression subsystem. All dataclasses are frozen where practical.

**Models defined:**

| Model | Frozen? | Purpose |
|---|---|---|
| `DeltaDirection` | Enum | `IMPROVED`, `REGRESSED`, `UNCHANGED`, `NOT_COMPARABLE` |
| `FindingSeverity` | Enum | `CRITICAL`, `WARNING`, `INFO` |
| `MetricDelta` | Yes | Per-metric change between two runs |
| `CaseDelta` | Yes | Per-case change between two runs |
| `CategoryDelta` | Yes | Per-category aggregate change |
| `DifficultyDelta` | Yes | Per-difficulty aggregate change |
| `FailureBreakdownDelta` | Yes | Change in failure distribution |
| `VersionDiff` | Yes | Complete pairwise comparison of two RunReports |
| `RegressionFinding` | Yes | One actionable regression or improvement |
| `RegressionSummary` | Yes | Aggregate statistics for the regression report |
| `RegressionReport` | Yes | Top-level regression output artifact |

**Dependencies:**
- `runner/models.py` — `RunReport`, `EvaluationResult`, `MetricAggregate`, `CategoryBreakdown`, `DifficultyBreakdown`, `FailureBreakdown`
- Standard library only (dataclasses, enum, typing)

**Forbidden dependencies:**
- `regression/config.py` (models must not depend on configuration)
- `regression/compatibility.py`
- `regression/comparator.py`
- `benchmark/` (regression reads benchmark data from RunReport, not directly)

---

#### `regression/config.py`

**Responsibility:** Define `RegressionConfig` — centralized configuration for one regression analysis run. All fields have sensible defaults.

**Configuration fields:**

| Field | Type | Default | Purpose |
|---|---|---|---|
| `report_a_path` | `str` | `""` | Path to baseline RunReport JSON |
| `report_b_path` | `str` | `""` | Path to current RunReport JSON |
| `output_dir` | `str` | `"reports/regression"` | Where to write RegressionReport |
| `quality_regression_threshold` | `float` | `0.08` | Mean quality score delta that triggers WARNING |
| `quality_critical_threshold` | `float` | `0.15` | Mean quality score delta that triggers CRITICAL |
| `pass_rate_warning_threshold` | `float` | `0.10` | Pass rate drop (ratio) triggering WARNING |
| `pass_rate_critical_threshold` | `float` | `0.20` | Pass rate drop (ratio) triggering CRITICAL |
| `per_metric_thresholds` | `Dict[str, float]` | `{}` | Per-metric override of quality_regression_threshold |
| `fail_on_critical` | `bool` | `False` | Exit non-zero when critical regressions found |
| `include_cases` | `bool` | `True` | Include per-case deltas in output |
| `max_case_findings` | `int` | `50` | Cap on per-case findings in report |

**Validation:** `__post_init__` validates threshold ranges (0.0–1.0 for score deltas, 0.0–1.0 for pass rate deltas).

**Dependencies:** None beyond standard library. Config is a leaf node in the dependency graph.

---

#### `regression/compatibility.py`

**Responsibility:** Implement the `CompatibilityValidator` as specified in the Compatibility Contract (PHASE3_COMPATIBILITY_CONTRACT.md §5). Execute the 5-gate validation flow. Produce a `CompatibilityResult` that gates whether regression analysis proceeds.

**Public API:**

```
CompatibilityValidator:
    validate(report_a: RunReport, report_b: RunReport) → CompatibilityResult
```

**Internal structure:**
- One method per gate (`_gate_identity`, `_gate_integrity`, `_gate_schema`, `_gate_metrics`, `_gate_configuration`)
- Each gate returns `List[CompatibilityIssue]`
- `validate()` calls all gates, collects issues, determines `CompatibilityStatus`

**Dependencies:**
- `regression/models.py` — `CompatibilityResult`, `CompatibilityIssue`, `CompatibilitySeverity`, `ComparisonMode`
- `runner/models.py` — `RunReport`
- `benchmark/version.py` — `is_comparable()` (for cross-version compatibility check)
- Standard library only

**Does NOT depend on:**
- `regression/config.py`
- `regression/comparator.py`
- Any other regression module

---

#### `regression/comparator.py`

**Responsibility:** Compute `VersionDiff` — the raw pairwise comparison of two RunReports. This module is purely computational: it produces deltas but does not interpret them. Interpretation belongs to the analyzer.

**Public API:**

```
compare_runs(
    report_a: RunReport,
    report_b: RunReport,
    compatibility: CompatibilityResult,
) → VersionDiff
```

**Internal structure:**

1. **`_compare_metrics()`** — For each common metric, compute `MetricDelta`:
   - `mean_a`, `mean_b`, `mean_delta`
   - `stddev_a`, `stddev_b`, `stddev_delta`
   - `pass_rate_a`, `pass_rate_b`, `pass_rate_delta`
   - Determine `DeltaDirection` from sign of delta
   - For quality metrics: higher = improved. For diagnostic: higher = improved (same direction).

2. **`_compare_cases()`** — For each common case (matched by `case_id`), compute `CaseDelta`:
   - `quality_score_a`, `quality_score_b`, `quality_delta`
   - `diagnostic_ok_a`, `diagnostic_ok_b`
   - `passed_a`, `passed_b`
   - `per_metric_deltas: Dict[str, float]` — per-metric score deltas
   - Cases present in only one report → `NOT_COMPARABLE`

3. **`_compare_categories()`** — For each category present in both runs, compute `CategoryDelta`:
   - `count_a`, `count_b`
   - `pass_rate_a`, `pass_rate_b`, `pass_rate_delta`
   - `quality_mean_a`, `quality_mean_b`, `quality_mean_delta`
   - `diagnostic_pass_rate_a`, `diagnostic_pass_rate_b`, `diagnostic_pass_rate_delta`

4. **`_compare_difficulties()`** — For each difficulty level, compute `DifficultyDelta`.

5. **`_compare_failure_breakdowns()`** — Compute `FailureBreakdownDelta`.

**Dependencies:**
- `regression/models.py` — all delta models
- `runner/models.py` — `RunReport`, `EvaluationResult`, `MetricAggregate`
- Standard library (statistics)

**Does NOT depend on:**
- `regression/config.py` (thresholds belong to analyzer, not comparator)
- `regression/analyzer.py`
- `regression/compatibility.py`

---

#### `regression/analyzer.py`

**Responsibility:** Interpret `VersionDiff` to produce actionable findings. Apply configurable severity thresholds. Distinguish regressions from improvements. Identify persistent failures. This is where "what changed" becomes "what matters."

**Public API:**

```
analyze_diff(
    diff: VersionDiff,
    config: RegressionConfig,
) → List[RegressionFinding]
```

**Internal structure:**

1. **`_analyze_metric_regressions()`** — For each `MetricDelta`:
   - Apply `quality_regression_threshold` (or per-metric override) to determine severity
   - Quality metric with negative delta exceeding critical threshold → `CRITICAL`
   - Quality metric with negative delta exceeding warning threshold → `WARNING`
   - Positive delta → `INFO` with direction `IMPROVED`
   - Diagnostic metric with pass_rate drop → `WARNING` (does not affect user experience but signals pipeline issue)

2. **`_analyze_pass_rate_regression()`** — Compare overall pass rates:
   - Pass rate drop exceeding `pass_rate_critical_threshold` → `CRITICAL`
   - Pass rate drop exceeding `pass_rate_warning_threshold` → `WARNING`

3. **`_analyze_case_regressions()`** — For each `CaseDelta`:
   - Case passed in A, failed in B → `REGRESSED` (severity by difficulty tier)
   - Case failed in A, passed in B → `IMPROVED`
   - Case failed in both → `INFO` (persistent failure — not a regression, but noted)
   - Cap at `max_case_findings` to prevent report bloat

4. **`_analyze_category_regressions()`** — For each `CategoryDelta`:
   - Category with significant pass rate or quality drop → `WARNING`
   - Category with improvement → `INFO`

5. **`_analyze_difficulty_regressions()`** — For each `DifficultyDelta`:
   - Hard/Expert difficulty regressions weighted more heavily than Easy
   - A Hard case regression is more concerning than an Easy case regression

6. **`_analyze_failure_breakdown()`** — For `FailureBreakdownDelta`:
   - API error increase → `CRITICAL` (infrastructure issue, not quality issue)
   - Diagnostic misalignment increase → `WARNING`
   - Quality below threshold increase → `WARNING`

**Dependencies:**
- `regression/models.py`
- `regression/config.py`
- Standard library only

**Does NOT depend on:**
- `regression/comparator.py`
- `regression/compatibility.py`
- `regression/reporter.py`
- `runner/models.py` (works with delta models, not raw RunReport)

---

#### `regression/reporter.py`

**Responsibility:** Aggregate comparator output and analyzer findings into a `RegressionReport`. Serialize to JSON. Write to disk.

**Public API:**

```
generate_report(
    diff: VersionDiff,
    findings: List[RegressionFinding],
    compatibility: CompatibilityResult,
    config: RegressionConfig,
    run_metadata: Optional[Dict[str, Any]] = None,
) → RegressionReport

write_report(report: RegressionReport, output_dir: str) → str
```

**Internal structure:**

1. **`_build_summary()`** — Aggregate findings into `RegressionSummary`:
   - `total_regressions`: count of REGRESSED findings
   - `total_improvements`: count of IMPROVED findings
   - `critical_count`, `warning_count`, `info_count`
   - `overall_verdict`: `"regressed"` | `"improved"` | `"mixed"` | `"unchanged"`
   - `verdict_confidence`: `"high"` | `"medium"` | `"low"` (based on case count and metric overlap)

2. **`_report_to_dict()`** — Serialize to JSON-compatible dict. Mirrors the pattern in `runner/pipeline.py::_serialize_report()` and `calibration/reporter.py::_report_to_dict()`.

3. **`write_report()`** — Write `regression_report_{run_id}.json` to `output_dir`.

**Dependencies:**
- `regression/models.py`
- `regression/config.py`
- Standard library (json, uuid, datetime)

**Does NOT depend on:**
- `regression/comparator.py`
- `regression/analyzer.py`
- `regression/compatibility.py`
- `runner/models.py` (works with delta models)

---

#### `regression/pipeline.py`

**Responsibility:** Orchestrate the end-to-end regression analysis. Wire together: load reports → validate compatibility → compare → analyze → report.

**Public API:**

```
class RegressionPipeline:
    def __init__(self, config: RegressionConfig) -> None
    def run(self) -> RegressionReport
```

**Flow:**

```
RegressionPipeline.run()
    │
    ├── 1. LOAD
    │   ├── Load report_a from config.report_a_path (JSON → RunReport)
    │   └── Load report_b from config.report_b_path (JSON → RunReport)
    │
    ├── 2. VALIDATE
    │   ├── CompatibilityValidator.validate(report_a, report_b)
    │   └── If REJECTED → abort, return RegressionReport with error status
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

**Loading RunReports from JSON:** The pipeline must deserialize `RunReport` objects from JSON files. This requires a `_deserialize_runreport(data: dict) → RunReport` helper. This helper lives in the pipeline module (or a small `regression/loader.py` if it grows) and is NOT part of the public API. It is the inverse of `EvaluationPipeline._serialize_report()`.

**Dependencies:**
- `regression/config.py`
- `regression/compatibility.py`
- `regression/comparator.py`
- `regression/analyzer.py`
- `regression/reporter.py`
- `regression/models.py`
- `runner/models.py` — `RunReport`, `EvaluationResult`, etc. (for deserialization)

**Does NOT depend on:**
- `benchmark/` (indirectly via compatibility.py only)
- `runner/pipeline.py`
- `runner/executor.py`
- `metrics/`

---

## 2. Data Flow

### 2.1 Complete Runtime Flow

```
                         ┌──────────────────────────┐
                         │   regression/pipeline.py  │
                         │   RegressionPipeline      │
                         └────────────┬─────────────┘
                                      │
        ┌─────────────────────────────┼─────────────────────────────┐
        │                             │                             │
        ▼                             ▼                             │
┌───────────────┐          ┌─────────────────────┐       ┌──────────────────┐
│ 1. LOAD       │          │ regression/config   │       │ runner/models    │
│               │          │ RegressionConfig    │       │ RunReport        │
│ JSON files    │          │                     │       │ EvaluationResult │
│ → RunReport A │          │ paths, thresholds,  │       │ MetricAggregate  │
│ → RunReport B │          │ output settings     │       │ ...              │
└───────┬───────┘          └─────────────────────┘       └──────────────────┘
        │
        ▼
┌───────────────────────┐
│ 2. VALIDATE           │
│ compatibility.py      │
│ CompatibilityValidator│──────▶ benchmark/version.py
│                       │        is_comparable()
│ 5-gate validation     │
│ → CompatibilityResult │
└───────────┬───────────┘
            │
    ┌───────┴───────┐
    │ PASS/WARN     │ REJECTED ──────▶ RegressionReport (error)
    └───────┬───────┘
            │
            ▼
┌───────────────────────┐
│ 3. COMPARE            │
│ comparator.py         │
│ compare_runs()        │
│                       │
│ → MetricDelta[]       │
│ → CaseDelta[]         │
│ → CategoryDelta[]     │
│ → DifficultyDelta[]   │
│ → FailureBreakdownDelta│
│                       │
│ packaged as:          │
│ → VersionDiff         │
└───────────┬───────────┘
            │
            ▼
┌───────────────────────┐
│ 4. ANALYZE            │
│ analyzer.py           │
│ analyze_diff()        │
│                       │
│ Applies thresholds    │
│ from RegressionConfig │
│                       │
│ → RegressionFinding[] │
│   each with:          │
│   - severity          │
│   - direction         │
│   - evidence          │
│   - message           │
└───────────┬───────────┘
            │
            ▼
┌───────────────────────┐
│ 5. REPORT             │
│ reporter.py           │
│                       │
│ generate_report()     │
│ → RegressionReport    │
│                       │
│ write_report()        │
│ → regression_report   │
│   _{run_id}.json      │
└───────────────────────┘
```

### 2.2 Model Lifecycle

| Model | Created By | Consumed By | Mutable? |
|---|---|---|---|
| `RegressionConfig` | Caller (CLI, test) | `RegressionPipeline`, `analyze_diff()` | No (frozen after `__post_init__`) |
| `CompatibilityResult` | `CompatibilityValidator.validate()` | `RegressionPipeline`, `compare_runs()`, `generate_report()` | No (frozen) |
| `CompatibilityIssue` | Each gate in `CompatibilityValidator` | `CompatibilityResult` | No (frozen) |
| `VersionDiff` | `compare_runs()` | `analyze_diff()`, `generate_report()` | No (frozen) |
| `MetricDelta` | `compare_runs()._compare_metrics()` | `VersionDiff`, `analyze_diff()` | No (frozen) |
| `CaseDelta` | `compare_runs()._compare_cases()` | `VersionDiff`, `analyze_diff()` | No (frozen) |
| `CategoryDelta` | `compare_runs()._compare_categories()` | `VersionDiff` | No (frozen) |
| `DifficultyDelta` | `compare_runs()._compare_difficulties()` | `VersionDiff` | No (frozen) |
| `FailureBreakdownDelta` | `compare_runs()._compare_failure_breakdowns()` | `VersionDiff` | No (frozen) |
| `RegressionFinding` | `analyze_diff()` | `generate_report()`, `RegressionReport` | No (frozen) |
| `RegressionSummary` | `generate_report()._build_summary()` | `RegressionReport` | No (frozen) |
| `RegressionReport` | `generate_report()` | `write_report()`, caller | No (frozen) |

### 2.3 Report File Output

```
reports/regression/
└── regression_report_{run_id}.json
```

The JSON structure mirrors the pattern established by `summary.json` (runner) and `calibration_report_{run_id}.json` (calibration). The report is a single file containing all findings, deltas, and metadata.

---

## 3. Internal Models

### 3.1 `DeltaDirection` (Enum)

```
Values:
    IMPROVED        — score/rate increased (good)
    REGRESSED       — score/rate decreased (bad)
    UNCHANGED       — delta within tolerance band
    NOT_COMPARABLE  — case/metric only present in one report
```

### 3.2 `FindingSeverity` (Enum)

```
Values:
    CRITICAL  — requires immediate attention; blocks release
    WARNING   — concerning; should be investigated
    INFO      — neutral or positive; noted for awareness
```

### 3.3 `MetricDelta` (frozen dataclass)

```
Fields:
    metric_name: str
    category: str                      # "diagnostic" | "quality"
    mean_a: float
    mean_b: float
    mean_delta: float                  # b - a (positive = improvement)
    stddev_a: float
    stddev_b: float
    stddev_delta: float
    pass_rate_a: float
    pass_rate_b: float
    pass_rate_delta: float
    cases_scored_a: int
    cases_scored_b: int
    direction: DeltaDirection          # derived: sign of mean_delta
```

**Derivation rule for `direction`:**
- Quality metric: `mean_delta > +tolerance` → `IMPROVED`; `mean_delta < -tolerance` → `REGRESSED`; else `UNCHANGED`
- Diagnostic metric: same rule (higher accuracy is better)
- Tolerance is configurable per metric; default 0.01

### 3.4 `CaseDelta` (frozen dataclass)

```
Fields:
    case_id: str
    category: str
    difficulty: str
    quality_score_a: Optional[float]   # None if case errored
    quality_score_b: Optional[float]
    quality_delta: Optional[float]
    diagnostic_ok_a: Optional[bool]
    diagnostic_ok_b: Optional[bool]
    passed_a: Optional[bool]
    passed_b: Optional[bool]
    per_metric_deltas: Dict[str, float] # metric_name → score delta
    direction: DeltaDirection
    notable: bool                       # True when delta exceeds threshold
```

### 3.5 `CategoryDelta` (frozen dataclass)

```
Fields:
    category: str
    count_a: int
    count_b: int
    common_count: int                  # cases in both runs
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

### 3.6 `DifficultyDelta` (frozen dataclass)

```
Fields:
    difficulty: str                    # "Easy" | "Medium" | "Hard" | "Expert"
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

### 3.7 `FailureBreakdownDelta` (frozen dataclass)

```
Fields:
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

### 3.8 `VersionDiff` (frozen dataclass)

```
Fields:
    # Identity
    report_a_run_id: str
    report_b_run_id: str
    report_a_timestamp: str
    report_b_timestamp: str
    benchmark_name: Optional[str]
    benchmark_version_a: Optional[str]
    benchmark_version_b: Optional[str]
    comparison_mode: ComparisonMode    # SAME_VERSION | CROSS_VERSION | UNVERSIONED

    # Scope
    common_case_ids: List[str]
    cases_only_in_a: List[str]
    cases_only_in_b: List[str]
    common_quality_metrics: List[str]
    common_diagnostic_metrics: List[str]
    excluded_metrics: List[str]        # metrics only in one report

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

### 3.9 `RegressionFinding` (frozen dataclass)

```
Fields:
    finding_id: str                    # unique within report, e.g. "F-001"
    severity: FindingSeverity
    direction: DeltaDirection
    category: str                      # "metric" | "case" | "pass_rate" | "category" | "difficulty" | "failure_breakdown"
    title: str                         # one-line summary, e.g. "Warmth score regressed by 0.12"
    description: str                   # human-readable detail
    evidence: Dict[str, Any]           # structured data supporting the finding
                                       # e.g. {"metric_name": "warmth", "mean_a": 0.72, "mean_b": 0.60, "delta": -0.12}
    related_case_ids: List[str]        # cases contributing to this finding (empty for aggregate findings)
```

### 3.10 `RegressionSummary` (frozen dataclass)

```
Fields:
    overall_verdict: str               # "regressed" | "improved" | "mixed" | "unchanged"
    verdict_confidence: str            # "high" | "medium" | "low"
    total_regressions: int             # count of REGRESSED findings
    total_improvements: int            # count of IMPROVED findings
    critical_count: int
    warning_count: int
    info_count: int
    metrics_regressed: List[str]       # metric names that regressed
    metrics_improved: List[str]        # metric names that improved
    metrics_unchanged: List[str]
    cases_regressed_count: int
    cases_improved_count: int
    cases_persistent_failure_count: int # failed in both runs
```

### 3.11 `RegressionReport` (frozen dataclass)

```
Fields:
    # Identity
    run_id: str
    timestamp: str
    schema_version: str                # "1.0"

    # Input references
    report_a_path: str
    report_b_path: str
    report_a_run_id: str
    report_b_run_id: str

    # Compatibility
    compatibility_status: str          # "compatible" | "compatible_with_warnings" | "rejected"
    compatibility_warnings: List[str]

    # Comparison (None if compatibility rejected)
    version_diff: Optional[VersionDiff]

    # Analysis (empty if compatibility rejected)
    findings: List[RegressionFinding]

    # Summary
    summary: RegressionSummary

    # Metadata
    config_snapshot: Dict[str, Any]    # relevant RegressionConfig fields
    metadata: Dict[str, Any]           # extension point
```

**When compatibility is REJECTED:** `version_diff` is `None`, `findings` is empty, `summary.overall_verdict` is `"rejected"`. The report still contains the compatibility issues so the user knows why comparison failed.

---

## 4. Public APIs

### 4.1 `regression/__init__.py` — Complete Public Surface

```python
# Models
from regression.models import (
    DeltaDirection,
    FindingSeverity,
    MetricDelta,
    CaseDelta,
    CategoryDelta,
    DifficultyDelta,
    FailureBreakdownDelta,
    VersionDiff,
    RegressionFinding,
    RegressionSummary,
    RegressionReport,
)

# Compatibility (from contract)
from regression.compatibility import (
    CompatibilityValidator,
    CompatibilityResult,
    CompatibilityIssue,
    CompatibilitySeverity,
    ComparisonMode,
)

# Config
from regression.config import RegressionConfig

# Pipeline
from regression.pipeline import RegressionPipeline

# Low-level API (for advanced use)
from regression.comparator import compare_runs
from regression.reporter import write_regression_report
```

### 4.2 Primary Usage Path

```python
# Standard usage — pipeline handles everything:
config = RegressionConfig(
    report_a_path="reports/run_baseline_summary.json",
    report_b_path="reports/run_current_summary.json",
)
pipeline = RegressionPipeline(config)
report = pipeline.run()
# → RegressionReport written to reports/regression/
# → report.findings contains actionable items
# → report.summary.overall_verdict is "regressed" | "improved" | "mixed" | "unchanged"
```

```python
# Advanced usage — inspect raw deltas before analysis:
from regression.compatibility import CompatibilityValidator
from regression.comparator import compare_runs

compat = CompatibilityValidator().validate(report_a, report_b)
if not compat.is_rejected:
    diff = compare_runs(report_a, report_b, compat)
    # Inspect diff.metric_deltas, diff.case_deltas directly
```

### 4.3 Ownership Boundaries

| Component | Owner | Consumer |
|---|---|---|
| `RunReport` | `runner/` | `regression/` reads only |
| `Benchmark` | `benchmark/` | `regression/` does NOT read directly |
| `Metric` | `metrics/` | `regression/` does NOT import |
| `EvaluationCase` | `runner/` | `regression/` accesses via `RunReport.results` |
| `CompatibilityValidator` | `regression/compatibility.py` | `RegressionPipeline` |
| `compare_runs()` | `regression/comparator.py` | `RegressionPipeline`, advanced users |
| `analyze_diff()` | `regression/analyzer.py` | `RegressionPipeline` only |
| `RegressionReport` | `regression/reporter.py` | Caller, file system |

---

## 5. Dependency Graph

### 5.1 Module-Level Dependencies

```
                      ┌──────────────────────────────┐
                      │  regression/pipeline.py       │
                      │  (orchestration)              │
                      └──────────────┬───────────────┘
                                     │
            ┌────────────────────────┼────────────────────────┐
            │                        │                        │
            ▼                        ▼                        ▼
┌───────────────────┐  ┌───────────────────────┐  ┌──────────────────────┐
│ compatibility.py  │  │ comparator.py          │  │ reporter.py          │
│ (validate)        │  │ (compare)              │  │ (generate + write)   │
└─────────┬─────────┘  └───────────┬───────────┘  └──────────┬───────────┘
          │                        │                          │
          │                        │                          │
          ▼                        ▼                          ▼
┌─────────────────────────────────────────────────────────────────────┐
│                        regression/models.py                         │
│                        (all data models)                            │
└─────────────────────────────────────────────────────────────────────┘
                                     │
                                     │
          ┌──────────────────────────┼──────────────────────────┐
          │                          │                          │
          ▼                          ▼                          ▼
┌─────────────────┐    ┌─────────────────────┐    ┌──────────────────────┐
│ analyzer.py     │    │ regression/config.py│    │ External:            │
│ (interpret)     │    │ (no internal deps)  │    │ runner/models.py     │
└────────┬────────┘    └─────────────────────┘    │ benchmark/version.py │
         │                                        └──────────────────────┘
         │
         └──▶ regression/config.py
```

### 5.2 External Dependencies

| Regression Module | Depends On | Nature of Dependency |
|---|---|---|
| `models.py` | `runner/models.py` | Type references: `RunReport`, `EvaluationResult`, `MetricAggregate`, `CategoryBreakdown`, `DifficultyBreakdown`, `FailureBreakdown` |
| `compatibility.py` | `runner/models.py` | Reads `RunReport` fields for gate checks |
| `compatibility.py` | `benchmark/version.py` | Calls `is_comparable()` for cross-version gate |
| `comparator.py` | `runner/models.py` | Reads `RunReport.results`, aggregates, breakdowns |
| `pipeline.py` | `runner/models.py` | Deserializes `RunReport` from JSON |
| `pipeline.py` | `benchmark/version.py` | (Indirect — via compatibility.py) |

### 5.3 Dependency Direction Verification

```
runner/models.py          ← LEAF (no deps on evaluation internals)
        ▲
        │
regression/models.py      ← depends on runner/models.py only
regression/config.py      ← LEAF (no deps)
        ▲
        │
regression/compatibility.py ← depends on regression/models.py, runner/models.py, benchmark/version.py
regression/comparator.py    ← depends on regression/models.py, runner/models.py
regression/analyzer.py      ← depends on regression/models.py, regression/config.py
regression/reporter.py      ← depends on regression/models.py, regression/config.py
        ▲
        │
regression/pipeline.py      ← depends on all regression modules + runner/models.py
```

### 5.4 Circular Dependency Check

| Potential Cycle | Verdict |
|---|---|
| `models.py` → `config.py` | **Prevented.** Models must not import config. |
| `comparator.py` → `analyzer.py` | **Prevented.** Comparator produces raw deltas; analyzer consumes them. |
| `analyzer.py` → `comparator.py` | **Prevented.** Analyzer imports only models and config. |
| `compatibility.py` → `pipeline.py` | **Prevented.** Compatibility is a leaf; pipeline imports it. |
| `regression/` → `runner/pipeline.py` | **Prevented.** Regression reads RunReport, never imports runner internals. |
| `regression/` → `metrics/` | **Prevented.** Regression analyzes scores already computed. |
| `regression/` → `calibration/` | **Prevented.** No dependency exists or is needed. |
| `regression/` → `benchmark/models.py` | **Prevented** except `benchmark/version.py` → `is_comparable()` (pure function). |

**No circular dependencies exist.**

### 5.5 What Regression Explicitly Does NOT Depend On

| Package | Reason |
|---|---|
| `runner/pipeline.py` | Regression consumes `RunReport`, not the pipeline that produces it |
| `runner/executor.py` | Regression never calls the Hope API |
| `runner/loader.py` | Regression loads reports, not datasets |
| `metrics/` | Regression reads scores already embedded in `RunReport` |
| `calibration/` | Regression and calibration are independent consumers of RunReport |
| `benchmark/models.py` | Regression reads benchmark identity from RunReport fields |
| `benchmark/loader.py` | Regression never loads benchmark data |
| `engine/` | Regression never invokes Hope |

---

## 6. Extension Points

### 6.1 New Regression Rules

**How:** Add a new `_analyze_*()` function in `analyzer.py` and call it from `analyze_diff()`. Rules are pure functions that consume `VersionDiff` and `RegressionConfig` and produce `RegressionFinding` objects.

**Example:** A rule that detects "metric divergence" — when two quality metrics move in opposite directions (e.g., warmth improves but reflection depth regresses).

**Impact:** No changes to comparator, reporter, pipeline, or models. New findings appear in the report automatically.

### 6.2 Trend Analysis (N-Run Comparison)

**How:** Introduce a new module `regression/trend.py` with `TrendAnalyzer` that consumes `List[RunReport]` (3+ runs over time) and produces `TrendReport` with `TrendLine` models. This is a separate pipeline from pairwise regression.

**Entry point:** `RegressionPipeline` gains an optional `run_history: List[RunReport]` parameter. When provided, the pipeline runs both pairwise comparison (current vs baseline) and trend analysis (all historical runs).

**Impact:** New models (`TrendLine`, `TrendReport`). New analyzer module. Reporter extended to include trend data. Existing pairwise regression is unaffected.

### 6.3 Multi-Benchmark Comparison

**How:** When regression needs to compare results across different benchmarks (e.g., "how did Hope perform on the v2 benchmark vs the v1 benchmark?"), introduce `CrossBenchmarkAnalyzer`. This requires benchmarks to share common metric names. Comparison is limited to per-metric scores — case-level comparison is impossible (different cases).

**Current limitation by design:** The compatibility validator rejects cross-benchmark comparison. This extension would relax that constraint for specific use cases with explicit user acknowledgment.

### 6.4 Dashboard / Visualization

**How:** The `RegressionReport` JSON file is the stable output contract. An external dashboard reads `regression_report_*.json` files and renders them. No changes to the regression package are needed.

**Alternative:** Add a `regression/visualizer.py` module that produces HTML output in addition to JSON. This follows the same pattern as `reporter.py` — it consumes `RegressionReport` and produces an artifact without modifying upstream logic.

### 6.5 Historical Database

**How:** Store `RegressionReport` (and optionally `RunReport`) in a database for querying across time. The regression package continues to produce files. A separate `regression/store.py` module or external service reads those files and inserts into the database.

**No changes to core regression logic.** The file output is the canonical artifact; the database is a derived view.

### 6.6 Custom Severity Profiles

**How:** `RegressionConfig` gains a `severity_profile: str` field (default: `"standard"`). Profiles define preset thresholds:

| Profile | Use Case |
|---|---|
| `"standard"` | Default balanced thresholds |
| `"strict"` | Lower thresholds — more sensitive to regressions |
| `"relaxed"` | Higher thresholds — fewer warnings, only clear regressions |
| `"safety_focused"` | Safety-related metrics have lower thresholds |

**Impact:** New config field + profile definitions in `config.py`. Analyzer reads the profile. No model changes.

### 6.7 Custom Report Formats

**How:** `reporter.py` currently writes JSON. Additional writers (HTML, Markdown, CSV) can be added as `write_report_html()`, `write_report_markdown()`, etc. The `RegressionPipeline` can be configured to call multiple writers.

**Alternative:** A `ReportWriter` protocol/ABC that each format implements. The pipeline accepts a list of writers. This is a future enhancement — the MVP uses JSON only.

### 6.8 Per-Team Notification Rules

**How:** A post-processing hook reads `RegressionReport` and applies notification rules (e.g., "if any safety metric regresses, alert #safety-team in Slack"). This is external to the regression package — it consumes the report, not the pipeline.

**No changes to regression package.**

---

## 7. Prerequisite Changes to Existing Packages

These changes are required before regression implementation begins. They are additive only — no existing behavior is modified.

### 7.1 `runner/models.py` — `RunReport`

Add two fields:

```python
# New in schema_version "1.0":
schema_version: str = "1.0"
content_hash: Optional[str] = None  # benchmark content hash (when benchmark-linked)
```

**Rationale:** `schema_version` enables schema evolution (§3 of Compatibility Contract). `content_hash` enables same-version hash matching (currently only `content_hash_verified: bool` exists — the actual hash value is not stored).

**Impact on runner:** `EvaluationPipeline._report()` sets `schema_version="1.0"` and populates `content_hash` from `benchmark.content_hash` when running against a benchmark. These are two additional assignments in the `RunReport(...)` constructor call.

### 7.2 `runner/pipeline.py` — `RunnerConfig.metadata`

Add `api_base_url` to the `runner_config` snapshot in `RunReport.metadata`:

```python
"api_base_url": self.config.api_base_url,
```

**Rationale:** Traceability. Currently captured fields are: `quality_pass_threshold`, `diagnostic_metrics`, `quality_metrics`, `thresholds`, `dry_run`, `input_source`. Adding `api_base_url` allows regression to note when different Hope instances were used.

**Impact:** One additional key in the metadata dict. No behavioral change.

---

## 8. Self-Review

### 8.1 Does regression consume RunReport only?

**Yes.** The regression package reads `RunReport` objects (loaded from JSON). It does not import `EvaluationPipeline`, `EvaluationExecutor`, `RunnerConfig`, or any other runner internal. The only runner import is `runner/models.py` — the data models.

### 8.2 Are all new models immutable?

**Yes, where practical.** Every data model is a frozen dataclass:
- `MetricDelta`, `CaseDelta`, `CategoryDelta`, `DifficultyDelta`, `FailureBreakdownDelta`
- `VersionDiff`, `RegressionFinding`, `RegressionSummary`, `RegressionReport`
- `CompatibilityResult`, `CompatibilityIssue`

Non-frozen exceptions:
- `RegressionConfig` — not frozen because callers may set fields incrementally. Validated in `__post_init__`.
- `CompatibilityValidator`, `RegressionPipeline` — orchestration classes, not data.

### 8.3 Are there circular dependencies?

**No.** Dependency direction is strictly downward:
- `models.py` ← leaf (depends only on `runner/models.py`)
- `config.py` ← leaf (no internal deps)
- `compatibility.py`, `comparator.py`, `analyzer.py`, `reporter.py` ← depend on models + config
- `pipeline.py` ← depends on everything in `regression/`

No module imports a module that imports it.

### 8.4 Does regression preserve benchmark immutability?

**Yes.** Regression reads `benchmark_name`, `benchmark_version`, and `content_hash` from `RunReport` fields. It never imports `benchmark/models.py` or `benchmark/loader.py`. The only benchmark import is `benchmark/version.py::is_comparable()` — a pure function.

### 8.5 Does regression preserve runner independence?

**Yes.** Regression is a consumer of `RunReport` — the runner's output. It does not invoke the runner, modify the runner, or couple to runner internals. The runner is unaware that regression exists.

### 8.6 Are extension points clean?

**Yes.** Each extension scenario (§6) can be implemented by adding new modules or extending existing ones without modifying the core data flow. The comparator → analyzer → reporter pipeline is composable: each stage produces a well-defined output consumed by the next stage.

### 8.7 Does the design handle the "no baseline" case?

**Implicitly.** If only one `RunReport` exists, there is nothing to compare. The pipeline requires two report paths. A future enhancement could designate a report as "baseline" and store it, but this is outside the MVP scope. The design does not preclude it — `RegressionConfig` could gain a `baseline_id` field that resolves to a stored report.

### 8.8 Is the severity model appropriate?

The three-tier severity model (CRITICAL / WARNING / INFO) matches the calibration system's model (`OVERALL_HEALTHY` / `OVERALL_WARNING` / `OVERALL_DEGRADED`) and the compatibility contract's model (HARD_FAILURE / HARD_WARNING / SOFT_WARNING). This consistency across the evaluation system makes it easier for users to understand output from any component.

The configurable thresholds ensure the model is not rigid. Different teams can tune sensitivity.

---

## 9. Stop

This concludes the Regression package architecture design.

No code has been written.
No files have been modified (beyond this design document and the two preceding documents).

The complete Phase 3 design package now consists of:

1. **PHASE3_CODEBASE_SURVEY.md** — Understanding of what exists
2. **PHASE3_COMPATIBILITY_CONTRACT.md** — Rules for when two reports are comparable
3. **PHASE3_REGRESSION_ARCHITECTURE.md** (this document) — Complete package design

These three documents together provide everything needed to begin implementation.
