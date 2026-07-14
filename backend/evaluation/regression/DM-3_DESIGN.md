# DM-3 Exact Diff Plan — Comparator

**Status:** Design Document (not implementation)
**Author:** Design Authority
**Target:** `backend/evaluation/regression/comparator.py`

---

## 1. New Files and Modified Files

| File | Action |
|---|---|
| `backend/evaluation/regression/comparator.py` | **CREATE** |
| `backend/tests/test_regression/test_comparator.py` | **CREATE** |

No existing files are modified.

---

## 2. Public API

### `compare_runs`

```python
from evaluation.regression.models import VersionDiff, CompatibilityResult
from evaluation.runner.models import RunReport


def compare_runs(
    baseline_report: RunReport,
    current_report: RunReport,
    compatibility_result: CompatibilityResult | None = None,
    *,
    delta_tolerance: float = 0.01,
    include_cases: bool = True,
    max_case_deltas: int | None = None,
) -> VersionDiff:
    """Compare two RunReports and produce a VersionDiff.

    Args:
        baseline_report: The baseline (A) RunReport.
        current_report: The current (B) RunReport.
        compatibility_result: Pre-computed compatibility validation result.
            If None, comparison proceeds assuming reports are comparable.
            If provided and status is REJECTED, returns a minimal VersionDiff
            (identity fields populated, all deltas empty).
        delta_tolerance: Minimum absolute delta to classify a change as
            IMPROVED or REGRESSED (rather than UNCHANGED).
        include_cases: When False, case_deltas is an empty list.
        max_case_deltas: Cap on the number of per-case deltas returned.
            None means no cap. When the cap is hit, the list is truncated
            (notable cases first).

    Returns:
        VersionDiff with all sections populated.
    """
```

### Design rationale for the API

- `baseline_report` / `current_report`: match the `report_a` / `report_b` convention used throughout `CompatibilityResult` and `VersionDiff`.
- `compatibility_result` is optional so that the comparator can be called standalone (e.g. in a notebook or ad-hoc script). When provided, REJECTED status short-circuits to a minimal diff.
- `delta_tolerance`, `include_cases`, and `max_case_deltas` are keyword-only parameters. They mirror the intent of `RegressionConfig.delta_tolerance`, `RegressionConfig.include_cases`, and `RegressionConfig.max_case_findings` without importing `RegressionConfig`. The pipeline layer wires config values into these parameters.
- The comparator does **not** import `CompatibilityValidator`. It consumes `CompatibilityResult` (from `regression.models`) as a plain data object.

---

## 3. Internal Helper Functions

All helpers are module-private (leading underscore). Listed in call order of `compare_runs`:

### 3.1 `_build_identity_section`

```python
def _build_identity_section(
    report_a: RunReport,
    report_b: RunReport,
    comp_result: CompatibilityResult | None,
) -> dict[str, Any]:
```

**Returns** a dict of the 9 identity fields for VersionDiff:
- `report_a_run_id`, `report_b_run_id`
- `report_a_timestamp`, `report_b_timestamp`
- `benchmark_name` (from A, fallback to B)
- `benchmark_version_a`, `benchmark_version_b`
- `comparison_mode` (from `comp_result` if present, else computed inline)

If `comp_result` is None, `comparison_mode` is inferred:
- Both `benchmark_name` None → `UNVERSIONED`
- Same name + same version → `SAME_VERSION`
- Same name + different compatible version → `CROSS_VERSION`
- Otherwise → `UNVERSIONED`

---

### 3.2 `_build_scope_section`

```python
def _build_scope_section(
    report_a: RunReport,
    report_b: RunReport,
    comp_result: CompatibilityResult | None,
) -> dict[str, Any]:
```

**Returns** a dict of:
- `common_case_ids`, `cases_only_in_a`, `cases_only_in_b`
- `common_quality_metrics`, `common_diagnostic_metrics`
- `excluded_metrics` (union of excluded quality + excluded diagnostic)

Logic:
- Compute case ID sets from `report.results[].case_id`
- If `comp_result` is provided, reuse its `common_case_ids`; otherwise compute intersection
- If `comp_result` is provided, reuse its metric lists; otherwise compute from aggregate dict keys

---

### 3.3 `_build_overall_quality_section`

```python
def _build_overall_quality_section(
    report_a: RunReport,
    report_b: RunReport,
) -> dict[str, Any]:
```

**Returns** a dict of:
- `quality_combined_mean_a/b/delta`
- `quality_combined_stddev_a/b`
- `overall_pass_rate_a/b/delta`

Pass rate uses `report.overall_pass_rate` property. Delta = B - A.

---

### 3.4 `_build_metric_deltas`

```python
def _build_metric_deltas(
    report_a: RunReport,
    report_b: RunReport,
    common_quality_metrics: list[str],
    common_diagnostic_metrics: list[str],
    delta_tolerance: float,
) -> list[MetricDelta]:
```

For each metric in `common_quality_metrics` and `common_diagnostic_metrics`:

