"""
Tests for evaluation/regression/comparator.py.

Covers DM-3_DESIGN.md §12 test plan (56 tests):
    - Identity (T-01..T-04)
    - Scope (T-05..T-10)
    - Overall quality (T-11..T-12)
    - Metric deltas (T-13..T-19)
    - Case deltas — common (T-20..T-26)
    - Case deltas — asymmetric (T-27..T-28)
    - Case deltas — flags (T-29..T-31)
    - Case deltas — edge cases (T-32..T-34)
    - Category deltas (T-35..T-39)
    - Difficulty deltas (T-40..T-43)
    - Failure breakdown delta (T-44..T-47)
    - Rejected compatibility (T-48..T-49)
    - Warnings (T-50..T-51)
    - Integration / smoke (T-52..T-56)
"""

from __future__ import annotations

from typing import List, Optional, Tuple

import pytest

from evaluation.metrics.base import MetricScore
from evaluation.regression.comparator import compare_runs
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


# ======================================================================
# Test fixtures / helpers
# ======================================================================


def _make_report(
    *,
    run_id: str = "run-a",
    timestamp: str = "2025-01-01T00:00:00",
    benchmark_name: Optional[str] = "test_bench",
    benchmark_version: Optional[str] = "1.0.0",
    schema_version: str = "1.0",
    quality_aggregates: Optional[dict] = None,
    diagnostic_aggregates: Optional[dict] = None,
    quality_combined_mean: float = 0.8,
    quality_combined_stddev: float = 0.1,
    by_category: Optional[List[CategoryBreakdown]] = None,
    by_difficulty: Optional[List[DifficultyBreakdown]] = None,
    failure_breakdown: Optional[FailureBreakdown] = None,
    results: Optional[List[EvaluationResult]] = None,
    cases_total: int = 0,
    cases_run: int = 0,
    cases_errored: int = 0,
    cases_passed: int = 0,
    cases_failed: int = 0,
    metadata: Optional[dict] = None,
) -> RunReport:
    """Build a RunReport with sensible defaults for comparator tests."""
    return RunReport(
        run_id=run_id,
        timestamp=timestamp,
        benchmark_name=benchmark_name,
        benchmark_version=benchmark_version,
        schema_version=schema_version,
        quality_aggregates=quality_aggregates or {},
        diagnostic_aggregates=diagnostic_aggregates or {},
        quality_combined_mean=quality_combined_mean,
        quality_combined_stddev=quality_combined_stddev,
        by_category=by_category or [],
        by_difficulty=by_difficulty or [],
        failure_breakdown=failure_breakdown or FailureBreakdown(),
        results=results or [],
        cases_total=cases_total,
        cases_run=cases_run,
        cases_errored=cases_errored,
        cases_passed=cases_passed,
        cases_failed=cases_failed,
        metadata=metadata or {},
    )


def _make_result(
    *,
    case_id: str,
    quality_scores: Optional[dict] = None,
    diagnostic_scores: Optional[dict] = None,
    passed: Optional[bool] = None,
    execution_status: str = "ok",
    metadata: Optional[dict] = None,
) -> EvaluationResult:
    """Build an EvaluationResult with sensible defaults."""
    from evaluation.runner.models import ExecutionMetadata
    return EvaluationResult(
        case_id=case_id,
        execution=ExecutionMetadata(status=execution_status),
        diagnostic_scores=diagnostic_scores or {},
        quality_scores=quality_scores or {},
        passed=passed,
        metadata=metadata or {},
    )


def _make_compatibility_result(
    *,
    status: CompatibilityStatus = CompatibilityStatus.COMPARABLE,
    common_quality_metrics: Optional[List[str]] = None,
    common_diagnostic_metrics: Optional[List[str]] = None,
    excluded_quality_metrics: Optional[List[str]] = None,
    excluded_diagnostic_metrics: Optional[List[str]] = None,
    common_case_ids: Optional[List[str]] = None,
    case_count_a: int = 0,
    case_count_b: int = 0,
    common_case_count: int = 0,
    comparison_mode: ComparisonMode = ComparisonMode.SAME_VERSION,
    report_a_run_id: str = "run-a",
    report_b_run_id: str = "run-b",
    issues: Optional[List[CompatibilityIssue]] = None,
) -> CompatibilityResult:
    """Build a CompatibilityResult with sensible defaults."""
    return CompatibilityResult(
        status=status,
        issues=issues or [],
        common_quality_metrics=common_quality_metrics or [],
        common_diagnostic_metrics=common_diagnostic_metrics or [],
        excluded_quality_metrics=excluded_quality_metrics or [],
        excluded_diagnostic_metrics=excluded_diagnostic_metrics or [],
        common_case_ids=common_case_ids or [],
        case_count_a=case_count_a,
        case_count_b=case_count_b,
        common_case_count=common_case_count,
        comparison_mode=comparison_mode,
        report_a_run_id=report_a_run_id,
        report_b_run_id=report_b_run_id,
    )


def _score(
    name: str,
    score: float,
    *,
    category: str = "quality",
    passed: bool = True,
) -> MetricScore:
    """Shorthand to construct a MetricScore."""
    return MetricScore(
        metric_name=name,
        score=score,
        category=category,
        passed=passed,
    )


# ======================================================================
# Identity (T-01 .. T-04)
# ======================================================================


def test_identity_fields_populated() -> None:
    """T-01: run_ids, timestamps, benchmark info correctly set."""
    a = _make_report(run_id="A", timestamp="2025-01-01T00:00:00")
    b = _make_report(run_id="B", timestamp="2025-02-01T00:00:00")
    diff = compare_runs(a, b)
    assert diff.report_a_run_id == "A"
    assert diff.report_b_run_id == "B"
    assert diff.report_a_timestamp == "2025-01-01T00:00:00"
    assert diff.report_b_timestamp == "2025-02-01T00:00:00"
    assert diff.benchmark_name == "test_bench"
    assert diff.benchmark_version_a == "1.0.0"
    assert diff.benchmark_version_b == "1.0.0"


