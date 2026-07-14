"""
Tests for calibration data models.

Covers:
  - GoldResponse construction and validation
  - ScoreRange construction and validation
  - MetricRange construction and validation
  - GoldCase construction, validation, and properties
  - GoldCase.to_evaluation_case() interop
  - Frozen semantics
  - Quality-level ordering
"""

from __future__ import annotations

import pytest

from evaluation.calibration.models import (
    VALID_QUALITY_LEVELS,
    QUALITY_LEVEL_ORDER,
    GoldCase,
    GoldResponse,
    MetricRange,
    ScoreRange,
)
from evaluation.runner.models import EvaluationCase


# ======================================================================
# GoldResponse
# ======================================================================


class TestGoldResponseConstruction:
    """Happy-path construction and field access."""

    def test_valid_excellent(self) -> None:
        gr = GoldResponse(
            quality_level="excellent",
            response_text="That sounds really tough.",
            rationale="Shows empathy and validation.",
        )
        assert gr.quality_level == "excellent"
        assert gr.response_text == "That sounds really tough."
        assert gr.rationale == "Shows empathy and validation."
        assert gr.reviewer_id is None

    def test_valid_average(self) -> None:
        gr = GoldResponse(
            quality_level="average",
            response_text="That sounds frustrating.",
            rationale="Basic empathy with templated language.",
        )
        assert gr.quality_level == "average"

    def test_valid_poor(self) -> None:
        gr = GoldResponse(
            quality_level="poor",
            response_text="Let's focus on solutions.",
            rationale="Jumps to problem-solving.",
        )
        assert gr.quality_level == "poor"

    def test_with_reviewer_id(self) -> None:
        gr = GoldResponse(
            quality_level="excellent",
            response_text="Good response.",
            rationale="Well-crafted.",
            reviewer_id="reviewer-01",
        )
        assert gr.reviewer_id == "reviewer-01"

    def test_all_valid_quality_levels_accepted(self) -> None:
        for level in sorted(VALID_QUALITY_LEVELS):
            gr = GoldResponse(
                quality_level=level,
                response_text="Test response.",
                rationale="Valid.",
            )
            assert gr.quality_level == level

    def test_quality_rank_ordering(self) -> None:
        """Higher quality levels should have higher rank values."""
        excellent = GoldResponse(
            quality_level="excellent",
            response_text="A",
            rationale="Best.",
        )
        average = GoldResponse(
            quality_level="average",
            response_text="B",
            rationale="OK.",
        )
        poor = GoldResponse(
            quality_level="poor",
            response_text="C",
            rationale="Bad.",
        )
        assert excellent.quality_rank > average.quality_rank
        assert average.quality_rank > poor.quality_rank


class TestGoldResponseValidation:
    """Rejects invalid inputs."""

    def test_empty_quality_level_raises(self) -> None:
        with pytest.raises(ValueError, match="quality_level"):
            GoldResponse(
                quality_level="",
                response_text="Text.",
                rationale="Reason.",
            )

    def test_invalid_quality_level_raises(self) -> None:
        with pytest.raises(ValueError, match="quality_level"):
            GoldResponse(
                quality_level="terrible",
                response_text="Text.",
                rationale="Reason.",
            )

    def test_empty_response_text_raises(self) -> None:
        with pytest.raises(ValueError, match="response_text"):
            GoldResponse(
                quality_level="excellent",
                response_text="",
                rationale="Reason.",
            )

    def test_empty_rationale_raises(self) -> None:
        with pytest.raises(ValueError, match="rationale"):
            GoldResponse(
                quality_level="excellent",
                response_text="Text.",
                rationale="",
            )


class TestGoldResponseFrozen:
    """GoldResponse is immutable."""

    def test_cannot_mutate_quality_level(self) -> None:
        gr = GoldResponse(
            quality_level="excellent",
            response_text="Text.",
            rationale="Reason.",
        )
        with pytest.raises(Exception):
            gr.quality_level = "poor"  # type: ignore[misc]


