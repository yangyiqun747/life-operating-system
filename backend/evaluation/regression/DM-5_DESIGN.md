# DM-5 Report Assembly & Serialization Plan — Reporter

**Status:** Design Document (not implementation)
**Author:** Design Authority
**Target:** `backend/evaluation/regression/reporter.py`

---

## 1. DM-5's Responsibility in the Regression Pipeline

DM-5 is the **reporter**. It receives the raw `VersionDiff` from DM-3 (comparator), the `List[RegressionFinding]` from DM-4 (analyzer), the `CompatibilityResult` from DM-2 (compatibility), and the `RegressionConfig` from the caller — then assembles everything into a `RegressionReport` with a computed `RegressionSummary`, serializes to JSON, and writes to disk.

This is the stage where **findings become a report artifact.**

The reporter does NOT:
- Compare runs (DM-3)
- Classify severity or produce findings (DM-4)
- Orchestrate the pipeline (DM-6)
- Import the comparator, analyzer, or compatibility validator

The reporter IS:
- A pair of pure functions: `generate_report` (assembly) and `write_report` (I/O)
- The only module that constructs `RegressionSummary` and `RegressionReport`
- The only module that performs file I/O in the regression subsystem
- Responsible for deterministic serialization (enum → `.value`, float → 4 decimal places)

### Pipeline Position

```
DM-2 (compatibility) → DM-3 (comparator) → DM-4 (analyzer) → DM-5 (reporter) → DM-6 (pipeline)
                                                                      ▲
                                                              This document
```

---

## 2. New Files and Modified Files

| File | Action |
|---|---|
| `backend/evaluation/regression/reporter.py` | **CREATE** |
| `backend/tests/test_regression/test_reporter.py` | **CREATE** |

No existing files are modified.

---

## 3. Public API

### 3.1 `generate_report`

```python
from evaluation.regression.models import (
    CompatibilityResult,
    RegressionFinding,
    RegressionReport,
    VersionDiff,
)
from evaluation.regression.config import RegressionConfig


def generate_report(
    diff: VersionDiff,
    findings: list[RegressionFinding],
    compatibility: CompatibilityResult,
    config: RegressionConfig,
    *,
    run_metadata: dict[str, Any] | None = None,
) -> RegressionReport:
    """Assemble comparator output, analyzer findings, and compatibility
    metadata into a complete RegressionReport.

    Computes a RegressionSummary (counts, verdict, confidence) from
    findings and diff. Builds a config_snapshot from relevant
    RegressionConfig fields. Assigns a unique run_id and ISO-8601
    timestamp.

    Args:
        diff: Complete pairwise comparison from ``compare_runs``.
            May be a zeroed/empty VersionDiff when compatibility
            was REJECTED (in which case findings must also be empty).
        findings: Actionable findings from ``analyze_diff``.
            Empty list when compatibility was REJECTED or no deltas
            crossed any threshold.
        compatibility: Compatibility validation result. Its
            ``status`` field drives verdict selection (REJECTED
            → "rejected").
        config: Regression configuration. Relevant threshold and
            path fields are captured in ``config_snapshot``.
        run_metadata: Optional extension point for run-specific
            metadata attached to the report.

    Returns:
        RegressionReport with all sections populated:
        - Identity (run_id, timestamp, schema_version)
        - Input references (report paths, run IDs)
        - Compatibility (status string, warnings list)
        - VersionDiff (None if compatibility REJECTED)
        - Findings (empty if compatibility REJECTED)
        - Summary (computed from findings + diff)
        - Config snapshot + metadata
    """
```

### 3.2 `write_report`

```python
def write_report(
    report: RegressionReport,
    output_dir: str,
) -> str:
    """Serialize a RegressionReport to JSON and write to disk.

    Creates ``output_dir`` if it does not exist (``mkdir(parents=True,
    exist_ok=True)``). The filename is
    ``regression_report_{report.run_id}.json``.

    Serialization rules:
        - All enum fields → their ``.value`` string
        - All float fields → rounded to 4 decimal places
        - ``Optional[T]`` fields → ``null`` in JSON when None
        - Empty lists/dicts → ``[]`` / ``{}``
        - Top-level keys ordered for readability (identity,
          compatibility, comparison, analysis, summary, metadata)

    Args:
        report: The RegressionReport to serialize.
        output_dir: Directory to write into. Created if missing.

    Returns:
        Absolute path to the written JSON file.

    Raises:
        OSError: If the directory cannot be created or the file
            cannot be written (permissions, disk full, etc.).
    """
```

### Design rationale

- **Two functions, not one**: `generate_report` is pure assembly (testable without filesystem). `write_report` is pure I/O (testable with `tmp_path`). This separation follows the calibration reporter pattern (`calibration/reporter.py`).
- **`compatibility` is a required argument**: Unlike DM-3 where `CompatibilityResult` is optional, the reporter always needs it — it populates `compatibility_status` and `compatibility_warnings` in the report. Even when REJECTED, the report must carry the rejection reason.
- **`run_metadata` is keyword-only**: An extension point. The pipeline may attach environment info (hostname, CI run ID, git SHA). Defaults to `{}`.
- **`diff` may be a zeroed/empty VersionDiff**: When compatibility is REJECTED, the pipeline still calls `generate_report` with a default/zeroed `VersionDiff` and empty findings. The reporter handles this correctly — verdict becomes `"rejected"`, `version_diff` is set to `None` in the report.

---

## 4. Internal Helper Functions

All helpers are module-private (leading underscore). Listed in call order within each public function:

### 4.1 `_build_summary`

```python
def _build_summary(
    diff: VersionDiff,
    findings: list[RegressionFinding],
    common_case_count: int,
    common_quality_metric_count: int,
) -> RegressionSummary:
```

**Purpose:** Aggregate findings and diff data into a single `RegressionSummary`. This is the only place `RegressionSummary` is constructed.

**Count fields (from `findings`):**

```python
total_regressions = sum(1 for f in findings if f.direction == DeltaDirection.REGRESSED)
total_improvements = sum(1 for f in findings if f.direction == DeltaDirection.IMPROVED)
critical_count = sum(1 for f in findings if f.severity == FindingSeverity.CRITICAL)
warning_count = sum(1 for f in findings if f.severity == FindingSeverity.WARNING)
info_count = sum(1 for f in findings if f.severity == FindingSeverity.INFO)
```

**Metric direction lists (from `diff.metric_deltas`):**

```python
metrics_regressed = sorted([
    md.metric_name for md in diff.metric_deltas
    if md.direction == DeltaDirection.REGRESSED
])
metrics_improved = sorted([
    md.metric_name for md in diff.metric_deltas
    if md.direction == DeltaDirection.IMPROVED
])
metrics_unchanged = sorted([
    md.metric_name for md in diff.metric_deltas
    if md.direction == DeltaDirection.UNCHANGED
])
```

**Case-derived counts (from `findings`):**

