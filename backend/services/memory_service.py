"""Memory Storage Layer — pure CRUD + lifecycle + logging (§6.2.1).

This is the SINGLE data-access surface for all memory operations.
It contains zero business logic beyond storage concerns:
validation, change logging, state machine enforcement, and
count cap enforcement.

All methods are async. Each method opens its own DB session.
"""

from datetime import datetime, timedelta, timezone
from typing import Optional
import uuid

from sqlalchemy import select, update, delete, func, and_

from config.settings import settings
from db.session import async_session_factory
from db.models.memory import Memory as MemoryModel
from db.models.memory_candidate import MemoryCandidate as CandidateModel
from db.models.memory_change_log import MemoryChangeLog as ChangeLogModel
from db.models.memory_retrieval_log import MemoryRetrievalLog as RetrievalLogModel
from db.models.session_summary import SessionSummary as SummaryModel
from db.models.memory_constants import (
    MEMORY_TYPES, MEMORY_TIERS, MEMORY_STATUSES,
    CANDIDATE_STATUSES, SOURCE_TIERS, CHANGE_TYPES, RETRIEVAL_STAGES,
    validate_memory_type, validate_memory_tier, validate_memory_status,
    validate_candidate_status, validate_source_tier,
    validate_change_type, validate_retrieval_stage,
    is_valid_memory_status_transition, is_valid_candidate_transition,
)


