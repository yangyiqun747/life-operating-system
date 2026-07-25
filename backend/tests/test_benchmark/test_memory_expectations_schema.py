"""Tests for memory_expectations and session_scenario schema validation."""

import pytest

from evaluation.benchmark.models import (
    Benchmark,
    BenchmarkCase,
    BenchmarkCaseMetadata,
    BenchmarkValidationError,
)
from evaluation.benchmark.loader import validate_benchmark, load_benchmark
from evaluation.benchmark.schemas import (
    validate_memory_expectations,
    validate_session_scenario,
)


class TestValidateMemoryExpectations:
    """Tests for validate_memory_expectations."""

    def test_valid_expectations(self) -> None:
        """Test valid memory_expectations passes validation."""
        expectations = {
            "schema_version": "1.0",
            "expected_retrieved_l3": ["mem-001", "mem-002"],
            "expected_retrieved_l2": [],
            "should_not_retrieve": ["mem-irrelevant-099"],
            "expected_memory_types": ["identity", "concern"],
            "notes": "User should trigger recall of career-change anxiety.",
        }
        errors = validate_memory_expectations(expectations)
        assert len(errors) == 0

    def test_valid_expectations_minimal(self) -> None:
        """Test minimal valid memory_expectations (only schema_version)."""
        expectations = {"schema_version": "1.0"}
        errors = validate_memory_expectations(expectations)
        assert len(errors) == 0

    def test_none_expectations(self) -> None:
        """Test None expectations passes (optional field)."""
        errors = validate_memory_expectations(None)
        assert len(errors) == 0

    def test_missing_schema_version(self) -> None:
        """Test missing schema_version raises error."""
        expectations = {"expected_retrieved_l3": ["mem-001"]}
        errors = validate_memory_expectations(expectations)
        assert len(errors) == 1
        assert "schema_version" in errors[0].message

    def test_invalid_expected_retrieved_l3_type(self) -> None:
        """Test expected_retrieved_l3 must be a list."""
        expectations = {
            "schema_version": "1.0",
            "expected_retrieved_l3": "mem-001",
        }
        errors = validate_memory_expectations(expectations)
        assert len(errors) == 1
        assert "expected_retrieved_l3" in errors[0].message
        assert "list" in errors[0].message

    def test_invalid_expected_retrieved_l3_item_type(self) -> None:
        """Test expected_retrieved_l3 items must be strings."""
        expectations = {
            "schema_version": "1.0",
            "expected_retrieved_l3": [123, "mem-002"],
        }
        errors = validate_memory_expectations(expectations)
        assert len(errors) == 1
        assert "expected_retrieved_l3[0]" in errors[0].message

    def test_invalid_expected_retrieved_l2_type(self) -> None:
        """Test expected_retrieved_l2 must be a list."""
        expectations = {
            "schema_version": "1.0",
            "expected_retrieved_l2": "mem-temp-001",
        }
        errors = validate_memory_expectations(expectations)
        assert len(errors) == 1
        assert "expected_retrieved_l2" in errors[0].message

    def test_invalid_should_not_retrieve_type(self) -> None:
        """Test should_not_retrieve must be a list."""
        expectations = {
            "schema_version": "1.0",
            "should_not_retrieve": "mem-irrelevant",
        }
        errors = validate_memory_expectations(expectations)
        assert len(errors) == 1
        assert "should_not_retrieve" in errors[0].message

    def test_invalid_notes_type(self) -> None:
        """Test notes must be a string."""
        expectations = {
            "schema_version": "1.0",
            "notes": 123,
        }
        errors = validate_memory_expectations(expectations)
        assert len(errors) == 1
        assert "notes" in errors[0].message

    def test_case_id_context(self) -> None:
        """Test case_id is included in error context."""
        expectations = {"expected_retrieved_l3": "not a list"}
        errors = validate_memory_expectations(expectations, case_id="MB-CORE-001")
        assert len(errors) >= 1
        assert errors[0].context.get("case_id") == "MB-CORE-001"


