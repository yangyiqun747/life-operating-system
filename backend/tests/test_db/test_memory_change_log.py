import uuid

import pytest
from sqlalchemy import select

from db.models.memory import Memory
from db.models.memory_change_log import MemoryChangeLog
from db.models.user import User


@pytest.mark.asyncio
async def test_create_change_log(db_session):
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
        importance=0.5,
        confidence=0.5,
    )
    db_session.add(memory)
    await db_session.commit()

    change_log_id = str(uuid.uuid4())
    change_log = MemoryChangeLog(
        id=change_log_id,
        memory_id=memory_id,
        user_id=user_id,
        change_type="created",
        old_value=None,
        new_value={"content": "Test content", "status": "active"},
        changed_by="system",
    )
    db_session.add(change_log)
    await db_session.commit()

    result = await db_session.execute(select(MemoryChangeLog).where(MemoryChangeLog.id == change_log_id))
    found_log = result.scalar_one()
    assert found_log.id == change_log_id
    assert found_log.memory_id == memory_id
    assert found_log.change_type == "created"
    assert found_log.changed_by == "system"


@pytest.mark.asyncio
async def test_change_log_status_change(db_session):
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
        importance=0.5,
        confidence=0.5,
    )
    db_session.add(memory)
    await db_session.commit()

    change_log = MemoryChangeLog(
        id=str(uuid.uuid4()),
        memory_id=memory_id,
        user_id=user_id,
        change_type="status_changed",
        old_value={"status": "active"},
        new_value={"status": "archived"},
        changed_by="user",
    )
    db_session.add(change_log)
    await db_session.commit()

    result = await db_session.execute(select(MemoryChangeLog).where(MemoryChangeLog.memory_id == memory_id))
    found_logs = result.scalars().all()
    assert len(found_logs) == 1
    assert found_logs[0].change_type == "status_changed"


@pytest.mark.asyncio
async def test_change_log_updated(db_session):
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
        content="Old content",
        importance=0.5,
        confidence=0.5,
    )
    db_session.add(memory)
    await db_session.commit()

    change_log = MemoryChangeLog(
        id=str(uuid.uuid4()),
        memory_id=memory_id,
        user_id=user_id,
        change_type="updated",
        old_value={"content": "Old content"},
        new_value={"content": "Updated content"},
        changed_by="user",
    )
    db_session.add(change_log)
    await db_session.commit()

    result = await db_session.execute(select(MemoryChangeLog).where(MemoryChangeLog.id == change_log.id))
    found_log = result.scalar_one()
    assert found_log.old_value == {"content": "Old content"}
    assert found_log.new_value == {"content": "Updated content"}


@pytest.mark.asyncio
async def test_change_log_multiple_entries(db_session):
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
        importance=0.5,
        confidence=0.5,
    )
    db_session.add(memory)
    await db_session.commit()

    logs = [
        MemoryChangeLog(
            id=str(uuid.uuid4()),
            memory_id=memory_id,
            user_id=user_id,
            change_type="created",
            old_value=None,
            new_value={"status": "active"},
        ),
        MemoryChangeLog(
            id=str(uuid.uuid4()),
            memory_id=memory_id,
            user_id=user_id,
            change_type="importance_changed",
            old_value={"importance": 0.5},
            new_value={"importance": 0.8},
        ),
        MemoryChangeLog(
            id=str(uuid.uuid4()),
            memory_id=memory_id,
            user_id=user_id,
            change_type="user_edited",
            old_value={"content": "Test content"},
            new_value={"content": "Edited content"},
            changed_by="user",
        ),
    ]
    db_session.add_all(logs)
    await db_session.commit()

    result = await db_session.execute(select(MemoryChangeLog).where(MemoryChangeLog.memory_id == memory_id))
    found_logs = result.scalars().all()
    assert len(found_logs) == 3