"""
Tests for evaluation/regression/compatibility.py.

Covers Phase 3.3 §2.4.13 testing strategy:
  - Gate 1 (Identity):    name/version compatibility
  - Gate 2 (Integrity):   content-hash verification + dry-run
  - Gate 3 (Schema):      schema_version major/minor
  - Gate 4 (Metrics):     overlapping metric coverage
  - Gate 5 (Configuration): case counts, thresholds, dataset path
  - Mode detection:       SAME_VERSION / CROSS_VERSION / UNVERSIONED
  - Integration:          full validate() status derivation + field
                          population
"""

from __future__ import annotations

from typing import Optional, Tuple

import pytest

from evaluation.regression.compatibility import CompatibilityValidator
from evaluation.regression.models import (
    ComparisonMode,
    CompatibilityResult,
    CompatibilitySeverity,
    CompatibilityStatus,
)
from evaluation.runner.models import EvaluationResult, MetricAggregate, RunReport


# ======================================================================
# Test fixtures / helpers
# ======================================================================


def _make_report(
    *,
    run_id: str = "run-a",
    benchmark_name: Optional[str] = "bench",
    benchmark_version: Optional[str] = "1.0.0",
    content_hash_verified: Optional[bool] = True,
    content_hash: Optional[str] = "hash-1",
    schema_version: str = "1.0",
    cases_total: int = 10,
    cases_errored: int = 0,
    dataset_path: str = "",
    quality_metrics: Tuple[str, ...] = ("warmth", "reflection_depth"),
    diagnostic_metrics: Tuple[str, ...] = ("state_accuracy",),
    case_ids: Tuple[str, ...] = ("CASE-1", "CASE-2"),
    runner_config: Optional[dict] = None,
) -> RunReport:
    """Build a RunReport with sensible defaults for compatibility tests."""
    quality_aggregates = {
        name: MetricAggregate(cases_scored=1) for name in quality_metrics
    }
    diagnostic_aggregates = {
        name: MetricAggregate(cases_scored=1) for name in diagnostic_metrics
    }
    results = [EvaluationResult(case_id=cid) for cid in case_ids]
    metadata: dict = {}
    if runner_config is not None:
        metadata["runner_config"] = runner_config
    return RunReport(
        run_id=run_id,
        benchmark_name=benchmark_name,
        benchmark_version=benchmark_version,
        content_hash_verified=content_hash_verified,
        content_hash=content_hash,
        schema_version=schema_version,
        cases_total=cases_total,
        cases_errored=cases_errored,
        dataset_path=dataset_path,
        quality_aggregates=quality_aggregates,
        diagnostic_aggregates=diagnostic_aggregates,
        results=results,
        metadata=metadata,
    )


def _severities(result: CompatibilityResult) -> list:
    return [issue.severity for issue in result.issues]


def _fields(result: CompatibilityResult) -> list:
    return [issue.field for issue in result.issues]


@pytest.fixture
def validator() -> CompatibilityValidator:
    return CompatibilityValidator()


# ======================================================================
# Gate 1: Identity
# ======================================================================


