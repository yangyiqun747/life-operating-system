# Sprint 5.2 PR-3 — Retrieval Engine Engineering Specification

**Status:** FROZEN — Engineering Specification
**Author:** CTO / Design Authority
**Date:** 2026-07-25
**Sprint:** Sprint 5.2 — Real Memory Layer
**Depends On:** PR-1 (Memory Models) ✅ APPROVED · PR-2 (Storage Layer) ✅ APPROVED
**Spec Basis:** [08_MEMORY_SYSTEM_DESIGN.md §5](../architecture/08_MEMORY_SYSTEM_DESIGN.md) — Frozen Architecture Specification
**Est. Hours:** 10h

---

## Objective

Implement the Memory Retrieval Engine — the Hybrid Retrieval v1 pipeline that finds, ranks, and budget-filters memories for a user message. PR-3 is the **pure retrieval layer**: keyword extraction, 3-signal weighted scoring, type-priority re-ranking, and token budget enforcement. It contains ZERO LLM calls, ZERO extraction logic, ZERO Hope Engine integration, ZERO Prompt Builder changes, and ZERO API modifications.

The existing `backend/engine/memory/retriever.py` (created during Sprint 5.1 prototyping) contains a basic substring-matching retriever. It must be **enhanced** with jieba tokenization, production-grade scoring, proper filtering, and budget enforcement. The existing `backend/engine/memory/agent.py` (MemoryManagerAgent) must be **updated** to wire the full retrieval pipeline: MemoryService → Retriever → Budget → Log.

---

## Table of Contents