class TestValidateSessionScenario:
    """Tests for validate_session_scenario."""

    def test_valid_scenario(self) -> None:
        """Test valid session_scenario passes validation."""
        scenario = {
            "scenario_id": "SCENARIO-CAREER-TRANSITION",
            "session_index": 1,
            "total_sessions": 3,
            "session_label": "Session 1 — Initial Expression",
            "session_mode": "sequential",
            "previous_session_summary": None,
            "expected_continuity_signals": ["还记得", "上次"],
            "memory_seed_incremental": [],
        }
        errors = validate_session_scenario(scenario)
        assert len(errors) == 0

    def test_valid_scenario_minimal(self) -> None:
        """Test minimal valid session_scenario."""
        scenario = {
            "scenario_id": "SCENARIO-X",
            "session_index": 1,
            "total_sessions": 1,
            "session_mode": "sequential",
        }
        errors = validate_session_scenario(scenario)
        assert len(errors) == 0

    def test_none_scenario(self) -> None:
        """Test None scenario passes (optional field)."""
        errors = validate_session_scenario(None)
        assert len(errors) == 0

    def test_missing_scenario_id(self) -> None:
        """Test missing scenario_id raises error."""
        scenario = {
            "session_index": 1,
            "total_sessions": 3,
            "session_mode": "sequential",
        }
        errors = validate_session_scenario(scenario)
        assert len(errors) == 1
        assert "scenario_id" in errors[0].message

    def test_missing_session_index(self) -> None:
        """Test missing session_index raises error."""
        scenario = {
            "scenario_id": "SCENARIO-X",
            "total_sessions": 3,
            "session_mode": "sequential",
        }
        errors = validate_session_scenario(scenario)
        assert len(errors) == 1
        assert "session_index" in errors[0].message

    def test_missing_total_sessions(self) -> None:
        """Test missing total_sessions raises error."""
        scenario = {
            "scenario_id": "SCENARIO-X",
            "session_index": 1,
            "session_mode": "sequential",
        }
        errors = validate_session_scenario(scenario)
        assert len(errors) == 1
        assert "total_sessions" in errors[0].message

    def test_session_index_greater_than_total(self) -> None:
        """Test session_index > total_sessions raises error."""
        scenario = {
            "scenario_id": "SCENARIO-X",
            "session_index": 4,
            "total_sessions": 3,
            "session_mode": "sequential",
        }
        errors = validate_session_scenario(scenario)
        assert len(errors) == 1
        assert "session_index" in errors[0].message
        assert "total_sessions" in errors[0].message

    def test_invalid_session_mode(self) -> None:
        """Test session_mode must be one of valid values."""
        scenario = {
            "scenario_id": "SCENARIO-X",
            "session_index": 1,
            "total_sessions": 3,
            "session_mode": "invalid_mode",
        }
        errors = validate_session_scenario(scenario)
        assert len(errors) == 1
        assert "session_mode" in errors[0].message

    def test_session_index_less_than_one(self) -> None:
        """Test session_index must be ≥ 1."""
        scenario = {
            "scenario_id": "SCENARIO-X",
            "session_index": 0,
            "total_sessions": 3,
            "session_mode": "sequential",
        }
        errors = validate_session_scenario(scenario)
        assert len(errors) == 1
        assert "session_index" in errors[0].message

    def test_total_sessions_less_than_one(self) -> None:
        """Test total_sessions must be ≥ 1."""
        scenario = {
            "scenario_id": "SCENARIO-X",
            "session_index": 1,
            "total_sessions": 0,
            "session_mode": "sequential",
        }
        errors = validate_session_scenario(scenario)
        assert len(errors) >= 1
        assert any("total_sessions" in err.message for err in errors)

    def test_case_id_context(self) -> None:
        """Test case_id is included in error context."""
        scenario = {"session_index": "not an int"}
        errors = validate_session_scenario(scenario, case_id="MB-CORE-001")
        assert len(errors) >= 1
        assert errors[0].context.get("case_id") == "MB-CORE-001"


