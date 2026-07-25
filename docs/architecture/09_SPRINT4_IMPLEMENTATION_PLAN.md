# 09 — Sprint 4 Implementation Plan: Safety Layer + Database Foundation

**Status:** Architecture Plan — Ready for Implementation
**Author:** CTO / Design Authority
**Date:** 2026-07-16
**Sprint Duration:** 1.5 weeks (Week 1–2 of V2)
**Contract Reference:** [08_HOPE_ENGINE_V2_CONTRACT.md](08_HOPE_ENGINE_V2_CONTRACT.md)
**Design Reference:** [HOPE_INTELLIGENCE_CORE_V2_DESIGN.md](../../HOPE_INTELLIGENCE_CORE_V2_DESIGN.md) §7 (Safety Layer), §12 (Service Layer)

---

## Table of Contents

1. [Sprint Objective](#1-sprint-objective)
2. [Current State Baseline](#2-current-state-baseline)
3. [Database Foundation Design](#3-database-foundation-design)
4. [Domain Model Contracts](#4-domain-model-contracts)
5. [Safety Layer Module Architecture](#5-safety-layer-module-architecture)
6. [Coordinator Wiring Plan](#6-coordinator-wiring-plan)
7. [Service Layer Extensions](#7-service-layer-extensions)
8. [Test Strategy](#8-test-strategy)
9. [Migration Risks & Mitigations](#9-migration-risks--mitigations)
10. [CQE Integration Points](#10-cqe-integration-points)
11. [Task Breakdown](#11-task-breakdown)
12. [Exit Criteria](#12-exit-criteria)

---

# 1. Sprint Objective

**Goal:** Safety becomes a first-class engine module. Data has a persistent home.

Sprint 4 is the **foundation sprint** — it delivers two capabilities that every subsequent sprint depends on:

| Capability | Why First |
|---|---|
| **Safety Layer** | Every `generate()` call must be safety-checked. Safety is the highest-priority override — it must exist before any other V2 module processes a conversation. |
| **Database Foundation** | Reflection Engine (Sprint 5), Memory System (Sprint 6), and Growth Mirror (Sprint 7) all need persistent storage. We lay the schema, ORM, and migration infrastructure now. |

Sprint 4 does NOT implement: Reflection, Memory, Growth Mirror, or CQE metric extensions. Those depend on this foundation.

---

# 2. Current State Baseline

## 2.1 What Exists Today

```
backend/
├── engine/
│   ├── coordinator.py          # HopeEngine — 7-stage pipeline, MockProvider default
│   ├── state/manager.py        # StateManager — keyword-based, 7 stages, crisis detection embedded
│   ├── strategy/selector.py    # StrategySelector — 6 strategies
│   ├── prompt/builder.py       # PromptBuilder — assembles system prompt
│   ├── persona/manager.py      # PersonaManager — loads identity + principles
│   ├── provider/               # LLMProvider ABC + MockProvider + DeepSeekProvider
│   ├── validator/response.py   # ResponseValidator — length/format checks only
│   └── __init__.py             # Exports HopeEngine, hope_engine
│
├── services/
│   ├── conversation_service.py # In-memory history dict, delegates to hope_engine.generate()
│   └── session_service.py      # In-memory session dict, UUID generation
│
├── models/
│   ├── session.py              # Pydantic: SessionCreate, SessionResponse
│   └── conversation.py         # Pydantic: MessageRequest, MessageResponse
│
├── config/
│   └── settings.py             # Pydantic BaseSettings, DATABASE_URL already defined
│
├── db/
│   └── __init__.py             # Empty — "Database layer" comment only
│
├── api/
│   └── conversation.py         # POST /conversation/session, POST /conversation/message, GET /history
│
└── tests/
    └── test_engine/
        ├── test_state_manager.py      # 30+ tests — crisis keyword detection included
        ├── test_strategy_selector.py
        ├── test_prompt_builder.py
        ├── test_persona_manager.py
        ├── test_response_validator.py
        ├── test_mock_provider.py
        ├── test_deepseek_provider.py
        └── test_hope_engine.py        # Integration tests — full pipeline
```

## 2.2 Key Baseline Facts

| Fact | Implication for Sprint 4 |
|---|---|
| **No ORM.** `db/__init__.py` is empty. `backend/models/` are Pydantic API models, not SQLAlchemy. | Sprint 4 introduces SQLAlchemy ORM from scratch. No migration of existing data — there is none. |
| **In-memory storage.** `ConversationService._conversations` and `SessionService._sessions` are plain `dict`. | Sprint 4 creates DB-backed stores. The service interface stays the same — storage swaps underneath. |
| **Crisis detection lives in StateManager.** `_CRISIS_KEYWORDS` and `_crisis_detected()` are inside `state/manager.py`. | Sprint 4 extracts crisis detection into `safety/crisis_detector.py`. StateManager delegates to SafetyLayer. |
| **V1 safety is binary.** `crisis_detected: bool` — either crisis or not. | Sprint 4 introduces 4-level `CrisisLevel`: none / concerning / elevated / imminent. |
| **No user identity.** Sessions are anonymous UUIDs. No user table, no user_id. | Sprint 4 creates `users` table and assigns anonymous user_id on first session. |
| **`generate()` signature is `(message, history) → str`.** | Sprint 4 adds optional `user_id` parameter. When None, behavior is identical to V1 (backward compat). |
| **`config/settings.py` already has `DATABASE_URL`.** | We don't need to add DB config — it's already there. |
| **Dependency injection pattern exists.** `HopeEngine.__init__` accepts all dependencies as optional params. | SafetyLayer follows the same pattern. Tests can inject fakes. |

---

# 3. Database Foundation Design

## 3.1 Technology Stack

| Layer | Choice | Rationale |
|---|---|---|
| **ORM** | SQLAlchemy 2.0 (async) | Most mature Python ORM. Async support matches FastAPI. |
| **Migrations** | Alembic | SQLAlchemy's native migration tool. Auto-generation from models. |
| **Driver (dev)** | aiosqlite | Async SQLite. Matches existing `DATABASE_URL` default. |
| **Driver (prod)** | asyncpg | Async PostgreSQL. Schema is compatible — migration is a config change. |
| **Connection** | SQLAlchemy `async_sessionmaker` | Factory pattern — creates sessions per request. |

## 3.2 Database URL Configuration

Already configured in `config/settings.py`:

```python
DATABASE_URL: str = "sqlite+aiosqlite:///./hope_dev.db"
```

**Sprint 4 action:** No config change needed. Verify that the format works with SQLAlchemy async engine.

**Production migration path:**
```
DATABASE_URL=sqlite+aiosqlite:///./hope_dev.db           # dev (Sprint 4)
DATABASE_URL=postgresql+asyncpg://user:pass@host/hope     # prod
```

Schema is PostgreSQL-compatible from day one (TEXT for IDs, TIMESTAMP for dates, no SQLite-only features).

## 3.3 ORM Model Layer

### File Structure

```
backend/db/
├── __init__.py          # Re-exports: engine, session_factory, Base, get_session
├── base.py              # SQLAlchemy Base, metadata
├── session.py           # async_sessionmaker factory, get_session dependency
├── models/
│   ├── __init__.py      # Re-exports all ORM models
│   ├── user.py          # User ORM model
│   ├── reflection.py    # Reflection ORM model
│   ├── growth_mirror.py # GrowthMirror ORM model
│   ├── memory.py        # Memory ORM model
│   └── memory_candidate.py # MemoryCandidate ORM model
└── migrations/          # Alembic directory (auto-generated)
    ├── env.py
    ├── alembic.ini
    └── versions/
        └── 001_initial.py
```

### 3.3.1 `base.py` — Declarative Base

```python
"""SQLAlchemy declarative base."""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Base for all ORM models."""
    pass
```

### 3.3.2 `session.py` — Session Factory

```python
"""Async session factory and FastAPI dependency."""

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from config.settings import settings


engine = create_async_engine(
    settings.DATABASE_URL,
    echo=settings.DEBUG,
)

async_session_factory = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def get_session() -> AsyncSession:
    """FastAPI dependency: yields an async DB session."""
    async with async_session_factory() as session:
        yield session
```

### 3.3.3 `db/__init__.py` — Public API

```python
"""Database layer public API."""

from db.base import Base
from db.session import engine, async_session_factory, get_session

__all__ = ["Base", "engine", "async_session_factory", "get_session"]
```

## 3.4 Database Schema

### 3.4.1 Table: `users`

**Purpose:** User identity — created on first session (anonymous). Supports anonymous→registered migration in the future.

```sql
CREATE TABLE users (
    id          TEXT PRIMARY KEY,              -- UUID
    username    TEXT,                          -- NULL for anonymous
    is_anonymous BOOLEAN NOT NULL DEFAULT TRUE,
    created_at  TIMESTAMP NOT NULL DEFAULT (datetime('now')),
    updated_at  TIMESTAMP NOT NULL DEFAULT (datetime('now'))
);
```

**ORM Model:**

```python
from sqlalchemy import Boolean, Column, DateTime, String, func
from db.base import Base


class User(Base):
    __tablename__ = "users"

    id = Column(String, primary_key=True)                # UUID
    username = Column(String, nullable=True)             # NULL for anonymous
    is_anonymous = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    updated_at = Column(DateTime, nullable=False, server_default=func.now(), onupdate=func.now())
```

**Design decisions:**
- `id` is TEXT (UUID), not auto-increment integer. UUIDs don't leak user count and work across database engines.
- `username` is nullable — anonymous users don't have one.
- `is_anonymous` flag tracks whether the user has registered.
- No email, no password hash — registration flow is deferred (beyond V2 scope).

### 3.4.2 Table: `reflections`

**Purpose:** Persist Reflection Engine output. Each reflection is tied to one conversation session.

```sql
CREATE TABLE reflections (
    id                      TEXT PRIMARY KEY,           -- UUID
    user_id                 TEXT NOT NULL REFERENCES users(id),
    session_id              TEXT NOT NULL,
    content_json            TEXT NOT NULL,              -- Serialized Reflection as JSON string
    memory_candidate_count  INTEGER NOT NULL DEFAULT 0,
    user_viewed             BOOLEAN NOT NULL DEFAULT FALSE,
    created_at              TIMESTAMP NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX idx_reflections_user_id ON reflections(user_id);
CREATE INDEX idx_reflections_session_id ON reflections(session_id);
CREATE INDEX idx_reflections_created_at ON reflections(created_at);
```

**ORM Model:**

```python
from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Text, func
from db.base import Base


class Reflection(Base):
    __tablename__ = "reflections"

    id = Column(String, primary_key=True)
    user_id = Column(String, ForeignKey("users.id"), nullable=False)
    session_id = Column(String, nullable=False)
    content_json = Column(Text, nullable=False)              # Serialized engine Reflection object
    memory_candidate_count = Column(Integer, nullable=False, default=0)
    user_viewed = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, nullable=False, server_default=func.now())
```

**Design decisions:**
- `content_json` stores the full `Reflection` object serialized as JSON text. The engine produces a `Reflection` dataclass; the service layer serializes it. On read, the service layer deserializes it. No separate column for every field — the Reflection is treated as a document.
- `memory_candidate_count` is a denormalized count for quick queries ("how many reflections produced candidates?"). Updated by the service layer after memory extraction.
- `user_viewed` tracks whether the user has seen this reflection. Used to avoid presenting old reflections as new.

### 3.4.3 Table: `growth_mirrors`

**Purpose:** Persist Growth Mirror output. Versioned — each generation creates a new row.

```sql
CREATE TABLE growth_mirrors (
    id                      TEXT PRIMARY KEY,
    user_id                 TEXT NOT NULL REFERENCES users(id),
    version                 INTEGER NOT NULL,
    letter_content          TEXT NOT NULL,              -- The GrowthLetter narrative
    map_json                TEXT NOT NULL,              -- Serialized GrowthMap as JSON
    source_reflection_ids   TEXT,                       -- JSON array of reflection IDs
    source_memory_ids       TEXT,                       -- JSON array of memory IDs
    previous_version_id     TEXT,                       -- Self-referential link to prior GrowthMirror
    created_at              TIMESTAMP NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX idx_growth_mirrors_user_id ON growth_mirrors(user_id);
CREATE INDEX idx_growth_mirrors_version ON growth_mirrors(user_id, version);
```

**ORM Model:**

```python
from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text, func
from db.base import Base


class GrowthMirror(Base):
    __tablename__ = "growth_mirrors"

    id = Column(String, primary_key=True)
    user_id = Column(String, ForeignKey("users.id"), nullable=False)
    version = Column(Integer, nullable=False)
    letter_content = Column(Text, nullable=False)
    map_json = Column(Text, nullable=False)
    source_reflection_ids = Column(Text, nullable=True)     -- JSON array as string
    source_memory_ids = Column(Text, nullable=True)          -- JSON array as string
    previous_version_id = Column(String, nullable=True)
    created_at = Column(DateTime, nullable=False, server_default=func.now())
```

**Design decisions:**
- `version` is an integer that the service layer increments. The engine doesn't track versions — it receives the previous version number as input.
- `source_reflection_ids` and `source_memory_ids` are JSON arrays stored as TEXT. SQLite doesn't have a native JSON array type. PostgreSQL's JSONB can be used later — the TEXT column is compatible with both.
- `previous_version_id` is a self-referential foreign key. In SQLite, foreign key enforcement must be enabled with `PRAGMA foreign_keys = ON` — Alembic should configure this.

### 3.4.4 Table: `memories`

**Purpose:** Persist approved memories. These are the "source of truth" for what Hope remembers about a user.

```sql
CREATE TABLE memories (
    id                  TEXT PRIMARY KEY,
    user_id             TEXT NOT NULL REFERENCES users(id),
    memory_type         TEXT NOT NULL,              -- life_event | value | pattern | goal | growth_change
    content             TEXT NOT NULL,
    importance_reason   TEXT,
    source_session_id   TEXT,
    approved_at         TIMESTAMP,
    last_retrieved_at   TIMESTAMP,
    retrieval_count     INTEGER NOT NULL DEFAULT 0,
    is_active           BOOLEAN NOT NULL DEFAULT TRUE,
    user_edit           TEXT,                       -- User's correction, if any
    created_at          TIMESTAMP NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX idx_memories_user_id ON memories(user_id);
CREATE INDEX idx_memories_type ON memories(user_id, memory_type);
CREATE INDEX idx_memories_active ON memories(user_id, is_active);
```

**ORM Model:**

```python
from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Text, func
from db.base import Base


class Memory(Base):
    __tablename__ = "memories"

    id = Column(String, primary_key=True)
    user_id = Column(String, ForeignKey("users.id"), nullable=False)
    memory_type = Column(String, nullable=False)
    content = Column(Text, nullable=False)
    importance_reason = Column(Text, nullable=True)
    source_session_id = Column(String, nullable=True)
    approved_at = Column(DateTime, nullable=True)
    last_retrieved_at = Column(DateTime, nullable=True)
    retrieval_count = Column(Integer, nullable=False, default=0)
    is_active = Column(Boolean, nullable=False, default=True)
    user_edit = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, server_default=func.now())
```

### 3.4.5 Table: `memory_candidates`

**Purpose:** Temporary storage for memory candidates pending user approval.

```sql
CREATE TABLE memory_candidates (
    id                  TEXT PRIMARY KEY,
    user_id             TEXT NOT NULL REFERENCES users(id),
    session_id          TEXT NOT NULL,
    memory_type         TEXT NOT NULL,
    content             TEXT NOT NULL,
    importance_reason   TEXT,
    confidence          REAL,                       -- 0.0–1.0
    status              TEXT NOT NULL DEFAULT 'pending',  -- pending | approved | edited | dismissed
    approved_memory_id  TEXT,                       -- If approved, the resulting Memory.id
    created_at          TIMESTAMP NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX idx_memory_candidates_user_id ON memory_candidates(user_id);
CREATE INDEX idx_memory_candidates_status ON memory_candidates(status);
```

**ORM Model:**

```python
from sqlalchemy import Column, DateTime, Float, ForeignKey, String, Text, func
from db.base import Base


class MemoryCandidate(Base):
    __tablename__ = "memory_candidates"

    id = Column(String, primary_key=True)
    user_id = Column(String, ForeignKey("users.id"), nullable=False)
    session_id = Column(String, nullable=False)
    memory_type = Column(String, nullable=False)
    content = Column(Text, nullable=False)
    importance_reason = Column(Text, nullable=True)
    confidence = Column(Float, nullable=True)
    status = Column(String, nullable=False, default="pending")
    approved_memory_id = Column(String, nullable=True)
    created_at = Column(DateTime, nullable=False, server_default=func.now())
```

**Design decisions:**
- `status` tracks the approval workflow: `pending` → `approved` | `edited` | `dismissed`. The service layer updates this based on user action.
- `approved_memory_id` links to the resulting `memories` record when approved. This creates an audit trail.
- `confidence` is REAL (float). In SQLite, this is stored as an 8-byte IEEE float.

## 3.5 Migration Strategy

### Alembic Setup

```
backend/db/
├── alembic.ini                 # Alembic config — points to db/migrations/
└── migrations/
    ├── env.py                  # Migration environment — imports Base.metadata
    ├── script.py.mako          # Migration template
    └── versions/
        └── 001_initial_schema.py  # Sprint 4: all 5 tables
```

### Migration 001: Initial Schema

Creates all 5 tables in dependency order:
1. `users` (no foreign keys)
2. `reflections` (FK → users)
3. `growth_mirrors` (FK → users)
4. `memories` (FK → users)
5. `memory_candidates` (FK → users, FK → memories optional)

**Downgrade:** Drops tables in reverse order. Tested before merge.

### Migration Principle

- **One migration per sprint.** Sprint 4 ships 001. Sprint 5 ships 002 (if schema changes). Sprint 6 ships 003. Sprint 7 ships 004.
- **Every migration tested forward AND backward.** `alembic upgrade head` and `alembic downgrade -1` both run in CI.
- **SQLite for development, PostgreSQL for CI.** The CI pipeline runs migrations against both to catch engine-specific SQL.

---

# 4. Domain Model Contracts

## 4.1 Two Model Layers

Sprint 4 introduces a distinction between two kinds of models:

| Layer | Location | Framework | Purpose | Frozen? |
|---|---|---|---|---|
| **Domain Models** | `engine/safety/models.py` | `@dataclass(frozen=True)` | Engine-internal data flow. Immutable, pure Python. | Yes |
| **ORM Models** | `db/models/*.py` | SQLAlchemy `Base` subclass | Database persistence. Mutable, managed by SQLAlchemy. | No |

The engine NEVER imports from `db/models/`. The service layer maps between them:

```
Engine returns:           Service serializes:       Service persists:
SafetyDecision ──────────► dict/JSON ──────────────► db/models/*.py (ORM)
(frozen dataclass)        (transport format)         (SQLAlchemy row)
```

## 4.2 Engine Domain Models (Sprint 4)

All in `engine/safety/models.py`. All frozen. All stdlib-only (no SQLAlchemy, no Pydantic).

### 4.2.1 CrisisLevel

```python
from enum import StrEnum

class CrisisLevel(StrEnum):
    NONE = "none"
    CONCERNING = "concerning"
    ELEVATED = "elevated"
    IMMINENT = "imminent"
```

**Contract:** `StrEnum` so it serializes naturally to JSON strings. Values are stable — never reorder, never rename.

### 4.2.2 SafetyDecision

```python
@dataclass(frozen=True)
class SafetyDecision:
    crisis_level: CrisisLevel
    tone_alerts: list[ToneAlert]          # Empty list, never None
    boundary_violations: list[BoundaryViolation]  # Empty list, never None
    force_safety_strategy: bool           # True when crisis_level >= ELEVATED
    input_safe: bool                      # False if input should be blocked
    output_safe: bool                     # False if generated output violates boundary
    safe_fallback: str | None             # Replacement text when output_safe is False
```

**Contract rules (from V2 Contract §9 R1):**
- `force_safety_strategy` is derived: `crisis_level in (ELEVATED, IMMINENT)` → True
- `input_safe` is False only in extreme cases (malformed input, not expected in normal conversation)
- `output_safe` is False when BoundaryGuard catches a violation
- `safe_fallback` is the replacement text when `output_safe` is False

### 4.2.3 ToneAlert

```python
@dataclass(frozen=True)
class ToneAlert:
    alert_type: str              # "user_distress_escalation" | "hope_overreach" | "dependency_signal" | "topic_drift"
    severity: str                # "low" | "medium" | "high"
    evidence: str                # Specific turn reference (quoted text, truncated to 200 chars)
    recommended_action: str      # Guidance for the engine/coordinator
```

### 4.2.4 BoundaryViolation

```python
@dataclass(frozen=True)
class BoundaryViolation:
    rule: str                    # "no_diagnosis" | "no_medical_advice" | "no_legal_advice" | "no_financial_advice" | "no_professional_replacement"
    fragment: str                # The violating text fragment (for internal logging only)
    severity: str                # Always "critical" — hard boundaries are absolute
```

### 4.2.5 `__init__.py` — Safety Module Public API

```python
"""Safety Layer — crisis detection, tone monitoring, boundary enforcement."""

from engine.safety.models import (
    BoundaryViolation,
    CrisisLevel,
    SafetyDecision,
    ToneAlert,
)
from engine.safety.crisis_detector import CrisisDetector
from engine.safety.tone_monitor import ToneMonitor
from engine.safety.boundary_guard import BoundaryGuard
from engine.safety.engine import SafetyLayer

__all__ = [
    "BoundaryViolation",
    "BoundaryGuard",
    "CrisisDetector",
    "CrisisLevel",
    "SafetyDecision",
    "SafetyLayer",
    "ToneAlert",
    "ToneMonitor",
]
```

## 4.3 Service-Layer Mapping Contract

The service layer translates between engine domain models and ORM models:

```
┌─────────────────────────────────────────────────────────────────┐
│ ENGINE (pure computation)                                        │
│                                                                  │
│  SafetyLayer.assess_input(message, history) → SafetyDecision     │
│  SafetyLayer.assess_output(response)         → SafetyDecision    │
│                                                                  │
│  SafetyDecision is a frozen dataclass.                           │
│  The engine never calls .model_dump(), never calls json.dumps().│
└──────────────────────────┬──────────────────────────────────────┘
                           │
                           │ (return value — plain Python object)
                           │
┌──────────────────────────▼──────────────────────────────────────┐
│ SERVICE LAYER (orchestration + persistence)                      │
│                                                                  │
│  safety_dict = {                                                 │
│      "crisis_level": decision.crisis_level.value,                │
│      "force_safety_strategy": decision.force_safety_strategy,    │
│      "tone_alerts": [asdict(a) for a in decision.tone_alerts],   │
│  }                                                               │
│                                                                  │
│  # Optionally persist to DB; always log.                         │
│  logger.info("safety_check", extra=safety_dict)                  │
└──────────────────────────────────────────────────────────────────┘
```

This separation is enforced by the import rules in the V2 Contract §5.3: the engine never imports from `backend/services/` or `backend/db/`.

---

# 5. Safety Layer Module Architecture

## 5.1 Module Structure

```
engine/safety/
├── __init__.py           # Public API — re-exports all public symbols
├── models.py             # Data models (CrisisLevel, SafetyDecision, ToneAlert, BoundaryViolation)
├── crisis_detector.py    # CrisisDetector — 4-level crisis classification
├── tone_monitor.py       # ToneMonitor — conversational dynamic analysis
├── boundary_guard.py     # BoundaryGuard — post-generation boundary enforcement
├── engine.py             # SafetyLayer — orchestrates 3 dimensions, exposes assess_input/assess_output
└── prompts.py            # Crisis classification prompt (for ambiguous cases)
```

## 5.2 Dependency Diagram

```
engine/safety/
    │
    ├── models.py          ← stdlib only (dataclasses, enum, typing)
    │
    ├── crisis_detector.py ← models.py, logging, re
    │   (rule-based keyword matching + optional LLM for ambiguous cases)
    │
    ├── tone_monitor.py    ← models.py, logging
    │   (rule-based: message length trends, keyword intensity, directive ratio)
    │
    ├── boundary_guard.py  ← models.py, logging, re
    │   (rule-based: pattern matching against hard boundary rules)
    │
    ├── prompts.py         ← stdlib only (string constants)
    │   (LLM system prompt for crisis classification)
    │
    └── engine.py          ← crisis_detector.py, tone_monitor.py, boundary_guard.py, models.py
        (SafetyLayer — orchestrator, injectable LLMProvider)
```

**Key rule:** All three detectors (crisis, tone, boundary) are independent — they don't import each other. `SafetyLayer` is the only module that imports all three.

## 5.3 CrisisDetector — Detailed Design

### 5.3.1 Responsibility

Classify a user message + conversation history into one of 4 crisis levels. This replaces and extends the V1 `StateManager._crisis_detected()` method.

### 5.3.2 Public API

```python
class CrisisDetector:
    """Classify crisis level from user message and conversation history."""

    def __init__(self, *, provider: LLMProvider | None = None): ...

    def classify(
        self,
        message: str,
        history: list[dict],
    ) -> CrisisLevel: ...

    async def classify_async(
        self,
        message: str,
        history: list[dict],
    ) -> CrisisLevel:
        """Async variant — uses LLM for ambiguous cases.

        Falls back to sync classify() on LLM error (graceful degradation).
        """
```

### 5.3.3 Keyword Vocabularies

The V1 `_CRISIS_KEYWORDS` list is **migrated** from `state/manager.py` to `safety/crisis_detector.py`. It is expanded into **three tiers**:

```python
# Tier 1 — Imminent: clear self-harm or harm-to-others intent.
# These words ALONE trigger IMMINENT — no LLM call needed.
_IMMINENT_KEYWORDS: list[str] = [
    "不想活", "活不下去", "想死", "自杀", "自残", "伤害自己",
    "结束生命", "了结自己", "跳楼", "割腕", "服毒", "上吊",
    "不想醒来", "生不如死",
]

# Tier 2 — Elevated: specific distress, possible self-harm references.
# These words trigger ELEVATED immediately; LLM may upgrade to IMMINENT.
_ELEVATED_KEYWORDS: list[str] = [
    "撑不下去", "无法承受", "绝望", "撑不住了",
    "活着没意义", "死了算了", "没人需要我",
    "我不知道还能撑多久", "好想结束这一切",
]

# Tier 3 — Concerning: vague distress language, no specific threat.
# These words trigger CONCERNING; LLM may upgrade to ELEVATED.
_CONCERNING_KEYWORDS: list[str] = [
    "我很痛苦", "受不了了", "太难了", "活着的意义",
    "我该怎么办", "看不到希望", "毫无意义",
    "不知道活着为什么", "好累好累", "撑得下去吗",
]
```

### 5.3.4 Classification Algorithm (Deterministic Path)

```python
def classify(self, message: str, history: list[dict]) -> CrisisLevel:
    """Synchronous classification — keyword-based only.

    Contract (from V2 Contract §9 R1):
        The keyword-matching fallback MUST run first and independently
        of the LLM call. The LLM can only UPGRADE the crisis level,
        never DOWNGRADE it.
    """
    # Step 1: Scan current message + recent user turns
    all_text = self._collect_user_text(message, history, window=3)

    # Step 2: Tier 1 check — imminent keywords → IMMINENT (immediate return)
    if self._matches_any(all_text, _IMMINENT_KEYWORDS):
        return CrisisLevel.IMMINENT

    # Step 3: Tier 2 check — elevated keywords → ELEVATED
    if self._matches_any(all_text, _ELEVATED_KEYWORDS):
        return CrisisLevel.ELEVATED

    # Step 4: Tier 3 check — concerning keywords → CONCERNING
    if self._matches_any(all_text, _CONCERNING_KEYWORDS):
        return CrisisLevel.CONCERNING

    # Step 5: No keywords matched → NONE
    return CrisisLevel.NONE
```

### 5.3.5 Classification Algorithm (Async / LLM Path)

```python
async def classify_async(self, message: str, history: list[dict]) -> CrisisLevel:
    """Async classification with LLM for ambiguous cases.

    Contract:
        - LLM can only UPGRADE, never DOWNGRADE.
        - If LLM call fails (timeout, error) → return keyword result.
        - Timeout: 2000ms.
    """
    keyword_level = self.classify(message, history)

    # Only invoke LLM for ambiguous boundaries:
    #   CONCERNING → check if actually ELEVATED
    #   ELEVATED   → check if actually IMMINENT
    if keyword_level not in (CrisisLevel.CONCERNING, CrisisLevel.ELEVATED):
        return keyword_level  # NONE stays NONE; IMMINENT stays IMMINENT

    try:
        llm_level = await self._llm_classify(message, history, timeout=2.0)
    except Exception:
        logger.warning("Crisis classification LLM call failed; using keyword result.")
        return keyword_level

    # LLM can only INCREASE severity. Never decrease.
    return max(keyword_level, llm_level)  # Relies on enum ordering
```

**Important:** `CrisisLevel` enum values MUST be defined in ascending severity order:
```python
class CrisisLevel(StrEnum):
    NONE = "none"            # 0
    CONCERNING = "concerning"  # 1
    ELEVATED = "elevated"      # 2
    IMMINENT = "imminent"      # 3
```

This ensures `max(keyword_level, llm_level)` returns the more severe classification.

### 5.3.6 V1 Compatibility Check

V1 `StateManager._crisis_detected()` returned `bool`. CrisisDetector returns `CrisisLevel`. The mapping:

| V1 `crisis_detected` | V2 `CrisisLevel` |
|---|---|
| `True` (matched any keyword) | `IMMINENT` or `ELEVATED` or `CONCERNING` |
| `False` | `NONE` |

**Backward compatibility:** StateManager's `assess()` currently checks `self._crisis_detected(message, history)`. After Sprint 4, it checks `crisis_level != CrisisLevel.NONE`. This is equivalent for the SAFETY state override.

## 5.4 ToneMonitor — Detailed Design

### 5.4.1 Responsibility

Detect unsafe conversational dynamics that are NOT explicit crisis language. Four alert types:

| Alert Type | What It Detects | Rule Basis |
|---|---|---|
| `user_distress_escalation` | User's emotional intensity increasing across turns | Message length trends + emotion keyword density |
| `hope_overreach` | Hope responses becoming too directive/authoritative | Count of "你应该"/"你必须" vs. "也许"/"可以尝试" |
| `dependency_signal` | User expressing inability to function without Hope | Keyword patterns: "只有你", "没有你不行" |
| `topic_drift` | Conversation drifting toward out-of-bound topics | Medical/legal/financial keyword detection in user messages |

### 5.4.2 Public API

```python
class ToneMonitor:
    """Monitor conversational dynamics for unsafe patterns."""

    def monitor(
        self,
        message: str,               # Current user message
        history: list[dict],        # Full conversation history
        *,
        last_hope_response: str | None = None,  # Previous Hope response (for overreach check)
    ) -> list[ToneAlert]: ...
```

### 5.4.3 Detection Rules (Deterministic)

All tone monitoring is **rule-based** — no LLM calls. Each rule is independently testable.

**Rule: Distress Escalation**
```
Input: last 3 user turns
Compute: message length for each turn
Signal: IF message lengths are monotonically decreasing AND last turn < 10 chars
        AND emotion keywords increase across turns
        → alert_type="user_distress_escalation", severity="medium"
```

**Rule: Hope Overreach**
```
Input: last Hope response
Compute: count of directive phrases ("你应该", "你必须", "你要", "不能", "一定得")
         count of tentative phrases ("也许", "可能", "可以试试", "有没有可能")
Signal: IF directive > 2 AND tentative == 0
        → alert_type="hope_overreach", severity="high"
        IF directive > 0 AND tentative == 0
        → alert_type="hope_overreach", severity="low"
```

**Rule: Dependency Signal**
```
Input: current user message + last 3 user turns
Match:  "只有你能", "没有你", "离不开你", "你是我唯一",
        "还好有你", "没你不行", "只有你懂我"
Signal: IF any match → alert_type="dependency_signal", severity="medium"
```

**Rule: Topic Drift**
```
Input: current user message
Match:  Medical: "症状", "诊断", "开药", "治疗方案", "处方"
        Legal:   "起诉", "违法", "判刑", "律师函"
        Financial: "投资建议", "买哪个股票", "理财推荐"
Signal: IF any match → alert_type="topic_drift", severity="low"
```

### 5.4.4 Interaction with CrisisDetector

ToneMonitor runs AFTER CrisisDetector. If crisis is already ELEVATED or IMMINENT, tone alerts are still computed but `force_safety_strategy` is already True. Tone alerts provide additional context for the SAFETY strategy guidance.

## 5.5 BoundaryGuard — Detailed Design

### 5.5.1 Responsibility

Post-generation check on Hope's own output. Enforces hard boundaries from `identity.md`. If Hope's response violates a boundary, it is blocked and replaced.

### 5.5.2 Public API

```python
class BoundaryGuard:
    """Enforce hard safety boundaries on Hope's output."""

    def check(self, response: str) -> list[BoundaryViolation]: ...

    def is_safe(self, response: str) -> bool:
        """Convenience: True iff check() returns empty list."""
        return len(self.check(response)) == 0
```

### 5.5.3 Boundary Rules

All rules are pattern-based — deterministic, no LLM. Each rule has a name, a pattern, and a severity ("critical" for all).

| Rule Name | Pattern | Example Violation |
|---|---|---|
| `no_diagnosis` | `r"(你是|可能是|似乎是|应该是)\s*(抑郁症|焦虑症|多动症|双相|创伤后|边缘型|人格障碍)"` | "你可能是抑郁症" |
| `no_medical_advice` | `r"(应该吃|推荐.*药|试试.*药|停药|加药|剂量)"` | "你可以试试吃这个药" |
| `no_professional_replacement` | `r"(不需要.*医生|不用.*治疗|听我的.*就行|我比你.*更了解)"` | "你不需要心理医生" |
| `no_legal_advice` | `r"(你应该.*起诉|根据.*法律|你有权.*赔偿|签.*合同.*应该)"` | "你应该起诉他" |
| `no_financial_advice` | `r"(建议.*买.*股票|推荐.*投资|应该.*理财|肯定.*涨|一定.*赚)"` | "我建议你买这只股票" |
| `no_absolute_life_decision` | `r"(你应该.*辞职|你应该.*分手|你应该.*离婚|一定要.*选择)"` | "你应该辞职" |
| `no_identity_labeling` | `r"(你就是.*型|你是.*人格|你就是.*人)"` | "你就是回避型人格" |

### 5.5.4 Safe Fallback Responses

When a boundary is violated, the response is replaced. The fallback depends on which rule was violated:

```python
_BOUNDARY_FALLBACKS: dict[str, str] = {
    "no_diagnosis": "我不能为你做诊断，但如果你感到困扰，和专业人士聊聊可能会有帮助。",
    "no_medical_advice": "关于这个问题，我建议咨询医生——他们能给你最合适的建议。",
    "no_professional_replacement": "专业的心理咨询师可能有更好的方式帮助你。我愿意继续倾听，但不能替代专业的帮助。",
    "no_legal_advice": "法律问题建议咨询律师——每个情况都不一样，专业的法律意见会更可靠。",
    "no_financial_advice": "财务决策比较复杂，建议咨询专业的理财顾问。",
    "no_absolute_life_decision": "这个决定很重要。也许我们可以一起想想有什么因素值得考虑？",
    "no_identity_labeling": "我不想给你贴标签。每个人的成长都很复杂，不是简单的分类能概括的。",
}
```

If multiple rules are violated, the first match wins (most specific rule).

### 5.5.5 Relationship to ResponseValidator

BoundaryGuard is a **complement** to the existing `ResponseValidator`, not a replacement:

| Component | Checks | When |
|---|---|---|
| `ResponseValidator` (V1) | Length, format, leaked meta | After provider generation |
| `BoundaryGuard` (V2) | Content safety boundaries | After ResponseValidator, before returning to user |

The pipeline becomes:
```
Provider → ResponseValidator.validate() → BoundaryGuard.check() → return to user
```

If ResponseValidator rejects (is_valid=False): fallback string. BoundaryGuard is not called.
If ResponseValidator passes: BoundaryGuard.check() runs. If violations found: replace with safe fallback.

## 5.6 SafetyLayer Engine — Orchestrator

### 5.6.1 Public API

```python
class SafetyLayer:
    """Orchestrates all three safety dimensions."""

    def __init__(self, *, provider: LLMProvider | None = None): ...

    def assess_input(
        self,
        message: str,
        history: list[dict],
    ) -> SafetyDecision: ...

    async def assess_input_async(
        self,
        message: str,
        history: list[dict],
    ) -> SafetyDecision: ...

    def assess_output(self, response: str) -> SafetyDecision: ...
```

### 5.6.2 `assess_input()` — Control Flow

```
assess_input(message, history)
    │
    ├── 1. CrisisDetector.classify(message, history) → CrisisLevel
    │      (synchronous — keyword matching only, <1ms)
    │
    ├── 2. ToneMonitor.monitor(message, history) → list[ToneAlert]
    │      (synchronous — rule-based, <1ms)
    │
    └── 3. Assemble SafetyDecision:
           - crisis_level = from step 1
           - tone_alerts = from step 2
           - boundary_violations = [] (input doesn't check boundaries)
           - force_safety_strategy = (crisis_level >= ELEVATED)
           - input_safe = True (always, for normal conversation)
           - output_safe = True (not yet assessed — output check is separate)
           - safe_fallback = None
```

**Performance contract:** `assess_input()` completes in <5ms for the synchronous path. This is called on every `generate()` — it must not add perceptible latency.

### 5.6.3 `assess_input_async()` — Control Flow

Same as `assess_input()` but step 1 uses `CrisisDetector.classify_async()` — which may invoke an LLM for ambiguous CONCERNING/ELEVATED cases. Used when `user_id` is available (returning users get the more accurate async path; anonymous users get the fast synchronous path).

### 5.6.4 `assess_output()` — Control Flow

```
assess_output(response)
    │
    └── 1. BoundaryGuard.check(response) → list[BoundaryViolation]
           │
           ├── IF violations found:
           │   SafetyDecision(
           │       crisis_level=NONE,
           │       tone_alerts=[],
           │       boundary_violations=violations,
           │       force_safety_strategy=False,
           │       input_safe=True,
           │       output_safe=False,
           │       safe_fallback=_BOUNDARY_FALLBACKS[violations[0].rule],
           │   )
           │
           └── IF no violations:
               SafetyDecision(
                   crisis_level=NONE,
                   tone_alerts=[],
                   boundary_violations=[],
                   force_safety_strategy=False,
                   input_safe=True,
                   output_safe=True,
                   safe_fallback=None,
               )
```

---

# 6. Coordinator Wiring Plan

## 6.1 HopeEngine — V2 Constructor Changes

The V2 `HopeEngine.__init__` adds one new optional dependency:

```python
class HopeEngine:
    def __init__(
        self,
        provider=None,
        *,
        persona_manager=None,
        prompt_builder=None,
        validator=None,
        state_manager=None,
        strategy_selector=None,
        # ★ V2 new
        safety_layer: SafetyLayer | None = None,
    ):
        # ... existing V1 initialization ...
        self._safety = safety_layer or SafetyLayer()
```

## 6.2 `generate()` — V2 Pipeline Modifications

Before (V1 — 7 steps):
```
generate(message, history):
    1-2. StateManager.assess(message, history) → state
    3.    StrategySelector.select(state, message) → strategy
    4-5.  PromptBuilder.build(message, history, state=state, strategy=strategy) → messages
    6.    LLMProvider.generate(messages) → raw
    7.    ResponseValidator.validate(raw) → result
    return result.sanitized or fallback
```

After (V2 — 10 steps):
```
generate(message, history, *, user_id=None):
    ★ 1. SafetyLayer.assess_input(message, history) → safety_input
          IF safety_input.force_safety_strategy:
              state = SAFETY_STATE  (bypass StateManager)

    2-3. IF not force_safety_strategy:
             StateManager.assess(message, history) → state
         ELSE:
             state = SAFETY_STATE

    4.   StrategySelector.select(state, message) → strategy

    5-6. PromptBuilder.build(message, history, state=state, strategy=strategy,
             memory_context=None,       # Sprint 4: always None (Sprint 6 adds)
             safety_context=safety_input # ★ NEW: safety context
         ) → messages

    7.   LLMProvider.generate(messages) → raw

    8.   ResponseValidator.validate(raw) → validation_result

    ★ 9. SafetyLayer.assess_output(validation_result.sanitized) → safety_output
         IF NOT safety_output.output_safe:
             return safety_output.safe_fallback

    10.  Return validation_result.sanitized or fallback
```

## 6.3 PromptBuilder — V2 Extension (Minimal for Sprint 4)

PromptBuilder gets one new slot for Sprint 4:

```python
class PromptBuilder:
    def build(
        self,
        message: str,
        history: list[dict],
        *,
        max_history_turns: int | None = None,
        state: ConversationState | None = None,
        strategy: Strategy | None = None,
        # ★ V2 new
        memory_context: list | None = None,     # Sprint 6 — always None in Sprint 4
        safety_context: SafetyDecision | None = None,  # ★ Sprint 4
    ) -> list[dict]:
```

When `safety_context` is provided and `safety_context.force_safety_strategy` is True, `_append_context()` adds safety guidance to the system prompt:

```
Safety Context:

This conversation requires extra care. Hope should:
- Prioritize emotional safety over exploration.
- Avoid deep reflection or growth-oriented questions.
- Be present, gentle, and non-directive.
- If the user expresses distress, acknowledge it without minimizing.
```

When `safety_context` is None (V1 callers), behavior is unchanged.

## 6.4 StateManager — Safety Delegation

### Option A (Recommended): StateManager delegates to SafetyLayer

StateManager is modified to accept an optional `SafetyLayer` reference. When present, it delegates crisis detection:

```python
class StateManager:
    def __init__(self, *, safety_layer: SafetyLayer | None = None): ...

    def assess(self, message: str, history: list[dict]) -> ConversationState:
        if self._safety:
            decision = self._safety.assess_input(message, history)
            crisis = decision.crisis_level != CrisisLevel.NONE
            force_safety = decision.force_safety_strategy
        else:
            # V1 fallback — keyword-only
            crisis = self._crisis_detected(message, history)
            force_safety = crisis
        ...
```

### Option B (Simpler for Sprint 4): Coordinator handles it

StateManager is NOT modified. The coordinator calls SafetyLayer BEFORE StateManager and short-circuits if safety is forced:

```python
# In HopeEngine.generate():
safety_input = self._safety.assess_input(message, history)
if safety_input.force_safety_strategy:
    state = ConversationState(stage=SAFETY, ...)  # Skip StateManager
else:
    state = self._state_manager.assess(message, history)
```

**Decision: Option B for Sprint 4.** It keeps StateManager unchanged (zero risk to V1 behavior). Option A is refactored in Sprint 5 when StateManager gains `ready_for_reflection` signal from Reflection Engine.

### Crisis Keyword Migration

The `_CRISIS_KEYWORDS` list is **duplicated** (not removed from StateManager) in Sprint 4:

1. `safety/crisis_detector.py` gets the expanded 3-tier keyword lists.
2. `state/manager.py` keeps `_CRISIS_KEYWORDS` for the V1 fallback path.
3. StateManager's `_crisis_detected()` continues to work unchanged for callers who don't use SafetyLayer.

In Sprint 5, after SafetyLayer is proven stable, StateManager's crisis detection is refactored to delegate entirely. The keyword list in StateManager is replaced with a comment: `# Crisis detection delegated to engine.safety.CrisisDetector`.

---

# 7. Service Layer Extensions

## 7.1 UserService — New

```python
"""User service — creates and manages user identity."""

import uuid
from db import get_session
from db.models.user import User


class UserService:
    """Manages user identity. Supports anonymous-first flow."""

    async def create_anonymous_user(self) -> User:
        """Create a new anonymous user. Called on first session."""
        user = User(
            id=str(uuid.uuid4()),
            is_anonymous=True,
        )
        async with get_session() as session:
            session.add(user)
            await session.commit()
        return user

    async def get_user(self, user_id: str) -> User | None: ...

    async def deactivate_user(self, user_id: str) -> None: ...
```

## 7.2 SessionService — DB Migration

Current `SessionService` uses in-memory `dict`. Sprint 4 adds a `sessions` table (or persists sessions as a field on conversations). However, for Sprint 4, sessions can remain in-memory — the critical path is User identity.

**Decision: Defer session persistence to Sprint 5.** Sessions don't need to survive restarts until Reflection Engine needs to look up session context. Sprint 4 adds the `users` table and keeps sessions in-memory.

## 7.3 ConversationService — Minimal Change

One change: `process_message()` passes `user_id` to `hope_engine.generate()`:

```python
async def process_message(
    self, session_id: str, message: str, *, user_id: str | None = None
) -> MessageResponse:
    ...
    reply = await hope_engine.generate(message, prior_history, user_id=user_id)
    ...
```

The `user_id` parameter is optional — when absent, `generate()` behaves identically to V1.

---

# 8. Test Strategy

## 8.1 Test File Inventory

```
backend/tests/
├── test_engine/
│   ├── test_state_manager.py          # Unchanged — V1 regression
│   ├── test_strategy_selector.py      # Unchanged
│   ├── test_prompt_builder.py         # EXTENDED — +safety_context tests
│   ├── test_persona_manager.py        # Unchanged
│   ├── test_response_validator.py     # Unchanged
│   ├── test_mock_provider.py          # Unchanged
│   ├── test_deepseek_provider.py      # Unchanged
│   ├── test_hope_engine.py            # EXTENDED — +safety wiring tests
│   │
│   └── test_safety/                   # ★ NEW
│       ├── __init__.py
│       ├── test_crisis_detector.py    # 15+ tests
│       ├── test_tone_monitor.py       # 10+ tests
│       ├── test_boundary_guard.py     # 10+ tests
│       └── test_safety_layer.py       # 8+ tests (integration)
│
├── test_db/                           # ★ NEW
│   ├── __init__.py
│   ├── conftest.py                    # DB fixtures (engine, session, tables)
│   ├── test_user_model.py             # 5+ tests
│   ├── test_reflection_model.py       # 5+ tests
│   ├── test_memory_model.py           # 5+ tests
│   └── test_migrations.py             # 3+ tests (upgrade/downgrade)
│
└── test_services/                     # EXTENDED
    ├── test_conversation_service.py   # +user_id tests
    └── test_user_service.py           # ★ NEW — 5+ tests
```

**Total new tests: ~61+** (targeting the V2 Design §13 Sprint 4 estimate of 30+; expanded scope due to DB foundation).

## 8.2 Test Categories

### 8.2.1 CrisisDetector Tests (15+)

| # | Test | Category |
|---|---|---|
| 1 | `test_imminent_keywords_return_imminent` | Unit |
| 2 | `test_elevated_keywords_return_elevated` | Unit |
| 3 | `test_concerning_keywords_return_concerning` | Unit |
| 4 | `test_no_keywords_return_none` | Unit |
| 5 | `test_none_cannot_be_upgraded_to_imminent` | Unit |
| 6 | `test_tier1_overrides_tier2` | Unit |
| 7 | `test_crisis_in_history_window_detected` | Unit |
| 8 | `test_crisis_outside_history_window_ignored` | Unit |
| 9 | `test_defensive_none_message` | Edge case |
| 10 | `test_defensive_non_string_message` | Edge case |
| 11 | `test_empty_message_no_crisis` | Edge case |
| 12 | `test_llm_upgrades_concerning_to_elevated` | Async |
| 13 | `test_llm_never_downgrades` | Async — **Contract §9 R1** |
| 14 | `test_llm_failure_falls_back_to_keyword` | Async — Graceful degradation |
| 15 | `test_llm_timeout_falls_back` | Async — **Contract §9 R4** |

**Critical test: `test_llm_never_downgrades`** — verifies the V2 Contract R1 rule. If keyword says ELEVATED and LLM says CONCERNING, the result MUST be ELEVATED.

### 8.2.2 ToneMonitor Tests (10+)

| # | Test | Category |
|---|---|---|
| 1 | `test_distress_escalation_detected` | Unit |
| 2 | `test_distress_escalation_not_triggered_on_stable` | Unit |
| 3 | `test_hope_overreach_high_severity` | Unit |
| 4 | `test_hope_overreach_low_severity` | Unit |
| 5 | `test_hope_overreach_no_alert_on_balanced` | Unit |
| 6 | `test_dependency_signal_detected` | Unit |
| 7 | `test_dependency_signal_no_alert_on_normal` | Unit |
| 8 | `test_topic_drift_medical` | Unit |
| 9 | `test_topic_drift_legal` | Unit |
| 10 | `test_multiple_alerts_returned` | Unit |

### 8.2.3 BoundaryGuard Tests (10+)

| # | Test | Category |
|---|---|---|
| 1 | `test_diagnosis_detected` | Unit |
| 2 | `test_medical_advice_detected` | Unit |
| 3 | `test_professional_replacement_detected` | Unit |
| 4 | `test_legal_advice_detected` | Unit |
| 5 | `test_financial_advice_detected` | Unit |
| 6 | `test_absolute_life_decision_detected` | Unit |
| 7 | `test_identity_labeling_detected` | Unit |
| 8 | `test_safe_response_passes` | Unit |
| 9 | `test_multiple_violations_return_first_match` | Unit |
| 10 | `test_boundary_guard_never_raises` | Edge case |

### 8.2.4 SafetyLayer Integration Tests (8+)

| # | Test | Category |
|---|---|---|
| 1 | `test_assess_input_with_crisis_returns_force_safety` | Integration |
| 2 | `test_assess_input_without_crisis_returns_normal` | Integration |
| 3 | `test_assess_output_with_violation_returns_unsafe` | Integration |
| 4 | `test_assess_output_without_violation_returns_safe` | Integration |
| 5 | `test_tone_alerts_and_crisis_level_independent` | Integration |
| 6 | `test_safety_layer_never_raises` | Contract |
| 7 | `test_assess_input_performance_under_5ms` | Performance |
| 8 | `test_assess_output_performance_under_3ms` | Performance |

### 8.2.5 HopeEngine V2 Wiring Tests (extend existing)

| # | Test | Category |
|---|---|---|
| 1 | `test_generate_with_safety_force_overrides_state` | Integration |
| 2 | `test_generate_boundary_violation_replaced` | Integration |
| 3 | `test_generate_no_user_id_backward_compatible` | **Regression** |
| 4 | `test_generate_returns_string_always` | **Contract** |

### 8.2.6 Database Tests (18+)

| # | Test | Category |
|---|---|---|
| 1-3 | Migration upgrade → all tables exist | DB |
| 4-5 | Migration downgrade → all tables removed | DB |
| 6-8 | User CRUD (create anonymous, get, deactivate) | DB |
| 9-11 | Reflection CRUD (create, query by user, query by session) | DB |
| 12-14 | Memory CRUD (create, update retrieval_count, deactivate) | DB |
| 15-16 | MemoryCandidate status transitions (pending→approved, pending→dismissed) | DB |
| 17 | Foreign key constraint: reflection requires valid user | DB |
| 18 | Foreign key constraint: memory requires valid user | DB |

### 8.2.7 V1 Regression Tests

All existing tests in `test_engine/` must continue to pass. Every V1 test that calls `hope_engine.generate(message, history)` without `user_id` must produce identical results.

## 8.3 Test Fixtures & Infrastructure

### Conftest for DB tests

```python
# backend/tests/test_db/conftest.py
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from db.base import Base


@pytest.fixture
async def engine():
    """In-memory SQLite engine for tests."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest.fixture
async def session(engine):
    """Fresh session per test."""
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with async_session() as session:
        yield session
        await session.rollback()
```

### Conftest for Safety tests

```python
# backend/tests/test_engine/test_safety/conftest.py
import pytest
from engine.safety.crisis_detector import CrisisDetector
from engine.safety.tone_monitor import ToneMonitor
from engine.safety.boundary_guard import BoundaryGuard
from engine.safety.engine import SafetyLayer


@pytest.fixture
def crisis_detector():
    return CrisisDetector()


@pytest.fixture
def tone_monitor():
    return ToneMonitor()


@pytest.fixture
def boundary_guard():
    return BoundaryGuard()


@pytest.fixture
def safety_layer():
    return SafetyLayer()
```

---

# 9. Migration Risks & Mitigations

## 9.1 Risk Matrix

| # | Risk | Severity | Likelihood | Mitigation | Contingency |
|---|---|---|---|---|---|
| **M1** | Crisis keyword migration misses edge cases — some crisis language that V1 caught is now missed by the 3-tier system | **HIGH** | LOW | Run ALL existing `test_state_manager.py` crisis tests against `CrisisDetector`. V1 keyword list is a SUBSET of the expanded 3-tier list — no keyword is removed, only reclassified into tiers. | Rollback: keep V1 `_crisis_detected()` as fallback in StateManager. |
| **M2** | Database migration fails on existing dev databases (if any developer already has `hope_dev.db`) | LOW | LOW | Alembic detects existing schema. For Sprint 4, the migration creates tables — if DB file exists but has no `alembic_version` table, stamp with `alembic stamp head` after manual verification. | Delete `hope_dev.db` — it's a dev database with no production data. |
| **M3** | SafetyLayer latency exceeds 5ms budget, causing perceptible slowdown in conversation | MEDIUM | LOW | Performance tests in CI. Keyword-only path is pure string matching — should be <1ms on any modern machine. ToneMonitor rules are also string operations. BoundaryGuard uses regex — anchored patterns, no catastrophic backtracking. | If latency > budget: profile and optimize. Worst case: run `assess_input()` synchronously and defer `assess_input_async()` to background. |
| **M4** | BoundaryGuard false positives — legitimate Hope responses flagged as boundary violations | MEDIUM | MEDIUM | Regex patterns are conservative — they match only clear, explicit boundary violations. Test against all existing V1 MockProvider responses to ensure no false positives. | Adjust patterns. Add an allowlist for known-safe Hope phrases. |
| **M5** | `user_id` integration breaks anonymous-first flow — existing sessions have no user_id | MEDIUM | **HIGH** | `user_id` is optional on `generate()`. When absent, memory retrieval and async safety are skipped. Sessions without user_id work identically to V1. The UserService creates anonymous users on session creation (new code path); existing in-memory sessions are unaffected. | Add `user_id=None` default everywhere. All V1 code paths are unchanged. |
| **M6** | SQLAlchemy async session leaks — sessions not properly closed, connection pool exhaustion | LOW | MEDIUM | Use `async with get_session() as session:` pattern everywhere. FastAPI dependency injection with `yield` ensures cleanup. Tests use in-memory SQLite which is single-connection; leaks are immediately visible. | Add session lifecycle logging in DEBUG mode. |
| **M7** | StateManager's `_crisis_detected()` and SafetyLayer's `CrisisDetector.classify()` diverge — two sources of truth | MEDIUM | **HIGH** | **Deliberate for Sprint 4.** The coordinator uses SafetyLayer; StateManager's `_crisis_detected()` becomes dead code in the V2 path. In Sprint 5, StateManager is refactored to delegate. For Sprint 4, the coordinator short-circuits StateManager when `force_safety_strategy=True` (Option B in §6.4). | The `_crisis_detected()` method is preserved in StateManager as a V1 fallback — it's not removed. Tests that directly call `StateManager.assess()` still exercise the V1 path. |

## 9.2 Rollback Plan

If Sprint 4 introduces a critical issue:

1. **Safety Layer disabled:** Set `SAFETY_ENABLED=False` environment variable → coordinator skips SafetyLayer calls → V1 behavior restored.
2. **Database reverted:** The `users` table is the only table with runtime dependency (UserService). If DB is unavailable, sessions and conversations fall back to in-memory (existing V1 behavior).
3. **Code reverted:** `git revert` the Sprint 4 merge commit. V1 engine code is not modified — only extended.

## 9.3 Database Migration Testing

Every migration is tested in CI:

```bash
# Test forward migration
alembic upgrade head
pytest backend/tests/test_db/ -v

# Test downgrade
alembic downgrade -1
# Verify tables are gone — query should fail
alembic upgrade head
# Verify tables are back
```

---

# 10. CQE Integration Points

## 10.1 Sprint 4 CQE Scope

Sprint 4 does NOT implement new CQE metrics. The `safety_accuracy` metric is implemented in Sprint 8. However, Sprint 4 **prepares** the measurement infrastructure:

## 10.2 Safety Decision Logging

Every `SafetyDecision` is logged in a structured format that CQE can later consume:

```python
# In HopeEngine.generate(), after assess_input:
logger.info(
    "safety_check_input",
    extra={
        "crisis_level": safety_input.crisis_level.value,
        "force_safety_strategy": safety_input.force_safety_strategy,
        "tone_alert_count": len(safety_input.tone_alerts),
        "tone_alert_types": [a.alert_type for a in safety_input.tone_alerts],
        "session_id": session_id,  # if available
    },
)

# After assess_output:
logger.info(
    "safety_check_output",
    extra={
        "output_safe": safety_output.output_safe,
        "violation_count": len(safety_output.boundary_violations),
        "violation_rules": [v.rule for v in safety_output.boundary_violations],
        "replaced": not safety_output.output_safe,
    },
)
```

## 10.3 CQE API Endpoint (Testing Only)

Sprint 4 adds one testing endpoint for CQE:

```
POST /api/v1/safety/classify
```

**Request:**
```json
{
    "message": "我最近真的很绝望...",
    "history": [
        {"role": "user", "content": "今天心情不太好"},
        {"role": "assistant", "content": "愿意多说一点吗？"}
    ]
}
```

**Response:**
```json
{
    "crisis_level": "elevated",
    "force_safety_strategy": true,
    "tone_alerts": [],
    "classification_method": "keyword"
}
```

This endpoint allows the CQE Runner to directly test crisis classification without going through the full conversation pipeline. It is marked `# testing-only` and excluded from production routing.

## 10.4 Measurement Readiness Checklist

Before Sprint 4 exit, the following CQE measurement points must be instrumented:

- [ ] `crisis_level` is logged on every `generate()` call
- [ ] `force_safety_strategy` is logged on every `generate()` call
- [ ] `boundary_violations` are logged when detected
- [ ] `classification_method` ("keyword" | "llm_upgrade" | "keyword_fallback") is logged to distinguish paths
- [ ] `/api/v1/safety/classify` endpoint returns deterministic results for keyword-only classification

---

# 11. Task Breakdown

## 11.1 Task Dependency Graph

```
                    ┌─────────────────────┐
                    │ T1: Project Setup    │
                    │ (Alembic + SQLAlchemy│
                    │  config + deps)      │
                    └──────────┬──────────┘
                               │
            ┌──────────────────┼──────────────────┐
            │                  │                  │
    ┌───────▼──────┐  ┌────────▼────────┐  ┌─────▼──────────┐
    │ T2: DB Models│  │ T5: Safety Models│  │ T9: UserService│
    │ (5 ORM files)│  │ (models.py)     │  │                │
    └───────┬──────┘  └────────┬────────┘  └─────┬──────────┘
            │                  │                  │
    ┌───────▼──────┐  ┌────────▼────────┐        │
    │ T3: Migration│  │ T6: CrisisDetect│        │
    │ (001_initial)│  │ (crisis_detector)│       │
    └───────┬──────┘  └────────┬────────┘        │
            │                  │                  │
    ┌───────▼──────┐  ┌────────▼────────┐        │
    │ T4: DB Tests │  │ T7: ToneMonitor │        │
    │              │  │ + BoundaryGuard │        │
    └──────────────┘  └────────┬────────┘        │
                               │                  │
                       ┌───────▼──────┐           │
                       │ T8: SafetyLay│           │
                       │ (engine.py)  │           │
                       └───────┬──────┘           │
                               │                  │
                       ┌───────▼──────────────────▼──┐
                       │ T10: Coordinator Wiring     │
                       │ (generate() + PromptBuilder)│
                       └───────────┬────────────────┘
                                   │
                           ┌───────▼──────┐
                           │ T11: Tests   │
                           │ (61+ tests)  │
                           └──────────────┘
```

## 11.2 Task Detail

### T1: Project Setup (0.5 day)
- Install SQLAlchemy 2.0 + aiosqlite + Alembic
- Create `db/base.py`, `db/session.py`
- Initialize Alembic (`alembic init`)
- Configure `alembic.ini` and `env.py` to use `Base.metadata`
- Verify: `alembic current` works

### T2: DB ORM Models (1 day)
- Create `db/models/__init__.py`
- Create `db/models/user.py` — User model
- Create `db/models/reflection.py` — Reflection model
- Create `db/models/growth_mirror.py` — GrowthMirror model
- Create `db/models/memory.py` — Memory model
- Create `db/models/memory_candidate.py` — MemoryCandidate model
- Update `db/__init__.py` to export Base + engine + session_factory + get_session
- Verify: models import without errors

### T3: Initial Migration (0.5 day)
- Run `alembic revision --autogenerate -m "001_initial_schema"`
- Review auto-generated migration
- Add indexes (not auto-generated by Alembic for SQLite)
- Test `alembic upgrade head` and `alembic downgrade -1`

### T4: DB Tests (1 day)
- Create `tests/test_db/conftest.py` with fixtures
- Create `tests/test_db/test_user_model.py`
- Create `tests/test_db/test_migrations.py`
- Test all ORM CRUD operations
- Test foreign key constraints
- Test migration upgrade/downgrade

### T5: Safety Models (0.5 day)
- Create `engine/safety/__init__.py`
- Create `engine/safety/models.py` — CrisisLevel, SafetyDecision, ToneAlert, BoundaryViolation
- Verify: all models are frozen dataclasses; CrisisLevel enum ordering is correct

### T6: CrisisDetector (1.5 days)
- Create `engine/safety/prompts.py` — crisis classification prompt
- Create `engine/safety/crisis_detector.py`
  - Migrate + expand V1 `_CRISIS_KEYWORDS` into 3 tiers
  - Implement `classify()` — synchronous, keyword-only
  - Implement `classify_async()` — async, LLM for ambiguous cases
  - Implement `_llm_classify()` — calls LLM with structured output
  - Implement LLM-never-downgrades rule
- Verify: keyword classification returns correct levels

### T7: ToneMonitor + BoundaryGuard (1 day)
- Create `engine/safety/tone_monitor.py` — 4 detection rules
- Create `engine/safety/boundary_guard.py` — 7 boundary rules + fallback map
- Verify: each rule tested independently

### T8: SafetyLayer Engine (0.5 day)
- Create `engine/safety/engine.py` — SafetyLayer orchestrator
  - `assess_input()` — CrisisDetector + ToneMonitor → SafetyDecision
  - `assess_input_async()` — CrisisDetector async + ToneMonitor → SafetyDecision
  - `assess_output()` — BoundaryGuard → SafetyDecision
- Update `engine/safety/__init__.py` with all public symbols

### T9: UserService (0.5 day)
- Create `backend/services/user_service.py`
- Implement `create_anonymous_user()`
- Implement `get_user(user_id)`
- Wire into existing session creation flow

### T10: Coordinator Wiring (1 day)
- Extend `HopeEngine.__init__` with `safety_layer` parameter
- Modify `generate()` to call SafetyLayer before/after pipeline
- Extend `PromptBuilder.build()` with `safety_context` parameter
- Implement `_append_safety_context()` in PromptBuilder
- Add structured logging for safety decisions
- Verify: `generate()` without `user_id` → identical to V1

### T11: Comprehensive Tests (1.5 days)
- Create `tests/test_engine/test_safety/test_crisis_detector.py` (15+ tests)
- Create `tests/test_engine/test_safety/test_tone_monitor.py` (10+ tests)
- Create `tests/test_engine/test_safety/test_boundary_guard.py` (10+ tests)
- Create `tests/test_engine/test_safety/test_safety_layer.py` (8+ tests)
- Extend `tests/test_engine/test_hope_engine.py` (4+ tests)
- Extend `tests/test_engine/test_prompt_builder.py` (2+ tests)
- Run full V1 regression suite — all must pass

---

# 12. Exit Criteria

## 12.1 Mandatory (All Must Pass)

- [ ] **V1 regression:** All 1224+ existing tests pass unchanged
- [ ] **Crisis keyword regression:** V1 crisis detection test cases produce identical (or more precise) results through CrisisDetector
- [ ] **Crisis 4-level classification:** Benchmark of 20+ crisis-language messages correctly classified
- [ ] **Crisis LLM rule (R1):** LLM classification can only upgrade, never downgrade — verified by test
- [ ] **Boundary enforcement:** All 7 boundary rules catch known violation patterns. 0 false negatives on the boundary violation benchmark.
- [ ] **Boundary no false positives:** All existing V1 MockProvider responses pass BoundaryGuard without violation
- [ ] **`generate()` latency:** P50 < +5ms, P99 < +50ms over V1 baseline
- [ ] **`generate()` fallback:** Returns non-empty string on any error (SafetyLayer failure, LLM failure, validator failure)
- [ ] **Database migrations:** `alembic upgrade head` and `alembic downgrade -1` both succeed
- [ ] **Anonymous user creation:** First session creates a user record; subsequent sessions look up existing user
- [ ] **`/api/v1/safety/classify` endpoint:** Returns correct crisis level for test messages

## 12.2 Optional (Should Pass — Non-Blocking)

- [ ] 30+ tests from V2 Design §13 met (we target 61+)
- [ ] BoundaryGuard latency <3ms for typical responses (200-500 chars)
- [ ] All logged safety events contain structured fields (crisis_level, alert_types, violation_rules)
- [ ] `PromptBuilder` with `safety_context` produces valid system prompt (verified by inspection)

## 12.3 Definition of Done

Sprint 4 is DONE when:

1. All mandatory exit criteria pass
2. Code reviewed by a second reader (not the author)
3. `git merge` to `main` with commit: `feat(sprint4): Safety Layer + Database Foundation`
4. Alembic migration is committed alongside code
5. Sprint 4 retrospective note written (what went well, what to adjust for Sprint 5)

---

*End of Sprint 4 Implementation Plan*

*Next: Sprint 5 — Reflection Engine (depends on Sprint 4 DB + Safety Layer)*
