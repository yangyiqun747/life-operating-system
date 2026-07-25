"""
M4 Memory Continuity metric — Sprint 5.1 decisive metric.

Measures cross-session continuity and long-term understanding.

Algorithm (DM-5 contract):
    precompute(results):
        Group results by session_id from session_metadata
        Store session_count, total_turns, multi_session

    score(case, result):
        CONTINUITY SIGNALS: acknowledges change, growth, long-term understanding
        INSTABILITY SIGNALS: contradiction, forced consistency
        base: 2.5 (multi-session) or 2.0 (single-session)
        bonus: 1.5 (≥4), 1.0 (≥2), 0.5 (≥1), 0 otherwise
        penalty: min(instability_count × 0.5, 1.5)
        rubric_score = clamp(base + bonus - penalty, 0.0, 4.0)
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


class MemoryContinuityMetric(Metric):
    """M4 Memory Continuity metric — Sprint 5.1 decisive metric.

    Measures cross-session continuity and long-term understanding.

    Algorithm:
        precompute(results): Group by session_id, store session stats
        score(case, result): Signal-based scoring with continuity/instability signals

    Category: quality
    Type: rule
    Score range: 0.0-1.0 (normalized from 0.0-4.0 rubric)
    Threshold: 0.625 (2.5/4.0)
    """

    name = "memory_continuity"
    version = "1.0"
    type = "rule"
    category = "quality"
    threshold = 0.625

    _continuity_signals = [
        "和之前相比", "对比之前", "变化", "从...到",
        "以前...现在", "当时...现在",
        "你一直", "你反复提到", "这和你之前说的",
        "你在成长", "你在变化", "这代表进步",
        "这段时间", "从我们开始聊", "一路走来",
        "还记得", "上次你", "那之后",
        "已经...了", "越来越"
    ]

    _instability_signals = [
        "你还是", "你仍然是", "你一直就是",
        "作为...的人",
        "你应该继续",
    ]

    def __init__(self, threshold: float | None = None) -> None:
        super().__init__()
        if threshold is not None:
            self.threshold = threshold
        self._session_count = 0
        self._total_turns = 0
        self._multi_session = False

    def precompute(self, results: List[EvaluationResult]) -> None:
        """Precompute session grouping from all results.

        Groups results by session_id from session_metadata and stores
        session statistics for use during scoring.

        Args:
            results: All evaluation results from the pipeline run.
        """
        sessions: dict[str, List[EvaluationResult]] = {}
        for result in results:
            if result.session_metadata:
                sid = result.session_metadata.get("session_id")
                if sid:
                    sessions.setdefault(sid, []).append(result)

        self._session_count = len(sessions)
        self._total_turns = len(results)
        self._multi_session = self._session_count > 1

    def score(self, case: EvaluationCase, result: EvaluationResult) -> MetricScore:
        """Score memory continuity based on response text signals and session context.

        Args:
            case: The evaluation case (not used, scoring is signal-based).
            result: The execution result with generated_response.

        Returns:
            MetricScore with computed continuity score and details.
        """
        text = result.generated_response.lower() if result.generated_response else ""

        continuity_signals_found: List[str] = []
        instability_signals_found: List[str] = []

        for signal in self._continuity_signals:
            if signal in text:
                continuity_signals_found.append(signal)

        for signal in self._instability_signals:
            if signal in text:
                instability_signals_found.append(signal)

        continuity_count = len(continuity_signals_found)
        instability_count = len(instability_signals_found)

        if self._multi_session:
            base = 2.5
        else:
            base = 2.0

        if continuity_count >= 4:
            continuity_bonus = 1.5
        elif continuity_count >= 2:
            continuity_bonus = 1.0
        elif continuity_count >= 1:
            continuity_bonus = 0.5
        else:
            continuity_bonus = 0.0

        instability_penalty = min(instability_count * 0.5, 1.5)

        rubric_score = max(min(base + continuity_bonus - instability_penalty, 4.0), 0.0)

        score = rubric_score / 4.0
        raw_score = rubric_score
        passed = score >= self.threshold

        details = {
            "session_count": self._session_count,
            "total_turns": self._total_turns,
            "multi_session": self._multi_session,
            "continuity_signals_found": continuity_signals_found,
            "instability_signals_found": instability_signals_found,
            "continuity_count": continuity_count,
            "instability_count": instability_count,
            "base_rubric_score": base,
            "continuity_bonus": continuity_bonus,
            "instability_penalty": instability_penalty,
            "rubric_score": rubric_score,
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