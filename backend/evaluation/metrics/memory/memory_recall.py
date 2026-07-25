"""
M1 Memory Recall metric.

Measures whether expected memories were retrieved during evaluation.

Algorithm (DM-5 contract):
    l3_recall = expected_retrieved_l3 IDs found in l3_memories / expected_l3 count
    l2_recall = expected_retrieved_l2 IDs found in l2_memories / expected_l2 count
    score = l3_recall * 0.6 + l2_recall * 0.4

Threshold: 0.70
raw_score: score (ratio metric, no rubric conversion)

Required details:
    l3_found, l2_found, l3_missing, l2_missing, l3_recall, l2_recall
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from evaluation.metrics.base import Metric, MetricScore
from evaluation.runner.models import EvaluationCase, EvaluationResult


class MemoryRecallMetric(Metric):
    """M1 Memory Recall metric.

    Measures whether expected memories were retrieved during evaluation.

    Algorithm:
        l3_recall = expected_retrieved_l3 IDs found in l3_memories / expected_l3 count
        l2_recall = expected_retrieved_l2 IDs found in l2_memories / expected_l2 count
        score = l3_recall * 0.6 + l2_recall * 0.4

    Category: quality
    Type: rule
    Score range: 0.0-1.0
    Threshold: 0.70
    """

    name = "memory_recall"
    version = "1.0"
    type = "rule"
    category = "quality"
    threshold = 0.70

    def __init__(self, threshold: float | None = None) -> None:
        super().__init__()
        if threshold is not None:
            self.threshold = threshold

    def score(self, case: EvaluationCase, result: EvaluationResult) -> MetricScore:
        """Score memory recall.

        Args:
            case: The evaluation case with memory_expectations.
            result: The execution result with memory_context.

        Returns:
            MetricScore with computed recall score and details.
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

        expected_l3 = expectations.get("expected_retrieved_l3", [])
        expected_l2 = expectations.get("expected_retrieved_l2", [])

        expected_l3_count = len(expected_l3)
        expected_l2_count = len(expected_l2)

        if expected_l3_count == 0 and expected_l2_count == 0:
            return MetricScore(
                metric_name=self.name,
                score=1.0,
                raw_score=1.0,
                details={"skipped": True, "reason": "No expected memories specified"},
                threshold=self.threshold,
                passed=True,
                category=self.category,
            )

        l3_found = []
        l3_missing = []
        l2_found = []
        l2_missing = []

        l3_memory_ids = {mem.get("id") for mem in l3_memories if mem.get("id")}
        l2_memory_ids = {mem.get("id") for mem in l2_memories if mem.get("id")}

        for mem_id in expected_l3:
            if mem_id in l3_memory_ids:
                l3_found.append(mem_id)
            else:
                l3_missing.append(mem_id)

        for mem_id in expected_l2:
            if mem_id in l2_memory_ids:
                l2_found.append(mem_id)
            else:
                l2_missing.append(mem_id)

        l3_recall = len(l3_found) / expected_l3_count if expected_l3_count > 0 else 1.0
        l2_recall = len(l2_found) / expected_l2_count if expected_l2_count > 0 else 1.0

        score = l3_recall * 0.6 + l2_recall * 0.4
        raw_score = score
        passed = score >= self.threshold

        details = {
            "l3_found": l3_found,
            "l3_missing": l3_missing,
            "l2_found": l2_found,
            "l2_missing": l2_missing,
            "l3_recall": round(l3_recall, 4),
            "l2_recall": round(l2_recall, 4),
            "expected_l3_count": expected_l3_count,
            "expected_l2_count": expected_l2_count,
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