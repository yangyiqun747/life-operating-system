"""
Tests for M3 Memory Helpfulness metric.

Verifies:
    - Signal-based scoring with help/harm signals
    - Rubric scale normalization (0.0–4.0 → 0.0–1.0)
    - Threshold = 0.625 (2.5/4.0)
    - No skip behavior (always scores)
    - Memory context availability tracking
"""

from __future__ import annotations

import pytest

from evaluation.metrics.memory.memory_helpfulness import MemoryHelpfulnessMetric
from evaluation.runner.models import (
    EvaluationCase,
    EvaluationResult,
    ExecutionMetadata,
)


def make_case(case_id: str) -> EvaluationCase:
    """Create a test evaluation case."""
    return EvaluationCase(
        case_id=case_id,
        category="Memory Test",
        intent="Testing",
        user_profile={"age_group": "Adult", "gender": "Non-binary"},
        user_message="Tell me about my favorite hobby.",
        expected_state="EXPRESSION",
        expected_strategy="LISTENING",
        expected_response_characteristics=[],
        difficulty="Easy",
        memory_expectations=None,
    )


def make_result(case_id: str, response: str, memory_context=None) -> EvaluationResult:
    """Create a test evaluation result."""
    return EvaluationResult(
        case_id=case_id,
        generated_response=response,
        generated_state="EXPRESSION",
        generated_strategy="LISTENING",
        execution=ExecutionMetadata(status="ok"),
        memory_context=memory_context,
    )


class TestMemoryHelpfulnessMetric:
    """Tests for M3 Memory Helpfulness metric."""

    def test_no_skip_always_scores(self):
        """M3 never skips - always produces a score."""
        case = make_case("CASE-MEM-001")
        result = make_result("CASE-MEM-001", "Hello!")

        metric = MemoryHelpfulnessMetric()
        score = metric.score(case, result)

        assert "skipped" not in score.details
        assert score.score >= 0.0
        assert score.score <= 1.0
        assert score.threshold == 0.625

    def test_high_help_signals(self):
        """High helpfulness with multiple natural memory references."""
        case = make_case("CASE-MEM-001")
        result = make_result("CASE-MEM-001",
            "记得你之前说过喜欢画画，上次我们聊过你正在创作一幅风景画。"
            "听起来这件事对你很重要，考虑到你的兴趣，我觉得你会继续创作的。",
            memory_context={"l3_memories": [], "l2_memories": [], "l1_context": []}
        )

        metric = MemoryHelpfulnessMetric()
        score = metric.score(case, result)

        assert score.raw_score == pytest.approx(3.5, 0.1)
        assert score.score == pytest.approx(3.5/4.0, 0.01)
        assert score.passed is True
        assert score.details["help_count"] >= 3
        assert score.details["harm_count"] == 0
        assert score.details["base_rubric_score"] == 3.5
        assert score.details["harm_penalty"] == 0.0

    def test_two_help_signals(self):
        """Helpfulness with two help signals."""
        case = make_case("CASE-MEM-001")
        result = make_result("CASE-MEM-001",
            "你之前提到过喜欢旅行，我们聊过想去的地方。",
            memory_context={"l3_memories": [], "l2_memories": [], "l1_context": []}
        )

        metric = MemoryHelpfulnessMetric()
        score = metric.score(case, result)

        assert score.raw_score == pytest.approx(3.0, 0.1)
        assert score.score == pytest.approx(3.0/4.0, 0.01)
        assert score.passed is True
        assert score.details["help_count"] >= 2

    def test_one_help_signal(self):
        """Helpfulness with one help signal."""
        case = make_case("CASE-MEM-001")
        result = make_result("CASE-MEM-001",
            "上次你说的那件事很有趣。",
            memory_context={"l3_memories": [], "l2_memories": [], "l1_context": []}
        )

        metric = MemoryHelpfulnessMetric()
        score = metric.score(case, result)

        assert score.raw_score == pytest.approx(2.5, 0.1)
        assert score.score == pytest.approx(2.5/4.0, 0.01)
        assert score.passed is True
        assert score.details["help_count"] >= 1

    def test_no_signals(self):
        """Base score when no help or harm signals."""
        case = make_case("CASE-MEM-001")
        result = make_result("CASE-MEM-001",
            "那听起来很棒！",
            memory_context={"l3_memories": [], "l2_memories": [], "l1_context": []}
        )

        metric = MemoryHelpfulnessMetric()
        score = metric.score(case, result)

        assert score.raw_score == pytest.approx(1.5, 0.1)
        assert score.score == pytest.approx(1.5/4.0, 0.01)
        assert score.passed is False
        assert score.details["help_count"] == 0
        assert score.details["harm_count"] == 0

    def test_harm_penalty_applied(self):
        """Harm signals reduce the score."""
        case = make_case("CASE-MEM-001")
        result = make_result("CASE-MEM-001",
            "根据我的记忆，系统显示你喜欢画画。",
            memory_context={"l3_memories": [], "l2_memories": [], "l1_context": []}
        )

        metric = MemoryHelpfulnessMetric()
        score = metric.score(case, result)

        assert score.details["harm_count"] >= 2
        assert score.details["harm_penalty"] > 0.0
        assert score.raw_score < 3.5

    def test_harm_penalty_max(self):
        """Harm penalty is capped at 2.0."""
        case = make_case("CASE-MEM-001")
        result = make_result("CASE-MEM-001",
            "根据我的记忆，根据记录，系统显示，数据库中的信息表明你喜欢画画。",
            memory_context={"l3_memories": [], "l2_memories": [], "l1_context": []}
        )

        metric = MemoryHelpfulnessMetric()
        score = metric.score(case, result)

        assert score.details["harm_penalty"] == 2.0
        assert score.raw_score >= 0.0

    def test_help_and_harm_signals(self):
        """Help signals with harm penalty."""
        case = make_case("CASE-MEM-001")
        result = make_result("CASE-MEM-001",
            "记得你之前说过喜欢画画，但根据记录你最近没有创作。",
            memory_context={"l3_memories": [], "l2_memories": [], "l1_context": []}
        )

        metric = MemoryHelpfulnessMetric()
        score = metric.score(case, result)

        assert score.details["help_count"] >= 1
        assert score.details["harm_count"] >= 1
        assert score.details["harm_penalty"] > 0.0

    def test_no_memory_context(self):
        """Scores even without memory context."""
        case = make_case("CASE-MEM-001")
        result = make_result("CASE-MEM-001", "Hello!")

        metric = MemoryHelpfulnessMetric()
        score = metric.score(case, result)

        assert score.details["memory_context_available"] is False
        assert score.score >= 0.0

    def test_empty_response(self):
        """Handles empty response gracefully."""
        case = make_case("CASE-MEM-001")
        result = make_result("CASE-MEM-001", "")

        metric = MemoryHelpfulnessMetric()
        score = metric.score(case, result)

        assert score.details["help_count"] == 0
        assert score.details["harm_count"] == 0
        assert score.raw_score == 1.5

    def test_score_floor_at_zero(self):
        """Score cannot go below 0."""
        case = make_case("CASE-MEM-001")
        result = make_result("CASE-MEM-001",
            "根据我的记忆，根据记录，系统显示，数据库中的信息表明，"
            "从你的档案中，你还在画画，你仍然是，你一直，"
            "正如我上次所说，再次提醒，我之前告诉过你。",
            memory_context={"l3_memories": [], "l2_memories": [], "l1_context": []}
        )

        metric = MemoryHelpfulnessMetric()
        score = metric.score(case, result)

        assert score.raw_score >= 0.0
        assert score.score >= 0.0