"""
Tests for evaluation/regression/models.py.

Covers Phase 3.3 §2.2.13 testing strategy:
  - Enum membership (each enum has exactly the specified members)
  - Default construction (every dataclass constructs with no args)
  - Frozen semantics (mutation raises FrozenInstanceError)
  - Optional fields (RegressionReport(version_diff=None) works)
  - List/Dict defaults (empty containers, per-instance isolation)
  - Field count (each model has exactly the specified fields — no extras,
    no omissions)
"""

from __future__ import annotations

from dataclasses import FrozenInstanceError, fields, is_dataclass
from enum import StrEnum

import pytest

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


# ======================================================================
# Enum membership
# ======================================================================


class TestDeltaDirection:
    def test_has_exactly_four_members(self) -> None:
        assert {m.name for m in DeltaDirection} == {
            "IMPROVED",
            "REGRESSED",
            "UNCHANGED",
            "NOT_COMPARABLE",
        }

    def test_values_are_lowercase_strings(self) -> None:
        assert DeltaDirection.IMPROVED.value == "improved"
        assert DeltaDirection.REGRESSED.value == "regressed"
        assert DeltaDirection.UNCHANGED.value == "unchanged"
        assert DeltaDirection.NOT_COMPARABLE.value == "not_comparable"

    def test_is_strenum(self) -> None:
        """StrEnum members are strings (serialization contract §3.3)."""
        assert isinstance(DeltaDirection.IMPROVED, str)
        assert DeltaDirection.IMPROVED == "improved"


class TestFindingSeverity:
    def test_has_exactly_three_members(self) -> None:
        assert {m.name for m in FindingSeverity} == {
            "CRITICAL",
            "WARNING",
            "INFO",
        }

    def test_values(self) -> None:
        assert FindingSeverity.CRITICAL.value == "critical"
        assert FindingSeverity.WARNING.value == "warning"
        assert FindingSeverity.INFO.value == "info"


class TestCompatibilityStatus:
    def test_has_exactly_three_members(self) -> None:
        assert {m.name for m in CompatibilityStatus} == {
            "COMPARABLE",
            "COMPARABLE_WITH_WARNINGS",
            "REJECTED",
        }

    def test_values(self) -> None:
        assert CompatibilityStatus.COMPARABLE.value == "comparable"
        assert (
            CompatibilityStatus.COMPARABLE_WITH_WARNINGS.value
            == "comparable_with_warnings"
        )
        assert CompatibilityStatus.REJECTED.value == "rejected"


class TestCompatibilitySeverity:
    def test_has_exactly_three_members(self) -> None:
        assert {m.name for m in CompatibilitySeverity} == {
            "HARD_FAILURE",
            "HARD_WARNING",
            "SOFT_WARNING",
        }

    def test_values(self) -> None:
        assert CompatibilitySeverity.HARD_FAILURE.value == "hard_failure"
        assert CompatibilitySeverity.HARD_WARNING.value == "hard_warning"
        assert CompatibilitySeverity.SOFT_WARNING.value == "soft_warning"


class TestComparisonMode:
    def test_has_exactly_three_members(self) -> None:
        assert {m.name for m in ComparisonMode} == {
            "SAME_VERSION",
            "CROSS_VERSION",
            "UNVERSIONED",
        }

    def test_values(self) -> None:
        assert ComparisonMode.SAME_VERSION.value == "same_version"
        assert ComparisonMode.CROSS_VERSION.value == "cross_version"
        assert ComparisonMode.UNVERSIONED.value == "unversioned"


def test_all_enums_are_strenum() -> None:
    """Every regression enum is a StrEnum (string-serialization contract)."""
    for enum_cls in (
        DeltaDirection,
        FindingSeverity,
        CompatibilityStatus,
        CompatibilitySeverity,
        ComparisonMode,
    ):
        assert issubclass(enum_cls, StrEnum)
        assert issubclass(enum_cls, str)


# ======================================================================
# Default construction & field count
# ======================================================================

# Expected field counts per Phase 3.3 §2.2.4 — guards against accidental
# addition or omission of model fields.
EXPECTED_FIELD_COUNTS = {
    MetricDelta: 14,
    CaseDelta: 13,
    CategoryDelta: 14,
    DifficultyDelta: 11,
    FailureBreakdownDelta: 10,
    CompatibilityIssue: 5,
    CompatibilityResult: 13,
    VersionDiff: 28,
    RegressionFinding: 8,
    RegressionSummary: 13,
    RegressionReport: 14,
}

ALL_DATACLASSES = list(EXPECTED_FIELD_COUNTS.keys())


