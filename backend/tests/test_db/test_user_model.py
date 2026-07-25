import uuid

import pytest
from sqlalchemy import select

from db.models.user import User


@pytest.mark.asyncio
async def test_create_anonymous_user(db_session):
    user_id = str(uuid.uuid4())
    user = User(id=user_id)
    db_session.add(user)
    await db_session.commit()

    result = await db_session.execute(select(User).where(User.id == user_id))
    found_user = result.scalar_one()
    assert found_user.id == user_id
    assert found_user.is_anonymous is True


@pytest.mark.asyncio
async def test_get_user(db_session):
    user_id = str(uuid.uuid4())
    user = User(id=user_id, is_anonymous=False)
    db_session.add(user)
    await db_session.commit()

    result = await db_session.execute(select(User).where(User.id == user_id))
    found_user = result.scalar_one()
    assert found_user.id == user_id
    assert found_user.is_anonymous is False


@pytest.mark.asyncio
async def test_deactivate_user(db_session):
    user_id = str(uuid.uuid4())
    user = User(id=user_id)
    db_session.add(user)
    await db_session.commit()

    user.is_anonymous = False
    await db_session.commit()

    result = await db_session.execute(select(User).where(User.id == user_id))
    found_user = result.scalar_one()
    assert found_user.is_anonymous is False


@pytest.mark.asyncio
async def test_user_id_is_uuid(db_session):
    user_id = str(uuid.uuid4())
    user = User(id=user_id)
    db_session.add(user)
    await db_session.commit()

    result = await db_session.execute(select(User).where(User.id == user_id))
    found_user = result.scalar_one()
    assert isinstance(found_user.id, str)
    assert len(found_user.id) == 36


@pytest.mark.asyncio
async def test_get_nonexistent_user(db_session):
    result = await db_session.execute(select(User).where(User.id == "nonexistent"))
    found_user = result.scalar()
    assert found_user is None