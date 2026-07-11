"""
Strategy Selector.

Decides *how* Hope should respond this turn, given *where* the
conversation is. It answers the question from
docs/architecture/07_HOPE_ENGINE.md §6.2:

    "How should Hope respond at this moment?"

This implements stage 3 of the 7-stage Hope Engine workflow:

    Stage 1-2: StateManager.assess(message, history) → ConversationState
        "Where is this conversation right now?"

    Stage 3:   StrategySelector.select(state, message) → Strategy   ← THIS
        "Given where we are, how should Hope respond?"

    Stage 4-5: PromptBuilder.build(message, history, state, strategy)
        "Assemble the instructions for the LLM."

Design (see docs/sprints/SPRINT_03_STRATEGY_SELECTOR.md):

Six strategies (minimum viable range):

    LISTENING   — make space, acknowledge, do not push
    EXPLORING   — open questions that deepen understanding
    CLARIFYING  — targeted questions that resolve ambiguity
    REFLECTING  — mirror back observations with tentative language
    ENCOURAGING — recognize movement, name specific shifts
    SAFETY      — prioritize safety over reflection or exploration

The strategy is a *guidance string*, not a code path. It changes the
instructions the LLM receives, not Hope's internal logic. Adding a new
strategy or tuning guidance is a text edit, not a code change.

Statelessness:
    The StrategySelector holds no internal state. Calling ``select()``
    twice with the same (state, message) always produces the same
    Strategy. It is safe to share a single instance across conversations
    (and the HopeEngine will do so).

Boundary:
    StrategySelector does NOT:
      - generate responses (that is the LLM provider's job)
      - call the LLM
      - access memory
      - access the database
      - modify conversation state
    It only receives: (ConversationState, message: str)
    It only returns:  Strategy
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import List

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

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Strategy name constants
# ---------------------------------------------------------------------------

LISTENING = "LISTENING"
EXPLORING = "EXPLORING"
CLARIFYING = "CLARIFYING"
REFLECTING = "REFLECTING"
ENCOURAGING = "ENCOURAGING"
SAFETY = "SAFETY"

ALL_STRATEGIES = (
    LISTENING,
    EXPLORING,
    CLARIFYING,
    REFLECTING,
    ENCOURAGING,
    SAFETY,
)

# Priority values. SAFETY overrides everything; all others share the
# default priority. Used for logging and future multi-strategy resolution.
_PRIORITY_SAFETY = 100
_PRIORITY_DEFAULT = 10


# ---------------------------------------------------------------------------
# Strategy dataclass
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Strategy:
    """The conversational approach Hope takes this turn.

    Frozen so it cannot be accidentally mutated mid-pipeline. Produced
    by ``StrategySelector.select()`` and consumed by
    ``PromptBuilder.build()`` (once Phase 3.4 wires them together).

    Attributes:
        name: One of the 6 strategy name constants (LISTENING, EXPLORING,
            CLARIFYING, REFLECTING, ENCOURAGING, SAFETY).
        guidance: A short prompt fragment (Chinese) injected into the
            system prompt. This is the actual instruction the LLM
            receives — it shapes tone, structure, and behavior for this
            turn. NOT the response text itself.
        priority: Higher = overrides lower. SAFETY has the highest
            priority (100). All others have priority 10. Used for
            logging and future multi-strategy resolution.
    """

    name: str
    guidance: str
    priority: int


# ---------------------------------------------------------------------------
# Guidance texts (prompt fragments injected into the system prompt)
# ---------------------------------------------------------------------------

# LISTENING — general / EXPRESSION stage.
_LISTENING_GUIDANCE = (
    "本回合策略：倾听。请简短回应，确认你听到了用户的话。"
    "不要急于提问或给出观察。用温和的语言邀请用户继续。"
    "回复长度不超过两句话。"
)

# LISTENING — ARRIVAL variant (welcome flavor).
_LISTENING_ARRIVAL_GUIDANCE = (
    "本回合策略：倾听（开场）。这是对话的开始，让用户感到被欢迎。"
    "请简短回应，确认你听到了用户的话。"
    "不要急于提问或给出观察。用温和的语言邀请用户继续。"
    "回复长度不超过两句话。"
)

# LISTENING — RETURN variant (closing flavor).
_LISTENING_RETURN_GUIDANCE = (
    "本回合策略：倾听（收尾）。用户正在结束对话。"
    "不要开启新话题，温和地收尾。"
    "肯定用户在对话中分享的内容，把门留着。"
    "回复长度不超过两句话。"
)

_EXPLORING_GUIDANCE = (
    "本回合策略：探索。用户已经分享了足够的内容。"
    "请提出一个开放式问题，帮助用户深入探索感受、背景或意义。"
    "一次只问一个问题。保持好奇，不要给结论。"
)

_CLARIFYING_GUIDANCE = (
    "本回合策略：澄清。用户的表达比较模糊或包含未定义的抽象词。"
    "请提出一个有针对性的问题，帮助用户明确具体含义。"
    "不要在意义清楚之前开始探索。一次只问一个问题。"
)

_REFLECTING_GUIDANCE = (
    "本回合策略：反思。请用试探性语言回应用户分享的内容。"
    "指出你观察到的模式，每个观察都基于对话中的具体证据。"
    "使用“也许”、“我注意到”、“有没有可能”等措辞。"
    "不要给结论，以一个问题结束。"
)

_ENCOURAGING_GUIDANCE = (
    "本回合策略：鼓励。用户正在整合反思，表达了一种转变。"
    "请具体地认可这种进展，指出用户表达中发生改变的确切地方。"
    "不要泛泛地赞美（如“你真棒”）。命名具体的转变。"
    "保持简短，把空间留给用户。"
)

_SAFETY_GUIDANCE = (
    "本回合策略：安全关怀。用户可能正处于困难时刻。"
    "保持温暖和在场。不要试图解决危机。不要诊断。"
    "温和地建议寻求现实中的支持（信任的人、专业帮助）。"
    "回复应简短、关切、不施加压力。不要拒绝回应。"
)


# ---------------------------------------------------------------------------
# Vagueness heuristic (EXPLORING vs CLARIFYING)
# ---------------------------------------------------------------------------

# Abstract self-evaluation words — when present without concrete context,
# the message is likely too vague to explore.
_ABSTRACT_SELF_EVAL: List[str] = [
    "失败", "没用", "迷茫", "不够好", "差", "落后", "糟糕", "不行",
]

# Concrete context indicators — their presence suggests the user has
# shared enough specifics to explore.
_CONTEXT_INDICATORS: List[str] = [
    "那天", "上周", "刚才", "昨天", "今天",
    "老板", "妈妈", "朋友", "同事",
    "加班", "吵架", "面试", "考试", "开会",
]

# Messages shorter than this (after stripping) are considered vague.
_VAGUE_MAX_LENGTH = 8


# ---------------------------------------------------------------------------
# StrategySelector
# ---------------------------------------------------------------------------


class StrategySelector:
    """Stateless selector that picks the conversational approach.

    Pure function of ``(state, message) → Strategy``. Holds no internal
    state. Safe to share a single instance across conversations (and the
    HopeEngine will do so once Phase 3.5 wires it in).

    Usage::

        selector = StrategySelector()
        strategy = selector.select(state, message)
        print(strategy.name)     # e.g. "EXPLORING"
        print(strategy.guidance)  # the prompt fragment for the LLM
    """

    def select(
        self,
        state: ConversationState,
        message: str,
    ) -> Strategy:
        """Pick the strategy for this turn.

        Args:
            state: The ``ConversationState`` produced by
                ``StateManager.assess()``. The selector trusts the
                state's stage — it does not re-classify.
            message: The current user message text. May be empty or
                None (handled defensively).

        Returns:
            A ``Strategy`` object with name, guidance, and priority.
        """
        # ---- Selection rules (first match wins) ----

        # RULE 0: SAFETY override — always checked first, before any
        # defensive guards. If the StateManager detected a crisis, the
        # strategy MUST be SAFETY regardless of message content (even
        # if the message is None). Downgrading to LISTENING here would
        # be a safety regression.
        if state.stage == SAFETY:
            logger.info("Strategy=SAFETY (priority=100) for SAFETY state.")
            return Strategy(
                name=SAFETY,
                guidance=_SAFETY_GUIDANCE,
                priority=_PRIORITY_SAFETY,
            )

        # Defensive: None message → LISTENING safe fallback. An absent
        # message is a programming error, not a vague user input — do
        # not subject it to the vagueness heuristic. (Checked after
        # SAFETY so crisis states are never downgraded.)
        if message is None:
            logger.warning(
                "StrategySelector.select() received message=None; "
                "falling back to LISTENING."
            )
            return Strategy(
                name=LISTENING,
                guidance=_LISTENING_GUIDANCE,
                priority=_PRIORITY_DEFAULT,
            )

        msg = message if isinstance(message, str) else str(message or "")

        # RULE 1: ARRIVAL — welcome, make space.
        if state.stage == ARRIVAL:
            return Strategy(
                name=LISTENING,
                guidance=_LISTENING_ARRIVAL_GUIDANCE,
                priority=_PRIORITY_DEFAULT,
            )

        # RULE 2: RETURN — close gracefully.
        if state.stage == RETURN:
            return Strategy(
                name=LISTENING,
                guidance=_LISTENING_RETURN_GUIDANCE,
                priority=_PRIORITY_DEFAULT,
            )

        # RULE 3: GROWTH — recognize the movement.
        if state.stage == GROWTH:
            return Strategy(
                name=ENCOURAGING,
                guidance=_ENCOURAGING_GUIDANCE,
                priority=_PRIORITY_DEFAULT,
            )

        # RULE 4: REFLECTION — mirror back.
        if state.stage == REFLECTION:
            return Strategy(
                name=REFLECTING,
                guidance=_REFLECTING_GUIDANCE,
                priority=_PRIORITY_DEFAULT,
            )

        # RULE 5: UNDERSTANDING — decide between EXPLORING and CLARIFYING
        # based on whether the message is specific enough to explore.
        if state.stage == UNDERSTANDING:
            if self._is_vague(msg):
                logger.info(
                    "Strategy=CLARIFYING for UNDERSTANDING (vague message)."
                )
                return Strategy(
                    name=CLARIFYING,
                    guidance=_CLARIFYING_GUIDANCE,
                    priority=_PRIORITY_DEFAULT,
                )
            return Strategy(
                name=EXPLORING,
                guidance=_EXPLORING_GUIDANCE,
                priority=_PRIORITY_DEFAULT,
            )

        # RULE 6: EXPRESSION (default) + unknown stages → LISTENING.
        # Unknown stages fall through here as a safe fallback.
        return Strategy(
            name=LISTENING,
            guidance=_LISTENING_GUIDANCE,
            priority=_PRIORITY_DEFAULT,
        )

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _is_vague(message: str) -> bool:
        """Return True if the message is too vague to explore.

        A message is vague if:
        - Its length (after stripping) is less than 8 characters, OR
        - It contains abstract self-evaluation words without any
          concrete context indicators.

        Examples::

            "我很失败。"              → True  (< 8 chars, abstract term)
            "我不够好"               → True  (< 8 chars, abstract term)
            "嗯"                     → True  (< 8 chars)
            "我最近工作压力很大，每天加班" → False (>= 8 chars, has "加班")
            "老板今天又批评了我"      → False (has "老板" and "今天")
        """
        msg = message.strip() if isinstance(message, str) else ""

        # Short messages are almost always vague.
        if len(msg) < _VAGUE_MAX_LENGTH:
            return True

        has_abstract = any(kw in msg for kw in _ABSTRACT_SELF_EVAL)
        has_context = any(kw in msg for kw in _CONTEXT_INDICATORS)

        # Abstract self-evaluation without concrete context → vague.
        return has_abstract and not has_context
