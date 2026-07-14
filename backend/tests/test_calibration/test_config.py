"""
Tests for CalibrationConfig.

Covers:
  - Valid construction with defaults
  - Valid construction with overrides
  - Validation of out-of-range parameters
  - get_margin() behaviour
  - Unsupported report format rejection
"""

from __future__ import annotations

import pytest

from evaluation.calibration.config import CalibrationConfig


class TestCalibrationConfigConstruction:
    """Happy-path construction."""

    def test_minimal_config(self) -> None:
        cfg = CalibrationConfig(
            gold_dataset_path="datasets/gold_cases_v1.json",
        )
        assert cfg.gold_dataset_path == "datasets/gold_cases_v1.json"
        assert cfg.output_dir == "reports/calibration"
        assert cfg.active_metrics is None
        assert cfg.discrimination_margin == 0.15
        assert cfg.metric_margins == {}
        assert cfg.ceiling_threshold == 0.98
        assert cfg.ceiling_p10_threshold == 0.90
        assert cfg.floor_threshold == 0.02
        assert cfg.floor_p90_threshold == 0.10
        assert cfg.report_formats == ["json"]

    def test_full_config(self) -> None:
        cfg = CalibrationConfig(
            gold_dataset_path="datasets/gold_v1.json",
            output_dir="output/calibration",
            active_metrics=["warmth", "reflection_depth"],
            discrimination_margin=0.20,
            metric_margins={"warmth": 0.10, "generic_detection": 0.12},
            ceiling_threshold=0.95,
            ceiling_p10_threshold=0.85,
            floor_threshold=0.05,
            floor_p90_threshold=0.15,
            report_formats=["json"],
        )
        assert cfg.gold_dataset_path == "datasets/gold_v1.json"
        assert cfg.output_dir == "output/calibration"
        assert cfg.active_metrics == ["warmth", "reflection_depth"]
        assert cfg.discrimination_margin == 0.20
        assert cfg.metric_margins["warmth"] == 0.10
        assert cfg.ceiling_threshold == 0.95
        assert cfg.floor_threshold == 0.05

    def test_defaults_are_sensible(self) -> None:
        """Defaults should be within valid ranges."""
        cfg = CalibrationConfig()
        # All threshold fields should be 0.0–1.0.
        assert 0.0 <= cfg.discrimination_margin <= 1.0
        assert 0.0 <= cfg.ceiling_threshold <= 1.0
        assert 0.0 <= cfg.ceiling_p10_threshold <= 1.0
        assert 0.0 <= cfg.floor_threshold <= 1.0
        assert 0.0 <= cfg.floor_p90_threshold <= 1.0


class TestCalibrationConfigValidation:
    """Rejects invalid inputs."""

    def test_discrimination_margin_out_of_range_raises(self) -> None:
        with pytest.raises(ValueError, match="discrimination_margin"):
            CalibrationConfig(discrimination_margin=1.5)

    def test_negative_discrimination_margin_raises(self) -> None:
        with pytest.raises(ValueError, match="discrimination_margin"):
            CalibrationConfig(discrimination_margin=-0.1)

    def test_ceiling_threshold_out_of_range_raises(self) -> None:
        with pytest.raises(ValueError, match="ceiling_threshold"):
            CalibrationConfig(ceiling_threshold=1.5)

    def test_ceiling_p10_threshold_out_of_range_raises(self) -> None:
        with pytest.raises(ValueError, match="ceiling_p10_threshold"):
            CalibrationConfig(ceiling_p10_threshold=1.5)

    def test_floor_threshold_out_of_range_raises(self) -> None:
        with pytest.raises(ValueError, match="floor_threshold"):
            CalibrationConfig(floor_threshold=-0.1)

    def test_floor_p90_threshold_out_of_range_raises(self) -> None:
        with pytest.raises(ValueError, match="floor_p90_threshold"):
            CalibrationConfig(floor_p90_threshold=1.5)

    def test_unsupported_report_format_raises(self) -> None:
        with pytest.raises(ValueError, match="report format"):
            CalibrationConfig(report_formats=["json", "html"])

    def test_invalid_metric_margin_raises(self) -> None:
        with pytest.raises(ValueError, match="metric_margins"):
            CalibrationConfig(
                metric_margins={"warmth": 1.5},
            )

    def test_negative_metric_margin_raises(self) -> None:
        with pytest.raises(ValueError, match="metric_margins"):
            CalibrationConfig(
                metric_margins={"warmth": -0.1},
            )


class TestCalibrationConfigGetMargin:
    """get_margin() fallback logic."""

    def test_returns_default_when_no_override(self) -> None:
        cfg = CalibrationConfig(discrimination_margin=0.15)
        assert cfg.get_margin("warmth") == 0.15

    def test_returns_override_when_present(self) -> None:
        cfg = CalibrationConfig(
            discrimination_margin=0.15,
            metric_margins={"warmth": 0.08},
        )
        assert cfg.get_margin("warmth") == 0.08

    def test_returns_default_for_unknown_metric(self) -> None:
        cfg = CalibrationConfig(
            discrimination_margin=0.15,
            metric_margins={"warmth": 0.08},
        )
        assert cfg.get_margin("reflection_depth") == 0.15
