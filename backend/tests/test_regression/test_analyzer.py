"""Tests for DM-4 Analyzer (``evaluation.regression.analyzer``).

Covers DM-4_DESIGN.md §12 test plan, T-01 through T-65.
Organized into 9 groups:
    - Metric Findings (T-01..T-10)
    - Pass Rate Findings (T-11..T-16)
    - Case Findings — Pass Status (T-17..T-25)
    - Case Findings — Asymmetric (T-26..T-28)
    - Case Findings — Truncation (T-29..T-31)
    - Category Findings (T-32..T-37)
    - Difficulty Findings (T-38..T-47)
    - Failure Breakdown Findings (T-48..T-53)
    - Integration / Sorting (T-54..T-58)
    - Edge Cases (T-59..T-65)
"""

from __future__ import annotations

import pytest

from evaluation.regression.analyzer import (
    _make_finding,
    _severity_rank,
    _category_rank,
    analyze_diff,
)
from evaluation.regression.config import RegressionConfig
from evaluation.regression.models import (
    CaseDelta,
    CategoryDelta,
    DeltaDirection,
    DifficultyDelta,
    FailureBreakdownDelta,
    FindingSeverity,
    MetricDelta,
    VersionDiff,
)


# ---------------------------------------------------------------------------
# Test fixtures / helpers (§12.1)
# ---------------------------------------------------------------------------


def _make_config(
    *,
    quality_regression_threshold: float = 0.08,
    quality_critical_threshold: float = 0.15,
    pass_rate_warning_threshold: float = 0.10,
    pass_rate_critical_threshold: float = 0.20,
    per_metric_thresholds: dict | None = None,
    max_case_findings: int = 50,
    delta_tolerance: float = 0.01,
) -> RegressionConfig:
    return RegressionConfig(
        quality_regression_threshold=quality_regression_threshold,
        quality_critical_threshold=quality_critical_threshold,
        pass_rate_warning_threshold=pass_rate_warning_threshold,
        pass_rate_critical_threshold=pass_rate_critical_threshold,
        per_metric_thresholds=per_metric_thresholds or {},
        max_case_findings=max_case_findings,
        delta_tolerance=delta_tolerance,
    )


def _make_metric_delta(
    *,
    metric_name: str = "warmth",
    category: str = "quality",
    mean_a: float = 0.70,
    mean_b: float = 0.60,
    mean_delta: float = -0.10,
    pass_rate_a: float = 0.80,
    pass_rate_b: float = 0.70,
    pass_rate_delta: float = -0.10,
    direction: DeltaDirection = DeltaDirection.REGRESSED,
) -> MetricDelta:
    return MetricDelta(
        metric_name=metric_name,
        category=category,
        mean_a=mean_a,
        mean_b=mean_b,
        mean_delta=mean_delta,
        pass_rate_a=pass_rate_a,
        pass_rate_b=pass_rate_b,
        pass_rate_delta=pass_rate_delta,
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
    passed_a: bool | None = True,
    passed_b: bool | None = False,
    direction: DeltaDirection = DeltaDirection.REGRESSED,
    notable: bool = True,
    per_metric_deltas: dict | None = None,
) -> CaseDelta:
    return CaseDelta(
        case_id=case_id,
        category=category,
        difficulty=difficulty,
        quality_score_a=quality_score_a,
        quality_score_b=quality_score_b,
        quality_delta=quality_delta,
        passed_a=passed_a,
        passed_b=passed_b,
        direction=direction,
        notable=notable,
        per_metric_deltas=per_metric_deltas or {},
    )


def _make_category_delta(
    *,
    category: str = "Everyday",
    count_a: int = 10,
    count_b: int = 10,
    common_count: int = 10,
    quality_mean_a: float = 0.80,
    quality_mean_b: float = 0.70,
    quality_mean_delta: float = -0.10,
    pass_rate_a: float = 0.85,
    pass_rate_b: float = 0.75,
    pass_rate_delta: float = -0.10,
    direction: DeltaDirection = DeltaDirection.REGRESSED,
) -> CategoryDelta:
    return CategoryDelta(
        category=category,
        count_a=count_a,
        count_b=count_b,
        common_count=common_count,
        quality_mean_a=quality_mean_a,
        quality_mean_b=quality_mean_b,
        quality_mean_delta=quality_mean_delta,
        pass_rate_a=pass_rate_a,
        pass_rate_b=pass_rate_b,
        pass_rate_delta=pass_rate_delta,
        direction=direction,
    )


def _make_difficulty_delta(
    *,
    difficulty: str = "Hard",
    count_a: int = 5,
    count_b: int = 5,
    common_count: int = 5,
    quality_mean_a: float = 0.70,
    quality_mean_b: float = 0.55,
    quality_mean_delta: float = -0.15,
    pass_rate_a: float = 0.60,
    pass_rate_b: float = 0.40,
    pass_rate_delta: float = -0.20,
    direction: DeltaDirection = DeltaDirection.REGRESSED,
) -> DifficultyDelta:
    return DifficultyDelta(
        difficulty=difficulty,
        count_a=count_a,
        count_b=count_b,
        common_count=common_count,
        quality_mean_a=quality_mean_a,
        quality_mean_b=quality_mean_b,
        quality_mean_delta=quality_mean_delta,
        pass_rate_a=pass_rate_a,
        pass_rate_b=pass_rate_b,
        pass_rate_delta=pass_rate_delta,
        direction=direction,
    )


def _make_failure_breakdown_delta(
    *,
    api_error_a: int = 0,
    api_error_b: int = 0,
    api_error_delta: int = 0,
    diagnostic_misaligned_a: int = 0,
    diagnostic_misaligned_b: int = 0,
    diagnostic_misaligned_delta: int = 0,
    quality_below_threshold_a: int = 0,
    quality_below_threshold_b: int = 0,
    quality_below_threshold_delta: int = 0,
    metric_failures_delta: dict | None = None,
) -> FailureBreakdownDelta:
    return FailureBreakdownDelta(
        api_error_a=api_error_a,
        api_error_b=api_error_b,
        api_error_delta=api_error_delta,
        diagnostic_misaligned_a=diagnostic_misaligned_a,
        diagnostic_misaligned_b=diagnostic_misaligned_b,
        diagnostic_misaligned_delta=diagnostic_misaligned_delta,
        quality_below_threshold_a=quality_below_threshold_a,
        quality_below_threshold_b=quality_below_threshold_b,
        quality_below_threshold_delta=quality_below_threshold_delta,
        metric_failures_delta=metric_failures_delta or {},
    )


def _make_version_diff(
    *,
    overall_pass_rate_a: float = 0.85,
    overall_pass_rate_b: float = 0.75,
    overall_pass_rate_delta: float = -0.10,
    metric_deltas: list[MetricDelta] | None = None,
    case_deltas: list[CaseDelta] | None = None,
    category_deltas: list[CategoryDelta] | None = None,
    difficulty_deltas: list[DifficultyDelta] | None = None,
    failure_breakdown_delta: FailureBreakdownDelta | None = None,
) -> VersionDiff:
    return VersionDiff(
        overall_pass_rate_a=overall_pass_rate_a,
        overall_pass_rate_b=overall_pass_rate_b,
        overall_pass_rate_delta=overall_pass_rate_delta,
        metric_deltas=metric_deltas or [],
        case_deltas=case_deltas or [],
        category_deltas=category_deltas or [],
        difficulty_deltas=difficulty_deltas or [],
        failure_breakdown_delta=failure_breakdown_delta
        or FailureBreakdownDelta(),
    )


# ===========================================================================
# Metric Findings (T-01..T-10)
# ===========================================================================


def test_metric_critical_regression():
    """T-01: REGRESSED + delta >= critical → CRITICAL finding."""
    md = _make_metric_delta(
        mean_a=0.80, mean_b=0.60, mean_delta=-0.20, direction=DeltaDirection.REGRESSED
    )
    diff = _make_version_diff(
        overall_pass_rate_delta=0.0,
        metric_deltas=[md],
    )
    config = _make_config()
    findings = analyze_diff(diff, config)
    metrics = [f for f in findings if f.category == "metric"]
    assert len(metrics) == 1
    assert metrics[0].severity == FindingSeverity.CRITICAL
    assert metrics[0].direction == DeltaDirection.REGRESSED


