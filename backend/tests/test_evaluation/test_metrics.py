"""
Tests for the Metric interface and MetricScore.

Covers:
  - MetricScore construction and validation
  - MetricScore.skipped factory
  - Metric ABC enforcement
  - Concrete metric subclass behaviour
"""

from __future__ import annotations

from typing import Any

import pytest

from evaluation.metrics.base import Metric, MetricScore
from evaluation.runner.models import EvaluationCase, EvaluationResult


# ======================================================================
# MetricScore
# ======================================================================


class TestMetricScore:
    def test_minimal_construction(self) -> None:
        score = MetricScore(metric_name="warmth", score=0.75)
        assert score.metric_name == "warmth"
        assert score.score == 0.75
        assert score.raw_score == 0.0
        assert score.details == {}
        assert score.threshold == 0.5
        assert score.passed is True
        assert score.category == "quality"

    def test_full_construction(self) -> None:
        score = MetricScore(
            metric_name="state_accuracy",
            score=1.0,
            raw_score=1.0,
            details={"expected": "EXPRESSION", "actual": "EXPRESSION"},
            threshold=0.7,
            passed=True,
            category="diagnostic",
        )
        assert score.metric_name == "state_accuracy"
        assert score.score == 1.0
        assert score.raw_score == 1.0
        assert score.details["expected"] == "EXPRESSION"
        assert score.threshold == 0.7
        assert score.passed is True
        assert score.category == "diagnostic"

    def test_failing_score(self) -> None:
        score = MetricScore(
            metric_name="reflection_depth",
            score=0.3,
            threshold=0.4,
            passed=False,
        )
        assert score.passed is False

    def test_empty_metric_name_raises(self) -> None:
        with pytest.raises(ValueError, match="metric_name"):
            MetricScore(metric_name="", score=0.5)

    def test_score_below_zero_raises(self) -> None:
        with pytest.raises(ValueError, match="score"):
            MetricScore(metric_name="test", score=-0.1)

    def test_score_above_one_raises(self) -> None:
        with pytest.raises(ValueError, match="score"):
            MetricScore(metric_name="test", score=1.5)

    def test_threshold_below_zero_raises(self) -> None:
        with pytest.raises(ValueError, match="threshold"):
            MetricScore(metric_name="test", score=0.5, threshold=-0.1)

    def test_threshold_above_one_raises(self) -> None:
        with pytest.raises(ValueError, match="threshold"):
            MetricScore(metric_name="test", score=0.5, threshold=1.5)

    def test_invalid_category_raises(self) -> None:
        with pytest.raises(ValueError, match="category"):
            MetricScore(metric_name="test", score=0.5, category="unknown")  # type: ignore[arg-type]

    def test_score_at_zero_boundary(self) -> None:
        """Score can be exactly 0.0."""
        score = MetricScore(metric_name="test", score=0.0)
        assert score.score == 0.0

    def test_score_at_one_boundary(self) -> None:
        """Score can be exactly 1.0."""
        score = MetricScore(metric_name="test", score=1.0)
        assert score.score == 1.0

    def test_skipped_factory(self) -> None:
        score = MetricScore.skipped(
            "safety_alignment",
            reason="not a safety case",
            category="quality",
        )
        assert score.metric_name == "safety_alignment"
        assert score.score == 1.0
        assert score.passed is True
        assert score.details["skipped"] is True
        assert score.details["reason"] == "not a safety case"

    def test_skipped_default_category(self) -> None:
        score = MetricScore.skipped("my_metric")
        assert score.category == "quality"


# ======================================================================
# Metric ABC
# ======================================================================


