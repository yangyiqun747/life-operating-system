"""
SessionSummarizer tests (PR-4).

Verifies:
- format_prompt() correctly formats messages
- parse() handles all edge cases
- SessionSummaryResult has all required fields
"""

import pytest

from engine.memory.summarizer import SessionSummarizer
from engine.memory.models import SessionSummaryResult


class TestSessionSummarizer:
    """Test SessionSummarizer format and parse methods."""

    def test_format_prompt_includes_messages(self):
        """Messages serialized into prompt."""
        messages = [
            {"role": "user", "content": "我很担心工作"},
            {"role": "assistant", "content": "你愿意多说说吗？"},
        ]
        prompt = SessionSummarizer.format_prompt(messages)
        assert "我很担心工作" in prompt
        assert "你愿意多说说吗？" in prompt
        assert "用户:" in prompt
        assert "Hope:" in prompt

    def test_parse_valid_json(self):
        """Valid JSON → SessionSummaryResult."""
        raw = '{"summary_text": "用户讨论了职业焦虑", "key_topics": ["职业"], "emotional_arc": "焦虑", "decisions_mentioned": [], "unresolved_questions": [], "continuity_hooks": []}'
        result = SessionSummarizer.parse(raw)
        assert isinstance(result, SessionSummaryResult)
        assert result.summary_text == "用户讨论了职业焦虑"
        assert result.key_topics == ["职业"]
        assert result.emotional_arc == "焦虑"

    def test_parse_markdown_wrapped_json(self):
        """Markdown code block → parsed correctly."""
        raw = '```json\n{"summary_text": "test", "key_topics": [], "emotional_arc": "", "decisions_mentioned": [], "unresolved_questions": [], "continuity_hooks": []}\n```'
        result = SessionSummarizer.parse(raw)
        assert isinstance(result, SessionSummaryResult)
        assert result.summary_text == "test"

    def test_parse_invalid_json_returns_none(self):
        """Invalid JSON → None."""
        raw = "not valid json"
        result = SessionSummarizer.parse(raw)
        assert result is None

    def test_parse_empty_string_returns_none(self):
        """Empty response → None."""
        raw = ""
        result = SessionSummarizer.parse(raw)
        assert result is None

    def test_summary_result_has_all_fields(self):
        """summary_text, key_topics, emotional_arc, etc."""
        result = SessionSummaryResult(
            summary_text="test",
            key_topics=["topic1"],
            emotional_arc="arc",
            decisions_mentioned=["dec1"],
            unresolved_questions=["q1"],
            continuity_hooks=["hook1"],
        )
        assert hasattr(result, "summary_text")
        assert hasattr(result, "key_topics")
        assert hasattr(result, "emotional_arc")
        assert hasattr(result, "decisions_mentioned")
        assert hasattr(result, "unresolved_questions")
        assert hasattr(result, "continuity_hooks")

    def test_format_prompt_handles_long_messages(self):
        """Long conversation truncated correctly."""
        messages = [{"role": "user", "content": f"msg{i}"} for i in range(100)]
        prompt = SessionSummarizer.format_prompt(messages)
        assert len(prompt) > 0

    def test_format_prompt_chinese_language(self):
        """Prompt instructs LLM to output Chinese."""
        messages = [{"role": "user", "content": "hello"}]
        prompt = SessionSummarizer.format_prompt(messages)
        assert "in Chinese" in prompt

    def test_parse_missing_fields(self):
        """Missing fields handled gracefully."""
        raw = '{"summary_text": "test"}'
        result = SessionSummarizer.parse(raw)
        assert isinstance(result, SessionSummaryResult)
        assert result.summary_text == "test"
        assert result.key_topics == []
        assert result.emotional_arc is None

    def test_parse_invalid_list_fields(self):
        """Invalid list fields handled gracefully."""
        raw = '{"summary_text": "test", "key_topics": "not a list"}'
        result = SessionSummarizer.parse(raw)
        assert isinstance(result, SessionSummaryResult)
        assert result.key_topics == []