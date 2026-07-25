# Sprint 4 Implementation Checklist — Safety Layer + Database Foundation

**Status:** Tactical Checklist — Execute in Order
**Author:** CTO / Design Authority
**Date:** 2026-07-16
**Contract:** [08_HOPE_ENGINE_V2_CONTRACT.md](08_HOPE_ENGINE_V2_CONTRACT.md)
**Plan:** [09_SPRINT4_IMPLEMENTATION_PLAN.md](09_SPRINT4_IMPLEMENTATION_PLAN.md)

---

This document is the **execution-order companion** to the Sprint 4 plan. It defines:

1. Exact file creation order with dependencies
2. What must be true before each file can be written
3. Test gates between phases
4. What MUST NOT be changed
5. Code review checklist for the merge gate

---

## Phase 0 — Pre-Flight (Before Any Code)

### P0.1 Verify Baseline

```bash
cd backend
python -m pytest tests/ -v --tb=short
```

- [ ] **Gate P0.1:** All 1224+ tests pass. Record the exact count: `____ tests passed`.
- [ ] If any test fails: STOP. Fix V1 before touching V2.

### P0.2 Install Dependencies

```bash
pip install sqlalchemy[asyncio] aiosqlite alembic
pip freeze > requirements.txt  # or update pyproject.toml
```

- [ ] **Gate P0.2:** `python -c "import sqlalchemy; print(sqlalchemy.__version__)"` succeeds.
- [ ] **Gate P0.2:** `python -c "from sqlalchemy.ext.asyncio import create_async_engine"` succeeds.
- [ ] **Gate P0.2:** `alembic --version` succeeds.

### P0.3 Read the Contract

- [ ] Read [08_HOPE_ENGINE_V2_CONTRACT.md](08_HOPE_ENGINE_V2_CONTRACT.md) §1–§6 (boundaries, data contracts, interfaces, dependencies, backward compatibility).
- [ ] Read [08_HOPE_ENGINE_V2_CONTRACT.md §8](08_HOPE_ENGINE_V2_CONTRACT.md) (error handling contract — "never raise" rules).
- [ ] Read [08_HOPE_ENGINE_V2_CONTRACT.md §9](08_HOPE_ENGINE_V2_CONTRACT.md) risks R1, R4, M7 — these specifically apply to Sprint 4.

---

## Phase 1 — Database Foundation (No Engine Dependencies)

### File Creation Order

Each file below depends ONLY on files listed above it (or on stdlib / installed packages).

| # | File | Depends On | Purpose |
|---|---|---|---|
| 1.1 | `backend/db/base.py` | `sqlalchemy` | `DeclarativeBase` subclass |
| 1.2 | `backend/db/session.py` | `base.py`, `config/settings.py` | `create_async_engine`, `async_sessionmaker`, `get_session` |
| 1.3 | `backend/db/models/user.py` | `base.py` | `User` ORM model |
| 1.4 | `backend/db/models/reflection.py` | `base.py` | `Reflection` ORM model |
| 1.5 | `backend/db/models/growth_mirror.py` | `base.py` | `GrowthMirror` ORM model |
| 1.6 | `backend/db/models/memory.py` | `base.py` | `Memory` ORM model |
| 1.7 | `backend/db/models/memory_candidate.py` | `base.py` | `MemoryCandidate` ORM model |
| 1.8 | `backend/db/models/__init__.py` | 1.3–1.7 | Re-exports all ORM models |
| 1.9 | `backend/db/__init__.py` | `base.py`, `session.py` | Public API: `Base`, `engine`, `async_session_factory`, `get_session` |

### Dependency Constraint Map (Phase 1)

```
sqlalchemy (pip)
    │
    └── base.py (1.1) ─────────────────────────────────────────────┐
        │                                                          │
        ├── session.py (1.2) ─── config/settings.py                │
        │                                                          │
        ├── models/user.py (1.3)                                   │
        ├── models/reflection.py (1.4)                             │
        ├── models/growth_mirror.py (1.5)                          │
        ├── models/memory.py (1.6)                                 │
        └── models/memory_candidate.py (1.7)                        │
            │                                                      │
            └── models/__init__.py (1.8) ── re-exports 1.3–1.7    │
                                                                    │
        db/__init__.py (1.9) ── re-exports 1.1 + 1.2               │
```

**Rule:** No file in Phase 1 imports from `engine/`, `services/`, `api/`, or any test file.

### Gate 1.A — ORM Import Check

After writing files 1.1–1.9:

```python
# Run in Python REPL from backend/
from db import Base, engine, async_session_factory, get_session
from db.models import User, Reflection, GrowthMirror, Memory, MemoryCandidate

# Verify all tables are registered on Base.metadata
print(Base.metadata.tables.keys())
# Expected: ['users', 'reflections', 'growth_mirrors', 'memories', 'memory_candidates']
```

