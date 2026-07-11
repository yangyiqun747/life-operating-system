"""
Conversation data models.

Defines the shape of messages and conversation requests/responses.
"""

from pydantic import BaseModel


class MessageRequest(BaseModel):
    """A message sent by the user."""
    session_id: str
    message: str


class MessageResponse(BaseModel):
    """Hope's response to the user."""
    reply: str
    session_id: str
