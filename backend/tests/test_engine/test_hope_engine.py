"""
Integration tests for the HopeEngine orchestrator.

These exercise the full pipeline:
    PersonaManager → PromptBuilder → Provider → ResponseValidator

using the real MockProvider and the real runtime prompts. They verify
that the pieces compose correctly and that the engine's boundary
contract holds:
  - Input:  message (str) + history (list[dict])
  - Output: response (str), always non-empty.
"""

from __future__ import annotations

import pytest

from engine.coordinator import HopeEngine
from engine.persona.manager import PersonaManager
from engine.prompt.builder import PromptBuilder
from engine.provider.base import LLMProvider, ProviderError
from engine.provider.mock import (
    FALLBACK_RESPONSES,
    KEYWORD_RESPONSES,
    MockProvider,
)
from engine.validator.response import ResponseValidator


# ---------------------------------------------------------------------------
# Construction
# ---------------------------------------------------------------------------


def test_hope_engine_uses_mock_provider_by_default():
    engine = HopeEngine()
    assert isinstance(engine._provider, MockProvider)


def test_hope_engine_accepts_injected_provider():
    class SpyProvider(LLMProvider):
        async def generate(self, messages, **kwargs):
            return "spy response"

    engine = HopeEngine(provider=SpyProvider())
    assert isinstance(engine._provider, SpyProvider)


# ---------------------------------------------------------------------------
# generate() — happy path with real MockProvider
# ---------------------------------------------------------------------------


async def test_generate_first_turn_returns_fallback():
    engine = HopeEngine(provider=MockProvider())
    response = await engine.generate("你好", history=[])
    assert response in FALLBACK_RESPONSES


async def test_generate_keyword_turn_returns_category_response():
    engine = HopeEngine(provider=MockProvider())
    # One prior turn so the current message is the 2nd user turn.
    history = [
        {"role": "user", "content": "之前的话"},
        {"role": "assistant", "content": "之前的回复"},
    ]
    response = await engine.generate("我很迷茫", history)
    assert response in KEYWORD_RESPONSES[0][1]


async def test_generate_returns_nonempty_string():
    engine = HopeEngine(provider=MockProvider())
    response = await engine.generate("anything", history=[])
    assert isinstance(response, str)
    assert len(response) > 0


async def test_generate_does_not_mutate_history():
    """Boundary contract: the engine must not modify the caller's history."""
    engine = HopeEngine(provider=MockProvider())
    history = [
        {"role": "user", "content": "a"},
        {"role": "assistant", "content": "b"},
    ]
    snapshot = [dict(m) for m in history]
    await engine.generate("c", history)
    assert history == snapshot
    assert len(history) == 2  # length unchanged


# ---------------------------------------------------------------------------
# generate() — provider failure fallback
# ---------------------------------------------------------------------------


class _AlwaysFailsProvider(LLMProvider):
    async def generate(self, messages, **kwargs):
        raise ProviderError("simulated network failure")


async def test_generate_returns_fallback_on_provider_error():
    engine = HopeEngine(provider=_AlwaysFailsProvider())
    response = await engine.generate("你好", history=[])
    assert isinstance(response, str)
    assert len(response) > 0  # never leave the user without a reply


class _ReturnsEmptyProvider(LLMProvider):
    async def generate(self, messages, **kwargs):
        return ""


async def test_generate_returns_fallback_on_empty_provider_response():
    engine = HopeEngine(provider=_ReturnsEmptyProvider())
    response = await engine.generate("你好", history=[])
    assert isinstance(response, str)
    assert len(response) > 0


class _ReturnsGarbageProvider(LLMProvider):
    async def generate(self, messages, **kwargs):
        return 'ab'  # shorter than MIN_LENGTH


async def test_generate_returns_fallback_on_invalid_provider_response():
    engine = HopeEngine(provider=_ReturnsGarbageProvider())
    response = await engine.generate("你好", history=[])
    # Should fall back to the safe fallback (not the garbage).
    assert response != "ab"
    assert len(response) >= 5


# ---------------------------------------------------------------------------
# End-to-end with real runtime prompts
# ---------------------------------------------------------------------------


async def test_full_pipeline_with_real_prompts(prompts_dir):
    """Wire up the real PersonaManager against the shipped prompts/ dir.

    Verifies that the runtime prompt files load cleanly and that the
    full pipeline produces a valid MockProvider response.
    """
    persona = PersonaManager(prompts_dir=prompts_dir)
    builder = PromptBuilder(persona)
    engine = HopeEngine(
        provider=MockProvider(),
        persona_manager=persona,
        prompt_builder=builder,
        validator=ResponseValidator(),
    )

    response = await engine.generate("我很迷茫，不知道未来怎么办", history=[
        {"role": "user", "content": "你好"},
        {"role": "assistant", "content": "你好呀。"},
    ])
    assert response in KEYWORD_RESPONSES[0][1]
