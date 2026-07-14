"""
Tests for calibration evaluator.

Covers:
  - CalibrationEvaluator construction
  - evaluate() with single and multiple cases
  - ObservedScore structure and values
  - Metric not in registry (skips gracefully)
  - Metric scoring error (skips gracefully)
  - Query helpers (get_scores_for_case, etc.)
"""

from __future__ import annotations

from typing import Dict
from unittest.mock import MagicMock

import pytest

from evaluation.calibration.config import CalibrationConfig
from evaluation.calibration.evaluator import CalibrationEvaluator
from evaluation.calibration.models import (
    GoldCase,
    GoldResponse,
    MetricRange,
    ObservedScore,
    ScoreRange,
)
from evaluation.metrics.base import Metric, MetricScore


# ---------------------------------------------------------------------------
# Fake metric for testing
# ---------------------------------------------------------------------------


class _FakeWarmthMetric(Metric):
    """A predictable metric that returns a fixed score."""

    name = "warmth"
    version = "1.0"
    type = "rule"
    category = "quality"

    def __init__(self, fixed_score: float = 0.75) -> None:
        self._fixed_score = fixed_score
        self.call_count = 0

    def score(self, case, result) -> MetricScore:
        self.call_count += 1
        return MetricScore(
            metric_name=self.name,
            score=self._fixed_score,
            details={"call": self.call_count},
            threshold=0.5,
            passed=self._fixed_score >= 0.5,
            category=self.category,
        )


class _FakeErrorMetric(Metric):
    """A metric that always raises."""

    name = "error_metric"
    version = "1.0"
    type = "rule"
    category = "quality"

    def score(self, case, result) -> MetricScore:
        raise RuntimeError("Simulated metric failure")


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def fake_metrics() -> Dict[str, Metric]:
    return {
        "warmth": _FakeWarmthMetric(fixed_score=0.75),
        "error_metric": _FakeErrorMetric(),
    }


@pytest.fixture
def evaluator(
    fake_metrics: Dict[str, Metric],
) -> CalibrationEvaluator:
    return CalibrationEvaluator(fake_metrics)


@pytest.fixture
def gold_case_with_two_levels(
    sample_gold_response_excellent: GoldResponse,
    sample_gold_response_poor: GoldResponse,
) -> GoldCase:
    mr = MetricRange(
        metric_name="warmth",
        excellent_range=ScoreRange(0.65, 0.95),
        average_range=ScoreRange(0.40, 0.70),
        poor_range=ScoreRange(0.05, 0.40),
        tolerance=0.1,
    )
    return GoldCase(
        case_id="GOLD-001",
        category="Test",
        intent="test",
        user_profile={"name": "T"},
        user_message="Hello",
        expected_state="EXPRESSION",
        expected_strategy="LISTENING",
        expected_response_characteristics=[],
        difficulty="Easy",
        gold_responses=[
            sample_gold_response_excellent,
            sample_gold_response_poor,
        ],
        expected_quality_level="average",
        expected_metric_ranges={"warmth": mr},
    )


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestCalibrationEvaluatorConstruction:
    def test_constructs_with_metrics(
        self, fake_metrics: Dict[str, Metric],
    ) -> None:
        evaluator = CalibrationEvaluator(fake_metrics)
        assert evaluator is not None
        assert evaluator._metrics is fake_metrics

    def test_constructs_with_empty_metrics(self) -> None:
        evaluator = CalibrationEvaluator({})
        assert evaluator._metrics == {}


