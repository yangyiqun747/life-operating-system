"""Shared fixtures for API tests (Sprint 5.2 PR-5).

Sets up an in-memory SQLite database and patches the session factories
used by memory_service and session_service so the FastAPI endpoints
hit an isolated test DB instead of the dev database.

Uses httpx.AsyncClient with ASGITransport so requests run in the same
event loop as the test — this lets the patched async_session_factory
be picked up correctly by the endpoint handlers.
"""

import uuid
from unittest.mock import patch

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from db.base import Base
import db.models  # noqa: F401 — ensures all models are registered


@pytest_asyncio.fixture
async def api_engine():
    """In-memory SQLite engine for API tests."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest_asyncio.fixture
async def api_session_factory(api_engine):
    """Async session factory bound to the in-memory engine."""
    return async_sessionmaker(
        api_engine, class_=AsyncSession, expire_on_commit=False
    )


@pytest_asyncio.fixture
async def api_client(api_session_factory):
    """httpx AsyncClient wired to the FastAPI app, with DB patched.

    Patches both services.memory_service.async_session_factory and
    services.session_service.async_session_factory (where applicable)
    so all DB access goes to the in-memory test DB.
    """
    import httpx
    from main import app

    with (
        patch("services.memory_service.async_session_factory", api_session_factory),
        patch("db.session.async_session_factory", api_session_factory),
    ):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            yield client


@pytest_asyncio.fixture
async def api_user(api_session_factory):
    """Create a test user and return its ID."""
    from db.models.user import User

    user_id = str(uuid.uuid4())
    async with api_session_factory() as session:
        await session.execute(text("PRAGMA foreign_keys=ON"))
        session.add(User(id=user_id))
        await session.commit()
    return user_id


# Ensure __init__.py exists for the test_api package.
