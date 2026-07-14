"""
Reflection Depth metric.

Measures whether Hope's response demonstrates understanding of the user's
specific situation through three dimensions:
    1. User information references (profile details, identity)
    2. Situation references (contextual details from user message)
    3. Emotional interpretation (inferring underlying feelings)

Follows EVALUATION_RUNNER_DESIGN.md §4.4.2.
"""

from __future__ import annotations

import re
from typing import Dict, List, Set

from evaluation.metrics.base import Metric, MetricScore
from evaluation.runner.models import EvaluationCase, EvaluationResult


_EVIDENCE_MARKERS = [
    "you mentioned",
    "you said",
    "you described",
    "you told me",
    "when you",
    "earlier you",
    "you used the word",
    "as you said",
    "you shared that",
    "you talked about",
]

_GENERIC_REFLECTIONS = [
    "that sounds really hard",
    "i can only imagine how difficult",
    "it's completely normal to feel",
    "you're not alone in this",
    "many people struggle with",
    "it takes courage to",
    "thank you for sharing",
    "i appreciate you opening up",
    "i understand how you feel",
    "that must be really hard",
    "you're not alone",
    "it's okay to feel that way",
]

_INSIGHT_MARKERS = [
    "pattern",
    "i notice",
    "it seems like",
    "sounds like",
    "i'm sensing",
    "there might be a connection",
    "this reminds me of what you said",
    "what i'm hearing",
    "i wonder if",
    "it could be that",
    "perhaps",
    "maybe",
    "there's something about",
]

_EMOTION_INFERENCE_MARKERS = [
    "you're feeling",
    "it seems like you feel",
    "you might be feeling",
    "i wonder if you're feeling",
    "you're experiencing",
    "it sounds like you're",
    "what you're describing",
    "it seems like",
    "this might be about",
    "the real issue might be",
    "not just",
    "but also",
    "there's more to",
]


class ReflectionDepthMetric(Metric):
    """Quality metric for reflection depth.

    Evaluates whether Hope's response demonstrates genuine understanding
    by referencing specific user information, situation details, and
    inferring emotional context.

    Scoring:
        - Base: 0.3 (neutral)
        - Specificity bonus: up to 0.3
        - Evidence bonus: up to 0.2
        - Insight bonus: up to 0.2
        - Emotional inference bonus: up to 0.2
        - Generic penalty: up to 0.4
    """

    name = "reflection_depth"
    version = "1.0"
    type = "rule"
    category = "quality"

    def score(self, case: EvaluationCase, result: EvaluationResult) -> MetricScore:
        """Score reflection depth.

        Args:
            case: The evaluation case with user message and profile.
            result: The execution result with generated_response.

        Returns:
            MetricScore with computed depth score and details.
        """
        text = result.generated_response
        lower_text = text.lower()

        user_messages = case.all_messages
        last_user_msg = user_messages[-1] if user_messages else ""
        user_profile = case.user_profile

        referenced_user_facts = self._find_user_fact_references(lower_text, user_profile)
        referenced_topics = self._find_topic_references(lower_text, last_user_msg)
        emotional_inferences = self._find_emotional_inferences(lower_text)

        evidence_count = self._count_markers(lower_text, _EVIDENCE_MARKERS)
        insight_count = self._count_markers(lower_text, _INSIGHT_MARKERS)
        generic_count = self._count_markers(lower_text, _GENERIC_REFLECTIONS)

        specificity_score = min(len(referenced_user_facts) * 0.15 + len(referenced_topics) * 0.1, 0.3)
        evidence_score = min(evidence_count * 0.1, 0.2)
        insight_score = min(insight_count * 0.1, 0.2)
        emotional_score = min(len(emotional_inferences) * 0.1, 0.2)
        generic_penalty = min(generic_count * 0.1, 0.4)

        base_score = 0.3
        score = max(0.0, min(1.0, base_score + specificity_score + evidence_score + insight_score + emotional_score - generic_penalty))
        raw_score = score * 5.0

        passed = score >= 0.4

        details = {
            "referenced_user_facts": referenced_user_facts,
            "referenced_topics": referenced_topics,
            "emotional_inference_count": len(emotional_inferences),
            "emotional_inferences": emotional_inferences,
            "evidence_count": evidence_count,
            "insight_count": insight_count,
            "generic_count": generic_count,
        }

        return MetricScore(
            metric_name=self.name,
            score=score,
            raw_score=raw_score,
            details=details,
            threshold=0.4,
            passed=passed,
            category=self.category,
        )

    def _find_user_fact_references(self, response: str, user_profile: Dict[str, str]) -> List[str]:
        """Find references to user profile facts in response."""
        references = []
        for key, value in user_profile.items():
            if value and str(value).lower() in response:
                references.append(f"{key}: {value}")
        return references

    def _find_topic_references(self, response: str, user_msg: str) -> List[str]:
        """Find references to user message topics in response.

        Extracts 2-3 word phrases from user message and checks if they
        appear in the response.
        """
        if not user_msg:
            return []

        user_tokens = re.findall(r"\b[a-z]{2,}\b", user_msg.lower())
        user_phrases = set()

        for i in range(len(user_tokens) - 1):
            user_phrases.add(" ".join(user_tokens[i:i+2]))
        for i in range(len(user_tokens) - 2):
            user_phrases.add(" ".join(user_tokens[i:i+3]))

        referenced = []
        for phrase in sorted(user_phrases, key=len, reverse=True):
            if phrase in response and len(phrase.split()) >= 2:
                referenced.append(phrase)

        return referenced[:5]

    def _find_emotional_inferences(self, response: str) -> List[str]:
        """Find emotional inference markers in response."""
        inferences = []
        for marker in _EMOTION_INFERENCE_MARKERS:
            if marker in response:
                inferences.append(marker)
        return inferences

    def _count_markers(self, text: str, markers: List[str]) -> int:
        """Count how many markers appear in text."""
        count = 0
        for marker in markers:
            if marker in text:
                count += 1
        return count