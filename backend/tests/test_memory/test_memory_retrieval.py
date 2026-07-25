"""Memory Retrieval tests — Sprint 5.2 PR-3.

Validates the Hybrid Retrieval engine:
  - jieba tokenization
  - Query extraction
  - Three-signal scoring (keyword ×0.45, tier ×0.30, recency ×0.25)
  - Round 1 weighted fusion (Top 20, min relevance 0.15)
  - Round 2 type-priority re-ranking (per stage)
  - Budget enforcement (L3 ≤ 400 tokens, L2 ≤ 300 tokens)
  - Token estimation
  - Full retrieval pipeline
"""

import pytest

from engine.memory.retriever import (
    MemoryRetriever,
    QueryExtractor,
    QueryTerms,
    _keyword_score,
    _tier_boost,
    _recency_factor,
    _round1_fusion,
    _round2_rerank,
    estimate_tokens,
    enforce_budget,
)
from engine.memory.models import MemoryResult
from datetime import datetime, timedelta, timezone


def _mem(**kwargs) -> MemoryResult:
    defaults = {
        "id": "test-001",
        "content": "用户担心找工作",
        "memory_type": "concern",
        "memory_tier": "core",
        "importance": 0.7,
        "confidence": 0.8,
        "status": "active",
        "created_at": datetime.now(timezone.utc),
        "updated_at": datetime.now(timezone.utc),
    }
    defaults.update(kwargs)
    return MemoryResult(**defaults)


_NOW = datetime(2026, 7, 19, tzinfo=timezone.utc)


class TestQueryExtractor:
    """Query extraction with jieba tokenization."""

    def test_extract_empty_message(self):
        extractor = QueryExtractor()
        result = extractor.extract("")
        assert result.keywords == []
        assert result.entities == []
        assert result.raw_text == ""

    def test_extract_whitespace_only(self):
        extractor = QueryExtractor()
        result = extractor.extract("   \n\t  ")
        assert result.keywords == []
        assert result.entities == []
        assert result.raw_text == "   \n\t  "

    def test_extract_chinese_text(self):
        extractor = QueryExtractor()
        result = extractor.extract("用户担心找不到合适的工作方向")
        assert result.raw_text == "用户担心找不到合适的工作方向"
        assert len(result.keywords) > 0

    def test_extract_mixed_text(self):
        extractor = QueryExtractor()
        result = extractor.extract("我今天去面试了Google，感觉很紧张")
        assert len(result.keywords) > 0
        assert result.raw_text == "我今天去面试了Google，感觉很紧张"

    def test_max_keywords_limit(self):
        extractor = QueryExtractor()
        long_text = "用户担心找不到合适的工作方向面试紧张父母压力求职焦虑职业规划"
        result = extractor.extract(long_text)
        assert len(result.keywords) <= 10

    def test_max_entities_limit(self):
        extractor = QueryExtractor()
        long_text = "用户担心找不到合适的工作方向面试紧张父母压力求职焦虑职业规划"
        result = extractor.extract(long_text)
        assert len(result.entities) <= 8

    def test_returns_query_terms_dataclass(self):
        extractor = QueryExtractor()
        result = extractor.extract("面试很紧张")
        assert isinstance(result, QueryTerms)


