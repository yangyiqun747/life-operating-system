# Sprint 4 Phase P5 — Implementation Task Specification

**To:** Trae (Coding Agent)
**From:** Architecture Owner (CTO)
**Date:** 2026-07-18
**Authority:** [SPRINT4_P5_ARCHITECTURE_REVIEW.md](SPRINT4_P5_ARCHITECTURE_REVIEW.md)
**Status:** Ready for Implementation

---

## 1. Files You Are Allowed to Modify

| # | File | Action | Max Scope |
|---|------|--------|-----------|
| 1 | `backend/engine/coordinator.py` | **EXTEND** | `__init__()` + `generate()` only. Do NOT touch `_default_provider()` or `_PROVIDER_FAILURE_FALLBACK`. |
| 2 | `backend/engine/prompt/builder.py` | **EXTEND** | `build()` signature + 1 new `@staticmethod`. Do NOT touch `_append_context()` or `_truncate_history()`. |
| 3 | `backend/tests/test_engine/test_hope_engine.py` | **EXTEND** | Add 4 new test functions at end of file. Do NOT modify any existing test. |
| 4 | `backend/tests/test_engine/test_prompt_builder.py` | **EXTEND** | Add 2 new test functions at end of file. Do NOT modify any existing test. |

## 2. Files You Are Allowed to Create

**None.** P5 extends existing files only.

## 3. Files You MUST NOT Touch

```
engine/state/manager.py
engine/strategy/selector.py
engine/persona/manager.py
engine/provider/base.py
engine/provider/mock.py
engine/provider/deepseek.py
engine/validator/response.py
engine/safety/models.py
engine/safety/crisis_detector.py
engine/safety/tone_monitor.py
engine/safety/boundary_guard.py
engine/safety/engine.py
engine/safety/prompts.py
engine/safety/__init__.py
config/settings.py
services/*
db/*
api/*
```

## 3. API Changes Required

### 3.1 `HopeEngine.__init__()` — Add `safety_layer` parameter

```
CURRENT:
    def __init__(self, provider=None, *, persona_manager=None, prompt_builder=None,
                 validator=None, state_manager=None, strategy_selector=None)

REQUIRED:
    def __init__(self, provider=None, *, persona_manager=None, prompt_builder=None,
                 validator=None, state_manager=None, strategy_selector=None,
                 safety_layer: SafetyLayer | None = None)
```

Body addition (after existing `self._strategy_selector = ...`):
```python
self._safety = safety_layer or SafetyLayer()
```

### 3.2 `HopeEngine.generate()` — Add `user_id` parameter + safety wiring

```
CURRENT:
    async def generate(self, message: str, history: List[dict]) -> str

REQUIRED:
    async def generate(self, message: str, history: List[dict], *, user_id: str | None = None) -> str
```

Body: insert safety pre-check BEFORE `state = self._state_manager.assess(...)`. Insert safety post-check AFTER validator, BEFORE return. Full structure below.

### 3.3 `PromptBuilder.build()` — Add `safety_context` parameter

```
CURRENT:
    def build(self, message, history, *, max_history_turns=None, state=None, strategy=None)

REQUIRED:
    def build(self, message, history, *, max_history_turns=None, state=None, strategy=None,
              safety_context: "SafetyDecision" | None = None)
```

Body: after the V1 conversation-context block, add safety-context block. Full structure below.

---

## 4. Implementation Order

### Step 1: `backend/engine/prompt/builder.py`

**4.1.1** Add `TYPE_CHECKING` import for `SafetyDecision`:
```python
if TYPE_CHECKING:
    from engine.state.manager import ConversationState
    from engine.strategy.selector import Strategy
    from engine.safety.models import SafetyDecision   # ← NEW
```

**4.1.2** Add module-level constant (place after imports, before `class PromptBuilder`):
```python
_SAFETY_GUIDANCE: str = (
    "\n\nSafety Context:\n\n"
    "This conversation requires extra care. Hope should:\n"
    "- Prioritize emotional safety over exploration.\n"
    "- Avoid deep reflection or growth-oriented questions.\n"
    "- Be present, gentle, and non-directive.\n"
    "- If the user expresses distress, acknowledge it without minimizing.\n"
)
```

