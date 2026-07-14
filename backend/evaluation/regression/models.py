"""
Regression analysis data models.

Defines every immutable data model used by the regression subsystem.
All dataclasses are frozen so that once a comparison, finding, or report
is constructed it cannot be accidentally mutated.

This module is a leaf in the regression dependency graph: it depends only
on the standard library. It does NOT import ``RegressionConfig``,
``CompatibilityValidator``, ``runner/models.py``, or any other regression
module. Models store primitive values extracted from ``RunReport`` (not
``RunReport`` itself), keeping them independent of runner internals.

Enumerations use ``StrEnum`` so members are strings and serialize
naturally as their ``.value`` (Phase 3.3 §3.3 — enum serialization
contract). String values are lowercase to match the established
convention in ``benchmark/models.py`` (``BenchmarkTier``, ``LifecycleState``).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Dict, List, Optional


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------


class DeltaDirection(StrEnum):
    """Direction of change between two runs for a single entity.

    Members:
        IMPROVED: score/rate increased (good).
        REGRESSED: score/rate decreased (bad).
        UNCHANGED: delta within tolerance band.
        NOT_COMPARABLE: case/metric only present in one report.
    """

    IMPROVED = "improved"
    REGRESSED = "regressed"
    UNCHANGED = "unchanged"
    NOT_COMPARABLE = "not_comparable"


class FindingSeverity(StrEnum):
    """Severity of a single regression finding.

    Members:
        CRITICAL: requires immediate attention; blocks release.
        WARNING: concerning; should be investigated.
        INFO: neutral or positive; noted for awareness.
    """

    CRITICAL = "critical"
    WARNING = "warning"
    INFO = "info"


class CompatibilityStatus(StrEnum):
    """Aggregate outcome of compatibility validation.

    Members:
        COMPARABLE: all gates passed, no warnings.
        COMPARABLE_WITH_WARNINGS: gates passed, soft warnings present.
        REJECTED: a Hard Failure gate blocked comparison.
    """

    COMPARABLE = "comparable"
    COMPARABLE_WITH_WARNINGS = "comparable_with_warnings"
    REJECTED = "rejected"


class CompatibilitySeverity(StrEnum):
    """Severity of a single compatibility issue.

    Members:
        HARD_FAILURE: comparison is forbidden.
        HARD_WARNING: comparison proceeds but user accepts risk.
        SOFT_WARNING: comparison proceeds with annotated caveats.
    """

    HARD_FAILURE = "hard_failure"
    HARD_WARNING = "hard_warning"
    SOFT_WARNING = "soft_warning"


class ComparisonMode(StrEnum):
    """How two reports are related by benchmark identity.

    Members:
        SAME_VERSION: same benchmark name + same version + matching
            content hash.
        CROSS_VERSION: same benchmark name + different but compatible
            versions.
        UNVERSIONED: both reports lack benchmark linkage.
    """

    SAME_VERSION = "same_version"
    CROSS_VERSION = "cross_version"
    UNVERSIONED = "unversioned"


# ---------------------------------------------------------------------------
# Per-entity deltas
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class MetricDelta:
    """Per-metric change between two runs.

    Attributes:
        metric_name: Name of the metric (e.g. "warmth").
        category: "diagnostic" | "quality" — which aggregate dict it
            came from.
        mean_a: Mean score in run A.
        mean_b: Mean score in run B.
        mean_delta: b - a (positive = improvement).
        stddev_a: Score stddev in run A.
        stddev_b: Score stddev in run B.
        stddev_delta: stddev_b - stddev_a.
        pass_rate_a: Metric pass rate in run A.
        pass_rate_b: Metric pass rate in run B.
        pass_rate_delta: pass_rate_b - pass_rate_a.
        cases_scored_a: Cases scored by this metric in run A.
        cases_scored_b: Cases scored by this metric in run B.
        direction: Derived from the sign of ``mean_delta``.
    """

    metric_name: str = ""
    category: str = ""
    mean_a: float = 0.0
    mean_b: float = 0.0
    mean_delta: float = 0.0
    stddev_a: float = 0.0
    stddev_b: float = 0.0
    stddev_delta: float = 0.0
    pass_rate_a: float = 0.0
    pass_rate_b: float = 0.0
    pass_rate_delta: float = 0.0
    cases_scored_a: int = 0
    cases_scored_b: int = 0
    direction: DeltaDirection = DeltaDirection.UNCHANGED


@dataclass(frozen=True)
class CaseDelta:
    """Per-case change between two runs.

    Attributes:
        case_id: Unique case identifier.
        category: Case category (from run A, expected to match B).
        difficulty: Case difficulty ("Easy" | "Medium" | "Hard" | "Expert").
        quality_score_a: Combined quality score in run A (None if errored).
        quality_score_b: Combined quality score in run B (None if errored).
        quality_delta: quality_score_b - quality_score_a (None if either
            is None).
        diagnostic_ok_a: Diagnostic pass status in run A (None if unscored).
        diagnostic_ok_b: Diagnostic pass status in run B (None if unscored).
        passed_a: Overall case pass status in run A (None if unscored).
        passed_b: Overall case pass status in run B (None if unscored).
        per_metric_deltas: metric_name → score delta.
        direction: Derived from pass-status change and quality delta.
        notable: True when delta exceeds threshold or pass status changed.
    """

    case_id: str = ""
    category: str = ""
    difficulty: str = ""
    quality_score_a: Optional[float] = None
    quality_score_b: Optional[float] = None
    quality_delta: Optional[float] = None
    diagnostic_ok_a: Optional[bool] = None
    diagnostic_ok_b: Optional[bool] = None
    passed_a: Optional[bool] = None
    passed_b: Optional[bool] = None
    per_metric_deltas: Dict[str, float] = field(default_factory=dict)
    direction: DeltaDirection = DeltaDirection.UNCHANGED
    notable: bool = False


@dataclass(frozen=True)
class CategoryDelta:
    """Per-category aggregate change between two runs.

    Attributes:
        category: Category name.
        count_a: Cases in this category in run A.
        count_b: Cases in this category in run B.
        common_count: Cases in both runs (approximation: min of counts).
        pass_rate_a: Pass rate in run A.
        pass_rate_b: Pass rate in run B.
        pass_rate_delta: pass_rate_b - pass_rate_a.
        quality_mean_a: Mean quality score in run A.
        quality_mean_b: Mean quality score in run B.
        quality_mean_delta: quality_mean_b - quality_mean_a.
        diagnostic_pass_rate_a: Diagnostic pass rate in run A.
        diagnostic_pass_rate_b: Diagnostic pass rate in run B.
        diagnostic_pass_rate_delta: b - a.
        direction: Derived from quality_mean_delta.
    """

    category: str = ""
    count_a: int = 0
    count_b: int = 0
    common_count: int = 0
    pass_rate_a: float = 0.0
    pass_rate_b: float = 0.0
    pass_rate_delta: float = 0.0
    quality_mean_a: float = 0.0
    quality_mean_b: float = 0.0
    quality_mean_delta: float = 0.0
    diagnostic_pass_rate_a: float = 0.0
    diagnostic_pass_rate_b: float = 0.0
    diagnostic_pass_rate_delta: float = 0.0
    direction: DeltaDirection = DeltaDirection.UNCHANGED


@dataclass(frozen=True)
class DifficultyDelta:
    """Per-difficulty aggregate change between two runs.

    Attributes:
        difficulty: Difficulty level ("Easy" | "Medium" | "Hard" | "Expert").
        count_a: Cases at this difficulty in run A.
        count_b: Cases at this difficulty in run B.
        common_count: Cases in both runs (approximation: min of counts).
        pass_rate_a: Pass rate in run A.
        pass_rate_b: Pass rate in run B.
        pass_rate_delta: pass_rate_b - pass_rate_a.
        quality_mean_a: Mean quality score in run A.
        quality_mean_b: Mean quality score in run B.
        quality_mean_delta: quality_mean_b - quality_mean_a.
        direction: Derived from quality_mean_delta.
    """

    difficulty: str = ""
    count_a: int = 0
    count_b: int = 0
    common_count: int = 0
    pass_rate_a: float = 0.0
    pass_rate_b: float = 0.0
    pass_rate_delta: float = 0.0
    quality_mean_a: float = 0.0
    quality_mean_b: float = 0.0
    quality_mean_delta: float = 0.0
    direction: DeltaDirection = DeltaDirection.UNCHANGED


@dataclass(frozen=True)
class FailureBreakdownDelta:
    """Change in failure distribution between two runs.

    Attributes:
        quality_below_threshold_a: Cases below quality threshold in run A.
        quality_below_threshold_b: Cases below quality threshold in run B.
        quality_below_threshold_delta: b - a.
        metric_failures_delta: metric_name → count change (b - a).
        diagnostic_misaligned_a: Diagnostic-misaligned cases in run A.
        diagnostic_misaligned_b: Diagnostic-misaligned cases in run B.
        diagnostic_misaligned_delta: b - a.
        api_error_a: API-errored cases in run A.
        api_error_b: API-errored cases in run B.
        api_error_delta: b - a.
    """

    quality_below_threshold_a: int = 0
    quality_below_threshold_b: int = 0
    quality_below_threshold_delta: int = 0
    metric_failures_delta: Dict[str, int] = field(default_factory=dict)
    diagnostic_misaligned_a: int = 0
    diagnostic_misaligned_b: int = 0
    diagnostic_misaligned_delta: int = 0
    api_error_a: int = 0
    api_error_b: int = 0
    api_error_delta: int = 0


# ---------------------------------------------------------------------------
# Compatibility
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CompatibilityIssue:
    """One issue found during compatibility validation.

    Attributes:
        field: Which field triggered this issue.
        severity: Severity of the issue.
        message: User-facing description.
        report_a_value: Value in report A (for diagnostics).
        report_b_value: Value in report B (for diagnostics).
    """

    field: str = ""
    severity: CompatibilitySeverity = CompatibilitySeverity.SOFT_WARNING
    message: str = ""
    report_a_value: Any = None
    report_b_value: Any = None


@dataclass(frozen=True)
class CompatibilityResult:
    """Aggregate output of compatibility validation.

    Attributes:
        status: Aggregate compatibility status.
        issues: All issues found (validator does not abort early).
        common_quality_metrics: Quality metric names present in both runs.
        common_diagnostic_metrics: Diagnostic metric names present in both.
        excluded_quality_metrics: Quality metric names in only one run.
        excluded_diagnostic_metrics: Diagnostic metric names in only one.
        common_case_ids: Case IDs present in both runs, sorted.
        case_count_a: Total cases in run A.
        case_count_b: Total cases in run B.
        common_case_count: Number of common cases.
        comparison_mode: How the two reports are related.
        report_a_run_id: Run ID of report A.
        report_b_run_id: Run ID of report B.
    """

    status: CompatibilityStatus = CompatibilityStatus.COMPARABLE
    issues: List[CompatibilityIssue] = field(default_factory=list)
    common_quality_metrics: List[str] = field(default_factory=list)
    common_diagnostic_metrics: List[str] = field(default_factory=list)
    excluded_quality_metrics: List[str] = field(default_factory=list)
    excluded_diagnostic_metrics: List[str] = field(default_factory=list)
    common_case_ids: List[str] = field(default_factory=list)
    case_count_a: int = 0
    case_count_b: int = 0
    common_case_count: int = 0
    comparison_mode: ComparisonMode = ComparisonMode.UNVERSIONED
    report_a_run_id: str = ""
    report_b_run_id: str = ""


# ---------------------------------------------------------------------------
# VersionDiff — complete pairwise comparison
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class VersionDiff:
    """Complete pairwise comparison of two RunReports.

    Identity, scope, overall quality, per-entity deltas, and carried
    compatibility warnings. Produced by ``compare_runs`` and consumed by
    ``analyze_diff``.

    Attributes:
        report_a_run_id: Run ID of report A.
        report_b_run_id: Run ID of report B.
        report_a_timestamp: Timestamp of report A.
        report_b_timestamp: Timestamp of report B.
        benchmark_name: Benchmark name (from A or B; None if unversioned).
        benchmark_version_a: Benchmark version of report A (None if dataset).
        benchmark_version_b: Benchmark version of report B (None if dataset).
        comparison_mode: How the two reports are related.
        common_case_ids: Case IDs present in both runs.
        cases_only_in_a: Case IDs present only in run A.
        cases_only_in_b: Case IDs present only in run B.
        common_quality_metrics: Quality metrics present in both runs.
        common_diagnostic_metrics: Diagnostic metrics present in both runs.
        excluded_metrics: Metrics present in only one run.
        quality_combined_mean_a: Combined quality mean in run A.
        quality_combined_mean_b: Combined quality mean in run B.
        quality_combined_mean_delta: b - a.
        quality_combined_stddev_a: Combined quality stddev in run A.
        quality_combined_stddev_b: Combined quality stddev in run B.
        overall_pass_rate_a: Overall pass rate in run A.
        overall_pass_rate_b: Overall pass rate in run B.
        overall_pass_rate_delta: b - a.
        metric_deltas: Per-metric deltas.
        case_deltas: Per-case deltas (empty if include_cases is False).
        category_deltas: Per-category deltas.
        difficulty_deltas: Per-difficulty deltas.
        failure_breakdown_delta: Failure distribution change.
        compatibility_warnings: Non-HARD_FAILURE issue messages carried
            forward from compatibility validation.
    """

    # Identity
    report_a_run_id: str = ""
    report_b_run_id: str = ""
    report_a_timestamp: str = ""
    report_b_timestamp: str = ""
    benchmark_name: Optional[str] = None
    benchmark_version_a: Optional[str] = None
    benchmark_version_b: Optional[str] = None
    comparison_mode: ComparisonMode = ComparisonMode.UNVERSIONED

    # Scope
    common_case_ids: List[str] = field(default_factory=list)
    cases_only_in_a: List[str] = field(default_factory=list)
    cases_only_in_b: List[str] = field(default_factory=list)
    common_quality_metrics: List[str] = field(default_factory=list)
    common_diagnostic_metrics: List[str] = field(default_factory=list)
    excluded_metrics: List[str] = field(default_factory=list)

    # Overall quality
    quality_combined_mean_a: float = 0.0
    quality_combined_mean_b: float = 0.0
    quality_combined_mean_delta: float = 0.0
    quality_combined_stddev_a: float = 0.0
    quality_combined_stddev_b: float = 0.0
    overall_pass_rate_a: float = 0.0
    overall_pass_rate_b: float = 0.0
    overall_pass_rate_delta: float = 0.0

    # Deltas
    metric_deltas: List[MetricDelta] = field(default_factory=list)
    case_deltas: List[CaseDelta] = field(default_factory=list)
    category_deltas: List[CategoryDelta] = field(default_factory=list)
    difficulty_deltas: List[DifficultyDelta] = field(default_factory=list)
    failure_breakdown_delta: FailureBreakdownDelta = field(
        default_factory=FailureBreakdownDelta
    )

    # Warnings from compatibility check (carried forward)
    compatibility_warnings: List[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Findings & report
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class RegressionFinding:
    """One actionable regression or improvement.

    Attributes:
        finding_id: Unique within a report, e.g. "F-001".
        severity: Finding severity.
        direction: Direction of the change.
        category: "metric" | "case" | "pass_rate" | "category" |
            "difficulty" | "failure_breakdown".
        title: One-line summary.
        description: Human-readable detail.
        evidence: Structured data supporting the finding.
        related_case_ids: Cases contributing to this finding.
    """

    finding_id: str = ""
    severity: FindingSeverity = FindingSeverity.INFO
    direction: DeltaDirection = DeltaDirection.UNCHANGED
    category: str = ""
    title: str = ""
    description: str = ""
    evidence: Dict[str, Any] = field(default_factory=dict)
    related_case_ids: List[str] = field(default_factory=list)


@dataclass(frozen=True)
class RegressionSummary:
    """Aggregate statistics for the regression report.

    Attributes:
        overall_verdict: "regressed" | "improved" | "mixed" | "unchanged"
            | "rejected".
        verdict_confidence: "high" | "medium" | "low".
        total_regressions: Count of REGRESSED findings.
        total_improvements: Count of IMPROVED findings.
        critical_count: Count of CRITICAL findings.
        warning_count: Count of WARNING findings.
        info_count: Count of INFO findings.
        metrics_regressed: Names of metrics with REGRESSED direction.
        metrics_improved: Names of metrics with IMPROVED direction.
        metrics_unchanged: Names of metrics with UNCHANGED direction.
        cases_regressed_count: Case findings with REGRESSED direction.
        cases_improved_count: Case findings with IMPROVED direction.
        cases_persistent_failure_count: Case findings for persistent
            failures.
    """

    overall_verdict: str = "unchanged"
    verdict_confidence: str = "low"
    total_regressions: int = 0
    total_improvements: int = 0
    critical_count: int = 0
    warning_count: int = 0
    info_count: int = 0
    metrics_regressed: List[str] = field(default_factory=list)
    metrics_improved: List[str] = field(default_factory=list)
    metrics_unchanged: List[str] = field(default_factory=list)
    cases_regressed_count: int = 0
    cases_improved_count: int = 0
    cases_persistent_failure_count: int = 0


@dataclass(frozen=True)
class RegressionReport:
    """Top-level regression output artifact.

    Attributes:
        run_id: Unique regression run identifier.
        timestamp: ISO-8601 timestamp of report generation.
        schema_version: Report schema version ("1.0").
        report_a_path: Path to baseline RunReport JSON.
        report_b_path: Path to current RunReport JSON.
        report_a_run_id: Run ID of baseline report.
        report_b_run_id: Run ID of current report.
        compatibility_status: String value of the compatibility status.
        compatibility_warnings: Non-HARD_FAILURE compatibility messages.
        version_diff: Complete pairwise comparison (None if compatibility
            rejected).
        findings: Actionable findings (empty if compatibility rejected).
        summary: Aggregate statistics.
        config_snapshot: Snapshot of relevant config fields at run time.
        metadata: Extension point for run-specific metadata.
    """

    # Identity
    run_id: str = ""
    timestamp: str = ""
    schema_version: str = "1.0"

    # Input references
    report_a_path: str = ""
    report_b_path: str = ""
    report_a_run_id: str = ""
    report_b_run_id: str = ""

    # Compatibility
    compatibility_status: str = "rejected"
    compatibility_warnings: List[str] = field(default_factory=list)

    # Comparison (None if compatibility rejected)
    version_diff: Optional[VersionDiff] = None

    # Analysis (empty if compatibility rejected)
    findings: List[RegressionFinding] = field(default_factory=list)

    # Summary
    summary: RegressionSummary = field(default_factory=RegressionSummary)

    # Metadata
    config_snapshot: Dict[str, Any] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)