class TestKeywordScore:
    """Signal 1: Keyword matching (0.0–1.0)."""

    def test_exact_content_match(self):
        m = _mem(content="用户担心找不到合适的工作方向")
        query = QueryTerms(
            keywords=[],
            entities=[],
            raw_text="用户担心找不到合适的工作方向",
        )
        score = _keyword_score(m, query)
        assert score == 1.0

    def test_substring_match_in_content(self):
        m = _mem(content="用户持续担心让父母失望，尤其父亲对职业选择有很强期待")
        query = QueryTerms(
            keywords=[],
            entities=[],
            raw_text="让父母失望",
        )
        score = _keyword_score(m, query)
        assert score > 0.5

    def test_substring_match_in_source_text(self):
        m = _mem(
            content="用户面试时紧张",
            source_text="我每次面试都很紧张，说不出话",
        )
        query = QueryTerms(
            keywords=[],
            entities=[],
            raw_text="很紧张",
        )
        score = _keyword_score(m, query)
        assert score >= 0.25

    def test_no_match_returns_zero(self):
        m = _mem(content="用户喜欢安静的环境")
        query = QueryTerms(
            keywords=["面试", "工作", "求职"],
            entities=[],
            raw_text="面试工作求职",
        )
        score = _keyword_score(m, query)
        assert score == 0.0

    def test_token_level_match(self):
        m = _mem(content="求职 面试 焦虑 压力")
        query = QueryTerms(
            keywords=["面试", "焦虑"],
            entities=[],
            raw_text="面试 焦虑",
        )
        score = _keyword_score(m, query)
        assert score > 0.3

    def test_empty_query_returns_neutral(self):
        m = _mem(content="用户喜欢安静")
        query = QueryTerms(keywords=[], entities=[], raw_text="")
        score = _keyword_score(m, query)
        assert score == 0.5

    def test_entity_match(self):
        m = _mem(content="用户担心找不到合适的工作方向")
        query = QueryTerms(
            keywords=[],
            entities=["工作", "方向"],
            raw_text="用户担心找不到合适的工作方向",
        )
        score = _keyword_score(m, query)
        assert score > 0.5

    def test_keyword_match_with_jieba(self):
        m = _mem(content="用户持续担心让父母失望")
        query = QueryTerms(
            keywords=["父母", "失望"],
            entities=[],
            raw_text="用户担心让父母失望",
        )
        score = _keyword_score(m, query)
        assert score > 0.4

    def test_source_text_contribution(self):
        m = _mem(
            content="用户面试紧张",
            source_text="我每次面试都很紧张，说不出话",
        )
        query = QueryTerms(
            keywords=[],
            entities=[],
            raw_text="我每次面试都很紧张",
        )
        score = _keyword_score(m, query)
        assert score > 0.0

    def test_score_capped_at_one(self):
        m = _mem(content="a" * 100)
        query = QueryTerms(
            keywords=["a"],
            entities=["a"],
            raw_text="a" * 100,
        )
        score = _keyword_score(m, query)
        assert score == 1.0


class TestTierPriority:
    """Signal 2: Tier + status boosting."""

    def test_core_active_max_boost(self):
        m = _mem(memory_tier="core", status="active")
        boost = _tier_boost(m)
        assert boost == 1.0

    def test_core_expired_reduced(self):
        m = _mem(memory_tier="core", status="expired")
        boost = _tier_boost(m)
        assert boost == 0.4

    def test_temporary_active_less_than_core(self):
        m = _mem(memory_tier="temporary", status="active")
        boost = _tier_boost(m)
        assert boost == 0.8

    def test_temporary_expired_minimal(self):
        m = _mem(memory_tier="temporary", status="expired")
        boost = _tier_boost(m)
        assert boost == pytest.approx(0.32)

    def test_unknown_tier_default(self):
        m = _mem(memory_tier="unknown", status="active")
        boost = _tier_boost(m)
        assert boost == 0.8

    def test_unknown_status_default(self):
        m = _mem(memory_tier="core", status="unknown")
        boost = _tier_boost(m)
        assert boost == 0.4


class TestRecencyFactor:
    """Signal 3: Recency-based scoring."""

    def test_very_recent_memory(self):
        m = _mem(
            updated_at=_NOW - timedelta(days=1),
            created_at=_NOW - timedelta(days=5),
        )
        score = _recency_factor(m, _NOW)
        assert score == 1.0

    def test_medium_recency(self):
        m = _mem(
            updated_at=_NOW - timedelta(days=15),
            created_at=_NOW - timedelta(days=20),
        )
        score = _recency_factor(m, _NOW)
        assert score == 0.7

    def test_old_memory(self):
        m = _mem(
            updated_at=_NOW - timedelta(days=60),
            created_at=_NOW - timedelta(days=90),
        )
        score = _recency_factor(m, _NOW)
        assert score == 0.4

    def test_exactly_7_days(self):
        m = _mem(
            updated_at=_NOW - timedelta(days=7),
            created_at=_NOW - timedelta(days=10),
        )
        score = _recency_factor(m, _NOW)
        assert score == 1.0

    def test_exactly_30_days(self):
        m = _mem(
            updated_at=_NOW - timedelta(days=30),
            created_at=_NOW - timedelta(days=35),
        )
        score = _recency_factor(m, _NOW)
        assert score == 0.7

    def test_no_datetime_returns_default(self):
        m = _mem(created_at=None, updated_at=None)
        score = _recency_factor(m, _NOW)
        assert score == 0.4

    def test_uses_updated_at_over_created_at(self):
        m = _mem(
            created_at=_NOW - timedelta(days=100),
            updated_at=_NOW - timedelta(days=1),
        )
        score = _recency_factor(m, _NOW)
        assert score == 1.0


