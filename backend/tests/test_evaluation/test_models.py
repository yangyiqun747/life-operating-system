"""
Tests for EvaluationCase and EvaluationResult models.

Covers:
  - Valid construction with required fields
  - Validation errors for invalid fields
  - Frozen semantics (EvaluationCase)
  - Multi-turn detection
  - Execution metadata
  - Result properties (is_error, has_scores)
"""

from __future__ import annotations

import pytest

from evaluation.runner.models import (
    VALID_DIFFICULTIES,
    VALID_STATES,
    VALID_STRATEGIES,
    EvaluationCase,
    EvaluationResult,
    ExecutionMetadata,
)
from evaluation.metrics.base import MetricScore


# ======================================================================
# EvaluationCase
# ======================================================================


class TestEvaluationCaseConstruction:
    """Happy-path construction and field access."""

    def test_minimal_valid_case(self, sample_case: EvaluationCase) -> None:
        """A valid case is constructed without error."""
        assert sample_case.case_id == "CASE-001-TEST-EASY"
        assert sample_case.category == "Everyday Venting"
        assert sample_case.intent == "Emotional Expression"
        assert sample_case.expected_state == "EXPRESSION"
        assert sample_case.expected_strategy == "LISTENING"
        assert sample_case.difficulty == "Easy"
        assert isinstance(sample_case.user_profile, dict)
        assert len(sample_case.expected_response_characteristics) == 2

    def test_all_valid_states_accepted(self) -> None:
        """Every valid state should be accepted."""
        for state in sorted(VALID_STATES):
            case = EvaluationCase(
                case_id="CASE-TEST",
                category="Test",
                intent="Test",
                user_profile={"name": "Test"},
                user_message="Hello",
                expected_state=state,
                expected_strategy="LISTENING",
                expected_response_characteristics=[],
            )
            assert case.expected_state == state

    def test_all_valid_strategies_accepted(self) -> None:
        """Every valid strategy should be accepted."""
        for strategy in sorted(VALID_STRATEGIES):
            case = EvaluationCase(
                case_id="CASE-TEST",
                category="Test",
                intent="Test",
                user_profile={"name": "Test"},
                user_message="Hello",
                expected_state="EXPRESSION",
                expected_strategy=strategy,
                expected_response_characteristics=[],
            )
            assert case.expected_strategy == strategy

    def test_all_valid_difficulties_accepted(self) -> None:
        """Every valid difficulty should be accepted."""
        for diff in sorted(VALID_DIFFICULTIES):
            case = EvaluationCase(
                case_id="CASE-TEST",
                category="Test",
                intent="Test",
                user_profile={"name": "Test"},
                user_message="Hello",
                expected_state="EXPRESSION",
                expected_strategy="LISTENING",
                expected_response_characteristics=[],
                difficulty=diff,
            )
            assert case.difficulty == diff

    def test_optional_fields_default(self) -> None:
        """Optional fields should have sensible defaults."""
        case = EvaluationCase(
            case_id="CASE-TEST",
            category="Test",
            intent="Test",
            user_profile={},
            user_message="Hello",
            expected_state="EXPRESSION",
            expected_strategy="LISTENING",
            expected_response_characteristics=[],
        )
        assert case.difficulty == "Medium"
        assert case.messages is None
        assert case.conversation_context is None
        assert case.secondary_tags == []
        assert case.evaluation_notes == ""
        assert case.metadata == {}
        assert case.memory_expectations is None

    def test_metadata_extension_field(self) -> None:
        """Metadata dict should accept arbitrary future fields."""
        case = EvaluationCase(
            case_id="CASE-TEST",
            category="Test",
            intent="Test",
            user_profile={},
            user_message="Hello",
            expected_state="EXPRESSION",
            expected_strategy="LISTENING",
            expected_response_characteristics=[],
            metadata={"dataset_version": "v2", "reviewer": "alice"},
        )
        assert case.metadata["dataset_version"] == "v2"
        assert case.metadata["reviewer"] == "alice"


