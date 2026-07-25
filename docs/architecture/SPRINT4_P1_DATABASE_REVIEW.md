# Sprint 4 P1 Review — Database Foundation

**Status:** CTO Architecture Review — Approved with Conditions
**Author:** CTO / Design Authority
**Date:** 2026-07-18
**Review Scope:** Phase P1 only (Database Foundation). Does NOT cover Safety Layer (P2–P7).
**References:**
- [08_HOPE_ENGINE_V2_CONTRACT.md](08_HOPE_ENGINE_V2_CONTRACT.md) — §2.3, §3.4–3.5, §5, §6, §10
- [09_SPRINT4_IMPLEMENTATION_PLAN.md](09_SPRINT4_IMPLEMENTATION_PLAN.md) — §3 (Database Foundation Design)
- [SPRINT4_IMPLEMENTATION_CHECKLIST.md](SPRINT4_IMPLEMENTATION_CHECKLIST.md) — Phase 1, Gates 1.A–1.C
- [SPRINT4_CODE_REVIEW_RULES.md](SPRINT4_CODE_REVIEW_RULES.md) — R2, R4, R11, R12, R16

---

## Verdict: APPROVED WITH CONDITIONS

The database foundation design is sound. Five conditions must be met before Phase P2 (Safety Models) begins. These are not implementation details — they are architecture constraints that, if violated, will create compounding problems in Sprints 5–7.

---

# 1. Approved File Creation List

## 1.1 Creation Order (Mandatory — Respect Dependencies)

Files must be created in this exact order. Each file depends only on files above it.

| Step | File | Purpose | Depends On |
|---|---|---|---|
| **P1.1** | `backend/db/base.py` | `DeclarativeBase` subclass | `sqlalchemy` (pip) |
| **P1.2** | `backend/db/session.py` | `create_async_engine`, `async_sessionmaker`, `get_session` dependency | `base.py`, `config/settings.py` |
| **P1.3** | `backend/db/models/user.py` | `User` ORM model | `base.py` |
| **P1.4** | `backend/db/models/reflection.py` | `Reflection` ORM model | `base.py` |
| **P1.5** | `backend/db/models/growth_mirror.py` | `GrowthMirror` ORM model | `base.py` |
| **P1.6** | `backend/db/models/memory.py` | `Memory` ORM model | `base.py` |
| **P1.7** | `backend/db/models/memory_candidate.py` | `MemoryCandidate` ORM model | `base.py` |
| **P1.8** | `backend/db/models/__init__.py` | Re-exports all 5 ORM models | P1.3–P1.7 |
| **P1.9** | `backend/db/__init__.py` | Public API: `Base`, `engine`, `async_session_factory`, `get_session` | `base.py`, `session.py` |
| **P1.10** | `backend/db/migrations/env.py` | Alembic environment — `target_metadata = Base.metadata` | P1.9, `alembic init` |
| **P1.11** | `backend/db/migrations/alembic.ini` | Alembic config — `sqlalchemy.url` | `alembic init` |
| **P1.12** | `backend/db/migrations/versions/001_initial_schema.py` | Migration: creates/drops all 5 tables | P1.3–P1.7, `alembic revision --autogenerate` |

## 1.2 File Count

- **11 new files** (P1.1–P1.9 + P1.10–P1.12)
- **0 existing files modified** in Phase P1
- **1 existing file replaced**: `backend/db/__init__.py` (currently a placeholder comment)

## 1.3 File Dependency Graph

```
sqlalchemy (pip)
    │
    └── base.py (P1.1)
        │
        ├── session.py (P1.2) ─── config/settings.py
        │
        ├── models/user.py (P1.3)
        ├── models/reflection.py (P1.4)
        ├── models/growth_mirror.py (P1.5)
        ├── models/memory.py (P1.6)
        └── models/memory_candidate.py (P1.7)
            │
            └── models/__init__.py (P1.8)
                │
                └── db/__init__.py (P1.9)
                        │
                        └── migrations/env.py (P1.10)
                        └── migrations/versions/001_initial_schema.py (P1.12)
```

No file in this phase imports from `engine/`, `services/`, `api/`, or any test file.

---

# 2. Forbidden Modifications

## 2.1 Files That MUST NOT Be Modified

