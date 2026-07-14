"""
Tests for calibration validator.

Covers:
  - Ordinal ranking: pass, fail (inversion), tie (warning)
  - Range containment: pass, warning, failure
  - Discrimination margin: pass, fail
  - Ceiling/floor detection: pass, detect
  - validate_all_rules() integration
  - RankingValidation structure
  - compute_score_distribution helper
"""

from __future__ import annotations

import pytest

from evaluation.calibration.comparator import compare_scores
from evaluation.calibration.config import CalibrationConfig
from evaluation.calibration.models import (
    QUALITY_LEVEL_ORDER,
    RULE_SEVERITY_CRITICAL,
    RULE_SEVERITY_HIGH,
    RULE_SEVERITY_MEDIUM,
    ComparisonResult,
    GoldCase,
    GoldResponse,
    MetricRange,
    ObservedScore,
    RankingValidation,
    RuleResult,
    ScoreRange,
)
from evaluation.calibration.validator import (
    compute_score_distribution,
    validate_all_rules,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def config() -> CalibrationConfig:
    return CalibrationConfig(
        gold_dataset_path="test.json",
        discrimination_margin=0.15,
        ceiling_threshold=0.98,
        ceiling_p10_threshold=0.90,
        floor_threshold=0.02,
        floor_p90_threshold=0.10,
    )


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
def gold_case(sample_metric_range: MetricRange) -> GoldCase:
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
            GoldResponse("excellent", "Great response.", "Excellent."),
            GoldResponse("poor", "Bad response.", "Poor."),
        ],
        expected_quality_level="average",
        expected_metric_ranges={"warmth": sample_metric_range},
    )


def _make_observed(
    case_id: str,
    metric_name: str,
    quality_level: str,
    score: float,
    metric_range: MetricRange,
) -> ObservedScore:
    return ObservedScore(
        case_id=case_id,
        metric_name=metric_name,
        quality_level=quality_level,
        score=score,
        expected_range=metric_range,
        details={},
        passed=True,
    )


# ---------------------------------------------------------------------------
# Ordinal Ranking tests
# ---------------------------------------------------------------------------


class TestOrdinalRanking:
    def test_ordinal_ranking_pass(
        self, gold_case: GoldCase, sample_metric_range: MetricRange,
        config: CalibrationConfig,
    ) -> None:
        """Excellent scored higher than poor → pass."""
        observed = {
            "warmth": [
                _make_observed("GOLD-001", "warmth", "excellent", 0.85,
                               sample_metric_range),
                _make_observed("GOLD-001", "warmth", "poor", 0.20,
                               sample_metric_range),
            ]
        }
        comparisons = compare_scores(observed)
        validations = validate_all_rules(
            [gold_case], observed, comparisons, config
        )
        ranking_key = "ordinal_ranking_warmth"
        result = validations[0].rule_results[ranking_key]
        assert result.passed is True
        assert "passed" in result.detail.lower()

    def test_ordinal_ranking_fail_inversion(
        self, gold_case: GoldCase, sample_metric_range: MetricRange,
        config: CalibrationConfig,
    ) -> None:
        """Poor scored higher than excellent → fail."""
        observed = {
            "warmth": [
                _make_observed("GOLD-001", "warmth", "excellent", 0.20,
                               sample_metric_range),
                _make_observed("GOLD-001", "warmth", "poor", 0.85,
                               sample_metric_range),
            ]
        }
        comparisons = compare_scores(observed)
        validations = validate_all_rules(
            [gold_case], observed, comparisons, config
        )
        ranking_key = "ordinal_ranking_warmth"
        result = validations[0].rule_results[ranking_key]
        assert result.passed is False
        assert result.severity == RULE_SEVERITY_CRITICAL

    def test_ordinal_ranking_tie_warning(
        self, gold_case: GoldCase, sample_metric_range: MetricRange,
        config: CalibrationConfig,
    ) -> None:
        """Equal scores for different levels → pass with tie note."""
        observed = {
            "warmth": [
                _make_observed("GOLD-001", "warmth", "excellent", 0.50,
                               sample_metric_range),
                _make_observed("GOLD-001", "warmth", "poor", 0.50,
                               sample_metric_range),
            ]
        }
        comparisons = compare_scores(observed)
        validations = validate_all_rules(
            [gold_case], observed, comparisons, config
        )
        ranking_key = "ordinal_ranking_warmth"
        result = validations[0].rule_results[ranking_key]
        assert result.passed is True  # tie is warning, not failure
        assert "tie" in result.detail.lower()


