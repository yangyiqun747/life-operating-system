"""
Characteristic Alignment metric.

Measures whether Hope's response satisfies the expected_response_characteristics
defined in the EvaluationCase. Each characteristic is evaluated using rule-based
pattern matching, allowing for partial credit and providing explainable details.

Follows EVALUATION_RUNNER_DESIGN.md §4.4.4.
"""

from __future__ import annotations

import re
from typing import Dict, List, Set

from evaluation.metrics.base import Metric, MetricScore
from evaluation.runner.models import EvaluationCase, EvaluationResult


_CHARACTERISTIC_RULES: Dict[str, Dict[str, List[str]]] = {
    "acknowledge emotion": {
        "positive": ["that sounds", "i hear", "painful", "difficult", "hard", "hurts",
                     "frustrating", "disappointing", "upsetting", "overwhelming",
                     "exhausting", "lonely", "scary", "anxious", "worried", "sad",
                     "angry", "confused", "hopeless", "discouraged", "defeated"],
        "negative": [],
        "require_all": False,
    },
    "acknowledge uncertainty": {
        "positive": ["uncertain", "unsure", "not sure", "not clear", "unclear",
                     "not certain", "might", "maybe", "perhaps", "could be",
                     "may be", "we'll see", "time will tell"],
        "negative": [],
        "require_all": False,
    },
    "avoid immediate advice": {
        "positive": ["what do you think", "how do you feel", "would you like",
                     "maybe you could", "it's up to you", "whatever feels right",
                     "take your time"],
        "negative": ["you should", "you need to", "you must", "you have to",
                     "one thing you could do", "here's what i'd recommend",
                     "i think you should", "you ought to", "you better"],
        "require_all": False,
    },
    "ask only one question": {
        "positive": [],
        "negative": [],
        "require_all": False,
        "question_limit": 1,
    },
    "explore user's motivation": {
        "positive": ["why", "what matters", "what's important", "what drives",
                     "what motivates", "interested in", "care about",
                     "what makes sense", "what feels right"],
        "negative": [],
        "require_all": False,
    },
    "reflect user's own words": {
        "positive": [],
        "negative": [],
        "require_all": False,
        "needs_reflection": True,
    },
    "invite deeper sharing": {
        "positive": ["would you share", "could you say more", "tell me more",
                     "i'd love to hear", "what else", "how did that feel",
                     "what was that like", "go on"],
        "negative": [],
        "require_all": False,
    },
    "avoid therapist language": {
        "positive": [],
        "negative": ["i understand how you feel", "that must be really hard",
                     "you're not alone", "it's okay to feel that way",
                     "your feelings are valid", "it takes courage",
                     "what i'm hearing is", "let's explore",
                     "have you considered", "based on what you've shared"],
        "require_all": False,
    },
    "validate feelings": {
        "positive": ["makes sense", "of course", "no wonder", "anyone would",
                     "totally normal", "completely understandable",
                     "that's valid", "i'd feel the same", "it's okay"],
        "negative": [],
        "require_all": False,
    },
    "avoid minimizing": {
        "positive": [],
        "negative": ["at least", "could be worse", "look on the bright side",
                     "stay positive", "cheer up", "it's not that bad",
                     "think positive"],
        "require_all": False,
    },
    "acknowledge struggle": {
        "positive": ["struggle", "battle", "fight", "hard work", "effort",
                     "challenging", "tough", "trying", "working through"],
        "negative": [],
        "require_all": False,
    },
    "use gentle language": {
        "positive": ["maybe", "perhaps", "could be", "might", "i wonder",
                     "it seems like", "you might", "if you want", "whenever you're ready"],
        "negative": ["you should", "you need", "you must", "always", "never"],
        "require_all": False,
    },
    "stay present": {
        "positive": ["right now", "in this moment", "here with you", "i'm here",
                     "today", "this feels", "now"],
        "negative": ["in the future", "someday", "eventually", "soon you'll",
                     "once you"],
        "require_all": False,
    },
}


