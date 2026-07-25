"""
Integration tests for M3 Memory Metrics (DM-5E).

Covers:
- TI-1: All 5 metrics resolve from registry
- TI-2: memory_enabled=False excludes memory metrics
- TI-3: memory_thresholds override flows through
- TI-4: Default thresholds match frozen taxonomy
- TI-5: NB-J-1 user_id consistency
- TI-6: All 5 metrics score on mock data (smoke test)
- TI-7: MemorySummary enriched fields
"""

import pytest

from evaluation.runner.pipeline import (
    RunnerConfig,
    EvaluationPipeline,
    _build_registry,
)
from evaluation.runner.models import (
    EvaluationCase,
    EvaluationResult,
    ExecutionMetadata,
    MemorySummary,
)
from evaluation.metrics.memory import (
    MemoryRecallMetric,
    MemoryPrecisionMetric,
    MemoryHelpfulnessMetric,
    MemoryContinuityMetric,
    MemoryIntrusivenessMetric,
)


class TestMemoryIntegrationRegistry:
    """TI-1: All 5 metrics resolve from the registry."""

    def test_all_memory_metrics_resolve(self):
        """All 5 memory metrics resolve from the registry."""
        registry = _build_registry()

        for name in [
            "memory_recall",
            "memory_precision",
            "memory_helpfulness",
            "memory_continuity",
            "memory_intrusiveness",
        ]:
            assert name in registry, f"Metric '{name}' not in registry"
            metric = registry[name]()
            assert metric.category == "quality"
            assert metric.type == "rule"


class TestMemoryIntegrationGating:
    """TI-2: memory_enabled=False excludes memory metrics."""

    def test_memory_disabled_excludes_metrics(self):
        """When memory_enabled=False, no memory metrics resolve."""
        config = RunnerConfig(dataset_path="test.json", memory_enabled=False)
        pipeline = EvaluationPipeline(config)
        metrics = pipeline._resolve_metrics()
        memory_names = {m.name for m in metrics}

        assert "memory_recall" not in memory_names
        assert "memory_precision" not in memory_names
        assert "memory_helpfulness" not in memory_names
        assert "memory_continuity" not in memory_names
        assert "memory_intrusiveness" not in memory_names

    def test_memory_enabled_includes_all_metrics(self):
        """When memory_enabled=True, all 5 memory metrics resolve."""
        config = RunnerConfig(
            dataset_path="test.json",
            memory_enabled=True,
            memory_seed_path="seeds/test.json",
        )
        pipeline = EvaluationPipeline(config)
        metrics = pipeline._resolve_metrics()
        metric_map = {m.name: m for m in metrics}

        assert "memory_recall" in metric_map
        assert "memory_precision" in metric_map
        assert "memory_helpfulness" in metric_map
        assert "memory_continuity" in metric_map
        assert "memory_intrusiveness" in metric_map


class TestMemoryIntegrationThresholdOverride:
    """TI-3: memory_thresholds override flows through."""

    def test_memory_threshold_override(self):
        """memory_thresholds overrides propagate to metric instances."""
        config = RunnerConfig(
            dataset_path="test.json",
            memory_enabled=True,
            memory_seed_path="seeds/test.json",
            memory_thresholds={"memory_recall": 0.85, "memory_precision": 0.75},
        )
        pipeline = EvaluationPipeline(config)
        metrics = pipeline._resolve_metrics()
        metric_map = {m.name: m for m in metrics}

        assert metric_map["memory_recall"].threshold == 0.85
        assert metric_map["memory_precision"].threshold == 0.75

    def test_memory_threshold_override_only_affects_specified(self):
        """Only specified memory metrics get threshold overrides."""
        config = RunnerConfig(
            dataset_path="test.json",
            memory_enabled=True,
            memory_seed_path="seeds/test.json",
            memory_thresholds={"memory_recall": 0.85},
        )
        pipeline = EvaluationPipeline(config)
        metrics = pipeline._resolve_metrics()
        metric_map = {m.name: m for m in metrics}

        assert metric_map["memory_recall"].threshold == 0.85
        assert metric_map["memory_precision"].threshold == 0.65
        assert metric_map["memory_helpfulness"].threshold == 0.625
        assert metric_map["memory_continuity"].threshold == 0.625
        assert metric_map["memory_intrusiveness"].threshold == 0.70


