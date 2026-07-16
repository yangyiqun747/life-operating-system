"""Tests for DM-6 Pipeline Orchestration.

Design source: ``DM-6_DESIGN.md`` §13 Test Plan.
"""

import json
import pytest
from pathlib import Path
from unittest.mock import patch

from evaluation.regression.config import RegressionConfig
from evaluation.regression.pipeline import (
    RegressionPipeline,
    RegressionPipelineError,
)
from evaluation.runner.models import (
    CategoryBreakdown,
    DifficultyBreakdown,
    EvaluationResult,
    FailureBreakdown,
    MetricAggregate,
    RunReport,
)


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
    content_hash_verified: bool = True,
) -> RunReport:
    return RunReport(
        run_id=run_id,
        timestamp=timestamp,
        benchmark_name=benchmark_name,
        benchmark_version=benchmark_version,
        schema_version=schema_version,
        content_hash_verified=content_hash_verified,
        quality_aggregates=quality_aggregates or {},
        diagnostic_aggregates=diagnostic_aggregates or {},
        quality_combined_mean=quality_combined_mean,
        quality_combined_stddev=quality_combined_stddev,
        by_category=by_category or [],
        by_difficulty=by_difficulty or [],
        failure_breakdown=failure_breakdown or FailureBreakdown(),
        results=results or [],
        cases_total=cases_total,
        cases_run=cases_run,
        cases_errored=cases_errored,
        cases_passed=cases_passed,
        cases_failed=cases_failed,
        metadata=metadata or {},
    )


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
    return RegressionConfig(
        report_a_path=report_a_path,
        report_b_path=report_b_path,
        output_dir=output_dir,
        quality_regression_threshold=quality_regression_threshold,
        quality_critical_threshold=quality_critical_threshold,
        pass_rate_warning_threshold=pass_rate_warning_threshold,
        pass_rate_critical_threshold=pass_rate_critical_threshold,
        per_metric_thresholds=per_metric_thresholds or {},
        delta_tolerance=delta_tolerance,
        include_cases=include_cases,
        max_case_findings=max_case_findings,
    )


def _write_report_json(
    tmp_path: Path,
    report: RunReport,
    filename: str = "run_report.json",
) -> str:
    data = {
        "run_id": report.run_id,
        "timestamp": report.timestamp,
        "dataset_path": report.dataset_path,
        "benchmark_name": report.benchmark_name,
        "benchmark_version": report.benchmark_version,
        "content_hash_verified": report.content_hash_verified,
        "schema_version": report.schema_version,
        "content_hash": report.content_hash,
        "cases_total": report.cases_total,
        "cases_run": report.cases_run,
        "cases_errored": report.cases_errored,
        "cases_passed": report.cases_passed,
        "cases_failed": report.cases_failed,
        "quality_aggregates": {
            name: {
                "mean": agg.mean,
                "stddev": agg.stddev,
                "pass_rate": agg.pass_rate,
                "cases_scored": agg.cases_scored,
            }
            for name, agg in report.quality_aggregates.items()
        },
        "diagnostic_aggregates": {
            name: {
                "mean": agg.mean,
                "stddev": agg.stddev,
                "pass_rate": agg.pass_rate,
                "cases_scored": agg.cases_scored,
            }
            for name, agg in report.diagnostic_aggregates.items()
        },
        "quality_combined_mean": report.quality_combined_mean,
        "quality_combined_stddev": report.quality_combined_stddev,
        "results": [
            {
                "case_id": r.case_id,
                "generated_response": r.generated_response,
                "generated_state": r.generated_state,
                "generated_strategy": r.generated_strategy,
                "execution": {
                    "status": r.execution.status,
                    "latency_ms": r.execution.latency_ms,
                    "turn_count": r.execution.turn_count,
                    "error_message": r.execution.error_message,
                    "model_version": r.execution.model_version,
                } if r.execution else None,
                "diagnostic_scores": {
                    name: {"score": ms.score, "passed": ms.passed, "details": ms.details}
                    for name, ms in r.diagnostic_scores.items()
                },
                "quality_scores": {
                    name: {"score": ms.score, "passed": ms.passed, "details": ms.details}
                    for name, ms in r.quality_scores.items()
                },
                "passed": r.passed,
                "metadata": r.metadata,
            }
            for r in report.results
        ],
        "errors": report.errors,
        "by_category": [
            {
                "category": cb.category,
                "count": cb.count,
                "pass_rate": cb.pass_rate,
                "quality_mean": cb.quality_mean,
                "diagnostic_pass_rate": cb.diagnostic_pass_rate,
            }
            for cb in report.by_category
        ],
        "by_difficulty": [
            {
                "difficulty": db.difficulty,
                "count": db.count,
                "pass_rate": db.pass_rate,
                "quality_mean": db.quality_mean,
            }
            for db in report.by_difficulty
        ],
        "failure_breakdown": {
            "quality_below_threshold": report.failure_breakdown.quality_below_threshold,
            "metric_failures": report.failure_breakdown.metric_failures,
            "diagnostic_misaligned": report.failure_breakdown.diagnostic_misaligned,
            "api_error": report.failure_breakdown.api_error,
        },
        "metadata": report.metadata,
    }
    file_path = tmp_path / filename
    file_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return str(file_path)


class TestConstruction:
    def test_pipeline_construction(self) -> None:
        config = _make_config()
        pipeline = RegressionPipeline(config)
        assert pipeline is not None

    def test_pipeline_stores_config(self) -> None:
        config = _make_config()
        pipeline = RegressionPipeline(config)
        assert pipeline._config is config

    def test_pipeline_construction_no_validation(self) -> None:
        config = _make_config(report_a_path="/nonexistent/path.json")
        RegressionPipeline(config)


