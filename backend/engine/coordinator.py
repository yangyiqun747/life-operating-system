"""
Hope Engine — the product's intelligence layer.

Public API:
    HopeEngine — orchestrates safety → state → strategy → prompt → provider → validator.
    hope_engine — process-wide singleton used by ConversationService.

Architecture (Sprint 5.1, after Memory Integration):
    ┌──────────────────────────────────────────────────────────────────┐
    │ HopeEngine.generate(message, history, *, memory_context)          │
    │                                                                  │
    │  ★ Step 1: SafetyLayer.assess_input(message, history)           │
    │                                                                  │
    │  Step 2:   StateManager.assess(message, history) → ConversationState
    │                                                                  │
    │  Step 3:   StrategySelector.select(state, message) → Strategy    │
    │                                                                  │
    │  Step 4:   ★ MemoryManagerAgent.retrieve(message, preloaded)     │
    │            → RetrievalResult (L1+L2+L3+Summary)                  │
    │                                                                  │
    │  PersonaManager ─┐                                               │
    │                  ├─→ PromptBuilder.build(                        │
    │                  │       message, history,                       │
    │                  │       state=state, strategy=strategy,         │
    │                  │       safety_context=safety_input,            │
    │                  │       memory_context=retrieval                │
    │                  │   ) ──→ messages                              │
    │                  │                                 │             │
    │                  │                                 ▼             │
    │                  │              LLMProvider.generate()           │
    │                  │                                 │             │
    │                  │                                 ▼             │
    │                  │              ResponseValidator.validate      │
    │                  │                                 │             │
    │                  │              ★ Step 8: SafetyLayer.assess_output()
    │                  │                                 │             │
    │                  └─────────────────────────────────┴──► str     │
    └──────────────────────────────────────────────────────────────────┘

The pipeline with Memory:
    1. Safety Pre-check            ← SafetyLayer
    2. Conversation Understanding  ← StateManager
    3. State ID                    ← StateManager
    4. Strategy Selection          ← StrategySelector
    5. Memory Retrieval            ← MemoryManagerAgent (NEW)
    6. Context Assembly            ← PromptBuilder (+ memory)
    7. Prompt Construction         ← PromptBuilder (+ memory context)
    8. AI Generation               ← LLMProvider
    9. Response Validation         ← ResponseValidator
   10. Safety Post-check           ← SafetyLayer
   11. Return

Boundaries (Sprint 2 contract — still in force):
    HopeEngine MUST NOT:
      - access the database
      - manage user sessions
      - call frontend APIs
      - store conversation history
    HopeEngine only receives: message + history (+ memory_context)
    HopeEngine only returns:   response text

    Memory retrieval happens *before* HopeEngine.generate() — the caller
    (ConversationService) pre-loads memories from DB and passes them in.
    This keeps the engine/database boundary intact.
"""

from __future__ import annotations

import logging
from typing import List, Optional

from config.settings import settings
from engine.persona.manager import PersonaManager
from engine.prompt.builder import PromptBuilder
from engine.provider.base import LLMProvider, ProviderError
from engine.provider.mock import MockProvider
from engine.state.manager import SAFETY, ConversationState, StateManager
from engine.strategy.selector import StrategySelector
from engine.validator.response import ResponseValidator, ValidationResult
from engine.safety.engine import SafetyLayer

logger = logging.getLogger(__name__)


# A safe, always-valid fallback used only when the provider itself fails.
# Kept short and warm so the user is never left with no reply at all.
_PROVIDER_FAILURE_FALLBACK = (
    "我在这里。你愿意多说一点吗？"
)


