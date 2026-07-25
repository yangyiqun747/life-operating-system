import uuid

import pytest
from sqlalchemy import select

from db.models.memory import Memory
from db.models.memory_candidate import MemoryCandidate

from db.models.user import User


@pytest.mark.asyncio
async def test_create_candidate(db_session):
    user_id = str(uuid.uuid4())
    user = User(id=user_id)
    db_session.add(user)
    await db_session.commit()

    candidate_id = str(uuid.uuid4())
    candidate = MemoryCandidate(
        id=candidate_id,
        user_id=user_id,
        proposed_type="identity",
        proposed_content="用户提到了关于工作压力的经历",
        reason="这反映了用户当前的主要关注点",
        session_id=str(uuid.uuid4()),
        source_text="turns [1, 2, 3]",
        confidence=0.75,
        importance=0.8,
    )
    db_session.add(candidate)
    await db_session.commit()

    result = await db_session.execute(select(MemoryCandidate).where(MemoryCandidate.id == candidate_id))
    found_candidate = result.scalar_one()
    assert found_candidate.id == candidate_id
    assert found_candidate.user_id == user_id
    assert found_candidate.status == "pending_review"
    assert found_candidate.confidence == 0.75
    assert found_candidate.importance == 0.8


@pytest.mark.asyncio
async def test_status_transitions(db_session):
    user_id = str(uuid.uuid4())
    user = User(id=user_id)
    db_session.add(user)
    await db_session.commit()

    candidate_id = str(uuid.uuid4())
    candidate = MemoryCandidate(
        id=candidate_id,
        user_id=user_id,
        proposed_type="identity",
        proposed_content="Test content",
        reason="Test reason",
        session_id=str(uuid.uuid4()),
        source_text="turn [1]",
        confidence=0.8,
        importance=0.7,
    )
    db_session.add(candidate)
    await db_session.commit()

    assert candidate.status == "pending_review"

    candidate.status = "approved"
    await db_session.commit()

    result = await db_session.execute(select(MemoryCandidate).where(MemoryCandidate.id == candidate_id))
    found_candidate = result.scalar_one()
    assert found_candidate.status == "approved"


@pytest.mark.asyncio
async def test_approved_memory_link(db_session):
    user_id = str(uuid.uuid4())
    user = User(id=user_id)
    db_session.add(user)
    await db_session.commit()

    candidate_id = str(uuid.uuid4())
    candidate = MemoryCandidate(
        id=candidate_id,
        user_id=user_id,
        proposed_type="identity",
        proposed_content="Test content",
        reason="Test reason",
        session_id=str(uuid.uuid4()),
        source_text="turn [1]",
        confidence=0.9,
        importance=0.85,
    )
    db_session.add(candidate)
    await db_session.commit()

    memory_id = str(uuid.uuid4())
    memory = Memory(
        id=memory_id,
        user_id=user_id,
        memory_type="identity",
        memory_tier="core",
        content="Test content",
        source_text="Test source",
        importance=0.85,
        confidence=0.9,
    )
    db_session.add(memory)
    await db_session.commit()

    candidate.status = "approved"
    candidate.created_memory_id = memory_id
    await db_session.commit()

    result = await db_session.execute(select(MemoryCandidate).where(MemoryCandidate.id == candidate_id))
    found_candidate = result.scalar_one()
    assert found_candidate.created_memory_id == memory_id


@pytest.mark.asyncio
async def test_pending_default_status(db_session):
    user_id = str(uuid.uuid4())
    user = User(id=user_id)
    db_session.add(user)
    await db_session.commit()

    candidate = MemoryCandidate(
        id=str(uuid.uuid4()),
        user_id=user_id,
        proposed_type="value",
        proposed_content="Test content",
        reason="Test reason",
        session_id=str(uuid.uuid4()),
        source_text="turn [1]",
        importance=0.6,
        confidence=0.75,
    )
    db_session.add(candidate)
    await db_session.commit()

    result = await db_session.execute(select(MemoryCandidate).where(MemoryCandidate.id == candidate.id))
    found_candidate = result.scalar_one()
    assert found_candidate.status == "pending_review"


@pytest.mark.asyncio
async def test_candidate_auto_stored(db_session):
    user_id = str(uuid.uuid4())
    user = User(id=user_id)
    db_session.add(user)
    await db_session.commit()

    candidate = MemoryCandidate(
        id=str(uuid.uuid4()),
        user_id=user_id,
        proposed_type="situation",
        proposed_content="User is busy",
        reason="Auto-detected context",
        session_id=str(uuid.uuid4()),
        proposed_tier="temporary",
        importance=0.4,
        confidence=0.9,
    )
    db_session.add(candidate)
    await db_session.commit()

    candidate.status = "auto_stored"
    await db_session.commit()

    result = await db_session.execute(select(MemoryCandidate).where(MemoryCandidate.id == candidate.id))
    found_candidate = result.scalar_one()
    assert found_candidate.status == "auto_stored"
    assert found_candidate.proposed_tier == "temporary"


@pytest.mark.asyncio
async def test_candidate_rejected(db_session):
    user_id = str(uuid.uuid4())
    user = User(id=user_id)
    db_session.add(user)
    await db_session.commit()

    candidate = MemoryCandidate(
        id=str(uuid.uuid4()),
        user_id=user_id,
        proposed_type="identity",
        proposed_content="Low quality content",
        reason="Generated but not useful",
        session_id=str(uuid.uuid4()),
        importance=0.2,
        confidence=0.3,
    )
    db_session.add(candidate)
    await db_session.commit()

    candidate.status = "rejected"
    await db_session.commit()

    result = await db_session.execute(select(MemoryCandidate).where(MemoryCandidate.id == candidate.id))
    found_candidate = result.scalar_one()
    assert found_candidate.status == "rejected"


@pytest.mark.asyncio
async def test_candidate_without_session(db_session):
    user_id = str(uuid.uuid4())
    user = User(id=user_id)
    db_session.add(user)
    await db_session.commit()

    candidate = MemoryCandidate(
        id=str(uuid.uuid4()),
        user_id=user_id,
        proposed_type="value",
        proposed_content="User value",
        reason="Direct user input",
        importance=0.8,
        confidence=0.95,
    )
    db_session.add(candidate)
    await db_session.commit()

    result = await db_session.execute(select(MemoryCandidate).where(MemoryCandidate.id == candidate.id))
    found_candidate = result.scalar_one()
    assert found_candidate.session_id is None
    assert found_candidate.status == "pending_review"