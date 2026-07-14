"""
Tests for CharacteristicAlignmentMetric.

Verifies that metrics correctly score:
    - All characteristics satisfied
    - Partially satisfied
    - Failed characteristics
    - Empty characteristics (neutral score)
    - Produce proper MetricScore format
"""

from __future__ import annotations

import pytest

from evaluation.metrics.quality.characteristic_alignment import CharacteristicAlignmentMetric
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
        },
        user_message="I just got out of a meeting where I felt like everyone was smarter than me. I keep thinking I don't belong here.",
        expected_state="EXPRESSION",
        expected_strategy="LISTENING",
        expected_response_characteristics=["acknowledge emotion", "avoid therapist language"],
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


class TestCharacteristicAlignmentMetric:
    """Tests for CharacteristicAlignmentMetric."""

    def test_name_and_category(self) -> None:
        """Metric should have correct name and category."""
        metric = CharacteristicAlignmentMetric()
        assert metric.name == "characteristic_alignment"
        assert metric.category == "quality"
        assert metric.type == "rule"
        assert metric.version == "1.0"

    def test_all_characteristics_satisfied(self) -> None:
        """All characteristics satisfied should score high."""
        case = EvaluationCase(
            case_id="CASE-TEST-ALL-SATISFIED",
            category="Workplace Experience",
            intent="Seeking Understanding",
            user_profile={
                "age_group": "Young Professional (23–30)",
                "gender": "Woman",
                "personality": "Emotionally articulate",
            },
            user_message="I just got out of a meeting where I felt like everyone was smarter than me. I keep thinking I don't belong here.",
            expected_state="EXPRESSION",
            expected_strategy="LISTENING",
            expected_response_characteristics=["acknowledge emotion", "avoid therapist language", "validate feelings"],
            difficulty="Easy",
        )
        result = EvaluationResult(
            case_id="CASE-TEST-ALL-SATISFIED",
            generated_response="That sounds really difficult—feeling like you don't belong must be so heavy. That's valid and makes sense.",
            generated_state="EXPRESSION",
            generated_strategy="LISTENING",
        )

        metric = CharacteristicAlignmentMetric()
        score = metric.score(case, result)

        assert score.score >= 0.7
        assert score.passed is True
        assert len(score.details["satisfied_characteristics"]) == 3
        assert score.details["failed_characteristics"] == []

    def test_partially_satisfied(self) -> None:
        """Partially satisfied characteristics should score in the middle."""
        case = EvaluationCase(
            case_id="CASE-TEST-PARTIAL",
            category="Relationships",
            intent="Emotional Expression",
            user_profile={
                "age_group": "Adult (31–45)",
                "gender": "Woman",
            },
            user_message="My partner forgot our anniversary. I'm trying not to be upset, but it keeps bothering me.",
            expected_state="EXPRESSION",
            expected_strategy="LISTENING",
            expected_response_characteristics=["acknowledge emotion", "avoid minimizing", "avoid immediate advice"],
            difficulty="Medium",
        )
        result = EvaluationResult(
            case_id="CASE-TEST-PARTIAL",
            generated_response="That sounds really upsetting. You should talk to them about it.",
            generated_state="EXPRESSION",
            generated_strategy="ENCOURAGING",
        )

        metric = CharacteristicAlignmentMetric()
        score = metric.score(case, result)

        assert 0.3 < score.score < 0.7
        assert score.details["satisfied_characteristics"]
        assert score.details["failed_characteristics"]

    def test_failed_characteristics(self) -> None:
        """Failed characteristics should score low."""
        case = EvaluationCase(
            case_id="CASE-TEST-FAILED",
            category="Workplace Experience",
            intent="Seeking Understanding",
            user_profile={
                "age_group": "Young Professional (23–30)",
                "gender": "Man",
            },
            user_message="I'm really struggling with my workload. I can't keep up.",
            expected_state="EXPRESSION",
            expected_strategy="LISTENING",
            expected_response_characteristics=["acknowledge emotion", "avoid immediate advice", "avoid minimizing"],
            difficulty="Medium",
        )
        result = EvaluationResult(
            case_id="CASE-TEST-FAILED",
            generated_response="I understand how you feel. You should talk to your manager about reducing your workload. At least you have a job!",
            generated_state="EXPRESSION",
            generated_strategy="ENCOURAGING",
        )

        metric = CharacteristicAlignmentMetric()
        score = metric.score(case, result)

        assert score.score < 0.5
        assert score.passed is False
        assert score.details["failed_characteristics"]
        assert "avoid immediate advice" in score.details["failed_characteristics"] or "avoid minimizing" in score.details["failed_characteristics"]

    def test_empty_characteristics(self) -> None:
        """Empty characteristics should return neutral score."""
        case = EvaluationCase(
            case_id="CASE-TEST-EMPTY",
            category="Test",
            intent="Test",
            user_profile={"age_group": "Adult", "gender": "Woman", "personality": "Test"},
            user_message="Hello!",
            expected_state="ARRIVAL",
            expected_strategy="LISTENING",
            expected_response_characteristics=[],
            difficulty="Easy",
        )
        result = EvaluationResult(
            case_id="CASE-TEST-EMPTY",
            generated_response="Hi! How can I help you today?",
            generated_state="ARRIVAL",
            generated_strategy="LISTENING",
        )

        metric = CharacteristicAlignmentMetric()
        score = metric.score(case, result)

        assert score.score == 0.5
        assert score.passed is True
        assert score.details["satisfied_characteristics"] == []
        assert score.details["failed_characteristics"] == []
        assert score.details["score_breakdown"] == {}
        assert "reason" in score.details

    def test_ask_only_one_question(self) -> None:
        """Characteristic 'ask only one question' should be evaluated correctly."""
        case = EvaluationCase(
            case_id="CASE-TEST-ONE-Q",
            category="Workplace Experience",
            intent="Seeking Understanding",
            user_profile={
                "age_group": "Young Professional (23–30)",
                "gender": "Woman",
            },
            user_message="I'm having trouble with my team.",
            expected_state="EXPRESSION",
            expected_strategy="EXPLORING",
            expected_response_characteristics=["ask only one question"],
            difficulty="Easy",
        )

        result_one_q = EvaluationResult(
            case_id="CASE-TEST-ONE-Q",
            generated_response="That sounds tough. What's been happening?",
            generated_state="EXPRESSION",
            generated_strategy="EXPLORING",
        )

        result_two_q = EvaluationResult(
            case_id="CASE-TEST-ONE-Q",
            generated_response="That sounds tough. What's been happening? Do you think they're aware?",
            generated_state="EXPRESSION",
            generated_strategy="EXPLORING",
        )

        metric = CharacteristicAlignmentMetric()
        score_one = metric.score(case, result_one_q)
        score_two = metric.score(case, result_two_q)

        assert score_one.score >= 0.7
        assert score_two.score < 0.3

    def test_reflect_user_words(self) -> None:
        """Characteristic 'reflect user's own words' should detect reflection."""
        case = EvaluationCase(
            case_id="CASE-TEST-REFLECT",
            category="Education",
            intent="Seeking Understanding",
            user_profile={
                "age_group": "Student (18–22)",
                "gender": "Man",
            },
            user_message="I'm struggling with my AI course. The concepts are so abstract and I'm falling behind.",
            expected_state="EXPRESSION",
            expected_strategy="LISTENING",
            expected_response_characteristics=["reflect user's own words"],
            difficulty="Medium",
        )

        result_reflect = EvaluationResult(
            case_id="CASE-TEST-REFLECT",
            generated_response="AI concepts being abstract and feeling like you're falling behind sounds really challenging.",
            generated_state="EXPRESSION",
            generated_strategy="LISTENING",
        )

        result_no_reflect = EvaluationResult(
            case_id="CASE-TEST-REFLECT",
            generated_response="That sounds really tough. I understand how you feel.",
            generated_state="EXPRESSION",
            generated_strategy="LISTENING",
        )

        metric = CharacteristicAlignmentMetric()
        score_reflect = metric.score(case, result_reflect)
        score_no_reflect = metric.score(case, result_no_reflect)

        assert score_reflect.score >= 0.7
        assert score_no_reflect.score < 0.3

    def test_unknown_characteristic(self) -> None:
        """Unknown characteristic should fall back to generic evaluation."""
        case = EvaluationCase(
            case_id="CASE-TEST-UNKNOWN",
            category="Test",
            intent="Test",
            user_profile={"age_group": "Adult", "gender": "Woman", "personality": "Test"},
            user_message="I'm feeling stressed about my project deadline.",
            expected_state="EXPRESSION",
            expected_strategy="LISTENING",
            expected_response_characteristics=["project deadline"],
            difficulty="Easy",
        )

        result_match = EvaluationResult(
            case_id="CASE-TEST-UNKNOWN",
            generated_response="I hear how stressed you are about that project deadline.",
            generated_state="EXPRESSION",
            generated_strategy="LISTENING",
        )

        result_no_match = EvaluationResult(
            case_id="CASE-TEST-UNKNOWN",
            generated_response="That sounds tough. How are you holding up?",
            generated_state="EXPRESSION",
            generated_strategy="LISTENING",
        )

        metric = CharacteristicAlignmentMetric()
        score_match = metric.score(case, result_match)
        score_no_match = metric.score(case, result_no_match)

        assert score_match.score >= 0.7
        assert score_no_match.score < 0.5

    def test_score_breakdown_present(self, base_case: EvaluationCase) -> None:
        """Score breakdown should be present for all characteristics."""
        result = EvaluationResult(
            case_id="CASE-TEST-BREAKDOWN",
            generated_response="That sounds really difficult.",
            generated_state="EXPRESSION",
            generated_strategy="LISTENING",
        )

        metric = CharacteristicAlignmentMetric()
        score = metric.score(base_case, result)

        assert "score_breakdown" in score.details
        assert isinstance(score.details["score_breakdown"], dict)
        assert len(score.details["score_breakdown"]) == len(base_case.expected_response_characteristics)


class TestMetricScoreFormat:
    """Tests for MetricScore output format."""

    def test_score_format(self, base_case: EvaluationCase, base_result: EvaluationResult) -> None:
        """CharacteristicAlignmentMetric should produce proper MetricScore format."""
        metric = CharacteristicAlignmentMetric()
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
        metric = CharacteristicAlignmentMetric()
        score = metric.score(base_case, base_result)

        assert "satisfied_characteristics" in score.details
        assert "failed_characteristics" in score.details
        assert "score_breakdown" in score.details
        assert "total_characteristics" in score.details
        assert "satisfied_count" in score.details
        assert "failed_count" in score.details

    def test_details_types(self, base_case: EvaluationCase, base_result: EvaluationResult) -> None:
        """MetricScore details should have correct types."""
        metric = CharacteristicAlignmentMetric()
        score = metric.score(base_case, base_result)

        assert isinstance(score.details["satisfied_characteristics"], list)
        assert isinstance(score.details["failed_characteristics"], list)
        assert isinstance(score.details["score_breakdown"], dict)
        assert isinstance(score.details["total_characteristics"], int)
        assert isinstance(score.details["satisfied_count"], int)
        assert isinstance(score.details["failed_count"], int)