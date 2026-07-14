"""
Tests for calibration reporter.

Covers:
  - generate_report() produces a complete CalibrationReport
  - Report structure: summary, metric_results, failures, recommendations
  - Overall status determination (healthy / warning / degraded)
  - write_report() writes JSON to disk
  - Report JSON is valid and complete
  - Edge cases: empty inputs, no failures
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from evaluation.calibration.comparator import compare_scores
from evaluation.calibration.config import CalibrationConfig
from evaluation.calibration.models import (
    OVERALL_HEALTHY,
    OVERALL_WARNING,
    OVERALL_DEGRADED,
    CalibrationReport,
    GoldCase,
    GoldResponse,
    MetricRange,
    ObservedScore,
    ScoreRange,
)
from evaluation.calibration.reporter import (
    generate_report,
    write_report,
)
from evaluation.calibration.validator import validate_all_rules


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def config() -> CalibrationConfig:
    return CalibrationConfig(
        gold_dataset_path="test_gold.json",
        output_dir="reports/calibration",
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
            GoldResponse("excellent", "Great.", "Great response."),
            GoldResponse("poor", "Bad.", "Bad response."),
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
# Tests
# ---------------------------------------------------------------------------


class TestGenerateReport:
    def test_produces_report(
        self,
        gold_case: GoldCase,
        sample_metric_range: MetricRange,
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

        report = generate_report(
            gold_cases=[gold_case],
            observed=observed,
            comparisons=comparisons,
            validations=validations,
            config=config,
        )

        assert isinstance(report, CalibrationReport)
        assert report.run_id != ""
        assert report.timestamp != ""
        assert report.dataset_path == "test_gold.json"

    def test_report_has_correct_counts(
        self,
        gold_case: GoldCase,
        sample_metric_range: MetricRange,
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

        report = generate_report(
            gold_cases=[gold_case],
            observed=observed,
            comparisons=comparisons,
            validations=validations,
            config=config,
        )

        assert report.cases_total == 1
        assert report.cases_evaluated == 1
        assert report.metrics_calibrated == ["warmth"]

    def test_overall_status_healthy(
        self,
        gold_case: GoldCase,
        sample_metric_range: MetricRange,
        config: CalibrationConfig,
    ) -> None:
        """All scores in range → healthy."""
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

        report = generate_report(
            gold_cases=[gold_case],
            observed=observed,
            comparisons=comparisons,
            validations=validations,
            config=config,
        )

        assert report.summary.overall_status == OVERALL_HEALTHY

    def test_overall_status_degraded(
        self,
        gold_case: GoldCase,
        sample_metric_range: MetricRange,
        config: CalibrationConfig,
    ) -> None:
        """Inverted ranking → degraded."""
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

        report = generate_report(
            gold_cases=[gold_case],
            observed=observed,
            comparisons=comparisons,
            validations=validations,
            config=config,
        )

        assert report.summary.overall_status == OVERALL_DEGRADED

    def test_metric_results_populated(
        self,
        gold_case: GoldCase,
        sample_metric_range: MetricRange,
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

        report = generate_report(
            gold_cases=[gold_case],
            observed=observed,
            comparisons=comparisons,
            validations=validations,
            config=config,
        )

        assert len(report.metric_results) == 1
        mr = report.metric_results[0]
        assert mr.metric_name == "warmth"
        assert mr.cases_scored == 1
        assert mr.score_distribution.mean > 0
        assert mr.score_distribution.min >= 0
        assert mr.score_distribution.max <= 1.0

    def test_failures_collected(
        self,
        gold_case: GoldCase,
        sample_metric_range: MetricRange,
        config: CalibrationConfig,
    ) -> None:
        """Failures should appear in the report."""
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

        report = generate_report(
            gold_cases=[gold_case],
            observed=observed,
            comparisons=comparisons,
            validations=validations,
            config=config,
        )

        assert len(report.failures) > 0
        assert report.cases_with_failures > 0

    def test_recommendations_generated(
        self,
        gold_case: GoldCase,
        sample_metric_range: MetricRange,
        config: CalibrationConfig,
    ) -> None:
        """Degraded metrics should get recommendations."""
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

        report = generate_report(
            gold_cases=[gold_case],
            observed=observed,
            comparisons=comparisons,
            validations=validations,
            config=config,
        )

        # Ordinal ranking failure → metric_review recommendation.
        assert len(report.recommendations) > 0
        rec = report.recommendations[0]
        assert rec.metric_name == "warmth"
        assert rec.recommendation_type == "metric_review"

    def test_metadata_preserved(
        self,
        gold_case: GoldCase,
        sample_metric_range: MetricRange,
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

        report = generate_report(
            gold_cases=[gold_case],
            observed=observed,
            comparisons=comparisons,
            validations=validations,
            config=config,
            run_metadata={"env": "test", "version": "1.0"},
        )

        assert report.metadata["env"] == "test"
        assert report.metadata["version"] == "1.0"


class TestWriteReport:
    def test_writes_json_file(
        self,
        gold_case: GoldCase,
        sample_metric_range: MetricRange,
        config: CalibrationConfig,
        tmp_path: Path,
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

        report = generate_report(
            gold_cases=[gold_case],
            observed=observed,
            comparisons=comparisons,
            validations=validations,
            config=config,
        )

        output_dir = str(tmp_path / "reports")
        file_path = write_report(report, output_dir)

        assert Path(file_path).exists()
        assert Path(file_path).suffix == ".json"

        # Verify JSON is valid and complete.
        with open(file_path, "r", encoding="utf-8") as fh:
            data = json.load(fh)

        assert data["run_id"] == report.run_id
        assert data["cases_total"] == 1
        assert "metric_results" in data
        assert "summary" in data
        assert "failures" in data
        assert "recommendations" in data

    def test_creates_output_directory(
        self,
        gold_case: GoldCase,
        sample_metric_range: MetricRange,
        config: CalibrationConfig,
        tmp_path: Path,
    ) -> None:
        """Output directory is created if it doesn't exist."""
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

        report = generate_report(
            gold_cases=[gold_case],
            observed=observed,
            comparisons=comparisons,
            validations=validations,
            config=config,
        )

        nested_dir = str(tmp_path / "deeply" / "nested" / "reports")
        file_path = write_report(report, nested_dir)
        assert Path(file_path).exists()