class TestRound1Fusion:
    """Round 1: weighted fusion → Top 20 → post-filter."""

    def test_weighted_fusion(self):
        m = _mem(id="m1")
        scored = [(m, 0.8, 1.0, 1.0)]
        result = _round1_fusion(scored)
        expected = 0.8 * 0.45 + 1.0 * 0.30 + 1.0 * 0.25
        assert len(result) == 1
        assert result[0][1] == pytest.approx(expected)

    def test_min_relevance_filter(self):
        m1 = _mem(id="m1")
        m2 = _mem(id="m2")
        scored = [
            (m1, 0.0, 0.0, 0.0),
            (m2, 0.8, 1.0, 1.0),
        ]
        result = _round1_fusion(scored)
        assert len(result) == 1
        assert result[0][0].id == "m2"

    def test_top_20_limit(self):
        memories = [(_mem(id=f"m{i}"), 0.8, 1.0, 1.0) for i in range(30)]
        result = _round1_fusion(memories)
        assert len(result) == 20

    def test_sorted_by_score_descending(self):
        m1 = _mem(id="m1")
        m2 = _mem(id="m2")
        m3 = _mem(id="m3")
        scored = [
            (m1, 0.2, 0.5, 0.5),
            (m2, 0.8, 1.0, 1.0),
            (m3, 0.5, 0.7, 0.7),
        ]
        result = _round1_fusion(scored)
        assert result[0][0].id == "m2"
        assert result[1][0].id == "m3"
        assert result[2][0].id == "m1"

    def test_empty_input(self):
        result = _round1_fusion([])
        assert result == []


class TestRound2Rerank:
    """Round 2: type-priority re-rank, then split by tier."""

    def test_type_multiplier_applied(self):
        m1 = _mem(id="m1", memory_type="concern", memory_tier="core")
        m2 = _mem(id="m2", memory_type="identity", memory_tier="core")
        round1 = [(m1, 0.6), (m2, 0.6)]
        l3, l2 = _round2_rerank(round1, "ARRIVAL")
        assert len(l3) == 2
        assert l3[0][0].id == "m1"

    def test_separates_l2_and_l3(self):
        m1 = _mem(id="m1", memory_tier="core")
        m2 = _mem(id="m2", memory_tier="temporary")
        m3 = _mem(id="m3", memory_tier="core")
        m4 = _mem(id="m4", memory_tier="temporary")
        round1 = [(m1, 0.8), (m2, 0.7), (m3, 0.6), (m4, 0.5)]
        l3, l2 = _round2_rerank(round1, "ARRIVAL")
        assert len(l3) == 2
        assert len(l2) == 2
        assert l3[0][0].id == "m1"
        assert l2[0][0].id == "m2"

    def test_top_5_l3_limit(self):
        memories = [(_mem(id=f"m{i}", memory_tier="core"), 0.8) for i in range(10)]
        round1 = memories
        l3, l2 = _round2_rerank(round1, "ARRIVAL")
        assert len(l3) == 5

    def test_top_3_l2_limit(self):
        memories = [(_mem(id=f"m{i}", memory_tier="temporary"), 0.8) for i in range(10)]
        round1 = memories
        l3, l2 = _round2_rerank(round1, "ARRIVAL")
        assert len(l2) == 3

    def test_stage_aware_type_priority(self):
        m1 = _mem(id="m1", memory_type="concern", memory_tier="core")
        m2 = _mem(id="m2", memory_type="identity", memory_tier="core")
        round1 = [(m1, 0.5), (m2, 0.5)]
        l3, _ = _round2_rerank(round1, "EXPRESSION")
        assert l3[0][0].id == "m1"

    def test_growth_priority_in_growth_stage(self):
        m1 = _mem(id="m1", memory_type="growth", memory_tier="core")
        m2 = _mem(id="m2", memory_type="identity", memory_tier="core")
        round1 = [(m1, 0.5), (m2, 0.5)]
        l3, _ = _round2_rerank(round1, "GROWTH")
        assert l3[0][0].id == "m1"

    def test_default_stage_fallback(self):
        m1 = _mem(id="m1", memory_type="situation", memory_tier="core")
        m2 = _mem(id="m2", memory_type="concern", memory_tier="core")
        round1 = [(m1, 0.5), (m2, 0.5)]
        l3, _ = _round2_rerank(round1, "UNKNOWN_STAGE")
        assert l3[0][0].id == "m1"


