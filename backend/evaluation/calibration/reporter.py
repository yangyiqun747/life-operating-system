"""
Calibration report generator.

Aggregates comparison and validation results into a structured
``CalibrationReport`` and writes it to disk as ``calibration_report.json``.

Design (from CALIBRATION_FRAMEWORK_SPECIFICATION.md §5, §6.6):
    The report is the sole output artifact of a calibration run.
    No thresholds are modified automatically — the report provides
    evidence and recommendations; threshold changes are a separate,
    human-reviewed action.
"""

from __future__ import annotations

import json
import logging
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from evaluation.calibration.config import CalibrationConfig
from evaluation.calibration.models import (
    OVERALL_DEGRADED,
    OVERALL_HEALTHY,
    OVERALL_WARNING,
    RULE_SEVERITY_CRITICAL,
    RULE_SEVERITY_HIGH,
    CalibrationFailure,
    CalibrationRecommendation,
    CalibrationReport,
    CalibrationSummary,
    ComparisonResult,
    MetricCalibrationResult,
    ObservedScore,
    RankingValidation,
    RuleResult,
    RuleSummary,
    ScoreDistribution,
)
from evaluation.calibration.validator import compute_score_distribution

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def generate_report(
    *,
    gold_cases: list,
    observed: Dict[str, List[ObservedScore]],
    comparisons: Dict[str, List[ComparisonResult]],
    validations: List[RankingValidation],
    config: CalibrationConfig,
    run_metadata: Optional[Dict[str, Any]] = None,
) -> CalibrationReport:
    """Aggregate all calibration results into a structured report.

    Args:
        gold_cases: The original gold cases used in this run.
        observed: Per-metric observed scores.
        comparisons: Per-metric comparison results.
        validations: Per-case ranking validations.
        config: The calibration configuration used.
        run_metadata: Optional additional metadata (versions, env, etc.).

    Returns:
        A fully populated ``CalibrationReport``.
    """
    run_id = str(uuid.uuid4())[:8]
    timestamp = datetime.now(timezone.utc).isoformat()

    # Determine which metrics were actually calibrated (must have
    # at least one observed score to count).
    metrics_calibrated = sorted(
        name for name, scores in observed.items() if scores
    )

    # Build per-metric results.
    metric_results = _build_metric_results(
        metrics_calibrated, observed, comparisons, validations
    )

    # Build failure list.
    failures = _build_failures(validations, comparisons)

    # Build summary.
    summary = _build_summary(validations, metric_results, failures)

    # Build recommendations.
    recommendations = _build_recommendations(
        metric_results, failures, comparisons, validations
    )

    # Count cases with failures.
    case_ids_with_failures: set = set()
    for f in failures:
        case_ids_with_failures.add(f.case_id)

    report = CalibrationReport(
        run_id=run_id,
        timestamp=timestamp,
        dataset_path=config.gold_dataset_path,
        metrics_calibrated=metrics_calibrated,
        cases_total=len(gold_cases),
        cases_evaluated=len(gold_cases),
        cases_with_failures=len(case_ids_with_failures),
        summary=summary,
        metric_results=metric_results,
        failures=failures,
        recommendations=recommendations,
        metadata=run_metadata or {},
    )

    logger.info(
        "Calibration report '%s' generated: status=%s, "
        "%d metric(s), %d failure(s), %d recommendation(s).",
        run_id,
        summary.overall_status,
        len(metric_results),
        len(failures),
        len(recommendations),
    )
    return report


def write_report(
    report: CalibrationReport,
    output_dir: str,
) -> str:
    """Write a calibration report to disk as JSON.

    Args:
        report: The populated CalibrationReport.
        output_dir: Directory to write the report file into.

    Returns:
        The path to the written report file.

    Raises:
        OSError: If the output directory cannot be created or the file
            cannot be written.
    """
    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    filename = f"calibration_report_{report.run_id}.json"
    file_path = out_path / filename

    report_dict = _report_to_dict(report)

    with open(file_path, "w", encoding="utf-8") as fh:
        json.dump(report_dict, fh, indent=2, ensure_ascii=False)

    logger.info(
        "Calibration report written: %s (%d bytes).",
        file_path,
        file_path.stat().st_size,
    )
    return str(file_path)


# ---------------------------------------------------------------------------
# Report section builders
# ---------------------------------------------------------------------------


