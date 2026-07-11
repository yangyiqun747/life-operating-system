"""Conversation State Manager package.

Exports the state object and the stateless classifier that derives it
from (message, history).

See docs/sprints/SPRINT_03_REAL_INTELLIGENCE.md §3 for the design.
"""

from engine.state.manager import (
    ALL_STAGES,
    ARRIVAL,
    EXPRESSION,
    GROWTH,
    REFLECTION,
    RETURN,
    SAFETY,
    UNDERSTANDING,
    ConversationState,
    StateManager,
)

__all__ = [
    "ALL_STAGES",
    "ARRIVAL",
    "EXPRESSION",
    "GROWTH",
    "REFLECTION",
    "RETURN",
    "SAFETY",
    "UNDERSTANDING",
    "ConversationState",
    "StateManager",
]
