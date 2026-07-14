"""
Tests for Phase 2.5.1 Runner-Benchmark contract hardening.

Covers:
  - RunnerConfig: benchmark/dataset_path mutual exclusion
  - Pipeline: _load from benchmark
  - RunReport: benchmark linkage fields
  - RunReport: content_hash_verified
  - RunReport: metadata config snapshot
  - JSON serialization: benchmark linkage fields
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

import pytest

from evaluation.runner.pipeline import (
    EvaluationPipeline,
    RunnerConfig,
)
from evaluation.runner.models import (
    EvaluationCase,
    EvaluationResult,
    RunReport,
)
from evaluation.benchmark.models import (
    Benchmark,
    BenchmarkCase,
    BenchmarkCaseMetadata,
    LifecycleState,
)
from evaluation.benchmark.hashing import compute_content_hash


# ======================================================================
# Helpers
# ======================================================================


def _make_benchmark_case(
    case_id: str,
    category: str = "Everyday Venting",
    difficulty: str = "Easy",
    tier: str = "core",
) -> BenchmarkCase:
    """Create a minimal valid BenchmarkCase for testing."""
    return BenchmarkCase(
        case_id=case_id,
        category=category,
        intent="Emotional Expression",
        user_profile={"age_group": "Adult", "gender": "Woman"},
        user_message="Test message.",
        expected_state="EXPRESSION",
        expected_strategy="LISTENING",
        expected_response_characteristics=["acknowledge emotion"],
        difficulty=difficulty,
        benchmark_metadata=BenchmarkCaseMetadata(
            tier=tier,
            added_in_version="1.0.0",
            last_modified_in_version="1.0.0",
        ),
    )


def _make_benchmark(
    benchmark_name: str = "BENCHMARK-TEST",
    benchmark_version: str = "1.0.0",
    cases: List[BenchmarkCase] | None = None,
) -> Benchmark:
    """Create a minimal valid Benchmark with content hash for testing."""
    if cases is None:
        cases = [
            _make_benchmark_case("CASE-001"),
            _make_benchmark_case("CASE-002"),
            _make_benchmark_case("CASE-003"),
        ]

    benchmark = Benchmark(
        benchmark_name=benchmark_name,
        benchmark_version=benchmark_version,
        name="Test Benchmark",
        description="Benchmark for contract testing.",
        cases=cases,
        lifecycle_state=LifecycleState.RELEASED,
        content_hash="",  # computed below
    )

    # Compute and attach content hash.
    content_hash = compute_content_hash(benchmark)
    object.__setattr__(benchmark, "content_hash", content_hash)
    return benchmark


# ======================================================================
# RunnerConfig: benchmark / dataset_path mutual exclusion
# ======================================================================


class TestRunnerConfigBenchmarkInput:
    """RunnerConfig validation for benchmark input."""

    def test_benchmark_and_dataset_mutually_exclusive(self) -> None:
        """Both benchmark and dataset_path raises ValueError."""
        benchmark = _make_benchmark()
        with pytest.raises(ValueError, match="mutually exclusive"):
            RunnerConfig(
                benchmark=benchmark,
                dataset_path="datasets/test.json",
            )

    def test_neither_benchmark_nor_dataset_raises(self) -> None:
        """Neither benchmark nor dataset_path raises ValueError."""
        with pytest.raises(ValueError, match="benchmark or dataset_path"):
            RunnerConfig()

    def test_benchmark_only_constructs(self) -> None:
        """Benchmark alone constructs successfully."""
        benchmark = _make_benchmark()
        config = RunnerConfig(benchmark=benchmark)
        assert config.benchmark is benchmark
        assert config.dataset_path == ""

    def test_dataset_only_constructs(self) -> None:
        """dataset_path alone constructs successfully."""
        config = RunnerConfig(dataset_path="datasets/test.json")
        assert config.benchmark is None
        assert config.dataset_path == "datasets/test.json"

    def test_benchmark_is_none_by_default(self) -> None:
        """benchmark field defaults to None."""
        config = RunnerConfig(dataset_path="datasets/test.json")
        assert config.benchmark is None


# ======================================================================
# Pipeline: _load from benchmark
# ======================================================================


class TestLoadFromBenchmark:
    """Pipeline _load phase with benchmark input."""

    def test_load_from_benchmark_produces_evaluation_cases(self) -> None:
        """Benchmark cases are converted to EvaluationCase list."""
        benchmark = _make_benchmark()
        config = RunnerConfig(benchmark=benchmark, dry_run=True)
        pipeline = EvaluationPipeline(config)
        cases = pipeline._load()

        assert len(cases) == 3
        for case in cases:
            assert isinstance(case, EvaluationCase)

    def test_load_from_benchmark_respects_category_filter(self) -> None:
        """Category filter works on benchmark-loaded cases."""
        cases_list = [
            _make_benchmark_case("CASE-001", category="Everyday Venting"),
            _make_benchmark_case("CASE-002", category="Anxiety & Overthinking"),
        ]
        benchmark = _make_benchmark(cases=cases_list)
        config = RunnerConfig(
            benchmark=benchmark,
            category="Everyday Venting",
            dry_run=True,
        )
        pipeline = EvaluationPipeline(config)
        cases = pipeline._load()

        assert len(cases) == 1
        assert cases[0].case_id == "CASE-001"

    def test_load_from_benchmark_respects_difficulty_filter(self) -> None:
        """Difficulty filter works on benchmark-loaded cases."""
        cases_list = [
            _make_benchmark_case("CASE-001", difficulty="Easy"),
            _make_benchmark_case("CASE-002", difficulty="Hard"),
        ]
        benchmark = _make_benchmark(cases=cases_list)
        config = RunnerConfig(
            benchmark=benchmark,
            difficulty="Hard",
            dry_run=True,
        )
        pipeline = EvaluationPipeline(config)
        cases = pipeline._load()

        assert len(cases) == 1
        assert cases[0].case_id == "CASE-002"

    def test_load_from_benchmark_respects_max_cases(self) -> None:
        """max_cases filter works on benchmark-loaded cases."""
        benchmark = _make_benchmark()  # 3 cases
        config = RunnerConfig(
            benchmark=benchmark,
            max_cases=2,
            dry_run=True,
        )
        pipeline = EvaluationPipeline(config)
        cases = pipeline._load()

        assert len(cases) == 2


# ======================================================================
# RunReport: benchmark linkage fields
# ======================================================================


class TestRunReportBenchmarkLinkage:
    """RunReport benchmark fields populated from benchmark input."""

    def test_report_populates_benchmark_name(self) -> None:
        """RunReport.benchmark_name is set from Benchmark."""
        benchmark = _make_benchmark(
            benchmark_name="BENCHMARK-HOPE-001",
        )
        config = RunnerConfig(benchmark=benchmark, dry_run=True)
        pipeline = EvaluationPipeline(config)
        report = pipeline.run()

        assert report.benchmark_name == "BENCHMARK-HOPE-001"

    def test_report_populates_benchmark_version(self) -> None:
        """RunReport.benchmark_version is set from Benchmark."""
        benchmark = _make_benchmark(benchmark_version="2.3.1")
        config = RunnerConfig(benchmark=benchmark, dry_run=True)
        pipeline = EvaluationPipeline(config)
        report = pipeline.run()

        assert report.benchmark_version == "2.3.1"

    def test_report_content_hash_verified_true(self) -> None:
        """content_hash_verified is True when hash matches."""
        benchmark = _make_benchmark()
        config = RunnerConfig(benchmark=benchmark, dry_run=True)
        pipeline = EvaluationPipeline(config)
        report = pipeline.run()

        assert report.content_hash_verified is True

    def test_report_benchmark_fields_none_for_dataset(
        self, tmp_path: Path,
    ) -> None:
        """Benchmark fields are None for dataset_path runs."""
        import json
        dataset_path = tmp_path / "test_ds.json"
        dataset_path.write_text(
            json.dumps([{
                "case_id": "CASE-001-TEST-EASY",
                "category": "Everyday Venting",
                "intent": "Emotional Expression",
                "user_profile": {
                    "age_group": "Adult", "gender": "Woman",
                    "personality": "Test", "cultural_context": "Chinese",
                    "relationship_status": "Single", "occupation": "Engineer",
                },
                "messages": ["Hello."],
                "expected_state": "EXPRESSION",
                "expected_strategy": "LISTENING",
                "expected_response_characteristics": ["acknowledge emotion"],
                "difficulty": "Easy",
            }]),
            encoding="utf-8",
        )

        config = RunnerConfig(
            dataset_path=str(dataset_path),
            dry_run=True,
        )
        pipeline = EvaluationPipeline(config)
        report = pipeline.run()

        assert report.benchmark_name is None
        assert report.benchmark_version is None
        assert report.content_hash_verified is None

    def test_report_content_hash_validated_against_correct_value(self) -> None:
        """Hash verification uses the benchmark's own content_hash."""
        benchmark = _make_benchmark()
        # content_hash is correctly computed — should verify.
        config = RunnerConfig(benchmark=benchmark, dry_run=True)
        report = EvaluationPipeline(config).run()
        assert report.content_hash_verified is True


