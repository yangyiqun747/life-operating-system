"""
Tests for evaluation/regression/config.py.

Covers Phase 3.3 §2.3.13 testing strategy:
  - Default construction (all defaults applied)
  - Threshold validation (range, ordering)
  - max_case_findings, delta_tolerance, severity_profile validation
  - per_metric_thresholds validation
  - severity_profile != "standard" accepted (with warning, not error)
"""

from __future__ import annotations

import logging

import pytest

from evaluation.regression.config import RegressionConfig


# ======================================================================
# Default construction
# ======================================================================


class TestDefaults:
    def test_no_args_construction(self) -> None:
        config = RegressionConfig()
        assert config.report_a_path == ""
        assert config.report_b_path == ""
        assert config.output_dir == "reports/regression"

    def test_default_thresholds(self) -> None:
        config = RegressionConfig()
        assert config.quality_regression_threshold == 0.08
        assert config.quality_critical_threshold == 0.15
        assert config.pass_rate_warning_threshold == 0.10
        assert config.pass_rate_critical_threshold == 0.20

    def test_default_misc(self) -> None:
        config = RegressionConfig()
        assert config.per_metric_thresholds == {}
        assert config.fail_on_critical is False
        assert config.include_cases is True
        assert config.max_case_findings == 50
        assert config.delta_tolerance == 0.01
        assert config.severity_profile == "standard"

    def test_custom_paths(self) -> None:
        config = RegressionConfig(
            report_a_path="reports/run_a_summary.json",
            report_b_path="reports/run_b_summary.json",
            output_dir="reports/regression/v2",
        )
        assert config.report_a_path == "reports/run_a_summary.json"
        assert config.output_dir == "reports/regression/v2"


# ======================================================================
# Quality threshold validation
# ======================================================================


class TestQualityThresholdValidation:
    def test_regression_above_critical_raises(self) -> None:
        with pytest.raises(ValueError, match="quality_regression_threshold"):
            RegressionConfig(
                quality_regression_threshold=0.20,
                quality_critical_threshold=0.10,
            )

    def test_regression_equal_to_critical_raises(self) -> None:
        with pytest.raises(ValueError, match="quality_regression_threshold"):
            RegressionConfig(
                quality_regression_threshold=0.15,
                quality_critical_threshold=0.15,
            )

    def test_regression_negative_raises(self) -> None:
        with pytest.raises(ValueError, match="quality_regression_threshold"):
            RegressionConfig(quality_regression_threshold=-0.1)

    def test_regression_above_one_raises(self) -> None:
        with pytest.raises(ValueError, match="quality_regression_threshold"):
            RegressionConfig(quality_regression_threshold=1.5)

    def test_regression_zero_is_invalid_open_interval(self) -> None:
        """Range is (0.0, 1.0) — open interval, 0.0 excluded."""
        with pytest.raises(ValueError, match="quality_regression_threshold"):
            RegressionConfig(quality_regression_threshold=0.0)

    def test_regression_one_is_invalid_open_interval(self) -> None:
        """Range is (0.0, 1.0) — open interval, 1.0 excluded."""
        with pytest.raises(ValueError, match="quality_regression_threshold"):
            RegressionConfig(
                quality_regression_threshold=1.0,
                quality_critical_threshold=1.5,
            )

    def test_critical_negative_raises(self) -> None:
        with pytest.raises(ValueError, match="quality_critical_threshold"):
            RegressionConfig(quality_critical_threshold=-0.1)

    def test_critical_above_one_raises(self) -> None:
        with pytest.raises(ValueError, match="quality_critical_threshold"):
            RegressionConfig(quality_critical_threshold=1.5)

    def test_valid_ordering_accepted(self) -> None:
        config = RegressionConfig(
            quality_regression_threshold=0.05,
            quality_critical_threshold=0.25,
        )
        assert config.quality_regression_threshold == 0.05
        assert config.quality_critical_threshold == 0.25


# ======================================================================
# Pass rate threshold validation
# ======================================================================


class TestPassRateThresholdValidation:
    def test_warning_above_critical_raises(self) -> None:
        with pytest.raises(ValueError, match="pass_rate_warning_threshold"):
            RegressionConfig(
                pass_rate_warning_threshold=0.30,
                pass_rate_critical_threshold=0.20,
            )

    def test_warning_equal_to_critical_raises(self) -> None:
        with pytest.raises(ValueError, match="pass_rate_warning_threshold"):
            RegressionConfig(
                pass_rate_warning_threshold=0.20,
                pass_rate_critical_threshold=0.20,
            )

    def test_warning_negative_raises(self) -> None:
        with pytest.raises(ValueError, match="pass_rate_warning_threshold"):
            RegressionConfig(pass_rate_warning_threshold=-0.1)

    def test_warning_above_one_raises(self) -> None:
        with pytest.raises(ValueError, match="pass_rate_warning_threshold"):
            RegressionConfig(pass_rate_warning_threshold=1.5)

    def test_critical_negative_raises(self) -> None:
        with pytest.raises(ValueError, match="pass_rate_critical_threshold"):
            RegressionConfig(pass_rate_critical_threshold=-0.1)

    def test_critical_above_one_raises(self) -> None:
        with pytest.raises(ValueError, match="pass_rate_critical_threshold"):
            RegressionConfig(pass_rate_critical_threshold=1.5)

    def test_valid_pass_rate_ordering_accepted(self) -> None:
        config = RegressionConfig(
            pass_rate_warning_threshold=0.05,
            pass_rate_critical_threshold=0.30,
        )
        assert config.pass_rate_warning_threshold == 0.05
        assert config.pass_rate_critical_threshold == 0.30


# ======================================================================
# Per-metric threshold validation
# ======================================================================