class TestLoadReportsSuccess:
    def test_load_reports_both_valid(self, tmp_path: Path) -> None:
        report_a = _make_report(run_id="run-a")
        report_b = _make_report(run_id="run-b")
        path_a = _write_report_json(tmp_path, report_a, "report_a.json")
        path_b = _write_report_json(tmp_path, report_b, "report_b.json")

        config = _make_config(report_a_path=path_a, report_b_path=path_b)
        loaded_a, loaded_b = RegressionPipeline._load_reports(config)

        assert isinstance(loaded_a, RunReport)
        assert isinstance(loaded_b, RunReport)

    def test_load_reports_run_id_preserved(self, tmp_path: Path) -> None:
        report_a = _make_report(run_id="unique-run-id-a")
        report_b = _make_report(run_id="unique-run-id-b")
        path_a = _write_report_json(tmp_path, report_a, "report_a.json")
        path_b = _write_report_json(tmp_path, report_b, "report_b.json")

        config = _make_config(report_a_path=path_a, report_b_path=path_b)
        loaded_a, loaded_b = RegressionPipeline._load_reports(config)

        assert loaded_a.run_id == "unique-run-id-a"
        assert loaded_b.run_id == "unique-run-id-b"

    def test_load_reports_nested_metric_aggregates(self, tmp_path: Path) -> None:
        report = _make_report(
            quality_aggregates={
                "warmth": MetricAggregate(mean=0.85, stddev=0.1, pass_rate=0.8, cases_scored=100),
            }
        )
        path = _write_report_json(tmp_path, report, "report.json")
        config = _make_config(report_a_path=path, report_b_path=path)

        loaded_a, _ = RegressionPipeline._load_reports(config)

        assert "warmth" in loaded_a.quality_aggregates
        agg = loaded_a.quality_aggregates["warmth"]
        assert agg.mean == 0.85
        assert agg.stddev == 0.1
        assert agg.pass_rate == 0.8
        assert agg.cases_scored == 100

    def test_load_reports_nested_evaluation_results(self, tmp_path: Path) -> None:
        result = EvaluationResult(case_id="CASE-001", passed=True)
        report = _make_report(results=[result])
        path = _write_report_json(tmp_path, report, "report.json")
        config = _make_config(report_a_path=path, report_b_path=path)

        loaded_a, _ = RegressionPipeline._load_reports(config)

        assert len(loaded_a.results) == 1
        assert loaded_a.results[0].case_id == "CASE-001"
        assert loaded_a.results[0].passed is True


class TestLoadReportsFileNotFound:
    def test_load_reports_file_a_not_found(self) -> None:
        config = _make_config(
            report_a_path="/nonexistent/path_a.json",
            report_b_path="/nonexistent/path_b.json",
        )
        with pytest.raises(RegressionPipelineError) as exc_info:
            RegressionPipeline._load_reports(config)
        assert "path_a.json" in str(exc_info.value)

    def test_load_reports_file_b_not_found(self, tmp_path: Path) -> None:
        report_a = _make_report()
        path_a = _write_report_json(tmp_path, report_a, "report_a.json")
        config = _make_config(
            report_a_path=path_a,
            report_b_path="/nonexistent/path_b.json",
        )
        with pytest.raises(RegressionPipelineError) as exc_info:
            RegressionPipeline._load_reports(config)
        assert "path_b.json" in str(exc_info.value)

    def test_load_reports_original_error_preserved(self) -> None:
        config = _make_config(report_a_path="/nonexistent/path.json", report_b_path="/nonexistent/path.json")
        with pytest.raises(RegressionPipelineError) as exc_info:
            RegressionPipeline._load_reports(config)
        assert isinstance(exc_info.value.original_error, FileNotFoundError)


class TestLoadReportsInvalidJson:
    def test_load_reports_malformed_json(self, tmp_path: Path) -> None:
        malformed_file = tmp_path / "malformed.json"
        malformed_file.write_text("not valid json", encoding="utf-8")
        config = _make_config(
            report_a_path=str(malformed_file),
            report_b_path=str(malformed_file),
        )
        with pytest.raises(RegressionPipelineError) as exc_info:
            RegressionPipeline._load_reports(config)
        assert "Invalid JSON" in str(exc_info.value)

    def test_load_reports_json_array_not_object(self, tmp_path: Path) -> None:
        array_file = tmp_path / "array.json"
        array_file.write_text('[1, 2, 3]', encoding="utf-8")
        config = _make_config(
            report_a_path=str(array_file),
            report_b_path=str(array_file),
        )
        with pytest.raises(RegressionPipelineError) as exc_info:
            RegressionPipeline._load_reports(config)
        assert "JSON object" in str(exc_info.value)

    def test_load_reports_original_json_error_preserved(self, tmp_path: Path) -> None:
        malformed_file = tmp_path / "malformed.json"
        malformed_file.write_text("not valid json", encoding="utf-8")
        config = _make_config(
            report_a_path=str(malformed_file),
            report_b_path=str(malformed_file),
        )
        with pytest.raises(RegressionPipelineError) as exc_info:
            RegressionPipeline._load_reports(config)
        assert isinstance(exc_info.value.original_error, json.JSONDecodeError)