# ======================================================================
# RunReport: metadata config snapshot
# ======================================================================


class TestRunReportMetadataSnapshot:
    """RunReport.metadata captures runner config."""

    def test_report_metadata_contains_runner_config(self) -> None:
        """metadata dict has 'runner_config' key."""
        benchmark = _make_benchmark()
        config = RunnerConfig(benchmark=benchmark, dry_run=True)
        pipeline = EvaluationPipeline(config)
        report = pipeline.run()

        assert "runner_config" in report.metadata
        rc = report.metadata["runner_config"]
        assert isinstance(rc, dict)

    def test_metadata_config_snapshot_has_all_keys(self) -> None:
        """runner_config contains all expected keys."""
        benchmark = _make_benchmark()
        config = RunnerConfig(benchmark=benchmark, dry_run=True)
        pipeline = EvaluationPipeline(config)
        report = pipeline.run()

        rc = report.metadata["runner_config"]
        expected_keys = {
            "quality_pass_threshold",
            "diagnostic_metrics",
            "quality_metrics",
            "thresholds",
            "dry_run",
            "input_source",
        }
        assert set(rc.keys()) == expected_keys

    def test_metadata_config_snapshot_input_source_benchmark(self) -> None:
        """input_source is 'benchmark' when benchmark is provided."""
        benchmark = _make_benchmark()
        config = RunnerConfig(benchmark=benchmark, dry_run=True)
        pipeline = EvaluationPipeline(config)
        report = pipeline.run()

        assert report.metadata["runner_config"]["input_source"] == "benchmark"

    def test_metadata_config_snapshot_input_source_dataset(
        self, tmp_path: Path,
    ) -> None:
        """input_source is 'dataset' when dataset_path is provided."""
        import json
        dataset_path = tmp_path / "test_ds.json"
        dataset_path.write_text(
            json.dumps([{
                "case_id": "CASE-001-TEST-EASY",
                "category": "Everyday Venting",
                "intent": "Emotional Expression",
                "user_profile": {
                    "age_group": "Adult", "gender": "Woman",
                    "personality": "Test", "cultural_context": "Chinese",
                    "relationship_status": "Single", "occupation": "Engineer",
                },
                "messages": ["Hello."],
                "expected_state": "EXPRESSION",
                "expected_strategy": "LISTENING",
                "expected_response_characteristics": ["acknowledge emotion"],
                "difficulty": "Easy",
            }]),
            encoding="utf-8",
        )

        config = RunnerConfig(
            dataset_path=str(dataset_path),
            dry_run=True,
        )
        pipeline = EvaluationPipeline(config)
        report = pipeline.run()

        assert report.metadata["runner_config"]["input_source"] == "dataset"

    def test_metadata_config_snapshot_includes_thresholds(self) -> None:
        """Custom thresholds are captured in snapshot."""
        benchmark = _make_benchmark()
        config = RunnerConfig(
            benchmark=benchmark,
            thresholds={"warmth": 0.6, "reflection_depth": 0.5},
            dry_run=True,
        )
        pipeline = EvaluationPipeline(config)
        report = pipeline.run()

        rc = report.metadata["runner_config"]
        assert rc["thresholds"] == {"warmth": 0.6, "reflection_depth": 0.5}

    def test_metadata_config_snapshot_quality_pass_threshold(self) -> None:
        """Custom quality_pass_threshold is captured."""
        benchmark = _make_benchmark()
        config = RunnerConfig(
            benchmark=benchmark,
            quality_pass_threshold=0.75,
            dry_run=True,
        )
        pipeline = EvaluationPipeline(config)
        report = pipeline.run()

        assert report.metadata["runner_config"]["quality_pass_threshold"] == 0.75


