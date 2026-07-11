"""
Session data models.

Sessions represent a single conversation thread.
In Sprint 1, sessions are stored in-memory.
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