class TestGateIdentity:
    """Gate 1 — benchmark name + version compatibility."""

    def test_same_benchmark_same_version_no_issues(
        self, validator: CompatibilityValidator,
    ) -> None:
        a = _make_report()
        b = _make_report(run_id="run-b")
        result = validator.validate(a, b)
        identity_issues = [
            i for i in result.issues if i.field in ("benchmark_name", "benchmark_version")
        ]
        assert identity_issues == []

    def test_different_benchmark_names_hard_failure(
        self, validator: CompatibilityValidator,
    ) -> None:
        a = _make_report(benchmark_name="bench-a")
        b = _make_report(run_id="run-b", benchmark_name="bench-b")
        result = validator.validate(a, b)
        assert CompatibilitySeverity.HARD_FAILURE in _severities(result)
        assert "benchmark_name" in _fields(result)
        assert result.status == CompatibilityStatus.REJECTED

    def test_one_benchmark_one_dataset_hard_failure(
        self, validator: CompatibilityValidator,
    ) -> None:
        a = _make_report(benchmark_name="bench")
        b = _make_report(
            run_id="run-b",
            benchmark_name=None,
            benchmark_version=None,
            content_hash_verified=None,
            content_hash=None,
            dataset_path="datasets/x.json",
        )
        result = validator.validate(a, b)
        assert CompatibilitySeverity.HARD_FAILURE in _severities(result)
        assert result.status == CompatibilityStatus.REJECTED

    def test_same_name_different_major_hard_failure(
        self, validator: CompatibilityValidator,
    ) -> None:
        a = _make_report(benchmark_version="1.0.0")
        b = _make_report(run_id="run-b", benchmark_version="2.0.0")
        result = validator.validate(a, b)
        majors = [
            i for i in result.issues
            if i.field == "benchmark_version"
            and i.severity == CompatibilitySeverity.HARD_FAILURE
        ]
        assert majors
        assert result.status == CompatibilityStatus.REJECTED

    def test_same_name_different_minor_soft_warning(
        self, validator: CompatibilityValidator,
    ) -> None:
        a = _make_report(benchmark_version="1.0.0")
        b = _make_report(run_id="run-b", benchmark_version="1.2.0")
        result = validator.validate(a, b)
        soft = [
            i for i in result.issues
            if i.field == "benchmark_version"
            and i.severity == CompatibilitySeverity.SOFT_WARNING
        ]
        assert soft
        # No HARD_FAILURE from version gate.
        assert CompatibilitySeverity.HARD_FAILURE not in _severities(result)
        assert result.status == CompatibilityStatus.COMPARABLE_WITH_WARNINGS

    def test_both_unversioned_no_hard_failure(
        self, validator: CompatibilityValidator,
    ) -> None:
        a = _make_report(
            benchmark_name=None,
            benchmark_version=None,
            content_hash_verified=None,
            content_hash=None,
            dataset_path="datasets/a.json",
        )
        b = _make_report(
            run_id="run-b",
            benchmark_name=None,
            benchmark_version=None,
            content_hash_verified=None,
            content_hash=None,
            dataset_path="datasets/a.json",
        )
        result = validator.validate(a, b)
        assert CompatibilitySeverity.HARD_FAILURE not in _severities(result)

    def test_unparseable_version_hard_failure(
        self, validator: CompatibilityValidator,
    ) -> None:
        a = _make_report(benchmark_version="not-a-version")
        b = _make_report(run_id="run-b", benchmark_version="1.0.0")
        result = validator.validate(a, b)
        assert CompatibilitySeverity.HARD_FAILURE in _severities(result)
        assert result.status == CompatibilityStatus.REJECTED


# ======================================================================
# Gate 2: Integrity
# ======================================================================


