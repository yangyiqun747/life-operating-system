"""
Prompt Builder.

Turns (current user message, prior history) into the full chat-message
list that an LLM provider consumes:

    [ system: identity + principles (+ state + strategy) ]
    [ system: memory context ]                              ← Sprint 5.1
    [ user / assistant / ... ]                              ← prior history
    [ user: current message ]                               ← current turn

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

Sprint 5.1 — Memory Integration:
    Accepts an optional `memory_context` (RetrievalResult) and injects
    it into the system prompt per the Memory Injection Budget (§5.4).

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
    from engine.safety.models import SafetyDecision
    from engine.memory.models import RetrievalResult


_SAFETY_GUIDANCE: str = (
    "\n\nSafety Context:\n\n"
    "This conversation requires extra care. Hope should:\n"
    "- Prioritize emotional safety over exploration.\n"
    "- Avoid deep reflection or growth-oriented questions.\n"
    "- Be present, gentle, and non-directive.\n"
    "- If the user expresses distress, acknowledge it without minimizing.\n"
)

_MEMORY_USAGE_GUIDANCE: str = (
    "\n\n## Memory Usage Guidelines\n\n"
    "You have access to memories about the user. Use them with care:\n\n"
    "- Weave memories naturally into conversation. Never say 'according to my records' "
    "or 'my memory shows' or 'the database indicates'.\n"
    "- Reference at most ONE memory per response, unless the user explicitly asks "
    "about their past or memories.\n"
    "- The user's current statement ALWAYS overrides stored memory. If the user says "
    "something that contradicts a memory, trust the user — the memory may be outdated.\n"
    "- If unsure whether to reference a memory, DON'T. The cost of feeling invasive "
    "is higher than the cost of not referencing a relevant memory.\n"
    "- Never list memories as bullet points unless the user asks 'what do you remember "
    "about me?'\n"
    "- Do not mention dates, timestamps, or session numbers. Say 'you mentioned before' "
    "not 'according to the July 5th conversation'.\n"
)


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
        safety_context: "SafetyDecision | None" = None,
        memory_context: "RetrievalResult | None" = None,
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
            safety_context: Optional ``SafetyDecision`` produced by
                ``SafetyLayer.assess_input()``. When provided and
                ``force_safety_strategy`` is True, a safety guidance
                section is appended to the system prompt. When None,
                no safety context is added.
            memory_context: Optional ``RetrievalResult`` produced by
                ``MemoryManagerAgent.retrieve()``. When provided,
                L3 Core + L2 Temporary + L1 Context memories are
                injected into the system prompt per §5.2–§5.4.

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

        # Sprint 5.1: Inject Memory Context (§5.2)
        if memory_context is not None:
            system_prompt = self._append_memory_context(
                system_prompt, memory_context,
            )

        if safety_context is not None and safety_context.force_safety_strategy:
            system_prompt = self._append_safety_context(system_prompt)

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

    # ── Context sections ────────────────────────────────────────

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
    def _append_memory_context(
        system_prompt: str,
        memory: "RetrievalResult",
    ) -> str:
        """Inject Memory Context into the system prompt (§5.2–§5.4).

        Appends sections in priority order:
          1. Long-term Memories (L3 Core)
          2. Recent Context (L2 Temporary)
          3. Current Context (L1)
          4. Previous Session Summary

        Applies Memory Injection Budget (§5.4):
          L3 ≤ 400 tokens, L2 ≤ 300 tokens, L1 ≤ 200 tokens,
          total ≤ 900 tokens.

        When over budget, truncates L2 first, then L3, then L1.
        """
        parts: list[str] = []

        # Budgets (char-count approximation: ~1.5 chars/token for Chinese)
        budget_l3 = settings.MEMORY_INJECTION_BUDGET_L3
        budget_l2 = settings.MEMORY_INJECTION_BUDGET_L2
        budget_l1 = settings.MEMORY_INJECTION_BUDGET_L1

        # ── Previous Session Summary (§3.8) ─────────────────
        if memory.previous_summary:
            summary_text = memory.previous_summary
            # Truncate to ~100 tokens
            if len(summary_text) > 200:
                summary_text = summary_text[:197] + "..."
            parts.append(
                f"[Previous Session Summary]\n{summary_text}\n"
            )

        # ── L3 Core Memory (§5.4) ────────────────────────────
        if memory.l3_memories:
            l3_lines = []
            l3_chars = 0
            for m in memory.l3_memories:
                line = (
                    f"- {m.content} "
                    f"({m.memory_type} · importance: {m.importance:.1f})"
                )
                if l3_chars + len(line) > budget_l3 * 1.5:
                    break
                l3_lines.append(line)
                l3_chars += len(line)
            if l3_lines:
                parts.append(
                    "[Long-term Memories]\n" + "\n".join(l3_lines) + "\n"
                )

        # ── L2 Temporary Memory (§5.4) ───────────────────────
        if memory.l2_memories:
            l2_lines = []
            l2_chars = 0
            for m in memory.l2_memories:
                line = f"- {m.content}"
                if l2_chars + len(line) > budget_l2 * 1.5:
                    break
                l2_lines.append(line)
                l2_chars += len(line)
            if l2_lines:
                parts.append(
                    "[Recent Context]\n" + "\n".join(l2_lines) + "\n"
                )

        # ── L1 Context Memory (§5.4) ─────────────────────────
        if memory.l1_context:
            l1_lines = []
            l1_chars = 0
            for ctx in memory.l1_context:
                line = f"- {ctx}"
                if l1_chars + len(line) > budget_l1 * 1.5:
                    break
                l1_lines.append(line)
                l1_chars += len(line)
            if l1_lines:
                parts.append(
                    "[Current Context]\n" + "\n".join(l1_lines) + "\n"
                )

        if not parts:
            return system_prompt

        parts.insert(0, _MEMORY_USAGE_GUIDANCE)
        return system_prompt + "\n\n" + "\n".join(parts)

    @staticmethod
    def _append_safety_context(system_prompt: str) -> str:
        """Append safety guidance when crisis forces safety-first mode."""
        return system_prompt + _SAFETY_GUIDANCE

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
