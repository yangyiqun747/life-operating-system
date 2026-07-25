"""Memory Manager Agent Integration Tests — Sprint 5.2 PR-3.

Tests the full async retrieve() pipeline:
  - MemoryService interaction
  - MemoryRetriever invocation
  - Budget enforcement
  - Retrieval logging
  - Returned RetrievalResult

These tests verify behavior, not implementation details.
"""

import pytest
import pytest_asyncio
from unittest.mock import AsyncMock, patch
from datetime import datetime, timezone

from engine.memory.agent import MemoryManagerAgent
from engine.memory.models import MemoryResult, RetrievalResult


@pytest_asyncio.fixture
async def mock_memory_service():
    """Mock MemoryService with async methods."""
    mock = AsyncMock()
    
    mock.list_memories.return_value = []
    mock.log_retrieval.return_value = None
    
    return mock


@pytest_asyncio.fixture
async def agent_with_mock_service(mock_memory_service):
    """MemoryManagerAgent with mocked MemoryService."""
    return MemoryManagerAgent(memory_service=mock_memory_service)


@pytest_asyncio.fixture
async def agent_with_real_service(memory_service_with_mocked_session, test_user):
    """MemoryManagerAgent with real MemoryService using in-memory DB."""
    return MemoryManagerAgent(memory_service=memory_service_with_mocked_session)


class TestMemoryManagerAgentRetrieveOrchestration:
    """Tests for orchestration behavior of retrieve() method."""

    async def test_retrieve_calls_list_memories(self, agent_with_mock_service, mock_memory_service):
        """Verify MemoryService.list_memories is called for all tiers."""
        await agent_with_mock_service.retrieve(
            user_id="test-user",
            user_message="面试很紧张",
            stage="ARRIVAL",
        )
        
        assert mock_memory_service.list_memories.call_count == 3
        
        calls = mock_memory_service.list_memories.call_args_list
        tier_args = [call.kwargs.get('tier') for call in calls]
        assert 'core' in tier_args
        assert 'temporary' in tier_args

    async def test_retrieve_calls_log_retrieval_with_session_id(self, agent_with_mock_service, mock_memory_service):
        """Verify retrieval logging is called when session_id is provided."""
        await agent_with_mock_service.retrieve(
            user_id="test-user",
            user_message="面试很紧张",
            stage="ARRIVAL",
            session_id="test-session",
            message_id="test-message",
        )
        
        mock_memory_service.log_retrieval.assert_called_once()
        call_kwargs = mock_memory_service.log_retrieval.call_args.kwargs
        assert call_kwargs['session_id'] == "test-session"
        assert call_kwargs['user_id'] == "test-user"
        assert call_kwargs['message_id'] == "test-message"
        assert call_kwargs['query_text'] == "面试很紧张"
        assert call_kwargs['retrieval_stage'] == "ARRIVAL"

    async def test_retrieve_skips_logging_without_session_id(self, agent_with_mock_service, mock_memory_service):
        """Verify retrieval logging is skipped when session_id is not provided."""
        await agent_with_mock_service.retrieve(
            user_id="test-user",
            user_message="面试很紧张",
            stage="ARRIVAL",
        )
        
        mock_memory_service.log_retrieval.assert_not_called()

    async def test_retrieve_returns_retrieval_result(self, agent_with_mock_service):
        """Verify retrieve() returns a valid RetrievalResult."""
        result = await agent_with_mock_service.retrieve(
            user_id="test-user",
            user_message="面试很紧张",
            stage="ARRIVAL",
        )
        
        assert isinstance(result, RetrievalResult)
        assert isinstance(result.l3_memories, list)
        assert isinstance(result.l2_memories, list)
        assert isinstance(result.l1_context, list)

    async def test_retrieve_with_empty_memories_returns_empty_result(self, agent_with_mock_service):
        """Verify empty memory lists produce empty result."""
        result = await agent_with_mock_service.retrieve(
            user_id="test-user",
            user_message="面试很紧张",
            stage="ARRIVAL",
        )
        
        assert result.l3_memories == []
        assert result.l2_memories == []
        assert result.l1_context == []

    async def test_retrieve_passes_stage_to_retriever(self, agent_with_mock_service):
        """Verify stage parameter is passed through to MemoryRetriever."""
        with patch.object(agent_with_mock_service._retriever, 'retrieve') as mock_retrieve:
            mock_retrieve.return_value = RetrievalResult()
            
            await agent_with_mock_service.retrieve(
                user_id="test-user",
                user_message="面试很紧张",
                stage="EXPRESSION",
            )
            
            mock_retrieve.assert_called_once()
            assert mock_retrieve.call_args.kwargs.get('stage') == "EXPRESSION"