class TestGateIntegrity:
    """Gate 2 — content-hash verification + dry-run detection."""

    def test_both_verified_matching_hash_no_integrity_issues(
        self, validator: CompatibilityValidator,
    ) -> None:
        a = _make_report(content_hash_verified=True, content_hash="h")
        b = _make_report(run_id="run-b", content_hash_verified=True, content_hash="h")
        result = validator.validate(a, b)
        integrity_fields = {"content_hash_verified", "content_hash", "dry_run"}
        integrity_issues = [i for i in result.issues if i.field in integrity_fields]
        assert integrity_issues == []

    def test_hash_verified_false_in_a_hard_failure(
        self, validator: CompatibilityValidator,
    ) -> None:
        a = _make_report(content_hash_verified=False)
        b = _make_report(run_id="run-b")
        result = validator.validate(a, b)
        hard = [
            i for i in result.issues
            if i.field == "content_hash_verified"
            and i.severity == CompatibilitySeverity.HARD_FAILURE
        ]
        assert hard
        assert result.status == CompatibilityStatus.REJECTED

    def test_hash_verified_false_in_b_hard_failure(
        self, validator: CompatibilityValidator,
    ) -> None:
        a = _make_report()
        b = _make_report(run_id="run-b", content_hash_verified=False)
        result = validator.validate(a, b)
        assert any(
            i.field == "content_hash_verified"
            and i.severity == CompatibilitySeverity.HARD_FAILURE
            for i in result.issues
        )

    def test_both_hash_verified_none_hard_warning(
        self, validator: CompatibilityValidator,
    ) -> None:
        a = _make_report(content_hash_verified=None)
        b = _make_report(run_id="run-b", content_hash_verified=None)
        result = validator.validate(a, b)
        warnings = [
            i for i in result.issues
            if i.field == "content_hash_verified"
            and i.severity == CompatibilitySeverity.HARD_WARNING
        ]
        assert warnings
        # HARD_WARNING must not reject.
        assert CompatibilitySeverity.HARD_FAILURE not in _severities(result)

    def test_dry_run_in_a_soft_warning(
        self, validator: CompatibilityValidator,
    ) -> None:
        a = _make_report(runner_config={"dry_run": True})
        b = _make_report(run_id="run-b")
        result = validator.validate(a, b)
        assert any(
            i.field == "dry_run"
            and i.severity == CompatibilitySeverity.SOFT_WARNING
            for i in result.issues
        )
        assert result.status == CompatibilityStatus.COMPARABLE_WITH_WARNINGS

    def test_dry_run_in_b_soft_warning(
        self, validator: CompatibilityValidator,
    ) -> None:
        a = _make_report()
        b = _make_report(
            run_id="run-b", runner_config={"dry_run": True},
        )
        result = validator.validate(a, b)
        assert any(
            i.field == "dry_run"
            and i.severity == CompatibilitySeverity.SOFT_WARNING
            for i in result.issues
        )
        assert result.status == CompatibilityStatus.COMPARABLE_WITH_WARNINGS

    def test_dry_run_absent_assumed_false(
        self, validator: CompatibilityValidator,
    ) -> None:
        a = _make_report()  # no runner_config metadata at all
        b = _make_report(run_id="run-b")
        result = validator.validate(a, b)
        assert not any(i.field == "dry_run" for i in result.issues)

    def test_content_hash_mismatch_same_version_hard_failure(
        self, validator: CompatibilityValidator,
    ) -> None:
        a = _make_report(content_hash="h-a")
        b = _make_report(run_id="run-b", content_hash="h-b")
        result = validator.validate(a, b)
        assert any(
            i.field == "content_hash"
            and i.severity == CompatibilitySeverity.HARD_FAILURE
            for i in result.issues
        )
        assert result.status == CompatibilityStatus.REJECTED

    def test_content_hash_mismatch_cross_version_ignored(
        self, validator: CompatibilityValidator,
    ) -> None:
        a = _make_report(benchmark_version="1.0.0", content_hash="h-a")
        b = _make_report(
            run_id="run-b",
            benchmark_version="1.2.0",
            content_hash="h-b",
        )
        result = validator.validate(a, b)
        assert not any(
            i.field == "content_hash"
            and i.severity == CompatibilitySeverity.HARD_FAILURE
            for i in result.issues
        )


# ======================================================================
# Gate 3: Schema
# ======================================================================


class TestGateSchema:
    """Gate 3 — schema_version major/minor compatibility."""

    def test_both_schema_1_0_no_issues(
        self, validator: CompatibilityValidator,
    ) -> None:
        a = _make_report(schema_version="1.0")
        b = _make_report(run_id="run-b", schema_version="1.0")
        result = validator.validate(a, b)
        assert not any(i.field == "schema_version" for i in result.issues)

    def test_schema_major_differs_hard_failure(
        self, validator: CompatibilityValidator,
    ) -> None:
        a = _make_report(schema_version="1.0")
        b = _make_report(run_id="run-b", schema_version="2.0")
        result = validator.validate(a, b)
        assert any(
            i.field == "schema_version"
            and i.severity == CompatibilitySeverity.HARD_FAILURE
            for i in result.issues
        )
        assert result.status == CompatibilityStatus.REJECTED

    def test_schema_minor_differs_soft_warning(
        self, validator: CompatibilityValidator,
    ) -> None:
        a = _make_report(schema_version="1.0")
        b = _make_report(run_id="run-b", schema_version="1.1")
        result = validator.validate(a, b)
        soft = [
            i for i in result.issues
            if i.field == "schema_version"
            and i.severity == CompatibilitySeverity.SOFT_WARNING
        ]
        assert soft
        assert CompatibilitySeverity.HARD_FAILURE not in _severities(result)

    def test_missing_schema_treated_as_1_0(
        self, validator: CompatibilityValidator,
    ) -> None:
        # Empty schema_version is treated as "1.0" → matches "1.0".
        a = _make_report(schema_version="")
        b = _make_report(run_id="run-b", schema_version="1.0")
        result = validator.validate(a, b)
        assert not any(i.field == "schema_version" for i in result.issues)

    def test_unparseable_schema_hard_failure(
        self, validator: CompatibilityValidator,
    ) -> None:
        a = _make_report(schema_version="abc")
        b = _make_report(run_id="run-b", schema_version="1.0")
        result = validator.validate(a, b)
        assert any(
            i.field == "schema_version"
            and i.severity == CompatibilitySeverity.HARD_FAILURE
            for i in result.issues
        )


