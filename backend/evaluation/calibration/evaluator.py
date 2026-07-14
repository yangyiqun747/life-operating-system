"""
Gold-case metric executor.

Executes active metrics against gold cases, producing observed scores.
Scores each gold response against every metric whose name appears in
the case's ``expected_metric_ranges``.

Design (from CALIBRATION_FRAMEWORK_SPECIFICATION.md §6.4):
    CalibrationEvaluator takes gold cases and a metric registry,
    scores each gold response with each applicable metric, and
    produces a per-metric list of ObservedScore objects.

    This module is the calibration-specific equivalent of the
    Evaluation Runner's EVALUATE phase.  It deliberately does not
    reuse the Runner's pipeline — calibration needs per-case metric
    dispatch control (only scoring metrics listed in
    ``expected_metric_ranges``) that the Runner does not provide.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from evaluation.calibration.models import (
    GoldCase,
    ObservedScore,
)
from evaluation.metrics.base import Metric
from evaluation.runner.models import EvaluationResult, ExecutionMetadata

logger = logging.getLogger(__name__)


class CalibrationEvaluator:
    """Execute active metrics against gold cases.

    Constructs ``EvaluationResult`` objects from gold response text
    and scores them with each applicable metric.  The same metric
    interface is used as in production evaluation — no wrapper or
    adapter is introduced.

    Usage::

        evaluator = CalibrationEvaluator(metrics)
        observed = evaluator.evaluate(gold_cases)
    """

    def __init__(
        self,
        metrics: Dict[str, Metric],
    ) -> None:
        """Initialise the evaluator with a metric registry.

        Args:
            metrics: Mapping of metric name → Metric instance.
                Only metrics whose names appear in a gold case's
                ``expected_metric_ranges`` will be invoked.
        """
        self._metrics = metrics

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def evaluate(
        self,
        gold_cases: List[GoldCase],
    ) -> Dict[str, List[ObservedScore]]:
        """Score every gold response against every applicable metric.

        Args:
            gold_cases: Validated gold cases from the loader.

        Returns:
            Dict mapping metric_name → list of ObservedScore objects.
            Metrics with zero applicable cases appear as empty lists.

            Cases where a metric is listed in ``expected_metric_ranges``
            but not found in the registry are silently skipped with a
            warning log — the case is not scored for that metric.
        """
        # Initialise accumulator: one list per metric that appears in
        # any gold case's expected_metric_ranges.
        all_metric_names: set[str] = set()
        for case in gold_cases:
            all_metric_names.update(case.expected_metric_ranges.keys())

        observed: Dict[str, List[ObservedScore]] = {
            name: [] for name in all_metric_names
        }

        for case in gold_cases:
            self._evaluate_case(case, observed)

        total = sum(len(v) for v in observed.values())
        logger.info(
            "Evaluated %d gold case(s) → %d observed score(s) "
            "across %d metric(s).",
            len(gold_cases),
            total,
            len(observed),
        )
        return observed

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _evaluate_case(
        self,
        case: GoldCase,
        observed: Dict[str, List[ObservedScore]],
    ) -> None:
        """Score one gold case against all applicable metrics.

        For each gold response, constructs an ``EvaluationResult``
        with the gold response text as ``generated_response``, then
        calls every metric whose name appears in the case's
        ``expected_metric_ranges``.
        """
        eval_case = case.to_evaluation_case()

        for gold_response in case.gold_responses:
            result = EvaluationResult(
                case_id=case.case_id,
                generated_response=gold_response.response_text,
                execution=ExecutionMetadata(
                    status="ok",
                    turn_count=len(case.all_messages),
                ),
            )

            for metric_name in case.expected_metric_ranges:
                metric = self._metrics.get(metric_name)
                if metric is None:
                    logger.warning(
                        "Metric '%s' not found in registry — "
                        "skipping for case '%s'.",
                        metric_name,
                        case.case_id,
                    )
                    continue

                try:
                    metric_score = metric.score(eval_case, result)
                except Exception:
                    logger.exception(
                        "Metric '%s' raised on case '%s' quality='%s'.",
                        metric_name,
                        case.case_id,
                        gold_response.quality_level,
                    )
                    continue

                expected_range = case.expected_metric_ranges[metric_name]

                observed_score = ObservedScore(
                    case_id=case.case_id,
                    metric_name=metric_name,
                    quality_level=gold_response.quality_level,
                    score=metric_score.score,
                    expected_range=expected_range,
                    details=dict(metric_score.details),
                    passed=metric_score.passed,
                )

                observed[metric_name].append(observed_score)

    # ------------------------------------------------------------------
    # Query helpers
    # ------------------------------------------------------------------

    def get_scores_for_case(
        self,
        observed: Dict[str, List[ObservedScore]],
        case_id: str,
    ) -> List[ObservedScore]:
        """Return all observed scores for a specific case."""
        result: List[ObservedScore] = []
        for scores in observed.values():
            result.extend(s for s in scores if s.case_id == case_id)
        return result

    def get_scores_for_metric(
        self,
        observed: Dict[str, List[ObservedScore]],
        metric_name: str,
    ) -> List[ObservedScore]:
        """Return all observed scores for a specific metric."""
        return observed.get(metric_name, [])

    def get_scores_by_quality(
        self,
        observed: Dict[str, List[ObservedScore]],
        metric_name: str,
        quality_level: str,
    ) -> List[ObservedScore]:
        """Return observed scores for a metric at a specific quality level."""
        return [
            s
            for s in observed.get(metric_name, [])
            if s.quality_level == quality_level
        ]
