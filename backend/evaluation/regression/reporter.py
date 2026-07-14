"""DM-5 Report Assembly & Serialization — Reporter.

Consumes a ``VersionDiff`` (produced by DM-3 comparator), a
``List[RegressionFinding]`` (produced by DM-4 analyzer), a
``CompatibilityResult`` (produced by DM-2 compatibility validator), and a
``RegressionConfig`` — and assembles a complete ``RegressionReport``.

Design source: ``DM-5_DESIGN.md`` (approved by Design Authority).

Properties (per §1, §9):
    - ``generate_report`` is a pure assembly function (no disk I/O).
    - ``write_report`` is the only file I/O boundary in the regression
      subsystem.
    - No mutation of inputs.
    - Deterministic serialization: enum → ``.value``, float → 4 decimal
      places.
    - Imports only from ``regression.models`` and ``regression.config``
      plus the standard library.

Public API:
    generate_report(diff, findings, compatibility, config, *, run_metadata=None)
        -> RegressionReport
    write_report(report, output_dir) -> str
"""

from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, List

from evaluation.regression.config import RegressionConfig
from evaluation.regression.models import (
    CaseDelta,
    CategoryDelta,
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

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Public API (§3)
# ---------------------------------------------------------------------------


def generate_report(
    diff: VersionDiff,
    findings: List[RegressionFinding],
    compatibility: CompatibilityResult,
    config: RegressionConfig,
    *,
    run_metadata: dict[str, Any] | None = None,
) -> RegressionReport:
    """Assemble comparator output, analyzer findings, and compatibility
    metadata into a complete ``RegressionReport``.

    Computes a ``RegressionSummary`` (counts, verdict, confidence) from
    findings and diff. Builds a ``config_snapshot`` from relevant
    ``RegressionConfig`` fields. Assigns a unique ``run_id`` and
    ISO-8601 timestamp.

    Args:
        diff: Complete pairwise comparison from ``compare_runs``. May be
            a zeroed/empty ``VersionDiff`` when compatibility was
            REJECTED (in which case findings must also be empty).
        findings: Actionable findings from ``analyze_diff``. Empty list
            when compatibility was REJECTED or no deltas crossed any
            threshold.
        compatibility: Compatibility validation result. Its ``status``
            field drives verdict selection (REJECTED → ``"rejected"``).
        config: Regression configuration. Relevant threshold and path
            fields are captured in ``config_snapshot``.
        run_metadata: Optional extension point for run-specific metadata
            attached to the report.

    Returns:
        ``RegressionReport`` with all sections populated.
    """
    run_id = uuid.uuid4().hex[:8]
    timestamp = datetime.now(timezone.utc).isoformat()
    config_snapshot = _build_config_snapshot(config)
    warnings = _extract_compatibility_warnings(compatibility)

    if compatibility.status == CompatibilityStatus.REJECTED:
        # REJECTED path (§5.2): bypass _build_summary. Identity fields
        # are read from ``diff`` (DM-3 short-circuit always populates
        # identity even when comparison is rejected).
        summary = RegressionSummary(
            overall_verdict="rejected",
            verdict_confidence="low",
        )
        return RegressionReport(
            run_id=run_id,
            timestamp=timestamp,
            schema_version="1.0",
            report_a_path=config.report_a_path,
            report_b_path=config.report_b_path,
            report_a_run_id=diff.report_a_run_id,
            report_b_run_id=diff.report_b_run_id,
            compatibility_status=compatibility.status.value,
            compatibility_warnings=warnings,
            version_diff=None,
            findings=[],
            summary=summary,
            config_snapshot=config_snapshot,
            metadata=run_metadata if run_metadata is not None else {},
        )

    # Normal path (§5.1)
    common_case_count = len(diff.common_case_ids)
    common_quality_metric_count = len(diff.common_quality_metrics)

    summary = _build_summary(
        diff,
        findings,
        common_case_count=common_case_count,
        common_quality_metric_count=common_quality_metric_count,
    )

    return RegressionReport(
        run_id=run_id,
        timestamp=timestamp,
        schema_version="1.0",
        report_a_path=config.report_a_path,
        report_b_path=config.report_b_path,
        report_a_run_id=diff.report_a_run_id,
        report_b_run_id=diff.report_b_run_id,
        compatibility_status=compatibility.status.value,
        compatibility_warnings=warnings,
        version_diff=diff,
        findings=list(findings),
        summary=summary,
        config_snapshot=config_snapshot,
        metadata=run_metadata if run_metadata is not None else {},
    )


def write_report(
    report: RegressionReport,
    output_dir: str,
) -> str:
    """Serialize a ``RegressionReport`` to JSON and write to disk.

    Creates ``output_dir`` if it does not exist
    (``mkdir(parents=True, exist_ok=True)``). The filename is
    ``regression_report_{report.run_id}.json``.

    Serialization rules:
        - All enum fields → their ``.value`` string
        - All float fields → rounded to 4 decimal places
        - ``Optional[T]`` fields → ``null`` in JSON when ``None``
        - Empty lists/dicts → ``[]`` / ``{}``
        - Top-level keys ordered for readability (identity,
          compatibility, comparison, analysis, summary, metadata)

    Args:
        report: The ``RegressionReport`` to serialize.
        output_dir: Directory to write into. Created if missing.

    Returns:
        Absolute path to the written JSON file.

    Raises:
        OSError: If the directory cannot be created or the file cannot
            be written (permissions, disk full, etc.).
    """
    data = _report_to_dict(report)
    json_str = json.dumps(data, ensure_ascii=False, indent=2)

    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    file_path = output_path / f"regression_report_{report.run_id}.json"
    file_path.write_text(json_str, encoding="utf-8")

    logger.info(
        "Regression report written: %s (%d bytes)",
        file_path,
        len(json_str),
    )

    return str(file_path.resolve())


# ---------------------------------------------------------------------------
# Internal helpers — Summary construction (§4.1, §4.2, §4.3)
# ---------------------------------------------------------------------------


def _build_summary(
    diff: VersionDiff,
    findings: List[RegressionFinding],
    common_case_count: int,
    common_quality_metric_count: int,
) -> RegressionSummary:
    """Aggregate findings and diff data into a ``RegressionSummary``.

    This is the only place ``RegressionSummary`` is constructed in the
    normal path.
    """
    total_regressions = sum(
        1 for f in findings if f.direction == DeltaDirection.REGRESSED
    )
    total_improvements = sum(
        1 for f in findings if f.direction == DeltaDirection.IMPROVED
    )
    critical_count = sum(
        1 for f in findings if f.severity == FindingSeverity.CRITICAL
    )
    warning_count = sum(
        1 for f in findings if f.severity == FindingSeverity.WARNING
    )
    info_count = sum(
        1 for f in findings if f.severity == FindingSeverity.INFO
    )

    metrics_regressed = sorted(
        md.metric_name
        for md in diff.metric_deltas
        if md.direction == DeltaDirection.REGRESSED
    )
    metrics_improved = sorted(
        md.metric_name
        for md in diff.metric_deltas
        if md.direction == DeltaDirection.IMPROVED
    )
    metrics_unchanged = sorted(
        md.metric_name
        for md in diff.metric_deltas
        if md.direction == DeltaDirection.UNCHANGED
    )

    cases_regressed_count = sum(
        1
        for f in findings
        if f.category == "case" and f.direction == DeltaDirection.REGRESSED
    )
    cases_improved_count = sum(
        1
        for f in findings
        if f.category == "case" and f.direction == DeltaDirection.IMPROVED
    )
    cases_persistent_failure_count = sum(
        1
        for f in findings
        if f.category == "case" and f.direction == DeltaDirection.UNCHANGED
    )

    overall_verdict = _determine_overall_verdict(
        critical_count=critical_count,
        warning_count=warning_count,
        total_regressions=total_regressions,
        total_improvements=total_improvements,
    )
    verdict_confidence = _determine_verdict_confidence(
        common_case_count=common_case_count,
        common_quality_metric_count=common_quality_metric_count,
        total_regressions=total_regressions,
        total_improvements=total_improvements,
    )

    return RegressionSummary(
        overall_verdict=overall_verdict,
        verdict_confidence=verdict_confidence,
        total_regressions=total_regressions,
        total_improvements=total_improvements,
        critical_count=critical_count,
        warning_count=warning_count,
        info_count=info_count,
        metrics_regressed=metrics_regressed,
        metrics_improved=metrics_improved,
        metrics_unchanged=metrics_unchanged,
        cases_regressed_count=cases_regressed_count,
        cases_improved_count=cases_improved_count,
        cases_persistent_failure_count=cases_persistent_failure_count,
    )


def _determine_overall_verdict(
    *,
    critical_count: int,
    warning_count: int,
    total_regressions: int,
    total_improvements: int,
) -> str:
    """Decide overall verdict from finding counts (§4.2, §6.1).

    Priority order (first match wins):
        1. critical_count > 0           → "regressed"
        2. regressions > 0 & improvements > 0 → "mixed"
        3. regressions > 0              → "regressed"
        4. improvements > 0             → "improved"
        5. fallthrough                  → "unchanged"
    """
    if critical_count > 0:
        return "regressed"
    if total_regressions > 0 and total_improvements > 0:
        return "mixed"
    if total_regressions > 0:
        return "regressed"
    if total_improvements > 0:
        return "improved"
    return "unchanged"


def _determine_verdict_confidence(
    *,
    common_case_count: int,
    common_quality_metric_count: int,
    total_regressions: int,
    total_improvements: int,
) -> str:
    """Decide verdict confidence from sample sizes (§4.3, §6.2).

    Primary classification:
        1. 50+ cases & 3+ quality metrics → "high"
        2. 20+ cases                       → "medium"
        3. 10+ cases & 2+ quality metrics  → "medium"
        4. fallthrough                     → "low"

    Mixed-direction penalty (applied after primary): demote one level.
    """
    if common_case_count >= 50 and common_quality_metric_count >= 3:
        confidence = "high"
    elif common_case_count >= 20:
        confidence = "medium"
    elif common_quality_metric_count >= 2 and common_case_count >= 10:
        confidence = "medium"
    else:
        confidence = "low"

    if total_regressions > 0 and total_improvements > 0:
        if confidence == "high":
            confidence = "medium"
        elif confidence == "medium":
            confidence = "low"

    return confidence


# ---------------------------------------------------------------------------
# Config snapshot (§4.4)
# ---------------------------------------------------------------------------


def _build_config_snapshot(
    config: RegressionConfig,
) -> dict[str, Any]:
    """Capture threshold and limit fields from ``RegressionConfig``.

    Excludes paths (already reported at top level) and behavioral flags
    (``fail_on_critical``, ``output_dir``).
    """
    return {
        "quality_regression_threshold": config.quality_regression_threshold,
        "quality_critical_threshold": config.quality_critical_threshold,
        "pass_rate_warning_threshold": config.pass_rate_warning_threshold,
        "pass_rate_critical_threshold": config.pass_rate_critical_threshold,
        "per_metric_thresholds": dict(config.per_metric_thresholds),
        "include_cases": config.include_cases,
        "max_case_findings": config.max_case_findings,
        "delta_tolerance": config.delta_tolerance,
        "severity_profile": config.severity_profile,
    }


# ---------------------------------------------------------------------------
# Compatibility warning extraction (§4.10)
# ---------------------------------------------------------------------------


def _extract_compatibility_warnings(
    compatibility: CompatibilityResult,
) -> List[str]:
    """Extract non-HARD_FAILURE issue messages from a CompatibilityResult.

    Mirrors DM-3 comparator's ``_extract_warnings``: same logic, same
    output type. HARD_FAILURE issues are filtered out (they are the
    rejection reason, surfaced via ``compatibility_status`` instead).
    """
    return [
        issue.message
        for issue in compatibility.issues
        if issue.severity != CompatibilitySeverity.HARD_FAILURE
    ]


# ---------------------------------------------------------------------------
# Float rounding helper (§4.9)
# ---------------------------------------------------------------------------


def _r4(value: float | None) -> float | None:
    """Round a float to 4 decimal places for JSON serialization.

    ``None`` is passed through unchanged (serializes as JSON ``null``).
    Inf and NaN are not handled — they should never appear in regression
    data (all scores are bounded 0.0–1.0, all counts are integers).
    """
    if value is None:
        return None
    return round(value, 4)


# ---------------------------------------------------------------------------
# Top-level serializers (§4.5, §4.6, §4.7)
# ---------------------------------------------------------------------------


def _report_to_dict(
    report: RegressionReport,
) -> dict[str, Any]:
    """Serialize a ``RegressionReport`` to a JSON-compatible dict.

    Top-level keys are ordered for readability: identity, input
    references, compatibility, comparison, analysis, summary, metadata.
    """
    return {
        "run_id": report.run_id,
        "timestamp": report.timestamp,
        "schema_version": report.schema_version,
        "report_a_path": report.report_a_path,
        "report_b_path": report.report_b_path,
        "report_a_run_id": report.report_a_run_id,
        "report_b_run_id": report.report_b_run_id,
        "compatibility": {
            "status": report.compatibility_status,
            "warnings": list(report.compatibility_warnings),
        },
        "version_diff": (
            _version_diff_to_dict(report.version_diff)
            if report.version_diff is not None
            else None
        ),
        "findings": [_finding_to_dict(f) for f in report.findings],
        "summary": {
            "overall_verdict": report.summary.overall_verdict,
            "verdict_confidence": report.summary.verdict_confidence,
            "total_regressions": report.summary.total_regressions,
            "total_improvements": report.summary.total_improvements,
            "critical_count": report.summary.critical_count,
            "warning_count": report.summary.warning_count,
            "info_count": report.summary.info_count,
            "metrics_regressed": list(report.summary.metrics_regressed),
            "metrics_improved": list(report.summary.metrics_improved),
            "metrics_unchanged": list(report.summary.metrics_unchanged),
            "cases_regressed_count": report.summary.cases_regressed_count,
            "cases_improved_count": report.summary.cases_improved_count,
            "cases_persistent_failure_count": (
                report.summary.cases_persistent_failure_count
            ),
        },
        "config_snapshot": dict(report.config_snapshot),
        "metadata": dict(report.metadata),
    }


def _version_diff_to_dict(
    diff: VersionDiff,
) -> dict[str, Any]:
    """Serialize a ``VersionDiff`` to a JSON-compatible dict (§4.6).

    Mirrors the model structure: identity, scope, overall_quality,
    five delta-list sections, failure_breakdown_delta, and
    compatibility_warnings.
    """
    return {
        "identity": {
            "report_a_run_id": diff.report_a_run_id,
            "report_b_run_id": diff.report_b_run_id,
            "report_a_timestamp": diff.report_a_timestamp,
            "report_b_timestamp": diff.report_b_timestamp,
            "benchmark_name": diff.benchmark_name,
            "benchmark_version_a": diff.benchmark_version_a,
            "benchmark_version_b": diff.benchmark_version_b,
            "comparison_mode": diff.comparison_mode.value,
        },
        "scope": {
            "common_case_ids": list(diff.common_case_ids),
            "cases_only_in_a": list(diff.cases_only_in_a),
            "cases_only_in_b": list(diff.cases_only_in_b),
            "common_quality_metrics": list(diff.common_quality_metrics),
            "common_diagnostic_metrics": list(diff.common_diagnostic_metrics),
            "excluded_metrics": list(diff.excluded_metrics),
        },
        "overall_quality": {
            "quality_combined_mean_a": _r4(diff.quality_combined_mean_a),
            "quality_combined_mean_b": _r4(diff.quality_combined_mean_b),
            "quality_combined_mean_delta": _r4(
                diff.quality_combined_mean_delta
            ),
            "quality_combined_stddev_a": _r4(diff.quality_combined_stddev_a),
            "quality_combined_stddev_b": _r4(diff.quality_combined_stddev_b),
            "overall_pass_rate_a": _r4(diff.overall_pass_rate_a),
            "overall_pass_rate_b": _r4(diff.overall_pass_rate_b),
            "overall_pass_rate_delta": _r4(diff.overall_pass_rate_delta),
        },
        "metric_deltas": [
            _serialize_metric_delta(md) for md in diff.metric_deltas
        ],
        "case_deltas": [
            _serialize_case_delta(cd) for cd in diff.case_deltas
        ],
        "category_deltas": [
            _serialize_category_delta(cd) for cd in diff.category_deltas
        ],
        "difficulty_deltas": [
            _serialize_difficulty_delta(dd) for dd in diff.difficulty_deltas
        ],
        "failure_breakdown_delta": _serialize_failure_breakdown_delta(
            diff.failure_breakdown_delta
        ),
        "compatibility_warnings": list(diff.compatibility_warnings),
    }


def _finding_to_dict(
    finding: RegressionFinding,
) -> dict[str, Any]:
    """Serialize a ``RegressionFinding`` to a JSON-compatible dict (§4.7).

    Float values inside ``evidence`` are NOT rounded here — they were
    set by DM-4 (analyzer) and are preserved as-is.
    """
    return {
        "finding_id": finding.finding_id,
        "severity": finding.severity.value,
        "direction": finding.direction.value,
        "category": finding.category,
        "title": finding.title,
        "description": finding.description,
        "evidence": dict(finding.evidence),
        "related_case_ids": list(finding.related_case_ids),
    }


# ---------------------------------------------------------------------------
# Per-delta serializers (§4.8)
# ---------------------------------------------------------------------------


def _serialize_metric_delta(
    md: MetricDelta,
) -> dict[str, Any]:
    """Serialize a ``MetricDelta`` (§4.8.1)."""
    return {
        "metric_name": md.metric_name,
        "category": md.category,
        "mean_a": _r4(md.mean_a),
        "mean_b": _r4(md.mean_b),
        "mean_delta": _r4(md.mean_delta),
        "stddev_a": _r4(md.stddev_a),
        "stddev_b": _r4(md.stddev_b),
        "stddev_delta": _r4(md.stddev_delta),
        "pass_rate_a": _r4(md.pass_rate_a),
        "pass_rate_b": _r4(md.pass_rate_b),
        "pass_rate_delta": _r4(md.pass_rate_delta),
        "cases_scored_a": md.cases_scored_a,
        "cases_scored_b": md.cases_scored_b,
        "direction": md.direction.value,
    }


def _serialize_case_delta(
    cd: CaseDelta,
) -> dict[str, Any]:
    """Serialize a ``CaseDelta`` (§4.8.2).

    ``Optional[float]`` fields pass through ``_r4`` (None → None → JSON
    ``null``). ``per_metric_deltas`` is a dict of metric_name → delta;
    each delta value is rounded.
    """
    return {
        "case_id": cd.case_id,
        "category": cd.category,
        "difficulty": cd.difficulty,
        "quality_score_a": _r4(cd.quality_score_a),
        "quality_score_b": _r4(cd.quality_score_b),
        "quality_delta": _r4(cd.quality_delta),
        "diagnostic_ok_a": cd.diagnostic_ok_a,
        "diagnostic_ok_b": cd.diagnostic_ok_b,
        "passed_a": cd.passed_a,
        "passed_b": cd.passed_b,
        "per_metric_deltas": {
            name: _r4(delta) for name, delta in cd.per_metric_deltas.items()
        },
        "direction": cd.direction.value,
        "notable": cd.notable,
    }


def _serialize_category_delta(
    cd: CategoryDelta,
) -> dict[str, Any]:
    """Serialize a ``CategoryDelta`` (§4.8.3)."""
    return {
        "category": cd.category,
        "count_a": cd.count_a,
        "count_b": cd.count_b,
        "common_count": cd.common_count,
        "pass_rate_a": _r4(cd.pass_rate_a),
        "pass_rate_b": _r4(cd.pass_rate_b),
        "pass_rate_delta": _r4(cd.pass_rate_delta),
        "quality_mean_a": _r4(cd.quality_mean_a),
        "quality_mean_b": _r4(cd.quality_mean_b),
        "quality_mean_delta": _r4(cd.quality_mean_delta),
        "diagnostic_pass_rate_a": _r4(cd.diagnostic_pass_rate_a),
        "diagnostic_pass_rate_b": _r4(cd.diagnostic_pass_rate_b),
        "diagnostic_pass_rate_delta": _r4(cd.diagnostic_pass_rate_delta),
        "direction": cd.direction.value,
    }


def _serialize_difficulty_delta(
    dd: DifficultyDelta,
) -> dict[str, Any]:
    """Serialize a ``DifficultyDelta`` (§4.8.4)."""
    return {
        "difficulty": dd.difficulty,
        "count_a": dd.count_a,
        "count_b": dd.count_b,
        "common_count": dd.common_count,
        "pass_rate_a": _r4(dd.pass_rate_a),
        "pass_rate_b": _r4(dd.pass_rate_b),
        "pass_rate_delta": _r4(dd.pass_rate_delta),
        "quality_mean_a": _r4(dd.quality_mean_a),
        "quality_mean_b": _r4(dd.quality_mean_b),
        "quality_mean_delta": _r4(dd.quality_mean_delta),
        "direction": dd.direction.value,
    }


def _serialize_failure_breakdown_delta(
    fbd: FailureBreakdownDelta,
) -> dict[str, Any]:
    """Serialize a ``FailureBreakdownDelta`` (§4.8.5).

    All fields are integers or integer dicts — no float rounding needed.
    ``metric_failures_delta`` is copied as a plain dict.
    """
    return {
        "quality_below_threshold_a": fbd.quality_below_threshold_a,
        "quality_below_threshold_b": fbd.quality_below_threshold_b,
        "quality_below_threshold_delta": fbd.quality_below_threshold_delta,
        "metric_failures_delta": dict(fbd.metric_failures_delta),
        "diagnostic_misaligned_a": fbd.diagnostic_misaligned_a,
        "diagnostic_misaligned_b": fbd.diagnostic_misaligned_b,
        "diagnostic_misaligned_delta": fbd.diagnostic_misaligned_delta,
        "api_error_a": fbd.api_error_a,
        "api_error_b": fbd.api_error_b,
        "api_error_delta": fbd.api_error_delta,
    }