# ======================================================================
# Gate 4: Metrics
# ======================================================================


class TestGateMetrics:
    """Gate 4 — overlapping quality + diagnostic metric coverage."""

    def test_same_metrics_no_issues(
        self, validator: CompatibilityValidator,
    ) -> None:
        a = _make_report()
        b = _make_report(run_id="run-b")
        result = validator.validate(a, b)
        assert not any(
            i.field in ("quality_metrics", "diagnostic_metrics")
            for i in result.issues
        )

    def test_metric_in_a_only_soft_warning(
        self, validator: CompatibilityValidator,
    ) -> None:
        a = _make_report(quality_metrics=("warmth", "reflection_depth"))
        b = _make_report(run_id="run-b", quality_metrics=("warmth",))
        result = validator.validate(a, b)
        soft = [
            i for i in result.issues
            if i.field == "quality_metrics"
            and i.severity == CompatibilitySeverity.SOFT_WARNING
        ]
        assert soft
        # Overlap exists (warmth) → no HARD_FAILURE.
        assert CompatibilitySeverity.HARD_FAILURE not in _severities(result)

    def test_metric_in_b_only_soft_warning(
        self, validator: CompatibilityValidator,
    ) -> None:
        a = _make_report(quality_metrics=("warmth",))
        b = _make_report(
            run_id="run-b", quality_metrics=("warmth", "reflection_depth"),
        )
        result = validator.validate(a, b)
        soft = [
            i for i in result.issues
            if i.field == "quality_metrics"
            and i.severity == CompatibilitySeverity.SOFT_WARNING
        ]
        assert soft
        assert CompatibilitySeverity.HARD_FAILURE not in _severities(result)

    def test_zero_common_quality_hard_failure(
        self, validator: CompatibilityValidator,
    ) -> None:
        a = _make_report(quality_metrics=("warmth",))
        b = _make_report(run_id="run-b", quality_metrics=("reflection_depth",))
        result = validator.validate(a, b)
        assert any(
            i.field == "quality_metrics"
            and i.severity == CompatibilitySeverity.HARD_FAILURE
            for i in result.issues
        )
        assert result.status == CompatibilityStatus.REJECTED

    def test_zero_common_diagnostic_hard_failure(
        self, validator: CompatibilityValidator,
    ) -> None:
        a = _make_report(diagnostic_metrics=("state_accuracy",))
        b = _make_report(
            run_id="run-b", diagnostic_metrics=("strategy_accuracy",),
        )
        result = validator.validate(a, b)
        assert any(
            i.field == "diagnostic_metrics"
            and i.severity == CompatibilitySeverity.HARD_FAILURE
            for i in result.issues
        )


# ======================================================================
# Gate 5: Configuration
# ======================================================================