def _build_metric_results(
    metrics_calibrated: List[str],
    observed: Dict[str, List[ObservedScore]],
    comparisons: Dict[str, List[ComparisonResult]],
    validations: List[RankingValidation],
) -> List[MetricCalibrationResult]:
    """Build per-metric calibration result objects."""
    results: List[MetricCalibrationResult] = []

    for metric_name in metrics_calibrated:
        metric_scores = observed.get(metric_name, [])
        metric_comps = comparisons.get(metric_name, [])

        if not metric_scores:
            results.append(
                MetricCalibrationResult(
                    metric_name=metric_name,
                    cases_scored=0,
                    status=OVERALL_HEALTHY,
                )
            )
            continue

        score_values = [s.score for s in metric_scores]

        # Distribution.
        dist = compute_score_distribution(score_values)
        distribution = ScoreDistribution(
            mean=round(dist[0], 4),
            median=round(dist[1], 4),
            std_dev=round(dist[2], 4),
            min=round(dist[3], 4),
            max=round(dist[4], 4),
            p10=round(dist[5], 4),
            p90=round(dist[6], 4),
        )

        # Count in_range / warning / failure.
        in_range_count = sum(1 for c in metric_comps if c.is_in_range)
        warning_count = sum(1 for c in metric_comps if c.is_warning)
        failure_count = sum(1 for c in metric_comps if c.is_failure)
        total = len(metric_comps)

        # Rule failure counts.
        rule_failures: Dict[str, int] = {}
        has_ceiling = False
        has_floor = False

        for v in validations:
            for rule_key, rr in v.rule_results.items():
                if rr.metric_name != metric_name:
                    continue
                if not rr.passed:
                    # Extract base rule name (strip metric suffix).
                    base_name = _base_rule_name(rule_key, metric_name)
                    rule_failures[base_name] = (
                        rule_failures.get(base_name, 0) + 1
                    )
                if rr.rule_name == "ceiling_detection" and not rr.passed:
                    has_ceiling = True
                if rr.rule_name == "floor_detection" and not rr.passed:
                    has_floor = True

        # Determine metric status.
        if failure_count > 0 or rule_failures:
            has_critical = any(
                f"ordinal_ranking" in k.lower() for k in rule_failures
            )
            metric_status = (
                OVERALL_DEGRADED if has_critical else OVERALL_WARNING
            )
        else:
            metric_status = OVERALL_HEALTHY

        in_range_rate = (
            in_range_count / total if total > 0 else 1.0
        )

        results.append(
            MetricCalibrationResult(
                metric_name=metric_name,
                cases_scored=len({s.case_id for s in metric_scores}),
                in_range=in_range_count,
                warnings=warning_count,
                failures=failure_count,
                in_range_rate=round(in_range_rate, 4),
                score_distribution=distribution,
                rule_failures=rule_failures,
                ceiling_detected=has_ceiling,
                floor_detected=has_floor,
                status=metric_status,
            )
        )

    return results


def _build_failures(
    validations: List[RankingValidation],
    comparisons: Dict[str, List[ComparisonResult]],
) -> List[CalibrationFailure]:
    """Build the list of all rule violations."""
    failures: List[CalibrationFailure] = []

    # From validations: rule-based failures.
    for v in validations:
        for rule_key, rr in v.rule_results.items():
            if rr.passed:
                continue  # only collect failures

            case_id = rr.case_id or v.case_id
            metric_name = rr.metric_name or "unknown"

            failures.append(
                CalibrationFailure(
                    case_id=case_id,
                    metric_name=metric_name,
                    rule=rr.rule_name,
                    severity=rr.severity,
                    observed_value=(
                        rr.observed_value
                        if rr.observed_value is not None
                        else 0.0
                    ),
                    expected_value=rr.expected_value or "",
                    deviation=0.0,
                    detail=rr.detail,
                )
            )

    # From comparisons: range containment failures not already captured
    # in validations (defensive — validations should cover these).
    seen_keys: set = set()
    for f in failures:
        seen_keys.add((f.case_id, f.metric_name, f.rule))

    for comps in comparisons.values():
        for c in comps:
            if not c.is_failure:
                continue
            key = (c.case_id, c.metric_name, "range_containment")
            if key in seen_keys:
                continue
            seen_keys.add(key)
            failures.append(
                CalibrationFailure(
                    case_id=c.case_id,
                    metric_name=c.metric_name,
                    rule="range_containment",
                    severity=RULE_SEVERITY_HIGH,
                    observed_value=c.observed_score,
                    expected_value=(
                        f"[{c.expected_score_range.lower_bound:.2f}, "
                        f"{c.expected_score_range.upper_bound:.2f}]"
                    ),
                    deviation=c.deviation,
                    detail=c.detail,
                )
            )

    return failures


