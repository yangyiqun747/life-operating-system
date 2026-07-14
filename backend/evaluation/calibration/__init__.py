"""
Calibration System — public API.

The Calibration System validates that CQE evaluation metrics remain
accurate and meaningful over time by comparing metric scores against
curated gold cases with known-quality responses.

Modules:
    models     — GoldCase, GoldResponse, MetricRange, ScoreRange,
                 ObservedScore, ComparisonResult, RuleResult,
                 CalibrationReport, etc.
    config     — CalibrationConfig
    loader     — Gold dataset loading and validation
    evaluator  — Metric execution against gold cases
    comparator — Score-vs-expected comparison
    validator  — Calibration rule validation
    reporter   — CalibrationReport generation
    pipeline   — End-to-end calibration pipeline

Usage::

    from evaluation.calibration import (
        GoldCase, GoldResponse, MetricRange, ScoreRange,
        CalibrationConfig,
        load_gold_dataset, filter_gold_cases,
        GoldDatasetValidationError,
        CalibrationEvaluator,
        compare_scores,
        validate_all_rules,
        generate_report, write_report,
        CalibrationPipeline,
    )

Design (from CALIBRATION_FRAMEWORK_SPECIFICATION.md):
    Calibration is a standalone workflow that reuses the metric layer
    underneath the Evaluation Runner.  The Runner never invokes the
    Calibration System.
"""

from evaluation.calibration.config import CalibrationConfig
from evaluation.calibration.loader import (
    GoldDatasetValidationError,
    filter_gold_cases,
    load_gold_dataset,
)
from evaluation.calibration.models import (
    # Quality level constants
    QUALITY_LEVEL_ORDER,
    VALID_QUALITY_LEVELS,
    # Comparison status constants
    COMPARISON_FAILURE,
    COMPARISON_IN_RANGE,
    COMPARISON_STATUSES,
    COMPARISON_WARNING,
    # Rule severity constants
    RULE_SEVERITIES,
    RULE_SEVERITY_CRITICAL,
    RULE_SEVERITY_HIGH,
    RULE_SEVERITY_MEDIUM,
    # Overall status constants
    OVERALL_DEGRADED,
    OVERALL_HEALTHY,
    OVERALL_STATUSES,
    OVERALL_WARNING,
    # Core calibration models
    CalibrationFailure,
    CalibrationRecommendation,
    CalibrationReport,
    CalibrationSummary,
    ComparisonResult,
    ComparisonResultCollection,
    GoldCase,
    GoldResponse,
    MetricCalibrationResult,
    MetricRange,
    ObservedScore,
    RankingValidation,
    RuleResult,
    RuleSummary,
    ScoreDistribution,
    ScoreRange,
)

__all__ = [
    # Quality level constants
    "QUALITY_LEVEL_ORDER",
    "VALID_QUALITY_LEVELS",
    # Comparison status constants
    "COMPARISON_FAILURE",
    "COMPARISON_IN_RANGE",
    "COMPARISON_STATUSES",
    "COMPARISON_WARNING",
    # Rule severity constants
    "RULE_SEVERITIES",
    "RULE_SEVERITY_CRITICAL",
    "RULE_SEVERITY_HIGH",
    "RULE_SEVERITY_MEDIUM",
    # Overall status constants
    "OVERALL_DEGRADED",
    "OVERALL_HEALTHY",
    "OVERALL_STATUSES",
    "OVERALL_WARNING",
    # Core calibration models
    "CalibrationFailure",
    "CalibrationRecommendation",
    "CalibrationReport",
    "CalibrationSummary",
    "ComparisonResult",
    "ComparisonResultCollection",
    "GoldCase",
    "GoldResponse",
    "MetricCalibrationResult",
    "MetricRange",
    "ObservedScore",
    "RankingValidation",
    "RuleResult",
    "RuleSummary",
    "ScoreDistribution",
    "ScoreRange",
    # Config
    "CalibrationConfig",
    # Loader
    "load_gold_dataset",
    "filter_gold_cases",
    "GoldDatasetValidationError",
]
