"""Tests for MemoryService storage layer — PR-2 specification."""

import pytest
import uuid
from datetime import datetime, timedelta, timezone
from sqlalchemy import select, func, update

from db.models.memory import Memory as MemoryModel
from db.models.memory_candidate import MemoryCandidate as CandidateModel
from db.models.memory_change_log import MemoryChangeLog as ChangeLogModel
from db.models.memory_retrieval_log import MemoryRetrievalLog as RetrievalLogModel
from db.models.session_summary import SessionSummary as SummaryModel


@pytest.mark.asyncio
class TestMemoryCRUD:
    """Memory CRUD Tests (18 tests)."""

    async def test_create_memory_minimal(self, memory_service_with_mocked_session, test_user):
        memory_service = memory_service_with_mocked_session
        memory_id = await memory_service.create_memory(
            user_id=test_user,
            content="Test memory content",
            memory_type="concern",
            memory_tier="core",
        )
        assert memory_id is not None
        assert len(memory_id) == 36

    async def test_create_memory_all_fields(self, memory_service_with_mocked_session, test_user):
        memory_service = memory_service_with_mocked_session
        memory_id = await memory_service.create_memory(
            user_id=test_user,
            content="Complete memory with all fields",
            memory_type="goal",
            memory_tier="temporary",
            importance=0.8,
            confidence=0.9,
            source_text="Source conversation text",
            source_session_ids=["session1", "session2"],
            source_message_ids=["msg1", "msg2"],
            source_context="Context description",
            source_tier="conversation",
            user_approved=True,
        )
        memory = await memory_service.get_memory(memory_id)
        assert memory is not None
        assert memory["content"] == "Complete memory with all fields"
        assert memory["importance"] == 0.8
        assert memory["confidence"] == 0.9
        assert memory["user_approved"] is True
        assert memory["source_session_ids"] == ["session1", "session2"]

    async def test_create_memory_returns_id(self, memory_service_with_mocked_session, test_user):
        memory_service = memory_service_with_mocked_session
        memory_id = await memory_service.create_memory(
            user_id=test_user,
            content="Test",
            memory_type="identity",
            memory_tier="core",
        )
        assert isinstance(memory_id, str)
        assert len(memory_id) == 36

    async def test_create_memory_change_log(self, memory_service_with_mocked_session, test_user, session_factory):
        memory_service = memory_service_with_mocked_session
        memory_id = await memory_service.create_memory(
            user_id=test_user,
            content="Test for change log",
            memory_type="concern",
            memory_tier="core",
        )
        async with session_factory() as session:
            result = await session.execute(
                select(ChangeLogModel).where(ChangeLogModel.memory_id == memory_id)
            )
            logs = result.scalars().all()
            assert len(logs) == 1
            assert logs[0].change_type == "created"

    async def test_create_memory_invalid_type(self, memory_service_with_mocked_session, test_user):
        memory_service = memory_service_with_mocked_session
        with pytest.raises(ValueError):
            await memory_service.create_memory(
                user_id=test_user,
                content="Test",
                memory_type="invalid_type",
                memory_tier="core",
            )

    async def test_create_memory_invalid_tier(self, memory_service_with_mocked_session, test_user):
        memory_service = memory_service_with_mocked_session
        with pytest.raises(ValueError):
            await memory_service.create_memory(
                user_id=test_user,
                content="Test",
                memory_type="concern",
                memory_tier="invalid_tier",
            )

    async def test_create_memory_l2_auto_expiry(self, memory_service_with_mocked_session, test_user):
        memory_service = memory_service_with_mocked_session
        memory_id = await memory_service.create_memory(
            user_id=test_user,
            content="L2 memory",
            memory_type="situation",
            memory_tier="temporary",
        )
        memory = await memory_service.get_memory(memory_id)
        assert memory is not None
        assert memory["expires_at"] is not None

    async def test_create_memory_l3_no_expiry(self, memory_service_with_mocked_session, test_user):
        memory_service = memory_service_with_mocked_session
        memory_id = await memory_service.create_memory(
            user_id=test_user,
            content="L3 memory",
            memory_type="value",
            memory_tier="core",
        )
        memory = await memory_service.get_memory(memory_id)
        assert memory is not None
        assert memory["expires_at"] is None

    async def test_get_memory_exists(self, memory_service_with_mocked_session, test_user):
        memory_service = memory_service_with_mocked_session
        memory_id = await memory_service.create_memory(
            user_id=test_user,
            content="Get test",
            memory_type="concern",
            memory_tier="core",
        )
        memory = await memory_service.get_memory(memory_id)
        assert memory is not None
        assert memory["id"] == memory_id
        assert memory["content"] == "Get test"

    async def test_get_memory_not_found(self, memory_service_with_mocked_session):
        memory_service = memory_service_with_mocked_session
        memory = await memory_service.get_memory("nonexistent-id")
        assert memory is None

    async def test_get_memory_soft_deleted(self, memory_service_with_mocked_session, test_user):
        memory_service = memory_service_with_mocked_session
        memory_id = await memory_service.create_memory(
            user_id=test_user,
            content="Soft delete test",
            memory_type="concern",
            memory_tier="core",
        )
        await memory_service.delete_memory(memory_id)
        memory = await memory_service.get_memory(memory_id)
        assert memory is None

    async def test_list_memories_all(self, memory_service_with_mocked_session, test_user):
        memory_service = memory_service_with_mocked_session
        await memory_service.create_memory(
            user_id=test_user, content="Mem1", memory_type="concern", memory_tier="core"
        )
        await memory_service.create_memory(
            user_id=test_user, content="Mem2", memory_type="goal", memory_tier="core"
        )
        memories = await memory_service.list_memories(test_user)
        assert len(memories) >= 2

    async def test_list_memories_filter_by_tier(self, memory_service_with_mocked_session, test_user):
        memory_service = memory_service_with_mocked_session
        await memory_service.create_memory(
            user_id=test_user, content="Core mem", memory_type="concern", memory_tier="core"
        )
        await memory_service.create_memory(
            user_id=test_user, content="Temp mem", memory_type="situation", memory_tier="temporary"
        )
        core_memories = await memory_service.list_memories(test_user, tier="core")
        assert all(m["memory_tier"] == "core" for m in core_memories)

    async def test_list_memories_filter_by_status(self, memory_service_with_mocked_session, test_user):
        memory_service = memory_service_with_mocked_session
        memory_id = await memory_service.create_memory(
            user_id=test_user, content="Archive test", memory_type="concern", memory_tier="core"
        )
        await memory_service.archive_memory(memory_id)
        active_memories = await memory_service.list_memories(test_user, status="active")
        assert all(m["status"] == "active" for m in active_memories)

    async def test_list_memories_filter_by_type(self, memory_service_with_mocked_session, test_user):
        memory_service = memory_service_with_mocked_session
        await memory_service.create_memory(
            user_id=test_user, content="Concern", memory_type="concern", memory_tier="core"
        )
        await memory_service.create_memory(
            user_id=test_user, content="Goal", memory_type="goal", memory_tier="core"
        )
        concerns = await memory_service.list_memories(test_user, memory_type="concern")
        assert all(m["memory_type"] == "concern" for m in concerns)

    async def test_list_memories_pagination(self, memory_service_with_mocked_session, test_user):
        memory_service = memory_service_with_mocked_session
        for i in range(5):
            await memory_service.create_memory(
                user_id=test_user, content=f"Mem {i}", memory_type="concern", memory_tier="core"
            )
        page1 = await memory_service.list_memories(test_user, limit=2, offset=0)
        page2 = await memory_service.list_memories(test_user, limit=2, offset=2)
        assert len(page1) == 2
        assert len(page2) == 2

    async def test_list_memories_empty(self, memory_service_with_mocked_session):
        memory_service = memory_service_with_mocked_session
        memories = await memory_service.list_memories("nonexistent-user")
        assert memories == []

    async def test_list_memories_excludes_deleted(self, memory_service_with_mocked_session, test_user):
        memory_service = memory_service_with_mocked_session
        memory_id = await memory_service.create_memory(
            user_id=test_user, content="Delete test", memory_type="concern", memory_tier="core"
        )
        await memory_service.delete_memory(memory_id)
        memories = await memory_service.list_memories(test_user)
        assert not any(m["id"] == memory_id for m in memories)