def _build_summary(
    validations: List[RankingValidation],
    metric_results: List[MetricCalibrationResult],
    failures: List[CalibrationFailure],
) -> CalibrationSummary:
    """Build the aggregate calibration summary."""
    # Rule summaries.
    rules_summary: Dict[str, RuleSummary] = {}

    # Counters for each rule across all validations.
    rule_counters: Dict[str, Dict[str, int]] = {}

    for v in validations:
        for rule_key, rr in v.rule_results.items():
            base_name = rr.rule_name
            if base_name not in rule_counters:
                rule_counters[base_name] = {
                    "total": 0,
                    "passed": 0,
                    "warnings": 0,
                    "failed": 0,
                }
            rule_counters[base_name]["total"] += 1
            if rr.passed:
                if rr.is_warning:
                    rule_counters[base_name]["warnings"] += 1
                else:
                    rule_counters[base_name]["passed"] += 1
            else:
                rule_counters[base_name]["failed"] += 1

    for rule_name, counts in rule_counters.items():
        rules_summary[rule_name] = RuleSummary(
            total_checks=counts["total"],
            passed=counts["passed"],
            warnings=counts["warnings"],
            failed=counts["failed"],
        )

    # Metric health.
    metrics_healthy = sum(
        1 for m in metric_results if m.status == OVERALL_HEALTHY
    )
    metrics_degraded = sum(
        1 for m in metric_results if m.status != OVERALL_HEALTHY
    )

    # Cases fully passing.
    cases_fully_passing = sum(
        1 for v in validations if v.all_rules_passed
    )

    # Overall status.
    if not failures:
        overall_status = OVERALL_HEALTHY
    elif any(
        f.severity == RULE_SEVERITY_CRITICAL for f in failures
    ):
        overall_status = OVERALL_DEGRADED
    else:
        overall_status = OVERALL_WARNING

    return CalibrationSummary(
        overall_status=overall_status,
        rules_summary=rules_summary,
        metrics_healthy=metrics_healthy,
        metrics_degraded=metrics_degraded,
        cases_fully_passing=cases_fully_passing,
    )


def _build_recommendations(
    metric_results: List[MetricCalibrationResult],
    failures: List[CalibrationFailure],
    comparisons: Dict[str, List[ComparisonResult]],
    validations: List[RankingValidation],
) -> List[CalibrationRecommendation]:
    """Generate threshold and metric recommendations.

    Follows the recommendation logic from spec §6.6.
    """
    recommendations: List[CalibrationRecommendation] = []

    for mr in metric_results:
        # Ordinal ranking failures → metric_review.
        ordinal_failures = [
            f for f in failures
            if f.metric_name == mr.metric_name
            and "ordinal" in f.rule.lower()
        ]
        if ordinal_failures:
            recommendations.append(
                CalibrationRecommendation(
                    metric_name=mr.metric_name,
                    recommendation_type="metric_review",
                    confidence="high",
                    rationale=(
                        f"Ordinal ranking failed on "
                        f"{len(ordinal_failures)} case(s). "
                        f"The metric's scoring logic may have a "
                        f"fundamental validity issue — it cannot "
                        f"distinguish higher from lower quality "
                        f"responses. Debug the scoring function."
                    ),
                    evidence=[f.case_id for f in ordinal_failures],
                )
            )

        # Range containment failures ≥ 30% → threshold_adjust or
        # investigate_drift.
        if mr.cases_scored > 0:
            range_failure_rate = mr.failures / max(
                len(comparisons.get(mr.metric_name, [])), 1
            )
            if range_failure_rate >= 0.3:
                # Determine direction.
                metric_comps = comparisons.get(mr.metric_name, [])
                undershoots = sum(
                    1 for c in metric_comps
                    if c.is_failure and c.deviation < 0
                )
                overshoots = sum(
                    1 for c in metric_comps
                    if c.is_failure and c.deviation > 0
                )

                if undershoots > overshoots:
                    rec_type = "threshold_adjust"
                    rec_rationale = (
                        f"Range containment failed on "
                        f"{mr.failures} observation(s) "
                        f"(mostly undershoots). "
                        f"Consider lowering thresholds or "
                        f"investigating whether metric scoring "
                        f"has become stricter."
                    )
                elif overshoots > undershoots:
                    rec_type = "range_update"
                    rec_rationale = (
                        f"Range containment failed on "
                        f"{mr.failures} observation(s) "
                        f"(mostly overshoots). "
                        f"Expected ranges may be too narrow, "
                        f"or the metric may have a ceiling effect."
                    )
                else:
                    rec_type = "investigate_drift"
                    rec_rationale = (
                        f"Range containment failed on "
                        f"{mr.failures} observation(s) "
                        f"(mixed direction). "
                        f"Investigate for metric or model drift."
                    )

                recommendations.append(
                    CalibrationRecommendation(
                        metric_name=mr.metric_name,
                        recommendation_type=rec_type,
                        confidence=(
                            "high"
                            if range_failure_rate >= 0.5
                            else "medium"
                        ),
                        rationale=rec_rationale,
                    )
                )

        # Ceiling detected → metric_review.
        if mr.ceiling_detected:
            recommendations.append(
                CalibrationRecommendation(
                    metric_name=mr.metric_name,
                    recommendation_type="metric_review",
                    confidence="high",
                    rationale=(
                        f"Ceiling effect detected: p10={mr.score_distribution.p10:.3f}, "
                        f"p90={mr.score_distribution.p90:.3f}. "
                        f"The metric's scoring function may be too "
                        f"lenient — it cannot distinguish quality "
                        f"above a certain level. Review scoring "
                        f"criteria for high-quality responses."
                    ),
                )
            )

        # Floor detected → metric_review.
        if mr.floor_detected:
            recommendations.append(
                CalibrationRecommendation(
                    metric_name=mr.metric_name,
                    recommendation_type="metric_review",
                    confidence="high",
                    rationale=(
                        f"Floor effect detected: p10={mr.score_distribution.p10:.3f}, "
                        f"p90={mr.score_distribution.p90:.3f}. "
                        f"The metric's scoring function may be too "
                        f"strict — it fails to recognise quality in "
                        f"low-scoring responses. Review scoring "
                        f"criteria for poor-quality responses."
                    ),
                )
            )

    return recommendations


