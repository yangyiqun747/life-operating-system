"""
Score comparator — compare observed scores against expected ranges.

Compares each ``ObservedScore`` against its ``MetricRange`` and
produces a ``ComparisonResult`` with the appropriate status
(in_range / warning / failure).

Design (from CALIBRATION_FRAMEWORK_SPECIFICATION.md §3.4, §6.5):
    The comparator is a pure function — given the same observed
    scores, it always produces the same comparisons.  This makes
    calibration results reproducible.
"""

from __future__ import annotations

import logging
from typing import Dict, List

from evaluation.calibration.models import (
    COMPARISON_FAILURE,
    COMPARISON_IN_RANGE,
    COMPARISON_WARNING,
    ComparisonResult,
    ComparisonResultCollection,
    GoldCase,
    MetricRange,
    ObservedScore,
    ScoreRange,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def compare_scores(
    observed: Dict[str, List[ObservedScore]],
) -> Dict[str, List[ComparisonResult]]:
    """Compare every observed score against its expected range.

    For each ``ObservedScore``, retrieves the expected ``ScoreRange``
    for the response's quality level from the ``MetricRange``, then
    classifies the score as in_range, warning, or failure.

    Args:
        observed: Per-metric observed scores from the evaluator.

    Returns:
        Dict mapping metric_name → list of ComparisonResult objects.
        Metrics with zero observed scores appear as empty lists.

    Status determination (from spec §3.4):

        ============================================= =============
        Condition                                      Status
        ============================================= =============
        ``lower_bound <= score <= upper_bound``        ``in_range``
        ``lower_bound - tol <= score < lower_bound``   ``warning`` (low)
        ``upper_bound < score <= upper_bound + tol``   ``warning`` (high)
        ``score < lower_bound - tolerance``            ``failure`` (undershoot)
        ``score > upper_bound + tolerance``            ``failure`` (overshoot)
        ============================================= =============
    """
    comparisons: Dict[str, List[ComparisonResult]] = {}

    for metric_name, scores in observed.items():
        metric_comparisons: List[ComparisonResult] = []
        for obs in scores:
            result = _compare_one(obs)
            metric_comparisons.append(result)
        comparisons[metric_name] = metric_comparisons

    total_in_range = sum(
        1 for cl in comparisons.values() for c in cl if c.is_in_range
    )
    total_warnings = sum(
        1 for cl in comparisons.values() for c in cl if c.is_warning
    )
    total_failures = sum(
        1 for cl in comparisons.values() for c in cl if c.is_failure
    )

    logger.info(
        "Compared %d score(s): %d in_range, %d warning(s), %d failure(s).",
        total_in_range + total_warnings + total_failures,
        total_in_range,
        total_warnings,
        total_failures,
    )
    return comparisons


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _compare_one(obs: ObservedScore) -> ComparisonResult:
    """Compare a single observed score against its expected range.

    Args:
        obs: An observed score from the evaluator.

    Returns:
        A ComparisonResult with status and deviation.
    """
    metric_range: MetricRange = obs.expected_range
    quality_level: str = obs.quality_level
    tolerance: float = metric_range.tolerance

    # Get the ScoreRange for this quality level.
    score_range: ScoreRange = metric_range.get_range(quality_level)

    # Check containment with and without tolerance.
    in_exact_range = score_range.contains(obs.score, tolerance=0.0)
    in_tolerance_range = score_range.contains(obs.score, tolerance=tolerance)

    deviation = score_range.deviation(obs.score)

    if in_exact_range:
        status = COMPARISON_IN_RANGE
        detail = (
            f"Score {obs.score:.3f} is within expected range "
            f"[{score_range.lower_bound:.2f}, {score_range.upper_bound:.2f}] "
            f"for quality level '{quality_level}'."
        )
    elif in_tolerance_range:
        status = COMPARISON_WARNING
        if obs.score < score_range.lower_bound:
            direction = "slightly below"
        else:
            direction = "slightly above"
        detail = (
            f"Score {obs.score:.3f} is {direction} expected range "
            f"[{score_range.lower_bound:.2f}, {score_range.upper_bound:.2f}] "
            f"(within tolerance ±{tolerance:.2f}) "
            f"for quality level '{quality_level}'."
        )
    else:
        status = COMPARISON_FAILURE
        if deviation < 0:
            direction = "undershoots"
        else:
            direction = "overshoots"
        detail = (
            f"Score {obs.score:.3f} {direction} expected range "
            f"[{score_range.lower_bound:.2f}, {score_range.upper_bound:.2f}] "
            f"by {abs(deviation):.3f} (tolerance ±{tolerance:.2f}) "
            f"for quality level '{quality_level}'."
        )

    return ComparisonResult(
        case_id=obs.case_id,
        metric_name=obs.metric_name,
        quality_level=quality_level,
        observed_score=obs.score,
        expected_score_range=score_range,
        deviation=deviation,
        status=status,
        detail=detail,
    )


# ---------------------------------------------------------------------------
# Aggregation helpers
# ---------------------------------------------------------------------------


def get_comparison_summary(
    comparisons: Dict[str, List[ComparisonResult]],
) -> Dict[str, Dict[str, int]]:
    """Aggregate comparison counts per metric.

    Args:
        comparisons: Per-metric comparison results.

    Returns:
        Dict mapping metric_name → {"in_range": n, "warning": n,
        "failure": n, "total": n}.
    """
    summary: Dict[str, Dict[str, int]] = {}
    for metric_name, comps in comparisons.items():
        summary[metric_name] = {
            "in_range": sum(1 for c in comps if c.is_in_range),
            "warning": sum(1 for c in comps if c.is_warning),
            "failure": sum(1 for c in comps if c.is_failure),
            "total": len(comps),
        }
    return summary


def get_failures(
    comparisons: Dict[str, List[ComparisonResult]],
) -> List[ComparisonResult]:
    """Return all comparison results with status 'failure'."""
    result: List[ComparisonResult] = []
    for comps in comparisons.values():
        result.extend(c for c in comps if c.is_failure)
    return result
