"""
Importance Evaluator (§3.2, §4.2).

Computes importance scores for memory candidates based on:
  - Mention frequency (30%)
  - Emotional intensity (25%)
  - Association with existing memories (20%)
  - AI-assessed long-term value (15%)
  - User manual marking (10%)

Sprint 5.1: Simplified — uses AI confidence + heuristic signals.
Sprint 5.2+: Full weighted computation with user feedback loop.
"""

from __future__ import annotations

from engine.memory.models import ExtractionCandidate


# ── Emotional intensity keyword mapping ────────────────────────
# Higher weight = stronger emotion
_EMOTION_WEIGHT: dict[str, float] = {
    # Strong emotions
    "害怕": 0.9, "恐惧": 0.9, "崩溃": 0.9, "绝望": 0.9,
    "恨": 0.85, "愤怒": 0.85, "痛苦": 0.85, "伤害": 0.8,
    # Moderate emotions
    "担心": 0.7, "焦虑": 0.7, "压力": 0.7, "难过": 0.65,
    "失望": 0.65, "后悔": 0.65, "困惑": 0.6, "迷茫": 0.6,
    "委屈": 0.65, "不安": 0.7, "紧张": 0.65,
    # Mild emotions
    "担心": 0.55, "犹豫": 0.5, "不确定": 0.5, "矛盾": 0.55,
    # Positive emotions
    "开心": 0.5, "期待": 0.5, "感激": 0.55, "自豪": 0.6,
    "坚定": 0.6, "确定": 0.55,
}

# Importance default thresholds
_MIN_IMPORTANCE_L2 = 0.3  # Below this, don't even store as L2
_MIN_CONFIDENCE_L3 = 0.5  # Below this, don't propose as L3 candidate


class ImportanceEvaluator:
    """Stateless importance evaluator for memory candidates.

    Sprint 5.1: Uses AI-assessed confidence + text heuristics.
    """

    # ── Public API ──────────────────────────────────────────────

    def evaluate(
        self,
        candidate: ExtractionCandidate,
        source_text: str | None = None,
    ) -> float:
        """Compute a final importance score for a candidate.

        Args:
            candidate: The extraction candidate from MemoryExtractor.
            source_text: The original user text this was extracted from.

        Returns:
            Importance score 0.0–1.0.
        """
        text = source_text or candidate.source_text or candidate.content
        ai_importance = candidate.importance
        emotion_score = self._emotion_intensity(text)
        specificity_score = self._specificity(candidate.content)

        # Sprint 5.1 simplified formula:
        # 50% AI-assessed + 30% emotion + 20% specificity
        score = ai_importance * 0.5 + emotion_score * 0.3 + specificity_score * 0.2
        return round(min(max(score, 0.0), 1.0), 3)

    def should_store_l2(self, importance: float, confidence: float) -> bool:
        """Should this candidate be stored as L2 Temporary Memory?"""
        return importance >= _MIN_IMPORTANCE_L2

    def should_propose_l3(self, importance: float, confidence: float) -> bool:
        """Should this candidate be proposed as L3 Core Memory?"""
        return importance >= 0.5 and confidence >= _MIN_CONFIDENCE_L3

    # ── Signal helpers ──────────────────────────────────────────

    @staticmethod
    def _emotion_intensity(text: str) -> float:
        """Estimate emotional intensity from keyword presence."""
        if not text:
            return 0.3  # Neutral default
        scores = []
        for word, weight in _EMOTION_WEIGHT.items():
            if word in text:
                scores.append(weight)
        if not scores:
            return 0.3
        # Return the max emotion weight found
        return max(scores)

    @staticmethod
    def _specificity(content: str) -> float:
        """Score content specificity — longer, more detailed = higher.

        Generic/vague content scores low; concrete/specific scores high.
        """
        if not content:
            return 0.0
        length = len(content)
        if length < 10:
            return 0.1
        if length < 20:
            return 0.3
        if length < 40:
            return 0.5
        if length < 80:
            return 0.7
        return 0.9
