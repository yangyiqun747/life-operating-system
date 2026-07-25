"""
Conversation data models.

Defines the shape of messages and conversation requests/responses.
"""

from typing import Any, Dict, Optional

from pydantic import BaseModel


class MessageRequest(BaseModel):
    """A message sent by the user."""
    session_id: str
    message: str
    anonymous_user_id: str | None = None


class MessageResponse(BaseModel):
    """Hope's response to the user."""
    reply: str
    session_id: str
    memory_context: Optional[Dict[str, Any]] = None