# ---------------------------------------------------------------------------
# Range Containment tests
# ---------------------------------------------------------------------------


class TestRangeContainment:
    def test_range_containment_pass(
        self, gold_case: GoldCase, sample_metric_range: MetricRange,
        config: CalibrationConfig,
    ) -> None:
        observed = {
            "warmth": [
                _make_observed("GOLD-001", "warmth", "excellent", 0.80,
                               sample_metric_range),
                _make_observed("GOLD-001", "warmth", "poor", 0.20,
                               sample_metric_range),
            ]
        }
        comparisons = compare_scores(observed)
        validations = validate_all_rules(
            [gold_case], observed, comparisons, config
        )
        rc_key = "range_containment_warmth"
        result = validations[0].rule_results[rc_key]
        assert result.passed is True

    def test_range_containment_failure(
        self, gold_case: GoldCase, sample_metric_range: MetricRange,
        config: CalibrationConfig,
    ) -> None:
        """Score well outside range → failure."""
        observed = {
            "warmth": [
                _make_observed("GOLD-001", "warmth", "excellent", 0.10,
                               sample_metric_range),
            ]
        }
        comparisons = compare_scores(observed)
        validations = validate_all_rules(
            [gold_case], observed, comparisons, config
        )
        rc_key = "range_containment_warmth"
        result = validations[0].rule_results[rc_key]
        assert result.passed is False
        assert result.severity == RULE_SEVERITY_HIGH

    def test_range_containment_warning(
        self, gold_case: GoldCase, sample_metric_range: MetricRange,
        config: CalibrationConfig,
    ) -> None:
        """Score in tolerance band → pass with warning."""
        observed = {
            "warmth": [
                _make_observed("GOLD-001", "warmth", "excellent", 0.60,
                               sample_metric_range),
            ]
        }
        comparisons = compare_scores(observed)
        validations = validate_all_rules(
            [gold_case], observed, comparisons, config
        )
        rc_key = "range_containment_warmth"
        result = validations[0].rule_results[rc_key]
        assert result.passed is True
        assert "warning" in result.detail.lower()


# ---------------------------------------------------------------------------
# Discrimination Margin tests
# ---------------------------------------------------------------------------


class TestDiscriminationMargin:
    def test_discrimination_pass(
        self, gold_case: GoldCase, sample_metric_range: MetricRange,
        config: CalibrationConfig,
    ) -> None:
        """Sufficient margin between high and low → pass."""
        observed = {
            "warmth": [
                _make_observed("GOLD-001", "warmth", "excellent", 0.80,
                               sample_metric_range),
                _make_observed("GOLD-001", "warmth", "poor", 0.20,
                               sample_metric_range),
            ]
        }
        # margin = 0.60, which is >= 0.15
        comparisons = compare_scores(observed)
        validations = validate_all_rules(
            [gold_case], observed, comparisons, config
        )
        disc_key = "discrimination_warmth"
        result = validations[0].rule_results[disc_key]
        assert result.passed is True

    def test_discrimination_fail(
        self, gold_case: GoldCase, sample_metric_range: MetricRange,
        config: CalibrationConfig,
    ) -> None:
        """Insufficient margin → fail."""
        observed = {
            "warmth": [
                _make_observed("GOLD-001", "warmth", "excellent", 0.50,
                               sample_metric_range),
                _make_observed("GOLD-001", "warmth", "poor", 0.45,
                               sample_metric_range),
            ]
        }
        # margin = 0.05, which is < 0.15
        comparisons = compare_scores(observed)
        validations = validate_all_rules(
            [gold_case], observed, comparisons, config
        )
        disc_key = "discrimination_warmth"
        result = validations[0].rule_results[disc_key]
        assert result.passed is False
        assert result.severity == RULE_SEVERITY_MEDIUM

    def test_discrimination_custom_margin(
        self, gold_case: GoldCase, sample_metric_range: MetricRange,
    ) -> None:
        """Per-metric margin override is respected."""
        config = CalibrationConfig(
            gold_dataset_path="test.json",
            discrimination_margin=0.15,
            metric_margins={"warmth": 0.02},
        )
        observed = {
            "warmth": [
                _make_observed("GOLD-001", "warmth", "excellent", 0.50,
                               sample_metric_range),
                _make_observed("GOLD-001", "warmth", "poor", 0.45,
                               sample_metric_range),
            ]
        }
        # margin = 0.05 >= 0.02 → passes with custom margin
        comparisons = compare_scores(observed)
        validations = validate_all_rules(
            [gold_case], observed, comparisons, config
        )
        disc_key = "discrimination_warmth"
        result = validations[0].rule_results[disc_key]
        assert result.passed is True


