"""
Response Warmth metric.

Measures whether Hope's response feels caring, present, and warm
rather than cold, clinical, or robotic. Evaluates:
    - Supportive language patterns
    - Conversational presence markers
    - Cold/advisory patterns (therapist language, premature solutions)
    - User word reflection

Follows EVALUATION_RUNNER_DESIGN.md §4.4.1.
"""

from __future__ import annotations

import re
from typing import Dict, List, Set

from evaluation.metrics.base import Metric, MetricScore
from evaluation.runner.models import EvaluationCase, EvaluationResult


_COLD_PATTERNS = [
    "i understand how you feel",
    "it sounds like you're experiencing",
    "what i'm hearing is",
    "that must be very difficult for you",
    "i hear you saying",
    "let's explore that",
    "how does that make you feel",
    "have you considered",
    "it's important to",
    "you should try",
    "additionally",
    "furthermore",
    "in conclusion",
    "based on what you've shared",
    "look on the bright side",
    "everything happens for a reason",
    "at least",
    "it could be worse",
    "don't worry",
    "calm down",
    "just relax",
    "you'll be fine",
    "you need to",
    "you must",
    "you should",
    "one thing you could do",
    "here's what i'd recommend",
]

_WARM_PATTERNS = [
    "that sounds",
    "i can see why",
    "it makes sense that",
    "i wonder if",
    "maybe",
    "perhaps",
    "it seems like",
    "right now",
    "in this moment",
    "here with you",
    "of course you",
    "no wonder",
    "anyone would",
    "i'm here",
    "with you",
    "i get it",
    "that must have",
    "i can imagine",
    "it's okay",
    "you don't have to",
    "take your time",
    "whatever feels right",
]


class WarmthMetric(Metric):
    """Quality metric for response warmth.

    Evaluates:
        - Cold signals (therapist language, robotic transitions, premature solutions)
        - Warm signals (direct acknowledgment, gentle language, presence markers)
        - User word reflection (using the user's own words in the response)

    Scoring:
        - Base score: 0.6 (neutral)
        - Cold penalty: up to 0.5
        - Warm bonus: up to 0.3
        - Reflection bonus: up to 0.3 (capped)
    """

    name = "warmth"
    version = "1.0"
    type = "rule"
    category = "quality"

    def score(self, case: EvaluationCase, result: EvaluationResult) -> MetricScore:
        """Score response warmth.

        Args:
            case: The evaluation case with user messages.
            result: The execution result with generated_response.

        Returns:
            MetricScore with computed warmth score and details.
        """
        text = result.generated_response
        lower_text = text.lower()

        user_messages = case.all_messages
        last_user_msg = user_messages[-1] if user_messages else ""

        cold_matches = self._find_unique_patterns(lower_text, _COLD_PATTERNS)
        warm_matches = self._find_unique_patterns(lower_text, _WARM_PATTERNS)

        cold_count = len(cold_matches)
        warm_count = len(warm_matches)

        reflected_phrases = self._find_reflected_phrases(lower_text, last_user_msg.lower())
        reflection_count = len(reflected_phrases)

        base_score = 0.6
        cold_penalty = min(cold_count * 0.15, 0.5)
        warm_bonus = min(warm_count * 0.1, 0.3)
        reflection_bonus = min(reflection_count * 0.05, 0.3)

        score = max(0.0, min(1.0, base_score - cold_penalty + warm_bonus + reflection_bonus))
        raw_score = score * 5.0

        passed = score >= 0.5

        details = {
            "cold_matches": cold_matches,
            "warm_matches": warm_matches,
            "reflected_phrases": reflected_phrases,
            "base_score": base_score,
            "cold_penalty": round(cold_penalty, 2),
            "warm_bonus": round(warm_bonus, 2),
            "reflection_bonus": round(reflection_bonus, 2),
        }

        return MetricScore(
            metric_name=self.name,
            score=score,
            raw_score=raw_score,
            details=details,
            threshold=0.5,
            passed=passed,
            category=self.category,
        )

    def _find_unique_patterns(self, text: str, patterns: List[str]) -> List[str]:
        """Find unique patterns in text, avoiding substring overlaps.

        Longer patterns take precedence over shorter ones.
        """
        found = []
        remaining_text = text

        sorted_patterns = sorted(patterns, key=len, reverse=True)

        for pattern in sorted_patterns:
            if pattern in remaining_text:
                found.append(pattern)
                remaining_text = remaining_text.replace(pattern, " ")

        return found

    def _find_reflected_phrases(self, response: str, user_msg: str) -> List[str]:
        """Find 2-3 word phrases from user message that appear in response."""
        if not user_msg or not response:
            return []

        user_tokens = re.findall(r"\b[a-z]{2,}\b", user_msg)
        user_phrases = set()

        for i in range(len(user_tokens) - 1):
            user_phrases.add(" ".join(user_tokens[i:i+2]))
        for i in range(len(user_tokens) - 2):
            user_phrases.add(" ".join(user_tokens[i:i+3]))

        reflected = []
        for phrase in user_phrases:
            if phrase in response and len(phrase.split()) >= 2:
                reflected.append(phrase)

        return reflected[:5]