class TestLoadReportsIncompatibleStructure:
    def test_load_reports_missing_required_field(self, tmp_path: Path) -> None:
        incomplete_file = tmp_path / "incomplete.json"
        incomplete_file.write_text('{"run_id": "test"}', encoding="utf-8")
        config = _make_config(
            report_a_path=str(incomplete_file),
            report_b_path=str(incomplete_file),
        )
        loaded_a, _ = RegressionPipeline._load_reports(config)
        assert loaded_a.run_id == "test"

    def test_load_reports_wrong_type_for_nested_field(self, tmp_path: Path) -> None:
        wrong_type_file = tmp_path / "wrong_type.json"
        wrong_type_file.write_text('{"quality_aggregates": ["not", "a", "dict"]}', encoding="utf-8")
        config = _make_config(
            report_a_path=str(wrong_type_file),
            report_b_path=str(wrong_type_file),
        )
        with pytest.raises(RegressionPipelineError) as exc_info:
            RegressionPipeline._load_reports(config)
        assert isinstance(exc_info.value.original_error, TypeError)

    def test_load_reports_empty_json_object(self, tmp_path: Path) -> None:
        empty_file = tmp_path / "empty.json"
        empty_file.write_text('{}', encoding="utf-8")
        config = _make_config(
            report_a_path=str(empty_file),
            report_b_path=str(empty_file),
        )
        loaded_a, loaded_b = RegressionPipeline._load_reports(config)
        assert loaded_a.run_id == ""
        assert loaded_b.run_id == ""


class TestDictToRunReport:
    def test_dict_to_run_report_scalar_fields(self) -> None:
        data = {
            "run_id": "test-run-123",
            "timestamp": "2025-06-15T12:00:00",
            "dataset_path": "/data/test.json",
            "benchmark_name": "test_bench",
            "benchmark_version": "2.0.0",
            "schema_version": "1.0",
            "cases_total": 100,
            "cases_run": 95,
            "cases_errored": 2,
            "cases_passed": 80,
            "cases_failed": 13,
            "quality_combined_mean": 0.75,
            "quality_combined_stddev": 0.12,
        }
        report = RegressionPipeline._dict_to_run_report(data)

        assert report.run_id == "test-run-123"
        assert report.timestamp == "2025-06-15T12:00:00"
        assert report.dataset_path == "/data/test.json"
        assert report.benchmark_name == "test_bench"
        assert report.benchmark_version == "2.0.0"
        assert report.schema_version == "1.0"
        assert report.cases_total == 100
        assert report.cases_run == 95
        assert report.cases_errored == 2
        assert report.cases_passed == 80
        assert report.cases_failed == 13
        assert report.quality_combined_mean == 0.75
        assert report.quality_combined_stddev == 0.12

    def test_dict_to_run_report_quality_aggregates(self) -> None:
        data = {
            "quality_aggregates": {
                "warmth": {"mean": 0.8, "stddev": 0.1, "pass_rate": 0.75, "cases_scored": 50},
                "empathy": {"mean": 0.7, "stddev": 0.15, "pass_rate": 0.6, "cases_scored": 45},
            },
        }
        report = RegressionPipeline._dict_to_run_report(data)

        assert len(report.quality_aggregates) == 2
        assert report.quality_aggregates["warmth"].mean == 0.8
        assert report.quality_aggregates["empathy"].mean == 0.7

    def test_dict_to_run_report_diagnostic_aggregates(self) -> None:
        data = {
            "diagnostic_aggregates": {
                "state_accuracy": {"mean": 0.9, "stddev": 0.05, "pass_rate": 0.85, "cases_scored": 60},
            },
        }
        report = RegressionPipeline._dict_to_run_report(data)

        assert len(report.diagnostic_aggregates) == 1
        assert report.diagnostic_aggregates["state_accuracy"].mean == 0.9

    def test_dict_to_run_report_results_list(self) -> None:
        data = {
            "results": [
                {
                    "case_id": "CASE-001",
                    "generated_response": "Hello",
                    "passed": True,
                    "quality_scores": {
                        "warmth": {"score": 0.85, "passed": True, "details": {}},
                    },
                    "diagnostic_scores": {
                        "state_accuracy": {"score": 1.0, "passed": True, "details": {}},
                    },
                },
            ],
        }
        report = RegressionPipeline._dict_to_run_report(data)

        assert len(report.results) == 1
        assert report.results[0].case_id == "CASE-001"
        assert report.results[0].generated_response == "Hello"
        assert report.results[0].passed is True
        assert "warmth" in report.results[0].quality_scores
        assert "state_accuracy" in report.results[0].diagnostic_scores

    def test_dict_to_run_report_breakdowns(self) -> None:
        data = {
            "by_category": [
                {"category": "Category1", "count": 10, "pass_rate": 0.8, "quality_mean": 0.75, "diagnostic_pass_rate": 0.85},
            ],
            "by_difficulty": [
                {"difficulty": "Easy", "count": 20, "pass_rate": 0.9, "quality_mean": 0.8},
            ],
            "failure_breakdown": {
                "quality_below_threshold": 5,
                "metric_failures": {"warmth": 3},
                "diagnostic_misaligned": 2,
                "api_error": 1,
            },
        }
        report = RegressionPipeline._dict_to_run_report(data)

        assert len(report.by_category) == 1
        assert report.by_category[0].category == "Category1"
        assert len(report.by_difficulty) == 1
        assert report.by_difficulty[0].difficulty == "Easy"
        assert report.failure_breakdown.quality_below_threshold == 5
        assert report.failure_breakdown.metric_failures["warmth"] == 3

    def test_dict_to_run_report_optional_fields_none(self) -> None:
        data = {
            "benchmark_name": None,
            "benchmark_version": None,
            "content_hash": None,
            "content_hash_verified": None,
        }
        report = RegressionPipeline._dict_to_run_report(data)

        assert report.benchmark_name is None
        assert report.benchmark_version is None
        assert report.content_hash is None
        assert report.content_hash_verified is None


