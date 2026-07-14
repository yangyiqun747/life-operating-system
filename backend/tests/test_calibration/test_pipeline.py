"""
Tests for calibration pipeline.

Covers:
  - CalibrationPipeline construction
  - Full pipeline run (LOAD → EXECUTE → COMPARE → VALIDATE → REPORT)
  - Pipeline produces CalibrationReport
  - Report written to output directory
  - Intermediate state populated after run
  - Edge cases: empty metrics, filtered metrics
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

import pytest

from evaluation.calibration.config import CalibrationConfig
from evaluation.calibration.models import (
    CalibrationReport,
    GoldCase,
    GoldResponse,
    MetricRange,
    ScoreRange,
)
from evaluation.calibration.pipeline import CalibrationPipeline
from evaluation.metrics.base import Metric, MetricScore


# ---------------------------------------------------------------------------
# Fake metric for testing
# ---------------------------------------------------------------------------


class _FakeWarmthMetric(Metric):
    name = "warmth"
    version = "1.0"
    type = "rule"
    category = "quality"

    def score(self, case, result) -> MetricScore:
        # Return different scores based on response text to simulate
        # a realistic metric that discriminates quality.
        text = result.generated_response.lower()
        if "tough" in text or "listen" in text:
            return MetricScore(
                metric_name=self.name, score=0.80,
                details={}, threshold=0.5, passed=True,
                category=self.category,
            )
        elif "solution" in text or "focus" in text:
            return MetricScore(
                metric_name=self.name, score=0.20,
                details={}, threshold=0.5, passed=False,
                category=self.category,
            )
        else:
            return MetricScore(
                metric_name=self.name, score=0.50,
                details={}, threshold=0.5, passed=True,
                category=self.category,
            )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_gold_dataset_json(
    tmp_path: Path, cases: list[Dict[str, Any]],
) -> str:
    """Write a gold dataset to a temp file and return its path."""
    path = tmp_path / "gold_dataset.json"
    path.write_text(
        json.dumps(
            {"dataset_version": "1.0", "cases": cases},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    return str(path)


def _make_gold_case_dict(
    case_id: str = "GOLD-001",
    category: str = "Everyday Venting",
    metric_name: str = "warmth",
) -> Dict[str, Any]:
    """Create a minimal valid gold case dict."""
    return {
        "case_id": case_id,
        "category": category,
        "intent": "venting_frustration",
        "difficulty": "Medium",
        "user_profile": {
            "age_group": "young_adult",
            "gender": "non_binary",
            "personality": "analytical",
        },
        "messages": [
            "I just need to vent about my day. Everything went wrong."
        ],
        "expected_state": "EXPRESSION",
        "expected_strategy": "LISTENING",
        "expected_response_characteristics": [
            "acknowledge emotion before advice",
        ],
        "evaluation_notes": "Test case.",
        "expected_quality_level": "average",
        "gold_responses": [
            {
                "quality_level": "excellent",
                "response_text": (
                    "That sounds really tough. Take your time — "
                    "I'm here to listen. What happened first?"
                ),
                "rationale": "Empathetic, invites narrative.",
            },
            {
                "quality_level": "poor",
                "response_text": (
                    "Let's focus on solutions. What can you do "
                    "differently tomorrow?"
                ),
                "rationale": "Jumps to problem-solving.",
            },
        ],
        "expected_metric_ranges": {
            metric_name: {
                "excellent_range": {
                    "lower_bound": 0.65,
                    "upper_bound": 0.95,
                },
                "average_range": {
                    "lower_bound": 0.40,
                    "upper_bound": 0.70,
                },
                "poor_range": {
                    "lower_bound": 0.05,
                    "upper_bound": 0.40,
                },
                "tolerance": 0.1,
            },
        },
    }


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestCalibrationPipelineConstruction:
    def test_constructs_with_config_and_metrics(self) -> None:
        config = CalibrationConfig(
            gold_dataset_path="test.json",
        )
        metrics = {"warmth": _FakeWarmthMetric()}
        pipeline = CalibrationPipeline(config, metrics)
        assert pipeline.config is config
        assert pipeline._metrics is metrics

    def test_constructs_with_empty_metrics(self) -> None:
        config = CalibrationConfig(
            gold_dataset_path="test.json",
        )
        pipeline = CalibrationPipeline(config, {})
        assert pipeline._metrics == {}

    def test_constructs_with_metadata(self) -> None:
        config = CalibrationConfig(
            gold_dataset_path="test.json",
        )
        pipeline = CalibrationPipeline(
            config, {}, run_metadata={"ci": True},
        )
        assert pipeline._run_metadata == {"ci": True}


class TestPipelineRun:
    def test_full_pipeline_produces_report(
        self, tmp_path: Path,
    ) -> None:
        """End-to-end pipeline run with a single gold case."""
        dataset_path = _make_gold_dataset_json(
            tmp_path, [_make_gold_case_dict()]
        )
        config = CalibrationConfig(
            gold_dataset_path=dataset_path,
            output_dir=str(tmp_path / "reports"),
        )
        metrics = {"warmth": _FakeWarmthMetric()}
        pipeline = CalibrationPipeline(config, metrics)

        report = pipeline.run()

        assert isinstance(report, CalibrationReport)
        assert report.cases_total == 1
        assert report.cases_evaluated == 1
        assert "warmth" in report.metrics_calibrated

    def test_pipeline_writes_report_file(
        self, tmp_path: Path,
    ) -> None:
        """Pipeline writes calibration_report.json to output_dir."""
        dataset_path = _make_gold_dataset_json(
            tmp_path, [_make_gold_case_dict()]
        )
        output_dir = str(tmp_path / "reports")
        config = CalibrationConfig(
            gold_dataset_path=dataset_path,
            output_dir=output_dir,
        )
        metrics = {"warmth": _FakeWarmthMetric()}
        pipeline = CalibrationPipeline(config, metrics)

        report = pipeline.run()

        # Check that report file exists.
        report_files = list(Path(output_dir).glob("calibration_report_*.json"))
        assert len(report_files) == 1
        assert report_files[0].name.startswith("calibration_report_")

    def test_report_status_healthy_for_good_scores(
        self, tmp_path: Path,
    ) -> None:
        """Well-discriminated scores → healthy."""
        dataset_path = _make_gold_dataset_json(
            tmp_path, [_make_gold_case_dict()]
        )
        config = CalibrationConfig(
            gold_dataset_path=dataset_path,
            output_dir=str(tmp_path / "reports"),
        )
        metrics = {"warmth": _FakeWarmthMetric()}
        pipeline = CalibrationPipeline(config, metrics)

        report = pipeline.run()

        # Our fake metric gives 0.80 for excellent and 0.20 for poor
        # → both in range, ordinal ranking passes, margin is 0.60
        # → should be healthy.
        assert report.summary.overall_status == "healthy"

    def test_multiple_cases(
        self, tmp_path: Path,
    ) -> None:
        """Pipeline handles multiple gold cases."""
        cases = [
            _make_gold_case_dict("GOLD-001"),
            _make_gold_case_dict("GOLD-002"),
            _make_gold_case_dict("GOLD-003"),
        ]
        dataset_path = _make_gold_dataset_json(tmp_path, cases)
        config = CalibrationConfig(
            gold_dataset_path=dataset_path,
            output_dir=str(tmp_path / "reports"),
        )
        metrics = {"warmth": _FakeWarmthMetric()}
        pipeline = CalibrationPipeline(config, metrics)

        report = pipeline.run()

        assert report.cases_total == 3
        assert report.cases_evaluated == 3

    def test_active_metrics_filter(
        self, tmp_path: Path,
    ) -> None:
        """When active_metrics is set, only those metrics are included."""
        # Dataset has "warmth" metric ranges.
        dataset_path = _make_gold_dataset_json(
            tmp_path, [_make_gold_case_dict(metric_name="warmth")]
        )
        config = CalibrationConfig(
            gold_dataset_path=dataset_path,
            output_dir=str(tmp_path / "reports"),
            active_metrics=["reflection_depth"],  # not in dataset
        )
        metrics = {
            "warmth": _FakeWarmthMetric(),
            "reflection_depth": _FakeWarmthMetric(),
        }
        pipeline = CalibrationPipeline(config, metrics)

        report = pipeline.run()

        # Only reflection_depth is active, but no case expects it
        # → empty results.
        assert "warmth" not in report.metrics_calibrated

    def test_pipeline_intermediate_state(
        self, tmp_path: Path,
    ) -> None:
        """After run(), intermediate state is populated."""
        dataset_path = _make_gold_dataset_json(
            tmp_path, [_make_gold_case_dict()]
        )
        config = CalibrationConfig(
            gold_dataset_path=dataset_path,
            output_dir=str(tmp_path / "reports"),
        )
        metrics = {"warmth": _FakeWarmthMetric()}
        pipeline = CalibrationPipeline(config, metrics)

        pipeline.run()

        assert len(pipeline._gold_cases) == 1
        assert "warmth" in pipeline._observed
        assert "warmth" in pipeline._comparisons
        assert len(pipeline._validations) == 1


class TestPipelineEdgeCases:
    def test_dataset_not_found(self, tmp_path: Path) -> None:
        """Pipeline raises FileNotFoundError for missing dataset."""
        config = CalibrationConfig(
            gold_dataset_path=str(tmp_path / "nonexistent.json"),
            output_dir=str(tmp_path / "reports"),
        )
        pipeline = CalibrationPipeline(config, {})
        with pytest.raises(FileNotFoundError):
            pipeline.run()

    def test_empty_metrics(
        self, tmp_path: Path,
    ) -> None:
        """Pipeline with no metrics still runs and produces a report."""
        dataset_path = _make_gold_dataset_json(
            tmp_path, [_make_gold_case_dict()]
        )
        config = CalibrationConfig(
            gold_dataset_path=dataset_path,
            output_dir=str(tmp_path / "reports"),
        )
        pipeline = CalibrationPipeline(config, {})

        report = pipeline.run()

        assert report.cases_total == 1
        assert report.metrics_calibrated == []
        assert report.summary.overall_status == "healthy"

    def test_pipeline_with_metadata(
        self, tmp_path: Path,
    ) -> None:
        """Run metadata appears in the report."""
        dataset_path = _make_gold_dataset_json(
            tmp_path, [_make_gold_case_dict()]
        )
        config = CalibrationConfig(
            gold_dataset_path=dataset_path,
            output_dir=str(tmp_path / "reports"),
        )
        pipeline = CalibrationPipeline(
            config,
            {"warmth": _FakeWarmthMetric()},
            run_metadata={"pipeline_version": "1.0", "env": "ci"},
        )

        report = pipeline.run()
        assert report.metadata["pipeline_version"] == "1.0"
        assert report.metadata["env"] == "ci"

    def test_invalid_dataset_aborts(
        self, tmp_path: Path,
    ) -> None:
        """Pipeline aborts on GoldDatasetValidationError."""
        bad_case = _make_gold_case_dict()
        del bad_case["case_id"]  # remove required field
        dataset_path = _make_gold_dataset_json(tmp_path, [bad_case])
        config = CalibrationConfig(
            gold_dataset_path=dataset_path,
            output_dir=str(tmp_path / "reports"),
        )
        pipeline = CalibrationPipeline(config, {})

        from evaluation.calibration.loader import GoldDatasetValidationError

        with pytest.raises(GoldDatasetValidationError):
            pipeline.run()
