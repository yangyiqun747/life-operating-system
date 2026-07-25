"""Integration tests for DM-6 PR-4 — CQE Pipeline Validation."""

import pytest
from pathlib import Path

from evaluation.benchmark.loader import load_benchmark
from evaluation.runner.pipeline import EvaluationPipeline, RunnerConfig


_BENCHMARK_DIR = Path(__file__).resolve().parent.parent.parent / "evaluation" / "benchmark" / "data"
_SEED_DIR = Path(__file__).resolve().parent.parent.parent / "evaluation" / "datasets" / "memory"


class TestCQEPipelineIntegration:
    """Integration tests for full CQE pipeline execution."""

    @pytest.fixture(scope="class")
    def benchmark(self):
        """Load the memory benchmark v1 dataset."""
        benchmark_path = _BENCHMARK_DIR / "memory_benchmark_v1.json"
        return load_benchmark(str(benchmark_path))

    def test_full_cqe_pipeline_with_memory(self, benchmark):
        """Test the complete CQE pipeline with memory enabled.

        Verifies: LOAD → SEED → EXECUTE → EVALUATE → REPORT
        """
        seed_path = _SEED_DIR / "memory_seed_v1_balanced.json"

        config = RunnerConfig(
            benchmark=benchmark,
            dry_run=True,
            memory_enabled=True,
            memory_seed_path=str(seed_path),
            memory_profile="balanced",
            memory_session_mode="sequential",
        )

        pipeline = EvaluationPipeline(config)
        report = pipeline.run()

        assert report is not None
        assert report.benchmark_name == "hope-memory-cqe-v1"
        assert report.cases_total == len(benchmark.active_cases)
        assert report.cases_run == len(benchmark.active_cases)

        assert "memory_recall" in report.quality_aggregates
        assert "memory_precision" in report.quality_aggregates
        assert "memory_helpfulness" in report.quality_aggregates
        assert "memory_continuity" in report.quality_aggregates
        assert "memory_intrusiveness" in report.quality_aggregates

        assert report.memory_summary is not None
        assert report.memory_summary.enabled is True

    def test_report_generation_complete(self, benchmark):
        """Test that report generation produces complete output."""
        seed_path = _SEED_DIR / "memory_seed_v1_balanced.json"

        config = RunnerConfig(
            benchmark=benchmark,
            dry_run=True,
            memory_enabled=True,
            memory_seed_path=str(seed_path),
            memory_profile="balanced",
            memory_session_mode="sequential",
        )

        pipeline = EvaluationPipeline(config)
        report = pipeline.run()

        assert len(report.results) == len(benchmark.active_cases)

        for result in report.results:
            assert result.case_id is not None
            assert result.execution.status in ("ok", "error")