# ---------------------------------------------------------------------------
# Serialisation helpers
# ---------------------------------------------------------------------------


def _report_to_dict(report: CalibrationReport) -> Dict[str, Any]:
    """Convert a CalibrationReport to a JSON-serialisable dict."""
    return {
        "run_id": report.run_id,
        "timestamp": report.timestamp,
        "dataset_path": report.dataset_path,
        "metrics_calibrated": report.metrics_calibrated,
        "cases_total": report.cases_total,
        "cases_evaluated": report.cases_evaluated,
        "cases_with_failures": report.cases_with_failures,
        "summary": {
            "overall_status": report.summary.overall_status,
            "metrics_healthy": report.summary.metrics_healthy,
            "metrics_degraded": report.summary.metrics_degraded,
            "cases_fully_passing": report.summary.cases_fully_passing,
            "rules_summary": {
                name: {
                    "total_checks": rs.total_checks,
                    "passed": rs.passed,
                    "warnings": rs.warnings,
                    "failed": rs.failed,
                    "pass_rate": round(rs.pass_rate, 4),
                }
                for name, rs in report.summary.rules_summary.items()
            },
        },
        "metric_results": [
            {
                "metric_name": mr.metric_name,
                "metric_version": mr.metric_version,
                "metric_type": mr.metric_type,
                "metric_category": mr.metric_category,
                "cases_scored": mr.cases_scored,
                "in_range": mr.in_range,
                "warnings": mr.warnings,
                "failures": mr.failures,
                "in_range_rate": mr.in_range_rate,
                "score_distribution": {
                    "mean": mr.score_distribution.mean,
                    "median": mr.score_distribution.median,
                    "std_dev": mr.score_distribution.std_dev,
                    "min": mr.score_distribution.min,
                    "max": mr.score_distribution.max,
                    "p10": mr.score_distribution.p10,
                    "p90": mr.score_distribution.p90,
                },
                "rule_failures": mr.rule_failures,
                "ceiling_detected": mr.ceiling_detected,
                "floor_detected": mr.floor_detected,
                "status": mr.status,
            }
            for mr in report.metric_results
        ],
        "failures": [
            {
                "case_id": f.case_id,
                "metric_name": f.metric_name,
                "rule": f.rule,
                "severity": f.severity,
                "observed_value": f.observed_value,
                "expected_value": f.expected_value,
                "deviation": f.deviation,
                "detail": f.detail,
            }
            for f in report.failures
        ],
        "recommendations": [
            {
                "metric_name": r.metric_name,
                "recommendation_type": r.recommendation_type,
                "current_value": r.current_value,
                "recommended_value": r.recommended_value,
                "confidence": r.confidence,
                "evidence": r.evidence,
                "rationale": r.rationale,
            }
            for r in report.recommendations
        ],
        "metadata": report.metadata,
    }


def _base_rule_name(rule_key: str, metric_name: str) -> str:
    """Extract the base rule name from a composite key.

    E.g., "ordinal_ranking_warmth" → "ordinal_ranking"
    """
    # Remove the metric name suffix if present.
    suffix = f"_{metric_name}"
    if rule_key.endswith(suffix):
        return rule_key[: -len(suffix)]
    return rule_key
