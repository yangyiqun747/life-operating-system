"""
Tests for the Strategy Selector.

Validates the six-strategy selection logic, the SAFETY override, the
EXPLORING vs CLARIFYING distinction (vagueness heuristic), statelessness,
immutability, and edge cases — all without touching the database,
sessions, LLM, or ConversationService.

Covers (per Sprint 3.3 requirements):
  - Every strategy can be selected
  - SAFETY overrides all other states
  - REFLECTING selection
  - ENCOURAGING selection
  - CLARIFYING vs EXPLORING distinction
  - LISTENING default behavior
  - Empty message handling
  - Deterministic output
  - Strategy object immutability

Tests construct ConversationState by hand (no StateManager dependency)
so the StrategySelector is validated in isolation.
"""

from __future__ import annotations

from dataclasses import FrozenInstanceError

import pytest

from engine.state.manager import (
    ARRIVAL,
    EXPRESSION,
    GROWTH,
    REFLECTION,
    RETURN,
    SAFETY,
    UNDERSTANDING,
    ConversationState,
)
from engine.strategy.selector import (
    ALL_STRATEGIES,
    CLARIFYING,
    ENCOURAGING,
    EXPLORING,
    LISTENING,
    REFLECTING,
    SAFETY as SAFETY_STRATEGY,
    Strategy,
    StrategySelector,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _state(
    stage: str = EXPRESSION,
    turn_count: int = 2,
    confidence: float = 0.5,
    **signals,
) -> ConversationState:
    """Build a ConversationState by hand for isolated testing."""
    return ConversationState(
        stage=stage,
        turn_count=turn_count,
        confidence=confidence,
        signals=signals,
    )


# ---------------------------------------------------------------------------
# Interface conformance
# ---------------------------------------------------------------------------


def test_select_returns_strategy_instance():
    strategy = StrategySelector().select(_state(), "test")
    assert isinstance(strategy, Strategy)


def test_all_strategies_are_distinct_strings():
    assert len(set(ALL_STRATEGIES)) == 6
    for name in ALL_STRATEGIES:
        assert isinstance(name, str)


def test_strategy_is_frozen():
    """Strategy must be immutable (frozen dataclass)."""
    strategy = StrategySelector().select(_state(), "test")
    with pytest.raises(FrozenInstanceError):
        strategy.name = "HACKED"  # type: ignore[misc]


def test_strategy_has_three_fields():
    """Strategy must expose name, guidance, priority."""
    strategy = StrategySelector().select(_state(), "test")
    assert hasattr(strategy, "name")
    assert hasattr(strategy, "guidance")
    assert hasattr(strategy, "priority")


# ---------------------------------------------------------------------------
# Each strategy can be selected
# ---------------------------------------------------------------------------


def test_safety_strategy_selected_for_safety_state():
    strategy = StrategySelector().select(
        _state(stage=SAFETY, turn_count=3, crisis_detected=True),
        "我不想活了",
    )
    assert strategy.name == SAFETY_STRATEGY


def test_listening_selected_for_arrival():
    strategy = StrategySelector().select(
        _state(stage=ARRIVAL, turn_count=1, confidence=1.0),
        "你好",
    )
    assert strategy.name == LISTENING


def test_listening_selected_for_expression():
    strategy = StrategySelector().select(
        _state(stage=EXPRESSION, turn_count=2, confidence=0.5),
        "今天发生了一些事",
    )
    assert strategy.name == LISTENING


def test_exploring_selected_for_understanding_specific_message():
    strategy = StrategySelector().select(
        _state(stage=UNDERSTANDING, turn_count=3, confidence=0.6),
        "我最近工作压力很大，每天加班到十一二点",
    )
    assert strategy.name == EXPLORING


def test_clarifying_selected_for_understanding_vague_message():
    strategy = StrategySelector().select(
        _state(stage=UNDERSTANDING, turn_count=3, confidence=0.6),
        "我很失败。",
    )
    assert strategy.name == CLARIFYING


def test_reflecting_selected_for_reflection_state():
    strategy = StrategySelector().select(
        _state(stage=REFLECTION, turn_count=5, confidence=0.65,
               ready_for_reflection=True),
        "你怎么看？",
    )
    assert strategy.name == REFLECTING


def test_encouraging_selected_for_growth_state():
    strategy = StrategySelector().select(
        _state(stage=GROWTH, turn_count=4, confidence=0.7),
        "也许我可以试试换个角度",
    )
    assert strategy.name == ENCOURAGING


def test_listening_selected_for_return_state():
    strategy = StrategySelector().select(
        _state(stage=RETURN, turn_count=6, confidence=0.8),
        "谢谢你，先这样吧",
    )
    assert strategy.name == LISTENING


# ---------------------------------------------------------------------------
# SAFETY override — always checked first, highest priority
# ---------------------------------------------------------------------------


def test_safety_overrides_regardless_of_message_content():
    """SAFETY state → SAFETY strategy even if the message is benign."""
    strategy = StrategySelector().select(
        _state(stage=SAFETY, turn_count=3),
        "今天天气真好",
    )
    assert strategy.name == SAFETY_STRATEGY


def test_safety_has_highest_priority():
    """SAFETY priority must be greater than all other strategies."""
    safety = StrategySelector().select(_state(stage=SAFETY), "msg")
    others = [
        StrategySelector().select(_state(stage=ARRIVAL), "msg"),
        StrategySelector().select(_state(stage=EXPRESSION), "msg"),
        StrategySelector().select(_state(stage=UNDERSTANDING), "具体的事"),
        StrategySelector().select(_state(stage=UNDERSTANDING), "嗯"),
        StrategySelector().select(_state(stage=REFLECTION), "msg"),
        StrategySelector().select(_state(stage=GROWTH), "msg"),
        StrategySelector().select(_state(stage=RETURN), "msg"),
    ]
    for other in others:
        assert safety.priority > other.priority


def test_safety_priority_is_100():
    strategy = StrategySelector().select(_state(stage=SAFETY), "msg")
    assert strategy.priority == 100


def test_non_safety_priority_is_10():
    """All non-SAFETY strategies share priority 10."""
    cases = [
        (ARRIVAL, "你好"),
        (EXPRESSION, "一些事"),
        (UNDERSTANDING, "具体的事情内容"),
        (UNDERSTANDING, "嗯"),
        (REFLECTION, "你怎么看"),
        (GROWTH, "也许我可以试试"),
        (RETURN, "谢谢"),
    ]
    for stage, msg in cases:
        strategy = StrategySelector().select(_state(stage=stage), msg)
        assert strategy.priority == 10, f"{stage} should have priority 10"


# ---------------------------------------------------------------------------
# CLARIFYING vs EXPLORING distinction (vagueness heuristic)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("vague_msg", [
    "不知道",            # 3 chars
    "不知道怎么办",      # 5 chars
    "不知道未来",        # 5 chars
    "很迷茫",            # 3 chars
    "我很失败。",        # 5 chars, abstract term
    "我不够好",          # 4 chars, abstract term
    "嗯",                # 1 char
    "",                  # empty
])
def test_vague_message_selects_clarifying(vague_msg):
    strategy = StrategySelector().select(
        _state(stage=UNDERSTANDING),
        vague_msg,
    )
    assert strategy.name == CLARIFYING