1. [Starting State — What Exists Today](#1-starting-state--what-exists-today)
2. [Scope Boundaries](#2-scope-boundaries)
3. [Exact File Changes](#3-exact-file-changes)
4. [Retrieval Architecture](#4-retrieval-architecture)
5. [Step 1 — Query Extraction](#5-step-1--query-extraction)
6. [Step 2 — Candidate Retrieval (3 Signals)](#6-step-2--candidate-retrieval-3-signals)
7. [Step 3 — Round 1 Weighted Fusion](#7-step-3--round-1-weighted-fusion)
8. [Step 4 — Round 2 Type-Priority Re-Rank](#8-step-4--round-2-type-priority-re-rank)
9. [Step 5 — Budget Enforcement](#9-step-5--budget-enforcement)
10. [Filtering Rules](#10-filtering-rules)
11. [MemoryRetriever Interface](#11-memoryretriever-interface)
12. [MemoryManagerAgent — Orchestrator](#12-memorymanageragent--orchestrator)
13. [Retrieval Logging Integration](#13-retrieval-logging-integration)
14. [Dependency Direction](#14-dependency-direction)
15. [Configuration Reference](#15-configuration-reference)
16. [Acceptance Criteria](#16-acceptance-criteria)
17. [Required Tests](#17-required-tests)
18. [CQE Gate — M1 + M2 Validation](#18-cqe-gate--m1--m2-validation)
19. [Explicit Out-of-Scope Items](#19-explicit-out-of-scope-items)
20. [Frozen Architecture Constraints](#20-frozen-architecture-constraints)

---

## 1. Starting State — What Exists Today

### 1.1 `backend/engine/memory/retriever.py` (EXISTS — MUST BE ENHANCED)

The current file was created during Sprint 5.1 prototyping. It contains a working but simplified retriever:

| Aspect | Sprint 5.1 Prototype | PR-3 Requirement |
|--------|---------------------|-------------------|
| **Tokenization** | Whitespace `.split()` | jieba tokenization (Chinese text) |
| **Keyword match** | Substring + token overlap | jieba token overlap + substring |
| **Signal weights** | ✅ 0.45 / 0.30 / 0.25 | Unchanged (frozen) |
| **Tier boosts** | ✅ L3 ×1.0, L2 ×0.8 | Unchanged (frozen) |
| **Recency buckets** | ✅ ≤7d / 7-30d / >30d | Unchanged (frozen) |
| **Type-priority table** | ✅ All 6 stages | Needs RETURN stage verification |
| **Round 1 top-N** | 20 | 20 (frozen) |
| **Round 2 top-N** | L3=5, L2=3 | L3=5, L2=3 (frozen) |
| **Query extraction** | ❌ Missing — raw message used | jieba TF-IDF keyword extraction |
| **Budget enforcement** | ❌ Missing | Token counting + tier trimming |
| **Exclusion filters** | ❌ Not applied in retriever | Filter before scoring |
| **Post-filter** | ❌ No minimum relevance | combined_score ≥ 0.15 |
| **Match reasons** | ❌ Not tracked | Per-memory match reason strings |

### 1.2 `backend/engine/memory/agent.py` (EXISTS — MUST BE UPDATED)

The current MemoryManagerAgent has a `retrieve()` method that delegates directly to `MemoryRetriever.retrieve()`. It does NOT:
- Load memories from the database (expects caller to pass `list[MemoryResult]`)
- Apply exclusion filters
- Enforce budget
- Log retrieval events

PR-3 must add a full `retrieve()` pipeline that wires MemoryService → MemoryRetriever → Budget → RetrievalLog.

### 1.3 Other Existing Artifacts

| Artifact | File | Status |
|----------|------|--------|
| MemoryService | `backend/services/memory_service.py` | ✅ PR-2 verified — `list_memories()` + `log_retrieval()` + `count_by_tier()` available |
| Memory Models (ORM) | `backend/db/models/memory.py` | ✅ PR-1 verified — all columns present |
| Memory Constants | `backend/db/models/memory_constants.py` | ✅ PR-1 verified — RETRIEVAL_STAGES, type lists available |
| Domain Dataclasses | `backend/engine/memory/models.py` | ✅ PR-1 verified — `MemoryResult`, `RetrievalResult`, `RetrievalLogEntry` |
| Config Settings | `backend/config/settings.py` | ✅ Budget settings + count caps present |
| DB Session Factory | `backend/db/session.py` | ✅ `async_session_factory` pattern |
| Extractor (stub) | `backend/engine/memory/extractor.py` | ✅ Stub — PR-4 scope |
| Evaluator (stub) | `backend/engine/memory/evaluator.py` | ✅ Stub — PR-4 scope |
| Summarizer (stub) | `backend/engine/memory/summarizer.py` | ✅ Stub — PR-4 scope |
| Test Conftest | `backend/tests/test_services/conftest.py` | ✅ PR-2 verified — in-memory SQLite pattern |

---

## 2. Scope Boundaries

### 2.1 What PR-3 DOES

```
┌─────────────────────────────────────────────────────────────────┐
│                     PR-3 RETRIEVAL ENGINE                        │
│                                                                 │
│  ✅ Query Extraction                                             │
│     · jieba tokenization + keyword extraction                   │
│     · Query term normalization (Chinese-aware)                  │
│                                                                 │
│  ✅ Candidate Retrieval                                          │
│     · Signal 1: Keyword Match (×0.45) — jieba token overlap    │
│     · Signal 2: Tier Priority (×0.30) — L3/L2/status boosts    │
│     · Signal 3: Recency Factor (×0.25) — 3 time buckets        │
│                                                                 │
│  ✅ Round 1 — Weighted Fusion → Top 20                          │
│     · combined_score = keyword×0.45 + tier×0.30 + recency×0.25 │
│                                                                 │
│  ✅ Round 2 — Type-Priority Re-Rank → Top 5-8                   │
│     · Stage-aware type multipliers (6 conversation stages)     │
│     · L3 ≤ 5 results, L2 ≤ 3 results                           │
│                                                                 │
│  ✅ Budget Enforcement                                           │
│     · Token counting per memory content                         │
│     · L3 ≤ 400 tokens, L2 ≤ 300 tokens                         │
│     · Tier-level trimming when over budget                      │
│                                                                 │
│  ✅ Filtering Rules                                              │
│     · Pre-retrieval: exclude unapproved/deleted/archived/...    │
│     · Post-retrieval: minimum relevance ≥ 0.15                  │
│                                                                 │
│  ✅ MemoryManagerAgent.retrieve() — orchestrator                 │
│     · Loads memories via MemoryService                          │
│     · Calls MemoryRetriever → enforces budget → logs            │
│                                                                 │
│  ✅ Retrieval Logging                                            │
│     · Calls MemoryService.log_retrieval() with before/after     │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

### 2.2 What PR-3 DOES NOT

```
┌─────────────────────────────────────────────────────────────────┐
│                     OUT OF SCOPE — PR-3                          │
│                                                                 │
│  ❌ L1 Context Extraction (LLM call — PR-4 scope)               │
│  ❌ L2 Temporary Extraction (LLM call — PR-4 scope)             │
│  ❌ L3 Candidate Extraction (LLM call — PR-4 scope)             │
│  ❌ Session Summarization (LLM call — PR-4 scope)               │
│  ❌ Hope Engine Coordinator integration (PR-4 scope)             │
│  ❌ Prompt Builder modifications (PR-4 scope)                    │
│  ❌ ConversationService changes (PR-4 scope)                     │
│  ❌ API endpoints (PR-5 scope)                                   │
│  ❌ Database schema changes (frozen since PR-1)                  │
│  ❌ Config setting additions (all settings exist from PR-1)      │
│  ❌ Frontend changes                                            │
│  ❌ LLM provider calls of any kind                               │
│  ❌ CQE evaluation runner changes (DM-6 boundary)               │
│  ❌ retrieval_count incrementing (PR-4 — engine integration)    │
│  ❌ Importance recalculation (PR-4 — maintenance scheduler)     │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

### 2.3 Scope Boundary Diagram

```
                    PR-3 Boundary
                    ╔══════════════════════╗
                    ║                      ║
  MemoryService ────╢──→ MemoryManagerAgent.retrieve()
  (list_memories,   ║      │
   log_retrieval)   ║      ├──→ Query Extraction (jieba)
                    ║      ├──→ Filtering (exclusions)
                    ║      ├──→ MemoryRetriever.retrieve()
                    ║      │     ├── Signal 1: Keyword
                    ║      │     ├── Signal 2: Tier
                    ║      │     ├── Signal 3: Recency
                    ║      │     ├── Round 1: Fusion → Top 20
                    ║      │     └── Round 2: Re-Rank → Top 5-8
                    ║      ├──→ Budget Enforcement
                    ║      └──→ Log Retrieval
                    ║                      │
                    ║                  RetrievalResult
                    ╚══════════════════════╝
                              │
                    ┌─────────┴─────────┐
                    │  PR-4 Consumer:   │
                    │  Hope Engine      │
                    │  Coordinator      │
                    └───────────────────┘
```

---

## 3. Exact File Changes

### 3.1 Summary

| Action | Count | Files |
|--------|-------|-------|
| **REWRITE** | 2 | `retriever.py`, `agent.py` |
| **MODIFY** | 1 | `__init__.py` |
| **VERIFY-ONLY** | 13 | All other files |

### 3.2 REWRITE — `backend/engine/memory/retriever.py`

**Current state:** Sprint 5.1 prototype — whitespace tokenization, no query extraction, no match reasons, no post-filter.

**Target state:** Production Hybrid Retrieval v1 per §5.1–§5.4. jieba tokenization, query extraction, 3-signal scoring, match reason tracking, minimum relevance post-filter.

### 3.3 REWRITE — `backend/engine/memory/agent.py`

**Current state:** Sprint 5.1 prototype — `retrieve()` delegates to MemoryRetriever but doesn't load from DB, filter, budget, or log.

**Target state:** Full `retrieve()` pipeline orchestrating MemoryService → MemoryRetriever → Budget → Log. Extraction methods (`extract_l1`, `extract_l2_candidates`, `extract_l3_candidates`, `summarize_session`) remain as stubs (PR-4 scope).

### 3.4 MODIFY — `backend/engine/memory/__init__.py`

**Current state:** Exports all 6 symbols including extraction/summarization stubs.

**Target state:** Add new public symbols if any (e.g., budget constants, query extractor). Verify existing exports still resolve.

### 3.5 VERIFY-ONLY Files

| File | Why Untouched |
|------|---------------|
| `backend/services/memory_service.py` | PR-2 storage layer — provides `list_memories()`, `log_retrieval()`, `count_by_tier()` |
| `backend/db/models/memory.py` | PR-1 model — all columns frozen |
| `backend/db/models/memory_constants.py` | PR-1 constants — RETRIEVAL_STAGES, type lists frozen |
| `backend/db/models/memory_retrieval_log.py` | PR-1 model — 13 columns frozen |
| `backend/db/models/__init__.py` | PR-1 registration — all models registered |
| `backend/config/settings.py` | PR-1 settings — budget + count caps all present |
| `backend/engine/memory/models.py` | PR-1 dataclasses — `MemoryResult`, `RetrievalResult` frozen |
| `backend/engine/memory/extractor.py` | PR-4 scope — stub unchanged |
| `backend/engine/memory/evaluator.py` | PR-4 scope — stub unchanged |
| `backend/engine/memory/summarizer.py` | PR-4 scope — stub unchanged |
| `backend/engine/coordinator.py` | PR-4 scope — no Hope Engine integration |
| `backend/engine/prompt/builder.py` | PR-4 scope — no Prompt Builder changes |
| `backend/api/*` | PR-5 scope — no API changes |

---

## 4. Retrieval Architecture

### 4.1 Pipeline Overview

```
User Message
     │
     ▼
┌─────────────────────────────────────────────┐
│  STEP 1: QUERY EXTRACTION                    │
│                                              │
│  Input: user_message (raw text)              │
│  Method: jieba.cut() + TF-IDF keyword rank  │
│  Output: QueryTerms (keywords + entities)    │
│  Latency target: < 10ms                      │
└──────────────────────┬──────────────────────┘
                       │
                       ▼
┌─────────────────────────────────────────────┐
│  STEP 2: CANDIDATE RETRIEVAL                 │
│                                              │
│  Load all eligible memories from DB via      │
│  MemoryService.list_memories().              │
│                                              │
│  Apply EXCLUSION FILTERS (§10):              │
│    ✗ user_approved = False                   │
│    ✗ deleted_at IS NOT NULL                  │
│    ✗ status = archived / superseded / rejected│
│    ✗ user_id != current_user_id              │
│                                              │
│  Compute 3 signals for each memory:          │
│    SIGNAL 1: Keyword Match (×0.45)           │
│    SIGNAL 2: Tier Priority  (×0.30)           │
│    SIGNAL 3: Recency Factor  (×0.25)          │
└──────────────────────┬──────────────────────┘
                       │
                       ▼
┌─────────────────────────────────────────────┐
│  STEP 3: ROUND 1 — Weighted Fusion           │
│                                              │
│  combined_score =                             │
│    keyword_score  × 0.45 +                   │
│    tier_boost     × 0.30 +                   │
│    recency_factor × 0.25                     │
│                                              │
│  Sort descending → Top 20                    │
│  Post-filter: combined_score ≥ 0.15          │
└──────────────────────┬──────────────────────┘
                       │
                       ▼
┌─────────────────────────────────────────────┐
│  STEP 4: ROUND 2 — Type-Priority Re-Rank     │
│                                              │
│  final_score = combined_score × type_mult    │
│                                              │
│  Type multipliers vary by conversation stage │
│  Sort descending → L3 Top 5, L2 Top 3       │
└──────────────────────┬──────────────────────┘
                       │
                       ▼
┌─────────────────────────────────────────────┐
│  STEP 5: BUDGET ENFORCEMENT                  │
│                                              │
│  Token budget by tier:                       │
│    L3 Core:     ≤ 400 tokens                 │
│    L2 Temporary: ≤ 300 tokens                │
│    TOTAL:       ≤ 700 tokens (L2+L3)         │
│                                              │
│  Over-budget strategy:                       │
│    1. Trim lowest-score L3 first             │
│    2. Trim lowest-score L2 first             │
│    3. Ensure ≥ 1 memory retained if any      │
└──────────────────────┬──────────────────────┘
                       │
                       ▼
              ┌─────────────────┐
              │  LOG RETRIEVAL   │
              │  (before/after)  │
              └────────┬────────┘
                       │
                       ▼
                 RetrievalResult
```

### 4.2 Key Design Decisions

| Decision | Rationale |
|----------|-----------|
| **Stateless retriever** | MemoryRetriever receives data, doesn't fetch it. Testable with pure data. |
| **Agent as orchestrator** | MemoryManagerAgent wires DB load → rank → budget → log. Retriever stays pure. |
| **jieba over whitespace** | Chinese text has no spaces. jieba is the standard Chinese tokenizer. Required by architecture doc §5.1. |
| **Separate L2/L3 ranking** | Each tier is ranked independently, then recombined at budget enforcement. Prevents L2 from crowding out L3. |
| **Before/after logging** | `l3_retrieved_all` (pre-budget) vs `l3_injected` (post-budget) enables M1/M2 debugging. |
| **No retrieval_count in PR-3** | Incrementing `retrieval_count` requires knowing which memories were actually injected into the prompt (PR-4 concern). PR-3 tracks this in the retrieval log only. |

---

## 5. Step 1 — Query Extraction

### 5.1 Interface

```python
@dataclass(frozen=True)
class QueryTerms:
    """Extracted search terms from a user message."""
    keywords: list[str]       # Top-N jieba tokens, deduplicated
    entities: list[str]       # Multi-character nouns (length ≥ 2)
    raw_text: str             # Original message (for substring matching)
```

### 5.2 Implementation

```python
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

        # 1. jieba tokenization with TF-IDF weighting
        import jieba
        import jieba.analyse
        keywords = jieba.analyse.extract_tags(
            user_message, topK=10, withWeight=False,
        )

        # 2. Entity extraction: multi-character nouns
        words = list(jieba.cut(user_message))
        entities = [w for w in words if len(w) >= 2 and w not in keywords]
        # Deduplicate while preserving order
        seen = set()
        entities = [e for e in entities if not (e in seen or seen.add(e))]

        return QueryTerms(
            keywords=keywords,
            entities=entities[:8],
            raw_text=user_message,
        )
```

### 5.3 Tokenization Rules

| Rule | Purpose |
|------|---------|
| Use `jieba.analyse.extract_tags` with `topK=10` | TF-IDF weighted keyword extraction |
| Multi-character nouns (len ≥ 2) become entities | Catches names, places, concepts |
| Deduplicate keywords and entities separately | Avoid scoring bias from repeated terms |
| Preserve `raw_text` on QueryTerms | Fallback substring matching uses original text |
| Empty message → empty keywords, empty entities, raw_text preserved | Graceful degradation |

### 5.4 jieba Dependency

Add to `backend/requirements.txt`:
```
jieba==0.42.1
```

---

## 6. Step 2 — Candidate Retrieval (3 Signals)

### 6.1 Memory Loading

The MemoryManagerAgent loads eligible memories via `MemoryService.list_memories()`:

```python
# Load all active L2 + L3 for the user
l3_memories = await memory_service.list_memories(
    user_id=user_id, tier="core", status="active", limit=200,
)
l2_memories = await memory_service.list_memories(
    user_id=user_id, tier="temporary", status="active", limit=200,
)
# Also load expired L2 (×0.3 retrieval weight)
expired_l2 = await memory_service.list_memories(
    user_id=user_id, tier="temporary", status="expired", limit=50,
)
```

### 6.2 ORM → Domain Conversion

```python
def _to_memory_result(row: dict) -> MemoryResult:
    """Convert MemoryService dict to MemoryResult dataclass."""
    return MemoryResult(
        id=row["id"],
        content=row["content"],
        memory_type=row["memory_type"],
        memory_tier=row["memory_tier"],
        importance=row["importance"],
        confidence=row["confidence"],
        status=row["status"],
        source_text=row.get("source_text"),
        source_session_ids=row.get("source_session_ids") or [],
        created_at=row.get("created_at"),
        updated_at=row.get("updated_at"),
    )
```

### 6.3 Signal 1 — Keyword Match (×0.45)

**Weight:** 0.45 (frozen)

**Method:** jieba token overlap + substring matching against `memory.content` and `memory.source_text`.

```python
def _keyword_score(memory: MemoryResult, query: QueryTerms) -> float:
    """Score memory relevance based on keyword overlap.

    Returns 0.0–1.0 where 1.0 = exact content match.
    """
    content_lower = memory.content.lower()
    source_lower = (memory.source_text or "").lower()

    # Short-circuit: empty query → neutral score
    if not query.keywords and not query.entities and not query.raw_text.strip():
        return 0.5

    score = 0.0
    match_reasons: list[str] = []

    # Layer 1: jieba keyword overlap (primary)
    if query.keywords:
        content_tokens = set(jieba.cut(content_lower))
        keyword_set = set(k.lower() for k in query.keywords)
        matched = keyword_set & content_tokens
        if matched:
            token_score = 0.4 + 0.4 * (len(matched) / len(keyword_set))
            score = max(score, token_score)
            for kw in matched:
                match_reasons.append(f"keyword:{kw}")

    # Layer 2: entity overlap (secondary)
    if query.entities:
        entity_set = set(e.lower() for e in query.entities)
        for entity in entity_set:
            if entity in content_lower:
                score = max(score, 0.5 + 0.3 * (len(entity) / max(len(content_lower), 1)))
                match_reasons.append(f"entity:{entity}")

    # Layer 3: raw substring fallback
    raw_lower = query.raw_text.lower().strip()
    if raw_lower and raw_lower in content_lower:
        ratio = len(raw_lower) / max(len(content_lower), 1)
        score = max(score, 0.5 + 0.5 * ratio)
        match_reasons.append("substring:content")

    # Layer 4: source_text match (lower weight, ×0.8)
    if source_lower and raw_lower and raw_lower in source_lower:
        source_score = 0.3 + 0.3 * (len(raw_lower) / max(len(source_lower), 1))
        score = max(score, source_score * 0.8)
        match_reasons.append("substring:source")

    return min(score, 1.0)
```

### 6.4 Signal 2 — Tier Priority (×0.30)

**Weight:** 0.30 (frozen)

| Tier | Status | Boost |
|------|--------|-------|
| core (L3) | active | 1.0 × 1.0 = **1.00** |
| core (L3) | expired | 1.0 × 0.4 = **0.40** |
| temporary (L2) | active | 0.8 × 1.0 = **0.80** |
| temporary (L2) | expired | 0.8 × 0.4 = **0.32** |

```python
_TIER_BOOST = {"core": 1.0, "temporary": 0.8}
_STATUS_BOOST = {"active": 1.0, "expired": 0.4}

def _tier_boost(memory: MemoryResult) -> float:
    return _TIER_BOOST.get(memory.memory_tier, 0.8) * _STATUS_BOOST.get(memory.status, 0.4)
```

### 6.5 Signal 3 — Recency Factor (×0.25)

**Weight:** 0.25 (frozen)

| Last Updated | Factor |
|-------------|--------|
| ≤ 7 days | **1.0** |
| 7–30 days | **0.7** |
| > 30 days | **0.4** |
| No timestamp | **0.4** (safe default) |

```python
_RECENCY_BUCKETS = [
    (7, 1.0),
    (30, 0.7),
    (float("inf"), 0.4),
]

def _recency_factor(memory: MemoryResult, now: datetime) -> float:
    updated = memory.updated_at or memory.created_at
    if updated is None:
        return 0.4
    delta_days = (now - updated).days
    for threshold, factor in _RECENCY_BUCKETS:
        if delta_days <= threshold:
            return factor
    return 0.4
```

---

## 7. Step 3 — Round 1 Weighted Fusion

### 7.1 Formula

```
combined_score = keyword_score × 0.45 + tier_boost × 0.30 + recency_factor × 0.25
```

### 7.2 Top-20 Selection

1. Compute `combined_score` for every eligible memory
2. Sort descending by `combined_score`
3. Take top 20
4. Apply post-filter: `combined_score ≥ 0.15` — discard below threshold

### 7.3 Implementation

```python
_ROUND1_TOP = 20
_MIN_RELEVANCE = 0.15

def _round1_fusion(
    memories: list[tuple[MemoryResult, float, float, float]],
) -> list[tuple[MemoryResult, float]]:
    """Round 1: weighted fusion → Top 20 → post-filter."""
    scored = []
    for mem, keyword, tier, recency in memories:
        combined = keyword * 0.45 + tier * 0.30 + recency * 0.25
        if combined >= _MIN_RELEVANCE:
            scored.append((mem, combined))

    scored.sort(key=lambda x: x[1], reverse=True)
    return scored[:_ROUND1_TOP]
```

---

## 8. Step 4 — Round 2 Type-Priority Re-Rank

### 8.1 Conversation Stage Multipliers

Per architecture doc §5.1 Step 4 (frozen):

| Stage | Boosted Types | Multipliers |
|-------|---------------|-------------|
| **ARRIVAL** | situation ×1.5, concern ×1.3, identity ×1.0 | Default when no state available |
| **EXPRESSION** | concern ×1.5, situation ×1.3, identity ×1.0, pattern ×0.8 | User is sharing/venting |
| **UNDERSTANDING** | goal ×1.5, value ×1.3, identity ×1.0, event ×0.8 | User is exploring/analyzing |
| **REFLECTION** | identity ×1.5, pattern ×1.3, event ×1.2, growth ×1.5 | User is looking back |
| **GROWTH** | growth ×1.5, goal ×1.3, value ×1.2, identity ×1.0 | User is making decisions |
| **RETURN** | goal ×1.3, concern ×1.2, identity ×1.0 | User returns after absence |
| **SAFETY** | concern ×1.5, situation ×1.3 | Safety-critical moments |

**Default multiplier:** 1.0 for any type not explicitly listed in the stage.

### 8.2 Re-Rank Algorithm

```python
_ROUND2_TOP_L3 = 5
_ROUND2_TOP_L2 = 3

def _round2_rerank(
    round1: list[tuple[MemoryResult, float]],
    stage: str,
) -> tuple[list[tuple[MemoryResult, float]], list[tuple[MemoryResult, float]]]:
    """Round 2: type-priority re-rank, then split by tier."""
    multipliers = _TYPE_PRIORITY.get(stage, _TYPE_PRIORITY["ARRIVAL"])

    reranked = []
    for mem, base in round1:
        type_mult = multipliers.get(mem.memory_type, 1.0)
        final = base * type_mult
        reranked.append((mem, final))

    reranked.sort(key=lambda x: x[1], reverse=True)

    # Split by tier, take top-N per tier
    l3 = [(m, s) for m, s in reranked if m.memory_tier == "core"][:_ROUND2_TOP_L3]
    l2 = [(m, s) for m, s in reranked if m.memory_tier == "temporary"][:_ROUND2_TOP_L2]

    return l3, l2
```

### 8.3 Type-Priority Table (Frozen)

```python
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
```

---

## 9. Step 5 — Budget Enforcement

### 9.1 Token Budgets

Per architecture doc §5.4 + `config/settings.py`:

| Tier | Max Count | Max Tokens | Setting |
|------|-----------|------------|---------|
| **L3 Core** | 5 | 400 | `MEMORY_INJECTION_BUDGET_L3` |
| **L2 Temporary** | 3 | 300 | `MEMORY_INJECTION_BUDGET_L2` |
| **L1 Context** | N/A (PR-4) | 200 | `MEMORY_INJECTION_BUDGET_L1` |
| **Combined** | 8 | 700 (L2+L3) | — |

### 9.2 Token Counting

Simple character-based estimation (Chinese text):

```python
def estimate_tokens(text: str) -> int:
    """Estimate token count for a memory content string.

    Chinese: ~1.5 characters per token.
    English: ~4 characters per token.
    We use a blended estimate: len(text) / 2.5 for mixed Chinese-English.
    """
    if not text:
        return 0
    # Conservative estimate — slightly over-estimate to stay safe
    return max(1, int(len(text) / 2.0))
```

**Why char-based and not tiktoken?** The retrieval engine must stay < 100ms. Loading a tokenizer model adds latency. Character-based estimation is deterministic, fast, and sufficiently accurate for budget gating (the actual token count is verified post-injection by the Prompt Builder in PR-4).

### 9.3 Budget Enforcement Algorithm

```python
def enforce_budget(
    l3_memories: list[tuple[MemoryResult, float]],
    l2_memories: list[tuple[MemoryResult, float]],
    l3_budget: int = 400,
    l2_budget: int = 300,
) -> tuple[list[MemoryResult], list[MemoryResult]]:
    """Trim memories to fit within per-tier token budgets.

    Memories are pre-sorted by score (descending). Trimming removes
    the lowest-score memory first. Guarantees at least 1 memory
    retained per tier if the first memory fits within budget.
    """
    # L3 budget enforcement
    l3_result = []
    l3_tokens = 0
    for mem, score in l3_memories:
        est = estimate_tokens(mem.content)
        if l3_tokens + est <= l3_budget or not l3_result:
            l3_result.append(mem)
            l3_tokens += est
        else:
            break  # Remaining have lower scores — skip

    # L2 budget enforcement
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
```

### 9.4 Budget Rules

| Rule | Description |
|------|-------------|
| Always keep at least 1 memory per tier | If the first memory fits under the cap, it stays even if close to budget |
| Trim lowest-score first | Memories are pre-sorted; we take a prefix |
| Budget is per-tier | L3 and L2 have independent budgets |
| No combined cap enforcement | Individual tier caps are sufficient |
| L1 budget is PR-4 concern | L1 context is not managed by PR-3 |

---

## 10. Filtering Rules

### 10.1 Pre-Retrieval Exclusion

Applied during memory loading (in MemoryManagerAgent, before passing to MemoryRetriever):

| Exclusion | Condition | Where Applied |
|-----------|-----------|---------------|
| Not user-approved | `user_approved = False` | MemoryService query filter |
| Soft-deleted | `deleted_at IS NOT NULL` | MemoryService query filter (already in list_memories) |
| Archived | `status = "archived"` | Agent-side filter |
| Superseded | `status = "superseded"` | Agent-side filter |
| Rejected | `status = "rejected"` | Agent-side filter |
| Other user | `user_id != current_user_id` | MemoryService query filter (already in list_memories) |

### 10.2 Post-Retrieval Filter

Applied during Round 1 fusion:

| Filter | Condition | Effect |
|--------|-----------|--------|
| Minimum relevance | `combined_score < 0.15` | Memory discarded — below noise threshold |

### 10.3 Implementation in Agent

```python
async def retrieve(
    self,
    user_id: str,
    user_message: str,
    *,
    stage: str = "ARRIVAL",
    session_id: str | None = None,
    message_id: str | None = None,
) -> RetrievalResult:
    # 1. Load eligible memories
    active_l3 = await self._memory_service.list_memories(
        user_id=user_id, tier="core", status="active", limit=200,
    )
    active_l2 = await self._memory_service.list_memories(
        user_id=user_id, tier="temporary", status="active", limit=200,
    )
    expired_l2 = await self._memory_service.list_memories(
        user_id=user_id, tier="temporary", status="expired", limit=50,
    )

    # 2. Convert to domain objects
    all_memories = [_to_memory_result(row) for row in active_l3 + active_l2 + expired_l2]

    # 3. Extract query terms
    query = self._query_extractor.extract(user_message)

    # 4. Run retrieval pipeline
    retrieval_result = self._retriever.retrieve(
        user_message=user_message,
        memories=all_memories,
        query=query,
        stage=stage,
    )

    # 5. Enforce budget
    l3_injected, l2_injected = enforce_budget(
        [(m, 0.0) for m in retrieval_result.l3_memories],  # scores pre-computed
        [(m, 0.0) for m in retrieval_result.l2_memories],
    )

    # 6. Log retrieval
    if session_id:
        await self._memory_service.log_retrieval(
            session_id=session_id,
            user_id=user_id,
            message_id=message_id,
            query_text=user_message,
            l3_retrieved_all=[_memory_to_log_dict(m) for m in retrieval_result.l3_memories],
            l2_retrieved_all=[_memory_to_log_dict(m) for m in retrieval_result.l2_memories],
            l3_injected=[_memory_to_log_dict(m) for m in l3_injected],
            l2_injected=[_memory_to_log_dict(m) for m in l2_injected],
            l1_context=[],
            retrieval_stage=stage,
        )

    return RetrievalResult(
        l3_memories=l3_injected,
        l2_memories=l2_injected,
        l1_context=[],
    )
```

---

## 11. MemoryRetriever Interface

### 11.1 Class Signature

```python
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
```

### 11.2 Method Contract

| Contract | Detail |
|----------|--------|
| **Pure function** | No side effects. Same input → same output. |
| **No DB access** | Receives `memories: list[MemoryResult]` — already loaded. |
| **No LLM calls** | jieba tokenization only — no network, no model inference. |
| **Deterministic** | Given identical inputs, produces identical rankings. |
| **Thread-safe** | No mutable shared state. Can be called concurrently. |
| **Latency** | < 50ms for 200 memories (target: < 10ms for retrieval, < 50ms total). |

### 11.3 Return Value

```python
@dataclass(frozen=True)
class RetrievalResult:
    l3_memories: list[MemoryResult]    # Top ≤5 L3 core, ranked
    l2_memories: list[MemoryResult]    # Top ≤3 L2 temporary, ranked
    l1_context: list[str]              # Always [] in PR-3 (PR-4 fills)
    previous_summary: str | None       # Always None in PR-3 (PR-4 fills)
```

### 11.4 Error Handling

| Condition | Behavior |
|-----------|----------|
| Empty `memories` list | Return `RetrievalResult([], [], [], None)` |
| Empty `user_message` | Keywords=[], entities=[] — all scores driven by tier + recency only |
| Invalid `stage` | Default to `"ARRIVAL"` — no error raised |
| jieba import failure | Graceful fallback: use whitespace `.split()` as tokenizer |

---

## 12. MemoryManagerAgent — Orchestrator

### 12.1 Constructor

```python
class MemoryManagerAgent:
    """Orchestrator for memory retrieval (PR-3) + extraction (PR-4)."""

    def __init__(
        self,
        *,
        memory_service: "MemoryService | None" = None,
        retriever: MemoryRetriever | None = None,
        extractor: MemoryExtractor | None = None,
        evaluator: ImportanceEvaluator | None = None,
        summarizer: SessionSummarizer | None = None,
    ) -> None:
        self._memory_service = memory_service or memory_service  # module singleton
        self._retriever = retriever or MemoryRetriever()
        self._extractor = extractor or MemoryExtractor()
        self._evaluator = evaluator or ImportanceEvaluator()
        self._summarizer = summarizer or SessionSummarizer()
```

### 12.2 retrieve() — PR-3 Implementation

```python
async def retrieve(
    self,
    user_id: str,
    user_message: str,
    *,
    stage: str = "ARRIVAL",
    session_id: str | None = None,
    message_id: str | None = None,
) -> RetrievalResult:
    """Full retrieval pipeline: load → rank → budget → log.

    This is the ONLY method that PR-3 makes production-ready.
    All other methods remain as stubs for PR-4.

    Args:
        user_id: The user whose memories to retrieve.
        user_message: Current user message text.
        stage: Conversation stage (ARRIVAL/EXPRESSION/...).
        session_id: Current session ID (for retrieval logging).
        message_id: Current message ID (for retrieval logging).

    Returns:
        RetrievalResult with ranked, budget-filtered memories.
    """
    # 1. Load eligible memories via MemoryService
    active_l3 = await self._memory_service.list_memories(
        user_id=user_id, tier="core", status="active", limit=200,
    )
    active_l2 = await self._memory_service.list_memories(
        user_id=user_id, tier="temporary", status="active", limit=200,
    )
    expired_l2 = await self._memory_service.list_memories(
        user_id=user_id, tier="temporary", status="expired", limit=50,
    )

    # 2. Convert to domain objects
    all_memories = [_to_memory_result(r) for r in active_l3 + active_l2 + expired_l2]

    # 3. Extract query terms
    query = self._retriever._query_extractor.extract(user_message)

    # 4. Run stateless retrieval
    result = self._retriever.retrieve(
        user_message=user_message,
        memories=all_memories,
        query=query,
        stage=stage,
    )

    # 5. Enforce token budget
    l3_injected, l2_injected = enforce_budget(
        [(m, 0.0) for m in result.l3_memories],
        [(m, 0.0) for m in result.l2_memories],
    )

    # 6. Log retrieval (before/after)
    if session_id:
        await self._memory_service.log_retrieval(
            session_id=session_id,
            user_id=user_id,
            message_id=message_id,
            query_text=user_message,
            l3_retrieved_all=[_memory_to_log_dict(m) for m in result.l3_memories],
            l2_retrieved_all=[_memory_to_log_dict(m) for m in result.l2_memories],
            l3_injected=[_memory_to_log_dict(m) for m in l3_injected],
            l2_injected=[_memory_to_log_dict(m) for m in l2_injected],
            l1_context=[],
            retrieval_stage=stage,
        )

    return RetrievalResult(
        l3_memories=l3_injected,
        l2_memories=l2_injected,
        l1_context=[],
    )
```

### 12.3 Methods Remaining as Stubs (PR-4 Scope)

The following methods exist on MemoryManagerAgent but are NOT made production-ready in PR-3. They remain as Sprint 5.1 prototypes with LLM-dependent implementations:

- `extract_l1()` — requires LLM provider
- `extract_l2_candidates()` — requires LLM provider
- `extract_l3_candidates()` — requires LLM provider
- `summarize_session()` — requires LLM provider
- `evaluate_importance()` — heuristic-based stub
- `should_store_l2()` — threshold check (functional but not called)
- `should_propose_l3()` — threshold check (functional but not called)

These methods are preserved as-is. PR-4 will make them production-ready.

---

## 13. Retrieval Logging Integration

### 13.1 Log Entry Format

Per PR-2 §9 and architecture doc §5.5:

```python
def _memory_to_log_dict(memory: MemoryResult) -> dict:
    """Convert a MemoryResult to a retrieval log entry dict."""
    return {
        "memory_id": memory.id,
        "content": memory.content,
        "memory_type": memory.memory_type,
        "memory_tier": memory.memory_tier,
        "importance": memory.importance,
    }
```

### 13.2 Log Call

```python
await memory_service.log_retrieval(
    session_id=session_id,
    user_id=user_id,
    message_id=message_id,
    query_text=user_message,              # Truncated to 500 chars by log_retrieval
    l3_retrieved_all=[...],               # ALL L3 retrieved (pre-budget)
    l2_retrieved_all=[...],               # ALL L2 retrieved (pre-budget)
    l3_injected=[...],                    # L3 after budget enforcement
    l2_injected=[...],                    # L2 after budget enforcement
    l1_context=[],                        # Empty in PR-3
    retrieval_stage=stage,
)
```

### 13.3 Before-vs-After Debugging

The dual logging (`retrieved_all` vs `injected`) enables:

| Debugging Use Case | Query |
|--------------------|-------|
| **M1 Recall debugging** | Are expected memories in `l3_retrieved_all`? If not → keyword extraction problem. |
| **M2 Precision debugging** | Are irrelevant memories in `l3_retrieved_all` but not in `l3_injected`? If yes → budget/filter is working. |
| **Budget effectiveness** | `len(l3_retrieved_all) - len(l3_injected)` → how many memories were trimmed by budget. |
| **Tier balance** | Compare L3 vs L2 injection counts → is one tier dominating? |

---

## 14. Dependency Direction

### 14.1 Import Graph (Enforced)

```
config/settings.py ──────────────────┐
db/session.py ───────────────────────┤
db/models/memory_constants.py ───────┤
db/models/memory.py ─────────────────┤
services/memory_service.py ──────────┤  ← PR-2 (storage + log_retrieval)
engine/memory/models.py ─────────────┤  ← PR-1 (domain dataclasses)
        │                             │
        │  imported by                │
        ▼                             │
engine/memory/retriever.py ──────────┘  ← PR-3 (stateless ranking)
        │
        │  imported by
        ▼
engine/memory/agent.py                  ← PR-3 (orchestrator)
        │
        │  imported by (future PRs)
        ▼
engine/coordinator.py                   ← PR-4
api/memory.py                           ← PR-5
```

### 14.2 Allowed Imports

```python
# ✅ engine/memory/retriever.py MAY import:
from config.settings import settings
from db.models.memory_constants import RETRIEVAL_STAGES, MEMORY_TYPES, MEMORY_TIERS
from engine.memory.models import MemoryResult, RetrievalResult
import jieba

# ✅ engine/memory/agent.py MAY import:
from services.memory_service import memory_service  # Module singleton
from engine.memory.retriever import MemoryRetriever, QueryExtractor, enforce_budget
from engine.memory.models import MemoryResult, RetrievalResult
from engine.memory.extractor import MemoryExtractor     # Stub, unchanged
from engine.memory.evaluator import ImportanceEvaluator  # Stub, unchanged
from engine.memory.summarizer import SessionSummarizer   # Stub, unchanged
```

### 14.3 Forbidden Imports

```python
# ❌ engine/memory/retriever.py MUST NOT import:
from services.memory_service import ...    # Retriever is stateless — no DB
from engine.coordinator import ...         # Hope Engine — PR-4 scope
from engine.prompt.builder import ...      # Prompt — PR-4 scope
from api import ...                        # HTTP — PR-5 scope
from evaluation import ...                 # DM-6 boundary

# ❌ engine/memory/agent.py MUST NOT import:
from engine.coordinator import ...         # Hope Engine — PR-4 scope
from engine.prompt.builder import ...      # Prompt — PR-4 scope
from engine.provider import ...            # LLM — PR-4 scope (extraction stubs only)
from api import ...                        # HTTP — PR-5 scope
from evaluation import ...                 # DM-6 boundary
```

### 14.4 DM-6 HTTP Boundary

The evaluation package (`backend/evaluation/`) communicates with backend ONLY through HTTP. PR-3 does not modify evaluation code. The DM-6 boundary is preserved.

---

## 15. Configuration Reference

### 15.1 Existing Settings (No Changes)

All settings exist from PR-1. PR-3 adds none.

```python
# backend/config/settings.py (VERIFY-ONLY)
MEMORY_INJECTION_BUDGET_L1: int = 200     # L1 context (PR-4)
MEMORY_INJECTION_BUDGET_L2: int = 300     # L2 temporary
MEMORY_INJECTION_BUDGET_L3: int = 400     # L3 core
MEMORY_INJECTION_BUDGET_TOTAL: int = 900  # Combined (informational)
MEMORY_L2_EXPIRY_DAYS: int = 30           # L2 auto-expiry
MEMORY_L3_MAX_COUNT: int = 100            # L3 hard cap
MEMORY_L2_MAX_COUNT: int = 150            # L2 soft cap
MEMORY_EXTRACTION_L2_FREQUENCY: int = 1   # (PR-4)
MEMORY_EXTRACTION_L3_FREQUENCY: int = 5   # (PR-4)
```

### 15.2 Frozen Signal Weights

```python
# Defined as module-level constants in retriever.py
_KEYWORD_WEIGHT = 0.45    # Signal 1
_TIER_WEIGHT = 0.30       # Signal 2
_RECENCY_WEIGHT = 0.25    # Signal 3
```

These weights are FROZEN per architecture doc §5.1. They may only be changed during PR-6 (CQE tuning) and only if benchmark results justify it.

---

## 16. Acceptance Criteria

| # | Criterion | Verification Method |
|---|-----------|---------------------|
| **AC-PR3-1** | QueryExtractor extracts ≥ 3 keywords from a typical 50-char Chinese message | Unit test with sample Chinese text |
| **AC-PR3-2** | jieba tokenization produces correct segmentation for mixed Chinese-English text | Unit test with mixed-language input |
| **AC-PR3-3** | Empty/null message → QueryTerms with empty keywords, no crash | Unit test |
| **AC-PR3-4** | Keyword score ≥ 0.7 when query terms overlap with memory content | Unit test with controlled MemoryResult |
| **AC-PR3-5** | Tier boost: L3 active > L2 active > L3 expired > L2 expired | Unit test comparing boost values |
| **AC-PR3-6** | Recency: ≤7d memory scores higher than >30d memory (all else equal) | Unit test with time-controlled fixtures |
| **AC-PR3-7** | Round 1 returns ≤ 20 results, all with combined_score ≥ 0.15 | Unit test with 50+ memories |
| **AC-PR3-8** | Round 2: L3 ≤ 5 results, L2 ≤ 3 results | Unit test with mixed-tier memories |
| **AC-PR3-9** | Type-priority: concern memory scores higher in EXPRESSION than in GROWTH | Unit test with same memory, different stages |
| **AC-PR3-10** | Budget: L3 total tokens ≤ 400 (char-based estimate) | Unit test with varied content lengths |
| **AC-PR3-11** | Budget: L2 total tokens ≤ 300 (char-based estimate) | Unit test with varied content lengths |
| **AC-PR3-12** | Budget: at least 1 memory retained per tier when first fits budget | Unit test with border case |
| **AC-PR3-13** | Pre-filter: archived/superseded/rejected memories excluded from results | Unit test |
| **AC-PR3-14** | Post-filter: memories with combined_score < 0.15 excluded | Unit test |
| **AC-PR3-15** | Agent.retrieve() returns RetrievalResult with correct structure | Integration test |
| **AC-PR3-16** | Agent.retrieve() writes retrieval log when session_id provided | Integration test with DB |
| **AC-PR3-17** | Agent.retrieve() does NOT write retrieval log when session_id is None | Integration test |
| **AC-PR3-18** | Retrieval log contains before-budget and after-budget entries | Integration test verifying log content |
| **AC-PR3-19** | Empty memory corpus → RetrievalResult with empty lists, no crash | Integration test |
| **AC-PR3-20** | Dependency direction: retriever.py has zero imports from services/, api/, engine/coordinator/, engine/prompt/, evaluation/ | Automated grep test |

---

## 17. Required Tests

### 17.1 Test Categories and Minimum Counts

| Category | Test File | Min Tests | Description |
|----------|-----------|-----------|-------------|
| **Query Extraction** | `test_retrieval_query.py` | 8 | jieba tokenization, keyword extraction, edge cases |
| **Signal 1 — Keyword** | `test_retrieval_keyword.py` | 10 | Token overlap, substring match, source_text match, edge cases |
| **Signal 2 — Tier** | `test_retrieval_tier.py` | 6 | All tier×status combinations, boost ordering |
| **Signal 3 — Recency** | `test_retrieval_recency.py` | 6 | Time buckets, boundary cases, null timestamp |
| **Round 1 — Fusion** | `test_retrieval_fusion.py` | 8 | Weighted scoring, top-20, post-filter |
| **Round 2 — Re-Rank** | `test_retrieval_rerank.py` | 10 | All 7 stages, type multipliers, tier splitting |
| **Budget Enforcement** | `test_retrieval_budget.py` | 8 | Per-tier caps, trim ordering, at-least-one guarantee |
| **Filtering** | `test_retrieval_filtering.py` | 6 | Excluded statuses, post-filter threshold |
| **Agent Integration** | `test_retrieval_agent.py` | 10 | Full pipeline, retrieval logging, edge cases |
| **Dependency Direction** | `test_retrieval_deps.py` | 2 | Forbidden imports in retriever.py + agent.py |
| **Total** | | **≥ 74** | |

### 17.2 Test Infrastructure

Tests must follow the established PR-2 pattern:

```python
# conftest.py pattern (reuse from PR-2)
@pytest.fixture
async def memory_service_with_mocked_session(session_factory):
    with patch('services.memory_service.async_session_factory', session_factory):
        from services.memory_service import memory_service
        yield memory_service

@pytest.fixture
def sample_memories():
    """Return a list of MemoryResult objects for retrieval testing."""
    # ... diverse set covering all 9 types, both tiers, varied importance/recency
```

### 17.3 Test Principles

| Principle | Application |
|-----------|-------------|
| **Stateless retriever** | MemoryRetriever tests use pure data — no DB, no fixtures |
| **DB for agent tests** | MemoryManagerAgent integration tests use in-memory SQLite via session_factory |
| **Deterministic inputs** | All test inputs are hand-crafted MemoryResult objects with known properties |
| **Time control** | Recency tests use explicit `created_at`/`updated_at` values — no `freezegun` needed |
| **No LLM mocking** | PR-3 has no LLM calls — no `unittest.mock` for providers |
| **jieba availability** | Tests assume jieba is installed (add to test requirements) |

### 17.4 Sample Test Cases

**Query Extraction:**
```
test_extract_chinese_message        → "我今天面试了字节跳动的产品岗" yields ≥ 3 keywords
test_extract_empty_string           → QueryTerms(keywords=[], entities=[], raw_text="")
test_extract_english_message        → "I want to become an AI engineer" yields keywords
test_extract_mixed_language         → Mixed CN/EN handled gracefully
test_extract_short_message          → "你好" → minimal keywords, no crash
test_extract_duplicate_terms        → Keywords are deduplicated
test_extract_special_characters     → Punctuation stripped, meaningful tokens remain
test_extract_long_message           → 500-char message → top 10 keywords only
```

**Signal 1 — Keyword Match:**
```
test_exact_content_match            → score = 1.0
test_partial_token_overlap          → 3 of 5 keywords match → score ≈ 0.64
test_no_keyword_match               → score = 0.0
test_source_text_match              → match in source_text → lower weight
test_empty_query_keywords           → score = 0.5 (neutral)
test_content_and_source_both_match  → max of content score and (source_score × 0.8)
test_single_character_tokens        → Short tokens handled
test_query_longer_than_content      → Ratio clamps correctly
test_entity_match                   → Entity found in content → scored
test_match_reasons_tracked          → Match reasons list populated
```

**Round 2 — Type-Priority Re-Rank:**
```
test_concern_boosted_in_expression  → concern ×1.5 in EXPRESSION
test_goal_boosted_in_understanding  → goal ×1.5 in UNDERSTANDING
test_growth_boosted_in_reflection   → growth ×1.5 in REFLECTION
test_growth_boosted_in_growth_stage → growth ×1.5 in GROWTH
test_situation_boosted_in_arrival   → situation ×1.5 in ARRIVAL
test_default_multiplier             → Unlisted type → ×1.0
test_unknown_stage_defaults_arrival → Unknown stage → ARRIVAL multipliers
test_l3_top_5_enforced              → 10 L3 memories → only top 5 returned
test_l2_top_3_enforced              → 8 L2 memories → only top 3 returned
test_tier_split_preserves_order     → L3 and L2 separated correctly
```

---

## 18. CQE Gate — M1 + M2 Validation

### 18.1 Gate Definition

Per architecture doc §8.2:

| Metric | Target | Validation |
|--------|--------|------------|
| **M1 Recall** | ≥ 0.70 | Are expected memories in the retrieval result set? |
| **M2 Precision** | ≥ 0.65 | Are irrelevant memories excluded from injection? |

### 18.2 CQE Validation Method

PR-6 (CQE Validation) will run the full benchmark pipeline. PR-3 must provide the retrieval infrastructure that makes M1/M2 measurable:

1. **Retrieval logging** (`l3_retrieved_all` vs `l3_injected`) — enables M1/M2 computation
2. **Deterministic retrieval** — same input → same ranking → reproducible benchmarks
3. **Configurable weights** — signal weights are module-level constants, tunable in PR-6

### 18.3 Pre-Check (PR-3 Self-Test)

Before declaring PR-3 complete, run a manual retrieval check against the seed memories:

```python
# Manual sanity check (not automated in PR-3):
# 1. Seed 71 memories via PR-2 seeder
# 2. Call agent.retrieve(user_id, "用户想找一份什么样的工作", stage="UNDERSTANDING")
# 3. Verify: goal-type memories about career appear in top results
# 4. Verify: identity memories not about career rank lower
# 5. Verify: l3_retrieved_all and l3_injected are correctly logged
```

---

## 19. Explicit Out-of-Scope Items

| # | Item | Why Out of Scope | Target PR |
|---|------|------------------|-----------|
| 1 | L1 Context Extraction | Requires LLM call | PR-4 |
| 2 | L2 Temporary Extraction | Requires LLM call at session end | PR-4 |
| 3 | L3 Candidate Extraction | Requires LLM call at session end | PR-4 |
| 4 | Session Summarization | Requires LLM call at session end | PR-4 |
| 5 | Hope Engine Coordinator — `retrieve()` call | Engine integration | PR-4 |
| 6 | Prompt Builder — `memory_context` parameter | Prompt integration | PR-4 |
| 7 | ConversationService — L1 context dict | Session management | PR-4 |
| 8 | ConversationService — `close_session()` | Session end trigger | PR-4 |
| 9 | `retrieval_count` increment on Memory rows | Requires knowing which memories were injected into prompt | PR-4 |
| 10 | `last_retrieved_at` update on Memory rows | Engine integration concern | PR-4 |
| 11 | Importance recalculation / decay | Maintenance scheduler | PR-4 |
| 12 | API endpoints (GET/POST/PUT/DELETE /api/v1/memory) | User-facing API | PR-5 |
| 13 | Memory Panel UI | Frontend | PR-5 |
| 14 | Safety classifier / injection safety filter | Content safety | PR-5 |
| 15 | Anti-creepiness prompt rules | Prompt engineering | PR-5 |
| 16 | Memory disable toggle | Global controls | PR-5 |
| 17 | CQE benchmark execution (M1/M2 measurement) | Validation gate | PR-6 |
| 18 | Retrieval weight tuning | CQE-driven optimization | PR-6 |
| 19 | Database schema changes | Schema frozen since PR-1 | N/A |
| 20 | Config setting additions | All settings exist from PR-1 | N/A |
| 21 | `requirements.txt` additions (except jieba) | Only jieba is new | N/A |

---

## 20. Frozen Architecture Constraints

| # | Constraint | Source | Impact on PR-3 |
|---|------------|--------|-----------------|
| **C1** | 9 canonical memory types frozen | [08 §2.4](../architecture/08_MEMORY_SYSTEM_DESIGN.md#24-memory-types--the-9-canonical-types) | Type-priority table covers all 9 types |
| **C2** | Three-tier architecture frozen | [08 §4.1](../architecture/08_MEMORY_SYSTEM_DESIGN.md#41-the-three-tier-architecture) | L2/L3 separation in ranking |
| **C3** | L3 requires user confirmation; L2 does not | [08 Appendix A.2](../architecture/08_MEMORY_SYSTEM_DESIGN.md#a2) | `user_approved=False` L3 excluded from retrieval |
| **C4** | HTTP boundary: evaluation never imports backend | [10 §1.5](../architecture/10_MEMORY_EVALUATION.md) | No evaluation imports in retriever/agent |
| **C5** | Memory injection budget ≤ 900 tokens total | [08 §5.4](../architecture/08_MEMORY_SYSTEM_DESIGN.md#54-maximum-injected-memories) | Budget enforcement at L3≤400, L2≤300 |
| **C6** | Describe-Don't-Label rule | [08 §1.3](../architecture/08_MEMORY_SYSTEM_DESIGN.md#13-the-trust-formula) | N/A — PR-3 doesn't generate content |
| **C7** | Source tracking for all L3 | [08 §4.1](../architecture/08_MEMORY_SYSTEM_DESIGN.md#41-core-memory-table) | N/A — PR-3 reads, doesn't write |
| **C8** | CQE benchmark v1 is validation gate | [DM-6 Contract §9](../architecture/DM-6_MEMORY_BENCHMARK_CONTRACT.md) | M1 ≥ 0.70, M2 ≥ 0.65 target |
| **C9** | No circular dependencies | [08 §6.3](../architecture/08_MEMORY_SYSTEM_DESIGN.md#63-dependency-direction) | Agent → Service → DB (one way) |
| **C10** | Signal weights frozen until PR-6 | [08 §5.1](../architecture/08_MEMORY_SYSTEM_DESIGN.md#51-the-retrieval-pipeline) | 0.45 / 0.30 / 0.25 fixed |

---

## Appendix A: Retrieval Scoring Walkthrough

### Example: User says "我担心面试结果"

**Step 1 — Query Extraction:**
```
jieba.cut("我担心面试结果") → ["我", "担心", "面试", "结果"]
jieba.analyse.extract_tags → ["担心", "面试", "结果"]
QueryTerms(keywords=["担心", "面试", "结果"], entities=[], raw_text="我担心面试结果")
```

**Step 2 — Scoring 3 candidate memories:**

| Memory | Content | Type | Tier | Status | Updated |
|--------|---------|------|------|--------|---------|
| M1 | "用户持续担心求职中的面试表现" | concern | core | active | 2 days ago |
| M2 | "用户喜欢喝咖啡" | identity | temporary | active | 15 days ago |
| M3 | "用户上周参加了字节跳动面试" | event | core | active | 5 days ago |

**Signal 1 — Keyword (×0.45):**
- M1: "担心" matches → 2 of 3 keywords match → 0.4 + 0.4×(2/3) = **0.667**
- M2: No keyword matches → **0.0**
- M3: "面试" matches → 1 of 3 keywords → 0.4 + 0.4×(1/3) = **0.533**

**Signal 2 — Tier (×0.30):**
- M1: core × active → 1.0 × 1.0 = **1.0**
- M2: temporary × active → 0.8 × 1.0 = **0.8**
- M3: core × active → 1.0 × 1.0 = **1.0**

**Signal 3 — Recency (×0.25):**
- M1: 2 days → ≤7d → **1.0**
- M2: 15 days → 7-30d → **0.7**
- M3: 5 days → ≤7d → **1.0**

**Round 1 — Weighted Fusion:**
- M1: 0.667×0.45 + 1.0×0.30 + 1.0×0.25 = 0.300 + 0.300 + 0.250 = **0.850**
- M2: 0.0×0.45 + 0.8×0.30 + 0.7×0.25 = 0.0 + 0.240 + 0.175 = **0.415**
- M3: 0.533×0.45 + 1.0×0.30 + 1.0×0.25 = 0.240 + 0.300 + 0.250 = **0.790**

**Round 2 — Type-Priority (stage=EXPRESSION):**
- M1 (concern): ×1.5 → 0.850 × 1.5 = **1.275**
- M2 (identity): ×1.0 → 0.415 × 1.0 = **0.415**
- M3 (event): unlisted → ×1.0 → 0.790 × 1.0 = **0.790**

**Final Ranking:** M1 (1.275) > M3 (0.790) > M2 (0.415)

**Budget Check:**
- M1 content: ~40 chars → ~20 tokens → under 400 ✅
- M3 content: ~35 chars → ~18 tokens → total 38 → under 400 ✅
- Both injected. M2 excluded (L2 budget not needed since no L2 memories scored high enough).

---

## Appendix B: jieba Fallback Strategy

If jieba is not installed (e.g., in a minimal test environment), the QueryExtractor must degrade gracefully:

```python
class QueryExtractor:
    def __init__(self):
        self._jieba_available = False
        try:
            import jieba
            import jieba.analyse
            self._jieba_available = True
        except ImportError:
            pass

    def extract(self, user_message: str) -> QueryTerms:
        if self._jieba_available:
            return self._extract_jieba(user_message)
        else:
            return self._extract_fallback(user_message)

    def _extract_fallback(self, user_message: str) -> QueryTerms:
        """Whitespace + character bigram fallback when jieba unavailable."""
        # Simple tokenization: split on whitespace + extract 2-char substrings
        words = user_message.split()
        keywords = [w for w in words if len(w) >= 2][:10]
        return QueryTerms(keywords=keywords, entities=[], raw_text=user_message)
```

---

## Appendix C: Performance Budget

| Operation | Target | Measurement |
|-----------|--------|-------------|
| Query extraction (jieba) | < 10ms | Single 200-char Chinese message |
| 3-signal scoring (200 memories) | < 30ms | Per-memory scoring loop |
| Round 1 fusion + sort | < 5ms | Top-20 selection from 200 |
| Round 2 re-rank + split | < 3ms | Type multiplier application |
| Budget enforcement | < 2ms | Token counting for ≤ 20 memories |
| **Total retrieval** | **< 50ms** | End-to-end (excludes DB load) |
| DB load (list_memories) | < 100ms | SQLAlchemy query + serialization |
| **Total agent.retrieve()** | **< 150ms** | Including DB + retrieval + log write |

---

> Retrieval is the bridge between what was stored and what is needed now.
>
> It must be fast enough to run on every message,
> accurate enough to surface what matters,
> and transparent enough to earn trust.
>
> PR-3 builds that bridge.

---

**FROZEN.** This document is the implementation specification for Sprint 5.2 PR-3.
All implementation shall reference the section numbers above.
Changes require an Architecture Decision Record.