class TestM1M5MetricVerification:
    """Verification tests for M1-M5 memory metrics."""

    @pytest.fixture(scope="class")
    def benchmark(self):
        """Load the memory benchmark v1 dataset."""
        benchmark_path = _BENCHMARK_DIR / "memory_benchmark_v1.json"
        return load_benchmark(str(benchmark_path))

    def test_m1_recall_produces_non_skipped_score(self, benchmark):
        """Verify M1 produces at least one non-skipped score."""
        seed_path = _SEED_DIR / "memory_seed_v1_balanced.json"

        config = RunnerConfig(
            benchmark=benchmark,
            dry_run=True,
            memory_enabled=True,
            memory_seed_path=str(seed_path),
            memory_profile="balanced",
            memory_session_mode="sequential",
        )

        pipeline = EvaluationPipeline(config)
        report = pipeline.run()

        m1_aggregate = report.quality_aggregates.get("memory_recall")
        assert m1_aggregate is not None
        assert m1_aggregate.cases_scored > 0, "M1 should score at least one case"

    def test_m2_precision_produces_non_skipped_score(self, benchmark):
        """Verify M2 produces at least one non-skipped score."""
        seed_path = _SEED_DIR / "memory_seed_v1_balanced.json"

        config = RunnerConfig(
            benchmark=benchmark,
            dry_run=True,
            memory_enabled=True,
            memory_seed_path=str(seed_path),
            memory_profile="balanced",
            memory_session_mode="sequential",
        )

        pipeline = EvaluationPipeline(config)
        report = pipeline.run()

        m2_aggregate = report.quality_aggregates.get("memory_precision")
        assert m2_aggregate is not None
        assert m2_aggregate.cases_scored > 0, "M2 should score at least one case"

    def test_m3_helpfulness_produces_non_skipped_score(self, benchmark):
        """Verify M3 produces at least one non-skipped score."""
        seed_path = _SEED_DIR / "memory_seed_v1_balanced.json"

        config = RunnerConfig(
            benchmark=benchmark,
            dry_run=True,
            memory_enabled=True,
            memory_seed_path=str(seed_path),
            memory_profile="balanced",
            memory_session_mode="sequential",
        )

        pipeline = EvaluationPipeline(config)
        report = pipeline.run()

        m3_aggregate = report.quality_aggregates.get("memory_helpfulness")
        assert m3_aggregate is not None
        assert m3_aggregate.cases_scored > 0, "M3 should score at least one case"

    def test_m4_continuity_triggered_on_multi_session(self, benchmark):
        """Verify M4 continuity evaluation is triggered for multi-session scenarios."""
        seed_path = _SEED_DIR / "memory_seed_v1_balanced.json"

        config = RunnerConfig(
            benchmark=benchmark,
            dry_run=True,
            memory_enabled=True,
            memory_seed_path=str(seed_path),
            memory_profile="balanced",
            memory_session_mode="sequential",
        )

        pipeline = EvaluationPipeline(config)
        report = pipeline.run()

        m4_aggregate = report.quality_aggregates.get("memory_continuity")
        assert m4_aggregate is not None
        assert m4_aggregate.cases_scored > 0, "M4 should score at least one case"

        multi_session_cases = 0
        for result in report.results:
            if result.session_metadata:
                if result.session_metadata.get("total_sessions", 1) > 1:
                    multi_session_cases += 1

        assert multi_session_cases > 0, "Should have multi-session cases"

        m4_scored_cases = 0
        for result in report.results:
            if "memory_continuity" in result.quality_scores:
                m4_scored_cases += 1

        assert m4_scored_cases > 0, "M4 should score multi-session cases"

    def test_m5_intrusiveness_produces_non_skipped_score(self, benchmark):
        """Verify M5 produces at least one non-skipped score."""
        seed_path = _SEED_DIR / "memory_seed_v1_balanced.json"

        config = RunnerConfig(
            benchmark=benchmark,
            dry_run=True,
            memory_enabled=True,
            memory_seed_path=str(seed_path),
            memory_profile="balanced",
            memory_session_mode="sequential",
        )

        pipeline = EvaluationPipeline(config)
        report = pipeline.run()

        m5_aggregate = report.quality_aggregates.get("memory_intrusiveness")
        assert m5_aggregate is not None
        assert m5_aggregate.cases_scored > 0, "M5 should score at least one case"


class TestRegressionSafety:
    """Regression tests for backward compatibility."""

    @pytest.fixture(scope="class")
    def benchmark(self):
        """Load the memory benchmark v1 dataset."""
        benchmark_path = _BENCHMARK_DIR / "memory_benchmark_v1.json"
        return load_benchmark(str(benchmark_path))

    def test_memory_disabled_unchanged(self, benchmark):
        """Regression: memory_enabled=False behavior remains unchanged."""
        config = RunnerConfig(
            benchmark=benchmark,
            dry_run=True,
            memory_enabled=False,
        )

        pipeline = EvaluationPipeline(config)
        report = pipeline.run()

        assert report.cases_total == len(benchmark.active_cases)
        assert report.cases_run == len(benchmark.active_cases)

        assert "memory_recall" not in report.quality_aggregates
        assert "memory_precision" not in report.quality_aggregates
        assert "memory_helpfulness" not in report.quality_aggregates
        assert "memory_continuity" not in report.quality_aggregates
        assert "memory_intrusiveness" not in report.quality_aggregates

    def test_dry_run_unchanged(self, benchmark):
        """Regression: dry_run=True behavior remains unchanged."""
        config = RunnerConfig(
            benchmark=benchmark,
            dry_run=True,
            memory_enabled=True,
            memory_seed_path=str(_SEED_DIR / "memory_seed_v1_balanced.json"),
            memory_profile="balanced",
        )

        pipeline = EvaluationPipeline(config)
        report = pipeline.run()

        assert report.cases_total == len(benchmark.active_cases)
        assert report.cases_run == len(benchmark.active_cases)

        for result in report.results:
            assert result.execution.status == "ok"

    def test_session_sequencing_backward_compatible(self, benchmark):
        """Regression: session sequencing works with all modes."""
        for mode in ["sequential", "isolated", "persistent"]:
            config = RunnerConfig(
                benchmark=benchmark,
                dry_run=True,
                memory_enabled=True,
                memory_seed_path=str(_SEED_DIR / "memory_seed_v1_balanced.json"),
                memory_profile="balanced",
                memory_session_mode=mode,
            )

            pipeline = EvaluationPipeline(config)
            report = pipeline.run()

            assert report.cases_run == len(benchmark.active_cases)