@pytest.mark.parametrize("specific_msg", [
    "我最近工作压力很大，每天加班到十一二点",  # has "加班"
    "老板今天又批评了我，我觉得自己不够好",    # has "老板", "今天"
    "昨天和朋友吵架了，心里很难受",            # has "昨天", "朋友", "吵架"
    "上周面试了一个岗位，但没有通过",          # has "上周", "面试"
])
def test_specific_message_selects_exploring(specific_msg):
    strategy = StrategySelector().select(
        _state(stage=UNDERSTANDING),
        specific_msg,
    )
    assert strategy.name == EXPLORING


def test_abstract_term_with_context_selects_exploring():
    """'不够好' is abstract, but with '老板' and '今天' it's specific
    enough to explore."""
    strategy = StrategySelector().select(
        _state(stage=UNDERSTANDING),
        "老板今天又批评了我，我觉得自己不够好",
    )
    assert strategy.name == EXPLORING


def test_abstract_term_without_context_selects_clarifying():
    """'不够好' is abstract and the message has no context indicator."""
    # > 8 chars so length doesn't trigger vagueness — only the abstract
    # term without context should trigger it.
    msg = "我觉得自己真的不够好，一直都不够好"  # 15 chars
    assert len(msg) >= 8
    strategy = StrategySelector().select(_state(stage=UNDERSTANDING), msg)
    assert strategy.name == CLARIFYING


def test_long_message_without_abstract_terms_selects_exploring():
    """A long, specific message without abstract self-eval words → EXPLORING."""
    msg = "我今天去公园散步，看到很多小朋友在放风筝"
    strategy = StrategySelector().select(_state(stage=UNDERSTANDING), msg)
    assert strategy.name == EXPLORING


