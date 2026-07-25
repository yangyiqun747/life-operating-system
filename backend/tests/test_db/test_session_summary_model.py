import uuid

import pytest
from sqlalchemy import select

from db.models.session import Session
from db.models.session_summary import SessionSummary
from db.models.user import User


@pytest.mark.asyncio
async def test_create_session_summary(db_session):
    user_id = str(uuid.uuid4())
    user = User(id=user_id)
    db_session.add(user)
    await db_session.commit()

    session_id = str(uuid.uuid4())
    session = Session(id=session_id, user_id=user_id)
    db_session.add(session)
    await db_session.commit()

    summary_id = str(uuid.uuid4())
    summary = SessionSummary(
        id=summary_id,
        session_id=session_id,
        user_id=user_id,
        summary_text="用户讨论了工作压力和职业发展",
        key_topics=["工作压力", "职业发展"],
        emotional_arc="从焦虑到平静",
        decisions_mentioned=["决定参加培训"],
        unresolved_questions=["如何平衡工作与生活"],
        continuity_hooks=["下次讨论职业规划"],
    )
    db_session.add(summary)
    await db_session.commit()

    result = await db_session.execute(select(SessionSummary).where(SessionSummary.id == summary_id))
    found_summary = result.scalar_one()
    assert found_summary.id == summary_id
    assert found_summary.summary_text == "用户讨论了工作压力和职业发展"
    assert found_summary.key_topics == ["工作压力", "职业发展"]


@pytest.mark.asyncio
async def test_session_summary_with_json_fields(db_session):
    user_id = str(uuid.uuid4())
    user = User(id=user_id)
    db_session.add(user)
    await db_session.commit()

    session_id = str(uuid.uuid4())
    session = Session(id=session_id, user_id=user_id)
    db_session.add(session)
    await db_session.commit()

    summary = SessionSummary(
        id=str(uuid.uuid4()),
        session_id=session_id,
        user_id=user_id,
        summary_text="Meeting summary",
        key_topics=["topic1", "topic2", "topic3"],
        decisions_mentioned=["decision1"],
        unresolved_questions=["question1", "question2"],
        continuity_hooks=["hook1"],
    )
    db_session.add(summary)
    await db_session.commit()

    result = await db_session.execute(select(SessionSummary).where(SessionSummary.id == summary.id))
    found_summary = result.scalar_one()
    assert isinstance(found_summary.key_topics, list)
    assert len(found_summary.key_topics) == 3
    assert isinstance(found_summary.decisions_mentioned, list)
    assert isinstance(found_summary.unresolved_questions, list)
    assert isinstance(found_summary.continuity_hooks, list)


@pytest.mark.asyncio
async def test_session_summary_minimal(db_session):
    user_id = str(uuid.uuid4())
    user = User(id=user_id)
    db_session.add(user)
    await db_session.commit()

    session_id = str(uuid.uuid4())
    session = Session(id=session_id, user_id=user_id)
    db_session.add(session)
    await db_session.commit()

    summary = SessionSummary(
        id=str(uuid.uuid4()),
        session_id=session_id,
        user_id=user_id,
        summary_text="Simple summary",
    )
    db_session.add(summary)
    await db_session.commit()

    result = await db_session.execute(select(SessionSummary).where(SessionSummary.id == summary.id))
    found_summary = result.scalar_one()
    assert found_summary.key_topics == []
    assert found_summary.decisions_mentioned == []
    assert found_summary.unresolved_questions == []
    assert found_summary.continuity_hooks == []


@pytest.mark.asyncio
async def test_session_summary_used_in_session(db_session):
    user_id = str(uuid.uuid4())
    user = User(id=user_id)
    db_session.add(user)
    await db_session.commit()

    session_id = str(uuid.uuid4())
    session = Session(id=session_id, user_id=user_id)
    db_session.add(session)
    await db_session.commit()

    summary = SessionSummary(
        id=str(uuid.uuid4()),
        session_id=session_id,
        user_id=user_id,
        summary_text="Previous session summary",
    )
    db_session.add(summary)
    await db_session.commit()

    summary.used_in_session_id = "session-2"
    await db_session.commit()

    result = await db_session.execute(select(SessionSummary).where(SessionSummary.id == summary.id))
    found_summary = result.scalar_one()
    assert found_summary.used_in_session_id == "session-2"