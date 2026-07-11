"""
Prompt Builder.

Turns (current user message, prior history) into the full chat-message
list that an LLM provider consumes:

    [ system: identity + principles (+ state + strategy) ]
    [ user / assistant / ... ]                            ← prior history
    [ user: current message ]                             ← current turn

Why this is a separate module:
    - Keeps the "how do we talk to an LLM" knowledge in one place.
      PersonaManager owns *what* Hope is; PromptBuilder owns *how* that
      becomes a chat completion request.
    - When context window management arrives (Sprint 4+), this is the
      single place that truncates / summarizes history.

Boundary:
    PromptBuilder is pure: same inputs → same outputs. It does not call
    the provider, does not read files (PersonaManager does that), and
    does not mutate history. It does NOT classify state or select
    strategy — it only assembles what it is given.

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

from typing import TYPE_CHECKING, List, Optional

from config.settings import settings
from engine.persona.manager import PersonaManager

if TYPE_CHECKING:
    from engine.state.manager import ConversationState
    from engine.strategy.selector import Strategy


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
        state: Optional["ConversationState"] = None,
        strategy: Optional["Strategy"] = None,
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
            state: Optional ``ConversationState`` produced by
                ``StateManager.assess()``. When provided alongside
                ``strategy``, a "Conversation Context" section is
                appended to the system prompt with the state's stage.
                When None, Sprint 2 behavior is preserved.
            strategy: Optional ``Strategy`` produced by
                ``StrategySelector.select()``. When provided alongside
                ``state``, its name and guidance are appended to the
                system prompt. When None, Sprint 2 behavior is
                preserved.

        Returns:
            List of chat messages, starting with the system prompt,
            followed by the (possibly truncated) history, then the
            current user message.
        """
        system_prompt = self._persona.load_full_persona()

        # When both state and strategy are provided, enrich the system
        # prompt with a conversation context section. When either is
        # None, maintain Sprint 2 behavior exactly (backward compatible).
        if state is not None and strategy is not None:
            system_prompt = self._append_context(
                system_prompt, state, strategy
            )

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
    def _append_context(
        system_prompt: str,
        state: "ConversationState",
        strategy: "Strategy",
    ) -> str:
        """Append a conversation context section to the system prompt.

        The section format:

            Conversation Context:

            State:
            {state.stage}

            Strategy:
            {strategy.name}

            Guidance:
            {strategy.guidance}

        This is the bridge between the intelligence layer (state +
        strategy) and the language layer (the LLM that reads the system
        prompt). The LLM uses this context to shape its response.
        """
        return (
            system_prompt
            + "\n\nConversation Context:\n\n"
            + f"State: \n{state.stage}\n\n"
            + f"Strategy: \n{strategy.name}\n\n"
            + f"Guidance: \n{strategy.guidance}\n"
        )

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
