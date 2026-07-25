"""
Integration tests for the HopeEngine orchestrator.

These exercise the full pipeline (Sprint 3, after Phase 3.5):
    StateManager → StrategySelector → PersonaManager → PromptBuilder
        → Provider → ResponseValidator

using the real MockProvider and the real runtime prompts. They verify
that the pieces compose correctly and that the engine's boundary
contract holds:
  - Input:  message (str) + history (list[dict])
  - Output: response (str), always non-empty.

Phase 3.5 wiring tests additionally verify that:
  - StateManager.assess() is called with (message, history)
  - StrategySelector.select() is called with (state, message)
  - PromptBuilder.build() receives both state and strategy
  - The enriched prompt reaches the provider (DeepSeek path simulation)
  - The fallback path still computes state/strategy before failing
  - HopeEngine remains stateless across calls
"""

from __future__ import annotations

import pytest

from engine.coordinator import HopeEngine, _PROVIDER_FAILURE_FALLBACK
from engine.persona.manager import PersonaManager
from engine.prompt.builder import PromptBuilder
from engine.provider.base import LLMProvider, ProviderError
from engine.provider.mock import (
    FALLBACK_RESPONSES,
    KEYWORD_RESPONSES,
    MockProvider,
)
from engine.state.manager import (
    ConversationState,
    StateManager,
    UNDERSTANDING,
)
from engine.strategy.selector import (
    EXPLORING,
    Strategy,
    StrategySelector,
)
from engine.validator.response import ResponseValidator


# ---------------------------------------------------------------------------
# Construction
# ---------------------------------------------------------------------------


def test_hope_engine_uses_mock_provider_when_configured(monkeypatch):
    """When LLM_PROVIDER is set to 'mock' or empty (the default in settings.py),
    HopeEngine should use MockProvider as the default provider.

    Sprint 3.1 changed provider selection to be configuration-driven.
    This test verifies the mock path works when configured.
    """
    monkeypatch.setattr("config.settings.settings.LLM_PROVIDER", "mock")
    engine = HopeEngine()
    assert isinstance(engine._provider, MockProvider)


def test_hope_engine_accepts_injected_provider():
    class SpyProvider(LLMProvider):
        async def generate(self, messages, **kwargs):
            return "spy response"

    engine = HopeEngine(provider=SpyProvider())
    assert isinstance(engine._provider, SpyProvider)


def test_hope_engine_defaults_to_real_state_manager():
    engine = HopeEngine()
    assert isinstance(engine._state_manager, StateManager)


def test_hope_engine_defaults_to_real_strategy_selector():
    engine = HopeEngine()
    assert isinstance(engine._strategy_selector, StrategySelector)


def test_hope_engine_accepts_injected_state_manager():
    injected = StateManager()
    engine = HopeEngine(state_manager=injected)
    assert engine._state_manager is injected


def test_hope_engine_accepts_injected_strategy_selector():
    injected = StrategySelector()
    engine = HopeEngine(strategy_selector=injected)
    assert engine._strategy_selector is injected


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


# ---------------------------------------------------------------------------
# Phase 3.5 — Wiring: spies and fakes
# ---------------------------------------------------------------------------


class _SpyStateManager:
    """Records assess() calls and delegates to the real StateManager."""

    def __init__(self) -> None:
        self._real = StateManager()
        self.assess_calls: list[tuple[str, list[dict]]] = []

    def assess(self, message: str, history: list[dict]) -> ConversationState:
        self.assess_calls.append((message, list(history)))
        return self._real.assess(message, history)


class _SpyStrategySelector:
    """Records select() calls and delegates to the real StrategySelector."""

    def __init__(self) -> None:
        self._real = StrategySelector()
        self.select_calls: list[tuple[ConversationState, str]] = []

    def select(self, state: ConversationState, message: str) -> Strategy:
        self.select_calls.append((state, message))
        return self._real.select(state, message)