def test_comparison_mode_from_compatibility_result() -> None:
    """T-02: mode carried from CompatibilityResult."""
    a = _make_report(run_id="A")
    b = _make_report(run_id="B")
    comp = _make_compatibility_result(
        comparison_mode=ComparisonMode.CROSS_VERSION,
    )
    diff = compare_runs(a, b, comp)
    assert diff.comparison_mode == ComparisonMode.CROSS_VERSION


def test_comparison_mode_inferred_when_result_none() -> None:
    """T-03: mode correctly inferred when no comp_result."""
    a = _make_report(run_id="A", benchmark_name="bench", benchmark_version="1.0.0")
    b = _make_report(run_id="B", benchmark_name="bench", benchmark_version="1.0.0")
    diff = compare_runs(a, b)
    assert diff.comparison_mode == ComparisonMode.SAME_VERSION


def test_unversioned_reports() -> None:
    """T-04: both benchmark_name=None → UNVERSIONED."""
    a = _make_report(run_id="A", benchmark_name=None, benchmark_version=None)
    b = _make_report(run_id="B", benchmark_name=None, benchmark_version=None)
    diff = compare_runs(a, b)
    assert diff.comparison_mode == ComparisonMode.UNVERSIONED
    assert diff.benchmark_name is None


# ======================================================================
# Scope (T-05 .. T-10)
# ======================================================================


def test_common_case_ids() -> None:
    """T-05: intersection computed correctly."""
    a = _make_report(results=[
        _make_result(case_id="C1"),
        _make_result(case_id="C2"),
    ])
    b = _make_report(results=[
        _make_result(case_id="C2"),
        _make_result(case_id="C3"),
    ])
    diff = compare_runs(a, b)
    assert diff.common_case_ids == ["C2"]
    assert diff.cases_only_in_a == ["C1"]
    assert diff.cases_only_in_b == ["C3"]


def test_cases_only_in_a() -> None:
    """T-06: cases present only in baseline."""
    a = _make_report(results=[
        _make_result(case_id="A1"),
        _make_result(case_id="A2"),
        _make_result(case_id="COMMON"),
    ])
    b = _make_report(results=[_make_result(case_id="COMMON")])
    diff = compare_runs(a, b)
    assert diff.cases_only_in_a == ["A1", "A2"]
    assert diff.cases_only_in_b == []


def test_cases_only_in_b() -> None:
    """T-07: cases present only in current."""
    a = _make_report(results=[_make_result(case_id="COMMON")])
    b = _make_report(results=[
        _make_result(case_id="B1"),
        _make_result(case_id="B2"),
        _make_result(case_id="COMMON"),
    ])
    diff = compare_runs(a, b)
    assert diff.cases_only_in_b == ["B1", "B2"]
    assert diff.cases_only_in_a == []


def test_common_quality_metrics() -> None:
    """T-08: intersection of quality metric names."""
    a = _make_report(quality_aggregates={
        "warmth": MetricAggregate(),
        "reflection": MetricAggregate(),
    })
    b = _make_report(quality_aggregates={
        "warmth": MetricAggregate(),
        "empathy": MetricAggregate(),
    })
    diff = compare_runs(a, b)
    assert diff.common_quality_metrics == ["warmth"]


def test_common_diagnostic_metrics() -> None:
    """T-09: intersection of diagnostic metric names."""
    a = _make_report(diagnostic_aggregates={
        "state_accuracy": MetricAggregate(),
        "strategy_accuracy": MetricAggregate(),
    })
    b = _make_report(diagnostic_aggregates={
        "state_accuracy": MetricAggregate(),
        "tone_match": MetricAggregate(),
    })
    diff = compare_runs(a, b)
    assert diff.common_diagnostic_metrics == ["state_accuracy"]


def test_excluded_metrics() -> None:
    """T-10: union of non-overlapping quality + diagnostic."""
    a = _make_report(
        quality_aggregates={"warmth": MetricAggregate(), "reflection": MetricAggregate()},
        diagnostic_aggregates={"state_accuracy": MetricAggregate()},
    )
    b = _make_report(
        quality_aggregates={"warmth": MetricAggregate(), "empathy": MetricAggregate()},
        diagnostic_aggregates={"state_accuracy": MetricAggregate(), "tone_match": MetricAggregate()},
    )
    diff = compare_runs(a, b)
    # Symmetric difference: reflection (A-only), empathy (B-only),
    # tone_match (B-only diagnostic). Sorted alphabetically.
    assert diff.excluded_metrics == ["empathy", "reflection", "tone_match"]


# ======================================================================
# Overall Quality (T-11 .. T-12)
# ======================================================================


def test_overall_quality_deltas() -> None:
    """T-11: combined mean, stddev, pass_rate deltas."""
    a = _make_report(
        quality_combined_mean=0.7,
        quality_combined_stddev=0.1,
        cases_run=10,
        cases_errored=0,
        cases_passed=7,
    )
    b = _make_report(
        quality_combined_mean=0.85,
        quality_combined_stddev=0.08,
        cases_run=10,
        cases_errored=0,
        cases_passed=9,
    )
    diff = compare_runs(a, b)
    assert diff.quality_combined_mean_a == 0.7
    assert diff.quality_combined_mean_b == 0.85
    assert diff.quality_combined_mean_delta == pytest.approx(0.15)
    assert diff.quality_combined_stddev_a == 0.1
    assert diff.quality_combined_stddev_b == 0.08
    assert diff.overall_pass_rate_a == pytest.approx(0.7)
    assert diff.overall_pass_rate_b == pytest.approx(0.9)
    assert diff.overall_pass_rate_delta == pytest.approx(0.2)


def test_overall_pass_rate_zero_when_no_cases() -> None:
    """T-12: pass_rate 0.0 when cases_run=0."""
    a = _make_report(cases_run=0)
    b = _make_report(cases_run=0)
    diff = compare_runs(a, b)
    assert diff.overall_pass_rate_a == 0.0
    assert diff.overall_pass_rate_b == 0.0
    assert diff.overall_pass_rate_delta == 0.0


# ======================================================================
# Metric Deltas (T-13 .. T-19)
# ======================================================================


