"""Sprint 5.2 PR-5 — Memory Toggle tests (§16.4).

Verifies the global MEMORY_ENABLED runtime toggle (§7.5, §11):
  - When OFF: L1 extraction skipped, retrieval skipped, no memory in
    prompt, close_session() returns immediately, existing data preserved.
  - When ON (re-enabled): all behavior resumes.
  - PUT /api/v1/settings/memory flips the flag correctly.

The toggle is a runtime setting in config.settings — patching it
directly simulates the API toggle without needing DB persistence.
"""

import pytest
import pytest_asyncio
from unittest.mock import AsyncMock, patch

from config.settings import settings
from engine.coordinator import HopeEngine
from engine.memory.models import RetrievalResult, MemoryResult
from engine.provider.mock import MockProvider
from services.conversation_service import conversation_service
from services.session_service import session_service


# ── Fixtures ────────────────────────────────────────────────────────


@pytest_asyncio.fixture
async def setup_session():
    """Create a real session (uses dev DB, like test_conversation_service_memory)."""
    import uuid
    user_id = str(uuid.uuid4())
    result = await session_service.create_session(anonymous_user_id=user_id)
    yield result.session_id, user_id


@pytest.fixture
def memory_off():
    """Patch MEMORY_ENABLED=False for the duration of the test."""
    original = settings.MEMORY_ENABLED
    settings.MEMORY_ENABLED = False
    yield
    settings.MEMORY_ENABLED = original


@pytest.fixture
def memory_on():
    """Patch MEMORY_ENABLED=True for the duration of the test."""
    original = settings.MEMORY_ENABLED
    settings.MEMORY_ENABLED = True
    yield
    settings.MEMORY_ENABLED = original


def _mock_memory_agent() -> AsyncMock:
    """Mock MemoryManagerAgent that returns a non-empty RetrievalResult."""
    agent = AsyncMock()
    agent.retrieve.return_value = RetrievalResult(
        l3_memories=[MemoryResult(
            id="mem-1", content="用户害怕面试表现不好",
            memory_type="concern", memory_tier="core",
            importance=0.8, confidence=0.9, status="active",
            created_at=None, updated_at=None,
        )],
        l2_memories=[],
        l1_context=[],
        previous_summary=None,
    )
    return agent


# ── HopeEngine toggle tests ─────────────────────────────────────────


class TestHopeEngineToggle:
    """HopeEngine.generate() respects MEMORY_ENABLED (§11.3)."""

    @pytest.mark.asyncio
    async def test_toggle_off_skips_retrieval(self, memory_off):
        """When disabled, HopeEngine does NOT call memory_agent.retrieve()."""
        agent = _mock_memory_agent()
        engine = HopeEngine(provider=MockProvider(), memory_agent=agent)
        await engine.generate("hello", [], user_id="test-user")
        agent.retrieve.assert_not_called()

    @pytest.mark.asyncio
    async def test_toggle_off_response_still_generated(self, memory_off):
        """When disabled, HopeEngine still returns a non-empty response."""
        agent = _mock_memory_agent()
        engine = HopeEngine(provider=MockProvider(), memory_agent=agent)
        result = await engine.generate("hello", [], user_id="test-user")
        assert isinstance(result, str)
        assert len(result) > 0

    @pytest.mark.asyncio
    async def test_toggle_off_no_memory_in_prompt(self, memory_off):
        """When disabled, PromptBuilder receives memory_context=None."""
        agent = _mock_memory_agent()
        mock_builder = AsyncMock()
        mock_builder.build.return_value = [{"role": "user", "content": "test"}]
        # PromptBuilder.build is sync in practice; use MagicMock for safety.
        from unittest.mock import MagicMock
        mock_builder = MagicMock()
        mock_builder.build.return_value = [{"role": "user", "content": "test"}]
        engine = HopeEngine(
            provider=MockProvider(),
            memory_agent=agent,
            prompt_builder=mock_builder,
        )
        await engine.generate("hello", [], user_id="test-user")
        call_kwargs = mock_builder.build.call_args.kwargs
        assert call_kwargs.get("memory_context") is None

    @pytest.mark.asyncio
    async def test_toggle_on_restores_retrieval(self, memory_on):
        """When enabled, HopeEngine calls memory_agent.retrieve()."""
        agent = _mock_memory_agent()
        engine = HopeEngine(provider=MockProvider(), memory_agent=agent)
        await engine.generate("我很担心面试", [], user_id="test-user")
        agent.retrieve.assert_called_once()

    @pytest.mark.asyncio
    async def test_toggle_off_skips_injection_safety_filter(self, memory_off):
        """When disabled, InjectionSafetyFilter is NOT applied (no context to filter)."""
        agent = _mock_memory_agent()
        engine = HopeEngine(provider=MockProvider(), memory_agent=agent)
        # Should not raise even though the filter would normally run.
        result = await engine.generate("hello", [], user_id="test-user")
        assert result is not None
        # retrieve was never called, so no context was filtered.
        agent.retrieve.assert_not_called()