def test_metric_warning_regression():
    """T-02: REGRESSED + delta >= warning, < critical → WARNING."""
    md = _make_metric_delta(
        mean_a=0.70, mean_b=0.60, mean_delta=-0.10, direction=DeltaDirection.REGRESSED
    )
    diff = _make_version_diff(overall_pass_rate_delta=0.0, metric_deltas=[md])
    findings = analyze_diff(diff, _make_config())
    metrics = [f for f in findings if f.category == "metric"]
    assert len(metrics) == 1
    assert metrics[0].severity == FindingSeverity.WARNING


def test_metric_regression_below_threshold_no_finding():
    """T-03: REGRESSED + small delta → no finding."""
    md = _make_metric_delta(
        mean_a=0.70, mean_b=0.68, mean_delta=-0.02, direction=DeltaDirection.REGRESSED
    )
    diff = _make_version_diff(overall_pass_rate_delta=0.0, metric_deltas=[md])
    findings = analyze_diff(diff, _make_config())
    assert all(f.category != "metric" for f in findings)


def test_metric_improvement_info():
    """T-04: IMPROVED + delta >= warning → INFO."""
    md = _make_metric_delta(
        mean_a=0.60,
        mean_b=0.75,
        mean_delta=0.15,
        pass_rate_a=0.60,
        pass_rate_b=0.80,
        pass_rate_delta=0.20,
        direction=DeltaDirection.IMPROVED,
    )
    diff = _make_version_diff(overall_pass_rate_delta=0.0, metric_deltas=[md])
    findings = analyze_diff(diff, _make_config())
    metrics = [f for f in findings if f.category == "metric"]
    assert len(metrics) == 1
    assert metrics[0].severity == FindingSeverity.INFO
    assert metrics[0].direction == DeltaDirection.IMPROVED


def test_metric_improvement_below_threshold_no_finding():
    """T-05: IMPROVED + small delta → no finding."""
    md = _make_metric_delta(
        mean_a=0.60, mean_b=0.63, mean_delta=0.03, direction=DeltaDirection.IMPROVED
    )
    diff = _make_version_diff(overall_pass_rate_delta=0.0, metric_deltas=[md])
    findings = analyze_diff(diff, _make_config())
    assert all(f.category != "metric" for f in findings)


def test_metric_unchanged_no_finding():
    """T-06: UNCHANGED → no finding."""
    md = _make_metric_delta(
        mean_a=0.70, mean_b=0.70, mean_delta=0.0, direction=DeltaDirection.UNCHANGED
    )
    diff = _make_version_diff(overall_pass_rate_delta=0.0, metric_deltas=[md])
    findings = analyze_diff(diff, _make_config())
    assert all(f.category != "metric" for f in findings)


def test_metric_per_metric_override():
    """T-07: per_metric_thresholds override used."""
    # Override warmth to 0.05 — a 0.06 regression triggers WARNING with
    # override but would not trigger with default 0.08.
    md = _make_metric_delta(
        metric_name="warmth",
        mean_a=0.70,
        mean_b=0.64,
        mean_delta=-0.06,
        direction=DeltaDirection.REGRESSED,
    )
    diff = _make_version_diff(overall_pass_rate_delta=0.0, metric_deltas=[md])
    config = _make_config(per_metric_thresholds={"warmth": 0.05})
    findings = analyze_diff(diff, config)
    metrics = [f for f in findings if f.category == "metric"]
    assert len(metrics) == 1
    assert metrics[0].severity == FindingSeverity.WARNING
    assert metrics[0].evidence["threshold_applied"] == 0.05


def test_metric_diagnostic_category_context():
    """T-08: diagnostic metric finding has contextual description."""
    md = _make_metric_delta(
        metric_name="latency_p99",
        category="diagnostic",
        mean_a=0.90,
        mean_b=0.70,
        mean_delta=-0.20,
        direction=DeltaDirection.REGRESSED,
    )
    diff = _make_version_diff(overall_pass_rate_delta=0.0, metric_deltas=[md])
    findings = analyze_diff(diff, _make_config())
    metrics = [f for f in findings if f.category == "metric"]
    assert len(metrics) == 1
    assert "diagnostic" in metrics[0].description.lower()
    assert metrics[0].evidence["metric_category"] == "diagnostic"


def test_metric_finding_evidence_complete():
    """T-09: evidence dict contains all required fields."""
    md = _make_metric_delta()
    diff = _make_version_diff(overall_pass_rate_delta=0.0, metric_deltas=[md])
    findings = analyze_diff(diff, _make_config())
    metrics = [f for f in findings if f.category == "metric"]
    assert len(metrics) == 1
    ev = metrics[0].evidence
    required = {
        "metric_name",
        "metric_category",
        "mean_a",
        "mean_b",
        "mean_delta",
        "pass_rate_a",
        "pass_rate_b",
        "pass_rate_delta",
        "threshold_applied",
        "critical_threshold",
    }
    assert required.issubset(ev.keys())


def test_metric_finding_title_format():
    """T-10: title format correct (metric name, scores, delta)."""
    md = _make_metric_delta(
        metric_name="warmth",
        mean_a=0.70,
        mean_b=0.60,
        mean_delta=-0.10,
        direction=DeltaDirection.REGRESSED,
    )
    diff = _make_version_diff(overall_pass_rate_delta=0.0, metric_deltas=[md])
    findings = analyze_diff(diff, _make_config())
    metrics = [f for f in findings if f.category == "metric"]
    assert len(metrics) == 1
    title = metrics[0].title
    assert "warmth" in title
    assert "0.70" in title
    assert "0.60" in title
    assert "0.10" in title


# ===========================================================================
# Pass Rate Findings (T-11..T-16)
# ===========================================================================


def test_pass_rate_critical_drop():
    """T-11: drop >= pass_rate_critical → CRITICAL."""
    diff = _make_version_diff(
        overall_pass_rate_a=0.80,
        overall_pass_rate_b=0.55,
        overall_pass_rate_delta=-0.25,
    )
    findings = analyze_diff(diff, _make_config())
    pass_rate_findings = [f for f in findings if f.category == "pass_rate"]
    assert len(pass_rate_findings) == 1
    assert pass_rate_findings[0].severity == FindingSeverity.CRITICAL
    assert pass_rate_findings[0].direction == DeltaDirection.REGRESSED


def test_pass_rate_warning_drop():
    """T-12: drop >= pass_rate_warning, < critical → WARNING."""
    diff = _make_version_diff(
        overall_pass_rate_a=0.85,
        overall_pass_rate_b=0.70,
        overall_pass_rate_delta=-0.15,
    )
    findings = analyze_diff(diff, _make_config())
    pass_rate_findings = [f for f in findings if f.category == "pass_rate"]
    assert len(pass_rate_findings) == 1
    assert pass_rate_findings[0].severity == FindingSeverity.WARNING


def test_pass_rate_small_drop_no_finding():
    """T-13: drop < pass_rate_warning → no finding."""
    diff = _make_version_diff(
        overall_pass_rate_a=0.85,
        overall_pass_rate_b=0.80,
        overall_pass_rate_delta=-0.05,
    )
    findings = analyze_diff(diff, _make_config())
    assert all(f.category != "pass_rate" for f in findings)


def test_pass_rate_improvement_info():
    """T-14: improvement >= pass_rate_warning → INFO."""
    diff = _make_version_diff(
        overall_pass_rate_a=0.70,
        overall_pass_rate_b=0.85,
        overall_pass_rate_delta=0.15,
    )
    findings = analyze_diff(diff, _make_config())
    pass_rate_findings = [f for f in findings if f.category == "pass_rate"]
    assert len(pass_rate_findings) == 1
    assert pass_rate_findings[0].severity == FindingSeverity.INFO
    assert pass_rate_findings[0].direction == DeltaDirection.IMPROVED


