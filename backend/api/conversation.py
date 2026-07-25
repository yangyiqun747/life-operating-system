"""
Conversation API endpoints.

Handles session creation, message processing, session resume,
and session close (Memory extraction trigger — Sprint 5.1).
The API layer is thin — all logic lives in services.
"""

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from models.session import SessionResponse, ResumeResponse
from models.conversation import MessageRequest, MessageResponse
from services.session_service import session_service
from services.conversation_service import conversation_service
from engine.provider.mock import MockProvider

router = APIRouter(prefix="/conversation", tags=["conversation"])


class CreateSessionRequest(BaseModel):
    """Request body for session creation with optional anonymous user."""
    anonymous_user_id: str | None = None


@router.post("/session", response_model=SessionResponse)
async def create_session(request: CreateSessionRequest | None = None):
    """
    Create a new conversation session.

    Optionally associates the session with an anonymous_user_id
    so it can be resumed later via GET /conversation/resume.

    No authentication required. Returns a session_id that the client
    uses for all subsequent messages in this conversation.
    """
    anonymous_user_id = request.anonymous_user_id if request else None
    return await session_service.create_session(
        anonymous_user_id=anonymous_user_id
    )


@router.get("/resume", response_model=ResumeResponse)
async def resume_session(
    anonymous_user_id: str = Query(
        ..., description="Anonymous user identifier for session resume"
    ),
):
    """
    Resume the most recent session for an anonymous user.

    Returns the latest session associated with the given anonymous_user_id.
    If no session exists, returns session_id=null.

    The frontend should:
    - Call this on landing page if anonymous_user_id exists in localStorage.
    - If session_id is returned, redirect to /chat?session_id=xxx.
    - If session_id is null, show "开始新的旅程" button.
    """
    return await session_service.resume_session(anonymous_user_id)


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
            user_id=request.anonymous_user_id,
        )
        return response
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/session/{session_id}/close")
async def close_session(
    session_id: str,
    user_id: str = Query("anonymous", description="User ID for memory extraction"),
):
    """
    Close a session and trigger Memory extraction (Sprint 5.1).

    This endpoint triggers:
      1. Session Summary generation
      2. L2 Temporary Memory extraction
      3. L3 Core Memory candidate extraction

    Uses MockProvider by default (real provider in production via settings).
    """
    if not await session_service.session_exists(session_id):
        raise HTTPException(status_code=404, detail="Session not found")

    # Use MockProvider for consistent extraction in test environments.
    # In production, this would use the configured LLM provider.
    provider = MockProvider()

    try:
        result = await conversation_service.close_session(
            session_id=session_id,
            user_id=user_id,
            provider=provider,
        )
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{session_id}/history")
async def get_history(session_id: str):
    """
    Get the conversation history for a session.

    Returns all messages exchanged in this session so far.
    """
    if not await session_service.session_exists(session_id):
        raise HTTPException(status_code=404, detail="Session not found")
    history = await conversation_service.get_history(session_id)
    return {"session_id": session_id, "messages": history}