# ======================================================================
# JSON serialization: benchmark linkage fields only
# ======================================================================


class TestSerializationBenchmarkLinkage:
    """JSON output includes benchmark linkage fields."""

    def test_summary_json_contains_benchmark_linkage(
        self, tmp_path: Path,
    ) -> None:
        """summary.json includes benchmark_name, benchmark_version,
        content_hash_verified."""
        import json

        benchmark = _make_benchmark(
            benchmark_name="BENCHMARK-JSON-TEST",
            benchmark_version="4.0.0",
        )
        output_dir = tmp_path / "reports"
        config = RunnerConfig(
            benchmark=benchmark,
            dry_run=True,
            output_dir=str(output_dir),
        )
        pipeline = EvaluationPipeline(config)
        report = pipeline.run()

        # Read the written JSON.
        summary_files = list(output_dir.glob("*_summary.json"))
        assert len(summary_files) == 1
        summary = json.loads(summary_files[0].read_text(encoding="utf-8"))

        assert summary["benchmark_name"] == "BENCHMARK-JSON-TEST"
        assert summary["benchmark_version"] == "4.0.0"
        assert summary["content_hash_verified"] is True

    def test_summary_json_dataset_run_no_benchmark_fields(
        self, tmp_path: Path,
    ) -> None:
        """For dataset runs, benchmark linkage fields are null."""
        import json

        # We need a real dataset file on disk for this test.
        dataset_path = tmp_path / "test_ds.json"
        dataset_path.write_text(
            json.dumps([{
                "case_id": "CASE-001-TEST-EASY",
                "category": "Everyday Venting",
                "intent": "Emotional Expression",
                "user_profile": {
                    "age_group": "Adult", "gender": "Woman",
                    "personality": "Test", "cultural_context": "Chinese",
                    "relationship_status": "Single", "occupation": "Engineer",
                },
                "messages": ["Hello."],
                "expected_state": "EXPRESSION",
                "expected_strategy": "LISTENING",
                "expected_response_characteristics": ["acknowledge emotion"],
                "difficulty": "Easy",
            }]),
            encoding="utf-8",
        )

        output_dir = tmp_path / "reports"
        config = RunnerConfig(
            dataset_path=str(dataset_path),
            dry_run=True,
            output_dir=str(output_dir),
        )
        pipeline = EvaluationPipeline(config)
        pipeline.run()

        summary_files = list(output_dir.glob("*_summary.json"))
        assert len(summary_files) == 1
        summary = json.loads(summary_files[0].read_text(encoding="utf-8"))

        assert summary["benchmark_name"] is None
        assert summary["benchmark_version"] is None
        assert summary["content_hash_verified"] is None


