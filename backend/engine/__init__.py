"""
Hope Engine — Project Hope's intelligence layer.

Public surface:
    HopeEngine  — orchestrator class (injectable for tests)
    hope_engine — process-wide singleton used by ConversationService

See engine/coordinator.py for the full architecture diagram and
boundary contract.
"""

from engine.coordinator import HopeEngine, hope_engine

__all__ = ["HopeEngine", "hope_engine"]