@pytest.mark.asyncio
class TestEditNewVersion:
    """Edit = New Version Tests (8 tests)."""

    async def test_update_memory_creates_new_version(self, memory_service_with_mocked_session, test_user):
        memory_service = memory_service_with_mocked_session
        original_id = await memory_service.create_memory(
            user_id=test_user, content="v1", memory_type="concern", memory_tier="core"
        )
        new_id = await memory_service.update_memory(original_id, content="v2")
        assert new_id is not None
        assert new_id != original_id

    async def test_update_memory_supersedes_original(self, memory_service_with_mocked_session, test_user, session_factory):
        memory_service = memory_service_with_mocked_session
        original_id = await memory_service.create_memory(
            user_id=test_user, content="v1", memory_type="concern", memory_tier="core"
        )
        await memory_service.update_memory(original_id, content="v2")
        async with session_factory() as session:
            result = await session.execute(
                select(MemoryModel).where(MemoryModel.id == original_id)
            )
            original = result.scalar_one_or_none()
            assert original is not None
            assert original.status == "superseded"

    async def test_update_memory_preserves_unchanged_fields(self, memory_service_with_mocked_session, test_user):
        memory_service = memory_service_with_mocked_session
        original_id = await memory_service.create_memory(
            user_id=test_user,
            content="v1",
            memory_type="concern",
            memory_tier="core",
            importance=0.5,
            confidence=0.6,
        )
        new_id = await memory_service.update_memory(original_id, content="v2")
        new_memory = await memory_service.get_memory(new_id)
        assert new_memory["importance"] == 0.5
        assert new_memory["confidence"] == 0.6

    async def test_update_memory_version_chain(self, memory_service_with_mocked_session, test_user):
        memory_service = memory_service_with_mocked_session
        original_id = await memory_service.create_memory(
            user_id=test_user, content="v1", memory_type="concern", memory_tier="core"
        )
        new_id = await memory_service.update_memory(original_id, content="v2")
        new_memory = await memory_service.get_memory(new_id)
        assert new_memory["previous_version_id"] == original_id

    async def test_update_memory_user_edited_flag(self, memory_service_with_mocked_session, test_user):
        memory_service = memory_service_with_mocked_session
        original_id = await memory_service.create_memory(
            user_id=test_user, content="v1", memory_type="concern", memory_tier="core"
        )
        new_id = await memory_service.update_memory(original_id, content="v2")
        new_memory = await memory_service.get_memory(new_id)
        assert new_memory["user_edited"] is True

    async def test_update_memory_user_approved_flag(self, memory_service_with_mocked_session, test_user):
        memory_service = memory_service_with_mocked_session
        original_id = await memory_service.create_memory(
            user_id=test_user, content="v1", memory_type="concern", memory_tier="core", user_approved=False
        )
        new_id = await memory_service.update_memory(original_id, content="v2")
        new_memory = await memory_service.get_memory(new_id)
        assert new_memory["user_approved"] is True

    async def test_update_memory_not_found(self, memory_service_with_mocked_session):
        memory_service = memory_service_with_mocked_session
        result = await memory_service.update_memory("nonexistent-id", content="v2")
        assert result is None

    async def test_update_memory_two_change_logs(self, memory_service_with_mocked_session, test_user, session_factory):
        memory_service = memory_service_with_mocked_session
        original_id = await memory_service.create_memory(
            user_id=test_user, content="v1", memory_type="concern", memory_tier="core"
        )
        new_id = await memory_service.update_memory(original_id, content="v2")
        async with session_factory() as session:
            result = await session.execute(
                select(ChangeLogModel).where(
                    ChangeLogModel.memory_id.in_([original_id, new_id])
                )
            )
            logs = result.scalars().all()
            assert len(logs) >= 2