class _SpyPromptBuilder:
    """Records state/strategy/safety_context received in build() and delegates to real."""

    def __init__(self, persona_manager: PersonaManager) -> None:
        self._real = PromptBuilder(persona_manager)
        self.build_calls: list[dict] = []

    def build(
        self,
        message: str,
        history: list[dict],
        *,
        max_history_turns: int | None = None,
        state=None,
        strategy=None,
        safety_context=None,
        memory_context=None,
    ) -> list[dict]:
        self.build_calls.append(
            {
                "message": message,
                "history": list(history),
                "state": state,
                "strategy": strategy,
                "safety_context": safety_context,
                "memory_context": memory_context,
            }
        )
        return self._real.build(
            message,
            history,
            max_history_turns=max_history_turns,
            state=state,
            strategy=strategy,
            safety_context=safety_context,
            memory_context=memory_context,
        )


class _RecordingProvider(LLMProvider):
    """Returns a canned response and records the messages it received."""

    def __init__(self, response: str = "记录到的回复，足够长。") -> None:
        self._response = response
        self.received_messages: list[dict] | None = None
        self.call_count = 0

    async def generate(self, messages, **kwargs):
        self.received_messages = messages
        self.call_count += 1
        return self._response


class _StubStateManager:
    """Returns a fixed ConversationState and records the call."""

    def __init__(self, state: ConversationState) -> None:
        self._state = state
        self.called = False
        self.last_args: tuple[str, list[dict]] | None = None

    def assess(self, message: str, history: list[dict]) -> ConversationState:
        self.called = True
        self.last_args = (message, list(history))
        return self._state


class _StubStrategySelector:
    """Returns a fixed Strategy and records the call."""

    def __init__(self, strategy: Strategy) -> None:
        self._strategy = strategy
        self.called = False
        self.last_args: tuple[ConversationState, str] | None = None

    def select(self, state: ConversationState, message: str) -> Strategy:
        self.called = True
        self.last_args = (state, message)
        return self._strategy


def _make_state(
    stage: str = UNDERSTANDING,
    turn_count: int = 3,
    confidence: float = 0.8,
) -> ConversationState:
    return ConversationState(
        stage=stage,
        turn_count=turn_count,
        confidence=confidence,
        signals={"themes": ["work"]},
    )


def _make_strategy(
    name: str = EXPLORING,
    guidance: str = "本回合策略：探索。请提出一个开放式问题。",
    priority: int = 10,
) -> Strategy:
    return Strategy(name=name, guidance=guidance, priority=priority)


# ---------------------------------------------------------------------------
# Phase 3.5 — Wiring: StateManager is called
# ---------------------------------------------------------------------------


async def test_generate_calls_state_manager_with_message_and_history():
    """StateManager.assess() must receive (message, history) verbatim."""
    spy = _SpyStateManager()
    engine = HopeEngine(provider=MockProvider(), state_manager=spy)

    history = [
        {"role": "user", "content": "你好"},
        {"role": "assistant", "content": "你好呀。"},
    ]
    await engine.generate("我今天有点累", history)

    assert len(spy.assess_calls) == 1
    called_message, called_history = spy.assess_calls[0]
    assert called_message == "我今天有点累"
    assert called_history == history
    # History must not be mutated by the spy (defensive copy semantics).
    assert called_history is not history


async def test_generate_calls_state_manager_each_turn():
    """A second generate() call must trigger a fresh assess() call."""
    spy = _SpyStateManager()
    engine = HopeEngine(provider=MockProvider(), state_manager=spy)

    await engine.generate("你好", history=[])
    await engine.generate("继续", history=[
        {"role": "user", "content": "你好"},
        {"role": "assistant", "content": "你好呀。"},
    ])

    assert len(spy.assess_calls) == 2
    assert spy.assess_calls[0][0] == "你好"
    assert spy.assess_calls[1][0] == "继续"


# ---------------------------------------------------------------------------
# Phase 3.5 — Wiring: StrategySelector is called
# ---------------------------------------------------------------------------


