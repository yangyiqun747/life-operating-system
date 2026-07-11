"""Strategy Selector package.

Exports the strategy object, the stateless selector that derives it
from (ConversationState, message), and the six strategy name constants.

See docs/sprints/SPRINT_03_STRATEGY_SELECTOR.md for the design.
"""

from engine.strategy.selector import (
    ALL_STRATEGIES,
    CLARIFYING,
    ENCOURAGING,
    EXPLORING,
    LISTENING,
    REFLECTING,
    SAFETY,
    Strategy,
    StrategySelector,
)

__all__ = [
    "ALL_STRATEGIES",
    "CLARIFYING",
    "ENCOURAGING",
    "EXPLORING",
    "LISTENING",
    "REFLECTING",
    "SAFETY",
    "Strategy",
    "StrategySelector",
]
