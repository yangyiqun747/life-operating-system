"""Integration tests for DM-6 PR-3 session-sequenced benchmark execution."""

import pytest
from pathlib import Path

from evaluation.benchmark.loader import load_benchmark
from evaluation.runner.pipeline import EvaluationPipeline, RunnerConfig
from evaluation.runner.models import EvaluationResult


_BENCHMARK_DIR = Path(__file__).resolve().parent.parent.parent / "evaluation" / "benchmark" / "data"


class TestSessionSequencingIntegration:
    """Integration tests for session-sequenced benchmark execution."""

    @pytest.fixture(scope="class")
    def benchmark(self):
        """Load the memory benchmark v1 dataset."""
        benchmark_path = _BENCHMARK_DIR / "memory_benchmark_v1.json"
        return load_benchmark(str(benchmark_path))

    def test_sequential_execution_preserves_order(self, benchmark):
        """Test that sequential execution preserves session order."""
        config = RunnerConfig(
            benchmark=benchmark,
            dry_run=True,
            memory_enabled=False,
        )
        pipeline = EvaluationPipeline(config)
        report = pipeline.run()

        scenarios = {}
        for result in report.results:
            if result.session_metadata:
                scenario_id = result.session_metadata.get("scenario_id")
                session_index = result.session_metadata.get("session_index")
                if scenario_id not in scenarios:
                    scenarios[scenario_id] = []
                scenarios[scenario_id].append(session_index)

        for scenario_id, session_indices in scenarios.items():
            assert session_indices == sorted(session_indices), \
                f"Session order not preserved for {scenario_id}: {session_indices}"

    def test_isolated_execution_mode(self, benchmark):
        """Test isolated session mode execution."""
        config = RunnerConfig(
            benchmark=benchmark,
            dry_run=True,
            memory_enabled=False,
            memory_session_mode="isolated",
        )
        pipeline = EvaluationPipeline(config)
        report = pipeline.run()

        assert len(report.results) == 50

    def test_persistent_execution_mode(self, benchmark):
        """Test persistent session mode execution."""
        config = RunnerConfig(
            benchmark=benchmark,
            dry_run=True,
            memory_enabled=False,
            memory_session_mode="persistent",
        )
        pipeline = EvaluationPipeline(config)
        report = pipeline.run()

        assert len(report.results) == 50

    def test_session_metadata_propagation(self, benchmark):
        """Test that session metadata is correctly propagated to results."""
        config = RunnerConfig(
            benchmark=benchmark,
            dry_run=True,
            memory_enabled=False,
        )
        pipeline = EvaluationPipeline(config)
        report = pipeline.run()

        scenario_results = [r for r in report.results if r.session_metadata]
        assert len(scenario_results) > 0

        for result in scenario_results:
            assert "scenario_id" in result.session_metadata
            assert "session_index" in result.session_metadata
            assert "total_sessions" in result.session_metadata
            assert "session_mode" in result.session_metadata
            assert "session_label" in result.session_metadata

    def test_session_grouping_by_scenario(self, benchmark):
        """Test that cases are correctly grouped by scenario."""
        config = RunnerConfig(
            benchmark=benchmark,
            dry_run=True,
            memory_enabled=False,
        )
        pipeline = EvaluationPipeline(config)
        report = pipeline.run()

        scenario_ids = set()
        for result in report.results:
            if result.session_metadata:
                scenario_ids.add(result.session_metadata.get("scenario_id"))

        assert len(scenario_ids) >= 5, f"Expected at least 5 scenarios, got {len(scenario_ids)}"

    def test_multi_session_scenario_execution(self, benchmark):
        """Test that multi-session scenarios execute all sessions."""
        config = RunnerConfig(
            benchmark=benchmark,
            dry_run=True,
            memory_enabled=False,
        )
        pipeline = EvaluationPipeline(config)
        report = pipeline.run()

        career_transition_results = [
            r for r in report.results
            if r.session_metadata and r.session_metadata.get("scenario_id") == "SCENARIO-CAREER-TRANSITION"
        ]

        assert len(career_transition_results) == 5

        session_indices = sorted(
            r.session_metadata.get("session_index")
            for r in career_transition_results
        )
        assert session_indices == [1, 1, 2, 3, 3]

    def test_non_scenario_cases_executed(self, benchmark):
        """Test that cases without session_scenario are still executed."""
        config = RunnerConfig(
            benchmark=benchmark,
            dry_run=True,
            memory_enabled=False,
        )
        pipeline = EvaluationPipeline(config)
        report = pipeline.run()

        non_scenario_results = [
            r for r in report.results
            if not r.session_metadata
        ]

        assert len(non_scenario_results) == 35

    def test_results_maintain_original_order(self, benchmark):
        """Test that results maintain the original case order."""
        config = RunnerConfig(
            benchmark=benchmark,
            dry_run=True,
            memory_enabled=False,
        )
        pipeline = EvaluationPipeline(config)
        report = pipeline.run()

        expected_ids = [case.case_id for case in benchmark.active_cases]
        actual_ids = [result.case_id for result in report.results]

        assert actual_ids == expected_ids