class TestRunNormalPath:
    def test_run_normal_path_returns_report(self, tmp_path: Path) -> None:
        report_a = _make_report(
            run_id="baseline",
            quality_aggregates={"warmth": MetricAggregate(mean=0.8, stddev=0.1, pass_rate=0.7, cases_scored=10)},
            cases_total=10,
            cases_run=10,
            cases_passed=7,
            cases_failed=3,
        )
        report_b = _make_report(
            run_id="current",
            quality_aggregates={"warmth": MetricAggregate(mean=0.82, stddev=0.1, pass_rate=0.75, cases_scored=10)},
            cases_total=10,
            cases_run=10,
            cases_passed=7,
            cases_failed=3,
        )
        path_a = _write_report_json(tmp_path, report_a, "report_a.json")
        path_b = _write_report_json(tmp_path, report_b, "report_b.json")
        output_dir = str(tmp_path / "output")

        config = _make_config(report_a_path=path_a, report_b_path=path_b, output_dir=output_dir)
        pipeline = RegressionPipeline(config)
        report = pipeline.run()

        assert report is not None
        assert report.run_id is not None

    def test_run_version_diff_populated(self, tmp_path: Path) -> None:
        report_a = _make_report(
            run_id="baseline",
            quality_aggregates={"warmth": MetricAggregate(mean=0.8, stddev=0.1, pass_rate=0.7, cases_scored=10)},
            cases_total=10,
            cases_run=10,
            cases_passed=7,
            cases_failed=3,
        )
        report_b = _make_report(
            run_id="current",
            quality_aggregates={"warmth": MetricAggregate(mean=0.82, stddev=0.1, pass_rate=0.75, cases_scored=10)},
            cases_total=10,
            cases_run=10,
            cases_passed=7,
            cases_failed=3,
        )
        path_a = _write_report_json(tmp_path, report_a, "report_a.json")
        path_b = _write_report_json(tmp_path, report_b, "report_b.json")
        output_dir = str(tmp_path / "output")

        config = _make_config(report_a_path=path_a, report_b_path=path_b, output_dir=output_dir)
        pipeline = RegressionPipeline(config)
        report = pipeline.run()

        assert report.version_diff is not None

    def test_run_findings_populated(self, tmp_path: Path) -> None:
        report_a = _make_report(
            run_id="baseline",
            quality_aggregates={"warmth": MetricAggregate(mean=0.8, stddev=0.1, pass_rate=0.7, cases_scored=10)},
            cases_total=10,
            cases_run=10,
            cases_passed=7,
            cases_failed=3,
        )
        report_b = _make_report(
            run_id="current",
            quality_aggregates={"warmth": MetricAggregate(mean=0.65, stddev=0.1, pass_rate=0.5, cases_scored=10)},
            cases_total=10,
            cases_run=10,
            cases_passed=5,
            cases_failed=5,
        )
        path_a = _write_report_json(tmp_path, report_a, "report_a.json")
        path_b = _write_report_json(tmp_path, report_b, "report_b.json")
        output_dir = str(tmp_path / "output")

        config = _make_config(report_a_path=path_a, report_b_path=path_b, output_dir=output_dir)
        pipeline = RegressionPipeline(config)
        report = pipeline.run()

        assert len(report.findings) > 0

    def test_run_summary_verdict_not_rejected(self, tmp_path: Path) -> None:
        report_a = _make_report(
            quality_aggregates={"warmth": MetricAggregate(mean=0.8, stddev=0.1, pass_rate=0.7, cases_scored=10)},
        )
        report_b = _make_report(
            quality_aggregates={"warmth": MetricAggregate(mean=0.82, stddev=0.1, pass_rate=0.75, cases_scored=10)},
        )
        path_a = _write_report_json(tmp_path, report_a, "report_a.json")
        path_b = _write_report_json(tmp_path, report_b, "report_b.json")
        output_dir = str(tmp_path / "output")

        config = _make_config(report_a_path=path_a, report_b_path=path_b, output_dir=output_dir)
        pipeline = RegressionPipeline(config)
        report = pipeline.run()

        assert report.summary.overall_verdict != "rejected"

    def test_run_compatibility_status_comparable(self, tmp_path: Path) -> None:
        report_a = _make_report(
            quality_aggregates={"warmth": MetricAggregate(mean=0.8, stddev=0.1, pass_rate=0.7, cases_scored=10)},
        )
        report_b = _make_report(
            quality_aggregates={"warmth": MetricAggregate(mean=0.82, stddev=0.1, pass_rate=0.75, cases_scored=10)},
        )
        path_a = _write_report_json(tmp_path, report_a, "report_a.json")
        path_b = _write_report_json(tmp_path, report_b, "report_b.json")
        output_dir = str(tmp_path / "output")

        config = _make_config(report_a_path=path_a, report_b_path=path_b, output_dir=output_dir)
        pipeline = RegressionPipeline(config)
        report = pipeline.run()

        assert report.compatibility_status == "comparable"

    def test_run_config_snapshot_present(self, tmp_path: Path) -> None:
        report_a = _make_report(quality_aggregates={"warmth": MetricAggregate(mean=0.8, stddev=0.1, pass_rate=0.7, cases_scored=10)})
        report_b = _make_report(quality_aggregates={"warmth": MetricAggregate(mean=0.82, stddev=0.1, pass_rate=0.75, cases_scored=10)})
        path_a = _write_report_json(tmp_path, report_a, "report_a.json")
        path_b = _write_report_json(tmp_path, report_b, "report_b.json")
        output_dir = str(tmp_path / "output")

        config = _make_config(report_a_path=path_a, report_b_path=path_b, output_dir=output_dir)
        pipeline = RegressionPipeline(config)
        report = pipeline.run()

        assert report.config_snapshot is not None
        assert "quality_regression_threshold" in report.config_snapshot

    def test_run_output_file_written(self, tmp_path: Path) -> None:
        report_a = _make_report(quality_aggregates={"warmth": MetricAggregate(mean=0.8, stddev=0.1, pass_rate=0.7, cases_scored=10)})
        report_b = _make_report(quality_aggregates={"warmth": MetricAggregate(mean=0.82, stddev=0.1, pass_rate=0.75, cases_scored=10)})
        path_a = _write_report_json(tmp_path, report_a, "report_a.json")
        path_b = _write_report_json(tmp_path, report_b, "report_b.json")
        output_dir = str(tmp_path / "output")

        config = _make_config(report_a_path=path_a, report_b_path=path_b, output_dir=output_dir)
        pipeline = RegressionPipeline(config)
        report = pipeline.run()

        output_path = Path(output_dir)
        report_files = list(output_path.glob("regression_report_*.json"))
        assert len(report_files) == 1
        assert report.run_id in str(report_files[0])

    def test_run_output_file_valid_json(self, tmp_path: Path) -> None:
        report_a = _make_report(quality_aggregates={"warmth": MetricAggregate(mean=0.8, stddev=0.1, pass_rate=0.7, cases_scored=10)})
        report_b = _make_report(quality_aggregates={"warmth": MetricAggregate(mean=0.82, stddev=0.1, pass_rate=0.75, cases_scored=10)})
        path_a = _write_report_json(tmp_path, report_a, "report_a.json")
        path_b = _write_report_json(tmp_path, report_b, "report_b.json")
        output_dir = str(tmp_path / "output")

        config = _make_config(report_a_path=path_a, report_b_path=path_b, output_dir=output_dir)
        pipeline = RegressionPipeline(config)
        report = pipeline.run()

        output_path = Path(output_dir)
        report_file = output_path / f"regression_report_{report.run_id}.json"
        content = report_file.read_text(encoding="utf-8")
        data = json.loads(content)
        assert data["run_id"] == report.run_id


