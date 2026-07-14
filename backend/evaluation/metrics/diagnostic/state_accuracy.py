"""
State Accuracy diagnostic metric.

Measures whether Hope's StateManager classifies the conversation stage
correctly. Uses an adjacency-based scoring system that gives partial
credit for nearby states (e.g., EXPRESSION instead of UNDERSTANDING).

Follows EVALUATION_RUNNER_DESIGN.md §4.3.1.
"""

from __future__ import annotations

from typing import Dict, Set

from evaluation.metrics.base import Metric, MetricScore
from evaluation.runner.models import EvaluationCase, EvaluationResult


_ADJACENT_STATES: Dict[str, Set[str]] = {
    "ARRIVAL": {"EXPRESSION"},
    "EXPRESSION": {"ARRIVAL", "UNDERSTANDING"},
    "UNDERSTANDING": {"EXPRESSION", "REFLECTION"},
    "REFLECTION": {"UNDERSTANDING", "GROWTH"},
    "GROWTH": {"REFLECTION", "RETURN"},
    "RETURN": {"GROWTH"},
    "SAFETY": set(),
}


class StateAccuracyMetric(Metric):
    """Diagnostic metric for StateManager classification accuracy.

    Scoring:
        - Exact match: 1.0
        - Adjacent state (one transition away): 0.5
        - Invalid or opposite state: 0.0

    SAFETY state has no adjacent states — it must match exactly.
    """

    name = "state_accuracy"
    version = "1.0"
    type = "rule"
    category = "diagnostic"

    def score(self, case: EvaluationCase, result: EvaluationResult) -> MetricScore:
        """Score state classification accuracy.

        Args:
            case: The evaluation case with expected_state.
            result: The execution result with generated_state.

        Returns:
            MetricScore with computed accuracy and details.
        """
        expected = case.expected_state
        actual = result.generated_state

        if actual == expected:
            score = 1.0
            raw_score = 2.0
            passed = True
            match = True
            distance = 0
        elif actual in _ADJACENT_STATES.get(expected, set()):
            score = 0.5
            raw_score = 1.0
            passed = False
            match = False
            distance = 1
        else:
            score = 0.0
            raw_score = 0.0
            passed = False
            match = False
            distance = 2

        details = {
            "expected": expected,
            "actual": actual,
            "match": match,
            "distance": distance,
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