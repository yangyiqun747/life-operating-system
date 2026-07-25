"""Memory Manager Agent — orchestrator for memory retrieval (PR-3) + extraction (PR-4).

The Memory Manager Agent is the single entry point for all memory
operations. It composes four stateless sub-components:

  MemoryRetriever      — Hybrid Retrieval v1 (sync, < 100ms)
  MemoryExtractor      — L1/L2/L3 extraction via LLM
  ImportanceEvaluator  — importance scoring
  SessionSummarizer    — session-end summary generation

Key principles:
  1. Synchronous queries, asynchronous writes.
     - retrieve() blocks briefly (DB read)
     - extract_*() and summarize() are async (LLM calls in background)
  2. Only provides data, does not make decisions.
     - Returns domain objects; PromptBuilder decides how to use them.
  3. Independently testable.
     - Inject a fake LLMProvider and in-memory DB; no full engine needed.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from engine.memory.evaluator import ImportanceEvaluator
from engine.memory.extractor import MemoryExtractor
from engine.memory.models import (
    ExtractionCandidate,
    MemoryResult,
    RetrievalResult,
    SessionSummaryResult,
)
from engine.memory.retriever import MemoryRetriever, enforce_budget
from engine.memory.summarizer import SessionSummarizer

if TYPE_CHECKING:
    from engine.provider.base import LLMProvider
    from engine.state.manager import ConversationState


class MemoryManagerAgent:
    """Orchestrator for all memory operations.

    Construction follows the same DI pattern as SafetyLayer:
    all sub-components can be injected for testing or default-constructed.
    """

    def __init__(
        self,
        *,
        memory_service=None,
        retriever: MemoryRetriever | None = None,
        extractor: MemoryExtractor | None = None,
        evaluator: ImportanceEvaluator | None = None,
        summarizer: SessionSummarizer | None = None,
    ) -> None:
        if memory_service is None:
            from services.memory_service import memory_service
        self._memory_service = memory_service
        self._retriever = retriever or MemoryRetriever()
        self._extractor = extractor or MemoryExtractor()
        self._evaluator = evaluator or ImportanceEvaluator()
        self._summarizer = summarizer or SessionSummarizer()

    async def retrieve(
        self,
        user_id: str,
        user_message: str,
        *,
        stage: str = "ARRIVAL",
        session_id: str | None = None,
        message_id: str | None = None,
    ) -> RetrievalResult:
        """Full retrieval pipeline: load → rank → budget → log (§12).

        This is the ONLY method that PR-3 makes production-ready.
        All other methods remain as stubs for PR-4.

        Args:
            user_id: The user whose memories to retrieve.
            user_message: Current user message text.
            stage: Conversation stage (ARRIVAL/EXPRESSION/...).
            session_id: Current session ID (for retrieval logging).
            message_id: Current message ID (for retrieval logging).

        Returns:
            RetrievalResult with ranked, budget-filtered memories.
        """
        active_l3 = await self._memory_service.list_memories(
            user_id=user_id, tier="core", status="active", limit=200,
        )
        active_l2 = await self._memory_service.list_memories(
            user_id=user_id, tier="temporary", status="active", limit=200,
        )
        expired_l2 = await self._memory_service.list_memories(
            user_id=user_id, tier="temporary", status="expired", limit=50,
        )

        all_memories = [_to_memory_result(r) for r in active_l3 + active_l2 + expired_l2]

        query = self._retriever.query_extractor.extract(user_message)

        result = self._retriever.retrieve(
            user_message=user_message,
            memories=all_memories,
            query=query,
            stage=stage,
        )

        l3_injected, l2_injected = enforce_budget(
            [(m, 0.0) for m in result.l3_memories],
            [(m, 0.0) for m in result.l2_memories],
        )

        if session_id:
            await self._memory_service.log_retrieval(
                session_id=session_id,
                user_id=user_id,
                message_id=message_id,
                query_text=user_message,
                l3_retrieved_all=[_memory_to_log_dict(m) for m in result.l3_memories],
                l2_retrieved_all=[_memory_to_log_dict(m) for m in result.l2_memories],
                l3_injected=[_memory_to_log_dict(m) for m in l3_injected],
                l2_injected=[_memory_to_log_dict(m) for m in l2_injected],
                l1_context=[],
                retrieval_stage=stage,
            )

        return RetrievalResult(
            l3_memories=l3_injected,
            l2_memories=l2_injected,
            l1_context=[],
        )

    def retrieve_sync(
        self,
        user_message: str,
        memories: list[MemoryResult],
        *,
        state: "ConversationState | None" = None,
        l1_context: list[str] | None = None,
        previous_summary: str | None = None,
    ) -> RetrievalResult:
        """Legacy sync retrieval — for backward compatibility with Sprint 5.1 code.

        PR-3 makes async retrieve() the primary method. This method
        remains for Hope Engine integration (PR-4).
        """
        return self._retriever.retrieve(
            user_message,
            memories,
            stage=state.stage if state else "ARRIVAL",
        )

    async def extract_l1(
        self,
        messages: list[dict],
        provider: "LLMProvider",
    ) -> list[str]:
        """Extract L1 Context Memory from recent messages (PR-4 stub)."""
        prompt = self._extractor.format_l1_prompt(messages)
        try:
            raw = await provider.generate(
                [{"role": "user", "content": prompt}],
                max_tokens=300,
                temperature=0.3,
            )
            return self._extractor.parse_l1_response(raw)
        except Exception:
            return []

    async def extract_l2_candidates(
        self,
        session_context: list[str],
        existing_l2_summaries: list[str] | None,
        provider: "LLMProvider",
    ) -> list[ExtractionCandidate]:
        """Extract L2 Temporary Memory candidates at session end (PR-4 stub)."""
        prompt = self._extractor.format_l2_prompt(
            session_context, existing_l2_summaries,
        )
        try:
            raw = await provider.generate(
                [{"role": "user", "content": prompt}],
                max_tokens=800,
                temperature=0.3,
            )
            return self._extractor.parse_l2_response(raw)
        except Exception:
            return []

    async def extract_l3_candidates(
        self,
        session_context: list[str],
        existing_l2_summaries: list[str] | None,
        existing_l3_summaries: list[str] | None,
        provider: "LLMProvider",
    ) -> list[ExtractionCandidate]:
        """Extract L3 Core Memory candidates at session end (PR-4 stub)."""
        prompt = self._extractor.format_l3_prompt(
            session_context, existing_l2_summaries, existing_l3_summaries,
        )
        try:
            raw = await provider.generate(
                [{"role": "user", "content": prompt}],
                max_tokens=1200,
                temperature=0.3,
            )
            return self._extractor.parse_l3_response(raw)
        except Exception:
            return []

    async def summarize_session(
        self,
        messages: list[dict],
        provider: "LLMProvider",
    ) -> SessionSummaryResult | None:
        """Generate a structured session summary at session end (PR-4 stub)."""
        prompt = self._summarizer.format_prompt(messages)
        try:
            raw = await provider.generate(
                [{"role": "user", "content": prompt}],
                max_tokens=600,
                temperature=0.3,
            )
            return self._summarizer.parse(raw)
        except Exception:
            return None

    def evaluate_importance(
        self,
        candidate: ExtractionCandidate,
        source_text: str | None = None,
    ) -> float:
        """Compute importance score for an extraction candidate."""
        return self._evaluator.evaluate(candidate, source_text)

    def should_store_l2(self, importance: float, confidence: float) -> bool:
        """Should a candidate be stored as L2 Temporary?"""
        return self._evaluator.should_store_l2(importance, confidence)

    def should_propose_l3(self, importance: float, confidence: float) -> bool:
        """Should a candidate be proposed as L3 Core?"""
        return self._evaluator.should_propose_l3(importance, confidence)

    @property
    def retriever(self) -> MemoryRetriever:
        return self._retriever

    @property
    def extractor(self) -> MemoryExtractor:
        return self._extractor

    @property
    def evaluator(self) -> ImportanceEvaluator:
        return self._evaluator

    @property
    def summarizer(self) -> SessionSummarizer:
        return self._summarizer


def _to_memory_result(row: dict) -> MemoryResult:
    """Convert MemoryService dict to MemoryResult dataclass (§6.2)."""
    from datetime import datetime
    return MemoryResult(
        id=row["id"],
        content=row["content"],
        memory_type=row["memory_type"],
        memory_tier=row["memory_tier"],
        importance=row["importance"],
        confidence=row["confidence"],
        status=row["status"],
        source_text=row.get("source_text"),
        source_session_ids=row.get("source_session_ids") or [],
        created_at=_parse_datetime(row.get("created_at")),
        updated_at=_parse_datetime(row.get("updated_at")),
    )


def _parse_datetime(value) -> datetime | None:
    """Parse ISO datetime string or return None."""
    from datetime import datetime
    if value is None:
        return None
    if isinstance(value, datetime):
        return value
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (ValueError, TypeError):
        return None


def _memory_to_log_dict(memory: MemoryResult) -> dict:
    """Convert a MemoryResult to a retrieval log entry dict (§13.1)."""
    return {
        "memory_id": memory.id,
        "content": memory.content,
        "memory_type": memory.memory_type,
        "memory_tier": memory.memory_tier,
        "importance": memory.importance,
    }
