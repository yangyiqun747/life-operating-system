# DM-4 Finding Extraction Plan — Analyzer

**Status:** Design Document (not implementation)
**Author:** Design Authority
**Target:** `backend/evaluation/regression/analyzer.py`

---

## 1. DM-4's Responsibility in the Regression Pipeline

DM-4 is the **analyzer**. It consumes the raw `VersionDiff` produced by DM-3 (comparator) and the threshold configuration from `RegressionConfig`, then produces a sorted list of `RegressionFinding` objects.

This is the stage where **"what changed" becomes "what matters."**

The analyzer does NOT:
- Produce `RegressionSummary` (that is DM-5, the reporter — it aggregates findings + diff into summary counts)
- Produce `RegressionReport` (DM-5)
- Write files (DM-5)
- Import or invoke the comparator, compatibility validator, or pipeline

The analyzer IS:
- A pure function: same inputs → same outputs
- Stateless: no mutable state, no caching, no side effects
- Read-only: consumes `VersionDiff` and `RegressionConfig`, never modifies them
- Configurable: thresholds come from `RegressionConfig`, not hardcoded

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
| `backend/evaluation/regression/analyzer.py` | **CREATE** |
| `backend/tests/test_regression/test_analyzer.py` | **CREATE** |

No existing files are modified.

---

## 3. Public API

### `analyze_diff`

```python
from evaluation.regression.models import RegressionFinding, VersionDiff
from evaluation.regression.config import RegressionConfig


def analyze_diff(
    diff: VersionDiff,
    config: RegressionConfig,
) -> list[RegressionFinding]:
    """Interpret a VersionDiff and produce actionable findings.

    Applies configurable severity thresholds from ``config`` to
    classify each meaningful delta as CRITICAL, WARNING, or INFO.
    Returns findings sorted by severity (CRITICAL first, then
    WARNING, then INFO).

    Args:
        diff: The complete pairwise comparison from ``compare_runs``.
        config: Threshold configuration controlling severity
            classification.

    Returns:
        List of RegressionFinding objects sorted by severity
        (CRITICAL → WARNING → INFO). Empty list when no deltas
        cross any threshold.

    Finding categories produced (in call order):
        1. "metric"          — per-metric mean score deltas
        2. "pass_rate"       — overall pass rate change
        3. "case"            — per-case pass/quality changes
        4. "category"        — per-category aggregate changes
        5. "difficulty"      — per-difficulty aggregate changes
        6. "failure_breakdown" — failure distribution changes
    """
```

### Design rationale

- `analyze_diff` takes `diff` and `config` as the only two arguments. This mirrors DM-3's `compare_runs(report_a, report_b, ...)` simplicity.
- The analyzer does NOT accept `CompatibilityResult`. By the time the analyzer runs, the pipeline has already confirmed compatibility (REJECTED is short-circuited before the comparator). The analyzer trusts that the `VersionDiff` it receives is valid.
- The analyzer does NOT import `RunReport` or any runner model. It works exclusively with delta models — this preserves the layer boundary established in DM-3 §11.
- Finding IDs are assigned sequentially (F-001, F-002, ...) within a single `analyze_diff` call using a local counter. No global state.

---

## 4. Internal Helper Functions

All helpers are module-private (leading underscore). Listed in call order within `analyze_diff`:

### 4.1 `_analyze_metric_regressions`

```python
def _analyze_metric_regressions(
    diff: VersionDiff,
    config: RegressionConfig,
    counter: list[int],
) -> list[RegressionFinding]:
```

**Logic — for each `MetricDelta` in `diff.metric_deltas`:**

1. Determine the applicable warning threshold:
   - `threshold = config.per_metric_thresholds.get(md.metric_name, config.quality_regression_threshold)`
   - `critical = config.quality_critical_threshold` (per-metric overrides apply to warning only)
2. Skip if `md.direction == DeltaDirection.UNCHANGED` or `NOT_COMPARABLE`.
3. If `md.direction == REGRESSED`:
   - `abs(md.mean_delta) >= critical` → `CRITICAL`
   - `abs(md.mean_delta) >= threshold` → `WARNING`
   - Otherwise → skip (below warning threshold)
4. If `md.direction == IMPROVED`:
   - `abs(md.mean_delta) >= threshold` → `INFO`
   - Otherwise → skip
