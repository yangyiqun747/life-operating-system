# Sprint 5.2 PR-3 — CTO Contract-Compliance Review

**Status:** FINAL
**Review Date:** 2026-07-25
**Review Basis:** 
- [08_MEMORY_SYSTEM_DESIGN.md](../architecture/08_MEMORY_SYSTEM_DESIGN.md)
- [SPRINT_5_2_PR3_RETRIEVAL_ENGINE.md](SPRINT_5_2_PR3_RETRIEVAL_ENGINE.md) (Frozen Engineering Spec)
- Sprint 5.2 PR-1 (APPROVED) · PR-2 (APPROVED)

---

## VERDICT: BLOCKED ⚠️ — 3 Issues

Three blocking issues must be resolved before PR-3 can be approved. All are narrow in scope and have clear fix paths. Estimated resolution: **2–3 hours**.

---

## 1. Blocking Issues

### B-1: RETRIEVAL_STAGES Missing RETURN and SAFETY

**Severity:** HIGH — will cause runtime `ValueError` in PR-4

**Location:**
- [memory_constants.py:52-58](backend/db/models/memory_constants.py#L52-L58) — defines only 5 stages
- [memory_service.py:618](backend/services/memory_service.py#L618) — `validate_retrieval_stage()` called during `log_retrieval()`
- [memory_constants.py:106-108](backend/db/models/memory_constants.py#L106-L108) — validator only accepts 5 values
- [test_memory_constants.py:165-167](backend/tests/test_db/test_memory_constants.py#L165-L167) — test asserts only 5 stages

**The bug:**

The PR-3 spec §8.1 defines 7 conversation stages with per-stage type multipliers:

| Stage | Spec Defined | In Constants | In `_TYPE_PRIORITY` |
|-------|:-----------:|:------------:|:-------------------:|
| ARRIVAL | ✅ | ✅ | ✅ |
| EXPRESSION | ✅ | ✅ | ✅ |
| UNDERSTANDING | ✅ | ✅ | ✅ |
| REFLECTION | ✅ | ✅ | ✅ |
| GROWTH | ✅ | ✅ | ✅ |
| **RETURN** | ✅ | ❌ | ✅ |
| **SAFETY** | ✅ | ❌ | ✅ |

The retriever's `_TYPE_PRIORITY` dict (retriever.py:53-79) correctly includes all 7 stages. The retriever can rank with RETURN and SAFETY multipliers. But when `MemoryManagerAgent.retrieve()` calls `memory_service.log_retrieval(stage="RETURN")`, the `validate_retrieval_stage()` call in `log_retrieval()` raises `ValueError` because RETURN is not in the allowed list.

**Impact:** In PR-4, when the Hope Engine coordinator passes `stage="SAFETY"` or `stage="RETURN"`, retrieval logging crashes. All retrieval pipelines in those stages fail at the logging step. Memory retrievals work but are not logged — breaking M1/M2 debugging infrastructure.

**Why it doesn't fire in PR-3:** PR-3 has no coordinator integration. `stage` defaults to `"ARRIVAL"`. The bug is latent until PR-4.

**Fix (3 files, ~15 lines):**

1. `backend/db/models/memory_constants.py` line 52-58 — add `"RETURN"` and `"SAFETY"`:
   ```python
   RETRIEVAL_STAGES = [
       "ARRIVAL",
       "EXPRESSION",
       "UNDERSTANDING",
       "REFLECTION",
       "GROWTH",
       "RETURN",
       "SAFETY",
   ]
   ```

2. `backend/tests/test_db/test_memory_constants.py` line 166 — update expected set:
   ```python
   expected = {"ARRIVAL", "EXPRESSION", "UNDERSTANDING", "REFLECTION", "GROWTH", "RETURN", "SAFETY"}
   ```

3. `backend/tests/test_db/test_memory_constants.py` — add validation test cases for RETURN and SAFETY in `TestRetrievalStageValidation`.

**CTO note:** This is a cross-PR inconsistency. PR-1 defined 5 stages matching the original conversation model. The memory architecture evolved to 7 stages when RETURN (user returns after absence) and SAFETY (safety-critical moments) were added. The constants were never updated. PR-3 is the first PR that depends on all 7 stages being valid for logging, so the fix belongs here.

---

### B-2: Missing Agent Integration Tests

**Severity:** MEDIUM — untested public API surface

**Location:** No `test_retrieval_agent.py` exists.

**Spec requirement (§17.1):** 10 agent integration tests in `test_retrieval_agent.py`.

**What's missing:**

`MemoryManagerAgent.retrieve()` is the primary public API delivered by PR-3. It orchestrates: DB load → conversion → query extraction → stateless retrieval → budget enforcement → retrieval logging. This method has **zero direct tests**.

The existing `TestMemoryRetriever` tests cover the stateless retriever but not the agent's orchestration logic:

| Agent behavior | Tested? |
|----------------|:-------:|
| Loads memories via MemoryService.list_memories() | ❌ |
| Converts ORM dicts → MemoryResult dataclasses | ❌ |
| Calls MemoryRetriever.retrieve() with correct args | ❌ |
| Applies budget enforcement post-retrieval | ❌ |
| Logs retrieval when session_id provided | ❌ |
| Skips logging when session_id is None | ❌ |
| Returns RetrievalResult with budget-filtered memories | ❌ |
| Handles empty memory corpus gracefully | ❌ |
| Handles missing MemoryService (default import) | ❌ |
| Preserves dependency direction | ❌ |

**Required tests (minimum 10):**

```
test_agent_retrieve_returns_retrieval_result
test_agent_retrieve_with_empty_corpus
test_agent_retrieve_enforces_budget
test_agent_retrieve_logs_when_session_id_provided
test_agent_retrieve_skips_log_when_session_id_none
test_agent_retrieve_passes_correct_stage
test_agent_retrieve_l3_injected_subset_of_l3_retrieved
test_agent_retrieve_handles_missing_message_id
test_agent_to_memory_result_conversion
test_agent_memory_to_log_dict_format
```

Use the in-memory SQLite `memory_db` fixture from conftest.py for DB-backed tests.

---

### B-3: Missing Dependency Direction Tests

**Severity:** LOW — spec requirement not met, but manual verification passes

**Location:** No `test_retrieval_deps.py` exists.

**Spec requirement (§17.1):** 2 dependency direction tests.

**Manual verification (PASSED):**

```
✅ retriever.py: zero imports from services/, engine/coordinator/, engine/prompt/, api/, evaluation/
✅ agent.py: zero imports from engine/coordinator/, engine/prompt/, api/, evaluation/
   (services.memory_service import is allowed per spec §14.2)
   (engine.provider.base import is TYPE_CHECKING only)
```

Despite clean manual verification, the spec requires automated tests. These serve as CI guards against future regression.

**Required tests (2):**

```python
def test_retriever_no_forbidden_imports():
    """Verify retriever.py doesn't import from forbidden packages."""
    import ast, pathlib
    src = pathlib.Path("backend/engine/memory/retriever.py").read_text()
    tree = ast.parse(src)
    forbidden = {"services", "engine.coordinator", "engine.prompt", "api", "evaluation"}
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            module = node.module or ""
            for f in forbidden:
                assert not module.startswith(f), f"Forbidden import: {module}"

def test_agent_no_forbidden_imports():
    """Verify agent.py doesn't import from forbidden packages."""
    # Same pattern for agent.py with agent-specific allowed list
```

---

## 2. Non-Blocking Observations

### N-1: Test Count — 66 vs ≥74 Specified

The spec requires ≥74 PR-3 retrieval tests across 10 files. The implementation has 66 tests in 1 file. The shortfall is resolved by B-2 (10 agent tests) and B-3 (2 deps tests), which would bring the total to 78.

Per-category comparison:

| Category | Spec Min | Actual | Status |
|----------|:--------:|:------:|:------:|
| Query Extraction | 8 | 7 | -1 |
| Signal 1 — Keyword | 10 | 10 | ✅ |
| Signal 2 — Tier | 6 | 6 | ✅ |
| Signal 3 — Recency | 6 | 7 | ✅ |
| Round 1 — Fusion | 8 | 5 | -3 |
| Round 2 — Re-Rank | 10 | 7 | -3 |
| Budget Enforcement | 8 | 5 | -3 |
| Token Estimation | — | 6 | — |
| Retriever Pipeline | — | 9 | — |
| Mock Memory Integration | — | 4 | — |
| Filtering (dedicated) | 6 | 0 | -6 |
| Agent Integration | 10 | 0 | -10 |
| Dependency Direction | 2 | 0 | -2 |
| **Total** | **≥74** | **66** | **-8** |

After B-2 + B-3 fixes: 66 + 10 + 2 = **78 ≥ 74** ✅.

### N-2: Test File Consolidation

**Spec:** 10 separate test files (`test_retrieval_query.py`, `test_retrieval_keyword.py`, etc.).
**Actual:** All 66 tests in a single `test_memory_retrieval.py`.

**Assessment:** This is an engineering simplification, not a functional defect. A single well-organized file is acceptable. The spec's file-per-category structure was advisory — it ensures coverage but doesn't prescribe delivery format. **No action required.**

### N-3: Unused Import in retriever.py

[retriever.py:16](backend/engine/memory/retriever.py#L16) imports `RETRIEVAL_STAGES` from `db.models.memory_constants` but never uses it. The `_TYPE_PRIORITY` dict hardcodes all 7 stages. Remove the unused import after B-1 is resolved (or use it for stage validation).

### N-4: Mock Memory Fixture Has No L2 Memories

`conftest.py:build_mock_memories()` creates 18 L3 core memories but 0 L2 temporary memories. This means `TestRetrievalWithMockMemories` never exercises the L2 retrieval path. The `TestMemoryRetriever.test_separates_l2_and_l3` test creates its own L2 memories separately, so coverage exists — but the mock fixture could be richer.

### N-5: Token Estimation Edge Case

`estimate_tokens("")` returns 0, but `estimate_tokens("a")` returns 1. For empty text in budget enforcement, `max(1, int(0))` = 1, so a memory with empty content would count as 1 token. This is correct behavior (never 0 tokens for a memory that exists) but worth documenting.

---

## 3. Contract Compliance Table

| # | Requirement | Source | Status |
|---|-------------|--------|:------:|
| 1 | jieba tokenization + TF-IDF keyword extraction | Spec §5 | ✅ |
| 2 | QueryTerms dataclass: keywords, entities, raw_text | Spec §5.1 | ✅ |
| 3 | jieba fallback: whitespace + split when unavailable | Spec App B | ✅ |
| 4 | Empty message → empty QueryTerms, no crash | Spec §5.3 | ✅ |
| 5 | Signal 1: Keyword ×0.45 — jieba token overlap + substring | Spec §6.3 | ✅ |
| 6 | Signal 2: Tier ×0.30 — core/temporary × active/expired | Spec §6.4 | ✅ |
| 7 | Signal 3: Recency ×0.25 — ≤7d/7-30d/>30d buckets | Spec §6.5 | ✅ |
| 8 | Null timestamp → 0.4 recency factor | Spec §6.5 | ✅ |
| 9 | Signal weights frozen: 0.45 / 0.30 / 0.25 | Spec §15.2 | ✅ |
| 10 | Round 1: weighted fusion → Top 20 → min_relevance ≥ 0.15 | Spec §7 | ✅ |
| 11 | Round 2: type-priority re-rank → L3≤5, L2≤3 | Spec §8 | ✅ |
| 12 | Type-priority table: all 7 stages, 9 types | Spec §8.3 | ✅ |
| 13 | Unknown stage → ARRIVAL fallback | Spec §11.4 | ✅ |
| 14 | Budget: L3 ≤ 400 tokens, L2 ≤ 300 tokens | Spec §9.1 | ✅ |
| 15 | Budget: at-least-one per tier guarantee | Spec §9.4 | ✅ |
| 16 | Budget: char-based estimation (len/2.0) | Spec §9.2 | ✅ |
| 17 | MemoryRetriever: stateless, no DB, pure computation | Spec §11.2 | ✅ |
| 18 | MemoryRetriever: injectable query parameter | Spec §11.1 | ✅ |
| 19 | Agent: loads via MemoryService.list_memories() | Spec §12.2 | ✅ |
| 20 | Agent: active L3 + active L2 + expired L2 loading | Spec §6.1 | ✅ |
| 21 | Agent: ORM → MemoryResult conversion | Spec §6.2 | ✅ |
| 22 | Agent: enforces budget post-retrieval | Spec §9 | ✅ |
| 23 | Agent: logs retrieval with before/after entries | Spec §13 | ✅ |
| 24 | Agent: skips logging when session_id is None | Spec §12.2 | ✅ |
| 25 | Retrieval log: l3_retrieved_all vs l3_injected separation | Spec §13.3 | ✅ |
| 26 | Retrieval log: l2_retrieved_all vs l2_injected separation | Spec §13.3 | ✅ |
| 27 | Retrieval log: l1_context=[] in PR-3 | Spec §12.2 | ✅ |
| 28 | MemoryManagerAgent: DI constructor pattern | Spec §12.1 | ✅ |
| 29 | Extraction methods remain stubs (PR-4 scope) | Spec §12.3 | ✅ |
| 30 | No Prompt Builder modifications | Spec §2.2 | ✅ |
| 31 | No Hope Engine integration | Spec §2.2 | ✅ |
| 32 | No LLM calls | Spec §2.2 | ✅ |
| 33 | No API changes | Spec §2.2 | ✅ |
| 34 | No DB schema changes | Spec §2.2 | ✅ |
| 35 | No frontend changes | Spec §2.2 | ✅ |
| 36 | Dependency: services → engine/memory (one way) | Spec §14 | ✅ |
| 37 | DM-6 HTTP boundary preserved | Spec §14.4 | ✅ |
| 38 | jieba==0.42.1 in requirements.txt | Spec §5.4 | ✅ |
| 39 | All 7 stages in type-priority table | Spec §8.3 | ✅ |
| 40 | RETRIEVAL_STAGES constant has all 7 stages | Implicit | ❌ B-1 |
| 41 | Agent integration tests exist | Spec §17.1 | ❌ B-2 |
| 42 | Dependency direction tests exist | Spec §17.1 | ❌ B-3 |

**Compliance: 39/42 (93%)** — 3 blocking gaps.

---

## 4. Architecture Review

### 4.1 Retrieval Pipeline (Architecture §5.1–§5.4)

The implementation faithfully follows the frozen architecture. The 5-step pipeline (query → score → fusion → rerank → budget) is implemented exactly as specified:

- Step 1 (Query Extraction): jieba TF-IDF keyword extraction with entity detection ✅
- Step 2 (3-Signal Scoring): keyword ×0.45, tier ×0.30, recency ×0.25 ✅
- Step 3 (Round 1 Fusion): weighted sum → Top 20 → min_relevance 0.15 ✅
- Step 4 (Round 2 Re-Rank): stage-aware type multipliers → L3≤5, L2≤3 ✅
- Step 5 (Budget Enforcement): L3≤400 tokens, L2≤300 tokens ✅

### 4.2 Dependency Direction (Architecture §6.3)

```
services/memory_service.py ──→ engine/memory/agent.py ──→ engine/memory/retriever.py
         ↑                            │
         └──── PR-4: engine/coordinator.py
```

Verified clean. No circular dependencies. The arrow goes ONE WAY: services → engine/memory.

### 4.3 DM-6 Boundary (Architecture §10.1.5)

- evaluation/ has zero imports from backend engine, services, or API
- backend engine/memory/ has zero imports from evaluation
- HTTP boundary confirmed intact
- 794 evaluation/regression tests pass ✅

### 4.4 Frozen Constraints (Architecture §8.2)

All 10 frozen constraints verified. Signal weights (0.45/0.30/0.25) match. Type-priority table covers all 9 types across 7 stages. Budget enforcement uses correct per-tier caps.

---

## 5. Regression Review

| Check | Result |
|-------|:------:|
| No Prompt Builder modifications | ✅ CLEAN |
| No Hope Engine coordinator changes | ✅ CLEAN |
| No memory extraction (extractor.py unchanged) | ✅ CLEAN |
| No session summarization (summarizer.py unchanged) | ✅ CLEAN |
| No API changes | ✅ CLEAN |
| No database schema changes | ✅ CLEAN |
| No frontend changes | ✅ CLEAN |
| No CQE evaluation runner changes | ✅ CLEAN |
| No DM-6 pipeline changes | ✅ CLEAN |
| No `retrieval_count` incrementing | ✅ CLEAN |
| Dependency direction preserved | ✅ CLEAN |
| HTTP boundary preserved (794 eval tests pass) | ✅ CLEAN |
| Full test suite: **1764 passed, 0 failed** | ✅ CLEAN |
| Memory constants tests: 26 passed | ✅ CLEAN |
| Memory service tests: 63 passed | ✅ CLEAN |
| Memory retrieval tests: 66 passed | ✅ CLEAN |

**Zero regressions.** The implementation is surgically scoped to the two REWRITE files.

---

## 6. Test Quality Assessment

### Strengths

- **Deterministic inputs:** All tests use hand-crafted `MemoryResult` objects with known properties. No randomness.
- **Time control:** Recency tests use explicit `created_at`/`updated_at` — no `freezegun` needed.
- **No mock abuse:** No LLM mocking (PR-3 has no LLM calls). Stateless retriever tested with pure data.
- **Edge cases covered:** Empty messages, null timestamps, boundary values (exactly 7 and 30 days), unknown stages.
- **Ranking verification:** Tests assert correct ordering, not just presence in result set.

### Gaps

- **No async agent tests:** The `MemoryManagerAgent.retrieve()` async pipeline has zero tests (B-2).
- **No automated import guard:** Dependency direction verified manually but no CI guard (B-3).
- **Mock fixture L2 gap:** The 18-memory mock set has only L3 core memories — no L2 temporary for realistic tier tests.

---

## 7. Implementation Quality Notes

### What's Well Done

1. **Clean jieba fallback** — graceful degradation when jieba unavailable, using `_JIEBA_AVAILABLE` module-level flag.
2. **DI constructor** — all sub-components injectable for testing, matching SafetyLayer pattern.
3. **Explicit `query` parameter** — `MemoryRetriever.retrieve()` accepts pre-extracted `QueryTerms`, enabling the agent to extract once and reuse.
4. **`query_extractor` property** — allows agent to access `QueryExtractor` without reaching into internal state.
5. **`retrieve_sync()` preserved** — legacy method kept for backward compatibility with Sprint 5.1 code.
6. **`_to_memory_result()` with datetime parsing** — handles ISO strings, `datetime` objects, and null values.
7. **Score capping** — `_keyword_score()` returns `min(score, 1.0)` to prevent overflow.

### Rough Edges

1. **Unused import** — `RETRIEVAL_STAGES` imported but unused in retriever.py (N-3).
2. **Dummy scores in budget call** — agent passes `[(m, 0.0) for m in ...]` to `enforce_budget()`. The score parameter is unused in budget enforcement (memories are pre-sorted), but the 0.0 is misleading.
3. **No stage validation** — `MemoryRetriever.retrieve()` silently falls back to ARRIVAL for unknown stages. The spec says this is correct behavior but a warning log would help debugging.

---

## 8. Final Sign-Off

### Current State: BLOCKED

PR-3 implementation quality is **high**. The retrieval algorithm, budget enforcement, dependency direction, and regression isolation are all correct. All 1764 tests pass. The 3 blocking issues are narrow and mechanical:

| Issue | Files | Est. Effort |
|-------|-------|:-----------:|
| B-1: Add RETURN + SAFETY to RETRIEVAL_STAGES | 2 files (constants + test) | 15 min |
| B-2: Add agent integration tests | 1 new file + conftest | 1.5 h |
| B-3: Add dependency direction tests | 1 new file | 30 min |
| **Total** | | **~2.5 h** |

### Upon Resolution

Once B-1, B-2, and B-3 are resolved and all tests pass:

→ **Sprint 5.2 PR-3 is APPROVED**
→ **Sprint 5.2 PR-4 (Hope Engine Integration) is AUTHORIZED**

### PR-4 Authorization (Contingent)

PR-4 scope: Hope Engine Coordinator integration, Prompt Builder memory context, L1 extraction, ConversationService integration. All are blocked on PR-3 approval.

PR-4 key constraints (from frozen spec):
- Hope Engine coordinator accepts optional MemoryManagerAgent
- Prompt Builder adds `memory_context` parameter to `build()`
- Memory injection budget enforced at prompt construction (L1≤200, L2≤300, L3≤400 tokens)
- L1 context managed by ConversationService (in-memory dict)
- No API endpoints (PR-5)
- No frontend (PR-5)

---

**Review Concluded.** 3 blocking issues. Fix → re-verify → approve.

*— CTO / Design Authority*
*2026-07-25*