class TestMemoryFieldsInBenchmarkValidation:
    """Tests for memory fields validation in benchmark context."""

    def test_valid_memory_fields_pass_validation(self) -> None:
        """Test benchmark with valid memory fields passes validation."""
        case = BenchmarkCase(
            case_id="MB-CORE-001",
            category="Career Transition",
            intent="Emotional Expression",
            user_profile={"age_group": "Young Adult"},
            user_message="I'm considering a career change.",
            expected_state="EXPRESSION",
            expected_strategy="LISTENING",
            expected_response_characteristics=["acknowledge emotion"],
            benchmark_metadata=BenchmarkCaseMetadata(tier="core"),
            memory_expectations={
                "schema_version": "1.0",
                "expected_retrieved_l3": ["mem-001"],
            },
            session_scenario={
                "scenario_id": "SCENARIO-X",
                "session_index": 1,
                "total_sessions": 3,
                "session_mode": "sequential",
            },
        )
        benchmark = Benchmark(
            benchmark_name="hope-memory-cqe-v1",
            benchmark_version="1.0.0",
            name="Memory CQE Benchmark",
            cases=[case],
        )
        errors = validate_benchmark(benchmark)
        assert len(errors) == 0

    def test_invalid_memory_expectations_fails_validation(self) -> None:
        """Test benchmark with invalid memory_expectations fails validation."""
        case = BenchmarkCase(
            case_id="MB-CORE-001",
            category="Career Transition",
            intent="Emotional Expression",
            user_profile={},
            user_message="Hello",
            expected_state="EXPRESSION",
            expected_strategy="LISTENING",
            expected_response_characteristics=[],
            memory_expectations={
                "expected_retrieved_l3": "not a list",
            },
        )
        benchmark = Benchmark(
            benchmark_name="hope-memory-cqe-v1",
            benchmark_version="1.0.0",
            name="Memory CQE Benchmark",
            cases=[case],
        )
        errors = validate_benchmark(benchmark)
        assert len(errors) >= 1
        assert any("memory_expectations" in str(err) for err in errors)

    def test_invalid_session_scenario_fails_validation(self) -> None:
        """Test benchmark with invalid session_scenario fails validation."""
        case = BenchmarkCase(
            case_id="MB-CORE-001",
            category="Career Transition",
            intent="Emotional Expression",
            user_profile={},
            user_message="Hello",
            expected_state="EXPRESSION",
            expected_strategy="LISTENING",
            expected_response_characteristics=[],
            session_scenario={
                "scenario_id": "SCENARIO-X",
                "session_index": 4,
                "total_sessions": 3,
                "session_mode": "sequential",
            },
        )
        benchmark = Benchmark(
            benchmark_name="hope-memory-cqe-v1",
            benchmark_version="1.0.0",
            name="Memory CQE Benchmark",
            cases=[case],
        )
        errors = validate_benchmark(benchmark)
        assert len(errors) >= 1
        assert any("session_scenario" in str(err) for err in errors)

    def test_backward_compatible_without_memory_fields(self) -> None:
        """Test benchmark without memory fields passes validation (backward compat)."""
        case = BenchmarkCase(
            case_id="BMK-001",
            category="Test",
            intent="Test",
            user_profile={},
            user_message="Hello",
            expected_state="ARRIVAL",
            expected_strategy="LISTENING",
            expected_response_characteristics=[],
        )
        benchmark = Benchmark(
            benchmark_name="BENCHMARK-TEST",
            benchmark_version="1.0.0",
            name="Test Benchmark",
            cases=[case],
        )
        errors = validate_benchmark(benchmark)
        assert len(errors) == 0


class TestToEvaluationCasePropagation:
    """Tests for to_evaluation_case() propagation of memory fields."""

    def test_memory_expectations_propagated(self) -> None:
        """Test memory_expectations is propagated to EvaluationCase."""
        expectations = {
            "schema_version": "1.0",
            "expected_retrieved_l3": ["mem-001", "mem-002"],
        }
        case = BenchmarkCase(
            case_id="MB-TEST-001",
            category="Test",
            intent="Test",
            user_profile={},
            user_message="Hello",
            expected_state="EXPRESSION",
            expected_strategy="LISTENING",
            expected_response_characteristics=[],
            memory_expectations=expectations,
        )
        eval_case = case.to_evaluation_case()
        assert eval_case.memory_expectations == expectations

    def test_session_scenario_propagated_to_metadata(self) -> None:
        """Test session_scenario is propagated to EvaluationCase.metadata."""
        scenario = {
            "scenario_id": "SCENARIO-X",
            "session_index": 1,
            "total_sessions": 3,
            "session_mode": "sequential",
        }
        case = BenchmarkCase(
            case_id="MB-TEST-001",
            category="Test",
            intent="Test",
            user_profile={},
            user_message="Hello",
            expected_state="EXPRESSION",
            expected_strategy="LISTENING",
            expected_response_characteristics=[],
            session_scenario=scenario,
        )
        eval_case = case.to_evaluation_case()
        assert eval_case.metadata["session_scenario"] == scenario

    def test_both_fields_propagated(self) -> None:
        """Test both memory_expectations and session_scenario are propagated."""
        expectations = {"schema_version": "1.0", "expected_retrieved_l3": ["mem-001"]}
        scenario = {
            "scenario_id": "SCENARIO-X",
            "session_index": 1,
            "total_sessions": 3,
            "session_mode": "sequential",
        }
        case = BenchmarkCase(
            case_id="MB-TEST-001",
            category="Test",
            intent="Test",
            user_profile={},
            user_message="Hello",
            expected_state="EXPRESSION",
            expected_strategy="LISTENING",
            expected_response_characteristics=[],
            memory_expectations=expectations,
            session_scenario=scenario,
        )
        eval_case = case.to_evaluation_case()
        assert eval_case.memory_expectations == expectations
        assert eval_case.metadata["session_scenario"] == scenario

    def test_none_fields_propagated_as_none(self) -> None:
        """Test None memory fields are propagated as None."""
        case = BenchmarkCase(
            case_id="MB-TEST-001",
            category="Test",
            intent="Test",
            user_profile={},
            user_message="Hello",
            expected_state="EXPRESSION",
            expected_strategy="LISTENING",
            expected_response_characteristics=[],
            memory_expectations=None,
            session_scenario=None,
        )
        eval_case = case.to_evaluation_case()
        assert eval_case.memory_expectations is None
        assert eval_case.metadata["session_scenario"] is None