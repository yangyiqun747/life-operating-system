"""
DeepSeek LLM Provider.

Calls the real DeepSeek chat-completions API (OpenAI-compatible) to
generate Hope's responses. This is the first real LLM integration —
Sprint 3.1.

Design (see docs/sprints/SPRINT_03_REAL_INTELLIGENCE.md §2):
    - Implements the existing LLMProvider ABC. No engine changes.
    - Uses a shared httpx.AsyncClient for connection pooling.
    - Maps HTTP errors to the existing ProviderError hierarchy.
    - Retries transient failures (network, 429, 5xx) with exponential
      backoff. Does NOT retry auth or bad-request errors.
    - The HopeEngine's existing fallback handles any ProviderError —
      the user always receives a warm reply.

Boundary:
    DeepSeekProvider is a pure text-in/text-out gateway. It knows
    nothing about Hope's persona, conversation state, sessions, or
    history storage. It only translates between the engine's standard
    message format and DeepSeek's HTTP API.
"""

from __future__ import annotations

import asyncio
import logging
from typing import List, Optional

import httpx

from engine.provider.base import (
    LLMProvider,
    ProviderAuthError,
    ProviderError,
    ProviderResponseError,
    ProviderUnavailableError,
)

logger = logging.getLogger(__name__)


# Default timeouts (seconds). Overridable via constructor / settings.
_DEFAULT_CONNECT_TIMEOUT = 5.0
_DEFAULT_READ_TIMEOUT = 30.0
_DEFAULT_WRITE_TIMEOUT = 5.0
_DEFAULT_POOL_TIMEOUT = 5.0

# Default retry settings.
_DEFAULT_MAX_RETRIES = 2
_BASE_BACKOFF_SECONDS = 0.5