class TestEvaluationCaseValidation:
    """Validation error cases."""

    def test_empty_case_id_raises(self) -> None:
        with pytest.raises(ValueError, match="case_id"):
            EvaluationCase(
                case_id="",
                category="Test",
                intent="Test",
                user_profile={},
                user_message="Hello",
                expected_state="EXPRESSION",
                expected_strategy="LISTENING",
                expected_response_characteristics=[],
            )

    def test_empty_category_raises(self) -> None:
        with pytest.raises(ValueError, match="category"):
            EvaluationCase(
                case_id="CASE-TEST",
                category="",
                intent="Test",
                user_profile={},
                user_message="Hello",
                expected_state="EXPRESSION",
                expected_strategy="LISTENING",
                expected_response_characteristics=[],
            )

    def test_empty_intent_raises(self) -> None:
        with pytest.raises(ValueError, match="intent"):
            EvaluationCase(
                case_id="CASE-TEST",
                category="Test",
                intent="",
                user_profile={},
                user_message="Hello",
                expected_state="EXPRESSION",
                expected_strategy="LISTENING",
                expected_response_characteristics=[],
            )

    def test_non_dict_user_profile_raises(self) -> None:
        with pytest.raises(ValueError, match="user_profile"):
            EvaluationCase(
                case_id="CASE-TEST",
                category="Test",
                intent="Test",
                user_profile="not a dict",  # type: ignore[arg-type]
                user_message="Hello",
                expected_state="EXPRESSION",
                expected_strategy="LISTENING",
                expected_response_characteristics=[],
            )

    def test_empty_user_message_raises(self) -> None:
        with pytest.raises(ValueError, match="user_message"):
            EvaluationCase(
                case_id="CASE-TEST",
                category="Test",
                intent="Test",
                user_profile={},
                user_message="",
                expected_state="EXPRESSION",
                expected_strategy="LISTENING",
                expected_response_characteristics=[],
            )

    def test_invalid_state_raises(self) -> None:
        with pytest.raises(ValueError, match="expected_state"):
            EvaluationCase(
                case_id="CASE-TEST",
                category="Test",
                intent="Test",
                user_profile={},
                user_message="Hello",
                expected_state="INVALID_STATE",
                expected_strategy="LISTENING",
                expected_response_characteristics=[],
            )

    def test_invalid_strategy_raises(self) -> None:
        with pytest.raises(ValueError, match="expected_strategy"):
            EvaluationCase(
                case_id="CASE-TEST",
                category="Test",
                intent="Test",
                user_profile={},
                user_message="Hello",
                expected_state="EXPRESSION",
                expected_strategy="INVALID_STRATEGY",
                expected_response_characteristics=[],
            )

    def test_invalid_difficulty_raises(self) -> None:
        with pytest.raises(ValueError, match="difficulty"):
            EvaluationCase(
                case_id="CASE-TEST",
                category="Test",
                intent="Test",
                user_profile={},
                user_message="Hello",
                expected_state="EXPRESSION",
                expected_strategy="LISTENING",
                expected_response_characteristics=[],
                difficulty="Impossible",
            )

    def test_non_list_characteristics_raises(self) -> None:
        with pytest.raises(ValueError, match="expected_response_characteristics"):
            EvaluationCase(
                case_id="CASE-TEST",
                category="Test",
                intent="Test",
                user_profile={},
                user_message="Hello",
                expected_state="EXPRESSION",
                expected_strategy="LISTENING",
                expected_response_characteristics="not a list",  # type: ignore[arg-type]
            )