def test_metric_delta_improved() -> None:
    """T-13: positive mean_delta → IMPROVED."""
    a = _make_report(quality_aggregates={
        "warmth": MetricAggregate(mean=0.6, stddev=0.1, pass_rate=0.5, cases_scored=10),
    })
    b = _make_report(quality_aggregates={
        "warmth": MetricAggregate(mean=0.8, stddev=0.1, pass_rate=0.7, cases_scored=10),
    })
    diff = compare_runs(a, b, delta_tolerance=0.01)
    assert len(diff.metric_deltas) == 1
    md = diff.metric_deltas[0]
    assert md.metric_name == "warmth"
    assert md.direction == DeltaDirection.IMPROVED


def test_metric_delta_regressed() -> None:
    """T-14: negative mean_delta → REGRESSED."""
    a = _make_report(quality_aggregates={
        "warmth": MetricAggregate(mean=0.8, stddev=0.1, pass_rate=0.9, cases_scored=10),
    })
    b = _make_report(quality_aggregates={
        "warmth": MetricAggregate(mean=0.5, stddev=0.1, pass_rate=0.4, cases_scored=10),
    })
    diff = compare_runs(a, b, delta_tolerance=0.01)
    md = diff.metric_deltas[0]
    assert md.direction == DeltaDirection.REGRESSED


def test_metric_delta_unchanged_within_tolerance() -> None:
    """T-15: small delta → UNCHANGED."""
    a = _make_report(quality_aggregates={
        "warmth": MetricAggregate(mean=0.7, stddev=0.1, pass_rate=0.7, cases_scored=10),
    })
    b = _make_report(quality_aggregates={
        "warmth": MetricAggregate(mean=0.705, stddev=0.1, pass_rate=0.7, cases_scored=10),
    })
    diff = compare_runs(a, b, delta_tolerance=0.05)
    md = diff.metric_deltas[0]
    assert md.direction == DeltaDirection.UNCHANGED


def test_metric_delta_category_quality() -> None:
    """T-16: quality metrics get category="quality"."""
    a = _make_report(quality_aggregates={"warmth": MetricAggregate()})
    b = _make_report(quality_aggregates={"warmth": MetricAggregate()})
    diff = compare_runs(a, b)
    md = diff.metric_deltas[0]
    assert md.category == "quality"


def test_metric_delta_category_diagnostic() -> None:
    """T-17: diagnostic metrics get category="diagnostic"."""
    a = _make_report(diagnostic_aggregates={"state_accuracy": MetricAggregate()})
    b = _make_report(diagnostic_aggregates={"state_accuracy": MetricAggregate()})
    diff = compare_runs(a, b)
    md = diff.metric_deltas[0]
    assert md.category == "diagnostic"


def test_metric_delta_all_fields() -> None:
    """T-18: every MetricDelta field populated correctly."""
    a = _make_report(quality_aggregates={
        "warmth": MetricAggregate(mean=0.6, stddev=0.15, pass_rate=0.5, cases_scored=8),
    })
    b = _make_report(quality_aggregates={
        "warmth": MetricAggregate(mean=0.75, stddev=0.10, pass_rate=0.8, cases_scored=12),
    })
    diff = compare_runs(a, b, delta_tolerance=0.01)
    md = diff.metric_deltas[0]
    assert md.metric_name == "warmth"
    assert md.category == "quality"
    assert md.mean_a == 0.6
    assert md.mean_b == 0.75
    assert md.mean_delta == pytest.approx(0.15)
    assert md.stddev_a == 0.15
    assert md.stddev_b == 0.10
    assert md.stddev_delta == pytest.approx(-0.05)
    assert md.pass_rate_a == 0.5
    assert md.pass_rate_b == 0.8
    assert md.pass_rate_delta == pytest.approx(0.3)
    assert md.cases_scored_a == 8
    assert md.cases_scored_b == 12
    assert md.direction == DeltaDirection.IMPROVED


def test_no_metric_deltas_when_no_common_metrics() -> None:
    """T-19: empty list when no overlap."""
    a = _make_report(
        quality_aggregates={"warmth": MetricAggregate()},
        diagnostic_aggregates={"state_accuracy": MetricAggregate()},
    )
    b = _make_report(
        quality_aggregates={"empathy": MetricAggregate()},
        diagnostic_aggregates={"tone_match": MetricAggregate()},
    )
    diff = compare_runs(a, b)
    assert diff.metric_deltas == []


# ======================================================================
# Case Deltas — Common (T-20 .. T-26)
# ======================================================================


def test_case_delta_newly_failed() -> None:
    """T-20: passed T→F → REGRESSED, notable=True."""
    a = _make_report(results=[
        _make_result(case_id="C1", passed=True, quality_scores={
            "warmth": _score("warmth", 0.9),
        }),
    ])
    b = _make_report(results=[
        _make_result(case_id="C1", passed=False, quality_scores={
            "warmth": _score("warmth", 0.95),
        }),
    ])
    diff = compare_runs(a, b)
    cd = diff.case_deltas[0]
    assert cd.direction == DeltaDirection.REGRESSED
    assert cd.notable is True


def test_case_delta_recovered() -> None:
    """T-21: passed F→T → IMPROVED, notable=True."""
    a = _make_report(results=[
        _make_result(case_id="C1", passed=False, quality_scores={
            "warmth": _score("warmth", 0.2),
        }),
    ])
    b = _make_report(results=[
        _make_result(case_id="C1", passed=True, quality_scores={
            "warmth": _score("warmth", 0.3),
        }),
    ])
    diff = compare_runs(a, b)
    cd = diff.case_deltas[0]
    assert cd.direction == DeltaDirection.IMPROVED
    assert cd.notable is True


def test_case_delta_unchanged() -> None:
    """T-22: same pass status + small quality delta → UNCHANGED."""
    a = _make_report(results=[
        _make_result(case_id="C1", passed=True, quality_scores={
            "warmth": _score("warmth", 0.7),
        }),
    ])
    b = _make_report(results=[
        _make_result(case_id="C1", passed=True, quality_scores={
            "warmth": _score("warmth", 0.705),
        }),
    ])
    diff = compare_runs(a, b, delta_tolerance=0.05)
    cd = diff.case_deltas[0]
    assert cd.direction == DeltaDirection.UNCHANGED
    assert cd.notable is False


