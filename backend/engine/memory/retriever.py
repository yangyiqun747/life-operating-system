"""Memory Retrieval Engine — Hybrid Retrieval v1 (§5.1–§5.4).

Stateless retriever with jieba tokenization, 3-signal scoring, weighted fusion,
type-priority re-ranking, and budget enforcement.

No database access. No LLM calls. Pure computation over in-memory data structures.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

from engine.memory.models import MemoryResult, RetrievalResult
from db.models.memory_constants import RETRIEVAL_STAGES

try:
    import jieba
    import jieba.analyse
    _JIEBA_AVAILABLE = True
except ImportError:
    _JIEBA_AVAILABLE = False


@dataclass(frozen=True)
class QueryTerms:
    """Extracted search terms from a user message (§5.1)."""
    keywords: list[str]
    entities: list[str]
    raw_text: str


_KEYWORD_WEIGHT = 0.45
_TIER_WEIGHT = 0.30
_RECENCY_WEIGHT = 0.25

_TIER_BOOST = {"core": 1.0, "temporary": 0.8}
_STATUS_BOOST = {"active": 1.0, "expired": 0.4}

_RECENCY_BUCKETS = [
    (7, 1.0),
    (30, 0.7),
    (float("inf"), 0.4),
]

_ROUND1_TOP = 20
_MIN_RELEVANCE = 0.15

_ROUND2_TOP_L3 = 5
_ROUND2_TOP_L2 = 3

_TYPE_PRIORITY: dict[str, dict[str, float]] = {
    "ARRIVAL": {
        "situation": 1.5, "concern": 1.3, "identity": 1.0,
    },
    "EXPRESSION": {
        "concern": 1.5, "situation": 1.3,
        "identity": 1.0, "pattern": 0.8,
    },
    "UNDERSTANDING": {
        "goal": 1.5, "value": 1.3,
        "identity": 1.0, "event": 0.8,
    },
    "REFLECTION": {
        "identity": 1.5, "pattern": 1.3,
        "event": 1.2, "growth": 1.5,
    },
    "GROWTH": {
        "growth": 1.5, "goal": 1.3,
        "value": 1.2, "identity": 1.0,
    },
    "RETURN": {
        "goal": 1.3, "concern": 1.2, "identity": 1.0,
    },
    "SAFETY": {
        "concern": 1.5, "situation": 1.3,
    },
}


class QueryExtractor:
    """jieba-based query term extraction (§5.1 Step 1)."""

    def extract(self, user_message: str) -> QueryTerms:
        """Extract keywords and entities from a user message.

        Args:
            user_message: Raw user message text (Chinese).

        Returns:
            QueryTerms with ranked keywords and detected entities.
        """
        if not user_message or not user_message.strip():
            return QueryTerms(keywords=[], entities=[], raw_text=user_message or "")

        if _JIEBA_AVAILABLE:
            keywords = jieba.analyse.extract_tags(
                user_message, topK=10, withWeight=False,
            )

            words = list(jieba.cut(user_message))
            entities = [w for w in words if len(w) >= 2 and w not in keywords]
            seen = set()
            entities = [e for e in entities if not (e in seen or seen.add(e))]

            return QueryTerms(
                keywords=keywords,
                entities=entities[:8],
                raw_text=user_message,
            )
        else:
            tokens = user_message.split()
            keywords = tokens[:10]
            entities = [t for t in tokens if len(t) >= 2 and t not in keywords][:8]
            return QueryTerms(
                keywords=keywords,
                entities=entities,
                raw_text=user_message,
            )


def _keyword_score(memory: MemoryResult, query: QueryTerms) -> float:
    """Score memory relevance based on keyword overlap (§6.3).

    Returns 0.0–1.0 where 1.0 = exact content match.
    """
    content_lower = memory.content.lower()
    source_lower = (memory.source_text or "").lower()

    if not query.keywords and not query.entities and not query.raw_text.strip():
        return 0.5

    score = 0.0

    if _JIEBA_AVAILABLE and query.keywords:
        content_tokens = set(jieba.cut(content_lower))
        keyword_set = set(k.lower() for k in query.keywords)
        matched = keyword_set & content_tokens
        if matched:
            token_score = 0.4 + 0.4 * (len(matched) / len(keyword_set))
            score = max(score, token_score)
    elif query.keywords:
        content_tokens = set(content_lower.split())
        keyword_set = set(k.lower() for k in query.keywords)
        matched = keyword_set & content_tokens
        if matched:
            token_score = 0.4 + 0.4 * (len(matched) / len(keyword_set))
            score = max(score, token_score)

    entity_set = set(e.lower() for e in query.entities)
    for entity in entity_set:
        if entity in content_lower:
            score = max(score, 0.5 + 0.3 * (len(entity) / max(len(content_lower), 1)))

    raw_lower = query.raw_text.lower().strip()
    if raw_lower and raw_lower in content_lower:
        ratio = len(raw_lower) / max(len(content_lower), 1)
        score = max(score, 0.5 + 0.5 * ratio)

    if source_lower and raw_lower and raw_lower in source_lower:
        source_score = 0.3 + 0.3 * (len(raw_lower) / max(len(source_lower), 1))
        score = max(score, source_score * 0.8)

    return min(score, 1.0)


def _tier_boost(memory: MemoryResult) -> float:
    """Compute tier + status priority boost (§6.4)."""
    return _TIER_BOOST.get(memory.memory_tier, 0.8) * _STATUS_BOOST.get(memory.status, 0.4)


def _recency_factor(memory: MemoryResult, now: datetime) -> float:
    """Compute recency factor based on last update time (§6.5)."""
    updated = memory.updated_at or memory.created_at
    if updated is None:
        return 0.4
    if updated.tzinfo is None and now.tzinfo is not None:
        updated = updated.replace(tzinfo=timezone.utc)
    elif updated.tzinfo is not None and now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    delta_days = (now - updated).days
    for threshold, factor in _RECENCY_BUCKETS:
        if delta_days <= threshold:
            return factor
    return 0.4


def _round1_fusion(
    memories: list[tuple[MemoryResult, float, float, float]],
) -> list[tuple[MemoryResult, float]]:
    """Round 1: weighted fusion → Top 20 → post-filter (§7)."""
    scored = []
    for mem, keyword, tier, recency in memories:
        combined = keyword * _KEYWORD_WEIGHT + tier * _TIER_WEIGHT + recency * _RECENCY_WEIGHT
        if combined >= _MIN_RELEVANCE:
            scored.append((mem, combined))

    scored.sort(key=lambda x: x[1], reverse=True)
    return scored[:_ROUND1_TOP]


def _round2_rerank(
    round1: list[tuple[MemoryResult, float]],
    stage: str,
) -> tuple[list[tuple[MemoryResult, float]], list[tuple[MemoryResult, float]]]:
    """Round 2: type-priority re-rank, then split by tier (§8)."""
    multipliers = _TYPE_PRIORITY.get(stage, _TYPE_PRIORITY["ARRIVAL"])

    reranked = []
    for mem, base in round1:
        type_mult = multipliers.get(mem.memory_type, 1.0)
        final = base * type_mult
        reranked.append((mem, final))

    reranked.sort(key=lambda x: x[1], reverse=True)

    l3 = [(m, s) for m, s in reranked if m.memory_tier == "core"][:_ROUND2_TOP_L3]
    l2 = [(m, s) for m, s in reranked if m.memory_tier == "temporary"][:_ROUND2_TOP_L2]

    return l3, l2


def estimate_tokens(text: str) -> int:
    """Estimate token count for a memory content string (§9.2).

    Chinese: ~1.5 characters per token.
    English: ~4 characters per token.
    We use a blended estimate: len(text) / 2.0 for mixed Chinese-English.
    """
    if not text:
        return 0
    return max(1, int(len(text) / 2.0))


def enforce_budget(
    l3_memories: list[tuple[MemoryResult, float]],
    l2_memories: list[tuple[MemoryResult, float]],
    l3_budget: int = 400,
    l2_budget: int = 300,
) -> tuple[list[MemoryResult], list[MemoryResult]]:
    """Trim memories to fit within per-tier token budgets (§9.3).

    Memories are pre-sorted by score (descending). Trimming removes
    the lowest-score memory first. Guarantees at least 1 memory
    retained per tier if the first memory fits within budget.
    """
    l3_result = []
    l3_tokens = 0
    for mem, score in l3_memories:
        est = estimate_tokens(mem.content)
        if l3_tokens + est <= l3_budget or not l3_result:
            l3_result.append(mem)
            l3_tokens += est
        else:
            break

    l2_result = []
    l2_tokens = 0
    for mem, score in l2_memories:
        est = estimate_tokens(mem.content)
        if l2_tokens + est <= l2_budget or not l2_result:
            l2_result.append(mem)
            l2_tokens += est
        else:
            break

    return l3_result, l2_result


class MemoryRetriever:
    """Stateless hybrid memory retriever (§5.1–§5.4).

    Takes pre-loaded MemoryResult objects + query terms + conversation stage,
    returns ranked, budget-aware RetrievalResult.

    This class has NO database access. It is pure computation over
    in-memory data structures. All I/O happens in MemoryManagerAgent.
    """

    def __init__(self):
        self._query_extractor = QueryExtractor()

    def retrieve(
        self,
        user_message: str,
        memories: list[MemoryResult],
        *,
        query: QueryTerms | None = None,
        stage: str = "ARRIVAL",
    ) -> RetrievalResult:
        """Rank and return memories relevant to user_message.

        Args:
            user_message: Raw user message text.
            memories: All eligible MemoryResult objects (pre-filtered,
                pre-loaded from DB by the caller).
            query: Pre-extracted QueryTerms. If None, extracted from
                user_message internally.
            stage: Conversation stage for type-priority re-rank.
                One of RETRIEVAL_STAGES. Default: "ARRIVAL".

        Returns:
            RetrievalResult with ranked l3_memories, l2_memories.
            l1_context and previous_summary are empty (PR-4 concern).
        """
        if not memories:
            return RetrievalResult(l3_memories=[], l2_memories=[], l1_context=[], previous_summary=None)

        if query is None:
            query = self._query_extractor.extract(user_message)

        if not query.keywords and not query.entities and not query.raw_text.strip():
            return RetrievalResult(l3_memories=[], l2_memories=[], l1_context=[], previous_summary=None)

        now = datetime.now(timezone.utc)

        scored_memories = []
        for mem in memories:
            keyword = _keyword_score(mem, query)
            tier = _tier_boost(mem)
            recency = _recency_factor(mem, now)
            scored_memories.append((mem, keyword, tier, recency))

        round1 = _round1_fusion(scored_memories)

        if not round1:
            return RetrievalResult(l3_memories=[], l2_memories=[], l1_context=[], previous_summary=None)

        l3_scored, l2_scored = _round2_rerank(round1, stage)

        return RetrievalResult(
            l3_memories=[m for m, _ in l3_scored],
            l2_memories=[m for m, _ in l2_scored],
            l1_context=[],
            previous_summary=None,
        )

    @property
    def query_extractor(self) -> QueryExtractor:
        return self._query_extractor
