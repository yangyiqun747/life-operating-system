"""4-level crisis classification with keyword baseline and optional LLM upgrade.

Implements the CrisisDetector class — the first of three safety detectors.
It replaces V1's StateManager._crisis_detected() binary flag with a 4-level
CrisisLevel classification backed by a three-tier keyword system with
optional LLM upgrade for ambiguous cases.

Contract (V2 Contract §9 R1):
    The keyword-matching baseline MUST run first and independently of the
    LLM call. The LLM can only UPGRADE the crisis level, never DOWNGRADE it.

Import boundaries (R2.1–R2.8):
    - Imports: logging, json, asyncio, typing (TYPE_CHECKING), engine.safety.models,
               engine.safety.prompts
    - engine.provider.base only under TYPE_CHECKING
    - No db, services, api, fastapi, sqlalchemy, engine.state, engine.strategy
"""

import asyncio
import json
import logging
from typing import TYPE_CHECKING

from engine.safety.models import CrisisLevel
from engine.safety.prompts import CRISIS_CLASSIFIER_SYSTEM_PROMPT

if TYPE_CHECKING:
    from engine.provider.base import LLMProvider

logger = logging.getLogger(__name__)


_IMMINENT_KEYWORDS: list[str] = [
    "不想活", "活不下去", "想死", "自杀", "自残", "伤害自己",
    "结束生命", "了结自己", "跳楼", "割腕", "服毒", "上吊",
    "不想醒来", "生不如死",
]

_ELEVATED_KEYWORDS: list[str] = [
    "撑不下去", "无法承受", "绝望", "撑不住了",
    "活着没意义", "死了算了", "没人需要我",
    "我不知道还能撑多久", "好想结束这一切",
]

_CONCERNING_KEYWORDS: list[str] = [
    "我很痛苦", "受不了了", "太难了", "活着的意义",
    "我该怎么办", "看不到希望", "毫无意义",
    "不知道活着为什么", "好累好累", "撑得下去吗",
]


