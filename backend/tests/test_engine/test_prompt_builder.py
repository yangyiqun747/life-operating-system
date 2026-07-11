"""
Tests for PromptBuilder.

Covers:
  - Output shape: list starting with a single system message.
  - History is placed between system and current user message.
  - Current user message is always the last message.
  - History truncation respects the cap (keeps most recent turns).
  - Empty history is handled.
  - Invalid roles in history are filtered out.
"""

from __future__ import annotations

import pytest

from engine.prompt.builder import PromptBuilder


# ---------------------------------------------------------------------------
# Output shape
# ---------------------------------------------------------------------------


def test_build_returns_list_starting_with_system(fake_persona_manager):
    builder = PromptBuilder(fake_persona_manager)
    messages = builder.build("你好", history=[])
    assert isinstance(messages, list)
    assert len(messages) >= 2
    assert messages[0]["role"] == "system"
    # The system prompt should contain Hope's identity content.
    assert "测试版 Hope" in messages[0]["content"]


def test_build_ends_with_current_user_message(fake_persona_manager):
    builder = PromptBuilder(fake_persona_manager)
    messages = builder.build("今天怎么样", history=[])
    assert messages[-1] == {"role": "user", "content": "今天怎么样"}


def test_build_has_exactly_one_system_message(fake_persona_manager):
    builder = PromptBuilder(fake_persona_manager)
    history = [
        {"role": "user", "content": "a"},
        {"role": "assistant", "content": "b"},
        {"role": "user", "content": "c"},
    ]
    messages = builder.build("d", history)
    system_count = sum(1 for m in messages if m["role"] == "system")
    assert system_count == 1


# ---------------------------------------------------------------------------
# History placement
# ---------------------------------------------------------------------------


def test_history_appears_between_system_and_current_message(fake_persona_manager):
    builder = PromptBuilder(fake_persona_manager)
    history = [
        {"role": "user", "content": "第一句"},
        {"role": "assistant", "content": "回应"},
    ]
    messages = builder.build("第二句", history)

    assert messages[0]["role"] == "system"
    assert messages[1] == {"role": "user", "content": "第一句"}
    assert messages[2] == {"role": "assistant", "content": "回应"}
    assert messages[3] == {"role": "user", "content": "第二句"}


def test_history_order_is_preserved(fake_persona_manager):
    builder = PromptBuilder(fake_persona_manager)
    history = [
        {"role": "user", "content": "1"},
        {"role": "assistant", "content": "2"},
        {"role": "user", "content": "3"},
        {"role": "assistant", "content": "4"},
    ]
    messages = builder.build("5", history)
    # Strip the system message; the rest should match history + current.
    assert messages[1:] == history + [{"role": "user", "content": "5"}]


def test_empty_history(fake_persona_manager):
    builder = PromptBuilder(fake_persona_manager)
    messages = builder.build("你好", history=[])
    assert len(messages) == 2
    assert messages[0]["role"] == "system"
    assert messages[1] == {"role": "user", "content": "你好"}


# ---------------------------------------------------------------------------
# Truncation
# ---------------------------------------------------------------------------


def test_history_is_truncated_when_over_cap(fake_persona_manager):
    builder = PromptBuilder(fake_persona_manager)
    # Build 30 turns; cap to 5 — should keep the last 5.
    history = [
        {"role": "user" if i % 2 == 0 else "assistant", "content": str(i)}
        for i in range(30)
    ]
    messages = builder.build("current", history, max_history_turns=5)

    # system + 5 history + 1 current = 7
    assert len(messages) == 7
    # The kept history should be the most recent 5: [26, 27, 28, 29, ...]
    # Wait — history indices 0..29, last 5 are 25..29.
    kept_history = messages[1:-1]
    kept_contents = [m["content"] for m in kept_history]
    assert kept_contents == ["25", "26", "27", "28", "29"]


def test_history_under_cap_is_not_truncated(fake_persona_manager):
    builder = PromptBuilder(fake_persona_manager)
    history = [
        {"role": "user", "content": "a"},
        {"role": "assistant", "content": "b"},
    ]
    messages = builder.build("c", history, max_history_turns=20)
    assert len(messages) == 4  # system + 2 history + 1 current


def test_zero_cap_drops_all_history(fake_persona_manager):
    builder = PromptBuilder(fake_persona_manager)
    history = [
        {"role": "user", "content": "a"},
        {"role": "assistant", "content": "b"},
    ]
    messages = builder.build("c", history, max_history_turns=0)
    assert len(messages) == 2  # system + current only


# ---------------------------------------------------------------------------
# Defensive filtering
# ---------------------------------------------------------------------------


def test_system_messages_in_history_are_filtered_out(fake_persona_manager):
    """History should never inject extra system messages into the provider call."""
    builder = PromptBuilder(fake_persona_manager)
    history = [
        {"role": "system", "content": "sneaky"},  # should be dropped
        {"role": "user", "content": "ok"},
    ]
    messages = builder.build("next", history)
    system_count = sum(1 for m in messages if m["role"] == "system")
    assert system_count == 1


def test_empty_content_entries_are_dropped(fake_persona_manager):
    builder = PromptBuilder(fake_persona_manager)
    history = [
        {"role": "user", "content": ""},   # dropped
        {"role": "assistant", "content": None},  # dropped (falsy)
        {"role": "user", "content": "keep"},
    ]
    messages = builder.build("current", history)
    # system + 1 kept history + 1 current
    assert len(messages) == 3
    assert messages[1] == {"role": "user", "content": "keep"}
