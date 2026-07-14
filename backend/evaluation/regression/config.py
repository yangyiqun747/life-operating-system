"""
Regression analysis configuration.

Defines ``RegressionConfig`` — centralized configuration for one regression
analysis run. All fields have sensible defaults and are validated in
``__post_init__``.

This module is a leaf in the regression dependency graph: it depends only
on the standard library and must not import any other evaluation module.
The pipeline accepts a ``RegressionConfig`` and passes it to the analyzer
(for threshold-based severity) and the reporter (for ``output_dir``).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Dict

logger = logging.getLogger(__name__)


# Recognized severity profile names. Only ``"standard"`` has effect in the
# MVP; the others are accepted but fall back to standard defaults until
# profile presets are implemented (Phase 3.3 §2.3.11).
_VALID_SEVERITY_PROFILES = frozenset({
    "standard",
    "strict",
    "relaxed",
    "safety_focused",
})


@dataclass
class RegressionConfig:
    """Centralized configuration for one regression analysis run.

    Not frozen: the pipeline may adjust mutable fields before use. All
    threshold and limit validation happens in ``__post_init__``.

    Attributes:
        report_a_path: Path to baseline RunReport JSON.
        report_b_path: Path to current RunReport JSON.
        output_dir: Where to write the RegressionReport.
        quality_regression_threshold: Mean quality score delta triggering
            WARNING.
        quality_critical_threshold: Mean quality score delta triggering
            CRITICAL.
        pass_rate_warning_threshold: Pass rate drop (ratio) triggering
            WARNING.
        pass_rate_critical_threshold: Pass rate drop (ratio) triggering
            CRITICAL.
        per_metric_thresholds: Per-metric override of
            ``quality_regression_threshold`` (metric_name → threshold).
        fail_on_critical: Exit non-zero when critical regressions found.
        include_cases: Include per-case deltas in output.
        max_case_findings: Cap on per-case findings in report.
        delta_tolerance: Minimum delta to consider as changed (not
            UNCHANGED).
        severity_profile: Preset threshold profile (future extension).
    """

    report_a_path: str = ""
    report_b_path: str = ""
    output_dir: str = "reports/regression"

    quality_regression_threshold: float = 0.08
    quality_critical_threshold: float = 0.15
    pass_rate_warning_threshold: float = 0.10
    pass_rate_critical_threshold: float = 0.20

    per_metric_thresholds: Dict[str, float] = field(default_factory=dict)

    fail_on_critical: bool = False
    include_cases: bool = True
    max_case_findings: int = 50
    delta_tolerance: float = 0.01
    severity_profile: str = "standard"

    def __post_init__(self) -> None:
        """Validate threshold constraints and limits.

        Raises:
            ValueError: If any threshold is out of range, ordering is
                violated, ``max_case_findings`` is less than 1,
                ``delta_tolerance`` is out of range, or
                ``severity_profile`` is not recognized.
        """
        # --- Quality thresholds: open interval (0.0, 1.0) ---
        self._check_open_unit_interval(
            self.quality_regression_threshold,
            "quality_regression_threshold",
        )
        self._check_open_unit_interval(
            self.quality_critical_threshold,
            "quality_critical_threshold",
        )
        if self.quality_regression_threshold >= self.quality_critical_threshold:
            raise ValueError(
                "quality_regression_threshold "
                f"({self.quality_regression_threshold}) must be strictly "
                f"less than quality_critical_threshold "
                f"({self.quality_critical_threshold})"
            )

        # --- Pass rate thresholds: open interval (0.0, 1.0) ---
        self._check_open_unit_interval(
            self.pass_rate_warning_threshold,
            "pass_rate_warning_threshold",
        )
        self._check_open_unit_interval(
            self.pass_rate_critical_threshold,
            "pass_rate_critical_threshold",
        )
        if self.pass_rate_warning_threshold >= self.pass_rate_critical_threshold:
            raise ValueError(
                "pass_rate_warning_threshold "
                f"({self.pass_rate_warning_threshold}) must be strictly "
                f"less than pass_rate_critical_threshold "
                f"({self.pass_rate_critical_threshold})"
            )

        # --- Per-metric threshold overrides ---
        for name, value in self.per_metric_thresholds.items():
            self._check_open_unit_interval(value, f"per_metric_thresholds['{name}']")

        # --- Limits ---
        if self.max_case_findings < 1:
            raise ValueError(
                f"max_case_findings must be >= 1, got {self.max_case_findings}"
            )

        # --- delta_tolerance: open interval (0.0, 0.5) ---
        if not (0.0 < self.delta_tolerance < 0.5):
            raise ValueError(
                f"delta_tolerance must be in (0.0, 0.5), "
                f"got {self.delta_tolerance}"
            )

        # --- severity_profile ---
        if self.severity_profile not in _VALID_SEVERITY_PROFILES:
            raise ValueError(
                f"severity_profile '{self.severity_profile}' is not "
                f"recognized. Must be one of: "
                f"{sorted(_VALID_SEVERITY_PROFILES)}"
            )
        if self.severity_profile != "standard":
            logger.warning(
                "severity_profile '%s' is recognized but falls back to "
                "standard defaults until profile presets are implemented.",
                self.severity_profile,
            )

    @staticmethod
    def _check_open_unit_interval(value: float, name: str) -> None:
        """Validate that ``value`` is in the open interval (0.0, 1.0)."""
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            raise ValueError(
                f"{name} must be a float in (0.0, 1.0), got {value!r}"
            )
        if not (0.0 < value < 1.0):
            raise ValueError(
                f"{name} must be in (0.0, 1.0), got {value}"
            )
