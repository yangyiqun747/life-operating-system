"""
Tests for DeepSeekProvider.

Uses httpx.MockTransport to simulate DeepSeek API responses without
making real network calls. Every test creates a provider with a mock
transport and closes it afterward via the ``_provider()`` context
manager.

Covers (per Sprint 3.1 requirements):
  1. successful generation
  2. authentication failure (401)
  3. timeout
  4. provider fallback (HopeEngine returns fallback when DeepSeek fails)

Plus additional coverage:
  - interface conformance
  - request payload correctness (model, messages, auth header)
  - retry-then-success on transient 500
  - retry exhaustion on persistent 500
  - rate limit (429) handling
  - bad request (400) — no retry
  - malformed / empty response body
  - construction validation (empty API key)
"""

from __future__ import annotations

import json
from contextlib import asynccontextmanager
from typing import List

import httpx
import pytest

from engine.coordinator import HopeEngine, _PROVIDER_FAILURE_FALLBACK
from engine.prompt.builder import PromptBuilder
from engine.provider.base import (
    LLMProvider,
    ProviderAuthError,
    ProviderResponseError,
    ProviderUnavailableError,
)
from engine.provider.deepseek import DeepSeekProvider


# ---------------------------------------------------------------------------
# Test helpers
# ---------------------------------------------------------------------------

# A response long enough to pass the ResponseValidator (MIN_LENGTH = 5).
_SUCCESS_CONTENT = "我在听。你愿意多说一点吗？"

_MESSAGES: List[dict] = [
    {"role": "system", "content": "You are Hope."},
    {"role": "user", "content": "我很迷茫"},
]


@asynccontextmanager
async def _provider(handler, *, max_retries=0, **kwargs):
    """Create a DeepSeekProvider with a mock transport; auto-close after."""
    p = DeepSeekProvider(
        api_key="test-key",
        transport=httpx.MockTransport(handler),
        max_retries=max_retries,
        **kwargs,
    )
    try:
        yield p
    finally:
        await p.aclose()


# --- Mock transport handlers (each receives an httpx.Request) ---

