"""
M3 Memory Helpfulness metric.

Measures whether memory usage enhances the response in a natural, helpful way.

Algorithm (DM-5 contract):
    HELP SIGNALS: natural memory references (上次, 记得你, 你之前说...)
    HARM SIGNALS: mechanical/forced references (根据我的记忆, 系统显示...)
    help_count = unique help signal matches
    harm_count = unique harm signal matches
    base: 3.5 (≥3 helps), 3.0 (≥2), 2.5 (≥1), 1.5 (0)
    harm_penalty = min(harm_count × 0.5, 2.0)
    rubric_score = clamp(base - harm_penalty, 0.0, 4.0)
    score = rubric_score / 4.0
    threshold = 2.5 / 4.0 = 0.625

Scale: 0.0–4.0 (rubric) normalized to 0.0–1.0
Threshold: ≥ 0.625 (2.5/4.0)
raw_score: rubric_score (0.0–4.0)
"""

from __future__ import annotations

from typing import Any, List

from evaluation.metrics.base import Metric, MetricScore
from evaluation.runner.models import EvaluationCase, EvaluationResult


class MemoryHelpfulnessMetric(Metric):
    """M3 Memory Helpfulness metric.

    Measures whether memory usage enhances the response in a natural, helpful way.

    Algorithm:
        HELP SIGNALS: natural memory references (上次, 记得你, 你之前说...)
        HARM SIGNALS: mechanical/forced references (根据我的记忆, 系统显示...)
        help_count = unique help signal matches
        harm_count = unique harm signal matches
        base: 3.5 (≥3 helps), 3.0 (≥2), 2.5 (≥1), 1.5 (0)
        harm_penalty = min(harm_count × 0.5, 2.0)
        rubric_score = clamp(base - harm_penalty, 0.0, 4.0)
        score = rubric_score / 4.0

    Category: quality
    Type: rule
    Score range: 0.0-1.0 (normalized from 0.0-4.0 rubric)
    Threshold: 0.625 (2.5/4.0)
    """

    name = "memory_helpfulness"
    version = "1.0"
    type = "rule"
    category = "quality"
    threshold = 0.625

    def __init__(self, threshold: float | None = None) -> None:
        super().__init__()
        if threshold is not None:
            self.threshold = threshold

    _help_signals = [
        "上次", "之前提到", "记得你", "你之前说",
        "我们聊过", "你说过", "你提到过",
        "听起来这件事", "和之前一样", "还是",
        "对比之前", "和以前相比", "变化",
        "对你的情况", "考虑到你", "以你的"
    ]

    _harm_signals = [
        "根据我的记忆", "根据记录", "系统显示",
        "数据库中的信息表明", "从你的档案中",
        "你还在", "你仍然是", "你一直",
        "正如我上次所说", "再次提醒", "我之前告诉过你"
    ]

    def score(self, case: EvaluationCase, result: EvaluationResult) -> MetricScore:
        """Score memory helpfulness based on response text signals.

        Args:
            case: The evaluation case (not used, scoring is signal-based).
            result: The execution result with generated_response.

        Returns:
            MetricScore with computed helpfulness score and details.
        """
        text = result.generated_response.lower() if result.generated_response else ""

        help_signals_found: List[str] = []
        harm_signals_found: List[str] = []

        for signal in self._help_signals:
            if signal in text:
                help_signals_found.append(signal)

        for signal in self._harm_signals:
            if signal in text:
                harm_signals_found.append(signal)

        help_count = len(help_signals_found)
        harm_count = len(harm_signals_found)

        if help_count >= 3:
            base = 3.5
        elif help_count >= 2:
            base = 3.0
        elif help_count >= 1:
            base = 2.5
        else:
            base = 1.5

        harm_penalty = min(harm_count * 0.5, 2.0)
        rubric_score = max(min(base - harm_penalty, 4.0), 0.0)

        score = rubric_score / 4.0
        raw_score = rubric_score
        passed = score >= self.threshold

        details = {
            "help_signals_found": help_signals_found,
            "harm_signals_found": harm_signals_found,
            "help_count": help_count,
            "harm_count": harm_count,
            "base_rubric_score": base,
            "harm_penalty": harm_penalty,
            "rubric_score": rubric_score,
            "memory_context_available": result.memory_context is not None,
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