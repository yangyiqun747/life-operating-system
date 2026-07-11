"""
Conversation API endpoints.

Handles session creation and message processing.
The API layer is thin — all logic lives in services.
"""

from fastapi import APIRouter, HTTPException
from models.session import SessionResponse
from models.conversation import MessageRequest, MessageResponse
from services.session_service import session_service
from services.conversation_service import conversation_service

router = APIRouter(prefix="/conversation", tags=["conversation"])


@router.post("/session", response_model=SessionResponse)
async def create_session():
    """
    Create a new anonymous conversation session.

    No authentication required. Returns a session_id that the client
    uses for all subsequent messages in this conversation.
    """
    return session_service.create_session()


@router.post("/message", response_model=MessageResponse)
async def send_message(request: MessageRequest):
    """
    Send a message to Hope and receive a response.

    In Sprint 1: returns a mock Hope-style response.
    In Sprint 2+: delegates to Hope Engine → LLM.

    The session must exist (created via POST /conversation/session).
    """
    try:
        response = await conversation_service.process_message(
            session_id=request.session_id,
            message=request.message,
        )
        return response
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/{session_id}/history")
async def get_history(session_id: str):
    """
    Get the conversation history for a session.

    Returns all messages exchanged in this session so far.
    """
    if not session_service.session_exists(session_id):
        raise HTTPException(status_code=404, detail="Session not found")
    history = conversation_service.get_history(session_id)
    return {"session_id": session_id, "messages": history}