5. `category` = `"metric"`
6. `evidence` dict:
   ```python
   {
       "metric_name": md.metric_name,
       "metric_category": md.category,  # "quality" | "diagnostic"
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
7. `related_case_ids`: empty list (aggregate metric finding).

**Title templates:**
- REGRESSED + CRITICAL: `"{metric_name} critically regressed by {abs_delta:.2f} ({mean_a:.2f} → {mean_b:.2f})"`
- REGRESSED + WARNING: `"{metric_name} regressed by {abs_delta:.2f} ({mean_a:.2f} → {mean_b:.2f})"`
- IMPROVED + INFO: `"{metric_name} improved by {abs_delta:.2f} ({mean_a:.2f} → {mean_b:.2f})"`

**Description template:**
- Quality metric: `"Quality metric '{metric_name}' ..."`
- Diagnostic metric: `"Diagnostic metric '{metric_name}' ..."`
- Both include pass-rate context when pass_rate changed.

---

### 4.2 `_analyze_pass_rate_regression`

```python
def _analyze_pass_rate_regression(
    diff: VersionDiff,
    config: RegressionConfig,
    counter: list[int],
) -> list[RegressionFinding]:
```

**Logic:**

1. `pass_rate_delta = diff.overall_pass_rate_delta` (B - A; positive = improvement)
2. If `pass_rate_delta` is negative (pass rate dropped):
   - `abs(pass_rate_delta) >= config.pass_rate_critical_threshold` → `CRITICAL`
   - `abs(pass_rate_delta) >= config.pass_rate_warning_threshold` → `WARNING`
   - Otherwise → skip
3. If `pass_rate_delta` is positive (pass rate improved):
   - `pass_rate_delta >= config.pass_rate_warning_threshold` → `INFO`
   - Otherwise → skip
4. `category` = `"pass_rate"`
5. `direction` = `IMPROVED` if positive, `REGRESSED` if negative
6. `evidence`:
   ```python
   {
       "overall_pass_rate_a": diff.overall_pass_rate_a,
       "overall_pass_rate_b": diff.overall_pass_rate_b,
       "overall_pass_rate_delta": diff.overall_pass_rate_delta,
       "warning_threshold": config.pass_rate_warning_threshold,
       "critical_threshold": config.pass_rate_critical_threshold,
   }
   ```
7. `related_case_ids`: empty list.

**Title templates:**
- CRITICAL: `"Overall pass rate critically dropped by {abs_delta:.0%} ({rate_a:.0%} → {rate_b:.0%})"`
- WARNING: `"Overall pass rate dropped by {abs_delta:.0%} ({rate_a:.0%} → {rate_b:.0%})"`
- INFO: `"Overall pass rate improved by {delta:.0%} ({rate_a:.0%} → {rate_b:.0%})"`

At most **one** pass-rate finding is produced per `analyze_diff` call.

---

### 4.3 `_analyze_case_regressions`

```python
def _analyze_case_regressions(
    diff: VersionDiff,
    config: RegressionConfig,
    counter: list[int],
) -> list[RegressionFinding]:
```

**Logic — for each `CaseDelta` in `diff.case_deltas`:**

1. Skip if `cd.notable` is `False` (quick filter — cases unchanged within tolerance).
2. Classify by pass-status change and difficulty:

| Condition | Direction | Severity | Category |
|---|---|---|---|
| `passed_a=True, passed_b=False`, difficulty `"Hard"` or `"Expert"` | `REGRESSED` | `CRITICAL` | `"case"` |
| `passed_a=True, passed_b=False`, difficulty `"Easy"` or `"Medium"` or `""` | `REGRESSED` | `WARNING` | `"case"` |
| `passed_a=False, passed_b=True` (any difficulty) | `IMPROVED` | `INFO` | `"case"` |
| `passed_a=False, passed_b=False` (persistent failure) | `UNCHANGED` | `INFO` | `"case"` |
| `passed_a=None` or `passed_b=None` (but notable due to quality delta) | from quality delta sign | `WARNING` | `"case"` |
| Case only-in-A or only-in-B (`NOT_COMPARABLE`) | `NOT_COMPARABLE` | `INFO` | `"case"` |

3. **Persistent failure detection:** When `passed_a is False and passed_b is False`, produce an INFO finding:
   - Title: `"Persistent failure: {case_id} ({difficulty}) — failed in both runs"`
   - `direction = UNCHANGED`
   - `evidence` includes both quality scores and per-metric deltas.

4. **Unscored → scored transitions** (`passed_a=None, passed_b` is not None, or vice versa):
   - These cases are notable because pass status appeared or disappeared
   - Severity: `WARNING` (worth investigating)
   - Direction: if went from None→passed → `IMPROVED`; None→failed → `REGRESSED`; passed→None → `REGRESSED`; failed→None → `IMPROVED`

5. **Evidence dict** (all case findings):
   ```python
   {
       "case_id": cd.case_id,
       "category": cd.category,
       "difficulty": cd.difficulty,
       "quality_score_a": cd.quality_score_a,
       "quality_score_b": cd.quality_score_b,
       "quality_delta": cd.quality_delta,
       "diagnostic_ok_a": cd.diagnostic_ok_a,
       "diagnostic_ok_b": cd.diagnostic_ok_b,
       "passed_a": cd.passed_a,
       "passed_b": cd.passed_b,
       "per_metric_deltas": cd.per_metric_deltas,
   }
   ```
6. `related_case_ids`: `[cd.case_id]`.

**Title templates:**
- REGRESSED: `"Case {case_id} ({difficulty}) regressed from pass to fail"`
- IMPROVED: `"Case {case_id} ({difficulty}) improved from fail to pass"`
- Persistent: `"Persistent failure: {case_id} ({difficulty}) — failed in both runs"`
- Only-in-A: `"Case {case_id} ({difficulty}) removed — present only in baseline"`
- Only-in-B: `"Case {case_id} ({difficulty}) added — present only in current"`

**Truncation:**

- If case findings count exceeds `config.max_case_findings`:
  1. Sort case findings: CRITICAL first, then WARNING, then INFO. Within each severity, by `abs(quality_delta)` descending (None → 0).
  2. Truncate to `config.max_case_findings`.
  3. If truncation occurred, append a summary finding:
     - Severity: `INFO`
     - Title: `"{truncated_count} additional case-level changes not shown (limit: {max_case_findings})"`
     - `category = "case"`
     - `direction = UNCHANGED`

---

### 4.4 `_analyze_category_regressions`

```python
def _analyze_category_regressions(
    diff: VersionDiff,
    config: RegressionConfig,
    counter: list[int],
) -> list[RegressionFinding]:
```

**Logic — for each `CategoryDelta` in `diff.category_deltas`:**

1. Skip if `cd.direction == DeltaDirection.NOT_COMPARABLE` or `UNCHANGED`.
2. `quality_drop = -(cd.quality_mean_delta)` (positive when quality decreased).
3. `pass_rate_drop = -(cd.pass_rate_delta)`.
4. If `cd.direction == REGRESSED`:
   - `quality_drop >= config.quality_regression_threshold` or `pass_rate_drop >= config.pass_rate_warning_threshold` → `WARNING`
5. If `cd.direction == IMPROVED`:
   - `abs(cd.quality_mean_delta) >= config.quality_regression_threshold` → `INFO`
6. Otherwise → skip.
7. `category` = `"category"`
8. `evidence`:
   ```python
   {
       "category": cd.category,
       "count_a": cd.count_a,
       "count_b": cd.count_b,
       "common_count": cd.common_count,
       "quality_mean_a": cd.quality_mean_a,
       "quality_mean_b": cd.quality_mean_b,
       "quality_mean_delta": cd.quality_mean_delta,
       "pass_rate_a": cd.pass_rate_a,
       "pass_rate_b": cd.pass_rate_b,
       "pass_rate_delta": cd.pass_rate_delta,
       "diagnostic_pass_rate_a": cd.diagnostic_pass_rate_a,
       "diagnostic_pass_rate_b": cd.diagnostic_pass_rate_b,
       "diagnostic_pass_rate_delta": cd.diagnostic_pass_rate_delta,
       "quality_threshold": config.quality_regression_threshold,
       "pass_rate_threshold": config.pass_rate_warning_threshold,
   }
   ```
9. `related_case_ids`: empty list.

**Title templates:**
- WARNING: `"Category '{category}' quality dropped by {abs_delta:.2f} ({mean_a:.2f} → {mean_b:.2f})"`
- WARNING (pass rate): `"Category '{category}' pass rate dropped by {abs_delta:.0%} ({rate_a:.0%} → {rate_b:.0%})"`
- INFO: `"Category '{category}' quality improved by {delta:.2f} ({mean_a:.2f} → {mean_b:.2f})"`

---

### 4.5 `_analyze_difficulty_regressions`

```python
def _analyze_difficulty_regressions(
    diff: VersionDiff,
    config: RegressionConfig,
    counter: list[int],
) -> list[RegressionFinding]:
```

**Logic — for each `DifficultyDelta` in `diff.difficulty_deltas`:**

1. Skip if `dd.direction == DeltaDirection.NOT_COMPARABLE` or `UNCHANGED`.
2. `quality_drop = -(dd.quality_mean_delta)`.
3. `pass_rate_drop = -(dd.pass_rate_delta)`.
4. Determine if this difficulty tier is "hard" (`"Hard"` or `"Expert"`) or "easy" (`"Easy"` or `"Medium"`).

**Severity by difficulty tier:**

| Difficulty | Condition | Severity | Direction |
|---|---|---|---|
| Hard / Expert | `quality_drop >= config.quality_regression_threshold` | `CRITICAL` | `REGRESSED` |
| Hard / Expert | `quality_drop >= config.quality_regression_threshold * 0.5` | `WARNING` | `REGRESSED` |
| Hard / Expert | `pass_rate_drop >= config.pass_rate_critical_threshold` | `CRITICAL` | `REGRESSED` |
| Hard / Expert | `pass_rate_drop >= config.pass_rate_warning_threshold` | `WARNING` | `REGRESSED` |
| Hard / Expert | `dd.direction == IMPROVED` (quality gain >= threshold) | `INFO` | `IMPROVED` |
| Easy / Medium | `quality_drop >= config.quality_regression_threshold` | `WARNING` | `REGRESSED` |
| Easy / Medium | `pass_rate_drop >= config.pass_rate_warning_threshold` | `WARNING` | `REGRESSED` |
| Easy / Medium | `dd.direction == IMPROVED` (quality gain >= threshold) | `INFO` | `IMPROVED` |

5. Hard/Expert tiers get a **50%-threshold sensitivity boost**: regressions at half the normal threshold trigger `WARNING`. This reflects that regressions on hard cases are more concerning than on easy cases.

6. When both quality and pass rate trigger → produce **one combined finding** mentioning both in title and description. Don't produce two separate findings for the same difficulty tier.

7. `category` = `"difficulty"`
8. `evidence` includes all `DifficultyDelta` fields.
9. `related_case_ids`: empty list.

**Title templates:**
- CRITICAL: `"Hard cases critically regressed — quality dropped by {abs_delta:.2f} ({mean_a:.2f} → {mean_b:.2f})"`
- WARNING: `"{difficulty} cases regressed — quality dropped by {abs_delta:.2f} ({mean_a:.2f} → {mean_b:.2f})"`
- INFO: `"{difficulty} cases improved — quality gained {delta:.2f} ({mean_a:.2f} → {mean_b:.2f})"`
- Combined (quality + pass rate): `"{difficulty} cases regressed — quality -{q_delta:.2f}, pass rate -{p_delta:.0%}"`

---

### 4.6 `_analyze_failure_breakdown`

```python
def _analyze_failure_breakdown(
    diff: VersionDiff,
    _config: RegressionConfig,
    counter: list[int],
) -> list[RegressionFinding]:
```

**Logic:**

Evaluates `diff.failure_breakdown_delta` (a `FailureBreakdownDelta`). Produces findings for **increases** only (decreases are improvements and not flagged). `_config` is accepted for signature consistency but thresholds are fixed for failure-breakdown findings (infrastructure issues don't use quality score thresholds).

| Field | Condition | Severity | Direction | Category |
|---|---|---|---|---|
| `api_error_delta` | `> 0` | `CRITICAL` | `REGRESSED` | `"failure_breakdown"` |
| `diagnostic_misaligned_delta` | `>= 5` | `WARNING` | `REGRESSED` | `"failure_breakdown"` |
| `quality_below_threshold_delta` | `> 0` | `WARNING` | `REGRESSED` | `"failure_breakdown"` |
| `metric_failures_delta[name]` | `> 0` (per metric) | `WARNING` | `REGRESSED` | `"failure_breakdown"` |

For `metric_failures_delta`: one finding per metric with positive delta.

**Evidence dict** (varies by failure type):

API error:
```python
{
    "failure_type": "api_error",
    "count_a": fbd.api_error_a,
    "count_b": fbd.api_error_b,
    "delta": fbd.api_error_delta,
}
```

Diagnostic misalignment:
```python
{
    "failure_type": "diagnostic_misaligned",
    "count_a": fbd.diagnostic_misaligned_a,
    "count_b": fbd.diagnostic_misaligned_b,
    "delta": fbd.diagnostic_misaligned_delta,
}
```

Quality below threshold:
```python
{
    "failure_type": "quality_below_threshold",
    "count_a": fbd.quality_below_threshold_a,
    "count_b": fbd.quality_below_threshold_b,
    "delta": fbd.quality_below_threshold_delta,
}
```

Per-metric failure:
```python
{
    "failure_type": "metric_failure",
    "metric_name": name,
    "count_a": fbd.metric_failures_delta.get(name, 0) ... ,  # NOTE: FailureBreakdownDelta stores only the delta. 
                                                               # Raw counts are not available.
    "delta": delta,
}
```

**IMPORTANT DESIGN NOTE — metric_failures evidence limitation:** `FailureBreakdownDelta` stores only `metric_failures_delta: Dict[str, int]` (the B - A deltas), not the raw A and B counts. Therefore, per-metric failure findings CANNOT include `count_a` and `count_b` in evidence — only the delta is available. This is a known limitation of the delta model design. The title and description convey the delta magnitude; the absolute counts are not recoverable without the original `RunReport` objects (which the analyzer does not import).

**Title templates:**
- API error: `"API errors increased by {delta} ({count_a} → {count_b})"`
- Diagnostic misalignment: `"Diagnostic misalignment increased by {delta} ({count_a} → {count_b})"`
- Quality below threshold: `"Cases below quality threshold increased by {delta} ({count_a} → {count_b})"`
- Per-metric failure: `"Metric '{name}' failures increased by {delta}"` (no absolute counts in title for metric failures due to model limitation)

**`related_case_ids`**: empty list for all failure breakdown findings.

---

### 4.7 `_make_finding`

```python
def _make_finding(
    counter: list[int],
    *,
    severity: FindingSeverity,
    direction: DeltaDirection,
    category: str,
    title: str,
    description: str,
    evidence: dict[str, Any],
    related_case_ids: list[str] | None = None,
) -> RegressionFinding:
```

Factory function. Increments `counter[0]` and assigns `finding_id = f"F-{counter[0]:03d}"`.

`counter` is passed as a single-element `list[int]` so all helpers can mutate it (Python int is immutable, list is mutable).

If `related_case_ids` is `None`, defaults to empty list.

---

### 4.8 `_sort_findings`

```python
def _sort_findings(
    findings: list[RegressionFinding],
) -> list[RegressionFinding]:
```

Sort key: `(severity_rank, category_rank, finding_id)` where:

- `severity_rank`: `CRITICAL = 0`, `WARNING = 1`, `INFO = 2`
- `category_rank`: `"failure_breakdown" = 0`, `"pass_rate" = 1`, `"metric" = 2`, `"difficulty" = 3`, `"category" = 4`, `"case" = 5`

This groups related findings together within each severity band. Failure-breakdown findings appear first (infrastructure issues are most actionable), then pass rate (overall health), then per-metric, then per-difficulty, then per-category, then per-case (most granular last).

---

### 4.9 `_severity_rank` and `_category_rank` (pure lookup helpers)

```python
def _severity_rank(severity: FindingSeverity) -> int:
    """CRITICAL=0, WARNING=1, INFO=2."""

