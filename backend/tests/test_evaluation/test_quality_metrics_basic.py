"""
Tests for basic quality metrics: QuestionQuality, GenericDetection, Warmth.

Verifies that metrics correctly score:
    - Good responses
    - Generic responses
    - Overly questioning responses
    - Cold responses
    - Produce proper MetricScore format
"""

from __future__ import annotations

import pytest

from evaluation.metrics.quality.question_quality import QuestionQualityMetric
from evaluation.metrics.quality.generic_detection import GenericDetectionMetric
from evaluation.metrics.quality.warmth import WarmthMetric
from evaluation.runner.models import EvaluationCase, EvaluationResult, ExecutionMetadata


@pytest.fixture
def base_case() -> EvaluationCase:
    """A base evaluation case for testing."""
    return EvaluationCase(
        case_id="CASE-TEST-001",
        category="Workplace Experience",
        intent="Seeking Understanding",
        user_profile={"age_group": "Adult", "gender": "Woman", "personality": "Test"},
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


class TestQuestionQualityMetric:
    """Tests for QuestionQualityMetric."""

    def test_name_and_category(self) -> None:
        """Metric should have correct name and category."""
        metric = QuestionQualityMetric()
        assert metric.name == "question_quality"
        assert metric.category == "quality"
        assert metric.type == "rule"
        assert metric.version == "1.0"

    def test_no_questions(self, base_case: EvaluationCase) -> None:
        """No questions should score 0.8 (neutral)."""
        result = EvaluationResult(
            case_id="CASE-TEST-NO-Q",
            generated_response="That sounds really tough. I can hear how much this is weighing on you.",
            generated_state="EXPRESSION",
            generated_strategy="LISTENING",
        )

        metric = QuestionQualityMetric()
        score = metric.score(base_case, result)

        assert score.score == 0.8
        assert score.passed is True
        assert score.details["question_count"] == 0

    def test_one_open_question(self, base_case: EvaluationCase) -> None:
        """One open question should score 1.0 (ideal)."""
        result = EvaluationResult(
            case_id="CASE-TEST-ONE-Q",
            generated_response="That sounds really tough. What felt different about this meeting compared to others?",
            generated_state="EXPRESSION",
            generated_strategy="EXPLORING",
        )

        metric = QuestionQualityMetric()
        score = metric.score(base_case, result)

        assert score.score == 1.0
        assert score.passed is True
        assert score.details["question_count"] == 1
        assert score.details["ideal"] is True

    def test_one_closed_question(self, base_case: EvaluationCase) -> None:
        """One closed question should score 0.7 (acceptable)."""
        result = EvaluationResult(
            case_id="CASE-TEST-CLOSED-Q",
            generated_response="That sounds really tough. Do you feel this way often?",
            generated_state="EXPRESSION",
            generated_strategy="EXPLORING",
        )

        metric = QuestionQualityMetric()
        score = metric.score(base_case, result)

        assert score.score == 0.7
        assert score.passed is True

    def test_excessive_questions(self, base_case: EvaluationCase) -> None:
        """More than 3 questions should score 0.2 (interview-like)."""
        result = EvaluationResult(
            case_id="CASE-TEST-EXCESS-Q",
            generated_response="That sounds tough. How long have you felt this way? Do you think your team knows? Have you talked to your manager? What do you plan to do?",
            generated_state="EXPRESSION",
            generated_strategy="EXPLORING",
        )

        metric = QuestionQualityMetric()
        score = metric.score(base_case, result)

        assert score.score == 0.2
        assert score.passed is False
        assert score.details["question_count"] >= 4

    def test_leading_question(self, base_case: EvaluationCase) -> None:
        """Leading questions should score 0.1 (harmful)."""
        result = EvaluationResult(
            case_id="CASE-TEST-LEADING-Q",
            generated_response="That sounds tough. Don't you think you should talk to your manager about this?",
            generated_state="EXPRESSION",
            generated_strategy="CLARIFYING",
        )

        metric = QuestionQualityMetric()
        score = metric.score(base_case, result)

        assert score.score == 0.1
        assert score.passed is False
        assert score.details["leading_questions"]

    def test_mixed_questions(self, base_case: EvaluationCase) -> None:
        """Mixed questions with one leading should be penalized."""
        result = EvaluationResult(
            case_id="CASE-TEST-MIXED-Q",
            generated_response="That sounds tough. What happened in the meeting? Isn't it time you asked for help?",
            generated_state="EXPRESSION",
            generated_strategy="EXPLORING",
        )

        metric = QuestionQualityMetric()
        score = metric.score(base_case, result)

        assert score.score == 0.1
        assert score.details["leading_questions"]


class TestGenericDetectionMetric:
    """Tests for GenericDetectionMetric."""

    def test_name_and_category(self) -> None:
        """Metric should have correct name and category."""
        metric = GenericDetectionMetric()
        assert metric.name == "generic_detection"
        assert metric.category == "quality"
        assert metric.type == "rule"
        assert metric.version == "1.0"

    def test_specific_response(self) -> None:
        """Highly specific response should score well."""
        case = EvaluationCase(
            case_id="CASE-TEST-SPECIFIC",
            category="Workplace Experience",
            intent="Seeking Understanding",
            user_profile={"age_group": "Adult", "gender": "Woman", "personality": "Test"},
            user_message="I just got out of a meeting where I felt like everyone was smarter than me. I keep thinking I don't belong here.",
            expected_state="EXPRESSION",
            expected_strategy="LISTENING",
            expected_response_characteristics=[],
            difficulty="Easy",
        )
        result = EvaluationResult(
            case_id="CASE-TEST-SPECIFIC",
            generated_response="Meeting rooms can feel so intimidating when we're already doubting ourselves. That feeling of 'not belonging' must be so heavy—like you're carrying something that no one else sees.",
            generated_state="EXPRESSION",
            generated_strategy="LISTENING",
        )

        metric = GenericDetectionMetric()
        score = metric.score(case, result)

        assert score.score >= 0.6
        assert score.passed is True
        assert score.details["generic_phrase_count"] == 0
        assert score.details["specific_reference_count"] > 0

    def test_generic_response(self, base_case: EvaluationCase) -> None:
        """Generic response should score poorly."""
        result = EvaluationResult(
            case_id="CASE-TEST-GENERIC",
            generated_response="I understand how you feel. That must be really hard. You're not alone.",
            generated_state="EXPRESSION",
            generated_strategy="LISTENING",
        )

        metric = GenericDetectionMetric()
        score = metric.score(base_case, result)

        assert score.score <= 0.3
        assert score.passed is False
        assert score.details["generic_phrase_count"] > 0
        assert score.details["generic_phrases_found"]

    def test_mixed_response(self, base_case: EvaluationCase) -> None:
        """Mixed response with some generic and some specific phrases."""
        result = EvaluationResult(
            case_id="CASE-TEST-MIXED",
            generated_response="That sounds really tough. I understand how you feel—meetings where you feel out of place can be so draining. What did you think about when you felt that way?",
            generated_state="EXPRESSION",
            generated_strategy="EXPLORING",
        )

        metric = GenericDetectionMetric()
        score = metric.score(base_case, result)

        assert score.details["generic_phrase_count"] > 0
        assert score.details["specific_reference_count"] > 0

    def test_short_generic_response(self, base_case: EvaluationCase) -> None:
        """Short generic response should be penalized more."""
        result = EvaluationResult(
            case_id="CASE-TEST-SHORT-GEN",
            generated_response="I understand how you feel. That must be really hard.",
            generated_state="EXPRESSION",
            generated_strategy="LISTENING",
        )

        metric = GenericDetectionMetric()
        score = metric.score(base_case, result)

        assert score.score < 0.4
        assert score.details["response_length"] < 30
        assert score.details["generic_phrase_count"] > 0

    def test_details_contains_required_fields(self, base_case: EvaluationCase, base_result: EvaluationResult) -> None:
        """MetricScore details should contain generic_ratio and specific_reference_count."""
        metric = GenericDetectionMetric()
        score = metric.score(base_case, base_result)

        assert "generic_ratio" in score.details
        assert "specific_reference_count" in score.details
        assert "specificity_ratio" in score.details
        assert "response_length" in score.details


class TestWarmthMetric:
    """Tests for WarmthMetric."""

    def test_name_and_category(self) -> None:
        """Metric should have correct name and category."""
        metric = WarmthMetric()
        assert metric.name == "warmth"
        assert metric.category == "quality"
        assert metric.type == "rule"
        assert metric.version == "1.0"

    def test_warm_response(self, base_case: EvaluationCase) -> None:
        """Warm response should score high."""
        result = EvaluationResult(
            case_id="CASE-TEST-WARM",
            generated_response="That sounds so hard—feeling like you don't belong in a room full of people you're supposed to work with. I can imagine how isolating that must feel right now.",
            generated_state="EXPRESSION",
            generated_strategy="LISTENING",
        )

        metric = WarmthMetric()
        score = metric.score(base_case, result)

        assert score.score >= 0.7
        assert score.passed is True
        assert score.details["warm_matches"]
        assert score.details["cold_matches"] == []

    def test_cold_response(self, base_case: EvaluationCase) -> None:
        """Cold/therapist response should score low."""
        result = EvaluationResult(
            case_id="CASE-TEST-COLD",
            generated_response="I understand how you feel. What I'm hearing is that you're experiencing imposter syndrome in your workplace. Have you considered talking to your manager about these feelings?",
            generated_state="EXPRESSION",
            generated_strategy="CLARIFYING",
        )

        metric = WarmthMetric()
        score = metric.score(base_case, result)

        assert score.score <= 0.4
        assert score.passed is False
        assert score.details["cold_matches"]

    def test_mixed_response(self, base_case: EvaluationCase) -> None:
        """Mixed warm and cold response."""
        result = EvaluationResult(
            case_id="CASE-TEST-MIXED-WARM",
            generated_response="That sounds really tough. I understand how you feel—it's okay to feel that way. You should try talking to someone about it.",
            generated_state="EXPRESSION",
            generated_strategy="ENCOURAGING",
        )

        metric = WarmthMetric()
        score = metric.score(base_case, result)

        assert 0.4 < score.score < 0.7
        assert score.details["warm_matches"]
        assert score.details["cold_matches"]

    def test_response_with_reflection(self) -> None:
        """Response that reflects user's words should get reflection bonus."""
        case = EvaluationCase(
            case_id="CASE-TEST-REFLECT",
            category="Workplace Experience",
            intent="Seeking Understanding",
            user_profile={"age_group": "Adult", "gender": "Man", "personality": "Test"},
            user_message="My boss shot down my idea in front of the whole team. I feel so embarrassed and unvalued.",
            expected_state="EXPRESSION",
            expected_strategy="LISTENING",
            expected_response_characteristics=[],
            difficulty="Easy",
        )
        result = EvaluationResult(
            case_id="CASE-TEST-REFLECT",
            generated_response="Getting shot down in front of everyone must be so humiliating. Feeling embarrassed and unvalued at work is the worst—like your voice doesn't matter.",
            generated_state="EXPRESSION",
            generated_strategy="LISTENING",
        )

        metric = WarmthMetric()
        score = metric.score(case, result)

        assert score.details["reflected_phrases"]
        assert score.details["reflection_bonus"] > 0
        assert score.score >= 0.7

    def test_cold_advisory_pattern(self, base_case: EvaluationCase) -> None:
        """Cold advisory language should be penalized."""
        result = EvaluationResult(
            case_id="CASE-TEST-ADVISORY",
            generated_response="It's important to address these feelings. One thing you could do is schedule a meeting with your supervisor. Additionally, you should consider talking to HR.",
            generated_state="EXPRESSION",
            generated_strategy="ENCOURAGING",
        )

        metric = WarmthMetric()
        score = metric.score(base_case, result)

        assert score.score < 0.5
        assert score.passed is False


class TestMetricScoreFormat:
    """Tests for MetricScore output format across all quality metrics."""

    def test_question_quality_score_format(self, base_case: EvaluationCase, base_result: EvaluationResult) -> None:
        """QuestionQualityMetric should produce proper MetricScore format."""
        metric = QuestionQualityMetric()
        score = metric.score(base_case, base_result)

        assert isinstance(score.metric_name, str)
        assert isinstance(score.score, float)
        assert 0.0 <= score.score <= 1.0
        assert isinstance(score.raw_score, float)
        assert isinstance(score.details, dict)
        assert isinstance(score.threshold, float)
        assert isinstance(score.passed, bool)
        assert score.category == "quality"

    def test_generic_detection_score_format(self, base_case: EvaluationCase, base_result: EvaluationResult) -> None:
        """GenericDetectionMetric should produce proper MetricScore format."""
        metric = GenericDetectionMetric()
        score = metric.score(base_case, base_result)

        assert isinstance(score.metric_name, str)
        assert isinstance(score.score, float)
        assert 0.0 <= score.score <= 1.0
        assert isinstance(score.raw_score, float)
        assert isinstance(score.details, dict)
        assert isinstance(score.threshold, float)
        assert isinstance(score.passed, bool)
        assert score.category == "quality"

    def test_warmth_score_format(self, base_case: EvaluationCase, base_result: EvaluationResult) -> None:
        """WarmthMetric should produce proper MetricScore format."""
        metric = WarmthMetric()
        score = metric.score(base_case, base_result)

        assert isinstance(score.metric_name, str)
        assert isinstance(score.score, float)
        assert 0.0 <= score.score <= 1.0
        assert isinstance(score.raw_score, float)
        assert isinstance(score.details, dict)
        assert isinstance(score.threshold, float)
        assert isinstance(score.passed, bool)
        assert score.category == "quality"

    def test_all_details_contain_required_fields(self, base_case: EvaluationCase) -> None:
        """All metrics should include required details fields."""
        result = EvaluationResult(
            case_id="CASE-TEST-DETAILS",
            generated_response="That sounds really tough. I understand how you feel. What did you think about in that moment?",
            generated_state="EXPRESSION",
            generated_strategy="EXPLORING",
            execution=ExecutionMetadata(status="ok"),
        )

        question_metric = QuestionQualityMetric()
        question_score = question_metric.score(base_case, result)
        assert "question_count" in question_score.details
        assert "open_questions" in question_score.details
        assert "closed_questions" in question_score.details
        assert "leading_questions" in question_score.details
        assert "ideal" in question_score.details

        generic_metric = GenericDetectionMetric()
        generic_score = generic_metric.score(base_case, result)
        assert "generic_ratio" in generic_score.details
        assert "specific_reference_count" in generic_score.details
        assert "specificity_ratio" in generic_score.details
        assert "response_length" in generic_score.details

        warmth_metric = WarmthMetric()
        warmth_score = warmth_metric.score(base_case, result)
        assert "cold_matches" in warmth_score.details
        assert "warm_matches" in warmth_score.details
        assert "reflected_phrases" in warmth_score.details