"""
Conversation State Manager.

Derives the current conversation phase from (message, history) using
deterministic rules — no LLM classification, no database, no session
state.

This implements stages 1–2 of the 7-stage Hope Engine workflow:
    1. Conversation Understanding — what is the user expressing?
    2. State Identification — what phase is this conversation in?

Design (see docs/sprints/SPRINT_03_REAL_INTELLIGENCE.md §3):

Seven stages (refining the six from docs/architecture/07_HOPE_ENGINE.md
§6.1 — "SAFETY" is added as a first-class override stage; "RETURN"
replaces "FOLLOW_UP"):

    ARRIVAL      — conversation just started
    SAFETY       — crisis signal detected (overrides everything)
    EXPRESSION   — user is sharing; Hope listens
    UNDERSTANDING — enough context to explore meaning
    REFLECTION   — user ready to receive a mirror
    GROWTH       — user integrating, considering next steps
    RETURN       — conversation winding down

Key principle (from 07_HOPE_ENGINE.md §6.1):
    "The state represents the conversation. It does not define the
     person."

Statelessness:
    The StateManager stores nothing between calls. Every assess()
    invocation recomputes the state from scratch by examining the
    full history + current message. This keeps the engine boundary
    intact — when a database arrives (Sprint 4+), ConversationService
    loads history from the DB and passes it here unchanged.

Boundary:
    StateManager does NOT:
      - access the database
      - manage sessions
      - call the frontend
      - store conversation history
      - modify ConversationService
    It only receives: message (str) + history (list[dict])
    It only returns:  ConversationState
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Stage constants
# ---------------------------------------------------------------------------

ARRIVAL = "ARRIVAL"
SAFETY = "SAFETY"
EXPRESSION = "EXPRESSION"
UNDERSTANDING = "UNDERSTANDING"
REFLECTION = "REFLECTION"
GROWTH = "GROWTH"
RETURN = "RETURN"

ALL_STAGES = (
    ARRIVAL,
    SAFETY,
    EXPRESSION,
    UNDERSTANDING,
    REFLECTION,
    GROWTH,
    RETURN,
)


# ---------------------------------------------------------------------------
# State object
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ConversationState:
    """Immutable snapshot of the conversation's current phase.

    Frozen so it cannot be accidentally mutated mid-pipeline. A new
    state is produced for each ``assess()`` call — state is never
    persisted across calls.

    Attributes:
        stage: One of the 7 stage constants above.
        turn_count: Number of user turns so far, including the current
            message.
        confidence: 0.0–1.0, how certain the classifier is. Higher for
            deterministic rules (ARRIVAL), lower for heuristic ones
            (EXPRESSION, UNDERSTANDING).
        signals: Derived metadata about the conversation. May include:
            - ``crisis_detected`` (bool): whether crisis language was found.
            - ``themes`` (list[str]): topics detected in the message.
            - ``user_openness`` (str|None): "low"|"medium"|"high" based
              on message length.
    """

    stage: str
    turn_count: int
    confidence: float
    signals: Dict[str, object] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Keyword vocabularies (deterministic, curated by hand)
# ---------------------------------------------------------------------------

# Crisis vocabulary — errs toward false positives. A false positive just
# means Hope is extra gentle for one turn; a false negative could miss a
# real crisis. When in doubt, include the word.
_CRISIS_KEYWORDS: List[str] = [
    # Self-harm / suicidal ideation
    "不想活", "活不下去", "想死", "自杀", "自残", "伤害自己",
    "结束生命", "了结自己", "跳楼", "割腕", "服毒", "上吊",
    "活着的意义", "不想醒来",
    # Severe distress / hopelessness
    "撑不下去", "无法承受", "绝望", "生不如死", "撑不住了",
]

# Closing signals — the user is winding down or saying goodbye.
_CLOSING_KEYWORDS: List[str] = [
    "谢谢", "再见", "拜拜", "先这样", "下次再聊",
    "我想我有了点方向", "我知道了", "我明白了",
    "今天就到这里", "先到这",
]

# Growth signals — the user is integrating a reflection, considering a
# new perspective, or expressing a shift.
_GROWTH_KEYWORDS: List[str] = [
    "也许我", "我从来没这样想过", "换个角度看", "我好像开始理解",
    "也许可以试试", "我愿意尝试", "我试试", "也许是这样",
    "我没想到", "原来可以这样", "好像有点明白了",
]

# Reflection readiness — the user is pausing, asking for Hope's view,
# or signaling openness to receiving a mirror.
_REFLECTION_READINESS_KEYWORDS: List[str] = [
    "你怎么看", "你觉得呢", "你觉得我", "你能理解吗",
    "你怎么觉得", "我不知道该怎么办", "你能帮我看看",
    "你有什么想法", "是这样吗",
]

# Theme keywords — used to populate signals["themes"].
_THEME_KEYWORDS: Dict[str, List[str]] = {
    "work": ["工作", "职业", "上班", "同事", "老板", "加班", "辞职", "就业"],
    "relationship": ["朋友", "家人", "父母", "恋爱", "伴侣", "分手", "孤独", "吵架"],
    "self_worth": ["不够好", "失败", "没用", "价值", "否定", "怀疑自己", "比不上"],
    "future": ["未来", "方向", "迷茫", "选择", "毕业", "人生", "前路"],
    "emotion": ["焦虑", "压力", "累", "疲惫", "害怕", "担心", "难过", "伤心", "愤怒", "生气"],
}

# User-openness thresholds (message character count).
_OPENNESS_LOW_MAX = 5      # < 5 chars → "low"
_OPENNESS_HIGH_MIN = 50    # >= 50 chars → "high"

# Number of recent user turns to scan for ongoing crisis.
_CRISIS_HISTORY_WINDOW = 2


# ---------------------------------------------------------------------------
# StateManager
# ---------------------------------------------------------------------------


class StateManager:
    """Stateless classifier that derives the conversation phase.

    Usage::

        manager = StateManager()
        state = manager.assess(message, history)
        print(state.stage)  # e.g. "UNDERSTANDING"

    The manager holds no internal state. Calling ``assess()`` twice with
    the same inputs always produces the same result. It is safe to share
    a single instance across conversations (and the HopeEngine does so).
    """

    def assess(
        self,
        message: str,
        history: List[dict],
    ) -> ConversationState:
        """Classify the current conversation phase.

        Args:
            message: The current user message text. May be empty.
            history: Prior conversation turns (oldest first), each a
                dict ``{"role": "user"|"assistant", "content": str}``.
                Must NOT include the current ``message``.

        Returns:
            A ``ConversationState`` describing the phase, turn count,
            confidence, and derived signals.
        """
        # Defensive: tolerate None / non-str gracefully.
        msg = message if isinstance(message, str) else str(message or "")
        turns = self._count_user_turns(history)
        turn_count = turns + 1  # include the current message

        # Always compute signals — they're useful for the Strategy
        # Selector regardless of which stage is selected.
        themes = self._detect_themes(msg)
        openness = self._detect_openness(msg)
        crisis = self._crisis_detected(msg, history)

        base_signals: Dict[str, object] = {
            "crisis_detected": crisis,
            "themes": themes,
            "user_openness": openness,
        }

        # ---- Classification rules (first match wins) ----

        # RULE 1: SAFETY override — checked first, always.
        if crisis:
            logger.info(
                "Crisis signal detected; state=SAFETY (turn %d)", turn_count
            )
            return ConversationState(
                stage=SAFETY,
                turn_count=turn_count,
                confidence=0.9,
                signals={**base_signals, "crisis_detected": True},
            )

        # RULE 2: ARRIVAL — brand-new conversation.
        if turn_count <= 1:
            return ConversationState(
                stage=ARRIVAL,
                turn_count=turn_count,
                confidence=1.0,
                signals=base_signals,
            )

        # RULE 3: RETURN — user is closing.
        if self._matches_any(msg, _CLOSING_KEYWORDS):
            return ConversationState(
                stage=RETURN,
                turn_count=turn_count,
                confidence=0.8,
                signals=base_signals,
            )

        # RULE 4: GROWTH — user integrating.
        if self._matches_any(msg, _GROWTH_KEYWORDS):
            return ConversationState(
                stage=GROWTH,
                turn_count=turn_count,
                confidence=0.7,
                signals=base_signals,
            )

        # RULE 5: REFLECTION — enough context + readiness signal.
        if turn_count >= 4 and self._matches_any(
            msg, _REFLECTION_READINESS_KEYWORDS
        ):
            return ConversationState(
                stage=REFLECTION,
                turn_count=turn_count,
                confidence=0.65,
                signals={**base_signals, "ready_for_reflection": True},
            )

        # RULE 6: UNDERSTANDING — enough context to explore meaning.
        if turn_count >= 3:
            return ConversationState(
                stage=UNDERSTANDING,
                turn_count=turn_count,
                confidence=0.6,
                signals=base_signals,
            )

        # RULE 7: EXPRESSION — default (user is sharing).
        return ConversationState(
            stage=EXPRESSION,
            turn_count=turn_count,
            confidence=0.5,
            signals=base_signals,
        )

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _count_user_turns(history: List[dict]) -> int:
        """Count user turns in history (excluding the current message)."""
        if not history:
            return 0
        return sum(
            1 for m in history if isinstance(m, dict) and m.get("role") == "user"
        )

    @staticmethod
    def _matches_any(text: str, keywords: List[str]) -> bool:
        """Return True if any keyword appears as a substring of text."""
        return any(kw in text for kw in keywords)

    def _crisis_detected(
        self, message: str, history: List[dict]
    ) -> bool:
        """Check the current message and recent user turns for crisis language.

        Checking recent history (last 2 user turns) ensures that if the
        user expressed crisis one or two turns ago and the current
        message is short or vague, the conversation stays in SAFETY
        mode. This errs toward false positives — the desired behavior.
        """
        # Current message.
        if self._matches_any(message, _CRISIS_KEYWORDS):
            return True

        # Recent user turns.
        recent_user = [
            m.get("content", "")
            for m in (history or [])
            if isinstance(m, dict) and m.get("role") == "user"
        ][-_CRISIS_HISTORY_WINDOW:]
        for turn in recent_user:
            if self._matches_any(turn, _CRISIS_KEYWORDS):
                return True

        return False

    @staticmethod
    def _detect_themes(message: str) -> List[str]:
        """Detect conversation themes via keyword matching.

        Returns a list of theme keys (e.g. ["work", "future"]).
        A message may match zero, one, or multiple themes.
        """
        themes: List[str] = []
        for theme, keywords in _THEME_KEYWORDS.items():
            if any(kw in message for kw in keywords):
                themes.append(theme)
        return themes

    @staticmethod
    def _detect_openness(message: str) -> Optional[str]:
        """Estimate user openness from message length.

        - < 5 chars  → "low" (e.g. "嗯", "不知道")
        - 5–49 chars → "medium"
        - >= 50 chars → "high" (user writing at length)
        - empty      → None
        """
        length = len(message.strip())
        if length == 0:
            return None
        if length < _OPENNESS_LOW_MAX:
            return "low"
        if length >= _OPENNESS_HIGH_MIN:
            return "high"
        return "medium"