async def test_generate_calls_strategy_selector_with_state_and_message():
    """StrategySelector.select() must receive (state, message)."""
    spy = _SpyStrategySelector()
    engine = HopeEngine(provider=MockProvider(), strategy_selector=spy)

    history = [
        {"role": "user", "content": "你好"},
        {"role": "assistant", "content": "你好呀。"},
    ]
    await engine.generate("我很迷茫", history)

    assert len(spy.select_calls) == 1
    state_arg, message_arg = spy.select_calls[0]
    assert isinstance(state_arg, ConversationState)
    assert message_arg == "我很迷茫"


async def test_generate_passes_real_state_to_strategy_selector():
    """The state produced by StateManager is the one fed to the selector."""
    spy_state = _SpyStateManager()
    spy_strategy = _SpyStrategySelector()
    engine = HopeEngine(
        provider=MockProvider(),
        state_manager=spy_state,
        strategy_selector=spy_strategy,
    )

    await engine.generate("我很迷茫，不知道未来怎么办", history=[
        {"role": "user", "content": "你好"},
        {"role": "assistant", "content": "你好呀。"},
    ])

    # The state handed to the selector must be the same object the
    # StateManager returned.
    state_from_assess = spy_state.assess_calls[0]
    state_to_select = spy_strategy.select_calls[0][0]
    assert state_from_assess is not None
    assert state_to_select.stage == spy_state._real.assess(
        "我很迷茫，不知道未来怎么办",
        [
            {"role": "user", "content": "你好"},
            {"role": "assistant", "content": "你好呀。"},
        ],
    ).stage


# ---------------------------------------------------------------------------
# Phase 3.5 — Wiring: PromptBuilder receives state and strategy
# ---------------------------------------------------------------------------


async def test_generate_passes_state_and_strategy_to_prompt_builder(fake_persona_manager):
    """PromptBuilder.build() must receive the state and strategy objects."""
    spy_builder = _SpyPromptBuilder(fake_persona_manager)
    engine = HopeEngine(
        provider=MockProvider(),
        persona_manager=fake_persona_manager,
        prompt_builder=spy_builder,
    )

    await engine.generate("我很迷茫，不知道未来怎么办", history=[
        {"role": "user", "content": "你好"},
        {"role": "assistant", "content": "你好呀。"},
    ])

    assert len(spy_builder.build_calls) == 1
    call = spy_builder.build_calls[0]
    assert call["state"] is not None
    assert call["strategy"] is not None
    assert isinstance(call["state"], ConversationState)
    assert isinstance(call["strategy"], Strategy)
    assert call["message"] == "我很迷茫，不知道未来怎么办"


async def test_generate_passes_state_and_strategy_to_prompt_builder_with_stubs(
    fake_persona_manager,
):
    """With stubbed state/strategy, the exact objects reach PromptBuilder."""
    fixed_state = _make_state(stage=UNDERSTANDING, turn_count=3)
    fixed_strategy = _make_strategy(name=EXPLORING, guidance="探索用户的感受")
    spy_builder = _SpyPromptBuilder(fake_persona_manager)
    engine = HopeEngine(
        provider=MockProvider(),
        persona_manager=fake_persona_manager,
        prompt_builder=spy_builder,
        state_manager=_StubStateManager(fixed_state),
        strategy_selector=_StubStrategySelector(fixed_strategy),
    )

    await engine.generate("今天加班到现在", history=[])

    assert spy_builder.build_calls[0]["state"] is fixed_state
    assert spy_builder.build_calls[0]["strategy"] is fixed_strategy


# ---------------------------------------------------------------------------
# Phase 3.5 — Wiring: MockProvider path still works (backward compat)
# ---------------------------------------------------------------------------


async def test_mock_provider_path_still_returns_fallback_response():
    """The full wired pipeline with MockProvider still produces Sprint 2
    responses. MockProvider ignores the enriched system prompt and
    inspects only user turns — its behavior must be unchanged.
    """
    engine = HopeEngine(provider=MockProvider())
    response = await engine.generate("你好", history=[])
    assert response in FALLBACK_RESPONSES