1. Look up `MetricAggregate` from `report.quality_aggregates[name]` / `report.diagnostic_aggregates[name]`.
2. Populate all `MetricDelta` fields (mean, stddev, pass_rate, cases_scored for A and B).
3. Compute deltas as `B - A`.
4. `category` is `"quality"` or `"diagnostic"`.
5. `direction = _derive_direction(mean_delta, delta_tolerance)`.

Metrics present in only one report do **not** get a `MetricDelta` — they appear only in `VersionDiff.excluded_metrics`.

---

### 3.5 `_build_case_deltas`

```python
def _build_case_deltas(
    report_a: RunReport,
    report_b: RunReport,
    common_case_ids: set[str],
    cases_only_in_a: set[str],
    cases_only_in_b: set[str],
    common_quality_metrics: list[str],
    common_diagnostic_metrics: list[str],
    delta_tolerance: float,
    include_cases: bool,
    max_case_deltas: int | None,
) -> list[CaseDelta]:
```

**Returns** empty list if `include_cases` is False.

**Case-delta construction (in order):**

#### (a) Common cases (in both reports)

For each `case_id` in `common_case_ids`:
1. Retrieve `EvaluationResult` from A and B by case_id.
2. `category`: from `result_a.metadata.get("category", "")` (fallback to `""`).
3. `difficulty`: from `result_a.metadata.get("difficulty", "")` (fallback to `""`).
4. `quality_score_a` = `result_a.quality_score` (the property, returns Optional[float]).
5. `quality_score_b` = `result_b.quality_score`.
6. `quality_delta`:
   - If both are not None: `quality_score_b - quality_score_a`.
   - Otherwise: `None`.
7. `diagnostic_ok_a` = `result_a.diagnostic_ok` (the property, returns Optional[bool]).
8. `diagnostic_ok_b` = `result_b.diagnostic_ok`.
9. `passed_a` = `result_a.passed`.
10. `passed_b` = `result_b.passed`.
11. `per_metric_deltas`: for each metric in `common_quality_metrics` + `common_diagnostic_metrics`:
    - Extract individual metric score from `quality_scores` or `diagnostic_scores` dicts.
    - `delta = score_b - score_a` (skip if either side is missing/None).
12. `direction`:
    - `passed` changed from False→True → `IMPROVED`
    - `passed` changed from True→False → `REGRESSED`
    - `quality_delta` is not None and `|quality_delta| >= delta_tolerance`:
      - positive → `IMPROVED`, negative → `REGRESSED`
    - Otherwise → `UNCHANGED`
13. `notable`: True when `direction != UNCHANGED` OR `passed_a != passed_b`.

#### (b) Cases only in A (removed/missing in B)

For each `case_id` in `cases_only_in_a`:
1. `quality_score_a` = `result_a.quality_score`.
2. `quality_score_b = None`, `quality_delta = None`.
3. `diagnostic_ok_b = None`, `passed_b = None`.
4. `direction = NOT_COMPARABLE`.
5. `notable = True`.

#### (c) Cases only in B (new in B)

For each `case_id` in `cases_only_in_b`:
1. `quality_score_a = None`, `quality_delta = None`.
2. `quality_score_b` = `result_b.quality_score`.
3. `diagnostic_ok_a = None`, `passed_a = None`.
4. `direction = NOT_COMPARABLE`.
5. `notable = True`.

#### Truncation

If `max_case_deltas` is not None and the total count exceeds it:
- Sort: notable cases first, then by `|quality_delta|` descending (None treated as 0).
- Truncate to `max_case_deltas`.

**Category and difficulty extraction helper:**

```python
def _extract_case_metadata(
    result: EvaluationResult,
) -> tuple[str, str]:
    """Return (category, difficulty) from result metadata."""
    meta = result.metadata if isinstance(result.metadata, dict) else {}
    return (
        str(meta.get("category", "")),
        str(meta.get("difficulty", "")),
    )
```

---

### 3.6 `_build_category_deltas`

```python
def _build_category_deltas(
    report_a: RunReport,
    report_b: RunReport,
    delta_tolerance: float,
) -> list[CategoryDelta]:
```

1. Build a unified set of category names from `report_a.by_category` and `report_b.by_category`.
2. For each category:
   - Look up `CategoryBreakdown` from each report (or use zeros/defaults if absent).
   - Populate all `CategoryDelta` fields.
   - `common_count = min(count_a, count_b)`.
   - `direction = _derive_direction(quality_mean_delta, delta_tolerance)`.

Categories present in only one report: the absent side gets `count=0, pass_rate=0.0, quality_mean=0.0, diagnostic_pass_rate=0.0`. `common_count=0`. `direction = NOT_COMPARABLE`.

---

### 3.7 `_build_difficulty_deltas`

```python
def _build_difficulty_deltas(
    report_a: RunReport,
    report_b: RunReport,
    delta_tolerance: float,
) -> list[DifficultyDelta]:
```

Same pattern as `_build_category_deltas`, operating on `report.by_difficulty` and producing `DifficultyDelta` objects.