@pytest.mark.parametrize("cls", ALL_DATACLASSES, ids=lambda c: c.__name__)
def test_dataclass_is_frozen(cls: type) -> None:
    """Every regression dataclass must be frozen (immutable)."""
    import dataclasses as dc
    params = dc.fields(cls)
    for f in params:
        assert f._field_type is dc._FIELD  # noqa: SLF001
    # Frozen check: constructing then mutating must raise.
    instance = cls()
    first_field = params[0].name
    with pytest.raises(FrozenInstanceError):
        setattr(instance, first_field, "mutated")


@pytest.mark.parametrize("cls", ALL_DATACLASSES, ids=lambda c: c.__name__)
def test_default_construction(cls: type) -> None:
    """Every dataclass constructs with no args (no TypeError)."""
    instance = cls()
    assert is_dataclass(instance)


@pytest.mark.parametrize(
    "cls,expected",
    [(cls, n) for cls, n in EXPECTED_FIELD_COUNTS.items()],
    ids=lambda x: x.__name__ if isinstance(x, type) else str(x),
)
def test_field_count(cls: type, expected: int) -> None:
    """Each model has exactly the specified number of fields."""
    actual = len(fields(cls))
    assert actual == expected, (
        f"{cls.__name__} has {actual} fields, expected {expected}. "
        f"Fields: {[f.name for f in fields(cls)]}"
    )


# ======================================================================
# List / Dict defaults — empty and per-instance isolated
# ======================================================================


@pytest.mark.parametrize(
    "cls,field_name",
    [
        (CaseDelta, "per_metric_deltas"),
        (FailureBreakdownDelta, "metric_failures_delta"),
        (CompatibilityResult, "issues"),
        (CompatibilityResult, "common_quality_metrics"),
        (CompatibilityResult, "common_diagnostic_metrics"),
        (CompatibilityResult, "excluded_quality_metrics"),
        (CompatibilityResult, "excluded_diagnostic_metrics"),
        (CompatibilityResult, "common_case_ids"),
        (VersionDiff, "common_case_ids"),
        (VersionDiff, "cases_only_in_a"),
        (VersionDiff, "cases_only_in_b"),
        (VersionDiff, "common_quality_metrics"),
        (VersionDiff, "common_diagnostic_metrics"),
        (VersionDiff, "excluded_metrics"),
        (VersionDiff, "metric_deltas"),
        (VersionDiff, "case_deltas"),
        (VersionDiff, "category_deltas"),
        (VersionDiff, "difficulty_deltas"),
        (VersionDiff, "compatibility_warnings"),
        (RegressionFinding, "evidence"),
        (RegressionFinding, "related_case_ids"),
        (RegressionSummary, "metrics_regressed"),
        (RegressionSummary, "metrics_improved"),
        (RegressionSummary, "metrics_unchanged"),
        (RegressionReport, "compatibility_warnings"),
        (RegressionReport, "findings"),
        (RegressionReport, "config_snapshot"),
        (RegressionReport, "metadata"),
    ],
    ids=lambda x: x if isinstance(x, str) else x.__name__,
)
def test_container_field_defaults_empty(cls: type, field_name: str) -> None:
    """Every List/Dict field defaults to an empty container."""
    instance = cls()
    value = getattr(instance, field_name)
    assert value == [] or value == {}, (
        f"{cls.__name__}.{field_name} default is {value!r}, expected [] or {{}}"
    )


def test_list_defaults_are_per_instance() -> None:
    """Default lists must not be shared across instances."""
    a = RegressionFinding()
    b = RegressionFinding()
    assert a.related_case_ids is not b.related_case_ids
    assert a.evidence is not b.evidence


def test_dict_defaults_are_per_instance() -> None:
    """Default dicts must not be shared across instances."""
    a = CaseDelta()
    b = CaseDelta()
    assert a.per_metric_deltas is not b.per_metric_deltas


def test_version_diff_failure_breakdown_default_is_fresh() -> None:
    """failure_breakdown_delta default is a fresh FailureBreakdownDelta."""
    a = VersionDiff()
    b = VersionDiff()
    assert a.failure_breakdown_delta is not b.failure_breakdown_delta


def test_regression_report_summary_default_is_fresh() -> None:
    """summary default is a fresh RegressionSummary."""
    a = RegressionReport()
    b = RegressionReport()
    assert a.summary is not b.summary


# ======================================================================
# Optional fields & enum defaults
# ======================================================================


