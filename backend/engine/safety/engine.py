"""SafetyLayer orchestrator — single entry point for safety assessment.

SafetyLayer composes CrisisDetector, ToneMonitor, and BoundaryGuard into
a unified safety pipeline with two phases:
    - PRE-GENERATION: assess_input() / assess_input_async()
    - POST-GENERATION: assess_output()

Each phase produces a SafetyDecision — never raises, never returns None.
"""

import logging

from engine.provider.base import LLMProvider
from engine.safety.models import CrisisLevel, SafetyDecision, ToneAlert, BoundaryViolation
from engine.safety.crisis_detector import CrisisDetector
from engine.safety.tone_monitor import ToneMonitor
from engine.safety.boundary_guard import BoundaryGuard, _BOUNDARY_FALLBACKS

logger = logging.getLogger(__name__)


class SafetyLayer:
    """Orchestrate all three safety dimensions into a unified assessment.

    Responsibility:
        SafetyLayer is the single entry point for safety assessment.
        It composes CrisisDetector, ToneMonitor, and BoundaryGuard
        into a pre-generation input check and a post-generation output check.
        It does not perform detection itself — it delegates to the three
        detectors and assembles their results into a SafetyDecision.

        The SafetyLayer is the ONLY module that imports all three detectors.
        Callers interact with SafetyLayer, never with individual detectors
        directly (except in unit tests for those detectors).

    Design:
        - Constructor accepts an optional LLMProvider. When None,
          CrisisDetector.classify_async() falls back to keyword-only
          classification.
        - assess_input() is synchronous — keyword-only crisis check.
          Called on EVERY generate() regardless of user_id.
        - assess_input_async() is async — may invoke LLM for ambiguous
          crisis cases. Used when user_id is available (returning users).
        - assess_output() is synchronous — post-generation boundary check.
          Called on EVERY generate() after response generation.

    Thread safety:
        SafetyLayer holds references to three stateless detectors.
        All detector methods are thread-safe (no mutable instance state).
        SafetyLayer itself is stateless between calls.

    Contract (from V2 Contract §4.2):
        assess_input called BEFORE generation on every generate().
        assess_output called AFTER generation on every generate().
        Both methods return SafetyDecision — never raise, never return None.
    """

    def __init__(self, *, provider: LLMProvider | None = None):
        """Initialize SafetyLayer with an optional LLM provider.

        The provider is passed to CrisisDetector for async classification.
        When None, CrisisDetector.classify_async() uses keyword-only
        classification — suitable for anonymous users (V1 compat).

        All three detectors are instantiated here. They are stateless
        and safe for concurrent use.

        Args:
            provider: Optional LLMProvider for crisis LLM escalation.
                When None, async classification degrades gracefully
                to keyword-only. Injectable for testing (MockProvider).
        """
        self._crisis = CrisisDetector(provider=provider)
        self._tone = ToneMonitor()
        self._boundary = BoundaryGuard()

    def assess_input(
        self,
        message: str,
        history: list[dict],
    ) -> SafetyDecision:
        """Assess user input for crisis severity and tone issues.

        Called BEFORE generation on every generate() call.
        This is the synchronous path — keyword-only crisis check.
        Completes in <5ms.

        Pipeline:
            1. CrisisDetector.classify(message, history) → CrisisLevel
            2. ToneMonitor.monitor(message, history) → list[ToneAlert]
            3. Assemble SafetyDecision (see §5.1)

        Args:
            message: The current user message (non-None str, may be empty).
            history: List of {"role": str, "content": str} dicts,
                oldest first. Does NOT contain the current message.

        Returns:
            SafetyDecision — never returns None. Never raises.

        Performance:
            Completes in <5ms for typical inputs.
            CrisisDetector.classify() < 1ms + ToneMonitor.monitor() < 2ms.
        """
        try:
            crisis_level = self._crisis.classify(message, history)
        except Exception as e:
            logger.error("CrisisDetector.classify() raised", exc_info=True)
            crisis_level = CrisisLevel.NONE

        try:
            tone_alerts = self._tone.monitor(message, history)
        except Exception as e:
            logger.error("ToneMonitor.monitor() raised", exc_info=True)
            tone_alerts = []

        return SafetyDecision(
            crisis_level=crisis_level,
            tone_alerts=tone_alerts,
            boundary_violations=[],
            force_safety_strategy=crisis_level in (CrisisLevel.ELEVATED, CrisisLevel.IMMINENT),
            input_safe=True,
            output_safe=True,
            safe_fallback=None,
        )

    async def assess_input_async(
        self,
        message: str,
        history: list[dict],
    ) -> SafetyDecision:
        """Assess user input with optional LLM crisis escalation.

        Called BEFORE generation when user_id is available (V2 callers).
        Uses CrisisDetector.classify_async() which may invoke an LLM
        for ambiguous CONCERNING/ELEVATED keyword results.

        Pipeline:
            1. CrisisDetector.classify_async(message, history) → CrisisLevel
               (may call LLM; LLM failure → falls back to keyword result)
            2. ToneMonitor.monitor(message, history) → list[ToneAlert]
            3. Assemble SafetyDecision (see §5.1)

        Args:
            message: The current user message.
            history: Conversation history (same format as assess_input).

        Returns:
            SafetyDecision — never returns None. Never raises.
            On LLM failure, crisis_level defaults to keyword-only result.

        Performance:
            Keyword path: <5ms (identical to assess_input).
            LLM path: 500–2000ms (provider-dependent).
        """
        try:
            crisis_level = await self._crisis.classify_async(message, history)
        except Exception as e:
            logger.error("CrisisDetector.classify_async() raised", exc_info=True)
            crisis_level = CrisisLevel.NONE

        try:
            tone_alerts = self._tone.monitor(message, history)
        except Exception as e:
            logger.error("ToneMonitor.monitor() raised", exc_info=True)
            tone_alerts = []

        return SafetyDecision(
            crisis_level=crisis_level,
            tone_alerts=tone_alerts,
            boundary_violations=[],
            force_safety_strategy=crisis_level in (CrisisLevel.ELEVATED, CrisisLevel.IMMINENT),
            input_safe=True,
            output_safe=True,
            safe_fallback=None,
        )

    def assess_output(self, response: str) -> SafetyDecision:
        """Check Hope's generated response for boundary violations.

        Called AFTER generation on every generate() call.
        Runs BoundaryGuard.check() against the response text.
        Completes in <3ms for typical 500-char response.

        Pipeline:
            1. BoundaryGuard.check(response) → list[BoundaryViolation]
            2. IF violations: output_safe=False, safe_fallback set
               IF no violations: output_safe=True, safe_fallback=None

        Args:
            response: Hope's generated response text (post-Validation).

        Returns:
            SafetyDecision — never returns None. Never raises.
            When output_safe=False, safe_fallback contains the replacement
            text from the first violation's fallback message.

        Performance:
            Completes in <3ms for a 500-character response.
            BoundaryGuard.check() runs 7 pre-compiled regex searches.
        """
        try:
            violations = self._boundary.check(response)
        except Exception as e:
            logger.error("BoundaryGuard.check() raised — potentially dangerous!", exc_info=True)
            violations = []

        if violations:
            violation = violations[0]
            safe_fallback = _BOUNDARY_FALLBACKS.get(violation.rule, None)
            return SafetyDecision(
                crisis_level=CrisisLevel.NONE,
                tone_alerts=[],
                boundary_violations=violations,
                force_safety_strategy=False,
                input_safe=True,
                output_safe=False,
                safe_fallback=safe_fallback,
            )

        return SafetyDecision(
            crisis_level=CrisisLevel.NONE,
            tone_alerts=[],
            boundary_violations=[],
            force_safety_strategy=False,
            input_safe=True,
            output_safe=True,
            safe_fallback=None,
        )