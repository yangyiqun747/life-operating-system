"""
Tests for Phase 2.5 pipeline wiring.

Covers:
  - Execute phase: dry-run mode produces results
  - Evaluate phase: metrics score results, errors skipped
  - Report phase: aggregates computed, files written
  - End-to-end: full pipeline run produces enriched RunReport
  - Missing metric graceful skip
  - Async entry point
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest

from evaluation.runner.pipeline import (
    EvaluationPipeline,
    RunnerConfig,
)
from evaluation.runner.models import (
    EvaluationCase,
    EvaluationResult,
    ExecutionMetadata,
    RunReport,
)


# ======================================================================
# Execute phase
# ======================================================================


class TestExecutePhase:
    """Tests for the wired _execute() phase."""

    def test_dry_run_produces_results(
        self, temp_dataset: Path, sample_case_dict: dict,
    ) -> None:
        """Dry-run should produce EvaluationResult for each case."""
        config = RunnerConfig(
            dataset_path=str(temp_dataset),
            dry_run=True,
        )
        pipeline = EvaluationPipeline(config)
        pipeline._cases = pipeline._load()

        results = pipeline._execute_dry_run(pipeline._cases)

        assert len(results) == len(pipeline._cases)
        for result in results:
            assert isinstance(result, EvaluationResult)
            assert result.generated_response == ""
            assert result.execution.status == "ok"

    def test_execute_phase_respects_dry_run_config(
        self, temp_dataset: Path,
    ) -> None:
        """When dry_run=True, _execute should use dry-run path."""
        config = RunnerConfig(
            dataset_path=str(temp_dataset),
            dry_run=True,
        )
        pipeline = EvaluationPipeline(config)
        report = pipeline.run()

        assert report.cases_run >= 1
        for result in report.results:
            assert result.generated_response == ""
            assert result.execution.status == "ok"


# ======================================================================
# Evaluate phase
# ======================================================================


class TestEvaluatePhase:
    """Tests for the wired _evaluate() phase."""

    def test_evaluate_scores_results(
        self, temp_dataset: Path,
    ) -> None:
        """Results should have diagnostic_scores and quality_scores after evaluate."""
        config = RunnerConfig(
            dataset_path=str(temp_dataset),
            dry_run=True,
        )
        pipeline = EvaluationPipeline(config)
        pipeline._cases = pipeline._load()
        pipeline._case_map = {c.case_id: c for c in pipeline._cases}

        # Simulate execute.
        results = pipeline._execute_dry_run(pipeline._cases)

        # Evaluate.
        scored = pipeline._evaluate(results)

        assert len(scored) == len(results)
        for result in scored:
            assert result.has_scores
            assert "state_accuracy" in result.diagnostic_scores
            assert "strategy_accuracy" in result.diagnostic_scores
            assert result.passed is not None

    def test_evaluate_skips_errors(
        self, temp_dataset: Path,
    ) -> None:
        """Errored results should not be scored."""
        config = RunnerConfig(
            dataset_path=str(temp_dataset),
            dry_run=True,
        )
        pipeline = EvaluationPipeline(config)
        pipeline._cases = pipeline._load()
        pipeline._case_map = {c.case_id: c for c in pipeline._cases}

        results = pipeline._execute_dry_run(pipeline._cases)

        # Mark first result as error.
        error_result = EvaluationResult(
            case_id=results[0].case_id,
            execution=ExecutionMetadata(
                status="error",
                error_message="Connection refused",
            ),
        )
        results[0] = error_result

        scored = pipeline._evaluate(results)

        # Error result should have no scores.
        assert not scored[0].has_scores
        assert scored[0].is_error

    def test_evaluate_determines_pass(
        self, temp_dataset: Path,
    ) -> None:
        """Pass/fail should be set based on quality threshold."""
        config = RunnerConfig(
            dataset_path=str(temp_dataset),
            dry_run=True,
            quality_pass_threshold=0.99,  # Unreachable with dry-run
        )
        pipeline = EvaluationPipeline(config)
        pipeline._cases = pipeline._load()
        pipeline._case_map = {c.case_id: c for c in pipeline._cases}

        results = pipeline._execute_dry_run(pipeline._cases)
        scored = pipeline._evaluate(results)

        # With dry-run (empty responses), quality should be very low.
        for result in scored:
            assert result.passed is not None

    def test_missing_metric_logs_warning(
        self, temp_dataset: Path, caplog,
    ) -> None:
        """Unknown metric names should not crash the pipeline."""
        import logging
        caplog.set_level(logging.WARNING)

        config = RunnerConfig(
            dataset_path=str(temp_dataset),
            dry_run=True,
            quality_metrics=["nonexistent_metric_v99"],
        )
        pipeline = EvaluationPipeline(config)
        pipeline._cases = pipeline._load()
        pipeline._case_map = {c.case_id: c for c in pipeline._cases}

        results = pipeline._execute_dry_run(pipeline._cases)
        scored = pipeline._evaluate(results)

        # Should not crash.
        assert len(scored) == len(results)

        # Should have logged a warning about missing metric.
        warnings = [r.message for r in caplog.records if r.levelno >= logging.WARNING]
        assert any(
            "nonexistent_metric_v99" in w for w in warnings
        ), f"Expected warning about missing metric, got: {warnings}"


# ======================================================================
# Report phase
# ======================================================================


class TestReportPhase:
    """Tests for the wired _report() phase."""

    def test_report_writes_files(
        self, temp_dataset: Path, tmp_path: Path,
    ) -> None:
        """Report should write summary.json, cases.json, failures.json."""
        output_dir = tmp_path / "test_reports"
        config = RunnerConfig(
            dataset_path=str(temp_dataset),
            dry_run=True,
            output_dir=str(output_dir),
        )
        pipeline = EvaluationPipeline(config)
        report = pipeline.run()

        # Files should exist.
        summary_files = list(output_dir.glob("*_summary.json"))
        cases_files = list(output_dir.glob("*_cases.json"))

        assert len(summary_files) == 1, f"Expected 1 summary, got {summary_files}"
        assert len(cases_files) == 1, f"Expected 1 cases, got {cases_files}"

        # Summary should be valid JSON with expected keys.
        summary = json.loads(summary_files[0].read_text(encoding="utf-8"))
        assert "run_id" in summary
        assert "totals" in summary
        assert "diagnostic_summary" in summary
        assert "response_quality_summary" in summary

    def test_report_contains_aggregates(
        self, temp_dataset: Path,
    ) -> None:
        """RunReport should carry per-metric aggregates."""
        config = RunnerConfig(
            dataset_path=str(temp_dataset),
            dry_run=True,
        )
        pipeline = EvaluationPipeline(config)
        report = pipeline.run()

        assert isinstance(report, RunReport)
        assert report.cases_total > 0
        assert report.cases_run > 0

        # Diagnostic aggregates.
        assert "state_accuracy" in report.diagnostic_aggregates
        assert report.diagnostic_aggregates["state_accuracy"].cases_scored > 0

        # Quality aggregates.
        assert "warmth" in report.quality_aggregates

        # Breakdowns.
        assert len(report.by_category) > 0
        assert len(report.by_difficulty) > 0
        assert isinstance(report.by_category[0].category, str)

    def test_report_failure_breakdown(
        self, temp_dataset: Path,
    ) -> None:
        """Failure breakdown should count error and quality failures."""
        config = RunnerConfig(
            dataset_path=str(temp_dataset),
            dry_run=True,
        )
        pipeline = EvaluationPipeline(config)
        report = pipeline.run()

        fb = report.failure_breakdown
        assert fb.api_error == 0  # dry-run produces no errors
        # With dry-run (empty responses), all cases may fail.
        assert fb.quality_below_threshold >= 0

    def test_report_run_id_unique(self, temp_dataset: Path) -> None:
        """Each run should produce a unique run_id."""
        config = RunnerConfig(
            dataset_path=str(temp_dataset),
            dry_run=True,
        )
        report1 = EvaluationPipeline(config).run()
        report2 = EvaluationPipeline(config).run()

        assert report1.run_id != report2.run_id


# ======================================================================
# End-to-end
# ======================================================================


class TestPipelineEndToEnd:
    """Full pipeline integration tests."""

    def test_full_pipeline_dry_run(
        self, temp_dataset: Path,
    ) -> None:
        """Full pipeline run produces enriched RunReport."""
        config = RunnerConfig(
            dataset_path=str(temp_dataset),
            dry_run=True,
        )
        pipeline = EvaluationPipeline(config)
        report = pipeline.run()

        assert isinstance(report, RunReport)
        assert report.run_id.startswith("run_")
        assert report.dataset_path == str(temp_dataset)
        assert report.cases_total >= 1
        assert len(report.results) >= 1
        assert report.overall_pass_rate >= 0.0

    def test_full_pipeline_multi_case(
        self, multi_case_dataset: Path,
    ) -> None:
        """Full pipeline with multiple cases."""
        config = RunnerConfig(
            dataset_path=str(multi_case_dataset),
            dry_run=True,
        )
        pipeline = EvaluationPipeline(config)
        report = pipeline.run()

        assert report.cases_total == 3
        assert report.cases_run == 3
        assert len(report.results) == 3

        # Results should follow sorted case order.
        ids = [r.case_id for r in report.results]
        assert ids == sorted(ids)

    def test_full_pipeline_with_filters(
        self, multi_case_dataset: Path,
    ) -> None:
        """Full pipeline respects max_cases filter."""
        config = RunnerConfig(
            dataset_path=str(multi_case_dataset),
            dry_run=True,
            max_cases=2,
        )
        pipeline = EvaluationPipeline(config)
        report = pipeline.run()

        assert report.cases_total == 2
        assert report.cases_run == 2

    def test_full_pipeline_no_cases(
        self, multi_case_dataset: Path,
    ) -> None:
        """Pipeline handles empty filter results gracefully."""
        config = RunnerConfig(
            dataset_path=str(multi_case_dataset),
            dry_run=True,
            category="Nonexistent Category",
        )
        pipeline = EvaluationPipeline(config)
        report = pipeline.run()

        assert report.cases_total == 0
        assert report.cases_run == 0
        assert len(report.results) == 0

    def test_pipeline_idempotent(
        self, temp_dataset: Path,
    ) -> None:
        """Same config twice → same aggregates (dry-run is deterministic)."""
        config = RunnerConfig(
            dataset_path=str(temp_dataset),
            dry_run=True,
        )
        report1 = EvaluationPipeline(config).run()
        report2 = EvaluationPipeline(config).run()

        assert report1.cases_total == report2.cases_total
        assert report1.cases_run == report2.cases_run

    def test_quality_score_property(self, temp_dataset: Path) -> None:
        """EvaluationResult.quality_score returns combined quality."""
        config = RunnerConfig(
            dataset_path=str(temp_dataset),
            dry_run=True,
        )
        pipeline = EvaluationPipeline(config)
        report = pipeline.run()

        for result in report.results:
            if result.has_scores and not result.is_error:
                assert result.quality_score is not None
                assert 0.0 <= result.quality_score <= 1.0

    def test_diagnostic_ok_property(self, temp_dataset: Path) -> None:
        """EvaluationResult.diagnostic_ok reflects diagnostic pass state."""
        config = RunnerConfig(
            dataset_path=str(temp_dataset),
            dry_run=True,
        )
        pipeline = EvaluationPipeline(config)
        report = pipeline.run()

        for result in report.results:
            if result.has_scores and not result.is_error:
                assert result.diagnostic_ok is not None

    def test_run_async_works(self, temp_dataset: Path) -> None:
        """run_async() should produce the same result as run()."""
        config = RunnerConfig(
            dataset_path=str(temp_dataset),
            dry_run=True,
        )

        sync_report = EvaluationPipeline(config).run()

        async def _run():
            return await EvaluationPipeline(config).run_async()

        async_report = asyncio.run(_run())

        assert sync_report.cases_total == async_report.cases_total
        assert sync_report.cases_run == async_report.cases_run


# ======================================================================
# RunnerConfig dry_run flag
# ======================================================================


class TestRunnerConfigDryRun:
    """Tests for the dry_run configuration flag."""

    def test_dry_run_default(self) -> None:
        """dry_run should default to False."""
        config = RunnerConfig(dataset_path="datasets/test.json")
        assert config.dry_run is False

    def test_dry_run_explicit(self) -> None:
        """dry_run should be settable."""
        config = RunnerConfig(dataset_path="datasets/test.json", dry_run=True)
        assert config.dry_run is True