def _category_rank(category: str) -> int:
    """failure_breakdown=0, pass_rate=1, metric=2, difficulty=3, category=4, case=5."""
```

---

## 5. Data Flow

```
analyze_diff(diff, config)
  │
  ├─► counter = [0]
  │
  ├─► _analyze_metric_regressions(diff, config, counter)       → List[RegressionFinding]
  ├─► _analyze_pass_rate_regression(diff, config, counter)     → List[RegressionFinding]
  ├─► _analyze_case_regressions(diff, config, counter)         → List[RegressionFinding]
  ├─► _analyze_category_regressions(diff, config, counter)     → List[RegressionFinding]
  ├─► _analyze_difficulty_regressions(diff, config, counter)   → List[RegressionFinding]
  ├─► _analyze_failure_breakdown(diff, config, counter)        → List[RegressionFinding]
  │
  └─► _sort_findings(all_findings)
        │
        └─► List[RegressionFinding]  (sorted: CRITICAL → WARNING → INFO)
```

### REJECTED compatibility

The analyzer is NOT responsible for handling REJECTED compatibility. The pipeline (DM-6) gates this:

```
Pipeline:
  if compatibility.status == REJECTED:
      → generate error report, skip comparator + analyzer + reporter
  else:
      → comparator → analyzer → reporter