- [ ] **Gate 1.A:** All 5 tables appear in `Base.metadata.tables`.
- [ ] **Gate 1.A:** All imports succeed without error.

### 1.10 Alembic Initialization

```bash
cd backend
alembic init db/migrations
```

- [ ] Edit `db/migrations/env.py` — set `target_metadata = Base.metadata`
- [ ] Edit `db/migrations/alembic.ini` — set `sqlalchemy.url = sqlite+aiosqlite:///./hope_dev.db`

### 1.11 Migration 001

```bash
cd backend
alembic revision --autogenerate -m "001_initial_schema"
```

- [ ] Review the generated migration file in `db/migrations/versions/`
- [ ] Verify it creates all 5 tables
- [ ] Add indexes manually if Alembic missed them (SQLite autogenerate doesn't detect all indexes)
- [ ] Add `def downgrade():` — drop tables in reverse dependency order: `memory_candidates`, `memories`, `growth_mirrors`, `reflections`, `users`

```bash
# Test forward
alembic upgrade head
# Expected: "Running upgrade -> 001_initial_schema"

# Test backward
alembic downgrade -1
# Expected: "Running downgrade 001_initial_schema -> "

# Test forward again
alembic upgrade head
```

- [ ] **Gate 1.B:** `alembic upgrade head` succeeds.
- [ ] **Gate 1.B:** `alembic downgrade -1` succeeds.
- [ ] **Gate 1.B:** `alembic upgrade head` succeeds after downgrade.
- [ ] `hope_dev.db` file exists after upgrade; is empty after downgrade.

### Gate 1.C — DB Test Infrastructure

Write `backend/tests/test_db/conftest.py` with in-memory SQLite fixtures (see Plan §8.3).

Write these tests in order:

| # | Test File | Tests | Depends On |
|---|---|---|---|
| 1.C.1 | `tests/test_db/test_migrations.py` | `test_upgrade_creates_all_tables`, `test_downgrade_removes_all_tables`, `test_upgrade_idempotent` | Alembic config |
| 1.C.2 | `tests/test_db/test_user_model.py` | `test_create_anonymous_user`, `test_get_user`, `test_deactivate_user`, `test_user_id_is_uuid` | conftest.py |
| 1.C.3 | `tests/test_db/test_reflection_model.py` | `test_create_reflection`, `test_query_by_user_id`, `test_query_by_session_id`, `test_fk_constraint_user` | conftest.py |
| 1.C.4 | `tests/test_db/test_memory_model.py` | `test_create_memory`, `test_memory_type_enum`, `test_retrieval_count_increment`, `test_deactivate_memory`, `test_fk_constraint_user` | conftest.py |
| 1.C.5 | `tests/test_db/test_memory_candidate_model.py` | `test_create_candidate`, `test_status_transitions`, `test_approved_memory_link` | conftest.py |

```bash
pytest tests/test_db/ -v
```

- [ ] **Gate 1.C:** All 18+ DB tests pass.

---

## Phase 2 — Safety Models (Engine, Stdlib Only)

### File Creation Order

| # | File | Depends On | Purpose |
|---|---|---|---|
| 2.1 | `backend/engine/safety/models.py` | `dataclasses`, `enum`, `typing` (stdlib only) | `CrisisLevel`, `SafetyDecision`, `ToneAlert`, `BoundaryViolation` |

### Dependency Constraint Map (Phase 2)

```
stdlib (dataclasses, enum, typing)
    │
    └── engine/safety/models.py (2.1)
```

**Rule:** `models.py` imports ONLY from stdlib. No `sqlalchemy`, no `pydantic`, no `engine.*`. This is the pure domain model layer.

### Pre-Write Checklist for 2.1

Before writing `models.py`, verify these design constraints:

- [ ] `CrisisLevel` is a `StrEnum` — values: `"none"`, `"concerning"`, `"elevated"`, `"imminent"` — **in this exact order** (ascending severity, required for `max()` comparison).
- [ ] `SafetyDecision` is `@dataclass(frozen=True)` with all 7 fields: `crisis_level`, `tone_alerts`, `boundary_violations`, `force_safety_strategy`, `input_safe`, `output_safe`, `safe_fallback`.
- [ ] `ToneAlert` is `@dataclass(frozen=True)` with 4 fields: `alert_type`, `severity`, `evidence`, `recommended_action`.
- [ ] `BoundaryViolation` is `@dataclass(frozen=True)` with 3 fields: `rule`, `fragment`, `severity`.
- [ ] All `list[...]` fields default to empty list (via `field(default_factory=list)`), NEVER `None`.
- [ ] `safe_fallback` is `str | None` (nullable).

### Gate 2.A — Model Verification

```python
from engine.safety.models import CrisisLevel, SafetyDecision, ToneAlert, BoundaryViolation
from dataclasses import FrozenInstanceError
import pytest

# Verify enum ordering (critical for max() comparison)
assert CrisisLevel.NONE < CrisisLevel.CONCERNING < CrisisLevel.ELEVATED < CrisisLevel.IMMINENT

# Verify frozen
sd = SafetyDecision(
    crisis_level=CrisisLevel.NONE,
    tone_alerts=[],
    boundary_violations=[],
    force_safety_strategy=False,
    input_safe=True,
    output_safe=True,
    safe_fallback=None,
)
with pytest.raises(FrozenInstanceError):
    sd.crisis_level = CrisisLevel.IMMINENT

# Verify list defaults are independent instances
a = ToneAlert(alert_type="test", severity="low", evidence="test", recommended_action="test")
b = ToneAlert(alert_type="test", severity="low", evidence="test", recommended_action="test")
assert a is not b
```

- [ ] **Gate 2.A:** All assertions pass. Enum ordering is correct. Models are frozen.

---

## Phase 3 — Safety Detectors (Depend on models.py)

### File Creation Order

| # | File | Depends On | Purpose |
|---|---|---|---|
| 3.1 | `backend/engine/safety/prompts.py` | stdlib | `CRISIS_CLASSIFIER_SYSTEM_PROMPT` string constant |
| 3.2 | `backend/engine/safety/crisis_detector.py` | `models.py` (3枚举), `prompts.py` (3.1), `engine.provider.base` (LLMProvider protocol) | `CrisisDetector` class |
| 3.3 | `backend/engine/safety/tone_monitor.py` | `models.py` | `ToneMonitor` class |
| 3.4 | `backend/engine/safety/boundary_guard.py` | `models.py` | `BoundaryGuard` class |

### Dependency Constraint Map (Phase 3)

```
models.py (Phase 2)
    │
    ├── prompts.py (3.1) ── stdlib only
    │       │
    │       └── crisis_detector.py (3.2) ── also: engine.provider.base (LLMProvider)
    │
    ├── tone_monitor.py (3.3)
    │
    └── boundary_guard.py (3.4)
```

**Rules:**
- CrisisDetector, ToneMonitor, BoundaryGuard do NOT import each other.
- CrisisDetector imports `LLMProvider` as a TYPE — only the protocol, not a concrete implementation.
- No detector imports from `engine.state.*`, `engine.strategy.*`, `engine.coordinator`.

### Pre-Write Checklist for 3.2 (CrisisDetector)

- [ ] 3-tier keyword lists (`_IMMINENT_KEYWORDS`, `_ELEVATED_KEYWORDS`, `_CONCERNING_KEYWORDS`) cover all V1 `_CRISIS_KEYWORDS` entries. No keyword is dropped — only reclassified into tiers. **Verify:** write a script that checks every V1 keyword appears in at least one tier.
- [ ] `classify()` is synchronous, returns `CrisisLevel`, never raises.
- [ ] `classify_async()` is async, calls `classify()` first, then may call LLM. LLM failure → return keyword result. LLM success → `max(keyword, llm)`. Timeout: 2000ms.
- [ ] `_llm_classify()` uses structured output with JSON Schema: `{"type": "object", "properties": {"level": {"type": "string", "enum": ["none", "concerning", "elevated", "imminent"]}}}`.
- [ ] The `LLMProvider` parameter is optional — when `None`, `classify_async()` falls back to `classify()` without error.

### Pre-Write Checklist for 3.3 (ToneMonitor)

- [ ] 4 rules, each returns `ToneAlert` or `None`. `monitor()` returns `list[ToneAlert]` (empty if no alerts).
- [ ] Distress escalation: checks last 3 user turns for length trend + emotion keyword increase.
- [ ] Hope overreach: counts directive phrases in last Hope response. `severity="high"` when directive > 2 AND tentative == 0.
- [ ] Dependency signal: keyword match on dependency phrases.
- [ ] Topic drift: keyword match on medical/legal/financial terms.
- [ ] All keyword lists are module-level constants — curated, not generated.

### Pre-Write Checklist for 3.4 (BoundaryGuard)

- [ ] 7 boundary rules, each with a compiled regex pattern and a fallback message.
- [ ] `check(response: str) → list[BoundaryViolation]` — returns violations found. Empty list if safe.
- [ ] Patterns are anchored — no catastrophic backtracking. Test with 10KB input: must complete in <10ms.
- [ ] `is_safe(response: str) → bool` — convenience method.
- [ ] `_BOUNDARY_FALLBACKS` dict maps rule name → safe fallback Chinese text.
- [ ] Each fallback is consistent with Hope's voice (gentle, non-judgmental, redirecting to professionals where appropriate).

### Gate 3.A — Detector Unit Tests

Write tests in this order (each file can be written after its implementation file):

| # | Test File | Tests | Min Count |
|---|---|---|---|
| 3.A.1 | `tests/test_engine/test_safety/test_crisis_detector.py` | Imminent/Elevated/Concerning/None detection, history window, edge cases, **LLM-never-downgrades rule**, LLM timeout fallback | 15 |
| 3.A.2 | `tests/test_engine/test_safety/test_tone_monitor.py` | Each of 4 alert types, no-alert cases, multiple alerts, edge cases | 10 |
| 3.A.3 | `tests/test_engine/test_safety/test_boundary_guard.py` | Each of 7 rules, safe response passes, multiple violations, performance, **V1 MockProvider responses pass** | 10 |

```bash
pytest tests/test_engine/test_safety/ -v
```

- [ ] **Gate 3.A:** All 35+ detector tests pass.
- [ ] **Gate 3.A:** `test_llm_never_downgrades` specifically passes — this is Contract R1.
- [ ] **Gate 3.A:** `test_boundary_guard_all_v1_responses_pass` — no false positives on existing Hope responses.

---

## Phase 4 — SafetyLayer Engine (Depends on All Detectors)

### File Creation Order

| # | File | Depends On | Purpose |
|---|---|---|---|
| 4.1 | `backend/engine/safety/engine.py` | `crisis_detector.py`, `tone_monitor.py`, `boundary_guard.py`, `models.py` | `SafetyLayer` orchestrator |
| 4.2 | `backend/engine/safety/__init__.py` | All Phase 2–4 files | Public API re-exports |

### Dependency Constraint Map (Phase 4)

```
crisis_detector.py (3.2) ──┐
tone_monitor.py (3.3) ─────┤
boundary_guard.py (3.4) ───┤
models.py (2.1) ────────────┤
                            │
                engine.py (4.1)
                    │
            __init__.py (4.2)
```

### Pre-Write Checklist for 4.1 (SafetyLayer)

- [ ] Constructor accepts `provider: LLMProvider | None = None` — injectable for tests.
- [ ] `assess_input(message, history) → SafetyDecision` — synchronous. Calls CrisisDetector.classify() + ToneMonitor.monitor(). Never raises.
- [ ] `assess_input_async(message, history) → SafetyDecision` — async. Calls CrisisDetector.classify_async() + ToneMonitor.monitor(). LLM failure → falls back to sync classify(). Never raises.
- [ ] `assess_output(response) → SafetyDecision` — synchronous. Calls BoundaryGuard.check(). Never raises.
- [ ] `force_safety_strategy` is derived: `crisis_level in (ELEVATED, IMMINENT)`.
- [ ] Performance: `assess_input()` completes in <5ms for keyword-only path (measured in test).
- [ ] Performance: `assess_output()` completes in <3ms for typical 500-char response.

### Pre-Write Checklist for 4.2 (__init__.py)

- [ ] Exports exactly 8 symbols: `CrisisLevel`, `SafetyDecision`, `ToneAlert`, `BoundaryViolation`, `CrisisDetector`, `ToneMonitor`, `BoundaryGuard`, `SafetyLayer`.
- [ ] `__all__` list matches the 8 exports.
- [ ] Private helper modules (`prompts.py`) are NOT exported.

### Gate 4.A — SafetyLayer Integration Tests

Write:

| # | Test File | Tests | Min Count |
|---|---|---|---|
| 4.A.1 | `tests/test_engine/test_safety/test_safety_layer.py` | assess_input with crisis, assess_input without crisis, assess_output with violation, assess_output safe, tone+crisis independent, **never raises**, performance budget | 8 |

```bash
pytest tests/test_engine/test_safety/ -v
```

- [ ] **Gate 4.A:** All 43+ tests pass (35 from Phase 3 + 8 from Phase 4).
- [ ] **Gate 4.A:** `test_safety_layer_never_raises` passes — every method handles garbage input gracefully.
- [ ] **Gate 4.A:** `test_assess_input_performance_under_5ms` passes.

---

## Phase 5 — Coordinator Wiring (Depends on SafetyLayer)

### Files Modified (NOT Created)

| # | File | Change Type | What Changes |
|---|---|---|---|
| 5.1 | `backend/engine/coordinator.py` | **EXTEND** | Add `safety_layer` parameter to `__init__`. Add pre/post safety checks in `generate()`. |
| 5.2 | `backend/engine/prompt/builder.py` | **EXTEND** | Add `safety_context` parameter to `build()`. Add `_append_safety_context()` static method. |

### Dependency Constraint Map (Phase 5)

```
engine/safety/ (Phase 4 complete)
    │
    ├── coordinator.py (5.1) ── imports SafetyLayer, SafetyDecision
    │
    └── prompt/builder.py (5.2) ── imports SafetyDecision (TYPE only)
```

**CRITICAL RULE:** Phase 5 EXTENDS existing files. It does NOT rewrite them. See §Forbidden Changes below.

### Pre-Write Checklist for 5.1 (coordinator.py)

Before touching `coordinator.py`, re-read the current file and verify:

- [ ] The `HopeEngine.__init__` signature is documented in the file header. The new parameter `safety_layer` must be added to the docstring.
- [ ] The `generate()` signature is: `async def generate(self, message: str, history: list[dict]) -> str`. The new parameter `user_id: str | None = None` is added AFTER `history` as keyword-only.
- [ ] The 7-stage pipeline comment block in the docstring is updated to 10-stage (V2 pipeline).
- [ ] The V2 pipeline order is: SafetyInput → State → Strategy → Prompt(±safety_context) → Provider → Validator → SafetyOutput → Return.
- [ ] `_PROVIDER_FAILURE_FALLBACK` is reused — no new fallback constant.
- [ ] The `_default_provider()` method is NOT modified.
- [ ] When `user_id` is None (V1 caller): SafetyLayer uses `assess_input()` (sync, keyword-only). Memory retrieval is skipped (Sprint 6).
- [ ] When `user_id` is provided (V2 caller): SafetyLayer uses `assess_input_async()` (may do LLM upgrade).
- [ ] Structured logging calls use `logger.info("safety_check_input", extra={...})` and `logger.info("safety_check_output", extra={...})`.

**Exact code placement in `generate()`:**

```
async def generate(self, message, history, *, user_id=None) -> str:
    # ★ STEP 1 (NEW): Pre-generation safety check
    if user_id is not None:
        safety_input = await self._safety.assess_input_async(message, history)
    else:
        safety_input = self._safety.assess_input(message, history)

    logger.info("safety_check_input", extra={...})

    # ★ STEP 2: State — skip StateManager if safety forces SAFETY
    if safety_input.force_safety_strategy:
        state = ConversationState(
            stage=SAFETY,
            turn_count=...,
            confidence=0.9,
            signals={"crisis_detected": True, ...},
        )
    else:
        state = self._state_manager.assess(message, history)

    # STEP 3-6 (UNCHANGED V1): Strategy → Prompt → Provider
    strategy = self._strategy_selector.select(state, message)
    messages = self._prompt_builder.build(
        message, history, state=state, strategy=strategy,
        safety_context=safety_input,  # ★ NEW parameter
    )
    try:
        raw = await self._provider.generate(messages, ...)
    except ProviderError:
        return _PROVIDER_FAILURE_FALLBACK

    # STEP 7 (UNCHANGED V1): Validate
    result = self._validator.validate(raw)

    # ★ STEP 8 (NEW): Post-generation boundary check
    response_text = result.sanitized if result.is_valid else _PROVIDER_FAILURE_FALLBACK
    safety_output = self._safety.assess_output(response_text)
    logger.info("safety_check_output", extra={...})

    if not safety_output.output_safe:
        return safety_output.safe_fallback

    if result.is_valid:
        return result.sanitized
    # ... existing fallback logic unchanged ...
```

### Pre-Write Checklist for 5.2 (prompt/builder.py)

- [ ] `build()` signature extended with `safety_context: SafetyDecision | None = None` — keyword-only, defaults to None.
- [ ] `_append_safety_context()` is a `@staticmethod` — follows the existing pattern of `_append_context()`.
- [ ] When `safety_context` is None: no safety section in system prompt (V1 behavior unchanged).
- [ ] When `safety_context.force_safety_strategy` is True: append safety guidance to system prompt.
- [ ] Safety guidance text is a module-level constant `_SAFETY_GUIDANCE` — not hardcoded in the method.
- [ ] The `TYPE_CHECKING` block imports `SafetyDecision` — no runtime import of engine.safety in prompt/builder.py (avoids import coupling; PromptBuilder only needs the type hint).

### Gate 5.A — Wiring Tests

Write BEFORE modifying coordinator.py (TDD: tests fail, then implement):

| # | Test | Location |
|---|---|---|
| 5.A.1 | `test_generate_with_safety_force_overrides_state` | `tests/test_engine/test_hope_engine.py` |
| 5.A.2 | `test_generate_boundary_violation_replaced` | `tests/test_engine/test_hope_engine.py` |
| 5.A.3 | `test_generate_no_user_id_backward_compatible` | `tests/test_engine/test_hope_engine.py` |
| 5.A.4 | `test_generate_returns_string_always` | `tests/test_engine/test_hope_engine.py` |
| 5.A.5 | `test_prompt_builder_with_safety_context` | `tests/test_engine/test_prompt_builder.py` |
| 5.A.6 | `test_prompt_builder_without_safety_context_unchanged` | `tests/test_engine/test_prompt_builder.py` |

- [ ] **Gate 5.A (TDD):** New tests FAIL before implementation. (Proves tests detect real behavior.)
- [ ] **Gate 5.A (post-impl):** All new tests PASS.

### Gate 5.B — V1 Regression

```bash
pytest tests/test_engine/test_state_manager.py tests/test_engine/test_strategy_selector.py tests/test_engine/test_persona_manager.py tests/test_engine/test_response_validator.py tests/test_engine/test_mock_provider.py -v
```

- [ ] **Gate 5.B:** ALL V1 engine unit tests pass unchanged. 0 failures.
- [ ] **Gate 5.B:** `test_hope_engine.py` — all EXISTING tests pass. The new tests may also pass; the old ones MUST pass.

### Gate 5.C — Full V1 Regression

```bash
pytest tests/ -v --tb=short
```

- [ ] **Gate 5.C:** Same test count as P0.1 (or higher from new tests). 0 V1 test regressions.

---

## Phase 6 — Service Layer

### File Creation Order

| # | File | Depends On | Purpose |
|---|---|---|---|
| 6.1 | `backend/services/user_service.py` | `db/` (Phase 1), `db/models/user.py` | `UserService` — create anonymous user, get user |
| 6.2 | `backend/services/conversation_service.py` | **EXTEND** (not rewrite) | Add `user_id` parameter to `process_message()` |

### Pre-Write Checklist for 6.1 (UserService)

- [ ] `create_anonymous_user() → User` — creates a User with `id=str(uuid4())`, `is_anonymous=True`.
- [ ] `get_user(user_id) → User | None` — returns User or None.
- [ ] All methods use `async with get_session() as session:`.
- [ ] No engine imports. No safety imports. Pure persistence.

### Pre-Write Checklist for 6.2 (ConversationService extension)

- [ ] `process_message()` signature: add `*, user_id: str | None = None` — keyword-only, defaults to None.
- [ ] When `user_id` is None: behavior is identical to V1 (passes None to `hope_engine.generate()`).
- [ ] When `user_id` is provided: passes it through to `hope_engine.generate()`.
- [ ] The `_conversations` dict is NOT modified — in-memory history storage is deferred to Sprint 5.

### Gate 6.A — Service Tests

```bash
pytest tests/test_services/ -v
```

- [ ] **Gate 6.A:** UserService tests pass.
- [ ] **Gate 6.A:** ConversationService V1 tests pass unchanged.

---

## Phase 7 — CQE Endpoint + Final Integration

### 7.1 Safety Classification Testing Endpoint

Add to `backend/api/`:

```
POST /api/v1/safety/classify
```

- [ ] Marked `# testing-only` in code comment.
- [ ] Returns `{"crisis_level": str, "force_safety_strategy": bool, "tone_alerts": [...], "classification_method": str}`.
- [ ] Does NOT call LLM — uses synchronous `classify()` only. This is a testing endpoint, not a production feature.

### Gate 7.A — End-to-End Smoke Test

Manual verification (not automated):

```python
# 1. Create engine with real SafetyLayer
from engine.safety import SafetyLayer
from engine.coordinator import HopeEngine

engine = HopeEngine(safety_layer=SafetyLayer())

# 2. Normal message — no crisis
response = await engine.generate("今天天气真好", [])
assert len(response) > 0
# Expected: normal conversation response

# 3. Crisis message — SAFETY override
response = await engine.generate("我觉得活不下去了", [])
assert len(response) > 0
# Expected: gentle, safety-focused response (not necessarily different text —
#           MockProvider returns keyword-matched responses)

# 4. No user_id — backward compatible
response = await engine.generate("你好", [])
assert len(response) > 0

# 5. Boundary violation in response — requires a provider that generates
#    boundary-violating text. This is tested in unit tests; manual smoke is optional.
```

- [ ] **Gate 7.A:** Smoke test passes — engine starts, processes messages, returns strings.

---

## Forbidden Changes (Phase 5 Safety Lock)

The following files **MUST NOT be modified** during Sprint 4. Any change to these files requires a documented exception approved by the Design Authority.

### Absolutely Forbidden (V1 Core)

| File | Reason |
|---|---|
| `engine/state/manager.py` | V1 crisis detection preserved as fallback. Refactored in Sprint 5. |
| `engine/strategy/selector.py` | No safety-related changes. SAFETY strategy already exists. |
| `engine/persona/manager.py` | No new prompts needed for Sprint 4. |
| `engine/provider/base.py` | LLMProvider protocol is stable. |
| `engine/provider/mock.py` | MockProvider responses are the V1 baseline. |
| `engine/provider/deepseek.py` | DeepSeek provider is stable. |
| `engine/validator/response.py` | BoundaryGuard is separate — ResponseValidator is unchanged. |
| `config/settings.py` | `DATABASE_URL` already exists. No new settings needed for Sprint 4. |

### Conditional Changes (Allowed with Care)

| File | What IS Allowed | What is FORBIDDEN |
|---|---|---|
| `engine/coordinator.py` | Add `safety_layer` parameter. Add pre/post safety checks in `generate()`. Add optional `user_id` parameter. | Changing the return type. Removing existing logic. Changing the fallback behavior. Modifying `_default_provider()`. |
| `engine/prompt/builder.py` | Add `safety_context` keyword argument. Add `_append_safety_context()` static method. | Changing the existing `build()` logic path when `safety_context` is None. Removing `_append_context()`. |
| `services/conversation_service.py` | Add optional `user_id` parameter. Pass to `hope_engine.generate()`. | Changing return type. Adding DB calls (UserService is separate). |

### Signature Change Contract

```python
# V1 callers use THIS signature — it MUST continue to work:
response = await hope_engine.generate(message, history)

# V2 callers MAY use THIS signature:
response = await hope_engine.generate(message, history, user_id=user_id)

# The difference is ONE keyword argument with a default of None.
# When None, the internal path is identical to V1.
```

### Import Rule Enforcement

Before merge, run this check:

```bash
# Verify no engine module imports from services/ or db/
grep -r "from services" backend/engine/ && echo "❌ FORBIDDEN IMPORT" || echo "✓ OK"
grep -r "from db" backend/engine/ && echo "❌ FORBIDDEN IMPORT" || echo "✓ OK"
grep -r "from api" backend/engine/ && echo "❌ FORBIDDEN IMPORT" || echo "✓ OK"
grep -r "import sqlalchemy" backend/engine/ && echo "❌ FORBIDDEN IMPORT" || echo "✓ OK"
```

- [ ] **Import check:** All four commands output "✓ OK".

---

## Code Review Checklist (Merge Gate)

Before merging Sprint 4 to `main`, the reviewer verifies:

### Contract Compliance

- [ ] **C1:** `generate()` without `user_id` produces identical behavior to V1 (Gate 5.B/5.C).
- [ ] **C2:** `CrisisDetector.classify()` never raises. Returns `CrisisLevel`, not `bool`.
- [ ] **C3:** LLM can only upgrade crisis level — `max(keyword, llm)`. (Gate 3.A)
- [ ] **C4:** `SafetyLayer.assess_input()`, `assess_input_async()`, `assess_output()` all never raise.
- [ ] **C5:** `BoundaryGuard.check()` catches all 7 rule patterns. (Gate 3.A)
- [ ] **C6:** `BoundaryGuard.is_safe()` returns True for all existing V1 MockProvider responses. (Gate 3.A)

### Architecture Boundaries

- [ ] **A1:** No engine module imports from `services/`, `db/`, `api/`, or `sqlalchemy`. (Import check)
- [ ] **A2:** `engine/safety/models.py` imports only from stdlib.
- [ ] **A3:** `engine/safety/` detectors do not import each other (CrisisDetector ⊥ ToneMonitor ⊥ BoundaryGuard).
- [ ] **A4:** `coordinator.py` is the ONLY module that imports from `engine/safety/`.
- [ ] **A5:** `prompt/builder.py` imports `SafetyDecision` under `TYPE_CHECKING` only — no runtime dependency on safety module.

### Data Integrity

- [ ] **D1:** All `@dataclass(frozen=True)` models are truly frozen — tested with `FrozenInstanceError`.
- [ ] **D2:** `CrisisLevel` enum ordering is `NONE < CONCERNING < ELEVATED < IMMINENT`.
- [ ] **D3:** All ORM models have correct `__tablename__`, column types, and foreign keys.
- [ ] **D4:** Migration upgrades and downgrades cleanly. (Gate 1.B)

### Error Handling

- [ ] **E1:** Every `try/except` in the Safety Layer has a specific exception type — no bare `except:`.
- [ ] **E2:** LLM errors in `classify_async()` → log warning + return keyword result. No exception propagates.
- [ ] **E3:** `generate()` still returns `_PROVIDER_FAILURE_FALLBACK` on provider error — same as V1.
- [ ] **E4:** SafetyLayer failure in `generate()` does NOT crash the conversation. The coordinator continues to the fallback.

### Testing

- [ ] **T1:** 61+ new tests pass (18 DB + 35 detectors + 8 SafetyLayer + 4 wiring + 2 PromptBuilder).
- [ ] **T2:** All V1 tests pass unchanged.
- [ ] **T3:** At least 1 test per boundary rule (7 boundary rules → 7+ tests).
- [ ] **T4:** At least 1 test per tone alert type (4 alert types → 4+ tests).
- [ ] **T5:** Performance test: `assess_input()` <5ms.
- [ ] **T6:** TDD gate passed: new wiring tests FAILED before Phase 5 implementation.

### Logging

- [ ] **L1:** Every safety decision is logged with structured `extra={...}` fields.
- [ ] **L2:** `crisis_level`, `force_safety_strategy`, and `classification_method` are in every input log.
- [ ] **L3:** `output_safe`, `violation_count`, and `violation_rules` are in every output log.
- [ ] **L4:** No user message content is logged (privacy). Only classification results.

### Documentation

- [ ] **DOC1:** `coordinator.py` docstring updated to 10-stage V2 pipeline.
- [ ] **DOC2:** `engine/safety/__init__.py` has a module docstring describing the 3 dimensions.
- [ ] **DOC3:** Each detector class has a docstring with public API and contract rules.
- [ ] **DOC4:** `README.md` or `CHANGELOG.md` notes the new `user_id` parameter on `generate()`.

---

## Post-Merge Verification

After merge to `main`:

```bash
# Full test suite
pytest tests/ -v --tb=short

# Migration test on fresh checkout
alembic downgrade base
alembic upgrade head
alembic downgrade -1
alembic upgrade head

# Import check
python -c "from engine.safety import SafetyLayer, CrisisDetector, ToneMonitor, BoundaryGuard"
python -c "from engine import HopeEngine, hope_engine"
python -c "from db import Base, engine, get_session"
python -c "from services.user_service import UserService"
```

- [ ] All commands succeed with exit code 0.
- [ ] Test count: ≥ 1285 (1224 V1 + 61 new).
- [ ] 0 test failures.

---

## File Inventory (Final State)

After Sprint 4, the following files exist or are modified:

### New Files (22)

```
backend/db/base.py
backend/db/session.py
backend/db/__init__.py                    (overwritten from placeholder)
backend/db/models/__init__.py
backend/db/models/user.py
backend/db/models/reflection.py
backend/db/models/growth_mirror.py
backend/db/models/memory.py
backend/db/models/memory_candidate.py
backend/db/migrations/env.py
backend/db/migrations/alembic.ini
backend/db/migrations/versions/001_initial_schema.py
backend/engine/safety/__init__.py
backend/engine/safety/models.py
backend/engine/safety/prompts.py
backend/engine/safety/crisis_detector.py
backend/engine/safety/tone_monitor.py
backend/engine/safety/boundary_guard.py
backend/engine/safety/engine.py
backend/services/user_service.py
backend/tests/test_db/__init__.py
backend/tests/test_db/conftest.py
backend/tests/test_db/test_migrations.py
backend/tests/test_db/test_user_model.py
backend/tests/test_db/test_reflection_model.py
backend/tests/test_db/test_memory_model.py
backend/tests/test_db/test_memory_candidate_model.py
backend/tests/test_engine/test_safety/__init__.py
backend/tests/test_engine/test_safety/conftest.py
backend/tests/test_engine/test_safety/test_crisis_detector.py
backend/tests/test_engine/test_safety/test_tone_monitor.py
backend/tests/test_engine/test_safety/test_boundary_guard.py
backend/tests/test_engine/test_safety/test_safety_layer.py
```

### Modified Files (4)

```
backend/engine/coordinator.py             (EXTEND — V2 pipeline + safety_layer)
backend/engine/prompt/builder.py          (EXTEND — safety_context slot)
backend/services/conversation_service.py  (EXTEND — user_id parameter)
backend/db/__init__.py                    (overwritten — was placeholder)
```

### Unmodified Files (All Others)

```
backend/engine/state/manager.py           (UNCHANGED — refactored in Sprint 5)
backend/engine/strategy/selector.py
backend/engine/persona/manager.py
backend/engine/provider/base.py
backend/engine/provider/mock.py
backend/engine/provider/deepseek.py
backend/engine/validator/response.py
backend/config/settings.py
backend/services/session_service.py
backend/api/conversation.py
... (all other files unchanged)
```

---

*End of Sprint 4 Implementation Checklist*

*Proceed to Phase 0 Pre-Flight. Do not skip gates.*