class TestGateConfiguration:
    """Gate 5 — case counts, thresholds, dataset path."""

    def test_cases_total_differs_soft_warning(
        self, validator: CompatibilityValidator,
    ) -> None:
        a = _make_report(cases_total=10)
        b = _make_report(run_id="run-b", cases_total=12)
        result = validator.validate(a, b)
        assert any(
            i.field == "cases_total"
            and i.severity == CompatibilitySeverity.SOFT_WARNING
            for i in result.issues
        )
        assert CompatibilitySeverity.HARD_FAILURE not in _severities(result)

    def test_cases_errored_in_a_soft_warning(
        self, validator: CompatibilityValidator,
    ) -> None:
        a = _make_report(cases_errored=2)
        b = _make_report(run_id="run-b")
        result = validator.validate(a, b)
        assert any(
            i.field == "cases_errored"
            and i.severity == CompatibilitySeverity.SOFT_WARNING
            for i in result.issues
        )

    def test_cases_errored_in_b_soft_warning(
        self, validator: CompatibilityValidator,
    ) -> None:
        a = _make_report()
        b = _make_report(run_id="run-b", cases_errored=1)
        result = validator.validate(a, b)
        assert any(
            i.field == "cases_errored"
            and i.severity == CompatibilitySeverity.SOFT_WARNING
            for i in result.issues
        )

    def test_quality_pass_threshold_differs_soft_warning(
        self, validator: CompatibilityValidator,
    ) -> None:
        a = _make_report(runner_config={"quality_pass_threshold": 0.6})
        b = _make_report(
            run_id="run-b",
            runner_config={"quality_pass_threshold": 0.7},
        )
        result = validator.validate(a, b)
        assert any(
            i.field == "quality_pass_threshold"
            and i.severity == CompatibilitySeverity.SOFT_WARNING
            for i in result.issues
        )

    def test_per_metric_threshold_differs_soft_warning(
        self, validator: CompatibilityValidator,
    ) -> None:
        a = _make_report(
            runner_config={"thresholds": {"warmth": 0.5, "reflection_depth": 0.6}},
        )
        b = _make_report(
            run_id="run-b",
            runner_config={"thresholds": {"warmth": 0.7, "reflection_depth": 0.6}},
        )
        result = validator.validate(a, b)
        thresh_issues = [
            i for i in result.issues
            if i.field.startswith("thresholds.")
        ]
        assert len(thresh_issues) == 1
        assert thresh_issues[0].severity == CompatibilitySeverity.SOFT_WARNING
        assert thresh_issues[0].field == "thresholds.warmth"

    def test_threshold_added_emits_warning(
        self, validator: CompatibilityValidator,
    ) -> None:
        a = _make_report(runner_config={"thresholds": {}})
        b = _make_report(
            run_id="run-b",
            runner_config={"thresholds": {"warmth": 0.7}},
        )
        result = validator.validate(a, b)
        assert any(
            i.field == "thresholds.warmth"
            and i.severity == CompatibilitySeverity.SOFT_WARNING
            for i in result.issues
        )

    def test_dataset_path_differs_unversioned_soft_warning(
        self, validator: CompatibilityValidator,
    ) -> None:
        a = _make_report(
            benchmark_name=None,
            benchmark_version=None,
            content_hash_verified=None,
            content_hash=None,
            dataset_path="datasets/a.json",
        )
        b = _make_report(
            run_id="run-b",
            benchmark_name=None,
            benchmark_version=None,
            content_hash_verified=None,
            content_hash=None,
            dataset_path="datasets/b.json",
        )
        result = validator.validate(a, b)
        assert any(
            i.field == "dataset_path"
            and i.severity == CompatibilitySeverity.SOFT_WARNING
            for i in result.issues
        )

    def test_dataset_path_differs_versioned_not_checked(
        self, validator: CompatibilityValidator,
    ) -> None:
        # Versioned runs (benchmark-linked) do not trigger the dataset_path
        # check even if dataset_path differs.
        a = _make_report(dataset_path="datasets/a.json")
        b = _make_report(run_id="run-b", dataset_path="datasets/b.json")
        result = validator.validate(a, b)
        assert not any(i.field == "dataset_path" for i in result.issues)


# ======================================================================
# Mode detection
# ======================================================================


class TestComparisonMode:
    """Mode detection via _determine_comparison_mode / validate()."""

    def test_mode_same_version(
        self, validator: CompatibilityValidator,
    ) -> None:
        a = _make_report(benchmark_version="1.0.0")
        b = _make_report(run_id="run-b", benchmark_version="1.0.0")
        result = validator.validate(a, b)
        assert result.comparison_mode == ComparisonMode.SAME_VERSION

    def test_mode_cross_version(
        self, validator: CompatibilityValidator,
    ) -> None:
        a = _make_report(benchmark_version="1.0.0")
        b = _make_report(run_id="run-b", benchmark_version="1.2.0")
        result = validator.validate(a, b)
        assert result.comparison_mode == ComparisonMode.CROSS_VERSION

    def test_mode_unversioned(
        self, validator: CompatibilityValidator,
    ) -> None:
        a = _make_report(
            benchmark_name=None,
            benchmark_version=None,
            content_hash_verified=None,
            content_hash=None,
            dataset_path="datasets/a.json",
        )
        b = _make_report(
            run_id="run-b",
            benchmark_name=None,
            benchmark_version=None,
            content_hash_verified=None,
            content_hash=None,
            dataset_path="datasets/a.json",
        )
        result = validator.validate(a, b)
        assert result.comparison_mode == ComparisonMode.UNVERSIONED

    def test_mode_different_major_falls_back(
        self, validator: CompatibilityValidator,
    ) -> None:
        a = _make_report(benchmark_version="1.0.0")
        b = _make_report(run_id="run-b", benchmark_version="2.0.0")
        result = validator.validate(a, b)
        # Different major → not SAME/CROSS → UNVERSIONED fallback (rejected
        # by identity gate regardless).
        assert result.comparison_mode == ComparisonMode.UNVERSIONED


# ======================================================================
# Integration
# ======================================================================