# ---------------------------------------------------------------------------
# Ceiling / Floor tests
# ---------------------------------------------------------------------------


class TestCeilingFloor:
    def test_ceiling_detected(
        self, gold_case: GoldCase, sample_metric_range: MetricRange,
    ) -> None:
        """Scores clustered near 1.0 → ceiling detected."""
        config = CalibrationConfig(
            gold_dataset_path="test.json",
            ceiling_threshold=0.90,
            ceiling_p10_threshold=0.80,
        )
        observed = {
            "warmth": [
                _make_observed("GOLD-001", "warmth", "excellent", 0.95,
                               sample_metric_range),
                _make_observed("GOLD-001", "warmth", "poor", 0.88,
                               sample_metric_range),
            ]
        }
        comparisons = compare_scores(observed)
        validations = validate_all_rules(
            [gold_case], observed, comparisons, config
        )
        ceiling_key = "ceiling_warmth"
        result = validations[0].rule_results[ceiling_key]
        assert result.passed is False
        assert "ceiling" in result.detail.lower()

    def test_floor_detected(
        self, gold_case: GoldCase, sample_metric_range: MetricRange,
    ) -> None:
        """Scores clustered near 0.0 → floor detected."""
        config = CalibrationConfig(
            gold_dataset_path="test.json",
            floor_threshold=0.15,
            floor_p90_threshold=0.20,
        )
        observed = {
            "warmth": [
                _make_observed("GOLD-001", "warmth", "excellent", 0.05,
                               sample_metric_range),
                _make_observed("GOLD-001", "warmth", "poor", 0.02,
                               sample_metric_range),
            ]
        }
        comparisons = compare_scores(observed)
        validations = validate_all_rules(
            [gold_case], observed, comparisons, config
        )
        floor_key = "floor_warmth"
        result = validations[0].rule_results[floor_key]
        assert result.passed is False
        assert "floor" in result.detail.lower()

    def test_no_ceiling_or_floor(
        self, gold_case: GoldCase, sample_metric_range: MetricRange,
        config: CalibrationConfig,
    ) -> None:
        """Well-distributed scores → no ceiling/floor."""
        observed = {
            "warmth": [
                _make_observed("GOLD-001", "warmth", "excellent", 0.80,
                               sample_metric_range),
                _make_observed("GOLD-001", "warmth", "poor", 0.20,
                               sample_metric_range),
            ]
        }
        comparisons = compare_scores(observed)
        validations = validate_all_rules(
            [gold_case], observed, comparisons, config
        )
        ceiling_key = "ceiling_warmth"
        floor_key = "floor_warmth"
        assert validations[0].rule_results[ceiling_key].passed is True
        assert validations[0].rule_results[floor_key].passed is True


# ---------------------------------------------------------------------------
# Integration tests
# ---------------------------------------------------------------------------