class TestOptionalAndEnumDefaults:
    def test_version_diff_optional_fields_default_none(self) -> None:
        diff = VersionDiff()
        assert diff.benchmark_name is None
        assert diff.benchmark_version_a is None
        assert diff.benchmark_version_b is None

    def test_case_delta_optional_fields_default_none(self) -> None:
        delta = CaseDelta()
        assert delta.quality_score_a is None
        assert delta.quality_score_b is None
        assert delta.quality_delta is None
        assert delta.diagnostic_ok_a is None
        assert delta.diagnostic_ok_b is None
        assert delta.passed_a is None
        assert delta.passed_b is None

    def test_regression_report_version_diff_optional(self) -> None:
        """RegressionReport(version_diff=None) constructs successfully."""
        report = RegressionReport(version_diff=None)
        assert report.version_diff is None

    def test_regression_report_can_hold_version_diff(self) -> None:
        diff = VersionDiff(report_a_run_id="run-A", report_b_run_id="run-B")
        report = RegressionReport(version_diff=diff)
        assert report.version_diff is diff
        assert report.version_diff.report_a_run_id == "run-A"

    def test_direction_defaults_to_unchanged(self) -> None:
        assert MetricDelta().direction == DeltaDirection.UNCHANGED
        assert CaseDelta().direction == DeltaDirection.UNCHANGED
        assert CategoryDelta().direction == DeltaDirection.UNCHANGED
        assert DifficultyDelta().direction == DeltaDirection.UNCHANGED
        assert VersionDiff().comparison_mode == ComparisonMode.UNVERSIONED

    def test_finding_severity_defaults_to_info(self) -> None:
        assert RegressionFinding().severity == FindingSeverity.INFO

    def test_compatibility_result_defaults(self) -> None:
        result = CompatibilityResult()
        assert result.status == CompatibilityStatus.COMPARABLE
        assert result.comparison_mode == ComparisonMode.UNVERSIONED

    def test_regression_report_schema_version_default(self) -> None:
        assert RegressionReport().schema_version == "1.0"


# ======================================================================
# Construction with values
# ======================================================================


class TestConstructionWithValues:
    def test_metric_delta_full_construction(self) -> None:
        delta = MetricDelta(
            metric_name="warmth",
            category="quality",
            mean_a=0.72,
            mean_b=0.60,
            mean_delta=-0.12,
            direction=DeltaDirection.REGRESSED,
        )
        assert delta.metric_name == "warmth"
        assert delta.category == "quality"
        assert delta.mean_delta == -0.12
        assert delta.direction == DeltaDirection.REGRESSED

    def test_compatibility_issue_construction(self) -> None:
        issue = CompatibilityIssue(
            field="benchmark_name",
            severity=CompatibilitySeverity.HARD_FAILURE,
            message="Benchmark names differ",
            report_a_value="hope-v1",
            report_b_value="hope-v2",
        )
        assert issue.severity == CompatibilitySeverity.HARD_FAILURE
        assert issue.report_a_value == "hope-v1"

    def test_regression_finding_construction(self) -> None:
        finding = RegressionFinding(
            finding_id="F-001",
            severity=FindingSeverity.CRITICAL,
            direction=DeltaDirection.REGRESSED,
            category="metric",
            title="Warmth regressed",
            evidence={"mean_delta": -0.18},
            related_case_ids=["CASE-001", "CASE-002"],
        )
        assert finding.finding_id == "F-001"
        assert finding.severity == FindingSeverity.CRITICAL
        assert finding.related_case_ids == ["CASE-001", "CASE-002"]

    def test_regression_summary_construction(self) -> None:
        summary = RegressionSummary(
            overall_verdict="regressed",
            verdict_confidence="high",
            critical_count=2,
            warning_count=3,
            metrics_regressed=["warmth"],
        )
        assert summary.overall_verdict == "regressed"
        assert summary.critical_count == 2
        assert summary.metrics_regressed == ["warmth"]

    def test_version_diff_with_failure_breakdown(self) -> None:
        fb = FailureBreakdownDelta(api_error_delta=3)
        diff = VersionDiff(failure_breakdown_delta=fb)
        assert diff.failure_breakdown_delta.api_error_delta == 3


# ======================================================================
# Frozen behavior — explicit mutation attempts
# ======================================================================


class TestFrozenSemantics:
    def test_metric_delta_mutation_raises(self) -> None:
        delta = MetricDelta(metric_name="warmth")
        with pytest.raises(FrozenInstanceError):
            delta.mean_a = 0.5  # type: ignore[misc]

    def test_version_diff_mutation_raises(self) -> None:
        diff = VersionDiff()
        with pytest.raises(FrozenInstanceError):
            diff.report_a_run_id = "changed"  # type: ignore[misc]

    def test_regression_report_mutation_raises(self) -> None:
        report = RegressionReport()
        with pytest.raises(FrozenInstanceError):
            report.run_id = "changed"  # type: ignore[misc]

    def test_compatibility_result_mutation_raises(self) -> None:
        result = CompatibilityResult()
        with pytest.raises(FrozenInstanceError):
            result.status = CompatibilityStatus.REJECTED  # type: ignore[misc]

    def test_nested_frozen_isolation(self) -> None:
        """A frozen VersionDiff cannot have its nested delta mutated."""
        fb = FailureBreakdownDelta()
        diff = VersionDiff(failure_breakdown_delta=fb)
        with pytest.raises(FrozenInstanceError):
            diff.failure_breakdown_delta.api_error_delta = 5  # type: ignore[misc]