class TestValidateIntegration:
    """Full validate() status derivation + field population."""

    def test_matching_reports_comparable(
        self, validator: CompatibilityValidator,
    ) -> None:
        a = _make_report()
        b = _make_report(run_id="run-b")
        result = validator.validate(a, b)
        assert result.status == CompatibilityStatus.COMPARABLE
        assert result.issues == []

    def test_different_benchmarks_rejected(
        self, validator: CompatibilityValidator,
    ) -> None:
        a = _make_report(benchmark_name="bench-a")
        b = _make_report(run_id="run-b", benchmark_name="bench-b")
        result = validator.validate(a, b)
        assert result.status == CompatibilityStatus.REJECTED

    def test_config_drift_comparable_with_warnings(
        self, validator: CompatibilityValidator,
    ) -> None:
        a = _make_report(cases_total=10)
        b = _make_report(run_id="run-b", cases_total=12)
        result = validator.validate(a, b)
        assert result.status == CompatibilityStatus.COMPARABLE_WITH_WARNINGS
        assert CompatibilitySeverity.HARD_FAILURE not in _severities(result)

    def test_gathers_all_issues_no_early_abort(
        self, validator: CompatibilityValidator,
    ) -> None:
        # Trigger issues across multiple gates simultaneously.
        a = _make_report(
            benchmark_name="bench",
            benchmark_version="1.0.0",
            content_hash_verified=False,        # integrity HARD_FAILURE
            cases_total=10,
            cases_errored=1,                    # config SOFT_WARNING
            quality_metrics=("warmth",),        # metrics: B only has reflection
        )
        b = _make_report(
            run_id="run-b",
            benchmark_name="bench",
            benchmark_version="1.0.0",
            content_hash_verified=True,
            cases_total=12,                     # config SOFT_WARNING
            cases_errored=0,
            quality_metrics=("reflection_depth",),  # zero common → HARD_FAILURE
        )
        result = validator.validate(a, b)
        # Multiple gates contributed issues.
        fields_present = set(_fields(result))
        assert "content_hash_verified" in fields_present
        assert "cases_total" in fields_present
        assert "cases_errored" in fields_present
        assert "quality_metrics" in fields_present
        assert result.status == CompatibilityStatus.REJECTED

    def test_result_contains_all_expected_fields(
        self, validator: CompatibilityValidator,
    ) -> None:
        a = _make_report(
            run_id="RUN-A",
            case_ids=("CASE-1", "CASE-2", "CASE-3"),
            quality_metrics=("warmth", "reflection_depth"),
            diagnostic_metrics=("state_accuracy",),
        )
        b = _make_report(
            run_id="RUN-B",
            case_ids=("CASE-2", "CASE-3", "CASE-4"),
            quality_metrics=("warmth",),
            diagnostic_metrics=("state_accuracy", "strategy_accuracy"),
        )
        result = validator.validate(a, b)

        assert result.report_a_run_id == "RUN-A"
        assert result.report_b_run_id == "RUN-B"
        assert result.comparison_mode == ComparisonMode.SAME_VERSION
        assert result.common_quality_metrics == ["warmth"]
        assert result.common_diagnostic_metrics == ["state_accuracy"]
        # excluded = symmetric difference, sorted.
        assert result.excluded_quality_metrics == ["reflection_depth"]
        assert result.excluded_diagnostic_metrics == ["strategy_accuracy"]
        assert result.common_case_ids == ["CASE-2", "CASE-3"]
        assert result.case_count_a == 3
        assert result.case_count_b == 3
        assert result.common_case_count == 2
        assert isinstance(result.issues, list)
        assert result.status in (
            CompatibilityStatus.COMPARABLE,
            CompatibilityStatus.COMPARABLE_WITH_WARNINGS,
            CompatibilityStatus.REJECTED,
        )

    def test_validator_is_stateless_and_deterministic(
        self, validator: CompatibilityValidator,
    ) -> None:
        a = _make_report()
        b = _make_report(run_id="run-b")
        first = validator.validate(a, b)
        second = validator.validate(a, b)
        assert first == second

    def test_does_not_mutate_inputs(
        self, validator: CompatibilityValidator,
    ) -> None:
        a = _make_report()
        b = _make_report(run_id="run-b")
        a_run_id_before = a.run_id
        a_meta_before = dict(a.metadata)
        validator.validate(a, b)
        assert a.run_id == a_run_id_before
        assert a.metadata == a_meta_before