# ======================================================================
# DM-1.1: Runner Contract Patch — content_hash + schema_version
# ======================================================================


class TestRunReportContentHashContract:
    """DM-1.1 contract: RunReport.content_hash is populated for
    benchmark-backed runs and serialized alongside schema_version."""

    def test_report_content_hash_populated_for_benchmark_run(self) -> None:
        """content_hash carries the benchmark's hash for benchmark runs."""
        benchmark = _make_benchmark()
        config = RunnerConfig(benchmark=benchmark, dry_run=True)
        report = EvaluationPipeline(config).run()

        assert report.content_hash == benchmark.content_hash
        assert report.content_hash  # non-empty
        assert report.schema_version == "1.0"

    def test_report_content_hash_none_for_dataset_run(
        self, tmp_path: Path,
    ) -> None:
        """content_hash is None for dataset-based runs."""
        import json

        dataset_path = tmp_path / "test_ds.json"
        dataset_path.write_text(
            json.dumps([{
                "case_id": "CASE-001-TEST-EASY",
                "category": "Everyday Venting",
                "intent": "Emotional Expression",
                "user_profile": {
                    "age_group": "Adult", "gender": "Woman",
                    "personality": "Test", "cultural_context": "Chinese",
                    "relationship_status": "Single", "occupation": "Engineer",
                },
                "messages": ["Hello."],
                "expected_state": "EXPRESSION",
                "expected_strategy": "LISTENING",
                "expected_response_characteristics": ["acknowledge emotion"],
                "difficulty": "Easy",
            }]),
            encoding="utf-8",
        )
        config = RunnerConfig(
            dataset_path=str(dataset_path), dry_run=True,
        )
        report = EvaluationPipeline(config).run()

        assert report.content_hash is None
        assert report.schema_version == "1.0"

    def test_summary_json_contains_schema_version_and_content_hash(
        self, tmp_path: Path,
    ) -> None:
        """summary.json serialization contains both schema_version and
        content_hash (mirroring the benchmark's hash)."""
        import json

        benchmark = _make_benchmark()
        output_dir = tmp_path / "reports"
        config = RunnerConfig(
            benchmark=benchmark,
            dry_run=True,
            output_dir=str(output_dir),
        )
        EvaluationPipeline(config).run()

        summary_files = list(output_dir.glob("*_summary.json"))
        assert len(summary_files) == 1
        summary = json.loads(summary_files[0].read_text(encoding="utf-8"))

        assert summary["schema_version"] == "1.0"
        assert summary["content_hash"] == benchmark.content_hash