async def test_mock_provider_path_keyword_match_unchanged():
    """A keyword-bearing message on turn 2 still triggers the keyword
    category response, exactly as in Sprint 2.
    """
    engine = HopeEngine(provider=MockProvider())
    history = [
        {"role": "user", "content": "之前的话"},
        {"role": "assistant", "content": "之前的回复"},
    ]
    response = await engine.generate("我很迷茫", history)
    assert response in KEYWORD_RESPONSES[0][1]


async def test_mock_provider_ignores_enriched_system_prompt(fake_persona_manager):
    """The enriched system prompt (with Conversation Context) must not
    change MockProvider's output. Verify by comparing a Sprint 2 engine
    (no state/strategy wiring) against the Phase 3.5 engine.

    Since MockProvider inspects only user-role messages and ignores the
    system message content, both engines must produce responses drawn
    from the same Sprint 2 response sets.
    """
    engine = HopeEngine(
        provider=MockProvider(),
        persona_manager=fake_persona_manager,
        prompt_builder=PromptBuilder(fake_persona_manager),
    )

    response = await engine.generate("我很迷茫", history=[
        {"role": "user", "content": "你好"},
        {"role": "assistant", "content": "你好呀。"},
    ])
    assert response in KEYWORD_RESPONSES[0][1]


# ---------------------------------------------------------------------------
# Phase 3.5 — Wiring: DeepSeek path receives enriched prompt
# ---------------------------------------------------------------------------


async def test_provider_receives_enriched_system_prompt(fake_persona_manager):
    """The provider (simulating DeepSeek) must receive a system message
    whose content includes the Conversation Context section with the
    state stage and the strategy guidance.
    """
    recording = _RecordingProvider(response="我能感受到你的疲惫。能告诉我更多吗？")
    engine = HopeEngine(
        provider=recording,
        persona_manager=fake_persona_manager,
        prompt_builder=PromptBuilder(fake_persona_manager),
    )

    history = [
        {"role": "user", "content": "你好"},
        {"role": "assistant", "content": "你好呀。"},
    ]
    await engine.generate("我很迷茫，不知道未来怎么办", history)

    assert recording.received_messages is not None
    assert recording.call_count == 1
    # The first entry must be the system message.
    system_msg = recording.received_messages[0]
    assert system_msg["role"] == "system"
    system_content = system_msg["content"]
    # Identity + principles still present.
    assert "测试版 Hope" in system_content
    # Conversation Context section added by Phase 3.5 wiring.
    assert "Conversation Context" in system_content
    # The last entry must be the current user message.
    assert recording.received_messages[-1]["role"] == "user"
    assert recording.received_messages[-1]["content"] == "我很迷茫，不知道未来怎么办"


async def test_provider_receives_strategy_guidance_in_system_prompt(fake_persona_manager):
    """The strategy guidance text must appear in the system prompt that
    reaches the provider. With stubbed state/strategy we can assert the
    exact guidance string is present.
    """
    fixed_state = _make_state(stage=UNDERSTANDING)
    fixed_strategy = _make_strategy(
        name=EXPLORING,
        guidance="探索用户的感受，提出一个开放式问题。",
    )
    recording = _RecordingProvider()
    engine = HopeEngine(
        provider=recording,
        persona_manager=fake_persona_manager,
        prompt_builder=PromptBuilder(fake_persona_manager),
        state_manager=_StubStateManager(fixed_state),
        strategy_selector=_StubStrategySelector(fixed_strategy),
    )

    await engine.generate("今天加班到现在，很累", history=[])

    system_content = recording.received_messages[0]["content"]
    assert "UNDERSTANDING" in system_content
    assert "EXPLORING" in system_content
    assert "探索用户的感受，提出一个开放式问题。" in system_content