```python
cases_regressed_count = sum(
    1 for f in findings
    if f.category == "case" and f.direction == DeltaDirection.REGRESSED
)
cases_improved_count = sum(
    1 for f in findings
    if f.category == "case" and f.direction == DeltaDirection.IMPROVED
)
cases_persistent_failure_count = sum(
    1 for f in findings
    if f.category == "case" and f.direction == DeltaDirection.UNCHANGED
)
```

**Verdict and confidence** are computed by delegated helpers:

```python
overall_verdict = _determine_overall_verdict(
    critical_count=critical_count,
    warning_count=warning_count,
    total_regressions=total_regressions,
    total_improvements=total_improvements,
)
verdict_confidence = _determine_verdict_confidence(
    common_case_count=common_case_count,
    common_quality_metric_count=common_quality_metric_count,
    total_regressions=total_regressions,
    total_improvements=total_improvements,
)
```

**Assembled:**

```python
return RegressionSummary(
    overall_verdict=overall_verdict,
    verdict_confidence=verdict_confidence,
    total_regressions=total_regressions,
    total_improvements=total_improvements,
    critical_count=critical_count,
    warning_count=warning_count,
    info_count=info_count,
    metrics_regressed=metrics_regressed,
    metrics_improved=metrics_improved,
    metrics_unchanged=metrics_unchanged,
    cases_regressed_count=cases_regressed_count,
    cases_improved_count=cases_improved_count,
    cases_persistent_failure_count=cases_persistent_failure_count,
)
```

---

### 4.2 `_determine_overall_verdict`

```python
def _determine_overall_verdict(
    *,
    critical_count: int,
    warning_count: int,
    total_regressions: int,
    total_improvements: int,
) -> str:
```

**Decision tree (evaluated in order, first match wins):**

| Priority | Condition | Verdict | Rationale |
|---|---|---|---|
| 1 | `critical_count > 0` | `"regressed"` | Critical regressions dominate regardless of improvements |
| 2 | `total_regressions > 0` and `total_improvements > 0` | `"mixed"` | Both regressions and improvements present |
| 3 | `total_regressions > 0` | `"regressed"` | Only regressions (non-critical) |
| 4 | `total_improvements > 0` | `"improved"` | Only improvements, no regressions |
| 5 | (fallthrough) | `"unchanged"` | No findings or only persistent-failure INFO findings |

**Note:** `warning_count` is not a direct verdict driver — it is informational. A report with only WARNING findings (no CRITICAL) and `total_regressions > 0` → `"regressed"`. A report with WARNING findings but `total_regressions == 0` and `total_improvements > 0` → `"improved"`.

**REJECTED handling** is NOT in this function. `generate_report` bypasses `_build_summary` entirely when compatibility is REJECTED and constructs a `RegressionSummary` directly with `overall_verdict="rejected"`.

---

### 4.3 `_determine_verdict_confidence`

```python
def _determine_verdict_confidence(
    *,
    common_case_count: int,
    common_quality_metric_count: int,
    total_regressions: int,
    total_improvements: int,
) -> str:
```

**Decision tree (evaluated in order):**

| Priority | Condition | Confidence | Rationale |
|---|---|---|---|
| 1 | `common_case_count >= 50` and `common_quality_metric_count >= 3` | `"high"` | Large sample, multi-metric coverage |
| 2 | `common_case_count >= 20` | `"medium"` | Adequate sample size |
| 3 | `common_quality_metric_count >= 2` and `common_case_count >= 10` | `"medium"` | Moderate coverage |
| 4 | (fallthrough) | `"low"` | Small sample or single metric |

**Input sources:**

- `common_case_count`: `len(diff.common_case_ids)` — number of cases present in both runs
- `common_quality_metric_count`: `len(diff.common_quality_metrics)` — number of quality metrics shared

**Mixed direction penalty:** When `total_regressions > 0` and `total_improvements > 0`, confidence is demoted one level (`"high"` → `"medium"`, `"medium"` → `"low"`). Mixed-direction signals are inherently less certain than unanimous ones. This is applied AFTER the primary classification.

**Implementation pattern:**

```python
# Primary classification
if common_case_count >= 50 and common_quality_metric_count >= 3:
    confidence = "high"
elif common_case_count >= 20:
    confidence = "medium"
elif common_quality_metric_count >= 2 and common_case_count >= 10:
    confidence = "medium"
else:
    confidence = "low"

# Mixed-direction penalty: demote one level
if total_regressions > 0 and total_improvements > 0:
    if confidence == "high":
        confidence = "medium"
    elif confidence == "medium":
        confidence = "low"

return confidence
```

---

### 4.4 `_build_config_snapshot`

```python
def _build_config_snapshot(
    config: RegressionConfig,
) -> dict[str, Any]:
```

**Captured fields (and only these fields):**

```python
{
    "quality_regression_threshold": config.quality_regression_threshold,
    "quality_critical_threshold": config.quality_critical_threshold,
    "pass_rate_warning_threshold": config.pass_rate_warning_threshold,
    "pass_rate_critical_threshold": config.pass_rate_critical_threshold,
    "per_metric_thresholds": dict(config.per_metric_thresholds),
    "include_cases": config.include_cases,
    "max_case_findings": config.max_case_findings,
    "delta_tolerance": config.delta_tolerance,
    "severity_profile": config.severity_profile,
}
```

**Not captured (intentionally):**
- `report_a_path` / `report_b_path` — already stored in `RegressionReport.report_a_path` / `report_b_path`
- `output_dir` — a pipeline concern, not a report artifact
- `fail_on_critical` — a CLI behavior flag, not meaningful in the report

**Rationale:** The snapshot captures thresholds that affected severity classification. Paths are already reported at the top level. This mirrors calibration's pattern of recording evaluation parameters in the output artifact.

---

### 4.5 `_report_to_dict`

```python
def _report_to_dict(
    report: RegressionReport,
) -> dict[str, Any]:
```

**Purpose:** Serialize a `RegressionReport` to a JSON-compatible `dict`. This is the inverse of the pipeline's deserialization — it produces the structure that `regression_report_{run_id}.json` will contain.

**Top-level key ordering (dict is ordered in Python 3.7+):**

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
    "version_diff": _version_diff_to_dict(report.version_diff)
                    if report.version_diff is not None else None,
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

**Serialization rules:**

| Python type | JSON representation |
|---|---|
| `str`, `int`, `bool`, `None` | direct |
| `float` | rounded to 4 decimal places (`round(v, 4)`) |
| `StrEnum` | `.value` (the string member value) |
| `list` | JSON array |
| `dict` | JSON object |
| `Optional[T]` | value if not None, `null` if None |

---

### 4.6 `_version_diff_to_dict`

```python
def _version_diff_to_dict(
    diff: VersionDiff,
) -> dict[str, Any]:
```

**Serializes the complete VersionDiff with the same structure as the model:**

