"""
API Executor for the Evaluation Runner.

Implements the EXECUTE phase of the evaluation pipeline:
    1. Create conversation session with Hope API
    2. Send user messages sequentially
    3. Capture responses
    4. Return EvaluationResult

Supports session modes:
    - isolated: Each case gets a new session (default)
    - persistent: All cases share one session
    - sequential: Each case continues from the previous case's session

This module communicates with Hope purely through HTTP,
making it a true external evaluator with no direct engine imports.
"""

from __future__ import annotations

import time
from typing import Any, Dict, List, Optional

import httpx

from evaluation.runner.models import EvaluationCase, EvaluationResult, ExecutionMetadata


_VALID_SESSION_MODES = frozenset({"isolated", "persistent", "sequential"})


class EvaluationExecutor:
    """Executes evaluation cases against the Hope API.

    Creates conversation sessions, sends messages, and collects
    responses. Supports different session modes for memory evaluation.

    Attributes:
        api_base_url: Base URL of the Hope API (e.g., "http://localhost:8000/api").
        timeout_ms: Total timeout for API requests.
        max_retries: Number of retries on transient errors.
        session_mode: Session persistence mode: isolated/persistent/sequential.
        _persistent_session_id: Session ID for persistent mode.
        _sequential_session_id: Session ID for sequential mode.
    """

    def __init__(
        self,
        api_base_url: str = "http://localhost:8000/api",
        timeout_ms: int = 30000,
        max_retries: int = 2,
        session_mode: str = "isolated",
    ) -> None:
        if session_mode not in _VALID_SESSION_MODES:
            raise ValueError(
                f"session_mode '{session_mode}' is not valid. "
                f"Must be one of: {sorted(_VALID_SESSION_MODES)}"
            )

        self._api_base_url = api_base_url.rstrip("/")
        self._timeout_ms = timeout_ms
        self._max_retries = max_retries
        self._session_mode = session_mode
        self._client: Optional[httpx.AsyncClient] = None
        self._persistent_session_id: Optional[str] = None
        self._sequential_session_id: Optional[str] = None

    async def __aenter__(self) -> "EvaluationExecutor":
        """Initialize the HTTP client when entering context."""
        timeout = httpx.Timeout(self._timeout_ms / 1000.0)
        self._client = httpx.AsyncClient(
            base_url=self._api_base_url,
            timeout=timeout,
            headers={"Content-Type": "application/json"},
        )

        if self._session_mode == "persistent":
            self._persistent_session_id = await self._create_session()

        return self

    async def __aexit__(self, *args: Any) -> None:
        """Clean up the HTTP client when exiting context."""
        if self._client:
            await self._client.aclose()
            self._client = None

    async def execute(self, case: EvaluationCase) -> EvaluationResult:
        """Execute a single evaluation case against the Hope API.

        Args:
            case: The evaluation case to execute.

        Returns:
            EvaluationResult containing the response, timing, and any errors.
        """
        start_time = time.perf_counter()
        session_id: Optional[str] = None
        error_message: Optional[str] = None
        turn_count = 0
        generated_response = ""
        generated_state = ""
        generated_strategy = ""
        memory_context: Optional[Dict[str, Any]] = None

        try:
            session_id = await self._get_or_create_session()

            for message in case.all_messages:
                response_data = await self._send_message(session_id, message)
                generated_response = response_data.get("reply", "")
                generated_state = response_data.get("state", "")
                generated_strategy = response_data.get("strategy", "")
                memory_context = response_data.get("memory_context")
                turn_count += 1

            if self._session_mode == "sequential":
                self._sequential_session_id = session_id

        except Exception as exc:
            error_message = str(exc)

        end_time = time.perf_counter()
        latency_ms = int((end_time - start_time) * 1000)

        status = "error" if error_message else "ok"
        execution = ExecutionMetadata(
            status=status,
            latency_ms=latency_ms,
            turn_count=turn_count,
            error_message=error_message,
        )

        session_metadata: Optional[Dict[str, Any]] = None
        if session_id:
            session_metadata = {
                "session_id": session_id,
                "session_mode": self._session_mode,
            }

        return EvaluationResult(
            case_id=case.case_id,
            generated_response=generated_response,
            generated_state=generated_state,
            generated_strategy=generated_strategy,
            execution=execution,
            memory_context=memory_context,
            session_metadata=session_metadata,
        )

    async def execute_batch(self, cases: List[EvaluationCase]) -> List[EvaluationResult]:
        """Execute a batch of evaluation cases.

        Session mode behavior:
            - isolated: Each case gets a new session
            - persistent: All cases share one session (created in __aenter__)
            - sequential: Each case continues from the previous case's session

        Args:
            cases: List of evaluation cases to execute.

        Returns:
            List of EvaluationResults in the same order as the input cases.
        """
        results: List[EvaluationResult] = []
        for case in cases:
            result = await self.execute(case)
            results.append(result)
        return results

    async def _get_or_create_session(self) -> str:
        """Get or create a session based on the session mode.

        Returns:
            session_id for the session to use.
        """
        if self._session_mode == "persistent":
            if self._persistent_session_id:
                return self._persistent_session_id
            return await self._create_session()

        if self._session_mode == "sequential":
            if self._sequential_session_id:
                return self._sequential_session_id
            return await self._create_session()

        return await self._create_session()

    async def _create_session(self) -> str:
        """Create a new conversation session with the Hope API.

        Returns:
            session_id for the new session.

        Raises:
            Exception: If the session creation fails after retries.
        """
        url = "/conversation/session"
        last_error: Optional[Exception] = None

        for attempt in range(self._max_retries + 1):
            try:
                if not self._client:
                    raise RuntimeError("Executor not initialized")

                response = await self._client.post(url)
                response.raise_for_status()
                data = response.json()
                return str(data.get("session_id", ""))

            except Exception as exc:
                last_error = exc
                if attempt < self._max_retries:
                    await self._wait_for_retry(attempt)

        assert last_error is not None
        raise last_error

    async def _send_message(self, session_id: str, message: str) -> Dict[str, Any]:
        """Send a message to Hope and return the response data.

        Args:
            session_id: The active conversation session ID.
            message: The user message to send.

        Returns:
            Dictionary containing the API response data.

        Raises:
            Exception: If the message sending fails after retries.
        """
        url = "/conversation/message"
        payload = {"session_id": session_id, "message": message}
        last_error: Optional[Exception] = None

        for attempt in range(self._max_retries + 1):
            try:
                if not self._client:
                    raise RuntimeError("Executor not initialized")

                response = await self._client.post(url, json=payload)
                response.raise_for_status()
                return response.json()

            except Exception as exc:
                last_error = exc
                if attempt < self._max_retries:
                    await self._wait_for_retry(attempt)

        assert last_error is not None
        raise last_error

    async def _wait_for_retry(self, attempt: int) -> None:
        """Wait before retrying a failed request.

        Implements exponential backoff: 0.5s, 1s, 2s, etc.

        Args:
            attempt: The current retry attempt (0-based).
        """
        import asyncio

        delay = 0.5 * (2 ** attempt)
        await asyncio.sleep(delay)
