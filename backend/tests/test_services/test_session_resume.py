"""
Tests for Session Resume functionality.

Covers:
- Creating session with anonymous_user_id
- Resuming session by anonymous_user_id
- Multiple sessions per user
- Resume when no session exists
- has_history flag correctness
"""

import pytest
import pytest_asyncio
import uuid
from datetime import datetime, timezone

from services.session_service import session_service
from db.models.session import Session as DBSession
from db.models.message import Message as DBMessage
from db.session import async_session_factory


@pytest.mark.asyncio
async def test_create_session_with_anonymous_user_id():
    """Session created with anonymous_user_id should store it."""
    anon_id = f"anon-test-{uuid.uuid4().hex[:8]}"

    response = await session_service.create_session(anonymous_user_id=anon_id)

    assert response.session_id is not None
    assert response.created_at is not None

    async with async_session_factory() as session:
        from sqlalchemy import select
        result = await session.execute(
            select(DBSession).where(DBSession.id == response.session_id)
        )
        db_session = result.scalar_one()
        assert db_session.user_id == anon_id


@pytest.mark.asyncio
async def test_create_session_without_anonymous_user_id():
    """Session created without anonymous_user_id should have user_id=None."""
    response = await session_service.create_session()

    async with async_session_factory() as session:
        from sqlalchemy import select
        result = await session.execute(
            select(DBSession).where(DBSession.id == response.session_id)
        )
        db_session = result.scalar_one()
        assert db_session.user_id is None


@pytest.mark.asyncio
async def test_resume_returns_none_when_no_session():
    """Resume should return session_id=None when no sessions exist for user."""
    anon_id = f"anon-no-sessions-{uuid.uuid4().hex[:8]}"

    response = await session_service.resume_session(anon_id)

    assert response.session_id is None
    assert response.last_activity is None
    assert response.has_history is False


@pytest.mark.asyncio
async def test_resume_returns_latest_session():
    """Resume should return the most recent session for a user."""
    anon_id = f"anon-resume-{uuid.uuid4().hex[:8]}"

    session1 = await session_service.create_session(anonymous_user_id=anon_id)

    import asyncio
    await asyncio.sleep(0.01)

    session2 = await session_service.create_session(anonymous_user_id=anon_id)

    response = await session_service.resume_session(anon_id)

    assert response.session_id == session2.session_id
    assert response.has_history is False


@pytest.mark.asyncio
async def test_resume_has_history_true_with_messages():
    """Resume should return has_history=True when session has messages."""
    anon_id = f"anon-messages-{uuid.uuid4().hex[:8]}"

    session = await session_service.create_session(anonymous_user_id=anon_id)

    async with async_session_factory() as db_session:
        msg = DBMessage(
            id=str(uuid.uuid4()),
            session_id=session.session_id,
            role="user",
            content="Hello",
            sequence=1,
        )
        db_session.add(msg)
        await db_session.commit()

    response = await session_service.resume_session(anon_id)

    assert response.session_id == session.session_id
    assert response.has_history is True


@pytest.mark.asyncio
async def test_resume_multiple_users_isolated():
    """Each anonymous user should only resume their own sessions."""
    anon_a = f"anon-user-a-{uuid.uuid4().hex[:8]}"
    anon_b = f"anon-user-b-{uuid.uuid4().hex[:8]}"

    session_a = await session_service.create_session(anonymous_user_id=anon_a)
    session_b = await session_service.create_session(anonymous_user_id=anon_b)

    response_a = await session_service.resume_session(anon_a)
    response_b = await session_service.resume_session(anon_b)

    assert response_a.session_id == session_a.session_id
    assert response_b.session_id == session_b.session_id


@pytest.mark.asyncio
async def test_resume_returns_last_activity():
    """Resume should return last_activity timestamp."""
    anon_id = f"anon-activity-{uuid.uuid4().hex[:8]}"

    session = await session_service.create_session(anonymous_user_id=anon_id)

    async with async_session_factory() as db_session:
        msg = DBMessage(
            id=str(uuid.uuid4()),
            session_id=session.session_id,
            role="user",
            content="Test message",
            sequence=1,
        )
        db_session.add(msg)
        await db_session.commit()

    response = await session_service.resume_session(anon_id)

    assert response.last_activity is not None
    assert response.session_id == session.session_id


@pytest.mark.asyncio
async def test_resume_multiple_sessions_returns_latest():
    """With multiple sessions, resume returns the most recently updated."""
    anon_id = f"anon-multi-{uuid.uuid4().hex[:8]}"

    s1 = await session_service.create_session(anonymous_user_id=anon_id)
    s2 = await session_service.create_session(anonymous_user_id=anon_id)
    s3 = await session_service.create_session(anonymous_user_id=anon_id)

    async with async_session_factory() as db_session:
        from sqlalchemy import update
        now = datetime.now(timezone.utc).isoformat()
        await db_session.execute(
            update(DBSession)
            .where(DBSession.id == s2.session_id)
            .values(updated_at=now)
        )
        await db_session.commit()

    response = await session_service.resume_session(anon_id)
    assert response.session_id == s2.session_id