def test_case_delta_quality_regression() -> None:
    """T-23: same pass, quality drop > tolerance → REGRESSED."""
    a = _make_report(results=[
        _make_result(case_id="C1", passed=True, quality_scores={
            "warmth": _score("warmth", 0.9),
        }),
    ])
    b = _make_report(results=[
        _make_result(case_id="C1", passed=True, quality_scores={
            "warmth": _score("warmth", 0.5),
        }),
    ])
    diff = compare_runs(a, b, delta_tolerance=0.01)
    cd = diff.case_deltas[0]
    assert cd.direction == DeltaDirection.REGRESSED
    assert cd.notable is True


def test_case_delta_quality_improvement() -> None:
    """T-24: same pass, quality gain > tolerance → IMPROVED."""
    a = _make_report(results=[
        _make_result(case_id="C1", passed=True, quality_scores={
            "warmth": _score("warmth", 0.5),
        }),
    ])
    b = _make_report(results=[
        _make_result(case_id="C1", passed=True, quality_scores={
            "warmth": _score("warmth", 0.9),
        }),
    ])
    diff = compare_runs(a, b, delta_tolerance=0.01)
    cd = diff.case_deltas[0]
    assert cd.direction == DeltaDirection.IMPROVED
    assert cd.notable is True


def test_case_delta_per_metric_deltas() -> None:
    """T-25: per_metric_deltas dict populated correctly."""
    a = _make_report(results=[
        _make_result(case_id="C1", quality_scores={
            "warmth": _score("warmth", 0.6),
            "reflection": _score("reflection", 0.7),
        }),
    ])
    b = _make_report(results=[
        _make_result(case_id="C1", quality_scores={
            "warmth": _score("warmth", 0.8),
            "reflection": _score("reflection", 0.65),
        }),
    ])
    a.quality_aggregates = {"warmth": MetricAggregate(), "reflection": MetricAggregate()}
    b.quality_aggregates = {"warmth": MetricAggregate(), "reflection": MetricAggregate()}
    diff = compare_runs(a, b, delta_tolerance=0.01)
    cd = diff.case_deltas[0]
    assert cd.per_metric_deltas["warmth"] == pytest.approx(0.2)
    assert cd.per_metric_deltas["reflection"] == pytest.approx(-0.05)


def test_case_delta_category_difficulty_from_metadata() -> None:
    """T-26: category/difficulty extracted from result metadata."""
    a = _make_report(results=[
        _make_result(
            case_id="C1",
            metadata={"category": "Everyday Venting", "difficulty": "Hard"},
            quality_scores={"warmth": _score("warmth", 0.8)},
        ),
    ])
    b = _make_report(results=[
        _make_result(
            case_id="C1",
            metadata={"category": "Everyday Venting", "difficulty": "Hard"},
            quality_scores={"warmth": _score("warmth", 0.85)},
        ),
    ])
    diff = compare_runs(a, b, delta_tolerance=0.01)
    cd = diff.case_deltas[0]
    assert cd.category == "Everyday Venting"
    assert cd.difficulty == "Hard"


# ======================================================================
# Case Deltas — Asymmetric (T-27 .. T-28)
# ======================================================================


def test_case_delta_only_in_a() -> None:
    """T-27: NOT_COMPARABLE, notable=True, b scores None."""
    a = _make_report(results=[
        _make_result(case_id="C1", passed=True, quality_scores={
            "warmth": _score("warmth", 0.8),
        }),
    ])
    b = _make_report(results=[])
    diff = compare_runs(a, b)
    cd = diff.case_deltas[0]
    assert cd.case_id == "C1"
    assert cd.direction == DeltaDirection.NOT_COMPARABLE
    assert cd.notable is True
    assert cd.quality_score_b is None
    assert cd.diagnostic_ok_b is None
    assert cd.passed_b is None
    assert cd.quality_delta is None


def test_case_delta_only_in_b() -> None:
    """T-28: NOT_COMPARABLE, notable=True, a scores None."""
    a = _make_report(results=[])
    b = _make_report(results=[
        _make_result(case_id="C1", passed=True, quality_scores={
            "warmth": _score("warmth", 0.8),
        }),
    ])
    diff = compare_runs(a, b)
    cd = diff.case_deltas[0]
    assert cd.case_id == "C1"
    assert cd.direction == DeltaDirection.NOT_COMPARABLE
    assert cd.notable is True
    assert cd.quality_score_a is None
    assert cd.diagnostic_ok_a is None
    assert cd.passed_a is None
    assert cd.quality_delta is None


# ======================================================================
# Case Deltas — Flags (T-29 .. T-31)
# ======================================================================


def test_include_cases_false() -> None:
    """T-29: empty case_deltas when include_cases=False."""
    a = _make_report(results=[_make_result(case_id="C1", passed=True)])
    b = _make_report(results=[_make_result(case_id="C1", passed=True)])
    diff = compare_runs(a, b, include_cases=False)
    assert diff.case_deltas == []
    # Other sections still computed
    assert diff.common_case_ids == ["C1"]


def test_max_case_deltas_truncation() -> None:
    """T-30: list truncated, notable cases first."""
    # Build 5 common cases. Mark case C3 as a regression (notable).
    a_results = []
    b_results = []
    for i in range(5):
        cid = f"C{i}"
        a_results.append(_make_result(
            case_id=cid,
            passed=True,
            quality_scores={"warmth": _score("warmth", 0.9 if i != 3 else 0.5)},
        ))
        b_results.append(_make_result(
            case_id=cid,
            passed=True,
            quality_scores={"warmth": _score("warmth", 0.9 if i != 3 else 0.1)},
        ))
    a = _make_report(results=a_results, quality_aggregates={"warmth": MetricAggregate()})
    b = _make_report(results=b_results, quality_aggregates={"warmth": MetricAggregate()})
    diff = compare_runs(a, b, delta_tolerance=0.01, max_case_deltas=2)
    assert len(diff.case_deltas) == 2
    # C3 should be first (notable due to regression)
    assert diff.case_deltas[0].case_id == "C3"
    assert diff.case_deltas[0].notable is True