| File | Reason | Risk if Modified |
|---|---|---|
| `engine/coordinator.py` | P1 is pure database — coordinator wiring is P5 | Breaks phase isolation. Coordinator shouldn't know DB exists yet. |
| `engine/state/manager.py` | Crisis keywords stay until Safety Layer extraction (P3) | Premature refactor. Two sources of truth during partial migration. |
| `engine/prompt/builder.py` | `safety_context` slot is P5 | PromptBuilder shouldn't accept params it can't use yet. |
| `config/settings.py` | `DATABASE_URL` already exists — no new config needed | Changing settings format could break V1 startup. |
| `services/conversation_service.py` | `user_id` parameter is P6 | Service shouldn't pass user_id until UserService exists. |
| `services/session_service.py` | Session persistence deferred to Sprint 5 | In-memory sessions are V1 baseline — don't touch. |
| `backend/models/*.py` | Pydantic API models are separate from ORM models | Mixing Pydantic and SQLAlchemy in the same directory creates import confusion. |

## 2.2 Conditional Allowance

| File | Allowed | Forbidden |
|---|---|---|
| `backend/db/__init__.py` | Replace placeholder comment with public API | No imports from `engine/`, `services/`, `api/` |
| `requirements.txt` / `pyproject.toml` | Add `sqlalchemy[asyncio]`, `aiosqlite`, `alembic` | Remove or change existing dependency versions |

---

# 3. SQLAlchemy Architecture Risks

## 3.1 Risk Assessment Matrix

| # | Risk | Severity | Likelihood | Impact if Realized |
|---|---|---|---|---|
| **A1** | Async SQLAlchemy + aiosqlite connection pooling conflicts | MEDIUM | MEDIUM | SQLite doesn't support connection pooling. `create_async_engine` with default `pool_size=5` + SQLite → "database is locked" under concurrent access. |
| **A2** | `DeclarativeBase` metadata registration failure | LOW | LOW | If `Base.metadata` doesn't pick up all model classes before `alembic revision --autogenerate`, tables are missing from migration. |
| **A3** | SQLite foreign key enforcement disabled by default | MEDIUM | HIGH | SQLite requires `PRAGMA foreign_keys = ON` — it's OFF by default. Without this, `ForeignKey` constraints are silently ignored. |
| **A4** | PostgreSQL incompatibility in column types | LOW | LOW | `DateTime` with `server_default=func.now()` works on both. `String` with no length works on both. `Text` works on both. Risk is low but migration must be tested against PostgreSQL in CI before Sprint 5. |
| **A5** | In-memory SQLite for tests doesn't test real constraints | LOW | MEDIUM | `sqlite:///:memory:` doesn't persist. Some Alembic operations behave differently. Test suites can't detect file-based SQLite locking issues. |
| **A6** | `expire_on_commit=False` hides stale-data bugs | LOW | LOW | This is intentional (prevents detached instance errors in async code). But it means ORM objects after commit are NOT refreshed — if the DB changes underneath, stale data may be used. |

## 3.2 Mandatory Mitigations

### M-A1: SQLite Connection Pooling

```python
# In db/session.py — SQLite requires these exact settings:
engine = create_async_engine(
    settings.DATABASE_URL,
    echo=settings.DEBUG,
    connect_args={"check_same_thread": False},  # Required for async SQLite
    poolclass=NullPool,                          # SQLite: no pooling
)
```

**Verify:** After creation, run 10 concurrent coroutines doing `get_session()` — 0 "database is locked" errors.

### M-A3: Foreign Key Enforcement

```python
# In db/session.py or db/base.py — must be called once at engine creation:
@event.listens_for(engine.sync_engine, "connect")
def _set_sqlite_pragma(dbapi_connection, connection_record):
    """Enable foreign key constraints on SQLite connections."""
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys = ON")
    cursor.close()
```

**Verify:** Insert a reflection with non-existent `user_id` → expect `IntegrityError`.

### M-A4: PostgreSQL CI Test

Add to CI pipeline (can be deferred to Sprint 5 Gate, but infrastructure must exist):

```yaml
# .github/workflows/test.yml (or equivalent)
- name: Test with PostgreSQL
  run: |
    docker run -d -e POSTGRES_DB=hope_test -e POSTGRES_PASSWORD=test postgres:16
    DATABASE_URL=postgresql+asyncpg://postgres:test@localhost/hope_test pytest tests/test_db/ -v
```

**Gate:** PostgreSQL test passes before Sprint 5 starts. Not required for P1 gate.

## 3.3 Architecture Decision: ORM Model Location

**Decision:** ORM models live in `db/models/`, NOT in `models/`.