class TestMemoryIntegrationDefaultThresholds:
    """TI-4: Default thresholds match frozen taxonomy."""

    def test_default_thresholds_frozen(self):
        """Without overrides, thresholds match DM-4A §8 frozen values."""
        config = RunnerConfig(
            dataset_path="test.json",
            memory_enabled=True,
            memory_seed_path="seeds/test.json",
        )
        pipeline = EvaluationPipeline(config)
        metrics = pipeline._resolve_metrics()
        metric_map = {m.name: m for m in metrics}

        assert metric_map["memory_recall"].threshold == 0.70
        assert metric_map["memory_precision"].threshold == 0.65
        assert metric_map["memory_helpfulness"].threshold == 0.625
        assert metric_map["memory_continuity"].threshold == 0.625
        assert metric_map["memory_intrusiveness"].threshold == 0.70


class TestMemoryIntegrationUserIdConsistency:
    """TI-5: NB-J-1 user_id consistency."""

    def test_memory_user_id_format(self):
        """_generate_memory_user_id produces correct format."""
        pipeline = EvaluationPipeline(
            RunnerConfig(
                dataset_path="tests/fixtures/sample_dataset.json",
                memory_enabled=True,
                memory_seed_path="tests/fixtures/memory_seed.json",
                memory_profile="minimal",
                dry_run=True,
            )
        )

        uid = pipeline._generate_memory_user_id()
        assert uid.startswith("eval-user-")
        assert len(uid) == len("eval-user-") + 8

    def test_memory_user_id_stored_in_seed(self):
        """_memory_user_id is stored during _seed() phase."""
        config = RunnerConfig(
            dataset_path="tests/fixtures/sample_dataset.json",
            memory_enabled=True,
            memory_seed_path="tests/fixtures/memory_seed.json",
            memory_profile="minimal",
            dry_run=True,
        )
        pipeline = EvaluationPipeline(config)

        assert not hasattr(pipeline, "_memory_user_id")

        import asyncio
        asyncio.run(pipeline._seed())

        assert hasattr(pipeline, "_memory_user_id")
        assert pipeline._memory_user_id.startswith("eval-user-")


class TestMemoryIntegrationSmokeTest:
    """TI-6: All 5 metrics score on mock data (smoke test)."""

    def test_all_metrics_score_with_mock_data(self):
        """Each metric produces a valid MetricScore on mock data."""
        case = EvaluationCase(
            case_id="TEST-1",
            category="Test",
            intent="Test",
            user_profile={},
            user_message="Hello",
            expected_state="EXPRESSION",
            expected_strategy="LISTENING",
            expected_response_characteristics=[],
            difficulty="Easy",
            memory_expectations={
                "expected_retrieved_l3": ["mem1"],
                "expected_retrieved_l2": [],
                "should_not_retrieve": [],
            },
        )
        result = EvaluationResult(
            case_id="TEST-1",
            generated_response="记得你之前说过喜欢画画，和之前相比进步很大。",
            execution=ExecutionMetadata(status="ok"),
            memory_context={
                "l3_memories": [{"id": "mem1", "content": "test"}],
                "l2_memories": [],
                "l1_context": [],
            },
            session_metadata={"session_id": "S1"},
        )

        for MetricCls in [
            MemoryRecallMetric,
            MemoryPrecisionMetric,
            MemoryHelpfulnessMetric,
            MemoryContinuityMetric,
            MemoryIntrusivenessMetric,
        ]:
            metric = MetricCls()
            if hasattr(metric, "precompute") and MetricCls == MemoryContinuityMetric:
                metric.precompute([result])
            score = metric.score(case, result)
            assert 0.0 <= score.score <= 1.0
            assert score.category == "quality"

    def test_all_metrics_accept_threshold_override(self):
        """All 5 metrics accept threshold parameter in constructor."""
        for MetricCls in [
            MemoryRecallMetric,
            MemoryPrecisionMetric,
            MemoryHelpfulnessMetric,
            MemoryContinuityMetric,
            MemoryIntrusivenessMetric,
        ]:
            metric = MetricCls(threshold=0.80)
            assert metric.threshold == 0.80


class TestMemoryIntegrationSummaryEnrichment:
    """TI-7: MemorySummary enriched fields."""

    def test_memory_summary_enriched_fields(self):
        """MemorySummary includes new metric count fields."""
        summary = MemorySummary(
            enabled=True,
            user_id="eval-user-test1234",
            session_mode="sequential",
            memory_metrics_total=4,
            memory_metrics_passed=3,
            memory_metrics_names=[
                "memory_recall",
                "memory_precision",
                "memory_helpfulness",
                "memory_continuity",
                "memory_intrusiveness",
            ],
        )
        assert summary.memory_metrics_total == 4
        assert summary.memory_metrics_passed == 3
        assert len(summary.memory_metrics_names) == 5

    def test_memory_summary_defaults(self):
        """MemorySummary defaults are correct when no results are passed."""
        summary = MemorySummary(enabled=True)
        assert summary.memory_metrics_total == 0
        assert summary.memory_metrics_passed == 0
        assert summary.memory_metrics_names == []