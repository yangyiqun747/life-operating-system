"""
Tests for the evaluation pipeline.

Covers:
  - RunnerConfig defaults
  - Pipeline construction
  - Pipeline run (all phases wired, dry-run for tests)
  - RunReport structure
  - Filtered runs
  - Empty dataset handling
"""

from __future__ import annotations

from pathlib import Path

import pytest

from evaluation.runner.pipeline import (
    EvaluationPipeline,
    RunReport,
    RunnerConfig,
)
from evaluation.runner.models import EvaluationResult


class TestRunnerConfig:
    """RunnerConfig construction and defaults."""

    def test_defaults(self) -> None:
        config = RunnerConfig(dataset_path="datasets/test.json")
        assert config.dataset_path == "datasets/test.json"
        assert config.benchmark is None
        assert config.api_base_url == "http://localhost:8000/api"
        assert config.api_timeout_ms == 30000
        assert "state_accuracy" in config.diagnostic_metrics
        assert "warmth" in config.quality_metrics
        assert config.thresholds == {}
        assert config.output_dir == "reports"
        assert config.category is None
        assert config.difficulty is None
        assert config.max_cases is None
        assert config.quality_pass_threshold == 0.6
        assert config.dry_run is False

    def test_custom_config(self) -> None:
        config = RunnerConfig(
            dataset_path="datasets/v1/batch_01.json",
            api_base_url="http://localhost:9000/api",
            thresholds={"warmth": 0.6},
            max_cases=10,
            quality_pass_threshold=0.7,
        )
        assert config.dataset_path == "datasets/v1/batch_01.json"
        assert config.api_base_url == "http://localhost:9000/api"
        assert config.thresholds["warmth"] == 0.6
        assert config.max_cases == 10
        assert config.quality_pass_threshold == 0.7


class TestRunReport:
    """RunReport structure."""

    def test_defaults(self) -> None:
        report = RunReport()
        assert report.run_id == ""
        assert report.cases_total == 0
        assert report.cases_run == 0
        assert report.cases_errored == 0
        assert report.cases_passed == 0
        assert report.cases_failed == 0
        assert report.results == []
        assert report.errors == []
        assert report.metadata == {}


class TestEvaluationPipeline:
    """Pipeline construction and execution."""

    def test_pipeline_construction(self, temp_dataset: Path) -> None:
        config = RunnerConfig(dataset_path=str(temp_dataset))
        pipeline = EvaluationPipeline(config)
        assert pipeline.config is config
        assert pipeline._cases == []
        assert pipeline._results == []

    def test_pipeline_run_loads_cases(self, temp_dataset: Path) -> None:
        config = RunnerConfig(dataset_path=str(temp_dataset), dry_run=True)
        pipeline = EvaluationPipeline(config)
        report = pipeline.run()

        assert report.cases_total == 1
        assert report.cases_run == 1
        assert report.cases_errored == 0

    def test_pipeline_run_returns_run_report(self, temp_dataset: Path) -> None:
        config = RunnerConfig(dataset_path=str(temp_dataset), dry_run=True)
        pipeline = EvaluationPipeline(config)
        report = pipeline.run()

        assert isinstance(report, RunReport)
        assert report.dataset_path == str(temp_dataset)

    def test_pipeline_results_are_evaluation_results(
        self, temp_dataset: Path,
    ) -> None:
        config = RunnerConfig(dataset_path=str(temp_dataset), dry_run=True)
        pipeline = EvaluationPipeline(config)
        report = pipeline.run()

        assert len(report.results) == 1
        for result in report.results:
            assert isinstance(result, EvaluationResult)
            # Dry-run produces empty strings.
            assert result.generated_response == ""
            assert result.generated_state == ""
            assert result.generated_strategy == ""
            assert result.execution.status == "ok"

    def test_pipeline_with_multi_case_dataset(
        self, multi_case_dataset: Path,
    ) -> None:
        config = RunnerConfig(dataset_path=str(multi_case_dataset), dry_run=True)
        pipeline = EvaluationPipeline(config)
        report = pipeline.run()

        assert report.cases_total == 3
        assert report.cases_run == 3
        assert len(report.results) == 3
        # Results should follow sorted case order.
        ids = [r.case_id for r in report.results]
        assert ids == sorted(ids)

    def test_pipeline_with_max_cases_filter(
        self, multi_case_dataset: Path,
    ) -> None:
        config = RunnerConfig(
            dataset_path=str(multi_case_dataset),
            max_cases=2,
            dry_run=True,
        )
        pipeline = EvaluationPipeline(config)
        report = pipeline.run()

        assert report.cases_total == 2  # filtered
        assert report.cases_run == 2
        assert len(report.results) == 2

    def test_pipeline_with_category_filter(
        self, temp_dataset: Path,
    ) -> None:
        """Filtering by category should work."""
        config = RunnerConfig(
            dataset_path=str(temp_dataset),
            category="Everyday Venting",
            dry_run=True,
        )
        pipeline = EvaluationPipeline(config)
        report = pipeline.run()
        assert report.cases_total == 1

    def test_pipeline_empty_after_filter(
        self, temp_dataset: Path,
    ) -> None:
        """When no cases match filters, run should complete with zero cases."""
        config = RunnerConfig(
            dataset_path=str(temp_dataset),
            category="Nonexistent Category",
            dry_run=True,
        )
        pipeline = EvaluationPipeline(config)
        report = pipeline.run()
        assert report.cases_total == 0
        assert report.cases_run == 0
        assert len(report.results) == 0

    def test_pipeline_file_not_found(self) -> None:
        config = RunnerConfig(dataset_path="nonexistent.json")
        pipeline = EvaluationPipeline(config)
        with pytest.raises(FileNotFoundError):
            pipeline.run()

    def test_pipeline_empty_dataset(self, empty_dataset: Path) -> None:
        config = RunnerConfig(dataset_path=str(empty_dataset))
        pipeline = EvaluationPipeline(config)
        with pytest.raises(Exception):
            pipeline.run()

    def test_pipeline_idempotent(self, temp_dataset: Path) -> None:
        """Running the same pipeline twice should produce consistent results."""
        config = RunnerConfig(dataset_path=str(temp_dataset), dry_run=True)

        pipeline1 = EvaluationPipeline(config)
        report1 = pipeline1.run()

        pipeline2 = EvaluationPipeline(config)
        report2 = pipeline2.run()

        assert report1.cases_total == report2.cases_total
        assert report1.cases_run == report2.cases_run
