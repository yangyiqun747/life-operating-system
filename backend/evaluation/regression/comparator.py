"""
Pairwise comparison of two ``RunReport`` objects.

Implements ``compare_runs`` — a stateless function that produces a
``VersionDiff`` capturing identity, scope, overall-quality, per-metric,
per-case, per-category, per-difficulty, and failure-breakdown deltas
between a baseline (A) and current (B) run.

Design (from DM-3_DESIGN.md, approved by Design Authority):

    compare_runs(report_a, report_b, comp_result=None, *,
                 delta_tolerance=0.01,
                 include_cases=True,
                 max_case_deltas=None) -> VersionDiff

The comparator consumes ``CompatibilityResult`` (a plain data object)
when one is supplied by the caller. It does NOT import
``CompatibilityValidator`` — validation is the caller's responsibility.
When ``comp_result`` is provided and its status is ``REJECTED``, the
comparator short-circuits to a minimal ``VersionDiff`` (identity +
scope populated; all delta lists empty).

Dependencies (Phase 3.3 §11 — Architecture Boundary):
    - ``regression.models``  — delta + compatibility data models (leaf)
    - ``runner.models``      — ``RunReport`` and aggregate structures

Forbidden dependencies:
    - ``benchmark.*`` / ``metrics.*`` / ``calibration.*``
    - ``regression.config`` / ``regression.compatibility``
    - ``runner.pipeline`` / ``executor`` / ``loader``
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Set, Tuple

from evaluation.regression.models import (
    CaseDelta,
    CategoryDelta,
    ComparisonMode,
    CompatibilityResult,
    CompatibilitySeverity,
    CompatibilityStatus,
    DeltaDirection,
    DifficultyDelta,
    FailureBreakdownDelta,
    MetricDelta,
    VersionDiff,
)
from evaluation.runner.models import (
    CategoryBreakdown,
    DifficultyBreakdown,
    EvaluationResult,
    FailureBreakdown,
    MetricAggregate,
    RunReport,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def compare_runs(
    baseline_report: RunReport,
    current_report: RunReport,
    compatibility_result: Optional[CompatibilityResult] = None,
    *,
    delta_tolerance: float = 0.01,
    include_cases: bool = True,
    max_case_deltas: Optional[int] = None,
) -> VersionDiff:
    """Compare two RunReports and produce a VersionDiff.

    Args:
        baseline_report: The baseline (A) RunReport.
        current_report: The current (B) RunReport.
        compatibility_result: Pre-computed compatibility validation result.
            If None, comparison proceeds assuming reports are comparable.
            If provided and status is REJECTED, returns a minimal VersionDiff
            (identity fields populated, all deltas empty).
        delta_tolerance: Minimum absolute delta to classify a change as
            IMPROVED or REGRESSED (rather than UNCHANGED).
        include_cases: When False, case_deltas is an empty list.
        max_case_deltas: Cap on the number of per-case deltas returned.
            None means no cap. When the cap is hit, the list is truncated
            (notable cases first).

    Returns:
        VersionDiff with all sections populated.
    """
    report_a = baseline_report
    report_b = current_report
    comp_result = compatibility_result

    identity = _build_identity_section(report_a, report_b, comp_result)
    scope = _build_scope_section(report_a, report_b, comp_result)

    # Short-circuit: REJECTED compatibility
    if comp_result is not None and comp_result.status == CompatibilityStatus.REJECTED:
        return VersionDiff(
            **identity,
            **scope,
            # Overall quality zeroed
            quality_combined_mean_a=0.0,
            quality_combined_mean_b=0.0,
            quality_combined_mean_delta=0.0,
            quality_combined_stddev_a=0.0,
            quality_combined_stddev_b=0.0,
            overall_pass_rate_a=0.0,
            overall_pass_rate_b=0.0,
            overall_pass_rate_delta=0.0,
            # All delta lists empty
            metric_deltas=[],
            case_deltas=[],
            category_deltas=[],
            difficulty_deltas=[],
            failure_breakdown_delta=FailureBreakdownDelta(),
            compatibility_warnings=_extract_warnings(comp_result),
        )

    overall = _build_overall_quality_section(report_a, report_b)
    metric_deltas = _build_metric_deltas(
        report_a,
        report_b,
        scope["common_quality_metrics"],
        scope["common_diagnostic_metrics"],
        delta_tolerance,
    )
    case_deltas = _build_case_deltas(
        report_a,
        report_b,
        set(scope["common_case_ids"]),
        set(scope["cases_only_in_a"]),
        set(scope["cases_only_in_b"]),
        scope["common_quality_metrics"],
        scope["common_diagnostic_metrics"],
        delta_tolerance,
        include_cases,
        max_case_deltas,
    )
    category_deltas = _build_category_deltas(report_a, report_b, delta_tolerance)
    difficulty_deltas = _build_difficulty_deltas(report_a, report_b, delta_tolerance)
    failure_delta = _build_failure_breakdown_delta(report_a, report_b)
    warnings = _extract_warnings(comp_result)

    return VersionDiff(
        **identity,
        **scope,
        **overall,
        metric_deltas=metric_deltas,
        case_deltas=case_deltas,
        category_deltas=category_deltas,
        difficulty_deltas=difficulty_deltas,
        failure_breakdown_delta=failure_delta,
        compatibility_warnings=warnings,
    )


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _build_identity_section(
    report_a: RunReport,
    report_b: RunReport,
    comp_result: Optional[CompatibilityResult],
) -> Dict[str, Any]:
    """Build the 9 identity fields for VersionDiff."""
    if comp_result is not None:
        comparison_mode = comp_result.comparison_mode
    else:
        comparison_mode = _infer_comparison_mode(report_a, report_b)

    benchmark_name = report_a.benchmark_name
    if benchmark_name is None:
        benchmark_name = report_b.benchmark_name

    return {
        "report_a_run_id": report_a.run_id,
        "report_b_run_id": report_b.run_id,
        "report_a_timestamp": report_a.timestamp,
        "report_b_timestamp": report_b.timestamp,
        "benchmark_name": benchmark_name,
        "benchmark_version_a": report_a.benchmark_version,
        "benchmark_version_b": report_b.benchmark_version,
        "comparison_mode": comparison_mode,
    }


def _infer_comparison_mode(
    report_a: RunReport,
    report_b: RunReport,
) -> ComparisonMode:
    """Infer comparison mode when no CompatibilityResult is provided.

    - Both ``benchmark_name`` None → ``UNVERSIONED``
    - Same name + same version → ``SAME_VERSION``
    - Same name + different version → ``CROSS_VERSION``
    - Otherwise → ``UNVERSIONED``
    """
    a_name = report_a.benchmark_name
    b_name = report_b.benchmark_name
    if a_name is None and b_name is None:
        return ComparisonMode.UNVERSIONED
    if a_name is not None and b_name is not None and a_name == b_name:
        if report_a.benchmark_version == report_b.benchmark_version:
            return ComparisonMode.SAME_VERSION
        return ComparisonMode.CROSS_VERSION
    return ComparisonMode.UNVERSIONED


def _build_scope_section(
    report_a: RunReport,
    report_b: RunReport,
    comp_result: Optional[CompatibilityResult],
) -> Dict[str, Any]:
    """Build the 6 scope fields for VersionDiff."""
    a_case_ids: Set[str] = {r.case_id for r in report_a.results}
    b_case_ids: Set[str] = {r.case_id for r in report_b.results}

    if comp_result is not None:
        common_case_ids: List[str] = list(comp_result.common_case_ids)
        common_set: Set[str] = set(common_case_ids)
    else:
        common_set = a_case_ids & b_case_ids
        common_case_ids = sorted(common_set)

    cases_only_in_a = sorted(a_case_ids - common_set)
    cases_only_in_b = sorted(b_case_ids - common_set)

    if comp_result is not None:
        common_quality = list(comp_result.common_quality_metrics)
        common_diagnostic = list(comp_result.common_diagnostic_metrics)
        excluded = (
            list(comp_result.excluded_quality_metrics)
            + list(comp_result.excluded_diagnostic_metrics)
        )
    else:
        a_quality = set(report_a.quality_aggregates.keys())
        b_quality = set(report_b.quality_aggregates.keys())
        a_diag = set(report_a.diagnostic_aggregates.keys())
        b_diag = set(report_b.diagnostic_aggregates.keys())
        common_quality_set = a_quality & b_quality
        common_diagnostic_set = a_diag & b_diag
        common_quality = sorted(common_quality_set)
        common_diagnostic = sorted(common_diagnostic_set)
        excluded = sorted(
            (a_quality ^ b_quality) | (a_diag ^ b_diag)
        )

    return {
        "common_case_ids": common_case_ids,
        "cases_only_in_a": cases_only_in_a,
        "cases_only_in_b": cases_only_in_b,
        "common_quality_metrics": common_quality,
        "common_diagnostic_metrics": common_diagnostic,
        "excluded_metrics": excluded,
    }


def _build_overall_quality_section(
    report_a: RunReport,
    report_b: RunReport,
) -> Dict[str, Any]:
    """Build the overall quality delta fields."""
    mean_a = report_a.quality_combined_mean
    mean_b = report_b.quality_combined_mean
    pass_rate_a = report_a.overall_pass_rate
    pass_rate_b = report_b.overall_pass_rate
    return {
        "quality_combined_mean_a": mean_a,
        "quality_combined_mean_b": mean_b,
        "quality_combined_mean_delta": mean_b - mean_a,
        "quality_combined_stddev_a": report_a.quality_combined_stddev,
        "quality_combined_stddev_b": report_b.quality_combined_stddev,
        "overall_pass_rate_a": pass_rate_a,
        "overall_pass_rate_b": pass_rate_b,
        "overall_pass_rate_delta": pass_rate_b - pass_rate_a,
    }


def _build_metric_deltas(
    report_a: RunReport,
    report_b: RunReport,
    common_quality_metrics: List[str],
    common_diagnostic_metrics: List[str],
    delta_tolerance: float,
) -> List[MetricDelta]:
    """Build MetricDelta for each common metric in both aggregate dicts."""
    deltas: List[MetricDelta] = []

    for name in common_quality_metrics:
        agg_a = report_a.quality_aggregates.get(name)
        agg_b = report_b.quality_aggregates.get(name)
        if agg_a is None or agg_b is None:
            # Should not happen for "common" metrics, but guard anyway.
            continue
        deltas.append(_metric_delta_from_aggregates(
            name, "quality", agg_a, agg_b, delta_tolerance
        ))

    for name in common_diagnostic_metrics:
        agg_a = report_a.diagnostic_aggregates.get(name)
        agg_b = report_b.diagnostic_aggregates.get(name)
        if agg_a is None or agg_b is None:
            continue
        deltas.append(_metric_delta_from_aggregates(
            name, "diagnostic", agg_a, agg_b, delta_tolerance
        ))

    return deltas


def _metric_delta_from_aggregates(
    metric_name: str,
    category: str,
    agg_a: MetricAggregate,
    agg_b: MetricAggregate,
    delta_tolerance: float,
) -> MetricDelta:
    """Construct a single MetricDelta from two MetricAggregate objects."""
    mean_delta = agg_b.mean - agg_a.mean
    stddev_delta = agg_b.stddev - agg_a.stddev
    pass_rate_delta = agg_b.pass_rate - agg_a.pass_rate
    return MetricDelta(
        metric_name=metric_name,
        category=category,
        mean_a=agg_a.mean,
        mean_b=agg_b.mean,
        mean_delta=mean_delta,
        stddev_a=agg_a.stddev,
        stddev_b=agg_b.stddev,
        stddev_delta=stddev_delta,
        pass_rate_a=agg_a.pass_rate,
        pass_rate_b=agg_b.pass_rate,
        pass_rate_delta=pass_rate_delta,
        cases_scored_a=agg_a.cases_scored,
        cases_scored_b=agg_b.cases_scored,
        direction=_derive_direction(mean_delta, delta_tolerance),
    )


def _build_case_deltas(
    report_a: RunReport,
    report_b: RunReport,
    common_case_ids: Set[str],
    cases_only_in_a: Set[str],
    cases_only_in_b: Set[str],
    common_quality_metrics: List[str],
    common_diagnostic_metrics: List[str],
    delta_tolerance: float,
    include_cases: bool,
    max_case_deltas: Optional[int],
) -> List[CaseDelta]:
    """Build CaseDelta entries for common, only-in-A, and only-in-B cases."""
    if not include_cases:
        return []

    # Index results by case_id (first match wins; duplicate logged at DEBUG).
    results_a = _index_results(report_a.results)
    results_b = _index_results(report_b.results)

    case_deltas: List[CaseDelta] = []

    # (a) Common cases
    for case_id in sorted(common_case_ids):
        result_a = results_a.get(case_id)
        result_b = results_b.get(case_id)
        if result_a is None or result_b is None:
            # Should not happen for common cases; skip defensively.
            continue
        case_deltas.append(_build_common_case_delta(
            case_id,
            result_a,
            result_b,
            common_quality_metrics,
            common_diagnostic_metrics,
            delta_tolerance,
        ))

    # (b) Cases only in A
    for case_id in sorted(cases_only_in_a):
        result_a = results_a.get(case_id)
        if result_a is None:
            continue
        case_deltas.append(_build_only_in_a_case_delta(case_id, result_a))

    # (c) Cases only in B
    for case_id in sorted(cases_only_in_b):
        result_b = results_b.get(case_id)
        if result_b is None:
            continue
        case_deltas.append(_build_only_in_b_case_delta(case_id, result_b))

    # Truncation
    if max_case_deltas is not None and len(case_deltas) > max_case_deltas:
        case_deltas = sorted(
            case_deltas,
            key=lambda cd: (cd.notable, abs(cd.quality_delta or 0.0)),
            reverse=True,
        )[:max_case_deltas]

    return case_deltas


def _index_results(results: List[EvaluationResult]) -> Dict[str, EvaluationResult]:
    """Index EvaluationResult objects by case_id (first match wins).

    Duplicate case_ids are logged at DEBUG level per §10 edge case #20.
    """
    indexed: Dict[str, EvaluationResult] = {}
    for r in results:
        if r.case_id in indexed:
            logger.debug(
                "Duplicate case_id %r encountered in results; using first match.",
                r.case_id,
            )
            continue
        indexed[r.case_id] = r
    return indexed


def _extract_case_metadata(result: EvaluationResult) -> Tuple[str, str]:
    """Return (category, difficulty) from result metadata."""
    meta = result.metadata if isinstance(result.metadata, dict) else {}
    return (
        str(meta.get("category", "")),
        str(meta.get("difficulty", "")),
    )


def _build_common_case_delta(
    case_id: str,
    result_a: EvaluationResult,
    result_b: EvaluationResult,
    common_quality_metrics: List[str],
    common_diagnostic_metrics: List[str],
    delta_tolerance: float,
) -> CaseDelta:
    """Build a CaseDelta for a case present in both reports."""
    category, difficulty = _extract_case_metadata(result_a)

    quality_score_a = result_a.quality_score
    quality_score_b = result_b.quality_score
    if quality_score_a is not None and quality_score_b is not None:
        quality_delta = quality_score_b - quality_score_a
    else:
        quality_delta = None

    diagnostic_ok_a = result_a.diagnostic_ok
    diagnostic_ok_b = result_b.diagnostic_ok
    passed_a = result_a.passed
    passed_b = result_b.passed

    per_metric_deltas = _build_per_metric_deltas(
        result_a,
        result_b,
        common_quality_metrics,
        common_diagnostic_metrics,
    )

    direction, notable = _case_direction_and_notable(
        passed_a, passed_b, quality_delta, delta_tolerance
    )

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
        per_metric_deltas=per_metric_deltas,
        direction=direction,
        notable=notable,
    )


def _build_only_in_a_case_delta(
    case_id: str,
    result_a: EvaluationResult,
) -> CaseDelta:
    """Build a CaseDelta for a case present only in report A."""
    category, difficulty = _extract_case_metadata(result_a)
    return CaseDelta(
        case_id=case_id,
        category=category,
        difficulty=difficulty,
        quality_score_a=result_a.quality_score,
        quality_score_b=None,
        quality_delta=None,
        diagnostic_ok_a=result_a.diagnostic_ok,
        diagnostic_ok_b=None,
        passed_a=result_a.passed,
        passed_b=None,
        per_metric_deltas={},
        direction=DeltaDirection.NOT_COMPARABLE,
        notable=True,
    )


def _build_only_in_b_case_delta(
    case_id: str,
    result_b: EvaluationResult,
) -> CaseDelta:
    """Build a CaseDelta for a case present only in report B."""
    category, difficulty = _extract_case_metadata(result_b)
    return CaseDelta(
        case_id=case_id,
        category=category,
        difficulty=difficulty,
        quality_score_a=None,
        quality_score_b=result_b.quality_score,
        quality_delta=None,
        diagnostic_ok_a=None,
        diagnostic_ok_b=result_b.diagnostic_ok,
        passed_a=None,
        passed_b=result_b.passed,
        per_metric_deltas={},
        direction=DeltaDirection.NOT_COMPARABLE,
        notable=True,
    )


def _build_per_metric_deltas(
    result_a: EvaluationResult,
    result_b: EvaluationResult,
    common_quality_metrics: List[str],
    common_diagnostic_metrics: List[str],
) -> Dict[str, float]:
    """Build per-metric score deltas for one common case.

    Quality metrics are looked up in ``quality_scores``; diagnostic
    metrics in ``diagnostic_scores``. Metrics missing on either side
    are omitted.
    """
    per_metric: Dict[str, float] = {}
    for name in common_quality_metrics:
        ms_a = result_a.quality_scores.get(name)
        ms_b = result_b.quality_scores.get(name)
        if ms_a is None or ms_b is None:
            continue
        per_metric[name] = ms_b.score - ms_a.score
    for name in common_diagnostic_metrics:
        ms_a = result_a.diagnostic_scores.get(name)
        ms_b = result_b.diagnostic_scores.get(name)
        if ms_a is None or ms_b is None:
            continue
        per_metric[name] = ms_b.score - ms_a.score
    return per_metric


def _case_direction_and_notable(
    passed_a: Optional[bool],
    passed_b: Optional[bool],
    quality_delta: Optional[float],
    delta_tolerance: float,
) -> Tuple[DeltaDirection, bool]:
    """Classify a case delta direction and notability.

    Priority: pass-status change > quality delta magnitude > unchanged.
    See DM-3_DESIGN.md §6.1 for the full transition matrix.
    """
    # 1. Pass-status change dominates
    if passed_a is True and passed_b is False:
        return (DeltaDirection.REGRESSED, True)
    if passed_a is False and passed_b is True:
        return (DeltaDirection.IMPROVED, True)
    if passed_a is None and passed_b is not None:
        return (
            DeltaDirection.IMPROVED if passed_b else DeltaDirection.REGRESSED,
            True,
        )
    if passed_a is not None and passed_b is None:
        return (
            DeltaDirection.REGRESSED if passed_a else DeltaDirection.IMPROVED,
            True,
        )

    # 2. Same pass status (both True, both False, or both None) —
    #    quality delta decides.
    if quality_delta is not None and abs(quality_delta) >= delta_tolerance:
        direction = (
            DeltaDirection.IMPROVED
            if quality_delta > 0
            else DeltaDirection.REGRESSED
        )
        return (direction, True)

    # 3. Fallthrough
    return (DeltaDirection.UNCHANGED, False)


def _build_category_deltas(
    report_a: RunReport,
    report_b: RunReport,
    delta_tolerance: float,
) -> List[CategoryDelta]:
    """Build CategoryDelta entries from report.by_category lists."""
    cats_a: Dict[str, CategoryBreakdown] = {
        cb.category: cb for cb in report_a.by_category
    }
    cats_b: Dict[str, CategoryBreakdown] = {
        cb.category: cb for cb in report_b.by_category
    }
    all_cats = sorted(set(cats_a) | set(cats_b))

    deltas: List[CategoryDelta] = []
    for cat in all_cats:
        cb_a = cats_a.get(cat)
        cb_b = cats_b.get(cat)

        count_a = cb_a.count if cb_a else 0
        count_b = cb_b.count if cb_b else 0
        pass_rate_a = cb_a.pass_rate if cb_a else 0.0
        pass_rate_b = cb_b.pass_rate if cb_b else 0.0
        quality_mean_a = cb_a.quality_mean if cb_a else 0.0
        quality_mean_b = cb_b.quality_mean if cb_b else 0.0
        diag_a = cb_a.diagnostic_pass_rate if cb_a else 0.0
        diag_b = cb_b.diagnostic_pass_rate if cb_b else 0.0

        quality_mean_delta = quality_mean_b - quality_mean_a

        if cb_a is None or cb_b is None:
            direction = DeltaDirection.NOT_COMPARABLE
            common_count = 0
        else:
            direction = _derive_direction(quality_mean_delta, delta_tolerance)
            common_count = min(count_a, count_b)

        deltas.append(CategoryDelta(
            category=cat,
            count_a=count_a,
            count_b=count_b,
            common_count=common_count,
            pass_rate_a=pass_rate_a,
            pass_rate_b=pass_rate_b,
            pass_rate_delta=pass_rate_b - pass_rate_a,
            quality_mean_a=quality_mean_a,
            quality_mean_b=quality_mean_b,
            quality_mean_delta=quality_mean_delta,
            diagnostic_pass_rate_a=diag_a,
            diagnostic_pass_rate_b=diag_b,
            diagnostic_pass_rate_delta=diag_b - diag_a,
            direction=direction,
        ))

    return deltas


def _build_difficulty_deltas(
    report_a: RunReport,
    report_b: RunReport,
    delta_tolerance: float,
) -> List[DifficultyDelta]:
    """Build DifficultyDelta entries from report.by_difficulty lists."""
    diffs_a: Dict[str, DifficultyBreakdown] = {
        db.difficulty: db for db in report_a.by_difficulty
    }
    diffs_b: Dict[str, DifficultyBreakdown] = {
        db.difficulty: db for db in report_b.by_difficulty
    }
    all_diffs = sorted(set(diffs_a) | set(diffs_b))

    deltas: List[DifficultyDelta] = []
    for difficulty in all_diffs:
        db_a = diffs_a.get(difficulty)
        db_b = diffs_b.get(difficulty)

        count_a = db_a.count if db_a else 0
        count_b = db_b.count if db_b else 0
        pass_rate_a = db_a.pass_rate if db_a else 0.0
        pass_rate_b = db_b.pass_rate if db_b else 0.0
        quality_mean_a = db_a.quality_mean if db_a else 0.0
        quality_mean_b = db_b.quality_mean if db_b else 0.0

        quality_mean_delta = quality_mean_b - quality_mean_a

        if db_a is None or db_b is None:
            direction = DeltaDirection.NOT_COMPARABLE
            common_count = 0
        else:
            direction = _derive_direction(quality_mean_delta, delta_tolerance)
            common_count = min(count_a, count_b)

        deltas.append(DifficultyDelta(
            difficulty=difficulty,
            count_a=count_a,
            count_b=count_b,
            common_count=common_count,
            pass_rate_a=pass_rate_a,
            pass_rate_b=pass_rate_b,
            pass_rate_delta=pass_rate_b - pass_rate_a,
            quality_mean_a=quality_mean_a,
            quality_mean_b=quality_mean_b,
            quality_mean_delta=quality_mean_delta,
            direction=direction,
        ))

    return deltas


def _build_failure_breakdown_delta(
    report_a: RunReport,
    report_b: RunReport,
) -> FailureBreakdownDelta:
    """Build FailureBreakdownDelta from two FailureBreakdown objects."""
    fb_a = report_a.failure_breakdown
    fb_b = report_b.failure_breakdown

    # Union of metric names from both metric_failures dicts.
    metric_names = set(fb_a.metric_failures) | set(fb_b.metric_failures)
    metric_failures_delta: Dict[str, int] = {
        name: fb_b.metric_failures.get(name, 0) - fb_a.metric_failures.get(name, 0)
        for name in sorted(metric_names)
    }

    return FailureBreakdownDelta(
        quality_below_threshold_a=fb_a.quality_below_threshold,
        quality_below_threshold_b=fb_b.quality_below_threshold,
        quality_below_threshold_delta=(
            fb_b.quality_below_threshold - fb_a.quality_below_threshold
        ),
        metric_failures_delta=metric_failures_delta,
        diagnostic_misaligned_a=fb_a.diagnostic_misaligned,
        diagnostic_misaligned_b=fb_b.diagnostic_misaligned,
        diagnostic_misaligned_delta=(
            fb_b.diagnostic_misaligned - fb_a.diagnostic_misaligned
        ),
        api_error_a=fb_a.api_error,
        api_error_b=fb_b.api_error,
        api_error_delta=fb_b.api_error - fb_a.api_error,
    )


def _derive_direction(
    delta: Optional[float],
    tolerance: float,
) -> DeltaDirection:
    """Classify a delta as IMPROVED, REGRESSED, or UNCHANGED.

    - None delta → UNCHANGED.
    - |delta| < tolerance → UNCHANGED.
    - delta > 0 → IMPROVED.
    - delta < 0 → REGRESSED.
    """
    if delta is None:
        return DeltaDirection.UNCHANGED
    if abs(delta) < tolerance:
        return DeltaDirection.UNCHANGED
    if delta > 0:
        return DeltaDirection.IMPROVED
    return DeltaDirection.REGRESSED


def _compute_relative_delta(
    baseline: float,
    current: float,
) -> Optional[float]:
    """Compute (current - baseline) / |baseline|.

    Returns None when baseline is 0.0 (division by zero).

    Note: defined for potential future use (e.g. reporting relative
    change percentages). The current delta models use absolute deltas
    exclusively. Included to ensure the division-by-zero edge case is
    handled consistently.
    """
    if baseline == 0.0:
        return None
    return (current - baseline) / abs(baseline)


def _extract_warnings(
    comp_result: Optional[CompatibilityResult],
) -> List[str]:
    """Extract non-HARD_FAILURE issue messages from compatibility result.

    Returns empty list if comp_result is None.
    """
    if comp_result is None:
        return []
    return [
        issue.message
        for issue in comp_result.issues
        if issue.severity != CompatibilitySeverity.HARD_FAILURE
    ]
