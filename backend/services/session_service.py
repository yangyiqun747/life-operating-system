"""
Session service.

Manages conversation sessions. Backed by SQLite database.
Supports anonymous user identity for session resume.
"""

import uuid
from datetime import datetime, timezone
from sqlalchemy import select, func

from models.session import SessionResponse, ResumeResponse
from db.models.session import Session as DBSession
from db.models.message import Message as DBMessage
from db.session import async_session_factory


class SessionService:
    """
    Manages conversation sessions.

    Backed by SQLite database via SQLAlchemy async sessions.
    Supports associating sessions with anonymous_user_id for resume.
    """

    async def create_session(
        self, anonymous_user_id: str | None = None
    ) -> SessionResponse:
        """Create a new conversation session.

        Args:
            anonymous_user_id: Optional anonymous user identifier.
                If provided, the session is associated with this user
                and can be resumed later.
        """
        session_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc)

        async with async_session_factory() as session:
            db_session = DBSession(
                id=session_id,
                user_id=anonymous_user_id,
                created_at=now.isoformat(),
                updated_at=now.isoformat(),
            )
            session.add(db_session)
            await session.commit()

        return SessionResponse(session_id=session_id, created_at=now)

    async def session_exists(self, session_id: str) -> bool:
        """Check if a session exists."""
        async with async_session_factory() as session:
            result = await session.execute(
                select(DBSession).where(DBSession.id == session_id)
            )
            return result.scalar_one_or_none() is not None

    async def resume_session(
        self, anonymous_user_id: str
    ) -> ResumeResponse:
        """Find the most recent session for an anonymous user.

        Returns the latest session (by updated_at) associated with
        the given anonymous_user_id. If the session has messages,
        has_history is True.

        Args:
            anonymous_user_id: The anonymous user identifier.

        Returns:
            ResumeResponse with session_id, last_activity, has_history.
            If no session exists, session_id is None.
        """
        async with async_session_factory() as session:
            # Find the most recent session for this user
            result = await session.execute(
                select(DBSession)
                .where(DBSession.user_id == anonymous_user_id)
                .order_by(DBSession.updated_at.desc())
                .limit(1)
            )
            db_session = result.scalar_one_or_none()

            if db_session is None:
                return ResumeResponse(
                    session_id=None,
                    last_activity=None,
                    has_history=False,
                )

            # Check if the session has any messages
            msg_result = await session.execute(
                select(func.count())
                .select_from(DBMessage)
                .where(DBMessage.session_id == db_session.id)
            )
            msg_count = msg_result.scalar_one()

            # Get last activity from the most recent message
            last_msg_result = await session.execute(
                select(DBMessage.created_at)
                .where(DBMessage.session_id == db_session.id)
                .order_by(DBMessage.sequence.desc())
                .limit(1)
            )
            last_msg_time = last_msg_result.scalar_one_or_none()

            # Use last message time if available, otherwise session updated_at
            last_activity_str = last_msg_time or db_session.updated_at
            try:
                last_activity = datetime.fromisoformat(last_activity_str)
            except (ValueError, TypeError):
                last_activity = None

            return ResumeResponse(
                session_id=db_session.id,
                last_activity=last_activity,
                has_history=msg_count > 0,
            )


session_service = SessionService()