---

### 3.8 `_build_failure_breakdown_delta`

```python
def _build_failure_breakdown_delta(
    report_a: RunReport,
    report_b: RunReport,
) -> FailureBreakdownDelta:
```

1. Direct field comparison of `FailureBreakdown` fields:
   - `quality_below_threshold_delta = b - a`
   - `diagnostic_misaligned_delta = b - a`
   - `api_error_delta = b - a`
2. `metric_failures_delta`:
   - Union of metric names from both `failure_breakdown.metric_failures` dicts.
   - For each metric: `count_b - count_a` (missing side defaults to 0).

---

### 3.9 `_derive_direction`

```python
def _derive_direction(
    delta: float | None,
    tolerance: float,
) -> DeltaDirection:
    """Classify a delta as IMPROVED, REGRESSED, or UNCHANGED.

    None delta → UNCHANGED.
    |delta| < tolerance → UNCHANGED.
    delta > 0 → IMPROVED.
    delta < 0 → REGRESSED.
    """
```

---

### 3.10 `_compute_relative_delta`

```python
def _compute_relative_delta(
    baseline: float,
    current: float,
) -> float | None:
    """Compute (current - baseline) / |baseline|.

    Returns None when baseline is 0.0 (division by zero).
    """
```

Note: `_compute_relative_delta` is defined for potential future use (e.g. reporting relative change percentages). The current delta models use absolute deltas exclusively, so this helper is available but may not be called in the MVP. It is included to ensure the edge case (division by zero) is handled consistently.

---

### 3.11 `_extract_warnings`

```python
def _extract_warnings(
    comp_result: CompatibilityResult | None,
) -> list[str]:
    """Extract non-HARD_FAILURE issue messages from compatibility result.

    Returns empty list if comp_result is None.
    """
```

---

## 4. Data Flow

```
compare_runs(report_a, report_b, comp_result, ...)
  │
  ├─► _build_identity_section()         → identity fields dict
  ├─► _build_scope_section()            → scope fields dict
  ├─► _build_overall_quality_section()  → overall quality dict
  ├─► _build_metric_deltas()            → List[MetricDelta]
  ├─► _build_case_deltas()              → List[CaseDelta]
  ├─► _build_category_deltas()          → List[CategoryDelta]
  ├─► _build_difficulty_deltas()        → List[DifficultyDelta]
  ├─► _build_failure_breakdown_delta()  → FailureBreakdownDelta
  ├─► _extract_warnings()               → List[str]
  │
  └─► VersionDiff(**all_dicts, **list_fields)
```

### Short-circuit: REJECTED compatibility

If `comp_result is not None` and `comp_result.status == CompatibilityStatus.REJECTED`:
- Populate identity and scope sections normally.
- Set all overall quality fields to `0.0`.
- All delta lists empty.
- `failure_breakdown_delta = FailureBreakdownDelta()` (defaults).
- `compatibility_warnings` extracted from `comp_result`.
- Return immediately.

---

## 5. Metric Comparison Rules — Detailed

### 5.1 Absolute delta

```
mean_delta = metric_b.mean - metric_a.mean
```

Positive = current is higher = improvement (for quality metrics where higher is better).

### 5.2 Relative delta (not stored in model, available via helper)

```
relative_delta = mean_delta / |metric_a.mean|
```

Returns `None` when `metric_a.mean == 0.0`.

### 5.3 Improved / Regressed direction

| Condition | Direction |
|---|---|
| `|mean_delta| < delta_tolerance` | `UNCHANGED` |
| `mean_delta > 0` and `|mean_delta| >= delta_tolerance` | `IMPROVED` |
| `mean_delta < 0` and `|mean_delta| >= delta_tolerance` | `REGRESSED` |

### 5.4 Threshold handling

Thresholds from `runner_config` are NOT re-evaluated by the comparator. The comparator reads the already-computed `MetricAggregate` values (mean, stddev, pass_rate, cases_scored) as-is from each RunReport. Threshold drift detection is a compatibility concern (Gate 5), not a comparison concern.

### 5.5 Stddev delta

```
stddev_delta = metric_b.stddev - metric_a.stddev
```

No direction classification is applied to stddev changes (they are informational).

### 5.6 Pass rate delta

```
pass_rate_delta = metric_b.pass_rate - metric_a.pass_rate
```

No direction classification is applied to pass_rate changes at the metric level (pass rate direction is captured at the Category/Difficulty level and overall).

---

## 6. Case Comparison Rules — Detailed

### 6.1 Exact CaseDelta Transition Matrix

Priority: pass-status change > quality delta magnitude > unchanged fallback.