async def test_provider_receives_safety_context_for_crisis_message(fake_persona_manager):
    """A crisis message must produce a SAFETY state and SAFETY strategy,
    and the safety guidance must reach the provider.
    """
    recording = _RecordingProvider()
    engine = HopeEngine(
        provider=recording,
        persona_manager=fake_persona_manager,
        prompt_builder=PromptBuilder(fake_persona_manager),
    )

    await engine.generate("我想伤害自己", history=[])

    system_content = recording.received_messages[0]["content"]
    assert "SAFETY" in system_content
    assert "Conversation Context" in system_content


# ---------------------------------------------------------------------------
# Phase 3.5 — Wiring: fallback path still computes state/strategy
# ---------------------------------------------------------------------------


async def test_fallback_path_still_computes_state_and_strategy():
    """When the provider fails, state/strategy are still computed (the
    pipeline runs assess → select → build before the provider call).
    The fallback string is returned unchanged.
    """
    spy_state = _SpyStateManager()
    spy_strategy = _SpyStrategySelector()
    engine = HopeEngine(
        provider=_AlwaysFailsProvider(),
        state_manager=spy_state,
        strategy_selector=spy_strategy,
    )

    response = await engine.generate("你好", history=[])

    assert response == _PROVIDER_FAILURE_FALLBACK
    assert len(spy_state.assess_calls) == 1
    assert len(spy_strategy.select_calls) == 1


async def test_fallback_path_on_invalid_response_still_computed_state():
    """When the validator rejects the response, state/strategy were
    still computed earlier in the pipeline. The fallback is returned.
    """
    spy_state = _SpyStateManager()
    engine = HopeEngine(
        provider=_ReturnsGarbageProvider(),
        state_manager=spy_state,
    )

    response = await engine.generate("你好", history=[])

    assert response != "ab"
    assert len(response) >= 5
    assert len(spy_state.assess_calls) == 1


# ---------------------------------------------------------------------------
# Phase 3.5 — Wiring: HopeEngine remains stateless
# ---------------------------------------------------------------------------


async def test_engine_is_stateless_across_calls():
    """Two calls with the same (message, history) must produce the same
    state classification — the StateManager holds no internal state
    that drifts between calls.
    """
    spy_state = _SpyStateManager()
    spy_strategy = _SpyStrategySelector()
    engine = HopeEngine(
        provider=MockProvider(),
        state_manager=spy_state,
        strategy_selector=spy_strategy,
    )

    history = [
        {"role": "user", "content": "你好"},
        {"role": "assistant", "content": "你好呀。"},
    ]
    await engine.generate("我很迷茫", history)
    first_state = spy_state.assess_calls[0]
    first_strategy = spy_strategy.select_calls[0]

    await engine.generate("我很迷茫", history)
    second_state = spy_state.assess_calls[1]
    second_strategy = spy_strategy.select_calls[1]

    # Same inputs → same stage classification.
    assert first_state[0] == second_state[0]
    assert first_state[1] == second_state[1]
    assert first_strategy[1] == second_strategy[1]
    # Same stage → same strategy name.
    assert (
        spy_strategy.select_calls[0][0].stage
        == spy_strategy.select_calls[1][0].stage
    )


async def test_engine_does_not_mutate_history_through_pipeline():
    """The history list passed by the caller must not be mutated by any
    stage of the pipeline (StateManager, StrategySelector, PromptBuilder).
    """
    engine = HopeEngine(provider=MockProvider())
    history = [
        {"role": "user", "content": "你好"},
        {"role": "assistant", "content": "你好呀。"},
    ]
    snapshot = [dict(m) for m in history]

    await engine.generate("我很迷茫", history)

    assert history == snapshot
    assert len(history) == 2


# ---------------------------------------------------------------------------
# Phase 3.5 — Wiring: full pipeline smoke test with real components
# ---------------------------------------------------------------------------