**Rationale:** `backend/models/` already contains Pydantic models for API request/response shapes. Co-locating SQLAlchemy ORM models there creates ambiguity:
- `from models.user import User` — is this Pydantic or SQLAlchemy?
- Auto-import tools (Alembic, SQLAlchemy) scan for `Base` subclasses — mixing them with Pydantic models risks false positives.

`db/models/` is unambiguous: everything there is SQLAlchemy.

**This is binding.** Do NOT create ORM models in `backend/models/`.

---

# 4. Migration Requirements

## 4.1 Alembic Setup

### Step 1: Initialize

```bash
cd backend
alembic init db/migrations
```

This creates:
- `db/migrations/alembic.ini` — configuration file
- `db/migrations/env.py` — migration environment
- `db/migrations/script.py.mako` — migration template

### Step 2: Configure env.py

The `env.py` file MUST be edited. The auto-generated version imports a `Base` from a `models.py` that doesn't exist. Replace with:

```python
# In db/migrations/env.py
from db.base import Base
target_metadata = Base.metadata
```

### Step 3: Configure alembic.ini

```ini
# In db/migrations/alembic.ini
sqlalchemy.url = sqlite+aiosqlite:///./hope_dev.db
```

**DO NOT** use `sqlalchemy.url = driver://user:pass@localhost/dbname` — this is a template value. Replace with the actual dev URL.

### Step 4: Import All Models Before Autogenerate

Alembic's `--autogenerate` only detects models that have been imported. Before running the revision, verify:

```python
# Run in Python REPL:
from db.base import Base
from db.models import User, Reflection, GrowthMirror, Memory, MemoryCandidate
print(Base.metadata.tables.keys())
# MUST show: dict_keys(['users', 'reflections', 'growth_mirrors', 'memories', 'memory_candidates'])
```

If any table is missing, the corresponding ORM model wasn't imported. Alembic won't detect it.

### Step 5: Generate Migration

```bash
alembic revision --autogenerate -m "001_initial_schema"
```

### Step 6: Review Generated Migration

The auto-generated migration file at `db/migrations/versions/001_initial_schema.py` MUST be manually reviewed for:

| Check | What to Look For |
|---|---|
| **Table order** | `upgrade()` creates: `users` → `reflections` → `growth_mirrors` → `memories` → `memory_candidates` |
| **Downgrade order** | `downgrade()` drops: `memory_candidates` → `memories` → `growth_mirrors` → `reflections` → `users` |
| **Foreign keys** | All `ForeignKey` columns present with correct target table.column |
| **Indexes** | Alembic SQLite autogenerate often misses `CREATE INDEX`. Add manually if missing. |
| **Nullable** | `username`, `user_edit`, `last_retrieved_at`, `approved_memory_id`, `confidence` are nullable. All others are not. |
| **Defaults** | `is_anonymous=True`, `retrieval_count=0`, `is_active=True`, `status='pending'` |

### Step 7: Add Missing Indexes

Alembic `--autogenerate` with SQLite does NOT detect indexes. Add these manually to the `upgrade()` function:

```python
def upgrade():
    # ... create tables ...
    op.create_index("idx_reflections_user_id", "reflections", ["user_id"])
    op.create_index("idx_reflections_session_id", "reflections", ["session_id"])
    op.create_index("idx_reflections_created_at", "reflections", ["created_at"])
    op.create_index("idx_growth_mirrors_user_id", "growth_mirrors", ["user_id"])
    op.create_index("idx_growth_mirrors_version", "growth_mirrors", ["user_id", "version"])
    op.create_index("idx_memories_user_id", "memories", ["user_id"])
    op.create_index("idx_memories_type", "memories", ["user_id", "memory_type"])
    op.create_index("idx_memories_active", "memories", ["user_id", "is_active"])
    op.create_index("idx_memory_candidates_user_id", "memory_candidates", ["user_id"])
    op.create_index("idx_memory_candidates_status", "memory_candidates", ["status"])
```

And in `downgrade()`:

```python
def downgrade():
    # ... drop indexes first, then tables ...
    op.drop_index("idx_memory_candidates_status")
    op.drop_index("idx_memory_candidates_user_id")
    op.drop_index("idx_memories_active")
    op.drop_index("idx_memories_type")
    op.drop_index("idx_memories_user_id")
    op.drop_index("idx_growth_mirrors_version")
    op.drop_index("idx_growth_mirrors_user_id")
    op.drop_index("idx_reflections_created_at")
    op.drop_index("idx_reflections_session_id")
    op.drop_index("idx_reflections_user_id")
    # ... then drop tables in reverse order ...
```