class MemoryService:
    """Memory Storage Layer — pure CRUD + lifecycle + logging."""

    async def create_memory(
        self,
        *,
        user_id: str,
        content: str,
        memory_type: str,
        memory_tier: str,
        importance: float = 0.5,
        confidence: float = 0.5,
        source_text: str | None = None,
        source_session_ids: list[str] | None = None,
        source_message_ids: list[str] | None = None,
        source_context: str | None = None,
        source_tier: str = "conversation",
        user_approved: bool = False,
        previous_version_id: str | None = None,
        expires_at: datetime | None = None,
        extra_metadata: dict | None = None,
    ) -> str:
        """Create a memory. Returns the new memory ID.

        The optional ``extra_metadata`` dict stores safety classification
        results (§9.6), e.g. ``{"safety_flag": true, "safety_category":
        "self_harm"}`` for FLAGGED L2 memories.
        """
        validate_memory_type(memory_type)
        validate_memory_tier(memory_tier)
        validate_source_tier(source_tier)

        memory_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc)

        if memory_tier == "temporary" and expires_at is None:
            expires_at = now + timedelta(days=settings.MEMORY_L2_EXPIRY_DAYS)
        if memory_tier == "core":
            expires_at = None

        async with async_session_factory() as session:
            await self._enforce_count_cap(session, user_id, memory_tier)

            memory = MemoryModel(
                id=memory_id,
                user_id=user_id,
                content=content,
                memory_type=memory_type,
                memory_tier=memory_tier,
                importance=importance,
                confidence=confidence,
                source_text=source_text,
                source_session_ids=source_session_ids or [],
                source_message_ids=source_message_ids or [],
                source_context=source_context,
                source_tier=source_tier,
                user_approved=user_approved,
                user_edited=False,
                previous_version_id=previous_version_id,
                expires_at=expires_at,
                status="active",
                retrieval_count=0,
                extra_metadata=extra_metadata,
                created_at=now,
                updated_at=now,
            )
            session.add(memory)

            change_log = ChangeLogModel(
                id=str(uuid.uuid4()),
                memory_id=memory_id,
                user_id=user_id,
                change_type="created",
                old_value=None,
                new_value={
                    "content": content,
                    "memory_type": memory_type,
                    "memory_tier": memory_tier,
                    "importance": importance,
                    "confidence": confidence,
                    "source_tier": source_tier,
                    "user_approved": user_approved,
                },
                changed_by="system",
            )
            session.add(change_log)

            await session.commit()

        return memory_id

    async def get_memory(
        self, memory_id: str, include_deleted: bool = False
    ) -> dict | None:
        """Get a single memory by ID. Returns None if not found.
        
        By default, deleted memories are excluded. Set include_deleted=True
        to retrieve soft-deleted memories.
        """
        async with async_session_factory() as session:
            conditions = [MemoryModel.id == memory_id]
            if not include_deleted:
                conditions.append(MemoryModel.deleted_at.is_(None))
            result = await session.execute(
                select(MemoryModel).where(and_(*conditions))
            )
            row = result.scalar_one_or_none()
            if row is None:
                return None
            return _model_to_dict(row)

    async def list_memories(
        self,
        user_id: str,
        *,
        tier: str | None = None,
        status: str | None = None,
        memory_type: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[dict]:
        """List memories with optional filters. Excludes soft-deleted."""
        async with async_session_factory() as session:
            conditions = [
                MemoryModel.user_id == user_id,
                MemoryModel.deleted_at.is_(None),
            ]

            if tier:
                validate_memory_tier(tier)
                conditions.append(MemoryModel.memory_tier == tier)

            if status:
                validate_memory_status(status)
                conditions.append(MemoryModel.status == status)

            if memory_type:
                validate_memory_type(memory_type)
                conditions.append(MemoryModel.memory_type == memory_type)

            result = await session.execute(
                select(MemoryModel).where(and_(*conditions))
                .order_by(MemoryModel.importance.desc(), MemoryModel.created_at.desc())
                .limit(limit)
                .offset(offset)
            )
            rows = result.scalars().all()
            return [_model_to_dict(row) for row in rows]

    async def update_memory(
        self,
        memory_id: str,
        *,
        content: str | None = None,
        importance: float | None = None,
        confidence: float | None = None,
        user_id: str | None = None,
    ) -> str | None:
        """Edit a memory → creates NEW version. Old → superseded.

        Returns the NEW memory ID. Returns None if original not found."""
        async with async_session_factory() as session:
            result = await session.execute(
                select(MemoryModel).where(
                    MemoryModel.id == memory_id,
                    MemoryModel.deleted_at.is_(None),
                )
            )
            original = result.scalar_one_or_none()
            if original is None:
                return None

            if original.status == "superseded":
                raise ValueError("Cannot update a superseded memory")
            if not is_valid_memory_status_transition(original.status, "superseded"):
                raise ValueError(f"Invalid memory status transition: {original.status} -> superseded")

            await session.execute(
                update(MemoryModel).where(MemoryModel.id == memory_id)
                .values(status="superseded", updated_at=datetime.now(timezone.utc))
            )

            superseded_log = ChangeLogModel(
                id=str(uuid.uuid4()),
                memory_id=memory_id,
                user_id=original.user_id,
                change_type="superseded",
                old_value={"content": original.content, "status": original.status},
                new_value=None,
                changed_by="system",
            )
            session.add(superseded_log)

            new_content = content if content is not None else original.content
            new_importance = importance if importance is not None else original.importance
            new_confidence = confidence if confidence is not None else original.confidence

            changed_fields = {}
            if content is not None and content != original.content:
                changed_fields["content"] = {"old": original.content, "new": content}
            if importance is not None and importance != original.importance:
                changed_fields["importance"] = {"old": original.importance, "new": importance}
            if confidence is not None and confidence != original.confidence:
                changed_fields["confidence"] = {"old": original.confidence, "new": confidence}

            new_memory_id = str(uuid.uuid4())
            now = datetime.now(timezone.utc)

            new_memory = MemoryModel(
                id=new_memory_id,
                user_id=original.user_id,
                content=new_content,
                memory_type=original.memory_type,
                memory_tier=original.memory_tier,
                importance=new_importance,
                confidence=new_confidence,
                source_text=original.source_text,
                source_session_ids=original.source_session_ids or [],
                source_message_ids=original.source_message_ids or [],
                source_context=original.source_context,
                source_tier=original.source_tier,
                user_approved=True,
                user_edited=True,
                previous_version_id=memory_id,
                expires_at=original.expires_at,
                status="active",
                retrieval_count=0,
                created_at=now,
                updated_at=now,
            )
            session.add(new_memory)

            old_values = {k: v["old"] for k, v in changed_fields.items()} if changed_fields else {}
            new_values = {k: v["new"] for k, v in changed_fields.items()} if changed_fields else {}

            edit_log = ChangeLogModel(
                id=str(uuid.uuid4()),
                memory_id=new_memory_id,
                user_id=original.user_id,
                change_type="user_edited",
                old_value=old_values if old_values else None,
                new_value=new_values,
                changed_by="user",
            )
            session.add(edit_log)

            await session.commit()

        return new_memory_id

    async def delete_memory(self, memory_id: str) -> bool:
        """Soft-delete: sets deleted_at = now(). Returns True if found."""
        async with async_session_factory() as session:
            result = await session.execute(
                select(MemoryModel).where(
                    MemoryModel.id == memory_id,
                    MemoryModel.deleted_at.is_(None),
                )
            )
            memory = result.scalar_one_or_none()
            if memory is None:
                return False

            now = datetime.now(timezone.utc)
            await session.execute(
                update(MemoryModel).where(MemoryModel.id == memory_id)
                .values(deleted_at=now, updated_at=now)
            )

            change_log = ChangeLogModel(
                id=str(uuid.uuid4()),
                memory_id=memory_id,
                user_id=memory.user_id,
                change_type="deleted",
                old_value={"status": memory.status},
                new_value={"deleted_at": now.isoformat()},
                changed_by="user",
            )
            session.add(change_log)

            await session.commit()
            return True

    async def hard_delete_memory(
        self, memory_id: str, *, user_id: str | None = None,
    ) -> bool:
        """Permanently remove a memory row. Returns True if found.

        Requires the memory to already be soft-deleted (safety gate).
        When ``user_id`` is provided, ownership is verified — a
        mismatch raises ValueError so the API can surface a 404.
        """
        async with async_session_factory() as session:
            result = await session.execute(
                select(MemoryModel).where(MemoryModel.id == memory_id)
            )
            memory = result.scalar_one_or_none()
            if memory is None:
                return False

            if memory.deleted_at is None:
                raise ValueError("Must soft-delete before hard-delete")

            if user_id is not None and memory.user_id != user_id:
                raise ValueError("Memory not found")

            await session.execute(
                delete(ChangeLogModel).where(ChangeLogModel.memory_id == memory_id)
            )
            await session.delete(memory)
            await session.commit()
            return True

    async def restore_memory(self, memory_id: str) -> bool:
        """Restore from soft delete: clears deleted_at. Returns True if found."""
        async with async_session_factory() as session:
            result = await session.execute(
                select(MemoryModel).where(
                    MemoryModel.id == memory_id,
                    MemoryModel.deleted_at.is_not(None),
                )
            )
            memory = result.scalar_one_or_none()
            if memory is None:
                return False

            previous_status = memory.status
            now = datetime.now(timezone.utc)

            await session.execute(
                update(MemoryModel).where(MemoryModel.id == memory_id)
                .values(deleted_at=None, updated_at=now, status="active")
            )

            change_log = ChangeLogModel(
                id=str(uuid.uuid4()),
                memory_id=memory_id,
                user_id=memory.user_id,
                change_type="status_changed",
                old_value={"status": previous_status, "deleted_at": memory.deleted_at.isoformat() if memory.deleted_at else None},
                new_value={"status": "active", "deleted_at": None},
                changed_by="user",
            )
            session.add(change_log)

            await session.commit()
            return True

    async def archive_memory(self, memory_id: str) -> bool:
        """active → archived. Returns True if transition valid."""
        async with async_session_factory() as session:
            result = await session.execute(
                select(MemoryModel).where(
                    MemoryModel.id == memory_id,
                    MemoryModel.deleted_at.is_(None),
                )
            )
            memory = result.scalar_one_or_none()
            if memory is None:
                return False

            if memory.status == "archived":
                raise ValueError("Memory is already archived")
            if not is_valid_memory_status_transition(memory.status, "archived"):
                raise ValueError(f"Invalid memory status transition: {memory.status} -> archived")

            await session.execute(
                update(MemoryModel).where(MemoryModel.id == memory_id)
                .values(status="archived", updated_at=datetime.now(timezone.utc))
            )

            change_log = ChangeLogModel(
                id=str(uuid.uuid4()),
                memory_id=memory_id,
                user_id=memory.user_id,
                change_type="status_changed",
                old_value={"status": memory.status},
                new_value={"status": "archived"},
                changed_by="user",
            )
            session.add(change_log)

            await session.commit()
            return True

    async def unarchive_memory(self, memory_id: str) -> bool:
        """archived → active. Returns True if transition valid."""
        async with async_session_factory() as session:
            result = await session.execute(
                select(MemoryModel).where(
                    MemoryModel.id == memory_id,
                    MemoryModel.deleted_at.is_(None),
                    MemoryModel.status == "archived",
                )
            )
            memory = result.scalar_one_or_none()
            if memory is None:
                return False

            if not is_valid_memory_status_transition("archived", "active"):
                raise ValueError("Invalid memory status transition: archived -> active")

            await session.execute(
                update(MemoryModel).where(MemoryModel.id == memory_id)
                .values(status="active", updated_at=datetime.now(timezone.utc))
            )

            change_log = ChangeLogModel(
                id=str(uuid.uuid4()),
                memory_id=memory_id,
                user_id=memory.user_id,
                change_type="status_changed",
                old_value={"status": "archived"},
                new_value={"status": "active"},
                changed_by="user",
            )
            session.add(change_log)

            await session.commit()
            return True

    async def create_candidate(
        self,
        *,
        user_id: str,
        session_id: str | None = None,
        proposed_content: str,
        proposed_type: str,
        proposed_tier: str = "core",
        source_text: str | None = None,
        reason: str | None = None,
        importance: float = 0.5,
        confidence: float = 0.5,
        extra_metadata: dict | None = None,
    ) -> str:
        """Create a pending_review candidate. Returns candidate ID.

        The optional ``extra_metadata`` dict stores safety classification
        results (§9.6), e.g. ``{"safety_flag": true, "safety_category":
        "self_harm"}``. FLAGGED candidates are stored with
        ``safety_flag=true`` and never auto-injected.
        """
        validate_memory_type(proposed_type)
        validate_memory_tier(proposed_tier)

        candidate_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc)
        expires_at = now + timedelta(days=7)

        async with async_session_factory() as session:
            candidate = CandidateModel(
                id=candidate_id,
                user_id=user_id,
                session_id=session_id,
                proposed_content=proposed_content,
                proposed_type=proposed_type,
                proposed_tier=proposed_tier,
                source_text=source_text,
                reason=reason,
                importance=importance,
                confidence=confidence,
                status="pending_review",
                extra_metadata=extra_metadata,
                created_at=now,
                expires_at=expires_at,
            )
            session.add(candidate)
            await session.commit()

        return candidate_id

    async def approve_candidate(
        self,
        candidate_id: str,
        *,
        edited_content: str | None = None,
    ) -> str | None:
        """Approve candidate → creates Memory, candidate → approved.

        Returns the new Memory ID. Returns None if candidate not found.
        If ``edited_content`` is provided, the new memory uses the
        user-modified content (§4.2 "Edit+Approve" workflow).
        """
        async with async_session_factory() as session:
            result = await session.execute(
                select(CandidateModel).where(
                    CandidateModel.id == candidate_id,
                    CandidateModel.status == "pending_review",
                )
            )
            candidate = result.scalar_one_or_none()
            if candidate is None:
                return None

            if not is_valid_candidate_transition("pending_review", "approved"):
                raise ValueError("Invalid candidate transition: pending_review -> approved")

            memory_id = str(uuid.uuid4())
            now = datetime.now(timezone.utc)

            session_ids = [candidate.session_id] if candidate.session_id else []
            final_content = edited_content if edited_content is not None else candidate.proposed_content

            memory = MemoryModel(
                id=memory_id,
                user_id=candidate.user_id,
                content=final_content,
                memory_type=candidate.proposed_type,
                memory_tier=candidate.proposed_tier,
                importance=candidate.importance,
                confidence=candidate.confidence,
                source_text=candidate.source_text,
                source_session_ids=session_ids,
                source_tier="conversation",
                user_approved=True,
                user_edited=edited_content is not None,
                status="active",
                retrieval_count=0,
                created_at=now,
                updated_at=now,
                extra_metadata=candidate.extra_metadata or {},
            )
            session.add(memory)

            change_log = ChangeLogModel(
                id=str(uuid.uuid4()),
                memory_id=memory_id,
                user_id=candidate.user_id,
                change_type="created",
                old_value=None,
                new_value={
                    "content": final_content,
                    "memory_type": candidate.proposed_type,
                    "memory_tier": candidate.proposed_tier,
                    "importance": candidate.importance,
                    "confidence": candidate.confidence,
                    "source_tier": "conversation",
                    "user_approved": True,
                },
                changed_by="system",
            )
            session.add(change_log)

            await session.execute(
                update(CandidateModel).where(CandidateModel.id == candidate_id)
                .values(status="approved", decided_at=now, created_memory_id=memory_id)
            )

            await session.commit()

        return memory_id

    async def reject_candidate(self, candidate_id: str) -> bool:
        """Reject candidate → status = rejected. Returns True if found."""
        async with async_session_factory() as session:
            result = await session.execute(
                select(CandidateModel).where(
                    CandidateModel.id == candidate_id,
                    CandidateModel.status == "pending_review",
                )
            )
            candidate = result.scalar_one_or_none()
            if candidate is None:
                return False

            if not is_valid_candidate_transition("pending_review", "rejected"):
                raise ValueError("Invalid candidate transition: pending_review -> rejected")

            await session.execute(
                update(CandidateModel).where(CandidateModel.id == candidate_id)
                .values(status="rejected", decided_at=datetime.now(timezone.utc))
            )

            await session.commit()
            return True

    async def expire_candidates(self, user_id: str) -> int:
        """Expire all pending_review candidates past their expires_at.

        Returns count of expired candidates."""
        async with async_session_factory() as session:
            result = await session.execute(
                select(CandidateModel).where(
                    CandidateModel.user_id == user_id,
                    CandidateModel.status == "pending_review",
                    CandidateModel.expires_at < func.now(),
                )
            )
            candidates = result.scalars().all()
            count = len(candidates)

            if count > 0:
                now = datetime.now(timezone.utc)
                await session.execute(
                    update(CandidateModel).where(
                        CandidateModel.user_id == user_id,
                        CandidateModel.status == "pending_review",
                        CandidateModel.expires_at < func.now(),
                    ).values(status="expired", decided_at=now)
                )
                await session.commit()

            return count

    async def log_retrieval(
        self,
        *,
        session_id: str,
        user_id: str,
        message_id: str | None = None,
        query_text: str | None = None,
        l3_retrieved_all: list[dict] | None = None,
        l2_retrieved_all: list[dict] | None = None,
        l3_injected: list[dict] | None = None,
        l2_injected: list[dict] | None = None,
        l1_context: list[str] | None = None,
        total_tokens_used: int | None = None,
        retrieval_stage: str | None = None,
    ) -> str:
        """Write a retrieval log entry. Returns the log ID."""
        if query_text and len(query_text) > 500:
            query_text = query_text[:500]

        if retrieval_stage:
            validate_retrieval_stage(retrieval_stage)

        log_id = str(uuid.uuid4())

        async with async_session_factory() as session:
            log_entry = RetrievalLogModel(
                id=log_id,
                session_id=session_id,
                user_id=user_id,
                message_id=message_id,
                query_text=query_text,
                l3_retrieved_all=l3_retrieved_all or [],
                l2_retrieved_all=l2_retrieved_all or [],
                l3_injected=l3_injected or [],
                l2_injected=l2_injected or [],
                l1_context=l1_context or [],
                total_tokens_used=total_tokens_used,
                retrieval_stage=retrieval_stage,
            )
            session.add(log_entry)
            await session.commit()

        return log_id

    async def store_summary(
        self,
        *,
        session_id: str,
        user_id: str,
        summary_text: str,
        key_topics: list[str] | None = None,
        emotional_arc: str | None = None,
        decisions_mentioned: list[str] | None = None,
        unresolved_questions: list[str] | None = None,
        continuity_hooks: list[str] | None = None,
    ) -> str:
        """Persist a session summary. Returns summary ID."""
        summary_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc)
        expires_at = now + timedelta(days=7)

        async with async_session_factory() as session:
            summary = SummaryModel(
                id=summary_id,
                session_id=session_id,
                user_id=user_id,
                summary_text=summary_text,
                key_topics=key_topics or [],
                emotional_arc=emotional_arc,
                decisions_mentioned=decisions_mentioned or [],
                unresolved_questions=unresolved_questions or [],
                continuity_hooks=continuity_hooks or [],
                expires_at=expires_at,
                created_at=now,
            )
            session.add(summary)
            await session.commit()

        return summary_id

    async def get_latest_summary(self, user_id: str) -> dict | None:
        """Get the most recent unused summary ≤ 7 days old.

        Does NOT mark as used — caller must call mark_summary_used()."""
        cutoff = datetime.now(timezone.utc) - timedelta(days=7)

        async with async_session_factory() as session:
            result = await session.execute(
                select(SummaryModel).where(
                    SummaryModel.user_id == user_id,
                    SummaryModel.used_in_session_id.is_(None),
                    SummaryModel.created_at >= cutoff,
                ).order_by(SummaryModel.created_at.desc()).limit(1)
            )
            row = result.scalar_one_or_none()
            if row is None:
                return None
            return _summary_to_dict(row)

    async def mark_summary_used(self, summary_id: str, session_id: str) -> bool:
        """Mark a summary as consumed by a future session."""
        async with async_session_factory() as session:
            result = await session.execute(
                update(SummaryModel).where(SummaryModel.id == summary_id)
                .values(used_in_session_id=session_id)
            )
            await session.commit()
            return result.rowcount > 0

    async def expire_l2_memories(self, user_id: str) -> int:
        """Expire L2 temporary memories past their expires_at.

        Status: active → expired. Returns count of expired."""
        async with async_session_factory() as session:
            now = datetime.now(timezone.utc)
            result = await session.execute(
                select(MemoryModel).where(
                    MemoryModel.user_id == user_id,
                    MemoryModel.memory_tier == "temporary",
                    MemoryModel.status == "active",
                    MemoryModel.deleted_at.is_(None),
                    MemoryModel.expires_at.is_not(None),
                    MemoryModel.expires_at < now,
                )
            )
            memories = result.scalars().all()
            count = len(memories)

            if count > 0:
                for memory in memories:
                    if is_valid_memory_status_transition(memory.status, "expired"):
                        change_log = ChangeLogModel(
                            id=str(uuid.uuid4()),
                            memory_id=memory.id,
                            user_id=user_id,
                            change_type="status_changed",
                            old_value={"status": "active"},
                            new_value={"status": "expired"},
                            changed_by="system",
                        )
                        session.add(change_log)

                await session.execute(
                    update(MemoryModel).where(
                        MemoryModel.user_id == user_id,
                        MemoryModel.memory_tier == "temporary",
                        MemoryModel.status == "active",
                        MemoryModel.deleted_at.is_(None),
                        MemoryModel.expires_at.is_not(None),
                        MemoryModel.expires_at < now,
                    ).values(status="expired", updated_at=now)
                )
                await session.commit()

            return count

    async def count_by_tier(self, user_id: str) -> dict:
        """Return {'core': N, 'temporary': M} count of active memories."""
        async with async_session_factory() as session:
            result = await session.execute(
                select(MemoryModel.memory_tier, func.count(MemoryModel.id))
                .where(
                    MemoryModel.user_id == user_id,
                    MemoryModel.status == "active",
                    MemoryModel.deleted_at.is_(None),
                )
                .group_by(MemoryModel.memory_tier)
            )
            rows = result.all()
            counts = {"core": 0, "temporary": 0}
            for tier, count in rows:
                counts[tier] = count
            return counts

    # ── PR-5: Candidate query / source trace / export (§6.1) ────────

    async def list_candidates(
        self,
        user_id: str,
        *,
        status: str = "pending_review",
        limit: int = 20,
        offset: int = 0,
    ) -> list[dict]:
        """List candidates with optional status filter (§6.1)."""
        async with async_session_factory() as session:
            conditions = [
                CandidateModel.user_id == user_id,
            ]
            if status:
                validate_candidate_status(status)
                conditions.append(CandidateModel.status == status)

            result = await session.execute(
                select(CandidateModel).where(and_(*conditions))
                .order_by(CandidateModel.importance.desc(), CandidateModel.created_at.desc())
                .limit(limit)
                .offset(offset)
            )
            rows = result.scalars().all()
            return [_candidate_to_dict(row) for row in rows]

    async def get_candidate(self, candidate_id: str) -> dict | None:
        """Get a single candidate by ID (§6.1)."""
        async with async_session_factory() as session:
            result = await session.execute(
                select(CandidateModel).where(CandidateModel.id == candidate_id)
            )
            row = result.scalar_one_or_none()
            if row is None:
                return None
            return _candidate_to_dict(row)

    async def get_candidates_count(
        self, user_id: str, status: str = "pending_review",
    ) -> int:
        """Count candidates for badge display (§6.1)."""
        async with async_session_factory() as session:
            result = await session.execute(
                select(func.count(CandidateModel.id)).where(
                    CandidateModel.user_id == user_id,
                    CandidateModel.status == status,
                )
            )
            return result.scalar_one()

    async def get_change_log(self, memory_id: str) -> list[dict]:
        """Get version history (change log) for a memory (§6.1).

        Returns entries newest-first. Used by GET /memory/{id}/history.
        """
        async with async_session_factory() as session:
            result = await session.execute(
                select(ChangeLogModel).where(
                    ChangeLogModel.memory_id == memory_id,
                ).order_by(ChangeLogModel.changed_at.desc())
            )
            rows = result.scalars().all()
            return [_changelog_to_dict(row) for row in rows]

    async def get_source_chain(self, memory_id: str) -> dict | None:
        """Build the source trace for a memory (§6.1, §2.7).

        Returns: {memory_id, source_tier, source_sessions,
                  source_messages, source_context, extraction_date}
        or None if the memory is not found.
        """
        memory = await self.get_memory(memory_id)
        if memory is None:
            return None

        source_sessions = [
            {"session_id": sid} for sid in (memory.get("source_session_ids") or [])
        ]
        source_messages = [
            {"message_id": mid} for mid in (memory.get("source_message_ids") or [])
        ]

        return {
            "memory_id": memory_id,
            "source_tier": memory.get("source_tier"),
            "source_sessions": source_sessions,
            "source_messages": source_messages,
            "source_context": memory.get("source_context"),
            "extraction_date": memory.get("created_at"),
        }

    async def export_memories(
        self,
        user_id: str,
        *,
        tier: str = "core",
    ) -> dict:
        """Export a user's memories, candidates, and stats (§6.1).

        Defaults to tier='core' only — L2 temporary memories are
        user-invisible per architecture §4.3. Pass tier='all' for
        full transparency / debugging.
        """
        if tier == "all":
            memories = await self.list_memories(user_id, limit=500)
        else:
            validate_memory_tier(tier)
            memories = await self.list_memories(user_id, tier=tier, limit=500)
        candidates = await self.list_candidates(
            user_id, status="pending_review", limit=100,
        )
        counts = await self.count_by_tier(user_id)
        pending_count = await self.get_candidates_count(user_id)

        return {
            "memories": memories,
            "candidates": candidates,
            "stats": {
                "total_memories": len(memories),
                "active_core": counts.get("core", 0),
                "pending_candidates": pending_count,
            },
        }

    async def _enforce_count_cap(self, session, user_id: str, memory_tier: str) -> None:
        """Enforce memory count caps per tier."""
        cap = settings.MEMORY_L3_MAX_COUNT if memory_tier == "core" else settings.MEMORY_L2_MAX_COUNT

        result = await session.execute(
            select(func.count(MemoryModel.id)).where(
                MemoryModel.user_id == user_id,
                MemoryModel.memory_tier == memory_tier,
                MemoryModel.status == "active",
                MemoryModel.deleted_at.is_(None),
            )
        )
        current_count = result.scalar_one()

        if current_count >= cap:
            if memory_tier == "core":
                raise ValueError(f"L3 memory cap reached: {cap}")
            else:
                oldest = await session.execute(
                    select(MemoryModel).where(
                        MemoryModel.user_id == user_id,
                        MemoryModel.memory_tier == "temporary",
                        MemoryModel.status == "active",
                        MemoryModel.deleted_at.is_(None),
                    ).order_by(MemoryModel.created_at.asc()).limit(1)
                )
                oldest_memory = oldest.scalar_one_or_none()

                if oldest_memory:
                    change_log = ChangeLogModel(
                        id=str(uuid.uuid4()),
                        memory_id=oldest_memory.id,
                        user_id=user_id,
                        change_type="status_changed",
                        old_value={"status": "active"},
                        new_value={"status": "expired"},
                        changed_by="system",
                    )
                    session.add(change_log)

                    await session.execute(
                        update(MemoryModel).where(MemoryModel.id == oldest_memory.id)
                        .values(status="expired", updated_at=datetime.now(timezone.utc))
                    )

    @property
    def agent(self):
        """Lazy-loaded MemoryManagerAgent singleton.

        Returns a MemoryManagerAgent wired to this MemoryService instance.
        The agent is created once and cached for the lifetime of the service.
        """
        if not hasattr(self, '_agent'):
            from engine.memory.agent import MemoryManagerAgent
            self._agent = MemoryManagerAgent(memory_service=self)
        return self._agent