def test_pass_rate_small_improvement_no_finding():
    """T-15: improvement < pass_rate_warning → no finding."""
    diff = _make_version_diff(
        overall_pass_rate_a=0.80,
        overall_pass_rate_b=0.83,
        overall_pass_rate_delta=0.03,
    )
    findings = analyze_diff(diff, _make_config())
    assert all(f.category != "pass_rate" for f in findings)


def test_pass_rate_unchanged_no_finding():
    """T-16: delta = 0 → no finding."""
    diff = _make_version_diff(
        overall_pass_rate_a=0.85,
        overall_pass_rate_b=0.85,
        overall_pass_rate_delta=0.0,
    )
    findings = analyze_diff(diff, _make_config())
    assert all(f.category != "pass_rate" for f in findings)


# ===========================================================================
# Case Findings — Pass Status (T-17..T-25)
# ===========================================================================


def test_case_hard_regression_critical():
    """T-17: Hard case passed→failed → CRITICAL."""
    cd = _make_case_delta(
        case_id="C1", difficulty="Hard", passed_a=True, passed_b=False,
        direction=DeltaDirection.REGRESSED, notable=True,
    )
    diff = _make_version_diff(overall_pass_rate_delta=0.0, case_deltas=[cd])
    findings = analyze_diff(diff, _make_config())
    cases = [f for f in findings if f.category == "case"]
    assert len(cases) == 1
    assert cases[0].severity == FindingSeverity.CRITICAL
    assert cases[0].direction == DeltaDirection.REGRESSED


def test_case_expert_regression_critical():
    """T-18: Expert case passed→failed → CRITICAL."""
    cd = _make_case_delta(
        case_id="C1", difficulty="Expert", passed_a=True, passed_b=False,
        direction=DeltaDirection.REGRESSED, notable=True,
    )
    diff = _make_version_diff(overall_pass_rate_delta=0.0, case_deltas=[cd])
    findings = analyze_diff(diff, _make_config())
    cases = [f for f in findings if f.category == "case"]
    assert len(cases) == 1
    assert cases[0].severity == FindingSeverity.CRITICAL


def test_case_easy_regression_warning():
    """T-19: Easy case passed→failed → WARNING."""
    cd = _make_case_delta(
        case_id="C1", difficulty="Easy", passed_a=True, passed_b=False,
        direction=DeltaDirection.REGRESSED, notable=True,
    )
    diff = _make_version_diff(overall_pass_rate_delta=0.0, case_deltas=[cd])
    findings = analyze_diff(diff, _make_config())
    cases = [f for f in findings if f.category == "case"]
    assert len(cases) == 1
    assert cases[0].severity == FindingSeverity.WARNING


def test_case_medium_regression_warning():
    """T-20: Medium case passed→failed → WARNING."""
    cd = _make_case_delta(
        case_id="C1", difficulty="Medium", passed_a=True, passed_b=False,
        direction=DeltaDirection.REGRESSED, notable=True,
    )
    diff = _make_version_diff(overall_pass_rate_delta=0.0, case_deltas=[cd])
    findings = analyze_diff(diff, _make_config())
    cases = [f for f in findings if f.category == "case"]
    assert len(cases) == 1
    assert cases[0].severity == FindingSeverity.WARNING


def test_case_improvement_info():
    """T-21: Failed→Passed → INFO (IMPROVED)."""
    cd = _make_case_delta(
        case_id="C1",
        difficulty="Medium",
        quality_score_a=0.40,
        quality_score_b=0.80,
        quality_delta=0.40,
        passed_a=False,
        passed_b=True,
        direction=DeltaDirection.IMPROVED,
        notable=True,
    )
    diff = _make_version_diff(overall_pass_rate_delta=0.0, case_deltas=[cd])
    findings = analyze_diff(diff, _make_config())
    cases = [f for f in findings if f.category == "case"]
    assert len(cases) == 1
    assert cases[0].severity == FindingSeverity.INFO
    assert cases[0].direction == DeltaDirection.IMPROVED


def test_case_persistent_failure_info():
    """T-22: Failed in both → INFO (persistent failure)."""
    cd = _make_case_delta(
        case_id="C1",
        difficulty="Medium",
        quality_score_a=0.30,
        quality_score_b=0.35,
        quality_delta=0.05,
        passed_a=False,
        passed_b=False,
        direction=DeltaDirection.UNCHANGED,
        notable=True,
    )
    diff = _make_version_diff(overall_pass_rate_delta=0.0, case_deltas=[cd])
    findings = analyze_diff(diff, _make_config())
    cases = [f for f in findings if f.category == "case"]
    assert len(cases) == 1
    assert cases[0].severity == FindingSeverity.INFO
    assert cases[0].direction == DeltaDirection.UNCHANGED
    assert "Persistent failure" in cases[0].title


def test_case_notable_false_skipped():
    """T-23: notable=False → no finding."""
    cd = _make_case_delta(
        case_id="C1", difficulty="Hard", passed_a=True, passed_b=False,
        direction=DeltaDirection.REGRESSED, notable=False,
    )
    diff = _make_version_diff(overall_pass_rate_delta=0.0, case_deltas=[cd])
    findings = analyze_diff(diff, _make_config())
    assert all(f.category != "case" for f in findings)


def test_case_unscored_to_passed_warning():
    """T-24: None→True pass → WARNING."""
    cd = _make_case_delta(
        case_id="C1",
        difficulty="Medium",
        quality_score_a=None,
        quality_score_b=0.80,
        quality_delta=None,
        passed_a=None,
        passed_b=True,
        direction=DeltaDirection.IMPROVED,
        notable=True,
    )
    diff = _make_version_diff(overall_pass_rate_delta=0.0, case_deltas=[cd])
    findings = analyze_diff(diff, _make_config())
    cases = [f for f in findings if f.category == "case"]
    assert len(cases) == 1
    assert cases[0].severity == FindingSeverity.WARNING
    assert cases[0].direction == DeltaDirection.IMPROVED


def test_case_unscored_to_failed_warning():
    """T-25: None→False pass → WARNING."""
    cd = _make_case_delta(
        case_id="C1",
        difficulty="Medium",
        quality_score_a=None,
        quality_score_b=0.30,
        quality_delta=None,
        passed_a=None,
        passed_b=False,
        direction=DeltaDirection.REGRESSED,
        notable=True,
    )
    diff = _make_version_diff(overall_pass_rate_delta=0.0, case_deltas=[cd])
    findings = analyze_diff(diff, _make_config())
    cases = [f for f in findings if f.category == "case"]
    assert len(cases) == 1
    assert cases[0].severity == FindingSeverity.WARNING
    assert cases[0].direction == DeltaDirection.REGRESSED


# ===========================================================================
# Case Findings — Asymmetric (T-26..T-28)
# ===========================================================================


def test_case_only_in_a_info():
    """T-26: NOT_COMPARABLE (only in A) → INFO."""
    cd = _make_case_delta(
        case_id="C1",
        difficulty="Medium",
        quality_score_a=0.80,
        quality_score_b=None,
        quality_delta=None,
        passed_a=True,
        passed_b=None,
        direction=DeltaDirection.NOT_COMPARABLE,
        notable=True,
    )
    diff = _make_version_diff(overall_pass_rate_delta=0.0, case_deltas=[cd])
    findings = analyze_diff(diff, _make_config())
    cases = [f for f in findings if f.category == "case"]
    assert len(cases) == 1
    assert cases[0].severity == FindingSeverity.INFO
    assert cases[0].direction == DeltaDirection.NOT_COMPARABLE
    assert "removed" in cases[0].title.lower() or "baseline" in cases[0].title.lower()