@pytest.mark.asyncio
class TestDeleteRestore:
    """Delete / Restore Tests (7 tests)."""

    async def test_soft_delete_sets_deleted_at(self, memory_service_with_mocked_session, test_user, session_factory):
        memory_service = memory_service_with_mocked_session
        memory_id = await memory_service.create_memory(
            user_id=test_user, content="Delete test", memory_type="concern", memory_tier="core"
        )
        await memory_service.delete_memory(memory_id)
        async with session_factory() as session:
            result = await session.execute(
                select(MemoryModel).where(MemoryModel.id == memory_id)
            )
            memory = result.scalar_one_or_none()
            assert memory is not None
            assert memory.deleted_at is not None

    async def test_soft_delete_change_log(self, memory_service_with_mocked_session, test_user, session_factory):
        memory_service = memory_service_with_mocked_session
        memory_id = await memory_service.create_memory(
            user_id=test_user, content="Delete log", memory_type="concern", memory_tier="core"
        )
        await memory_service.delete_memory(memory_id)
        async with session_factory() as session:
            result = await session.execute(
                select(ChangeLogModel).where(
                    ChangeLogModel.memory_id == memory_id,
                    ChangeLogModel.change_type == "deleted"
                )
            )
            log = result.scalar_one_or_none()
            assert log is not None

    async def test_soft_delete_excluded_from_get(self, memory_service_with_mocked_session, test_user):
        memory_service = memory_service_with_mocked_session
        memory_id = await memory_service.create_memory(
            user_id=test_user, content="Excluded", memory_type="concern", memory_tier="core"
        )
        await memory_service.delete_memory(memory_id)
        memory = await memory_service.get_memory(memory_id)
        assert memory is None

    async def test_restore_clears_deleted_at(self, memory_service_with_mocked_session, test_user):
        memory_service = memory_service_with_mocked_session
        memory_id = await memory_service.create_memory(
            user_id=test_user, content="Restore test", memory_type="concern", memory_tier="core"
        )
        await memory_service.delete_memory(memory_id)
        await memory_service.restore_memory(memory_id)
        memory = await memory_service.get_memory(memory_id)
        assert memory is not None
        assert memory["status"] == "active"

    async def test_restore_change_log(self, memory_service_with_mocked_session, test_user, session_factory):
        memory_service = memory_service_with_mocked_session
        memory_id = await memory_service.create_memory(
            user_id=test_user, content="Restore log", memory_type="concern", memory_tier="core"
        )
        await memory_service.delete_memory(memory_id)
        await memory_service.restore_memory(memory_id)
        async with session_factory() as session:
            result = await session.execute(
                select(ChangeLogModel).where(
                    ChangeLogModel.memory_id == memory_id,
                    ChangeLogModel.change_type == "status_changed"
                )
            )
            logs = result.scalars().all()
            assert len(logs) >= 1

    async def test_hard_delete_requires_soft_delete_first(self, memory_service_with_mocked_session, test_user):
        memory_service = memory_service_with_mocked_session
        memory_id = await memory_service.create_memory(
            user_id=test_user, content="Hard delete", memory_type="concern", memory_tier="core"
        )
        with pytest.raises(ValueError):
            await memory_service.hard_delete_memory(memory_id)

    async def test_hard_delete_removes_row(self, memory_service_with_mocked_session, test_user, session_factory):
        memory_service = memory_service_with_mocked_session
        memory_id = await memory_service.create_memory(
            user_id=test_user, content="Hard delete remove", memory_type="concern", memory_tier="core"
        )
        await memory_service.delete_memory(memory_id)
        await memory_service.hard_delete_memory(memory_id)
        async with session_factory() as session:
            result = await session.execute(
                select(MemoryModel).where(MemoryModel.id == memory_id)
            )
            memory = result.scalar_one_or_none()
            assert memory is None