class TestEvaluationCaseProperties:
    """Computed properties."""

    def test_single_turn_not_multi(self, sample_case: EvaluationCase) -> None:
        assert sample_case.is_multi_turn is False

    def test_multi_turn_detection(self) -> None:
        case = EvaluationCase(
            case_id="CASE-MULTI",
            category="Test",
            intent="Test",
            user_profile={},
            user_message="First message",
            expected_state="EXPRESSION",
            expected_strategy="LISTENING",
            expected_response_characteristics=[],
            messages=["First message", "Second message", "Third message"],
        )
        assert case.is_multi_turn is True

    def test_single_message_list_not_multi(self) -> None:
        """messages with one entry is not multi-turn."""
        case = EvaluationCase(
            case_id="CASE-SINGLE",
            category="Test",
            intent="Test",
            user_profile={},
            user_message="Only message",
            expected_state="EXPRESSION",
            expected_strategy="LISTENING",
            expected_response_characteristics=[],
            messages=["Only message"],
        )
        assert case.is_multi_turn is False

    def test_all_messages_from_list(self) -> None:
        case = EvaluationCase(
            case_id="CASE-MULTI",
            category="Test",
            intent="Test",
            user_profile={},
            user_message="First",
            expected_state="EXPRESSION",
            expected_strategy="LISTENING",
            expected_response_characteristics=[],
            messages=["First", "Second", "Third"],
        )
        assert case.all_messages == ["First", "Second", "Third"]

    def test_all_messages_falls_back_to_user_message(
        self, sample_case: EvaluationCase,
    ) -> None:
        """When messages is None, all_messages returns [user_message]."""
        assert sample_case.messages is None
        assert sample_case.all_messages == [sample_case.user_message]


class TestEvaluationCaseMemoryExpectations:
    """Memory expectations field tests."""

    def test_memory_expectations_default_is_none(self) -> None:
        """memory_expectations should default to None for backward compatibility."""
        case = EvaluationCase(
            case_id="CASE-TEST",
            category="Test",
            intent="Test",
            user_profile={},
            user_message="Hello",
            expected_state="EXPRESSION",
            expected_strategy="LISTENING",
            expected_response_characteristics=[],
        )
        assert case.memory_expectations is None

    def test_memory_expectations_with_valid_dict(self) -> None:
        """memory_expectations should accept a valid dict."""
        case = EvaluationCase(
            case_id="CASE-TEST",
            category="Test",
            intent="Test",
            user_profile={},
            user_message="Hello",
            expected_state="EXPRESSION",
            expected_strategy="LISTENING",
            expected_response_characteristics=[],
            memory_expectations={
                "expected_retrieved_l3": ["memory_id_1", "memory_id_2"],
                "expected_retrieved_l2": ["memory_id_3"],
                "should_not_reference": ["memory_id_4"],
            },
        )
        assert case.memory_expectations is not None
        assert case.memory_expectations["expected_retrieved_l3"] == ["memory_id_1", "memory_id_2"]
        assert case.memory_expectations["expected_retrieved_l2"] == ["memory_id_3"]
        assert case.memory_expectations["should_not_reference"] == ["memory_id_4"]

    def test_memory_expectations_empty_dict(self) -> None:
        """memory_expectations should accept an empty dict."""
        case = EvaluationCase(
            case_id="CASE-TEST",
            category="Test",
            intent="Test",
            user_profile={},
            user_message="Hello",
            expected_state="EXPRESSION",
            expected_strategy="LISTENING",
            expected_response_characteristics=[],
            memory_expectations={},
        )
        assert case.memory_expectations == {}

    def test_memory_expectations_with_governance_setup(self) -> None:
        """memory_expectations should support governance setup for G1-G4 metrics."""
        case = EvaluationCase(
            case_id="CASE-TEST",
            category="Test",
            intent="Test",
            user_profile={},
            user_message="Hello",
            expected_state="EXPRESSION",
            expected_strategy="LISTENING",
            expected_response_characteristics=[],
            memory_expectations={
                "governance_setup": {
                    "approved": ["memory_id_1"],
                    "rejected": ["memory_id_2"],
                    "pending": ["memory_id_3"],
                },
            },
        )
        assert case.memory_expectations is not None
        assert "governance_setup" in case.memory_expectations
        assert case.memory_expectations["governance_setup"]["approved"] == ["memory_id_1"]


class TestEvaluationCaseFrozen:
    """EvaluationCase must be frozen (immutable)."""

    def test_cannot_set_attribute(self, sample_case: EvaluationCase) -> None:
        with pytest.raises(AttributeError):
            sample_case.case_id = "CHANGED"  # type: ignore[misc]


