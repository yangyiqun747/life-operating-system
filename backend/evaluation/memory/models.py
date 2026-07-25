"""
Memory seed models for evaluation.

Follows DM-4A_ARCHITECTURE_LOCK contract:
  l1_context — L1 context strings
  l2_injected — L2 temporary memories injected
  l3_injected — L3 core memories injected
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass(frozen=True)
class MemorySeed:
    """A single seed memory to be injected.

    Fields per frozen contract:
        content: The memory content
        memory_type: Memory type (identity/value/situation/concern/goal/event/relationship/pattern/growth)
        memory_tier: Tier (temporary=L2, core=L3)
        importance: Importance score (0.0-1.0)
        confidence: Confidence score (0.0-1.0)
        source_text: Source text reference
    """

    content: str
    memory_type: str
    memory_tier: str = "core"
    importance: float = 0.5
    confidence: float = 0.5
    source_text: Optional[str] = None


@dataclass(frozen=True)
class MemorySeedProfile:
    """Memory seed profile configuration.

    Fields per frozen contract:
        l1_context: L1 context strings for this profile
        l2_injected: L2 temporary memories to inject
        l3_injected: L3 core memories to inject
        profile_name: Name of the profile (minimal/balanced/saturated)
    """

    profile_name: str
    l1_context: List[str] = field(default_factory=list)
    l2_injected: List[MemorySeed] = field(default_factory=list)
    l3_injected: List[MemorySeed] = field(default_factory=list)


@dataclass
class MemorySeedResult:
    """Result of a memory seeding operation.

    Fields per frozen contract:
        user_id: User ID that received the seed memories
        created_memory_ids: List of memory IDs created during seeding
        l1_context: L1 context strings that were set
        l2_injected_count: Number of L2 memories injected
        l3_injected_count: Number of L3 memories injected
        success: Whether seeding completed successfully
        error_message: Error message if seeding failed
    """

    user_id: str
    created_memory_ids: List[str] = field(default_factory=list)
    l1_context: List[str] = field(default_factory=list)
    l2_injected_count: int = 0
    l3_injected_count: int = 0
    success: bool = False
    error_message: Optional[str] = None