class TestPerMetricThresholds:
    def test_valid_per_metric_thresholds_accepted(self) -> None:
        config = RegressionConfig(
            per_metric_thresholds={"warmth": 0.05, "reflection_depth": 0.12},
        )
        assert config.per_metric_thresholds["warmth"] == 0.05

    def test_per_metric_negative_raises(self) -> None:
        with pytest.raises(ValueError, match="per_metric_thresholds"):
            RegressionConfig(per_metric_thresholds={"warmth": -0.1})

    def test_per_metric_above_one_raises(self) -> None:
        with pytest.raises(ValueError, match="per_metric_thresholds"):
            RegressionConfig(per_metric_thresholds={"warmth": 1.5})

    def test_per_metric_zero_is_invalid(self) -> None:
        with pytest.raises(ValueError, match="per_metric_thresholds"):
            RegressionConfig(per_metric_thresholds={"warmth": 0.0})

    def test_per_metric_one_is_invalid(self) -> None:
        with pytest.raises(ValueError, match="per_metric_thresholds"):
            RegressionConfig(per_metric_thresholds={"warmth": 1.0})

    def test_empty_per_metric_thresholds_accepted(self) -> None:
        config = RegressionConfig(per_metric_thresholds={})
        assert config.per_metric_thresholds == {}


# ======================================================================
# max_case_findings validation
# ======================================================================


class TestMaxCaseFindings:
    def test_zero_raises(self) -> None:
        with pytest.raises(ValueError, match="max_case_findings"):
            RegressionConfig(max_case_findings=0)

    def test_negative_raises(self) -> None:
        with pytest.raises(ValueError, match="max_case_findings"):
            RegressionConfig(max_case_findings=-5)

    def test_one_accepted(self) -> None:
        config = RegressionConfig(max_case_findings=1)
        assert config.max_case_findings == 1

    def test_large_value_accepted(self) -> None:
        config = RegressionConfig(max_case_findings=1000)
        assert config.max_case_findings == 1000


# ======================================================================
# delta_tolerance validation
# ======================================================================


class TestDeltaTolerance:
    def test_zero_invalid(self) -> None:
        """Range is (0.0, 0.5) — open interval, 0.0 excluded."""
        with pytest.raises(ValueError, match="delta_tolerance"):
            RegressionConfig(delta_tolerance=0.0)

    def test_half_invalid(self) -> None:
        """Range is (0.0, 0.5) — open interval, 0.5 excluded."""
        with pytest.raises(ValueError, match="delta_tolerance"):
            RegressionConfig(delta_tolerance=0.5)

    def test_above_half_invalid(self) -> None:
        with pytest.raises(ValueError, match="delta_tolerance"):
            RegressionConfig(delta_tolerance=0.6)

    def test_negative_invalid(self) -> None:
        with pytest.raises(ValueError, match="delta_tolerance"):
            RegressionConfig(delta_tolerance=-0.01)

    def test_valid_small_value_accepted(self) -> None:
        config = RegressionConfig(delta_tolerance=0.005)
        assert config.delta_tolerance == 0.005

    def test_valid_just_below_half_accepted(self) -> None:
        config = RegressionConfig(delta_tolerance=0.499)
        assert config.delta_tolerance == 0.499


# ======================================================================
# severity_profile validation
# ======================================================================


class TestSeverityProfile:
    def test_standard_accepted(self) -> None:
        config = RegressionConfig(severity_profile="standard")
        assert config.severity_profile == "standard"

    @pytest.mark.parametrize(
        "profile", ["strict", "relaxed", "safety_focused"]
    )
    def test_non_standard_profiles_accepted(self, profile: str) -> None:
        """Non-standard profiles are recognized (with a warning)."""
        config = RegressionConfig(severity_profile=profile)
        assert config.severity_profile == profile

    def test_unknown_profile_raises(self) -> None:
        with pytest.raises(ValueError, match="severity_profile"):
            RegressionConfig(severity_profile="unknown")

    def test_empty_profile_raises(self) -> None:
        with pytest.raises(ValueError, match="severity_profile"):
            RegressionConfig(severity_profile="")

    def test_non_standard_profile_logs_warning(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        """A recognized-but-unimplemented profile emits a warning log."""
        with caplog.at_level(logging.WARNING, logger="evaluation.regression.config"):
            RegressionConfig(severity_profile="strict")
        assert any(
            "severity_profile" in record.message and "strict" in record.message
            for record in caplog.records
        )

    def test_standard_profile_does_not_log_warning(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        with caplog.at_level(logging.WARNING, logger="evaluation.regression.config"):
            RegressionConfig(severity_profile="standard")
        assert not any(
            "severity_profile" in record.message for record in caplog.records
        )


# ======================================================================
# Cross-field and combination acceptance
# ======================================================================


class TestCombinations:
    def test_full_custom_config_accepted(self) -> None:
        config = RegressionConfig(
            report_a_path="a.json",
            report_b_path="b.json",
            output_dir="out",
            quality_regression_threshold=0.05,
            quality_critical_threshold=0.20,
            pass_rate_warning_threshold=0.05,
            pass_rate_critical_threshold=0.25,
            per_metric_thresholds={"warmth": 0.04},
            fail_on_critical=True,
            include_cases=False,
            max_case_findings=10,
            delta_tolerance=0.005,
            severity_profile="standard",
        )
        assert config.fail_on_critical is True
        assert config.include_cases is False
        assert config.max_case_findings == 10

    def test_config_is_mutable(self) -> None:
        """RegressionConfig is intentionally NOT frozen (per §2.3.2)."""
        config = RegressionConfig()
        config.report_a_path = "late_set.json"
        assert config.report_a_path == "late_set.json"
