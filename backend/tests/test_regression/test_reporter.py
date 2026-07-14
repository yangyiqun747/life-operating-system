"""Tests for DM-5 Reporter (``evaluation.regression.reporter``).

Covers DM-5_DESIGN.md §11 test plan, T-01 through T-65.
Organized into 11 groups:
    - _build_summary — Counts (T-01..T-08)
    - _determine_overall_verdict (T-09..T-15)
    - _determine_verdict_confidence (T-16..T-22)
    - _build_config_snapshot (T-23..T-25)
    - _r4 / Float Rounding (T-26..T-29)
    - Serialization — Delta Types (T-30..T-34)
    - Serialization — Top Level (T-35..T-39)
    - write_report (T-40..T-45)
    - generate_report — Normal Path (T-46..T-52)
    - generate_report — REJECTED Path (T-53..T-57)
    - Integration / Smoke (T-58..T-65)
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import pytest

from evaluation.regression.config import RegressionConfig
from evaluation.regression.models import (
    CaseDelta,
    CategoryDelta,
    CompatibilityIssue,
    CompatibilityResult,
    CompatibilitySeverity,
    CompatibilityStatus,
    ComparisonMode,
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
from evaluation.regression.reporter import (
    _build_config_snapshot,
    _build_summary,
    _determine_overall_verdict,
    _determine_verdict_confidence,
    _extract_compatibility_warnings,
    _finding_to_dict,
    _r4,
    _report_to_dict,
    _serialize_case_delta,
    _serialize_category_delta,
    _serialize_difficulty_delta,
    _serialize_failure_breakdown_delta,
    _serialize_metric_delta,
    _version_diff_to_dict,
    generate_report,
    write_report,
)


# ---------------------------------------------------------------------------
# Test fixtures / helpers (§11.1)
# ---------------------------------------------------------------------------


def _make_config(
    *,
    report_a_path: str = "reports/baseline_summary.json",
    report_b_path: str = "reports/current_summary.json",
    quality_regression_threshold: float = 0.08,
    quality_critical_threshold: float = 0.15,
    pass_rate_warning_threshold: float = 0.10,
    pass_rate_critical_threshold: float = 0.20,
    per_metric_thresholds: dict | None = None,
    include_cases: bool = True,
    max_case_findings: int = 50,
    delta_tolerance: float = 0.01,
    severity_profile: str = "standard",
) -> RegressionConfig:
    return RegressionConfig(
        report_a_path=report_a_path,
        report_b_path=report_b_path,
        quality_regression_threshold=quality_regression_threshold,
        quality_critical_threshold=quality_critical_threshold,
        pass_rate_warning_threshold=pass_rate_warning_threshold,
        pass_rate_critical_threshold=pass_rate_critical_threshold,
        per_metric_thresholds=per_metric_thresholds or {},
        include_cases=include_cases,
        max_case_findings=max_case_findings,
        delta_tolerance=delta_tolerance,
        severity_profile=severity_profile,
    )


def _make_metric_delta(
    *,
    metric_name: str = "warmth",
    category: str = "quality",
    mean_a: float = 0.70,
    mean_b: float = 0.60,
    mean_delta: float = -0.10,
    stddev_a: float = 0.10,
    stddev_b: float = 0.12,
    stddev_delta: float = 0.02,
    pass_rate_a: float = 0.80,
    pass_rate_b: float = 0.65,
    pass_rate_delta: float = -0.15,
    cases_scored_a: int = 50,
    cases_scored_b: int = 50,
    direction: DeltaDirection = DeltaDirection.REGRESSED,
) -> MetricDelta:
    return MetricDelta(
        metric_name=metric_name,
        category=category,
        mean_a=mean_a,
        mean_b=mean_b,
        mean_delta=mean_delta,
        stddev_a=stddev_a,
        stddev_b=stddev_b,
        stddev_delta=stddev_delta,
        pass_rate_a=pass_rate_a,
        pass_rate_b=pass_rate_b,
        pass_rate_delta=pass_rate_delta,
        cases_scored_a=cases_scored_a,
        cases_scored_b=cases_scored_b,
        direction=direction,
    )


def _make_case_delta(
    *,
    case_id: str = "C1",
    category: str = "Everyday",
    difficulty: str = "Medium",
    quality_score_a: float | None = 0.80,
    quality_score_b: float | None = 0.50,
    quality_delta: float | None = -0.30,
    diagnostic_ok_a: bool | None = True,
    diagnostic_ok_b: bool | None = True,
    passed_a: bool | None = True,
    passed_b: bool | None = False,
    per_metric_deltas: dict | None = None,
    direction: DeltaDirection = DeltaDirection.REGRESSED,
    notable: bool = True,
) -> CaseDelta:
    return CaseDelta(
        case_id=case_id,
        category=category,
        difficulty=difficulty,
        quality_score_a=quality_score_a,
        quality_score_b=quality_score_b,
        quality_delta=quality_delta,
        diagnostic_ok_a=diagnostic_ok_a,
        diagnostic_ok_b=diagnostic_ok_b,
        passed_a=passed_a,
        passed_b=passed_b,
        per_metric_deltas=per_metric_deltas or {},
        direction=direction,
        notable=notable,
    )


def _make_category_delta(
    *,
    category: str = "Everyday",
    count_a: int = 10,
    count_b: int = 10,
    common_count: int = 10,
    pass_rate_a: float = 0.80,
    pass_rate_b: float = 0.70,
    pass_rate_delta: float = -0.10,
    quality_mean_a: float = 0.75,
    quality_mean_b: float = 0.65,
    quality_mean_delta: float = -0.10,
    diagnostic_pass_rate_a: float = 0.90,
    diagnostic_pass_rate_b: float = 0.85,
    diagnostic_pass_rate_delta: float = -0.05,
    direction: DeltaDirection = DeltaDirection.REGRESSED,
) -> CategoryDelta:
    return CategoryDelta(
        category=category,
        count_a=count_a,
        count_b=count_b,
        common_count=common_count,
        pass_rate_a=pass_rate_a,
        pass_rate_b=pass_rate_b,
        pass_rate_delta=pass_rate_delta,
        quality_mean_a=quality_mean_a,
        quality_mean_b=quality_mean_b,
        quality_mean_delta=quality_mean_delta,
        diagnostic_pass_rate_a=diagnostic_pass_rate_a,
        diagnostic_pass_rate_b=diagnostic_pass_rate_b,
        diagnostic_pass_rate_delta=diagnostic_pass_rate_delta,
        direction=direction,
    )


def _make_difficulty_delta(
    *,
    difficulty: str = "Medium",
    count_a: int = 5,
    count_b: int = 5,
    common_count: int = 5,
    pass_rate_a: float = 0.80,
    pass_rate_b: float = 0.60,
    pass_rate_delta: float = -0.20,
    quality_mean_a: float = 0.75,
    quality_mean_b: float = 0.55,
    quality_mean_delta: float = -0.20,
    direction: DeltaDirection = DeltaDirection.REGRESSED,
) -> DifficultyDelta:
    return DifficultyDelta(
        difficulty=difficulty,
        count_a=count_a,
        count_b=count_b,
        common_count=common_count,
        pass_rate_a=pass_rate_a,
        pass_rate_b=pass_rate_b,
        pass_rate_delta=pass_rate_delta,
        quality_mean_a=quality_mean_a,
        quality_mean_b=quality_mean_b,
        quality_mean_delta=quality_mean_delta,
        direction=direction,
    )


def _make_failure_breakdown_delta(
    *,
    quality_below_threshold_a: int = 5,
    quality_below_threshold_b: int = 8,
    quality_below_threshold_delta: int = 3,
    metric_failures_delta: dict | None = None,
    diagnostic_misaligned_a: int = 2,
    diagnostic_misaligned_b: int = 3,
    diagnostic_misaligned_delta: int = 1,
    api_error_a: int = 1,
    api_error_b: int = 2,
    api_error_delta: int = 1,
) -> FailureBreakdownDelta:
    return FailureBreakdownDelta(
        quality_below_threshold_a=quality_below_threshold_a,
        quality_below_threshold_b=quality_below_threshold_b,
        quality_below_threshold_delta=quality_below_threshold_delta,
        metric_failures_delta=metric_failures_delta or {"warmth": 2},
        diagnostic_misaligned_a=diagnostic_misaligned_a,
        diagnostic_misaligned_b=diagnostic_misaligned_b,
        diagnostic_misaligned_delta=diagnostic_misaligned_delta,
        api_error_a=api_error_a,
        api_error_b=api_error_b,
        api_error_delta=api_error_delta,
    )


def _make_version_diff(
    *,
    report_a_run_id: str = "run-a",
    report_b_run_id: str = "run-b",
    report_a_timestamp: str = "2025-01-01T00:00:00",
    report_b_timestamp: str = "2025-02-01T00:00:00",
    benchmark_name: str | None = "test_bench",
    benchmark_version_a: str | None = "1.0.0",
    benchmark_version_b: str | None = "1.0.0",
    comparison_mode: ComparisonMode = ComparisonMode.SAME_VERSION,
    common_case_ids: list[str] | None = None,
    cases_only_in_a: list[str] | None = None,
    cases_only_in_b: list[str] | None = None,
    common_quality_metrics: list[str] | None = None,
    common_diagnostic_metrics: list[str] | None = None,
    excluded_metrics: list[str] | None = None,
    quality_combined_mean_a: float = 0.80,
    quality_combined_mean_b: float = 0.72,
    quality_combined_mean_delta: float = -0.08,
    quality_combined_stddev_a: float = 0.10,
    quality_combined_stddev_b: float = 0.12,
    overall_pass_rate_a: float = 0.85,
    overall_pass_rate_b: float = 0.72,
    overall_pass_rate_delta: float = -0.13,
    metric_deltas: list[MetricDelta] | None = None,
    case_deltas: list[CaseDelta] | None = None,
    category_deltas: list[CategoryDelta] | None = None,
    difficulty_deltas: list[DifficultyDelta] | None = None,
    failure_breakdown_delta: FailureBreakdownDelta | None = None,
    compatibility_warnings: list[str] | None = None,
) -> VersionDiff:
    return VersionDiff(
        report_a_run_id=report_a_run_id,
        report_b_run_id=report_b_run_id,
        report_a_timestamp=report_a_timestamp,
        report_b_timestamp=report_b_timestamp,
        benchmark_name=benchmark_name,
        benchmark_version_a=benchmark_version_a,
        benchmark_version_b=benchmark_version_b,
        comparison_mode=comparison_mode,
        common_case_ids=common_case_ids if common_case_ids is not None else ["C1", "C2"],
        cases_only_in_a=cases_only_in_a if cases_only_in_a is not None else [],
        cases_only_in_b=cases_only_in_b if cases_only_in_b is not None else [],
        common_quality_metrics=(
            common_quality_metrics if common_quality_metrics is not None else ["warmth"]
        ),
        common_diagnostic_metrics=(
            common_diagnostic_metrics
            if common_diagnostic_metrics is not None
            else []
        ),
        excluded_metrics=excluded_metrics if excluded_metrics is not None else [],
        quality_combined_mean_a=quality_combined_mean_a,
        quality_combined_mean_b=quality_combined_mean_b,
        quality_combined_mean_delta=quality_combined_mean_delta,
        quality_combined_stddev_a=quality_combined_stddev_a,
        quality_combined_stddev_b=quality_combined_stddev_b,
        overall_pass_rate_a=overall_pass_rate_a,
        overall_pass_rate_b=overall_pass_rate_b,
        overall_pass_rate_delta=overall_pass_rate_delta,
        metric_deltas=metric_deltas if metric_deltas is not None else [],
        case_deltas=case_deltas if case_deltas is not None else [],
        category_deltas=category_deltas if category_deltas is not None else [],
        difficulty_deltas=difficulty_deltas if difficulty_deltas is not None else [],
        failure_breakdown_delta=(
            failure_breakdown_delta
            if failure_breakdown_delta is not None
            else FailureBreakdownDelta()
        ),
        compatibility_warnings=(
            compatibility_warnings if compatibility_warnings is not None else []
        ),
    )


def _make_finding(
    *,
    finding_id: str = "F-001",
    severity: FindingSeverity = FindingSeverity.WARNING,
    direction: DeltaDirection = DeltaDirection.REGRESSED,
    category: str = "metric",
    title: str = "Test finding",
    description: str = "Test description",
    evidence: dict | None = None,
    related_case_ids: list[str] | None = None,
) -> RegressionFinding:
    return RegressionFinding(
        finding_id=finding_id,
        severity=severity,
        direction=direction,
        category=category,
        title=title,
        description=description,
        evidence=evidence or {},
        related_case_ids=related_case_ids or [],
    )


def _make_compatibility_result(
    *,
    status: CompatibilityStatus = CompatibilityStatus.COMPARABLE,
    issues: list[CompatibilityIssue] | None = None,
    report_a_run_id: str = "run-a",
    report_b_run_id: str = "run-b",
) -> CompatibilityResult:
    return CompatibilityResult(
        status=status,
        issues=issues or [],
        report_a_run_id=report_a_run_id,
        report_b_run_id=report_b_run_id,
    )


# ===========================================================================
# _build_summary — Counts (T-01..T-08)
# ===========================================================================


class TestBuildSummaryCounts:
    """T-01..T-08 — _build_summary count aggregation."""

    def test_T01_summary_counts_from_findings(self) -> None:
        """T-01: CRITICAL/WARNING/INFO counts, regressions/improvements/persistent counts."""
        findings = [
            _make_finding(
                finding_id="F-001",
                severity=FindingSeverity.CRITICAL,
                direction=DeltaDirection.REGRESSED,
                category="metric",
            ),
            _make_finding(
                finding_id="F-002",
                severity=FindingSeverity.WARNING,
                direction=DeltaDirection.REGRESSED,
                category="case",
            ),
            _make_finding(
                finding_id="F-003",
                severity=FindingSeverity.INFO,
                direction=DeltaDirection.IMPROVED,
                category="case",
            ),
            _make_finding(
                finding_id="F-004",
                severity=FindingSeverity.INFO,
                direction=DeltaDirection.UNCHANGED,
                category="case",
            ),
        ]
        diff = _make_version_diff(common_case_ids=["C1"], common_quality_metrics=["m1"])
        summary = _build_summary(diff, findings, common_case_count=1, common_quality_metric_count=1)

        assert summary.critical_count == 1
        assert summary.warning_count == 1
        assert summary.info_count == 2
        assert summary.total_regressions == 2
        assert summary.total_improvements == 1

    def test_T02_summary_all_zero_when_no_findings(self) -> None:
        """T-02: empty findings → all counts 0."""
        diff = _make_version_diff()
        summary = _build_summary(diff, [], common_case_count=2, common_quality_metric_count=1)

        assert summary.total_regressions == 0
        assert summary.total_improvements == 0
        assert summary.critical_count == 0
        assert summary.warning_count == 0
        assert summary.info_count == 0
        assert summary.cases_regressed_count == 0
        assert summary.cases_improved_count == 0
        assert summary.cases_persistent_failure_count == 0

    def test_T03_summary_metric_lists_from_diff(self) -> None:
        """T-03: metrics_regressed/improved/unchanged extracted from diff.metric_deltas."""
        diff = _make_version_diff(
            metric_deltas=[
                _make_metric_delta(metric_name="warmth", direction=DeltaDirection.REGRESSED),
                _make_metric_delta(metric_name="reflection", direction=DeltaDirection.IMPROVED),
                _make_metric_delta(metric_name="empathy", direction=DeltaDirection.UNCHANGED),
            ],
        )
        summary = _build_summary(diff, [], common_case_count=2, common_quality_metric_count=1)

        assert summary.metrics_regressed == ["warmth"]
        assert summary.metrics_improved == ["reflection"]
        assert summary.metrics_unchanged == ["empathy"]

    def test_T04_summary_metric_lists_sorted_alphabetically(self) -> None:
        """T-04: metric name lists are sorted."""
        diff = _make_version_diff(
            metric_deltas=[
                _make_metric_delta(metric_name="zeta", direction=DeltaDirection.REGRESSED),
                _make_metric_delta(metric_name="alpha", direction=DeltaDirection.REGRESSED),
                _make_metric_delta(metric_name="mid", direction=DeltaDirection.REGRESSED),
            ],
        )
        summary = _build_summary(diff, [], common_case_count=2, common_quality_metric_count=1)

        assert summary.metrics_regressed == ["alpha", "mid", "zeta"]

    def test_T05_summary_case_regressed_count(self) -> None:
        """T-05: cases_regressed_count from findings with category='case' + REGRESSED."""
        findings = [
            _make_finding(
                finding_id="F-001",
                category="case",
                direction=DeltaDirection.REGRESSED,
            ),
            _make_finding(
                finding_id="F-002",
                category="case",
                direction=DeltaDirection.REGRESSED,
            ),
            _make_finding(
                finding_id="F-003",
                category="metric",
                direction=DeltaDirection.REGRESSED,
            ),
        ]
        diff = _make_version_diff()
        summary = _build_summary(diff, findings, common_case_count=2, common_quality_metric_count=1)

        assert summary.cases_regressed_count == 2

    def test_T06_summary_case_improved_count(self) -> None:
        """T-06: cases_improved_count from findings with category='case' + IMPROVED."""
        findings = [
            _make_finding(
                finding_id="F-001",
                category="case",
                direction=DeltaDirection.IMPROVED,
            ),
            _make_finding(
                finding_id="F-002",
                category="metric",
                direction=DeltaDirection.IMPROVED,
            ),
        ]
        diff = _make_version_diff()
        summary = _build_summary(diff, findings, common_case_count=2, common_quality_metric_count=1)

        assert summary.cases_improved_count == 1

    def test_T07_summary_case_persistent_failure_count(self) -> None:
        """T-07: cases_persistent_failure_count from category='case' + UNCHANGED."""
        findings = [
            _make_finding(
                finding_id="F-001",
                category="case",
                direction=DeltaDirection.UNCHANGED,
            ),
            _make_finding(
                finding_id="F-002",
                category="case",
                direction=DeltaDirection.UNCHANGED,
            ),
            _make_finding(
                finding_id="F-003",
                category="case",
                direction=DeltaDirection.REGRESSED,
            ),
        ]
        diff = _make_version_diff()
        summary = _build_summary(diff, findings, common_case_count=2, common_quality_metric_count=1)

        assert summary.cases_persistent_failure_count == 2

    def test_T08_summary_mixed_categories(self) -> None:
        """T-08: findings from multiple categories aggregated correctly."""
        findings = [
            _make_finding(
                finding_id="F-001",
                severity=FindingSeverity.CRITICAL,
                direction=DeltaDirection.REGRESSED,
                category="metric",
            ),
            _make_finding(
                finding_id="F-002",
                severity=FindingSeverity.WARNING,
                direction=DeltaDirection.REGRESSED,
                category="case",
            ),
            _make_finding(
                finding_id="F-003",
                severity=FindingSeverity.INFO,
                direction=DeltaDirection.IMPROVED,
                category="case",
            ),
            _make_finding(
                finding_id="F-004",
                severity=FindingSeverity.WARNING,
                direction=DeltaDirection.REGRESSED,
                category="pass_rate",
            ),
        ]
        diff = _make_version_diff()
        summary = _build_summary(diff, findings, common_case_count=2, common_quality_metric_count=1)

        assert summary.critical_count == 1
        assert summary.warning_count == 2
        assert summary.info_count == 1
        assert summary.total_regressions == 3
        assert summary.total_improvements == 1
        assert summary.cases_regressed_count == 1
        assert summary.cases_improved_count == 1


# ===========================================================================
# _determine_overall_verdict (T-09..T-15)
# ===========================================================================


class TestDetermineOverallVerdict:
    """T-09..T-15 — _determine_overall_verdict decision tree."""

    def test_T09_verdict_regressed_with_critical(self) -> None:
        """T-09: critical_count > 0 → 'regressed'."""
        verdict = _determine_overall_verdict(
            critical_count=1,
            warning_count=0,
            total_regressions=1,
            total_improvements=0,
        )
        assert verdict == "regressed"

    def test_T10_verdict_regressed_no_critical(self) -> None:
        """T-10: total_regressions > 0, total_improvements = 0 → 'regressed'."""
        verdict = _determine_overall_verdict(
            critical_count=0,
            warning_count=2,
            total_regressions=2,
            total_improvements=0,
        )
        assert verdict == "regressed"

    def test_T11_verdict_mixed(self) -> None:
        """T-11: total_regressions > 0 and total_improvements > 0, critical_count = 0 → 'mixed'."""
        verdict = _determine_overall_verdict(
            critical_count=0,
            warning_count=2,
            total_regressions=2,
            total_improvements=1,
        )
        assert verdict == "mixed"

    def test_T12_verdict_improved(self) -> None:
        """T-12: total_regressions = 0, total_improvements > 0 → 'improved'."""
        verdict = _determine_overall_verdict(
            critical_count=0,
            warning_count=0,
            total_regressions=0,
            total_improvements=3,
        )
        assert verdict == "improved"

    def test_T13_verdict_unchanged(self) -> None:
        """T-13: all zero → 'unchanged'."""
        verdict = _determine_overall_verdict(
            critical_count=0,
            warning_count=0,
            total_regressions=0,
            total_improvements=0,
        )
        assert verdict == "unchanged"

    def test_T14_verdict_critical_dominates_mixed(self) -> None:
        """T-14: critical_count > 0 with improvements present → 'regressed' (not 'mixed')."""
        verdict = _determine_overall_verdict(
            critical_count=1,
            warning_count=0,
            total_regressions=1,
            total_improvements=5,
        )
        assert verdict == "regressed"

    def test_T15_verdict_rejected_from_compatibility(self) -> None:
        """T-15: REJECTED path in generate_report → 'rejected'."""
        diff = _make_version_diff()
        compatibility = _make_compatibility_result(status=CompatibilityStatus.REJECTED)
        report = generate_report(diff, [], compatibility, _make_config())

        assert report.summary.overall_verdict == "rejected"


# ===========================================================================
# _determine_verdict_confidence (T-16..T-22)
# ===========================================================================


class TestDetermineVerdictConfidence:
    """T-16..T-22 — _determine_verdict_confidence decision tree."""

    def test_T16_confidence_high_large_sample(self) -> None:
        """T-16: 50+ cases + 3+ quality metrics → 'high'."""
        confidence = _determine_verdict_confidence(
            common_case_count=50,
            common_quality_metric_count=3,
            total_regressions=0,
            total_improvements=0,
        )
        assert confidence == "high"

    def test_T17_confidence_medium_20_cases(self) -> None:
        """T-17: 20+ cases → 'medium'."""
        confidence = _determine_verdict_confidence(
            common_case_count=20,
            common_quality_metric_count=1,
            total_regressions=0,
            total_improvements=0,
        )
        assert confidence == "medium"

    def test_T18_confidence_medium_10_cases_2_metrics(self) -> None:
        """T-18: 10+ cases + 2+ quality metrics → 'medium'."""
        confidence = _determine_verdict_confidence(
            common_case_count=10,
            common_quality_metric_count=2,
            total_regressions=0,
            total_improvements=0,
        )
        assert confidence == "medium"

    def test_T19_confidence_low_small_sample(self) -> None:
        """T-19: < 10 cases + < 2 quality metrics → 'low'."""
        confidence = _determine_verdict_confidence(
            common_case_count=5,
            common_quality_metric_count=1,
            total_regressions=0,
            total_improvements=0,
        )
        assert confidence == "low"

    def test_T20_confidence_mixed_direction_penalty_high_to_medium(self) -> None:
        """T-20: mixed directions demote 'high' → 'medium'."""
        confidence = _determine_verdict_confidence(
            common_case_count=50,
            common_quality_metric_count=3,
            total_regressions=2,
            total_improvements=1,
        )
        assert confidence == "medium"

    def test_T21_confidence_mixed_direction_penalty_medium_to_low(self) -> None:
        """T-21: mixed directions demote 'medium' → 'low'."""
        confidence = _determine_verdict_confidence(
            common_case_count=20,
            common_quality_metric_count=1,
            total_regressions=1,
            total_improvements=1,
        )
        assert confidence == "low"

    def test_T22_confidence_mixed_direction_penalty_low_floor(self) -> None:
        """T-22: mixed directions keep 'low' at 'low'."""
        confidence = _determine_verdict_confidence(
            common_case_count=5,
            common_quality_metric_count=1,
            total_regressions=1,
            total_improvements=1,
        )
        assert confidence == "low"


# ===========================================================================
# _build_config_snapshot (T-23..T-25)
# ===========================================================================


class TestBuildConfigSnapshot:
    """T-23..T-25 — _build_config_snapshot field capture."""

    def test_T23_config_snapshot_all_fields(self) -> None:
        """T-23: all 9 fields present."""
        config = _make_config(
            per_metric_thresholds={"warmth": 0.10},
        )
        snapshot = _build_config_snapshot(config)

        assert set(snapshot.keys()) == {
            "quality_regression_threshold",
            "quality_critical_threshold",
            "pass_rate_warning_threshold",
            "pass_rate_critical_threshold",
            "per_metric_thresholds",
            "include_cases",
            "max_case_findings",
            "delta_tolerance",
            "severity_profile",
        }
        assert snapshot["quality_regression_threshold"] == 0.08
        assert snapshot["quality_critical_threshold"] == 0.15
        assert snapshot["pass_rate_warning_threshold"] == 0.10
        assert snapshot["pass_rate_critical_threshold"] == 0.20
        assert snapshot["per_metric_thresholds"] == {"warmth": 0.10}
        assert snapshot["include_cases"] is True
        assert snapshot["max_case_findings"] == 50
        assert snapshot["delta_tolerance"] == 0.01
        assert snapshot["severity_profile"] == "standard"

    def test_T24_config_snapshot_per_metric_thresholds_copy(self) -> None:
        """T-24: per_metric_thresholds is a copy, not the original dict."""
        original = {"warmth": 0.10}
        config = _make_config(per_metric_thresholds=original)
        snapshot = _build_config_snapshot(config)

        assert snapshot["per_metric_thresholds"] == original
        assert snapshot["per_metric_thresholds"] is not original

        # Mutating the snapshot should not affect the config.
        snapshot["per_metric_thresholds"]["empathy"] = 0.20
        assert "empathy" not in config.per_metric_thresholds

    def test_T25_config_snapshot_excludes_paths_and_flags(self) -> None:
        """T-25: report_a_path, output_dir, fail_on_critical NOT in snapshot."""
        config = _make_config()
        snapshot = _build_config_snapshot(config)

        assert "report_a_path" not in snapshot
        assert "report_b_path" not in snapshot
        assert "output_dir" not in snapshot
        assert "fail_on_critical" not in snapshot


# ===========================================================================
# _r4 / Float Rounding (T-26..T-29)
# ===========================================================================


class TestR4Rounding:
    """T-26..T-29 — _r4 float rounding helper."""

    def test_T26_r4_rounds_float(self) -> None:
        """T-26: 0.123456 → 0.1235 (banker's rounding to 4 decimal places)."""
        result = _r4(0.123456)
        assert result == 0.1235

    def test_T27_r4_passes_through_none(self) -> None:
        """T-27: None → None."""
        assert _r4(None) is None

    def test_T28_r4_handles_zero(self) -> None:
        """T-28: 0.0 → 0.0."""
        assert _r4(0.0) == 0.0

    def test_T29_r4_handles_negative(self) -> None:
        """T-29: -0.123456 → -0.1235."""
        result = _r4(-0.123456)
        assert result == -0.1235


# ===========================================================================
# Serialization — Delta Types (T-30..T-34)
# ===========================================================================


class TestDeltaSerialization:
    """T-30..T-34 — per-delta serializer helpers."""

    def test_T30_serialize_metric_delta(self) -> None:
        """T-30: all fields present, floats rounded, enum → .value."""
        md = _make_metric_delta(
            mean_a=0.123456,
            mean_b=0.234567,
            mean_delta=0.111111,
            direction=DeltaDirection.REGRESSED,
        )
        result = _serialize_metric_delta(md)

        assert result["metric_name"] == "warmth"
        assert result["category"] == "quality"
        assert result["mean_a"] == 0.1235
        assert result["mean_b"] == 0.2346
        assert result["mean_delta"] == 0.1111
        assert result["direction"] == "regressed"
        assert result["cases_scored_a"] == 50
        assert result["cases_scored_b"] == 50
        # All 14 expected keys present.
        assert set(result.keys()) == {
            "metric_name", "category", "mean_a", "mean_b", "mean_delta",
            "stddev_a", "stddev_b", "stddev_delta",
            "pass_rate_a", "pass_rate_b", "pass_rate_delta",
            "cases_scored_a", "cases_scored_b", "direction",
        }

    def test_T31_serialize_case_delta(self) -> None:
        """T-31: all fields present, Optional[float] None → null, per_metric_deltas rounded."""
        cd = _make_case_delta(
            quality_score_a=None,
            quality_score_b=None,
            quality_delta=None,
            per_metric_deltas={"warmth": 0.123456},
            direction=DeltaDirection.NOT_COMPARABLE,
        )
        result = _serialize_case_delta(cd)

        assert result["case_id"] == "C1"
        assert result["quality_score_a"] is None
        assert result["quality_score_b"] is None
        assert result["quality_delta"] is None
        assert result["passed_a"] is True
        assert result["passed_b"] is False
        assert result["per_metric_deltas"] == {"warmth": 0.1235}
        assert result["direction"] == "not_comparable"
        assert result["notable"] is True

    def test_T32_serialize_category_delta(self) -> None:
        """T-32: all fields present, direction → .value."""
        cd = _make_category_delta(direction=DeltaDirection.REGRESSED)
        result = _serialize_category_delta(cd)

        assert result["category"] == "Everyday"
        assert result["count_a"] == 10
        assert result["count_b"] == 10
        assert result["common_count"] == 10
        assert result["pass_rate_a"] == 0.8
        assert result["pass_rate_b"] == 0.7
        assert result["pass_rate_delta"] == -0.1
        assert result["quality_mean_a"] == 0.75
        assert result["quality_mean_b"] == 0.65
        assert result["quality_mean_delta"] == -0.1
        assert result["diagnostic_pass_rate_a"] == 0.9
        assert result["diagnostic_pass_rate_b"] == 0.85
        assert result["diagnostic_pass_rate_delta"] == -0.05
        assert result["direction"] == "regressed"

    def test_T33_serialize_difficulty_delta(self) -> None:
        """T-33: all fields present."""
        dd = _make_difficulty_delta(direction=DeltaDirection.REGRESSED)
        result = _serialize_difficulty_delta(dd)

        assert result["difficulty"] == "Medium"
        assert result["count_a"] == 5
        assert result["count_b"] == 5
        assert result["common_count"] == 5
        assert result["pass_rate_a"] == 0.8
        assert result["pass_rate_b"] == 0.6
        assert result["pass_rate_delta"] == -0.2
        assert result["quality_mean_a"] == 0.75
        assert result["quality_mean_b"] == 0.55
        assert result["quality_mean_delta"] == -0.2
        assert result["direction"] == "regressed"

    def test_T34_serialize_failure_breakdown_delta(self) -> None:
        """T-34: all fields present, metric_failures_delta is a plain dict."""
        fbd = _make_failure_breakdown_delta(
            metric_failures_delta={"warmth": 2, "empathy": -1},
        )
        result = _serialize_failure_breakdown_delta(fbd)

        assert result["quality_below_threshold_a"] == 5
        assert result["quality_below_threshold_b"] == 8
        assert result["quality_below_threshold_delta"] == 3
        assert result["metric_failures_delta"] == {"warmth": 2, "empathy": -1}
        assert isinstance(result["metric_failures_delta"], dict)
        assert result["diagnostic_misaligned_a"] == 2
        assert result["diagnostic_misaligned_b"] == 3
        assert result["diagnostic_misaligned_delta"] == 1
        assert result["api_error_a"] == 1
        assert result["api_error_b"] == 2
        assert result["api_error_delta"] == 1


# ===========================================================================
# Serialization — Top Level (T-35..T-39)
# ===========================================================================


class TestTopLevelSerialization:
    """T-35..T-39 — _finding_to_dict, _version_diff_to_dict, _report_to_dict."""

    def test_T35_finding_to_dict(self) -> None:
        """T-35: all 8 fields, severity + direction → .value, evidence preserved."""
        finding = _make_finding(
            finding_id="F-001",
            severity=FindingSeverity.CRITICAL,
            direction=DeltaDirection.REGRESSED,
            category="metric",
            title="warmth regressed",
            description="Score dropped significantly.",
            evidence={"mean_a": 0.70, "mean_b": 0.50, "raw_value": 0.123456},
            related_case_ids=["C1", "C2"],
        )
        result = _finding_to_dict(finding)

        assert result["finding_id"] == "F-001"
        assert result["severity"] == "critical"
        assert result["direction"] == "regressed"
        assert result["category"] == "metric"
        assert result["title"] == "warmth regressed"
        assert result["description"] == "Score dropped significantly."
        # Evidence is preserved as-is (no rounding).
        assert result["evidence"]["mean_a"] == 0.70
        assert result["evidence"]["raw_value"] == 0.123456
        assert result["related_case_ids"] == ["C1", "C2"]
        assert set(result.keys()) == {
            "finding_id", "severity", "direction", "category",
            "title", "description", "evidence", "related_case_ids",
        }

    def test_T36_version_diff_to_dict_complete(self) -> None:
        """T-36: all sub-sections present (identity, scope, overall_quality, 4 delta lists, failure_breakdown, warnings)."""
        diff = _make_version_diff(
            metric_deltas=[_make_metric_delta()],
            case_deltas=[_make_case_delta()],
            category_deltas=[_make_category_delta()],
            difficulty_deltas=[_make_difficulty_delta()],
            failure_breakdown_delta=_make_failure_breakdown_delta(),
            compatibility_warnings=["soft warning"],
        )
        result = _version_diff_to_dict(diff)

        assert set(result.keys()) == {
            "identity", "scope", "overall_quality",
            "metric_deltas", "case_deltas", "category_deltas",
            "difficulty_deltas", "failure_breakdown_delta",
            "compatibility_warnings",
        }
        assert result["identity"]["benchmark_name"] == "test_bench"
        assert result["identity"]["comparison_mode"] == "same_version"
        assert result["scope"]["common_case_ids"] == ["C1", "C2"]
        assert len(result["metric_deltas"]) == 1
        assert len(result["case_deltas"]) == 1
        assert len(result["category_deltas"]) == 1
        assert len(result["difficulty_deltas"]) == 1
        assert result["failure_breakdown_delta"]["quality_below_threshold_a"] == 5
        assert result["compatibility_warnings"] == ["soft warning"]

    def test_T37_version_diff_to_dict_handles_null_version_diff(self) -> None:
        """T-37: None → None returned (via _report_to_dict)."""
        report = RegressionReport(version_diff=None)
        result = _report_to_dict(report)
        assert result["version_diff"] is None

    def test_T38_report_to_dict_top_level_keys_ordered(self) -> None:
        """T-38: keys in correct order (run_id, timestamp, ..., metadata)."""
        report = RegressionReport(run_id="abc123")
        result = _report_to_dict(report)
        keys = list(result.keys())
        expected_order = [
            "run_id", "timestamp", "schema_version",
            "report_a_path", "report_b_path",
            "report_a_run_id", "report_b_run_id",
            "compatibility",
            "version_diff", "findings", "summary",
            "config_snapshot", "metadata",
        ]
        assert keys == expected_order

    def test_T39_report_to_dict_null_version_diff(self) -> None:
        """T-39: version_diff: null when None."""
        report = RegressionReport(version_diff=None)
        result = _report_to_dict(report)
        assert result["version_diff"] is None


# ===========================================================================
# write_report (T-40..T-45)
# ===========================================================================


class TestWriteReport:
    """T-40..T-45 — write_report I/O behavior."""

    def test_T40_write_report_creates_file(self, tmp_path: Path) -> None:
        """T-40: file exists after write."""
        report = generate_report(
            _make_version_diff(),
            [],
            _make_compatibility_result(),
            _make_config(),
        )
        write_report(report, str(tmp_path / "out"))

        files = list((tmp_path / "out").glob("regression_report_*.json"))
        assert len(files) == 1

    def test_T41_write_report_returns_path(self, tmp_path: Path) -> None:
        """T-41: returns absolute path string."""
        report = generate_report(
            _make_version_diff(),
            [],
            _make_compatibility_result(),
            _make_config(),
        )
        result = write_report(report, str(tmp_path / "out"))

        assert isinstance(result, str)
        assert Path(result).is_absolute()
        assert Path(result).exists()

    def test_T42_write_report_creates_output_dir(self, tmp_path: Path) -> None:
        """T-42: output_dir created if missing."""
        out_dir = tmp_path / "deeply" / "nested" / "out"
        assert not out_dir.exists()

        report = generate_report(
            _make_version_diff(),
            [],
            _make_compatibility_result(),
            _make_config(),
        )
        write_report(report, str(out_dir))

        assert out_dir.exists()
        assert out_dir.is_dir()

    def test_T43_write_report_valid_json(self, tmp_path: Path) -> None:
        """T-43: output is valid JSON."""
        report = generate_report(
            _make_version_diff(),
            [],
            _make_compatibility_result(),
            _make_config(),
        )
        path = write_report(report, str(tmp_path / "out"))

        data = json.loads(Path(path).read_text(encoding="utf-8"))
        assert isinstance(data, dict)
        assert data["run_id"] == report.run_id
        assert data["schema_version"] == "1.0"

    def test_T44_write_report_correct_filename(self, tmp_path: Path) -> None:
        """T-44: filename = f'regression_report_{run_id}.json'."""
        report = generate_report(
            _make_version_diff(),
            [],
            _make_compatibility_result(),
            _make_config(),
        )
        path = write_report(report, str(tmp_path / "out"))

        expected_name = f"regression_report_{report.run_id}.json"
        assert Path(path).name == expected_name

    def test_T45_write_report_handles_existing_dir(self, tmp_path: Path) -> None:
        """T-45: output_dir exists → no error, file written."""
        out_dir = tmp_path / "existing"
        out_dir.mkdir()

        report = generate_report(
            _make_version_diff(),
            [],
            _make_compatibility_result(),
            _make_config(),
        )
        path = write_report(report, str(out_dir))

        assert Path(path).exists()


# ===========================================================================
# generate_report — Normal Path (T-46..T-52)
# ===========================================================================


class TestGenerateReportNormalPath:
    """T-46..T-52 — generate_report normal-path behavior."""

    def test_T46_generate_report_all_fields_populated(self) -> None:
        """T-46: every RegressionReport field is populated."""
        diff = _make_version_diff()
        findings = [_make_finding()]
        compatibility = _make_compatibility_result()
        config = _make_config()
        report = generate_report(diff, findings, compatibility, config, run_metadata={"k": "v"})

        assert report.run_id != ""
        assert report.timestamp != ""
        assert report.schema_version == "1.0"
        assert report.report_a_path == config.report_a_path
        assert report.report_b_path == config.report_b_path
        assert report.report_a_run_id == "run-a"
        assert report.report_b_run_id == "run-b"
        assert report.compatibility_status == "comparable"
        assert report.compatibility_warnings == []
        assert report.version_diff is diff
        assert report.findings == findings
        assert isinstance(report.summary, RegressionSummary)
        assert report.config_snapshot != {}
        assert report.metadata == {"k": "v"}

    def test_T47_generate_report_run_id_unique(self) -> None:
        """T-47: two calls → different run_ids."""
        diff = _make_version_diff()
        compatibility = _make_compatibility_result()
        config = _make_config()

        r1 = generate_report(diff, [], compatibility, config)
        r2 = generate_report(diff, [], compatibility, config)

        assert r1.run_id != r2.run_id
        assert len(r1.run_id) == 8
        assert len(r2.run_id) == 8

    def test_T48_generate_report_timestamp_iso8601(self) -> None:
        """T-48: timestamp is valid ISO-8601."""
        report = generate_report(
            _make_version_diff(),
            [],
            _make_compatibility_result(),
            _make_config(),
        )

        # datetime.fromisoformat parses ISO-8601 (Python 3.11+ accepts offsets).
        parsed = datetime.fromisoformat(report.timestamp)
        assert parsed is not None

    def test_T49_generate_report_schema_version(self) -> None:
        """T-49: schema_version = '1.0'."""
        report = generate_report(
            _make_version_diff(),
            [],
            _make_compatibility_result(),
            _make_config(),
        )
        assert report.schema_version == "1.0"

    def test_T50_generate_report_identity_from_diff(self) -> None:
        """T-50: report_a_run_id, report_b_run_id from diff."""
        diff = _make_version_diff(
            report_a_run_id="baseline-001",
            report_b_run_id="current-002",
        )
        report = generate_report(diff, [], _make_compatibility_result(), _make_config())

        assert report.report_a_run_id == "baseline-001"
        assert report.report_b_run_id == "current-002"

    def test_T51_generate_report_compatibility_warnings_extracted(self) -> None:
        """T-51: non-HARD_FAILURE messages in compatibility_warnings."""
        issues = [
            CompatibilityIssue(
                field="case_count",
                severity=CompatibilitySeverity.SOFT_WARNING,
                message="soft warning message",
            ),
            CompatibilityIssue(
                field="benchmark_name",
                severity=CompatibilitySeverity.HARD_WARNING,
                message="hard warning message",
            ),
            CompatibilityIssue(
                field="schema_version",
                severity=CompatibilitySeverity.HARD_FAILURE,
                message="should be filtered out",
            ),
        ]
        compatibility = _make_compatibility_result(
            status=CompatibilityStatus.COMPARABLE_WITH_WARNINGS,
            issues=issues,
        )
        report = generate_report(
            _make_version_diff(),
            [],
            compatibility,
            _make_config(),
        )

        assert "soft warning message" in report.compatibility_warnings
        assert "hard warning message" in report.compatibility_warnings
        assert "should be filtered out" not in report.compatibility_warnings

    def test_T52_generate_report_config_snapshot_present(self) -> None:
        """T-52: config_snapshot contains threshold fields."""
        config = _make_config(per_metric_thresholds={"warmth": 0.10})
        report = generate_report(
            _make_version_diff(),
            [],
            _make_compatibility_result(),
            config,
        )

        assert "quality_regression_threshold" in report.config_snapshot
        assert "quality_critical_threshold" in report.config_snapshot
        assert "pass_rate_warning_threshold" in report.config_snapshot
        assert "pass_rate_critical_threshold" in report.config_snapshot
        assert report.config_snapshot["per_metric_thresholds"] == {"warmth": 0.10}
        assert "report_a_path" not in report.config_snapshot


# ===========================================================================
# generate_report — REJECTED Path (T-53..T-57)
# ===========================================================================


class TestGenerateReportRejectedPath:
    """T-53..T-57 — generate_report REJECTED-path behavior."""

    def test_T53_generate_report_rejected_null_version_diff(self) -> None:
        """T-53: version_diff is None."""
        diff = _make_version_diff()
        compatibility = _make_compatibility_result(status=CompatibilityStatus.REJECTED)
        report = generate_report(diff, [], compatibility, _make_config())

        assert report.version_diff is None

    def test_T54_generate_report_rejected_empty_findings(self) -> None:
        """T-54: findings is empty list."""
        diff = _make_version_diff()
        compatibility = _make_compatibility_result(status=CompatibilityStatus.REJECTED)

        # Even if findings are passed in, the REJECTED path ignores them.
        findings = [_make_finding()]
        report = generate_report(diff, findings, compatibility, _make_config())

        assert report.findings == []

    def test_T55_generate_report_rejected_verdict(self) -> None:
        """T-55: summary.overall_verdict = 'rejected'."""
        diff = _make_version_diff()
        compatibility = _make_compatibility_result(status=CompatibilityStatus.REJECTED)
        report = generate_report(diff, [], compatibility, _make_config())

        assert report.summary.overall_verdict == "rejected"

    def test_T56_generate_report_rejected_confidence_low(self) -> None:
        """T-56: summary.verdict_confidence = 'low'."""
        diff = _make_version_diff()
        compatibility = _make_compatibility_result(status=CompatibilityStatus.REJECTED)
        report = generate_report(diff, [], compatibility, _make_config())

        assert report.summary.verdict_confidence == "low"

    def test_T57_generate_report_rejected_warnings_preserved(self) -> None:
        """T-57: compatibility_warnings still present."""
        issues = [
            CompatibilityIssue(
                field="schema_version",
                severity=CompatibilitySeverity.HARD_FAILURE,
                message="schema mismatch: rejected",
            ),
            CompatibilityIssue(
                field="case_count",
                severity=CompatibilitySeverity.SOFT_WARNING,
                message="soft warning preserved",
            ),
        ]
        compatibility = _make_compatibility_result(
            status=CompatibilityStatus.REJECTED,
            issues=issues,
        )
        report = generate_report(
            _make_version_diff(),
            [],
            compatibility,
            _make_config(),
        )

        # HARD_FAILURE message is filtered (it's the rejection reason,
        # surfaced via compatibility_status), but SOFT_WARNING survives.
        assert "soft warning preserved" in report.compatibility_warnings
        assert "schema mismatch: rejected" not in report.compatibility_warnings


# ===========================================================================
# Integration / Smoke (T-58..T-65)
# ===========================================================================


class TestIntegrationSmoke:
    """T-58..T-65 — integration and smoke tests."""

    def test_T58_full_generate_and_write_round_trip(self, tmp_path: Path) -> None:
        """T-58: generate_report → write_report → file is valid JSON → can be read back."""
        diff = _make_version_diff(
            metric_deltas=[_make_metric_delta()],
            case_deltas=[_make_case_delta()],
        )
        findings = [_make_finding()]
        compatibility = _make_compatibility_result()
        report = generate_report(diff, findings, compatibility, _make_config())

        path = write_report(report, str(tmp_path / "out"))
        data = json.loads(Path(path).read_text(encoding="utf-8"))

        assert data["run_id"] == report.run_id
        assert data["summary"]["overall_verdict"] == report.summary.overall_verdict
        assert len(data["findings"]) == 1
        assert data["version_diff"]["identity"]["report_a_run_id"] == "run-a"

    def test_T59_empty_diff_minimal_report(self) -> None:
        """T-59: empty diff + no findings → valid report with 'unchanged' verdict."""
        diff = _make_version_diff(
            common_case_ids=[],
            common_quality_metrics=[],
            metric_deltas=[],
            case_deltas=[],
            category_deltas=[],
            difficulty_deltas=[],
        )
        report = generate_report(diff, [], _make_compatibility_result(), _make_config())

        assert report.summary.overall_verdict == "unchanged"
        assert report.summary.total_regressions == 0
        assert report.summary.total_improvements == 0
        assert report.summary.verdict_confidence == "low"

    def test_T60_large_case_deltas_serialized(self, tmp_path: Path) -> None:
        """T-60: 500+ case deltas serialized correctly."""
        case_deltas = [
            _make_case_delta(case_id=f"C{i}") for i in range(500)
        ]
        diff = _make_version_diff(case_deltas=case_deltas)
        report = generate_report(diff, [], _make_compatibility_result(), _make_config())

        path = write_report(report, str(tmp_path / "out"))
        data = json.loads(Path(path).read_text(encoding="utf-8"))

        assert len(data["version_diff"]["case_deltas"]) == 500
        assert data["version_diff"]["case_deltas"][0]["case_id"] == "C0"
        assert data["version_diff"]["case_deltas"][499]["case_id"] == "C499"

    def test_T61_run_metadata_passed_through(self) -> None:
        """T-61: run_metadata dict preserved in report.metadata."""
        metadata = {
            "hostname": "ci-runner-01",
            "git_sha": "abc1234",
            "ci_run_id": "build-42",
        }
        report = generate_report(
            _make_version_diff(),
            [],
            _make_compatibility_result(),
            _make_config(),
            run_metadata=metadata,
        )

        assert report.metadata == metadata

    def test_T62_run_metadata_none_defaults_empty_dict(self) -> None:
        """T-62: run_metadata=None → report.metadata = {}."""
        report = generate_report(
            _make_version_diff(),
            [],
            _make_compatibility_result(),
            _make_config(),
        )

        assert report.metadata == {}

    def test_T63_optional_fields_null_in_json(self, tmp_path: Path) -> None:
        """T-63: benchmark_name=None → null in JSON."""
        diff = _make_version_diff(
            benchmark_name=None,
            benchmark_version_a=None,
            benchmark_version_b=None,
        )
        report = generate_report(diff, [], _make_compatibility_result(), _make_config())
        path = write_report(report, str(tmp_path / "out"))

        data = json.loads(Path(path).read_text(encoding="utf-8"))
        assert data["version_diff"]["identity"]["benchmark_name"] is None
        assert data["version_diff"]["identity"]["benchmark_version_a"] is None
        assert data["version_diff"]["identity"]["benchmark_version_b"] is None

    def test_T64_all_five_delta_types_in_version_diff(self, tmp_path: Path) -> None:
        """T-64: mixed diff with all 5 delta types → all serialized."""
        diff = _make_version_diff(
            metric_deltas=[_make_metric_delta(metric_name="warmth")],
            case_deltas=[_make_case_delta(case_id="C1")],
            category_deltas=[_make_category_delta(category="Everyday")],
            difficulty_deltas=[_make_difficulty_delta(difficulty="Medium")],
            failure_breakdown_delta=_make_failure_breakdown_delta(),
        )
        report = generate_report(diff, [], _make_compatibility_result(), _make_config())
        path = write_report(report, str(tmp_path / "out"))

        data = json.loads(Path(path).read_text(encoding="utf-8"))
        vd = data["version_diff"]
        assert len(vd["metric_deltas"]) == 1
        assert vd["metric_deltas"][0]["metric_name"] == "warmth"
        assert len(vd["case_deltas"]) == 1
        assert vd["case_deltas"][0]["case_id"] == "C1"
        assert len(vd["category_deltas"]) == 1
        assert vd["category_deltas"][0]["category"] == "Everyday"
        assert len(vd["difficulty_deltas"]) == 1
        assert vd["difficulty_deltas"][0]["difficulty"] == "Medium"
        assert vd["failure_breakdown_delta"]["quality_below_threshold_a"] == 5

    def test_T65_schema_version_consistency(self, tmp_path: Path) -> None:
        """T-65: schema_version = '1.0' in both report and JSON output."""
        report = generate_report(
            _make_version_diff(),
            [],
            _make_compatibility_result(),
            _make_config(),
        )
        path = write_report(report, str(tmp_path / "out"))

        data = json.loads(Path(path).read_text(encoding="utf-8"))
        assert report.schema_version == "1.0"
        assert data["schema_version"] == "1.0"