def _success_handler(request):
    return httpx.Response(200, json={
        "choices": [{"message": {"role": "assistant", "content": _SUCCESS_CONTENT}}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
    })


def _auth_error_handler(request):
    return httpx.Response(401, json={"error": {"message": "Invalid API key"}})


def _timeout_handler(request):
    raise httpx.ReadTimeout("read timed out", request=request)


def _server_error_handler(request):
    return httpx.Response(500, json={"error": {"message": "Internal server error"}})


def _rate_limit_handler(request):
    return httpx.Response(
        429,
        json={"error": {"message": "Rate limited"}},
        headers={"Retry-After": "0"},
    )


def _bad_request_handler(request):
    return httpx.Response(400, json={"error": {"message": "Bad request"}})


def _malformed_body_handler(request):
    return httpx.Response(200, text="this is not json")


def _empty_content_handler(request):
    return httpx.Response(200, json={"choices": [{"message": {"content": ""}}]})


def _make_retry_then_success_handler():
    """Return (handler, state) — fails once with 500, then succeeds."""
    state = {"count": 0}

    def handler(request):
        state["count"] += 1
        if state["count"] == 1:
            return _server_error_handler(request)
        return _success_handler(request)

    return handler, state


# ---------------------------------------------------------------------------
# 1. Interface conformance
# ---------------------------------------------------------------------------


def test_deepseek_provider_is_an_llm_provider():
    """DeepSeekProvider must implement the LLMProvider ABC."""
    assert issubclass(DeepSeekProvider, LLMProvider)


# ---------------------------------------------------------------------------
# 2. Successful generation
# ---------------------------------------------------------------------------


async def test_successful_generation():
    """A 200 response with valid content must return the content string."""
    async with _provider(_success_handler) as provider:
        response = await provider.generate(_MESSAGES)
    assert response == _SUCCESS_CONTENT


async def test_request_includes_model_messages_and_params():
    """The POST body must carry model, messages, max_tokens, temperature."""
    captured = {}

    def handler(request):
        captured["body"] = json.loads(request.content)
        return _success_handler(request)

    async with _provider(handler) as provider:
        await provider.generate(_MESSAGES, max_tokens=512, temperature=0.5)

    assert captured["body"]["model"] == "deepseek-chat"
    assert captured["body"]["messages"] == _MESSAGES
    assert captured["body"]["max_tokens"] == 512
    assert captured["body"]["temperature"] == 0.5
    assert captured["body"]["stream"] is False


async def test_authorization_header_is_bearer_token():
    """The API key must be sent as ``Bearer <key>``."""
    captured = {}

    def handler(request):
        captured["auth"] = request.headers.get("authorization")
        return _success_handler(request)

    async with _provider(handler) as provider:
        await provider.generate(_MESSAGES)

    assert captured["auth"] == "Bearer test-key"


# ---------------------------------------------------------------------------
# 3. Authentication failure (401)
# ---------------------------------------------------------------------------


async def test_auth_failure_raises_provider_auth_error():
    """A 401 response must raise ProviderAuthError."""
    async with _provider(_auth_error_handler) as provider:
        with pytest.raises(ProviderAuthError):
            await provider.generate(_MESSAGES)


async def test_auth_failure_does_not_retry():
    """401 is non-transient — must not be retried."""
    state = {"count": 0}

    def handler(request):
        state["count"] += 1
        return _auth_error_handler(request)

    async with _provider(handler, max_retries=2) as provider:
        with pytest.raises(ProviderAuthError):
            await provider.generate(_MESSAGES)

    assert state["count"] == 1  # exactly one attempt, no retries


# ---------------------------------------------------------------------------
# 4. Timeout
# ---------------------------------------------------------------------------


async def test_timeout_raises_provider_unavailable_error():
    """A read timeout must raise ProviderUnavailableError (transient)."""
    async with _provider(_timeout_handler) as provider:
        with pytest.raises(ProviderUnavailableError):
            await provider.generate(_MESSAGES)


async def test_timeout_is_retried_then_raises(monkeypatch):
    """Timeouts are transient — retried up to max_retries, then raised."""
    monkeypatch.setattr(
        "engine.provider.deepseek._BASE_BACKOFF_SECONDS", 0.0
    )
    state = {"count": 0}

    def handler(request):
        state["count"] += 1
        return _timeout_handler(request)

    async with _provider(handler, max_retries=2) as provider:
        with pytest.raises(ProviderUnavailableError):
            await provider.generate(_MESSAGES)

    assert state["count"] == 3  # initial attempt + 2 retries


# ---------------------------------------------------------------------------
# 5. Provider fallback (HopeEngine integration)
# ---------------------------------------------------------------------------


async def test_engine_returns_fallback_when_deepseek_fails(fake_persona_manager):
    """When DeepSeekProvider raises, HopeEngine returns the fallback string."""
    async with _provider(_server_error_handler, max_retries=0) as provider:
        engine = HopeEngine(
            provider=provider,
            persona_manager=fake_persona_manager,
            prompt_builder=PromptBuilder(fake_persona_manager),
        )
        response = await engine.generate("你好", history=[])

    assert response == _PROVIDER_FAILURE_FALLBACK


async def test_engine_returns_fallback_on_timeout(fake_persona_manager):
    """A timeout must also trigger the engine's fallback — never an error."""
    async with _provider(_timeout_handler, max_retries=0) as provider:
        engine = HopeEngine(
            provider=provider,
            persona_manager=fake_persona_manager,
            prompt_builder=PromptBuilder(fake_persona_manager),
        )
        response = await engine.generate("你好", history=[])

    assert response == _PROVIDER_FAILURE_FALLBACK


async def test_engine_returns_real_response_on_deepseek_success(fake_persona_manager):
    """When DeepSeek succeeds, the engine returns the real LLM response
    (after validation)."""
    async with _provider(_success_handler) as provider:
        engine = HopeEngine(
            provider=provider,
            persona_manager=fake_persona_manager,
            prompt_builder=PromptBuilder(fake_persona_manager),
        )
        response = await engine.generate("你好", history=[])

    assert response == _SUCCESS_CONTENT


# ---------------------------------------------------------------------------
# 6. Retry behavior
# ---------------------------------------------------------------------------


async def test_retry_then_success_on_transient_500(monkeypatch):
    """A transient 500 should be retried; the second attempt succeeds."""
    monkeypatch.setattr(
        "engine.provider.deepseek._BASE_BACKOFF_SECONDS", 0.0
    )
    handler, state = _make_retry_then_success_handler()

    async with _provider(handler, max_retries=2) as provider:
        response = await provider.generate(_MESSAGES)

    assert response == _SUCCESS_CONTENT
    assert state["count"] == 2  # first failed, second succeeded


async def test_retry_exhaustion_on_persistent_500(monkeypatch):
    """When all retries are exhausted, ProviderUnavailableError is raised."""
    monkeypatch.setattr(
        "engine.provider.deepseek._BASE_BACKOFF_SECONDS", 0.0
    )
    state = {"count": 0}

    def handler(request):
        state["count"] += 1
        return _server_error_handler(request)

    async with _provider(handler, max_retries=2) as provider:
        with pytest.raises(ProviderUnavailableError):
            await provider.generate(_MESSAGES)

    assert state["count"] == 3  # initial + 2 retries


async def test_rate_limit_429_is_retried(monkeypatch):
    """429 is transient — retried until success or exhaustion."""
    monkeypatch.setattr(
        "engine.provider.deepseek._BASE_BACKOFF_SECONDS", 0.0
    )
    state = {"count": 0}

    def handler(request):
        state["count"] += 1
        if state["count"] < 3:
            return _rate_limit_handler(request)
        return _success_handler(request)

    async with _provider(handler, max_retries=2) as provider:
        response = await provider.generate(_MESSAGES)

    assert response == _SUCCESS_CONTENT
    assert state["count"] == 3  # two 429s, then success


# ---------------------------------------------------------------------------
# 7. Non-retryable & malformed-response errors
# ---------------------------------------------------------------------------


async def test_bad_request_400_does_not_retry():
    """400 is non-transient — must not retry, raises ProviderResponseError."""
    state = {"count": 0}

    def handler(request):
        state["count"] += 1
        return _bad_request_handler(request)

    async with _provider(handler, max_retries=2) as provider:
        with pytest.raises(ProviderResponseError):
            await provider.generate(_MESSAGES)

    assert state["count"] == 1


async def test_malformed_response_body_raises_response_error():
    """A 200 with non-JSON body must raise ProviderResponseError."""
    async with _provider(_malformed_body_handler) as provider:
        with pytest.raises(ProviderResponseError):
            await provider.generate(_MESSAGES)


async def test_empty_content_raises_response_error():
    """A 200 with empty content string must raise ProviderResponseError."""
    async with _provider(_empty_content_handler) as provider:
        with pytest.raises(ProviderResponseError):
            await provider.generate(_MESSAGES)


# ---------------------------------------------------------------------------
# 8. Construction validation
# ---------------------------------------------------------------------------


def test_empty_api_key_raises_auth_error():
    """An empty API key must fail at construction, not at first call."""
    with pytest.raises(ProviderAuthError):
        DeepSeekProvider(api_key="")


async def test_base_url_trailing_slash_is_stripped():
    async with _provider(_success_handler, base_url="https://api.deepseek.com/v1/") as provider:
        assert provider._base_url == "https://api.deepseek.com/v1"