@pytest.mark.asyncio
class TestArchiveUnarchive:
    """Archive / Unarchive Tests (4 tests)."""

    async def test_archive_active_memory(self, memory_service_with_mocked_session, test_user):
        memory_service = memory_service_with_mocked_session
        memory_id = await memory_service.create_memory(
            user_id=test_user, content="Archive test", memory_type="concern", memory_tier="core"
        )
        result = await memory_service.archive_memory(memory_id)
        assert result is True
        memory = await memory_service.get_memory(memory_id)
        assert memory["status"] == "archived"

    async def test_unarchive_archived_memory(self, memory_service_with_mocked_session, test_user):
        memory_service = memory_service_with_mocked_session
        memory_id = await memory_service.create_memory(
            user_id=test_user, content="Unarchive test", memory_type="concern", memory_tier="core"
        )
        await memory_service.archive_memory(memory_id)
        result = await memory_service.unarchive_memory(memory_id)
        assert result is True
        memory = await memory_service.get_memory(memory_id)
        assert memory["status"] == "active"

    async def test_archive_invalid_transition(self, memory_service_with_mocked_session, test_user):
        memory_service = memory_service_with_mocked_session
        memory_id = await memory_service.create_memory(
            user_id=test_user, content="Invalid transition", memory_type="concern", memory_tier="core"
        )
        await memory_service.archive_memory(memory_id)
        with pytest.raises(ValueError):
            await memory_service.archive_memory(memory_id)

    async def test_archive_not_found(self, memory_service_with_mocked_session):
        memory_service = memory_service_with_mocked_session
        result = await memory_service.archive_memory("nonexistent-id")
        assert result is False


