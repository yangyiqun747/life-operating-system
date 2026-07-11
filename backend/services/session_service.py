"""
Session service.

Manages conversation sessions. In Sprint 1, sessions are stored
in-memory (a simple dict). This will be replaced with database
storage in a future sprint.
"""

import uuid
from datetime import datetime, timezone
from models.session import SessionResponse


class SessionService:
    """
    Manages conversation sessions.

    In-memory storage for now. The interface stays the same
    when we migrate to database — only the internals change.
    """

    def __init__(self):
        # In-memory session store: {session_id: created_at}
        self._sessions: dict[str, datetime] = {}

    def create_session(self) -> SessionResponse:
        """Create a new anonymous conversation session."""
        session_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc)
        self._sessions[session_id] = now
        return SessionResponse(session_id=session_id, created_at=now)

    def session_exists(self, session_id: str) -> bool:
        """Check if a session exists."""
        return session_id in self._sessions


# Singleton instance for the application
session_service = SessionService()
