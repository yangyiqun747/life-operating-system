# Sprint 5.2 PR-4 — Hope Engine Integration Engineering Specification

**Status:** FROZEN — Engineering Specification
**Author:** CTO / Design Authority
**Date:** 2026-07-25
**Sprint:** Sprint 5.2 — Real Memory Layer
**Depends On:** PR-1 (Memory Models) ✅ APPROVED · PR-2 (Storage Layer) ✅ APPROVED · PR-3 (Retrieval Engine) ✅ APPROVED
**Spec Basis:** [08_MEMORY_SYSTEM_DESIGN.md §6](../architecture/08_MEMORY_SYSTEM_DESIGN.md#6-hope-engine-integration) — Frozen Architecture Specification
**Est. Hours:** 12h

---

## Objective

Wire the PR-3 Retrieval Engine into the Hope Engine so that memory flows end-to-end: **Storage → Retrieval → Prompt → Response**. Additionally, connect the session-end extraction pipeline to production code: L2 Temporary Memory extraction, L3 Core Memory candidate extraction, and Session Summary generation — all currently functional but uncalled — must be invoked from `ConversationService.close_session()`.

PR-4 is the **integration layer**. It connects the independent Memory system (PR-1/PR-2/PR-3) to the Hope Engine's request pipeline. No new retrieval logic, no new storage logic, no new memory models.

---

## Table of Contents

1. [Starting State — What Exists Today](#1-starting-state--what-exists-today)
2. [Scope Boundaries](#2-scope-boundaries)
3. [Architecture — Target State](#3-architecture--target-state)
4. [Request Flow — Full Pipeline](#4-request-flow--full-pipeline)
5. [Exact File Changes](#5-exact-file-changes)
6. [Change 1 — HopeEngine Coordinator](#6-change-1--hopeengine-coordinator)
7. [Change 2 — ConversationService](#7-change-2--conversationservice)
8. [Change 3 — MemoryManagerAgent Extraction](#8-change-3--memorymanageragent-extraction)
9. [Change 4 — SessionSummarizer](#9-change-4--sessionsummarizer)
10. [Change 5 — PromptBuilder Anti-Creepiness](#10-change-5--promptbuilder-anti-creepiness)
11. [Change 6 — MemoryService Additions](#11-change-6--memoryservice-additions)
12. [Session-End Extraction Pipeline](#12-session-end-extraction-pipeline)
13. [Error Handling & Fallback](#13-error-handling--fallback)
14. [Dependency Direction](#14-dependency-direction)
15. [Configuration Reference](#15-configuration-reference)
16. [Acceptance Criteria](#16-acceptance-criteria)
17. [Required Tests](#17-required-tests)
18. [CQE Gate — M3 + M5 Validation](#18-cqe-gate--m3--m5-validation)
19. [Explicit Out-of-Scope Items](#19-explicit-out-of-scope-items)
20. [Frozen Architecture Constraints](#20-frozen-architecture-constraints)

---

## 1. Starting State — What Exists Today

### 1.1 PR-3 Delivered Artifacts (Frozen)

| Artifact | File | Status |
|----------|------|--------|
| Hybrid Retrieval v1 | `backend/engine/memory/retriever.py` | ✅ Complete — jieba + 3-signal + re-rank + budget |
| MemoryManagerAgent.retrieve() | `backend/engine/memory/agent.py` | ✅ Complete — async pipeline: load → rank → budget → log |
| MemoryManagerAgent extraction methods | `backend/engine/memory/agent.py` | ⚠️ UNCALLED — `extract_l1`, `extract_l2_candidates`, `extract_l3_candidates`, `summarize_session` are fully functional (LLM provider called, responses parsed, errors handled) but never called from any production code path |
| MemoryRetriever | `backend/engine/memory/retriever.py` | ✅ Complete — stateless, pure computation |
| QueryExtractor | `backend/engine/memory/retriever.py` | ✅ Complete — jieba TF-IDF |
| Budget enforcement | `backend/engine/memory/retriever.py` | ✅ Complete — L3≤400, L2≤300, at-least-one |
| Retrieval logging | `backend/engine/memory/agent.py` → `memory_service.log_retrieval()` | ✅ Complete |
| MemoryService | `backend/services/memory_service.py` | ✅ Complete — `list_memories()`, `log_retrieval()`, `store_summary()`, `get_latest_summary()`, `mark_summary_used()` |
| PromptBuilder memory_context | `backend/engine/prompt/builder.py` | ✅ Complete — `_append_memory_context()` formats L3/L2/L1/summary sections |
| HopeEngine memory_context param | `backend/engine/coordinator.py` | ✅ Complete — `generate()` accepts optional `memory_context` and passes to PromptBuilder |
| All settings | `backend/config/settings.py` | ✅ Complete — all memory budget/cap/frequency settings exist |

### 1.2 What Is NOT Yet Wired

| Gap | Where | What's Missing |
|-----|-------|----------------|
| **L1 Context Extraction** | `agent.py:155-170` | `extract_l1()` is fully functional (prompt → provider.generate() → parse → list[str]) but never called from any production code path |
| **L2 Temporary Extraction** | `agent.py:172-190` | `extract_l2_candidates()` is fully functional but never called from any production code path |
| **L3 Core Extraction** | `agent.py:192-211` | `extract_l3_candidates()` is fully functional but never called from any production code path |
| **Session Summarization** | `agent.py:213-228` + `summarizer.py` | `summarize_session()` is fully functional but never called from any production code path |
| **HopeEngine → MemoryAgent** | `coordinator.py` | `HopeEngine.__init__()` does NOT accept `MemoryManagerAgent`. `generate()` receives `memory_context` externally — engine doesn't own retrieval. |
| **ConversationService integration** | `conversation_service.py:88-106` | References non-existent `memory_service.load_memories_for_user()`, `memory_service.agent`, `memory_service.get_previous_summary()` |
| **close_session() extraction** | `conversation_service.py:137-181` | Calls `memory_service.process_session_end()` which doesn't exist |
| **Anti-creepiness rules** | `builder.py` | Memory format exists but no anti-creepiness prompt instructions for the LLM |

### 1.3 ConversationService — Current Broken State

The current `conversation_service.py` process_message() lines 88–106 reference three methods that do NOT exist on MemoryService:

```python
memories = await memory_service.load_memories_for_user(uid)    # ❌ doesn't exist
prev_summary = await memory_service.get_previous_summary(uid)   # ❌ doesn't exist (real: get_latest_summary)
memory_context = memory_service.agent.retrieve(...)             # ❌ no .agent property
```

These must be rewritten to use the actual MemoryManagerAgent and MemoryService APIs delivered by PR-2/PR-3.

---

## 2. Scope Boundaries

### 2.1 What PR-4 DOES

```
┌─────────────────────────────────────────────────────────────────┐
│                     PR-4 HOPE ENGINE INTEGRATION                 │
│                                                                 │
│  ✅ HopeEngine — accept MemoryManagerAgent (DI)                  │
│     · Call agent.retrieve() internally during generate()        │
│     · Pass RetrievalResult to PromptBuilder                     │
│                                                                 │
│  ✅ ConversationService — fix broken integration                 │
│     · Wire MemoryManagerAgent properly with real MemoryService  │
│     · Pass user_id through to engine so retrieval works         │
│                                                                 │
│  ✅ L1 Context Extraction — wire LLM                             │
│     · MemoryManagerAgent.extract_l1() calls LLMProvider         │
│     · Called after each user message in process_message()       │
│                                                                 │
│  ✅ L2/L3 Extraction — wire LLM                                  │
│     · extract_l2_candidates() + extract_l3_candidates()         │
│     · Called at session close                                   │
│                                                                 │
│  ✅ Session Summarization — wire LLM                             │
│     · SessionSummarizer.format_prompt() + parse() functional    │
│     · Called at session close, stored via MemoryService         │
│                                                                 │
│  ✅ Session-End Pipeline — close_session() functional            │
│     · Summary → L2 → L3 chain executes correctly                │
│                                                                 │
│  ✅ PromptBuilder — anti-creepiness rules                        │
│     · Add injection behavior instructions to memory section     │
│                                                                 │
│  ✅ Error handling — graceful degradation                        │
│     · LLM extraction failures → empty results, not crashes      │
│     · Retrieval failures → proceed without memory               │
│                                                                 │
│  ✅ retrieval_count incrementing                                 │
│     · Increment retrieval_count on MemoryModel after retrieval  │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

### 2.2 What PR-4 DOES NOT

```
┌─────────────────────────────────────────────────────────────────┐
│                     OUT OF SCOPE — PR-4                          │
│                                                                 │
│  ❌ Retrieval algorithm changes (frozen since PR-3)              │
│  ❌ Signal weight tuning (PR-6 — CQE Validation)                │
│  ❌ Storage schema changes (frozen since PR-1)                   │
│  ❌ New API endpoints (PR-5 — User Controls)                     │
│  ❌ Frontend changes (PR-5)                                      │
│  ❌ ImportanceEvaluator modification (Sprint 5.3)                │
│  ❌ Maintenance scheduler (Sprint 5.3)                           │
│  ❌ Embedding or vector search (Sprint 5.3)                      │
│  ❌ CQE evaluation runner changes (DM-6 boundary)                │
│  ❌ Safety classifier integration (PR-5)                         │
│  ❌ User confirmation flow (PR-5)                                │
│  ❌ Memory Panel UI (PR-5)                                       │
│  ❌ New database migrations (frozen since PR-1)                  │
│  ❌ Config setting additions (all exist from PR-1)               │
│  ❌ Hope Engine → DB direct access (boundary preserved)         │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

### 2.3 Scope Boundary Diagram

```
                         PR-4 Boundary
                    ╔══════════════════════════════╗
                    ║                              ║
 ConversationService║→ HopeEngine.generate()       ║
     │              ║      │                       ║
     │              ║      ├─ SafetyLayer           ║
     │              ║      ├─ StateManager → stage  ║
     │              ║      ├─ StrategySelector      ║
     │              ║      ├─ ★ Memory Retrieval    ║
     │              ║      ├─ PromptBuilder         ║
     │              ║      │   + memory_context     ║
     │              ║      │   + anti-creepiness    ║
     │              ║      ├─ LLMProvider           ║
     │              ║      └─ Validator             ║
     │              ║                              ║
     ├─ close_session()                             ║
     │   └─ ★ MemoryManagerAgent                    ║
     │       ├─ summarize_session() (NEW)           ║
     │       ├─ extract_l2_candidates() (NEW)       ║
     │       └─ extract_l3_candidates() (NEW)       ║
     │              ║                              ║
     └──────────────╫──────────────────────────────║
                    ║                              ║
                    ║  MemoryService (PR-2)          ║
                    ║  MemoryRetriever (PR-3)        ║
                    ║                              ║
                    ╚══════════════════════════════╝
```

---

## 3. Architecture — Target State

### 3.1 Component Diagram (Post PR-4)

```
┌──────────────────────────────────────────────────────────────────┐
│                     HOPE ENGINE                                   │
│                                                                  │
│  HopeEngine.generate(message, history, *, user_id,              │
│      l1_context=None, previous_summary=None)                     │
│                                                                  │
│  STEP 1: SafetyLayer.assess_input(message, history)              │
│  STEP 2: StateManager.assess(message, history) → stage           │
│  STEP 3: StrategySelector.select(state, message) → strategy      │
│  STEP 4: ★ MemoryManagerAgent.retrieve(user_id, message, stage) │
│              → RetrievalResult (L2+L3 ranked)                    │
│  STEP 5: ★ Inject l1_context + previous_summary into result     │
│  STEP 6: PromptBuilder.build(message, history,                   │
│              state, strategy, safety_context, memory_context)    │
│  STEP 7: LLMProvider.generate(messages) → raw response           │
│  STEP 8: ResponseValidator.validate(raw)                         │
│  STEP 9: SafetyLayer.assess_output(response)                     │
│  STEP 10: Return response text                                   │
│                                                                  │
└──────────────────────────────────────────────────────────────────┘

                    │
                    │ Uses (one-way dependency)
                    ▼

┌──────────────────────────────────────────────────────────────────┐
│                 MEMORY MANAGER AGENT                              │
│                                                                  │
│  retrieve(user_id, message, stage) → RetrievalResult             │
│    └─ MemoryService.list_memories() → MemoryRetriever → Budget   │
│                                                                  │
│  extract_l1(messages, provider) → list[str]                      │
│  extract_l2_candidates(context, summaries, provider) → candidates│
│  extract_l3_candidates(context, summaries, provider) → candidates│
│  summarize_session(messages, provider) → SessionSummaryResult    │
│                                                                  │
└──────────────────────────────────────────────────────────────────┘
```

### 3.2 Dependency Direction (Unchanged)

```
Hope Engine  ──→  MemoryManagerAgent  ──→  MemoryService  ──→  Database
     │                   │                        │
     │                   │                        │
     ▼                   ▼                        ▼
PromptBuilder     MemoryRetriever           SQLAlchemy Models
(pure function)   (pure computation)        (PR-1, frozen)

CRITICAL: Arrows go ONE WAY.
  Hope Engine → MemoryManagerAgent
  MemoryManagerAgent → MemoryService
  MemoryService → Database

  MemoryService NEVER imports Hope Engine.
  PromptBuilder NEVER imports MemoryService.
  MemoryRetriever NEVER imports MemoryService.
```

---

## 4. Request Flow — Full Pipeline

### 4.1 Hot Path: process_message() — Per User Message

```
ConversationService.process_message(session_id, message, user_id)
│
├─ 1. Validate session exists
├─ 2. Snapshot prior history (excludes current message)
├─ 3. Persist user message to DB
│
├─ 4. ★ NEW: Extract L1 Context
│      l1 = await memory_agent.extract_l1(history + [current], provider)
│      conversation_service.set_l1_context(session_id, l1)
│
├─ 4b. ★ NEW: Load Previous Session Summary
│      prev_summary = await memory_service.get_latest_summary(user_id)
│      if prev_summary:
│          prev_summary_text = prev_summary["summary_text"]
│          await memory_service.mark_summary_used(prev_summary["id"], session_id)
│      else:
│          prev_summary_text = None
│
├─ 5. Call Hope Engine
│      reply = await hope_engine.generate(
│          message, prior_history,
│          user_id=user_id,
│          l1_context=l1,                   ← NEW: pass L1 separately
│          previous_summary=prev_summary_text,  ← NEW: pass previous summary
│      )
│      │
│      ├─ 5a. Safety Pre-check
│      ├─ 5b. StateManager → stage
│      ├─ 5c. StrategySelector → strategy
│      ├─ 5d. ★ MemoryManagerAgent.retrieve(user_id, message, stage)
│      │       → RetrievalResult (L3 + L2, budgeted, logged)
│      ├─ 5e. PromptBuilder.build(..., memory_context=result)
│      ├─ 5f. LLMProvider.generate()
│      ├─ 5g. ResponseValidator.validate()
│      ├─ 5h. Safety Post-check
│      └─ 5i. Return response text
│
├─ 6. Persist assistant response to DB
└─ 7. Return MessageResponse
```

### 4.2 Cold Path: close_session() — Session End

```
ConversationService.close_session(session_id, user_id, provider)
│
├─ 1. Load full session messages
├─ 2. Pop L1 context for this session
├─ 3. Update session updated_at
│
├─ 4. ★ Session Summary
│      summary = await memory_agent.summarize_session(messages, provider)
│      memory_service.store_summary(session_id, user_id, summary)
│
├─ 5. ★ L2 Temporary Extraction
│      existing_l2 = await memory_service.list_memories(user_id, tier="temporary")
│      l2_candidates = await memory_agent.extract_l2_candidates(
│          l1_context, [s.content for s in existing_l2], provider
│      )
│      for candidate in l2_candidates:
│          if agent.evaluate_importance(candidate) >= 0.3:
│              await memory_service.create_memory(
│                  user_id=user_id,
│                  content=candidate.content,
│                  memory_type=candidate.memory_type,
│                  memory_tier="temporary",
│                  importance=candidate.importance,
│                  confidence=candidate.confidence,
│                  source_text=candidate.source_text,
│              )
│
├─ 6. ★ L3 Core Candidate Extraction
│      existing_l3 = await memory_service.list_memories(user_id, tier="core")
│      l3_candidates = await memory_agent.extract_l3_candidates(
│          l1_context,
│          [s.content for s in existing_l2],
│          [s.content for s in existing_l3],
│          provider,
│      )
│      for candidate in l3_candidates:
│          if agent.should_propose_l3(candidate.importance, candidate.confidence):
│              await memory_service.create_candidate(
│                  user_id=user_id,
│                  proposed_content=candidate.content,
│                  proposed_type=candidate.memory_type,
│                  proposed_tier="core",
│                  importance=candidate.importance,
│                  confidence=candidate.confidence,
│                  source_text=candidate.source_text,
│                  reason=candidate.reason,
│              )
│
└─ 7. Return result dict with counts
```

---

## 5. Exact File Changes

### 5.1 Summary

| Action | Count | Files |
|--------|-------|-------|
| **REWRITE** | 1 | `conversation_service.py` |
| **MODIFY** | 6 | `coordinator.py`, `agent.py`, `builder.py`, `summarizer.py`, `extractor.py`, `memory_service.py` |
| **VERIFY-ONLY** | 13 | All other files |

### 5.2 REWRITE — `backend/services/conversation_service.py`

**Current state:** References non-existent MemoryService methods. Memory orchestration is broken.

**Target state:** Clean integration with MemoryManagerAgent. L1 extraction after each message. Session-close extraction pipeline works. Memory context flows through HopeEngine.

### 5.3 MODIFY — `backend/engine/coordinator.py`

**Current state:** `HopeEngine.__init__()` does not accept MemoryManagerAgent. `generate()` accepts optional `memory_context` parameter but doesn't own retrieval.

**Target state:** Accept `MemoryManagerAgent` via DI constructor. In `generate()`, if `memory_context` is None and `memory_agent` is available, call `agent.retrieve()` internally. Accept optional `l1_context` for L1 injection.

### 5.4 MODIFY — `backend/engine/memory/agent.py`

**Current state:** Extraction methods (`extract_l1`, `extract_l2_candidates`, `extract_l3_candidates`, `summarize_session`) are fully functional — each calls `provider.generate()` with correct prompts, parses responses into domain objects, and handles errors gracefully (returning `[]` or `None`). However, they are never called from any production code path.

**Target state:** No changes to extraction methods themselves. PR-4 wires the CALLERS: `ConversationService.process_message()` calls `extract_l1()`, and `ConversationService.close_session()` calls `extract_l2_candidates()`, `extract_l3_candidates()`, and `summarize_session()`.

### 5.5 MODIFY — `backend/engine/prompt/builder.py`

**Current state:** Memory injection format is implemented. No anti-creepiness guidance for the LLM.

**Target state:** Add anti-creepiness instruction block to the memory section header, per §7.6 of the architecture specification.

### 5.6 MODIFY — `backend/engine/memory/summarizer.py`

**Current state:** `SessionSummarizer` has `format_prompt()` and `parse()` methods. `MemoryManagerAgent.summarize_session()` already calls `format_prompt()` → `provider.generate()` → `parse()`. The method is fully functional but never called from production code.

**Target state:** No changes to `SessionSummarizer` itself. PR-4 wires the caller — `ConversationService.close_session()` calls `agent.summarize_session()`. Verify that `format_prompt()` formats correctly and `parse()` handles all edge cases (valid JSON, markdown-wrapped JSON, empty, invalid).

### 5.7 MODIFY — `backend/engine/memory/extractor.py`

**Current state:** `MemoryExtractor` has `format_l1_prompt()`, `format_l2_prompt()`, `format_l3_prompt()` and corresponding `parse_*()` methods.

**Target state:** No structural changes needed — prompts and parsers are complete. The wiring happens in `MemoryManagerAgent` which calls `provider.generate()` then `extractor.parse_*()`.

### 5.8 VERIFY-ONLY Files

| File | Why Untouched |
|------|---------------|
| `backend/engine/memory/retriever.py` | PR-3 delivered — frozen retrieval algorithm |
| `backend/engine/memory/models.py` | PR-1 delivered — frozen dataclasses |
| `backend/engine/memory/evaluator.py` | PR-3 delivered — stubs, PR-5 scope |
| `backend/engine/memory/__init__.py` | PR-3 delivered — exports verified |
| `backend/db/models/memory.py` | PR-1 delivered — frozen schema |
| `backend/db/models/memory_constants.py` | PR-1 delivered — frozen constants |
| `backend/db/models/memory_candidate.py` | PR-1 delivered — frozen schema |
| `backend/db/models/memory_retrieval_log.py` | PR-1 delivered — frozen schema |
| `backend/db/models/session_summary.py` | PR-1 delivered — frozen schema |
| `backend/config/settings.py` | PR-1 delivered — all memory settings present |
| `backend/api/*` | PR-5 scope — no API changes |
| `backend/evaluation/*` | DM-6 boundary — no evaluation changes |
| `frontend/*` | PR-5 scope — no frontend changes |

---

## 6. Change 1 — HopeEngine Coordinator

**File:** `backend/engine/coordinator.py`
**Action:** MODIFY

### 6.1 Constructor — Accept MemoryManagerAgent

Add `memory_agent` parameter to `HopeEngine.__init__()` following the existing DI pattern (all sub-components injectable, default-constructed when omitted):

```python
def __init__(
    self,
    provider: Optional[LLMProvider] = None,
    *,
    persona_manager: Optional[PersonaManager] = None,
    prompt_builder: Optional[PromptBuilder] = None,
    validator: Optional[ResponseValidator] = None,
    state_manager: Optional[StateManager] = None,
    strategy_selector: Optional[StrategySelector] = None,
    safety_layer: SafetyLayer | None = None,
    memory_agent=None,  # NEW: Optional MemoryManagerAgent
) -> None:
    # ... existing assignments ...
    self._memory_agent = memory_agent  # NEW — may be None
```

**Design decision:** `memory_agent` defaults to `None`. When `None`, the engine operates in backward-compatible mode (memory_context must be passed externally). When provided, the engine owns retrieval. This avoids a hard dependency on the memory system — tests can still construct HopeEngine without MemoryManagerAgent.

### 6.2 generate() — Internal Memory Retrieval

Modify `generate()` to accept `l1_context` and perform internal retrieval when `memory_agent` is available:

```python
async def generate(
    self,
    message: str,
    history: List[dict],
    *,
    user_id: str | None = None,
    memory_context=None,      # Existing — external override (backward compat)
    l1_context: list[str] | None = None,  # NEW — L1 context from ConversationService
    previous_summary: str | None = None,  # NEW — previous session summary from ConversationService
) -> str:
```

**Retrieval logic** (inserted between Strategy Selection and Prompt Building):

```python
# ── STEP 5: Memory Retrieval (if agent available and no external override) ──
if memory_context is None and self._memory_agent is not None and user_id is not None:
    try:
        memory_context = await self._memory_agent.retrieve(
            user_id=user_id,
            user_message=message,
            stage=state.stage,
            session_id=None,   # No session_id here — ConversationService handles logging
        )
        # Inject L1 context and previous summary if provided by caller
        if (l1_context or previous_summary) and memory_context:
            memory_context = RetrievalResult(
                l3_memories=memory_context.l3_memories,
                l2_memories=memory_context.l2_memories,
                l1_context=l1_context or memory_context.l1_context,
                previous_summary=previous_summary or memory_context.previous_summary,
            )
    except Exception:
        # Graceful degradation: proceed without memory on retrieval failure
        logger.warning("Memory retrieval failed; proceeding without memory context.", exc_info=True)
        memory_context = None
```

**Key design points:**
- `memory_context` parameter preserved for backward compatibility — if caller passes it, engine uses it directly (no internal retrieval)
- When `memory_agent` is None (not injected), engine behavior is identical to PR-3
- Retrieval failure → log warning → proceed without memory (never crash the response pipeline)
- L1 context injected into the RetrievalResult before passing to PromptBuilder

### 6.3 Imports to Add

```python
from engine.memory.models import RetrievalResult
```

No other new imports. `MemoryManagerAgent` is referenced via the `memory_agent` parameter — no import needed at module level (duck-typed).

---

## 7. Change 2 — ConversationService

**File:** `backend/services/conversation_service.py`
**Action:** REWRITE

### 7.1 process_message() — Fixed Integration

Rewrite the memory integration block (currently lines 87–113) to use the actual MemoryManagerAgent and MemoryService APIs:

```python
async def process_message(
    self,
    session_id: str,
    message: str,
    user_id: str | None = None,
    provider: LLMProvider | None = None,
) -> MessageResponse:
    # 1. Validate session
    if not await session_service.session_exists(session_id):
        raise ValueError(f"Session not found: {session_id}")

    prior_history = await self.get_history(session_id)

    # 2. Persist user message
    async with async_session_factory() as session:
        max_seq_result = await session.execute(
            select(func.max(DBMessage.sequence)).where(DBMessage.session_id == session_id)
        )
        max_seq = max_seq_result.scalar_one_or_none() or 0
        user_message = DBMessage(
            id=str(uuid.uuid4()),
            session_id=session_id,
            role="user",
            content=message,
            sequence=max_seq + 1,
        )
        session.add(user_message)
        await session.commit()

    # 3. ★ L1 Context Extraction (if provider available)
    uid = user_id or "anonymous"
    if provider is not None:
        try:
            full_history = prior_history + [{"role": "user", "content": message}]
            l1 = await memory_service.agent.extract_l1(full_history, provider)
            self._l1_context[session_id] = l1
        except Exception:
            # L1 extraction failure → continue without L1 context
            l1 = []
    else:
        l1 = self._l1_context.get(session_id, [])

    # 3b. ★ Load Previous Session Summary
    prev_summary_text = None
    try:
        prev_summary = await memory_service.get_latest_summary(uid)
        if prev_summary:
            prev_summary_text = prev_summary["summary_text"]
            await memory_service.mark_summary_used(prev_summary["id"], session_id)
    except Exception:
        pass  # summary loading failure → proceed without it

    # 4. Generate reply via Hope Engine
    reply = await hope_engine.generate(
        message, prior_history,
        user_id=user_id,
        l1_context=l1,
        previous_summary=prev_summary_text,
    )

    # 5. Persist assistant response
    async with async_session_factory() as session:
        max_seq_result = await session.execute(
            select(func.max(DBMessage.sequence)).where(DBMessage.session_id == session_id)
        )
        max_seq = max_seq_result.scalar_one_or_none() or 0
        assistant_message = DBMessage(
            id=str(uuid.uuid4()),
            session_id=session_id,
            role="assistant",
            content=reply,
            sequence=max_seq + 1,
        )
        session.add(assistant_message)
        await session.commit()

    return MessageResponse(reply=reply, session_id=session_id)
```

**Key changes from current:**
- Remove references to `memory_service.load_memories_for_user()` (doesn't exist)
- Remove references to `memory_service.get_previous_summary()` (doesn't exist — use `get_latest_summary()`)
- Remove `memory_service.agent.retrieve()` call (doesn't exist — retrieval now inside HopeEngine)
- Add L1 context extraction via `memory_service.agent.extract_l1()`
- HopeEngine.generate() now owns memory retrieval internally

### 7.2 close_session() — Functional Extraction Pipeline

Rewrite to use actual MemoryService and MemoryManagerAgent APIs:

```python
async def close_session(
    self,
    session_id: str,
    user_id: str,
    provider: LLMProvider,
) -> dict:
    """Close a session and trigger Memory extraction pipeline."""
    messages = await self.get_history(session_id)
    l1_context = self._l1_context.pop(session_id, [])

    if not messages:
        return {"status": "empty_session", "session_id": session_id}

    # Update session timestamp
    async with async_session_factory() as session:
        await session.execute(
            update(DBSession).where(DBSession.id == session_id)
            .values(updated_at=func.now())
        )
        await session.commit()

    agent = memory_service.agent

    # ── Step 1: Session Summary ──
    summary_result = None
    try:
        summary_result = await agent.summarize_session(messages, provider)
        if summary_result:
            await memory_service.store_summary(
                session_id=session_id,
                user_id=user_id,
                summary_text=summary_result.summary_text,
                key_topics=summary_result.key_topics,
                emotional_arc=summary_result.emotional_arc,
                decisions_mentioned=summary_result.decisions_mentioned,
                unresolved_questions=summary_result.unresolved_questions,
                continuity_hooks=summary_result.continuity_hooks,
            )
    except Exception:
        logger.warning("Session summary generation failed for %s", session_id, exc_info=True)

    # ── Step 2: L2 Temporary Extraction ──
    l2_count = 0
    try:
        existing_l2 = await memory_service.list_memories(
            user_id=user_id, tier="temporary", status="active", limit=50,
        )
        existing_l2_summaries = [m["content"] for m in existing_l2]
        l2_candidates = await agent.extract_l2_candidates(
            l1_context, existing_l2_summaries, provider,
        )
        for candidate in l2_candidates:
            if agent.should_store_l2(candidate.importance, candidate.confidence):
                await memory_service.create_memory(
                    user_id=user_id,
                    content=candidate.content,
                    memory_type=candidate.memory_type,
                    memory_tier="temporary",
                    importance=candidate.importance,
                    confidence=candidate.confidence,
                    source_text=candidate.source_text,
                    source_session_ids=[session_id],
                    source_tier="conversation",
                )
                l2_count += 1
    except Exception:
        logger.warning("L2 extraction failed for %s", session_id, exc_info=True)

    # ── Step 3: L3 Core Candidate Extraction ──
    l3_count = 0
    try:
        existing_l3 = await memory_service.list_memories(
            user_id=user_id, tier="core", status="active", limit=50,
        )
        existing_l3_summaries = [m["content"] for m in existing_l3]
        l3_candidates = await agent.extract_l3_candidates(
            l1_context,
            existing_l2_summaries if 'existing_l2_summaries' in dir() else [],
            existing_l3_summaries,
            provider,
        )
        for candidate in l3_candidates:
            if agent.should_propose_l3(candidate.importance, candidate.confidence):
                await memory_service.create_candidate(
                    user_id=user_id,
                    proposed_content=candidate.content,
                    proposed_type=candidate.memory_type,
                    proposed_tier="core",
                    source_text=candidate.source_text,
                    source_session_ids=[session_id],
                    importance=candidate.importance,
                    confidence=candidate.confidence,
                    reason=candidate.reason,
                )
                l3_count += 1
    except Exception:
        logger.warning("L3 extraction failed for %s", session_id, exc_info=True)

    return {
        "status": "closed",
        "session_id": session_id,
        "summary_generated": summary_result is not None,
        "l2_created": l2_count,
        "l3_candidates": l3_count,
    }
```

### 7.3 agent Property — Add to MemoryService

The `memory_service.agent` reference used above requires a new property on MemoryService:

```python
# In backend/services/memory_service.py — ADD:

@property
def agent(self):
    """Lazy-loaded MemoryManagerAgent singleton."""
    if not hasattr(self, '_agent'):
        from engine.memory.agent import MemoryManagerAgent
        self._agent = MemoryManagerAgent(memory_service=self)
    return self._agent
```

This is the ONLY change to `memory_service.py` for PR-4. It provides a lazy singleton accessor so ConversationService can call `memory_service.agent.extract_l1()` etc.

---

## 8. Change 3 — MemoryManagerAgent Extraction

**File:** `backend/engine/memory/agent.py`
**Action:** MODIFY

### 8.1 Current State of Extraction Methods

All four extraction methods already have:
- ✅ Prompt formatting (delegated to `MemoryExtractor` / `SessionSummarizer`)
- ✅ LLM provider call with correct `max_tokens` and `temperature`
- ✅ Response parsing (delegated to `MemoryExtractor.parse_*()` / `SessionSummarizer.parse()`)
- ✅ `try/except Exception → return []` (or `None` for summarize)

**However**, upon inspection, lines 161–228 show that the LLM call is already written:

```python
raw = await provider.generate(
    [{"role": "user", "content": prompt}],
    max_tokens=300,
    temperature=0.3,
)
return self._extractor.parse_l1_response(raw)
```

These methods are **already functional** — they accept `provider: LLMProvider` and call it. The "stub" classification from PR-3 was because they weren't being CALLED by anything. PR-4's job is to:
1. Ensure they work correctly end-to-end
2. Call them from ConversationService.close_session()
3. Call extract_l1 from ConversationService.process_message()

### 8.2 Verification Checklist

| Method | Prompt Formatted | Provider Called | Response Parsed | Error Handled |
|--------|:---:|:---:|:---:|:---:|
| `extract_l1()` | ✅ | ✅ | ✅ | ✅ returns `[]` |
| `extract_l2_candidates()` | ✅ | ✅ | ✅ | ✅ returns `[]` |
| `extract_l3_candidates()` | ✅ | ✅ | ✅ | ✅ returns `[]` |
| `summarize_session()` | ✅ | ✅ | ✅ | ✅ returns `None` |

### 8.3 Required Changes

**None** — the methods are already functional. PR-4's changes are exclusively in the CALLERS:

- `ConversationService.process_message()` → calls `agent.extract_l1()`
- `ConversationService.close_session()` → calls `agent.summarize_session()`, `agent.extract_l2_candidates()`, `agent.extract_l3_candidates()`

**Verification:** Run `close_session()` end-to-end with a real or mock LLM provider → verify memory_service receives created memories and candidates.

---

## 9. Change 4 — SessionSummarizer

**File:** `backend/engine/memory/summarizer.py`
**Action:** MODIFY (verification-only; may need minor fixes)

### 9.1 Current State

The `SessionSummarizer` class is complete:

- `format_prompt(messages)` — formats messages into the extraction prompt
- `parse(raw)` — parses JSON response into `SessionSummaryResult`

The `MemoryManagerAgent.summarize_session()` already calls both methods and returns a `SessionSummaryResult`.

### 9.2 Verification

Verify that:
1. `format_prompt()` correctly serializes the message list
2. `parse()` handles: valid JSON, markdown-wrapped JSON, empty response, invalid JSON
3. The prompt matches the architecture spec §3.8 format

If any gap is found, fix it. Otherwise, this file is verify-only.

---

## 10. Change 5 — PromptBuilder Anti-Creepiness

**File:** `backend/engine/prompt/builder.py`
**Action:** MODIFY

### 10.1 Current State

`_append_memory_context()` (lines 186–272) formats memory sections in the prompt. The format is correct per the architecture spec. However, the **anti-creepiness behavior instructions** from §7.6 are not included.

### 10.2 Required Addition

After the `[Long-term Memories]` section header, add a guidance block that instructs the LLM how to use memories:

```python
_MEMORY_USAGE_GUIDANCE = (
    "\n\n## Memory Usage Guidelines\n\n"
    "You have access to memories about the user. Use them with care:\n\n"
    "- Weave memories naturally into conversation. Never say 'according to my records' "
    "or 'my memory shows' or 'the database indicates'.\n"
    "- Reference at most ONE memory per response, unless the user explicitly asks "
    "about their past or memories.\n"
    "- The user's current statement ALWAYS overrides stored memory. If the user says "
    "something that contradicts a memory, trust the user — the memory may be outdated.\n"
    "- If unsure whether to reference a memory, DON'T. The cost of feeling invasive "
    "is higher than the cost of not referencing a relevant memory.\n"
    "- Never list memories as bullet points unless the user asks 'what do you remember "
    "about me?'\n"
    "- Do not mention dates, timestamps, or session numbers. Say 'you mentioned before' "
    "not 'according to the July 5th conversation'.\n"
)
```

### 10.3 Insertion Point

Insert `_MEMORY_USAGE_GUIDANCE` into the system prompt when memory context is present. In `_append_memory_context()`, prepend it to the first memory section:

```python
if memory.l3_memories:
    parts.append(_MEMORY_USAGE_GUIDANCE)  # ← NEW LINE
    l3_lines = []
    # ... existing L3 formatting ...
```

**Alternative approach:** Append it once at the beginning of the memory block (before any section), so it appears only once regardless of which tiers have content:

```python
if parts:  # If any memory section will be added
    parts.insert(0, _MEMORY_USAGE_GUIDANCE)
```

**Recommended:** Insert once at the top of the memory block (insert at index 0 after all sections are built, before returning).

### 10.4 No Other Changes

The budget enforcement in `_append_memory_context()` (L3≤400 chars, L2≤300 chars, L1≤200 chars using `budget_* * 1.5` char-count approximation) is already correct from PR-3. Do NOT change the budget logic.

---

## 11. Change 6 — MemoryService Additions

**File:** `backend/services/memory_service.py`
**Action:** MODIFY (one property addition only)

### 11.1 agent Property

Add after the `MemoryService` class methods (before module-level singleton):

```python
@property
def agent(self):
    """Lazy-loaded MemoryManagerAgent singleton.
    
    Returns a MemoryManagerAgent wired to this MemoryService instance.
    The agent is created once and cached for the lifetime of the service.
    """
    if not hasattr(self, '_agent'):
        from engine.memory.agent import MemoryManagerAgent
        self._agent = MemoryManagerAgent(memory_service=self)
    return self._agent
```

This is the ONLY change to `memory_service.py`. All existing CRUD, logging, and query methods are unchanged.

### 11.2 create_candidate Method — Verify Exists

Verify that `memory_service.create_candidate()` exists and accepts:
- `user_id`, `proposed_content`, `proposed_type`, `proposed_tier`
- `source_text`, `source_session_ids`, `importance`, `confidence`, `reason`

If it doesn't exist, PR-4 must add it. Check: `memory_candidate.py` model exists from PR-1. The create_candidate method should follow the same pattern as `create_memory()`:

```python
async def create_candidate(
    self,
    *,
    user_id: str,
    proposed_content: str,
    proposed_type: str,
    proposed_tier: str = "core",
    source_text: str | None = None,
    source_session_ids: list[str] | None = None,
    importance: float = 0.5,
    confidence: float = 0.5,
    reason: str | None = None,
) -> str:
    """Create an L3 memory candidate. Returns candidate ID."""
    validate_memory_type(proposed_type)
    
    candidate_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(days=7)
    
    async with async_session_factory() as session:
        candidate = CandidateModel(
            id=candidate_id,
            user_id=user_id,
            proposed_content=proposed_content,
            proposed_type=proposed_type,
            proposed_tier=proposed_tier,
            source_text=source_text,
            source_session_ids=source_session_ids or [],
            importance=importance,
            confidence=confidence,
            reason=reason,
            status="pending_review",
            expires_at=expires_at,
            created_at=now,
        )
        session.add(candidate)
        await session.commit()
    
    return candidate_id
```

---

## 12. Session-End Extraction Pipeline

### 12.1 Execution Order

```
close_session(session_id, user_id, provider)
│
├─ 1. Load messages + pop L1 context
│
├─ 2. ★ Session Summary (runs FIRST)
│      └─ Input: full session messages
│      └─ Output: SessionSummaryResult → stored in session_summaries table
│      └─ Failure: log warning, continue
│
├─ 3. ★ L2 Temporary Extraction (runs SECOND)
│      └─ Input: L1 context + existing L2 summaries (for dedup)
│      └─ Output: ExtractionCandidates → auto-store as tier=temporary
│      └─ Filter: importance ≥ 0.3
│      └─ Failure: log warning, continue
│
├─ 4. ★ L3 Core Candidate Extraction (runs THIRD)
│      └─ Input: L1 context + existing L2 + existing L3 summaries (for dedup)
│      └─ Output: ExtractionCandidates → store in memory_candidates table
│      └─ Filter: importance ≥ 0.5 AND confidence ≥ 0.5
│      └─ Failure: log warning, continue
│
└─ 5. Return result dict
```

### 12.2 Async Execution

The extraction chain runs **synchronously within the close_session() call** (not as a background task in PR-4). Each step depends on the previous step's output (summary is used by L2, L2 summaries by L3). This is acceptable because close_session() is called explicitly by the API, not during the hot response path.

**Sprint 5.3** may move this to a background task queue for production scale.

### 12.3 Dedup Strategy

- **L2 dedup:** Pass existing L2 content summaries to `extract_l2_candidates()`. The LLM prompt instructs it to skip duplicates.
- **L3 dedup:** Pass existing L2 + L3 content summaries to `extract_l3_candidates()`. The LLM prompt instructs it to skip duplicates.
- **Post-extraction dedup:** Not required in PR-4 (LLM-based dedup is sufficient for initial implementation). PR-6 will add programmatic keyword-overlap dedup if needed.

---

## 13. Error Handling & Fallback

### 13.1 Retrieval Failure (Hot Path)

```
MemoryManagerAgent.retrieve() fails
  → HopeEngine logs warning
  → memory_context = None
  → PromptBuilder builds prompt without memory sections
  → Response is generated normally (no memory enhancement)
  → User sees a normal response — not an error
```

**Principle:** Memory is an enhancement, not a requirement. If retrieval fails, the conversation continues without memory. The user should never see "memory retrieval failed."

### 13.2 L1 Extraction Failure (Hot Path)

```
MemoryManagerAgent.extract_l1() fails
  → ConversationService logs warning
  → l1 = [] (empty)
  → No L1 context injected
  → Response is generated without L1 context
```

### 13.3 Session-End Extraction Failure (Cold Path)

```
SessionSummarizer fails
  → log warning, summary_result = None
  → Continue to L2 extraction

L2 extraction fails
  → log warning, l2_count = 0
  → Continue to L3 extraction

L3 extraction fails
  → log warning, l3_count = 0
  → Return partial result dict
```

**Principle:** Each extraction step is independent for failure purposes. A summary failure does not block L2 extraction. An L2 failure does not block L3.

### 13.4 LLM Provider Unavailable

If `provider.generate()` raises an exception, all extraction methods already return empty results (`[]` or `None`). The caller logs a warning and continues. This behavior is already implemented in `agent.py` lines 169-170, 189-190, 210-211, 227-228.

### 13.5 ConversationService Fallback

If `provider` is None when calling `process_message()`:
- L1 extraction is skipped
- `l1_context` comes from the in-memory dict (may be empty)
- HopeEngine generates response without memory

If `provider` is None when calling `close_session()`:
- **This should not happen.** close_session() requires a provider. The API endpoint that calls close_session() must provide one.

---

## 14. Dependency Direction

### 14.1 Dependency Graph (Post PR-4)

```
conversation_service.py
  ├──→ services/memory_service.py  (module singleton)
  ├──→ engine/coordinator.py       (hope_engine singleton)
  └──→ engine/provider/base.py    (LLMProvider type)

engine/coordinator.py
  ├──→ engine/prompt/builder.py
  ├──→ engine/state/manager.py
  ├──→ engine/strategy/selector.py
  ├──→ engine/safety/engine.py
  ├──→ engine/persona/manager.py
  ├──→ engine/provider/base.py
  ├──→ engine/validator/response.py
  └──→ engine/memory/models.py    (RetrievalResult — runtime import)

engine/memory/agent.py
  ├──→ engine/memory/retriever.py
  ├──→ engine/memory/extractor.py
  ├──→ engine/memory/evaluator.py
  ├──→ engine/memory/summarizer.py
  ├──→ engine/memory/models.py
  └──→ services/memory_service.py  (lazy import in __init__)

engine/prompt/builder.py
  └──→ engine/memory/models.py    (RetrievalResult — runtime import)
```

### 14.2 Forbidden Dependencies (Enforced by CI)

| Module | Must NOT Import |
|--------|-----------------|
| `engine/memory/*` | `api/`, `evaluation/`, `engine/hope/`, `engine/prompt/`, `frontend/` |
| `engine/prompt/builder.py` | `services/memory_service.py`, `engine/memory/agent.py` |
| `services/memory_service.py` | `engine/coordinator.py`, `engine/prompt/builder.py`, `services/conversation_service.py` |
| `engine/coordinator.py` | `services/memory_service.py` (uses agent interface, not service directly) |

### 14.3 One-Way Rule

```
Hope Engine → MemoryManagerAgent → MemoryService → Database

MemoryService NEVER imports Hope Engine.      ✅ (verified)
PromptBuilder NEVER imports MemoryService.    ✅ (verified)
MemoryRetriever NEVER imports MemoryService.  ✅ (verified)
```

---

## 15. Configuration Reference

All settings already exist in `backend/config/settings.py` from PR-1. No new settings are needed.

| Setting | Value | Used By |
|---------|-------|---------|
| `MEMORY_INJECTION_BUDGET_L1` | 200 | PromptBuilder |
| `MEMORY_INJECTION_BUDGET_L2` | 300 | PromptBuilder |
| `MEMORY_INJECTION_BUDGET_L3` | 400 | PromptBuilder |
| `MEMORY_INJECTION_BUDGET_TOTAL` | 900 | PromptBuilder |
| `MEMORY_L2_EXPIRY_DAYS` | 30 | MemoryService.create_memory() |
| `MEMORY_L3_MAX_COUNT` | 100 | MemoryService._enforce_count_cap() |
| `MEMORY_L2_MAX_COUNT` | 150 | MemoryService._enforce_count_cap() |
| `MEMORY_EXTRACTION_L2_FREQUENCY` | 1 | close_session() — every session |
| `MEMORY_EXTRACTION_L3_FREQUENCY` | 5 | close_session() — every 5th session (PR-4: run every session for now) |
| `SESSION_SUMMARY_MAX_TOKENS` | 500 | SessionSummarizer |
| `SESSION_SUMMARY_RETENTION_COUNT` | 5 | MemoryService.get_latest_summary() |
| `SESSION_SUMMARY_MAX_AGE_DAYS` | 7 | MemoryService.get_latest_summary() |

---

## 16. Acceptance Criteria

### AC-1: Memory Flows to Prompt
**Given** a user with stored L3 core memories
**When** the user sends a message
**Then** `HopeEngine.generate()` retrieves relevant memories, passes them to PromptBuilder, and the system prompt contains a `[Long-term Memories]` section with the user's memories.

### AC-2: L1 Context Extraction
**Given** a conversation with at least one user message
**When** `process_message()` is called with a valid LLM provider
**Then** L1 context facts are extracted and passed to the engine, appearing in `[Current Context]` in the system prompt.

### AC-3: Session Summary Generation
**Given** a completed conversation session
**When** `close_session()` is called
**Then** a session summary is generated and stored via `MemoryService.store_summary()`.

### AC-4: L2 Temporary Extraction
**Given** a completed conversation session
**When** `close_session()` completes
**Then** L2 temporary memories are created for information relevant in the next 30 days. L2 memories have `tier="temporary"` and `user_approved=False`.

### AC-5: L3 Core Candidate Extraction
**Given** a completed conversation session with cross-session themes
**When** `close_session()` completes
**Then** L3 core memory candidates are created in `memory_candidates` table with `status="pending_review"`.

### AC-6: Graceful Degradation — Retrieval
**Given** MemoryService or MemoryManagerAgent throws an exception
**When** `HopeEngine.generate()` calls memory retrieval
**Then** the engine logs a warning and proceeds without memory. The user receives a normal response.

### AC-7: Graceful Degradation — Extraction
**Given** the LLM provider throws an exception during extraction
**When** `close_session()` runs
**Then** each extraction step fails independently. A summary failure doesn't block L2. An L2 failure doesn't block L3.

### AC-8: DI Constructor Pattern
**Given** `HopeEngine.__init__()`
**When** constructed without `memory_agent`
**Then** the engine operates in backward-compatible mode (memory_context must be passed externally).

### AC-9: retrieval_count Incremented
**Given** a memory is retrieved and injected into a prompt
**When** `MemoryManagerAgent.retrieve()` completes
**Then** `retrieval_count` is incremented on the MemoryModel for each injected memory.

### AC-10: Retrieval Logging
**Given** a retrieval with session_id
**When** `MemoryManagerAgent.retrieve()` is called with session_id
**Then** `MemoryService.log_retrieval()` is called with before/after injection data.

### AC-11: Anti-Creepiness Rules in Prompt
**Given** memory context with L3 memories
**When** PromptBuilder builds the system prompt
**Then** the prompt includes memory usage guidelines per §7.6 (no timestamps, one reference per response, etc.).

### AC-12: Dependency Direction
**Given** the full codebase
**When** CI runs dependency direction tests
**Then** no forbidden imports exist. Memory module does not import API, evaluation, Hope Engine, Prompt Builder, or frontend.

### AC-13: No Schema Changes
**Given** the database from PR-2
**When** `alembic upgrade head` runs
**Then** no new migrations are generated. PR-4 makes zero schema changes.

### AC-14: All Existing Tests Pass
**Given** the full test suite (1786 tests at PR-3 merge)
**When** PR-4 tests are added and the full suite runs
**Then** all existing tests continue to pass. Zero regressions.

---

## 17. Required Tests

### 17.1 Test Matrix

| # | File | Tests | Category |
|---|------|:-----:|----------|
| 1 | `test_coordinator_memory.py` | ≥15 | HopeEngine + MemoryAgent integration |
| 2 | `test_conversation_service_memory.py` | ≥15 | ConversationService memory wiring |
| 3 | `test_session_end_extraction.py` | ≥12 | close_session() extraction pipeline |
| 4 | `test_prompt_builder_memory.py` | ≥8 | Anti-creepiness rules + memory format |
| 5 | `test_memory_agent_extraction.py` | ≥10 | L1/L2/L3 extraction method tests |
| 6 | `test_session_summarizer.py` | ≥8 | SessionSummarizer format + parse |
| **Total** | | **≥68** | |

### 17.2 test_coordinator_memory.py — ≥15 tests

| # | Test | What It Validates |
|---|------|-------------------|
| 1 | `test_generate_with_memory_agent` | Engine calls agent.retrieve() when memory_agent injected |
| 2 | `test_generate_without_memory_agent` | Backward compat — no retrieval when agent is None |
| 3 | `test_generate_with_external_memory_context` | External memory_context overrides internal retrieval |
| 4 | `test_memory_context_passed_to_prompt_builder` | RetrievalResult reaches PromptBuilder.build() |
| 5 | `test_retrieval_failure_graceful_degradation` | agent.retrieve() throws → engine proceeds without memory |
| 6 | `test_generate_with_l1_context` | L1 context injected into RetrievalResult |
| 7 | `test_generate_all_7_stages` | Each stage (ARRIVAL..SAFETY) passed correctly to agent |
| 8 | `test_safety_forced_skips_state_manager` | Safety crisis still gets SAFETY stage |
| 9 | `test_memory_pipeline_order` | Retrieval happens after state+strategy, before prompt |
| 10 | `test_generate_returns_response_with_memory` | End-to-end: message → memory → response |
| 11 | `test_generate_returns_response_without_memory` | End-to-end without memory agent |
| 12 | `test_memory_agent_not_called_when_context_provided` | External context skips internal retrieval |
| 13 | `test_user_id_none_skips_retrieval` | No user_id → no retrieval (anonymous user) |
| 14 | `test_empty_memories_does_not_crash` | Agent returns empty RetrievalResult → normal response |
| 15 | `test_di_constructor_allows_mock_agent` | Mock MemoryManagerAgent injectable for testing |

### 17.3 test_conversation_service_memory.py — ≥15 tests

| # | Test | What It Validates |
|---|------|-------------------|
| 1 | `test_process_message_extracts_l1` | L1 extraction called with messages + provider |
| 2 | `test_process_message_l1_failure_continues` | L1 failure → process_message continues |
| 3 | `test_process_message_returns_response` | Full pipeline returns MessageResponse |
| 4 | `test_process_message_persists_messages` | User + assistant messages persisted to DB |
| 5 | `test_process_message_no_provider_skips_l1` | provider=None → L1 skipped |
| 6 | `test_l1_context_stored_per_session` | L1 context stored in _l1_context dict |
| 7 | `test_l1_context_retrieved_on_next_message` | Second message gets previous L1 context |
| 8 | `test_close_session_triggers_summary` | close_session() calls summarize_session() |
| 9 | `test_close_session_triggers_l2_extraction` | L2 extraction called during session close |
| 10 | `test_close_session_triggers_l3_extraction` | L3 candidate extraction called during session close |
| 11 | `test_close_session_empty_messages` | Empty session returns {"status": "empty_session"} |
| 12 | `test_close_session_clears_l1_context` | L1 context dict cleared on session close |
| 13 | `test_close_session_summary_failure_continues` | Summary failure → L2/L3 still run |
| 14 | `test_close_session_l2_failure_continues` | L2 failure → L3 still runs |
| 15 | `test_close_session_returns_result_dict` | Result dict has expected keys + counts |

### 17.4 test_session_end_extraction.py — ≥12 tests

| # | Test | What It Validates |
|---|------|-------------------|
| 1 | `test_full_extraction_pipeline_with_mock_provider` | Full pipeline: summary → L2 → L3 |
| 2 | `test_summary_stored_in_database` | store_summary() writes to session_summaries table |
| 3 | `test_l2_memories_created_with_correct_tier` | L2 memories have tier="temporary" |
| 4 | `test_l3_candidates_created_with_pending_status` | L3 candidates have status="pending_review" |
| 5 | `test_l2_filter_respects_importance_threshold` | importance < 0.3 → not stored |
| 6 | `test_l3_filter_respects_dual_threshold` | importance < 0.5 OR confidence < 0.5 → not stored |
| 7 | `test_extraction_with_existing_memories_dedup` | Existing L2/L3 provided to extraction prompt |
| 8 | `test_summary_used_by_next_session` | get_latest_summary() returns stored summary |
| 9 | `test_l2_count_returned_in_result` | Result dict has correct l2_created count |
| 10 | `test_l3_count_returned_in_result` | Result dict has correct l3_candidates count |
| 11 | `test_all_extraction_steps_independent` | Each step failure doesn't block subsequent steps |
| 12 | `test_real_in_memory_db_pipeline` | End-to-end with in-memory SQLite + mock LLM |

### 17.5 test_prompt_builder_memory.py — ≥8 tests

| # | Test | What It Validates |
|---|------|-------------------|
| 1 | `test_anti_creepiness_guidance_included` | Memory usage guidelines present when L3 memories exist |
| 2 | `test_anti_creepiness_not_included_without_memory` | No guidance when memory_context is None |
| 3 | `test_l3_section_includes_type_and_importance` | Format: `{content} ({type} · importance: {score})` |
| 4 | `test_l2_section_present` | `[Recent Context]` section appears |
| 5 | `test_l1_section_present` | `[Current Context]` section appears |
| 6 | `test_previous_summary_section_present` | `[Previous Session Summary]` appears |
| 7 | `test_budget_enforcement_l3` | L3 char limit enforced |
| 8 | `test_no_memory_sections_when_empty` | All fields empty → no memory sections in prompt |

### 17.6 test_memory_agent_extraction.py — ≥10 tests

| # | Test | What It Validates |
|---|------|-------------------|
| 1 | `test_extract_l1_returns_strings` | extract_l1() returns list[str] |
| 2 | `test_extract_l1_empty_messages` | Empty message list → empty result |
| 3 | `test_extract_l2_returns_candidates` | extract_l2_candidates() returns list[ExtractionCandidate] |
| 4 | `test_extract_l2_with_existing_summaries` | Dedup: existing L2 summaries passed to prompt |
| 5 | `test_extract_l3_returns_candidates` | extract_l3_candidates() returns list[ExtractionCandidate] |
| 6 | `test_extract_l3_with_all_contexts` | L1 + L2 + L3 summaries passed to prompt |
| 7 | `test_extraction_provider_failure_returns_empty` | LLM error → [], not exception |
| 8 | `test_summarize_session_returns_result` | summarize_session() returns SessionSummaryResult |
| 9 | `test_summarize_session_provider_failure_returns_none` | LLM error → None |
| 10 | `test_should_store_l2_threshold` | importance >= 0.3 + confidence check |

### 17.7 test_session_summarizer.py — ≥8 tests

| # | Test | What It Validates |
|---|------|-------------------|
| 1 | `test_format_prompt_includes_messages` | Messages serialized into prompt |
| 2 | `test_parse_valid_json` | Valid JSON → SessionSummaryResult |
| 3 | `test_parse_markdown_wrapped_json` | Markdown code block → parsed correctly |
| 4 | `test_parse_invalid_json_returns_none` | Invalid JSON → None |
| 5 | `test_parse_empty_string_returns_none` | Empty response → None |
| 6 | `test_summary_result_has_all_fields` | summary_text, key_topics, emotional_arc, etc. |
| 7 | `test_format_prompt_handles_long_messages` | Long conversation truncated correctly |
| 8 | `test_format_prompt_chinese_language` | Prompt instructs LLM to output Chinese |

---

## 18. CQE Gate — M3 + M5 Validation

### 18.1 Required Thresholds (per §8.2)

| Metric | Threshold | Validation |
|--------|-----------|------------|
| **M3 Helpfulness** | ≥ 2.8 | Response quality with memory vs without |
| **M5 Intrusiveness** | ≥ 0.70 | Anti-creepiness rules effective |

### 18.2 Validation Method

1. **M3 Helpfulness:** A/B comparison — responses with memory_context vs without. LLM judge scores on:
   - Relevance: Did the memory-referencing response better address the user's concern?
   - Naturalness: Was the memory reference woven in naturally, not mechanically?
   - Depth: Did the memory enable deeper reflection?

2. **M5 Intrusiveness:** Scan responses for anti-patterns:
   - "根据记录" / "根据我的记忆" / "数据库显示" → violation
   - Explicit timestamps ("7月5日的对话中") → violation
   - Multiple memory references in one response → violation
   - Memory reference when user's current message contradicts it → violation

### 18.3 CQE Run

```bash
cd backend
python -m evaluation.runner.pipeline \
    --benchmark memory_continuity_v1 \
    --metrics M3,M5 \
    --output DM6_PR4_VALIDATION.json
```

### 18.4 If Thresholds Not Met

| Symptom | Likely Cause | Fix |
|---------|-------------|-----|
| M3 < 2.8 | Memories not relevant to current topic | Tune retrieval weights (PR-6) |
| M3 < 2.8 | Memory injection feels mechanical | Improve anti-creepiness prompt instructions |
| M5 < 0.70 | "根据记录" appearing in responses | Strengthen anti-creepiness prompt rules |
| M5 < 0.70 | Too many memory references | Add "one reference per response" enforcement |

---

## 19. Explicit Out-of-Scope Items

These items are explicitly NOT part of PR-4:

| Item | Why Out of Scope | Target |
|------|------------------|--------|
| Retrieval algorithm changes | Frozen since PR-3 | — |
| Signal weight tuning | Requires CQE data from PR-6 | PR-6 |
| New database migrations | Schema frozen since PR-1 | — |
| Memory Panel API endpoints | Separate user-facing concern | PR-5 |
| Frontend Memory Panel UI | Requires API endpoints first | PR-5 |
| Safety classifier (content safety at extraction) | Requires sensitive-content detection model | PR-5 |
| User confirmation flow (approve/reject L3 candidates) | Requires API + frontend | PR-5 |
| Export functionality | Requires API | PR-5 |
| ImportanceEvaluator — full 5-factor computation | Current heuristic is sufficient | Sprint 5.3 |
| Maintenance scheduler (L2 expiry, importance decay) | Background task infrastructure needed | Sprint 5.3 |
| Embedding or vector search | Requires embedding model integration | Sprint 5.3 |
| L2→L3 auto-upgrade | Requires multi-session accumulation data | Sprint 5.3 |
| CQE benchmark changes | DM-6 boundary — benchmark is frozen | — |
| Config setting additions | All settings exist from PR-1 | — |

---

## 20. Frozen Architecture Constraints

These constraints from the architecture specification CANNOT be violated by PR-4:

| # | Constraint | Source |
|---|------------|--------|
| **C1** | 9 canonical memory types are frozen | 08_MEMORY_SYSTEM_DESIGN.md §2.4 |
| **C2** | Three-tier architecture (L1/L2/L3) is frozen | 08_MEMORY_SYSTEM_DESIGN.md §4.1 |
| **C3** | L3 requires user confirmation; L2 does not | 08_MEMORY_SYSTEM_DESIGN.md §3.2 |
| **C4** | HTTP boundary: evaluation never imports backend | DM-6 Contract |
| **C5** | Memory injection budget: ≤ 900 tokens total | 08_MEMORY_SYSTEM_DESIGN.md §5.4 |
| **C6** | Describe-Don't-Label rule for all memory content | 08_MEMORY_SYSTEM_DESIGN.md §2.4 |
| **C7** | Source tracking required for all L3 memories | 08_MEMORY_SYSTEM_DESIGN.md §2.7 |
| **C8** | CQE benchmark v1 is the validation gate | DM-6 Contract |
| **C9** | No circular dependencies between Memory and Hope Engine | 08_MEMORY_SYSTEM_DESIGN.md §6.3 |
| **C10** | `eval-user-*` prefix for evaluation user IDs | DM-6 Contract |
| **C11** | Hope Engine MUST NOT access the database directly | Sprint 2 Contract |
| **C12** | MemoryService NEVER imports Hope Engine | PR-3 verified |
| **C13** | PromptBuilder NEVER imports MemoryService | PR-3 verified |
| **C14** | Retrieval signal weights frozen (0.45/0.30/0.25) | PR-3 frozen |
| **C15** | Type-priority table frozen (7 stages × multipliers) | PR-3 frozen |
| **C16** | Budget caps frozen (L3≤400, L2≤300) | PR-3 frozen |

---

## Appendix A: Files Changed Summary

| Action | File | Lines Changed (est.) |
|--------|------|:---:|
| **MODIFY** | `backend/engine/coordinator.py` | +30 |
| **REWRITE** | `backend/services/conversation_service.py` | ~150 |
| **MODIFY** | `backend/engine/prompt/builder.py` | +25 |
| **MODIFY** | `backend/engine/memory/agent.py` | verify-only (extraction already functional) |
| **MODIFY** | `backend/engine/memory/summarizer.py` | verify-only |
| **MODIFY** | `backend/engine/memory/extractor.py` | verify-only (prompts + parsers complete) |
| **MODIFY** | `backend/services/memory_service.py` | +12 (agent property + create_candidate if missing) |
| **VERIFY-ONLY** | 13 files | 0 |

---

## Appendix B: Implementation Order

```
1. memory_service.py        — Add agent property + verify create_candidate exists
2. coordinator.py           — Add memory_agent DI parameter + internal retrieval
3. conversation_service.py  — Rewrite process_message + close_session
4. builder.py               — Add anti-creepiness guidance
5. summarizer.py            — Verify/verify-only
6. agent.py                 — Verify extraction methods functional
7. Tests                    — Write all 6 test files (≥68 tests)
8. CQE Validation           — Run M3 + M5 benchmarks
```

---

## Appendix C: Key Design Decisions

### C.1 Why HopeEngine Owns Retrieval (Not ConversationService)

**Current (broken) state:** ConversationService manually loads memories and calls agent.retrieve(), then passes the result to HopeEngine. This violates the architecture's vision of HopeEngine as the intelligence orchestrator.

**PR-4 state:** HopeEngine calls agent.retrieve() internally. ConversationService just calls engine.generate().

**Rationale:**
- Single responsibility: ConversationService manages sessions + history. HopeEngine manages intelligence (including memory).
- Testability: HopeEngine can be tested with a mock MemoryManagerAgent without involving ConversationService.
- Future-proof: When embedding search arrives (Sprint 5.3), only HopeEngine's retrieval call changes — ConversationService is untouched.

### C.2 Why L1 Extraction Happens in ConversationService (Not HopeEngine)

L1 extraction requires the full conversation history (including the current message just persisted). ConversationService owns history — it has the complete message list. Moving extraction to ConversationService avoids passing the full history into HopeEngine twice.

### C.3 Why Session-End Extraction Is Synchronous (Not Background Task)

PR-4 runs extraction synchronously in close_session():
- Simpler implementation (no task queue infrastructure)
- Easier debugging (errors surface immediately)
- Low volume (close_session is called explicitly, not on every message)

Sprint 5.3 will introduce background task execution for production scale.

### C.4 Why memory_agent Defaults to None (Not Auto-Constructed)

HopeEngine defaults `memory_agent=None` rather than auto-constructing a MemoryManagerAgent:
- Backward compatibility: tests that construct HopeEngine without MemoryManagerAgent continue to work
- Explicit wiring: the production code explicitly wires the dependency
- No hidden imports: auto-construction would require importing MemoryManagerAgent inside HopeEngine.__init__(), violating the dependency direction principle (engine should not import services)

The production wiring happens when the singleton is created (in main.py or a factory).

---

> PR-4 closes the loop. After PR-4, Hope understands who the user is across conversations.
>
> Memory flows from storage → retrieval → prompt → response — the full pipeline is alive.

---

**FROZEN.** This document is the implementation specification for Sprint 5.2 PR-4.
All implementation shall reference the section numbers above.
Changes require a CTO-authorized amendment.