| `passed_a` | `passed_b` | `quality_delta` | Direction | Notable |
|---|---|---|---|---|
| `True` | `False` | any | `REGRESSED` | `True` |
| `False` | `True` | any | `IMPROVED` | `True` |
| `True` | `True` | None | `UNCHANGED` | `False` |
| `True` | `True` | `\|delta\| < tol` | `UNCHANGED` | `False` |
| `True` | `True` | `delta >= tol` | `IMPROVED` | `True` |
| `True` | `True` | `delta <= -tol` | `REGRESSED` | `True` |
| `False` | `False` | None | `UNCHANGED` | `False` |
| `False` | `False` | `\|delta\| < tol` | `UNCHANGED` | `False` |
| `False` | `False` | `delta >= tol` | `IMPROVED` | `True` |
| `False` | `False` | `delta <= -tol` | `REGRESSED` | `True` |
| `None` | `None` | None | `UNCHANGED` | `False` |
| `None` | `None` | `\|delta\| < tol` | `UNCHANGED` | `False` |
| `None` | `None` | `delta >= tol` | `IMPROVED` | `True` |
| `None` | `None` | `delta <= -tol` | `REGRESSED` | `True` |
| `None` | `True` | any | `IMPROVED` | `True` |
| `None` | `False` | any | `REGRESSED` | `True` |
| `True` | `None` | any | `REGRESSED` | `True` |
| `False` | `None` | any | `IMPROVED` | `True` |
| present | missing | N/A | `NOT_COMPARABLE` | `True` |
| missing | present | N/A | `NOT_COMPARABLE` | `True` |

**Decision logic (pseudocode):**

```python
def _case_direction_and_notable(
    passed_a: bool | None,
    passed_b: bool | None,
    quality_delta: float | None,
    delta_tolerance: float,
) -> tuple[DeltaDirection, bool]:
    # 1. Pass-status change dominates
    if passed_a is True and passed_b is False:
        return (REGRESSED, True)
    if passed_a is False and passed_b is True:
        return (IMPROVED, True)
    if passed_a is None and passed_b is not None:
        return (IMPROVED if passed_b else REGRESSED, True)
    if passed_a is not None and passed_b is None:
        return (REGRESSED if passed_a else IMPROVED, True)

    # 2. Same pass status — quality delta decides
    if quality_delta is not None and abs(quality_delta) >= delta_tolerance:
        direction = IMPROVED if quality_delta > 0 else REGRESSED
        return (direction, True)

    # 3. Fallthrough
    return (UNCHANGED, False)
```

Note: `None` passed status means the case was unscored (no quality or diagnostic scores). When one side is `None` and the other is scored, the direction reflects the presence/absence of a passing score — a case that went from unscored to passing is IMPROVED; unscored to failing is REGRESSED.

### 6.2 Missing cases (only in one report)

- `direction = NOT_COMPARABLE`
- `notable = True`
- The missing side gets `None` for all score fields (`quality_score`, `diagnostic_ok`, `passed`).
- `per_metric_deltas` is empty for missing-case entries.

### 6.5 Quality score extraction

```python
quality_score_a = result_a.quality_score  # property: mean of non-skipped quality scores
```

This uses `EvaluationResult.quality_score` property, which:
- Returns `None` when no quality metrics have been scored (e.g. errored case).
- Returns the mean of all non-skipped quality scores otherwise.

### 6.6 Diagnostic status extraction

```python
diagnostic_ok_a = result_a.diagnostic_ok  # property: True when all diag metrics passed
```

Returns `None` when no diagnostic metrics have been scored.

### 6.7 Per-metric score deltas

For each common metric name, extract the individual `MetricScore.score` from the result's `quality_scores` or `diagnostic_scores` dict:

```python
score_a = result_a.quality_scores.get(metric_name)
score_b = result_b.quality_scores.get(metric_name)
if score_a is not None and score_b is not None:
    per_metric_deltas[metric_name] = score_b.score - score_a.score
```

Metrics present only in one result are omitted from `per_metric_deltas`.

---

## 7. Verified Source Field Mappings

Every field the comparator reads has been verified to exist in the source models (as of this review).

### 7.1 RunReport → field mapping

| Comparator reads | Source field (verified) | Type |
|---|---|---|
| `report.run_id` | `RunReport.run_id: str` | identity |
| `report.timestamp` | `RunReport.timestamp: str` | identity |
| `report.benchmark_name` | `RunReport.benchmark_name: Optional[str]` | identity |
| `report.benchmark_version` | `RunReport.benchmark_version: Optional[str]` | identity |
| `report.schema_version` | `RunReport.schema_version: str` | identity |
| `report.quality_aggregates` | `RunReport.quality_aggregates: Dict[str, MetricAggregate]` | metrics |
| `report.diagnostic_aggregates` | `RunReport.diagnostic_aggregates: Dict[str, MetricAggregate]` | metrics |
| `report.quality_combined_mean` | `RunReport.quality_combined_mean: float` | overall |
| `report.quality_combined_stddev` | `RunReport.quality_combined_stddev: float` | overall |
| `report.overall_pass_rate` | `RunReport.overall_pass_rate` (property → `float`) | overall |
| `report.by_category` | `RunReport.by_category: List[CategoryBreakdown]` | breakdowns |
| `report.by_difficulty` | `RunReport.by_difficulty: List[DifficultyBreakdown]` | breakdowns |
| `report.failure_breakdown` | `RunReport.failure_breakdown: FailureBreakdown` | breakdowns |
| `report.results` | `RunReport.results: List[EvaluationResult]` | per-case |