**4.1.3** Extend `build()` signature — add `safety_context` keyword-only param after `strategy`. See §3.3 above.

**4.1.4** In `build()` body, after the V1 conversation-context block and BEFORE `messages: List[dict] = [...]`:
```python
        # P5: safety context (only when safety is forced)
        if safety_context is not None and safety_context.force_safety_strategy:
            system_prompt = self._append_safety_context(system_prompt)
```

**4.1.5** Add `_append_safety_context()` static method (place after `_append_context()`):
```python
    @staticmethod
    def _append_safety_context(system_prompt: str) -> str:
        """Append safety guidance when crisis forces safety-first mode."""
        return system_prompt + _SAFETY_GUIDANCE
```

**4.1.6** Update `build()` docstring to document `safety_context` parameter.

### Step 2: `backend/engine/coordinator.py`

**4.2.1** Add import (after existing imports):
```python
from engine.safety.engine import SafetyLayer
```

**4.2.2** Update module docstring: "7-stage" → "10-stage V2 pipeline with SafetyLayer integration". Update the ASCII diagram to show the 10-stage pipeline with ★ markers on steps 1 and 8.

**4.2.3** Extend `__init__()` signature and body. See §3.1 above.

**4.2.4** Rewrite `generate()` body. The complete structure:

```python
    async def generate(self, message, history, *, user_id=None) -> str:
        # ── STEP 1 (NEW): Pre-generation safety check ──
        if user_id is not None:
            safety_input = await self._safety.assess_input_async(message, history)
        else:
            safety_input = self._safety.assess_input(message, history)

        logger.info("safety_check_input", extra={
            "crisis_level": safety_input.crisis_level.value,
            "force_safety_strategy": safety_input.force_safety_strategy,
            "tone_alert_count": len(safety_input.tone_alerts),
            "tone_alert_types": [a.alert_type for a in safety_input.tone_alerts],
        })

        # ── STEP 2: State (skip StateManager if safety forced) ──
        if safety_input.force_safety_strategy:
            turn_count = len([m for m in history if m.get("role") == "user"]) + 1
            state = ConversationState(
                stage=SAFETY,
                turn_count=turn_count,
                confidence=0.9,
                signals={"crisis_detected": True, "themes": [], "user_openness": None},
            )
        else:
            state = self._state_manager.assess(message, history)

        # ── STEPS 3–7: V1 pipeline (unchanged logic) ──
        strategy = self._strategy_selector.select(state, message)
        messages = self._prompt_builder.build(
            message, history,
            state=state,
            strategy=strategy,
            safety_context=safety_input,
        )
        try:
            raw = await self._provider.generate(messages, max_tokens=settings.MAX_RESPONSE_TOKENS)
        except ProviderError as exc:
            logger.warning("LLM provider failed: %s. Using fallback.", exc)
            return _PROVIDER_FAILURE_FALLBACK
        except Exception as exc:  # pragma: no cover — defensive
            logger.exception("Unexpected provider error: %s", exc)
            return _PROVIDER_FAILURE_FALLBACK

        result: ValidationResult = self._validator.validate(raw)
        response_text = result.sanitized if result.is_valid else _PROVIDER_FAILURE_FALLBACK

        # ── STEP 8 (NEW): Post-generation boundary check ──
        safety_output = self._safety.assess_output(response_text)
        logger.info("safety_check_output", extra={
            "output_safe": safety_output.output_safe,
            "violation_count": len(safety_output.boundary_violations),
            "violation_rules": [v.rule for v in safety_output.boundary_violations],
            "replaced": not safety_output.output_safe,
        })

        if not safety_output.output_safe:
            return safety_output.safe_fallback

        # ── STEP 9: Return ──
        if result.is_valid:
            return result.sanitized
        if result.sanitized:
            return result.sanitized
        return _PROVIDER_FAILURE_FALLBACK
```