class TestValidateAllRules:
    def test_ranking_validation_structure(
        self, gold_case: GoldCase, sample_metric_range: MetricRange,
        config: CalibrationConfig,
    ) -> None:
        observed = {
            "warmth": [
                _make_observed("GOLD-001", "warmth", "excellent", 0.80,
                               sample_metric_range),
                _make_observed("GOLD-001", "warmth", "poor", 0.20,
                               sample_metric_range),
            ]
        }
        comparisons = compare_scores(observed)
        validations = validate_all_rules(
            [gold_case], observed, comparisons, config
        )
        assert len(validations) == 1
        v = validations[0]
        assert isinstance(v, RankingValidation)
        assert v.case_id == "GOLD-001"

    def test_all_rules_present(
        self, gold_case: GoldCase, sample_metric_range: MetricRange,
        config: CalibrationConfig,
    ) -> None:
        observed = {
            "warmth": [
                _make_observed("GOLD-001", "warmth", "excellent", 0.80,
                               sample_metric_range),
                _make_observed("GOLD-001", "warmth", "poor", 0.20,
                               sample_metric_range),
            ]
        }
        comparisons = compare_scores(observed)
        validations = validate_all_rules(
            [gold_case], observed, comparisons, config
        )
        rule_keys = validations[0].rule_results.keys()
        assert "ordinal_ranking_warmth" in rule_keys
        assert "range_containment_warmth" in rule_keys
        assert "discrimination_warmth" in rule_keys
        assert "ceiling_warmth" in rule_keys
        assert "floor_warmth" in rule_keys

    def test_all_rules_passed_when_healthy(
        self, gold_case: GoldCase, sample_metric_range: MetricRange,
        config: CalibrationConfig,
    ) -> None:
        observed = {
            "warmth": [
                _make_observed("GOLD-001", "warmth", "excellent", 0.80,
                               sample_metric_range),
                _make_observed("GOLD-001", "warmth", "poor", 0.20,
                               sample_metric_range),
            ]
        }
        comparisons = compare_scores(observed)
        validations = validate_all_rules(
            [gold_case], observed, comparisons, config
        )
        assert validations[0].all_rules_passed is True
        assert validations[0].failures == []

    def test_failures_collected(
        self, gold_case: GoldCase, sample_metric_range: MetricRange,
        config: CalibrationConfig,
    ) -> None:
        """Inverted ordinal ranking should produce failures."""
        observed = {
            "warmth": [
                _make_observed("GOLD-001", "warmth", "excellent", 0.20,
                               sample_metric_range),
                _make_observed("GOLD-001", "warmth", "poor", 0.80,
                               sample_metric_range),
            ]
        }
        comparisons = compare_scores(observed)
        validations = validate_all_rules(
            [gold_case], observed, comparisons, config
        )
        assert validations[0].all_rules_passed is False
        assert len(validations[0].failures) > 0


# ---------------------------------------------------------------------------
# compute_score_distribution tests
# ---------------------------------------------------------------------------


class TestComputeScoreDistribution:
    def test_single_value(self) -> None:
        mean, median, std, lo, hi, p10, p90 = compute_score_distribution(
            [0.5]
        )
        assert mean == 0.5
        assert median == 0.5
        assert std == 0.0
        assert lo == 0.5
        assert hi == 0.5

    def test_two_values(self) -> None:
        mean, median, std, lo, hi, p10, p90 = compute_score_distribution(
            [0.2, 0.8]
        )
        assert mean == 0.5
        assert median == 0.5
        assert lo == 0.2
        assert hi == 0.8

    def test_percentiles(self) -> None:
        values = [0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9]
        mean, median, std, lo, hi, p10, p90 = compute_score_distribution(
            values
        )
        assert p10 == pytest.approx(0.09)  # interpolated
        assert p90 == pytest.approx(0.81)  # interpolated

    def test_empty_list(self) -> None:
        result = compute_score_distribution([])
        assert result == (0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)


class TestRuleResultProperties:
    def test_is_warning_for_tie(self) -> None:
        rr = RuleResult(
            rule_name="ordinal_ranking",
            passed=True,
            severity=RULE_SEVERITY_CRITICAL,
            detail="Passed with tie: 'excellent' == 'poor'.",
        )
        assert rr.is_warning is True

    def test_is_warning_false_for_clean_pass(self) -> None:
        rr = RuleResult(
            rule_name="ordinal_ranking",
            passed=True,
            severity=RULE_SEVERITY_CRITICAL,
            detail="Ordinal ranking passed.",
        )
        assert rr.is_warning is False