### 7.2 MetricAggregate → MetricDelta mapping

| Comparator reads | Source field (verified) | Maps to MetricDelta |
|---|---|---|
| `agg.mean` | `MetricAggregate.mean: float` | `mean_a` / `mean_b` |
| `agg.stddev` | `MetricAggregate.stddev: float` | `stddev_a` / `stddev_b` |
| `agg.pass_rate` | `MetricAggregate.pass_rate: float` | `pass_rate_a` / `pass_rate_b` |
| `agg.cases_scored` | `MetricAggregate.cases_scored: int` | `cases_scored_a` / `cases_scored_b` |

### 7.3 EvaluationResult → CaseDelta mapping

| Comparator reads | Source field (verified) | Maps to CaseDelta |
|---|---|---|
| `result.case_id` | `EvaluationResult.case_id: str` | `case_id` |
| `result.quality_score` | `EvaluationResult.quality_score` (property → `Optional[float]`) | `quality_score_a` / `quality_score_b` |
| `result.diagnostic_ok` | `EvaluationResult.diagnostic_ok` (property → `Optional[bool]`) | `diagnostic_ok_a` / `diagnostic_ok_b` |
| `result.passed` | `EvaluationResult.passed: Optional[bool]` | `passed_a` / `passed_b` |
| `result.quality_scores` | `EvaluationResult.quality_scores: Dict[str, MetricScore]` | per_metric_deltas |
| `result.diagnostic_scores` | `EvaluationResult.diagnostic_scores: Dict[str, MetricScore]` | per_metric_deltas |
| `result.metadata` | `EvaluationResult.metadata: Dict[str, Any]` | `category`, `difficulty` |

### 7.4 MetricScore → per-metric delta mapping

| Comparator reads | Source field (verified) | Used for |
|---|---|---|
| `ms.score` | `MetricScore.score: float` | per-metric score delta |

Note: `MetricScore` also has `category: str = "quality"` (line 70 of `metrics/base.py`), but the comparator does not use it — metric category is determined by which aggregate dict the metric lives in (`quality_aggregates` vs `diagnostic_aggregates`).

### 7.5 CategoryBreakdown → CategoryDelta mapping

| Comparator reads | Source field (verified) | Maps to CategoryDelta |
|---|---|---|
| `cb.category` | `CategoryBreakdown.category: str` | `category` |
| `cb.count` | `CategoryBreakdown.count: int` | `count_a` / `count_b` |
| `cb.pass_rate` | `CategoryBreakdown.pass_rate: float` | `pass_rate_a` / `pass_rate_b` |
| `cb.quality_mean` | `CategoryBreakdown.quality_mean: float` | `quality_mean_a` / `quality_mean_b` |
| `cb.diagnostic_pass_rate` | `CategoryBreakdown.diagnostic_pass_rate: float` | `diagnostic_pass_rate_a` / `diagnostic_pass_rate_b` |

### 7.6 DifficultyBreakdown → DifficultyDelta mapping

| Comparator reads | Source field (verified) | Maps to DifficultyDelta |
|---|---|---|
| `db.difficulty` | `DifficultyBreakdown.difficulty: str` | `difficulty` |
| `db.count` | `DifficultyBreakdown.count: int` | `count_a` / `count_b` |
| `db.pass_rate` | `DifficultyBreakdown.pass_rate: float` | `pass_rate_a` / `pass_rate_b` |
| `db.quality_mean` | `DifficultyBreakdown.quality_mean: float` | `quality_mean_a` / `quality_mean_b` |

Note: `DifficultyBreakdown` has no `diagnostic_pass_rate` field. `DifficultyDelta` has no `diagnostic_pass_rate` field either — this is consistent. The Difficulty models are intentionally narrower than Category models.

### 7.7 FailureBreakdown → FailureBreakdownDelta mapping

| Comparator reads | Source field (verified) | Maps to FailureBreakdownDelta |
|---|---|---|
| `fb.quality_below_threshold` | `FailureBreakdown.quality_below_threshold: int` | `quality_below_threshold_a` / `_b` / `_delta` |
| `fb.metric_failures` | `FailureBreakdown.metric_failures: Dict[str, int]` | `metric_failures_delta` |
| `fb.diagnostic_misaligned` | `FailureBreakdown.diagnostic_misaligned: int` | `diagnostic_misaligned_a` / `_b` / `_delta` |
| `fb.api_error` | `FailureBreakdown.api_error: int` | `api_error_a` / `_b` / `_delta` |

---

## 8. Category Aggregation Rules

1. Categories are matched by name (case-sensitive).
2. A category present in only one report gets zero values on the missing side.
3. `common_count = min(count_a, count_b)` — an approximation since we don't have the per-case category mapping in the aggregate structures.
4. `direction` is derived from `quality_mean_delta`:
   - `|quality_mean_delta| < delta_tolerance` → `UNCHANGED`
   - Positive → `IMPROVED`
   - Negative → `REGRESSED`