class DeepSeekProvider(LLMProvider):
    """LLM provider that calls the DeepSeek chat-completions API.

    The provider is constructed once and reused for the lifetime of the
    HopeEngine singleton. It owns an httpx.AsyncClient for connection
    pooling; call ``aclose()`` on shutdown to release it.

    Args:
        api_key: DeepSeek API key (Bearer token). Must be non-empty.
        base_url: API base URL, e.g. ``https://api.deepseek.com/v1``.
        model: Model name, e.g. ``deepseek-chat``.
        connect_timeout: Seconds to wait for a connection.
        read_timeout: Seconds to wait for the response (LLM generation).
        write_timeout: Seconds to wait for sending the request.
        pool_timeout: Seconds to wait for a connection from the pool.
        transport: Optional httpx transport for testing (e.g.
            ``httpx.MockTransport``). If None, the default OS
            transport is used (real network).
        max_retries: Max retry attempts on transient failures
            (network errors, 429, 5xx). Default 2 -> up to 3 attempts.
        temperature: Default sampling temperature passed to the API.

    Raises:
        ProviderAuthError: If ``api_key`` is empty.
    """

    def __init__(
        self,
        api_key: str,
        *,
        base_url: str = "https://api.deepseek.com/v1",
        model: str = "deepseek-chat",
        connect_timeout: float = _DEFAULT_CONNECT_TIMEOUT,
        read_timeout: float = _DEFAULT_READ_TIMEOUT,
        write_timeout: float = _DEFAULT_WRITE_TIMEOUT,
        pool_timeout: float = _DEFAULT_POOL_TIMEOUT,
        transport: Optional[httpx.AsyncBaseTransport] = None,
        max_retries: int = _DEFAULT_MAX_RETRIES,
        temperature: float = 0.7,
    ) -> None:
        if not api_key:
            raise ProviderAuthError(
                "DeepSeekProvider requires a non-empty api_key."
            )

        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._max_retries = max(0, max_retries)
        self._temperature = temperature

        self._timeout = httpx.Timeout(
            connect=connect_timeout,
            read=read_timeout,
            write=write_timeout,
            pool=pool_timeout,
        )
        self._transport = transport

        # One shared client for the lifetime of this provider instance.
        # Connection pooling (keep-alive) makes subsequent calls faster.
        self._client = httpx.AsyncClient(
            base_url=self._base_url,
            timeout=self._timeout,
            transport=self._transport,
            headers={
                "Authorization": f"Bearer {self._api_key}",
                "Content-Type": "application/json",
            },
        )

    async def generate(
        self,
        messages: List[dict],
        *,
        max_tokens: int = 1024,
        temperature: float = 0.7,
        stop: Optional[List[str]] = None,
    ) -> str:
        """Generate a completion via DeepSeek's chat-completions API.

        Raises:
            ProviderError (or subclass): on any failure. The HopeEngine
                catches this and returns the fallback reply, so the
                user is never left without a response.
        """
        payload: dict = {
            "model": self._model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "stream": False,
            "thinking": {"type": "disabled"},
        }
        if stop:
            payload["stop"] = stop

        last_error: Optional[ProviderError] = None
        for attempt in range(self._max_retries + 1):
            try:
                response = await self._client.post(
                    "/chat/completions", json=payload
                )
            except httpx.TimeoutException as exc:
                # Connect/read/write/pool timeouts are all transient.
                last_error = ProviderUnavailableError(
                    f"DeepSeek request timed out: {exc}"
                )
                logger.warning(
                    "DeepSeek timeout (attempt %d): %s", attempt + 1, exc
                )
                if attempt < self._max_retries:
                    await self._backoff(attempt)
                    continue
                raise last_error
            except httpx.HTTPError as exc:
                # Transport errors (connection refused, DNS, etc.).
                last_error = ProviderUnavailableError(
                    f"DeepSeek transport error: {exc}"
                )
                logger.warning(
                    "DeepSeek HTTP error (attempt %d): %s", attempt + 1, exc
                )
                if attempt < self._max_retries:
                    await self._backoff(attempt)
                    continue
                raise last_error

            # Classify the HTTP status.
            if response.status_code == 200:
                return self._extract_content(response)

            error = self._classify_http_error(response)
            if isinstance(error, ProviderUnavailableError) and attempt < self._max_retries:
                # Transient — retry, honoring Retry-After if present.
                wait = self._retry_after(response, attempt)
                logger.warning(
                    "DeepSeek HTTP %d (attempt %d); retrying in %.2fs",
                    response.status_code, attempt + 1, wait,
                )
                last_error = error
                await asyncio.sleep(wait)
                continue
            # Non-retryable, or retries exhausted.
            raise error

        # Defensive: loop should always exit via return or raise.
        raise last_error or ProviderError(
            "DeepSeek generate exhausted retries with no error recorded."
        )

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _extract_content(self, response: httpx.Response) -> str:
        """Extract the assistant text from a 200 response."""
        try:
            data = response.json()
        except Exception as exc:
            raise ProviderResponseError(
                f"DeepSeek returned non-JSON body: {exc}"
            ) from exc

        choices = data.get("choices") or []
        if not choices:
            raise ProviderResponseError(
                f"DeepSeek response missing 'choices': {data!r}"
            )
        message = choices[0].get("message") or {}
        content = message.get("content")
        if not isinstance(content, str) or not content:
            raise ProviderResponseError(
                f"DeepSeek response has empty/non-string content: {data!r}"
            )

        # Log token usage for cost monitoring (not returned to engine).
        usage = data.get("usage")
        if usage:
            logger.info(
                "DeepSeek usage: prompt=%s completion=%s total=%s",
                usage.get("prompt_tokens"),
                usage.get("completion_tokens"),
                usage.get("total_tokens"),
            )
        return content

    def _classify_http_error(self, response: httpx.Response) -> ProviderError:
        """Map an HTTP error status to a ProviderError subclass."""
        status = response.status_code
        # Try to extract a helpful message from the body.
        try:
            body = response.json()
            err = (body or {}).get("error") or {}
            detail = err.get("message") or str(body)[:200]
        except Exception:
            detail = response.text[:200] if response.text else "(empty body)"

        if status in (401, 403):
            return ProviderAuthError(
                f"DeepSeek auth failed ({status}): {detail}"
            )
        if status == 429:
            return ProviderUnavailableError(
                f"DeepSeek rate limited (429): {detail}"
            )
        if 500 <= status < 600:
            return ProviderUnavailableError(
                f"DeepSeek server error ({status}): {detail}"
            )
        # 4xx (400, 404, ...) — bug, not transient.
        return ProviderResponseError(
            f"DeepSeek request error ({status}): {detail}"
        )

    async def _backoff(self, attempt: int) -> None:
        """Exponential backoff: 0.5s, 1.0s, 2.0s, ..."""
        wait = _BASE_BACKOFF_SECONDS * (2 ** attempt)
        await asyncio.sleep(wait)

    def _retry_after(self, response: httpx.Response, attempt: int) -> float:
        """Honor Retry-After header if present, else exponential backoff."""
        header = response.headers.get("Retry-After")
        if header:
            try:
                return float(header)
            except ValueError:
                pass
        return _BASE_BACKOFF_SECONDS * (2 ** attempt)

    async def aclose(self) -> None:
        """Close the underlying HTTP client. Call on application shutdown."""
        await self._client.aclose()