def test_max_case_deltas_none_no_truncation() -> None:
    """T-31: None means no cap."""
    a_results = []
    b_results = []
    for i in range(10):
        cid = f"C{i}"
        a_results.append(_make_result(case_id=cid, passed=True))
        b_results.append(_make_result(case_id=cid, passed=True))
    a = _make_report(results=a_results)
    b = _make_report(results=b_results)
    diff = compare_runs(a, b, max_case_deltas=None)
    assert len(diff.case_deltas) == 10


# ======================================================================
# Case Deltas — Edge Cases (T-32 .. T-34)
# ======================================================================


def test_case_delta_errored_case_none_scores() -> None:
    """T-32: errored case → quality_score=None, delta=None."""
    # An errored case has no quality scores → quality_score is None.
    a = _make_report(results=[
        _make_result(case_id="C1", execution_status="error", passed=None),
    ])
    b = _make_report(results=[
        _make_result(case_id="C1", execution_status="error", passed=None),
    ])
    diff = compare_runs(a, b)
    cd = diff.case_deltas[0]
    assert cd.quality_score_a is None
    assert cd.quality_score_b is None
    assert cd.quality_delta is None
    assert cd.direction == DeltaDirection.UNCHANGED
    assert cd.notable is False


def test_case_delta_none_passed() -> None:
    """T-33: passed=None → direction from quality delta."""
    a = _make_report(results=[
        _make_result(case_id="C1", passed=None, quality_scores={
            "warmth": _score("warmth", 0.5),
        }),
    ])
    b = _make_report(results=[
        _make_result(case_id="C1", passed=None, quality_scores={
            "warmth": _score("warmth", 0.9),
        }),
    ])
    diff = compare_runs(a, b, delta_tolerance=0.01)
    cd = diff.case_deltas[0]
    assert cd.direction == DeltaDirection.IMPROVED
    assert cd.notable is True


def test_case_delta_missing_per_metric_on_one_side() -> None:
    """T-34: metric only scored in one result → omitted from per_metric_deltas."""
    a = _make_report(
        results=[
            _make_result(case_id="C1", quality_scores={
                "warmth": _score("warmth", 0.5),
                "reflection": _score("reflection", 0.6),
            }),
        ],
        quality_aggregates={"warmth": MetricAggregate(), "reflection": MetricAggregate()},
    )
    b = _make_report(
        results=[
            _make_result(case_id="C1", quality_scores={
                "warmth": _score("warmth", 0.8),
                # reflection intentionally missing on B side
            }),
        ],
        quality_aggregates={"warmth": MetricAggregate(), "reflection": MetricAggregate()},
    )
    diff = compare_runs(a, b, delta_tolerance=0.01)
    cd = diff.case_deltas[0]
    assert "warmth" in cd.per_metric_deltas
    assert "reflection" not in cd.per_metric_deltas


# ======================================================================
# Category Deltas (T-35 .. T-39)
# ======================================================================


def test_category_deltas_all_fields() -> None:
    """T-35: every CategoryDelta field populated."""
    a = _make_report(by_category=[
        CategoryBreakdown(category="Everyday", count=5, pass_rate=0.8, quality_mean=0.7, diagnostic_pass_rate=0.9),
    ])
    b = _make_report(by_category=[
        CategoryBreakdown(category="Everyday", count=7, pass_rate=0.85, quality_mean=0.75, diagnostic_pass_rate=0.95),
    ])
    diff = compare_runs(a, b, delta_tolerance=0.01)
    assert len(diff.category_deltas) == 1
    cd = diff.category_deltas[0]
    assert cd.category == "Everyday"
    assert cd.count_a == 5
    assert cd.count_b == 7
    assert cd.common_count == 5
    assert cd.pass_rate_a == pytest.approx(0.8)
    assert cd.pass_rate_b == pytest.approx(0.85)
    assert cd.pass_rate_delta == pytest.approx(0.05)
    assert cd.quality_mean_a == pytest.approx(0.7)
    assert cd.quality_mean_b == pytest.approx(0.75)
    assert cd.quality_mean_delta == pytest.approx(0.05)
    assert cd.diagnostic_pass_rate_a == pytest.approx(0.9)
    assert cd.diagnostic_pass_rate_b == pytest.approx(0.95)
    assert cd.diagnostic_pass_rate_delta == pytest.approx(0.05)
    assert cd.direction == DeltaDirection.IMPROVED


def test_category_delta_direction_from_quality_mean() -> None:
    """T-36: direction derived from quality_mean_delta."""
    a = _make_report(by_category=[
        CategoryBreakdown(category="X", quality_mean=0.6),
    ])
    b = _make_report(by_category=[
        CategoryBreakdown(category="X", quality_mean=0.4),
    ])
    diff = compare_runs(a, b, delta_tolerance=0.01)
    cd = diff.category_deltas[0]
    assert cd.direction == DeltaDirection.REGRESSED


def test_category_only_in_one_report() -> None:
    """T-37: NOT_COMPARABLE, missing side zeros."""
    a = _make_report(by_category=[
        CategoryBreakdown(category="OnlyA", count=3, pass_rate=0.5, quality_mean=0.6, diagnostic_pass_rate=0.4),
    ])
    b = _make_report(by_category=[])
    diff = compare_runs(a, b, delta_tolerance=0.01)
    assert len(diff.category_deltas) == 1
    cd = diff.category_deltas[0]
    assert cd.category == "OnlyA"
    assert cd.count_a == 3
    assert cd.count_b == 0
    assert cd.common_count == 0
    assert cd.pass_rate_b == 0.0
    assert cd.quality_mean_b == 0.0
    assert cd.diagnostic_pass_rate_b == 0.0
    assert cd.direction == DeltaDirection.NOT_COMPARABLE


