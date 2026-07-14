"""
Calibration configuration.

Defines CalibrationConfig — the centralized configuration dataclass
for a calibration run.  Follows the same pattern as RunnerConfig in
evaluation/runner/pipeline.py.

Design (from CALIBRATION_FRAMEWORK_SPECIFICATION.md Appendix A):
    CalibrationConfig holds dataset path, output directory, metric
    filter, and rule-specific parameters with sensible defaults.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional


# ---------------------------------------------------------------------------
# CalibrationConfig
# ---------------------------------------------------------------------------


@dataclass
class CalibrationConfig:
    """Centralized configuration for one calibration run.

    All fields have sensible defaults.  The only required setting is
    ``gold_dataset_path`` — everything else is optional for MVP.

    Attributes:
        gold_dataset_path: Path to the gold dataset JSON file.
        output_dir: Directory for calibration report output.
        active_metrics: Metric names to calibrate.  None means
            "all active quality metrics".
        discrimination_margin: Default MIN_MARGIN for discrimination
            validation (§4.3 of the Calibration Framework Spec).
        metric_margins: Per-metric margin overrides.
        ceiling_threshold: p90 threshold for ceiling detection.
        ceiling_p10_threshold: p10 threshold for ceiling detection.
        floor_threshold: p10 threshold for floor detection.
        floor_p90_threshold: p90 threshold for floor detection.
        report_formats: Output formats (MVP: ["json"] only).
    """

    # Required.
    gold_dataset_path: str = ""

    # Output.
    output_dir: str = "reports/calibration"

    # Active metrics (None = all active quality metrics).
    active_metrics: Optional[List[str]] = None

    # --- Rule-specific parameters ---

    # Discrimination margin (§4.3).
    discrimination_margin: float = 0.15

    # Per-metric margin overrides.
    metric_margins: Dict[str, float] = field(default_factory=dict)

    # Ceiling detection (§4.4).
    ceiling_threshold: float = 0.98
    ceiling_p10_threshold: float = 0.90

    # Floor detection (§4.4).
    floor_threshold: float = 0.02
    floor_p90_threshold: float = 0.10

    # Output formats.
    report_formats: List[str] = field(default_factory=lambda: ["json"])

    def __post_init__(self) -> None:
        """Validate field constraints on construction."""
        if not isinstance(self.gold_dataset_path, str):
            raise ValueError("gold_dataset_path must be a string")

        if not isinstance(self.output_dir, str):
            raise ValueError("output_dir must be a string")

        if not (0.0 <= self.discrimination_margin <= 1.0):
            raise ValueError(
                f"discrimination_margin must be 0.0–1.0, "
                f"got {self.discrimination_margin}"
            )

        if not (0.0 <= self.ceiling_threshold <= 1.0):
            raise ValueError(
                f"ceiling_threshold must be 0.0–1.0, "
                f"got {self.ceiling_threshold}"
            )

        if not (0.0 <= self.ceiling_p10_threshold <= 1.0):
            raise ValueError(
                f"ceiling_p10_threshold must be 0.0–1.0, "
                f"got {self.ceiling_p10_threshold}"
            )

        if not (0.0 <= self.floor_threshold <= 1.0):
            raise ValueError(
                f"floor_threshold must be 0.0–1.0, "
                f"got {self.floor_threshold}"
            )

        if not (0.0 <= self.floor_p90_threshold <= 1.0):
            raise ValueError(
                f"floor_p90_threshold must be 0.0–1.0, "
                f"got {self.floor_p90_threshold}"
            )

        # Validate per-metric margins.
        for name, margin in self.metric_margins.items():
            if not (0.0 <= margin <= 1.0):
                raise ValueError(
                    f"metric_margins['{name}'] must be 0.0–1.0, "
                    f"got {margin}"
                )

        # Validate report_formats.
        for fmt in self.report_formats:
            if fmt not in ("json",):
                raise ValueError(
                    f"Unsupported report format: '{fmt}'. "
                    f"MVP supports: json"
                )

    def get_margin(self, metric_name: str) -> float:
        """Return the discrimination margin for a specific metric.

        Falls back to ``discrimination_margin`` when no per-metric
        override exists.
        """
        return self.metric_margins.get(metric_name, self.discrimination_margin)