```python
{
    "identity": {
        "report_a_run_id": diff.report_a_run_id,
        "report_b_run_id": diff.report_b_run_id,
        "report_a_timestamp": diff.report_a_timestamp,
        "report_b_timestamp": diff.report_b_timestamp,
        "benchmark_name": diff.benchmark_name,
        "benchmark_version_a": diff.benchmark_version_a,
        "benchmark_version_b": diff.benchmark_version_b,
        "comparison_mode": diff.comparison_mode.value,
    },
    "scope": {
        "common_case_ids": diff.common_case_ids,
        "cases_only_in_a": diff.cases_only_in_a,
        "cases_only_in_b": diff.cases_only_in_b,
        "common_quality_metrics": diff.common_quality_metrics,
        "common_diagnostic_metrics": diff.common_diagnostic_metrics,
        "excluded_metrics": diff.excluded_metrics,
    },
    "overall_quality": {
        "quality_combined_mean_a": _r4(diff.quality_combined_mean_a),
        "quality_combined_mean_b": _r4(diff.quality_combined_mean_b),
        "quality_combined_mean_delta": _r4(diff.quality_combined_mean_delta),
        "quality_combined_stddev_a": _r4(diff.quality_combined_stddev_a),
        "quality_combined_stddev_b": _r4(diff.quality_combined_stddev_b),
        "overall_pass_rate_a": _r4(diff.overall_pass_rate_a),
        "overall_pass_rate_b": _r4(diff.overall_pass_rate_b),
        "overall_pass_rate_delta": _r4(diff.overall_pass_rate_delta),
    },
    "metric_deltas": [
        _serialize_metric_delta(md) for md in diff.metric_deltas
    ],
    "case_deltas": [
        _serialize_case_delta(cd) for cd in diff.case_deltas
    ],
    "category_deltas": [
        _serialize_category_delta(cd) for cd in diff.category_deltas
    ],
    "difficulty_deltas": [
        _serialize_difficulty_delta(dd) for dd in diff.difficulty_deltas
    ],
    "failure_breakdown_delta": _serialize_failure_breakdown_delta(
        diff.failure_breakdown_delta
    ),
    "compatibility_warnings": diff.compatibility_warnings,
}
```

Where `_r4(v)` is `round(v, 4)` for float, pass-through for `None`:

```python
def _r4(value: float | None) -> float | None:
    """Round float to 4 decimal places; pass through None."""
    if value is None:
        return None
    return round(value, 4)
```

---

### 4.7 `_finding_to_dict`

```python
def _finding_to_dict(
    finding: RegressionFinding,
) -> dict[str, Any]:
```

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

Float values inside `evidence` dict are NOT rounded here — they were set by DM-4 (analyzer) and are preserved as-is. The analyzer already uses reasonable precision in title/description strings; evidence values are raw for downstream consumers.

---

### 4.8 Per-delta Serialization Helpers

Five serialization helpers, one per delta type. Each converts a frozen dataclass to a `dict[str, Any]` with `StrEnum` → `.value` and `float` → 4 decimal rounding.

#### 4.8.1 `_serialize_metric_delta`

```python
def _serialize_metric_delta(
    md: MetricDelta,
) -> dict[str, Any]:
```

```python
{
    "metric_name": md.metric_name,
    "category": md.category,
    "mean_a": _r4(md.mean_a),
    "mean_b": _r4(md.mean_b),
    "mean_delta": _r4(md.mean_delta),
    "stddev_a": _r4(md.stddev_a),
    "stddev_b": _r4(md.stddev_b),
    "stddev_delta": _r4(md.stddev_delta),
    "pass_rate_a": _r4(md.pass_rate_a),
    "pass_rate_b": _r4(md.pass_rate_b),
    "pass_rate_delta": _r4(md.pass_rate_delta),
    "cases_scored_a": md.cases_scored_a,
    "cases_scored_b": md.cases_scored_b,
    "direction": md.direction.value,
}
```

#### 4.8.2 `_serialize_case_delta`

```python
def _serialize_case_delta(
    cd: CaseDelta,
) -> dict[str, Any]:
```

```python
{
    "case_id": cd.case_id,
    "category": cd.category,
    "difficulty": cd.difficulty,
    "quality_score_a": _r4(cd.quality_score_a),
    "quality_score_b": _r4(cd.quality_score_b),
    "quality_delta": _r4(cd.quality_delta),
    "diagnostic_ok_a": cd.diagnostic_ok_a,
    "diagnostic_ok_b": cd.diagnostic_ok_b,
    "passed_a": cd.passed_a,
    "passed_b": cd.passed_b,
    "per_metric_deltas": {
        name: _r4(delta) for name, delta in cd.per_metric_deltas.items()
    },
    "direction": cd.direction.value,
    "notable": cd.notable,
}
```

#### 4.8.3 `_serialize_category_delta`

```python
def _serialize_category_delta(
    cd: CategoryDelta,
) -> dict[str, Any]:
```

```python
{
    "category": cd.category,
    "count_a": cd.count_a,
    "count_b": cd.count_b,
    "common_count": cd.common_count,
    "pass_rate_a": _r4(cd.pass_rate_a),
    "pass_rate_b": _r4(cd.pass_rate_b),
    "pass_rate_delta": _r4(cd.pass_rate_delta),
    "quality_mean_a": _r4(cd.quality_mean_a),
    "quality_mean_b": _r4(cd.quality_mean_b),
    "quality_mean_delta": _r4(cd.quality_mean_delta),
    "diagnostic_pass_rate_a": _r4(cd.diagnostic_pass_rate_a),
    "diagnostic_pass_rate_b": _r4(cd.diagnostic_pass_rate_b),
    "diagnostic_pass_rate_delta": _r4(cd.diagnostic_pass_rate_delta),
    "direction": cd.direction.value,
}
```

#### 4.8.4 `_serialize_difficulty_delta`

```python
def _serialize_difficulty_delta(
    dd: DifficultyDelta,
) -> dict[str, Any]:
```

```python
{
    "difficulty": dd.difficulty,
    "count_a": dd.count_a,
    "count_b": dd.count_b,
    "common_count": dd.common_count,
    "pass_rate_a": _r4(dd.pass_rate_a),
    "pass_rate_b": _r4(dd.pass_rate_b),
    "pass_rate_delta": _r4(dd.pass_rate_delta),
    "quality_mean_a": _r4(dd.quality_mean_a),
    "quality_mean_b": _r4(dd.quality_mean_b),
    "quality_mean_delta": _r4(dd.quality_mean_delta),
    "direction": dd.direction.value,
}
```

#### 4.8.5 `_serialize_failure_breakdown_delta`

```python
def _serialize_failure_breakdown_delta(
    fbd: FailureBreakdownDelta,
) -> dict[str, Any]:
```

