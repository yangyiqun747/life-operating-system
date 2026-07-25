"""Memory Extraction tests — Sprint 5.1.

Validates:
  - L1 context extraction from messages
  - L2 temporary candidate extraction
  - L3 core candidate extraction
  - Response parsing (JSON, markdown-wrapped, error cases)
"""

from engine.memory.extractor import MemoryExtractor
from engine.memory.models import ExtractionCandidate


# ── L1 Context Extraction ──────────────────────────────────────

class TestL1Extraction:
    """L1 Context Memory extraction."""

    def test_format_l1_prompt_includes_messages(self):
        messages = [
            {"role": "user", "content": "我今天面试了字节跳动的产品岗"},
            {"role": "assistant", "content": "面试感觉怎么样？"},
        ]
        prompt = MemoryExtractor.format_l1_prompt(messages)
        assert "字节跳动" in prompt
        assert "面试感觉怎么样" in prompt
        assert "Extract key facts" in prompt

    def test_parse_valid_json_array(self):
        raw = '["用户今天面试了字节跳动", "用户对面试表现不满意"]'
        result = MemoryExtractor.parse_l1_response(raw)
        assert len(result) == 2
        assert "用户今天面试了字节跳动" in result

    def test_parse_markdown_wrapped_json(self):
        raw = '```json\n["用户表达了焦虑", "用户提到父亲期待"]\n```'
        result = MemoryExtractor.parse_l1_response(raw)
        assert len(result) == 2
        assert "用户表达了焦虑" in result

    def test_parse_empty_array(self):
        assert MemoryExtractor.parse_l1_response("[]") == []

    def test_parse_invalid_json_returns_empty(self):
        assert MemoryExtractor.parse_l1_response("not json at all") == []

    def test_parse_empty_string_returns_empty(self):
        assert MemoryExtractor.parse_l1_response("") == []


# ── L2 Temporary Extraction ────────────────────────────────────

class TestL2Extraction:
    """L2 Temporary Memory extraction."""

    def test_format_l2_prompt_includes_context(self):
        session_context = ["用户今天面试不顺利", "用户担心加班文化"]
        prompt = MemoryExtractor.format_l2_prompt(session_context)
        assert "面试不顺利" in prompt
        assert "加班文化" in prompt
        assert "NEXT 7-30 days" in prompt

    def test_format_l2_prompt_includes_existing_l2(self):
        existing = ["用户近两周参加了3次面试", "用户考虑产品方向"]
        prompt = MemoryExtractor.format_l2_prompt(
            ["context"], existing_l2=existing,
        )
        assert "参加了3次面试" in prompt

    def test_format_l2_prompt_handles_none_existing(self):
        prompt = MemoryExtractor.format_l2_prompt(
            ["context"], existing_l2=None,
        )
        assert "(none)" in prompt.lower()

    def test_parse_valid_candidates(self):
        raw = '''```json
[{"content": "用户近两周参加了3次面试", "memory_type": "situation", "importance": 0.7, "confidence": 0.8, "source_text": "我最近面了三家", "reason": "持续求职状态", "proposed_tier": "temporary"}]
```'''
        result = MemoryExtractor.parse_l2_response(raw)
        assert len(result) == 1
        c = result[0]
        assert c.content == "用户近两周参加了3次面试"
        assert c.memory_type == "situation"
        assert c.importance == 0.7
        assert c.confidence == 0.8
        assert c.proposed_tier == "temporary"

    def test_parse_multiple_candidates(self):
        raw = '''[{"content": "a", "memory_type": "situation", "importance": 0.5, "confidence": 0.6}, {"content": "b", "memory_type": "concern", "importance": 0.6, "confidence": 0.7}]'''
        result = MemoryExtractor.parse_l2_response(raw)
        assert len(result) == 2

    def test_parse_invalid_json_returns_empty(self):
        assert MemoryExtractor.parse_l2_response("not json") == []


# ── L3 Core Candidate Extraction ───────────────────────────────

class TestL3Extraction:
    """L3 Core Memory candidate extraction."""

    def test_format_l3_prompt_includes_all_inputs(self):
        prompt = MemoryExtractor.format_l3_prompt(
            session_context=["用户面试拿到offer"],
            existing_l2=["用户近两周在求职"],
            existing_l3=["用户担心让父母失望"],
        )
        assert "面试拿到offer" in prompt
        assert "近两周在求职" in prompt
        assert "让父母失望" in prompt
        assert "LONG-TERM value" in prompt
        assert "do NOT duplicate" in prompt

    def test_format_l3_prompt_handles_none_inputs(self):
        prompt = MemoryExtractor.format_l3_prompt(
            session_context=["test"],
            existing_l2=None,
            existing_l3=None,
        )
        assert "(none)" in prompt.lower()

    def test_parse_l3_response(self):
        raw = '''[{"content": "用户开始重新定义失败", "memory_type": "growth", "importance": 0.85, "confidence": 0.7, "source_text": "失败是发现什么不适合我", "reason": "重要的认知转变", "proposed_tier": "core"}]'''
        result = MemoryExtractor.parse_l3_response(raw)
        assert len(result) == 1
        c = result[0]
        assert c.content == "用户开始重新定义失败"
        assert c.memory_type == "growth"
        assert c.proposed_tier == "core"