## 4.2 Migration Test Contract

Three commands must succeed:

```bash
# 1. Forward migration on clean database
alembic upgrade head
# Expected: "Running upgrade  -> 001_initial_schema"

# 2. Downgrade removes all tables
alembic downgrade -1
# Expected: "Running downgrade 001_initial_schema -> "

# 3. Re-upgrade after downgrade
alembic upgrade head
# Expected: "Running upgrade  -> 001_initial_schema"
```

If ANY of these three commands fail: **BLOCKED.** Do not proceed to P1.11.

## 4.3 Migration File Naming

- File must be: `db/migrations/versions/001_initial_schema.py`
- Revision ID: auto-generated by Alembic (hex string — do not rename)
- `down_revision`: `None` (first migration)
- Docstring: `"""001_initial_schema` — matches `-m` flag

---

# 5. Acceptance Criteria Before Implementation

## 5.1 Pre-Implementation Gate (P0 Check)

Before writing ANY P1 code, verify:

- [ ] **AC-0.1:** `pytest tests/ -v --tb=short` — 1224 tests pass. Record exact count.
- [ ] **AC-0.2:** `pip install sqlalchemy[asyncio] aiosqlite alembic` — all three install without error.
- [ ] **AC-0.3:** `python -c "from sqlalchemy.orm import DeclarativeBase; print('OK')"` succeeds.
- [ ] **AC-0.4:** `python -c "from sqlalchemy.ext.asyncio import create_async_engine; print('OK')"` succeeds.
- [ ] **AC-0.5:** `alembic --version` prints version number.
- [ ] **AC-0.6:** `backend/config/settings.py` is read — `DATABASE_URL` is `"sqlite+aiosqlite:///./hope_dev.db"`. Confirm format is compatible.
- [ ] **AC-0.7:** `backend/db/__init__.py` currently contains only the comment `# Database layer` — confirm it's safe to overwrite.

## 5.2 ORM Model Acceptance Criteria

After writing P1.1–P1.9, before writing migration:

- [ ] **AC-1.1:** `from db import Base, engine, async_session_factory, get_session` — all 4 imports succeed.
- [ ] **AC-1.2:** `from db.models import User, Reflection, GrowthMirror, Memory, MemoryCandidate` — all 5 imports succeed.
- [ ] **AC-1.3:** `Base.metadata.tables.keys()` returns `dict_keys(['users', 'reflections', 'growth_mirrors', 'memories', 'memory_candidates'])` — all 5 tables registered.
- [ ] **AC-1.4:** `User.__tablename__` is `"users"` — plural. Same check for all 5 models.
- [ ] **AC-1.5:** Every `ForeignKey` references an existing table. Test: `User.__table__.foreign_keys` is empty. `Reflection.__table__.foreign_keys` references `users.id`.
- [ ] **AC-1.6:** `bool(User.__table__.columns["is_anonymous"].default)` is True — default values verified for all models.
- [ ] **AC-1.7:** No import of `engine/`, `services/`, `api/`, `sqlalchemy.orm.relationship` in any model file. P1 is tables only — no relationships defined yet.
- [ ] **AC-1.8:** SQLite pragma: `PRAGMA foreign_keys = ON` is configured in `session.py` (see M-A3).
- [ ] **AC-1.9:** SQLite pool: `poolclass=NullPool` is set on engine (see M-A1).

## 5.3 Migration Acceptance Criteria

After writing P1.10–P1.12:

- [ ] **AC-2.1:** `alembic current` shows no current revision (clean state).
- [ ] **AC-2.2:** `alembic upgrade head` succeeds — output contains `"Running upgrade  -> 001_initial_schema"`.
- [ ] **AC-2.3:** `alembic downgrade -1` succeeds — output contains `"Running downgrade 001_initial_schema -> "`.
- [ ] **AC-2.4:** `alembic upgrade head` succeeds again after downgrade (idempotency).
- [ ] **AC-2.5:** After upgrade, `sqlite3 hope_dev.db ".tables"` shows all 5 tables.
- [ ] **AC-2.6:** After downgrade, `sqlite3 hope_dev.db ".tables"` shows empty output.
- [ ] **AC-2.7:** All indexes from §4 Step 7 are present in the migration `upgrade()` and `downgrade()` functions.

## 5.4 DB Test Acceptance Criteria

After writing test files:

