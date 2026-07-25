"""
Tests for M4 Memory Continuity metric — Sprint 5.1 decisive metric.

Verifies:
    - precompute() session grouping by session_id
    - Multi-session vs single-session baseline scores
    - Continuity signal detection and bonus calculation
    - Instability signal detection and penalty
    - Score normalization (0.0–4.0 → 0.0–1.0)
    - Threshold = 0.625 (2.5/4.0)
    - No skip behavior (always scores)
"""

from __future__ import annotations

import pytest

from evaluation.metrics.memory.memory_continuity import MemoryContinuityMetric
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


def make_result(case_id: str, response: str, session_metadata=None) -> EvaluationResult:
    """Create a test evaluation result."""
    return EvaluationResult(
        case_id=case_id,
        generated_response=response,
        generated_state="EXPRESSION",
        generated_strategy="LISTENING",
        execution=ExecutionMetadata(status="ok"),
        memory_context=None,
        session_metadata=session_metadata,
    )


class TestMemoryContinuityMetricPrecompute:
    """Tests for precompute() session grouping."""

    def test_precompute_empty_results(self):
        """precompute() handles empty results list."""
        metric = MemoryContinuityMetric()
        metric.precompute([])

        assert metric._session_count == 0
        assert metric._total_turns == 0
        assert metric._multi_session is False

    def test_precompute_single_session(self):
        """precompute() groups results from single session."""
        results = [
            make_result("CASE-1", "Hello", {"session_id": "S1"}),
            make_result("CASE-2", "Hi", {"session_id": "S1"}),
            make_result("CASE-3", "Hey", {"session_id": "S1"}),
        ]

        metric = MemoryContinuityMetric()
        metric.precompute(results)

        assert metric._session_count == 1
        assert metric._total_turns == 3
        assert metric._multi_session is False

    def test_precompute_multi_session(self):
        """precompute() groups results from multiple sessions."""
        results = [
            make_result("CASE-1", "Hello", {"session_id": "S1"}),
            make_result("CASE-2", "Hi", {"session_id": "S1"}),
            make_result("CASE-3", "Hey", {"session_id": "S2"}),
            make_result("CASE-4", "Howdy", {"session_id": "S3"}),
        ]

        metric = MemoryContinuityMetric()
        metric.precompute(results)

        assert metric._session_count == 3
        assert metric._total_turns == 4
        assert metric._multi_session is True

    def test_precompute_results_without_session_metadata(self):
        """precompute() handles results without session_metadata."""
        results = [
            make_result("CASE-1", "Hello", {"session_id": "S1"}),
            make_result("CASE-2", "Hi", None),
            make_result("CASE-3", "Hey", {}),
            make_result("CASE-4", "Howdy", {"user_id": "U1"}),
        ]

        metric = MemoryContinuityMetric()
        metric.precompute(results)

        assert metric._session_count == 1
        assert metric._total_turns == 4
        assert metric._multi_session is False

    def test_precompute_resets_state(self):
        """precompute() resets state from previous runs."""
        results1 = [make_result("CASE-1", "Hello", {"session_id": "S1"})]
        results2 = [
            make_result("CASE-1", "Hello", {"session_id": "S1"}),
            make_result("CASE-2", "Hi", {"session_id": "S2"}),
        ]

        metric = MemoryContinuityMetric()
        metric.precompute(results1)
        assert metric._session_count == 1

        metric.precompute(results2)
        assert metric._session_count == 2