class HopeEngine:
    """The cognitive operating system for Project Hope.

    Orchestrates the full pipeline with SafetyLayer + Memory integration:
        1. Safety Pre-check              ← SafetyLayer
        2. Conversation Understanding    ← StateManager
        3. State ID                      ← StateManager
        4. Strategy Selection            ← StrategySelector
        5. Memory Retrieval              ← MemoryManagerAgent (NEW)
        6. Context Assembly              ← PromptBuilder (+ memory)
        7. Prompt Construction           ← PromptBuilder (+ memory context)
        8. AI Generation                 ← LLMProvider
        9. Response Validation           ← ResponseValidator
       10. Safety Post-check             ← SafetyLayer
       11. Return

    The engine is constructed once and reused across all conversations.
    Per-conversation state lives in ConversationService, not here — the
    StateManager here is stateless and recomputes state from the
    ``(message, history)`` pair on every call.

    When a crisis is detected (ELEVATED or IMMINENT), the safety strategy
    is forced: StateManager is skipped and a SAFETY state is constructed
    directly. The PromptBuilder receives safety context to guide the LLM.
    """

    def __init__(
        self,
        provider: Optional[LLMProvider] = None,
        *,
        persona_manager: Optional[PersonaManager] = None,
        prompt_builder: Optional[PromptBuilder] = None,
        validator: Optional[ResponseValidator] = None,
        state_manager: Optional[StateManager] = None,
        strategy_selector: Optional[StrategySelector] = None,
        safety_layer: SafetyLayer | None = None,
        memory_agent=None,
    ) -> None:
        # Dependencies can be injected (tests) or default-constructed.
        self._persona = persona_manager or PersonaManager()
        self._prompt_builder = prompt_builder or PromptBuilder(self._persona)
        self._provider = provider or self._default_provider()
        self._validator = validator or ResponseValidator()
        self._state_manager = state_manager or StateManager()
        self._strategy_selector = strategy_selector or StrategySelector()
        self._safety = safety_layer or SafetyLayer()
        self._memory_agent = memory_agent

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def generate(
        self,
        message: str,
        history: List[dict],
        *,
        user_id: str | None = None,
        memory_context=None,  # Sprint 5.1: Optional RetrievalResult (external override)
        l1_context: list[str] | None = None,
        previous_summary: str | None = None,
    ) -> str:
        """Generate Hope's response for the current user turn.

        Args:
            message: The current user message text. Must not be None.
            history: Prior conversation turns (oldest first), each a
                dict {"role": "user"|"assistant", "content": str}.
                Must NOT include the current `message`.
            user_id: Optional user identifier. When provided, the async
                safety assessment path is used (allowing LLM escalation).
                When None, the synchronous keyword-only path is used for
                backward compatibility.
            memory_context: Sprint 5.1: Optional RetrievalResult from
                MemoryManagerAgent.retrieve(). When provided, L1+L2+L3
                memories are injected into the system prompt. If not provided
                and memory_agent is available, internal retrieval is performed.
            l1_context: Optional L1 context facts extracted from current session.
            previous_summary: Optional summary text from previous session.

        Returns:
            Hope's response text. Always a non-empty str — if the
            provider or validator fails, a safe fallback is returned
            so the user is never left without a reply.
        """
        # ── STEP 0: ★ Memory toggle gate (§7.5, §11.3) ──
        # When MEMORY_ENABLED is False, skip all memory work. The
        # downstream code already handles memory_context=None correctly
        # — PromptBuilder produces a normal prompt without memory
        # sections. Existing data is preserved (no deletion on disable).
        if not settings.MEMORY_ENABLED:
            memory_context = None

        # ── STEP 1 (NEW): Pre-generation safety check ──
        if user_id is not None:
            safety_input = await self._safety.assess_input_async(message, history)
        else:
            safety_input = self._safety.assess_input(message, history)

        logger.info("safety_check_input", extra={
            "crisis_level": safety_input.crisis_level.value,
            "force_safety_strategy": safety_input.force_safety_strategy,
            "tone_alert_count": len(safety_input.tone_alerts),
            "tone_alert_types": [a.alert_type for a in safety_input.tone_alerts],
        })

        # ── STEP 2: State (skip StateManager if safety forced) ──
        if safety_input.force_safety_strategy:
            turn_count = len([m for m in history if m.get("role") == "user"]) + 1
            state = ConversationState(
                stage=SAFETY,
                turn_count=turn_count,
                confidence=0.9,
                signals={"crisis_detected": True, "themes": [], "user_openness": None},
            )
        else:
            state = self._state_manager.assess(message, history)

        # ── STEP 5: Memory Retrieval (if enabled, agent available, no override) ──
        if (
            memory_context is None
            and settings.MEMORY_ENABLED
            and self._memory_agent is not None
            and user_id is not None
        ):
            try:
                memory_context = await self._memory_agent.retrieve(
                    user_id=user_id,
                    user_message=message,
                    stage=state.stage,
                    session_id=None,
                )
                if (l1_context or previous_summary) and memory_context:
                    from engine.memory.models import RetrievalResult
                    memory_context = RetrievalResult(
                        l3_memories=memory_context.l3_memories,
                        l2_memories=memory_context.l2_memories,
                        l1_context=l1_context or memory_context.l1_context,
                        previous_summary=previous_summary or memory_context.previous_summary,
                    )
            except Exception:
                logger.warning("Memory retrieval failed; proceeding without memory context.", exc_info=True)
                memory_context = None

        # ── STEP 5b: ★ Injection Safety Filter (§7.4) ──
        # Filter retrieved memories before PromptBuilder. Removes:
        #   · flagged memories the user didn't bring up
        #   · low-relevance memories (relevance < 0.15)
        #   · over-referenced memories (in last 3 assistant responses)
        #   · memories contradicted by the user's current statement
        # Fail-open (§14.3): on error, return unfiltered context so the
        # user is never left without a reply.
        if memory_context is not None and settings.MEMORY_ENABLED:
            try:
                from engine.memory.safety import InjectionSafetyFilter, get_flagged_ids
                _injection_filter = InjectionSafetyFilter()
                memory_context = _injection_filter.filter(
                    memory_context,
                    user_message=message,
                    recent_history=history,
                    flagged_memory_ids=get_flagged_ids(memory_context),
                )
            except Exception:
                logger.warning(
                    "Injection safety filter failed; proceeding unfiltered.",
                    exc_info=True,
                )

        # ── STEPS 3–4: Strategy + Prompt ──
        strategy = self._strategy_selector.select(state, message)
        messages = self._prompt_builder.build(
            message, history,
            state=state,
            strategy=strategy,
            safety_context=safety_input,
            memory_context=memory_context,  # Sprint 5.1
        )
        try:
            raw = await self._provider.generate(messages, max_tokens=settings.MAX_RESPONSE_TOKENS)
        except ProviderError as exc:
            logger.warning("LLM provider failed: %s. Using fallback.", exc)
            return _PROVIDER_FAILURE_FALLBACK
        except Exception as exc:  # pragma: no cover — defensive
            logger.exception("Unexpected provider error: %s", exc)
            return _PROVIDER_FAILURE_FALLBACK

        result: ValidationResult = self._validator.validate(raw)
        response_text = result.sanitized if result.is_valid else _PROVIDER_FAILURE_FALLBACK

        # ── STEP 8 (NEW): Post-generation boundary check ──
        safety_output = self._safety.assess_output(response_text)
        logger.info("safety_check_output", extra={
            "output_safe": safety_output.output_safe,
            "violation_count": len(safety_output.boundary_violations),
            "violation_rules": [v.rule for v in safety_output.boundary_violations],
            "replaced": not safety_output.output_safe,
        })

        if not safety_output.output_safe:
            return safety_output.safe_fallback

        # ── STEP 9: Return ──
        if result.is_valid:
            return result.sanitized
        if result.sanitized:
            return result.sanitized
        return _PROVIDER_FAILURE_FALLBACK

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _default_provider(self) -> LLMProvider:
        """Pick the default provider based on settings.LLM_PROVIDER.

        - "" / "mock"     → MockProvider (default; no network, no API key)
        - "deepseek"      → DeepSeekProvider (real LLM; Sprint 3.1)
        - anything else   → MockProvider (with a warning)

        DeepSeekProvider is imported lazily so the mock path never
        loads httpx. A missing API key raises at construction (fail
        fast on misconfiguration) rather than silently degrading.
        """
        name = (settings.LLM_PROVIDER or "").lower().strip()
        if name in ("", "mock"):
            return MockProvider()

        if name == "deepseek":
            # Lazy import: only load httpx + DeepSeekProvider when
            # the user has actually opted into the deepseek provider.
            from engine.provider.deepseek import DeepSeekProvider

            return DeepSeekProvider(
                api_key=settings.LLM_API_KEY,
                base_url=settings.LLM_BASE_URL,
                model=settings.LLM_MODEL,
                temperature=settings.LLM_TEMPERATURE,
                max_retries=settings.LLM_MAX_RETRIES,
                connect_timeout=settings.LLM_TIMEOUT_CONNECT,
                read_timeout=settings.LLM_TIMEOUT_READ,
            )

        logger.warning(
            "Unknown LLM_PROVIDER=%r; falling back to MockProvider.",
            name,
        )
        return MockProvider()


# Process-wide singleton.
# ConversationService imports this directly; tests construct their own
# HopeEngine instance with injected fakes instead of using the singleton.
hope_engine = HopeEngine()
