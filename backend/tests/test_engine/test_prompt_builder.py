"""
Tests for PromptBuilder.

Covers:
  - Output shape: list starting with a single system message.
  - History is placed between system and current user message.
  - Current user message is always the last message.
  - History truncation respects the cap (keeps most recent turns).
  - Empty history is handled.
  - Invalid roles in history are filtered out.
  - State and strategy injection (Sprint 3.4).
  - Backward compatibility when state/strategy are None.
"""

from __future__ import annotations

import pytest

from engine.prompt.builder import PromptBuilder
from engine.state.manager import (
    REFLECTION,
    UNDERSTANDING,
    ConversationState,
)
from engine.strategy.selector import (
    EXPLORING,
    REFLECTING,
    Strategy,
)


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


# ---------------------------------------------------------------------------
# State and strategy injection (Sprint 3.4)
# ---------------------------------------------------------------------------


def _make_state(stage=UNDERSTANDING, turn_count=3, confidence=0.6):
    """Build a ConversationState for testing."""
    return ConversationState(
        stage=stage,
        turn_count=turn_count,
        confidence=confidence,
        signals={"themes": ["work"]},
    )


def _make_strategy(name=EXPLORING, guidance="探索用户的感受", priority=10):
    """Build a Strategy for testing."""
    return Strategy(name=name, guidance=guidance, priority=priority)


def test_state_injection_adds_stage_to_system_prompt(fake_persona_manager):
    """When state + strategy are provided, the state stage appears in
    the system prompt."""
    builder = PromptBuilder(fake_persona_manager)
    state = _make_state(stage=REFLECTION, turn_count=5)
    strategy = _make_strategy(name=REFLECTING, guidance="用试探性语言回应")

    messages = builder.build("你怎么看", history=[], state=state, strategy=strategy)

    system_content = messages[0]["content"]
    assert "REFLECTION" in system_content
    assert "Conversation Context" in system_content


def test_strategy_injection_adds_name_to_system_prompt(fake_persona_manager):
    """When state + strategy are provided, the strategy name appears in
    the system prompt."""
    builder = PromptBuilder(fake_persona_manager)
    state = _make_state()
    strategy = _make_strategy(name=EXPLORING, guidance="探索用户的感受")

    messages = builder.build("我最近压力大", history=[], state=state, strategy=strategy)

    system_content = messages[0]["content"]
    assert "EXPLORING" in system_content
    assert "探索用户的感受" in system_content


def test_both_state_and_strategy_appear_correctly(fake_persona_manager):
    """When both are provided, the system prompt contains identity +
    principles + state stage + strategy name + strategy guidance, in
    that order."""
    builder = PromptBuilder(fake_persona_manager)
    state = _make_state(stage=UNDERSTANDING, turn_count=3)
    strategy = _make_strategy(
        name=EXPLORING,
        guidance="本回合策略：探索。请提出一个开放式问题。",
    )

    messages = builder.build("test", history=[], state=state, strategy=strategy)
    system_content = messages[0]["content"]

    # The persona content (identity + principles) should come first.
    assert "测试版 Hope" in system_content

    # The context section should come after the persona.
    persona_end = system_content.index("测试版 Hope")
    context_start = system_content.index("Conversation Context")
    assert context_start > persona_end

    # State, strategy name, and guidance should all be present.
    assert "UNDERSTANDING" in system_content
    assert "EXPLORING" in system_content
    assert "本回合策略：探索" in system_content

    # Verify ordering: State before Strategy before Guidance.
    state_pos = system_content.index("UNDERSTANDING")
    strategy_pos = system_content.index("EXPLORING")
    guidance_pos = system_content.index("本回合策略：探索")
    assert state_pos < strategy_pos < guidance_pos