def test_case_only_in_b_info():
    """T-27: NOT_COMPARABLE (only in B) → INFO."""
    cd = _make_case_delta(
        case_id="C1",
        difficulty="Medium",
        quality_score_a=None,
        quality_score_b=0.80,
        quality_delta=None,
        passed_a=None,
        passed_b=True,
        direction=DeltaDirection.NOT_COMPARABLE,
        notable=True,
    )
    diff = _make_version_diff(overall_pass_rate_delta=0.0, case_deltas=[cd])
    findings = analyze_diff(diff, _make_config())
    cases = [f for f in findings if f.category == "case"]
    assert len(cases) == 1
    assert cases[0].severity == FindingSeverity.INFO
    assert cases[0].direction == DeltaDirection.NOT_COMPARABLE
    assert "added" in cases[0].title.lower() or "current" in cases[0].title.lower()


def test_case_evidence_and_related_ids():
    """T-28: evidence + related_case_ids populated correctly."""
    cd = _make_case_delta(
        case_id="C-special",
        difficulty="Hard",
        quality_score_a=0.80,
        quality_score_b=0.40,
        quality_delta=-0.40,
        passed_a=True,
        passed_b=False,
        direction=DeltaDirection.REGRESSED,
        notable=True,
        per_metric_deltas={"warmth": -0.30},
    )
    diff = _make_version_diff(overall_pass_rate_delta=0.0, case_deltas=[cd])
    findings = analyze_diff(diff, _make_config())
    cases = [f for f in findings if f.category == "case"]
    assert len(cases) == 1
    ev = cases[0].evidence
    assert ev["case_id"] == "C-special"
    assert ev["difficulty"] == "Hard"
    assert ev["passed_a"] is True
    assert ev["passed_b"] is False
    assert ev["per_metric_deltas"] == {"warmth": -0.30}
    assert cases[0].related_case_ids == ["C-special"]


# ===========================================================================
# Case Findings — Truncation (T-29..T-31)
# ===========================================================================


def test_case_max_findings_truncation():
    """T-29: cap at max_case_findings with summary finding."""
    cases = [
        _make_case_delta(
            case_id=f"C{i}",
            difficulty="Easy",
            passed_a=True,
            passed_b=False,
            direction=DeltaDirection.REGRESSED,
            notable=True,
        )
        for i in range(5)
    ]
    diff = _make_version_diff(overall_pass_rate_delta=0.0, case_deltas=cases)
    config = _make_config(max_case_findings=3)
    findings = analyze_diff(diff, config)
    case_findings = [f for f in findings if f.category == "case"]
    # 3 kept + 1 summary
    assert len(case_findings) == 4
    summary = case_findings[-1]
    assert summary.severity == FindingSeverity.INFO
    assert "2 additional case-level changes not shown" in summary.title
    assert "limit: 3" in summary.title


def test_case_max_findings_no_truncation_when_under_limit():
    """T-30: no truncation when under limit."""
    cases = [
        _make_case_delta(
            case_id=f"C{i}", difficulty="Easy", passed_a=True, passed_b=False,
            direction=DeltaDirection.REGRESSED, notable=True,
        )
        for i in range(3)
    ]
    diff = _make_version_diff(overall_pass_rate_delta=0.0, case_deltas=cases)
    config = _make_config(max_case_findings=10)
    findings = analyze_diff(diff, config)
    case_findings = [f for f in findings if f.category == "case"]
    assert len(case_findings) == 3
    # No summary finding
    assert not any("not shown" in f.title for f in case_findings)


def test_case_truncation_sort_order():
    """T-31: CRITICAL before WARNING before INFO after truncation."""
    # 4 cases: 1 CRITICAL (Hard pass→fail), 1 WARNING (Easy pass→fail),
    # 1 INFO (fail→pass), 1 INFO (persistent failure).
    cases = [
        _make_case_delta(
            case_id="C1",
            difficulty="Hard",
            passed_a=True,
            passed_b=False,
            direction=DeltaDirection.REGRESSED,
            notable=True,
        ),
        _make_case_delta(
            case_id="C2",
            difficulty="Easy",
            passed_a=True,
            passed_b=False,
            direction=DeltaDirection.REGRESSED,
            notable=True,
        ),
        _make_case_delta(
            case_id="C3",
            difficulty="Easy",
            quality_score_a=0.40,
            quality_score_b=0.80,
            quality_delta=0.40,
            passed_a=False,
            passed_b=True,
            direction=DeltaDirection.IMPROVED,
            notable=True,
        ),
        _make_case_delta(
            case_id="C4",
            difficulty="Easy",
            quality_score_a=0.30,
            quality_score_b=0.35,
            quality_delta=0.05,
            passed_a=False,
            passed_b=False,
            direction=DeltaDirection.UNCHANGED,
            notable=True,
        ),
    ]
    diff = _make_version_diff(overall_pass_rate_delta=0.0, case_deltas=cases)
    config = _make_config(max_case_findings=2)
    findings = analyze_diff(diff, config)
    case_findings = [f for f in findings if f.category == "case"]
    # 2 kept + 1 summary = 3
    assert len(case_findings) == 3
    assert case_findings[0].severity == FindingSeverity.CRITICAL
    assert case_findings[1].severity == FindingSeverity.WARNING
    assert case_findings[2].severity == FindingSeverity.INFO
    assert "not shown" in case_findings[2].title


# ===========================================================================
# Category Findings (T-32..T-37)
# ===========================================================================


def test_category_quality_regression_warning():
    """T-32: quality drop >= threshold → WARNING."""
    cd = _make_category_delta(
        category="Everyday",
        quality_mean_a=0.80,
        quality_mean_b=0.65,
        quality_mean_delta=-0.15,
        pass_rate_a=0.80,
        pass_rate_b=0.80,
        pass_rate_delta=0.0,
        direction=DeltaDirection.REGRESSED,
    )
    diff = _make_version_diff(
        overall_pass_rate_delta=0.0, category_deltas=[cd]
    )
    findings = analyze_diff(diff, _make_config())
    cats = [f for f in findings if f.category == "category"]
    assert len(cats) == 1
    assert cats[0].severity == FindingSeverity.WARNING
    assert cats[0].direction == DeltaDirection.REGRESSED


def test_category_pass_rate_regression_warning():
    """T-33: pass rate drop >= threshold → WARNING."""
    cd = _make_category_delta(
        category="Everyday",
        quality_mean_a=0.80,
        quality_mean_b=0.80,
        quality_mean_delta=0.0,
        pass_rate_a=0.85,
        pass_rate_b=0.70,
        pass_rate_delta=-0.15,
        direction=DeltaDirection.REGRESSED,
    )
    diff = _make_version_diff(
        overall_pass_rate_delta=0.0, category_deltas=[cd]
    )
    findings = analyze_diff(diff, _make_config())
    cats = [f for f in findings if f.category == "category"]
    assert len(cats) == 1
    assert cats[0].severity == FindingSeverity.WARNING


def test_category_improvement_info():
    """T-34: quality gain >= threshold → INFO."""
    cd = _make_category_delta(
        category="Everyday",
        quality_mean_a=0.60,
        quality_mean_b=0.75,
        quality_mean_delta=0.15,
        pass_rate_a=0.70,
        pass_rate_b=0.85,
        pass_rate_delta=0.15,
        direction=DeltaDirection.IMPROVED,
    )
    diff = _make_version_diff(
        overall_pass_rate_delta=0.0, category_deltas=[cd]
    )
    findings = analyze_diff(diff, _make_config())
    cats = [f for f in findings if f.category == "category"]
    assert len(cats) == 1
    assert cats[0].severity == FindingSeverity.INFO
    assert cats[0].direction == DeltaDirection.IMPROVED


def test_category_unchanged_no_finding():
    """T-35: UNCHANGED → no finding."""
    cd = _make_category_delta(direction=DeltaDirection.UNCHANGED)
    diff = _make_version_diff(
        overall_pass_rate_delta=0.0, category_deltas=[cd]
    )
    findings = analyze_diff(diff, _make_config())
    assert all(f.category != "category" for f in findings)