- [ ] **AC-3.1:** `tests/test_db/conftest.py` exists with in-memory SQLite fixtures.
- [ ] **AC-3.2:** `pytest tests/test_db/test_migrations.py -v` — 3 tests pass (upgrade, downgrade, idempotent).
- [ ] **AC-3.3:** `pytest tests/test_db/test_user_model.py -v` — 4+ tests pass (create, get, deactivate, UUID format).
- [ ] **AC-3.4:** `pytest tests/test_db/test_reflection_model.py -v` — 4+ tests pass (create, query by user, query by session, FK constraint).
- [ ] **AC-3.5:** `pytest tests/test_db/test_memory_model.py -v` — 5+ tests pass (create, type enum, retrieval count, deactivate, FK constraint).
- [ ] **AC-3.6:** `pytest tests/test_db/test_memory_candidate_model.py -v` — 3+ tests pass (create, status transitions, approved memory link).
- [ ] **AC-3.7:** `pytest tests/test_db/ -v` — all 18+ tests pass.
- [ ] **AC-3.8:** DB tests complete in <5 seconds (in-memory SQLite — if slower, something is wrong).
- [ ] **AC-3.9:** `pytest tests/ -v --tb=short` — all 1224+ V1 tests still pass. DB layer adds new tests; breaks nothing.

## 5.5 Phase P1 Exit Gate (Before Proceeding to P2)

- [ ] **AC-FINAL.1:** 11 new files created (list in §1.2).
- [ ] **AC-FINAL.2:** 0 existing files modified outside `db/` directory.
- [ ] **AC-FINAL.3:** `db/__init__.py` overwritten from placeholder to public API.
- [ ] **AC-FINAL.4:** All import checks in §2 passed — no engine/services/api imports in `db/`.
- [ ] **AC-FINAL.5:** Migration upgrade → downgrade → upgrade cycle clean.
- [ ] **AC-FINAL.6:** 18+ DB tests pass.
- [ ] **AC-FINAL.7:** 1224+ V1 tests pass unchanged.
- [ ] **AC-FINAL.8:** `pip freeze` shows `sqlalchemy`, `aiosqlite`, `alembic` with pinned versions.
- [ ] **AC-FINAL.9:** SQLite pragma + NullPool configured (M-A1, M-A3).

---

# 6. Design Decisions Ratified

These decisions from the Sprint 4 Plan are reviewed and **ratified**:

| Decision | Plan Reference | Review Verdict |
|---|---|---|
| **TEXT UUIDs for all primary keys** | Plan §3.4 | **CORRECT.** UUIDs avoid integer sequence incompatibility between SQLite and PostgreSQL. No user-count leakage. |
| **`content_json` as TEXT, not structured columns** | Plan §3.4.2 | **CORRECT.** Engine outputs are frozen dataclasses serialized as JSON. Treating them as documents avoids schema churn when Reflection/GrowthMirror models evolve. |
| **`source_reflection_ids` as JSON-in-TEXT** | Plan §3.4.3 | **CORRECT.** SQLite has no JSON array type. TEXT is portable. Service layer handles serialization. |
| **One migration per sprint** | Plan §3.5 | **CORRECT.** Avoids migration spaghetti. Sprint 4 = 001, Sprint 5 = 002, etc. |
| **ORM models in `db/models/`, not `models/`** | Plan §3.3 | **CORRECT.** Separates Pydantic API models from SQLAlchemy ORM models. See §3.3 above. |
| **No `relationship()` definitions in P1** | Plan §3.4 | **CORRECT.** Relationships add complexity and aren't needed until Sprints 5–7 when cross-table queries appear. Add them when they're used, not before. |
| **`memory_candidates` table created now, used in Sprint 6** | Plan §3.4.5 | **CORRECT.** Creating all tables in migration 001 avoids mid-sprint migrations. The table sits empty until Sprint 6 — that's fine. |

---

## Summary

P1 Database Foundation is the simplest phase in Sprint 4 — no engine modifications, no V1 behavior changes, pure infrastructure. The primary risks are:

1. **SQLite async connection configuration** (M-A1: NullPool + check_same_thread=False)
2. **Foreign key enforcement** (M-A3: PRAGMA foreign_keys = ON)
3. **Alembic autogenerate missing indexes** (manual review required)
4. **Model import required before autogenerate** (verify `Base.metadata.tables.keys()` before `alembic revision`)

These are all configuration/prevention issues, not design flaws. If the acceptance criteria in §5 are met, Phase P1 is approved to proceed to P2 (Safety Models).

---

*End of P1 Database Foundation Review*

*Next: P2 Safety Models review (separate document)*
