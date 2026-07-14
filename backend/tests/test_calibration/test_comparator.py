"""
Tests for calibration comparator.

Covers:
  - compare_scores() produces correct statuses
  - Status determination: in_range, warning, failure
  - Deviation sign and magnitude
  - Tolerance band behaviour
  - Edge cases: empty input, single score
  - Aggregation helpers
"""

from __future__ import annotations

import pytest

from evaluation.calibration.comparator import (
    compare_scores,
    get_comparison_summary,
    get_failures,
)
from evaluation.calibration.models import (
    COMPARISON_FAILURE,
    COMPARISON_IN_RANGE,
    COMPARISON_WARNING,
    ComparisonResult,
    MetricRange,
    ObservedScore,
    ScoreRange,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def sample_metric_range() -> MetricRange:
    return MetricRange(
        metric_name="warmth",
        excellent_range=ScoreRange(0.65, 0.95),
        average_range=ScoreRange(0.40, 0.70),
        poor_range=ScoreRange(0.05, 0.40),
        tolerance=0.1,
    )


@pytest.fixture
def make_observed():
    """Factory to create an ObservedScore quickly."""

    def _make(
        case_id: str = "GOLD-001",
        metric_name: str = "warmth",
        quality_level: str = "excellent",
        score: float = 0.80,
        metric_range: MetricRange | None = None,
    ) -> ObservedScore:
        if metric_range is None:
            metric_range = MetricRange(
                metric_name=metric_name,
                excellent_range=ScoreRange(0.65, 0.95),
                average_range=ScoreRange(0.40, 0.70),
                poor_range=ScoreRange(0.05, 0.40),
                tolerance=0.1,
            )
        return ObservedScore(
            case_id=case_id,
            metric_name=metric_name,
            quality_level=quality_level,
            score=score,
            expected_range=metric_range,
            details={},
            passed=True,
        )

    return _make


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestCompareScores:
    def test_in_range_score(
        self, make_observed, sample_metric_range: MetricRange,
    ) -> None:
        obs = make_observed(
            quality_level="excellent", score=0.80,
            metric_range=sample_metric_range,
        )
        comparisons = compare_scores({"warmth": [obs]})
        assert len(comparisons["warmth"]) == 1
        assert comparisons["warmth"][0].status == COMPARISON_IN_RANGE
        assert comparisons["warmth"][0].deviation == 0.0

    def test_warning_low(
        self, make_observed, sample_metric_range: MetricRange,
    ) -> None:
        """Score slightly below lower bound, within tolerance."""
        obs = make_observed(
            quality_level="excellent", score=0.60,
            metric_range=sample_metric_range,
        )
        # lower_bound=0.65, tolerance=0.1 → 0.60 is in tolerance band
        comparisons = compare_scores({"warmth": [obs]})
        assert comparisons["warmth"][0].status == COMPARISON_WARNING

    def test_warning_high(
        self, make_observed, sample_metric_range: MetricRange,
    ) -> None:
        """Score slightly above upper bound, within tolerance."""
        obs = make_observed(
            quality_level="excellent", score=1.0,
            metric_range=sample_metric_range,
        )
        # upper_bound=0.95, tolerance=0.1 → 1.0 is in tolerance band
        comparisons = compare_scores({"warmth": [obs]})
        assert comparisons["warmth"][0].status == COMPARISON_WARNING

    def test_failure_undershoot(
        self, make_observed, sample_metric_range: MetricRange,
    ) -> None:
        """Score well below lower bound, beyond tolerance."""
        obs = make_observed(
            quality_level="excellent", score=0.30,
            metric_range=sample_metric_range,
        )
        comparisons = compare_scores({"warmth": [obs]})
        assert comparisons["warmth"][0].status == COMPARISON_FAILURE
        assert comparisons["warmth"][0].deviation < 0

    def test_failure_overshoot(
        self, make_observed, sample_metric_range: MetricRange,
    ) -> None:
        """Score well above upper bound, beyond tolerance."""
        # Use a narrow range to force overshoot.
        narrow_range = MetricRange(
            metric_name="warmth",
            excellent_range=ScoreRange(0.30, 0.40),
            average_range=ScoreRange(0.20, 0.30),
            poor_range=ScoreRange(0.00, 0.20),
            tolerance=0.05,
        )
        obs = make_observed(
            quality_level="excellent", score=0.90,
            metric_range=narrow_range,
        )
        comparisons = compare_scores({"warmth": [obs]})
        assert comparisons["warmth"][0].status == COMPARISON_FAILURE
        assert comparisons["warmth"][0].deviation > 0

    def test_boundary_exact_lower(
        self, make_observed, sample_metric_range: MetricRange,
    ) -> None:
        """Score exactly at lower bound is in_range."""
        obs = make_observed(
            quality_level="excellent", score=0.65,
            metric_range=sample_metric_range,
        )
        comparisons = compare_scores({"warmth": [obs]})
        assert comparisons["warmth"][0].status == COMPARISON_IN_RANGE

    def test_boundary_exact_upper(
        self, make_observed, sample_metric_range: MetricRange,
    ) -> None:
        """Score exactly at upper bound is in_range."""
        obs = make_observed(
            quality_level="excellent", score=0.95,
            metric_range=sample_metric_range,
        )
        comparisons = compare_scores({"warmth": [obs]})
        assert comparisons["warmth"][0].status == COMPARISON_IN_RANGE

    def test_multiple_quality_levels(
        self, make_observed, sample_metric_range: MetricRange,
    ) -> None:
        """Each quality level uses its own ScoreRange."""
        excellent = make_observed(
            quality_level="excellent", score=0.80,
            metric_range=sample_metric_range,
        )
        poor = make_observed(
            quality_level="poor", score=0.20,
            metric_range=sample_metric_range,
        )
        observed = {"warmth": [excellent, poor]}
        comparisons = compare_scores(observed)
        assert comparisons["warmth"][0].status == COMPARISON_IN_RANGE
        assert comparisons["warmth"][1].status == COMPARISON_IN_RANGE
        # They should use different ScoreRanges.
        assert (
            comparisons["warmth"][0].expected_score_range.lower_bound
            == 0.65
        )
        assert (
            comparisons["warmth"][1].expected_score_range.lower_bound
            == 0.05
        )

    def test_multiple_metrics(
        self, make_observed,
    ) -> None:
        generic_range = MetricRange(
            metric_name="generic_detection",
            excellent_range=ScoreRange(0.70, 1.0),
            average_range=ScoreRange(0.40, 0.75),
            poor_range=ScoreRange(0.00, 0.45),
            tolerance=0.1,
        )
        warmth = make_observed(
            metric_name="warmth", score=0.80,
        )
        generic = make_observed(
            metric_name="generic_detection", score=0.50,
            metric_range=generic_range,
        )
        observed = {
            "warmth": [warmth],
            "generic_detection": [generic],
        }
        comparisons = compare_scores(observed)
        assert "warmth" in comparisons
        assert "generic_detection" in comparisons
        assert len(comparisons["warmth"]) == 1
        assert len(comparisons["generic_detection"]) == 1


class TestCompareScoresEdgeCases:
    def test_empty_observed(self) -> None:
        comparisons = compare_scores({})
        assert comparisons == {}

    def test_empty_metric_list(self) -> None:
        comparisons = compare_scores({"warmth": []})
        assert comparisons["warmth"] == []

    def test_deviation_zero_exact_center(
        self, make_observed, sample_metric_range: MetricRange,
    ) -> None:
        obs = make_observed(
            quality_level="excellent", score=0.80,
            metric_range=sample_metric_range,
        )
        comparisons = compare_scores({"warmth": [obs]})
        assert comparisons["warmth"][0].deviation == 0.0

    def test_deviation_magnitude(
        self, make_observed, sample_metric_range: MetricRange,
    ) -> None:
        """Deviation reflects distance from nearest bound."""
        obs = make_observed(
            quality_level="excellent", score=0.50,
            metric_range=sample_metric_range,
        )
        # lower_bound=0.65, score=0.50 → deviation = 0.50 - 0.65 = -0.15
        comparisons = compare_scores({"warmth": [obs]})
        assert comparisons["warmth"][0].deviation == pytest.approx(-0.15)


class TestComparisonResultProperties:
    def test_is_failure(self, make_observed) -> None:
        narrow = MetricRange(
            metric_name="warmth",
            excellent_range=ScoreRange(0.30, 0.40),
            average_range=ScoreRange(0.20, 0.30),
            poor_range=ScoreRange(0.00, 0.20),
            tolerance=0.05,
        )
        obs = make_observed(
            quality_level="excellent", score=0.90,
            metric_range=narrow,
        )
        comparisons = compare_scores({"warmth": [obs]})
        result = comparisons["warmth"][0]
        assert result.is_failure is True
        assert result.is_warning is False
        assert result.is_in_range is False

    def test_is_warning(self, make_observed) -> None:
        obs = make_observed(
            quality_level="excellent", score=0.60,
        )
        comparisons = compare_scores({"warmth": [obs]})
        result = comparisons["warmth"][0]
        assert result.is_warning is True
        assert result.is_failure is False

    def test_is_in_range(self, make_observed) -> None:
        obs = make_observed(
            quality_level="excellent", score=0.80,
        )
        comparisons = compare_scores({"warmth": [obs]})
        result = comparisons["warmth"][0]
        assert result.is_in_range is True
        assert result.is_failure is False


class TestAggregationHelpers:
    def test_get_comparison_summary(
        self, make_observed, sample_metric_range: MetricRange,
    ) -> None:
        in_range = make_observed(score=0.80)
        warning = make_observed(score=0.60)
        failure = make_observed(score=0.20)
        comparisons = compare_scores(
            {"warmth": [in_range, warning, failure]}
        )
        summary = get_comparison_summary(comparisons)
        assert summary["warmth"]["in_range"] == 1
        assert summary["warmth"]["warning"] == 1
        assert summary["warmth"]["failure"] == 1
        assert summary["warmth"]["total"] == 3

    def test_get_failures(
        self, make_observed, sample_metric_range: MetricRange,
    ) -> None:
        in_range = make_observed(score=0.80)
        failure = make_observed(score=0.20)
        comparisons = compare_scores({"warmth": [in_range, failure]})
        failures = get_failures(comparisons)
        assert len(failures) == 1
        assert failures[0].status == COMPARISON_FAILURE

    def test_get_failures_empty(
        self, make_observed, sample_metric_range: MetricRange,
    ) -> None:
        in_range = make_observed(score=0.80)
        comparisons = compare_scores({"warmth": [in_range]})
        failures = get_failures(comparisons)
        assert failures == []