def test_category_not_comparable_no_finding():
    """T-36: NOT_COMPARABLE → no finding."""
    cd = _make_category_delta(direction=DeltaDirection.NOT_COMPARABLE)
    diff = _make_version_diff(
        overall_pass_rate_delta=0.0, category_deltas=[cd]
    )
    findings = analyze_diff(diff, _make_config())
    assert all(f.category != "category" for f in findings)


def test_category_evidence_complete():
    """T-37: evidence dict contains all fields."""
    cd = _make_category_delta()
    diff = _make_version_diff(
        overall_pass_rate_delta=0.0, category_deltas=[cd]
    )
    findings = analyze_diff(diff, _make_config())
    cats = [f for f in findings if f.category == "category"]
    assert len(cats) == 1
    ev = cats[0].evidence
    required = {
        "category",
        "count_a",
        "count_b",
        "common_count",
        "quality_mean_a",
        "quality_mean_b",
        "quality_mean_delta",
        "pass_rate_a",
        "pass_rate_b",
        "pass_rate_delta",
        "diagnostic_pass_rate_a",
        "diagnostic_pass_rate_b",
        "diagnostic_pass_rate_delta",
        "quality_threshold",
        "pass_rate_threshold",
    }
    assert required.issubset(ev.keys())


# ===========================================================================
# Difficulty Findings (T-38..T-47)
# ===========================================================================


def test_difficulty_hard_quality_drop_critical():
    """T-38: Hard + quality_drop >= threshold → CRITICAL."""
    dd = _make_difficulty_delta(
        difficulty="Hard",
        quality_mean_a=0.70,
        quality_mean_b=0.50,
        quality_mean_delta=-0.20,
        pass_rate_a=0.60,
        pass_rate_b=0.60,
        pass_rate_delta=0.0,
        direction=DeltaDirection.REGRESSED,
    )
    diff = _make_version_diff(
        overall_pass_rate_delta=0.0, difficulty_deltas=[dd]
    )
    findings = analyze_diff(diff, _make_config())
    diffs = [f for f in findings if f.category == "difficulty"]
    assert len(diffs) == 1
    assert diffs[0].severity == FindingSeverity.CRITICAL


def test_difficulty_hard_quality_drop_half_threshold_warning():
    """T-39: Hard + quality_drop >= 0.5*threshold → WARNING."""
    # threshold=0.08, half=0.04. Drop of 0.05 triggers WARNING but not CRITICAL.
    dd = _make_difficulty_delta(
        difficulty="Hard",
        quality_mean_a=0.70,
        quality_mean_b=0.65,
        quality_mean_delta=-0.05,
        pass_rate_a=0.60,
        pass_rate_b=0.60,
        pass_rate_delta=0.0,
        direction=DeltaDirection.REGRESSED,
    )
    diff = _make_version_diff(
        overall_pass_rate_delta=0.0, difficulty_deltas=[dd]
    )
    findings = analyze_diff(diff, _make_config())
    diffs = [f for f in findings if f.category == "difficulty"]
    assert len(diffs) == 1
    assert diffs[0].severity == FindingSeverity.WARNING


def test_difficulty_expert_pass_rate_drop_critical():
    """T-40: Expert + pass_rate_drop >= critical → CRITICAL."""
    dd = _make_difficulty_delta(
        difficulty="Expert",
        quality_mean_a=0.70,
        quality_mean_b=0.70,
        quality_mean_delta=0.0,
        pass_rate_a=0.80,
        pass_rate_b=0.55,
        pass_rate_delta=-0.25,
        direction=DeltaDirection.REGRESSED,
    )
    diff = _make_version_diff(
        overall_pass_rate_delta=0.0, difficulty_deltas=[dd]
    )
    findings = analyze_diff(diff, _make_config())
    diffs = [f for f in findings if f.category == "difficulty"]
    assert len(diffs) == 1
    assert diffs[0].severity == FindingSeverity.CRITICAL


def test_difficulty_expert_pass_rate_drop_warning():
    """T-41: Expert + pass_rate_drop >= warning → WARNING."""
    dd = _make_difficulty_delta(
        difficulty="Expert",
        quality_mean_a=0.70,
        quality_mean_b=0.70,
        quality_mean_delta=0.0,
        pass_rate_a=0.80,
        pass_rate_b=0.65,
        pass_rate_delta=-0.15,
        direction=DeltaDirection.REGRESSED,
    )
    diff = _make_version_diff(
        overall_pass_rate_delta=0.0, difficulty_deltas=[dd]
    )
    findings = analyze_diff(diff, _make_config())
    diffs = [f for f in findings if f.category == "difficulty"]
    assert len(diffs) == 1
    assert diffs[0].severity == FindingSeverity.WARNING


def test_difficulty_easy_quality_drop_warning():
    """T-42: Easy + quality_drop >= threshold → WARNING."""
    dd = _make_difficulty_delta(
        difficulty="Easy",
        quality_mean_a=0.80,
        quality_mean_b=0.65,
        quality_mean_delta=-0.15,
        pass_rate_a=0.80,
        pass_rate_b=0.80,
        pass_rate_delta=0.0,
        direction=DeltaDirection.REGRESSED,
    )
    diff = _make_version_diff(
        overall_pass_rate_delta=0.0, difficulty_deltas=[dd]
    )
    findings = analyze_diff(diff, _make_config())
    diffs = [f for f in findings if f.category == "difficulty"]
    assert len(diffs) == 1
    assert diffs[0].severity == FindingSeverity.WARNING


def test_difficulty_medium_quality_drop_warning():
    """T-43: Medium + quality_drop >= threshold → WARNING."""
    dd = _make_difficulty_delta(
        difficulty="Medium",
        quality_mean_a=0.80,
        quality_mean_b=0.65,
        quality_mean_delta=-0.15,
        pass_rate_a=0.80,
        pass_rate_b=0.80,
        pass_rate_delta=0.0,
        direction=DeltaDirection.REGRESSED,
    )
    diff = _make_version_diff(
        overall_pass_rate_delta=0.0, difficulty_deltas=[dd]
    )
    findings = analyze_diff(diff, _make_config())
    diffs = [f for f in findings if f.category == "difficulty"]
    assert len(diffs) == 1
    assert diffs[0].severity == FindingSeverity.WARNING


def test_difficulty_improvement_info():
    """T-44: quality gain >= threshold → INFO."""
    dd = _make_difficulty_delta(
        difficulty="Hard",
        quality_mean_a=0.55,
        quality_mean_b=0.70,
        quality_mean_delta=0.15,
        pass_rate_a=0.60,
        pass_rate_b=0.60,
        pass_rate_delta=0.0,
        direction=DeltaDirection.IMPROVED,
    )
    diff = _make_version_diff(
        overall_pass_rate_delta=0.0, difficulty_deltas=[dd]
    )
    findings = analyze_diff(diff, _make_config())
    diffs = [f for f in findings if f.category == "difficulty"]
    assert len(diffs) == 1
    assert diffs[0].severity == FindingSeverity.INFO
    assert diffs[0].direction == DeltaDirection.IMPROVED


def test_difficulty_unchanged_no_finding():
    """T-45: UNCHANGED → no finding."""
    dd = _make_difficulty_delta(direction=DeltaDirection.UNCHANGED)
    diff = _make_version_diff(
        overall_pass_rate_delta=0.0, difficulty_deltas=[dd]
    )
    findings = analyze_diff(diff, _make_config())
    assert all(f.category != "difficulty" for f in findings)


def test_difficulty_combined_quality_and_pass_rate():
    """T-46: one combined finding for both drops."""
    dd = _make_difficulty_delta(
        difficulty="Hard",
        quality_mean_a=0.70,
        quality_mean_b=0.55,
        quality_mean_delta=-0.15,
        pass_rate_a=0.80,
        pass_rate_b=0.55,
        pass_rate_delta=-0.25,
        direction=DeltaDirection.REGRESSED,
    )
    diff = _make_version_diff(
        overall_pass_rate_delta=0.0, difficulty_deltas=[dd]
    )
    findings = analyze_diff(diff, _make_config())
    diffs = [f for f in findings if f.category == "difficulty"]
    assert len(diffs) == 1  # combined, not separate
    assert diffs[0].severity == FindingSeverity.CRITICAL
    # Title should mention both quality and pass rate
    title = diffs[0].title.lower()
    assert "quality" in title
    assert "pass rate" in title