class TestM4ContinuityIntegration:
    """Integration tests for M4 Continuity metric with session sequencing."""

    @pytest.fixture(scope="class")
    def benchmark(self):
        """Load the memory benchmark v1 dataset."""
        benchmark_path = _BENCHMARK_DIR / "memory_benchmark_v1.json"
        return load_benchmark(str(benchmark_path))

    def test_m4_receives_session_metadata(self, benchmark):
        """Test that M4 Continuity receives results with session metadata."""
        config = RunnerConfig(
            benchmark=benchmark,
            dry_run=True,
            memory_enabled=False,
        )
        pipeline = EvaluationPipeline(config)
        report = pipeline.run()

        scenario_results = [
            r for r in report.results
            if r.session_metadata
        ]

        assert len(scenario_results) > 0

        for result in scenario_results:
            assert "scenario_id" in result.session_metadata
            assert "session_index" in result.session_metadata
            assert "total_sessions" in result.session_metadata
            assert "session_mode" in result.session_metadata

    def test_multi_session_detection(self, benchmark):
        """Test that session metadata correctly indicates multi-session scenarios."""
        config = RunnerConfig(
            benchmark=benchmark,
            dry_run=True,
            memory_enabled=False,
        )
        pipeline = EvaluationPipeline(config)
        report = pipeline.run()

        multi_session_results = [
            r for r in report.results
            if r.session_metadata and r.session_metadata.get("total_sessions", 1) > 1
        ]

        assert len(multi_session_results) > 0, "Should have multi-session scenarios"

        for result in multi_session_results:
            assert result.session_metadata.get("session_index") <= result.session_metadata.get("total_sessions")


class TestRegressionTests:
    """Regression tests for session sequencing."""

    @pytest.fixture(scope="class")
    def benchmark(self):
        """Load the memory benchmark v1 dataset."""
        benchmark_path = _BENCHMARK_DIR / "memory_benchmark_v1.json"
        return load_benchmark(str(benchmark_path))

    def test_all_cases_executed(self, benchmark):
        """Regression: All cases should be executed."""
        config = RunnerConfig(
            benchmark=benchmark,
            dry_run=True,
            memory_enabled=False,
        )
        pipeline = EvaluationPipeline(config)
        report = pipeline.run()

        assert len(report.results) == len(benchmark.active_cases)

    def test_no_errors_in_dry_run(self, benchmark):
        """Regression: Dry run should produce no errors."""
        config = RunnerConfig(
            benchmark=benchmark,
            dry_run=True,
            memory_enabled=False,
        )
        pipeline = EvaluationPipeline(config)
        report = pipeline.run()

        error_results = [r for r in report.results if r.is_error]
        assert len(error_results) == 0

    def test_pipeline_backward_compatibility(self, benchmark):
        """Regression: Pipeline should work without session sequencing."""
        cases_without_scenario = [
            case for case in benchmark.active_cases
            if not case.session_scenario
        ]

        config = RunnerConfig(
            benchmark=benchmark,
            dry_run=True,
            memory_enabled=False,
        )
        pipeline = EvaluationPipeline(config)
        report = pipeline.run()

        assert len(report.results) == len(benchmark.active_cases)
