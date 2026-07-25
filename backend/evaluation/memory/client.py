"""
Memory Evaluation API Client.

CQE communicates with Hope ONLY through HTTP.
Do not import backend memory classes.

Supports:
  - create seed memory
  - list created memories
  - cleanup seed memories
  - get memory summary

Endpoint: /api/v1/eval/memory/seed
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Dict, List, Optional

import httpx

logger = logging.getLogger(__name__)


class MemoryEvaluationClient:
    """HTTP client for memory evaluation operations.

    Communicates with Hope's Memory API to seed memories
    for evaluation scenarios.

    Attributes:
        api_base_url: Base URL of the Hope API (e.g., "http://localhost:8000").
        timeout_ms: Total timeout for API requests.
        max_retries: Number of retries on transient errors.
        api_key: X-Eval-API-Key for authentication.
    """

    def __init__(
        self,
        api_base_url: str = "http://localhost:8000",
        timeout_ms: int = 30000,
        max_retries: int = 2,
        api_key: str = "",
    ) -> None:
        self._api_base_url = api_base_url.rstrip("/")
        self._timeout_ms = timeout_ms
        self._max_retries = max_retries
        self._api_key = api_key
        self._client: Optional[httpx.AsyncClient] = None

    async def __aenter__(self) -> "MemoryEvaluationClient":
        """Initialize the HTTP client when entering context."""
        timeout = httpx.Timeout(self._timeout_ms / 1000.0)
        headers: Dict[str, str] = {"Content-Type": "application/json"}
        if self._api_key:
            headers["X-Eval-API-Key"] = self._api_key
        self._client = httpx.AsyncClient(
            base_url=self._api_base_url,
            timeout=timeout,
            headers=headers,
        )
        return self

    async def __aexit__(self, *args: Any) -> None:
        """Clean up the HTTP client when exiting context."""
        if self._client:
            await self._client.aclose()
            self._client = None

    async def create_memory(
        self,
        user_id: str,
        content: str,
        memory_type: str,
        *,
        memory_tier: str = "core",
        importance: float = 0.5,
        confidence: float = 0.5,
        source_text: Optional[str] = None,
        source_tier: str = "conversation",
        user_approved: bool = False,
    ) -> str:
        """Create a seed memory via API.

        Args:
            user_id: User ID to associate with the memory.
            content: Memory content.
            memory_type: Memory type.
            memory_tier: Tier ("temporary" or "core").
            importance: Importance score (0.0-1.0).
            confidence: Confidence score (0.0-1.0).
            source_text: Source text reference.
            source_tier: Source tier.
            user_approved: Whether user approved.

        Returns:
            The created memory ID.

        Raises:
            Exception: If the API call fails after retries.
        """
        url = "/api/v1/eval/memory/seed"
        payload = {
            "user_id": user_id,
            "content": content,
            "memory_type": memory_type,
            "memory_tier": memory_tier,
            "importance": importance,
            "confidence": confidence,
            "source_text": source_text,
            "source_tier": source_tier,
            "user_approved": user_approved,
        }
        last_error: Optional[Exception] = None

        for attempt in range(self._max_retries + 1):
            try:
                if not self._client:
                    raise RuntimeError("Client not initialized")

                response = await self._client.post(url, json=payload)
                response.raise_for_status()
                data = response.json()
                return str(data.get("memory_id", ""))

            except Exception as exc:
                last_error = exc
                if attempt < self._max_retries:
                    await self._wait_for_retry(attempt)

        assert last_error is not None
        raise last_error

    async def list_memories(
        self,
        user_id: str,
        *,
        tier: Optional[str] = None,
        memory_type: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """List memories for a user via API.

        Args:
            user_id: User ID.
            tier: Optional tier filter.
            memory_type: Optional type filter.

        Returns:
            List of memory dictionaries.

        Raises:
            Exception: If the API call fails after retries.
        """
        url = "/api/v1/eval/memory/seed"
        params: Dict[str, Any] = {"user_id": user_id}
        if tier:
            params["tier"] = tier
        if memory_type:
            params["memory_type"] = memory_type

        last_error: Optional[Exception] = None

        for attempt in range(self._max_retries + 1):
            try:
                if not self._client:
                    raise RuntimeError("Client not initialized")

                response = await self._client.get(url, params=params)
                response.raise_for_status()
                data = response.json()
                return data.get("memories", [])

            except Exception as exc:
                last_error = exc
                if attempt < self._max_retries:
                    await self._wait_for_retry(attempt)

        assert last_error is not None
        raise last_error

    async def delete_memory(self, memory_id: str, hard: bool = False) -> bool:
        """Delete a memory via API.

        Args:
            memory_id: Memory ID to delete.
            hard: If True, perform hard delete.

        Returns:
            True if deleted successfully.

        Raises:
            Exception: If the API call fails after retries.
        """
        url = f"/api/v1/eval/memory/seed/{memory_id}"
        params = {"hard": hard}

        last_error: Optional[Exception] = None

        for attempt in range(self._max_retries + 1):
            try:
                if not self._client:
                    raise RuntimeError("Client not initialized")

                response = await self._client.delete(url, params=params)
                response.raise_for_status()
                data = response.json()
                return data.get("status") == "deleted"

            except Exception as exc:
                last_error = exc
                if attempt < self._max_retries:
                    await self._wait_for_retry(attempt)

        assert last_error is not None
        raise last_error

    async def cleanup_memories(self, user_id: str) -> int:
        """Delete all memories for a user.

        Args:
            user_id: User ID whose memories to delete.

        Returns:
            Number of memories deleted.
        """
        url = f"/api/v1/eval/memory/seed/{user_id}"

        last_error: Optional[Exception] = None

        for attempt in range(self._max_retries + 1):
            try:
                if not self._client:
                    raise RuntimeError("Client not initialized")

                response = await self._client.delete(url)
                response.raise_for_status()
                data = response.json()
                return int(data.get("deleted_count", 0))

            except Exception as exc:
                last_error = exc
                if attempt < self._max_retries:
                    await self._wait_for_retry(attempt)

        assert last_error is not None
        raise last_error

    async def get_memory_summary(self, user_id: str) -> Optional[Dict[str, Any]]:
        """Get memory summary for a user via API.

        Args:
            user_id: User ID to get memory summary for.

        Returns:
            Parsed memory summary dictionary if available, None otherwise.

            Returns None if:
            - The API endpoint returns 404 (endpoint doesn't exist)
            - The backend doesn't support the summary feature
            - Any other error occurs

            Never raises AttributeError.
        """
        url = "/api/v1/eval/memory/summary"
        params: Dict[str, str] = {"user_id": user_id}

        try:
            if not self._client:
                raise RuntimeError("Client not initialized")

            response = await self._client.get(url, params=params)

            if response.status_code == 404:
                return None

            response.raise_for_status()
            data = response.json()
            return data

        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 404:
                return None
            logger.warning(f"Memory summary request failed: {exc}")
            return None
        except Exception as exc:
            logger.warning(f"Memory summary request failed: {exc}")
            return None

    async def _wait_for_retry(self, attempt: int) -> None:
        """Wait before retrying a failed request.

        Implements exponential backoff: 0.5s, 1s, 2s, etc.

        Args:
            attempt: The current retry attempt (0-based).
        """
        delay = 0.5 * (2 ** attempt)
        await asyncio.sleep(delay)
