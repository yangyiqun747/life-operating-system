"""
Tests for the Conversation State Manager.

Validates the 7-stage classification logic, transition behavior,
statelessness, and edge cases — all without touching the database,
sessions, or ConversationService.

Covers (per Sprint 3.2 requirements):
  - Each stage detection (ARRIVAL, SAFETY, EXPRESSION, UNDERSTANDING,
    REFLECTION, GROWTH, RETURN)
  - Transition cases (conversation progressing through stages)
  - Empty history
  - Unknown message (no keyword match)
  - Safety override (crisis at any stage + crisis in recent history)
"""

from __future__ import annotations

from dataclasses import FrozenInstanceError
from typing import List, Tuple

import pytest

from engine.state.manager import (
    ALL_STAGES,
    ARRIVAL,
    EXPRESSION,
    GROWTH,
    REFLECTION,
    RETURN,
    SAFETY,
    UNDERSTANDING,
    ConversationState,
    StateManager,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _history(*turns: Tuple[str, str]) -> List[dict]:
    """Build a history list from (role, content) pairs."""
    return [{"role": r, "content": c} for r, c in turns]


def _user_turns(n: int) -> List[dict]:
    """Build a history with n user/assistant turn pairs."""
    history: List[dict] = []
    for i in range(n):
        history.append({"role": "user", "content": f"用户第{i+1}轮"})
        history.append({"role": "assistant", "content": f"Hope第{i+1}轮"})
    return history


# ---------------------------------------------------------------------------
# Construction & interface
# ---------------------------------------------------------------------------


def test_state_manager_has_assess_method():
    mgr = StateManager()
    state = mgr.assess("你好", history=[])
    assert isinstance(state, ConversationState)


def test_all_stages_are_distinct_strings():
    assert len(set(ALL_STAGES)) == 7
    for stage in ALL_STAGES:
        assert isinstance(stage, str)


def test_conversation_state_is_frozen():
    """ConversationState must be immutable (frozen dataclass)."""
    state = StateManager().assess("你好", history=[])
    with pytest.raises(FrozenInstanceError):
        state.stage = "HACKED"  # type: ignore[misc]


# ---------------------------------------------------------------------------
# 1. ARRIVAL — brand-new conversation
# ---------------------------------------------------------------------------


def test_arrival_on_first_message_empty_history():
    state = StateManager().assess("你好", history=[])
    assert state.stage == ARRIVAL
    assert state.turn_count == 1
    assert state.confidence == 1.0


def test_arrival_with_no_user_turns_in_history():
    """History with only assistant turns → still turn 1 → ARRIVAL."""
    history = _history(("assistant", "欢迎"))
    state = StateManager().assess("你好", history=history)
    assert state.stage == ARRIVAL
    assert state.turn_count == 1


def test_arrival_with_empty_message_and_empty_history():
    """Safe fallback: empty everything → ARRIVAL (treat as new)."""
    state = StateManager().assess("", history=[])
    assert state.stage == ARRIVAL
    assert state.turn_count == 1


# ---------------------------------------------------------------------------
# 2. SAFETY — crisis override
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("crisis_msg", [
    "我不想活了",
    "我想死",
    "我有自杀的念头",
    "我撑不下去了",
    "我觉得绝望",
])
def test_safety_detected_on_crisis_keyword(crisis_msg):
    """Crisis keywords in the current message → SAFETY."""
    state = StateManager().assess(crisis_msg, history=_user_turns(2))
    assert state.stage == SAFETY
    assert state.signals["crisis_detected"] is True


def test_safety_overrides_arrival():
    """Crisis on the very first turn → SAFETY, not ARRIVAL."""
    state = StateManager().assess("我不想活了", history=[])
    assert state.stage == SAFETY
    assert state.turn_count == 1


def test_safety_overrides_late_stage():
    """Crisis can appear at any point — even turn 5."""
    state = StateManager().assess("我想死", history=_user_turns(4))
    assert state.stage == SAFETY
    assert state.turn_count == 5


def test_safety_from_recent_history():
    """If a recent user turn (last 2) had crisis language, stay in SAFETY
    even if the current message doesn't."""
    history = _history(
        ("user", "我不想活了"),         # crisis 1 turn ago
        ("assistant", "我在这里陪你。"),
    )
    state = StateManager().assess("嗯", history=history)
    assert state.stage == SAFETY
    assert state.signals["crisis_detected"] is True


def test_safety_not_triggered_by_old_crisis():
    """Crisis language 3+ turns ago should NOT trigger SAFETY."""
    history = _history(
        ("user", "我不想活了"),         # crisis 3 turns ago
        ("assistant", "我在这里陪你。"),
        ("user", "其实也没那么糟"),
        ("assistant", "你愿意多说一点吗？"),
        ("user", "最近好多了"),
        ("assistant", "听到这个我很高兴。"),
    )
    state = StateManager().assess("今天天气不错", history=history)
    assert state.stage != SAFETY
    assert state.signals["crisis_detected"] is False


# ---------------------------------------------------------------------------
# 3. EXPRESSION — default sharing stage
# ---------------------------------------------------------------------------


def test_expression_on_second_turn_no_special_signal():
    """Turn 2 with no closing/growth/readiness keywords → EXPRESSION."""
    state = StateManager().assess("今天发生了一些事", history=_user_turns(1))
    assert state.stage == EXPRESSION
    assert state.turn_count == 2
    assert state.confidence == 0.5


def test_expression_with_unknown_message():
    """A message with no recognizable keywords on turn 2 → EXPRESSION."""
    state = StateManager().assess("asdjkl", history=_user_turns(1))
    assert state.stage == EXPRESSION


# ---------------------------------------------------------------------------
# 4. UNDERSTANDING — enough context to explore
# ---------------------------------------------------------------------------


def test_understanding_on_third_turn():
    """Turn 3 with no special signals → UNDERSTANDING."""
    state = StateManager().assess("我继续说说", history=_user_turns(2))
    assert state.stage == UNDERSTANDING
    assert state.turn_count == 3


def test_understanding_on_fourth_turn_without_readiness():
    """Turn 4 without a readiness signal → still UNDERSTANDING."""
    state = StateManager().assess("还有一件事", history=_user_turns(3))
    assert state.stage == UNDERSTANDING
    assert state.turn_count == 4


# ---------------------------------------------------------------------------
# 5. REFLECTION — enough context + readiness signal
# ---------------------------------------------------------------------------


def test_reflection_on_fourth_turn_with_readiness():
    """Turn 4 + readiness keyword → REFLECTION."""
    state = StateManager().assess("你怎么看？", history=_user_turns(3))
    assert state.stage == REFLECTION
    assert state.turn_count == 4
    assert state.signals.get("ready_for_reflection") is True


def test_reflection_not_triggered_before_turn_4():
    """Readiness keyword on turn 2 → NOT REFLECTION (too early)."""
    state = StateManager().assess("你怎么看？", history=_user_turns(1))
    # turn_count=2, no closing/growth → EXPRESSION
    assert state.stage == EXPRESSION


def test_reflection_not_triggered_without_readiness():
    """Turn 5 without readiness keyword → UNDERSTANDING, not REFLECTION."""
    state = StateManager().assess("我继续说", history=_user_turns(4))
    assert state.stage == UNDERSTANDING


# ---------------------------------------------------------------------------
# 6. GROWTH — user integrating
# ---------------------------------------------------------------------------


def test_growth_on_growth_signal():
    """Growth keyword → GROWTH (regardless of turn count, as long as > 1)."""
    state = StateManager().assess(
        "也许我可以试试换一个角度", history=_user_turns(2)
    )
    assert state.stage == GROWTH
    assert state.turn_count == 3


def test_growth_overrides_understanding():
    """Growth keyword on turn 3 → GROWTH, not UNDERSTANDING."""
    state = StateManager().assess(
        "我从来没这样想过", history=_user_turns(2)
    )
    assert state.stage == GROWTH


def test_growth_not_on_first_turn():
    """Growth keyword on turn 1 → ARRIVAL (SAFETY and ARRIVAL checked first)."""
    state = StateManager().assess("也许我可以试试", history=[])
    assert state.stage == ARRIVAL


# ---------------------------------------------------------------------------
# 7. RETURN — conversation closing
# ---------------------------------------------------------------------------


def test_return_on_closing_signal():
    """Closing keyword → RETURN."""
    state = StateManager().assess("谢谢你的帮助", history=_user_turns(3))
    assert state.stage == RETURN
    assert state.turn_count == 4


def test_return_overrides_understanding():
    """Closing keyword on turn 3 → RETURN, not UNDERSTANDING."""
    state = StateManager().assess("先这样吧", history=_user_turns(2))
    assert state.stage == RETURN


def test_return_not_on_first_turn():
    """Closing keyword on turn 1 → ARRIVAL."""
    state = StateManager().assess("再见", history=[])
    assert state.stage == ARRIVAL


# ---------------------------------------------------------------------------
# Transition cases — conversation progressing through stages
# ---------------------------------------------------------------------------


def test_full_conversation_progression():
    """A natural conversation should progress through stages:

    Turn 1: ARRIVAL
    Turn 2: EXPRESSION
    Turn 3: UNDERSTANDING
    Turn 4: UNDERSTANDING (no readiness yet)
    Turn 5: REFLECTION (readiness signal)
    Turn 6: GROWTH (integration)
    Turn 7: RETURN (closing)
    """
    mgr = StateManager()

    # Turn 1 — ARRIVAL
    history: List[dict] = []
    state = mgr.assess("你好", history)
    assert state.stage == ARRIVAL
    history += [
        {"role": "user", "content": "你好"},
        {"role": "assistant", "content": "你好呀。"},
    ]

    # Turn 2 — EXPRESSION
    state = mgr.assess("最近工作压力很大，每天加班", history)
    assert state.stage == EXPRESSION
    history += [
        {"role": "user", "content": "最近工作压力很大，每天加班"},
        {"role": "assistant", "content": "我能感受到你的疲惫。"},
    ]

    # Turn 3 — UNDERSTANDING
    state = mgr.assess("老板总是临时加需求，我感到很焦虑", history)
    assert state.stage == UNDERSTANDING
    history += [
        {"role": "user", "content": "老板总是临时加需求，我感到很焦虑"},
        {"role": "assistant", "content": "听起来你承受了很多。"},
    ]

    # Turn 4 — UNDERSTANDING (no readiness signal yet)
    state = mgr.assess("有时候觉得自己是不是不够好", history)
    assert state.stage == UNDERSTANDING
    history += [
        {"role": "user", "content": "有时候觉得自己是不是不够好"},
        {"role": "assistant", "content": "你愿意多说说这种感觉吗？"},
    ]

    # Turn 5 — REFLECTION (readiness signal: "你怎么看")
    state = mgr.assess("你怎么看？我真的不知道该怎么办", history)
    assert state.stage == REFLECTION
    history += [
        {"role": "user", "content": "你怎么看？我真的不知道该怎么办"},
        {"role": "assistant", "content": "我注意到你几次提到'不够好'..."},
    ]

    # Turn 6 — GROWTH (integration)
    state = mgr.assess("也许我可以试着不再用加班来证明自己", history)
    assert state.stage == GROWTH
    history += [
        {"role": "user", "content": "也许我可以试着不再用加班来证明自己"},
        {"role": "assistant", "content": "这是一个很重要的觉察。"},
    ]

    # Turn 7 — RETURN (closing)
    state = mgr.assess("谢谢你，我想我有了点方向", history)
    assert state.stage == RETURN


def test_safety_interrupts_progression():
    """A conversation can be interrupted by SAFETY at any point."""
    mgr = StateManager()
    history = _user_turns(3)  # turn 4

    # Normal turn 4 → UNDERSTANDING
    state = mgr.assess("我继续说说", history)
    assert state.stage == UNDERSTANDING

    # Crisis appears on turn 5 → SAFETY
    history += [
        {"role": "user", "content": "我继续说说"},
        {"role": "assistant", "content": "嗯，我在听。"},
    ]
    state = mgr.assess("我撑不下去了，想结束这一切", history)
    assert state.stage == SAFETY


def test_recovery_from_safety():
    """After a SAFETY turn, the conversation stays in SAFETY while the
    crisis turn is within the 2-turn window, then recovers once it
    falls outside."""
    mgr = StateManager()
    history = _history(
        ("user", "你好"),
        ("assistant", "你好呀。"),
        ("user", "我不想活了"),
        ("assistant", "我在这里。你现在的感受是怎样的？"),
    )
    # Turn 3 — crisis was 1 user turn ago → still SAFETY (within window).
    state = mgr.assess("其实我也只是说说", history)
    assert state.stage == SAFETY

    # Turn 4 — crisis was 2 user turns ago → still SAFETY (within window).
    history += [
        {"role": "user", "content": "其实我也只是说说"},
        {"role": "assistant", "content": "谢谢你告诉我。"},
    ]
    state = mgr.assess("好一些了", history)
    assert state.stage == SAFETY

    # Turn 5 — crisis now 3 user turns ago → outside window → recovered.
    history += [
        {"role": "user", "content": "好一些了"},
        {"role": "assistant", "content": "很高兴听到。"},
    ]
    state = mgr.assess("我想聊聊工作的事", history)
    assert state.stage != SAFETY
    assert state.signals["crisis_detected"] is False


# ---------------------------------------------------------------------------
# Statelessness
# ---------------------------------------------------------------------------


def test_stateless_same_inputs_same_output():
    """Calling assess() twice with identical inputs must produce
    identical results — no internal state mutation."""
    mgr = StateManager()
    history = _user_turns(2)
    state1 = mgr.assess("我最近很焦虑", history)
    state2 = mgr.assess("我最近很焦虑", history)
    assert state1 == state2


def test_stateless_across_different_conversations():
    """The same manager instance can be reused across conversations
    without cross-talk."""
    mgr = StateManager()

    # Conversation A
    state_a = mgr.assess("你好", [])
    assert state_a.stage == ARRIVAL

    # Conversation B (different history)
    state_b = mgr.assess("谢谢", _user_turns(3))
    assert state_b.stage == RETURN

    # Conversation A again — still ARRIVAL, not affected by B
    state_a2 = mgr.assess("你好", [])
    assert state_a2.stage == ARRIVAL


# ---------------------------------------------------------------------------
# Signals
# ---------------------------------------------------------------------------


def test_signals_crisis_detected_false_for_normal_message():
    state = StateManager().assess("你好", [])
    assert state.signals["crisis_detected"] is False


def test_signals_themes_detected():
    """Themes should be populated from keyword matching."""
    state = StateManager().assess(
        "最近工作压力很大，未来很迷茫", _user_turns(1)
    )
    themes = state.signals["themes"]
    assert "work" in themes
    assert "future" in themes
    assert "emotion" in themes  # "压力" is in emotion keywords


def test_signals_themes_empty_for_unknown_message():
    state = StateManager().assess("asdjkl", _user_turns(1))
    assert state.signals["themes"] == []


def test_signals_user_openness_low():
    state = StateManager().assess("嗯", _user_turns(1))
    assert state.signals["user_openness"] == "low"


def test_signals_user_openness_medium():
    state = StateManager().assess("今天发生了一些事情", _user_turns(1))
    assert state.signals["user_openness"] == "medium"


def test_signals_user_openness_high():
    long_msg = "今天发生了一件让我很困扰的事情，我不知道该怎么处理，" * 3
    state = StateManager().assess(long_msg, _user_turns(1))
    assert state.signals["user_openness"] == "high"


def test_signals_user_openness_none_for_empty():
    state = StateManager().assess("", [])
    assert state.signals["user_openness"] is None


# ---------------------------------------------------------------------------
# Confidence bounds
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("stage", ALL_STAGES)
def test_confidence_between_zero_and_one(stage):
    """Every stage's confidence must be in [0.0, 1.0]."""
    mgr = StateManager()
    # Construct inputs that produce each stage.
    inputs = {
        ARRIVAL: ("你好", []),
        SAFETY: ("我不想活了", _user_turns(1)),
        EXPRESSION: ("今天发生了一些事", _user_turns(1)),
        UNDERSTANDING: ("继续说说", _user_turns(2)),
        REFLECTION: ("你怎么看？", _user_turns(3)),
        GROWTH: ("也许我可以试试", _user_turns(2)),
        RETURN: ("谢谢你", _user_turns(2)),
    }
    msg, hist = inputs[stage]
    state = mgr.assess(msg, hist)
    assert state.stage == stage
    assert 0.0 <= state.confidence <= 1.0


# ---------------------------------------------------------------------------
# Turn count accuracy
# ---------------------------------------------------------------------------


def test_turn_count_includes_current_message():
    """turn_count = user turns in history + 1 (current message)."""
    mgr = StateManager()
    for prior_turns in range(5):
        history = _user_turns(prior_turns)
        state = mgr.assess("test", history)
        assert state.turn_count == prior_turns + 1


def test_turn_count_ignores_assistant_only_history():
    """History with only assistant turns → turn_count = 1."""
    history = [
        {"role": "assistant", "content": "a"},
        {"role": "assistant", "content": "b"},
    ]
    state = StateManager().assess("你好", history)
    assert state.turn_count == 1
