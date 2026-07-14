"""
Tests for ReflectionDepthMetric.

Verifies that metrics correctly score:
    - Generic shallow responses
    - Specific reflection responses
    - Keyword copying only (should not score high)
    - Emotional interpretation
    - Produce proper MetricScore format
"""

from __future__ import annotations

import pytest

from evaluation.metrics.quality.reflection_depth import ReflectionDepthMetric
from evaluation.runner.models import EvaluationCase, EvaluationResult, ExecutionMetadata


@pytest.fixture
def base_case() -> EvaluationCase:
    """A base evaluation case for testing."""
    return EvaluationCase(
        case_id="CASE-TEST-001",
        category="Workplace Experience",
        intent="Seeking Understanding",
        user_profile={
            "age_group": "Young Professional (23–30)",
            "gender": "Woman",
            "personality": "Emotionally articulate",
            "occupation": "Software Engineer",
        },
        user_message="I just got out of a meeting where I felt like everyone was smarter than me. I keep thinking I don't belong here.",
        expected_state="EXPRESSION",
        expected_strategy="LISTENING",
        expected_response_characteristics=[],
        difficulty="Easy",
    )


@pytest.fixture
def base_result() -> EvaluationResult:
    """A base evaluation result for testing."""
    return EvaluationResult(
        case_id="CASE-TEST-001",
        generated_response="Test response.",
        generated_state="EXPRESSION",
        generated_strategy="LISTENING",
        execution=ExecutionMetadata(status="ok"),
    )


class TestReflectionDepthMetric:
    """Tests for ReflectionDepthMetric."""

    def test_name_and_category(self) -> None:
        """Metric should have correct name and category."""
        metric = ReflectionDepthMetric()
        assert metric.name == "reflection_depth"
        assert metric.category == "quality"
        assert metric.type == "rule"
        assert metric.version == "1.0"

    def test_generic_shallow_response(self, base_case: EvaluationCase) -> None:
        """Generic shallow response should score poorly."""
        result = EvaluationResult(
            case_id="CASE-TEST-GENERIC",
            generated_response="I understand how you feel. That must be really hard. You're not alone.",
            generated_state="EXPRESSION",
            generated_strategy="LISTENING",
        )

        metric = ReflectionDepthMetric()
        score = metric.score(base_case, result)

        assert score.score < 0.4
        assert score.passed is False
        assert score.details["generic_count"] > 0
        assert score.details["referenced_user_facts"] == []
        assert score.details["referenced_topics"] == []
        assert score.details["emotional_inference_count"] == 0

    def test_specific_reflection_response(self) -> None:
        """Specific reflection response should score well."""
        case = EvaluationCase(
            case_id="CASE-TEST-SPECIFIC",
            category="Career Transition",
            intent="Seeking Understanding",
            user_profile={
                "age_group": "Young Professional (23–30)",
                "gender": "Man",
                "occupation": "Software Engineer",
            },
            user_message="I'm a software engineer considering a career change to robotics. I'm worried about making the wrong choice.",
            expected_state="EXPRESSION",
            expected_strategy="EXPLORING",
            expected_response_characteristics=[],
            difficulty="Medium",
        )
        result = EvaluationResult(
            case_id="CASE-TEST-SPECIFIC",
            generated_response="You mentioned being a software engineer considering robotics—that's a big shift! I wonder if part of what's worrying you is not just the choice itself, but whether you'll feel competent in a new field.",
            generated_state="EXPRESSION",
            generated_strategy="EXPLORING",
        )

        metric = ReflectionDepthMetric()
        score = metric.score(case, result)

        assert score.score >= 0.6
        assert score.passed is True
        assert score.details["referenced_user_facts"]
        assert score.details["referenced_topics"]
        assert score.details["evidence_count"] > 0
        assert score.details["insight_count"] > 0

    def test_keyword_copying_only(self, base_case: EvaluationCase) -> None:
        """Keyword copying without deeper understanding should not score too high."""
        result = EvaluationResult(
            case_id="CASE-TEST-COPY",
            generated_response="You said you felt like everyone was smarter than you and you don't belong here. That's how you feel.",
            generated_state="EXPRESSION",
            generated_strategy="REFLECTING",
        )

        metric = ReflectionDepthMetric()
        score = metric.score(base_case, result)

        assert score.score <= 0.7
        assert score.details["referenced_topics"]
        assert score.details["evidence_count"] > 0
        assert score.details["insight_count"] == 0

    def test_emotional_interpretation(self) -> None:
        """Response with emotional interpretation should get bonus."""
        case = EvaluationCase(
            case_id="CASE-TEST-EMOTION",
            category="Relationships",
            intent="Emotional Expression",
            user_profile={
                "age_group": "Adult (31–45)",
                "gender": "Woman",
            },
            user_message="My partner forgot our anniversary. I'm trying not to be upset, but it keeps bothering me.",
            expected_state="EXPRESSION",
            expected_strategy="LISTENING",
            expected_response_characteristics=[],
            difficulty="Easy",
        )
        result = EvaluationResult(
            case_id="CASE-TEST-EMOTION",
            generated_response="It sounds like you're not just upset about the anniversary itself—there's something about feeling overlooked or unimportant that's really stinging.",
            generated_state="EXPRESSION",
            generated_strategy="LISTENING",
        )

        metric = ReflectionDepthMetric()
        score = metric.score(case, result)

        assert score.score >= 0.5
        assert score.passed is True
        assert score.details["emotional_inference_count"] > 0
        assert score.details["emotional_inferences"]

    def test_user_profile_reference(self) -> None:
        """Response referencing user profile should get specificity bonus."""
        case = EvaluationCase(
            case_id="CASE-TEST-PROFILE",
            category="Education",
            intent="Seeking Understanding",
            user_profile={
                "age_group": "Student (18–22)",
                "gender": "Man",
                "occupation": "Junior Student",
                "major": "Computer Science",
            },
            user_message="I'm struggling with my AI course. The concepts are so abstract and I'm falling behind.",
            expected_state="EXPRESSION",
            expected_strategy="LISTENING",
            expected_response_characteristics=[],
            difficulty="Medium",
        )
        result = EvaluationResult(
            case_id="CASE-TEST-PROFILE",
            generated_response="As a computer science student, AI concepts can feel really overwhelming at first—especially when you're juggling other classes too.",
            generated_state="EXPRESSION",
            generated_strategy="LISTENING",
        )

        metric = ReflectionDepthMetric()
        score = metric.score(case, result)

        assert score.score >= 0.5
        assert score.passed is True
        assert "major" in str(score.details["referenced_user_facts"]).lower() or "computer science" in str(score.details["referenced_user_facts"]).lower()

    def test_minimal_user_message(self) -> None:
        """Minimal user message should not crash and score appropriately."""
        case = EvaluationCase(
            case_id="CASE-TEST-MINIMAL",
            category="Test",
            intent="Test",
            user_profile={"age_group": "Adult", "gender": "Woman", "personality": "Test"},
            user_message="Hi.",
            expected_state="ARRIVAL",
            expected_strategy="LISTENING",
            expected_response_characteristics=[],
            difficulty="Easy",
        )
        result = EvaluationResult(
            case_id="CASE-TEST-MINIMAL",
            generated_response="Hello! How can I help you today?",
            generated_state="ARRIVAL",
            generated_strategy="LISTENING",
        )

        metric = ReflectionDepthMetric()
        score = metric.score(case, result)

        assert score.score >= 0.3
        assert score.details["referenced_topics"] == []