def _model_to_dict(model: MemoryModel) -> dict:
    """Convert SQLAlchemy Memory model → plain dict."""
    extra = model.extra_metadata or {}
    return {
        "id": model.id,
        "user_id": model.user_id,
        "memory_type": model.memory_type,
        "memory_tier": model.memory_tier,
        "content": model.content,
        "source_text": model.source_text,
        "importance": model.importance,
        "confidence": model.confidence,
        "status": model.status,
        "user_approved": model.user_approved,
        "user_edited": model.user_edited,
        "previous_version_id": model.previous_version_id,
        "source_session_ids": model.source_session_ids or [],
        "source_message_ids": model.source_message_ids or [],
        "source_context": model.source_context,
        "source_tier": model.source_tier,
        "expires_at": model.expires_at.isoformat() if model.expires_at else None,
        "retrieval_count": model.retrieval_count,
        "last_retrieved_at": model.last_retrieved_at.isoformat() if model.last_retrieved_at else None,
        "created_at": model.created_at.isoformat() if model.created_at else None,
        "updated_at": model.updated_at.isoformat() if model.updated_at else None,
        "deleted_at": model.deleted_at.isoformat() if model.deleted_at else None,
        "safety_flag": bool(extra.get("safety_flag", False)),
        "extra_metadata": model.extra_metadata,
    }


