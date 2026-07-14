"""
Calibration rule validator.

Applies the four calibration rules defined in the Calibration
Framework Specification §4:

    1. Ordinal Ranking    — scores must preserve quality ordering
    2. Range Containment   — scores must fall within expected ranges
    3. Discrimination      — scores must be separated by a minimum margin
    4. Ceiling / Floor     — scores must use the full scoring range

Each rule is metric-type-agnostic — they operate on scores, not on
how scores are produced.

Design (from CALIBRATION_FRAMEWORK_SPECIFICATION.md §4, §6.5):
    The validator is a collection of pure functions. Given the same
    inputs, they always produce the same results.
"""

from __future__ import annotations

import logging
import math
from typing import Dict, List, Optional, Tuple

from evaluation.calibration.config import CalibrationConfig
from evaluation.calibration.models import (
    QUALITY_LEVEL_ORDER,
    RULE_SEVERITY_CRITICAL,
    RULE_SEVERITY_HIGH,
    RULE_SEVERITY_MEDIUM,
    ComparisonResult,
    GoldCase,
    ObservedScore,
    RankingValidation,
    RuleResult,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def validate_all_rules(
    gold_cases: List[GoldCase],
    observed: Dict[str, List[ObservedScore]],
    comparisons: Dict[str, List[ComparisonResult]],
    config: CalibrationConfig,
) -> List[RankingValidation]:
    """Run all four calibration rules against every gold case.

    Args:
        gold_cases: The gold cases loaded from the dataset.
        observed: Per-metric observed scores from the evaluator.
        comparisons: Per-metric comparison results from the comparator.
        config: Calibration configuration with rule parameters.

    Returns:
        List of ``RankingValidation`` objects — one per gold case.
        Each contains rule results for all applicable rules.
    """
    validations: List[RankingValidation] = []

    # Pre-compute ceiling/floor per metric (across all cases).
    ceiling_floor_results = _validate_ceiling_floor(observed, config)

    for case in gold_cases:
        rule_results: Dict[str, RuleResult] = {}

        # Rule 1: Ordinal ranking (per-case, per-metric).
        for metric_name in case.expected_metric_ranges:
            result = _validate_ordinal_ranking_for_metric(
                case, observed, metric_name
            )
            rule_results[f"ordinal_ranking_{metric_name}"] = result

        # Rule 2: Range containment (per-case, per-metric).
        for metric_name in case.expected_metric_ranges:
            result = _validate_range_containment_for_metric(
                case, comparisons, metric_name
            )
            rule_results[f"range_containment_{metric_name}"] = result

        # Rule 3: Discrimination margin (per-case, per-metric).
        for metric_name in case.expected_metric_ranges:
            margin = config.get_margin(metric_name)
            result = _validate_discrimination_for_metric(
                case, observed, metric_name, margin
            )
            rule_results[f"discrimination_{metric_name}"] = result

        # Rule 4: Ceiling/floor (per-metric, across all cases).
        # These are attached to the first case that has the metric.
        for metric_name in case.expected_metric_ranges:
            if metric_name in ceiling_floor_results:
                for rule_key, cf_result in ceiling_floor_results[
                    metric_name
                ].items():
                    rule_results[f"{rule_key}_{metric_name}"] = cf_result

        all_passed = all(r.passed for r in rule_results.values())
        failures = [
            r.detail
            for r in rule_results.values()
            if not r.passed and r.severity != RULE_SEVERITY_MEDIUM
        ]

        validation = RankingValidation(
            case_id=case.case_id,
            rule_results=rule_results,
            all_rules_passed=all_passed,
            failures=failures,
        )
        validations.append(validation)

    total_failures = sum(
        1 for v in validations for r in v.rule_results.values()
        if not r.passed
    )
    logger.info(
        "Validated %d case(s): %d total rule failure(s) across all rules.",
        len(validations),
        total_failures,
    )
    return validations


# ---------------------------------------------------------------------------
# Rule 1: Ordinal Ranking (§4.1)
# ---------------------------------------------------------------------------


def _validate_ordinal_ranking_for_metric(
    case: GoldCase,
    observed: Dict[str, List[ObservedScore]],
    metric_name: str,
) -> RuleResult:
    """Check that a metric's scores preserve expected ordinal ranking.

    For every pair of gold responses where quality_level(R_a) >
    quality_level(R_b), the metric score for R_a must be >= score for R_b.

    Equal scores produce a warning (passed but noted).  Inverted scores
    produce a critical failure.
    """
    metric_scores = observed.get(metric_name, [])
    case_scores = [
        s for s in metric_scores if s.case_id == case.case_id
    ]

    if len(case_scores) < 2:
        return RuleResult(
            rule_name="ordinal_ranking",
            passed=True,
            severity=RULE_SEVERITY_CRITICAL,
            detail=(
                f"Ordinal ranking skipped for metric '{metric_name}' "
                f"on case '{case.case_id}' — fewer than 2 scored "
                f"quality levels."
            ),
            metric_name=metric_name,
            case_id=case.case_id,
        )

    # Group scores by quality level.
    by_level: Dict[str, List[float]] = {}
    for s in case_scores:
        by_level.setdefault(s.quality_level, []).append(s.score)

    # Check all pairs where level_a > level_b.
    levels_present = sorted(
        by_level.keys(),
        key=lambda q: QUALITY_LEVEL_ORDER.get(q, 0),
        reverse=True,
    )

    inversions: List[str] = []
    ties: List[str] = []

    for i, level_a in enumerate(levels_present):
        for level_b in levels_present[i + 1:]:
            if QUALITY_LEVEL_ORDER.get(level_a, 0) <= QUALITY_LEVEL_ORDER.get(
                level_b, 0
            ):
                continue

            scores_a = by_level[level_a]
            scores_b = by_level[level_b]

            # Compare means to reduce noise from multiple responses
            # at the same quality level.
            mean_a = sum(scores_a) / len(scores_a)
            mean_b = sum(scores_b) / len(scores_b)

            if mean_a < mean_b:
                inversions.append(
                    f"'{level_a}' ({mean_a:.3f}) < "
                    f"'{level_b}' ({mean_b:.3f})"
                )
            elif mean_a == mean_b:
                ties.append(
                    f"'{level_a}' ({mean_a:.3f}) == "
                    f"'{level_b}' ({mean_b:.3f})"
                )

    if inversions:
        return RuleResult(
            rule_name="ordinal_ranking",
            passed=False,
            severity=RULE_SEVERITY_CRITICAL,
            detail=(
                f"Ordinal ranking FAILED for metric '{metric_name}' "
                f"on case '{case.case_id}': "
                f"{'; '.join(inversions)}."
            ),
            metric_name=metric_name,
            case_id=case.case_id,
        )
    elif ties:
        return RuleResult(
            rule_name="ordinal_ranking",
            passed=True,  # ties are warnings, not failures
            severity=RULE_SEVERITY_CRITICAL,
            detail=(
                f"Ordinal ranking passed with tie(s) for metric "
                f"'{metric_name}' on case '{case.case_id}': "
                f"{'; '.join(ties)}."
            ),
            metric_name=metric_name,
            case_id=case.case_id,
        )
    else:
        return RuleResult(
            rule_name="ordinal_ranking",
            passed=True,
            severity=RULE_SEVERITY_CRITICAL,
            detail=(
                f"Ordinal ranking passed for metric '{metric_name}' "
                f"on case '{case.case_id}'."
            ),
            metric_name=metric_name,
            case_id=case.case_id,
        )


# ---------------------------------------------------------------------------
# Rule 2: Range Containment (§4.2)
# ---------------------------------------------------------------------------


def _validate_range_containment_for_metric(
    case: GoldCase,
    comparisons: Dict[str, List[ComparisonResult]],
    metric_name: str,
) -> RuleResult:
    """Check that a metric's scores fall within expected ranges.

    Uses the ComparisonResult objects already computed by the comparator.
    A failure status on any comparison for this case+metric constitutes
    a range containment failure.
    """
    metric_comps = comparisons.get(metric_name, [])
    case_comps = [c for c in metric_comps if c.case_id == case.case_id]

    if not case_comps:
        return RuleResult(
            rule_name="range_containment",
            passed=True,
            severity=RULE_SEVERITY_HIGH,
            detail=(
                f"Range containment skipped for metric '{metric_name}' "
                f"on case '{case.case_id}' — no comparisons found."
            ),
            metric_name=metric_name,
            case_id=case.case_id,
        )

    failures = [c for c in case_comps if c.is_failure]
    warnings = [c for c in case_comps if c.is_warning]
    in_range = [c for c in case_comps if c.is_in_range]

    if failures:
        failure_details = "; ".join(
            f"'{f.quality_level}': {f.observed_score:.3f}"
            for f in failures
        )
        return RuleResult(
            rule_name="range_containment",
            passed=False,
            severity=RULE_SEVERITY_HIGH,
            detail=(
                f"Range containment FAILED for metric '{metric_name}' "
                f"on case '{case.case_id}': {failure_details}."
            ),
            metric_name=metric_name,
            case_id=case.case_id,
        )
    elif warnings:
        return RuleResult(
            rule_name="range_containment",
            passed=True,
            severity=RULE_SEVERITY_HIGH,
            detail=(
                f"Range containment passed with warning(s) for metric "
                f"'{metric_name}' on case '{case.case_id}': "
                f"{len(warnings)} score(s) in tolerance band."
            ),
            metric_name=metric_name,
            case_id=case.case_id,
        )
    else:
        return RuleResult(
            rule_name="range_containment",
            passed=True,
            severity=RULE_SEVERITY_HIGH,
            detail=(
                f"Range containment passed for metric '{metric_name}' "
                f"on case '{case.case_id}': "
                f"{len(in_range)}/{len(case_comps)} in range."
            ),
            metric_name=metric_name,
            case_id=case.case_id,
        )


# ---------------------------------------------------------------------------
# Rule 3: Discrimination Margin (§4.3)
# ---------------------------------------------------------------------------


def _validate_discrimination_for_metric(
    case: GoldCase,
    observed: Dict[str, List[ObservedScore]],
    metric_name: str,
    min_margin: float,
) -> RuleResult:
    """Check that scores for different quality levels are well-separated.

    Requires: score_high - score_low >= MIN_MARGIN
    """
    metric_scores = observed.get(metric_name, [])
    case_scores = [
        s for s in metric_scores if s.case_id == case.case_id
    ]

    if len(case_scores) < 2:
        return RuleResult(
            rule_name="discrimination",
            passed=True,
            severity=RULE_SEVERITY_MEDIUM,
            detail=(
                f"Discrimination margin skipped for metric "
                f"'{metric_name}' on case '{case.case_id}' — "
                f"fewer than 2 scored quality levels."
            ),
            metric_name=metric_name,
            case_id=case.case_id,
        )

    # Group by quality level and compute means.
    by_level: Dict[str, List[float]] = {}
    for s in case_scores:
        by_level.setdefault(s.quality_level, []).append(s.score)

    level_means = {
        level: sum(scores) / len(scores)
        for level, scores in by_level.items()
    }

    highest_level = max(
        level_means.keys(),
        key=lambda q: QUALITY_LEVEL_ORDER.get(q, 0),
    )
    lowest_level = min(
        level_means.keys(),
        key=lambda q: QUALITY_LEVEL_ORDER.get(q, 0),
    )

    score_high = level_means[highest_level]
    score_low = level_means[lowest_level]
    margin = score_high - score_low

    if margin >= min_margin:
        return RuleResult(
            rule_name="discrimination",
            passed=True,
            severity=RULE_SEVERITY_MEDIUM,
            detail=(
                f"Discrimination margin passed for metric "
                f"'{metric_name}' on case '{case.case_id}': "
                f"margin={margin:.3f} >= {min_margin:.3f} "
                f"('{highest_level}'={score_high:.3f} vs "
                f"'{lowest_level}'={score_low:.3f})."
            ),
            metric_name=metric_name,
            case_id=case.case_id,
            observed_value=margin,
            expected_value=f">= {min_margin}",
        )
    else:
        return RuleResult(
            rule_name="discrimination",
            passed=False,
            severity=RULE_SEVERITY_MEDIUM,
            detail=(
                f"Discrimination margin FAILED for metric "
                f"'{metric_name}' on case '{case.case_id}': "
                f"margin={margin:.3f} < {min_margin:.3f} "
                f"('{highest_level}'={score_high:.3f} vs "
                f"'{lowest_level}'={score_low:.3f})."
            ),
            metric_name=metric_name,
            case_id=case.case_id,
            observed_value=margin,
            expected_value=f">= {min_margin}",
        )


# ---------------------------------------------------------------------------
# Rule 4: Ceiling / Floor Detection (§4.4)
# ---------------------------------------------------------------------------


def _validate_ceiling_floor(
    observed: Dict[str, List[ObservedScore]],
    config: CalibrationConfig,
) -> Dict[str, Dict[str, RuleResult]]:
    """Detect ceiling and floor effects per metric across all cases.

    Ceiling: p90 >= ceiling_threshold AND p10 >= ceiling_p10_threshold
    Floor:   p10 <= floor_threshold AND p90 <= floor_p90_threshold
    """
    results: Dict[str, Dict[str, RuleResult]] = {}

    for metric_name, scores in observed.items():
        if not scores:
            continue

        score_values = [s.score for s in scores]
        p10, p90 = _percentiles(score_values, 10), _percentiles(
            score_values, 90
        )

        metric_results: Dict[str, RuleResult] = {}

        # Ceiling check.
        ceiling = (
            p90 >= config.ceiling_threshold
            and p10 >= config.ceiling_p10_threshold
        )
        if ceiling:
            metric_results["ceiling"] = RuleResult(
                rule_name="ceiling_detection",
                passed=False,
                severity=RULE_SEVERITY_MEDIUM,
                detail=(
                    f"Ceiling detected for metric '{metric_name}': "
                    f"p10={p10:.3f} >= {config.ceiling_p10_threshold}, "
                    f"p90={p90:.3f} >= {config.ceiling_threshold}. "
                    f"Scores cluster near 1.0 — metric may be too lenient."
                ),
                metric_name=metric_name,
                observed_value=p90,
                expected_value=(
                    f"p90 < {config.ceiling_threshold} "
                    f"OR p10 < {config.ceiling_p10_threshold}"
                ),
            )
        else:
            metric_results["ceiling"] = RuleResult(
                rule_name="ceiling_detection",
                passed=True,
                severity=RULE_SEVERITY_MEDIUM,
                detail=(
                    f"No ceiling detected for metric '{metric_name}': "
                    f"p10={p10:.3f}, p90={p90:.3f}."
                ),
                metric_name=metric_name,
            )

        # Floor check.
        floor = (
            p10 <= config.floor_threshold
            and p90 <= config.floor_p90_threshold
        )
        if floor:
            metric_results["floor"] = RuleResult(
                rule_name="floor_detection",
                passed=False,
                severity=RULE_SEVERITY_MEDIUM,
                detail=(
                    f"Floor detected for metric '{metric_name}': "
                    f"p10={p10:.3f} <= {config.floor_threshold}, "
                    f"p90={p90:.3f} <= {config.floor_p90_threshold}. "
                    f"Scores cluster near 0.0 — metric may be too strict."
                ),
                metric_name=metric_name,
                observed_value=p10,
                expected_value=(
                    f"p10 > {config.floor_threshold} "
                    f"OR p90 > {config.floor_p90_threshold}"
                ),
            )
        else:
            metric_results["floor"] = RuleResult(
                rule_name="floor_detection",
                passed=True,
                severity=RULE_SEVERITY_MEDIUM,
                detail=(
                    f"No floor detected for metric '{metric_name}': "
                    f"p10={p10:.3f}, p90={p90:.3f}."
                ),
                metric_name=metric_name,
            )

        results[metric_name] = metric_results

    return results


# ---------------------------------------------------------------------------
# Statistical helpers
# ---------------------------------------------------------------------------


def _percentiles(values: List[float], p: int) -> float:
    """Compute the p-th percentile of a list of values.

    Uses linear interpolation between closest ranks.

    Args:
        values: List of numeric values.
        p: Percentile to compute (0–100).

    Returns:
        The p-th percentile value.
    """
    if not values:
        return 0.0

    sorted_values = sorted(values)
    n = len(sorted_values)

    if p <= 0:
        return sorted_values[0]
    if p >= 100:
        return sorted_values[-1]

    # Linear interpolation between closest ranks.
    rank = (p / 100.0) * (n - 1)
    lower_idx = int(math.floor(rank))
    upper_idx = int(math.ceil(rank))

    if lower_idx == upper_idx:
        return sorted_values[lower_idx]

    fraction = rank - lower_idx
    return sorted_values[lower_idx] * (1 - fraction) + sorted_values[
        upper_idx
    ] * fraction


def compute_score_distribution(
    scores: List[float],
) -> Tuple[float, float, float, float, float, float, float]:
    """Compute full distribution statistics for a list of scores.

    Args:
        scores: List of score values.

    Returns:
        Tuple of (mean, median, std_dev, min, max, p10, p90).
    """
    if not scores:
        return (0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)

    n = len(scores)
    mean = sum(scores) / n
    sorted_scores = sorted(scores)

    # Median.
    if n % 2 == 1:
        median = sorted_scores[n // 2]
    else:
        median = (sorted_scores[n // 2 - 1] + sorted_scores[n // 2]) / 2.0

    # Standard deviation.
    variance = sum((s - mean) ** 2 for s in scores) / n
    std_dev = math.sqrt(variance)

    return (
        mean,
        median,
        std_dev,
        sorted_scores[0],
        sorted_scores[-1],
        _percentiles(scores, 10),
        _percentiles(scores, 90),
    )
