# Sprint 5 Architecture Plan

**Status:** Design Document — Pending Review
**Author:** CTO / Design Authority
**Date:** 2026-07-18
**Scope:** `backend/` — Foundation, User Identity, Conversation Persistence, Memory Read Path

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [Current State Audit (Post-Sprint 4)](#2-current-state-audit-post-sprint-4)
3. [Architecture Bottleneck Analysis](#3-architecture-bottleneck-analysis)
4. [Sprint 5 Scope Decision](#4-sprint-5-scope-decision)
5. [Phase P6: Conversation Persistence](#5-phase-p6-conversation-persistence)
6. [Phase P7: User Identity + user_id Wiring](#6-phase-p7-user-identity--user_id-wiring)
7. [Phase P8: Memory Read Path](#7-phase-p8-memory-read-path)
8. [Memory System Entry Decision](#8-memory-system-entry-decision)
9. [Conversation Service DB Migration](#9-conversation-service-db-migration)
10. [UI Productization Architecture Impact](#10-ui-productization-architecture-impact)
11. [Sprint 6 Preview](#11-sprint-6-preview)
12. [Risk Analysis](#12-risk-analysis)
13. [Design Decisions](#13-design-decisions)

---

## 1. Executive Summary

Sprint 4 delivered the Safety Layer (P3.1–P5): CrisisDetector, ToneMonitor, BoundaryGuard, and coordinator wiring. The engine now has a complete 10-stage V2 pipeline with pre-generation safety assessment and post-generation boundary enforcement.

**Sprint 5 is the Foundation Sprint.** It addresses the single largest architectural gap: **data has no persistence.** Conversations, sessions, and user identity exist only in memory — lost on every restart. The DB layer has been scaffolded (models, migrations, session factory) but never wired to the runtime services. Without this foundation, Reflection Engine (needs conversation history), Memory System (needs user identity + persistence), and Growth Mirror (needs both) cannot function.

**Sprint 5 delivers:** Conversation persistence, user identity (anonymous), `user_id` wiring through the full stack, and the Memory read path (retrieval → context injection) as a forward-looking capability. The Memory write path (candidate extraction) is deferred to Sprint 6 alongside the Reflection Engine — they share a dependency: reflections are the source for memory candidates.

---

## 2. Current State Audit (Post-Sprint 4)

### 2.1 What Is Complete

| Module | Status | Test Coverage |
|--------|--------|---------------|
| HopeEngine V1 (7-stage pipeline) | ✅ Complete | ~8 engine tests |
| SafetyLayer (crisis + tone + boundary) | ✅ Complete | ✅ Unit tested |
| Coordinator P5 wiring | ✅ Complete | ✅ Integration tested |
| PromptBuilder + safety context | ✅ Complete | ✅ Unit tested |
| API routes (health, session, message, history) | ✅ Complete | ⚠️ Partial |
| ConversationService + SessionService | ✅ Complete | ⚠️ Partial |
| Frontend (Landing, Welcome, Chat) | ✅ Complete | ❌ |
| CQE Framework (DM-1 through DM-7) | ✅ Complete | ✅ 1224+ tests |
| DB infrastructure (engine, session, Base) | ✅ Scaffolded | ❌ Not tested |
| DB models (User, Reflection, Memory, etc.) | ✅ Scaffolded | ❌ Not tested |
| Alembic migration (001_initial_schema) | ✅ Created | ❌ Not run |

### 2.2 What Is Scaffolded But Not Wired

```
backend/db/
├── base.py                              # DeclarativeBase ✅
├── session.py                           # async engine + session factory ✅
├── __init__.py                          # Public exports ✅
├── models/
│   ├── __init__.py                      # Exports all 5 models ✅
│   ├── user.py                          # User (id, is_anonymous) ✅
│   ├── reflection.py                    # Reflection (JSON content) ✅
│   ├── memory.py                        # Memory (approved, active) ✅
│   ├── memory_candidate.py              # MemoryCandidate (pending) ✅
│   └── growth_mirror.py                 # GrowthMirror (versioned) ✅
└── migrations/
    └── versions/
        └── 001_initial_schema.py         # All 5 tables + indexes ✅
```

**Critical gap:** No `sessions` or `messages` tables exist. The DB schema was designed for V2 features before V1 conversation persistence was addressed.

### 2.3 What Is Missing

| Gap | Severity | Blocks |
|-----|----------|--------|
| No conversation persistence | **Critical** | Reflection (needs history), Memory (needs history), returning users |
| No user identity in runtime | **Critical** | Memory retrieval, async safety path, returning users |
| `user_id` not passed by ConversationService | **High** | Async crisis escalation, Memory retrieval |
| No session/message DB tables | **High** | Conversation persistence |
| ToneMonitor.hope_overreach never fires | Medium | Pre-generation overreach detection |
| Topic drift checks only current message | Low | Multi-turn drift detection |
| No CQE integration with real Hope | Medium | Quality measurement of live system |

### 2.4 Architecture Diagram — Current State

```
┌─────────────────────────────────────────────────────────────────────┐
│                        CURRENT STATE (Sprint 4)                      │
│                                                                      │
│  Frontend (Next.js)                                                  │
│  └─ Landing → Welcome → Chat                                         │
│       │                                                              │
│       ▼                                                              │
│  Backend API (FastAPI)                                               │
│  ├─ GET  /api/v1/health                                              │
│  ├─ POST /api/v1/conversation/session                                │
│  ├─ POST /api/v1/conversation/message                                │
│  └─ GET  /api/v1/conversation/{id}/history                           │
│       │                                                              │
│       ▼                                                              │
│  ConversationService ─── SessionService                              │
│  │  _conversations: dict (IN-MEMORY) ◀──── NO PERSISTENCE            │
│  │  process_message() → hope_engine.generate(message, history)       │
│  │                    → NO user_id passed ◀──── BROKEN CHAIN         │
│       │                                                              │
│       ▼                                                              │
│  HopeEngine.generate(message, history, user_id=None)                  │
│  ├─ Step 1:  SafetyLayer.assess_input()  ← sync path only            │
│  ├─ Step 2:  StateManager (or SAFETY bypass)                         │
│  ├─ Step 3-7: V1 pipeline                                            │
│  ├─ Step 8:  SafetyLayer.assess_output()                             │
│  └─ Step 9:  Return str                                              │
│                                                                      │
│  DB Layer (SCAFFOLDED — NEVER CALLED)                                │
│  ├─ User, Reflection, Memory, MemoryCandidate, GrowthMirror          │
│  └─ Alembic migration ready, never run                               │
└─────────────────────────────────────────────────────────────────────┘
```

---

## 3. Architecture Bottleneck Analysis

### 3.1 Bottleneck #1: In-Memory Storage (Critical)

**File:** [conversation_service.py:38](backend/services/conversation_service.py#L38)

```python
self._conversations: dict[str, list[dict]] = {}
```

Every restart wipes all conversation data. SessionService has the same problem. This means:
- Users lose their conversation history on server restart
- Reflection Engine cannot access past conversations
- Memory System has no historical data to extract from
- Any V2 feature requiring conversation history is blocked

**Impact:** This is the single largest bottleneck. Everything downstream depends on it.

### 3.2 Bottleneck #2: user_id Chain Is Broken (High)

**File:** [conversation_service.py:67](backend/services/conversation_service.py#L67)

```python
reply = await hope_engine.generate(message, prior_history)
#                                   ^^^^^^^ NO user_id parameter
```

The `user_id` parameter exists in the coordinator signature (`async def generate(self, message, history, *, user_id=None)`) but is never passed. This means:

- **Async safety path is unreachable.** `assess_input_async()` (with LLM escalation for CONCERNING/ELEVATED crisis) is implemented but never called in runtime. Only the sync keyword-only path runs.
- **Memory retrieval is blocked.** MemorySystem.retrieve_memories() needs `user_id` to look up approved memories.
- **User identity never flows.** The User table exists, but nothing creates or references users in the runtime path.

### 3.3 Bottleneck #3: ToneMonitor.hope_overreach Never Fires (Medium)

**File:** [coordinator.py:167](backend/engine/coordinator.py#L167)

```python
safety_input = self._safety.assess_input(message, history)
#                                         ^^^^^^^ no last_hope_response
```

`ToneMonitor._check_hope_overreach()` requires `last_hope_response` to detect directive/overreaching language in Hope's prior responses. This parameter is never passed from the coordinator. The rule-based check always receives `None` and skips.

**Impact:** Hope could become progressively more directive across turns without detection. BoundaryGuard catches hard violations post-generation, but pre-generation tone monitoring is incomplete.

### 3.4 Bottleneck #4: Topic Drift Limited to Single Message (Low)

**File:** [tone_monitor.py:350-401](backend/engine/safety/tone_monitor.py#L350-L401)

Topic drift scanning only inspects the current message, not conversation history. A user continuing a medical conversation across multiple turns won't trigger repeated alerts after the initial detection.

**Impact:** Minor. BoundaryGuard covers the output side regardless.

### 3.5 Bottleneck #5: No Conversation Table in DB (High)

The existing migration creates tables for User, Reflection, Memory, MemoryCandidate, and GrowthMirror — all V2 features. But it has no tables for the currently-running V1 features: sessions and messages. This means the DB layer cannot replace the in-memory stores without a schema change.

### 3.6 Bottleneck #6: CQE Framework Has Never Evaluated Real Hope (Medium)

The CQE Framework (1224 tests) evaluates mock data. The first real evaluation run against a live Hope instance hasn't happened. The Runtime Validation Plan is written but not executed.

---

## 4. Sprint 5 Scope Decision

### 4.1 The Fork in the Road

The original V2 design document ([HOPE_INTELLIGENCE_CORE_V2_DESIGN.md](../architecture/HOPE_INTELLIGENCE_CORE_V2_DESIGN.md)) planned:

```
Sprint 4: Safety Layer + Database Foundation
Sprint 5: Reflection Engine
Sprint 6: Memory System
Sprint 7: Growth Mirror
```

The actual Sprint 4 delivered Safety Layer + DB scaffolding (models, migrations) — but **not** DB wiring. The V2 plan assumed DB would be wired in Sprint 4, making Sprint 5 ready for Reflection.

**We are not at that state.** Without wired DB persistence and user identity, Reflection Engine cannot store its output, and Memory System cannot function.

### 4.2 Decision: Sprint 5 = Foundation Sprint

Sprint 5 focuses on wiring what's scaffolded and filling the persistence gap. This is the "boring but essential" sprint that unblocks everything.

**Sprint 5 Scope:**

| Phase | Name | Effort | Blocks |
|-------|------|--------|--------|
| **P6** | Conversation Persistence | 2-3 days | Everything |
| **P7** | User Identity + user_id Wiring | 2 days | Memory, async safety |
| **P8** | Memory Read Path | 2-3 days | Returning user experience |

**Deferred to Sprint 6:**
- Reflection Engine (needs P6 for history access)
- Memory write path — candidate extraction (needs Reflection)
- Growth Mirror (needs Reflection + Memory)

### 4.3 Rationale

1. **Fix the foundation before building on it.** Conversation persistence and user identity are prerequisites for every V2 feature. Building Reflection without persistence means reflections are lost on restart.

2. **Unblock the async safety path.** The `user_id` wiring in P7 enables LLM-based crisis escalation — a safety improvement that should exist before real users interact with Hope.

3. **Deliver a visible user win.** Memory retrieval (P8) is a lightweight capability that can be built now — it requires only the DB read path, not the full Reflection → Candidate → Approval pipeline. When a returning user says "我又来了", Hope can reference past conversations.

4. **Sprint 6 becomes the Intelligence Sprint.** With persistence and user identity in place, Sprint 6 can deliver Reflection + Memory write path as a cohesive unit — they're designed to work together (reflection is the source for memory candidates).

---

## 5. Phase P6: Conversation Persistence

### 5.1 Goal

Migrate SessionService and ConversationService from in-memory dicts to SQLAlchemy-backed persistence. Conversations survive restarts.

### 5.2 Schema Additions

**Migration 002: Add sessions + messages tables**

```sql
-- sessions
CREATE TABLE sessions (
    id TEXT PRIMARY KEY,
    user_id TEXT,                          -- nullable: linked when user is created
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    last_active_at TEXT NOT NULL DEFAULT (datetime('now')),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    FOREIGN KEY (user_id) REFERENCES users(id)
);

-- messages
CREATE TABLE messages (
    id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    content TEXT NOT NULL,
    sequence_num INTEGER NOT NULL,         -- ordering within session
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (session_id) REFERENCES sessions(id)
);

CREATE INDEX idx_messages_session_id ON messages(session_id);
CREATE INDEX idx_messages_session_seq ON messages(session_id, sequence_num);
CREATE INDEX idx_sessions_user_id ON sessions(user_id);
CREATE INDEX idx_sessions_last_active ON sessions(last_active_at);
```

### 5.3 New/Modified Files

| File | Action | Description |
|------|--------|-------------|
| `db/models/session.py` | **CREATE** | Session ORM model |
| `db/models/message.py` | **CREATE** | Message ORM model |
| `db/models/__init__.py` | **MODIFY** | Export Session, Message |
| `db/migrations/versions/002_sessions_messages.py` | **CREATE** | Migration |
| `services/session_service.py` | **MODIFY** | Replace dict with DB calls |
| `services/conversation_service.py` | **MODIFY** | Replace dict with DB calls |

### 5.4 SessionService — DB Migration

**Before (in-memory):**
```python
class SessionService:
    def __init__(self):
        self._sessions: dict[str, dict] = {}  # lost on restart
```

**After (DB-backed):**
```python
class SessionService:
    async def create_session(self, user_id: str | None = None) -> SessionResponse:
        session = Session(id=uuid4().hex, user_id=user_id)
        async with async_session_factory() as db:
            db.add(session)
            await db.commit()
        return SessionResponse(session_id=session.id)

    async def session_exists(self, session_id: str) -> bool:
        async with async_session_factory() as db:
            result = await db.execute(
                select(Session).where(Session.id == session_id)
            )
            return result.scalar_one_or_none() is not None
```

### 5.5 ConversationService — DB Migration

**Before (in-memory):**
```python
class ConversationService:
    def __init__(self):
        self._conversations: dict[str, list[dict]] = {}
```

**After (DB-backed):**
```python
class ConversationService:
    async def process_message(self, session_id: str, message: str) -> MessageResponse:
        # 1. Validate session (DB query)
        # 2. Load prior history from DB (ORDER BY sequence_num)
        # 3. Store user message to DB
        # 4. Generate via Hope Engine
        # 5. Store assistant response to DB
        # 6. Return MessageResponse

    async def get_history(self, session_id: str) -> list[dict]:
        # DB query: SELECT role, content FROM messages
        #            WHERE session_id = ? ORDER BY sequence_num
        # Returns list of {"role": "user"|"assistant", "content": str}
```

### 5.6 Data Flow — After P6

```
POST /api/v1/conversation/message
    │
    ▼
ConversationService.process_message(session_id, message)
    │
    ├─ 1. DB: SELECT FROM sessions WHERE id = ?     ─── validate session
    ├─ 2. DB: SELECT FROM messages ORDER BY seq     ─── load history
    ├─ 3. DB: INSERT INTO messages (user message)   ─── persist
    ├─ 4. hope_engine.generate(message, history)    ─── same as before
    ├─ 5. DB: INSERT INTO messages (assistant)      ─── persist
    └─ 6. Return MessageResponse                    ─── same as before
```

### 5.7 Async Service Pattern

All service methods become `async` — they await DB operations. This is a breaking change to the service signatures, but the API layer (which already `await`s service calls) requires no modification.

### 5.8 Test Plan

| # | Test | Description |
|----|------|-------------|
| T1 | `test_create_session_persists` | Session created in DB, survives service restart |
| T2 | `test_create_session_returns_valid_id` | Same contract as in-memory version |
| T3 | `test_session_exists_true` | Existing session returns True |
| T4 | `test_session_exists_false` | Non-existent session returns False |
| T5 | `test_process_message_stores_user_message` | User message written to DB |
| T6 | `test_process_message_stores_assistant_response` | Assistant message written to DB |
| T7 | `test_process_message_sequence_numbers` | Messages have correct sequence ordering |
| T8 | `test_get_history_returns_ordered_messages` | History is oldest-first |
| T9 | `test_get_history_empty_session` | New session returns [] |
| T10 | `test_process_message_nonexistent_session` | Raises ValueError (same as before) |
| T11 | `test_conversation_survives_restart` | Read history after re-creating service |
| T12 | `test_multiple_sessions_isolated` | Two sessions don't leak messages |

### 5.9 Migration Path

The migration from in-memory to DB is a **breaking change for running sessions** — existing in-memory data is lost. This is acceptable because:
1. In-memory data already doesn't survive restarts
2. No production data exists (localhost development only)
3. The API contract (request/response shapes) is unchanged

The migration to run:
```bash
cd backend
alembic upgrade head  # runs 001 (already exists) + 002 (new)
```

---

## 6. Phase P7: User Identity + user_id Wiring

### 6.1 Goal

Create anonymous users on first session. Wire `user_id` from API → ConversationService → HopeEngine. Enable the async safety path. Fix ToneMonitor.hope_overreach.

### 6.2 User Identity Flow

```
User visits landing page (no auth, anonymous)
    │
    ▼
User clicks "开始你的旅程"
    │
    ▼
Frontend: POST /api/v1/conversation/session
    │
    ▼
SessionService.create_session()
    │
    ├─ 1. Create User (anonymous) ──► DB: INSERT INTO users (id, is_anonymous=true)
    ├─ 2. Create Session ───────────► DB: INSERT INTO sessions (id, user_id=user.id)
    └─ 3. Return SessionResponse { session_id }
```

On subsequent visits:
- The frontend stores `session_id` (already happens — `session_id` is in URL params)
- For returning users: the `session_id` links to a `user_id` via the sessions table
- Future: when auth is added, `user_id` persists; anonymous sessions can be claimed

### 6.3 New/Modified Files

| File | Action | Description |
|------|--------|-------------|
| `services/user_service.py` | **CREATE** | User creation, lookup |
| `services/session_service.py` | **MODIFY** | Create user on new session |
| `services/conversation_service.py` | **MODIFY** | Pass user_id to engine |
| `engine/coordinator.py` | **MODIFY** | Pass last_hope_response to ToneMonitor |

### 6.4 UserService

```python
class UserService:
    """Anonymous-first user identity management."""

    async def create_anonymous_user(self) -> User:
        """Create a new anonymous user. Called on first session."""
        ...

    async def get_user(self, user_id: str) -> User | None:
        """Look up a user by ID."""
        ...

    async def get_user_by_session(self, session_id: str) -> User | None:
        """Find the user associated with a session."""
        ...
```

### 6.5 ConversationService — user_id Wiring

**Before:**
```python
reply = await hope_engine.generate(message, prior_history)
```

**After:**
```python
# Look up user_id from session
user = await user_service.get_user_by_session(session_id)
user_id = user.id if user else None

# Get last Hope response for ToneMonitor
last_hope_response = prior_history[-1]["content"] if prior_history and prior_history[-1]["role"] == "assistant" else None

reply = await hope_engine.generate(
    message, prior_history,
    user_id=user_id,
    last_hope_response=last_hope_response,
)
```

### 6.6 Coordinator — Enable Async Safety + Hope Overreach

**Changes to `generate()`:**

```python
async def generate(
    self, message: str, history: list[dict], *,
    user_id: str | None = None,
    last_hope_response: str | None = None,  # NEW
) -> str:
    # Step 1: Safety pre-check
    if user_id is not None:
        safety_input = await self._safety.assess_input_async(message, history)
    else:
        safety_input = self._safety.assess_input(
            message, history,
            last_hope_response=last_hope_response,  # NEW: was missing
        )
    ...
```

### 6.7 What Changes at Runtime

| Aspect | Before (Sprint 4) | After (P7) |
|--------|-------------------|------------|
| **User exists?** | ❌ No user concept | ✅ Anonymous user created on first session |
| **user_id passed?** | ❌ Never passed | ✅ Passed through full stack |
| **Crisis detection** | Keyword-only (sync) | LLM escalation for CONCERNING/ELEVATED (async) |
| **hope_overreach** | Never fires | Fires when Hope's prior response is directive |
| **Memory retrieval** | Impossible | Ready for P8 integration |

### 6.8 Test Plan

| # | Test | Description |
|----|------|-------------|
| T13 | `test_create_anonymous_user` | User created with is_anonymous=True |
| T14 | `test_session_links_to_user` | Session.user_id references created user |
| T15 | `test_user_id_passed_to_engine` | ConversationService passes user_id |
| T16 | `test_async_safety_path_used` | assess_input_async() called when user_id present |
| T17 | `test_last_hope_response_passed` | ToneMonitor receives prior response |
| T18 | `test_hope_overreach_detected` | Directive prior response triggers alert |
| T19 | `test_backward_compat_no_user_id` | generate() still works without user_id (V1 tests pass) |

---

## 7. Phase P8: Memory Read Path

### 7.1 Goal

Enable Hope to reference past conversations when talking to returning users. This is the **retrieval side only** of the Memory System — no candidate extraction, no user approval flow, no new memories created. Those come in Sprint 6 with the Reflection Engine.

### 7.2 Why Read Path First?

1. **Low risk, high impact.** Memory retrieval is rule-based (no LLM calls) — deterministic, fast, testable.
2. **Immediate user value.** A returning user who says "我又来了" gets a response that references their past, even without the full Memory write pipeline.
3. **Seeds the DB.** We can manually insert test memories to validate the retrieval pipeline end-to-end.
4. **Validates the DB design.** Memory retrieval exercises the same `memories` table that Sprint 6's write path will populate.

### 7.3 Retrieval Pipeline

```
Current message: "我还是觉得很迷茫"
    │
    ▼
MemorySystem.retrieve(user_id, message, max_count=5)
    │
    ├─ 1. Context Analysis (rule-based)
    │     Extract themes from current message
    │     Identify active conversation phase
    │
    ├─ 2. Load user's approved memories (DB query)
    │     SELECT * FROM memories
    │     WHERE user_id = ? AND is_active = TRUE
    │     ORDER BY last_retrieved_at DESC
    │
    ├─ 3. Relevance Scoring (rule-based)
    │     Theme overlap + recency + retrieval_count
    │     Score 0.0–1.0 for each memory
    │
    ├─ 4. Selection (top N, max 2 per MemoryType)
    │     Sort by relevance descending
    │
    └─ 5. Return list[Memory]
```

### 7.4 New/Modified Files

| File | Action | Description |
|------|--------|-------------|
| `engine/memory/__init__.py` | **CREATE** | Public API: MemorySystem, Memory |
| `engine/memory/models.py` | **CREATE** | Memory frozen dataclass (engine-side) |
| `engine/memory/retrieval.py` | **CREATE** | RetrievalEngine (rule-based) |
| `engine/memory/engine.py` | **CREATE** | MemorySystem orchestrator |
| `engine/prompt/builder.py` | **MODIFY** | Add `_append_memory_context()` |
| `engine/coordinator.py` | **MODIFY** | Integrate retrieval into generate() |
| `services/memory_service.py` | **CREATE** | DB read operations for memories |

### 7.5 PromptBuilder — Memory Context Slot

When memories are retrieved, the system prompt gains a new section:

```
[SYSTEM] Hope Identity
[SYSTEM] Conversation Principles
[SYSTEM] Conversation Context (State + Strategy + Guidance)
[SYSTEM] Safety Context (if force_safety_strategy)
[SYSTEM] Memory Context:                            ← P8 NEW
  "Based on past conversations, Hope remembers:
   - [Memory content]. This is relevant because: [reason].
   - [Memory content]. This is relevant because: [reason]."
[CONTEXT] Prior conversation turns
[USER] Current message
```

### 7.6 Coordinator Integration

```python
async def generate(self, message, history, *, user_id=None, last_hope_response=None):
    # Step 1: Safety pre-check (unchanged from P7)

    # Step 1.5 (NEW): Memory retrieval
    memory_context = []
    if user_id is not None:
        try:
            memory_context = await self._memory.retrieve(user_id, message)
        except Exception:
            logger.warning("Memory retrieval failed, continuing without context")

    # Step 2: State (unchanged)
    # ...

    # Step 5-6: Prompt with memory context
    messages = self._prompt_builder.build(
        message, history,
        state=state, strategy=strategy,
        safety_context=safety_input,
        memory_context=memory_context,  # NEW
    )
    # ... rest unchanged
```

### 7.7 Design Constraint: Graceful Degradation

Memory retrieval failure must never block the conversation. If the DB is unavailable, retrieval returns empty — the conversation continues normally. This follows V2 Design principle #10: "If any V2 module fails, the core conversation loop continues unaffected."

### 7.8 PromptBuilder Extension

```python
class PromptBuilder:
    def build(self, message, history, *, state=None, strategy=None,
              safety_context=None, memory_context=None):  # NEW param
        system_prompt = self._persona.load_full_persona()
        if state is not None and strategy is not None:
            system_prompt = self._append_context(system_prompt, state, strategy)
        if safety_context is not None and safety_context.force_safety_strategy:
            system_prompt = self._append_safety_context(system_prompt)
        if memory_context:                                # NEW
            system_prompt = self._append_memory_context(system_prompt, memory_context)
        ...

    @staticmethod
    def _append_memory_context(prompt: str, memories: list) -> str:
        lines = ["\n\nMemory Context:\n"]
        for m in memories:
            lines.append(f"- {m.content}")
        return prompt + "\n".join(lines)
```

### 7.9 Test Plan

| # | Test | Description |
|----|------|-------------|
| T20 | `test_retrieve_returns_empty_for_new_user` | No memories → empty list |
| T21 | `test_retrieve_returns_active_memories` | Only is_active=True returned |
| T22 | `test_retrieve_max_count_respected` | Returns at most max_count |
| T23 | `test_retrieve_type_diversity` | Max 2 per MemoryType |
| T24 | `test_retrieve_relevance_scoring` | Theme overlap scores higher |
| T25 | `test_memory_context_in_prompt` | When memories present, context section appears |
| T26 | `test_no_memory_context_when_empty` | No memories → no context section |
| T27 | `test_memory_context_after_safety_context` | Ordering: Context → Safety → Memory |
| T28 | `test_retrieval_failure_graceful` | DB error → empty list, conversation continues |
| T29 | `test_memory_context_not_injected_during_safety_force` | Safety takes priority |

---

## 8. Memory System Entry Decision

### 8.1 The Question

> Should the Memory System enter in Sprint 5?

### 8.2 Analysis

The Memory System, as designed in V2, has two halves:

| Component | Dependencies | When It Can Be Built |
|-----------|-------------|---------------------|
| **Read Path** (retrieval) | User identity, DB, PromptBuilder | **Sprint 5** — immediately after P7 |
| **Write Path** (candidate extraction) | Reflection Engine, user approval UI | Sprint 6 — alongside Reflection |

The write path requires Reflection output as its source material. Without Reflection, there are no memory candidates to extract. Building the write path before Reflection means building it against mock data — which is testable but provides no runtime value.

### 8.3 Decision: Partial Entry — Read Path Only

| Aspect | Decision | Rationale |
|--------|----------|-----------|
| **Memory retrieval** | ✅ Enter in Sprint 5 (P8) | Low risk, rule-based, immediate user value |
| **Memory candidate extraction** | ❌ Defer to Sprint 6 | Depends on Reflection Engine |
| **Memory approval UI** | ❌ Defer to Sprint 6 | Depends on candidate extraction |
| **Memory storage/CRUD** | ✅ Enter in Sprint 5 | DB table exists, service needed for retrieval |
| **Memory DB models** | ✅ Already exist | No changes needed |
| **Memory DB migration** | ✅ Already exist | 001_initial_schema covers it |

**Net result:** Sprint 5 delivers a working memory retrieval pipeline that can reference DB-stored memories during conversation. Sprint 6 adds the write path — extracting candidates from reflections and presenting them for user approval.

### 8.4 Seeding Test Memories

For validation before Sprint 6, memories can be manually inserted:
```sql
INSERT INTO memories (id, user_id, memory_type, content, importance_reason, approved_at)
VALUES ('m001', '<user_id>', 'value', '重视自我成长和独立', '多次提到不想依赖他人', datetime('now'));
```

This allows end-to-end testing of the retrieval pipeline before the write path exists.

---

## 9. Conversation Service DB Migration

### 9.1 Architecture Decision

> Should ConversationService be migrated to the database in Sprint 5?

**Answer: Yes. Phase P6 is the entire purpose of Sprint 5.**

### 9.2 Migration Scope

| Component | Current | Target |
|-----------|---------|--------|
| **Session storage** | `dict[str, dict]` in memory | `sessions` table in SQLite |
| **Message storage** | `dict[str, list[dict]]` in memory | `messages` table in SQLite |
| **SessionService methods** | Synchronous | Async (await DB) |
| **ConversationService methods** | Synchronous | Async (already async for engine call) |
| **History truncation** | PromptBuilder only | Dual: DB stores full history, PromptBuilder truncates for LLM |

### 9.3 What Changes vs. What Stays

| Aspect | Change? | Notes |
|--------|---------|-------|
| API contract | ❌ No change | Same request/response shapes |
| `SessionResponse` model | ❌ No change | `{session_id: str}` unchanged |
| `MessageResponse` model | ❌ No change | `{reply: str, session_id: str}` unchanged |
| `MessageRequest` model | ❌ No change | `{session_id: str, message: str}` unchanged |
| Service method signatures | ⚠️ Minor | `create_session()` → `async def` |
| History format | ❌ No change | Still `list[{"role":..., "content":...}]` |
| Engine interface | ❌ No change | Still `generate(message, history) → str` |

### 9.4 History Retention Policy

**Full history in DB, truncated for LLM:**

- The `messages` table stores ALL messages (no cap)
- When loading history for `hope_engine.generate()`, the service applies a limit: last N user turns + last N assistant turns, up to `settings.MAX_CONVERSATION_HISTORY` (default: 20)
- This keeps prompt sizes bounded while preserving complete history for future features (Reflection reads full history, Memory extraction scans all turns)

### 9.5 Performance Considerations

| Concern | Mitigation |
|---------|-----------|
| **DB on every message** | SQLite is fast for single-user local dev. Async sessions prevent blocking. |
| **Index fragmentation** | Not a concern at current scale (<1000 messages). |
| **Connection pooling** | NullPool (one connection per operation) — acceptable for SQLite. |
| **Migration to PostgreSQL** | All IDs are TEXT (UUIDs). Schema is PostgreSQL-compatible. Alembic handles dialect differences. |

### 9.6 Rollback Path

If the DB migration causes issues, rollback is simple:
1. Revert `SessionService` and `ConversationService` to dict-based implementations
2. The API and engine layers are unchanged
3. No data migration is needed (in-memory data was already ephemeral)

---

## 10. UI Productization Architecture Impact

### 10.1 Current Frontend State

```
frontend/src/
├── app/
│   ├── page.tsx              # Landing page
│   ├── welcome/page.tsx      # Welcome space
│   └── chat/page.tsx         # Conversation page
└── components/
    ├── ui/
    │   ├── Button.tsx
    │   ├── Card.tsx
    │   ├── Typography.tsx
    │   ├── LandingButton.tsx  # Session creation → navigates to /chat
    │   └── ChatInput.tsx
    └── chat/
        ├── ChatContainer.tsx  # Message list + input + send
        └── MessageBubble.tsx  # Single message display
```

### 10.2 What UI Productization Demands from the Backend

The frontend needs backend APIs to render the product experience. Each UI page maps to API endpoints:

| UI Page | Required API | Backend Status |
|---------|-------------|----------------|
| **Chat** | `POST /conversation/message` | ✅ Exists |
| | `GET /conversation/{id}/history` | ✅ Exists |
| **Personal Space** | `GET /user/profile` | ❌ Needs UserService (P7) |
| | `GET /user/sessions` | ❌ Needs sessions table (P6) |
| **Memory Wall** | `GET /memory/list` | ❌ Needs memory_service (P8) |
| | `POST /memory/{id}/toggle` | ❌ Sprint 6 |
| **Reflection View** | `GET /reflection/{id}` | ❌ Sprint 6 |
| | `GET /reflection/list` | ❌ Sprint 6 |
| **Growth Mirror** | `GET /growth/latest` | ❌ Sprint 7 |
| | `GET /growth/{version}` | ❌ Sprint 7 |

### 10.3 Architecture Principle: API-First Design

**Rule:** The backend API surface is designed for the frontend's needs, not for the engine's internal structure. The engine is an implementation detail.

This means:
- API endpoints are organized by **user-facing feature** (conversation, memory, reflection, growth), not by engine module
- Each API endpoint maps to a Service method, which orchestrates engine calls
- The frontend never knows about StateManager, StrategySelector, or SafetyLayer
- Response shapes are designed for rendering, not for internal data structures

### 10.4 Sprint 5 Frontend Additions

With P6-P8 delivering persistence, user identity, and memory retrieval, the frontend can add:

| Feature | Description | Depends On |
|---------|-------------|-----------|
| **Session persistence indicator** | Show that conversations are saved | P6 |
| **Returning user recognition** | "Welcome back" when session has history | P6 |
| **Memory references in chat** | Subtle indicator when Hope references a memory | P8 |

These are small, incremental UI improvements — not the full Reflection/Growth Mirror pages. Those come in Sprint 6-7 when the backend capabilities exist.

### 10.5 API Evolution — Sprint 5

**New endpoints:**

```
GET  /api/v1/user/me?session_id={id}      # Get current user info
GET  /api/v1/user/sessions                 # List user's sessions
GET  /api/v1/memory/list?session_id={id}   # List user's approved memories
```

**Modified endpoints:**
```
POST /api/v1/conversation/session          # Now creates user + persists session
POST /api/v1/conversation/message          # Now persists messages + passes user_id
```

### 10.6 Frontend Architecture Impact

The frontend's data fetching layer (`src/lib/api.ts`) grows with new API calls:

```typescript
// Existing
createSession(): Promise<SessionResponse>
sendMessage(sessionId, message): Promise<MessageResponse>
getHistory(sessionId): Promise<HistoryResponse>

// Sprint 5 NEW
getUserInfo(sessionId): Promise<UserInfo>
getUserSessions(sessionId): Promise<Session[]>
getMemories(sessionId): Promise<Memory[]>
```

The component tree stays lean — new pages are added as new routes, not as complexity in existing components:

```
app/
├── page.tsx                  # Landing (unchanged)
├── welcome/page.tsx          # Welcome (unchanged)
├── chat/page.tsx             # Chat (unchanged)
└── space/page.tsx            # NEW: Personal Space (simple list view)
```

---

## 11. Sprint 6 Preview

Sprint 5 unblocks Sprint 6. Here's what becomes possible:

### Sprint 6: Reflection Engine + Memory Write Path

| Phase | Name | Depends On |
|-------|------|-----------|
| P9 | ThemeExtractor (rule-based) | P6 (DB history access) |
| P10 | PatternFinder (LLM + structured output) | P9 |
| P11 | Reflection Engine (orchestrator) | P9, P10, P6 (DB storage) |
| P12 | ReflectionService + API endpoints | P11, P7 (user_id) |
| P13 | Memory Candidate Extractor (LLM) | P11 (Reflection as source) |
| P14 | Memory Importance Evaluator (rule-based) | P13 |
| P15 | Memory Approval API + UI | P14, P6 (DB), P7 (user_id) |
| P16 | Reflection UI page | P12 |

This is a larger sprint (~2 weeks) because Reflection + Memory write path are deeply coupled — Reflection produces the material that Memory candidates are extracted from.

---

## 12. Risk Analysis

| # | Risk | Severity | Likelihood | Mitigation |
|----|------|----------|------------|-----------|
| R1 | **Async DB migration breaks existing API** | Medium | Low | Service signatures become async, but API layer already awaits — no route changes needed. Test suite validates contract preservation. |
| R2 | **DB connection issues in development** | Low | Low | SQLite with NullPool is simple. `check_same_thread=False` already set. AsyncSQLite is well-supported. |
| R3 | **Memory retrieval returns irrelevant memories** | Medium | Medium | Rule-based relevance scoring may be crude without Reflection-quality theme extraction. Mitigated by: max 5 results, conservative selection, graceful degradation. |
| R4 | **user_id wiring breaks V1 backward compatibility** | High | Low | `user_id` is optional (keyword-only, defaults to None). All existing tests pass without it. New code paths only activate when user_id is present. |
| R5 | **Scope creep — Sprint 5 becomes Sprint 5+6** | Medium | Medium | Clear phase boundaries. P8 is explicitly "read path only" — no candidate extraction, no approval flow. Sprint 6 handles the rest. |
| R6 | **Alembic migration conflicts** | Low | Low | Migration 001 creates V2 tables. Migration 002 adds sessions+messages. Forward-compatible: 001 runs first, 002 adds. |

---

## 13. Design Decisions

| # | Decision | Rationale |
|----|----------|-----------|
| **D1** | Sprint 5 = Foundation, not Intelligence | DB persistence and user identity are prerequisites for all V2 features. Building Reflection without them means reflections are lost on restart. |
| **D2** | Memory enters as read path only in Sprint 5 | The write path (candidate extraction) needs Reflection output. But the read path (retrieval) only needs DB + user_id — which P6+P7 deliver. Delivers user value now while keeping scope bounded. |
| **D3** | Full conversation history in DB, truncated for LLM | Reflection needs the full conversation. LLM context windows don't. Store everything, serve what's needed. |
| **D4** | Async service methods | DB operations are async. Services that touch DB become async. The API layer already awaits — no route signature changes needed. |
| **D5** | Anonymous user creation on first session | Follows the documented anonymous-first strategy. User gets an ID before any conversation happens. That ID links sessions, messages, memories, and future reflections. |
| **D6** | last_hope_response passed explicitly | Rather than having ToneMonitor dig through history (which it doesn't own), the coordinator extracts the last assistant message and passes it. Clean separation of concerns. |
| **D7** | Memory retrieval failure is non-blocking | Follows V2 Design principle #10. If the DB is down, conversation continues — just without memory context. |
| **D8** | Separate Session + Message tables (not a single table) | Sessions have lifecycle (created, active, expired). Messages are append-only. Different query patterns, different indexes. Normalized. |

---

## Appendix A: Sprint 5 Phase Summary

```
Sprint 5: Foundation (P6 → P7 → P8)
─────────────────────────────────────

P6: Conversation Persistence (2-3 days)
├── Migration 002: sessions + messages tables
├── DB models: Session, Message
├── SessionService → DB-backed (async)
├── ConversationService → DB-backed (async)
└── 12 tests

P7: User Identity + user_id Wiring (2 days)
├── UserService (create anonymous user)
├── SessionService links session → user
├── ConversationService passes user_id → engine
├── Coordinator: enable async safety path
├── Coordinator: pass last_hope_response → ToneMonitor
└── 7 tests

P8: Memory Read Path (2-3 days)
├── engine/memory/ module (models, retrieval, engine)
├── MemoryService (DB read operations)
├── PromptBuilder: memory context slot
├── Coordinator: integrate retrieval into generate()
├── API: GET /api/v1/memory/list
└── 10 tests

Total: ~29 new tests
Estimated: 6-8 days
```

## Appendix B: Full Dependency Chain

```
P6: Conversation Persistence ─────────────────────────────────────┐
    │                                                              │
    ▼                                                              │
P7: User Identity + user_id Wiring ───────────────────────────────┤
    │                                                              │
    ├──────────────────────────────────────────────────────────────┤
    │                                                              │
    ▼                                                              │
P8: Memory Read Path ─── (Sprint 5 ends)                          │
    │                                                              │
    ▼                                                              │
Sprint 6:                                                         │
    P9-P11: Reflection Engine ───► P12: Reflection API + UI        │
        │                                                          │
        ▼                                                          │
    P13-P15: Memory Write Path ──► P16: Reflection UI              │
        │                                                          │
        ▼                                                          │
Sprint 7:                                                         │
    Growth Mirror ──► Growth UI ──► Product Launch                 │
```

## Appendix C: Key Files — Current vs. Target State

| File | Sprint 4 | Sprint 5 Target |
|------|----------|-----------------|
| `services/session_service.py` | In-memory dict | DB-backed, async |
| `services/conversation_service.py` | In-memory dict | DB-backed, passes user_id |
| `services/user_service.py` | ❌ Doesn't exist | User CRUD |
| `services/memory_service.py` | ❌ Doesn't exist | Memory read operations |
| `engine/coordinator.py` | user_id ignored | user_id wired, async safety, hope_overreach |
| `engine/prompt/builder.py` | Safety context slot | + Memory context slot |
| `engine/memory/` | ❌ Doesn't exist | models, retrieval, engine |
| `db/models/session.py` | ❌ Doesn't exist | Session ORM |
| `db/models/message.py` | ❌ Doesn't exist | Message ORM |
| `db/migrations/versions/002_*.py` | ❌ Doesn't exist | Migration |
| `api/conversation.py` | Unchanged | Unchanged (same contract) |
| `frontend/src/lib/api.ts` | 3 methods | 6 methods (+ user, sessions, memories) |
| `frontend/src/app/space/` | ❌ Doesn't exist | Personal Space page |

---

*End of Sprint 5 Architecture Plan*

*Next step: Design Authority review and approval before Sprint 5 implementation begins.*