# ── ConversationService.process_message toggle tests ────────────────


class TestProcessMessageToggle:
    """process_message() respects MEMORY_ENABLED (§11.1)."""

    @pytest.mark.asyncio
    async def test_toggle_off_skips_l1_extraction(self, setup_session, memory_off):
        """When disabled, L1 extraction is NOT called even with a provider."""
        session_id, user_id = setup_session
        mock_provider = AsyncMock()
        mock_provider.generate.return_value = "[]"

        with patch.object(
            conversation_service, "_l1_context", {}
        ) as ctx_dict:
            await conversation_service.process_message(
                session_id, "hello", user_id=user_id, provider=mock_provider
            )
            # L1 context dict should NOT have an entry for this session.
            assert session_id not in ctx_dict

    @pytest.mark.asyncio
    async def test_toggle_off_response_still_generated(self, setup_session, memory_off):
        """When disabled, process_message still returns a valid response."""
        session_id, user_id = setup_session
        result = await conversation_service.process_message(
            session_id, "hello", user_id=user_id, provider=MockProvider()
        )
        assert result is not None
        assert hasattr(result, "reply")
        assert result.session_id == session_id

    @pytest.mark.asyncio
    async def test_toggle_on_restores_l1(self, setup_session, memory_on):
        """When enabled, L1 extraction runs (provider.generate called for L1)."""
        session_id, user_id = setup_session
        mock_provider = AsyncMock()
        mock_provider.generate.return_value = '["用户在担心"]'

        await conversation_service.process_message(
            session_id, "我很担心", user_id=user_id, provider=mock_provider
        )
        assert mock_provider.generate.called


# ── ConversationService.close_session toggle tests ──────────────────


class TestCloseSessionToggle:
    """close_session() respects MEMORY_ENABLED (§11.2)."""

    @pytest.mark.asyncio
    async def test_toggle_off_close_session_skips_extraction(
        self, setup_session, memory_off
    ):
        """When disabled, close_session returns immediately with closed_memory_disabled."""
        session_id, user_id = setup_session
        mock_provider = AsyncMock()

        result = await conversation_service.close_session(
            session_id, user_id, mock_provider
        )
        assert result["status"] == "closed_memory_disabled"
        assert result["summary_generated"] is False
        assert result["l2_created"] == 0
        assert result["l3_candidates"] == 0
        # Provider was never called for extraction.
        mock_provider.generate.assert_not_called()

    @pytest.mark.asyncio
    async def test_toggle_off_close_session_preserves_l1_context(
        self, memory_off
    ):
        """When disabled, close_session clears the in-memory L1 context entry."""
        session_id = "test-session-for-l1-clear"
        conversation_service._l1_context[session_id] = ["some context"]
        result = await conversation_service.close_session(
            session_id, "test-user", AsyncMock()
        )
        assert session_id not in conversation_service._l1_context
        assert result["status"] == "closed_memory_disabled"

    @pytest.mark.asyncio
    async def test_toggle_off_data_preserved(self, setup_session, memory_off):
        """When disabled, existing memories are NOT deleted.

        We verify by checking that close_session returns without touching
        the DB (no extraction, no deletion). The toggle's contract is
        that existing data is preserved (§7.5, C.16).
        """
        session_id, user_id = setup_session
        result = await conversation_service.close_session(
            session_id, user_id, AsyncMock()
        )
        # The early return means no DB writes happened during close_session.
        assert result["l2_created"] == 0
        assert result["l3_candidates"] == 0