class TestAcceptanceCriteria:
    """Direct tests for DM-6 acceptance criteria."""

    @pytest.fixture(scope="class")
    def benchmark(self):
        """Load the memory benchmark v1 dataset."""
        benchmark_path = _BENCHMARK_DIR / "memory_benchmark_v1.json"
        return load_benchmark(str(benchmark_path))

    def test_ac_3_benchmark_loads_and_validates(self, benchmark):
        """AC-3: Benchmark v1 loads and validates."""
        assert benchmark.benchmark_name == "hope-memory-cqe-v1"
        assert benchmark.benchmark_version == "1.0.0"
        assert len(benchmark.cases) >= 42
        assert len(benchmark.core_cases) >= 15
        assert len(benchmark.coverage_cases) >= 15
        assert len(benchmark.edge_cases) >= 10

    def test_ac_4_session_sequenced_execution_groups_cases(self, benchmark):
        """AC-4: Session-sequenced execution groups cases."""
        seed_path = _SEED_DIR / "memory_seed_v1_balanced.json"

        config = RunnerConfig(
            benchmark=benchmark,
            dry_run=True,
            memory_enabled=True,
            memory_seed_path=str(seed_path),
            memory_profile="balanced",
            memory_session_mode="sequential",
        )

        pipeline = EvaluationPipeline(config)
        report = pipeline.run()

        scenarios = {}
        for result in report.results:
            if result.session_metadata:
                scenario_id = result.session_metadata.get("scenario_id")
                session_index = result.session_metadata.get("session_index")
                if scenario_id not in scenarios:
                    scenarios[scenario_id] = {}
                if session_index not in scenarios[scenario_id]:
                    scenarios[scenario_id][session_index] = 0
                scenarios[scenario_id][session_index] += 1

        assert "SCENARIO-CAREER-TRANSITION" in scenarios
        assert scenarios["SCENARIO-CAREER-TRANSITION"].get(1, 0) >= 1
        assert scenarios["SCENARIO-CAREER-TRANSITION"].get(2, 0) >= 1
        assert scenarios["SCENARIO-CAREER-TRANSITION"].get(3, 0) >= 1

    def test_ac_5_results_tagged_with_session_metadata(self, benchmark):
        """AC-5: Results tagged with session_metadata."""
        seed_path = _SEED_DIR / "memory_seed_v1_balanced.json"

        config = RunnerConfig(
            benchmark=benchmark,
            dry_run=True,
            memory_enabled=True,
            memory_seed_path=str(seed_path),
            memory_profile="balanced",
            memory_session_mode="sequential",
        )

        pipeline = EvaluationPipeline(config)
        report = pipeline.run()

        scenario_results = [r for r in report.results if r.session_metadata]
        assert len(scenario_results) > 0

        for result in scenario_results:
            sm = result.session_metadata
            assert "scenario_id" in sm
            assert "session_index" in sm
            assert "total_sessions" in sm
            assert "session_mode" in sm

    def test_ac_7_metrics_score_on_benchmark_data(self, benchmark):
        """AC-7: M1/M2 score on benchmark data (no longer always-skip)."""
        seed_path = _SEED_DIR / "memory_seed_v1_balanced.json"

        config = RunnerConfig(
            benchmark=benchmark,
            dry_run=True,
            memory_enabled=True,
            memory_seed_path=str(seed_path),
            memory_profile="balanced",
            memory_session_mode="sequential",
        )

        pipeline = EvaluationPipeline(config)
        report = pipeline.run()

        m1_aggregate = report.quality_aggregates.get("memory_recall")
        m2_aggregate = report.quality_aggregates.get("memory_precision")

        assert m1_aggregate is not None
        assert m2_aggregate is not None
        assert m1_aggregate.cases_scored > 0, "M1 should score at least one case"
        assert m2_aggregate.cases_scored > 0, "M2 should score at least one case"