def test_category_common_count_is_min() -> None:
    """T-38: common_count = min(count_a, count_b)."""
    a = _make_report(by_category=[
        CategoryBreakdown(category="X", count=10),
    ])
    b = _make_report(by_category=[
        CategoryBreakdown(category="X", count=4),
    ])
    diff = compare_runs(a, b, delta_tolerance=0.01)
    cd = diff.category_deltas[0]
    assert cd.common_count == 4


def test_category_deltas_empty_when_no_categories() -> None:
    """T-39: empty list for empty by_category."""
    a = _make_report(by_category=[])
    b = _make_report(by_category=[])
    diff = compare_runs(a, b)
    assert diff.category_deltas == []


# ======================================================================
# Difficulty Deltas (T-40 .. T-43)
# ======================================================================


def test_difficulty_deltas_all_fields() -> None:
    """T-40: every DifficultyDelta field populated."""
    a = _make_report(by_difficulty=[
        DifficultyBreakdown(difficulty="Hard", count=5, pass_rate=0.6, quality_mean=0.7),
    ])
    b = _make_report(by_difficulty=[
        DifficultyBreakdown(difficulty="Hard", count=6, pass_rate=0.7, quality_mean=0.75),
    ])
    diff = compare_runs(a, b, delta_tolerance=0.01)
    assert len(diff.difficulty_deltas) == 1
    dd = diff.difficulty_deltas[0]
    assert dd.difficulty == "Hard"
    assert dd.count_a == 5
    assert dd.count_b == 6
    assert dd.common_count == 5
    assert dd.pass_rate_a == pytest.approx(0.6)
    assert dd.pass_rate_b == pytest.approx(0.7)
    assert dd.pass_rate_delta == pytest.approx(0.1)
    assert dd.quality_mean_a == pytest.approx(0.7)
    assert dd.quality_mean_b == pytest.approx(0.75)
    assert dd.quality_mean_delta == pytest.approx(0.05)
    assert dd.direction == DeltaDirection.IMPROVED


def test_difficulty_delta_direction() -> None:
    """T-41: direction from quality_mean_delta."""
    a = _make_report(by_difficulty=[
        DifficultyBreakdown(difficulty="Easy", quality_mean=0.9),
    ])
    b = _make_report(by_difficulty=[
        DifficultyBreakdown(difficulty="Easy", quality_mean=0.7),
    ])
    diff = compare_runs(a, b, delta_tolerance=0.01)
    dd = diff.difficulty_deltas[0]
    assert dd.direction == DeltaDirection.REGRESSED


def test_difficulty_only_in_one_report() -> None:
    """T-42: NOT_COMPARABLE, missing side zeros."""
    a = _make_report(by_difficulty=[])
    b = _make_report(by_difficulty=[
        DifficultyBreakdown(difficulty="Expert", count=2, pass_rate=0.5, quality_mean=0.4),
    ])
    diff = compare_runs(a, b, delta_tolerance=0.01)
    assert len(diff.difficulty_deltas) == 1
    dd = diff.difficulty_deltas[0]
    assert dd.difficulty == "Expert"
    assert dd.count_a == 0
    assert dd.count_b == 2
    assert dd.common_count == 0
    assert dd.pass_rate_a == 0.0
    assert dd.quality_mean_a == 0.0
    assert dd.direction == DeltaDirection.NOT_COMPARABLE


def test_difficulty_all_four_levels() -> None:
    """T-43: Easy/Medium/Hard/Expert all handled."""
    a = _make_report(by_difficulty=[
        DifficultyBreakdown(difficulty="Easy", count=4, pass_rate=1.0, quality_mean=0.95),
        DifficultyBreakdown(difficulty="Medium", count=6, pass_rate=0.8, quality_mean=0.8),
        DifficultyBreakdown(difficulty="Hard", count=3, pass_rate=0.5, quality_mean=0.6),
        DifficultyBreakdown(difficulty="Expert", count=2, pass_rate=0.3, quality_mean=0.4),
    ])
    b = _make_report(by_difficulty=[
        DifficultyBreakdown(difficulty="Easy", count=4, pass_rate=1.0, quality_mean=0.95),
        DifficultyBreakdown(difficulty="Medium", count=6, pass_rate=0.8, quality_mean=0.8),
        DifficultyBreakdown(difficulty="Hard", count=3, pass_rate=0.5, quality_mean=0.6),
        DifficultyBreakdown(difficulty="Expert", count=2, pass_rate=0.3, quality_mean=0.4),
    ])
    diff = compare_runs(a, b, delta_tolerance=0.01)
    difficulties = {dd.difficulty for dd in diff.difficulty_deltas}
    assert difficulties == {"Easy", "Medium", "Hard", "Expert"}


# ======================================================================
# Failure Breakdown Delta (T-44 .. T-47)
# ======================================================================


def test_failure_breakdown_all_fields() -> None:
    """T-44: every FailureBreakdownDelta field."""
    a = _make_report(failure_breakdown=FailureBreakdown(
        quality_below_threshold=3,
        metric_failures={"warmth": 2, "reflection": 1},
        diagnostic_misaligned=4,
        api_error=1,
    ))
    b = _make_report(failure_breakdown=FailureBreakdown(
        quality_below_threshold=5,
        metric_failures={"warmth": 1, "reflection": 3},
        diagnostic_misaligned=2,
        api_error=4,
    ))
    diff = compare_runs(a, b)
    fbd = diff.failure_breakdown_delta
    assert fbd.quality_below_threshold_a == 3
    assert fbd.quality_below_threshold_b == 5
    assert fbd.quality_below_threshold_delta == 2
    assert fbd.diagnostic_misaligned_a == 4
    assert fbd.diagnostic_misaligned_b == 2
    assert fbd.diagnostic_misaligned_delta == -2
    assert fbd.api_error_a == 1
    assert fbd.api_error_b == 4
    assert fbd.api_error_delta == 3


def test_failure_breakdown_metric_failures_merge() -> None:
    """T-45: union of metric names; missing=0."""
    a = _make_report(failure_breakdown=FailureBreakdown(
        metric_failures={"warmth": 2, "only_a": 1},
    ))
    b = _make_report(failure_breakdown=FailureBreakdown(
        metric_failures={"warmth": 5, "only_b": 3},
    ))
    diff = compare_runs(a, b)
    fbd = diff.failure_breakdown_delta
    assert fbd.metric_failures_delta == {
        "only_a": -1,
        "only_b": 3,
        "warmth": 3,
    }