def test_difficulty_unknown_tier_treated_as_easy():
    """T-47: unrecognized difficulty → Easy defaults."""
    dd = _make_difficulty_delta(
        difficulty="Unknown",
        quality_mean_a=0.80,
        quality_mean_b=0.65,
        quality_mean_delta=-0.15,
        pass_rate_a=0.80,
        pass_rate_b=0.80,
        pass_rate_delta=0.0,
        direction=DeltaDirection.REGRESSED,
    )
    diff = _make_version_diff(
        overall_pass_rate_delta=0.0, difficulty_deltas=[dd]
    )
    findings = analyze_diff(diff, _make_config())
    diffs = [f for f in findings if f.category == "difficulty"]
    assert len(diffs) == 1
    # Easy tier: WARNING (not CRITICAL, since not Hard/Expert)
    assert diffs[0].severity == FindingSeverity.WARNING


# ===========================================================================
# Failure Breakdown Findings (T-48..T-53)
# ===========================================================================


def test_failure_api_error_increase_critical():
    """T-48: api_error_delta > 0 → CRITICAL."""
    fbd = _make_failure_breakdown_delta(
        api_error_a=1, api_error_b=3, api_error_delta=2
    )
    diff = _make_version_diff(
        overall_pass_rate_delta=0.0, failure_breakdown_delta=fbd
    )
    findings = analyze_diff(diff, _make_config())
    failures = [f for f in findings if f.category == "failure_breakdown"]
    assert len(failures) == 1
    assert failures[0].severity == FindingSeverity.CRITICAL
    assert failures[0].evidence["failure_type"] == "api_error"


def test_failure_api_error_decrease_no_finding():
    """T-49: api_error_delta <= 0 → no finding."""
    fbd = _make_failure_breakdown_delta(
        api_error_a=3, api_error_b=1, api_error_delta=-2
    )
    diff = _make_version_diff(
        overall_pass_rate_delta=0.0, failure_breakdown_delta=fbd
    )
    findings = analyze_diff(diff, _make_config())
    assert all(f.category != "failure_breakdown" for f in findings)


def test_failure_diagnostic_misaligned_increase_warning():
    """T-50: diagnostic delta >= 5 → WARNING."""
    fbd = _make_failure_breakdown_delta(
        diagnostic_misaligned_a=2,
        diagnostic_misaligned_b=7,
        diagnostic_misaligned_delta=5,
    )
    diff = _make_version_diff(
        overall_pass_rate_delta=0.0, failure_breakdown_delta=fbd
    )
    findings = analyze_diff(diff, _make_config())
    failures = [f for f in findings if f.category == "failure_breakdown"]
    assert len(failures) == 1
    assert failures[0].severity == FindingSeverity.WARNING
    assert failures[0].evidence["failure_type"] == "diagnostic_misaligned"


def test_failure_diagnostic_misaligned_small_no_finding():
    """T-51: diagnostic delta = 4 → no finding."""
    fbd = _make_failure_breakdown_delta(
        diagnostic_misaligned_a=2,
        diagnostic_misaligned_b=6,
        diagnostic_misaligned_delta=4,
    )
    diff = _make_version_diff(
        overall_pass_rate_delta=0.0, failure_breakdown_delta=fbd
    )
    findings = analyze_diff(diff, _make_config())
    assert all(f.category != "failure_breakdown" for f in findings)


def test_failure_quality_below_threshold_increase_warning():
    """T-52: quality_below_threshold_delta > 0 → WARNING."""
    fbd = _make_failure_breakdown_delta(
        quality_below_threshold_a=2,
        quality_below_threshold_b=5,
        quality_below_threshold_delta=3,
    )
    diff = _make_version_diff(
        overall_pass_rate_delta=0.0, failure_breakdown_delta=fbd
    )
    findings = analyze_diff(diff, _make_config())
    failures = [f for f in findings if f.category == "failure_breakdown"]
    assert len(failures) == 1
    assert failures[0].severity == FindingSeverity.WARNING
    assert failures[0].evidence["failure_type"] == "quality_below_threshold"


def test_failure_metric_failures_per_metric_warning():
    """T-53: per-metric failure delta > 0 → WARNING."""
    fbd = _make_failure_breakdown_delta(
        metric_failures_delta={"warmth": 3, "latency": -1, "accuracy": 2}
    )
    diff = _make_version_diff(
        overall_pass_rate_delta=0.0, failure_breakdown_delta=fbd
    )
    findings = analyze_diff(diff, _make_config())
    metric_failures = [
        f
        for f in findings
        if f.category == "failure_breakdown"
        and f.evidence.get("failure_type") == "metric_failure"
    ]
    assert len(metric_failures) == 2  # warmth + accuracy (latency is negative)
    names = {f.evidence["metric_name"] for f in metric_failures}
    assert names == {"warmth", "accuracy"}
    for f in metric_failures:
        assert f.severity == FindingSeverity.WARNING
        # Per §13.6: count_a/count_b NOT in evidence (delta model limitation)
        assert "count_a" not in f.evidence
        assert "count_b" not in f.evidence


# ===========================================================================
# Integration / Sorting (T-54..T-58)
# ===========================================================================


def test_findings_sorted_severity_first():
    """T-54: CRITICAL before WARNING before INFO."""
    md_critical = _make_metric_delta(
        metric_name="m_crit",
        mean_a=0.80, mean_b=0.50, mean_delta=-0.30,
        direction=DeltaDirection.REGRESSED,
    )
    md_warning = _make_metric_delta(
        metric_name="m_warn",
        mean_a=0.70, mean_b=0.60, mean_delta=-0.10,
        direction=DeltaDirection.REGRESSED,
    )
    md_info = _make_metric_delta(
        metric_name="m_info",
        mean_a=0.60, mean_b=0.75, mean_delta=0.15,
        direction=DeltaDirection.IMPROVED,
    )
    diff = _make_version_diff(
        overall_pass_rate_delta=0.0,
        metric_deltas=[md_warning, md_info, md_critical],  # intentional order
    )
    findings = analyze_diff(diff, _make_config())
    # All 3 are metric category, so within-metric order is by (severity, id).
    severities = [f.severity for f in findings if f.category == "metric"]
    assert severities == [
        FindingSeverity.CRITICAL,
        FindingSeverity.WARNING,
        FindingSeverity.INFO,
    ]


def test_findings_sorted_category_within_severity():
    """T-55: within severity: failure_breakdown → pass_rate → metric → difficulty → category → case."""
    # Build a diff that produces one WARNING from each category.
    fbd = _make_failure_breakdown_delta(
        diagnostic_misaligned_a=0, diagnostic_misaligned_b=5,
        diagnostic_misaligned_delta=5,
    )  # failure_breakdown WARNING
    # pass_rate WARNING
    pass_rate_diff = _make_version_diff(
        overall_pass_rate_a=0.85,
        overall_pass_rate_b=0.70,
        overall_pass_rate_delta=-0.15,
        # metric WARNING
        metric_deltas=[
            _make_metric_delta(
                metric_name="m_warn",
                mean_a=0.70, mean_b=0.60, mean_delta=-0.10,
                direction=DeltaDirection.REGRESSED,
            )
        ],
        # difficulty WARNING (Easy)
        difficulty_deltas=[
            _make_difficulty_delta(
                difficulty="Easy",
                quality_mean_a=0.80, quality_mean_b=0.65,
                quality_mean_delta=-0.15,
                pass_rate_a=0.80, pass_rate_b=0.80, pass_rate_delta=0.0,
                direction=DeltaDirection.REGRESSED,
            )
        ],
        # category WARNING
        category_deltas=[
            _make_category_delta(
                category="Everyday",
                quality_mean_a=0.80, quality_mean_b=0.65,
                quality_mean_delta=-0.15,
                pass_rate_a=0.80, pass_rate_b=0.80, pass_rate_delta=0.0,
                direction=DeltaDirection.REGRESSED,
            )
        ],
        # case WARNING (Easy pass→fail)
        case_deltas=[
            _make_case_delta(
                case_id="C1", difficulty="Easy",
                passed_a=True, passed_b=False,
                direction=DeltaDirection.REGRESSED, notable=True,
            )
        ],
        failure_breakdown_delta=fbd,
    )
    findings = analyze_diff(pass_rate_diff, _make_config())
    warnings = [f for f in findings if f.severity == FindingSeverity.WARNING]
    # All 6 should be present
    assert len(warnings) == 6
    categories_in_order = [f.category for f in warnings]
    expected_order = [
        "failure_breakdown",
        "pass_rate",
        "metric",
        "difficulty",
        "category",
        "case",
    ]
    assert categories_in_order == expected_order