```

The analyzer assumes it always receives a valid, computed `VersionDiff`. If an empty/zeroed `VersionDiff` is passed (e.g., all deltas empty, all lists empty), the analyzer gracefully returns an empty findings list.

### Caller responsibility

The analyzer does NOT validate that `diff` and `config` are consistent. The pipeline ensures correct wiring. The analyzer trusts its inputs.

---

## 6. Severity Classification — Detailed Transition Tables

### 6.1 Metric Delta → Finding

`threshold = config.per_metric_thresholds.get(name, config.quality_regression_threshold)`
`critical = config.quality_critical_threshold`

| Direction | `abs(mean_delta)` vs thresholds | Severity |
|---|---|---|
| `REGRESSED` | `>= critical` | `CRITICAL` |
| `REGRESSED` | `>= threshold` and `< critical` | `WARNING` |
| `REGRESSED` | `< threshold` | no finding |
| `IMPROVED` | `>= threshold` | `INFO` |
| `IMPROVED` | `< threshold` | no finding |
| `UNCHANGED` | any | no finding |
| `NOT_COMPARABLE` | any | no finding |

### 6.2 Pass Rate Delta → Finding

`delta = B - A` (positive = improvement)

| Sign | `abs(delta)` vs thresholds | Severity | Direction |
|---|---|---|---|
| Negative | `>= pass_rate_critical_threshold` | `CRITICAL` | `REGRESSED` |
| Negative | `>= pass_rate_warning_threshold` and `< critical` | `WARNING` | `REGRESSED` |
| Negative | `< pass_rate_warning_threshold` | no finding | — |
| Positive | `>= pass_rate_warning_threshold` | `INFO` | `IMPROVED` |
| Positive | `< pass_rate_warning_threshold` | no finding | — |
| Zero | any | no finding | — |

### 6.3 Case Delta → Finding

| `passed_a` | `passed_b` | Difficulty | Direction | Severity | Category |
|---|---|---|---|---|---|
| `True` | `False` | `"Hard"`, `"Expert"` | `REGRESSED` | `CRITICAL` | `"case"` |
| `True` | `False` | `"Easy"`, `"Medium"`, `""` | `REGRESSED` | `WARNING` | `"case"` |
| `False` | `True` | any | `IMPROVED` | `INFO` | `"case"` |
| `False` | `False` | any | `UNCHANGED` | `INFO` | `"case"` |
| `None` | not `None` | any | from `passed_b` | `WARNING` | `"case"` |
| not `None` | `None` | any | from `passed_a` | `WARNING` | `"case"` |
| `NOT_COMPARABLE` | (only in A) | any | `NOT_COMPARABLE` | `INFO` | `"case"` |
| `NOT_COMPARABLE` | (only in B) | any | `NOT_COMPARABLE` | `INFO` | `"case"` |

Additional filter: skip when `cd.notable` is `False` (catches UNCHANGED cases within tolerance that aren't persistent failures).

### 6.4 Category Delta → Finding

| Direction | Condition | Severity |
|---|---|---|
| `REGRESSED` | `quality_drop >= quality_regression_threshold` | `WARNING` |
| `REGRESSED` | `pass_rate_drop >= pass_rate_warning_threshold` | `WARNING` |
| `IMPROVED` | `abs(quality_mean_delta) >= quality_regression_threshold` | `INFO` |
| `UNCHANGED` / `NOT_COMPARABLE` | any | no finding |

### 6.5 Difficulty Delta → Finding

| Difficulty | Direction | Condition | Severity |
|---|---|---|---|
| Hard / Expert | `REGRESSED` | `quality_drop >= quality_regression_threshold` | `CRITICAL` |
| Hard / Expert | `REGRESSED` | `quality_drop >= quality_regression_threshold * 0.5` | `WARNING` |
| Hard / Expert | `REGRESSED` | `pass_rate_drop >= pass_rate_critical_threshold` | `CRITICAL` |
| Hard / Expert | `REGRESSED` | `pass_rate_drop >= pass_rate_warning_threshold` | `WARNING` |
| Hard / Expert | `IMPROVED` | `quality_gain >= quality_regression_threshold` | `INFO` |
| Easy / Medium | `REGRESSED` | `quality_drop >= quality_regression_threshold` | `WARNING` |
| Easy / Medium | `REGRESSED` | `pass_rate_drop >= pass_rate_warning_threshold` | `WARNING` |
| Easy / Medium | `IMPROVED` | `quality_gain >= quality_regression_threshold` | `INFO` |

### 6.6 Failure Breakdown Delta → Finding

| Field | Condition | Severity |
|---|---|---|
| `api_error_delta` | `> 0` | `CRITICAL` |
| `diagnostic_misaligned_delta` | `>= 5` | `WARNING` |
| `quality_below_threshold_delta` | `> 0` | `WARNING` |
| `metric_failures_delta[name]` | `> 0` | `WARNING` |

---

## 7. Verified Source Field Mappings

Every field the analyzer reads from `VersionDiff` has been verified to exist in the source model (DM-3 §7, confirmed in `regression/models.py`).

### 7.1 VersionDiff → analyzer reads

| Analyzer reads | Source field (verified) | Type | Used by |
|---|---|---|---|
| `diff.overall_pass_rate_a` | `VersionDiff.overall_pass_rate_a: float` | pass rate | §4.2 |
| `diff.overall_pass_rate_b` | `VersionDiff.overall_pass_rate_b: float` | pass rate | §4.2 |
| `diff.overall_pass_rate_delta` | `VersionDiff.overall_pass_rate_delta: float` | pass rate | §4.2 |
| `diff.metric_deltas` | `VersionDiff.metric_deltas: List[MetricDelta]` | metrics | §4.1 |
| `diff.case_deltas` | `VersionDiff.case_deltas: List[CaseDelta]` | cases | §4.3 |
| `diff.category_deltas` | `VersionDiff.category_deltas: List[CategoryDelta]` | categories | §4.4 |
| `diff.difficulty_deltas` | `VersionDiff.difficulty_deltas: List[DifficultyDelta]` | difficulties | §4.5 |
| `diff.failure_breakdown_delta` | `VersionDiff.failure_breakdown_delta: FailureBreakdownDelta` | failures | §4.6 |

### 7.2 MetricDelta → analyzer reads

| Analyzer reads | Source field (verified) | Used for |
|---|---|---|
| `md.metric_name` | `MetricDelta.metric_name: str` | title, evidence, per-metric override lookup |
| `md.category` | `MetricDelta.category: str` | description context ("quality" / "diagnostic") |
| `md.mean_a` / `md.mean_b` / `md.mean_delta` | `MetricDelta.mean_a/b/delta: float` | severity classification, title, evidence |
| `md.pass_rate_a` / `md.pass_rate_b` / `md.pass_rate_delta` | `MetricDelta.pass_rate_a/b/delta: float` | evidence |
| `md.direction` | `MetricDelta.direction: DeltaDirection` | primary classification gate |

### 7.3 CaseDelta → analyzer reads

| Analyzer reads | Source field (verified) | Used for |
|---|---|---|
| `cd.case_id` | `CaseDelta.case_id: str` | title, evidence, related_case_ids |
| `cd.category` | `CaseDelta.category: str` | evidence |
| `cd.difficulty` | `CaseDelta.difficulty: str` | severity weighting (Hard/Expert vs Easy/Medium) |
| `cd.quality_score_a/b` | `CaseDelta.quality_score_a/b: Optional[float]` | evidence |
| `cd.quality_delta` | `CaseDelta.quality_delta: Optional[float]` | truncation sort key, evidence |
| `cd.diagnostic_ok_a/b` | `CaseDelta.diagnostic_ok_a/b: Optional[bool]` | evidence |
| `cd.passed_a/b` | `CaseDelta.passed_a/b: Optional[bool]` | pass-status change detection |
| `cd.per_metric_deltas` | `CaseDelta.per_metric_deltas: Dict[str, float]` | evidence |
| `cd.direction` | `CaseDelta.direction: DeltaDirection` | classification gate |
| `cd.notable` | `CaseDelta.notable: bool` | quick filter |

### 7.4 CategoryDelta → analyzer reads

| Analyzer reads | Source field (verified) | Used for |
|---|---|---|
| `cd.category` | `CategoryDelta.category: str` | title, evidence |
| `cd.count_a/b`, `cd.common_count` | `CategoryDelta.count_a/b: int`, `common_count: int` | evidence |
| `cd.quality_mean_a/b/delta` | `CategoryDelta.quality_mean_a/b/delta: float` | severity classification, title |
| `cd.pass_rate_a/b/delta` | `CategoryDelta.pass_rate_a/b/delta: float` | severity classification, title |
| `cd.diagnostic_pass_rate_a/b/delta` | `CategoryDelta.diagnostic_pass_rate_a/b/delta: float` | evidence |
| `cd.direction` | `CategoryDelta.direction: DeltaDirection` | classification gate |

### 7.5 DifficultyDelta → analyzer reads

| Analyzer reads | Source field (verified) | Used for |
|---|---|---|
| `dd.difficulty` | `DifficultyDelta.difficulty: str` | tier classification (Hard/Expert vs Easy/Medium) |
| `dd.count_a/b`, `dd.common_count` | `DifficultyDelta.count_a/b: int`, `common_count: int` | evidence |
| `dd.quality_mean_a/b/delta` | `DifficultyDelta.quality_mean_a/b/delta: float` | severity classification |
| `dd.pass_rate_a/b/delta` | `DifficultyDelta.pass_rate_a/b/delta: float` | severity classification |
| `dd.direction` | `DifficultyDelta.direction: DeltaDirection` | classification gate |

### 7.6 FailureBreakdownDelta → analyzer reads

| Analyzer reads | Source field (verified) | Used for |
|---|---|---|
| `fbd.api_error_a/b/delta` | `FailureBreakdownDelta.api_error_a/b/delta: int` | CRITICAL classification |
| `fbd.diagnostic_misaligned_a/b/delta` | `FailureBreakdownDelta.diagnostic_misaligned_a/b/delta: int` | WARNING classification (>= 5 threshold) |
| `fbd.quality_below_threshold_a/b/delta` | `FailureBreakdownDelta.quality_below_threshold_a/b/delta: int` | WARNING classification |
| `fbd.metric_failures_delta` | `FailureBreakdownDelta.metric_failures_delta: Dict[str, int]` | per-metric WARNING |

### 7.7 RegressionConfig → analyzer reads

| Analyzer reads | Source field (verified) | Used by |
|---|---|---|
| `config.quality_regression_threshold` | `RegressionConfig.quality_regression_threshold: float` | §4.1, §4.4, §4.5 |
| `config.quality_critical_threshold` | `RegressionConfig.quality_critical_threshold: float` | §4.1 |
| `config.pass_rate_warning_threshold` | `RegressionConfig.pass_rate_warning_threshold: float` | §4.2, §4.4, §4.5 |
| `config.pass_rate_critical_threshold` | `RegressionConfig.pass_rate_critical_threshold: float` | §4.2, §4.5 |
| `config.per_metric_thresholds` | `RegressionConfig.per_metric_thresholds: Dict[str, float]` | §4.1 |
| `config.max_case_findings` | `RegressionConfig.max_case_findings: int` | §4.3 |

---

## 8. Category Analysis Rules — Detailed

1. Categories are identified by `CategoryDelta.category` string (already matched by DM-3 comparator).
2. Both quality drop and pass rate drop are checked independently — a single category can trigger one finding covering both dimensions (combined title).
3. `NOT_COMPARABLE` categories (present in only one report) are skipped — they represent different benchmark structures, not quality changes.
4. `UNCHANGED` categories (within tolerance) are skipped — no actionable signal.
5. `common_count` is included in evidence for context (small sample sizes reduce confidence).

---

## 9. Difficulty Analysis Rules — Detailed

1. Difficulty levels: `"Easy"`, `"Medium"`, `"Hard"`, `"Expert"`. The analyzer treats any unrecognized value as `"Easy"` for severity purposes (defensive default).
2. Hard/Expert tiers get a **50% threshold boost**: `quality_drop >= threshold * 0.5` triggers WARNING. Rationale: regressions on hard cases are more concerning — they may indicate fundamental capability degradation.
3. Pass rate drops on Hard/Expert tiers use standard pass_rate thresholds but escalate to CRITICAL when exceeding `pass_rate_critical_threshold` (while Easy/Medium only escalate to WARNING for the same condition).
4. When both quality and pass rate cross thresholds for the same difficulty tier, produce one combined finding rather than two separate ones.

---

## 10. Edge Cases — Complete Inventory

| # | Edge Case | Behavior |
|---|---|---|
| 1 | **Empty diff** (all delta lists empty, all aggregates zero) | All helpers return `[]`. `analyze_diff` returns `[]`. |
| 2 | **No notable cases** (`notable=False` for all) | `_analyze_case_regressions` returns `[]`. No case findings. |
| 3 | **Zero common cases** (`common_case_ids` empty) | `diff.case_deltas` contains only `NOT_COMPARABLE` entries (only-in-A + only-in-B). Each produces an INFO finding. |
| 4 | **`max_case_findings` exceeded** | Case findings truncated. Summary finding appended: `"N additional case-level changes not shown (limit: M)"`. |
| 5 | **`max_case_findings = 0`** | Treat as 1 (defensive — config validation rejects 0, but be safe). |
| 6 | **Per-metric threshold for unknown metric** | `config.per_metric_thresholds.get(name)` returns `None`; falls back to `config.quality_regression_threshold`. No warning logged. |
| 7 | **Per-metric threshold value out of range** | Trust config validation (`__post_init__` ensures (0.0, 1.0)). No re-validation in analyzer. |
| 8 | **Difficulty string not in known set** | Treat as `"Easy"` (defensive default). Both quality and pass-rate checks apply. |
| 9 | **All quality scores None** (errored case) | `CaseDelta.quality_delta = None`, `passed = None`. `notable` may still be True (pass-status None→None but quality_delta=None→notable from DM-3 transition matrix only per significant quality delta — with None delta, notable=False typically). No finding produced. |
| 10 | **API error delta is 0 or negative** | No finding. Only increases trigger CRITICAL. |
| 11 | **`diagnostic_misaligned_delta` = 4** | No finding (threshold is `>= 5`). Small fluctuations in diagnostic alignment are expected noise. |
| 12 | **`diagnostic_misaligned_delta` = 5** | WARNING finding produced (boundary inclusive). |
| 13 | **`metric_failures_delta` is empty dict** | No per-metric failure findings. |
| 14 | **Pass rate exactly at warning threshold** | `abs(pass_rate_delta) >= config.pass_rate_warning_threshold` → inclusive. Triggers finding. |
| 15 | **Quality delta exactly at threshold** | `abs(mean_delta) >= threshold` → inclusive. Triggers finding. |
| 16 | **Pass rate improved but below warning threshold** | No finding. Small improvements are not newsworthy. |
| 17 | **Single finding across all categories** | `analyze_diff` returns list with one element. Valid. |
| 18 | **Over 1000 findings** (unbounded case_deltas with no max limit) | `max_case_findings` cap prevents unbounded output. Worst case: ~50 case findings + ~10 metric + 1 pass_rate + ~5 category + ~4 difficulty + ~5 failure = ~75 findings maximum. |
| 19 | **Finding ID counter overflow** | `counter[0]` is Python int (unbounded). `f"F-{counter[0]:03d}"` format string pads to at least 3 digits; if counter exceeds 999, format still works (F-1000, etc.). |
| 20 | **Combined quality + pass rate regression for same difficulty** | One finding with combined title. Don't duplicate. |
| 21 | **Category with quality improvement AND pass rate drop** | Two findings: INFO for quality improvement, WARNING for pass rate drop. These are independent signals. |
| 22 | **`per_metric_thresholds` contains metric name not in diff** | Silently ignored. The override is looked up by name each iteration; if the metric doesn't exist in `metric_deltas`, the override is never read. |
| 23 | **All findings are INFO** | Valid. Returned list contains only INFO-severity findings. DM-5 handles verdict determination. |
| 24 | **Diff from REJECTED compatibility (zeroed VersionDiff)** | Should not occur in normal pipeline flow. If it does: empty metric_deltas, empty case_deltas, zero overall_pass_rate_delta → all helpers return `[]`. Graceful. |
| 25 | **Case difficulty is empty string `""`** | Treated as `"Easy"` tier (defensive default). WARNING for pass→fail transitions. |

---

## 11. Architecture Boundary Analysis

### Allowed imports (from `analyzer.py`)

```python
from __future__ import annotations