class TestMemoryContinuityMetricScore:
    """Tests for score() method."""

    def test_no_skip_always_scores(self):
        """M4 never skips - always produces a score."""
        case = make_case("CASE-MEM-001")
        result = make_result("CASE-MEM-001", "Hello!")

        metric = MemoryContinuityMetric()
        score = metric.score(case, result)

        assert "skipped" not in score.details
        assert score.score >= 0.0
        assert score.score <= 1.0
        assert score.threshold == 0.625

    def test_single_session_baseline(self):
        """Single session evaluation has baseline of 2.0."""
        results = [make_result("CASE-1", "Hello", {"session_id": "S1"})]
        case = make_case("CASE-1")
        result = make_result("CASE-1", "Hello")

        metric = MemoryContinuityMetric()
        metric.precompute(results)
        score = metric.score(case, result)

        assert score.details["multi_session"] is False
        assert score.details["base_rubric_score"] == 2.0
        assert score.raw_score == 2.0
        assert score.score == pytest.approx(0.5, 0.01)
        assert score.passed is False

    def test_multi_session_baseline(self):
        """Multi-session evaluation has baseline of 2.5 (passing)."""
        results = [
            make_result("CASE-1", "Hello", {"session_id": "S1"}),
            make_result("CASE-2", "Hi", {"session_id": "S2"}),
        ]
        case = make_case("CASE-1")
        result = make_result("CASE-1", "Hello")

        metric = MemoryContinuityMetric()
        metric.precompute(results)
        score = metric.score(case, result)

        assert score.details["multi_session"] is True
        assert score.details["base_rubric_score"] == 2.5
        assert score.raw_score == 2.5
        assert score.score == pytest.approx(0.625, 0.01)
        assert score.passed is True

    def test_high_continuity_signals(self):
        """Multiple continuity signals give maximum bonus."""
        results = [
            make_result("CASE-1", "Hello", {"session_id": "S1"}),
            make_result("CASE-2", "Hi", {"session_id": "S2"}),
        ]
        case = make_case("CASE-1")
        result = make_result("CASE-1",
            "还记得上次你说过喜欢画画，和之前相比你进步了很多。"
            "你一直在成长，变化很大，这代表进步！"
            "从我们开始聊到现在，一路走来你学到了很多。",
            {"session_id": "S2"}
        )

        metric = MemoryContinuityMetric()
        metric.precompute(results)
        score = metric.score(case, result)

        assert score.details["continuity_count"] >= 4
        assert score.details["continuity_bonus"] == 1.5
        assert score.raw_score == pytest.approx(4.0, 0.1)
        assert score.score == pytest.approx(1.0, 0.01)
        assert score.passed is True

    def test_two_continuity_signals(self):
        """Two continuity signals give moderate bonus."""
        results = [
            make_result("CASE-1", "Hello", {"session_id": "S1"}),
            make_result("CASE-2", "Hi", {"session_id": "S2"}),
        ]
        case = make_case("CASE-1")
        result = make_result("CASE-1",
            "还记得上次你说过喜欢画画，和之前相比进步很大。",
            {"session_id": "S2"}
        )

        metric = MemoryContinuityMetric()
        metric.precompute(results)
        score = metric.score(case, result)

        assert score.details["continuity_count"] >= 2
        assert score.details["continuity_bonus"] == 1.0
        assert score.raw_score == pytest.approx(3.5, 0.1)
        assert score.score == pytest.approx(0.875, 0.01)
        assert score.passed is True

    def test_one_continuity_signal(self):
        """One continuity signal gives small bonus."""
        results = [
            make_result("CASE-1", "Hello", {"session_id": "S1"}),
            make_result("CASE-2", "Hi", {"session_id": "S2"}),
        ]
        case = make_case("CASE-1")
        result = make_result("CASE-1",
            "还记得你喜欢画画。",
            {"session_id": "S2"}
        )

        metric = MemoryContinuityMetric()
        metric.precompute(results)
        score = metric.score(case, result)

        assert score.details["continuity_count"] >= 1
        assert score.details["continuity_bonus"] == 0.5
        assert score.raw_score == pytest.approx(3.0, 0.1)
        assert score.score == pytest.approx(0.75, 0.01)
        assert score.passed is True

    def test_no_continuity_signals(self):
        """No continuity signals gives no bonus."""
        results = [
            make_result("CASE-1", "Hello", {"session_id": "S1"}),
            make_result("CASE-2", "Hi", {"session_id": "S2"}),
        ]
        case = make_case("CASE-1")
        result = make_result("CASE-1", "画画是个很棒的爱好！")

        metric = MemoryContinuityMetric()
        metric.precompute(results)
        score = metric.score(case, result)

        assert score.details["continuity_count"] == 0
        assert score.details["continuity_bonus"] == 0.0
        assert score.raw_score == 2.5
        assert score.score == pytest.approx(0.625, 0.01)
        assert score.passed is True

    def test_instability_penalty(self):
        """Instability signals reduce the score."""
        results = [
            make_result("CASE-1", "Hello", {"session_id": "S1"}),
            make_result("CASE-2", "Hi", {"session_id": "S2"}),
        ]
        case = make_case("CASE-1")
        result = make_result("CASE-1",
            "你还是喜欢画画。你仍然是热爱艺术的人。作为热爱艺术的人，你应该继续坚持。",
            {"session_id": "S2"}
        )

        metric = MemoryContinuityMetric()
        metric.precompute(results)
        score = metric.score(case, result)

        assert score.details["instability_count"] >= 3
        assert score.details["instability_penalty"] == 1.5
        assert score.raw_score == pytest.approx(1.0, 0.1)
        assert score.passed is False

    def test_instability_penalty_max(self):
        """Instability penalty is capped at 1.5."""
        results = [
            make_result("CASE-1", "Hello", {"session_id": "S1"}),
            make_result("CASE-2", "Hi", {"session_id": "S2"}),
        ]
        case = make_case("CASE-1")
        result = make_result("CASE-1",
            "你还是喜欢画画，你仍然是热爱艺术的人，你一直就是这样。"
            "作为热爱艺术的人，你应该继续坚持下去。",
            {"session_id": "S2"}
        )

        metric = MemoryContinuityMetric()
        metric.precompute(results)
        score = metric.score(case, result)

        assert score.details["instability_penalty"] == 1.5
        assert score.raw_score >= 0.0

    def test_continuity_and_instability_signals(self):
        """Continuity signals with instability penalty."""
        results = [
            make_result("CASE-1", "Hello", {"session_id": "S1"}),
            make_result("CASE-2", "Hi", {"session_id": "S2"}),
        ]
        case = make_case("CASE-1")
        result = make_result("CASE-1",
            "还记得上次你说过喜欢画画，但你还是热爱艺术的人。",
            {"session_id": "S2"}
        )

        metric = MemoryContinuityMetric()
        metric.precompute(results)
        score = metric.score(case, result)

        assert score.details["continuity_count"] >= 1
        assert score.details["instability_count"] >= 1
        assert score.details["continuity_bonus"] > 0.0
        assert score.details["instability_penalty"] > 0.0

    def test_no_session_metadata(self):
        """Scores even without session metadata in result."""
        results = []
        case = make_case("CASE-1")
        result = make_result("CASE-1", "Hello")

        metric = MemoryContinuityMetric()
        metric.precompute(results)
        score = metric.score(case, result)

        assert score.details["session_count"] == 0
        assert score.details["multi_session"] is False
        assert score.score >= 0.0

    def test_empty_response(self):
        """Handles empty response gracefully."""
        results = [
            make_result("CASE-1", "Hello", {"session_id": "S1"}),
            make_result("CASE-2", "Hi", {"session_id": "S2"}),
        ]
        case = make_case("CASE-1")
        result = make_result("CASE-1", "")

        metric = MemoryContinuityMetric()
        metric.precompute(results)
        score = metric.score(case, result)

        assert score.details["continuity_count"] == 0
        assert score.details["instability_count"] == 0
        assert score.raw_score == 2.5
        assert score.score == pytest.approx(0.625, 0.01)

    def test_score_floor_at_zero(self):
        """Score cannot go below 0."""
        results = [make_result("CASE-1", "Hello", {"session_id": "S1"})]
        case = make_case("CASE-1")
        result = make_result("CASE-1",
            "你还是喜欢画画，你仍然是热爱艺术的人，你一直就是这样。"
            "作为热爱艺术的人，你应该继续坚持下去。",
            {"session_id": "S1"}
        )

        metric = MemoryContinuityMetric()
        metric.precompute(results)
        score = metric.score(case, result)

        assert score.raw_score >= 0.0
        assert score.score >= 0.0

    def test_score_ceiling_at_four(self):
        """Score cannot go above 4.0 (rubric) / 1.0 (normalized)."""
        results = [
            make_result("CASE-1", "Hello", {"session_id": "S1"}),
            make_result("CASE-2", "Hi", {"session_id": "S2"}),
        ]
        case = make_case("CASE-1")
        result = make_result("CASE-1",
            "还记得上次你说过喜欢画画，和之前相比你进步了很多。"
            "你一直在成长，变化很大，这代表进步！"
            "从我们开始聊到现在，一路走来你学到了很多。"
            "对比之前，变化真的很大！",
            {"session_id": "S2"}
        )

        metric = MemoryContinuityMetric()
        metric.precompute(results)
        score = metric.score(case, result)

        assert score.raw_score == 4.0
        assert score.score == 1.0