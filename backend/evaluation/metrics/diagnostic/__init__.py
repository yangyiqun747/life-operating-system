"""
Diagnostic metrics — internal pipeline health.

These metrics measure whether Hope's internal machinery
(StateManager, StrategySelector) is functioning correctly.
They are reported independently and do NOT contribute to
the Response Quality Score.

Metrics:
    state_accuracy    — State classification accuracy
    strategy_accuracy — Strategy selection accuracy
"""
