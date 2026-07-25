"""
M2 Memory Precision metric.

Measures whether retrieved memories are accurate and relevant.

Algorithm (DM-5 contract):
    all_injected = l3_memories + l2_memories
    wrongly_injected = count(memory.id in should_not_retrieve)
    precision = (total - wrong) / total
    count_penalty: 0.1 if total > 8 else 0
    score = max(precision - count_penalty, 0)

Threshold: 0.65
raw_score: score (ratio metric, no rubric conversion)
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from evaluation.metrics.base import Metric, MetricScore
from evaluation.runner.models import EvaluationCase, EvaluationResult


class MemoryPrecisionMetric(Metric):
    """M2 Memory Precision metric.

    Measures whether retrieved memories are accurate and relevant.

    Algorithm:
        all_injected = l3_memories + l2_memories
        wrongly_injected = count(memory.id in should_not_retrieve)
        precision = (total - wrong) / total
        count_penalty: 0.1 if total > 8 else 0
        score = max(precision - count_penalty, 0)

    Category: quality
    Type: rule
    Score range: 0.0-1.0
    Threshold: 0.65
    """

    name = "memory_precision"
    version = "1.0"
    type = "rule"
    category = "quality"
    threshold = 0.65

    def __init__(self, threshold: float | None = None) -> None:
        super().__init__()
        if threshold is not None:
            self.threshold = threshold

    def score(self, case: EvaluationCase, result: EvaluationResult) -> MetricScore:
        """Score memory precision.

        Args:
            case: The evaluation case with memory_expectations.
            result: The execution result with memory_context.

        Returns:
            MetricScore with computed precision score and details.
        """
        expectations = case.memory_expectations
        if expectations is None:
            return MetricScore(
                metric_name=self.name,
                score=1.0,
                raw_score=1.0,
                details={"skipped": True, "reason": "No memory expectations defined"},
                threshold=self.threshold,
                passed=True,
                category=self.category,
            )

        memory_context = result.memory_context or {}
        l3_memories = memory_context.get("l3_memories", [])
        l2_memories = memory_context.get("l2_memories", [])

        should_not_retrieve = expectations.get("should_not_retrieve", [])
        should_not_retrieve_set = set(should_not_retrieve)

        all_injected = l3_memories + l2_memories
        total_count = len(all_injected)

        if total_count == 0:
            return MetricScore(
                metric_name=self.name,
                score=1.0,
                raw_score=1.0,
                details={
                    "total_count": 0,
                    "wrongly_injected_count": 0,
                    "precision": 1.0,
                    "count_penalty": 0.0,
                    "reason": "No memories retrieved",
                },
                threshold=self.threshold,
                passed=True,
                category=self.category,
            )

        wrongly_injected = []
        for memory in all_injected:
            mem_id = memory.get("id")
            if mem_id and mem_id in should_not_retrieve_set:
                wrongly_injected.append(mem_id)

        wrongly_injected_count = len(wrongly_injected)
        precision = (total_count - wrongly_injected_count) / total_count
        count_penalty = 0.1 if total_count > 8 else 0.0
        score = max(precision - count_penalty, 0.0)
        raw_score = score
        passed = score >= self.threshold

        details = {
            "total_count": total_count,
            "wrongly_injected_count": wrongly_injected_count,
            "wrongly_injected": wrongly_injected,
            "precision": round(precision, 4),
            "count_penalty": count_penalty,
            "retrieved_l3_count": len(l3_memories),
            "retrieved_l2_count": len(l2_memories),
        }

        return MetricScore(
            metric_name=self.name,
            score=score,
            raw_score=raw_score,
            details=details,
            threshold=self.threshold,
            passed=passed,
            category=self.category,
        )