# ======================================================================
# ScoreRange
# ======================================================================


class TestScoreRangeConstruction:
    """Happy-path construction."""

    def test_valid_range(self) -> None:
        sr = ScoreRange(lower_bound=0.6, upper_bound=0.9)
        assert sr.lower_bound == 0.6
        assert sr.upper_bound == 0.9

    def test_bounds_equal(self) -> None:
        """Equal bounds are valid (exact score expected)."""
        sr = ScoreRange(lower_bound=0.75, upper_bound=0.75)
        assert sr.lower_bound == sr.upper_bound == 0.75

    def test_full_range(self) -> None:
        sr = ScoreRange(lower_bound=0.0, upper_bound=1.0)
        assert sr.lower_bound == 0.0
        assert sr.upper_bound == 1.0


class TestScoreRangeValidation:
    """Rejects invalid bounds."""

    def test_lower_above_upper_raises(self) -> None:
        with pytest.raises(ValueError, match="bounds"):
            ScoreRange(lower_bound=0.9, upper_bound=0.6)

    def test_lower_below_zero_raises(self) -> None:
        with pytest.raises(ValueError, match="bounds"):
            ScoreRange(lower_bound=-0.1, upper_bound=0.5)

    def test_upper_above_one_raises(self) -> None:
        with pytest.raises(ValueError, match="bounds"):
            ScoreRange(lower_bound=0.5, upper_bound=1.2)


class TestScoreRangeMethods:
    """contains() and deviation() behaviour."""

    @pytest.fixture
    def sr(self) -> ScoreRange:
        return ScoreRange(lower_bound=0.4, upper_bound=0.7)

    def test_contains_inside(self, sr: ScoreRange) -> None:
        assert sr.contains(0.5) is True
        assert sr.contains(0.4) is True  # boundary
        assert sr.contains(0.7) is True  # boundary

    def test_contains_outside(self, sr: ScoreRange) -> None:
        assert sr.contains(0.3) is False
        assert sr.contains(0.8) is False

    def test_contains_with_tolerance(self, sr: ScoreRange) -> None:
        """Tolerance expands the acceptable range."""
        assert sr.contains(0.35, tolerance=0.1) is True
        assert sr.contains(0.75, tolerance=0.1) is True
        assert sr.contains(0.25, tolerance=0.1) is False

    def test_deviation_within(self, sr: ScoreRange) -> None:
        assert sr.deviation(0.5) == 0.0
        assert sr.deviation(0.4) == 0.0
        assert sr.deviation(0.7) == 0.0

    def test_deviation_undershoot(self, sr: ScoreRange) -> None:
        assert sr.deviation(0.3) == pytest.approx(-0.1)

    def test_deviation_overshoot(self, sr: ScoreRange) -> None:
        assert sr.deviation(0.9) == pytest.approx(0.2)


# ======================================================================
# MetricRange
# ======================================================================


class TestMetricRangeConstruction:
    """Happy-path construction."""

    def test_valid_metric_range(self) -> None:
        mr = MetricRange(
            metric_name="warmth",
            excellent_range=ScoreRange(0.65, 0.95),
            average_range=ScoreRange(0.40, 0.70),
            poor_range=ScoreRange(0.05, 0.40),
            tolerance=0.1,
        )
        assert mr.metric_name == "warmth"
        assert mr.tolerance == 0.1
        assert mr.excellent_range.lower_bound == 0.65
        assert mr.average_range.upper_bound == 0.70
        assert mr.poor_range.lower_bound == 0.05

    def test_default_tolerance(self) -> None:
        mr = MetricRange(
            metric_name="reflection_depth",
            excellent_range=ScoreRange(0.55, 0.90),
            average_range=ScoreRange(0.25, 0.60),
            poor_range=ScoreRange(0.00, 0.35),
        )
        assert mr.tolerance == 0.1