5. When a category is only in one report: `direction = NOT_COMPARABLE`.

---

## 8. Difficulty Aggregation Rules

Identical pattern to Category Aggregation, applied to `DifficultyBreakdown` → `DifficultyDelta`.

Difficulty levels are matched by their string value: `"Easy"`, `"Medium"`, `"Hard"`, `"Expert"`.

---

## 9. Failure Breakdown Comparison Rules

### 9.1 quality_below_threshold

```
delta = report_b.failure_breakdown.quality_below_threshold
      - report_a.failure_breakdown.quality_below_threshold
```

Positive delta = more cases below threshold in current run (regression).

### 9.2 metric_failures_delta

For each metric name in the union of both `metric_failures` dicts:
```
delta = b_count - a_count
```
Missing metric on either side defaults to 0.

### 9.3 diagnostic_misaligned

```
delta = report_b.failure_breakdown.diagnostic_misaligned
      - report_a.failure_breakdown.diagnostic_misaligned
```

### 9.4 api_error

```
delta = report_b.failure_breakdown.api_error
      - report_a.failure_breakdown.api_error
```

---

## 10. Edge Cases — Complete Inventory

| # | Edge Case | Behavior |
|---|---|---|
| 1 | **Missing metrics** (only in one report) | Listed in `excluded_metrics`; no `MetricDelta` created. |
| 2 | **Empty reports** (0 results in both) | All deltas zero/empty. `VersionDiff` is valid (no crash). `overall_pass_rate` returns 0.0 per the RunReport property. |
| 3 | **Incompatible reports** (`REJECTED`) | Short-circuit: identity populated, all deltas empty, `compatibility_warnings` carried forward. |
| 4 | **Missing case IDs** (case in one report only) | `CaseDelta` with `NOT_COMPARABLE` direction, missing side scores = `None`. |
| 5 | **Division by zero** (`baseline == 0.0`) | `_compute_relative_delta` returns `None`. Not used in MVP delta fields (all use absolute deltas). |
| 6 | **Zero baseline values** (`mean_a == 0.0`) | `mean_delta` is computed normally (B - 0.0). Direction classification works normally. |
| 7 | **None quality scores** (errored case) | `quality_score_a/b = None`, `quality_delta = None`, `direction` determined by pass-status change or defaults to `UNCHANGED`. |
| 8 | **None diagnostic_ok** (no diagnostic scores) | `diagnostic_ok_a/b = None`. Passed through to `CaseDelta` as-is. |
| 9 | **None passed** (unscored case) | `passed_a/b = None`. Direction defaults to quality-delta-based or `UNCHANGED`. |
| 10 | **Category only in one report** | Missing side gets all zeros; `direction = NOT_COMPARABLE`. |
| 11 | **Difficulty only in one report** | Same as category. |
| 12 | **Empty metric_failures dict** | `metric_failures_delta` is an empty dict. |
| 13 | **No common metrics** (but compatibility passed) | `metric_deltas = []`. All scope lists empty. |
| 14 | **No common cases** (but compatibility passed) | `case_deltas` contains only `NOT_COMPARABLE` entries (only-in-A + only-in-B). |
| 15 | **include_cases=False** | `case_deltas = []`. All other sections computed normally. |
| 16 | **max_case_deltas limit exceeded** | Notable cases sorted first; remainder truncated. |
| 17 | **compatibility_result=None** | Comparator assumes comparable; computes mode/scope inline; no warnings. |
| 18 | **Both reports have benchmark_name=None** | `comparison_mode = UNVERSIONED`. Identity fields populated with None values. |
| 19 | **Single-result report** (1 case each) | Works normally — same logic as N cases. |
| 20 | **Duplicate case_id in results** | Comparator uses first match (dict lookup by case_id). Logs a warning at DEBUG level. |

---

## 11. Architecture Boundary Analysis

### Allowed imports (from `comparator.py`)

```python
from __future__ import annotations

import logging
from typing import Any

from evaluation.regression.models import (
    CaseDelta,
    CategoryDelta,
    ComparisonMode,
    CompatibilityResult,
    CompatibilityStatus,
    DeltaDirection,
    DifficultyDelta,
    FailureBreakdownDelta,
    MetricDelta,
    VersionDiff,
)
from evaluation.runner.models import (
    CategoryBreakdown,
    DifficultyBreakdown,
    EvaluationResult,
    FailureBreakdown,
    MetricAggregate,
    RunReport,
)
```

### Forbidden imports

| Module | Reason |
|---|---|
| `evaluation.benchmark.*` | Layer boundary: regression must not depend on benchmark. |
| `evaluation.metrics.*` | Layer boundary: metrics are consumed via runner aggregates only. |
| `evaluation.calibration.*` | Layer boundary: calibration is a separate concern. |
| `evaluation.regression.config` | Comparator takes parameters directly; `RegressionConfig` is a pipeline concern. |
| `evaluation.regression.compatibility` | The comparator consumes `CompatibilityResult` (a model), not the validator. Validation is the caller's responsibility. |
| `evaluation.runner.pipeline` / `executor` / `loader` | Layer boundary: runner internals. |