class TestTokenEstimation:
    """Token estimation for budget enforcement."""

    def test_empty_text(self):
        assert estimate_tokens("") == 0

    def test_short_chinese_text(self):
        assert estimate_tokens("你好") == 1

    def test_medium_chinese_text(self):
        text = "用户担心找不到合适的工作方向"
        tokens = estimate_tokens(text)
        assert tokens == 7

    def test_long_text(self):
        text = "用户担心找不到合适的工作方向面试紧张父母压力求职焦虑职业规划"
        tokens = estimate_tokens(text)
        assert tokens == 15

    def test_english_text(self):
        tokens = estimate_tokens("Hello world")
        assert tokens == 5

    def test_mixed_text(self):
        tokens = estimate_tokens("我今天去面试了Google")
        assert tokens == 6


class TestBudgetEnforcement:
    """Token budget enforcement per tier."""

    def test_stays_within_budget(self):
        m1 = _mem(id="m1", content="短内容")
        m2 = _mem(id="m2", content="短内容")
        l3_injected, l2_injected = enforce_budget(
            [(m1, 0.8), (m2, 0.7)], [],
            l3_budget=400, l2_budget=300,
        )
        assert len(l3_injected) == 2

    def test_trims_excess_l3(self):
        long_text = "x" * 800
        m1 = _mem(id="m1", content=long_text)
        m2 = _mem(id="m2", content=long_text)
        l3_injected, _ = enforce_budget(
            [(m1, 0.8), (m2, 0.7)], [],
            l3_budget=400, l2_budget=300,
        )
        assert len(l3_injected) == 1

    def test_trims_excess_l2(self):
        long_text = "x" * 600
        m1 = _mem(id="m1", content=long_text)
        m2 = _mem(id="m2", content=long_text)
        _, l2_injected = enforce_budget(
            [], [(m1, 0.8), (m2, 0.7)],
            l3_budget=400, l2_budget=300,
        )
        assert len(l2_injected) == 1

    def test_preserves_at_least_one(self):
        long_text = "x" * 1000
        m1 = _mem(id="m1", content=long_text)
        l3_injected, l2_injected = enforce_budget(
            [(m1, 0.8)], [],
            l3_budget=100, l2_budget=100,
        )
        assert len(l3_injected) == 1
        assert len(l2_injected) == 0

    def test_returns_empty_when_no_input(self):
        l3_injected, l2_injected = enforce_budget([], [], 400, 300)
        assert l3_injected == []
        assert l2_injected == []