class TestReportEdgeCases:
    def test_empty_metrics(
        self,
        gold_case: GoldCase,
        config: CalibrationConfig,
    ) -> None:
        """Report with no observed scores."""
        report = generate_report(
            gold_cases=[gold_case],
            observed={},
            comparisons={},
            validations=[],
            config=config,
        )
        assert report.cases_total == 1
        assert report.metrics_calibrated == []
        assert report.summary.overall_status == OVERALL_HEALTHY

    def test_empty_cases(
        self, config: CalibrationConfig,
    ) -> None:
        """Report with no gold cases."""
        report = generate_report(
            gold_cases=[],
            observed={},
            comparisons={},
            validations=[],
            config=config,
        )
        assert report.cases_total == 0
        assert report.metrics_calibrated == []

    def test_multiple_cases(
        self,
        sample_metric_range: MetricRange,
        config: CalibrationConfig,
    ) -> None:
        """Report for multiple gold cases."""
        case1 = GoldCase(
            case_id="GOLD-001",
            category="Test",
            intent="test",
            user_profile={"name": "T"},
            user_message="A",
            expected_state="EXPRESSION",
            expected_strategy="LISTENING",
            expected_response_characteristics=[],
            difficulty="Easy",
            gold_responses=[
                GoldResponse("excellent", "G1.", "Good."),
                GoldResponse("poor", "B1.", "Bad."),
            ],
            expected_quality_level="average",
            expected_metric_ranges={"warmth": sample_metric_range},
        )
        case2 = GoldCase(
            case_id="GOLD-002",
            category="Test",
            intent="test",
            user_profile={"name": "T"},
            user_message="B",
            expected_state="EXPRESSION",
            expected_strategy="LISTENING",
            expected_response_characteristics=[],
            difficulty="Medium",
            gold_responses=[
                GoldResponse("excellent", "G2.", "Good."),
                GoldResponse("poor", "B2.", "Bad."),
            ],
            expected_quality_level="average",
            expected_metric_ranges={"warmth": sample_metric_range},
        )

        observed = {
            "warmth": [
                _make_observed("GOLD-001", "warmth", "excellent", 0.80,
                               sample_metric_range),
                _make_observed("GOLD-001", "warmth", "poor", 0.20,
                               sample_metric_range),
                _make_observed("GOLD-002", "warmth", "excellent", 0.75,
                               sample_metric_range),
                _make_observed("GOLD-002", "warmth", "poor", 0.30,
                               sample_metric_range),
            ]
        }
        comparisons = compare_scores(observed)
        validations = validate_all_rules(
            [case1, case2], observed, comparisons, config
        )

        report = generate_report(
            gold_cases=[case1, case2],
            observed=observed,
            comparisons=comparisons,
            validations=validations,
            config=config,
        )

        assert report.cases_total == 2
        assert len(report.metric_results) == 1
        # Two cases, both with well-distributed scores → healthy.
        assert report.summary.overall_status == OVERALL_HEALTHY