from typing import Any

from evaluation.regression.config import RegressionConfig
from evaluation.regression.models import (
    DeltaDirection,
    FindingSeverity,
    RegressionFinding,
    VersionDiff,
)
```

`VersionDiff` indirectly provides access to `MetricDelta`, `CaseDelta`, `CategoryDelta`, `DifficultyDelta`, and `FailureBreakdownDelta` through its list/dataclass attributes. No direct import of these delta types is needed — they are accessed via `diff.metric_deltas`, etc.

### Forbidden imports

| Module | Reason |
|---|---|
| `evaluation.regression.comparator` | Layer boundary: analyzer consumes comparator output, never imports it. |
| `evaluation.regression.compatibility` | Layer boundary: compatibility is a separate upstream concern. |
| `evaluation.regression.reporter` | Layer boundary: reporter is downstream (DM-5). |
| `evaluation.regression.pipeline` | Layer boundary: pipeline is the orchestrator (DM-6). |
| `evaluation.runner.models` | Layer boundary: analyzer works with delta models only, not raw RunReport. |
| `evaluation.runner.*` | Layer boundary: no runner imports of any kind. |
| `evaluation.benchmark.*` | Layer boundary: regression must not depend on benchmark. |
| `evaluation.metrics.*` | Layer boundary: metrics are consumed via runner aggregates only. |
| `evaluation.calibration.*` | Layer boundary: calibration is a separate concern. |

### Dependency graph position

```
regression/models.py  (leaf — stdlib only)
regression/config.py  (leaf — stdlib only)
        ▲
        │
