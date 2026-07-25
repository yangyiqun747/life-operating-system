import pytest
import uuid
from unittest.mock import patch
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from db.base import Base
import db.models
from db.models.user import User
from db.models.session import Session


@pytest.fixture(scope="session")
def in_memory_engine():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    yield engine
    engine.sync_engine.dispose()


@pytest.fixture(scope="session")
async def create_tables(in_memory_engine):
    async with in_memory_engine.begin() as conn:
        await conn.execute(text("PRAGMA foreign_keys=ON"))
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with in_memory_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest.fixture
async def session_factory(in_memory_engine, create_tables):
    yield async_sessionmaker(in_memory_engine, class_=AsyncSession, expire_on_commit=False)


@pytest.fixture
async def db_session(session_factory):
    async with session_factory() as session:
        await session.execute(text("PRAGMA foreign_keys=ON"))
        yield session


@pytest.fixture
async def memory_service_with_mocked_session(session_factory):
    with patch('services.memory_service.async_session_factory', session_factory):
        from services.memory_service import memory_service
        yield memory_service


@pytest.fixture
async def test_user(session_factory):
    user_id = str(uuid.uuid4())
    async with session_factory() as session:
        await session.execute(text("PRAGMA foreign_keys=ON"))
        user = User(id=user_id)
        session.add(user)
        await session.commit()
    return user_id


@pytest.fixture
async def test_session(session_factory, test_user):
    session_id = str(uuid.uuid4())
    async with session_factory() as session:
        await session.execute(text("PRAGMA foreign_keys=ON"))
        session_obj = Session(id=session_id, user_id=test_user)
        session.add(session_obj)
        await session.commit()
    return session_id