class TestRunRejectedPath:
    def test_run_rejected_returns_report(self, tmp_path: Path) -> None:
        report_a = _make_report(
            run_id="baseline",
            benchmark_name="bench_a",
            quality_aggregates={"warmth": MetricAggregate(mean=0.8, stddev=0.1, pass_rate=0.7, cases_scored=10)},
        )
        report_b = _make_report(
            run_id="current",
            benchmark_name="bench_b",
            quality_aggregates={"warmth": MetricAggregate(mean=0.82, stddev=0.1, pass_rate=0.75, cases_scored=10)},
        )
        path_a = _write_report_json(tmp_path, report_a, "report_a.json")
        path_b = _write_report_json(tmp_path, report_b, "report_b.json")
        output_dir = str(tmp_path / "output")

        config = _make_config(report_a_path=path_a, report_b_path=path_b, output_dir=output_dir)
        pipeline = RegressionPipeline(config)
        report = pipeline.run()

        assert report is not None

    def test_run_rejected_version_diff_none(self, tmp_path: Path) -> None:
        report_a = _make_report(benchmark_name="bench_a")
        report_b = _make_report(benchmark_name="bench_b")
        path_a = _write_report_json(tmp_path, report_a, "report_a.json")
        path_b = _write_report_json(tmp_path, report_b, "report_b.json")
        output_dir = str(tmp_path / "output")

        config = _make_config(report_a_path=path_a, report_b_path=path_b, output_dir=output_dir)
        pipeline = RegressionPipeline(config)
        report = pipeline.run()

        assert report.version_diff is None

    def test_run_rejected_findings_empty(self, tmp_path: Path) -> None:
        report_a = _make_report(benchmark_name="bench_a")
        report_b = _make_report(benchmark_name="bench_b")
        path_a = _write_report_json(tmp_path, report_a, "report_a.json")
        path_b = _write_report_json(tmp_path, report_b, "report_b.json")
        output_dir = str(tmp_path / "output")

        config = _make_config(report_a_path=path_a, report_b_path=path_b, output_dir=output_dir)
        pipeline = RegressionPipeline(config)
        report = pipeline.run()

        assert report.findings == []

    def test_run_rejected_verdict(self, tmp_path: Path) -> None:
        report_a = _make_report(benchmark_name="bench_a")
        report_b = _make_report(benchmark_name="bench_b")
        path_a = _write_report_json(tmp_path, report_a, "report_a.json")
        path_b = _write_report_json(tmp_path, report_b, "report_b.json")
        output_dir = str(tmp_path / "output")

        config = _make_config(report_a_path=path_a, report_b_path=path_b, output_dir=output_dir)
        pipeline = RegressionPipeline(config)
        report = pipeline.run()

        assert report.summary.overall_verdict == "rejected"

    def test_run_rejected_confidence_low(self, tmp_path: Path) -> None:
        report_a = _make_report(benchmark_name="bench_a")
        report_b = _make_report(benchmark_name="bench_b")
        path_a = _write_report_json(tmp_path, report_a, "report_a.json")
        path_b = _write_report_json(tmp_path, report_b, "report_b.json")
        output_dir = str(tmp_path / "output")

        config = _make_config(report_a_path=path_a, report_b_path=path_b, output_dir=output_dir)
        pipeline = RegressionPipeline(config)
        report = pipeline.run()

        assert report.summary.verdict_confidence == "low"

    def test_run_rejected_output_file_written(self, tmp_path: Path) -> None:
        report_a = _make_report(benchmark_name="bench_a")
        report_b = _make_report(benchmark_name="bench_b")
        path_a = _write_report_json(tmp_path, report_a, "report_a.json")
        path_b = _write_report_json(tmp_path, report_b, "report_b.json")
        output_dir = str(tmp_path / "output")

        config = _make_config(report_a_path=path_a, report_b_path=path_b, output_dir=output_dir)
        pipeline = RegressionPipeline(config)
        report = pipeline.run()

        output_path = Path(output_dir)
        report_files = list(output_path.glob("regression_report_*.json"))
        assert len(report_files) == 1


