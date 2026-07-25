"""
Session data models.

Sessions represent a single conversation thread.
Backed by SQLite database since Sprint 4.5 P6.
"""

from pydantic import BaseModel
from datetime import datetime


class SessionCreate(BaseModel):
    """Request to create a new session."""
    pass  # No fields needed yet — future: entry_type


class SessionResponse(BaseModel):
    """Session data returned to the client."""
    session_id: str
    created_at: datetime


class ResumeResponse(BaseModel):
    """Response for session resume.

    Returns the most recent session for an anonymous user.
    If no session exists, session_id is null.
    """
    session_id: str | None = None
    last_activity: datetime | None = None
    has_history: bool = False
