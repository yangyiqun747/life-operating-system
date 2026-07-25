"""
ConversationService memory integration tests (PR-4).

Verifies:
- process_message() extracts L1 context
- process_message() loads previous summary
- HopeEngine.generate() called with proper parameters
- close_session() triggers extraction pipeline
- Graceful degradation on extraction failures
"""

import pytest
import pytest_asyncio
from unittest.mock import AsyncMock, patch

from services.conversation_service import conversation_service
from services.session_service import session_service
from engine.provider.mock import MockProvider


class TestProcessMessageMemoryIntegration:
    """Test process_message() memory integration."""

    @pytest_asyncio.fixture
    async def setup_session(self):
        """Setup test user and session."""
        import uuid
        user_id = str(uuid.uuid4())
        result = await session_service.create_session(anonymous_user_id=user_id)
        yield result.session_id, user_id

    @pytest.mark.asyncio
    async def test_process_message_extracts_l1(self, setup_session):
        """L1 extraction called with messages + provider."""
        session_id, user_id = setup_session
        mock_provider = AsyncMock()
        mock_provider.generate.return_value = '["用户在担心面试"]'

        await conversation_service.process_message(
            session_id, "我很担心明天的面试", user_id=user_id, provider=mock_provider
        )

        assert mock_provider.generate.called

    @pytest.mark.asyncio
    async def test_process_message_l1_failure_continues(self, setup_session):
        """L1 failure → process_message continues."""
        session_id, user_id = setup_session
        mock_provider = AsyncMock()
        mock_provider.generate.side_effect = Exception("LLM error")

        result = await conversation_service.process_message(
            session_id, "hello", user_id=user_id, provider=mock_provider
        )

        assert result is not None
        assert hasattr(result, 'reply')

    @pytest.mark.asyncio
    async def test_process_message_returns_response(self, setup_session):
        """Full pipeline returns MessageResponse."""
        session_id, user_id = setup_session

        result = await conversation_service.process_message(
            session_id, "hello", user_id=user_id, provider=MockProvider()
        )

        assert hasattr(result, 'reply')
        assert hasattr(result, 'session_id')
        assert result.session_id == session_id

    @pytest.mark.asyncio
    async def test_process_message_persists_messages(self, setup_session):
        """User + assistant messages persisted to DB."""
        session_id, user_id = setup_session

        await conversation_service.process_message(
            session_id, "hello", user_id=user_id, provider=MockProvider()
        )

        history = await conversation_service.get_history(session_id)
        assert len(history) == 2
        assert history[0]["role"] == "user"
        assert history[1]["role"] == "assistant"

    @pytest.mark.asyncio
    async def test_process_message_no_provider_skips_l1(self, setup_session):
        """provider=None → L1 skipped."""
        session_id, user_id = setup_session

        result = await conversation_service.process_message(
            session_id, "hello", user_id=user_id, provider=None
        )

        assert result is not None

    @pytest.mark.asyncio
    async def test_l1_context_stored_per_session(self, setup_session):
        """L1 context stored in _l1_context dict."""
        session_id, user_id = setup_session
        mock_provider = AsyncMock()
        mock_provider.generate.return_value = '["用户在担心面试"]'

        await conversation_service.process_message(
            session_id, "我很担心面试", user_id=user_id, provider=mock_provider
        )

        assert session_id in conversation_service._l1_context
        assert len(conversation_service._l1_context[session_id]) >= 1

    @pytest.mark.asyncio
    async def test_hope_engine_called_with_l1_and_summary(self, setup_session):
        """HopeEngine.generate() receives l1_context and previous_summary."""
        session_id, user_id = setup_session
        mock_provider = AsyncMock()
        mock_provider.generate.return_value = '["test context"]'

        with patch('services.conversation_service.hope_engine') as mock_engine:
            mock_engine.generate = AsyncMock(return_value="response")

            await conversation_service.process_message(
                session_id, "hello", user_id=user_id, provider=mock_provider
            )

            call_kwargs = mock_engine.generate.call_args.kwargs
            assert "l1_context" in call_kwargs
            assert "previous_summary" in call_kwargs


class TestCloseSessionExtraction:
    """Test close_session() extraction pipeline."""

    @pytest.mark.asyncio
    async def test_close_session_empty_messages(self):
        """Empty session returns {"status": "empty_session"}."""
        import uuid
        user_id = str(uuid.uuid4())
        result = await session_service.create_session(anonymous_user_id=user_id)
        session_id = result.session_id

        result = await conversation_service.close_session(
            session_id, user_id, provider=MockProvider()
        )

        assert result["status"] == "empty_session"

    @pytest.mark.asyncio
    async def test_close_session_clears_l1_context(self):
        """L1 context dict cleared on session close."""
        import uuid
        user_id = str(uuid.uuid4())
        result = await session_service.create_session(anonymous_user_id=user_id)
        session_id = result.session_id

        conversation_service._l1_context[session_id] = ["test"]

        await conversation_service.close_session(
            session_id, user_id, provider=MockProvider()
        )

        assert session_id not in conversation_service._l1_context

    @pytest.mark.asyncio
    async def test_close_session_returns_result_dict(self):
        """Result dict has expected keys + counts."""
        import uuid
        user_id = str(uuid.uuid4())
        result = await session_service.create_session(anonymous_user_id=user_id)
        session_id = result.session_id

        await conversation_service.process_message(
            session_id, "hello", user_id=user_id, provider=MockProvider()
        )

        result = await conversation_service.close_session(
            session_id, user_id, provider=MockProvider()
        )

        assert "status" in result
        assert "session_id" in result
        assert "summary_generated" in result
        assert "l2_created" in result
        assert "l3_candidates" in result

    @pytest.mark.asyncio
    async def test_summary_failure_continues(self):
        """Summary failure → L2/L3 still run."""
        import uuid
        user_id = str(uuid.uuid4())
        result = await session_service.create_session(anonymous_user_id=user_id)
        session_id = result.session_id

        await conversation_service.process_message(
            session_id, "hello", user_id=user_id, provider=MockProvider()
        )

        mock_provider = AsyncMock()
        mock_provider.generate.side_effect = Exception("summary error")

        result = await conversation_service.close_session(
            session_id, user_id, provider=mock_provider
        )

        assert result["status"] == "closed"
        assert result["summary_generated"] is False

    @pytest.mark.asyncio
    async def test_l2_failure_continues(self):
        """L2 failure → L3 still runs."""
        import uuid
        user_id = str(uuid.uuid4())
        result = await session_service.create_session(anonymous_user_id=user_id)
        session_id = result.session_id

        await conversation_service.process_message(
            session_id, "hello", user_id=user_id, provider=MockProvider()
        )

        mock_provider = AsyncMock(side_effect=[
            Exception("L2 error"),
        ])

        result = await conversation_service.close_session(
            session_id, user_id, provider=mock_provider
        )

        assert result["status"] == "closed"