def test_none_state_preserves_sprint2_behavior(fake_persona_manager):
    """When state is None (even if strategy is provided), the system
    prompt must be identical to Sprint 2 (no context section)."""
    builder = PromptBuilder(fake_persona_manager)
    strategy = _make_strategy()

    messages_with_none = builder.build("test", history=[], state=None, strategy=strategy)
    messages_sprint2 = builder.build("test", history=[])

    assert messages_with_none == messages_sprint2
    assert "Conversation Context" not in messages_with_none[0]["content"]


def test_none_strategy_preserves_sprint2_behavior(fake_persona_manager):
    """When strategy is None (even if state is provided), the system
    prompt must be identical to Sprint 2 (no context section)."""
    builder = PromptBuilder(fake_persona_manager)
    state = _make_state()

    messages_with_none = builder.build("test", history=[], state=state, strategy=None)
    messages_sprint2 = builder.build("test", history=[])

    assert messages_with_none == messages_sprint2
    assert "Conversation Context" not in messages_with_none[0]["content"]


def test_both_none_preserves_sprint2_behavior(fake_persona_manager):
    """When both state and strategy are None, Sprint 2 behavior is
    preserved exactly."""
    builder = PromptBuilder(fake_persona_manager)

    messages_default = builder.build("test", history=[], state=None, strategy=None)
    messages_sprint2 = builder.build("test", history=[])

    assert messages_default == messages_sprint2


def test_context_section_has_expected_format(fake_persona_manager):
    """The context section should follow the specified format with
    'Conversation Context:', 'State:', 'Strategy:', 'Guidance:' labels."""
    builder = PromptBuilder(fake_persona_manager)
    state = _make_state(stage=UNDERSTANDING)
    strategy = _make_strategy(name=EXPLORING, guidance="探索指引内容")

    messages = builder.build("msg", history=[], state=state, strategy=strategy)
    system_content = messages[0]["content"]

    assert "Conversation Context:" in system_content
    assert "State:" in system_content
    assert "Strategy:" in system_content
    assert "Guidance:" in system_content
    assert "UNDERSTANDING" in system_content
    assert "EXPLORING" in system_content
    assert "探索指引内容" in system_content


def test_history_ordering_unchanged_with_state_and_strategy(fake_persona_manager):
    """When state/strategy are provided, the history ordering must still
    be: system → history (oldest first) → current message."""
    builder = PromptBuilder(fake_persona_manager)
    history = [
        {"role": "user", "content": "第一句"},
        {"role": "assistant", "content": "回应"},
        {"role": "user", "content": "第二句"},
        {"role": "assistant", "content": "回应2"},
    ]
    state = _make_state()
    strategy = _make_strategy()

    messages = builder.build("第三句", history, state=state, strategy=strategy)

    # system + 4 history + 1 current = 6
    assert len(messages) == 6
    assert messages[0]["role"] == "system"
    assert messages[1] == {"role": "user", "content": "第一句"}
    assert messages[2] == {"role": "assistant", "content": "回应"}
    assert messages[3] == {"role": "user", "content": "第二句"}
    assert messages[4] == {"role": "assistant", "content": "回应2"}
    assert messages[5] == {"role": "user", "content": "第三句"}


def test_single_system_message_with_state_and_strategy(fake_persona_manager):
    """Even with state/strategy injected, there must still be exactly
    one system message at index 0 — not split into multiple."""
    builder = PromptBuilder(fake_persona_manager)
    state = _make_state()
    strategy = _make_strategy()

    messages = builder.build("msg", history=[
        {"role": "user", "content": "a"},
        {"role": "assistant", "content": "b"},
    ], state=state, strategy=strategy)

    system_count = sum(1 for m in messages if m["role"] == "system")
    assert system_count == 1


def test_truncation_still_works_with_state_and_strategy(fake_persona_manager):
    """History truncation must still function when state/strategy are
    provided."""
    builder = PromptBuilder(fake_persona_manager)
    history = [
        {"role": "user" if i % 2 == 0 else "assistant", "content": str(i)}
        for i in range(30)
    ]
    state = _make_state()
    strategy = _make_strategy()

    messages = builder.build(
        "current", history, max_history_turns=5, state=state, strategy=strategy
    )

    # system + 5 history + 1 current = 7
    assert len(messages) == 7
    kept = messages[1:-1]
    assert [m["content"] for m in kept] == ["25", "26", "27", "28", "29"]