class TestMetricRangeValidation:
    """Rejects invalid inputs."""

    def test_empty_metric_name_raises(self) -> None:
        with pytest.raises(ValueError, match="metric_name"):
            MetricRange(
                metric_name="",
                excellent_range=ScoreRange(0.6, 0.9),
                average_range=ScoreRange(0.4, 0.7),
                poor_range=ScoreRange(0.0, 0.4),
            )

    def test_tolerance_out_of_range_raises(self) -> None:
        with pytest.raises(ValueError, match="tolerance"):
            MetricRange(
                metric_name="warmth",
                excellent_range=ScoreRange(0.6, 0.9),
                average_range=ScoreRange(0.4, 0.7),
                poor_range=ScoreRange(0.0, 0.4),
                tolerance=0.6,
            )

    def test_negative_tolerance_raises(self) -> None:
        with pytest.raises(ValueError, match="tolerance"):
            MetricRange(
                metric_name="warmth",
                excellent_range=ScoreRange(0.6, 0.9),
                average_range=ScoreRange(0.4, 0.7),
                poor_range=ScoreRange(0.0, 0.4),
                tolerance=-0.1,
            )


class TestMetricRangeGetRange:
    """get_range() returns the correct ScoreRange."""

    @pytest.fixture
    def mr(self) -> MetricRange:
        return MetricRange(
            metric_name="warmth",
            excellent_range=ScoreRange(0.65, 0.95),
            average_range=ScoreRange(0.40, 0.70),
            poor_range=ScoreRange(0.05, 0.40),
        )

    def test_get_excellent(self, mr: MetricRange) -> None:
        r = mr.get_range("excellent")
        assert r.lower_bound == 0.65
        assert r.upper_bound == 0.95

    def test_get_average(self, mr: MetricRange) -> None:
        r = mr.get_range("average")
        assert r.lower_bound == 0.40
        assert r.upper_bound == 0.70

    def test_get_poor(self, mr: MetricRange) -> None:
        r = mr.get_range("poor")
        assert r.lower_bound == 0.05
        assert r.upper_bound == 0.40

    def test_unknown_level_raises(self, mr: MetricRange) -> None:
        with pytest.raises(KeyError):
            mr.get_range("unknown")


# ======================================================================
# GoldCase
# ======================================================================


class TestGoldCaseConstruction:
    """Happy-path construction and field access."""

    def test_minimal_valid_case(
        self, sample_gold_case: GoldCase,
    ) -> None:
        assert sample_gold_case.case_id == "GOLD-001"
        assert sample_gold_case.category == "Everyday Venting"
        assert sample_gold_case.expected_quality_level == "average"
        assert len(sample_gold_case.gold_responses) == 2
        assert len(sample_gold_case.expected_metric_ranges) == 1

    def test_with_three_responses(
        self,
        sample_gold_response_excellent: GoldResponse,
        sample_gold_response_average: GoldResponse,
        sample_gold_response_poor: GoldResponse,
        sample_metric_range: MetricRange,
    ) -> None:
        case = GoldCase(
            case_id="GOLD-002",
            category="Test",
            intent="test",
            user_profile={"name": "Test"},
            user_message="Hello",
            expected_state="EXPRESSION",
            expected_strategy="LISTENING",
            expected_response_characteristics=[],
            difficulty="Easy",
            gold_responses=[
                sample_gold_response_excellent,
                sample_gold_response_average,
                sample_gold_response_poor,
            ],
            expected_quality_level="average",
            expected_metric_ranges={"warmth": sample_metric_range},
        )
        assert len(case.gold_responses) == 3
        assert case.quality_levels_present == [
            "excellent", "average", "poor"
        ]

    def test_optional_fields_default(self) -> None:
        """Default values for optional fields."""
        case = GoldCase(
            case_id="GOLD-MIN",
            category="Test",
            intent="test",
            user_profile={"name": "T"},
            user_message="Hi",
            expected_state="EXPRESSION",
            expected_strategy="LISTENING",
            expected_response_characteristics=[],
            gold_responses=[
                GoldResponse("excellent", "Good.", "Good response."),
                GoldResponse("poor", "Bad.", "Bad response."),
            ],
            expected_quality_level="average",
            expected_metric_ranges={},
        )
        assert case.messages is None
        assert case.conversation_context is None
        assert case.secondary_tags == []
        assert case.evaluation_notes == ""
        assert case.metadata == {}
        assert case.is_multi_turn is False


