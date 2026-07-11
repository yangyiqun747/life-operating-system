"""
Hope Engine — the product's intelligence layer.

Public API:
    HopeEngine — orchestrates persona → prompt → provider → validator.
    hope_engine — process-wide singleton used by ConversationService.

Architecture (Sprint 2):
    ┌─────────────────────────────────────────────────────────────┐
    │ HopeEngine.generate(message, history)                       │
    │                                                             │
    │  PersonaManager ─┐                                          │
    │                  ├─→ PromptBuilder.build() ──→ messages     │
    │                  │                                 │        │
    │                  │                                 ▼        │
    │                  │              LLMProvider.generate()      │
    │                  │                                 │        │
    │                  │                                 ▼        │
    │                  │              ResponseValidator.validate │
    │                  │                                 │        │
    │                  └─────────────────────────────────┴──► str │
    └─────────────────────────────────────────────────────────────┘

Boundaries (Sprint 2 contract — must not be violated):
    HopeEngine MUST NOT:
      - access the database
      - manage user sessions
      - call frontend APIs
      - store conversation history
    HopeEngine only receives: message + history
    HopeEngine only returns:   response text

Deferred to later sprints (do NOT implement here in Sprint 2):
    - Conversation State Manager (state/manager.py)        → Sprint 3
    - Strategy Selector (strategy/selector.py)             → Sprint 3
    - Memory System, Reflection Engine, Growth Mirror      → V1+
"""

from __future__ import annotations

import logging
from typing import List, Optional

from config.settings import settings
from engine.persona.manager import PersonaManager
from engine.prompt.builder import PromptBuilder
from engine.provider.base import LLMProvider, ProviderError
from engine.provider.mock import MockProvider
from engine.validator.response import ResponseValidator, ValidationResult

logger = logging.getLogger(__name__)


# A safe, always-valid fallback used only when the provider itself fails.
# Kept short and warm so the user is never left with no reply at all.
_PROVIDER_FAILURE_FALLBACK = (
    "我在这里。你愿意多说一点吗？"
)


class HopeEngine:
    """The cognitive operating system for Project Hope.

    Orchestrates the 7-stage workflow (Sprint 2 subset):
        1. (deferred) Conversation Understanding        → Sprint 3
        2. (deferred) State ID                          → Sprint 3
        3. (deferred) Strategy Selection                → Sprint 3
        4. Context Assembly        ← PromptBuilder
        5. Prompt Construction     ← PromptBuilder
        6. AI Generation           ← LLMProvider
        7. Response Validation     ← ResponseValidator

    The engine is constructed once and reused across all conversations.
    Per-conversation state lives in ConversationService, not here.
    """

    def __init__(
        self,
        provider: Optional[LLMProvider] = None,
        *,
        persona_manager: Optional[PersonaManager] = None,
        prompt_builder: Optional[PromptBuilder] = None,
        validator: Optional[ResponseValidator] = None,
    ) -> None:
        # Dependencies can be injected (tests) or default-constructed.
        self._persona = persona_manager or PersonaManager()
        self._prompt_builder = prompt_builder or PromptBuilder(self._persona)
        self._provider = provider or self._default_provider()
        self._validator = validator or ResponseValidator()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def generate(
        self,
        message: str,
        history: List[dict],
    ) -> str:
        """Generate Hope's response for the current user turn.

        Args:
            message: The current user message text. Must not be None.
            history: Prior conversation turns (oldest first), each a
                dict {"role": "user"|"assistant", "content": str}.
                Must NOT include the current `message`.

        Returns:
            Hope's response text. Always a non-empty str — if the
            provider or validator fails, a safe fallback is returned
            so the user is never left without a reply.
        """
        # Step 4 + 5: Context assembly + prompt construction.
        messages = self._prompt_builder.build(message, history)

        # Step 6: AI generation.
        try:
            raw = await self._provider.generate(
                messages,
                max_tokens=settings.MAX_RESPONSE_TOKENS,
            )
        except ProviderError as exc:
            logger.warning("LLM provider failed: %s. Using fallback.", exc)
            return _PROVIDER_FAILURE_FALLBACK
        except Exception as exc:  # pragma: no cover — defensive
            logger.exception("Unexpected provider error: %s", exc)
            return _PROVIDER_FAILURE_FALLBACK

        # Step 7: Response validation.
        result: ValidationResult = self._validator.validate(raw)
        if result.is_valid:
            return result.sanitized

        # Invalid but salvageable → use sanitized version and log.
        logger.info(
            "Response validation failed (%s). Using sanitized fallback.",
            result.error,
        )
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