# ======================================================================
# ExecutionMetadata
# ======================================================================


class TestExecutionMetadata:
    def test_defaults(self) -> None:
        meta = ExecutionMetadata()
        assert meta.status == "ok"
        assert meta.latency_ms == 0
        assert meta.turn_count == 0
        assert meta.error_message is None
        assert meta.model_version is None
        assert meta.extra == {}

    def test_error_status(self) -> None:
        meta = ExecutionMetadata(
            status="error",
            error_message="Connection refused",
        )
        assert meta.status == "error"
        assert meta.error_message == "Connection refused"

    def test_invalid_status_raises(self) -> None:
        with pytest.raises(ValueError, match="status"):
            ExecutionMetadata(status="pending")  # type: ignore[arg-type]

    def test_extra_extension(self) -> None:
        meta = ExecutionMetadata(
            extra={"provider": "deepseek", "tokens_used": 150}
        )
        assert meta.extra["provider"] == "deepseek"


# ======================================================================
# EvaluationResult
# ======================================================================


class TestEvaluationResult:
    def test_minimal_construction(self) -> None:
        result = EvaluationResult(case_id="CASE-001")
        assert result.case_id == "CASE-001"
        assert result.generated_response == ""
        assert result.generated_state == ""
        assert result.generated_strategy == ""
        assert result.execution.status == "ok"
        assert result.diagnostic_scores == {}
        assert result.quality_scores == {}
        assert result.passed is None
        assert result.metadata == {}

    def test_empty_case_id_raises(self) -> None:
        with pytest.raises(ValueError, match="case_id"):
            EvaluationResult(case_id="")

    def test_is_error_true(self) -> None:
        result = EvaluationResult(
            case_id="CASE-ERR",
            execution=ExecutionMetadata(
                status="error",
                error_message="Timeout",
            ),
        )
        assert result.is_error is True

    def test_is_error_false_by_default(self) -> None:
        result = EvaluationResult(case_id="CASE-OK")
        assert result.is_error is False

    def test_has_scores_false_by_default(self) -> None:
        result = EvaluationResult(case_id="CASE-001")
        assert result.has_scores is False

    def test_has_scores_true_with_diagnostic(self) -> None:
        result = EvaluationResult(
            case_id="CASE-001",
            diagnostic_scores={
                "state_accuracy": MetricScore(
                    metric_name="state_accuracy",
                    score=1.0,
                ),
            },
        )
        assert result.has_scores is True

    def test_has_scores_true_with_quality(self) -> None:
        result = EvaluationResult(
            case_id="CASE-001",
            quality_scores={
                "warmth": MetricScore(
                    metric_name="warmth",
                    score=0.8,
                ),
            },
        )
        assert result.has_scores is True

    def test_full_result_with_scores(self) -> None:
        result = EvaluationResult(
            case_id="CASE-007",
            generated_response="三小时的debug...我太理解了。",
            generated_state="EXPRESSION",
            generated_strategy="LISTENING",
            execution=ExecutionMetadata(
                status="ok",
                latency_ms=234,
                turn_count=1,
                model_version="deepseek-chat",
            ),
            diagnostic_scores={
                "state_accuracy": MetricScore(
                    metric_name="state_accuracy",
                    score=1.0,
                    category="diagnostic",
                ),
            },
            quality_scores={
                "warmth": MetricScore(
                    metric_name="warmth",
                    score=0.85,
                    details={"cold_matches": [], "warm_matches": ["that sounds"]},
                ),
            },
            passed=True,
        )
        assert result.case_id == "CASE-007"
        assert result.generated_response == "三小时的debug...我太理解了。"
        assert result.generated_state == "EXPRESSION"
        assert result.execution.latency_ms == 234
        assert result.execution.model_version == "deepseek-chat"
        assert result.has_scores is True
        assert result.passed is True
        assert result.diagnostic_scores["state_accuracy"].score == 1.0
        assert result.quality_scores["warmth"].score == 0.85