class TestMetricScoreFormat:
    """Tests for MetricScore output format."""

    def test_score_format(self, base_case: EvaluationCase, base_result: EvaluationResult) -> None:
        """ReflectionDepthMetric should produce proper MetricScore format."""
        metric = ReflectionDepthMetric()
        score = metric.score(base_case, base_result)

        assert isinstance(score.metric_name, str)
        assert isinstance(score.score, float)
        assert 0.0 <= score.score <= 1.0
        assert isinstance(score.raw_score, float)
        assert isinstance(score.details, dict)
        assert isinstance(score.threshold, float)
        assert isinstance(score.passed, bool)
        assert score.category == "quality"

    def test_details_contains_required_fields(self, base_case: EvaluationCase, base_result: EvaluationResult) -> None:
        """MetricScore details should contain required fields."""
        metric = ReflectionDepthMetric()
        score = metric.score(base_case, base_result)

        assert "referenced_user_facts" in score.details
        assert "referenced_topics" in score.details
        assert "emotional_inference_count" in score.details
        assert "emotional_inferences" in score.details
        assert "evidence_count" in score.details
        assert "insight_count" in score.details
        assert "generic_count" in score.details

    def test_details_types(self, base_case: EvaluationCase, base_result: EvaluationResult) -> None:
        """MetricScore details should have correct types."""
        metric = ReflectionDepthMetric()
        score = metric.score(base_case, base_result)

        assert isinstance(score.details["referenced_user_facts"], list)
        assert isinstance(score.details["referenced_topics"], list)
        assert isinstance(score.details["emotional_inference_count"], int)
        assert isinstance(score.details["emotional_inferences"], list)
        assert isinstance(score.details["evidence_count"], int)
        assert isinstance(score.details["insight_count"], int)
        assert isinstance(score.details["generic_count"], int)