class TestEvaluate:
    def test_returns_dict_keyed_by_metric_name(
        self, evaluator: CalibrationEvaluator,
        gold_case_with_two_levels: GoldCase,
    ) -> None:
        observed = evaluator.evaluate([gold_case_with_two_levels])
        assert isinstance(observed, dict)
        assert "warmth" in observed

    def test_produces_observed_scores(
        self, evaluator: CalibrationEvaluator,
        gold_case_with_two_levels: GoldCase,
    ) -> None:
        observed = evaluator.evaluate([gold_case_with_two_levels])
        scores = observed["warmth"]
        # 2 gold responses × 1 metric = 2 observed scores
        assert len(scores) == 2

    def test_observed_score_structure(
        self, evaluator: CalibrationEvaluator,
        gold_case_with_two_levels: GoldCase,
    ) -> None:
        observed = evaluator.evaluate([gold_case_with_two_levels])
        score = observed["warmth"][0]
        assert isinstance(score, ObservedScore)
        assert score.case_id == "GOLD-001"
        assert score.metric_name == "warmth"
        assert score.quality_level in ("excellent", "poor")
        assert score.score == 0.75
        assert score.passed is True
        assert "call" in score.details

    def test_quality_levels_distributed(
        self, evaluator: CalibrationEvaluator,
        gold_case_with_two_levels: GoldCase,
    ) -> None:
        observed = evaluator.evaluate([gold_case_with_two_levels])
        levels = {s.quality_level for s in observed["warmth"]}
        assert levels == {"excellent", "poor"}

    def test_expected_range_preserved(
        self, evaluator: CalibrationEvaluator,
        gold_case_with_two_levels: GoldCase,
    ) -> None:
        observed = evaluator.evaluate([gold_case_with_two_levels])
        for score in observed["warmth"]:
            assert score.expected_range.metric_name == "warmth"

    def test_multiple_cases(
        self,
        evaluator: CalibrationEvaluator,
        gold_case_with_two_levels: GoldCase,
        sample_gold_response_excellent: GoldResponse,
        sample_gold_response_poor: GoldResponse,
    ) -> None:
        mr = MetricRange(
            metric_name="warmth",
            excellent_range=ScoreRange(0.5, 0.9),
            average_range=ScoreRange(0.3, 0.6),
            poor_range=ScoreRange(0.0, 0.3),
            tolerance=0.1,
        )
        case2 = GoldCase(
            case_id="GOLD-002",
            category="Test",
            intent="test",
            user_profile={"name": "T"},
            user_message="Hi again",
            expected_state="EXPRESSION",
            expected_strategy="LISTENING",
            expected_response_characteristics=[],
            difficulty="Medium",
            gold_responses=[
                sample_gold_response_excellent,
                sample_gold_response_poor,
            ],
            expected_quality_level="average",
            expected_metric_ranges={"warmth": mr},
        )
        observed = evaluator.evaluate(
            [gold_case_with_two_levels, case2]
        )
        # 2 cases × 2 responses × 1 metric = 4 scores
        assert len(observed["warmth"]) == 4
        case_ids = {s.case_id for s in observed["warmth"]}
        assert case_ids == {"GOLD-001", "GOLD-002"}