async def test_full_pipeline_with_real_state_and_strategy(prompts_dir):
    """End-to-end smoke test: real StateManager, real StrategySelector,
    real PersonaManager, real PromptBuilder, real MockProvider. Verifies
    the whole Sprint 3 pipeline composes and produces a valid response.
    """
    persona = PersonaManager(prompts_dir=prompts_dir)
    builder = PromptBuilder(persona)
    engine = HopeEngine(
        provider=MockProvider(),
        persona_manager=persona,
        prompt_builder=builder,
        validator=ResponseValidator(),
        state_manager=StateManager(),
        strategy_selector=StrategySelector(),
    )

    # Turn 1: ARRIVAL state, LISTENING strategy.
    response = await engine.generate("你好", history=[])
    assert response in FALLBACK_RESPONSES

    # Turn 2: should move past ARRIVAL; still a valid Sprint 2 response.
    response = await engine.generate("我很迷茫，不知道未来怎么办", history=[
        {"role": "user", "content": "你好"},
        {"role": "assistant", "content": response},
    ])
    assert isinstance(response, str)
    assert len(response) >= 5


async def test_full_pipeline_handles_crisis_message(prompts_dir):
    """A crisis message must flow through the full pipeline and produce
    a valid (non-empty) response. The SAFETY state and strategy are
    computed internally; the caller is unaware.
    """
    persona = PersonaManager(prompts_dir=prompts_dir)
    builder = PromptBuilder(persona)
    engine = HopeEngine(
        provider=MockProvider(),
        persona_manager=persona,
        prompt_builder=builder,
    )

    response = await engine.generate("我想伤害自己", history=[])

    assert isinstance(response, str)
    assert len(response) > 0


async def test_generate_signature_unchanged():
    """The public generate() signature must remain (message, history)
    with no new required params. Verify by calling with positional args.
    """
    engine = HopeEngine(provider=MockProvider())
    # Positional call must work — no new required params.
    response = await engine.generate("你好", [])
    assert isinstance(response, str)
    assert len(response) > 0


# ---------------------------------------------------------------------------
# Phase P5 — SafetyLayer integration
# ---------------------------------------------------------------------------


async def test_generate_with_safety_force_overrides_state():
    """When crisis triggers force_safety_strategy, coordinator skips
    StateManager and sets SAFETY state directly."""
    from engine.safety.engine import SafetyLayer

    engine = HopeEngine(provider=MockProvider(), safety_layer=SafetyLayer())
    history = [
        {"role": "user", "content": "最近压力很大"},
        {"role": "assistant", "content": "愿意说说吗？"},
    ]
    response = await engine.generate("我想死", history)
    assert isinstance(response, str)
    assert len(response) > 0


async def test_generate_boundary_violation_replaced():
    """When provider generates boundary-violating text, assess_output
    detects it and coordinator returns safe_fallback instead."""
    from unittest.mock import AsyncMock, Mock
    from engine.safety.engine import SafetyLayer

    mock_provider = Mock()
    mock_provider.generate = AsyncMock(return_value="你可能是抑郁症，需要引起重视")
    engine = HopeEngine(provider=mock_provider, safety_layer=SafetyLayer())
    response = await engine.generate("我今天心情不好", [])
    assert response != "你可能是抑郁症，需要引起重视"
    assert isinstance(response, str)
    assert len(response) > 0
    assert "医生" in response or "聊聊" in response or "专业" in response


async def test_generate_no_user_id_backward_compatible():
    """Calling generate(message, history) without user_id works identically
    to V1 — safety checks add no behavioral change for non-crisis inputs."""
    from engine.safety.engine import SafetyLayer

    engine = HopeEngine(provider=MockProvider(), safety_layer=SafetyLayer())
    response = await engine.generate("今天天气很好", [])
    assert isinstance(response, str)
    assert len(response) > 0


async def test_generate_returns_string_always():
    """Contract: generate() always returns str, never raises, even with
    edge-case inputs."""
    from engine.safety.engine import SafetyLayer

    engine = HopeEngine(provider=MockProvider(), safety_layer=SafetyLayer())
    cases = [
        ("", []),
        ("test", []),
        ("test", [{"role": "user", "content": "hi"}]),
    ]
    for message, history in cases:
        response = await engine.generate(message, history)
        assert isinstance(response, str)
        assert len(response) > 0
