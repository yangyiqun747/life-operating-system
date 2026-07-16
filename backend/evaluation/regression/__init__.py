"""Regression analysis subsystem.

Public API surface for comparing two evaluation runs, detecting
regressions and improvements, and producing a structured regression
report.

DM-1 (Regression Models) scope: this package currently exports only the
immutable data models (``regression.models``) and the configuration
dataclass (``regression.config``). The remaining modules specified in
Phase 3.3 §2.1 — ``compatibility``, ``comparator``, ``analyzer``,
``reporter``, and ``pipeline`` — are implemented in subsequent
milestones. Their public symbols (``CompatibilityValidator``,
``compare_runs``, ``generate_report``, ``write_report``,
``RegressionPipeline``) will be re-exported here when those modules land.

Design principles:
    - Models are frozen dataclasses; once constructed they are immutable.
    - ``RegressionConfig`` is the single configuration source for a run.
    - The dependency graph is a DAG: models and config are leaves;
      higher-level modules depend on them, never the reverse.
    - No regression module imports ``runner/pipeline.py``,
      ``runner/executor.py``, ``runner/loader.py``, ``metrics/``, or
      ``calibration/``.
"""

from evaluation.regression.config import RegressionConfig
from evaluation.regression.models import (
    CaseDelta,
    CategoryDelta,
    ComparisonMode,
    CompatibilityIssue,
    CompatibilityResult,
    CompatibilitySeverity,
    CompatibilityStatus,
    DeltaDirection,
    DifficultyDelta,
    FailureBreakdownDelta,
    FindingSeverity,
    MetricDelta,
    RegressionFinding,
    RegressionReport,
    RegressionSummary,
    VersionDiff,
)
from evaluation.regression.pipeline import RegressionPipeline, RegressionPipelineError

__all__ = [
    # Config
    "RegressionConfig",
    # Enums
    "DeltaDirection",
    "FindingSeverity",
    "CompatibilityStatus",
    "CompatibilitySeverity",
    "ComparisonMode",
    # Deltas
    "MetricDelta",
    "CaseDelta",
    "CategoryDelta",
    "DifficultyDelta",
    "FailureBreakdownDelta",
    # Compatibility data models
    "CompatibilityIssue",
    "CompatibilityResult",
    # Comparison & report
    "VersionDiff",
    "RegressionFinding",
    "RegressionSummary",
    "RegressionReport",
    # Pipeline
    "RegressionPipeline",
    "RegressionPipelineError",
]