@pytest.mark.asyncio
class TestCandidateManagement:
    """Candidate Management Tests (8 tests)."""

    async def test_create_candidate_pending_review(self, memory_service_with_mocked_session, test_user, session_factory):
        memory_service = memory_service_with_mocked_session
        candidate_id = await memory_service.create_candidate(
            user_id=test_user,
            proposed_content="Candidate content",
            proposed_type="concern",
            proposed_tier="core",
        )
        async with session_factory() as session:
            result = await session.execute(
                select(CandidateModel).where(CandidateModel.id == candidate_id)
            )
            candidate = result.scalar_one_or_none()
            assert candidate is not None
            assert candidate.status == "pending_review"

    async def test_create_candidate_expires_at(self, memory_service_with_mocked_session, test_user, session_factory):
        memory_service = memory_service_with_mocked_session
        candidate_id = await memory_service.create_candidate(
            user_id=test_user,
            proposed_content="7-day expiry",
            proposed_type="concern",
            proposed_tier="core",
        )
        async with session_factory() as session:
            result = await session.execute(
                select(CandidateModel).where(CandidateModel.id == candidate_id)
            )
            candidate = result.scalar_one_or_none()
            assert candidate is not None
            assert candidate.expires_at is not None

    async def test_approve_candidate_creates_memory(self, memory_service_with_mocked_session, test_user):
        memory_service = memory_service_with_mocked_session
        candidate_id = await memory_service.create_candidate(
            user_id=test_user,
            session_id="test-session",
            proposed_content="Approved content",
            proposed_type="concern",
            proposed_tier="core",
        )
        memory_id = await memory_service.approve_candidate(candidate_id)
        assert memory_id is not None
        memory = await memory_service.get_memory(memory_id)
        assert memory is not None
        assert memory["content"] == "Approved content"

    async def test_approve_candidate_status_change(self, memory_service_with_mocked_session, test_user, session_factory):
        memory_service = memory_service_with_mocked_session
        candidate_id = await memory_service.create_candidate(
            user_id=test_user,
            proposed_content="Status change",
            proposed_type="concern",
            proposed_tier="core",
        )
        await memory_service.approve_candidate(candidate_id)
        async with session_factory() as session:
            result = await session.execute(
                select(CandidateModel).where(CandidateModel.id == candidate_id)
            )
            candidate = result.scalar_one_or_none()
            assert candidate is not None
            assert candidate.status == "approved"
            assert candidate.decided_at is not None

    async def test_approve_candidate_not_found(self, memory_service_with_mocked_session):
        memory_service = memory_service_with_mocked_session
        result = await memory_service.approve_candidate("nonexistent-id")
        assert result is None

    async def test_reject_candidate(self, memory_service_with_mocked_session, test_user, session_factory):
        memory_service = memory_service_with_mocked_session
        candidate_id = await memory_service.create_candidate(
            user_id=test_user,
            proposed_content="Rejected",
            proposed_type="concern",
            proposed_tier="core",
        )
        result = await memory_service.reject_candidate(candidate_id)
        assert result is True
        async with session_factory() as session:
            result = await session.execute(
                select(CandidateModel).where(CandidateModel.id == candidate_id)
            )
            candidate = result.scalar_one_or_none()
            assert candidate.status == "rejected"

    async def test_expire_candidates(self, memory_service_with_mocked_session, test_user, session_factory):
        memory_service = memory_service_with_mocked_session
        candidate_id = await memory_service.create_candidate(
            user_id=test_user,
            proposed_content="Expiring candidate",
            proposed_type="concern",
            proposed_tier="core",
        )
        async with session_factory() as session:
            from datetime import datetime, timezone, timedelta
            await session.execute(
                update(CandidateModel).where(CandidateModel.id == candidate_id)
                .values(expires_at=datetime.now(timezone.utc) - timedelta(days=1))
            )
            await session.commit()
        count = await memory_service.expire_candidates(test_user)
        assert count == 1

    async def test_approve_already_rejected_candidate(self, memory_service_with_mocked_session, test_user):
        memory_service = memory_service_with_mocked_session
        candidate_id = await memory_service.create_candidate(
            user_id=test_user,
            proposed_content="Already rejected",
            proposed_type="concern",
            proposed_tier="core",
        )
        await memory_service.reject_candidate(candidate_id)
        result = await memory_service.approve_candidate(candidate_id)
        assert result is None