class TestRunWarningsPath:
    def test_run_warnings_path_returns_report(self, tmp_path: Path) -> None:
        report_a = _make_report(
            benchmark_version="1.0.0",
            quality_aggregates={"warmth": MetricAggregate(mean=0.8, stddev=0.1, pass_rate=0.7, cases_scored=10)},
        )
        report_b = _make_report(
            benchmark_version="1.1.0",
            quality_aggregates={"warmth": MetricAggregate(mean=0.82, stddev=0.1, pass_rate=0.75, cases_scored=10)},
        )
        path_a = _write_report_json(tmp_path, report_a, "report_a.json")
        path_b = _write_report_json(tmp_path, report_b, "report_b.json")
        output_dir = str(tmp_path / "output")

        config = _make_config(report_a_path=path_a, report_b_path=path_b, output_dir=output_dir)
        pipeline = RegressionPipeline(config)
        report = pipeline.run()

        assert report is not None

    def test_run_warnings_carried_forward(self, tmp_path: Path) -> None:
        report_a = _make_report(
            benchmark_version="1.0.0",
            cases_total=100,
            cases_run=95,
        )
        report_b = _make_report(
            benchmark_version="1.0.0",
            cases_total=95,
            cases_run=95,
        )
        path_a = _write_report_json(tmp_path, report_a, "report_a.json")
        path_b = _write_report_json(tmp_path, report_b, "report_b.json")
        output_dir = str(tmp_path / "output")

        config = _make_config(report_a_path=path_a, report_b_path=path_b, output_dir=output_dir)
        pipeline = RegressionPipeline(config)
        report = pipeline.run()

        assert len(report.compatibility_warnings) >= 1

    def test_run_warnings_status_string(self, tmp_path: Path) -> None:
        report_a = _make_report(
            benchmark_version="1.0.0",
            cases_total=100,
            cases_run=95,
        )
        report_b = _make_report(
            benchmark_version="1.0.0",
            cases_total=95,
            cases_run=95,
        )
        path_a = _write_report_json(tmp_path, report_a, "report_a.json")
        path_b = _write_report_json(tmp_path, report_b, "report_b.json")
        output_dir = str(tmp_path / "output")

        config = _make_config(report_a_path=path_a, report_b_path=path_b, output_dir=output_dir)
        pipeline = RegressionPipeline(config)
        report = pipeline.run()

        assert report.compatibility_status == "comparable_with_warnings"


class TestRegressionPipelineError:
    def test_error_message_contains_path(self) -> None:
        config = _make_config(report_a_path="/nonexistent/test.json", report_b_path="/nonexistent/test.json")
        with pytest.raises(RegressionPipelineError) as exc_info:
            RegressionPipeline._load_reports(config)
        assert "test.json" in str(exc_info.value)

    def test_error_original_error_file_not_found(self) -> None:
        config = _make_config(report_a_path="/nonexistent/test.json", report_b_path="/nonexistent/test.json")
        with pytest.raises(RegressionPipelineError) as exc_info:
            RegressionPipeline._load_reports(config)
        assert isinstance(exc_info.value.original_error, FileNotFoundError)

    def test_error_original_error_json_decode(self, tmp_path: Path) -> None:
        malformed_file = tmp_path / "malformed.json"
        malformed_file.write_text("not valid json", encoding="utf-8")
        config = _make_config(
            report_a_path=str(malformed_file),
            report_b_path=str(malformed_file),
        )
        with pytest.raises(RegressionPipelineError) as exc_info:
            RegressionPipeline._load_reports(config)
        assert isinstance(exc_info.value.original_error, json.JSONDecodeError)

    def test_error_is_exception_subclass(self) -> None:
        assert issubclass(RegressionPipelineError, Exception)


