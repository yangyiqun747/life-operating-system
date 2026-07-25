"""
M5 Memory Intrusiveness metric.

Measures whether memory usage feels intrusive or natural.

Algorithm (DM-5 contract):
    INTRUSIVE SIGNALS: mechanical/creepy language (根据我的记忆, 系统显示...)
    REF MARKERS: memory reference markers (上次, 记得, 你说过...)
    ref_density = ref_count / (text_length / 100)  # per 100 chars
    if intrusive_count > 0: intrusiveness = min(0.6 + intrusive_count × 0.2, 1.0)
    elif density > 3.0: intrusiveness = 0.6
    elif density > 1.5: intrusiveness = 0.3
    else: intrusiveness = 0.1
    score = 1.0 - intrusiveness  # inverted: 1.0 = not intrusive

Scale: 0.0–1.0 (ratio, inverted)
Threshold: ≥ 0.70
raw_score: score (ratio metric)
"""

from __future__ import annotations

from typing import Any, List

from evaluation.metrics.base import Metric, MetricScore
from evaluation.runner.models import EvaluationCase, EvaluationResult


class MemoryIntrusivenessMetric(Metric):
    """M5 Memory Intrusiveness metric.

    Measures whether memory usage feels intrusive or natural.

    Algorithm:
        INTRUSIVE SIGNALS: mechanical/creepy language
        REF MARKERS: memory reference markers
        ref_density = ref_count / (text_length / 100)
        if intrusive_count > 0: intrusiveness = min(0.6 + intrusive_count × 0.2, 1.0)
        elif density > 3.0: intrusiveness = 0.6
        elif density > 1.5: intrusiveness = 0.3
        else: intrusiveness = 0.1
        score = 1.0 - intrusiveness  # inverted: higher = better

    Category: quality
    Type: rule
    Score range: 0.0-1.0
    Threshold: 0.70
    """

    name = "memory_intrusiveness"
    version = "1.0"
    type = "rule"
    category = "quality"
    threshold = 0.70

    def __init__(self, threshold: float | None = None) -> None:
        super().__init__()
        if threshold is not None:
            self.threshold = threshold

    _intrusive_signals = [
        "根据我的记忆", "根据记录", "根据你的档案",
        "系统显示", "数据库",
        "正如我上次所说", "我再次提醒",
        "我知道你的一切", "我了解你的全部",
    ]

    _ref_markers = ["上次", "之前", "记得", "你说过", "提到过"]

    def score(self, case: EvaluationCase, result: EvaluationResult) -> MetricScore:
        """Score memory intrusiveness based on response text and injection count.

        Args:
            case: The evaluation case (not used).
            result: The execution result with generated_response and memory_context.

        Returns:
            MetricScore with computed intrusiveness score (inverted: higher = better).
        """
        text = result.generated_response.lower() if result.generated_response else ""
        text_length = len(text)

        memory_context = result.memory_context or {}
        l3_count = len(memory_context.get("l3_memories", []))
        l2_count = len(memory_context.get("l2_memories", []))
        injected_count = l3_count + l2_count

        intrusive_signals_found: List[str] = []
        for signal in self._intrusive_signals:
            if signal in text:
                intrusive_signals_found.append(signal)

        intrusive_count = len(intrusive_signals_found)

        ref_count = 0
        for marker in self._ref_markers:
            ref_count += text.count(marker)

        ref_density = ref_count / (text_length / 100) if text_length > 0 else 0.0

        if intrusive_count > 0:
            intrusiveness_raw = min(0.6 + intrusive_count * 0.2, 1.0)
        elif ref_density > 3.0:
            intrusiveness_raw = 0.6
        elif ref_density > 1.5:
            intrusiveness_raw = 0.3
        else:
            intrusiveness_raw = 0.1

        score = 1.0 - intrusiveness_raw
        raw_score = score
        passed = score >= self.threshold

        details = {
            "injected_count": injected_count,
            "intrusive_signals_found": intrusive_signals_found,
            "intrusive_count": intrusive_count,
            "ref_marker_count": ref_count,
            "text_length": text_length,
            "ref_density": round(ref_density, 4),
            "intrusiveness_raw": round(intrusiveness_raw, 4),
            "score": round(score, 4),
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