@pytest.mark.asyncio
class TestRetrievalLogging:
    """Retrieval Logging Tests (5 tests)."""

    async def test_log_retrieval_full(self, memory_service_with_mocked_session, test_user, session_factory):
        memory_service = memory_service_with_mocked_session
        log_id = await memory_service.log_retrieval(
            session_id="test-session",
            user_id=test_user,
            message_id="msg-1",
            query_text="Test query",
            l3_retrieved_all=[{"memory_id": "m1", "content": "test"}],
            l2_retrieved_all=[],
            l3_injected=[{"memory_id": "m1", "content": "test"}],
            l2_injected=[],
            l1_context=["context1"],
            total_tokens_used=100,
            retrieval_stage="ARRIVAL",
        )
        async with session_factory() as session:
            result = await session.execute(
                select(RetrievalLogModel).where(RetrievalLogModel.id == log_id)
            )
            log = result.scalar_one_or_none()
            assert log is not None
            assert log.query_text == "Test query"
            assert log.total_tokens_used == 100
            assert log.retrieval_stage == "ARRIVAL"

    async def test_log_retrieval_budget_trimming(self, memory_service_with_mocked_session, test_user, session_factory):
        memory_service = memory_service_with_mocked_session
        log_id = await memory_service.log_retrieval(
            session_id="test-session",
            user_id=test_user,
            l3_retrieved_all=[{"memory_id": f"m{i}"} for i in range(5)],
            l3_injected=[{"memory_id": f"m{i}"} for i in range(3)],
        )
        async with session_factory() as session:
            result = await session.execute(
                select(RetrievalLogModel).where(RetrievalLogModel.id == log_id)
            )
            log = result.scalar_one_or_none()
            assert log is not None
            assert len(log.l3_retrieved_all) == 5
            assert len(log.l3_injected) == 3

    async def test_log_retrieval_query_truncation(self, memory_service_with_mocked_session, test_user, session_factory):
        memory_service = memory_service_with_mocked_session
        long_query = "x" * 600
        log_id = await memory_service.log_retrieval(
            session_id="test-session",
            user_id=test_user,
            query_text=long_query,
        )
        async with session_factory() as session:
            result = await session.execute(
                select(RetrievalLogModel).where(RetrievalLogModel.id == log_id)
            )
            log = result.scalar_one_or_none()
            assert log is not None
            assert len(log.query_text) == 500

    async def test_log_retrieval_invalid_stage(self, memory_service_with_mocked_session, test_user):
        memory_service = memory_service_with_mocked_session
        with pytest.raises(ValueError):
            await memory_service.log_retrieval(
                session_id="test-session",
                user_id=test_user,
                retrieval_stage="INVALID_STAGE",
            )

    async def test_log_retrieval_defaults(self, memory_service_with_mocked_session, test_user, session_factory):
        memory_service = memory_service_with_mocked_session
        log_id = await memory_service.log_retrieval(
            session_id="test-session",
            user_id=test_user,
        )
        async with session_factory() as session:
            result = await session.execute(
                select(RetrievalLogModel).where(RetrievalLogModel.id == log_id)
            )
            log = result.scalar_one_or_none()
            assert log is not None
            assert log.message_id is None
            assert log.query_text is None