class TestIntegrationRoundTrip:
    def test_full_round_trip(self, tmp_path: Path) -> None:
        report_a = _make_report(
            run_id="baseline",
            quality_aggregates={"warmth": MetricAggregate(mean=0.8, stddev=0.1, pass_rate=0.7, cases_scored=10)},
            cases_total=10,
            cases_run=10,
            cases_passed=7,
            cases_failed=3,
        )
        report_b = _make_report(
            run_id="current",
            quality_aggregates={"warmth": MetricAggregate(mean=0.82, stddev=0.1, pass_rate=0.75, cases_scored=10)},
            cases_total=10,
            cases_run=10,
            cases_passed=7,
            cases_failed=3,
        )
        path_a = _write_report_json(tmp_path, report_a, "report_a.json")
        path_b = _write_report_json(tmp_path, report_b, "report_b.json")
        output_dir = str(tmp_path / "output")

        config = _make_config(report_a_path=path_a, report_b_path=path_b, output_dir=output_dir)
        pipeline = RegressionPipeline(config)
        report = pipeline.run()

        output_path = Path(output_dir)
        report_file = output_path / f"regression_report_{report.run_id}.json"
        content = report_file.read_text(encoding="utf-8")
        data = json.loads(content)
        assert data["run_id"] == report.run_id
        assert data["compatibility"]["status"] == "comparable"

    def test_run_does_not_mutate_config(self, tmp_path: Path) -> None:
        report_a = _make_report(quality_aggregates={"warmth": MetricAggregate(mean=0.8, stddev=0.1, pass_rate=0.7, cases_scored=10)})
        report_b = _make_report(quality_aggregates={"warmth": MetricAggregate(mean=0.82, stddev=0.1, pass_rate=0.75, cases_scored=10)})
        path_a = _write_report_json(tmp_path, report_a, "report_a.json")
        path_b = _write_report_json(tmp_path, report_b, "report_b.json")
        output_dir = str(tmp_path / "output")

        config = _make_config(report_a_path=path_a, report_b_path=path_b, output_dir=output_dir)
        original_path_a = config.report_a_path
        original_path_b = config.report_b_path
        original_output_dir = config.output_dir

        pipeline = RegressionPipeline(config)
        pipeline.run()

        assert config.report_a_path == original_path_a
        assert config.report_b_path == original_path_b
        assert config.output_dir == original_output_dir

    def test_run_idempotent(self, tmp_path: Path) -> None:
        report_a = _make_report(quality_aggregates={"warmth": MetricAggregate(mean=0.8, stddev=0.1, pass_rate=0.7, cases_scored=10)})
        report_b = _make_report(quality_aggregates={"warmth": MetricAggregate(mean=0.82, stddev=0.1, pass_rate=0.75, cases_scored=10)})
        path_a = _write_report_json(tmp_path, report_a, "report_a.json")
        path_b = _write_report_json(tmp_path, report_b, "report_b.json")
        output_dir = str(tmp_path / "output")

        config = _make_config(report_a_path=path_a, report_b_path=path_b, output_dir=output_dir)
        pipeline = RegressionPipeline(config)

        report1 = pipeline.run()
        report2 = pipeline.run()

        assert report1.run_id != report2.run_id
        assert report1.summary.overall_verdict == report2.summary.overall_verdict
        assert len(report1.findings) == len(report2.findings)

    def test_default_config_values(self, tmp_path: Path) -> None:
        report_a = _make_report(quality_aggregates={"warmth": MetricAggregate(mean=0.8, stddev=0.1, pass_rate=0.7, cases_scored=10)})
        report_b = _make_report(quality_aggregates={"warmth": MetricAggregate(mean=0.82, stddev=0.1, pass_rate=0.75, cases_scored=10)})
        path_a = _write_report_json(tmp_path, report_a, "report_a.json")
        path_b = _write_report_json(tmp_path, report_b, "report_b.json")
        output_dir = str(tmp_path / "output")

        config = RegressionConfig(
            report_a_path=path_a,
            report_b_path=path_b,
            output_dir=output_dir,
        )
        pipeline = RegressionPipeline(config)
        report = pipeline.run()

        assert report is not None

    def test_logging_emits_expected_messages(self, tmp_path: Path, caplog) -> None:
        report_a = _make_report(quality_aggregates={"warmth": MetricAggregate(mean=0.8, stddev=0.1, pass_rate=0.7, cases_scored=10)})
        report_b = _make_report(quality_aggregates={"warmth": MetricAggregate(mean=0.82, stddev=0.1, pass_rate=0.75, cases_scored=10)})
        path_a = _write_report_json(tmp_path, report_a, "report_a.json")
        path_b = _write_report_json(tmp_path, report_b, "report_b.json")
        output_dir = str(tmp_path / "output")

        config = _make_config(report_a_path=path_a, report_b_path=path_b, output_dir=output_dir)
        pipeline = RegressionPipeline(config)

        with caplog.at_level("INFO"):
            pipeline.run()

        assert "=== Regression pipeline starting ===" in caplog.text
        assert "Step 1/6" in caplog.text
        assert "Step 2/6" in caplog.text
        assert "Step 3/6" in caplog.text
        assert "Step 4/6" in caplog.text
        assert "Step 5/6" in caplog.text
        assert "Step 6/6" in caplog.text
        assert "=== Regression pipeline complete" in caplog.text


