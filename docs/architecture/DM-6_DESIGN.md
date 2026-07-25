# DM-6 Pipeline Orchestration Plan — Pipeline

**Status:** Design Document (not implementation)
**Author:** Design Authority
**Target:** `backend/evaluation/regression/pipeline.py`

---

## 1. DM-6's Responsibility in the Regression Pipeline

DM-6 is the **pipeline orchestrator**. It loads two `RunReport` JSON files
from disk, feeds them through the existing DM-2 through DM-5 processing stages
in the correct order, and writes the final `RegressionReport` to disk.

This is the stage where **individual modules become a working system.**

The pipeline does NOT:
- Validate compatibility (DM-2)
- Compare runs (DM-3)
- Classify severity or produce findings (DM-4)
- Assemble or serialize reports (DM-5)
- Import `benchmark.*`, `metrics.*`, `calibration.*`, or runner internals

The pipeline IS:
- The only module that performs **file read** I/O in the regression subsystem
  (file write I/O is DM-5's responsibility)
- The only module that instantiates `CompatibilityValidator`
- The only module that wires `RegressionConfig` fields into downstream
  function parameters
- A class with a single public method: `run()`
- Stateless beyond storing the `config` reference

### Pipeline Position

```
DM-2 (compatibility) → DM-3 (comparator) → DM-4 (analyzer) → DM-5 (reporter)
        ▲                     ▲                  ▲                ▲
        │                     │                  │                │
        └─────────────────────┼──────────────────┼────────────────┘
                              │                  │
                        DM-6 (pipeline) ─────────┘
                              ▲
                      This document
```

---

## 2. New Files and Modified Files

| File | Action |
|---|---|
| `backend/evaluation/regression/pipeline.py` | **CREATE** |
| `backend/evaluation/regression/__init__.py` | **MODIFY** — add two exports |
| `backend/tests/test_regression/test_pipeline.py` | **CREATE** |

No other files are modified.

---

## 3. Public API

### 3.1 `RegressionPipelineError`

```python
class RegressionPipelineError(Exception):
    """Raised when pipeline preconditions cannot be satisfied.

    Covers:
        - FileNotFoundError when loading RunReport JSON files.
        - json.JSONDecodeError when parsing RunReport JSON files.
        - TypeError when JSON structure is incompatible with RunReport
          constructor (missing required fields, wrong types for nested
          dataclasses).

    Does NOT cover:
        - Compatibility rejection — encoded in the report, not raised.
        - Errors during write_report() — those propagate as OSError.
        - Errors inside DM-2/DM-3/DM-4/DM-5 — those propagate unmodified
          (they indicate bugs, not user-correctable input errors).
    """

    def __init__(self, message: str, original_error: Exception | None = None) -> None:
        super().__init__(message)
        self.original_error = original_error
```

The `original_error` attribute preserves the underlying exception for
diagnostic purposes (e.g. the original `FileNotFoundError` or
`json.JSONDecodeError`).

### 3.2 `RegressionPipeline`

```python
from evaluation.regression.config import RegressionConfig
from evaluation.regression.models import RegressionReport


class RegressionPipeline:
    """Orchestrate a regression analysis run end-to-end.

    Usage::

        config = RegressionConfig(
            report_a_path="reports/baseline_summary.json",
            report_b_path="reports/current_summary.json",
            output_dir="reports/regression",
        )
        pipeline = RegressionPipeline(config)
        report = pipeline.run()
        # Report is also written to:
        #   {output_dir}/regression_report_{report.run_id}.json

    The pipeline is deliberately linear — each stage is a separate
    @staticmethod so future extensions can replace individual stages
    (e.g. configurable gate subsets, custom analyzers) without
    refactoring the orchestration logic.

    There is no mutable state beyond ``self._config``. All helpers are
    stateless.
    """

    def __init__(self, config: RegressionConfig) -> None:
        """Initialise the pipeline.

        Args:
            config: Regression configuration. Must have valid
                ``report_a_path`` and ``report_b_path``. Threshold
                fields are passed through to downstream modules.

        No validation is performed in __init__ — paths are resolved
        lazily in run().
        """
        self._config = config

    def run(self) -> RegressionReport:
        """Execute the full regression pipeline.

        Steps (always all six, even when compatibility is REJECTED):
            1. _load_reports    — read RunReport JSON from disk
            2. _validate        — 5-gate compatibility check
            3. _compare         — pairwise VersionDiff
            4. _analyze         — extract RegressionFindings
            5. _assemble        — build RegressionReport
            6. _write           — serialize to JSON on disk

        Returns:
            RegressionReport — the assembled and written report.

        Raises:
            RegressionPipelineError: If either RunReport file is
                missing, unreadable, contains invalid JSON, or has
                an incompatible structure.
            OSError: If write_report() cannot create the output
                directory or write the file (permissions, disk full).
        """
```

### Design rationale for the API

- **Class-based, not a function**: Aligns with the existing
  `CalibrationPipeline` pattern in `calibration/pipeline.py`. Enables future
  extensions (stage hooks, progress callbacks, dry-run mode) without changing
  the public API. The class holds no mutable state beyond `self._config`.
- **`run()` returns `RegressionReport`**: The report is the canonical output
  artifact. The caller gets it in-memory (for programmatic use) and it is also
  written to disk (for archival).
- **`RegressionPipelineError` is a distinct type**: Distinguishes pre-flight
  failures (bad inputs → user corrects) from runtime failures (bugs in
  DM-2/3/4/5 → developer fixes).
- **No `run_metadata` in constructor**: The MVP pipeline does not accept
  metadata. The `RegressionConfig` is the only constructor argument. Metadata
  can be added later as an optional `__init__` parameter without breaking the
  API.
- **`__init__` does not validate paths**: Paths are resolved lazily in
  `run()`. This avoids coupling construction to filesystem state and makes
  the class testable without real files.

---

## 4. Internal Helper Methods

All helpers are `@staticmethod` methods on `RegressionPipeline`. They are
named with a leading underscore to mark them as private. Each is a thin
delegation wrapper — the pipeline contains zero business logic.

### 4.1 `_load_reports`

```python
@staticmethod
def _load_reports(config: RegressionConfig) -> tuple[RunReport, RunReport]:
    """Load RunReport JSON from report_a_path and report_b_path.

    Reads each file, parses JSON, and constructs RunReport instances.
    Nested dataclass fields (MetricAggregate, EvaluationResult,
    CategoryBreakdown, DifficultyBreakdown, FailureBreakdown) are
    constructed from their JSON dict representations by
    ``_dict_to_run_report``.

    Returns:
        (report_a, report_b) as RunReport instances.

    Raises:
        RegressionPipelineError: Wraps FileNotFoundError,
            json.JSONDecodeError, or TypeError with the original
            exception preserved in ``original_error``.
    """
```

**Exact implementation logic:**

```
_load_reports(config):
    paths = [config.report_a_path, config.report_b_path]
    reports = []
    for path in paths:
        try:
            raw_text = Path(path).read_text(encoding="utf-8")
        except FileNotFoundError as e:
            raise RegressionPipelineError(
                f"RunReport file not found: {path}", original_error=e
            ) from e
        except OSError as e:
            raise RegressionPipelineError(
                f"Cannot read RunReport file: {path} ({e})", original_error=e
            ) from e

        try:
            raw_dict = json.loads(raw_text)
        except json.JSONDecodeError as e:
            raise RegressionPipelineError(
                f"Invalid JSON in RunReport file: {path}", original_error=e
            ) from e

        if not isinstance(raw_dict, dict):
            raise RegressionPipelineError(
                f"RunReport JSON must be a JSON object, got {type(raw_dict).__name__}: {path}"
            )

        try:
            report = _dict_to_run_report(raw_dict)
        except TypeError as e:
            raise RegressionPipelineError(
                f"RunReport structure incompatible in file: {path}: {e}",
                original_error=e,
            ) from e

        reports.append(report)

    return (reports[0], reports[1])
```

**Two-file loading strategy:** Both files are loaded independently. If the
first file fails, the error is raised immediately (the second file is never
read). This is acceptable because both files are required and early failure
provides faster feedback.

### 4.2 `_dict_to_run_report`

```python
@staticmethod
def _dict_to_run_report(data: dict) -> RunReport:
    """Convert a JSON-decoded dict to a RunReport with proper nested types.

    Constructs nested dataclass objects from their dict representations
    so that downstream code receives proper types (MetricAggregate,
    EvaluationResult, etc.) rather than raw dicts.

    Args:
        data: The JSON-decoded dict.

    Returns:
        A fully constructed RunReport.

    Raises:
        TypeError: If a required field is missing or a nested value
            cannot be constructed.
    """
```

**Exact implementation logic:**

```
_dict_to_run_report(data):
    # 1. Construct quality_aggregates: Dict[str, MetricAggregate]
    quality_aggregates = {}
    for name, agg_dict in data.get("quality_aggregates", {}).items():
        quality_aggregates[name] = MetricAggregate(**agg_dict)

    # 2. Construct diagnostic_aggregates: Dict[str, MetricAggregate]
    diagnostic_aggregates = {}
    for name, agg_dict in data.get("diagnostic_aggregates", {}).items():
        diagnostic_aggregates[name] = MetricAggregate(**agg_dict)

    # 3. Construct results: List[EvaluationResult]
    results = []
    for r_dict in data.get("results", []):
        # EvaluationResult contains nested MetricScore dicts in
        # quality_scores and diagnostic_scores fields.
        # Construct those from their dict representations.
        q_scores = {}
        for name, ms_dict in r_dict.get("quality_scores", {}).items():
            q_scores[name] = MetricScore(**ms_dict)
        d_scores = {}
        for name, ms_dict in r_dict.get("diagnostic_scores", {}).items():
            d_scores[name] = MetricScore(**ms_dict)

        # ExecutionMetadata is nested inside EvaluationResult
        exec_meta = r_dict.get("execution")
        if exec_meta is not None and isinstance(exec_meta, dict):
            exec_meta = ExecutionMetadata(**exec_meta)

        results.append(EvaluationResult(
            case_id=r_dict.get("case_id", ""),
            generated_response=r_dict.get("generated_response", ""),
            generated_state=r_dict.get("generated_state"),
            generated_strategy=r_dict.get("generated_strategy"),
            execution=exec_meta,
            diagnostic_scores=d_scores,
            quality_scores=q_scores,
            passed=r_dict.get("passed"),
            metadata=r_dict.get("metadata", {}),
        ))

    # 4. Construct by_category: List[CategoryBreakdown]
    by_category = []
    for cb_dict in data.get("by_category", []):
        by_category.append(CategoryBreakdown(**cb_dict))

    # 5. Construct by_difficulty: List[DifficultyBreakdown]
    by_difficulty = []
    for db_dict in data.get("by_difficulty", []):
        by_difficulty.append(DifficultyBreakdown(**db_dict))

    # 6. Construct failure_breakdown: FailureBreakdown
    fb_dict = data.get("failure_breakdown")
    if fb_dict is not None and isinstance(fb_dict, dict):
        failure_breakdown = FailureBreakdown(**fb_dict)
    else:
        failure_breakdown = FailureBreakdown()

    # 7. Construct the RunReport
    return RunReport(
        # Identity
        run_id=data.get("run_id", ""),
        timestamp=data.get("timestamp", ""),
        dataset_path=data.get("dataset_path", ""),
        # Benchmark linkage
        benchmark_name=data.get("benchmark_name"),
        benchmark_version=data.get("benchmark_version"),
        content_hash_verified=data.get("content_hash_verified"),
        # Schema & integrity
        schema_version=data.get("schema_version", "1.0"),
        content_hash=data.get("content_hash"),
        # Totals
        cases_total=data.get("cases_total", 0),
        cases_run=data.get("cases_run", 0),
        cases_errored=data.get("cases_errored", 0),
        cases_passed=data.get("cases_passed", 0),
        cases_failed=data.get("cases_failed", 0),
        # Aggregates
        quality_aggregates=quality_aggregates,
        diagnostic_aggregates=diagnostic_aggregates,
        # Combined quality
        quality_combined_mean=data.get("quality_combined_mean", 0.0),
        quality_combined_stddev=data.get("quality_combined_stddev", 0.0),
        # Results
        results=results,
        errors=data.get("errors", []),
        # Breakdowns
        by_category=by_category,
        by_difficulty=by_difficulty,
        failure_breakdown=failure_breakdown,
        # Metadata
        metadata=data.get("metadata", {}),
    )
```

**Note on `EvaluationResult` fields accessed by downstream modules:**
The `EvaluationResult` fields `quality_score` and `diagnostic_ok` are
`@property` computed values — they are NOT constructor parameters. The
pipeline does not need to set them; they are derived from the
`quality_scores` and `diagnostic_scores` dicts at access time.

**Note on `RunReport.overall_pass_rate` and `RunReport.diagnostic_pass_rate`:**
These are also `@property` computed values, not constructor parameters.

### 4.3 `_validate`

```python
@staticmethod
def _validate(
    report_a: RunReport,
    report_b: RunReport,
) -> CompatibilityResult:
    """Run the 5-gate compatibility validator.

    Instantiates ``CompatibilityValidator`` and delegates entirely to
    ``validator.validate(report_a, report_b)``.

    Thin wrapper — separated so the run() flow is readable and each
    stage can be replaced independently in future versions.
    """
```

**Exact implementation:**

```python
@staticmethod
def _validate(report_a, report_b):
    validator = CompatibilityValidator()
    return validator.validate(report_a, report_b)
```

### 4.4 `_compare`

```python
@staticmethod
def _compare(
    report_a: RunReport,
    report_b: RunReport,
    comp_result: CompatibilityResult,
    config: RegressionConfig,
) -> VersionDiff:
    """Run the pairwise comparator.

    Passes the compatibility result (including REJECTED status — the
    comparator handles short-circuit internally) and config-derived
    parameters to ``compare_runs()``.

    Config → comparator parameter mapping:
        config.delta_tolerance → delta_tolerance
        config.include_cases   → include_cases
        config.max_case_findings → max_case_deltas
            (different name, same concept — cap on case-level output)

    Thin wrapper — delegates entirely to ``compare_runs()``.
    """
```

**Exact implementation:**

```python
@staticmethod
def _compare(report_a, report_b, comp_result, config):
    return compare_runs(
        baseline_report=report_a,
        current_report=report_b,
        compatibility_result=comp_result,
        delta_tolerance=config.delta_tolerance,
        include_cases=config.include_cases,
        max_case_deltas=config.max_case_findings,
    )
```

### 4.5 `_analyze`

```python
@staticmethod
def _analyze(
    diff: VersionDiff,
    config: RegressionConfig,
) -> list[RegressionFinding]:
    """Run the analyzer over the version diff.

    Thin wrapper — delegates entirely to ``analyze_diff(diff, config)``.
    When the diff is empty/zeroed (REJECTED path), the analyzer
    gracefully returns an empty list.
    """
```

**Exact implementation:**

```python
@staticmethod
def _analyze(diff, config):
    return analyze_diff(diff, config)
```

### 4.6 `_assemble`

```python
@staticmethod
def _assemble(
    diff: VersionDiff,
    findings: list[RegressionFinding],
    comp: CompatibilityResult,
    config: RegressionConfig,
) -> RegressionReport:
    """Assemble the regression report.

    Thin wrapper — delegates entirely to ``generate_report()``.
    The reporter handles both normal (COMPARABLE/COMPARABLE_WITH_WARNINGS)
    and REJECTED paths internally.
    """
```

**Exact implementation:**

```python
@staticmethod
def _assemble(diff, findings, comp, config):
    return generate_report(
        diff=diff,
        findings=findings,
        compatibility=comp,
        config=config,
    )
```

### 4.7 `_write`

```python
@staticmethod
def _write(report: RegressionReport, output_dir: str) -> str:
    """Write the regression report to disk.

    Thin wrapper — delegates entirely to ``write_report(report, output_dir)``.
    Returns the absolute path to the written file.
    """
```

**Exact implementation:**

```python
@staticmethod
def _write(report, output_dir):
    return write_report(report, output_dir)
```

---

## 5. Data Flow

### 5.1 `run()` — Complete Flow (All Paths)

```
RegressionPipeline.run()
  │
  ├─► self._config = config  (stored in __init__)
  │
  ├─► report_a, report_b = _load_reports(self._config)
  │     │
  │     ├─► Path(config.report_a_path).read_text()  →  raw JSON string
  │     ├─► json.loads(raw_text)                    →  raw dict
  │     ├─► _dict_to_run_report(raw_dict)           →  RunReport A
  │     │     ├─► MetricAggregate(**agg_dict)        × N
  │     │     ├─► MetricScore(**ms_dict)             × N
  │     │     ├─► ExecutionMetadata(**exec_dict)     × N
  │     │     ├─► EvaluationResult(...)              × N
  │     │     ├─► CategoryBreakdown(**cb_dict)       × N
  │     │     ├─► DifficultyBreakdown(**db_dict)     × N
  │     │     └─► FailureBreakdown(**fb_dict)
  │     │
  │     ├─► (same for report_b)
  │     │
  │     └─► return (report_a, report_b)
  │
  ├─► comp_result = _validate(report_a, report_b)
  │     │
  │     └─► CompatibilityValidator().validate(report_a, report_b)
  │           │
  │           ├─► Gate 1: Identity
  │           ├─► Gate 2: Integrity
  │           ├─► Gate 3: Schema
  │           ├─► Gate 4: Metrics
  │           ├─► Gate 5: Configuration
  │           │
  │           └─► return CompatibilityResult(status, issues, ...)
  │
  ├─► diff = _compare(report_a, report_b, comp_result, self._config)
  │     │
  │     └─► compare_runs(
  │           baseline_report=report_a,
  │           current_report=report_b,
  │           compatibility_result=comp_result,
  │           delta_tolerance=self._config.delta_tolerance,
  │           include_cases=self._config.include_cases,
  │           max_case_deltas=self._config.max_case_findings,
  │         )
  │           │
  │           ├─► (if comp_result.status == REJECTED)
  │           │     └─► return minimal VersionDiff (identity + scope,
  │           │          deltas empty, warnings carried forward)
  │           │
  │           └─► (normal path)
  │                 ├─► _build_identity_section()
  │                 ├─► _build_scope_section()
  │                 ├─► _build_overall_quality_section()
  │                 ├─► _build_metric_deltas()
  │                 ├─► _build_case_deltas()
  │                 ├─► _build_category_deltas()
  │                 ├─► _build_difficulty_deltas()
  │                 ├─► _build_failure_breakdown_delta()
  │                 └─► return VersionDiff(...)
  │
  ├─► findings = _analyze(diff, self._config)
  │     │
  │     └─► analyze_diff(diff, self._config)
  │           │
  │           ├─► (if diff is zeroed/empty)
  │           │     └─► return []  (all helpers return [])
  │           │
  │           └─► (normal path)
  │                 ├─► _analyze_metric_regressions()
  │                 ├─► _analyze_pass_rate_regression()
  │                 ├─► _analyze_case_regressions()
  │                 ├─► _analyze_category_regressions()
  │                 ├─► _analyze_difficulty_regressions()
  │                 ├─► _analyze_failure_breakdown()
  │                 └─► _sort_findings() → return sorted list
  │
  ├─► report = _assemble(diff, findings, comp_result, self._config)
  │     │
  │     └─► generate_report(
  │           diff=diff,
  │           findings=findings,
  │           compatibility=comp_result,
  │           config=self._config,
  │         )
  │           │
  │           ├─► (if comp_result.status == REJECTED)
  │           │     ├─► summary = RegressionSummary(verdict="rejected", confidence="low")
  │           │     └─► return RegressionReport(version_diff=None, findings=[], ...)
  │           │
  │           └─► (normal path)
  │                 ├─► _build_summary(diff, findings, ...)
  │                 │     ├─► _determine_overall_verdict()
  │                 │     └─► _determine_verdict_confidence()
  │                 ├─► _build_config_snapshot(config)
  │                 ├─► _extract_compatibility_warnings(compatibility)
  │                 └─► return RegressionReport(version_diff=diff, findings=findings, ...)
  │
  ├─► written_path = _write(report, self._config.output_dir)
  │     │
  │     └─► write_report(report, self._config.output_dir)
  │           │
  │           ├─► data = _report_to_dict(report)
  │           ├─► json_str = json.dumps(data, ensure_ascii=False, indent=2)
  │           ├─► Path(output_dir).mkdir(parents=True, exist_ok=True)
  │           ├─► file_path = output_dir / f"regression_report_{report.run_id}.json"
  │           ├─► file_path.write_text(json_str, encoding="utf-8")
  │           └─► return str(file_path.resolve())
  │
  └─► return report
```

### 5.2 REJECTED Path — Detailed Trace

When `CompatibilityResult.status == REJECTED`, the pipeline does NOT branch or
short-circuit. All six steps execute. Here is what happens at each step:

| Step | Method | What happens when REJECTED |
|---|---|---|
| 1 | `_load_reports` | Loads both RunReports normally. No difference. |
| 2 | `_validate` | Returns `CompatibilityResult(status=REJECTED, ...)`. |
| 3 | `_compare` | DM-3's `compare_runs` detects REJECTED status and returns a **minimal VersionDiff**: identity + scope populated from the RunReports, all deltas empty/zeroed, `compatibility_warnings` carried forward from the CompatibilityResult. |
| 4 | `_analyze` | DM-4's `analyze_diff` receives the minimal VersionDiff. All delta lists are empty, all aggregates are zero. Every analysis helper returns `[]`. Result: empty `list[RegressionFinding]`. |
| 5 | `_assemble` | DM-5's `generate_report` detects `compatibility.status == REJECTED`. Sets `version_diff=None`, `findings=[]`, `summary.overall_verdict="rejected"`, `summary.verdict_confidence="low"`. |
| 6 | `_write` | Writes the rejected report to disk normally. The JSON file contains `version_diff: null`, `findings: []`, and `summary.overall_verdict: "rejected"`. |

**Rationale:** The caller always receives a valid, serializable
`RegressionReport`. The rejection reason is encoded in the report
(`compatibility_status`, `compatibility_warnings`), not communicated via
exceptions. This is essential for CI/CD pipelines, audit trails, and
programmatic consumers that need a consistent output artifact regardless
of outcome.

### 5.3 COMPARABLE_WITH_WARNINGS Path

Identical to the normal path. Warnings are carried forward at every stage:
- DM-2 emits SOFT_WARNING / HARD_WARNING issues → `CompatibilityResult.issues`
- DM-3 filters non-HARD_FAILURE messages → `VersionDiff.compatibility_warnings`
- DM-5 extracts warnings → `RegressionReport.compatibility_warnings`

The pipeline does not inspect or act on warnings — they pass through
transparently.

---

## 6. Config Wiring Table

Exact mapping of `RegressionConfig` fields to downstream function parameters:

| `RegressionConfig` field | Wired to | Target parameter | Notes |
|---|---|---|---|
| `report_a_path` | `_load_reports` | `config.report_a_path` | Read for RunReport A JSON. Also passed through to `generate_report()` via `config` for inclusion in the report. |
| `report_b_path` | `_load_reports` | `config.report_b_path` | Read for RunReport B JSON. Also passed through to `generate_report()`. |
| `output_dir` | `_write` | `output_dir` | Passed to `write_report(report, output_dir)`. |
| `delta_tolerance` | `_compare` | `compare_runs(delta_tolerance=...)` | Minimum absolute delta to classify as changed. |
| `include_cases` | `_compare` | `compare_runs(include_cases=...)` | Whether to produce per-case deltas. |
| `max_case_findings` | `_compare` | `compare_runs(max_case_deltas=...)` | **Name differs.** Config field is `max_case_findings` (analyzer's perspective); comparator parameter is `max_case_deltas`. Same concept — cap on case-level output items. |
| `quality_regression_threshold` | `_analyze`, `_assemble` | via `config` | Used by `analyze_diff()` for severity classification; captured in `generate_report()` config snapshot. |
| `quality_critical_threshold` | `_analyze`, `_assemble` | via `config` | Same as above. |
| `pass_rate_warning_threshold` | `_analyze`, `_assemble` | via `config` | Same as above. |
| `pass_rate_critical_threshold` | `_analyze`, `_assemble` | via `config` | Same as above. |
| `per_metric_thresholds` | `_analyze`, `_assemble` | via `config` | Same as above. |
| `fail_on_critical` | **NOT wired** | — | This is a CLI behavior flag. The pipeline does not inspect findings to decide exit codes. The caller (CLI or test harness) checks `report.summary.critical_count` after `run()` returns. |
| `severity_profile` | `_assemble` | via `config` | Captured in config_snapshot. No behavioral effect in MVP. |

---

## 7. Exact Control Flow — `run()` Pseudocode

```python
def run(self) -> RegressionReport:
    logger.info("=== Regression pipeline starting ===")
    logger.info("Report A: %s", self._config.report_a_path)
    logger.info("Report B: %s", self._config.report_b_path)
    logger.info("Output:   %s", self._config.output_dir)

    # Step 1: Load RunReports from disk
    logger.info("Step 1/6: Loading RunReports...")
    report_a, report_b = self._load_reports(self._config)
    logger.info("  Loaded A: run_id=%s, cases=%d",
                report_a.run_id, len(report_a.results))
    logger.info("  Loaded B: run_id=%s, cases=%d",
                report_b.run_id, len(report_b.results))

    # Step 2: Compatibility validation
    logger.info("Step 2/6: Validating compatibility...")
    comp_result = self._validate(report_a, report_b)
    logger.info("  Status: %s (%d issues)",
                comp_result.status.value, len(comp_result.issues))

    # Step 3: Pairwise comparison
    logger.info("Step 3/6: Comparing runs...")
    diff = self._compare(report_a, report_b, comp_result, self._config)
    logger.info("  Common cases: %d, comparison mode: %s",
                len(diff.common_case_ids), diff.comparison_mode.value)

    # Step 4: Finding extraction
    logger.info("Step 4/6: Analyzing differences...")
    findings = self._analyze(diff, self._config)
    logger.info("  Findings: %d", len(findings))

    # Step 5: Report assembly
    logger.info("Step 5/6: Assembling report...")
    report = self._assemble(diff, findings, comp_result, self._config)
    logger.info("  Run ID: %s, verdict: %s",
                report.run_id, report.summary.overall_verdict)

    # Step 6: Write to disk
    logger.info("Step 6/6: Writing report...")
    written_path = self._write(report, self._config.output_dir)
    logger.info("  Written: %s", written_path)

    logger.info("=== Regression pipeline complete: %s ===", report.run_id)
    return report
```

**Key properties of this control flow:**

1. **Linear — no branching.** All six steps execute unconditionally. There is
   no `if comp_result.status == REJECTED` check in `run()`. The REJECTED path
   is handled transparently by DM-3 and DM-5.

2. **Every step logs at INFO level.** This ensures observability in production
   without requiring callback infrastructure. Each log line includes the step
   number (N/6) so progress is visible even in truncated log output.

3. **No try/except around steps 2–6.** Errors from DM-2/3/4/5 propagate
   unmodified. They indicate bugs in those modules (not user-correctable
   input errors) and should surface as tracebacks.

4. **The `diff` from step 3 always has identity populated.** Even when
   REJECTED, DM-3 populates `report_a_run_id`, `report_b_run_id`, etc. This
   ensures DM-5 can read identity fields in both paths.

---

## 8. Verified Source Field Mappings

### 8.1 RegressionConfig → pipeline reads

| Pipeline reads | Source field (verified) | Used by |
|---|---|---|
| `config.report_a_path` | `RegressionConfig.report_a_path: str` | `_load_reports` |
| `config.report_b_path` | `RegressionConfig.report_b_path: str` | `_load_reports` |
| `config.output_dir` | `RegressionConfig.output_dir: str` | `_write` |
| `config.delta_tolerance` | `RegressionConfig.delta_tolerance: float` | `_compare` |
| `config.include_cases` | `RegressionConfig.include_cases: bool` | `_compare` |
| `config.max_case_findings` | `RegressionConfig.max_case_findings: int` | `_compare` (as `max_case_deltas`) |
| `config.quality_regression_threshold` | `RegressionConfig.quality_regression_threshold: float` | passed through to `_analyze`, `_assemble` via `config` |
| `config.quality_critical_threshold` | `RegressionConfig.quality_critical_threshold: float` | passed through to `_analyze`, `_assemble` via `config` |
| `config.pass_rate_warning_threshold` | `RegressionConfig.pass_rate_warning_threshold: float` | passed through to `_analyze`, `_assemble` via `config` |
| `config.pass_rate_critical_threshold` | `RegressionConfig.pass_rate_critical_threshold: float` | passed through to `_analyze`, `_assemble` via `config` |
| `config.per_metric_thresholds` | `RegressionConfig.per_metric_thresholds: Dict[str, float]` | passed through to `_analyze`, `_assemble` via `config` |
| `config.severity_profile` | `RegressionConfig.severity_profile: str` | passed through to `_assemble` via `config` |
| `config.fail_on_critical` | `RegressionConfig.fail_on_critical: bool` | **NOT read by pipeline** — caller responsibility |

### 8.2 Pipeline passes to downstream modules (verified parameter names)

**To `CompatibilityValidator.validate()`:**

| Pipeline provides | Target parameter (verified) | Type |
|---|---|---|
| `report_a` | `report_a: RunReport` | positional |
| `report_b` | `report_b: RunReport` | positional |

**To `compare_runs()`:**

| Pipeline provides | Target parameter (verified) | Type |
|---|---|---|
| `report_a` | `baseline_report: RunReport` | positional |
| `report_b` | `current_report: RunReport` | positional |
| `comp_result` | `compatibility_result: Optional[CompatibilityResult]` | positional |
| `config.delta_tolerance` | `delta_tolerance: float` | keyword-only |
| `config.include_cases` | `include_cases: bool` | keyword-only |
| `config.max_case_findings` | `max_case_deltas: Optional[int]` | keyword-only |

**To `analyze_diff()`:**

| Pipeline provides | Target parameter (verified) | Type |
|---|---|---|
| `diff` | `diff: VersionDiff` | positional |
| `config` | `config: RegressionConfig` | positional |

**To `generate_report()`:**

| Pipeline provides | Target parameter (verified) | Type |
|---|---|---|
| `diff` | `diff: VersionDiff` | positional |
| `findings` | `findings: list[RegressionFinding]` | positional |
| `comp` (compatibility result) | `compatibility: CompatibilityResult` | positional |
| `config` | `config: RegressionConfig` | positional |

**To `write_report()`:**

| Pipeline provides | Target parameter (verified) | Type |
|---|---|---|
| `report` | `report: RegressionReport` | positional |
| `output_dir` (config.output_dir) | `output_dir: str` | positional |

### 8.3 Pipeline reads from downstream outputs (for logging)

| Pipeline reads | Returned by | Used for |
|---|---|---|
| `comp_result.status` | `CompatibilityValidator.validate()` | log message |
| `len(comp_result.issues)` | `CompatibilityValidator.validate()` | log message |
| `len(diff.common_case_ids)` | `compare_runs()` | log message |
| `diff.comparison_mode` | `compare_runs()` | log message |
| `len(findings)` | `analyze_diff()` | log message |
| `report.run_id` | `generate_report()` | log message, return value |
| `report.summary.overall_verdict` | `generate_report()` | log message |
| `str(written_path)` | `write_report()` | log message |

---

## 9. Edge Cases — Complete Inventory

| # | Edge Case | Behavior |
|---|---|---|
| 1 | **`report_a_path` does not exist** | `_load_reports` raises `RegressionPipelineError` wrapping `FileNotFoundError`. |
| 2 | **`report_b_path` does not exist** | Same as above. Checked independently; if both missing, error reports the first one encountered. |
| 3 | **RunReport file contains invalid JSON** | `_load_reports` raises `RegressionPipelineError` wrapping `json.JSONDecodeError`. |
| 4 | **RunReport file contains valid JSON that is not an object** | `_load_reports` raises `RegressionPipelineError` with message indicating expected object, got array/string/etc. |
| 5 | **RunReport JSON has missing required fields** | `_dict_to_run_report` → `RunReport(**data)` or nested dataclass construction raises `TypeError`. Wrapped in `RegressionPipelineError`. |
| 6 | **RunReport JSON has extra unknown fields** | Dataclass `**kwargs` ignores extra fields silently. No error. (This is Python dataclass behavior — `RunReport` does not forbid unknown fields.) |
| 7 | **Nested dict in JSON is missing keys for dataclass** | e.g., `MetricAggregate(**agg_dict)` where `agg_dict` is missing `mean`. Raises `TypeError`. Wrapped in `RegressionPipelineError`. |
| 8 | **Both RunReports load successfully but have zero cases** | Normal path. DM-2 produces valid `CompatibilityResult`. DM-3 produces `VersionDiff` with empty deltas. DM-4 produces `[]` findings. DM-5 produces report with `verdict="unchanged"`, `confidence="low"`. |
| 9 | **Both RunReports load successfully but have zero metrics** | Same as above. No metric deltas. Compatibility Gate 4 may emit HARD_FAILURE if both have metrics in different names (zero overlap) — but if both truly have no metrics, the gate sees both-empty as a non-rejected degenerate case. |
| 10 | **Compatibility REJECTED** | All six steps execute. DM-3 returns minimal `VersionDiff`. DM-4 returns `[]`. DM-5 produces report with `version_diff=None`, `verdict="rejected"`. Pipeline returns this report normally. |
| 11 | **Compatibility COMPARABLE_WITH_WARNINGS** | Identical to normal path. Warnings flow through all stages transparently. |
| 12 | **`output_dir` does not exist** | `write_report()` calls `Path.mkdir(parents=True, exist_ok=True)`. Directory is created. |
| 13 | **`output_dir` is not writable** | `write_report()` raises `OSError` (permissions). Propagated to `run()` caller. |
| 14 | **Disk full during write** | `write_report()` raises `OSError`. Propagated to `run()` caller. The report object is still returned (write is the last step; the report was already assembled). |
| 15 | **`config.delta_tolerance` is at boundary value (0.0 or 0.5)** | Config validation (`__post_init__`) rejects values outside `(0.0, 0.5)`. If somehow bypassed, `compare_runs` uses the value as-is. |
| 16 | **`config.max_case_findings` is very large (e.g., 10000)** | Passed to `compare_runs(max_case_deltas=10000)`. Comparator produces up to 10000 case deltas. DM-4 applies its own truncation at `config.max_case_findings`. Report may be large but valid. |
| 17 | **`config.max_case_findings` is 0** | Config validation (`__post_init__`) rejects values < 1. If somehow bypassed, DM-4 treats 0 as 1 (defensive). Comparator receives 0 → all cases truncated (empty list). |
| 18 | **`config.include_cases` is False** | Passed to `compare_runs(include_cases=False)`. Comparator returns empty `case_deltas`. DM-4 produces no case findings. Report smaller but valid. |
| 19 | **One RunReport has `results=[]` (empty list)** | Normal. Common cases empty. Only asymmetric case deltas (if the other report has cases). |
| 20 | **Both RunReports have `results=[]`** | Normal. All case deltas empty. No case findings. Compatibility valid (both empty is consistent). |
| 21 | **RunReport has `metadata={}` (no runner_config)** | Normal. Compatibility Gate 5 reads `runner_config` defensively (returns `{}` if missing). No SOFT_WARNINGs about thresholds because both sides return `None`. |
| 22 | **RunReport JSON contains very large arrays (10k+ results)** | Loaded normally. Memory usage is the caller's concern. The pipeline does not impose limits. |
| 23 | **Exception from DM-2/3/4/5 (bug in downstream module)** | Propagated unmodified to caller. Not wrapped in `RegressionPipelineError`. These are developer bugs, not user errors. |
| 24 | **`RegressionConfig` fields modified between `__init__` and `run()`** | The pipeline reads `self._config` fields lazily in `run()`. If the caller mutates the config object between construction and `run()`, the pipeline uses the mutated values. This is documented caller-beware behavior (config is not frozen). |
| 25 | **Concurrent pipeline runs with same `output_dir`** | No built-in locking. Two concurrent runs write to different filenames (`regression_report_{unique_run_id}.json`) so they don't collide on files. However, `mkdir(exist_ok=True)` is safe concurrently. |
| 26 | **RunReport file encoding is not UTF-8** | `Path.read_text(encoding="utf-8")` raises `UnicodeDecodeError`. Caught by the `OSError` handler in `_load_reports` and wrapped in `RegressionPipelineError`. |

---

## 10. Architecture Boundary Analysis

### 10.1 Allowed imports (exact list)

```python
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from evaluation.regression.analyzer import analyze_diff
from evaluation.regression.comparator import compare_runs
from evaluation.regression.compatibility import CompatibilityValidator
from evaluation.regression.config import RegressionConfig
from evaluation.regression.models import (
    CompatibilityResult,
    RegressionFinding,
    RegressionReport,
    VersionDiff,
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

Note: The runner model imports (`CategoryBreakdown`, `DifficultyBreakdown`,
`EvaluationResult`, `ExecutionMetadata`, `FailureBreakdown`, `MetricAggregate`,
`MetricScore`, `RunReport`) are needed **only** for `_dict_to_run_report` which
constructs nested dataclass instances from JSON dicts. The pipeline's
orchestration methods (`_validate`, `_compare`, `_analyze`, `_assemble`,
`_write`) do not use these types directly — they pass `RunReport` objects
returned by `_load_reports`.

`logger` is a module-level logger:
```python
logger = logging.getLogger(__name__)
```

### 10.2 Forbidden imports

| Module | Reason |
|---|---|
| `evaluation.benchmark.*` | Layer boundary: pipeline loads RunReport JSON, not benchmark data. |
| `evaluation.metrics.*` | Layer boundary: metrics are consumed via runner aggregates in the RunReport. |
| `evaluation.calibration.*` | Layer boundary: calibration is a separate subsystem. |
| `evaluation.runner.pipeline` | Layer boundary: runner pipeline produces RunReports; regression pipeline consumes them. No circular dependency. |
| `evaluation.runner.executor` | Layer boundary: pipeline does not execute cases. |
| `evaluation.runner.loader` | Layer boundary: pipeline loads RunReport JSON, not datasets. |
| `evaluation.regression.comparator` (private helpers) | The pipeline imports only the public `compare_runs` function. Private helpers (`_build_*`, `_derive_*`, `_extract_*`) are NOT imported. |
| `evaluation.regression.analyzer` (private helpers) | The pipeline imports only the public `analyze_diff` function. Private helpers (`_analyze_*`, `_make_finding`, `_sort_findings`) are NOT imported. |
| `evaluation.regression.reporter` (private helpers) | The pipeline imports only the public `generate_report` and `write_report` functions. Private helpers (`_build_*`, `_determine_*`, `_serialize_*`, `_r4`) are NOT imported. |
| `evaluation.regression.compatibility` (private helpers) | The pipeline imports only the public `CompatibilityValidator` class. Private methods (`_gate_*`, `_derive_*`, `_compute_*`, `_parse_*`) are NOT called directly. |

### 10.3 Dependency graph position

```
regression/models.py   (leaf — stdlib only)
regression/config.py   (leaf — stdlib only)
runner/models.py       (leaf — stdlib only)
        ▲
        │
regression/compatibility.py  ─── imports models + runner/models
regression/comparator.py     ─── imports models + runner/models
regression/analyzer.py       ─── imports models + config
regression/reporter.py       ─── imports models + config
        ▲
        │
regression/pipeline.py  ─── imports all four modules above + config + runner/models
        ▲
        │
    CLI / test harness / caller
```

The pipeline sits at the top of the regression dependency graph. It depends on
every DM module and wires them together. It is the only module with visibility
across the entire subsystem.

---

## 11. Logging Specification

The pipeline uses Python's `logging` module with a module-level logger. All
log messages are at `INFO` level (start/end of run, step completion) or
`DEBUG` level (internal details if added later).

| Log event | Level | Message pattern |
|---|---|---|
| Pipeline start | `INFO` | `"=== Regression pipeline starting ==="` |
| Config paths | `INFO` | `"Report A: {path}"` / `"Report B: {path}"` / `"Output: {path}"` |
| Step 1 complete | `INFO` | `"  Loaded A: run_id={id}, cases={n}"` |
| Step 2 complete | `INFO` | `"  Status: {status} ({n} issues)"` |
| Step 3 complete | `INFO` | `"  Common cases: {n}, comparison mode: {mode}"` |
| Step 4 complete | `INFO` | `"  Findings: {n}"` |
| Step 5 complete | `INFO` | `"  Run ID: {id}, verdict: {verdict}"` |
| Step 6 complete | `INFO` | `"  Written: {path}"` |
| Pipeline end | `INFO` | `"=== Regression pipeline complete: {run_id} ==="` |

No `WARNING` or `ERROR` log messages are emitted by the pipeline. Errors
either propagate as exceptions or are encoded in the report.

---

## 12. File Output Behavior

The pipeline itself does NOT write files. DM-5's `write_report()` is the sole
I/O boundary. However, the pipeline controls **when** writing happens (always
the last step) and **with what directory** (`config.output_dir`).

**Written file path:** `{config.output_dir}/regression_report_{report.run_id}.json`

**File content:** Valid JSON conforming to the structure defined in DM-5 §10.

**Directory creation:** `write_report()` creates `output_dir` if it does not
exist (`mkdir(parents=True, exist_ok=True)`).

**Overwrite behavior:** Each `run()` call generates a unique `run_id` (via
DM-5's `uuid.uuid4().hex[:8]`), so the filename is unique. Repeated calls
with the same `output_dir` produce distinct files.

---

## 13. Test Plan

**File:** `backend/tests/test_regression/test_pipeline.py`

### 13.1 Test fixtures / helpers

Tests use the same `_make_report()` factory pattern established in
`test_compatibility.py` and `test_comparator.py`:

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

def _make_config(
    *,
    report_a_path: str = "",
    report_b_path: str = "",
    output_dir: str = "",
    quality_regression_threshold: float = 0.08,
    quality_critical_threshold: float = 0.15,
    pass_rate_warning_threshold: float = 0.10,
    pass_rate_critical_threshold: float = 0.20,
    per_metric_thresholds: dict | None = None,
    delta_tolerance: float = 0.01,
    include_cases: bool = True,
    max_case_findings: int = 50,
) -> RegressionConfig:
    ...

def _write_report_json(
    tmp_path: Path,
    report: RunReport,
    filename: str = "run_report.json",
) -> str:
    """Serialize a RunReport to JSON for _load_reports tests.

    Uses the same structure that _dict_to_run_report expects.
    Writes to tmp_path and returns the file path string.
    """
    ...
```

For tests that exercise `_load_reports`, `_write_report_json` serializes a
`RunReport` to a JSON dict compatible with `_dict_to_run_report`. The exact
serialization format mirrors DM-5's serialization in reverse: nested
dataclasses become nested dicts, `Optional` fields become `null` when `None`.

### 13.2 Test cases

| Test ID | Test Name | What It Verifies |
|---|---|---|
| **Construction (T-01..T-03)** |||
| T-01 | `test_pipeline_construction` | `RegressionPipeline(config)` succeeds with valid config |
| T-02 | `test_pipeline_stores_config` | `pipeline._config` is the same object |
| T-03 | `test_pipeline_construction_no_validation` | No filesystem access during `__init__` |
| **`_load_reports` — Success (T-04..T-07)** |||
| T-04 | `test_load_reports_both_valid` | Two valid JSON files → two RunReport objects returned |
| T-05 | `test_load_reports_run_id_preserved` | `report.run_id` matches the JSON content |
| T-06 | `test_load_reports_nested_metric_aggregates` | `MetricAggregate` constructed with correct `mean`, `stddev`, etc. |
| T-07 | `test_load_reports_nested_evaluation_results` | `EvaluationResult` list constructed with correct `case_id`, scores |
| **`_load_reports` — FileNotFoundError (T-08..T-10)** |||
| T-08 | `test_load_reports_file_a_not_found` | `RegressionPipelineError` raised, message mentions path A |
| T-09 | `test_load_reports_file_b_not_found` | `RegressionPipelineError` raised, message mentions path B |
| T-10 | `test_load_reports_original_error_preserved` | `err.original_error` is the original `FileNotFoundError` |
| **`_load_reports` — Invalid JSON (T-11..T-13)** |||
| T-11 | `test_load_reports_malformed_json` | `RegressionPipelineError` wrapping `JSONDecodeError` |
| T-12 | `test_load_reports_json_array_not_object` | JSON array `[...]` → `RegressionPipelineError` with type info |
| T-13 | `test_load_reports_original_json_error_preserved` | `err.original_error` is the `JSONDecodeError` |
| **`_load_reports` — Incompatible Structure (T-14..T-16)** |||
| T-14 | `test_load_reports_missing_required_field` | `TypeError` from `MetricAggregate(**{})` → wrapped in `RegressionPipelineError` |
| T-15 | `test_load_reports_wrong_type_for_nested_field` | e.g., `quality_aggregates` is a list, not a dict → error |
| T-16 | `test_load_reports_empty_json_object` | `{}` → RunReport with all defaults (valid) |
| **`_dict_to_run_report` — Detailed (T-17..T-22)** |||
| T-17 | `test_dict_to_run_report_scalar_fields` | All scalar fields (run_id, timestamp, etc.) mapped correctly |
| T-18 | `test_dict_to_run_report_quality_aggregates` | `quality_aggregates` dict → `Dict[str, MetricAggregate]` |
| T-19 | `test_dict_to_run_report_diagnostic_aggregates` | `diagnostic_aggregates` dict → `Dict[str, MetricAggregate]` |
| T-20 | `test_dict_to_run_report_results_list` | `results` list → `List[EvaluationResult]` with nested `MetricScore` |
| T-21 | `test_dict_to_run_report_breakdowns` | `by_category`, `by_difficulty`, `failure_breakdown` constructed correctly |
| T-22 | `test_dict_to_run_report_optional_fields_none` | `benchmark_name=None`, `content_hash=None` → `None` in RunReport |
| **`run()` — Normal Path (T-23..T-30)** |||
| T-23 | `test_run_normal_path_returns_report` | Two compatible reports → `RegressionReport` returned |
| T-24 | `test_run_version_diff_populated` | `report.version_diff is not None` when COMPARABLE |
| T-25 | `test_run_findings_populated` | `report.findings` contains finding objects when deltas cross thresholds |
| T-26 | `test_run_summary_verdict_not_rejected` | `report.summary.overall_verdict != "rejected"` for compatible reports |
| T-27 | `test_run_compatibility_status_comparable` | `report.compatibility_status == "comparable"` |
| T-28 | `test_run_config_snapshot_present` | `report.config_snapshot` contains threshold fields |
| T-29 | `test_run_output_file_written` | File exists at `output_dir/regression_report_{run_id}.json` |
| T-30 | `test_run_output_file_valid_json` | Written file is valid JSON, can be parsed back |
| **`run()` — REJECTED Path (T-31..T-36)** |||
| T-31 | `test_run_rejected_returns_report` | Reports with different benchmark names → still returns `RegressionReport` |
| T-32 | `test_run_rejected_version_diff_none` | `report.version_diff is None` |
| T-33 | `test_run_rejected_findings_empty` | `report.findings == []` |
| T-34 | `test_run_rejected_verdict` | `report.summary.overall_verdict == "rejected"` |
| T-35 | `test_run_rejected_confidence_low` | `report.summary.verdict_confidence == "low"` |
| T-36 | `test_run_rejected_output_file_written` | Rejected report still written to disk |
| **`run()` — COMPARABLE_WITH_WARNINGS (T-37..T-39)** |||
| T-37 | `test_run_warnings_path_returns_report` | Reports with SOFT_WARNING issues → normal report |
| T-38 | `test_run_warnings_carried_forward` | `report.compatibility_warnings` is non-empty |
| T-39 | `test_run_warnings_status_string` | `report.compatibility_status == "comparable_with_warnings"` |
| **`RegressionPipelineError` (T-40..T-43)** |||
| T-40 | `test_error_message_contains_path` | Error message includes the file path that failed |
| T-41 | `test_error_original_error_file_not_found` | `err.original_error` is `FileNotFoundError` |
| T-42 | `test_error_original_error_json_decode` | `err.original_error` is `JSONDecodeError` |
| T-43 | `test_error_is_exception_subclass` | `issubclass(RegressionPipelineError, Exception)` |
| **Integration / Round-Trip (T-44..T-48)** |||
| T-44 | `test_full_round_trip` | Write two RunReports to JSON → pipeline loads them → produces report → report JSON is valid and can be read back |
| T-45 | `test_run_does_not_mutate_config` | `config` fields unchanged after `run()` |
| T-46 | `test_run_idempotent` | Two `run()` calls with same config produce different `run_id`s but equivalent structure |
| T-47 | `test_default_config_values` | `RegressionConfig()` with only paths set → pipeline uses defaults |
| T-48 | `test_logging_emits_expected_messages` | Log messages include "Step N/6" patterns (if caplog used) |
| **Edge Cases (T-49..T-56)** |||
| T-49 | `test_empty_reports_no_cases` | Both RunReports with `results=[]` → valid report with `verdict="unchanged"` |
| T-50 | `test_empty_reports_no_metrics` | Both RunReports with empty aggregates → valid report |
| T-51 | `test_single_case_each` | One case in each report → valid comparison and report |
| T-52 | `test_identical_reports` | Two identical RunReports → `verdict="unchanged"`, all deltas UNCHANGED |
| T-53 | `test_include_cases_false` | `config.include_cases=False` → empty `case_deltas`, no case findings |
| T-54 | `test_max_case_findings_limit` | `config.max_case_findings=5` → DM-3 produces at most 5 case deltas |
| T-55 | `test_os_error_during_write_propagated` | `OSError` from `write_report()` propagates to `run()` caller |
| T-56 | `test_unexpected_error_from_downstream_propagated` | Exception from DM-2/3/4/5 (simulated) → propagates unmodified |

### 13.3 Total: 56 tests

---

## 14. Summary of Design Decisions

1. **Class-based pipeline with six `@staticmethod` helpers**: Matches the
   `CalibrationPipeline` pattern in `calibration/pipeline.py`. Each helper is
   a thin delegation wrapper — the class contains zero business logic. The
   class structure enables future extensions (stage hooks, progress callbacks,
   custom stage replacement) without API breakage.

2. **No branching in `run()` — all six steps always execute**: The REJECTED
   path is handled transparently by DM-3 (returns minimal `VersionDiff`) and
   DM-5 (returns report with `verdict="rejected"`). The pipeline does not
   inspect `comp_result.status`. This keeps the pipeline simple and ensures
   the output artifact always exists.

3. **`_load_reports` is the only method that can raise**: File I/O errors are
   wrapped in `RegressionPipelineError` with the original exception preserved.
   Errors from DM-2/3/4/5 propagate unmodified — they are developer bugs, not
   user-correctable input errors.

4. **`_dict_to_run_report` constructs nested dataclasses explicitly**: Each
   nested type (`MetricAggregate`, `EvaluationResult`, `MetricScore`,
   `ExecutionMetadata`, `CategoryBreakdown`, `DifficultyBreakdown`,
   `FailureBreakdown`) is constructed from its JSON dict representation via
   `**kwargs`. This ensures downstream code receives proper types, not raw
   dicts. This is the most verbose part of the pipeline but is necessary for
   correctness — downstream DM-2 through DM-5 access `.mean`, `.case_id`,
   `.passed` etc. and would fail on raw dicts.

5. **`config.max_case_findings` wires to `compare_runs(max_case_deltas=...)`**:
   The config field name reflects the analyzer's perspective ("findings"),
   while the comparator parameter is named "deltas". They are the same concept
   — a cap on case-level output items. The pipeline maps between them. This
   avoids renaming either the config field (stable API) or the comparator
   parameter (DM-3's design contract).

6. **`config.fail_on_critical` is NOT read**: This is a CLI behavior flag.
   The pipeline always returns the report. The caller checks
   `report.summary.critical_count > 0` and decides the exit code. This keeps
   the pipeline focused on orchestration and the CLI focused on behavior.

7. **`output_dir` passed to DM-5, not used by pipeline directly**: The
   pipeline does not create directories or write files. It delegates all I/O
   to DM-5's `write_report()`. This keeps the I/O boundary in exactly one
   module.

8. **`RegressionPipelineError` preserves the original exception**: The
   `original_error` attribute allows callers to inspect the underlying
   `FileNotFoundError` or `json.JSONDecodeError` for programmatic error
   handling, while the message string provides a user-facing description.

9. **Logging at INFO level for all step completions**: The pipeline logs
   progress with step numbers (1/6 through 6/6) and key metrics (case count,
   issue count, verdict). This provides observability without requiring
   callback infrastructure.

10. **No new public models**: All output types (`RegressionReport`,
    `RegressionFinding`, `VersionDiff`, `CompatibilityResult`) already exist
    in `regression/models.py`. `RegressionPipelineError` is the only new type.

11. **`__init__.py` modification is minimal**: Two new exports added to the
    existing `__all__` list. No existing exports removed or renamed.

12. **File naming mirrors calibration convention**: The pipeline produces
    `regression_report_{run_id}.json`, matching the pattern
    `calibration_report_{run_id}.json` from the calibration subsystem.
    Consistent artifact naming across the evaluation system.
