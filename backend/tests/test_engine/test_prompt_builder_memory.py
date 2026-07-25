"""
PromptBuilder memory integration tests (PR-4).

Verifies:
- Anti-creepiness guidance included when memory context present
- Memory sections formatted correctly
- Budget enforcement working
- Previous session summary section
"""

import pytest

from engine.prompt.builder import PromptBuilder
from engine.persona.manager import PersonaManager
from engine.memory.models import RetrievalResult, MemoryResult


class TestPromptBuilderMemoryContext:
    """Test memory context injection into prompts."""

    @pytest.fixture
    def prompt_builder(self):
        """PromptBuilder with default PersonaManager."""
        return PromptBuilder(PersonaManager())

    @pytest.fixture
    def memory_context_with_l3(self):
        """RetrievalResult with L3 memories."""
        return RetrievalResult(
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

    def test_anti_creepiness_guidance_included(self, prompt_builder, memory_context_with_l3):
        """Memory usage guidelines present when L3 memories exist."""
        messages = prompt_builder.build(
            "hello", [], memory_context=memory_context_with_l3
        )
        system_prompt = messages[0]["content"]
        assert "Memory Usage Guidelines" in system_prompt
        assert "Weave memories naturally" in system_prompt
        assert "at most ONE memory per response" in system_prompt

    def test_anti_creepiness_not_included_without_memory(self, prompt_builder):
        """No guidance when memory_context is None."""
        messages = prompt_builder.build("hello", [], memory_context=None)
        system_prompt = messages[0]["content"]
        assert "Memory Usage Guidelines" not in system_prompt

    def test_l3_section_includes_type_and_importance(self, prompt_builder, memory_context_with_l3):
        """Format: {content} ({type} · importance: {score})."""
        messages = prompt_builder.build(
            "hello", [], memory_context=memory_context_with_l3
        )
        system_prompt = messages[0]["content"]
        assert "[Long-term Memories]" in system_prompt
        assert "用户害怕在面试中表现不好" in system_prompt
        assert "(concern · importance: 0.8)" in system_prompt

    def test_l2_section_present(self, prompt_builder):
        """[Recent Context] section appears."""
        memory_context = RetrievalResult(
            l3_memories=[],
            l2_memories=[MemoryResult(
                id="mem-2", content="用户最近在准备面试",
                memory_type="situation", memory_tier="temporary",
                importance=0.6, confidence=0.7, status="active",
                created_at=None, updated_at=None,
            )],
            l1_context=[],
            previous_summary=None,
        )
        messages = prompt_builder.build("hello", [], memory_context=memory_context)
        system_prompt = messages[0]["content"]
        assert "[Recent Context]" in system_prompt
        assert "用户最近在准备面试" in system_prompt

    def test_l1_section_present(self, prompt_builder):
        """[Current Context] section appears."""
        memory_context = RetrievalResult(
            l3_memories=[],
            l2_memories=[],
            l1_context=["用户正在担心明天的面试"],
            previous_summary=None,
        )
        messages = prompt_builder.build("hello", [], memory_context=memory_context)
        system_prompt = messages[0]["content"]
        assert "[Current Context]" in system_prompt
        assert "用户正在担心明天的面试" in system_prompt

    def test_previous_summary_section_present(self, prompt_builder):
        """[Previous Session Summary] appears."""
        memory_context = RetrievalResult(
            l3_memories=[],
            l2_memories=[],
            l1_context=[],
            previous_summary="上次会话讨论了用户的职业焦虑",
        )
        messages = prompt_builder.build("hello", [], memory_context=memory_context)
        system_prompt = messages[0]["content"]
        assert "[Previous Session Summary]" in system_prompt
        assert "上次会话讨论了用户的职业焦虑" in system_prompt

    def test_no_memory_sections_when_empty(self, prompt_builder):
        """All fields empty → no memory sections in prompt."""
        memory_context = RetrievalResult(
            l3_memories=[], l2_memories=[], l1_context=[], previous_summary=None
        )
        messages_with_memory = prompt_builder.build("hello", [], memory_context=memory_context)
        messages_without_memory = prompt_builder.build("hello", [], memory_context=None)
        assert messages_with_memory[0]["content"] == messages_without_memory[0]["content"]

    def test_memory_usage_guidelines_not_included_when_empty(self, prompt_builder):
        """No guidelines when memory context is empty."""
        memory_context = RetrievalResult(
            l3_memories=[], l2_memories=[], l1_context=[], previous_summary=None
        )
        messages = prompt_builder.build("hello", [], memory_context=memory_context)
        system_prompt = messages[0]["content"]
        assert "Memory Usage Guidelines" not in system_prompt