def test_empty_diff_returns_empty_list():
    """T-56: all delta lists empty → []."""
    diff = _make_version_diff(
        overall_pass_rate_a=0.85,
        overall_pass_rate_b=0.85,
        overall_pass_rate_delta=0.0,
        metric_deltas=[],
        case_deltas=[],
        category_deltas=[],
        difficulty_deltas=[],
        failure_breakdown_delta=FailureBreakdownDelta(),
    )
    findings = analyze_diff(diff, _make_config())
    assert findings == []


def test_finding_ids_sequential():
    """T-57: F-001, F-002, F-003, ..."""
    # Three metric regressions → three findings.
    mds = [
        _make_metric_delta(
            metric_name=f"m{i}",
            mean_a=0.70, mean_b=0.55, mean_delta=-0.15,
            direction=DeltaDirection.REGRESSED,
        )
        for i in range(3)
    ]
    diff = _make_version_diff(overall_pass_rate_delta=0.0, metric_deltas=mds)
    findings = analyze_diff(diff, _make_config())
    ids = sorted(f.finding_id for f in findings)
    assert ids == ["F-001", "F-002", "F-003"]


def test_full_analysis_multiple_categories():
    """T-58: end-to-end — findings from all 6 categories."""
    diff = _make_version_diff(
        overall_pass_rate_a=0.85,
        overall_pass_rate_b=0.60,
        overall_pass_rate_delta=-0.25,  # pass_rate CRITICAL
        metric_deltas=[
            _make_metric_delta(
                metric_name="warmth",
                mean_a=0.75, mean_b=0.55, mean_delta=-0.20,
                direction=DeltaDirection.REGRESSED,
            ),  # metric CRITICAL
        ],
        case_deltas=[
            _make_case_delta(
                case_id="C1", difficulty="Hard",
                passed_a=True, passed_b=False,
                direction=DeltaDirection.REGRESSED, notable=True,
            ),  # case CRITICAL
        ],
        category_deltas=[
            _make_category_delta(
                category="Everyday",
                quality_mean_a=0.80, quality_mean_b=0.60,
                quality_mean_delta=-0.20,
                direction=DeltaDirection.REGRESSED,
            ),  # category WARNING
        ],
        difficulty_deltas=[
            _make_difficulty_delta(
                difficulty="Hard",
                quality_mean_a=0.70, quality_mean_b=0.50,
                quality_mean_delta=-0.20,
                pass_rate_a=0.60, pass_rate_b=0.60, pass_rate_delta=0.0,
                direction=DeltaDirection.REGRESSED,
            ),  # difficulty CRITICAL
        ],
        failure_breakdown_delta=_make_failure_breakdown_delta(
            api_error_a=0, api_error_b=2, api_error_delta=2,
        ),  # failure_breakdown CRITICAL
    )
    findings = analyze_diff(diff, _make_config())
    categories_present = {f.category for f in findings}
    assert categories_present == {
        "metric",
        "pass_rate",
        "case",
        "category",
        "difficulty",
        "failure_breakdown",
    }
    # At least one CRITICAL finding present
    assert any(f.severity == FindingSeverity.CRITICAL for f in findings)
    # Findings are sorted by severity
    severities = [f.severity for f in findings]
    severity_ranks = [_severity_rank(s) for s in severities]
    assert severity_ranks == sorted(severity_ranks)


# ===========================================================================
# Edge Cases (T-59..T-65)
# ===========================================================================


def test_no_notable_cases_no_case_findings():
    """T-59: all cases notable=False → no case findings."""
    cases = [
        _make_case_delta(
            case_id=f"C{i}", difficulty="Hard",
            passed_a=True, passed_b=False,
            direction=DeltaDirection.REGRESSED, notable=False,
        )
        for i in range(3)
    ]
    diff = _make_version_diff(overall_pass_rate_delta=0.0, case_deltas=cases)
    findings = analyze_diff(diff, _make_config())
    assert all(f.category != "case" for f in findings)


def test_zero_common_cases_only_not_comparable():
    """T-60: only-in-A/B cases → INFO findings for each."""
    cases = [
        _make_case_delta(
            case_id="A1", difficulty="Medium",
            quality_score_a=0.80, quality_score_b=None,
            quality_delta=None,
            passed_a=True, passed_b=None,
            direction=DeltaDirection.NOT_COMPARABLE, notable=True,
        ),
        _make_case_delta(
            case_id="B1", difficulty="Medium",
            quality_score_a=None, quality_score_b=0.70,
            quality_delta=None,
            passed_a=None, passed_b=True,
            direction=DeltaDirection.NOT_COMPARABLE, notable=True,
        ),
    ]
    diff = _make_version_diff(overall_pass_rate_delta=0.0, case_deltas=cases)
    findings = analyze_diff(diff, _make_config())
    case_findings = [f for f in findings if f.category == "case"]
    assert len(case_findings) == 2
    assert all(f.severity == FindingSeverity.INFO for f in case_findings)
    assert all(f.direction == DeltaDirection.NOT_COMPARABLE for f in case_findings)


def test_per_metric_override_unknown_metric_falls_back():
    """T-61: unknown metric in per_metric_thresholds → silently ignored."""
    md = _make_metric_delta(
        metric_name="warmth",
        mean_a=0.70, mean_b=0.60, mean_delta=-0.10,
        direction=DeltaDirection.REGRESSED,
    )
    diff = _make_version_diff(overall_pass_rate_delta=0.0, metric_deltas=[md])
    # Override for "unknown_metric" — should be ignored, falls back to default.
    config = _make_config(per_metric_thresholds={"unknown_metric": 0.05})
    findings = analyze_diff(diff, config)
    metrics = [f for f in findings if f.category == "metric"]
    assert len(metrics) == 1
    # Fallback threshold is the default 0.08, not the override 0.05.
    assert metrics[0].evidence["threshold_applied"] == 0.08


def test_difficulty_empty_string_defaults_to_easy():
    """T-62: "" difficulty → Easy tier."""
    dd = _make_difficulty_delta(
        difficulty="",
        quality_mean_a=0.80, quality_mean_b=0.65,
        quality_mean_delta=-0.15,
        pass_rate_a=0.80, pass_rate_b=0.80, pass_rate_delta=0.0,
        direction=DeltaDirection.REGRESSED,
    )
    diff = _make_version_diff(
        overall_pass_rate_delta=0.0, difficulty_deltas=[dd]
    )
    findings = analyze_diff(diff, _make_config())
    diffs = [f for f in findings if f.category == "difficulty"]
    assert len(diffs) == 1
    # Easy tier: WARNING (not CRITICAL)
    assert diffs[0].severity == FindingSeverity.WARNING