def _summary_to_dict(model: SummaryModel) -> dict:
    """Convert SQLAlchemy SessionSummary model → plain dict."""
    return {
        "id": model.id,
        "session_id": model.session_id,
        "user_id": model.user_id,
        "summary_text": model.summary_text,
        "key_topics": model.key_topics or [],
        "emotional_arc": model.emotional_arc,
        "decisions_mentioned": model.decisions_mentioned or [],
        "unresolved_questions": model.unresolved_questions or [],
        "continuity_hooks": model.continuity_hooks or [],
        "used_in_session_id": model.used_in_session_id,
        "expires_at": model.expires_at.isoformat() if model.expires_at else None,
        "created_at": model.created_at.isoformat() if model.created_at else None,
    }


def _candidate_to_dict(model: CandidateModel) -> dict:
    """Convert SQLAlchemy Candidate model → plain dict (§6.2)."""
    extra = model.extra_metadata or {}
    return {
        "id": model.id,
        "user_id": model.user_id,
        "session_id": model.session_id,
        "proposed_content": model.proposed_content,
        "proposed_type": model.proposed_type,
        "proposed_tier": model.proposed_tier,
        "source_text": model.source_text,
        "reason": model.reason,
        "importance": model.importance,
        "confidence": model.confidence,
        "status": model.status,
        "safety_flag": bool(extra.get("safety_flag", False)),
        "safety_category": extra.get("safety_category"),
        "source_session_ids": [model.session_id] if model.session_id else [],
        "created_memory_id": model.created_memory_id,
        "created_at": model.created_at.isoformat() if model.created_at else None,
        "expires_at": model.expires_at.isoformat() if model.expires_at else None,
        "decided_at": model.decided_at.isoformat() if model.decided_at else None,
    }


def _changelog_to_dict(model: ChangeLogModel) -> dict:
    """Convert SQLAlchemy ChangeLog model → plain dict (§6.2)."""
    return {
        "id": model.id,
        "memory_id": model.memory_id,
        "user_id": model.user_id,
        "change_type": model.change_type,
        "old_value": model.old_value,
        "new_value": model.new_value,
        "changed_by": model.changed_by,
        "changed_at": model.changed_at.isoformat() if model.changed_at else None,
        "created_at": model.changed_at.isoformat() if model.changed_at else None,
    }


memory_service = MemoryService()