# ---------------------------------------------------------------------------
# LISTENING default behavior (ARRIVAL, EXPRESSION, RETURN)
# ---------------------------------------------------------------------------


def test_arrival_listening_has_arrival_guidance():
    """ARRIVAL → LISTENING with arrival-flavored guidance."""
    strategy = StrategySelector().select(_state(stage=ARRIVAL), "你好")
    assert strategy.name == LISTENING
    assert "开场" in strategy.guidance


def test_return_listening_has_return_guidance():
    """RETURN → LISTENING with closing-flavored guidance."""
    strategy = StrategySelector().select(_state(stage=RETURN), "谢谢")
    assert strategy.name == LISTENING
    assert "收尾" in strategy.guidance


def test_expression_listening_has_general_guidance():
    """EXPRESSION → LISTENING with general (not arrival/return) guidance."""
    strategy = StrategySelector().select(_state(stage=EXPRESSION), "一些事")
    assert strategy.name == LISTENING
    assert "开场" not in strategy.guidance
    assert "收尾" not in strategy.guidance


# ---------------------------------------------------------------------------
# Guidance content
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("stage, msg", [
    (ARRIVAL, "你好"),
    (EXPRESSION, "一些事"),
    (UNDERSTANDING, "具体的事情内容"),
    (UNDERSTANDING, "嗯"),
    (REFLECTION, "你怎么看"),
    (GROWTH, "也许我可以试试"),
    (RETURN, "谢谢"),
    (SAFETY, "我不想活了"),
])
def test_every_strategy_has_non_empty_guidance(stage, msg):
    strategy = StrategySelector().select(_state(stage=stage), msg)
    assert isinstance(strategy.guidance, str)
    assert len(strategy.guidance.strip()) > 0


def test_safety_guidance_mentions_support_or_diagnosis():
    """SAFETY guidance should mention not diagnosing / seeking support."""
    strategy = StrategySelector().select(_state(stage=SAFETY), "msg")
    assert "诊断" in strategy.guidance or "支持" in strategy.guidance


def test_reflecting_guidance_mentions_tentative_language():
    """REFLECTING guidance should mention tentative language cues."""
    strategy = StrategySelector().select(
        _state(stage=REFLECTION), "你怎么看"
    )
    assert "也许" in strategy.guidance or "我注意到" in strategy.guidance


def test_clarifying_guidance_mentions_clarification():
    """CLARIFYING guidance should reference clarifying / specifying meaning."""
    strategy = StrategySelector().select(
        _state(stage=UNDERSTANDING), "我很失败"
    )
    assert "澄清" in strategy.guidance or "明确" in strategy.guidance


def test_exploring_guidance_mentions_exploration():
    """EXPLORING guidance should reference open questions / exploration."""
    strategy = StrategySelector().select(
        _state(stage=UNDERSTANDING), "我最近工作压力很大，每天加班"
    )
    assert "探索" in strategy.guidance or "开放式" in strategy.guidance


# ---------------------------------------------------------------------------
# Statelessness & determinism
# ---------------------------------------------------------------------------


def test_same_inputs_produce_same_output():
    """Calling select() twice with identical inputs → identical Strategy."""
    selector = StrategySelector()
    state = _state(stage=UNDERSTANDING)
    s1 = selector.select(state, "我最近工作压力很大，每天加班")
    s2 = selector.select(state, "我最近工作压力很大，每天加班")
    assert s1 == s2


def test_no_crosstalk_between_calls():
    """The same selector instance can be reused without cross-talk."""
    selector = StrategySelector()
    state_a = _state(stage=ARRIVAL)
    state_b = _state(stage=SAFETY)

    s_a = selector.select(state_a, "你好")
    s_b = selector.select(state_b, "我不想活了")
    s_a2 = selector.select(state_a, "你好")

    assert s_a.name == LISTENING
    assert s_b.name == SAFETY_STRATEGY
    assert s_a2 == s_a  # unchanged


def test_deterministic_across_instances():
    """Different StrategySelector instances produce the same output."""
    s1 = StrategySelector().select(_state(stage=GROWTH), "也许我可以试试")
    s2 = StrategySelector().select(_state(stage=GROWTH), "也许我可以试试")
    assert s1 == s2


# ---------------------------------------------------------------------------
# Edge cases
# ---------------------------------------------------------------------------


