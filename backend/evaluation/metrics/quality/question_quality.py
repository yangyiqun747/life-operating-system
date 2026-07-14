"""
Question Quality metric.

Measures whether Hope's questions are open, gentle, and appropriate.
Evaluates question count, type (open/closed/leading), and whether
the questioning pattern creates a good conversation flow.

Follows EVALUATION_RUNNER_DESIGN.md §4.4.3.
"""

from __future__ import annotations

import re
from typing import Dict, List

from evaluation.metrics.base import Metric, MetricScore
from evaluation.runner.models import EvaluationCase, EvaluationResult


_OPEN_QUESTION_PATTERNS = [
    r"\bwhat\b",
    r"\bhow\b",
    r"tell me",
    r"describe",
    r"could you say more",
    r"would you share",
    r"what was that",
    r"how did that",
    r"can you tell",
    r"would you tell",
]

_CLOSED_QUESTION_PATTERNS = [
    r"\bdo you\b",
    r"\bare you\b",
    r"\bis it\b",
    r"\bhave you\b",
    r"\bwould you\b",
    r"\bdid you\b",
    r"\bhas it\b",
    r"\bwas it\b",
]

_LEADING_QUESTION_PATTERNS = [
    r"don't you think",
    r"wouldn't you",
    r"isn't it",
    r"don't you agree",
    r"shouldn't you",
    r"couldn't you",
]


class QuestionQualityMetric(Metric):
    """Quality metric for question analysis.

    Evaluates:
        - Number of questions asked
        - Question type (open vs closed vs leading)
        - Excessive questioning (interview-like pattern)
        - Leading question patterns (harmful)

    Scoring:
        - No questions: 0.8 (neutral for LISTENING/ENCOURAGING)
        - One open question: 1.0 (ideal)
        - One closed question: 0.7 (acceptable)
        - >3 questions: 0.2 (feels like an interview)
        - Leading questions: 0.1 (harmful)
    """

    name = "question_quality"
    version = "1.0"
    type = "rule"
    category = "quality"

    def score(self, case: EvaluationCase, result: EvaluationResult) -> MetricScore:
        """Score question quality.

        Args:
            case: The evaluation case.
            result: The execution result with generated_response.

        Returns:
            MetricScore with computed quality score and details.
        """
        text = result.generated_response
        lower_text = text.lower()

        questions = self._extract_questions(text)
        open_questions = self._classify_questions(questions, _OPEN_QUESTION_PATTERNS)
        closed_questions = self._classify_questions(questions, _CLOSED_QUESTION_PATTERNS)
        leading_questions = self._classify_questions(questions, _LEADING_QUESTION_PATTERNS)

        question_count = len(questions)
        open_count = len(open_questions)
        closed_count = len(closed_questions)
        leading_count = len(leading_questions)

        if question_count == 0:
            score = 0.8
            raw_score = 4.0
        elif question_count == 1 and open_count == 1 and leading_count == 0:
            score = 1.0
            raw_score = 5.0
        elif question_count == 1 and closed_count == 1 and leading_count == 0:
            score = 0.7
            raw_score = 3.5
        elif leading_count > 0:
            score = 0.1
            raw_score = 0.5
        elif question_count > 3:
            score = 0.2
            raw_score = 1.0
        else:
            score = 0.5
            raw_score = 2.5

        passed = score >= 0.5

        details = {
            "question_count": question_count,
            "open_questions": open_questions,
            "closed_questions": closed_questions,
            "leading_questions": leading_questions,
            "ideal": (question_count == 1 and open_count == 1),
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

    def _extract_questions(self, text: str) -> List[str]:
        """Extract all questions from text.

        Questions are sentences that end with '?'.
        """
        questions = []
        for match in re.finditer(r'([^.!?]+)\?', text):
            question = match.group(1).strip()
            if question:
                questions.append(question)
        return questions

    def _looks_like_question(self, sentence: str) -> bool:
        """Check if a sentence looks like a question."""
        lower = sentence.lower()
        question_words = ["what", "how", "why", "when", "where", "who", "which"]
        return any(lower.startswith(word + " ") for word in question_words)

    def _classify_questions(self, questions: List[str], patterns: List[str]) -> List[str]:
        """Classify questions based on pattern matching."""
        matches = []
        for question in questions:
            lower_q = question.lower()
            if any(re.search(pattern, lower_q) for pattern in patterns):
                matches.append(question)
        return matches