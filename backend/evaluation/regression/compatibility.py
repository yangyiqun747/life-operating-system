"""
Compatibility validation for regression analysis.

Implements ``CompatibilityValidator`` — a stateless 5-gate validator that
decides whether two ``RunReport`` objects can be meaningfully compared.
Produces a ``CompatibilityResult`` that gates downstream regression
analysis (comparator / analyzer / reporter all skip when status is
``REJECTED``).

Gate ordering (fixed; matches PHASE3_COMPATIBILITY_CONTRACT.md §5 and
Phase 3.3 §2.4):

    1. Identity      — benchmark name + version compatibility
    2. Integrity     — content-hash verification + dry-run detection
    3. Schema        — report ``schema_version`` compatibility
    4. Metrics       — overlapping metric coverage
    5. Configuration — case counts, thresholds, dataset path

The validator gathers all issues without aborting early (maximum
diagnostic information). A single ``HARD_FAILURE`` in any gate rejects
the comparison; ``SOFT_WARNING`` / ``HARD_WARNING`` yield
``COMPARABLE_WITH_WARNINGS``; no issues yields ``COMPARABLE``.

Dependencies (Phase 3.3 §2.4.7):
    - ``regression.models``  — Compatibility* data models (leaf)
    - ``runner.models``      — ``RunReport`` (read-only)

Self-contained: version parsing is implemented internally via
``_parse_version`` — no ``benchmark`` / ``metrics`` / ``calibration``
imports.

Forbidden dependencies:
    - ``regression.config`` / ``comparator`` / ``analyzer`` /
      ``reporter`` / ``pipeline``
    - ``benchmark.*`` / ``metrics.*`` / ``calibration.*``
"""

from __future__ import annotations

from typing import List, Optional, Tuple

from evaluation.regression.models import (
    ComparisonMode,
    CompatibilityIssue,
    CompatibilityResult,
    CompatibilitySeverity,
    CompatibilityStatus,
)
from evaluation.runner.models import RunReport