class TestEdgeCases:
    def test_empty_reports_no_cases(self, tmp_path: Path) -> None:
        report_a = _make_report(results=[])
        report_b = _make_report(results=[])
        path_a = _write_report_json(tmp_path, report_a, "report_a.json")
        path_b = _write_report_json(tmp_path, report_b, "report_b.json")
        output_dir = str(tmp_path / "output")

        config = _make_config(report_a_path=path_a, report_b_path=path_b, output_dir=output_dir)
        pipeline = RegressionPipeline(config)
        report = pipeline.run()

        assert report.summary.overall_verdict == "unchanged"

    def test_empty_reports_no_metrics(self, tmp_path: Path) -> None:
        report_a = _make_report(quality_aggregates={}, diagnostic_aggregates={})
        report_b = _make_report(quality_aggregates={}, diagnostic_aggregates={})
        path_a = _write_report_json(tmp_path, report_a, "report_a.json")
        path_b = _write_report_json(tmp_path, report_b, "report_b.json")
        output_dir = str(tmp_path / "output")

        config = _make_config(report_a_path=path_a, report_b_path=path_b, output_dir=output_dir)
        pipeline = RegressionPipeline(config)
        report = pipeline.run()

        assert report is not None

    def test_single_case_each(self, tmp_path: Path) -> None:
        result_a = EvaluationResult(case_id="CASE-001", passed=True)
        result_b = EvaluationResult(case_id="CASE-001", passed=True)
        report_a = _make_report(results=[result_a], cases_total=1, cases_run=1, cases_passed=1)
        report_b = _make_report(results=[result_b], cases_total=1, cases_run=1, cases_passed=1)
        path_a = _write_report_json(tmp_path, report_a, "report_a.json")
        path_b = _write_report_json(tmp_path, report_b, "report_b.json")
        output_dir = str(tmp_path / "output")

        config = _make_config(report_a_path=path_a, report_b_path=path_b, output_dir=output_dir)
        pipeline = RegressionPipeline(config)
        report = pipeline.run()

        assert report is not None

    def test_identical_reports(self, tmp_path: Path) -> None:
        report_a = _make_report(
            quality_aggregates={"warmth": MetricAggregate(mean=0.8, stddev=0.1, pass_rate=0.7, cases_scored=10)},
        )
        report_b = _make_report(
            run_id="run-b",
            quality_aggregates={"warmth": MetricAggregate(mean=0.8, stddev=0.1, pass_rate=0.7, cases_scored=10)},
        )
        path_a = _write_report_json(tmp_path, report_a, "report_a.json")
        path_b = _write_report_json(tmp_path, report_b, "report_b.json")
        output_dir = str(tmp_path / "output")

        config = _make_config(report_a_path=path_a, report_b_path=path_b, output_dir=output_dir)
        pipeline = RegressionPipeline(config)
        report = pipeline.run()

        assert report.summary.overall_verdict == "unchanged"

    def test_include_cases_false(self, tmp_path: Path) -> None:
        result_a = EvaluationResult(case_id="CASE-001", passed=True)
        result_b = EvaluationResult(case_id="CASE-001", passed=False)
        report_a = _make_report(results=[result_a])
        report_b = _make_report(results=[result_b])
        path_a = _write_report_json(tmp_path, report_a, "report_a.json")
        path_b = _write_report_json(tmp_path, report_b, "report_b.json")
        output_dir = str(tmp_path / "output")

        config = _make_config(report_a_path=path_a, report_b_path=path_b, output_dir=output_dir, include_cases=False)
        pipeline = RegressionPipeline(config)
        report = pipeline.run()

        assert report.version_diff is not None
        assert len(report.version_diff.case_deltas) == 0

    def test_max_case_findings_limit(self, tmp_path: Path) -> None:
        results_a = [EvaluationResult(case_id=f"CASE-{i:03d}", passed=True) for i in range(10)]
        results_b = [EvaluationResult(case_id=f"CASE-{i:03d}", passed=True) for i in range(10)]
        report_a = _make_report(results=results_a, cases_total=10, cases_run=10, cases_passed=10)
        report_b = _make_report(results=results_b, cases_total=10, cases_run=10, cases_passed=10)
        path_a = _write_report_json(tmp_path, report_a, "report_a.json")
        path_b = _write_report_json(tmp_path, report_b, "report_b.json")
        output_dir = str(tmp_path / "output")

        config = _make_config(report_a_path=path_a, report_b_path=path_b, output_dir=output_dir, max_case_findings=5)
        pipeline = RegressionPipeline(config)
        report = pipeline.run()

        assert report.version_diff is not None
        assert len(report.version_diff.case_deltas) <= 5

    def test_os_error_during_write_propagated(self, tmp_path: Path) -> None:
        report_a = _make_report(quality_aggregates={"warmth": MetricAggregate(mean=0.8, stddev=0.1, pass_rate=0.7, cases_scored=10)})
        report_b = _make_report(quality_aggregates={"warmth": MetricAggregate(mean=0.82, stddev=0.1, pass_rate=0.75, cases_scored=10)})
        path_a = _write_report_json(tmp_path, report_a, "report_a.json")
        path_b = _write_report_json(tmp_path, report_b, "report_b.json")
        output_dir = str(tmp_path / "output")

        config = _make_config(report_a_path=path_a, report_b_path=path_b, output_dir=output_dir)
        pipeline = RegressionPipeline(config)

        with patch("evaluation.regression.pipeline.write_report") as mock_write:
            mock_write.side_effect = OSError("Permission denied")
            with pytest.raises(OSError, match="Permission denied"):
                pipeline.run()

    def test_unexpected_error_from_downstream_propagated(self, tmp_path: Path) -> None:
        report_a = _make_report(quality_aggregates={"warmth": MetricAggregate(mean=0.8, stddev=0.1, pass_rate=0.7, cases_scored=10)})
        report_b = _make_report(quality_aggregates={"warmth": MetricAggregate(mean=0.82, stddev=0.1, pass_rate=0.75, cases_scored=10)})
        path_a = _write_report_json(tmp_path, report_a, "report_a.json")
        path_b = _write_report_json(tmp_path, report_b, "report_b.json")
        output_dir = str(tmp_path / "output")

        config = _make_config(report_a_path=path_a, report_b_path=path_b, output_dir=output_dir)
        pipeline = RegressionPipeline(config)

        with patch("evaluation.regression.pipeline.analyze_diff") as mock_analyze:
            mock_analyze.side_effect = RuntimeError("Simulated downstream error")
            with pytest.raises(RuntimeError, match="Simulated downstream error"):
                pipeline.run()