```python
{
    "quality_below_threshold_a": fbd.quality_below_threshold_a,
    "quality_below_threshold_b": fbd.quality_below_threshold_b,
    "quality_below_threshold_delta": fbd.quality_below_threshold_delta,
    "metric_failures_delta": dict(fbd.metric_failures_delta),
    "diagnostic_misaligned_a": fbd.diagnostic_misaligned_a,
    "diagnostic_misaligned_b": fbd.diagnostic_misaligned_b,
    "diagnostic_misaligned_delta": fbd.diagnostic_misaligned_delta,
    "api_error_a": fbd.api_error_a,
    "api_error_b": fbd.api_error_b,
    "api_error_delta": fbd.api_error_delta,
}
```

---

### 4.9 `_r4` (float rounding helper)

```python
def _r4(value: float | None) -> float | None:
    """Round a float to 4 decimal places for JSON serialization.

    None is passed through unchanged (serializes as JSON null).
    Inf and NaN are NOT handled — they should never appear in
    regression data (all scores are bounded 0.0–1.0, all counts
    are integers).
    """
    if value is None:
        return None
    return round(value, 4)
```

---

### 4.10 `_extract_compatibility_warnings`

```python
def _extract_compatibility_warnings(
    compatibility: CompatibilityResult,
) -> list[str]:
```

Extracts warning messages from `compatibility.issues`, filtering out `HARD_FAILURE`-severity issues. Returns a list of `issue.message` strings.

```python
return [
    issue.message
    for issue in compatibility.issues
    if issue.severity != CompatibilitySeverity.HARD_FAILURE
]
```

This mirrors DM-3 comparator's `_extract_warnings` — same logic, same output type. The reporter includes these warnings in the final report for user visibility.

---

## 5. Data Flow

### 5.1 `generate_report` — Normal Path (COMPARABLE or COMPARABLE_WITH_WARNINGS)

```
generate_report(diff, findings, compatibility, config, run_metadata)
  │
  ├─► run_id = uuid4()[:8]
  ├─► timestamp = datetime.now(UTC).isoformat()
  │
  ├─► common_case_count = len(diff.common_case_ids)
  ├─► common_quality_metric_count = len(diff.common_quality_metrics)
  │
  ├─► summary = _build_summary(diff, findings,
  │                             common_case_count,
  │                             common_quality_metric_count)
  │     ├─► count findings by severity + direction
  │     ├─► extract metric name lists from diff.metric_deltas
  │     ├─► _determine_overall_verdict(counts)
  │     └─► _determine_verdict_confidence(counts, sample_sizes)
  │
  ├─► config_snapshot = _build_config_snapshot(config)
  ├─► warnings = _extract_compatibility_warnings(compatibility)
  │
  └─► RegressionReport(
        run_id=run_id,
        timestamp=timestamp,
        schema_version="1.0",
        report_a_path=config.report_a_path,
        report_b_path=config.report_b_path,
        report_a_run_id=diff.report_a_run_id,
        report_b_run_id=diff.report_b_run_id,
        compatibility_status=compatibility.status.value,
        compatibility_warnings=warnings,
        version_diff=diff,
        findings=findings,
        summary=summary,
        config_snapshot=config_snapshot,
        metadata=run_metadata or {},
      )
```

### 5.2 `generate_report` — REJECTED Path

```
generate_report(diff, findings, compatibility, config, run_metadata)
  │
  │  (compatibility.status == CompatibilityStatus.REJECTED)
  │
  ├─► run_id = uuid4()[:8]
  ├─► timestamp = datetime.now(UTC).isoformat()
  │
  ├─► summary = RegressionSummary(
  │       overall_verdict="rejected",
  │       verdict_confidence="low",
  │       # all counts = 0, all lists = []
  │     )
  │
  ├─► config_snapshot = _build_config_snapshot(config)
  ├─► warnings = _extract_compatibility_warnings(compatibility)
  │
  └─► RegressionReport(
        ...identity fields from compatibility result...,
        compatibility_status=compatibility.status.value,
        compatibility_warnings=warnings,
        version_diff=None,          # ← NULL — comparison was not performed
        findings=[],                 # ← empty — analysis was not performed
        summary=summary,
        config_snapshot=config_snapshot,
        metadata=run_metadata or {},
      )
```

**Key difference — identity fields when REJECTED:** When `diff` may be a zeroed/empty VersionDiff, identity fields (`report_a_run_id`, `report_a_timestamp`, `benchmark_name`, etc.) are read from `compatibility` (which always has `report_a_run_id` and `report_b_run_id`) and `config` (for paths). The `benchmark_name` and versions are NOT available from `compatibility` alone... 

**Resolution:** The REJECTED path reads identity from `compatibility.report_a_run_id` / `compatibility.report_b_run_id` for run IDs, from `config.report_a_path` / `config.report_b_path` for paths, and uses empty strings/None for fields not available (`benchmark_name=None`, timestamps="", etc.). The report carries enough information to identify what was attempted.

Actually — the pipeline can provide the original `diff` (which DM-3 populates identity+scope even on REJECTED, per DM-3 §4 short-circuit). So in practice, `diff` always has valid identity fields. The REJECTED path can safely read identity from `diff`.

### 5.3 `write_report` — I/O Path

```
write_report(report, output_dir)
  │
  ├─► data = _report_to_dict(report)
  │     ├─► _version_diff_to_dict(diff)      [if diff is not None]
  │     │     ├─► _serialize_metric_delta()   [× N]
  │     │     ├─► _serialize_case_delta()     [× N]
  │     │     ├─► _serialize_category_delta() [× N]
  │     │     ├─► _serialize_difficulty_delta() [× N]
  │     │     └─► _serialize_failure_breakdown_delta()
  │     └─► _finding_to_dict()                [× N]
  │
  ├─► json_str = json.dumps(data, ensure_ascii=False, indent=2)
  │
  ├─► output_path = Path(output_dir)
  │     └─► mkdir(parents=True, exist_ok=True)
  │
  ├─► file_path = output_path / f"regression_report_{report.run_id}.json"
  ├─► file_path.write_text(json_str, encoding="utf-8")
  │
  ├─► logger.info("Regression report written: %s (%d bytes)", file_path, len(json_str))
  │
  └─► return str(file_path.resolve())
```

---

## 6. Verdict Determination — Complete Decision Table

### 6.1 `_determine_overall_verdict` Input → Output

Evaluated in priority order. First matching row wins.

| Priority | `critical_count` | `total_regressions` | `total_improvements` | Verdict |
|---|---|---|---|---|
| 1 | `> 0` | any | any | `"regressed"` |
| 2 | `== 0` | `> 0` | `> 0` | `"mixed"` |
| 3 | `== 0` | `> 0` | `== 0` | `"regressed"` |
| 4 | `== 0` | `== 0` | `> 0` | `"improved"` |
| 5 | `== 0` | `== 0` | `== 0` | `"unchanged"` |

### 6.2 `_determine_verdict_confidence` Input → Output

Evaluated in priority order, then mixed-direction penalty.