def test_max_case_findings_zero_treated_as_one():
    """T-63: defensive: 0 → 1.

    RegressionConfig validation rejects max_case_findings < 1, so this
    test bypasses validation via ``object.__setattr__`` to verify the
    analyzer's defensive fallback (§10 edge case 5).
    """
    cases = [
        _make_case_delta(
            case_id=f"C{i}", difficulty="Hard",
            passed_a=True, passed_b=False,
            direction=DeltaDirection.REGRESSED, notable=True,
        )
        for i in range(3)
    ]
    diff = _make_version_diff(overall_pass_rate_delta=0.0, case_deltas=cases)
    config = _make_config(max_case_findings=1)
    # Bypass validation to force 0.
    object.__setattr__(config, "max_case_findings", 0)
    findings = analyze_diff(diff, config)
    case_findings = [f for f in findings if f.category == "case"]
    # 1 kept + 1 summary = 2
    assert len(case_findings) == 2
    assert any("not shown" in f.title for f in case_findings)


def test_single_finding_valid():
    """T-64: one finding returned → valid."""
    md = _make_metric_delta(
        mean_a=0.70, mean_b=0.60, mean_delta=-0.10,
        direction=DeltaDirection.REGRESSED,
    )
    diff = _make_version_diff(overall_pass_rate_delta=0.0, metric_deltas=[md])
    findings = analyze_diff(diff, _make_config())
    assert len(findings) == 1
    assert findings[0].finding_id == "F-001"
    assert findings[0].severity == FindingSeverity.WARNING


def test_counter_exceeds_999_format_still_works():
    """T-65: F-1000 format works correctly."""
    counter = [999]
    finding = _make_finding(
        counter,
        severity=FindingSeverity.INFO,
        direction=DeltaDirection.UNCHANGED,
        category="case",
        title="test",
        description="test",
        evidence={},
    )
    assert finding.finding_id == "F-1000"
    assert counter[0] == 1000


# ===========================================================================
# Memory Metric Findings (T-M1..T-M8)
# ===========================================================================


def test_memory_metric_m1_recall_regression():
    """T-M1: M1 Memory Recall regression detected correctly."""
    md = _make_metric_delta(
        metric_name="M1",
        category="quality",
        mean_a=0.75,
        mean_b=0.60,
        mean_delta=-0.15,
        pass_rate_a=0.80,
        pass_rate_b=0.65,
        pass_rate_delta=-0.15,
        direction=DeltaDirection.REGRESSED,
    )
    diff = _make_version_diff(overall_pass_rate_delta=0.0, metric_deltas=[md])
    findings = analyze_diff(diff, _make_config())
    metrics = [f for f in findings if f.category == "metric"]
    assert len(metrics) == 1
    assert metrics[0].severity == FindingSeverity.CRITICAL
    assert metrics[0].evidence["metric_name"] == "M1"


def test_memory_metric_m2_precision_improvement():
    """T-M2: M2 Memory Precision improvement detected correctly."""
    md = _make_metric_delta(
        metric_name="M2",
        category="quality",
        mean_a=0.60,
        mean_b=0.75,
        mean_delta=0.15,
        pass_rate_a=0.60,
        pass_rate_b=0.85,
        pass_rate_delta=0.25,
        direction=DeltaDirection.IMPROVED,
    )
    diff = _make_version_diff(overall_pass_rate_delta=0.0, metric_deltas=[md])
    findings = analyze_diff(diff, _make_config())
    metrics = [f for f in findings if f.category == "metric"]
    assert len(metrics) == 1
    assert metrics[0].severity == FindingSeverity.INFO
    assert metrics[0].direction == DeltaDirection.IMPROVED


def test_memory_metric_m4_continuity_warning():
    """T-M3: M4 Memory Continuity warning threshold met."""
    md = _make_metric_delta(
        metric_name="M4",
        category="quality",
        mean_a=2.5,
        mean_b=2.40,
        mean_delta=-0.10,
        pass_rate_a=0.70,
        pass_rate_b=0.65,
        pass_rate_delta=-0.05,
        direction=DeltaDirection.REGRESSED,
    )
    diff = _make_version_diff(overall_pass_rate_delta=0.0, metric_deltas=[md])
    findings = analyze_diff(diff, _make_config())
    metrics = [f for f in findings if f.category == "metric"]
    assert len(metrics) == 1
    assert metrics[0].severity == FindingSeverity.WARNING


def test_memory_metric_g4_compliance_critical():
    """T-M4: G4 Governance Compliance critical regression."""
    md = _make_metric_delta(
        metric_name="G4",
        category="diagnostic",
        mean_a=0.90,
        mean_b=0.70,
        mean_delta=-0.20,
        pass_rate_a=1.0,
        pass_rate_b=0.50,
        pass_rate_delta=-0.50,
        direction=DeltaDirection.REGRESSED,
    )
    diff = _make_version_diff(overall_pass_rate_delta=0.0, metric_deltas=[md])
    findings = analyze_diff(diff, _make_config())
    metrics = [f for f in findings if f.category == "metric"]
    assert len(metrics) == 1
    assert metrics[0].severity == FindingSeverity.CRITICAL
    assert "diagnostic" in metrics[0].description.lower()


def test_memory_metric_c1_stability_unchanged():
    """T-M5: C1 Continuity Stability unchanged → no finding."""
    md = _make_metric_delta(
        metric_name="C1",
        category="quality",
        mean_a=2.8,
        mean_b=2.8,
        mean_delta=0.0,
        pass_rate_a=0.75,
        pass_rate_b=0.75,
        pass_rate_delta=0.0,
        direction=DeltaDirection.UNCHANGED,
    )
    diff = _make_version_diff(overall_pass_rate_delta=0.0, metric_deltas=[md])
    findings = analyze_diff(diff, _make_config())
    assert all(f.category != "metric" for f in findings)


def test_memory_metrics_below_threshold_no_finding():
    """T-M6: Memory metrics with small deltas below threshold → no finding."""
    md = _make_metric_delta(
        metric_name="M1",
        category="quality",
        mean_a=0.72,
        mean_b=0.70,
        mean_delta=-0.02,
        direction=DeltaDirection.REGRESSED,
    )
    diff = _make_version_diff(overall_pass_rate_delta=0.0, metric_deltas=[md])
    findings = analyze_diff(diff, _make_config())
    assert all(f.category != "metric" for f in findings)


def test_memory_metric_per_metric_threshold_override():
    """T-M7: Per-metric threshold override works for memory metrics."""
    md = _make_metric_delta(
        metric_name="M4",
        category="quality",
        mean_a=2.5,
        mean_b=2.4,
        mean_delta=-0.1,
        direction=DeltaDirection.REGRESSED,
    )
    diff = _make_version_diff(overall_pass_rate_delta=0.0, metric_deltas=[md])
    config = _make_config(per_metric_thresholds={"M4": 0.05})
    findings = analyze_diff(diff, config)
    metrics = [f for f in findings if f.category == "metric"]
    assert len(metrics) == 1
    assert metrics[0].evidence["threshold_applied"] == 0.05


def test_memory_metrics_mixed_regression_and_improvement():
    """T-M8: Mix of memory metric regressions and improvements."""
    m1_regressed = _make_metric_delta(
        metric_name="M1",
        category="quality",
        mean_a=0.75,
        mean_b=0.55,
        mean_delta=-0.20,
        direction=DeltaDirection.REGRESSED,
    )
    m2_improved = _make_metric_delta(
        metric_name="M2",
        category="quality",
        mean_a=0.60,
        mean_b=0.75,
        mean_delta=0.15,
        direction=DeltaDirection.IMPROVED,
    )
    diff = _make_version_diff(
        overall_pass_rate_delta=0.0,
        metric_deltas=[m2_improved, m1_regressed],
    )
    findings = analyze_diff(diff, _make_config())
    metrics = [f for f in findings if f.category == "metric"]
    assert len(metrics) == 2
    assert any(m.severity == FindingSeverity.CRITICAL for m in metrics)
    assert any(m.severity == FindingSeverity.INFO for m in metrics)
    severities = [m.severity for m in metrics]
    assert severities == sorted(severities, key=_severity_rank)