class TestMemoryRetriever:
    """Full retrieval pipeline tests."""

    def test_empty_memories_returns_empty(self):
        retriever = MemoryRetriever()
        result = retriever.retrieve("面试", [])
        assert result.l3_memories == []
        assert result.l2_memories == []
        assert result.l1_context == []
        assert result.previous_summary is None

    def test_separates_l2_and_l3(self):
        retriever = MemoryRetriever()
        memories = [
            _mem(id="l3-1", memory_tier="core", content="用户担心让父母失望"),
            _mem(id="l3-2", memory_tier="core", content="用户想找有意义的工作"),
            _mem(id="l2-1", memory_tier="temporary", content="用户本周有两个面试"),
            _mem(id="l2-2", memory_tier="temporary", content="用户考虑教育科技方向"),
        ]
        result = retriever.retrieve("面试", memories)
        assert len(result.l3_memories) <= 5
        assert len(result.l2_memories) <= 3
        l2_ids = [m.id for m in result.l2_memories]
        assert "l2-1" in l2_ids

    def test_ranks_by_relevance(self):
        retriever = MemoryRetriever()
        memories = [
            _mem(id="relevant-1", memory_tier="core",
                 content="用户对面试感到焦虑和紧张", importance=0.8),
            _mem(id="irrelevant-1", memory_tier="core",
                 content="用户喜欢在周末去爬山放松", importance=0.7),
            _mem(id="relevant-2", memory_tier="core",
                 content="用户在面试前总是失眠", importance=0.7),
            _mem(id="irrelevant-2", memory_tier="core",
                 content="用户最喜欢的颜色是蓝色", importance=0.5),
        ]
        result = retriever.retrieve("面试很紧张", memories)
        l3_ids = [m.id for m in result.l3_memories]
        assert l3_ids[0] in ("relevant-1", "relevant-2")

    def test_top_5_l3_top_3_l2(self):
        retriever = MemoryRetriever()
        memories = []
        for i in range(10):
            memories.append(_mem(
                id=f"l3-{i}", memory_tier="core",
                content=f"用户记忆 {i}",
            ))
            memories.append(_mem(
                id=f"l2-{i}", memory_tier="temporary",
                content=f"临时记忆 {i}",
            ))
        result = retriever.retrieve("用户", memories)
        assert len(result.l3_memories) <= 5
        assert len(result.l2_memories) <= 3

    def test_stage_affects_ranking(self):
        retriever = MemoryRetriever()
        memories = [
            _mem(id="concern-1", memory_type="concern", memory_tier="core",
                 content="用户担心面试表现"),
            _mem(id="identity-1", memory_type="identity", memory_tier="core",
                 content="用户认为自己不擅长面试"),
            _mem(id="situation-1", memory_type="situation", memory_tier="core",
                 content="用户即将参加面试"),
        ]
        result_arrival = retriever.retrieve("面试", memories, stage="ARRIVAL")
        result_expression = retriever.retrieve("面试", memories, stage="EXPRESSION")
        arrival_top = result_arrival.l3_memories[0].memory_type
        expression_top = result_expression.l3_memories[0].memory_type
        assert arrival_top in ("situation", "concern")
        assert expression_top == "concern"

    def test_uses_pre_extracted_query(self):
        retriever = MemoryRetriever()
        query = QueryTerms(
            keywords=["面试", "紧张"],
            entities=["用户"],
            raw_text="用户面试很紧张",
        )
        memories = [
            _mem(id="m1", content="用户面试时感到紧张"),
            _mem(id="m2", content="用户喜欢爬山"),
        ]
        result = retriever.retrieve("用户面试很紧张", memories, query=query)
        assert len(result.l3_memories) >= 1

    def test_empty_query_fallback(self):
        retriever = MemoryRetriever()
        memories = [_mem(id="m1", content="测试内容")]
        result = retriever.retrieve("", memories)
        assert len(result.l3_memories) == 0

    def test_expired_memories_have_lower_score(self):
        retriever = MemoryRetriever()
        memories = [
            _mem(id="active-1", memory_tier="temporary", status="active",
                 content="用户本周有面试"),
            _mem(id="expired-1", memory_tier="temporary", status="expired",
                 content="用户上周有面试"),
        ]
        result = retriever.retrieve("面试", memories)
        l2_ids = [m.id for m in result.l2_memories]
        if len(l2_ids) >= 2:
            assert l2_ids.index("active-1") < l2_ids.index("expired-1")

    def test_query_extractor_accessible(self):
        retriever = MemoryRetriever()
        assert isinstance(retriever.query_extractor, QueryExtractor)


class TestRetrievalWithMockMemories:
    """Retrieval tests using the full mock memory set."""

    def test_retrieval_with_mock_memories(self, mock_memories_fixture):
        retriever = MemoryRetriever()
        result = retriever.retrieve("面试很紧张", mock_memories_fixture)
        assert len(result.l3_memories) <= 5
        assert len(result.l2_memories) == 0

    def test_retrieval_for_concern(self, mock_memories_fixture):
        retriever = MemoryRetriever()
        result = retriever.retrieve("我担心让父母失望", mock_memories_fixture)
        assert len(result.l3_memories) >= 1

    def test_retrieval_for_identity(self, mock_memories_fixture):
        retriever = MemoryRetriever()
        result = retriever.retrieve("我是一个感性的人", mock_memories_fixture)
        assert len(result.l3_memories) >= 1

    def test_retrieval_for_goal(self, mock_memories_fixture):
        retriever = MemoryRetriever()
        result = retriever.retrieve("我想找有意义的工作", mock_memories_fixture)
        assert len(result.l3_memories) >= 1
