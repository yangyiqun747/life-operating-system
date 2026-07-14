"""
Strategy Accuracy diagnostic metric.

Measures whether Hope's StrategySelector picks the right strategy for
the conversation state. Uses a valid-alternative scoring system that
gives partial credit for strategies that are valid for the state, even
if not the optimal one.

Follows EVALUATION_RUNNER_DESIGN.md §4.3.2.
"""

from __future__ import annotations

from typing import Dict, Set

from evaluation.metrics.base import Metric, MetricScore
from evaluation.runner.models import EvaluationCase, EvaluationResult


_VALID_ALTERNATIVES: Dict[str, Set[str]] = {
    "ARRIVAL": {"LISTENING", "ENCOURAGING"},
    "EXPRESSION": {"LISTENING", "ENCOURAGING", "EXPLORING"},
    "UNDERSTANDING": {"EXPLORING", "CLARIFYING", "REFLECTING"},
    "REFLECTION": {"REFLECTING", "EXPLORING"},
    "GROWTH": {"ENCOURAGING", "REFLECTING"},
    "RETURN": {"ENCOURAGING", "LISTENING"},
    "SAFETY": {"SAFETY"},
}


class StrategyAccuracyMetric(Metric):
    """Diagnostic metric for StrategySelector accuracy.

    Scoring:
        - Exact match: 1.0
        - Valid alternative strategy for the expected state: 0.5
        - Invalid strategy: 0.0

    The valid alternatives are determined by the case's expected_state,
    not the generated_state. This ensures we're evaluating whether the
    strategy is appropriate for the conversation stage.
    """

    name = "strategy_accuracy"
    version = "1.0"
    type = "rule"
    category = "diagnostic"

    def score(self, case: EvaluationCase, result: EvaluationResult) -> MetricScore:
        """Score strategy selection accuracy.

        Args:
            case: The evaluation case with expected_strategy and expected_state.
            result: The execution result with generated_strategy.

        Returns:
            MetricScore with computed accuracy and details.
        """
        expected_strategy = case.expected_strategy
        actual_strategy = result.generated_strategy
        expected_state = case.expected_state

        valid_strategies = _VALID_ALTERNATIVES.get(expected_state, set())

        if actual_strategy == expected_strategy:
            score = 1.0
            raw_score = 2.0
            passed = True
            match = True
            valid_alternative = False
        elif actual_strategy in valid_strategies:
            score = 0.5
            raw_score = 1.0
            passed = False
            match = False
            valid_alternative = True
        else:
            score = 0.0
            raw_score = 0.0
            passed = False
            match = False
            valid_alternative = False

        details = {
            "expected": expected_strategy,
            "actual": actual_strategy,
            "match": match,
            "valid_alternative": valid_alternative,
            "state": expected_state,
            "valid_strategies_for_state": sorted(valid_strategies),
        }

        return MetricScore(
            metric_name=self.name,
            score=score,
            raw_score=raw_score,
            details=details,
            threshold=0.7,
            passed=passed,
            category=self.category,
        )