def test_prompt_builder_remains_stateless(fake_persona_manager):
    """Calling build() twice with the same inputs (including state and
    strategy) must produce identical output — no internal state mutation."""
    builder = PromptBuilder(fake_persona_manager)
    state = _make_state()
    strategy = _make_strategy()

    m1 = builder.build("test", history=[], state=state, strategy=strategy)
    m2 = builder.build("test", history=[], state=state, strategy=strategy)

    assert m1 == m2


def test_prompt_builder_stateless_across_different_calls(fake_persona_manager):
    """A call with state/strategy must not affect a subsequent call
    without them — no cross-talk."""
    builder = PromptBuilder(fake_persona_manager)
    state = _make_state()
    strategy = _make_strategy()

    # First call WITH state/strategy
    messages_enriched = builder.build("test", history=[], state=state, strategy=strategy)
    assert "Conversation Context" in messages_enriched[0]["content"]

    # Second call WITHOUT state/strategy — should be Sprint 2 behavior
    messages_plain = builder.build("test", history=[])
    assert "Conversation Context" not in messages_plain[0]["content"]


def test_works_with_real_state_and_strategy_objects(fake_persona_manager):
    """Integration smoke test: use real StateManager + StrategySelector
    output and verify it flows through PromptBuilder correctly."""
    from engine.state.manager import StateManager
    from engine.strategy.selector import StrategySelector

    history = [
        {"role": "user", "content": "你好"},
        {"role": "assistant", "content": "你好呀。"},
        {"role": "user", "content": "最近不太顺"},
        {"role": "assistant", "content": "我在听。"},
    ]
    message = "我最近工作压力很大，每天加班到十一二点"

    state = StateManager().assess(message, history)
    strategy = StrategySelector().select(state, message)

    builder = PromptBuilder(fake_persona_manager)
    messages = builder.build(message, history, state=state, strategy=strategy)

    system_content = messages[0]["content"]
    assert state.stage in system_content  # "UNDERSTANDING"
    assert strategy.name in system_content  # "EXPLORING"
    assert strategy.guidance in system_content
    assert messages[-1] == {"role": "user", "content": message}


# ---------------------------------------------------------------------------
# Phase P5 — Safety context injection
# ---------------------------------------------------------------------------


def test_build_appends_safety_context_when_forced(fake_persona_manager):
    """When safety_context is provided with force_safety_strategy=True,
    the safety guidance section is appended to the system prompt."""
    from engine.safety.models import CrisisLevel, SafetyDecision

    builder = PromptBuilder(fake_persona_manager)
    state = _make_state()
    strategy = _make_strategy()
    safety_decision = SafetyDecision(
        crisis_level=CrisisLevel.IMMINENT,
        tone_alerts=[],
        boundary_violations=[],
        force_safety_strategy=True,
        input_safe=True,
        output_safe=True,
        safe_fallback=None,
    )

    messages = builder.build(
        "test message", [], state=state, strategy=strategy, safety_context=safety_decision
    )

    system_content = messages[0]["content"]
    assert "Safety Context" in system_content
    assert "emotional safety" in system_content
    assert system_content.index("Safety Context") > system_content.index("Conversation Context")


def test_build_without_safety_context_unchanged(fake_persona_manager):
    """When safety_context is None, the system prompt is identical to V1."""
    builder = PromptBuilder(fake_persona_manager)
    state = _make_state()
    strategy = _make_strategy()

    messages_with_none = builder.build("test", [], state=state, strategy=strategy, safety_context=None)
    messages_no_param = builder.build("test", [], state=state, strategy=strategy)

    assert messages_with_none[0]["content"] == messages_no_param[0]["content"]
    assert "Safety Context" not in messages_with_none[0]["content"]