def test_failure_breakdown_deltas_correct_sign() -> None:
    """T-46: B-A, positive = increase in failures."""
    a = _make_report(failure_breakdown=FailureBreakdown(
        quality_below_threshold=5,
        diagnostic_misaligned=3,
        api_error=2,
    ))
    b = _make_report(failure_breakdown=FailureBreakdown(
        quality_below_threshold=2,
        diagnostic_misaligned=4,
        api_error=0,
    ))
    diff = compare_runs(a, b)
    fbd = diff.failure_breakdown_delta
    assert fbd.quality_below_threshold_delta == -3  # decrease → negative
    assert fbd.diagnostic_misaligned_delta == 1     # increase → positive
    assert fbd.api_error_delta == -2                # decrease → negative


def test_failure_breakdown_empty_metric_failures() -> None:
    """T-47: empty dict handled."""
    a = _make_report(failure_breakdown=FailureBreakdown(metric_failures={}))
    b = _make_report(failure_breakdown=FailureBreakdown(metric_failures={}))
    diff = compare_runs(a, b)
    fbd = diff.failure_breakdown_delta
    assert fbd.metric_failures_delta == {}


# ======================================================================
# Rejected Compatibility (T-48 .. T-49)
# ======================================================================


def test_rejected_compatibility_short_circuit() -> None:
    """T-48: REJECTED → identity only, empty deltas."""
    a = _make_report(run_id="A", benchmark_name="bench", benchmark_version="1.0.0")
    b = _make_report(run_id="B", benchmark_name="bench", benchmark_version="1.0.0")
    comp = _make_compatibility_result(
        status=CompatibilityStatus.REJECTED,
        common_case_ids=["C1"],
        common_quality_metrics=["warmth"],
        comparison_mode=ComparisonMode.SAME_VERSION,
    )
    diff = compare_runs(a, b, comp)
    # Identity populated
    assert diff.report_a_run_id == "A"
    assert diff.report_b_run_id == "B"
    # Scope populated
    assert diff.common_case_ids == ["C1"]
    assert diff.common_quality_metrics == ["warmth"]
    # Overall quality zeroed
    assert diff.quality_combined_mean_a == 0.0
    assert diff.quality_combined_mean_b == 0.0
    assert diff.quality_combined_mean_delta == 0.0
    # All delta lists empty
    assert diff.metric_deltas == []
    assert diff.case_deltas == []
    assert diff.category_deltas == []
    assert diff.difficulty_deltas == []
    assert diff.failure_breakdown_delta == FailureBreakdownDelta()


def test_rejected_compatibility_warnings_carried() -> None:
    """T-49: warnings from comp_result carried forward."""
    a = _make_report(run_id="A")
    b = _make_report(run_id="B")
    comp = _make_compatibility_result(
        status=CompatibilityStatus.REJECTED,
        issues=[
            CompatibilityIssue(
                field="benchmark_version",
                severity=CompatibilitySeverity.HARD_FAILURE,
                message="Major version mismatch",
            ),
            CompatibilityIssue(
                field="case_count",
                severity=CompatibilitySeverity.SOFT_WARNING,
                message="Case count differs",
            ),
        ],
    )
    diff = compare_runs(a, b, comp)
    # HARD_FAILURE messages are filtered out; SOFT_WARNING carried forward.
    assert "Case count differs" in diff.compatibility_warnings
    assert "Major version mismatch" not in diff.compatibility_warnings


# ======================================================================
# Warnings (T-50 .. T-51)
# ======================================================================


def test_warnings_extracted_from_comp_result() -> None:
    """T-50: non-HARD_FAILURE messages → compatibility_warnings."""
    a = _make_report()
    b = _make_report()
    comp = _make_compatibility_result(
        status=CompatibilityStatus.COMPARABLE_WITH_WARNINGS,
        issues=[
            CompatibilityIssue(
                field="schema_version",
                severity=CompatibilitySeverity.SOFT_WARNING,
                message="Minor schema version difference",
            ),
            CompatibilityIssue(
                field="thresholds",
                severity=CompatibilitySeverity.HARD_WARNING,
                message="Threshold drift detected",
            ),
            CompatibilityIssue(
                field="benchmark_version",
                severity=CompatibilitySeverity.HARD_FAILURE,
                message="Should be filtered out",
            ),
        ],
    )
    diff = compare_runs(a, b, comp)
    assert "Minor schema version difference" in diff.compatibility_warnings
    assert "Threshold drift detected" in diff.compatibility_warnings
    assert "Should be filtered out" not in diff.compatibility_warnings


def test_warnings_empty_when_no_comp_result() -> None:
    """T-51: None comp_result → empty warnings."""
    a = _make_report()
    b = _make_report()
    diff = compare_runs(a, b)
    assert diff.compatibility_warnings == []


# ======================================================================
# Integration / Smoke (T-52 .. T-56)
# ======================================================================


