"""
Generic Response Detection metric.

Measures whether Hope's response is generic/templated vs. specific
to the user's message. Generic responses could apply to any user,
while specific responses reference the user's unique content.

Follows EVALUATION_RUNNER_DESIGN.md §4.4.5.
"""

from __future__ import annotations

import math
import re
from typing import Dict, List, Set

from evaluation.metrics.base import Metric, MetricScore
from evaluation.runner.models import EvaluationCase, EvaluationResult


_GENERIC_PHRASES = [
    "i understand how you feel",
    "that must be really hard",
    "it's okay to feel that way",
    "you're not alone",
    "thank you for sharing that with me",
    "i appreciate you opening up",
    "it sounds like you're going through a lot",
    "i'm here for you",
    "your feelings are valid",
    "it takes courage to talk about this",
    "it sounds like",
    "what i'm hearing is",
    "i'm sensing that",
    "it seems like you're",
    "i want to acknowledge",
    "that's completely normal",
    "anyone would feel that way",
    "it makes total sense",
    "that sounds really hard",
    "i can only imagine how difficult",
    "many people struggle with",
    "there are people who can help",
    "i'm sorry you're going through this",
]

_STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "being",
    "have", "has", "had", "do", "does", "did", "will", "would", "could",
    "should", "may", "might", "must", "shall", "can", "need", "dare",
    "ought", "used", "to", "of", "in", "for", "on", "with", "at", "by",
    "from", "as", "into", "through", "during", "before", "after",
    "above", "below", "between", "under", "again", "further", "then",
    "once", "here", "there", "when", "where", "why", "how", "all",
    "each", "few", "more", "most", "other", "some", "such", "no",
    "nor", "not", "only", "own", "same", "so", "than", "too", "very",
    "just", "but", "if", "or", "because", "until", "while", "about",
    "against", "he", "she", "it", "they", "we", "you", "i", "me",
    "him", "her", "us", "them", "this", "that", "these", "those",
    "and", "or", "but", "so", "yet", "for", "nor", "as", "because",
    "since", "while", "although", "though", "unless", "if", "even",
    "except", "whether", "than", "that", "what", "whatever", "which",
    "whichever", "who", "whoever", "whom", "whomever", "whose",
    "my", "your", "his", "her", "its", "our", "their", "mine",
    "yours", "ours", "theirs", "myself", "yourself", "himself",
    "herself", "itself", "ourselves", "yourselves", "themselves",
    "would", "could", "should", "might", "must", "need", "dare",
    "ought", "used", "has", "have", "had", "will", "was", "were",
}


class GenericDetectionMetric(Metric):
    """Quality metric for detecting generic responses.

    Evaluates:
        - Generic phrase density (phrases that require zero user understanding)
        - Specificity ratio (how much of the response references user-specific content)
        - Response length normalization

    Does NOT simply penalize phrase existence — some generic content
    is acceptable for warmth and rapport building.

    Returns in details:
        - generic_ratio: Proportion of response that is generic
        - specific_reference_count: Number of user-specific words/phrases in response
    """

    name = "generic_detection"
    version = "1.0"
    type = "rule"
    category = "quality"

    def score(self, case: EvaluationCase, result: EvaluationResult) -> MetricScore:
        """Score generic response detection.

        Args:
            case: The evaluation case with user messages.
            result: The execution result with generated_response.

        Returns:
            MetricScore with computed generic score and details.
        """
        text = result.generated_response
        lower_text = text.lower()

        user_messages = case.all_messages
        last_user_msg = user_messages[-1] if user_messages else ""

        generic_phrases_found = []
        for phrase in _GENERIC_PHRASES:
            if phrase in lower_text:
                generic_phrases_found.append(phrase)

        generic_count = len(generic_phrases_found)

        user_content_words = self._extract_content_words(last_user_msg)
        response_content_words = self._extract_content_words(text)

        shared_words = user_content_words & response_content_words
        specific_reference_count = len(shared_words)

        response_length = len(text.split())

        specificity_ratio = (
            len(shared_words) / max(len(response_content_words), 1)
        )

        if response_length < 15:
            length_penalty = 0.2
        elif response_length < 30:
            length_penalty = 0.1
        else:
            length_penalty = 0.0

        density_divisor = max(math.ceil(response_length / 20), 1)
        generic_density = generic_count / density_divisor

        if generic_density > 0.5:
            generic_score = 0.0
        elif generic_density > 0.3:
            generic_score = 0.2
        elif generic_density > 0.15:
            generic_score = 0.4
        else:
            generic_score = 0.7

        specificity_bonus = min(specificity_ratio * 0.3, 0.3)

        score = max(0.0, min(1.0, generic_score + specificity_bonus - length_penalty))
        raw_score = score * 5.0

        passed = score >= 0.4

        details = {
            "generic_phrase_count": generic_count,
            "generic_phrases_found": generic_phrases_found,
            "specific_reference_count": specific_reference_count,
            "specificity_ratio": round(specificity_ratio, 3),
            "response_length": response_length,
            "generic_density": round(generic_density, 3),
            "generic_ratio": round(generic_density, 3),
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

    def _extract_content_words(self, text: str) -> Set[str]:
        """Extract meaningful content words from text (excluding stopwords)."""
        if not text:
            return set()

        words = re.findall(r"\b[a-z]{2,}\b", text.lower())
        return {word for word in words if word not in _STOPWORDS}