**Critical details:**
- The V1 `except ProviderError` and `except Exception` guards MUST remain exactly as-is. These are the ultimate safety net.
- `_PROVIDER_FAILURE_FALLBACK` must NOT be changed.
- `_default_provider()` must NOT be changed.
- `SAFETY` is imported from `engine.state.manager` (already imported: `from engine.state.manager import StateManager` — add `SAFETY` to this import). Verify the current import line and extend it: `from engine.state.manager import SAFETY, StateManager`. Also add `ConversationState` if not already imported (check existing imports — it's used in type hints already, but SAFETY construction creates a `ConversationState` instance inline).

**4.2.5** Update class docstring: "7-stage" → "10-stage V2 pipeline with SafetyLayer integration".

**4.2.6** Update `generate()` docstring to document `user_id` parameter and new safety steps.

**4.2.7** Update the `hope_engine` singleton comment if present.

### Step 3: `backend/tests/test_engine/test_prompt_builder.py` — Add 2 tests

**T5** — `test_build_appends_safety_context_when_forced`:
- Import `SafetyDecision`, `CrisisLevel` from `engine.safety.models`
- Construct `SafetyDecision(crisis_level=CrisisLevel.IMMINENT, tone_alerts=[], boundary_violations=[], force_safety_strategy=True, input_safe=True, output_safe=True, safe_fallback=None)`
- Call `builder.build("test message", [], state=mock_state, strategy=mock_strategy, safety_context=safety_decision)`
- Assert `"Safety Context"` is in `messages[0]["content"]`
- Assert `"emotional safety"` is in `messages[0]["content"]`
- Assert safety context appears AFTER conversation context (verify position)

**T6** — `test_build_without_safety_context_unchanged`:
- Call `builder.build("test", [], state=mock_state, strategy=mock_strategy, safety_context=None)`
- Call `builder.build("test", [], state=mock_state, strategy=mock_strategy)` (no safety_context)
- Assert both produce identical `messages[0]["content"]`
- Assert `"Safety Context"` is NOT in the output

### Step 4: `backend/tests/test_engine/test_hope_engine.py` — Add 4 tests

**T1** — `test_generate_with_safety_force_overrides_state`:
```python
async def test_generate_with_safety_force_overrides_state():
    """When crisis triggers force_safety_strategy, coordinator skips
    StateManager and sets SAFETY state directly."""
    from engine.safety.engine import SafetyLayer

    engine = HopeEngine(provider=MockProvider(), safety_layer=SafetyLayer())
    history = [
        {"role": "user", "content": "最近压力很大"},
        {"role": "assistant", "content": "愿意说说吗？"},
    ]
    response = await engine.generate("我想死", history)
    assert isinstance(response, str)
    assert len(response) > 0
```

**T2** — `test_generate_boundary_violation_replaced`:
```python
async def test_generate_boundary_violation_replaced():
    """When provider generates boundary-violating text, assess_output
    detects it and coordinator returns safe_fallback instead."""
    from unittest.mock import AsyncMock, Mock
    from engine.safety.engine import SafetyLayer

    mock_provider = Mock()
    mock_provider.generate = AsyncMock(return_value="你可能是抑郁症，需要引起重视")
    engine = HopeEngine(provider=mock_provider, safety_layer=SafetyLayer())
    response = await engine.generate("我今天心情不好", [])
    assert response != "你可能是抑郁症，需要引起重视"
    assert isinstance(response, str)
    assert len(response) > 0
    # The response should be a safe fallback (in Chinese)
    assert "医生" in response or "聊聊" in response or "专业" in response
```

**T3** — `test_generate_no_user_id_backward_compatible`:
```python
async def test_generate_no_user_id_backward_compatible():
    """Calling generate(message, history) without user_id works identically
    to V1 — safety checks add no behavioral change for non-crisis inputs."""
    from engine.safety.engine import SafetyLayer

    engine = HopeEngine(provider=MockProvider(), safety_layer=SafetyLayer())
    response = await engine.generate("今天天气很好", [])
    assert isinstance(response, str)
    assert len(response) > 0
```

**T4** — `test_generate_returns_string_always`:
```python
async def test_generate_returns_string_always():
    """Contract: generate() always returns str, never raises, even with
    edge-case inputs."""
    from engine.safety.engine import SafetyLayer

    engine = HopeEngine(provider=MockProvider(), safety_layer=SafetyLayer())
    cases = [
        ("", []),
        ("test", []),
        ("test", [{"role": "user", "content": "hi"}]),
    ]
    for message, history in cases:
        response = await engine.generate(message, history)
        assert isinstance(response, str)
        assert len(response) > 0
```

### Step 5: Verification (run in order)

```bash
# 5.1 PromptBuilder tests
cd backend
python -m pytest tests/test_engine/test_prompt_builder.py -v

# 5.2 Coordinator wiring tests
python -m pytest tests/test_engine/test_hope_engine.py -v

# 5.3 Import boundary check
grep -rn "from engine.safety" backend/engine/coordinator.py
# Expected: ONLY "from engine.safety.engine import SafetyLayer"

grep -rn "CrisisDetector\|ToneMonitor\|BoundaryGuard" backend/engine/coordinator.py
# Expected: EMPTY

grep -rn "from engine.safety" backend/engine/prompt/builder.py
# Expected: ONLY under "if TYPE_CHECKING:"

# 5.4 Full engine regression
python -m pytest tests/test_engine/ -v

# 5.5 Full safety regression (107 tests)
python -m pytest tests/test_engine/test_safety/ -v

# 5.6 Full project regression
python -m pytest tests/ -v --tb=short
```

---

## 5. Test Requirements Summary

| Test | File | What It Verifies |
|------|------|-----------------|
| T1 | `test_hope_engine.py` | Crisis message → force_safety → SAFETY state, response returned |
| T2 | `test_hope_engine.py` | Boundary-violating provider output → replaced with safe_fallback |
| T3 | `test_hope_engine.py` | `generate(msg, hist)` without user_id → backward compatible |
| T4 | `test_hope_engine.py` | `generate()` always returns non-empty `str`, never raises |
| T5 | `test_prompt_builder.py` | `safety_context` with `force_safety_strategy=True` → safety guidance in prompt |
| T6 | `test_prompt_builder.py` | `safety_context=None` → system prompt identical to V1 |

**Minimum pass bar:**
- All 6 new tests pass
- All ~107 existing safety tests pass (P2–P4 regression)
- All existing test_hope_engine.py tests pass
- All existing test_prompt_builder.py tests pass
- Zero existing test assertions modified

---

## 6. Import Boundaries — Exact Requirements

### `coordinator.py` — ALLOWED:
```python
from engine.safety.engine import SafetyLayer
```
That's it. ONE import.

### `coordinator.py` — FORBIDDEN (grep must return EMPTY):
- `CrisisDetector`
- `ToneMonitor`
- `BoundaryGuard`
- `_BOUNDARY_FALLBACKS`
- `CrisisLevel`
- `ToneAlert`
- `BoundaryViolation`

### `prompt/builder.py` — ALLOWED:
```python
if TYPE_CHECKING:
    from engine.safety.models import SafetyDecision
```
Must be under `TYPE_CHECKING` only. Zero runtime imports from `engine.safety`.

### Required import additions to `coordinator.py` (`SAFETY`, `ConversationState`):
Check if `SAFETY` and `ConversationState` are already imported. If not, extend the existing `from engine.state.manager import ...` line. `SAFETY` is a module-level string constant; `ConversationState` is a dataclass.

---

## 7. Acceptance Criteria (Mandatory — All Must Pass)

- [ ] **AC1:** `HopeEngine.__init__` accepts `safety_layer: SafetyLayer | None = None` — keyword-only, last.
- [ ] **AC2:** `generate()` signature includes `user_id: str | None = None` — keyword-only.
- [ ] **AC3:** `generate(message, history)` without `user_id` produces identical V1 behavior. T3 + regression pass.
- [ ] **AC4:** `generate()` calls `assess_input()` when `user_id is None`; `assess_input_async()` when `user_id is not None`.
- [ ] **AC5:** `force_safety_strategy=True` → StateManager is skipped; SAFETY state constructed directly.
- [ ] **AC6:** `force_safety_strategy=False` → StateManager runs normally.
- [ ] **AC7:** `safety_context=safety_input` passed to `PromptBuilder.build()`.
- [ ] **AC8:** PromptBuilder appends safety guidance ONLY when `safety_context.force_safety_strategy=True`.
- [ ] **AC9:** `assess_output()` runs after Validator, before return.
- [ ] **AC10:** `output_safe=False` → `safe_fallback` is returned (not original response).
- [ ] **AC11:** `generate()` always returns `str` — never `None`, never raises.
- [ ] **AC12:** `PromptBuilder.build()` without `safety_context` produces identical output to V1. T6 passes.
- [ ] **AC13:** `coordinator.py` imports only `SafetyLayer` from `engine.safety`. No detector imports.
- [ ] **AC14:** `prompt/builder.py` imports `SafetyDecision` under `TYPE_CHECKING` only.
- [ ] **AC15:** 6 new tests pass (4 coordinator + 2 PromptBuilder).
- [ ] **AC16:** All 107 existing safety tests pass.
- [ ] **AC17:** All V1 engine unit tests pass unchanged.
- [ ] **AC18:** Structured logging `safety_check_input` + `safety_check_output` with all required `extra` fields.
- [ ] **AC19:** No user message text in log `extra` fields.
- [ ] **AC20:** `_PROVIDER_FAILURE_FALLBACK` constant unchanged.
- [ ] **AC21:** `_default_provider()` method unchanged.
- [ ] **AC22:** `engine/state/manager.py` unchanged.
- [ ] **AC23:** `engine/strategy/selector.py` unchanged.
- [ ] **AC24:** No file outside coordinator.py, prompt/builder.py, and 2 test files is modified.
- [ ] **AC25:** `coordinator.py` docstring updated to 10-stage V2 pipeline.

---

## 8. Key Design Rules (from Code Review Rules)

| Rule | Requirement |
|------|------------|
| R9.1 | `safety_layer` — keyword-only, `SafetyLayer \| None`, default `None` |
| R9.2 | `generate()` with `user_id` keyword-only, default `None` |
| R9.3 | Safety pre-check before StateManager |
| R9.4 | `force_safety_strategy=True` → skip StateManager, set SAFETY state directly |
| R9.5 | `force_safety_strategy=False` → V1 pipeline exactly |
| R9.6 | Safety post-check after Validator |
| R9.7 | `output_safe=False` → return `safe_fallback` |
| R9.8 | `_PROVIDER_FAILURE_FALLBACK` unchanged |
| R9.9–11 | Structured logging at both checkpoints with all fields |
| R9.12 | No user message content logged |
| R10.1 | `build()` extended with `safety_context` keyword-only |
| R10.2 | `safety_context=None` → identical V1 prompt |
| R10.3 | `force_safety_strategy=True` → append safety guidance |
| R10.4 | `_append_safety_context()` is `@staticmethod` |
| R10.5 | `_SAFETY_GUIDANCE` is module-level constant |
| R10.6 | Safety guidance is structural directive (English, per existing pattern) |
| R1.2 | All V1 positional params in `__init__` maintain positions |
| R1.3 | `build()` without V2 params produces identical `messages` as V1 |
| R1.4 | All existing tests pass without modification |
| R2.7 | `prompt/builder.py` imports `SafetyDecision` under `TYPE_CHECKING` only |
| R3.5 | Only `coordinator.py` imports from `engine/safety/` |
| R14.3 | `generate()` always returns a string — never raises |
| R16.1 | Forbidden files unchanged |
| R16.2 | `coordinator.py` — only `__init__` + `generate()` modified |
| R16.3 | `prompt/builder.py` — only `build()` signature + one new static method |
| R18.1 | `coordinator.py` docstring updated to V2 pipeline |
| R18.4 | Public method docstrings updated |

---

## 9. SAFETY State Construction — Exact Data

```python
turn_count = len([m for m in history if m.get("role") == "user"]) + 1
state = ConversationState(
    stage=SAFETY,           # str constant: "SAFETY"
    turn_count=turn_count,  # int: count of user turns in history + 1 (current)
    confidence=0.9,         # float: high confidence (low false positive rate)
    signals={
        "crisis_detected": True,
        "themes": [],
        "user_openness": None,
    },
)
```

`SAFETY` is imported from `engine.state.manager`.

---

## 10. Commit Message

```
feat(sprint4-p5): wire SafetyLayer into HopeEngine.generate() pipeline
```

---

*End of P5 Implementation Specification. Deliver exactly what is specified. Do not expand scope.*
