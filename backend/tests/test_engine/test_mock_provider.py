"""
Tests for MockProvider.

These are the most important tests for Sprint 2's "behavior preservation"
contract: the user must receive the same style of responses after the
refactor. We assert that MockProvider reproduces the Sprint 1 selection
rule exactly:

  - First user turn  → a random FALLBACK_RESPONSES entry.
  - Subsequent turns → first matching keyword category, else a fallback.

The response data is migrated verbatim from conversation_service.py, so
these tests also pin the wording.
"""

from __future__ import annotations

import pytest

from engine.provider.base import LLMProvider
from engine.provider.mock import (
    FALLBACK_RESPONSES,
    KEYWORD_RESPONSES,
    MockProvider,
    _select_mock_response,
)


# ---------------------------------------------------------------------------
# Interface conformance
# ---------------------------------------------------------------------------


def test_mock_provider_is_an_llm_provider():
    assert isinstance(MockProvider(), LLMProvider)


# ---------------------------------------------------------------------------
# _select_mock_response behavior (Sprint 1 parity)
# ---------------------------------------------------------------------------


def test_first_message_returns_a_fallback():
    """history_length <= 1 must yield a fallback, regardless of keywords."""
    # Even if the message contains a keyword, the first turn is a fallback.
    msg = "我很迷茫"
    response = _select_mock_response(msg, history_length=1)
    assert response in FALLBACK_RESPONSES


def test_first_message_with_zero_history_returns_a_fallback():
    response = _select_mock_response("anything", history_length=0)
    assert response in FALLBACK_RESPONSES


@pytest.mark.parametrize("keyword,expected_responses", [
    ("迷茫", KEYWORD_RESPONSES[0][1]),       # Direction / Confusion
    ("焦虑", KEYWORD_RESPONSES[1][1]),       # Pressure / Anxiety
    ("失败", KEYWORD_RESPONSES[2][1]),       # Self-doubt / Failure
    ("成长", KEYWORD_RESPONSES[3][1]),       # Effort / Growth
    ("你好", KEYWORD_RESPONSES[4][1]),       # Greeting / Opening
])
def test_keyword_matching_on_subsequent_turn(keyword, expected_responses):
    """On turn 2+, a matching keyword must return a response from its category."""
    response = _select_mock_response(f"我最近{keyword}", history_length=3)
    assert response in expected_responses


def test_no_keyword_match_returns_fallback_on_subsequent_turn():
    response = _select_mock_response("今天天气不错", history_length=3)
    assert response in FALLBACK_RESPONSES


def test_first_keyword_category_wins_on_overlap():
    """Categories are checked in order; the first match wins."""
    # "方向" is in category 0 (Direction). Even though other categories
    # might overlap, category 0 should be selected.
    response = _select_mock_response("方向", history_length=3)
    assert response in KEYWORD_RESPONSES[0][1]


# ---------------------------------------------------------------------------
# MockProvider.generate (end-to-end through the provider interface)
# ---------------------------------------------------------------------------


def _build_messages(user_message: str, prior_user_turns: list[str]) -> list[dict]:
    """Helper: build a messages list with a system prompt and N prior user turns.

    Each prior user turn is paired with a synthetic assistant reply so the
    structure mimics a real conversation.
    """
    messages = [{"role": "system", "content": "system prompt"}]
    for turn in prior_user_turns:
        messages.append({"role": "user", "content": turn})
        messages.append({"role": "assistant", "content": "mock reply"})
    messages.append({"role": "user", "content": user_message})
    return messages


async def test_generate_first_turn_returns_fallback():
    provider = MockProvider()
    messages = _build_messages("你好", prior_user_turns=[])
    response = await provider.generate(messages)
    assert response in FALLBACK_RESPONSES


async def test_generate_second_turn_with_keyword_returns_category_response():
    provider = MockProvider()
    # One prior turn → current message is the 2nd user turn.
    messages = _build_messages("我很迷茫", prior_user_turns=["之前的话"])
    response = await provider.generate(messages)
    assert response in KEYWORD_RESPONSES[0][1]  # Direction category


async def test_generate_returns_nonempty_string():
    provider = MockProvider()
    messages = _build_messages("anything", prior_user_turns=[])
    response = await provider.generate(messages)
    assert isinstance(response, str)
    assert len(response) > 0


async def test_generate_ignores_system_prompt_for_selection():
    """MockProvider should select based on user turns, not the system prompt.

    A system prompt containing a keyword must NOT trigger keyword matching
    on the first turn.
    """
    provider = MockProvider()
    messages = [
        {"role": "system", "content": "你是一个关于迷茫的助手。"},
        {"role": "user", "content": "你好"},
    ]
    response = await provider.generate(messages)
    # First user turn → fallback, even though "迷茫" appears in system prompt.
    assert response in FALLBACK_RESPONSES


async def test_generate_with_empty_messages_returns_fallback():
    """Defensive: no user turns at all → treat as first turn (fallback)."""
    provider = MockProvider()
    response = await provider.generate([{"role": "system", "content": "sys"}])
    assert response in FALLBACK_RESPONSES