regression/analyzer.py  ─── imports models + config only
        ▲
        │
regression/pipeline.py  ─── wires comparator → analyzer → reporter
```

The analyzer sits at the same level as the comparator: it depends on models and config, and is called by the pipeline. It has no knowledge of compatibility, reporting, or pipeline orchestration.

---

## 12. Test Plan

File: `backend/tests/test_regression/test_analyzer.py`

### 12.1 Test fixtures / helpers

```python
def _make_config(
    *,
    quality_regression_threshold: float = 0.08,
    quality_critical_threshold: float = 0.15,
    pass_rate_warning_threshold: float = 0.10,
    pass_rate_critical_threshold: float = 0.20,
    per_metric_thresholds: dict | None = None,
    max_case_findings: int = 50,
    delta_tolerance: float = 0.01,
) -> RegressionConfig:
    ...

def _make_metric_delta(
    *,
    metric_name: str = "warmth",
    category: str = "quality",
    mean_a: float = 0.70,
    mean_b: float = 0.60,
    mean_delta: float = -0.10,
    pass_rate_a: float = 0.80,
    pass_rate_b: float = 0.70,
    pass_rate_delta: float = -0.10,
    direction: DeltaDirection = DeltaDirection.REGRESSED,
) -> MetricDelta:
    ...