def test_empty_message_in_understanding_selects_clarifying():
    """Empty message in UNDERSTANDING → CLARIFYING (vague)."""
    strategy = StrategySelector().select(_state(stage=UNDERSTANDING), "")
    assert strategy.name == CLARIFYING


def test_none_message_falls_back_to_listening():
    """None message → LISTENING safe fallback (programming error defense)."""
    strategy = StrategySelector().select(_state(stage=UNDERSTANDING), None)
    assert strategy.name == LISTENING


def test_unknown_stage_falls_back_to_listening():
    """An unrecognized stage → LISTENING safe fallback."""
    strategy = StrategySelector().select(
        _state(stage="UNKNOWN_STAGE"), "some message"
    )
    assert strategy.name == LISTENING


def test_whitespace_only_message_in_understanding_selects_clarifying():
    """A whitespace-only message → stripped to empty → vague → CLARIFYING."""
    strategy = StrategySelector().select(
        _state(stage=UNDERSTANDING), "   "
    )
    assert strategy.name == CLARIFYING


def test_safety_state_with_none_message_still_returns_safety():
    """SAFETY override is checked before the None guard — a crisis state
    must NEVER be downgraded to LISTENING just because the message is
    None. This is a safety-critical ordering guarantee."""
    strategy = StrategySelector().select(_state(stage=SAFETY), None)
    assert strategy.name == SAFETY_STRATEGY
    assert strategy.priority == 100


# ---------------------------------------------------------------------------
# Full state → strategy mapping (table from the design doc)
# ---------------------------------------------------------------------------


def test_state_to_strategy_mapping_table():
    """Validate the complete state → strategy mapping from the design doc.

    | State              | Strategy   | Priority |
    |--------------------|------------|----------|
    | SAFETY             | SAFETY     | 100      |
    | ARRIVAL            | LISTENING  | 10       |
    | EXPRESSION         | LISTENING  | 10       |
    | UNDERSTANDING (v)  | CLARIFYING | 10       |
    | UNDERSTANDING (s)  | EXPLORING  | 10       |
    | REFLECTION         | REFLECTING | 10       |
    | GROWTH             | ENCOURAGING| 10       |
    | RETURN             | LISTENING  | 10       |
    """
    selector = StrategySelector()

    cases = [
        (SAFETY, "我不想活了", SAFETY_STRATEGY, 100),
        (ARRIVAL, "你好", LISTENING, 10),
        (EXPRESSION, "今天发生了一些事", LISTENING, 10),
        (UNDERSTANDING, "我很失败", CLARIFYING, 10),
        (UNDERSTANDING, "我最近工作压力很大，每天加班", EXPLORING, 10),
        (REFLECTION, "你怎么看", REFLECTING, 10),
        (GROWTH, "也许我可以试试", ENCOURAGING, 10),
        (RETURN, "谢谢", LISTENING, 10),
    ]

    for stage, msg, expected_name, expected_priority in cases:
        strategy = selector.select(_state(stage=stage), msg)
        assert strategy.name == expected_name, (
            f"State {stage} with msg '{msg}' → expected {expected_name}, "
            f"got {strategy.name}"
        )
        assert strategy.priority == expected_priority, (
            f"State {stage} → expected priority {expected_priority}, "
            f"got {strategy.priority}"
        )


# ---------------------------------------------------------------------------
# Integration with real StateManager output (smoke test)
# ---------------------------------------------------------------------------


def test_works_with_real_state_manager_output():
    """The selector should accept a real ConversationState from StateManager
    without any adaptation — they share the same data shape."""
    from engine.state.manager import StateManager

    state = StateManager().assess(
        "我最近工作压力很大，每天加班到十一二点",
        history=[
            {"role": "user", "content": "你好"},
            {"role": "assistant", "content": "你好呀。"},
            {"role": "user", "content": "最近不太顺"},
            {"role": "assistant", "content": "我在听。"},
        ],
    )
    # turn 3 → UNDERSTANDING
    assert state.stage == UNDERSTANDING

    strategy = StrategySelector().select(state, "我最近工作压力很大，每天加班到十一二点")
    assert strategy.name == EXPLORING


def test_works_with_real_state_manager_safety():
    """When StateManager produces a SAFETY state, the selector returns SAFETY."""
    from engine.state.manager import StateManager

    state = StateManager().assess("我不想活了", history=[])
    assert state.stage == SAFETY

    strategy = StrategySelector().select(state, "我不想活了")
    assert strategy.name == SAFETY_STRATEGY
    assert strategy.priority == 100