**Primary classification:**

| Priority | `common_case_count` | `common_quality_metric_count` | Confidence |
|---|---|---|---|
| 1 | `>= 50` | `>= 3` | `"high"` |
| 2 | `>= 20` | any | `"medium"` |
| 3 | `>= 10` | `>= 2` | `"medium"` |
| 4 | any | any | `"low"` |

**Mixed-direction penalty (applied after primary):**

| Primary | `total_regressions > 0` and `total_improvements > 0` | Final |
|---|---|---|
| `"high"` | True | `"medium"` |
| `"medium"` | True | `"low"` |
| `"low"` | True | `"low"` (floor) |
| any | False | unchanged |

---

## 7. Verified Source Field Mappings

### 7.1 Reporter reads from VersionDiff

| Reporter reads | Source field (verified) | Used by |
|---|---|---|
| `diff.report_a_run_id` | `VersionDiff.report_a_run_id: str` | generate_report identity |
| `diff.report_b_run_id` | `VersionDiff.report_b_run_id: str` | generate_report identity |
| `diff.report_a_timestamp` | `VersionDiff.report_a_timestamp: str` | generate_report identity / serialization |
| `diff.report_b_timestamp` | `VersionDiff.report_b_timestamp: str` | generate_report identity / serialization |
| `diff.benchmark_name` | `VersionDiff.benchmark_name: Optional[str]` | serialization |
| `diff.benchmark_version_a` | `VersionDiff.benchmark_version_a: Optional[str]` | serialization |
| `diff.benchmark_version_b` | `VersionDiff.benchmark_version_b: Optional[str]` | serialization |
| `diff.comparison_mode` | `VersionDiff.comparison_mode: ComparisonMode` | serialization |
| `diff.common_case_ids` | `VersionDiff.common_case_ids: List[str]` | confidence, scope serialization |
| `diff.cases_only_in_a` | `VersionDiff.cases_only_in_a: List[str]` | scope serialization |
| `diff.cases_only_in_b` | `VersionDiff.cases_only_in_b: List[str]` | scope serialization |
| `diff.common_quality_metrics` | `VersionDiff.common_quality_metrics: List[str]` | confidence, scope serialization |
| `diff.common_diagnostic_metrics` | `VersionDiff.common_diagnostic_metrics: List[str]` | scope serialization |
| `diff.excluded_metrics` | `VersionDiff.excluded_metrics: List[str]` | scope serialization |
| `diff.quality_combined_mean_a/b/delta` | `VersionDiff.quality_combined_mean_a/b/delta: float` | overall quality serialization |
| `diff.quality_combined_stddev_a/b` | `VersionDiff.quality_combined_stddev_a/b: float` | overall quality serialization |
| `diff.overall_pass_rate_a/b/delta` | `VersionDiff.overall_pass_rate_a/b/delta: float` | overall quality serialization |
| `diff.metric_deltas` | `VersionDiff.metric_deltas: List[MetricDelta]` | _build_summary, serialization |
| `diff.case_deltas` | `VersionDiff.case_deltas: List[CaseDelta]` | serialization |
| `diff.category_deltas` | `VersionDiff.category_deltas: List[CategoryDelta]` | serialization |
| `diff.difficulty_deltas` | `VersionDiff.difficulty_deltas: List[DifficultyDelta]` | serialization |
| `diff.failure_breakdown_delta` | `VersionDiff.failure_breakdown_delta: FailureBreakdownDelta` | serialization |
| `diff.compatibility_warnings` | `VersionDiff.compatibility_warnings: List[str]` | serialization |

### 7.2 Reporter reads from CompatibilityResult

| Reporter reads | Source field (verified) | Used by |
|---|---|---|
| `compatibility.status` | `CompatibilityResult.status: CompatibilityStatus` | REJECTED gate, verdict |
| `compatibility.issues` | `CompatibilityResult.issues: List[CompatibilityIssue]` | warning extraction |
| `compatibility.report_a_run_id` | `CompatibilityResult.report_a_run_id: str` | REJECTED identity fallback |
| `compatibility.report_b_run_id` | `CompatibilityResult.report_b_run_id: str` | REJECTED identity fallback |

### 7.3 Reporter reads from RegressionConfig

| Reporter reads | Source field (verified) | Used by |
|---|---|---|
| `config.report_a_path` | `RegressionConfig.report_a_path: str` | generate_report identity |
| `config.report_b_path` | `RegressionConfig.report_b_path: str` | generate_report identity |
| `config.quality_regression_threshold` | `...: float` | config_snapshot |
| `config.quality_critical_threshold` | `...: float` | config_snapshot |
| `config.pass_rate_warning_threshold` | `...: float` | config_snapshot |
| `config.pass_rate_critical_threshold` | `...: float` | config_snapshot |
| `config.per_metric_thresholds` | `...: Dict[str, float]` | config_snapshot |
| `config.include_cases` | `...: bool` | config_snapshot |
| `config.max_case_findings` | `...: int` | config_snapshot |
| `config.delta_tolerance` | `...: float` | config_snapshot |
| `config.severity_profile` | `...: str` | config_snapshot |

### 7.4 Reporter reads from RegressionFinding (for serialization)

| Reporter reads | Source field (verified) | Serialized as |
|---|---|---|
| `f.finding_id` | `RegressionFinding.finding_id: str` | direct |
| `f.severity` | `RegressionFinding.severity: FindingSeverity` | `.value` |
| `f.direction` | `RegressionFinding.direction: DeltaDirection` | `.value` |
| `f.category` | `RegressionFinding.category: str` | direct |
| `f.title` | `RegressionFinding.title: str` | direct |
| `f.description` | `RegressionFinding.description: str` | direct |
| `f.evidence` | `RegressionFinding.evidence: Dict[str, Any]` | direct (no rounding) |
| `f.related_case_ids` | `RegressionFinding.related_case_ids: List[str]` | direct |

---

## 8. Edge Cases — Complete Inventory