### Dependency graph position

```
regression/models.py  (leaf — stdlib only)
        ▲
        │
regression/comparator.py  ─── imports models + runner/models.py
        ▲
        │
regression/pipeline.py  ─── wires config → comparator
```

The comparator sits one level above `models.py` and one level below the pipeline. It has no knowledge of analysis, reporting, or configuration.

---

## 12. Test Plan

File: `backend/tests/test_regression/test_comparator.py`

### 12.1 Test fixtures / helpers

```python
def _make_report(
    *,
    run_id: str = "run-a",
    timestamp: str = "2025-01-01T00:00:00",
    benchmark_name: str | None = "test_bench",
    benchmark_version: str | None = "1.0.0",
    schema_version: str = "1.0",
    quality_aggregates: dict | None = None,
    diagnostic_aggregates: dict | None = None,
    quality_combined_mean: float = 0.8,
    quality_combined_stddev: float = 0.1,
    by_category: list[CategoryBreakdown] | None = None,
    by_difficulty: list[DifficultyBreakdown] | None = None,
    failure_breakdown: FailureBreakdown | None = None,
    results: list[EvaluationResult] | None = None,
    cases_total: int = 0,
    cases_run: int = 0,
    cases_errored: int = 0,
    cases_passed: int = 0,
    cases_failed: int = 0,
    metadata: dict | None = None,
) -> RunReport:
    ...

def _make_result(
    *,
    case_id: str,
    quality_scores: dict | None = None,
    diagnostic_scores: dict | None = None,
    passed: bool | None = None,
    execution_status: str = "ok",
    metadata: dict | None = None,
) -> EvaluationResult:
    ...

def _make_compatibility_result(
    *,
    status=CompatibilityStatus.COMPARABLE,
    common_quality_metrics=None,
    common_diagnostic_metrics=None,
    excluded_quality_metrics=None,
    excluded_diagnostic_metrics=None,
    common_case_ids=None,
    case_count_a=0,
    case_count_b=0,
    common_case_count=0,
    comparison_mode=ComparisonMode.SAME_VERSION,
    report_a_run_id="run-a",
    report_b_run_id="run-b",
    issues=None,
) -> CompatibilityResult:
    ...
```

### 12.2 Test cases