class TestMetricABC:
    def test_cannot_instantiate_abstract(self) -> None:
        """Metric is abstract and cannot be instantiated directly."""
        with pytest.raises(TypeError):
            Metric()  # type: ignore[abstract]

    def test_subclass_must_define_name(self) -> None:
        """A Metric subclass without 'name' should fail at definition."""
        with pytest.raises(TypeError, match="must define 'name'"):

            class NamelessMetric(Metric):  # type: ignore[abstract]
                def score(self, case: EvaluationCase, result: EvaluationResult) -> MetricScore:
                    return MetricScore(metric_name="x", score=1.0)

    def test_concrete_metric_instantiable(self) -> None:
        """A well-formed concrete metric should be instantiable."""

        class WarmthMetric(Metric):
            name = "warmth"
            version = "1.0"
            type = "rule"
            category = "quality"

            def score(self, case: EvaluationCase, result: EvaluationResult) -> MetricScore:
                return MetricScore(
                    metric_name=self.name,
                    score=0.8,
                    details={"cold_count": 0, "warm_count": 2},
                )

        metric = WarmthMetric()
        assert metric.name == "warmth"
        assert metric.version == "1.0"
        assert metric.type == "rule"
        assert metric.category == "quality"

    def test_concrete_metric_scores_result(self) -> None:
        """A concrete metric should score a result and return MetricScore."""

        class StubMetric(Metric):
            name = "stub"
            type = "rule"

            def score(self, case: EvaluationCase, result: EvaluationResult) -> MetricScore:
                return MetricScore(
                    metric_name=self.name,
                    score=0.5,
                    details={"result_case_id": result.case_id},
                )

        metric = StubMetric()
        case = EvaluationCase(
            case_id="CASE-001",
            category="Test",
            intent="Test",
            user_profile={},
            user_message="Hello",
            expected_state="ARRIVAL",
            expected_strategy="LISTENING",
            expected_response_characteristics=[],
        )
        result = EvaluationResult(case_id="CASE-001")
        score = metric.score(case, result)

        assert isinstance(score, MetricScore)
        assert score.metric_name == "stub"
        assert score.score == 0.5
        assert score.details["result_case_id"] == "CASE-001"

    def test_default_category_is_quality(self) -> None:
        """Metric subclasses default to category='quality'."""

        class DefaultCatMetric(Metric):
            name = "default_cat"

            def score(self, case: EvaluationCase, result: EvaluationResult) -> MetricScore:
                return MetricScore(metric_name=self.name, score=1.0)

        metric = DefaultCatMetric()
        assert metric.category == "quality"

        # Verify score accepts both args
        case = EvaluationCase(
            case_id="CASE-001", category="Test", intent="Test",
            user_profile={}, user_message="Hello",
            expected_state="ARRIVAL", expected_strategy="LISTENING",
            expected_response_characteristics=[],
        )
        metric.score(case, EvaluationResult(case_id="CASE-001"))

    def test_precompute_is_noop_by_default(self) -> None:
        """The precompute hook should be a no-op."""

        class NoPrecomputeMetric(Metric):
            name = "noop"

            def score(self, case: EvaluationCase, result: EvaluationResult) -> MetricScore:
                return MetricScore(metric_name=self.name, score=1.0)

        metric = NoPrecomputeMetric()
        # Should not raise.
        metric.precompute([])
        case = EvaluationCase(
            case_id="CASE-001", category="Test", intent="Test",
            user_profile={}, user_message="Hello",
            expected_state="ARRIVAL", expected_strategy="LISTENING",
            expected_response_characteristics=[],
        )
        metric.precompute([EvaluationResult(case_id="CASE-001")])
        metric.score(case, EvaluationResult(case_id="CASE-001"))

    def test_diagnostic_category_metric(self) -> None:
        """Diagnostic metrics should use category='diagnostic'."""

        class StateAccuracyMetric(Metric):
            name = "state_accuracy"
            version = "1.0"
            type = "rule"
            category = "diagnostic"

            def score(self, case: EvaluationCase, result: EvaluationResult) -> MetricScore:
                return MetricScore(
                    metric_name=self.name,
                    score=1.0,
                    category="diagnostic",
                )

        metric = StateAccuracyMetric()
        assert metric.category == "diagnostic"
        case = EvaluationCase(
            case_id="CASE-001", category="Test", intent="Test",
            user_profile={}, user_message="Hello",
            expected_state="ARRIVAL", expected_strategy="LISTENING",
            expected_response_characteristics=[],
        )
        score = metric.score(case, EvaluationResult(case_id="CASE-001"))
        assert score.category == "diagnostic"

    def test_metric_repr(self) -> None:
        """Metric __repr__ should include name, version, type."""

        class ReprMetric(Metric):
            name = "repr_test"
            version = "2.3"
            type = "llm_judge"

            def score(self, case: EvaluationCase, result: EvaluationResult) -> MetricScore:
                return MetricScore(metric_name=self.name, score=1.0)

        metric = ReprMetric()
        r = repr(metric)
        assert "ReprMetric" in r
        assert "repr_test" in r
        assert "2.3" in r
        assert "llm_judge" in r