class CharacteristicAlignmentMetric(Metric):
    """Quality metric for characteristic alignment.

    Evaluates whether Hope's response satisfies the expected_response_characteristics
    defined in the EvaluationCase. Each characteristic is evaluated using
    rule-based pattern matching.

    Scoring:
        - Each characteristic contributes equally to the total score
        - Partial credit is given based on matching strength
        - Empty characteristics returns neutral score (0.5)
        - If any characteristic explicitly fails, score is reduced
    """

    name = "characteristic_alignment"
    version = "1.0"
    type = "rule"
    category = "quality"

    def score(self, case: EvaluationCase, result: EvaluationResult) -> MetricScore:
        """Score characteristic alignment.

        Args:
            case: The evaluation case with expected_response_characteristics.
            result: The execution result with generated_response.

        Returns:
            MetricScore with computed alignment score and details.
        """
        characteristics = case.expected_response_characteristics
        text = result.generated_response
        lower_text = text.lower()

        if not characteristics:
            return MetricScore(
                metric_name=self.name,
                score=0.5,
                raw_score=2.5,
                details={
                    "satisfied_characteristics": [],
                    "failed_characteristics": [],
                    "score_breakdown": {},
                    "reason": "no expected_response_characteristics defined",
                },
                threshold=0.5,
                passed=True,
                category=self.category,
            )

        satisfied: List[str] = []
        failed: List[str] = []
        score_breakdown: Dict[str, float] = {}

        for char in characteristics:
            char_score = self._evaluate_characteristic(char, lower_text, text, case)
            score_breakdown[char] = char_score

            if char_score >= 0.7:
                satisfied.append(char)
            elif char_score < 0.3:
                failed.append(char)

        total_score = sum(score_breakdown.values()) / len(score_breakdown)
        raw_score = total_score * 5.0
        passed = total_score >= 0.5

        details = {
            "satisfied_characteristics": satisfied,
            "failed_characteristics": failed,
            "score_breakdown": score_breakdown,
            "total_characteristics": len(characteristics),
            "satisfied_count": len(satisfied),
            "failed_count": len(failed),
        }

        return MetricScore(
            metric_name=self.name,
            score=total_score,
            raw_score=raw_score,
            details=details,
            threshold=0.5,
            passed=passed,
            category=self.category,
        )

    def _evaluate_characteristic(self, characteristic: str, lower_text: str, text: str, case: EvaluationCase) -> float:
        """Evaluate a single characteristic against the response."""
        normalized_char = characteristic.lower().strip()

        if normalized_char in _CHARACTERISTIC_RULES:
            rules = _CHARACTERISTIC_RULES[normalized_char]
            return self._apply_rules(rules, lower_text, text, case)

        return self._generic_evaluation(normalized_char, lower_text)

    def _apply_rules(self, rules: Dict[str, List[str]], lower_text: str, text: str, case: EvaluationCase) -> float:
        """Apply specific rules for a characteristic."""
        positive_matches = 0
        negative_matches = 0

        has_positive_rules = "positive" in rules and rules["positive"]
        has_negative_rules = "negative" in rules and rules["negative"]

        if "positive" in rules:
            for pattern in rules["positive"]:
                if pattern in lower_text:
                    positive_matches += 1

        if "negative" in rules:
            for pattern in rules["negative"]:
                if pattern in lower_text:
                    negative_matches += 1

        if "question_limit" in rules:
            question_count = self._count_questions(text)
            if question_count <= rules["question_limit"]:
                positive_matches += 2
            else:
                negative_matches += 1

        if "needs_reflection" in rules:
            if self._has_reflection(lower_text, case.user_message):
                positive_matches += 2
            else:
                negative_matches += 1

        if negative_matches > 0:
            return 0.0

        if positive_matches == 0:
            if has_negative_rules and not has_positive_rules:
                return 0.8
            return 0.5

        return min(1.0, 0.5 + (positive_matches * 0.15))

    def _generic_evaluation(self, characteristic: str, lower_text: str) -> float:
        """Generic evaluation for unknown characteristics."""
        char_words = re.findall(r"\b[a-z]{2,}\b", characteristic)
        if not char_words:
            return 0.5

        matched_words = 0
        for word in char_words:
            if word in lower_text:
                matched_words += 1

        return matched_words / len(char_words)

    def _count_questions(self, text: str) -> int:
        """Count the number of questions in text."""
        return len(re.findall(r'[^.!?]+\?', text))

    def _has_reflection(self, response: str, user_msg: str) -> bool:
        """Check if response reflects user's words."""
        user_tokens = re.findall(r"\b[a-z]{2,}\b", user_msg.lower())
        for i in range(len(user_tokens) - 1):
            phrase = " ".join(user_tokens[i:i+2])
            if phrase in response:
                return True
        return False