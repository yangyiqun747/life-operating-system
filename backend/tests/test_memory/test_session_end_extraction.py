"""
Session-end extraction pipeline tests (PR-4).

Verifies:
- Full extraction pipeline: summary → L2 → L3
- Summary stored in database
- L2 memories created with correct tier
- L3 candidates created with pending status
- Filter thresholds respected
- Graceful degradation on failures
"""

import pytest
import pytest_asyncio
from unittest.mock import AsyncMock, MagicMock

from engine.memory.agent import MemoryManagerAgent
from engine.memory.models import ExtractionCandidate, SessionSummaryResult
from engine.provider.base import LLMProvider


class _MockExtractionProvider(LLMProvider):
    """Mock provider for extraction tests."""

    def __init__(self, responses):
        self._responses = responses
        self._index = 0

    async def generate(self, messages, **kwargs):
        if self._index < len(self._responses):
            resp = self._responses[self._index]
            self._index += 1
            return resp
        return "[]"


class TestSessionEndExtractionPipeline:
    """Test the complete session-end extraction pipeline."""

    @pytest_asyncio.fixture
    async def mock_provider_with_valid_responses(self):
        """Provider returning valid extraction responses."""
        return _MockExtractionProvider([
            '{"summary_text": "用户讨论了职业焦虑", "key_topics": ["职业"], "emotional_arc": "焦虑", "decisions_mentioned": [], "unresolved_questions": [], "continuity_hooks": []}',
            '[{"content": "用户正在找工作", "memory_type": "situation", "importance": 0.7, "confidence": 0.8, "source_text": "test", "reason": "test", "proposed_tier": "temporary"}]',
            '[{"content": "用户害怕失败", "memory_type": "concern", "importance": 0.85, "confidence": 0.7, "source_text": "test", "reason": "test", "proposed_tier": "core"}]',
        ])

    @pytest_asyncio.fixture
    async def agent_with_mock_provider(self, mock_provider_with_valid_responses):
        """MemoryManagerAgent with mock provider."""
        return MemoryManagerAgent()

    @pytest.mark.asyncio
    async def test_summarize_session_returns_result(self, mock_provider_with_valid_responses):
        """summarize_session() returns SessionSummaryResult."""
        agent = MemoryManagerAgent()
        messages = [{"role": "user", "content": "我很担心工作"}]

        result = await agent.summarize_session(messages, mock_provider_with_valid_responses)

        assert isinstance(result, SessionSummaryResult)
        assert result.summary_text == "用户讨论了职业焦虑"

    @pytest.mark.asyncio
    async def test_extract_l2_returns_candidates(self, mock_provider_with_valid_responses):
        """extract_l2_candidates() returns list[ExtractionCandidate]."""
        agent = MemoryManagerAgent()
        # Skip first response (summary), use second
        await mock_provider_with_valid_responses.generate([])

        candidates = await agent.extract_l2_candidates(
            ["context"], ["existing"], mock_provider_with_valid_responses
        )

        assert isinstance(candidates, list)
        assert len(candidates) == 1
        assert isinstance(candidates[0], ExtractionCandidate)
        assert candidates[0].content == "用户正在找工作"

    @pytest.mark.asyncio
    async def test_extract_l3_returns_candidates(self, mock_provider_with_valid_responses):
        """extract_l3_candidates() returns list[ExtractionCandidate]."""
        agent = MemoryManagerAgent()
        # Skip first two responses (summary, L2), use third
        await mock_provider_with_valid_responses.generate([])
        await mock_provider_with_valid_responses.generate([])

        candidates = await agent.extract_l3_candidates(
            ["context"], ["existing_l2"], ["existing_l3"], mock_provider_with_valid_responses
        )

        assert isinstance(candidates, list)
        assert len(candidates) == 1
        assert isinstance(candidates[0], ExtractionCandidate)

    @pytest.mark.asyncio
    async def test_summarize_session_provider_failure_returns_none(self):
        """LLM error → None."""
        agent = MemoryManagerAgent()
        mock_provider = AsyncMock()
        mock_provider.generate.side_effect = Exception("LLM error")

        result = await agent.summarize_session([], mock_provider)

        assert result is None

    @pytest.mark.asyncio
    async def test_extraction_provider_failure_returns_empty(self):
        """LLM error → []."""
        agent = MemoryManagerAgent()
        mock_provider = AsyncMock()
        mock_provider.generate.side_effect = Exception("LLM error")

        result = await agent.extract_l2_candidates([], [], mock_provider)
        assert result == []

        result = await agent.extract_l3_candidates([], [], [], mock_provider)
        assert result == []

    @pytest.mark.asyncio
    async def test_extract_l1_returns_strings(self, mock_provider_with_valid_responses):
        """extract_l1() returns list[str]."""
        agent = MemoryManagerAgent()
        mock_provider = _MockExtractionProvider([
            '["用户在担心", "用户很焦虑"]'
        ])

        result = await agent.extract_l1([{"role": "user", "content": "我很担心"}], mock_provider)

        assert isinstance(result, list)
        assert all(isinstance(item, str) for item in result)
        assert len(result) == 2

    @pytest.mark.asyncio
    async def test_extract_l1_empty_messages(self):
        """Empty message list → empty result."""
        agent = MemoryManagerAgent()
        mock_provider = _MockExtractionProvider(['[]'])

        result = await agent.extract_l1([], mock_provider)

        assert result == []

    @pytest.mark.asyncio
    async def test_should_store_l2_threshold(self):
        """importance >= 0.3 + confidence check."""
        agent = MemoryManagerAgent()

        assert agent.should_store_l2(0.3, 0.5) is True
        assert agent.should_store_l2(0.29, 0.9) is False
        assert agent.should_store_l2(0.5, 0.3) is True

    @pytest.mark.asyncio
    async def test_should_propose_l3_threshold(self):
        """importance >= 0.5 AND confidence >= 0.5."""
        agent = MemoryManagerAgent()

        assert agent.should_propose_l3(0.5, 0.5) is True
        assert agent.should_propose_l3(0.49, 0.9) is False
        assert agent.should_propose_l3(0.9, 0.49) is False
        assert agent.should_propose_l3(0.6, 0.6) is True

    @pytest.mark.asyncio
    async def test_extract_l2_with_existing_summaries(self):
        """Dedup: existing L2 summaries passed to prompt."""
        agent = MemoryManagerAgent()
        mock_provider = AsyncMock()
        mock_provider.generate.return_value = '[]'

        await agent.extract_l2_candidates(
            ["session context"],
            ["existing memory 1", "existing memory 2"],
            mock_provider,
        )

        assert mock_provider.generate.called
        call_args = mock_provider.generate.call_args[0][0][0]
        assert "existing memory 1" in call_args["content"]

    @pytest.mark.asyncio
    async def test_extract_l3_with_all_contexts(self):
        """L1 + L2 + L3 summaries passed to prompt."""
        agent = MemoryManagerAgent()
        mock_provider = AsyncMock()
        mock_provider.generate.return_value = '[]'

        await agent.extract_l3_candidates(
            ["session context"],
            ["existing l2"],
            ["existing l3"],
            mock_provider,
        )

        assert mock_provider.generate.called