| # | Edge Case | Behavior |
|---|---|---|
| 1 | **Compatibility REJECTED** | `version_diff = None`, `findings = []`, `summary.overall_verdict = "rejected"`, `summary.verdict_confidence = "low"`. Report still written with compatibility info so user knows why. |
| 2 | **Empty findings list (no thresholds crossed)** | All summary counts = 0. `overall_verdict = "unchanged"`. `verdict_confidence` from sample-size rules. Report valid. |
| 3 | **Empty VersionDiff (all deltas empty)** | All serialized delta lists = `[]`. Scope lists = `[]`. Overall quality = 0.0. Summary counts = 0. Report valid. |
| 4 | **`version_diff = None` in report** | `_version_diff_to_dict` returns `None`. `_report_to_dict` writes `null` for the `version_diff` key. JSON valid. |
| 5 | **All findings CRITICAL** | `overall_verdict = "regressed"`. All counts aggregated correctly. Confidence determined by sample size. |
| 6 | **All findings INFO (improvements only)** | `total_regressions = 0`, `total_improvements > 0`. `overall_verdict = "improved"`. |
| 7 | **Mixed CRITICAL + INFO findings** | `critical_count > 0` → `verdict = "regressed"` (priority 1). Improvements present but critical regressions dominate. |
| 8 | **No common cases (`common_case_ids = []`)** | `common_case_count = 0`. `verdict_confidence = "low"` (falls through all thresholds). |
| 9 | **No common quality metrics** | `common_quality_metric_count = 0`. `verdict_confidence = "low"`. |
| 10 | **Large case_deltas list (1000+)** | Serialized normally. JSON file may be large but valid. No truncation (truncation is DM-4's responsibility). |
| 11 | **None values in Optional fields** | `_r4(None) → None` → JSON `null`. `Optional[str] = None` → JSON `null`. |
| 12 | **`per_metric_deltas` dict is empty** | Serialized as `{}`. |
| 13 | **`metric_failures_delta` dict is empty** | Serialized as `{}`. |
| 14 | **`output_dir` does not exist** | `Path.mkdir(parents=True, exist_ok=True)` creates it. |
| 15 | **`output_dir` exists but is not writable** | `OSError` raised by `write_text()`. Propagated to caller (pipeline catches and logs). |
| 16 | **`run_metadata` is None** | Defaults to `{}`. Serialized as `{}`. |
| 17 | **`run_metadata` contains non-serializable values** | Trust the caller. `json.dumps` will raise `TypeError`. Not caught (caller contract). |
| 18 | **`config.per_metric_thresholds` is empty** | `config_snapshot["per_metric_thresholds"] = {}`. |
| 19 | **`compatibility.issues` is empty** | `compatibility_warnings = []`. |
| 20 | **Run ID collision** | `uuid4()[:8]` has 2^32 space. Collision probability negligible for regression run volumes. |
| 21 | **Float rounding edge: exactly 0.00005** | `round(0.00005, 4)` → `0.0001` (Python banker's rounding). Acceptable; 4dp is sufficient for score deltas. |
| 22 | **`benchmark_name` is None** | Serialized as JSON `null`. |
| 23 | **`benchmark_version_a` is None** | Serialized as JSON `null`. |
| 24 | **`finding_id` non-standard format** | Serialized as-is. Format is DM-4's responsibility (`"F-001"`). |
| 25 | **Concurrent writes to same output_dir** | No built-in locking. Last writer wins. Caller (pipeline or CLI) is responsible for unique `output_dir` per run. |
| 26 | **Very long string fields (title, description)** | Serialized as-is. No truncation. JSON spec has no string length limit. |
| 27 | **`compatibility_warnings` in diff vs. in report** | Both exist: `diff.compatibility_warnings` (from DM-3, stored in VersionDiff) and `report.compatibility_warnings` (from DM-5, stored at report top-level). These are redundant. The report-level copy is authoritative for consumers — it is the one extracted directly from `compatibility.issues`. The diff-level copy is preserved for completeness when `version_diff` is serialized. |

---

## 9. Architecture Boundary Analysis

### Allowed imports (from `reporter.py`)

```python
from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from evaluation.regression.config import RegressionConfig
from evaluation.regression.models import (
    CaseDelta,
    CategoryDelta,
    CompatibilityResult,
    CompatibilitySeverity,
    CompatibilityStatus,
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

Note: `CompatibilitySeverity` is imported for `_extract_compatibility_warnings` to filter `HARD_FAILURE`. `CompatibilityStatus` is imported for the REJECTED gate check. `DeltaDirection` and `FindingSeverity` are imported for `_build_summary` count aggregation.

### Forbidden imports

| Module | Reason |
|---|---|
| `evaluation.regression.comparator` | Layer boundary: reporter consumes comparator output (VersionDiff), never imports it. |
| `evaluation.regression.analyzer` | Layer boundary: reporter consumes analyzer output (findings), never imports it. |
| `evaluation.regression.compatibility` | Layer boundary: reporter consumes CompatibilityResult (a model), not the validator. |
| `evaluation.regression.pipeline` | Layer boundary: pipeline is the orchestrator (DM-6). |
| `evaluation.runner.models` | Layer boundary: reporter works with delta models and findings only, not raw RunReport. |
| `evaluation.runner.*` | Layer boundary: no runner imports of any kind. |
| `evaluation.benchmark.*` | Layer boundary: regression must not depend on benchmark. |
| `evaluation.metrics.*` | Layer boundary: metrics are consumed via runner aggregates only. |
| `evaluation.calibration.*` | Layer boundary: calibration is a separate concern. |

### Dependency graph position

```
regression/models.py   (leaf — stdlib only)
regression/config.py   (leaf — stdlib only)
        ▲
        │
regression/reporter.py ─── imports models + config only
        ▲
        │
regression/pipeline.py ─── wires comparator → analyzer → reporter
```

The reporter sits at the same level as the comparator and analyzer: it depends on models and config, and is called by the pipeline. It has no knowledge of compatibility validation, comparison computation, or pipeline orchestration.

---

## 10. File Output Specification

### 10.1 JSON Structure

The written JSON file mirrors `_report_to_dict`'s output structure. Here is a schematic:

```json
{
  "run_id": "a1b2c3d4",
  "timestamp": "2026-07-14T12:00:00+00:00",
  "schema_version": "1.0",
  "report_a_path": "reports/run_baseline_summary.json",
  "report_b_path": "reports/run_current_summary.json",
  "report_a_run_id": "run-20260714-001",
  "report_b_run_id": "run-20260714-002",
  "compatibility": {
    "status": "comparable",
    "warnings": []
  },
  "version_diff": { ... },
  "findings": [ ... ],
  "summary": {
    "overall_verdict": "regressed",
    "verdict_confidence": "high",
    "total_regressions": 3,
    "total_improvements": 1,
    "critical_count": 1,
    "warning_count": 2,
    "info_count": 1,
    "metrics_regressed": ["warmth"],
    "metrics_improved": ["reflection"],
    "metrics_unchanged": ["empathy", "state_accuracy"],
    "cases_regressed_count": 2,
    "cases_improved_count": 1,
    "cases_persistent_failure_count": 0
  },
  "config_snapshot": {
    "quality_regression_threshold": 0.08,
    "quality_critical_threshold": 0.15,
    "pass_rate_warning_threshold": 0.1,
    "pass_rate_critical_threshold": 0.2,
    "per_metric_thresholds": {},
    "include_cases": true,
    "max_case_findings": 50,
    "delta_tolerance": 0.01,
    "severity_profile": "standard"
  },
  "metadata": {}
}
```

### 10.2 File Naming

```
{output_dir}/regression_report_{run_id}.json
```

Example: `reports/regression/regression_report_a1b2c3d4.json`

This follows the calibration naming convention (`calibration_report_{run_id}.json`).

---

## 11. Test Plan

File: `backend/tests/test_regression/test_reporter.py`

### 11.1 Test fixtures / helpers

```python
def _make_config(
    *,
    report_a_path: str = "reports/baseline_summary.json",
    report_b_path: str = "reports/current_summary.json",
    quality_regression_threshold: float = 0.08,
    quality_critical_threshold: float = 0.15,
    pass_rate_warning_threshold: float = 0.10,
    pass_rate_critical_threshold: float = 0.20,
    per_metric_thresholds: dict | None = None,
    max_case_findings: int = 50,
    delta_tolerance: float = 0.01,
    severity_profile: str = "standard",
) -> RegressionConfig:
    ...

def _make_version_diff(
    *,
    report_a_run_id: str = "run-a",
    report_b_run_id: str = "run-b",
    report_a_timestamp: str = "2025-01-01T00:00:00",
    report_b_timestamp: str = "2025-02-01T00:00:00",
    benchmark_name: str | None = "test_bench",
    benchmark_version_a: str | None = "1.0.0",
    benchmark_version_b: str | None = "1.0.0",
    comparison_mode: ComparisonMode = ComparisonMode.SAME_VERSION,
    common_case_ids: list[str] | None = None,
    common_quality_metrics: list[str] | None = None,
    common_diagnostic_metrics: list[str] | None = None,
    quality_combined_mean_a: float = 0.80,
    quality_combined_mean_b: float = 0.72,
    quality_combined_mean_delta: float = -0.08,
    quality_combined_stddev_a: float = 0.10,
    quality_combined_stddev_b: float = 0.12,
    overall_pass_rate_a: float = 0.85,
    overall_pass_rate_b: float = 0.72,
    overall_pass_rate_delta: float = -0.13,
    metric_deltas: list[MetricDelta] | None = None,
    case_deltas: list[CaseDelta] | None = None,
    category_deltas: list[CategoryDelta] | None = None,
    difficulty_deltas: list[DifficultyDelta] | None = None,
    failure_breakdown_delta: FailureBreakdownDelta | None = None,
    compatibility_warnings: list[str] | None = None,
) -> VersionDiff:
    ...

def _make_finding(
    *,
    finding_id: str = "F-001",
    severity: FindingSeverity = FindingSeverity.WARNING,
    direction: DeltaDirection = DeltaDirection.REGRESSED,
    category: str = "metric",
    title: str = "Test finding",
    description: str = "Test description",
    evidence: dict | None = None,
    related_case_ids: list[str] | None = None,
) -> RegressionFinding:
    ...

def _make_metric_delta(
    *,
    metric_name: str = "warmth",
    category: str = "quality",
    mean_a: float = 0.70,
    mean_b: float = 0.60,
    mean_delta: float = -0.10,
    stddev_a: float = 0.10,
    stddev_b: float = 0.12,
    stddev_delta: float = 0.02,
    pass_rate_a: float = 0.80,
    pass_rate_b: float = 0.65,
    pass_rate_delta: float = -0.15,
    cases_scored_a: int = 50,
    cases_scored_b: int = 50,
    direction: DeltaDirection = DeltaDirection.REGRESSED,
) -> MetricDelta:
    ...

def _make_compatibility_result(
    *,
    status: CompatibilityStatus = CompatibilityStatus.COMPARABLE,
    issues: list[CompatibilityIssue] | None = None,
    report_a_run_id: str = "run-a",
    report_b_run_id: str = "run-b",
) -> CompatibilityResult:
    ...
```

### 11.2 Test cases

| Test ID | Test Name | What It Verifies |
|---|---|---|
| **`_build_summary` — Counts (T-01..T-08)** |||
| T-01 | `test_summary_counts_from_findings` | CRITICAL/WARNING/INFO counts, regressions/improvements/persistent counts correct |
| T-02 | `test_summary_all_zero_when_no_findings` | empty findings → all counts 0 |
| T-03 | `test_summary_metric_lists_from_diff` | metrics_regressed/improved/unchanged extracted from diff.metric_deltas |
| T-04 | `test_summary_metric_lists_sorted_alphabetically` | metric name lists are sorted |
| T-05 | `test_summary_case_regressed_count` | cases_regressed_count from findings with category="case" + REGRESSED |
| T-06 | `test_summary_case_improved_count` | cases_improved_count from findings with category="case" + IMPROVED |
| T-07 | `test_summary_case_persistent_failure_count` | cases_persistent_failure_count from category="case" + UNCHANGED |
| T-08 | `test_summary_mixed_categories` | findings from multiple categories aggregated correctly |
| **`_determine_overall_verdict` (T-09..T-15)** |||
| T-09 | `test_verdict_regressed_with_critical` | critical_count > 0 → "regressed" |
| T-10 | `test_verdict_regressed_no_critical` | total_regressions > 0, total_improvements = 0 → "regressed" |
| T-11 | `test_verdict_mixed` | total_regressions > 0 and total_improvements > 0, critical_count = 0 → "mixed" |
| T-12 | `test_verdict_improved` | total_regressions = 0, total_improvements > 0 → "improved" |
| T-13 | `test_verdict_unchanged` | all zero → "unchanged" |
| T-14 | `test_verdict_critical_dominates_mixed` | critical_count > 0 with improvements present → "regressed" (not "mixed") |
| T-15 | `test_verdict_rejected_from_compatibility` | REJECTED path in generate_report → "rejected" |
| **`_determine_verdict_confidence` (T-16..T-22)** |||
| T-16 | `test_confidence_high_large_sample` | 50+ cases + 3+ quality metrics → "high" |
| T-17 | `test_confidence_medium_20_cases` | 20+ cases → "medium" |
| T-18 | `test_confidence_medium_10_cases_2_metrics` | 10+ cases + 2+ quality metrics → "medium" |
| T-19 | `test_confidence_low_small_sample` | < 10 cases + < 2 quality metrics → "low" |
| T-20 | `test_confidence_mixed_direction_penalty_high_to_medium` | mixed directions demote "high" → "medium" |
| T-21 | `test_confidence_mixed_direction_penalty_medium_to_low` | mixed directions demote "medium" → "low" |
| T-22 | `test_confidence_mixed_direction_penalty_low_floor` | mixed directions keep "low" at "low" |
| **`_build_config_snapshot` (T-23..T-25)** |||
| T-23 | `test_config_snapshot_all_fields` | all 9 fields present |
| T-24 | `test_config_snapshot_per_metric_thresholds_copy` | per_metric_thresholds is a copy, not the original dict |
| T-25 | `test_config_snapshot_excludes_paths_and_flags` | report_a_path, output_dir, fail_on_critical NOT in snapshot |
| **`_r4` / Float Rounding (T-26..T-29)** |||
| T-26 | `test_r4_rounds_float` | 0.123456 → 0.1235 |
| T-27 | `test_r4_passes_through_none` | None → None |
| T-28 | `test_r4_handles_zero` | 0.0 → 0.0 |
| T-29 | `test_r4_handles_negative` | -0.123456 → -0.1235 |
| **Serialization — Delta Types (T-30..T-34)** |||
| T-30 | `test_serialize_metric_delta` | all fields present, floats rounded, enum → .value |
| T-31 | `test_serialize_case_delta` | all fields present, Optional[float] None → null, per_metric_deltas rounded |
| T-32 | `test_serialize_category_delta` | all fields present, direction → .value |
| T-33 | `test_serialize_difficulty_delta` | all fields present |
| T-34 | `test_serialize_failure_breakdown_delta` | all fields present, metric_failures_delta is a plain dict |
| **Serialization — Top Level (T-35..T-39)** |||
| T-35 | `test_finding_to_dict` | all 8 fields, severity+ direction → .value, evidence preserved |
| T-36 | `test_version_diff_to_dict_complete` | all 7 sub-sections present (identity, scope, overall_quality, 4 delta lists, failure_breakdown, warnings) |
| T-37 | `test_version_diff_to_dict_handles_null_version_diff` | None → None returned |
| T-38 | `test_report_to_dict_top_level_keys_ordered` | keys in correct order (run_id, timestamp, ..., metadata) |
| T-39 | `test_report_to_dict_null_version_diff` | version_diff: null when None |
| **`write_report` (T-40..T-45)** |||
| T-40 | `test_write_report_creates_file` | file exists after write |
| T-41 | `test_write_report_returns_path` | returns absolute path string |
| T-42 | `test_write_report_creates_output_dir` | output_dir created if missing |
| T-43 | `test_write_report_valid_json` | output is valid JSON |
| T-44 | `test_write_report_correct_filename` | filename = f"regression_report_{run_id}.json" |
| T-45 | `test_write_report_handles_existing_dir` | output_dir exists → no error, file written |
| **`generate_report` — Normal Path (T-46..T-52)** |||
| T-46 | `test_generate_report_all_fields_populated` | every RegressionReport field is populated |
| T-47 | `test_generate_report_run_id_unique` | two calls → different run_ids |
| T-48 | `test_generate_report_timestamp_iso8601` | timestamp is valid ISO-8601 |
| T-49 | `test_generate_report_schema_version` | schema_version = "1.0" |
| T-50 | `test_generate_report_identity_from_diff` | report_a_run_id, report_b_run_id from diff |
| T-51 | `test_generate_report_compatibility_warnings_extracted` | non-HARD_FAILURE messages in compatibility_warnings |
| T-52 | `test_generate_report_config_snapshot_present` | config_snapshot contains threshold fields |
| **`generate_report` — REJECTED Path (T-53..T-57)** |||
| T-53 | `test_generate_report_rejected_null_version_diff` | version_diff is None |
| T-54 | `test_generate_report_rejected_empty_findings` | findings is empty list |
| T-55 | `test_generate_report_rejected_verdict` | summary.overall_verdict = "rejected" |
| T-56 | `test_generate_report_rejected_confidence_low` | summary.verdict_confidence = "low" |
| T-57 | `test_generate_report_rejected_warnings_preserved` | compatibility_warnings still present |
| **Integration / Smoke (T-58..T-65)** |||
| T-58 | `test_full_generate_and_write_round_trip` | generate_report → write_report → file is valid JSON → can be read back |
| T-59 | `test_empty_diff_minimal_report` | empty diff + no findings → valid report with "unchanged" verdict |
| T-60 | `test_large_case_deltas_serialized` | 500+ case deltas serialized correctly |
| T-61 | `test_run_metadata_passed_through` | run_metadata dict preserved in report.metadata |
| T-62 | `test_run_metadata_none_defaults_empty_dict` | run_metadata=None → report.metadata = {} |
| T-63 | `test_optional_fields_null_in_json` | benchmark_name=None → null in JSON |
| T-64 | `test_all_five_delta_types_in_version_diff` | mixed diff with all 5 delta types → all serialized |
| T-65 | `test_schema_version_consistency` | schema_version = "1.0" in both report and JSON output |

### 11.3 Total: 65 tests

---

## 12. Summary of Design Decisions

1. **Two public functions, not a class**: `generate_report` (pure assembly) and `write_report` (I/O). No mutable state. This follows the calibration reporter pattern and keeps each function independently testable.

2. **`RegressionSummary` is built here, not in DM-4**: The summary aggregates findings (from DM-4) and diff metadata (from DM-3). Building it in DM-5 keeps DM-4 focused purely on interpretation. The reporter is the natural aggregation point.

3. **Verdict priority: CRITICAL dominates**: A single CRITICAL finding always produces `"regressed"` verdict, even when improvements are present. This reflects the operational reality that critical regressions block releases regardless of other improvements.

4. **Mixed-direction confidence penalty**: When regressions and improvements coexist, confidence is demoted one level. Mixed signals are inherently less certain — the system is not uniformly better or worse.

5. **REJECTED path produces a valid report**: When compatibility is rejected, `generate_report` still produces a complete `RegressionReport` with `version_diff=None`, `findings=[]`, and `overall_verdict="rejected"`. This ensures the output artifact always exists — users always have a report explaining the outcome, even when comparison was impossible.

6. **Float rounding at serialization boundary**: All floats are rounded to 4 decimal places during `_report_to_dict`. This ensures consistent JSON output across platforms/Python versions. Four decimal places is sufficient precision for scores in [0.0, 1.0].

7. **Enum → `.value` serialization**: All `StrEnum` members serialize as their string value (e.g., `"regressed"`, not `DeltaDirection.REGRESSED`). This matches the existing serialization contracts in `calibration/reporter.py` and `runner/pipeline.py`.

8. **Config snapshot captures thresholds only**: Paths and behavioral flags (`fail_on_critical`, `output_dir`) are excluded from the snapshot. They are either reported at the top level (paths) or are pipeline concerns not meaningful in the report artifact.

9. **`compatibility_warnings` at two levels**: Warnings appear in both `report.compatibility_warnings` (top-level, authoritative for consumers) and `diff.compatibility_warnings` (nested inside `version_diff`, preserved for completeness). The top-level copy is extracted fresh from `compatibility.issues`; the diff-level copy was carried forward by DM-3.

10. **No delta model imports needed at module level**: All delta models (`MetricDelta`, `CaseDelta`, etc.) are accessed through `VersionDiff` attributes. The import list includes them for type annotations in helper signatures, but the runtime access is always `diff.metric_deltas` → `List[MetricDelta]`.

11. **`write_report` is the only file I/O in the regression subsystem**: DM-3, DM-4, and DM-6 produce no files. DM-5 is the sole I/O boundary. This makes the regression subsystem's side effects auditable in one place.

12. **File naming mirrors calibration convention**: `regression_report_{run_id}.json` matches `calibration_report_{run_id}.json`. Consistent artifact naming across the evaluation system.