class CompatibilityValidator:
    """Stateless 5-gate compatibility validator.

    Usage::

        validator = CompatibilityValidator()
        result = validator.validate(report_a, report_b)
        if result.status == CompatibilityStatus.REJECTED:
            # skip comparator / analyzer / reporter
            ...
    """

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def validate(
        self,
        report_a: RunReport,
        report_b: RunReport,
    ) -> CompatibilityResult:
        """Run all 5 gates and aggregate the result.

        Stateless, read-only, deterministic. Gathers every issue found
        without aborting early so callers receive maximum diagnostic
        information in a single pass.
        """
        issues: List[CompatibilityIssue] = []
        issues.extend(self._gate_identity(report_a, report_b))
        issues.extend(self._gate_integrity(report_a, report_b))
        issues.extend(self._gate_schema(report_a, report_b))
        issues.extend(self._gate_metrics(report_a, report_b))
        issues.extend(self._gate_configuration(report_a, report_b))

        status = self._derive_status(issues)

        common_quality, common_diagnostic, excluded_quality, excluded_diagnostic = (
            self._compute_common_metrics(report_a, report_b)
        )
        common_case_ids, case_count_a, case_count_b, common_case_count = (
            self._compute_common_cases(report_a, report_b)
        )
        comparison_mode = self._determine_comparison_mode(report_a, report_b)

        return CompatibilityResult(
            status=status,
            issues=issues,
            common_quality_metrics=common_quality,
            common_diagnostic_metrics=common_diagnostic,
            excluded_quality_metrics=excluded_quality,
            excluded_diagnostic_metrics=excluded_diagnostic,
            common_case_ids=common_case_ids,
            case_count_a=case_count_a,
            case_count_b=case_count_b,
            common_case_count=common_case_count,
            comparison_mode=comparison_mode,
            report_a_run_id=report_a.run_id,
            report_b_run_id=report_b.run_id,
        )

    # ------------------------------------------------------------------
    # Status derivation
    # ------------------------------------------------------------------

    @staticmethod
    def _derive_status(
        issues: List[CompatibilityIssue],
    ) -> CompatibilityStatus:
        """Map the issue list to an aggregate status.

        - any ``HARD_FAILURE`` → ``REJECTED``
        - otherwise any issue → ``COMPARABLE_WITH_WARNINGS``
        - no issues → ``COMPARABLE``
        """
        if any(
            issue.severity == CompatibilitySeverity.HARD_FAILURE
            for issue in issues
        ):
            return CompatibilityStatus.REJECTED
        if issues:
            return CompatibilityStatus.COMPARABLE_WITH_WARNINGS
        return CompatibilityStatus.COMPARABLE

    # ------------------------------------------------------------------
    # Gate 1: Identity
    # ------------------------------------------------------------------

    def _gate_identity(
        self,
        report_a: RunReport,
        report_b: RunReport,
    ) -> List[CompatibilityIssue]:
        """Rows 1-5: benchmark name + version compatibility."""
        issues: List[CompatibilityIssue] = []
        a_name = report_a.benchmark_name
        b_name = report_b.benchmark_name
        a_ver = report_a.benchmark_version
        b_ver = report_b.benchmark_version

        # Row 1: different benchmark names (both named).
        if (
            a_name is not None
            and b_name is not None
            and a_name != b_name
        ):
            issues.append(CompatibilityIssue(
                field="benchmark_name",
                severity=CompatibilitySeverity.HARD_FAILURE,
                message=(
                    f"Cannot compare runs from different benchmarks: "
                    f"{a_name!r} vs {b_name!r}."
                ),
                report_a_value=a_name,
                report_b_value=b_name,
            ))

        # Row 2: one benchmark-linked, one dataset-backed.
        if (a_name is None) != (b_name is None):
            issues.append(CompatibilityIssue(
                field="benchmark_name",
                severity=CompatibilitySeverity.HARD_FAILURE,
                message=(
                    "Cannot compare a benchmark-backed run with a "
                    "dataset-backed run."
                ),
                report_a_value=a_name,
                report_b_value=b_name,
            ))

        # Row 3: both None (unversioned) — no issue; handled by mode
        # detection.

        # Rows 4-5: version compatibility. Only meaningful when both
        # reports share the same benchmark name and both carry a version.
        if (
            a_name is not None
            and b_name is not None
            and a_name == b_name
            and a_ver is not None
            and b_ver is not None
        ):
            issues.extend(
                self._check_version_compatibility(a_ver, b_ver)
            )

        return issues

    @classmethod
    def _check_version_compatibility(
        cls,
        a_ver: str,
        b_ver: str,
    ) -> List[CompatibilityIssue]:
        """Rows 4-5: parse versions and classify the delta.

        - unparseable version → ``HARD_FAILURE``
        - equal versions → no issue
        - different version, same major → ``SOFT_WARNING``
        - different major → ``HARD_FAILURE``

        Major-version compatibility is decided by ``va[0] == vb[0]``
        (replaces the former ``benchmark.version.is_comparable``).
        """
        va = cls._parse_version(a_ver)
        vb = cls._parse_version(b_ver)
        if va is None or vb is None:
            return [CompatibilityIssue(
                field="benchmark_version",
                severity=CompatibilitySeverity.HARD_FAILURE,
                message=(
                    f"Unparseable benchmark version ({a_ver!r} vs "
                    f"{b_ver!r})."
                ),
                report_a_value=a_ver,
                report_b_value=b_ver,
            )]

        if va == vb:
            return []

        if va[0] == vb[0]:
            # Same major → comparable across versions.
            return [CompatibilityIssue(
                field="benchmark_version",
                severity=CompatibilitySeverity.SOFT_WARNING,
                message=(
                    f"Cross-version comparison ({a_ver} → {b_ver}); "
                    f"same major version — comparable with caveats."
                ),
                report_a_value=a_ver,
                report_b_value=b_ver,
            )]

        return [CompatibilityIssue(
            field="benchmark_version",
            severity=CompatibilitySeverity.HARD_FAILURE,
            message=(
                f"Incompatible major versions ({a_ver} vs {b_ver}); "
                f"cross-major comparison is forbidden."
            ),
            report_a_value=a_ver,
            report_b_value=b_ver,
        )]

    @staticmethod
    def _parse_version(v: str) -> Optional[Tuple[int, int]]:
        """Parse a semantic version string into ``(major, minor)``.

        Self-contained replacement for ``benchmark.version.parse_version``.

        - empty / unparseable → ``None``
        - ``"1.0"`` → ``(1, 0)``
        - a missing minor component defaults to ``0``
        - major-version comparison uses ``tuple[0]`` (callers compare
          ``va[0] == vb[0]`` in place of ``is_comparable``)

        Only major and minor are retained; patch-level differences do not
        affect compatibility classification.
        """
        if not v:
            return None
        parts = v.split(".")
        if not parts or parts[0] == "":
            return None
        try:
            major = int(parts[0])
            minor = (
                int(parts[1]) if len(parts) > 1 and parts[1] != "" else 0
            )
        except ValueError:
            return None
        return (major, minor)

    # ------------------------------------------------------------------
    # Gate 2: Integrity
    # ------------------------------------------------------------------

    def _gate_integrity(
        self,
        report_a: RunReport,
        report_b: RunReport,
    ) -> List[CompatibilityIssue]:
        """Rows 6-9, 12: content-hash verification + dry-run detection."""
        issues: List[CompatibilityIssue] = []

        a_verified = report_a.content_hash_verified
        b_verified = report_b.content_hash_verified

        # Rows 6-7: content_hash_verified is False in either → HARD_FAILURE.
        if a_verified is False:
            issues.append(CompatibilityIssue(
                field="content_hash_verified",
                severity=CompatibilitySeverity.HARD_FAILURE,
                message="Run A failed content hash verification.",
                report_a_value=a_verified,
                report_b_value=b_verified,
            ))
        if b_verified is False:
            issues.append(CompatibilityIssue(
                field="content_hash_verified",
                severity=CompatibilitySeverity.HARD_FAILURE,
                message="Run B failed content hash verification.",
                report_a_value=a_verified,
                report_b_value=b_verified,
            ))

        # Row 8: both content_hash_verified None → HARD_WARNING.
        if a_verified is None and b_verified is None:
            issues.append(CompatibilityIssue(
                field="content_hash_verified",
                severity=CompatibilitySeverity.HARD_WARNING,
                message=(
                    "Neither run has content hash verification — results "
                    "may not reflect canonical benchmark content."
                ),
                report_a_value=a_verified,
                report_b_value=b_verified,
            ))

        # Row 9: content_hash mismatch (same-version only). Cross-version
        # hash differences are expected and ignored.
        mode = self._determine_comparison_mode(report_a, report_b)
        if mode == ComparisonMode.SAME_VERSION:
            a_hash = report_a.content_hash
            b_hash = report_b.content_hash
            if a_hash != b_hash:
                issues.append(CompatibilityIssue(
                    field="content_hash",
                    severity=CompatibilitySeverity.HARD_FAILURE,
                    message=(
                        "Content hash mismatch between same-version runs — "
                        "benchmark content differs despite identical version."
                    ),
                    report_a_value=a_hash,
                    report_b_value=b_hash,
                ))

        # Row 12: dry_run True in either → SOFT_WARNING. Dry-run results
        # are non-real but comparison is not structurally forbidden; the
        # warning lets the user proceed at their own risk.
        a_dry = self._is_dry_run(report_a)
        b_dry = self._is_dry_run(report_b)
        if a_dry:
            issues.append(CompatibilityIssue(
                field="dry_run",
                severity=CompatibilitySeverity.SOFT_WARNING,
                message="Run A was produced in dry-run mode — results are not real.",
                report_a_value=a_dry,
                report_b_value=b_dry,
            ))
        if b_dry:
            issues.append(CompatibilityIssue(
                field="dry_run",
                severity=CompatibilitySeverity.SOFT_WARNING,
                message="Run B was produced in dry-run mode — results are not real.",
                report_a_value=a_dry,
                report_b_value=b_dry,
            ))

        return issues

    @staticmethod
    def _is_dry_run(report: RunReport) -> bool:
        """Detect dry-run from ``metadata.runner_config.dry_run``.

        Defaults to ``False`` when metadata or runner_config is absent or
        malformed.
        """
        runner_config = report.metadata.get("runner_config")
        if not isinstance(runner_config, dict):
            return False
        return bool(runner_config.get("dry_run", False))

    # ------------------------------------------------------------------
    # Gate 3: Schema
    # ------------------------------------------------------------------

    def _gate_schema(
        self,
        report_a: RunReport,
        report_b: RunReport,
    ) -> List[CompatibilityIssue]:
        """Rows 21-22: ``schema_version`` major/minor compatibility."""
        issues: List[CompatibilityIssue] = []

        parsed_a = self._parse_schema_version(report_a.schema_version)
        parsed_b = self._parse_schema_version(report_b.schema_version)

        if parsed_a is None:
            issues.append(CompatibilityIssue(
                field="schema_version",
                severity=CompatibilitySeverity.HARD_FAILURE,
                message=(
                    f"Run A has unparseable schema_version: "
                    f"{report_a.schema_version!r}."
                ),
                report_a_value=report_a.schema_version,
                report_b_value=report_b.schema_version,
            ))
        if parsed_b is None:
            issues.append(CompatibilityIssue(
                field="schema_version",
                severity=CompatibilitySeverity.HARD_FAILURE,
                message=(
                    f"Run B has unparseable schema_version: "
                    f"{report_b.schema_version!r}."
                ),
                report_a_value=report_a.schema_version,
                report_b_value=report_b.schema_version,
            ))

        if parsed_a is None or parsed_b is None:
            return issues

        major_a, minor_a = parsed_a
        major_b, minor_b = parsed_b

        # Row 21: major differs → HARD_FAILURE.
        if major_a != major_b:
            issues.append(CompatibilityIssue(
                field="schema_version",
                severity=CompatibilitySeverity.HARD_FAILURE,
                message=(
                    f"Schema major versions differ ({major_a} vs {major_b}) "
                    f"— report layouts are incompatible."
                ),
                report_a_value=report_a.schema_version,
                report_b_value=report_b.schema_version,
            ))
        # Row 22: minor differs (same major) → SOFT_WARNING.
        elif minor_a != minor_b:
            issues.append(CompatibilityIssue(
                field="schema_version",
                severity=CompatibilitySeverity.SOFT_WARNING,
                message=(
                    f"Schema minor versions differ ({minor_a} vs {minor_b}) "
                    f"— comparison proceeds with caveats."
                ),
                report_a_value=report_a.schema_version,
                report_b_value=report_b.schema_version,
            ))

        return issues

    @staticmethod
    def _parse_schema_version(sv: Optional[str]) -> Optional[Tuple[int, int]]:
        """Parse ``schema_version`` into ``(major, minor)``.

        Missing/empty/None is treated as ``"1.0"`` for backward
        compatibility during the schema transition. Returns ``None`` when
        the value is present but unparseable.
        """
        if not sv:
            sv = "1.0"
        parts = sv.split(".")
        if not parts or parts[0] == "":
            return None
        try:
            major = int(parts[0])
            minor = (
                int(parts[1]) if len(parts) > 1 and parts[1] != "" else 0
            )
        except ValueError:
            return None
        return (major, minor)

    # ------------------------------------------------------------------
    # Gate 4: Metrics
    # ------------------------------------------------------------------

    def _gate_metrics(
        self,
        report_a: RunReport,
        report_b: RunReport,
    ) -> List[CompatibilityIssue]:
        """Rows 14-19: overlapping quality + diagnostic metric coverage."""
        issues: List[CompatibilityIssue] = []

        a_q = set(report_a.quality_aggregates.keys())
        b_q = set(report_b.quality_aggregates.keys())
        a_d = set(report_a.diagnostic_aggregates.keys())
        b_d = set(report_b.diagnostic_aggregates.keys())

        issues.extend(
            self._metric_coverage_issues(
                a_q, b_q, field="quality_metrics", label="Quality"
            )
        )
        issues.extend(
            self._metric_coverage_issues(
                a_d, b_d, field="diagnostic_metrics", label="Diagnostic"
            )
        )

        return issues

    @staticmethod
    def _metric_coverage_issues(
        a_set: set,
        b_set: set,
        field: str,
        label: str,
    ) -> List[CompatibilityIssue]:
        """Emit per-metric SOFT_WARNINGs for non-overlapping metrics and a
        HARD_FAILURE when the two runs share no common metric in this
        category (and at least one run has metrics in it)."""
        issues: List[CompatibilityIssue] = []

        for name in sorted(a_set - b_set):
            issues.append(CompatibilityIssue(
                field=field,
                severity=CompatibilitySeverity.SOFT_WARNING,
                message=f"{label} metric {name!r} present in run A only.",
                report_a_value=name,
                report_b_value=None,
            ))
        for name in sorted(b_set - a_set):
            issues.append(CompatibilityIssue(
                field=field,
                severity=CompatibilitySeverity.SOFT_WARNING,
                message=f"{label} metric {name!r} present in run B only.",
                report_a_value=None,
                report_b_value=name,
            ))

        # Zero common metrics → HARD_FAILURE, but only when at least one
        # run actually has metrics in this category (both-empty is a
        # degenerate but non-rejected case — e.g. diagnostic-only runs
        # have no quality metrics to overlap).
        if (a_set or b_set) and not (a_set & b_set):
            issues.append(CompatibilityIssue(
                field=field,
                severity=CompatibilitySeverity.HARD_FAILURE,
                message=f"No common {label.lower()} metrics between runs.",
                report_a_value=sorted(a_set),
                report_b_value=sorted(b_set),
            ))

        return issues

    # ------------------------------------------------------------------
    # Gate 5: Configuration
    # ------------------------------------------------------------------

    def _gate_configuration(
        self,
        report_a: RunReport,
        report_b: RunReport,
    ) -> List[CompatibilityIssue]:
        """Rows 10-11, 13, 20, 23-25: case counts, thresholds, dataset path."""
        issues: List[CompatibilityIssue] = []

        # Row 20: cases_total differs → SOFT_WARNING.
        if report_a.cases_total != report_b.cases_total:
            issues.append(CompatibilityIssue(
                field="cases_total",
                severity=CompatibilitySeverity.SOFT_WARNING,
                message=(
                    f"cases_total differs ({report_a.cases_total} vs "
                    f"{report_b.cases_total})."
                ),
                report_a_value=report_a.cases_total,
                report_b_value=report_b.cases_total,
            ))

        # Rows 10-11: cases_errored > 0 in either → SOFT_WARNING.
        if report_a.cases_errored > 0:
            issues.append(CompatibilityIssue(
                field="cases_errored",
                severity=CompatibilitySeverity.SOFT_WARNING,
                message=(
                    f"Run A has {report_a.cases_errored} errored case(s)."
                ),
                report_a_value=report_a.cases_errored,
                report_b_value=report_b.cases_errored,
            ))
        if report_b.cases_errored > 0:
            issues.append(CompatibilityIssue(
                field="cases_errored",
                severity=CompatibilitySeverity.SOFT_WARNING,
                message=(
                    f"Run B has {report_b.cases_errored} errored case(s)."
                ),
                report_a_value=report_a.cases_errored,
                report_b_value=report_b.cases_errored,
            ))

        # Row 13: quality_pass_threshold differs → SOFT_WARNING.
        a_rc = self._runner_config(report_a)
        b_rc = self._runner_config(report_b)
        a_qpt = a_rc.get("quality_pass_threshold")
        b_qpt = b_rc.get("quality_pass_threshold")
        if (
            a_qpt is not None
            and b_qpt is not None
            and a_qpt != b_qpt
        ):
            issues.append(CompatibilityIssue(
                field="quality_pass_threshold",
                severity=CompatibilitySeverity.SOFT_WARNING,
                message=(
                    f"quality_pass_threshold differs ({a_qpt} vs {b_qpt})."
                ),
                report_a_value=a_qpt,
                report_b_value=b_qpt,
            ))

        # Row 23: per-metric threshold change → SOFT_WARNING per metric.
        a_thresh = self._thresholds(report_a)
        b_thresh = self._thresholds(report_b)
        for name in sorted(set(a_thresh) | set(b_thresh)):
            va = a_thresh.get(name)
            vb = b_thresh.get(name)
            if va != vb:
                issues.append(CompatibilityIssue(
                    field=f"thresholds.{name}",
                    severity=CompatibilitySeverity.SOFT_WARNING,
                    message=(
                        f"Threshold for metric {name!r} differs "
                        f"({va!r} vs {vb!r})."
                    ),
                    report_a_value=va,
                    report_b_value=vb,
                ))

        # Rows 24-25: dataset_path differs (unversioned only).
        mode = self._determine_comparison_mode(report_a, report_b)
        if mode == ComparisonMode.UNVERSIONED:
            if report_a.dataset_path != report_b.dataset_path:
                issues.append(CompatibilityIssue(
                    field="dataset_path",
                    severity=CompatibilitySeverity.SOFT_WARNING,
                    message=(
                        f"dataset_path differs ({report_a.dataset_path!r} "
                        f"vs {report_b.dataset_path!r})."
                    ),
                    report_a_value=report_a.dataset_path,
                    report_b_value=report_b.dataset_path,
                ))

        return issues

    @staticmethod
    def _runner_config(report: RunReport) -> dict:
        """Defensively read ``metadata.runner_config`` as a dict."""
        rc = report.metadata.get("runner_config")
        return rc if isinstance(rc, dict) else {}

    @classmethod
    def _thresholds(cls, report: RunReport) -> dict:
        """Defensively read ``metadata.runner_config.thresholds`` as a dict."""
        thresh = cls._runner_config(report).get("thresholds")
        return thresh if isinstance(thresh, dict) else {}

    # ------------------------------------------------------------------
    # Mode detection + common-scope computation
    # ------------------------------------------------------------------

    def _determine_comparison_mode(
        self,
        report_a: RunReport,
        report_b: RunReport,
    ) -> ComparisonMode:
        """Classify the version relationship between two reports.

        1. Both unversioned (``benchmark_name is None``) → ``UNVERSIONED``
        2. Same name + same version → ``SAME_VERSION``
        3. Same name + different but comparable version → ``CROSS_VERSION``
        4. Otherwise → ``UNVERSIONED`` (fallback; the identity gate has
           already emitted a ``HARD_FAILURE`` so the result will be
           rejected regardless of the mode returned here).
        """
        a_name = report_a.benchmark_name
        b_name = report_b.benchmark_name

        if a_name is None and b_name is None:
            return ComparisonMode.UNVERSIONED
        if a_name is None or b_name is None or a_name != b_name:
            return ComparisonMode.UNVERSIONED

        a_ver = report_a.benchmark_version
        b_ver = report_b.benchmark_version
        if a_ver is None or b_ver is None:
            return ComparisonMode.UNVERSIONED

        va = self._parse_version(a_ver)
        vb = self._parse_version(b_ver)
        if va is None or vb is None:
            return ComparisonMode.UNVERSIONED

        if va == vb:
            return ComparisonMode.SAME_VERSION
        if va[0] == vb[0]:
            # Same major → cross-version comparison.
            return ComparisonMode.CROSS_VERSION
        return ComparisonMode.UNVERSIONED

    @staticmethod
    def _compute_common_metrics(
        report_a: RunReport,
        report_b: RunReport,
    ) -> Tuple[List[str], List[str], List[str], List[str]]:
        """Return ``(common_quality, common_diagnostic,
        excluded_quality, excluded_diagnostic)`` as sorted lists.

        - common_*: set intersection of aggregate keys.
        - excluded_*: set symmetric difference of aggregate keys.
        """
        a_q = set(report_a.quality_aggregates.keys())
        b_q = set(report_b.quality_aggregates.keys())
        a_d = set(report_a.diagnostic_aggregates.keys())
        b_d = set(report_b.diagnostic_aggregates.keys())

        return (
            sorted(a_q & b_q),
            sorted(a_d & b_d),
            sorted(a_q ^ b_q),
            sorted(a_d ^ b_d),
        )

    @staticmethod
    def _compute_common_cases(
        report_a: RunReport,
        report_b: RunReport,
    ) -> Tuple[List[str], int, int, int]:
        """Return ``(common_case_ids, case_count_a, case_count_b,
        common_case_count)``.

        - ``common_case_ids``: intersection of ``result.case_id`` sets,
          sorted.
        - ``case_count_*``: length of each report's ``results`` list.
        - ``common_case_count``: length of the intersection.
        """
        a_ids = {r.case_id for r in report_a.results}
        b_ids = {r.case_id for r in report_b.results}
        common = sorted(a_ids & b_ids)
        return (
            common,
            len(report_a.results),
            len(report_b.results),
            len(common),
        )
