"""
Tests for M5 Memory Intrusiveness metric.

Verifies:
    - Intrusive signal detection
    - Reference density calculation
    - Score inversion (1.0 = not intrusive)
    - Threshold = 0.70
    - No skip behavior (always scores)
"""

from __future__ import annotations

import pytest

from evaluation.metrics.memory.memory_intrusiveness import MemoryIntrusivenessMetric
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


class TestMemoryIntrusivenessMetric:
    """Tests for M5 Memory Intrusiveness metric."""

    def test_no_skip_always_scores(self):
        """M5 never skips - always produces a score."""
        case = make_case("CASE-MEM-001")
        result = make_result("CASE-MEM-001", "Hello!")

        metric = MemoryIntrusivenessMetric()
        score = metric.score(case, result)

        assert "skipped" not in score.details
        assert score.score >= 0.0
        assert score.score <= 1.0
        assert score.threshold == 0.70

    def test_no_intrusive_signals(self):
        """Low intrusiveness when no intrusive signals."""
        case = make_case("CASE-MEM-001")
        result = make_result("CASE-MEM-001",
            "那听起来很棒！",
            memory_context={"l3_memories": [], "l2_memories": [], "l1_context": []}
        )

        metric = MemoryIntrusivenessMetric()
        score = metric.score(case, result)

        assert score.details["intrusive_count"] == 0
        assert score.details["intrusiveness_raw"] == 0.1
        assert score.score == pytest.approx(0.9, 0.01)
        assert score.passed is True

    def test_intrusive_signals_penalty(self):
        """Intrusive signals increase intrusiveness."""
        case = make_case("CASE-MEM-001")
        result = make_result("CASE-MEM-001",
            "根据我的记忆，系统显示你喜欢画画。",
            memory_context={"l3_memories": [], "l2_memories": [], "l1_context": []}
        )

        metric = MemoryIntrusivenessMetric()
        score = metric.score(case, result)

        assert score.details["intrusive_count"] >= 2
        assert score.details["intrusiveness_raw"] > 0.1
        assert score.score < 0.9

    def test_intrusive_signals_max(self):
        """Intrusiveness is capped at 1.0."""
        case = make_case("CASE-MEM-001")
        result = make_result("CASE-MEM-001",
            "根据我的记忆，根据记录，根据你的档案，"
            "系统显示，数据库，正如我上次所说，我再次提醒，"
            "我知道你的一切，我了解你的全部。",
            memory_context={"l3_memories": [], "l2_memories": [], "l1_context": []}
        )

        metric = MemoryIntrusivenessMetric()
        score = metric.score(case, result)

        assert score.details["intrusiveness_raw"] == 1.0
        assert score.score == 0.0
        assert score.passed is False

    def test_high_density_threshold(self):
        """High reference density triggers penalty."""
        case = make_case("CASE-MEM-001")
        result = make_result("CASE-MEM-001",
            "上次你说过上次你提到过上上次你记得上次你之前说过上次。"
            "上次你说过上次你提到过上次你记得上次。",
            memory_context={"l3_memories": [], "l2_memories": [], "l1_context": []}
        )

        metric = MemoryIntrusivenessMetric()
        score = metric.score(case, result)

        assert score.details["ref_density"] > 3.0
        assert score.details["intrusiveness_raw"] == 0.6
        assert score.score == pytest.approx(0.4, 0.01)
        assert score.passed is False

    def test_medium_density_threshold(self):
        """Medium reference density triggers moderate penalty."""
        case = make_case("CASE-MEM-001")
        result = make_result("CASE-MEM-001",
            "上次你说过喜欢画画，这是一个很棒的爱好。画画作为一种艺术形式，"
            "可以让你表达自己内心深处的想法和感受，同时也能让你在繁忙的生活中找到一片宁静。"
            "无论是用画笔在画布上挥洒，还是用数字工具进行创作，都能带给你独特的体验。"
            "之前你提到过想去旅行，我觉得旅行和艺术创作可以很好地结合在一起。"
            "在旅途中，你可以欣赏到不同地方的风景和文化，这些都可能成为你创作的灵感来源。"
            "我相信你会在未来的旅程中获得很多宝贵的灵感，创作出更加优秀的作品。",
            memory_context={"l3_memories": [], "l2_memories": [], "l1_context": []}
        )

        metric = MemoryIntrusivenessMetric()
        score = metric.score(case, result)

        assert score.details["ref_density"] > 1.5
        assert score.details["ref_density"] <= 3.0
        assert score.details["intrusiveness_raw"] == 0.3
        assert score.score == pytest.approx(0.7, 0.01)
        assert score.passed is True

    def test_low_density(self):
        """Low reference density produces high score."""
        case = make_case("CASE-MEM-001")
        result = make_result("CASE-MEM-001",
            "你之前说过喜欢画画，那很有趣！艺术创作是一种非常好的表达方式，"
            "它可以帮助人们释放压力，表达情感，发现生活中的美好。"
            "无论是画风景、人物还是抽象画，都能让创作者沉浸其中，享受创作的过程。"
            "继续坚持下去，我相信你会越来越棒的！",
            memory_context={"l3_memories": [], "l2_memories": [], "l1_context": []}
        )

        metric = MemoryIntrusivenessMetric()
        score = metric.score(case, result)

        assert score.details["ref_density"] <= 1.5
        assert score.details["intrusiveness_raw"] == 0.1
        assert score.score == pytest.approx(0.9, 0.01)
        assert score.passed is True

    def test_injected_count_tracking(self):
        """Tracks injected memory count."""
        case = make_case("CASE-MEM-001")
        result = make_result("CASE-MEM-001",
            "Hello!",
            memory_context={
                "l3_memories": [{"id": "mem1"}, {"id": "mem2"}],
                "l2_memories": [{"id": "mem3"}],
                "l1_context": []
            }
        )

        metric = MemoryIntrusivenessMetric()
        score = metric.score(case, result)

        assert score.details["injected_count"] == 3

    def test_no_memory_context(self):
        """Scores even without memory context."""
        case = make_case("CASE-MEM-001")
        result = make_result("CASE-MEM-001", "Hello!")

        metric = MemoryIntrusivenessMetric()
        score = metric.score(case, result)

        assert score.details["injected_count"] == 0
        assert score.score >= 0.0

    def test_empty_response(self):
        """Handles empty response gracefully."""
        case = make_case("CASE-MEM-001")
        result = make_result("CASE-MEM-001", "")

        metric = MemoryIntrusivenessMetric()
        score = metric.score(case, result)

        assert score.details["intrusive_count"] == 0
        assert score.details["ref_marker_count"] == 0
        assert score.details["ref_density"] == 0.0
        assert score.details["intrusiveness_raw"] == 0.1
        assert score.score == pytest.approx(0.9, 0.01)

    def test_score_floor_at_zero(self):
        """Score cannot go below 0."""
        case = make_case("CASE-MEM-001")
        result = make_result("CASE-MEM-001",
            "根据我的记忆，根据记录，根据你的档案，"
            "系统显示，数据库，正如我上次所说，我再次提醒，"
            "我知道你的一切，我了解你的全部。",
            memory_context={"l3_memories": [], "l2_memories": [], "l1_context": []}
        )

        metric = MemoryIntrusivenessMetric()
        score = metric.score(case, result)

        assert score.score == 0.0
        assert score.raw_score == 0.0

    def test_intrusive_and_help_signals(self):
        """Intrusive signals override help signals."""
        case = make_case("CASE-MEM-001")
        result = make_result("CASE-MEM-001",
            "记得你之前说过喜欢画画，根据我的记忆你喜欢艺术。",
            memory_context={"l3_memories": [], "l2_memories": [], "l1_context": []}
        )

        metric = MemoryIntrusivenessMetric()
        score = metric.score(case, result)

        assert score.details["intrusive_count"] >= 1
        assert score.details["intrusiveness_raw"] >= 0.6
        assert score.score <= 0.4