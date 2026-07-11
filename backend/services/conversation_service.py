"""
Conversation service.

Responsible for:
  - Validating that a session exists (delegates to SessionService).
  - Owning per-session conversation history (in-memory during Sprint 2).
  - Delegating response generation to the Hope Engine.

Sprint 2 change:
  Previously this file also contained the mock response logic
  (KEYWORD_RESPONSES / FALLBACK_RESPONSES / _select_mock_response).
  That logic has been migrated verbatim into engine.provider.mock.MockProvider
  so the same user-facing responses are produced. This service now
  delegates to `hope_engine.generate(message, history)`.

Boundary contract (must hold across sprints):
  ConversationService OWNS:    sessions, history storage, API response shape.
  Hope Engine OWNS:            persona, prompt construction, LLM call, validation.
  The two communicate only via (message, history) -> response text.
"""

from models.conversation import MessageResponse
from services.session_service import session_service

# Sprint 2: import the process-wide Hope Engine singleton.
# Tests that need a fake engine can monkeypatch `hope_engine` on this
# module before exercising ConversationService.
from engine import hope_engine


class ConversationService:
    """Processes user messages and returns Hope's responses."""

    def __init__(self):
        # In-memory conversation store: {session_id: [messages]}
        # Each message: {"role": "user"|"assistant", "content": str}
        # Sprint 3+ will replace this with a database-backed store.
        self._conversations: dict[str, list[dict]] = {}

    async def process_message(self, session_id: str, message: str) -> MessageResponse:
        """Process a user message and return Hope's response.

        Flow:
          1. Validate the session exists.
          2. Snapshot prior history (without the current message).
          3. Append the user message to history (history is owned here).
          4. Ask Hope Engine for a response, passing prior history.
          5. Append Hope's response to history.
          6. Return the API response model.
        """
        # 1. Validate session
        if not session_service.session_exists(session_id):
            raise ValueError(f"Session not found: {session_id}")

        # 2. Snapshot prior history — Hope Engine must NOT receive the
        # current message inside `history`; it receives it separately.
        prior_history = list(self._conversations.get(session_id, []))

        # 3. Store the user message (ConversationService owns history).
        self._conversations.setdefault(session_id, []).append(
            {"role": "user", "content": message}
        )

        # 4. Generate via Hope Engine.
        #    Receives: message + prior history.
        #    Returns:  response text.
        reply = await hope_engine.generate(message, prior_history)

        # 5. Store Hope's response.
        self._conversations[session_id].append(
            {"role": "assistant", "content": reply}
        )

        # 6. Return API response.
        return MessageResponse(reply=reply, session_id=session_id)

    def get_history(self, session_id: str) -> list[dict]:
        """Return conversation history for a session."""
        return self._conversations.get(session_id, [])


# Singleton instance
conversation_service = ConversationService()
