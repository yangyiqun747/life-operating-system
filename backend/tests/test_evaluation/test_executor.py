"""
Tests for the EvaluationExecutor.

Verifies that the executor correctly:
    - Creates sessions via HTTP
    - Sends messages to the Hope API
    - Handles single and multi-turn cases
    - Captures response data and execution metadata
    - Handles errors gracefully
"""

from __future__ import annotations

import pytest

from evaluation.runner.executor import EvaluationExecutor
from evaluation.runner.models import EvaluationCase, EvaluationResult


@pytest.fixture
def single_turn_case() -> EvaluationCase:
    """A simple single-turn evaluation case."""
    return EvaluationCase(
        case_id="CASE-TEST-SINGLE",
        category="Test",
        intent="Test",
        user_profile={"age_group": "Adult", "gender": "Woman", "personality": "Test"},
        user_message="Hello, Hope.",
        expected_state="ARRIVAL",
        expected_strategy="LISTENING",
        expected_response_characteristics=[],
        difficulty="Easy",
    )


@pytest.fixture
def multi_turn_case() -> EvaluationCase:
    """A multi-turn evaluation case with two messages."""
    return EvaluationCase(
        case_id="CASE-TEST-MULTI",
        category="Test",
        intent="Test",
        user_profile={"age_group": "Adult", "gender": "Man", "personality": "Test"},
        user_message="Hello, Hope.",
        expected_state="EXPRESSION",
        expected_strategy="EXPLORING",
        expected_response_characteristics=[],
        difficulty="Medium",
        messages=["Hello, Hope.", "I'm feeling a bit down today."],
    )


class MockAsyncClient:
    """Mock HTTP client for testing."""

    def __init__(self, responses: list[dict]) -> None:
        self._responses = responses
        self._call_count = 0
        self._requests: list[tuple[str, dict]] = []

    async def post(self, url: str, **kwargs: dict) -> MockResponse:
        self._call_count += 1
        self._requests.append((url, kwargs))

        if url == "/conversation/session":
            return MockResponse({"session_id": "test-session-123"})

        if url == "/conversation/message":
            if self._responses:
                return MockResponse(self._responses.pop(0))
            raise Exception("No more mock responses")

        return MockResponse({})

    async def aclose(self) -> None:
        pass


class MockResponse:
    """Mock HTTP response."""

    def __init__(self, data: dict) -> None:
        self._data = data

    def raise_for_status(self) -> None:
        pass

    def json(self) -> dict:
        return self._data


class TestEvaluationExecutorInitialization:
    """Tests for executor initialization."""

    def test_default_config(self) -> None:
        """Default constructor should use sensible defaults."""
        executor = EvaluationExecutor()
        assert executor._api_base_url == "http://localhost:8000/api"
        assert executor._timeout_ms == 30000
        assert executor._max_retries == 2

    def test_custom_config(self) -> None:
        """Custom configuration should be applied."""
        executor = EvaluationExecutor(
            api_base_url="http://test-server:9000/api",
            timeout_ms=15000,
            max_retries=1,
        )
        assert executor._api_base_url == "http://test-server:9000/api"
        assert executor._timeout_ms == 15000
        assert executor._max_retries == 1


class TestEvaluationExecutorExecute:
    """Tests for execute() method."""

    async def test_execute_single_turn_success(self, single_turn_case: EvaluationCase) -> None:
        """Single-turn case should execute successfully with mocked API."""
        responses = [
            {"reply": "Hello there! How can I help you today?", "state": "ARRIVAL", "strategy": "LISTENING"},
        ]
        executor = EvaluationExecutor()
        executor._client = MockAsyncClient(responses)

        result = await executor.execute(single_turn_case)

        assert result.case_id == "CASE-TEST-SINGLE"
        assert result.generated_response == "Hello there! How can I help you today?"
        assert result.generated_state == "ARRIVAL"
        assert result.generated_strategy == "LISTENING"
        assert result.execution.status == "ok"
        assert result.execution.turn_count == 1
        assert result.execution.latency_ms >= 0
        assert result.execution.error_message is None

    async def test_execute_multi_turn_success(self, multi_turn_case: EvaluationCase) -> None:
        """Multi-turn case should execute all turns with mocked API."""
        responses = [
            {"reply": "Hello! It's nice to meet you.", "state": "ARRIVAL", "strategy": "LISTENING"},
            {"reply": "I'm sorry to hear that. Want to share more?", "state": "EXPRESSION", "strategy": "EXPLORING"},
        ]
        executor = EvaluationExecutor()
        executor._client = MockAsyncClient(responses)

        result = await executor.execute(multi_turn_case)

        assert result.case_id == "CASE-TEST-MULTI"
        assert result.generated_response == "I'm sorry to hear that. Want to share more?"
        assert result.generated_state == "EXPRESSION"
        assert result.generated_strategy == "EXPLORING"
        assert result.execution.status == "ok"
        assert result.execution.turn_count == 2

    async def test_execute_session_creation_failure(self, single_turn_case: EvaluationCase) -> None:
        """Failure to create session should result in error state."""
        class FailingClient:
            async def post(self, url: str, **kwargs: dict) -> MockResponse:
                raise Exception("Connection refused")

            async def aclose(self) -> None:
                pass

        executor = EvaluationExecutor()
        executor._client = FailingClient()

        result = await executor.execute(single_turn_case)

        assert result.case_id == "CASE-TEST-SINGLE"
        assert result.generated_response == ""
        assert result.execution.status == "error"
        assert "Connection refused" in result.execution.error_message

    async def test_execute_message_send_failure(self, single_turn_case: EvaluationCase) -> None:
        """Failure to send message should result in error state."""
        class SessionSuccessClient:
            def __init__(self) -> None:
                self._sent_session = False

            async def post(self, url: str, **kwargs: dict) -> MockResponse:
                if url == "/conversation/session":
                    self._sent_session = True
                    return MockResponse({"session_id": "test-session-123"})
                raise Exception("API timeout")

            async def aclose(self) -> None:
                pass

        executor = EvaluationExecutor(max_retries=0)
        executor._client = SessionSuccessClient()

        result = await executor.execute(single_turn_case)

        assert result.execution.status == "error"
        assert "API timeout" in result.execution.error_message

    async def test_execute_empty_response_handled(self, single_turn_case: EvaluationCase) -> None:
        """Empty response from API should still produce valid result."""
        responses = [{}]
        executor = EvaluationExecutor()
        executor._client = MockAsyncClient(responses)

        result = await executor.execute(single_turn_case)

        assert result.case_id == "CASE-TEST-SINGLE"
        assert result.generated_response == ""
        assert result.generated_state == ""
        assert result.generated_strategy == ""
        assert result.execution.status == "ok"