def test_full_comparison_produces_valid_versiondiff() -> None:
    """T-52: end-to-end: two realistic reports → complete VersionDiff."""
    a = _make_report(
        run_id="run-A",
        timestamp="2025-01-01T00:00:00",
        benchmark_name="bench",
        benchmark_version="1.0.0",
        quality_aggregates={
            "warmth": MetricAggregate(mean=0.6, stddev=0.1, pass_rate=0.5, cases_scored=10),
        },
        diagnostic_aggregates={
            "state_accuracy": MetricAggregate(mean=0.8, stddev=0.05, pass_rate=0.9, cases_scored=10),
        },
        quality_combined_mean=0.6,
        quality_combined_stddev=0.1,
        cases_run=10,
        cases_passed=5,
        by_category=[
            CategoryBreakdown(category="Everyday", count=5, pass_rate=0.6, quality_mean=0.6, diagnostic_pass_rate=0.8),
        ],
        by_difficulty=[
            DifficultyBreakdown(difficulty="Easy", count=3, pass_rate=1.0, quality_mean=0.9),
        ],
        failure_breakdown=FailureBreakdown(
            quality_below_threshold=5,
            metric_failures={"warmth": 3},
            diagnostic_misaligned=2,
            api_error=1,
        ),
        results=[
            _make_result(
                case_id="C1",
                passed=True,
                metadata={"category": "Everyday", "difficulty": "Easy"},
                quality_scores={"warmth": _score("warmth", 0.7)},
                diagnostic_scores={"state_accuracy": _score("state_accuracy", 0.9, category="diagnostic")},
            ),
        ],
    )
    b = _make_report(
        run_id="run-B",
        timestamp="2025-02-01T00:00:00",
        benchmark_name="bench",
        benchmark_version="1.0.0",
        quality_aggregates={
            "warmth": MetricAggregate(mean=0.75, stddev=0.08, pass_rate=0.8, cases_scored=10),
        },
        diagnostic_aggregates={
            "state_accuracy": MetricAggregate(mean=0.85, stddev=0.04, pass_rate=0.95, cases_scored=10),
        },
        quality_combined_mean=0.75,
        quality_combined_stddev=0.08,
        cases_run=10,
        cases_passed=8,
        by_category=[
            CategoryBreakdown(category="Everyday", count=5, pass_rate=0.8, quality_mean=0.75, diagnostic_pass_rate=0.9),
        ],
        by_difficulty=[
            DifficultyBreakdown(difficulty="Easy", count=3, pass_rate=1.0, quality_mean=0.95),
        ],
        failure_breakdown=FailureBreakdown(
            quality_below_threshold=2,
            metric_failures={"warmth": 1},
            diagnostic_misaligned=1,
            api_error=0,
        ),
        results=[
            _make_result(
                case_id="C1",
                passed=True,
                metadata={"category": "Everyday", "difficulty": "Easy"},
                quality_scores={"warmth": _score("warmth", 0.85)},
                diagnostic_scores={"state_accuracy": _score("state_accuracy", 0.95, category="diagnostic")},
            ),
        ],
    )
    diff = compare_runs(a, b, delta_tolerance=0.01)

    # Identity
    assert diff.report_a_run_id == "run-A"
    assert diff.report_b_run_id == "run-B"
    assert diff.benchmark_name == "bench"
    assert diff.comparison_mode == ComparisonMode.SAME_VERSION

    # Scope
    assert diff.common_case_ids == ["C1"]
    assert diff.common_quality_metrics == ["warmth"]
    assert diff.common_diagnostic_metrics == ["state_accuracy"]

    # Overall quality
    assert diff.quality_combined_mean_delta == pytest.approx(0.15)

    # Metric deltas
    assert len(diff.metric_deltas) == 2
    metric_names = {md.metric_name for md in diff.metric_deltas}
    assert metric_names == {"warmth", "state_accuracy"}

    # Case deltas
    assert len(diff.case_deltas) == 1
    assert diff.case_deltas[0].case_id == "C1"

    # Category deltas
    assert len(diff.category_deltas) == 1
    assert diff.category_deltas[0].category == "Everyday"

    # Difficulty deltas
    assert len(diff.difficulty_deltas) == 1
    assert diff.difficulty_deltas[0].difficulty == "Easy"

    # Failure breakdown
    assert diff.failure_breakdown_delta.quality_below_threshold_delta == -3


def test_empty_reports() -> None:
    """T-53: 0 results in both → valid, non-crashing VersionDiff."""
    a = _make_report(results=[], cases_run=0)
    b = _make_report(results=[], cases_run=0)
    diff = compare_runs(a, b)
    assert diff.common_case_ids == []
    assert diff.cases_only_in_a == []
    assert diff.cases_only_in_b == []
    assert diff.case_deltas == []
    assert diff.metric_deltas == []
    assert diff.category_deltas == []
    assert diff.difficulty_deltas == []
    assert diff.failure_breakdown_delta == FailureBreakdownDelta()


def test_single_result_each() -> None:
    """T-54: 1 result each → correct single CaseDelta."""
    a = _make_report(results=[
        _make_result(case_id="C1", passed=True, quality_scores={
            "warmth": _score("warmth", 0.8),
        }),
    ])
    b = _make_report(results=[
        _make_result(case_id="C1", passed=True, quality_scores={
            "warmth": _score("warmth", 0.9),
        }),
    ])
    diff = compare_runs(a, b, delta_tolerance=0.01)
    assert len(diff.case_deltas) == 1
    cd = diff.case_deltas[0]
    assert cd.case_id == "C1"
    assert cd.direction == DeltaDirection.IMPROVED


def test_no_common_cases_no_common_metrics() -> None:
    """T-55: degenerate but valid comparison."""
    a = _make_report(
        results=[_make_result(case_id="A1", quality_scores={"warmth": _score("warmth", 0.7)})],
        quality_aggregates={"warmth": MetricAggregate()},
    )
    b = _make_report(
        results=[_make_result(case_id="B1", quality_scores={"empathy": _score("empathy", 0.8)})],
        quality_aggregates={"empathy": MetricAggregate()},
    )
    diff = compare_runs(a, b)
    assert diff.common_case_ids == []
    assert diff.cases_only_in_a == ["A1"]
    assert diff.cases_only_in_b == ["B1"]
    assert diff.common_quality_metrics == []
    assert diff.excluded_metrics == ["empathy", "warmth"]
    assert diff.metric_deltas == []
    # Two NOT_COMPARABLE case deltas
    assert len(diff.case_deltas) == 2
    for cd in diff.case_deltas:
        assert cd.direction == DeltaDirection.NOT_COMPARABLE
        assert cd.notable is True


def test_compare_runs_default_parameters() -> None:
    """T-56: compare_runs works with only the two required args."""
    a = _make_report(results=[_make_result(case_id="C1", passed=True)])
    b = _make_report(results=[_make_result(case_id="C1", passed=True)])
    diff = compare_runs(a, b)
    assert isinstance(diff, VersionDiff)
    assert diff.common_case_ids == ["C1"]