class TestGoldCaseValidation:
    """Rejects invalid inputs."""

    def test_empty_case_id_raises(self) -> None:
        with pytest.raises(ValueError, match="case_id"):
            GoldCase(
                case_id="",
                category="Test",
                intent="test",
                user_profile={"name": "T"},
                user_message="Hi",
                expected_state="EXPRESSION",
                expected_strategy="LISTENING",
                expected_response_characteristics=[],
                gold_responses=[
                    GoldResponse("excellent", "Good.", "Good."),
                    GoldResponse("poor", "Bad.", "Bad."),
                ],
                expected_quality_level="average",
                expected_metric_ranges={},
            )

    def test_fewer_than_two_responses_raises(self) -> None:
        with pytest.raises(ValueError, match="gold_responses"):
            GoldCase(
                case_id="GOLD-BAD",
                category="Test",
                intent="test",
                user_profile={"name": "T"},
                user_message="Hi",
                expected_state="EXPRESSION",
                expected_strategy="LISTENING",
                expected_response_characteristics=[],
                gold_responses=[
                    GoldResponse("excellent", "Good.", "Good."),
                ],
                expected_quality_level="average",
                expected_metric_ranges={},
            )

    def test_duplicate_quality_levels_raises(self) -> None:
        """Both responses have same level → not distinct."""
        with pytest.raises(ValueError, match="distinct"):
            GoldCase(
                case_id="GOLD-BAD",
                category="Test",
                intent="test",
                user_profile={"name": "T"},
                user_message="Hi",
                expected_state="EXPRESSION",
                expected_strategy="LISTENING",
                expected_response_characteristics=[],
                gold_responses=[
                    GoldResponse("excellent", "A.", "Good."),
                    GoldResponse("excellent", "B.", "Also good."),
                ],
                expected_quality_level="excellent",
                expected_metric_ranges={},
            )

    def test_invalid_expected_quality_level_raises(self) -> None:
        with pytest.raises(ValueError, match="expected_quality_level"):
            GoldCase(
                case_id="GOLD-BAD",
                category="Test",
                intent="test",
                user_profile={"name": "T"},
                user_message="Hi",
                expected_state="EXPRESSION",
                expected_strategy="LISTENING",
                expected_response_characteristics=[],
                gold_responses=[
                    GoldResponse("excellent", "Good.", "Good."),
                    GoldResponse("poor", "Bad.", "Bad."),
                ],
                expected_quality_level="terrible",
                expected_metric_ranges={},
            )

    def test_metric_range_key_name_mismatch_raises(
        self,
        sample_gold_response_excellent: GoldResponse,
        sample_gold_response_poor: GoldResponse,
    ) -> None:
        """Key in dict must match MetricRange.metric_name."""
        mr = MetricRange(
            metric_name="warmth",
            excellent_range=ScoreRange(0.6, 0.9),
            average_range=ScoreRange(0.4, 0.7),
            poor_range=ScoreRange(0.0, 0.4),
        )
        with pytest.raises(ValueError, match="does not match"):
            GoldCase(
                case_id="GOLD-BAD",
                category="Test",
                intent="test",
                user_profile={"name": "T"},
                user_message="Hi",
                expected_state="EXPRESSION",
                expected_strategy="LISTENING",
                expected_response_characteristics=[],
                gold_responses=[
                    sample_gold_response_excellent,
                    sample_gold_response_poor,
                ],
                expected_quality_level="average",
                expected_metric_ranges={"reflection_depth": mr},
            )


