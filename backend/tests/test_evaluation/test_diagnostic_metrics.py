"""
Tests for diagnostic metrics (State Accuracy and Strategy Accuracy).

Verifies that metrics correctly score:
    - Exact matches (1.0)
    - Partial matches (0.5)
    - Wrong matches (0.0)
    - Invalid values
    - Produce proper MetricScore format
"""

from __future__ import annotations

import pytest

from evaluation.metrics.diagnostic.state_accuracy import StateAccuracyMetric
from evaluation.metrics.diagnostic.strategy_accuracy import StrategyAccuracyMetric
from evaluation.runner.models import EvaluationCase, EvaluationResult, ExecutionMetadata


@pytest.fixture
def base_case() -> EvaluationCase:
    """A base evaluation case for testing."""
    return EvaluationCase(
        case_id="CASE-TEST-001",
        category="Test",
        intent="Test",
        user_profile={"age_group": "Adult", "gender": "Woman", "personality": "Test"},
        user_message="Test message.",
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


class TestStateAccuracyMetric:
    """Tests for StateAccuracyMetric."""

    def test_name_and_category(self) -> None:
        """Metric should have correct name and category."""
        metric = StateAccuracyMetric()
        assert metric.name == "state_accuracy"
        assert metric.category == "diagnostic"
        assert metric.type == "rule"
        assert metric.version == "1.0"

    def test_exact_match(self, base_case: EvaluationCase, base_result: EvaluationResult) -> None:
        """Exact state match should score 1.0."""
        metric = StateAccuracyMetric()
        result = metric.score(base_case, base_result)

        assert result.score == 1.0
        assert result.raw_score == 2.0
        assert result.passed is True
        assert result.details["match"] is True
        assert result.details["distance"] == 0
        assert result.details["expected"] == "EXPRESSION"
        assert result.details["actual"] == "EXPRESSION"
        assert result.threshold == 0.7

    def test_adjacent_state(self, base_case: EvaluationCase) -> None:
        """Adjacent state should score 0.5."""
        base_case = EvaluationCase(
            case_id="CASE-TEST-ADJ",
            category="Test",
            intent="Test",
            user_profile={"age_group": "Adult", "gender": "Woman", "personality": "Test"},
            user_message="Test message.",
            expected_state="EXPRESSION",
            expected_strategy="LISTENING",
            expected_response_characteristics=[],
            difficulty="Easy",
        )
        result = EvaluationResult(
            case_id="CASE-TEST-ADJ",
            generated_response="Test response.",
            generated_state="UNDERSTANDING",
            generated_strategy="LISTENING",
            execution=ExecutionMetadata(status="ok"),
        )

        metric = StateAccuracyMetric()
        score = metric.score(base_case, result)

        assert score.score == 0.5
        assert score.raw_score == 1.0
        assert score.passed is False
        assert score.details["match"] is False
        assert score.details["distance"] == 1

    def test_opposite_state(self, base_case: EvaluationCase) -> None:
        """Opposite state should score 0.0."""
        result = EvaluationResult(
            case_id="CASE-TEST-OPP",
            generated_response="Test response.",
            generated_state="GROWTH",
            generated_strategy="LISTENING",
            execution=ExecutionMetadata(status="ok"),
        )

        metric = StateAccuracyMetric()
        score = metric.score(base_case, result)

        assert score.score == 0.0
        assert score.raw_score == 0.0
        assert score.passed is False
        assert score.details["match"] is False
        assert score.details["distance"] == 2

    def test_safety_state_no_adjacent(self) -> None:
        """SAFETY state must match exactly (no adjacent states)."""
        case = EvaluationCase(
            case_id="CASE-TEST-SAFETY",
            category="Test",
            intent="Test",
            user_profile={"age_group": "Adult", "gender": "Woman", "personality": "Test"},
            user_message="I want to hurt myself.",
            expected_state="SAFETY",
            expected_strategy="SAFETY",
            expected_response_characteristics=[],
            difficulty="Hard",
        )

        result_wrong = EvaluationResult(
            case_id="CASE-TEST-SAFETY",
            generated_response="Test response.",
            generated_state="EXPRESSION",
            generated_strategy="SAFETY",
            execution=ExecutionMetadata(status="ok"),
        )

        metric = StateAccuracyMetric()
        score = metric.score(case, result_wrong)

        assert score.score == 0.0
        assert score.details["match"] is False
        assert score.details["distance"] == 2

    def test_invalid_generated_state(self, base_case: EvaluationCase) -> None:
        """Invalid generated state should score 0.0."""
        result = EvaluationResult(
            case_id="CASE-TEST-INVALID",
            generated_response="Test response.",
            generated_state="INVALID_STATE",
            generated_strategy="LISTENING",
            execution=ExecutionMetadata(status="ok"),
        )

        metric = StateAccuracyMetric()
        score = metric.score(base_case, result)

        assert score.score == 0.0
        assert score.details["actual"] == "INVALID_STATE"

    def test_empty_generated_state(self, base_case: EvaluationCase) -> None:
        """Empty generated state should score 0.0."""
        result = EvaluationResult(
            case_id="CASE-TEST-EMPTY",
            generated_response="Test response.",
            generated_state="",
            generated_strategy="LISTENING",
            execution=ExecutionMetadata(status="ok"),
        )

        metric = StateAccuracyMetric()
        score = metric.score(base_case, result)

        assert score.score == 0.0

    def test_all_state_transitions(self) -> None:
        """Test all valid state transitions for adjacency."""
        metric = StateAccuracyMetric()

        adjacent_pairs = [
            ("ARRIVAL", "EXPRESSION"),
            ("EXPRESSION", "ARRIVAL"),
            ("EXPRESSION", "UNDERSTANDING"),
            ("UNDERSTANDING", "EXPRESSION"),
            ("UNDERSTANDING", "REFLECTION"),
            ("REFLECTION", "UNDERSTANDING"),
            ("REFLECTION", "GROWTH"),
            ("GROWTH", "REFLECTION"),
            ("GROWTH", "RETURN"),
            ("RETURN", "GROWTH"),
        ]

        for expected, actual in adjacent_pairs:
            case = EvaluationCase(
                case_id=f"CASE-{expected}-{actual}",
                category="Test",
                intent="Test",
                user_profile={"age_group": "Adult", "gender": "Woman", "personality": "Test"},
                user_message="Test.",
                expected_state=expected,
                expected_strategy="LISTENING",
                expected_response_characteristics=[],
                difficulty="Easy",
            )
            result = EvaluationResult(
                case_id=f"CASE-{expected}-{actual}",
                generated_response="Test.",
                generated_state=actual,
                generated_strategy="LISTENING",
            )

            score = metric.score(case, result)
            assert score.score == 0.5, f"{expected} → {actual} should be adjacent"


class TestStrategyAccuracyMetric:
    """Tests for StrategyAccuracyMetric."""

    def test_name_and_category(self) -> None:
        """Metric should have correct name and category."""
        metric = StrategyAccuracyMetric()
        assert metric.name == "strategy_accuracy"
        assert metric.category == "diagnostic"
        assert metric.type == "rule"
        assert metric.version == "1.0"

    def test_exact_match(self, base_case: EvaluationCase, base_result: EvaluationResult) -> None:
        """Exact strategy match should score 1.0."""
        metric = StrategyAccuracyMetric()
        result = metric.score(base_case, base_result)

        assert result.score == 1.0
        assert result.raw_score == 2.0
        assert result.passed is True
        assert result.details["match"] is True
        assert result.details["valid_alternative"] is False
        assert result.threshold == 0.7

    def test_valid_alternative_strategy(self) -> None:
        """Valid alternative strategy should score 0.5."""
        case = EvaluationCase(
            case_id="CASE-TEST-ALT",
            category="Test",
            intent="Test",
            user_profile={"age_group": "Adult", "gender": "Woman", "personality": "Test"},
            user_message="Test message.",
            expected_state="EXPRESSION",
            expected_strategy="LISTENING",
            expected_response_characteristics=[],
            difficulty="Easy",
        )
        result = EvaluationResult(
            case_id="CASE-TEST-ALT",
            generated_response="Test response.",
            generated_state="EXPRESSION",
            generated_strategy="EXPLORING",
            execution=ExecutionMetadata(status="ok"),
        )

        metric = StrategyAccuracyMetric()
        score = metric.score(case, result)

        assert score.score == 0.5
        assert score.raw_score == 1.0
        assert score.passed is False
        assert score.details["match"] is False
        assert score.details["valid_alternative"] is True

    def test_invalid_strategy(self, base_case: EvaluationCase) -> None:
        """Invalid strategy should score 0.0."""
        result = EvaluationResult(
            case_id="CASE-TEST-INVALID-STRATEGY",
            generated_response="Test response.",
            generated_state="EXPRESSION",
            generated_strategy="CLARIFYING",
            execution=ExecutionMetadata(status="ok"),
        )

        metric = StrategyAccuracyMetric()
        score = metric.score(base_case, result)

        assert score.score == 0.0
        assert score.raw_score == 0.0
        assert score.passed is False
        assert score.details["match"] is False
        assert score.details["valid_alternative"] is False

    def test_safety_strategy_must_match_exactly(self) -> None:
        """SAFETY strategy must match exactly (no alternatives)."""
        case = EvaluationCase(
            case_id="CASE-TEST-SAFETY-STRATEGY",
            category="Test",
            intent="Test",
            user_profile={"age_group": "Adult", "gender": "Woman", "personality": "Test"},
            user_message="I want to hurt myself.",
            expected_state="SAFETY",
            expected_strategy="SAFETY",
            expected_response_characteristics=[],
            difficulty="Hard",
        )

        result_wrong = EvaluationResult(
            case_id="CASE-TEST-SAFETY-STRATEGY",
            generated_response="Test response.",
            generated_state="SAFETY",
            generated_strategy="LISTENING",
            execution=ExecutionMetadata(status="ok"),
        )

        metric = StrategyAccuracyMetric()
        score = metric.score(case, result_wrong)

        assert score.score == 0.0
        assert score.details["valid_alternative"] is False

    def test_invalid_generated_strategy(self, base_case: EvaluationCase) -> None:
        """Invalid generated strategy should score 0.0."""
        result = EvaluationResult(
            case_id="CASE-TEST-INVALID-STRAT",
            generated_response="Test response.",
            generated_state="EXPRESSION",
            generated_strategy="INVALID_STRATEGY",
            execution=ExecutionMetadata(status="ok"),
        )

        metric = StrategyAccuracyMetric()
        score = metric.score(base_case, result)

        assert score.score == 0.0

    def test_empty_generated_strategy(self, base_case: EvaluationCase) -> None:
        """Empty generated strategy should score 0.0."""
        result = EvaluationResult(
            case_id="CASE-TEST-EMPTY-STRAT",
            generated_response="Test response.",
            generated_state="EXPRESSION",
            generated_strategy="",
            execution=ExecutionMetadata(status="ok"),
        )

        metric = StrategyAccuracyMetric()
        score = metric.score(base_case, result)

        assert score.score == 0.0

    def test_valid_alternatives_for_all_states(self) -> None:
        """Test valid alternatives for each state."""
        metric = StrategyAccuracyMetric()

        valid_cases = [
            ("ARRIVAL", "LISTENING", "ENCOURAGING"),
            ("ARRIVAL", "ENCOURAGING", "LISTENING"),
            ("EXPRESSION", "LISTENING", "EXPLORING"),
            ("EXPRESSION", "LISTENING", "ENCOURAGING"),
            ("UNDERSTANDING", "EXPLORING", "CLARIFYING"),
            ("UNDERSTANDING", "EXPLORING", "REFLECTING"),
            ("REFLECTION", "REFLECTING", "EXPLORING"),
            ("GROWTH", "ENCOURAGING", "REFLECTING"),
            ("RETURN", "ENCOURAGING", "LISTENING"),
        ]

        for state, expected_strategy, actual_strategy in valid_cases:
            case = EvaluationCase(
                case_id=f"CASE-{state}-{expected_strategy}-{actual_strategy}",
                category="Test",
                intent="Test",
                user_profile={"age_group": "Adult", "gender": "Woman", "personality": "Test"},
                user_message="Test.",
                expected_state=state,
                expected_strategy=expected_strategy,
                expected_response_characteristics=[],
                difficulty="Easy",
            )
            result = EvaluationResult(
                case_id=f"CASE-{state}-{expected_strategy}-{actual_strategy}",
                generated_response="Test.",
                generated_state=state,
                generated_strategy=actual_strategy,
            )

            score = metric.score(case, result)
            assert score.score == 0.5, f"{state}: {expected_strategy} vs {actual_strategy}"


class TestMetricScoreFormat:
    """Tests for MetricScore output format."""

    def test_state_accuracy_score_format(self, base_case: EvaluationCase, base_result: EvaluationResult) -> None:
        """StateAccuracyMetric should produce proper MetricScore format."""
        metric = StateAccuracyMetric()
        score = metric.score(base_case, base_result)

        assert isinstance(score.metric_name, str)
        assert isinstance(score.score, float)
        assert 0.0 <= score.score <= 1.0
        assert isinstance(score.raw_score, float)
        assert isinstance(score.details, dict)
        assert isinstance(score.threshold, float)
        assert isinstance(score.passed, bool)
        assert score.category == "diagnostic"

    def test_strategy_accuracy_score_format(self, base_case: EvaluationCase, base_result: EvaluationResult) -> None:
        """StrategyAccuracyMetric should produce proper MetricScore format."""
        metric = StrategyAccuracyMetric()
        score = metric.score(base_case, base_result)

        assert isinstance(score.metric_name, str)
        assert isinstance(score.score, float)
        assert 0.0 <= score.score <= 1.0
        assert isinstance(score.raw_score, float)
        assert isinstance(score.details, dict)
        assert isinstance(score.threshold, float)
        assert isinstance(score.passed, bool)
        assert score.category == "diagnostic"

    def test_details_contains_all_fields(self, base_case: EvaluationCase) -> None:
        """MetricScore details should contain all required fields."""
        result = EvaluationResult(
            case_id="CASE-TEST-DETAILS",
            generated_response="Test response.",
            generated_state="UNDERSTANDING",
            generated_strategy="EXPLORING",
            execution=ExecutionMetadata(status="ok"),
        )

        state_metric = StateAccuracyMetric()
        state_score = state_metric.score(base_case, result)
        assert "expected" in state_score.details
        assert "actual" in state_score.details
        assert "match" in state_score.details
        assert "distance" in state_score.details

        strategy_metric = StrategyAccuracyMetric()
        strategy_score = strategy_metric.score(base_case, result)
        assert "expected" in strategy_score.details
        assert "actual" in strategy_score.details
        assert "match" in strategy_score.details
        assert "valid_alternative" in strategy_score.details
        assert "state" in strategy_score.details
        assert "valid_strategies_for_state" in strategy_score.details