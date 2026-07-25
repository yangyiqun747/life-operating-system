"""
Conversation service.

Responsible for:
  - Validating that a session exists (delegates to SessionService).
  - Owning per-session conversation history (backed by SQLite database).
  - Maintaining L1 Context Memory per session (in-memory dict).
  - Orchestrating session-end Memory extraction.
  - Delegating response generation to the Hope Engine.

Boundary contract (must hold across sprints):
  ConversationService OWNS:    sessions, history storage, L1 context, API response shape.
  Hope Engine OWNS:            persona, prompt construction, LLM call, validation.
  MemoryService OWNS:          memory CRUD, session-end extraction pipeline.
  The three communicate via well-defined interfaces.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from dataclasses import asdict
from typing import Optional

from sqlalchemy import select, func, update

from config.settings import settings
from models.conversation import MessageResponse
from services.session_service import session_service
from services.memory_service import memory_service
from db.models.message import Message as DBMessage
from db.models.session import Session as DBSession
from db.session import async_session_factory

from engine import hope_engine
from engine.memory.safety import ContentSafetyClassifier
from engine.provider.base import LLMProvider

logger = logging.getLogger(__name__)

# Stateless safety classifier — reused across all close_session() calls.
# Pure pattern matching, no DB/LLM (§7.3).
_SAFETY_CLASSIFIER = ContentSafetyClassifier()


class ConversationService:
    """Processes user messages and returns Hope's responses."""

    def __init__(self) -> None:
        # Per-session L1 Context Memory (in-memory, not persisted)
        # Key: session_id → list of context strings
        self._l1_context: dict[str, list[str]] = {}

    async def process_message(
        self,
        session_id: str,
        message: str,
        user_id: str | None = None,
        provider: LLMProvider | None = None,
    ) -> MessageResponse:
        """Process a user message and return Hope's response.

        Flow (Sprint 5.2 PR-5):
          1. Validate the session exists.
          2. Snapshot prior history (without the current message).
          3. Persist the user message to database.
          4. ★ If MEMORY_ENABLED: extract L1 Context + load previous summary.
             If disabled: skip memory work entirely (l1=[], prev_summary=None).
          5. Ask Hope Engine for a response (HopeEngine gates retrieval on the
             same toggle — see coordinator.py STEP 0).
          6. Persist Hope's response to database.
          7. Return the API response model.

        The generate()+persist block appears exactly once. The toggle only
        controls whether ``l1`` and ``prev_summary_text`` are populated —
        downstream code is identical in both paths (§11.1).
        """
        if not await session_service.session_exists(session_id):
            raise ValueError(f"Session not found: {session_id}")

        prior_history = await self.get_history(session_id)

        # Persist user message
        async with async_session_factory() as session:
            max_seq_result = await session.execute(
                select(func.max(DBMessage.sequence)).where(DBMessage.session_id == session_id)
            )
            max_seq = max_seq_result.scalar_one_or_none() or 0

            user_message = DBMessage(
                id=str(uuid.uuid4()),
                session_id=session_id,
                role="user",
                content=message,
                sequence=max_seq + 1,
            )
            session.add(user_message)
            await session.commit()

        # ── ★ Memory toggle gate (§7.5, §11.1) ──────────────
        # When disabled: skip L1 extraction AND summary loading entirely.
        # Existing data is preserved — nothing is deleted.
        uid = user_id or "anonymous"
        if not settings.MEMORY_ENABLED:
            l1: list[str] = []
            prev_summary_text: str | None = None
        else:
            # ── L1 Context Extraction (if provider available) ────
            l1 = []
            if provider is not None:
                try:
                    full_history = prior_history + [{"role": "user", "content": message}]
                    l1 = await memory_service.agent.extract_l1(full_history, provider)
                    self._l1_context[session_id] = l1
                except Exception:
                    l1 = []
            else:
                l1 = self._l1_context.get(session_id, [])

            # ── Load Previous Session Summary ────────────────────
            prev_summary_text = None
            try:
                prev_summary = await memory_service.get_latest_summary(uid)
                if prev_summary:
                    prev_summary_text = prev_summary["summary_text"]
                    await memory_service.mark_summary_used(prev_summary["id"], session_id)
            except Exception:
                pass

        # ── Generate reply via Hope Engine ──────────────────
        # Common path — always executes. HopeEngine.generate() performs its
        # own MEMORY_ENABLED check before retrieval (§11.3).
        reply = await hope_engine.generate(
            message, prior_history,
            user_id=user_id,
            l1_context=l1,
            previous_summary=prev_summary_text,
        )

        # ── Persist assistant response ───────────────────────
        async with async_session_factory() as session:
            max_seq_result = await session.execute(
                select(func.max(DBMessage.sequence)).where(DBMessage.session_id == session_id)
            )
            max_seq = max_seq_result.scalar_one_or_none() or 0

            assistant_message = DBMessage(
                id=str(uuid.uuid4()),
                session_id=session_id,
                role="assistant",
                content=reply,
                sequence=max_seq + 1,
            )
            session.add(assistant_message)
            await session.commit()

        return MessageResponse(reply=reply, session_id=session_id)

    # ── Session Close (Sprint 5.2 PR-4) ──────────────────────────────

    async def close_session(
        self,
        session_id: str,
        user_id: str,
        provider: LLMProvider,
    ) -> dict:
        """Close a session and trigger Memory extraction pipeline.

        This is called explicitly (POST /session/{id}/close) or
        can be triggered automatically on session timeout (Sprint 5.2+).

        Runs the full session-end pipeline:
          1. Session Summary generation
          2. L2 Temporary Memory extraction
          3. L3 Core Memory candidate extraction

        Each step degrades gracefully on failure — a failure in one step
        does not block subsequent steps.

        Returns a summary dict for monitoring.
        """
        # ── ★ Memory toggle gate (§7.5, §11.2) ──────────────
        # When disabled: skip the entire extraction pipeline. Existing
        # data is preserved — no deletion on disable. Clear the in-memory
        # L1 context for this session and return immediately.
        if not settings.MEMORY_ENABLED:
            self._l1_context.pop(session_id, None)
            return {
                "status": "closed_memory_disabled",
                "session_id": session_id,
                "summary_generated": False,
                "l2_created": 0,
                "l3_candidates": 0,
            }

        messages = await self.get_history(session_id)
        l1_context = self._l1_context.pop(session_id, [])

        if not messages:
            return {"status": "empty_session", "session_id": session_id}

        # Update session updated_at
        async with async_session_factory() as session:
            await session.execute(
                update(DBSession).where(
                    DBSession.id == session_id,
                ).values(updated_at=func.now())
            )
            await session.commit()

        agent = memory_service.agent

        # ── Step 1: Session Summary ──
        summary_result = None
        try:
            summary_result = await agent.summarize_session(messages, provider)
            if summary_result:
                await memory_service.store_summary(
                    session_id=session_id,
                    user_id=user_id,
                    summary_text=summary_result.summary_text,
                    key_topics=summary_result.key_topics,
                    emotional_arc=summary_result.emotional_arc,
                    decisions_mentioned=summary_result.decisions_mentioned,
                    unresolved_questions=summary_result.unresolved_questions,
                    continuity_hooks=summary_result.continuity_hooks,
                )
        except Exception:
            pass

        # ── Step 2: L2 Temporary Extraction (+ content safety §7.3) ──
        l2_count = 0
        existing_l2_summaries: list[str] = []
        try:
            existing_l2 = await memory_service.list_memories(
                user_id=user_id, tier="temporary", status="active", limit=50,
            )
            existing_l2_summaries = [m["content"] for m in existing_l2]
            l2_candidates = await agent.extract_l2_candidates(
                l1_context, existing_l2_summaries, provider,
            )
            for candidate in l2_candidates:
                if not agent.should_store_l2(candidate.importance, candidate.confidence):
                    continue
                # ★ Content safety check at extraction time (§9.5).
                try:
                    safety = _SAFETY_CLASSIFIER.classify(
                        candidate.content, candidate.source_text,
                    )
                except Exception:
                    logger.warning(
                        "Safety classifier error on L2 candidate; "
                        "defaulting to REJECT (conservative).",
                        exc_info=True,
                    )
                    continue
                if safety.verdict == "reject":
                    logger.info(
                        "L2 candidate rejected by safety: %s", safety.reason,
                    )
                    continue
                # FLAG → store with safety_flag=true; never auto-injected.
                extra_metadata = None
                if safety.verdict == "flag":
                    extra_metadata = {
                        "safety_flag": True,
                        "safety_category": safety.sensitive_category,
                    }
                await memory_service.create_memory(
                    user_id=user_id,
                    content=candidate.content,
                    memory_type=candidate.memory_type,
                    memory_tier="temporary",
                    importance=candidate.importance,
                    confidence=candidate.confidence,
                    source_text=candidate.source_text,
                    source_session_ids=[session_id],
                    source_tier="conversation",
                    extra_metadata=extra_metadata,
                )
                l2_count += 1
        except Exception:
            pass

        # ── Step 3: L3 Core Candidate Extraction (+ content safety §7.3) ──
        l3_count = 0
        try:
            existing_l3 = await memory_service.list_memories(
                user_id=user_id, tier="core", status="active", limit=50,
            )
            existing_l3_summaries = [m["content"] for m in existing_l3]
            l3_candidates = await agent.extract_l3_candidates(
                l1_context,
                existing_l2_summaries,
                existing_l3_summaries,
                provider,
            )
            for candidate in l3_candidates:
                if not agent.should_propose_l3(candidate.importance, candidate.confidence):
                    continue
                # ★ Content safety check at extraction time (§9.5).
                try:
                    safety = _SAFETY_CLASSIFIER.classify(
                        candidate.content, candidate.source_text,
                    )
                except Exception:
                    logger.warning(
                        "Safety classifier error on L3 candidate; "
                        "defaulting to REJECT (conservative).",
                        exc_info=True,
                    )
                    continue
                if safety.verdict == "reject":
                    logger.info(
                        "L3 candidate rejected by safety: %s", safety.reason,
                    )
                    continue
                # FLAG → store candidate with safety_flag=true; surfaced in
                # the review UI, never auto-injected (§3.3, §7.3).
                extra_metadata = None
                if safety.verdict == "flag":
                    extra_metadata = {
                        "safety_flag": True,
                        "safety_category": safety.sensitive_category,
                    }
                await memory_service.create_candidate(
                    user_id=user_id,
                    session_id=session_id,
                    proposed_content=candidate.content,
                    proposed_type=candidate.memory_type,
                    proposed_tier="core",
                    source_text=candidate.source_text,
                    importance=candidate.importance,
                    confidence=candidate.confidence,
                    reason=candidate.reason,
                    extra_metadata=extra_metadata,
                )
                l3_count += 1
        except Exception:
            pass

        return {
            "status": "closed",
            "session_id": session_id,
            "summary_generated": summary_result is not None,
            "l2_created": l2_count,
            "l3_candidates": l3_count,
        }

    # ── L1 Context Management ──────────────────────────────────

    def get_l1_context(self, session_id: str) -> list[str]:
        """Get current L1 context for a session."""
        return self._l1_context.get(session_id, [])

    def set_l1_context(self, session_id: str, contexts: list[str]) -> None:
        """Set L1 context for a session (called by external extraction)."""
        self._l1_context[session_id] = contexts

    # ── History ────────────────────────────────────────────────

    async def get_history(self, session_id: str) -> list[dict]:
        """Return conversation history for a session."""
        async with async_session_factory() as session:
            result = await session.execute(
                select(DBMessage)
                .where(DBMessage.session_id == session_id)
                .order_by(DBMessage.sequence)
            )
            messages = result.scalars().all()
            return [{"role": msg.role, "content": msg.content} for msg in messages]


conversation_service = ConversationService()