class TestEvaluationExecutorExecuteBatch:
    """Tests for execute_batch() method."""

    async def test_execute_batch_multiple_cases(self, single_turn_case: EvaluationCase) -> None:
        """Batch execution should process all cases."""
        responses = [
            {"reply": "First response.", "state": "ARRIVAL", "strategy": "LISTENING"},
            {"reply": "Second response.", "state": "EXPRESSION", "strategy": "EXPLORING"},
        ]
        executor = EvaluationExecutor()
        executor._client = MockAsyncClient(responses)

        case2 = EvaluationCase(
            case_id="CASE-TEST-BATCH-2",
            category="Test",
            intent="Test",
            user_profile={"age_group": "Adult", "gender": "Non-binary", "personality": "Test"},
            user_message="Second message.",
            expected_state="EXPRESSION",
            expected_strategy="EXPLORING",
            expected_response_characteristics=[],
            difficulty="Easy",
        )

        results = await executor.execute_batch([single_turn_case, case2])

        assert len(results) == 2
        assert results[0].case_id == "CASE-TEST-SINGLE"
        assert results[1].case_id == "CASE-TEST-BATCH-2"
        assert results[0].generated_response == "First response."
        assert results[1].generated_response == "Second response."

    async def test_execute_batch_with_errors(self, single_turn_case: EvaluationCase) -> None:
        """Batch should continue even if one case fails."""
        responses = []
        executor = EvaluationExecutor(max_retries=0)
        executor._client = MockAsyncClient(responses)

        case2 = EvaluationCase(
            case_id="CASE-TEST-BATCH-2",
            category="Test",
            intent="Test",
            user_profile={"age_group": "Adult", "gender": "Man", "personality": "Test"},
            user_message="Second message.",
            expected_state="ARRIVAL",
            expected_strategy="LISTENING",
            expected_response_characteristics=[],
            difficulty="Easy",
        )

        results = await executor.execute_batch([single_turn_case, case2])

        assert len(results) == 2
        assert results[0].execution.status == "error"
        assert results[1].execution.status == "error"


class TestEvaluationExecutorRetry:
    """Tests for retry logic."""

    async def test_retry_on_failure(self, single_turn_case: EvaluationCase) -> None:
        """Executor should retry on transient failures."""
        class RetryClient:
            def __init__(self) -> None:
                self._attempts = 0

            async def post(self, url: str, **kwargs: dict) -> MockResponse:
                if url == "/conversation/session":
                    return MockResponse({"session_id": "test-session-123"})
                self._attempts += 1
                if self._attempts < 2:
                    raise Exception("Temporary failure")
                return MockResponse({"reply": "Final response.", "state": "ARRIVAL", "strategy": "LISTENING"})

            async def aclose(self) -> None:
                pass

        executor = EvaluationExecutor(max_retries=1)
        executor._client = RetryClient()

        result = await executor.execute(single_turn_case)

        assert result.execution.status == "ok"
        assert result.generated_response == "Final response."

    async def test_max_retries_exceeded(self, single_turn_case: EvaluationCase) -> None:
        """Executor should fail after max retries."""
        class FailingClient:
            def __init__(self) -> None:
                self._attempts = 0

            async def post(self, url: str, **kwargs: dict) -> MockResponse:
                if url == "/conversation/session":
                    return MockResponse({"session_id": "test-session-123"})
                self._attempts += 1
                raise Exception("Persistent failure")

            async def aclose(self) -> None:
                pass

        executor = EvaluationExecutor(max_retries=1)
        executor._client = FailingClient()

        result = await executor.execute(single_turn_case)

        assert result.execution.status == "error"
        assert "Persistent failure" in result.execution.error_message