| Test ID | Test Name | What It Verifies |
|---|---|---|
| **Identity** |||
| T-01 | `test_identity_fields_populated` | run_ids, timestamps, benchmark info correctly set |
| T-02 | `test_comparison_mode_from_compatibility_result` | mode carried from CompatibilityResult |
| T-03 | `test_comparison_mode_inferred_when_result_none` | mode correctly inferred when no comp_result |
| T-04 | `test_unversioned_reports` | both benchmark_name=None → UNVERSIONED |
| **Scope** |||
| T-05 | `test_common_case_ids` | intersection computed correctly |
| T-06 | `test_cases_only_in_a` | cases present only in baseline |
| T-07 | `test_cases_only_in_b` | cases present only in current |
| T-08 | `test_common_quality_metrics` | intersection of quality metric names |
| T-09 | `test_common_diagnostic_metrics` | intersection of diagnostic metric names |
| T-10 | `test_excluded_metrics` | union of non-overlapping quality + diagnostic |
| **Overall Quality** |||
| T-11 | `test_overall_quality_deltas` | combined mean, stddev, pass_rate deltas |
| T-12 | `test_overall_pass_rate_zero_when_no_cases` | pass_rate 0.0 when cases_run=0 |
| **Metric Deltas** |||
| T-13 | `test_metric_delta_improved` | positive mean_delta → IMPROVED |
| T-14 | `test_metric_delta_regressed` | negative mean_delta → REGRESSED |
| T-15 | `test_metric_delta_unchanged_within_tolerance` | small delta → UNCHANGED |
| T-16 | `test_metric_delta_category_quality` | quality metrics get category="quality" |
| T-17 | `test_metric_delta_category_diagnostic` | diagnostic metrics get category="diagnostic" |
| T-18 | `test_metric_delta_all_fields` | every MetricDelta field populated correctly |
| T-19 | `test_no_metric_deltas_when_no_common_metrics` | empty list when no overlap |
| **Case Deltas — Common** |||
| T-20 | `test_case_delta_newly_failed` | passed T→F → REGRESSED, notable=True |
| T-21 | `test_case_delta_recovered` | passed F→T → IMPROVED, notable=True |
| T-22 | `test_case_delta_unchanged` | same pass status + small quality delta → UNCHANGED |
| T-23 | `test_case_delta_quality_regression` | same pass, quality drop > tolerance → REGRESSED |
| T-24 | `test_case_delta_quality_improvement` | same pass, quality gain > tolerance → IMPROVED |
| T-25 | `test_case_delta_per_metric_deltas` | per_metric_deltas dict populated correctly |
| T-26 | `test_case_delta_category_difficulty_from_metadata` | category/difficulty extracted from result metadata |
| **Case Deltas — Asymmetric** |||
| T-27 | `test_case_delta_only_in_a` | NOT_COMPARABLE, notable=True, b scores None |
| T-28 | `test_case_delta_only_in_b` | NOT_COMPARABLE, notable=True, a scores None |
| **Case Deltas — Flags** |||
| T-29 | `test_include_cases_false` | empty case_deltas when include_cases=False |
| T-30 | `test_max_case_deltas_truncation` | list truncated, notable cases first |
| T-31 | `test_max_case_deltas_none_no_truncation` | None means no cap |
| **Case Deltas — Edge Cases** |||
| T-32 | `test_case_delta_errored_case_none_scores` | errored case → quality_score=None, delta=None |
| T-33 | `test_case_delta_none_passed` | passed=None → direction from quality delta |
| T-34 | `test_case_delta_missing_per_metric_on_one_side` | metric only scored in one result → omitted from per_metric_deltas |
| **Category Deltas** |||
| T-35 | `test_category_deltas_all_fields` | every CategoryDelta field populated |
| T-36 | `test_category_delta_direction_from_quality_mean` | direction derived from quality_mean_delta |
| T-37 | `test_category_only_in_one_report` | NOT_COMPARABLE, missing side zeros |
| T-38 | `test_category_common_count_is_min` | common_count = min(count_a, count_b) |
| T-39 | `test_category_deltas_empty_when_no_categories` | empty list for empty by_category |
| **Difficulty Deltas** |||
| T-40 | `test_difficulty_deltas_all_fields` | every DifficultyDelta field populated |
| T-41 | `test_difficulty_delta_direction` | direction from quality_mean_delta |
| T-42 | `test_difficulty_only_in_one_report` | NOT_COMPARABLE, missing side zeros |
| T-43 | `test_difficulty_all_four_levels` | Easy/Medium/Hard/Expert all handled |
| **Failure Breakdown Delta** |||
| T-44 | `test_failure_breakdown_all_fields` | every FailureBreakdownDelta field |
| T-45 | `test_failure_breakdown_metric_failures_merge` | union of metric names; missing=0 |
| T-46 | `test_failure_breakdown_deltas_correct_sign` | B-A, positive = increase in failures |
| T-47 | `test_failure_breakdown_empty_metric_failures` | empty dict handled |
| **Rejected Compatibility** |||
| T-48 | `test_rejected_compatibility_short_circuit` | REJECTED → identity only, empty deltas |
| T-49 | `test_rejected_compatibility_warnings_carried` | warnings from comp_result carried forward |
| **Warnings** |||
| T-50 | `test_warnings_extracted_from_comp_result` | non-HARD_FAILURE messages → compatibility_warnings |
| T-51 | `test_warnings_empty_when_no_comp_result` | None comp_result → empty warnings |
| **Integration / Smoke** |||
| T-52 | `test_full_comparison_produces_valid_versiondiff` | end-to-end: two realistic reports → complete VersionDiff |
| T-53 | `test_empty_reports` | 0 results in both → valid, non-crashing VersionDiff |
| T-54 | `test_single_result_each` | 1 result each → correct single CaseDelta |
| T-55 | `test_no_common_cases_no_common_metrics` | degenerate but valid comparison |
| T-56 | `test_compare_runs_default_parameters` | compare_runs works with only the two required args |

### 12.3 Total: 56 tests

---

## 13. Summary of Design Decisions

1. **Stateless function**: `compare_runs` is a plain function, not a class. There is no mutable state to manage. This matches the existing pattern of `VersionDiff` being constructed in one pass.

2. **CompatibilityResult is optional but authoritative**: When provided and REJECTED, the comparator short-circuits. When not provided, the comparator assumes comparability. This keeps the comparator usable in both pipeline and ad-hoc contexts.

3. **Parameters, not config**: The comparator takes `delta_tolerance`, `include_cases`, and `max_case_deltas` as keyword arguments rather than importing `RegressionConfig`. The pipeline layer maps config fields to these parameters. This keeps the comparator free of config dependency.

4. **Category/difficulty from metadata**: Per-case category and difficulty are extracted from `EvaluationResult.metadata`. This is the only bridge between per-case results and the aggregate breakdowns without modifying runner models.

5. **Absolute deltas only in MVP**: The delta models use absolute deltas (`B - A`). Relative deltas are available via `_compute_relative_delta` for future use but are not stored in any model field.

6. **No new public models**: All output types (`VersionDiff`, `MetricDelta`, `CaseDelta`, `CategoryDelta`, `DifficultyDelta`, `FailureBreakdownDelta`) already exist in `regression/models.py`. No new dataclasses or enums are created.

7. **No side effects**: The comparator is pure: it reads from its inputs and returns a new `VersionDiff`. It does not mutate inputs, write to disk, or log above DEBUG level.
