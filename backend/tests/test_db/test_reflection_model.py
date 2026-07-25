import uuid

import pytest
from sqlalchemy import select

from db.models.reflection import Reflection
from db.models.user import User


@pytest.mark.asyncio
async def test_create_reflection(db_session):
    user_id = str(uuid.uuid4())
    user = User(id=user_id)
    db_session.add(user)
    await db_session.commit()

    reflection_id = str(uuid.uuid4())
    session_id = str(uuid.uuid4())
    reflection = Reflection(
        id=reflection_id,
        user_id=user_id,
        session_id=session_id,
        content_json='{"themes": [], "patterns": [], "items": []}',
        generated_at="2026-07-18T10:00:00Z"
    )
    db_session.add(reflection)
    await db_session.commit()

    result = await db_session.execute(select(Reflection).where(Reflection.id == reflection_id))
    found_reflection = result.scalar_one()
    assert found_reflection.id == reflection_id
    assert found_reflection.user_id == user_id
    assert found_reflection.session_id == session_id


@pytest.mark.asyncio
async def test_query_by_user_id(db_session):
    user_id_1 = str(uuid.uuid4())
    user_id_2 = str(uuid.uuid4())
    user1 = User(id=user_id_1)
    user2 = User(id=user_id_2)
    db_session.add_all([user1, user2])
    await db_session.commit()

    reflection1 = Reflection(
        id=str(uuid.uuid4()),
        user_id=user_id_1,
        session_id=str(uuid.uuid4()),
        content_json='{"items": []}',
        generated_at="2026-07-18T10:00:00Z"
    )
    reflection2 = Reflection(
        id=str(uuid.uuid4()),
        user_id=user_id_1,
        session_id=str(uuid.uuid4()),
        content_json='{"items": []}',
        generated_at="2026-07-18T10:01:00Z"
    )
    reflection3 = Reflection(
        id=str(uuid.uuid4()),
        user_id=user_id_2,
        session_id=str(uuid.uuid4()),
        content_json='{"items": []}',
        generated_at="2026-07-18T10:02:00Z"
    )
    db_session.add_all([reflection1, reflection2, reflection3])
    await db_session.commit()

    result = await db_session.execute(select(Reflection).where(Reflection.user_id == user_id_1))
    reflections = result.scalars().all()
    assert len(reflections) == 2


@pytest.mark.asyncio
async def test_query_by_session_id(db_session):
    user_id = str(uuid.uuid4())
    user = User(id=user_id)
    db_session.add(user)
    await db_session.commit()

    session_id = str(uuid.uuid4())
    reflection1 = Reflection(
        id=str(uuid.uuid4()),
        user_id=user_id,
        session_id=session_id,
        content_json='{"items": []}',
        generated_at="2026-07-18T10:00:00Z"
    )
    reflection2 = Reflection(
        id=str(uuid.uuid4()),
        user_id=user_id,
        session_id=str(uuid.uuid4()),
        content_json='{"items": []}',
        generated_at="2026-07-18T10:01:00Z"
    )
    db_session.add_all([reflection1, reflection2])
    await db_session.commit()

    result = await db_session.execute(select(Reflection).where(Reflection.session_id == session_id))
    reflections = result.scalars().all()
    assert len(reflections) == 1


@pytest.mark.asyncio
async def test_fk_constraint_user(db_session):
    reflection = Reflection(
        id=str(uuid.uuid4()),
        user_id="nonexistent-user-id",
        session_id=str(uuid.uuid4()),
        content_json='{"items": []}',
        generated_at="2026-07-18T10:00:00Z"
    )
    db_session.add(reflection)
    with pytest.raises(Exception):
        await db_session.commit()