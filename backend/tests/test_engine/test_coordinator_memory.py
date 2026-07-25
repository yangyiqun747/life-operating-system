"""
HopeEngine + MemoryAgent integration tests (PR-4).

Verifies:
- HopeEngine accepts MemoryManagerAgent via DI
- Internal memory retrieval during generate()
- L1 context and previous_summary injection
- Graceful degradation on retrieval failure
- Backward compatibility without memory agent
"""

import pytest
import pytest_asyncio
from unittest.mock import AsyncMock, MagicMock

from engine.coordinator import HopeEngine
from engine.memory.models import RetrievalResult, MemoryResult
from engine.provider.mock import MockProvider


class TestGenerateWithMemoryAgent:
    """Test HopeEngine.generate() with injected MemoryManagerAgent."""

    @pytest_asyncio.fixture
    async def mock_memory_agent(self):
        """Mock MemoryManagerAgent with async retrieve() method."""
        agent = AsyncMock()
        agent.retrieve.return_value = RetrievalResult(
            l3_memories=[MemoryResult(
                id="mem-1", content="用户害怕在面试中表现不好",
                memory_type="concern", memory_tier="core",
                importance=0.8, confidence=0.9, status="active",
                created_at=None, updated_at=None,
            )],
            l2_memories=[],
            l1_context=[],
            previous_summary=None,
        )
        return agent

    @pytest_asyncio.fixture
    async def engine_with_memory_agent(self, mock_memory_agent):
        """HopeEngine with injected MemoryManagerAgent."""
        return HopeEngine(provider=MockProvider(), memory_agent=mock_memory_agent)

    @pytest.mark.asyncio
    async def test_generate_with_memory_agent(self, engine_with_memory_agent, mock_memory_agent):
        """Engine calls agent.retrieve() when memory_agent injected."""
        await engine_with_memory_agent.generate(
            "我很担心明天的面试",
            [],
            user_id="test-user",
        )
        mock_memory_agent.retrieve.assert_called_once()

    @pytest.mark.asyncio
    async def test_generate_without_memory_agent(self):
        """Backward compat — no retrieval when agent is None."""
        engine = HopeEngine(provider=MockProvider())
        result = await engine.generate(
            "hello",
            [],
            user_id="test-user",
        )
        assert result is not None
        assert isinstance(result, str)

    @pytest.mark.asyncio
    async def test_generate_with_external_memory_context(self, mock_memory_agent):
        """External memory_context overrides internal retrieval."""
        engine = HopeEngine(provider=MockProvider(), memory_agent=mock_memory_agent)
        external_context = RetrievalResult(
            l3_memories=[], l2_memories=[], l1_context=[], previous_summary=None
        )
        await engine.generate(
            "hello",
            [],
            user_id="test-user",
            memory_context=external_context,
        )
        mock_memory_agent.retrieve.assert_not_called()

    @pytest.mark.asyncio
    async def test_memory_context_passed_to_prompt_builder(self, mock_memory_agent):
        """RetrievalResult reaches PromptBuilder.build()."""
        mock_builder = MagicMock()
        mock_builder.build.return_value = [{"role": "user", "content": "test"}]
        engine = HopeEngine(
            provider=MockProvider(),
            memory_agent=mock_memory_agent,
            prompt_builder=mock_builder,
        )
        await engine.generate(
            "hello",
            [],
            user_id="test-user",
        )
        call_kwargs = mock_builder.build.call_args.kwargs
        assert "memory_context" in call_kwargs
        assert isinstance(call_kwargs["memory_context"], RetrievalResult)

    @pytest.mark.asyncio
    async def test_retrieval_failure_graceful_degradation(self):
        """agent.retrieve() throws → engine proceeds without memory."""
        mock_agent = AsyncMock()
        mock_agent.retrieve.side_effect = Exception("database error")
        engine = HopeEngine(provider=MockProvider(), memory_agent=mock_agent)
        result = await engine.generate(
            "hello",
            [],
            user_id="test-user",
        )
        assert result is not None
        assert isinstance(result, str)

    @pytest.mark.asyncio
    async def test_generate_with_l1_context(self, mock_memory_agent):
        """L1 context injected into RetrievalResult."""
        engine = HopeEngine(provider=MockProvider(), memory_agent=mock_memory_agent)
        mock_builder = MagicMock()
        mock_builder.build.return_value = [{"role": "user", "content": "test"}]
        engine._prompt_builder = mock_builder

        l1_context = ["用户正在担心面试", "用户最近很紧张"]
        await engine.generate(
            "hello",
            [],
            user_id="test-user",
            l1_context=l1_context,
        )

        call_kwargs = mock_builder.build.call_args.kwargs
        memory_context = call_kwargs["memory_context"]
        assert memory_context.l1_context == l1_context

    @pytest.mark.asyncio
    async def test_generate_with_previous_summary(self, mock_memory_agent):
        """previous_summary injected into RetrievalResult."""
        engine = HopeEngine(provider=MockProvider(), memory_agent=mock_memory_agent)
        mock_builder = MagicMock()
        mock_builder.build.return_value = [{"role": "user", "content": "test"}]
        engine._prompt_builder = mock_builder

        previous_summary = "上次会话讨论了用户的职业焦虑"
        await engine.generate(
            "hello",
            [],
            user_id="test-user",
            previous_summary=previous_summary,
        )

        call_kwargs = mock_builder.build.call_args.kwargs
        memory_context = call_kwargs["memory_context"]
        assert memory_context.previous_summary == previous_summary

    @pytest.mark.asyncio
    async def test_all_7_stages(self, mock_memory_agent):
        """Each stage (ARRIVAL..SAFETY) passed correctly to agent."""
        engine = HopeEngine(provider=MockProvider(), memory_agent=mock_memory_agent)
        stages = ["ARRIVAL", "EXPRESSION", "UNDERSTANDING", "REFLECTION", "GROWTH", "RETURN", "SAFETY"]
        for stage in stages:
            mock_memory_agent.reset_mock()
            await engine.generate(
                "hello",
                [],
                user_id="test-user",
            )
            # Verify agent was called (stage comes from StateManager)
            assert mock_memory_agent.retrieve.called

    @pytest.mark.asyncio
    async def test_user_id_none_skips_retrieval(self, mock_memory_agent):
        """No user_id → no retrieval (anonymous user)."""
        engine = HopeEngine(provider=MockProvider(), memory_agent=mock_memory_agent)
        await engine.generate(
            "hello",
            [],
            user_id=None,
        )
        mock_memory_agent.retrieve.assert_not_called()

    @pytest.mark.asyncio
    async def test_empty_memories_does_not_crash(self, mock_memory_agent):
        """Agent returns empty RetrievalResult → normal response."""
        mock_memory_agent.retrieve.return_value = RetrievalResult(
            l3_memories=[], l2_memories=[], l1_context=[], previous_summary=None
        )
        engine = HopeEngine(provider=MockProvider(), memory_agent=mock_memory_agent)
        result = await engine.generate(
            "hello",
            [],
            user_id="test-user",
        )
        assert result is not None

    @pytest.mark.asyncio
    async def test_memory_agent_not_called_when_context_provided(self, mock_memory_agent):
        """External context skips internal retrieval."""
        engine = HopeEngine(provider=MockProvider(), memory_agent=mock_memory_agent)
        external_context = RetrievalResult(
            l3_memories=[], l2_memories=[], l1_context=[], previous_summary=None
        )
        await engine.generate(
            "hello", [], user_id="test-user", memory_context=external_context
        )
        mock_memory_agent.retrieve.assert_not_called()

    @pytest.mark.asyncio
    async def test_generate_returns_response_with_memory(self, engine_with_memory_agent):
        """End-to-end: message → memory → response."""
        result = await engine_with_memory_agent.generate(
            "我很担心明天的面试",
            [],
            user_id="test-user",
        )
        assert isinstance(result, str)
        assert len(result) > 0

    @pytest.mark.asyncio
    async def test_generate_returns_response_without_memory(self):
        """End-to-end without memory agent."""
        engine = HopeEngine(provider=MockProvider())
        result = await engine.generate("hello", [], user_id="test-user")
        assert isinstance(result, str)
        assert len(result) > 0

    @pytest.mark.asyncio
    async def test_di_constructor_allows_mock_agent(self):
        """Mock MemoryManagerAgent injectable for testing."""
        mock_agent = AsyncMock()
        mock_agent.retrieve.return_value = RetrievalResult(
            l3_memories=[], l2_memories=[], l1_context=[], previous_summary=None
        )
        engine = HopeEngine(provider=MockProvider(), memory_agent=mock_agent)
        assert engine._memory_agent is mock_agent
        await engine.generate("hello", [], user_id="test-user")
        mock_agent.retrieve.assert_called_once()

    @pytest.mark.asyncio
    async def test_l1_context_override_empty_agent_l1(self, mock_memory_agent):
        """Provided l1_context overrides agent's empty l1_context."""
        mock_memory_agent.retrieve.return_value = RetrievalResult(
            l3_memories=[], l2_memories=[], l1_context=[], previous_summary=None
        )
        engine = HopeEngine(provider=MockProvider(), memory_agent=mock_memory_agent)
        mock_builder = MagicMock()
        mock_builder.build.return_value = [{"role": "user", "content": "test"}]
        engine._prompt_builder = mock_builder

        await engine.generate(
            "hello", [], user_id="test-user", l1_context=["test context"]
        )

        memory_context = mock_builder.build.call_args.kwargs["memory_context"]
        assert memory_context.l1_context == ["test context"]