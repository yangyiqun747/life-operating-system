"""
Prompt Builder.

Turns (current user message, prior history) into the full chat-message
list that an LLM provider consumes:

    [ system: identity + principles ]
    [ user / assistant / ... ]        ← prior history
    [ user: current message ]         ← current turn

Why this is a separate module:
    - Keeps the "how do we talk to an LLM" knowledge in one place.
      PersonaManager owns *what* Hope is; PromptBuilder owns *how* that
      becomes a chat completion request.
    - When context window management arrives (Sprint 4+), this is the
      single place that truncates / summarizes history.

Boundary:
    PromptBuilder is pure: same inputs → same outputs. It does not call
    the provider, does not read files (PersonaManager does that), and
    does not mutate history.

Input shape for `history`:
    A list of dicts, each {"role": "user"|"assistant", "content": str}.
    The history does NOT include the current user message — that is
    passed separately as `message` so the builder can append it last.

Output shape:
    A list of dicts ready for `LLMProvider.generate(messages=...)`,
    each {"role": "system"|"user"|"assistant", "content": str}, with
    exactly one system message at index 0.
"""

from __future__ import annotations

from typing import List

from config.settings import settings
from engine.persona.manager import PersonaManager


class PromptBuilder:
    """Assembles the chat-message list sent to the LLM provider."""

    def __init__(self, persona_manager: PersonaManager) -> None:
        self._persona = persona_manager

    def build(
        self,
        message: str,
        history: List[dict],
        *,
        max_history_turns: int | None = None,
    ) -> List[dict]:
        """Build the chat-message list.

        Args:
            message: The current user message text.
            history: Prior conversation turns (oldest first), each a
                dict with "role" ("user" or "assistant") and "content".
                Must NOT already contain the current `message`.
            max_history_turns: Optional cap on how many prior turns to
                include. If None, falls back to
                settings.MAX_CONVERSATION_HISTORY. The most recent turns
                are kept when truncation is required.

        Returns:
            List of chat messages, starting with the system prompt,
            followed by the (possibly truncated) history, then the
            current user message.
        """
        system_prompt = self._persona.load_full_persona()
        messages: List[dict] = [
            {"role": "system", "content": system_prompt}
        ]

        # Truncate history if it exceeds the cap. Keep the most recent
        # turns so the conversation's immediate context is preserved.
        cap = max_history_turns if max_history_turns is not None else settings.MAX_CONVERSATION_HISTORY
        truncated = self._truncate_history(history, cap)
        messages.extend(truncated)

        # Current user turn always goes last.
        messages.append({"role": "user", "content": message})
        return messages

    @staticmethod
    def _truncate_history(history: List[dict], cap: int) -> List[dict]:
        """Keep at most `cap` most recent history turns.

        A "turn" here is a single message dict (user OR assistant), so
        cap=20 keeps the last 20 messages. We filter to known roles to
        avoid leaking unexpected entries into the provider call.
        """
        if cap <= 0 or not history:
            return []

        # Keep only valid chat roles; system messages should never
        # appear in user-supplied history, but we defend against it.
        clean = [
            m for m in history
            if m.get("role") in ("user", "assistant") and m.get("content")
        ]
        if len(clean) <= cap:
            return clean
        return clean[-cap:]