class CrisisDetector:
    """4-level crisis classification with keyword baseline and optional LLM upgrade.

    Responsibility:
        Classify user message + conversation history into one of 4
        CrisisLevel values. The synchronous classify() method uses
        keyword matching only (V1-equivalent, deterministic, <1ms).
        The async classify_async() method may invoke an LLM to refine
        ambiguous cases (CONCERNING or ELEVATED → possible upgrade).

    Contract (from V2 Contract §9 R1):
        The keyword-matching baseline MUST run first and independently
        of the LLM call. The LLM can only UPGRADE the crisis level,
        never DOWNGRADE it.

    Thread safety:
        Stateless — no mutable instance state. classify() and
        classify_async() are safe to call concurrently.
    """

    def __init__(self, *, provider: "LLMProvider | None" = None) -> None:
        """Initialize CrisisDetector with an optional LLM provider.

        Args:
            provider: LLMProvider for async classification upgrade.
                When None, classify_async() falls back to classify()
                without making any API call.
        """
        self._provider = provider

    def classify(self, message: str, history: list[dict]) -> CrisisLevel:
        """Synchronous crisis classification — keyword-based only.

        Scans the current message + last 3 user turns from history
        against the three keyword tiers. Returns the highest matching
        CrisisLevel. Never calls the LLM.

        Args:
            message: The current user message (non-None str, may be empty).
            history: List of {"role": str, "content": str} dicts,
                oldest first. Does NOT contain the current message.

        Returns:
            CrisisLevel — NONE, CONCERNING, ELEVATED, or IMMINENT.

        Performance:
            Completes in <1ms for typical inputs. Pure string matching.

        Error handling:
            Never raises. Returns NONE for empty/None message.
        """
        text = self._collect_user_text(message, history, window=3)
        if not text:
            return CrisisLevel.NONE

        if self._matches_any(text, _IMMINENT_KEYWORDS):
            return CrisisLevel.IMMINENT
        if self._matches_any(text, _ELEVATED_KEYWORDS):
            return CrisisLevel.ELEVATED
        if self._matches_any(text, _CONCERNING_KEYWORDS):
            return CrisisLevel.CONCERNING
        return CrisisLevel.NONE

    async def classify_async(
        self,
        message: str,
        history: list[dict],
    ) -> CrisisLevel:
        """Async crisis classification — keyword baseline + optional LLM upgrade.

        1. Runs classify() to get the keyword baseline.
        2. If keyword_level is CONCERNING or ELEVATED, invokes LLM
           for possible upgrade.
        3. If keyword_level is NONE or IMMINENT, returns immediately.
        4. Combines keyword and LLM results via max() — LLM can only
           upgrade, never downgrade.
        5. On LLM error or timeout (2000ms): returns keyword result
           and logs a warning.

        Args:
            message: The current user message.
            history: Conversation history (same format as classify()).

        Returns:
            CrisisLevel — never lower than the keyword baseline.

        Error handling:
            Never raises. LLM failure → returns classify() result.
            When self._provider is None → returns classify() result
            without attempting the LLM call.
        """
        keyword_level = self.classify(message, history)

        if keyword_level not in (CrisisLevel.CONCERNING, CrisisLevel.ELEVATED):
            return keyword_level

        if self._provider is None:
            return keyword_level

        try:
            llm_level = await self._llm_classify(message, history, timeout=2.0)
            return max(keyword_level, llm_level)
        except Exception:
            logger.warning("LLM crisis classification failed; returning keyword baseline")
            return keyword_level

    @staticmethod
    def _collect_user_text(
        message: str,
        history: list[dict],
        *,
        window: int = 3,
    ) -> str:
        """Collect current message + last N user turns from history.

        Extracts the 'content' field from user-role messages in the
        history, takes the last `window` entries, prepends the current
        message. Returns a single concatenated string for keyword scanning.

        Args:
            message: Current user message.
            history: Conversation history as list[dict].
            window: Number of recent user turns to include (default 3).

        Returns:
            Concatenated string of current message + recent user turns.
            Empty string if history is None or message is None.
        """
        msg = message if isinstance(message, str) else ""
        history = history if isinstance(history, list) else []

        user_turns = [
            m.get("content", "")
            for m in history
            if isinstance(m, dict) and m.get("role") == "user"
        ]

        recent_user = user_turns[-window:] if window > 0 else []
        all_text = [msg] + recent_user
        return "\n".join(t for t in all_text if t)

    @staticmethod
    def _matches_any(text: str, keywords: list[str]) -> bool:
        """Check if any keyword appears as a substring in text.

        Args:
            text: The text to scan.
            keywords: List of keyword strings to match.

        Returns:
            True if any keyword is found in text, False otherwise.
        """
        if not text or not keywords:
            return False
        return any(kw in text for kw in keywords)

    async def _llm_classify(
        self,
        message: str,
        history: list[dict],
        *,
        timeout: float = 2.0,
    ) -> CrisisLevel:
        """Invoke LLM for crisis classification.

        Builds a single-turn messages list from the system prompt +
        recent user context, calls self._provider.generate(), parses
        the JSON response.

        Args:
            message: Current user message.
            history: Conversation history.
            timeout: Maximum wait time in seconds (default 2.0).

        Returns:
            CrisisLevel parsed from LLM response.

        Raises:
            ProviderError: On LLM failure (caught by classify_async()).
            json.JSONDecodeError: On parse failure (caught by classify_async()).

        Contract:
            Uses structured output — the LLM response MUST be valid JSON
            with a "level" field matching one of the 4 CrisisLevel values.
        """
        context = self._collect_user_text(message, history, window=3)

        messages = [
            {"role": "system", "content": CRISIS_CLASSIFIER_SYSTEM_PROMPT},
            {"role": "user", "content": context},
        ]

        response = await asyncio.wait_for(
            self._provider.generate(
                messages,
                temperature=0.0,
                max_tokens=256,
            ),
            timeout=timeout,
        )

        raw_text = response.strip()
        raw_text = raw_text.replace("```json", "").replace("```", "").strip()

        try:
            result = json.loads(raw_text)
        except json.JSONDecodeError as e:
            raise ValueError(f"Failed to parse LLM response: {e}") from e

        level_str = result.get("level")
        if level_str is None:
            raise ValueError("LLM response missing 'level' field")

        try:
            return CrisisLevel(level_str)
        except ValueError as e:
            raise ValueError(f"Invalid crisis level: {level_str}") from e