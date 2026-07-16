"""DM-6 Pipeline Orchestration — Pipeline.

Orchestrates a regression analysis run end-to-end: loads two RunReport
JSON files from disk, feeds them through DM-2 (compatibility validation),
DM-3 (comparator), DM-4 (analyzer), and DM-5 (reporter), and writes the
final RegressionReport to disk.

Design source: ``DM-6_DESIGN.md`` (approved by Design Authority).

Properties (per §1, §24):
    - The only module that performs file read I/O in the regression subsystem.
    - The only module that instantiates CompatibilityValidator.
    - The only module that wires RegressionConfig fields into downstream
      function parameters.
    - A class with a single public method: run().
    - Stateless beyond storing the config reference.

Public API:
    RegressionPipeline(config)
    RegressionPipeline.run() -> RegressionReport
    RegressionPipelineError
"""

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

logger = logging.getLogger(__name__)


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
                report = RegressionPipeline._dict_to_run_report(raw_dict)
            except TypeError as e:
                raise RegressionPipelineError(
                    f"RunReport structure incompatible in file: {path}: {e}",
                    original_error=e,
                ) from e

            reports.append(report)

        return (reports[0], reports[1])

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
        quality_aggregates = {}
        q_aggs = data.get("quality_aggregates", {})
        if not isinstance(q_aggs, dict):
            raise TypeError(f"quality_aggregates must be dict, got {type(q_aggs).__name__}")
        for name, agg_dict in q_aggs.items():
            quality_aggregates[name] = MetricAggregate(**agg_dict)

        diagnostic_aggregates = {}
        d_aggs = data.get("diagnostic_aggregates", {})
        if not isinstance(d_aggs, dict):
            raise TypeError(f"diagnostic_aggregates must be dict, got {type(d_aggs).__name__}")
        for name, agg_dict in d_aggs.items():
            diagnostic_aggregates[name] = MetricAggregate(**agg_dict)

        results = []
        for r_dict in data.get("results", []):
            q_scores = {}
            for name, ms_dict in r_dict.get("quality_scores", {}).items():
                ms_dict = dict(ms_dict)
                ms_dict.setdefault("metric_name", name)
                q_scores[name] = MetricScore(**ms_dict)
            d_scores = {}
            for name, ms_dict in r_dict.get("diagnostic_scores", {}).items():
                ms_dict = dict(ms_dict)
                ms_dict.setdefault("metric_name", name)
                ms_dict.setdefault("category", "diagnostic")
                d_scores[name] = MetricScore(**ms_dict)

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

        by_category = []
        for cb_dict in data.get("by_category", []):
            by_category.append(CategoryBreakdown(**cb_dict))

        by_difficulty = []
        for db_dict in data.get("by_difficulty", []):
            by_difficulty.append(DifficultyBreakdown(**db_dict))

        fb_dict = data.get("failure_breakdown")
        if fb_dict is not None and isinstance(fb_dict, dict):
            failure_breakdown = FailureBreakdown(**fb_dict)
        else:
            failure_breakdown = FailureBreakdown()

        return RunReport(
            run_id=data.get("run_id", ""),
            timestamp=data.get("timestamp", ""),
            dataset_path=data.get("dataset_path", ""),
            benchmark_name=data.get("benchmark_name"),
            benchmark_version=data.get("benchmark_version"),
            content_hash_verified=data.get("content_hash_verified"),
            schema_version=data.get("schema_version", "1.0"),
            content_hash=data.get("content_hash"),
            cases_total=data.get("cases_total", 0),
            cases_run=data.get("cases_run", 0),
            cases_errored=data.get("cases_errored", 0),
            cases_passed=data.get("cases_passed", 0),
            cases_failed=data.get("cases_failed", 0),
            quality_aggregates=quality_aggregates,
            diagnostic_aggregates=diagnostic_aggregates,
            quality_combined_mean=data.get("quality_combined_mean", 0.0),
            quality_combined_stddev=data.get("quality_combined_stddev", 0.0),
            results=results,
            errors=data.get("errors", []),
            by_category=by_category,
            by_difficulty=by_difficulty,
            failure_breakdown=failure_breakdown,
            metadata=data.get("metadata", {}),
        )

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
        validator = CompatibilityValidator()
        return validator.validate(report_a, report_b)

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
        return compare_runs(
            baseline_report=report_a,
            current_report=report_b,
            compatibility_result=comp_result,
            delta_tolerance=config.delta_tolerance,
            include_cases=config.include_cases,
            max_case_deltas=config.max_case_findings,
        )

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
        return analyze_diff(diff, config)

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
        return generate_report(
            diff=diff,
            findings=findings,
            compatibility=comp,
            config=config,
        )

    @staticmethod
    def _write(report: RegressionReport, output_dir: str) -> str:
        """Write the regression report to disk.

        Thin wrapper — delegates entirely to ``write_report(report, output_dir)``.
        Returns the absolute path to the written file.
        """
        return write_report(report, output_dir)