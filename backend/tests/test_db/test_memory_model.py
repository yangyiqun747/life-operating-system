import uuid

import pytest
from sqlalchemy import select

from db.models.memory import Memory

from db.models.user import User


@pytest.mark.asyncio
async def test_create_memory(db_session):
    user_id = str(uuid.uuid4())
    user = User(id=user_id)
    db_session.add(user)
    await db_session.commit()

    memory_id = str(uuid.uuid4())
    memory = Memory(
        id=memory_id,
        user_id=user_id,
        memory_type="identity",
        memory_tier="core",
        content="用户提到了关于工作压力的经历",
        importance=0.8,
        confidence=0.9,
    )
    db_session.add(memory)
    await db_session.commit()

    result = await db_session.execute(select(Memory).where(Memory.id == memory_id))
    found_memory = result.scalar_one()
    assert found_memory.id == memory_id
    assert found_memory.user_id == user_id
    assert found_memory.memory_type == "identity"
    assert found_memory.memory_tier == "core"
    assert found_memory.retrieval_count == 0
    assert found_memory.status == "active"


@pytest.mark.asyncio
async def test_memory_type_enum(db_session):
    user_id = str(uuid.uuid4())
    user = User(id=user_id)
    db_session.add(user)
    await db_session.commit()

    memory_types = ["identity", "value", "pattern", "goal", "growth"]
    memories = []
    for mem_type in memory_types:
        memory = Memory(
            id=str(uuid.uuid4()),
            user_id=user_id,
            memory_type=mem_type,
            memory_tier="core",
            content=f"Content for {mem_type}",
            importance=0.5,
            confidence=0.7,
        )
        memories.append(memory)
    db_session.add_all(memories)
    await db_session.commit()

    result = await db_session.execute(select(Memory).where(Memory.user_id == user_id))
    found_memories = result.scalars().all()
    assert len(found_memories) == 5


@pytest.mark.asyncio
async def test_retrieval_count_increment(db_session):
    user_id = str(uuid.uuid4())
    user = User(id=user_id)
    db_session.add(user)
    await db_session.commit()

    memory_id = str(uuid.uuid4())
    memory = Memory(
        id=memory_id,
        user_id=user_id,
        memory_type="identity",
        memory_tier="core",
        content="Test content",
        importance=0.6,
        confidence=0.8,
    )
    db_session.add(memory)
    await db_session.commit()

    memory.retrieval_count = 1
    await db_session.commit()

    result = await db_session.execute(select(Memory).where(Memory.id == memory_id))
    found_memory = result.scalar_one()
    assert found_memory.retrieval_count == 1


@pytest.mark.asyncio
async def test_status_transition(db_session):
    user_id = str(uuid.uuid4())
    user = User(id=user_id)
    db_session.add(user)
    await db_session.commit()

    memory_id = str(uuid.uuid4())
    memory = Memory(
        id=memory_id,
        user_id=user_id,
        memory_type="identity",
        memory_tier="core",
        content="Test content",
        importance=0.7,
        confidence=0.85,
    )
    db_session.add(memory)
    await db_session.commit()

    memory.status = "archived"
    await db_session.commit()

    result = await db_session.execute(select(Memory).where(Memory.id == memory_id))
    found_memory = result.scalar_one()
    assert found_memory.status == "archived"


@pytest.mark.asyncio
async def test_fk_constraint_user(db_session):
    memory = Memory(
        id=str(uuid.uuid4()),
        user_id="nonexistent-user-id",
        memory_type="identity",
        memory_tier="core",
        content="Test content",
        importance=0.5,
        confidence=0.5,
    )
    db_session.add(memory)
    with pytest.raises(Exception):
        await db_session.commit()


@pytest.mark.asyncio
async def test_memory_tier_default(db_session):
    user_id = str(uuid.uuid4())
    user = User(id=user_id)
    db_session.add(user)
    await db_session.commit()

    memory = Memory(
        id=str(uuid.uuid4()),
        user_id=user_id,
        memory_type="identity",
        content="Test content",
        importance=0.5,
        confidence=0.5,
    )
    db_session.add(memory)
    await db_session.commit()

    result = await db_session.execute(select(Memory).where(Memory.id == memory.id))
    found_memory = result.scalar_one()
    assert found_memory.memory_tier == "core"


@pytest.mark.asyncio
async def test_temporary_memory_with_expiry(db_session):
    user_id = str(uuid.uuid4())
    user = User(id=user_id)
    db_session.add(user)
    await db_session.commit()

    memory = Memory(
        id=str(uuid.uuid4()),
        user_id=user_id,
        memory_type="situation",
        memory_tier="temporary",
        content="User is in a meeting",
        importance=0.3,
        confidence=0.9,
    )
    db_session.add(memory)
    await db_session.commit()

    result = await db_session.execute(select(Memory).where(Memory.id == memory.id))
    found_memory = result.scalar_one()
    assert found_memory.memory_tier == "temporary"
    assert found_memory.status == "active"


@pytest.mark.asyncio
async def test_memory_with_source_tracking(db_session):
    user_id = str(uuid.uuid4())
    user = User(id=user_id)
    db_session.add(user)
    await db_session.commit()

    memory = Memory(
        id=str(uuid.uuid4()),
        user_id=user_id,
        memory_type="event",
        memory_tier="core",
        content="User completed a project",
        source_text="Original conversation text",
        source_session_ids=["session-1", "session-2"],
        source_message_ids=["msg-1", "msg-2"],
        source_tier="conversation",
        importance=0.8,
        confidence=0.9,
    )
    db_session.add(memory)
    await db_session.commit()

    result = await db_session.execute(select(Memory).where(Memory.id == memory.id))
    found_memory = result.scalar_one()
    assert found_memory.source_session_ids == ["session-1", "session-2"]
    assert found_memory.source_tier == "conversation"


@pytest.mark.asyncio
async def test_memory_quality_scores(db_session):
    user_id = str(uuid.uuid4())
    user = User(id=user_id)
    db_session.add(user)
    await db_session.commit()

    memory = Memory(
        id=str(uuid.uuid4()),
        user_id=user_id,
        memory_type="value",
        memory_tier="core",
        content="User values work-life balance",
        importance=0.95,
        confidence=0.88,
    )
    db_session.add(memory)
    await db_session.commit()

    result = await db_session.execute(select(Memory).where(Memory.id == memory.id))
    found_memory = result.scalar_one()
    assert found_memory.importance == 0.95
    assert found_memory.confidence == 0.88


@pytest.mark.asyncio
async def test_memory_user_approval(db_session):
    user_id = str(uuid.uuid4())
    user = User(id=user_id)
    db_session.add(user)
    await db_session.commit()

    memory = Memory(
        id=str(uuid.uuid4()),
        user_id=user_id,
        memory_type="identity",
        memory_tier="core",
        content="Test content",
        importance=0.5,
        confidence=0.5,
    )
    db_session.add(memory)
    await db_session.commit()

    assert memory.user_approved is False
    assert memory.user_edited is False

    memory.user_approved = True
    memory.user_edited = True
    await db_session.commit()

    result = await db_session.execute(select(Memory).where(Memory.id == memory.id))
    found_memory = result.scalar_one()
    assert found_memory.user_approved is True
    assert found_memory.user_edited is True