def _make_case_delta(
    *,
    case_id: str = "C1",
    category: str = "Everyday",
    difficulty: str = "Medium",
    quality_score_a: float | None = 0.80,
    quality_score_b: float | None = 0.50,
    quality_delta: float | None = -0.30,
    passed_a: bool | None = True,
    passed_b: bool | None = False,
    direction: DeltaDirection = DeltaDirection.REGRESSED,
    notable: bool = True,
    per_metric_deltas: dict | None = None,
) -> CaseDelta:
    ...

def _make_version_diff(
    *,
    overall_pass_rate_a: float = 0.85,
    overall_pass_rate_b: float = 0.75,
    overall_pass_rate_delta: float = -0.10,
    metric_deltas: list[MetricDelta] | None = None,
    case_deltas: list[CaseDelta] | None = None,
    category_deltas: list[CategoryDelta] | None = None,
    difficulty_deltas: list[DifficultyDelta] | None = None,
    failure_breakdown_delta: FailureBreakdownDelta | None = None,
) -> VersionDiff:
    ...
```

### 12.2 Test cases

| Test ID | Test Name | What It Verifies |
|---|---|---|
| **Metric Findings (T-01..T-10)** |||
| T-01 | `test_metric_critical_regression` | REGRESSED + delta >= critical → CRITICAL finding |
| T-02 | `test_metric_warning_regression` | REGRESSED + delta >= warning, < critical → WARNING |
| T-03 | `test_metric_regression_below_threshold_no_finding` | REGRESSED + small delta → no finding |
| T-04 | `test_metric_improvement_info` | IMPROVED + delta >= warning → INFO |
| T-05 | `test_metric_improvement_below_threshold_no_finding` | IMPROVED + small delta → no finding |
| T-06 | `test_metric_unchanged_no_finding` | UNCHANGED → no finding |
| T-07 | `test_metric_per_metric_override` | per_metric_thresholds override used |
| T-08 | `test_metric_diagnostic_category_context` | diagnostic metric finding has contextual description |
| T-09 | `test_metric_finding_evidence_complete` | evidence dict contains all required fields |
| T-10 | `test_metric_finding_title_format` | title format correct (metric name, scores, delta) |
| **Pass Rate Findings (T-11..T-16)** |||
| T-11 | `test_pass_rate_critical_drop` | drop >= pass_rate_critical → CRITICAL |
| T-12 | `test_pass_rate_warning_drop` | drop >= pass_rate_warning, < critical → WARNING |
| T-13 | `test_pass_rate_small_drop_no_finding` | drop < pass_rate_warning → no finding |
| T-14 | `test_pass_rate_improvement_info` | improvement >= pass_rate_warning → INFO |
| T-15 | `test_pass_rate_small_improvement_no_finding` | improvement < pass_rate_warning → no finding |
| T-16 | `test_pass_rate_unchanged_no_finding` | delta = 0 → no finding |
| **Case Findings — Pass Status (T-17..T-25)** |||
| T-17 | `test_case_hard_regression_critical` | Hard case passed→failed → CRITICAL |
| T-18 | `test_case_expert_regression_critical` | Expert case passed→failed → CRITICAL |
| T-19 | `test_case_easy_regression_warning` | Easy case passed→failed → WARNING |
| T-20 | `test_case_medium_regression_warning` | Medium case passed→failed → WARNING |
| T-21 | `test_case_improvement_info` | Failed→Passed → INFO (IMPROVED) |
| T-22 | `test_case_persistent_failure_info` | Failed in both → INFO (persistent failure) |
| T-23 | `test_case_notable_false_skipped` | `notable=False` → no finding |
| T-24 | `test_case_unscored_to_passed_warning` | None→True pass → WARNING |
| T-25 | `test_case_unscored_to_failed_warning` | None→False pass → WARNING |
| **Case Findings — Asymmetric (T-26..T-28)** |||
| T-26 | `test_case_only_in_a_info` | NOT_COMPARABLE (only in A) → INFO |
| T-27 | `test_case_only_in_b_info` | NOT_COMPARABLE (only in B) → INFO |
| T-28 | `test_case_evidence_and_related_ids` | evidence + related_case_ids populated correctly |
| **Case Findings — Truncation (T-29..T-31)** |||
| T-29 | `test_case_max_findings_truncation` | cap at max_case_findings with summary finding |
| T-30 | `test_case_max_findings_no_truncation_when_under_limit` | no truncation when under limit |
| T-31 | `test_case_truncation_sort_order` | CRITICAL before WARNING before INFO after truncation |
| **Category Findings (T-32..T-37)** |||
| T-32 | `test_category_quality_regression_warning` | quality drop >= threshold → WARNING |
| T-33 | `test_category_pass_rate_regression_warning` | pass rate drop >= threshold → WARNING |
| T-34 | `test_category_improvement_info` | quality gain >= threshold → INFO |
| T-35 | `test_category_unchanged_no_finding` | UNCHANGED → no finding |
| T-36 | `test_category_not_comparable_no_finding` | NOT_COMPARABLE → no finding |
| T-37 | `test_category_evidence_complete` | evidence dict contains all fields |
| **Difficulty Findings (T-38..T-47)** |||
| T-38 | `test_difficulty_hard_quality_drop_critical` | Hard + quality_drop >= threshold → CRITICAL |
| T-39 | `test_difficulty_hard_quality_drop_half_threshold_warning` | Hard + quality_drop >= 0.5*threshold → WARNING |
| T-40 | `test_difficulty_expert_pass_rate_drop_critical` | Expert + pass_rate_drop >= critical → CRITICAL |
| T-41 | `test_difficulty_expert_pass_rate_drop_warning` | Expert + pass_rate_drop >= warning → WARNING |
| T-42 | `test_difficulty_easy_quality_drop_warning` | Easy + quality_drop >= threshold → WARNING |
| T-43 | `test_difficulty_medium_quality_drop_warning` | Medium + quality_drop >= threshold → WARNING |
| T-44 | `test_difficulty_improvement_info` | quality gain >= threshold → INFO |
| T-45 | `test_difficulty_unchanged_no_finding` | UNCHANGED → no finding |
| T-46 | `test_difficulty_combined_quality_and_pass_rate` | one combined finding for both drops |
| T-47 | `test_difficulty_unknown_tier_treated_as_easy` | unrecognized difficulty → Easy defaults |
| **Failure Breakdown Findings (T-48..T-53)** |||
| T-48 | `test_failure_api_error_increase_critical` | api_error_delta > 0 → CRITICAL |
| T-49 | `test_failure_api_error_decrease_no_finding` | api_error_delta <= 0 → no finding |
| T-50 | `test_failure_diagnostic_misaligned_increase_warning` | diagnostic delta >= 5 → WARNING |
| T-51 | `test_failure_diagnostic_misaligned_small_no_finding` | diagnostic delta = 4 → no finding |
| T-52 | `test_failure_quality_below_threshold_increase_warning` | quality_below_threshold_delta > 0 → WARNING |
| T-53 | `test_failure_metric_failures_per_metric_warning` | per-metric failure delta > 0 → WARNING |
| **Integration / Sorting (T-54..T-58)** |||
| T-54 | `test_findings_sorted_severity_first` | CRITICAL before WARNING before INFO |
| T-55 | `test_findings_sorted_category_within_severity` | within severity: failure_breakdown → pass_rate → metric → difficulty → category → case |
| T-56 | `test_empty_diff_returns_empty_list` | all delta lists empty → [] |
| T-57 | `test_finding_ids_sequential` | F-001, F-002, F-003, ... |
| T-58 | `test_full_analysis_multiple_categories` | end-to-end: realistic diff → findings from all 6 categories |
| **Edge Cases (T-59..T-65)** |||
| T-59 | `test_no_notable_cases_no_case_findings` | all cases notable=False → no case findings |
| T-60 | `test_zero_common_cases_only_not_comparable` | only-in-A/B cases → INFO findings for each |
| T-61 | `test_per_metric_override_unknown_metric_falls_back` | unknown metric in per_metric_thresholds → silently ignored |
| T-62 | `test_difficulty_empty_string_defaults_to_easy` | `""` difficulty → Easy tier |
| T-63 | `test_max_case_findings_zero_treated_as_one` | defensive: 0 → 1 |
| T-64 | `test_single_finding_valid` | one finding returned → valid |
| T-65 | `test_counter_exceeds_999_format_still_works` | F-1000 format works correctly |

### 12.3 Total: 65 tests

---

## 13. Summary of Design Decisions

1. **Pure function, no class**: `analyze_diff` is a module-level function, not a class. There is no mutable state to manage. This matches the DM-3 comparator pattern and the architecture document's specification (§2.6: "No classes. Module-level function + private helpers.").

2. **Finding ID via mutable counter**: A `list[int]` counter is threaded through all helpers. This avoids global state while allowing sequential ID assignment (F-001, F-002, ...). The counter resets on each `analyze_diff` call.

3. **No `RegressionSummary`**: The analyzer produces only `List[RegressionFinding]`. The summary (counts, verdict, confidence) is DM-5's responsibility. This separation keeps the analyzer focused on interpretation and the reporter focused on aggregation.

4. **No `CompatibilityResult` dependency**: The analyzer does not import or consume `CompatibilityResult`. By the time the analyzer runs, compatibility has already been validated and REJECTED short-circuited by the pipeline. The analyzer trusts its inputs.

5. **Hard/Expert 50% threshold boost**: Hard and Expert difficulty tiers get a sensitivity boost — regressions at half the normal threshold trigger WARNING. This is based on the principle that regressions on harder cases are more informative about capability degradation. The 50% factor is documented and can be made configurable in a future `RegressionConfig` field.

6. **FailureBreakdownDelta count limitation**: Per-metric failure findings cannot include absolute counts (`count_a`, `count_b`) in evidence because `FailureBreakdownDelta` stores only the delta (`Dict[str, int]` as B - A). This is a known model limitation — the raw A/B counts are not recoverable without the original `RunReport` objects. The analyzer works within this constraint.

7. **Descriptive titles with magnitude**: Every finding title includes the human-readable magnitude of change (e.g., "Warmth regressed by 0.12 (0.72 → 0.60)"). This ensures reports are readable without drilling into evidence dicts.

8. **No new public models**: All output types (`RegressionFinding`) already exist in `regression/models.py`. No new dataclasses or enums are created.

9. **No side effects**: The analyzer is pure: it reads from `VersionDiff` and `RegressionConfig`, returns a new `list[RegressionFinding]`. No mutation, no disk I/O, no logging above DEBUG level.

10. **Finding sort order is deterministic**: Secondary sort by category ensures consistent report layout across runs with identical inputs. Category ordering places infrastructure issues first, then aggregate health, then granular per-case details.