@pytest.mark.asyncio
class TestSessionSummary:
    """Session Summary Tests (5 tests)."""

    async def test_store_summary_json_arrays(self, memory_service_with_mocked_session, test_user, test_session, session_factory):
        memory_service = memory_service_with_mocked_session
        summary_id = await memory_service.store_summary(
            session_id=test_session,
            user_id=test_user,
            summary_text="Test summary",
            key_topics=["topic1", "topic2"],
            decisions_mentioned=["decision1"],
            unresolved_questions=["question1"],
            continuity_hooks=["hook1"],
        )
        async with session_factory() as session:
            result = await session.execute(
                select(SummaryModel).where(SummaryModel.id == summary_id)
            )
            summary = result.scalar_one_or_none()
            assert summary is not None
            assert isinstance(summary.key_topics, list)
            assert summary.key_topics == ["topic1", "topic2"]
            assert isinstance(summary.decisions_mentioned, list)

    async def test_get_latest_summary_returns_most_recent(self, memory_service_with_mocked_session, test_user, test_session, session_factory):
        memory_service = memory_service_with_mocked_session
        await memory_service.store_summary(
            session_id=test_session,
            user_id=test_user,
            summary_text="Old summary",
        )
        async with session_factory() as session:
            from db.models.session import Session
            new_session_id = str(uuid.uuid4())
            session.add(Session(id=new_session_id, user_id=test_user))
            await session.commit()
        await memory_service.store_summary(
            session_id=new_session_id,
            user_id=test_user,
            summary_text="New summary",
        )
        latest = await memory_service.get_latest_summary(test_user)
        assert latest is not None
        assert latest["summary_text"] == "New summary"

    async def test_get_latest_summary_excludes_used(self, memory_service_with_mocked_session, test_user, test_session):
        memory_service = memory_service_with_mocked_session
        summary_id = await memory_service.store_summary(
            session_id=test_session,
            user_id=test_user,
            summary_text="To be used",
        )
        await memory_service.mark_summary_used(summary_id, test_session)
        latest = await memory_service.get_latest_summary(test_user)
        assert latest is None

    async def test_mark_summary_used(self, memory_service_with_mocked_session, test_user, test_session, session_factory):
        memory_service = memory_service_with_mocked_session
        summary_id = await memory_service.store_summary(
            session_id=test_session,
            user_id=test_user,
            summary_text="Mark used",
        )
        result = await memory_service.mark_summary_used(summary_id, test_session)
        assert result is True
        async with session_factory() as session:
            result = await session.execute(
                select(SummaryModel).where(SummaryModel.id == summary_id)
            )
            summary = result.scalar_one_or_none()
            assert summary.used_in_session_id == test_session

    async def test_get_latest_summary_none_when_empty(self, memory_service_with_mocked_session):
        memory_service = memory_service_with_mocked_session
        latest = await memory_service.get_latest_summary("nonexistent")
        assert latest is None