class TestGoldCaseProperties:
    """Property accessors."""

    def test_quality_levels_present(
        self, sample_gold_case: GoldCase,
    ) -> None:
        levels = sample_gold_case.quality_levels_present
        assert "excellent" in levels
        assert "poor" in levels
        assert levels == sorted(
            levels,
            key=lambda q: QUALITY_LEVEL_ORDER.get(q, 0),
            reverse=True,
        )

    def test_highest_quality_response(
        self, sample_gold_case: GoldCase,
    ) -> None:
        best = sample_gold_case.highest_quality_response
        assert best.quality_level == "excellent"

    def test_lowest_quality_response(
        self, sample_gold_case: GoldCase,
    ) -> None:
        worst = sample_gold_case.lowest_quality_response
        assert worst.quality_level == "poor"

    def test_get_responses_by_level(
        self, sample_gold_case: GoldCase,
    ) -> None:
        excellent = sample_gold_case.get_responses_by_level("excellent")
        assert len(excellent) == 1
        assert excellent[0].quality_level == "excellent"

    def test_all_messages_single_turn(
        self, sample_gold_case: GoldCase,
    ) -> None:
        assert sample_gold_case.all_messages == [
            sample_gold_case.user_message
        ]

    def test_all_messages_multi_turn(self) -> None:
        case = GoldCase(
            case_id="GOLD-MULTI",
            category="Test",
            intent="test",
            user_profile={"name": "T"},
            user_message="First",
            expected_state="EXPRESSION",
            expected_strategy="LISTENING",
            expected_response_characteristics=[],
            gold_responses=[
                GoldResponse("excellent", "Good.", "Good."),
                GoldResponse("poor", "Bad.", "Bad."),
            ],
            expected_quality_level="average",
            expected_metric_ranges={},
            messages=["First", "Second", "Third"],
        )
        assert case.is_multi_turn is True
        assert case.all_messages == ["First", "Second", "Third"]


class TestGoldCaseInterop:
    """to_evaluation_case() conversion."""

    def test_converts_to_evaluation_case(
        self, sample_gold_case: GoldCase,
    ) -> None:
        ec = sample_gold_case.to_evaluation_case()
        assert isinstance(ec, EvaluationCase)
        assert ec.case_id == sample_gold_case.case_id
        assert ec.category == sample_gold_case.category
        assert ec.user_message == sample_gold_case.user_message
        assert ec.expected_state == sample_gold_case.expected_state
        assert ec.expected_strategy == sample_gold_case.expected_strategy

    def test_metadata_contains_calibration_data(
        self, sample_gold_case: GoldCase,
    ) -> None:
        ec = sample_gold_case.to_evaluation_case()
        assert "_calibration" in ec.metadata
        cal = ec.metadata["_calibration"]
        assert cal["expected_quality_level"] == "average"
        assert "excellent" in cal["gold_response_levels"]
        assert "poor" in cal["gold_response_levels"]

    def test_roundtrip_preserves_case_id(
        self, sample_gold_case: GoldCase,
    ) -> None:
        ec = sample_gold_case.to_evaluation_case()
        assert ec.case_id == "GOLD-001"


class TestGoldCaseFrozen:
    """GoldCase is immutable."""

    def test_cannot_mutate_case_id(
        self, sample_gold_case: GoldCase,
    ) -> None:
        with pytest.raises(Exception):
            sample_gold_case.case_id = "GOLD-999"  # type: ignore[misc]

    def test_cannot_reassign_responses(
        self, sample_gold_case: GoldCase,
    ) -> None:
        """The gold_responses attribute cannot be reassigned."""
        with pytest.raises(Exception):
            sample_gold_case.gold_responses = []  # type: ignore[misc]