class TestEvaluateEdgeCases:
    def test_empty_cases(self, evaluator: CalibrationEvaluator) -> None:
        observed = evaluator.evaluate([])
        assert observed == {}

    def test_metric_not_in_registry(
        self,
        sample_gold_response_excellent: GoldResponse,
        sample_gold_response_poor: GoldResponse,
    ) -> None:
        """Metric listed in expected_metric_ranges but not in registry
        should be silently skipped."""
        evaluator = CalibrationEvaluator({})  # empty registry
        mr = MetricRange(
            metric_name="warmth",
            excellent_range=ScoreRange(0.6, 0.9),
            average_range=ScoreRange(0.4, 0.7),
            poor_range=ScoreRange(0.0, 0.4),
        )
        case = GoldCase(
            case_id="GOLD-001",
            category="Test",
            intent="test",
            user_profile={"name": "T"},
            user_message="Hello",
            expected_state="EXPRESSION",
            expected_strategy="LISTENING",
            expected_response_characteristics=[],
            difficulty="Easy",
            gold_responses=[
                sample_gold_response_excellent,
                sample_gold_response_poor,
            ],
            expected_quality_level="average",
            expected_metric_ranges={"warmth": mr},
        )
        observed = evaluator.evaluate([case])
        # warmth is in expected_metric_ranges but not in registry
        assert observed.get("warmth", []) == []

    def test_metric_raises_error(
        self,
        sample_gold_response_excellent: GoldResponse,
        sample_gold_response_poor: GoldResponse,
    ) -> None:
        """When a metric raises, the case is skipped for that metric."""
        mr = MetricRange(
            metric_name="error_metric",
            excellent_range=ScoreRange(0.6, 0.9),
            average_range=ScoreRange(0.4, 0.7),
            poor_range=ScoreRange(0.0, 0.4),
        )
        case = GoldCase(
            case_id="GOLD-001",
            category="Test",
            intent="test",
            user_profile={"name": "T"},
            user_message="Hello",
            expected_state="EXPRESSION",
            expected_strategy="LISTENING",
            expected_response_characteristics=[],
            difficulty="Easy",
            gold_responses=[
                sample_gold_response_excellent,
                sample_gold_response_poor,
            ],
            expected_quality_level="average",
            expected_metric_ranges={"error_metric": mr},
        )
        evaluator = CalibrationEvaluator(
            {"error_metric": _FakeErrorMetric()}
        )
        observed = evaluator.evaluate([case])
        # Error metric raises → no scores produced
        assert observed.get("error_metric", []) == []

    def test_case_with_empty_expected_ranges(
        self,
        evaluator: CalibrationEvaluator,
        sample_gold_response_excellent: GoldResponse,
        sample_gold_response_poor: GoldResponse,
    ) -> None:
        """Case with no expected metric ranges produces no scores."""
        case = GoldCase(
            case_id="GOLD-EMPTY",
            category="Test",
            intent="test",
            user_profile={"name": "T"},
            user_message="Hello",
            expected_state="EXPRESSION",
            expected_strategy="LISTENING",
            expected_response_characteristics=[],
            difficulty="Easy",
            gold_responses=[
                sample_gold_response_excellent,
                sample_gold_response_poor,
            ],
            expected_quality_level="average",
            expected_metric_ranges={},
        )
        observed = evaluator.evaluate([case])
        assert observed == {}

    def test_single_gold_response_scored_once_per_metric(
        self, evaluator: CalibrationEvaluator,
        gold_case_with_two_levels: GoldCase,
    ) -> None:
        """Each gold response should be scored exactly once per metric."""
        observed = evaluator.evaluate([gold_case_with_two_levels])
        counts_by_level: Dict[str, int] = {}
        for s in observed["warmth"]:
            counts_by_level[s.quality_level] = (
                counts_by_level.get(s.quality_level, 0) + 1
            )
        assert counts_by_level.get("excellent") == 1
        assert counts_by_level.get("poor") == 1


class TestQueryHelpers:
    def test_get_scores_for_case(
        self, evaluator: CalibrationEvaluator,
        gold_case_with_two_levels: GoldCase,
    ) -> None:
        observed = evaluator.evaluate([gold_case_with_two_levels])
        found = evaluator.get_scores_for_case(observed, "GOLD-001")
        assert len(found) == 2

    def test_get_scores_for_case_not_found(
        self, evaluator: CalibrationEvaluator,
        gold_case_with_two_levels: GoldCase,
    ) -> None:
        observed = evaluator.evaluate([gold_case_with_two_levels])
        found = evaluator.get_scores_for_case(observed, "NONEXISTENT")
        assert found == []

    def test_get_scores_for_metric(
        self, evaluator: CalibrationEvaluator,
        gold_case_with_two_levels: GoldCase,
    ) -> None:
        observed = evaluator.evaluate([gold_case_with_two_levels])
        found = evaluator.get_scores_for_metric(observed, "warmth")
        assert len(found) == 2

    def test_get_scores_by_quality(
        self, evaluator: CalibrationEvaluator,
        gold_case_with_two_levels: GoldCase,
    ) -> None:
        observed = evaluator.evaluate([gold_case_with_two_levels])
        excellent = evaluator.get_scores_by_quality(
            observed, "warmth", "excellent"
        )
        assert len(excellent) == 1
        assert excellent[0].quality_level == "excellent"