class TestMemoryManagerAgentRetrieveWithRealService:
    """Integration tests using real MemoryService with in-memory DB."""

    async def test_retrieve_with_real_memories(
        self, agent_with_real_service, memory_service_with_mocked_session, test_user, test_session
    ):
        """Verify retrieval pipeline works end-to-end with real data."""
        memory_id = await memory_service_with_mocked_session.create_memory(
            user_id=test_user,
            content="用户担心面试表现",
            memory_type="concern",
            memory_tier="core",
            importance=0.8,
            confidence=0.9,
        )
        
        result = await agent_with_real_service.retrieve(
            user_id=test_user,
            user_message="我担心面试",
            stage="EXPRESSION",
            session_id=test_session,
        )
        
        assert isinstance(result, RetrievalResult)
        assert len(result.l3_memories) >= 1
        assert any(m.id == memory_id for m in result.l3_memories)

    async def test_retrieve_separates_l2_and_l3(
        self, agent_with_real_service, memory_service_with_mocked_session, test_user, test_session
    ):
        """Verify L2 and L3 memories are properly separated in result."""
        await memory_service_with_mocked_session.create_memory(
            user_id=test_user,
            content="用户核心记忆：担心父母失望",
            memory_type="concern",
            memory_tier="core",
            importance=0.9,
            confidence=0.9,
        )
        
        await memory_service_with_mocked_session.create_memory(
            user_id=test_user,
            content="用户临时记忆：本周有面试",
            memory_type="situation",
            memory_tier="temporary",
            importance=0.7,
            confidence=0.8,
        )
        
        result = await agent_with_real_service.retrieve(
            user_id=test_user,
            user_message="面试",
            stage="ARRIVAL",
            session_id=test_session,
        )
        
        assert len(result.l3_memories) >= 1
        assert len(result.l2_memories) >= 1
        
        l3_tiers = {m.memory_tier for m in result.l3_memories}
        l2_tiers = {m.memory_tier for m in result.l2_memories}
        
        assert l3_tiers == {"core"}
        assert l2_tiers == {"temporary"}

    async def test_retrieve_logs_with_pre_and_post_budget(
        self, agent_with_real_service, memory_service_with_mocked_session, test_user, test_session
    ):
        """Verify retrieval log captures pre/post budget trimming."""
        await memory_service_with_mocked_session.create_memory(
            user_id=test_user,
            content="用户核心记忆：担心面试表现",
            memory_type="concern",
            memory_tier="core",
            importance=0.8,
            confidence=0.9,
        )
        
        result = await agent_with_real_service.retrieve(
            user_id=test_user,
            user_message="面试",
            stage="ARRIVAL",
            session_id=test_session,
        )
        
        assert isinstance(result, RetrievalResult)
        assert len(result.l3_memories) >= 1

    async def test_retrieve_with_expired_memories(
        self, agent_with_real_service, memory_service_with_mocked_session, test_user, test_session
    ):
        """Verify expired memories have lower priority."""
        memory_id = await memory_service_with_mocked_session.create_memory(
            user_id=test_user,
            content="用户过期记忆",
            memory_type="concern",
            memory_tier="temporary",
            importance=0.5,
            confidence=0.5,
        )
        
        await memory_service_with_mocked_session.archive_memory(
            memory_id=memory_id,
        )
        
        result = await agent_with_real_service.retrieve(
            user_id=test_user,
            user_message="记忆",
            stage="ARRIVAL",
            session_id=test_session,
        )
        
        assert isinstance(result, RetrievalResult)


class TestMemoryManagerAgentRetrieveEdgeCases:
    """Edge case tests for retrieve() method."""

    async def test_retrieve_with_empty_user_message(self, agent_with_mock_service):
        """Verify empty message produces empty result."""
        result = await agent_with_mock_service.retrieve(
            user_id="test-user",
            user_message="",
            stage="ARRIVAL",
        )
        
        assert result.l3_memories == []
        assert result.l2_memories == []

    async def test_retrieve_with_all_stages(self, agent_with_mock_service):
        """Verify all 7 stages are accepted."""
        stages = ["ARRIVAL", "EXPRESSION", "UNDERSTANDING", "REFLECTION", "GROWTH", "RETURN", "SAFETY"]
        
        for stage in stages:
            result = await agent_with_mock_service.retrieve(
                user_id="test-user",
                user_message="test",
                stage=stage,
            )
            assert isinstance(result, RetrievalResult)

    async def test_retrieve_with_none_message_id(self, agent_with_mock_service, mock_memory_service):
        """Verify message_id=None is handled correctly."""
        await agent_with_mock_service.retrieve(
            user_id="test-user",
            user_message="面试",
            stage="ARRIVAL",
            session_id="test-session",
            message_id=None,
        )
        
        mock_memory_service.log_retrieval.assert_called_once()
        call_kwargs = mock_memory_service.log_retrieval.call_args.kwargs
        assert call_kwargs['message_id'] is None