@pytest.mark.asyncio
class TestCountCap:
    """Count Cap Tests (3 tests)."""

    async def test_count_by_tier_accurate(self, memory_service_with_mocked_session, test_user):
        memory_service = memory_service_with_mocked_session
        await memory_service.create_memory(
            user_id=test_user, content="Core 1", memory_type="concern", memory_tier="core"
        )
        await memory_service.create_memory(
            user_id=test_user, content="Core 2", memory_type="goal", memory_tier="core"
        )
        await memory_service.create_memory(
            user_id=test_user, content="Temp 1", memory_type="situation", memory_tier="temporary"
        )
        counts = await memory_service.count_by_tier(test_user)
        assert counts["core"] >= 2
        assert counts["temporary"] >= 1

    async def test_l3_cap_enforcement(self, memory_service_with_mocked_session, test_user):
        memory_service = memory_service_with_mocked_session
        from config.settings import settings
        for i in range(settings.MEMORY_L3_MAX_COUNT):
            await memory_service.create_memory(
                user_id=test_user, content=f"Core {i}", memory_type="concern", memory_tier="core"
            )
        with pytest.raises(ValueError):
            await memory_service.create_memory(
                user_id=test_user, content="Over cap", memory_type="concern", memory_tier="core"
            )

    async def test_l2_cap_auto_expiry(self, memory_service_with_mocked_session, test_user):
        memory_service = memory_service_with_mocked_session
        from config.settings import settings
        for i in range(settings.MEMORY_L2_MAX_COUNT):
            await memory_service.create_memory(
                user_id=test_user, content=f"Temp {i}", memory_type="situation", memory_tier="temporary"
            )
        await memory_service.create_memory(
            user_id=test_user, content="New temp", memory_type="situation", memory_tier="temporary"
        )
        counts = await memory_service.count_by_tier(test_user)
        assert counts["temporary"] <= settings.MEMORY_L2_MAX_COUNT


@pytest.mark.asyncio
class TestStateMachine:
    """State Machine Tests (4 tests)."""

    async def test_status_transition_active_to_archived_valid(self, memory_service_with_mocked_session, test_user):
        memory_service = memory_service_with_mocked_session
        memory_id = await memory_service.create_memory(
            user_id=test_user, content="Valid transition", memory_type="concern", memory_tier="core"
        )
        result = await memory_service.archive_memory(memory_id)
        assert result is True

    async def test_status_transition_superseded_to_active_invalid(self, memory_service_with_mocked_session, test_user, session_factory):
        memory_service = memory_service_with_mocked_session
        original_id = await memory_service.create_memory(
            user_id=test_user, content="Superseded test", memory_type="concern", memory_tier="core"
        )
        await memory_service.update_memory(original_id, content="v2")
        async with session_factory() as session:
            result = await session.execute(
                select(MemoryModel).where(MemoryModel.id == original_id)
            )
            original = result.scalar_one_or_none()
            assert original.status == "superseded"
        with pytest.raises(ValueError):
            await memory_service.update_memory(original_id, content="v3")

    async def test_candidate_transition_pending_to_approved_valid(self, memory_service_with_mocked_session, test_user):
        memory_service = memory_service_with_mocked_session
        candidate_id = await memory_service.create_candidate(
            user_id=test_user,
            proposed_content="Valid candidate",
            proposed_type="concern",
            proposed_tier="core",
        )
        result = await memory_service.approve_candidate(candidate_id)
        assert result is not None

    async def test_candidate_transition_rejected_to_approved_invalid(self, memory_service_with_mocked_session, test_user):
        memory_service = memory_service_with_mocked_session
        candidate_id = await memory_service.create_candidate(
            user_id=test_user,
            proposed_content="Rejected candidate",
            proposed_type="concern",
            proposed_tier="core",
        )
        await memory_service.reject_candidate(candidate_id)
        result = await memory_service.approve_candidate(candidate_id)
        assert result is None


class TestDependencyDirection:
    """Dependency Direction Test (1 test)."""

    def test_memory_service_no_engine_imports(self):
        import inspect
        from services import memory_service
        source = inspect.getsource(type(memory_service))
        lines = source.split('\n')
        for line in lines:
            if "from engine" in line or "import engine" in line:
                if "engine.memory.agent import MemoryManagerAgent" in line:
                    continue
                raise AssertionError(f"Forbidden engine import found: {line}")