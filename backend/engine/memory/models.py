"""
Domain models for the Memory Manager Agent.

These are plain dataclasses — decoupled from SQLAlchemy ORM models.
The agent operates on these domain objects; the MemoryService bridges
between these and the database.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass(frozen=True)
class MemoryResult:
    """A single retrieved memory ready for prompt injection."""

    id: str
    content: str
    memory_type: str
    memory_tier: str
    importance: float
    confidence: float
    status: str
    source_text: str | None = None
    source_session_ids: list[str] = field(default_factory=list)
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


@dataclass(frozen=True)
class RetrievalResult:
    """Complete retrieval result for a single user message.

    Contains memories from both persistent tiers (L2 + L3) plus
    the ephemeral L1 context list maintained in-memory per session.
    """

    l3_memories: list[MemoryResult] = field(default_factory=list)
    l2_memories: list[MemoryResult] = field(default_factory=list)
    l1_context: list[str] = field(default_factory=list)
    previous_summary: str | None = None


@dataclass(frozen=True)
class ExtractionCandidate:
    """A memory extraction result before persistence.

    Produced by MemoryExtractor from session content. The caller
    (MemoryService) decides whether to auto-store (L2) or queue
    for user confirmation (L3).
    """

    content: str
    memory_type: str
    importance: float
    confidence: float
    source_text: str | None = None
    reason: str | None = None
    proposed_tier: str = "core"


@dataclass(frozen=True)
class SessionSummaryResult:
    """Structured summary of a completed session (§3.8)."""

    summary_text: str
    key_topics: list[str] = field(default_factory=list)
    emotional_arc: str | None = None
    decisions_mentioned: list[str] = field(default_factory=list)
    unresolved_questions: list[str] = field(default_factory=list)
    continuity_hooks: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class RetrievalLogEntry:
    """A single memory retrieval event log (§5.5)."""

    session_id: str
    user_id: str
    query_text: str | None = None
    message_id: str | None = None
    l3_retrieved_all: list[dict] = field(default_factory=list)
    l2_retrieved_all: list[dict] = field(default_factory=list)
    l3_injected: list[dict] = field(default_factory=list)
    l2_injected: list[dict] = field(default_factory=list)
    l1_context: list[str] = field(default_factory=list)
    total_tokens_used: int | None = None
    retrieval_stage: str | None = None