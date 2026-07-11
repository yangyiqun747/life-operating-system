# Sprint 3 Phase 3.4 — Context Handoff Summary

> **Purpose:** This document is a permanent handoff for future AI coding agents implementing **Phase 3.5 (Coordinator Wiring)**. It captures the exact architecture state after Phase 3.4, what is connected, what is not, and the precise requirements for the next phase.
>
> **Read this before writing any code for Phase 3.5.**

---

## 1. Current Architecture State

### 1.1 The Pipeline After Phase 3.4

The Hope Engine pipeline has **all components built but not yet fully wired**. The intelligence modules (StateManager, StrategySelector) and the enriched PromptBuilder exist and are tested in isolation, but the coordinator does not yet call them.

```
CURRENT STATE (after Phase 3.4):

  ConversationService.process_message()
      │
      │  (message, prior_history)
      ▼
  HopeEngine.generate(message, history)           ← coordinator.py
      │
      │  Step 4+5: PromptBuilder.build(message, history)
      │            ↑ NO state, NO strategy passed — Sprint 2 behavior
      │            ↓
      │  messages = [system, ...history, user]
      │
      │  Step 6: provider.generate(messages)
      │  Step 7: validator.validate(raw)
      │
      └──→ response: str


TARGET STATE (after Phase 3.5):

  ConversationService.process_message()           ← UNCHANGED
      │
      │  (message, prior_history)
      ▼
  HopeEngine.generate(message, history)           ← signature UNCHANGED
      │
      │  Step 1+2: state = StateManager.assess(message, history)     ← NEW
      │  Step 3:   strategy = StrategySelector.select(state, message) ← NEW
      │  Step 4+5: messages = PromptBuilder.build(
      │                message, history,
      │                state=state, strategy=strategy                ← ENRICHED
      │            )
      │  Step 6:   raw = provider.generate(messages)
      │  Step 7:   result = validator.validate(raw)
      │
      └──→ response: str
```

### 1.2 What Is Connected

| Component | Status | Connected To |
|---|---|---|
| `PersonaManager` | ✅ Connected | Used by `PromptBuilder` (constructor) |
| `PromptBuilder` | ✅ Connected | Called by `HopeEngine.generate()` — but **without** state/strategy |
| `LLMProvider` (Mock/DeepSeek) | ✅ Connected | Called by `HopeEngine.generate()` |
| `ResponseValidator` | ✅ Connected | Called by `HopeEngine.generate()` |
| `DeepSeekProvider` | ✅ Connected | Available via `coordinator._default_provider()` when `LLM_PROVIDER=deepseek` |

### 1.3 What Is NOT Yet Connected

| Component | Status | Why Not |
|---|---|---|
| `StateManager` | ❌ Not wired into coordinator | Phase 3.5 will add it |
| `StrategySelector` | ❌ Not wired into coordinator | Phase 3.5 will add it |
| `PromptBuilder.build(..., state=, strategy=)` | ❌ Not called with these params | Phase 3.5 will pass state/strategy |

**The intelligence modules are built and tested (185 + 13 = 198 tests passing), but the coordinator still runs the Sprint 2 pipeline.** This is by design — each phase is independently testable and mergeable.

---

## 2. Completed Sprint 3 Phases

### Phase 3.1 — DeepSeek Provider ✅

- **File:** `backend/engine/provider/deepseek.py`
- **What it does:** Real LLM provider implementing `LLMProvider` ABC. Uses `httpx.AsyncClient` with connection pooling. Implements the full error hierarchy: `ProviderAuthError` (401/403, no retry), `ProviderUnavailableError` (429/5xx/timeout, retried with exponential backoff), `ProviderResponseError` (4xx/malformed, no retry).
- **Tests:** 19 tests using `httpx.MockTransport` (no real API calls, no API key needed).
- **Key design:** `transport` parameter for testability; lazy import in coordinator so mock path never loads httpx.
- **Settings added:** `LLM_TIMEOUT_CONNECT`, `LLM_TIMEOUT_READ`, `LLM_MAX_RETRIES`, `LLM_TEMPERATURE`.

### Phase 3.2 — StateManager ✅

- **File:** `backend/engine/state/manager.py` (new package `engine/state/`)
- **What it does:** Stateless classifier that derives `ConversationState` from `(message, history)`. Implements 7 stages: ARRIVAL, SAFETY, EXPRESSION, UNDERSTANDING, REFLECTION, GROWTH, RETURN.
- **Tests:** 49 tests covering all stages, transitions, crisis override, statelessness, signals.
- **Key design:** SAFETY checked first (crisis keyword in message or last 2 user turns). State is recomputed on every call — no persistence, no DB access.
- **Output shape:**
  ```python
  @dataclass(frozen=True)
  class ConversationState:
      stage: str           # one of 7 stage constants
      turn_count: int      # user turns including current
      confidence: float    # 0.0–1.0
      signals: Dict[str, object]  # crisis_detected, themes, user_openness, ready_for_reflection
  ```

### Phase 3.3 — StrategySelector ✅

- **File:** `backend/engine/strategy/selector.py` (new package `engine/strategy/`)
- **What it does:** Stateless selector that picks a `Strategy` from `(ConversationState, message)`. Implements 6 strategies: LISTENING, EXPLORING, CLARIFYING, REFLECTING, ENCOURAGING, SAFETY.
- **Tests:** 57 tests covering all strategies, SAFETY override, vagueness heuristic, statelessness, immutability, edge cases.
- **Key design:** Strategy is a frozen dataclass with `name`, `guidance` (prompt fragment), `priority` (SAFETY=100, others=10). The `is_vague` heuristic splits UNDERSTANDING into CLARIFYING (vague) vs EXPLORING (specific).
- **Output shape:**
  ```python
  @dataclass(frozen=True)
  class Strategy:
      name: str        # LISTENING / EXPLORING / CLARIFYING / REFLECTING / ENCOURAGING / SAFETY
      guidance: str    # prompt fragment injected into system prompt
      priority: int    # SAFETY=100, others=10
  ```

### Phase 3.4 — PromptBuilder Integration ✅

- **File:** `backend/engine/prompt/builder.py` (modified)
- **What it does:** Extended `PromptBuilder.build()` to accept optional `state` and `strategy` params. When both are provided, appends a "Conversation Context" section to the system prompt.
- **Tests:** 24 tests (11 existing + 13 new). All 198 tests in the full suite pass.
- **Key design:** Both-or-nothing injection (context section only added when BOTH state and strategy are non-None). Single system message preserved. `TYPE_CHECKING` imports for loose coupling.

---

## 3. Files Modified in Phase 3.4

| File | Change |
|---|---|
| `backend/engine/prompt/builder.py` | Added `state` and `strategy` optional keyword params to `build()`. Added `_append_context()` static method. Updated module docstring. Used `TYPE_CHECKING` for `ConversationState` and `Strategy` imports. |
| `backend/tests/test_engine/test_prompt_builder.py` | Added 13 new tests. Updated module docstring and imports. Added `_make_state()` and `_make_strategy()` helpers. |

**No other files were modified.** Specifically, these were NOT touched:
- `backend/engine/coordinator.py` — still Sprint 2 pipeline
- `backend/engine/state/` — unchanged
- `backend/engine/strategy/` — unchanged
- `backend/engine/provider/` — unchanged
- `backend/services/` — unchanged
- `backend/api/` — unchanged
- `frontend/` — unchanged

---

## 4. PromptBuilder New Contract

### 4.1 Old Interface (Sprint 2)

```python
class PromptBuilder:
    def __init__(self, persona_manager: PersonaManager) -> None: ...

    def build(
        self,
        message: str,
        history: List[dict],
        *,
        max_history_turns: int | None = None,
    ) -> List[dict]: ...
```

### 4.2 New Interface (Sprint 3.4)

```python
class PromptBuilder:
    def __init__(self, persona_manager: PersonaManager) -> None: ...

    def build(
        self,
        message: str,
        history: List[dict],
        *,
        max_history_turns: int | None = None,
        state: Optional["ConversationState"] = None,      # NEW
        strategy: Optional["Strategy"] = None,             # NEW
    ) -> List[dict]: ...
```

### 4.3 Backward Compatibility Requirements

1. **When `state` and `strategy` are both `None`** (or omitted): output is **byte-identical** to Sprint 2. The system prompt is just `identity + principles` from PersonaManager. No "Conversation Context" section is added.

2. **When only one of `state`/`strategy` is provided** (the other is `None`): output is **byte-identical** to Sprint 2. The context section requires BOTH. This is a deliberate design choice — Phase 3.5 always provides both or neither.

3. **When both `state` and `strategy` are provided**: the system prompt is `identity + principles + Conversation Context section`. The context section format:
   ```
   Conversation Context:

   State:
   {state.stage}

   Strategy:
   {strategy.name}

   Guidance:
   {strategy.guidance}
   ```

4. **The output is always a list with exactly one system message at index 0**, followed by history (oldest first), followed by the current user message last. The context section is appended to the system message's content string — it does NOT create a second system message.

5. **History truncation, filtering, and ordering are unchanged** regardless of whether state/strategy are provided.

### 4.4 What PromptBuilder Does NOT Do

- It does **NOT** classify state (that's StateManager's job).
- It does **NOT** select strategy (that's StrategySelector's job).
- It does **NOT** call the LLM.
- It does **NOT** access the database.
- It does **NOT** mutate history.
- It only **assembles** what it is given.

---

## 5. What Must Remain Unchanged

These are **hard constraints** that Phase 3.5 must not violate:

### 5.1 API Boundary
- `POST /api/v1/conversation/message` still returns `{"reply": "...", "session_id": "..."}`.
- The frontend, API routes, and request/response schemas are unchanged.

### 5.2 ConversationService Ownership
- ConversationService owns sessions and history.
- It does NOT learn about state or strategy — those are engine-internal.
- It still calls `hope_engine.generate(message, prior_history)` — same signature.

### 5.3 HopeEngine.generate(message, history) → str Signature
- The **public** signature of `HopeEngine.generate()` must NOT change.
- State and strategy are computed **inside** `generate()`, not passed in.
- This is the single most important boundary: the caller is unaware that state/strategy exist.

### 5.4 Provider Abstraction
- `LLMProvider` ABC is unchanged.
- `MockProvider` behavior is unchanged — it ignores the system message content and returns keyword-matched responses.
- `DeepSeekProvider` is unchanged.
- The provider receives `messages: List[dict]` and returns `str`. It does not know about state or strategy.

### 5.5 MockProvider Behavior
- MockProvider's `generate()` inspects only user turns in `messages` — it ignores the system message.
- This means the enriched system prompt (with state/strategy context) does NOT affect MockProvider's responses.
- **All 60 Sprint 2 tests must remain green** after Phase 3.5. This is the regression test.

### 5.6 ResponseValidator
- Unchanged. Still checks length, emptiness, leaked meta prefixes. MIN_LENGTH=5, MAX_LENGTH=2000.

---

## 6. Exact Requirements for Phase 3.5

### 6.1 Required Runtime Pipeline

Phase 3.5 must modify `HopeEngine.generate()` to execute this sequence:

```python
async def generate(self, message: str, history: List[dict]) -> str:
    # Step 1+2: Derive conversation state (WHERE is this conversation?)
    state = self._state_manager.assess(message, history)

    # Step 3: Select response strategy (HOW should Hope respond?)
    strategy = self._strategy_selector.select(state, message)

    # Step 4+5: Build the prompt with state + strategy context
    messages = self._prompt_builder.build(
        message, history,
        state=state,
        strategy=strategy,
    )

    # Step 6: Generate via provider (unchanged)
    try:
        raw = await self._provider.generate(messages, max_tokens=settings.MAX_RESPONSE_TOKENS)
    except ProviderError as exc:
        logger.warning("LLM provider failed: %s. Using fallback.", exc)
        return _PROVIDER_FAILURE_FALLBACK

    # Step 7: Validate (unchanged)
    result = self._validator.validate(raw)
    if result.is_valid:
        return result.sanitized
    if result.sanitized:
        return result.sanitized
    return _PROVIDER_FAILURE_FALLBACK
```

### 6.2 Files Expected to Change

| File | Expected Change |
|---|---|
| `backend/engine/coordinator.py` | Add `state_manager` and `strategy_selector` as optional constructor params (defaulting to new instances). Import `StateManager` and `StrategySelector`. Modify `generate()` to call them and pass results to `PromptBuilder.build()`. Update the architecture docstring. |
| `backend/tests/test_engine/test_hope_engine.py` | Add tests verifying that state/strategy are computed and passed through. Existing Sprint 2 tests must still pass. |

### 6.3 Files Forbidden to Change

- `backend/engine/prompt/builder.py` — already done in Phase 3.4
- `backend/engine/state/` — already done in Phase 3.2
- `backend/engine/strategy/` — already done in Phase 3.3
- `backend/engine/provider/` — already done in Phase 3.1
- `backend/engine/persona/` — unchanged
- `backend/engine/validator/` — unchanged
- `backend/services/conversation_service.py` — unchanged
- `backend/api/` — unchanged
- `frontend/` — unchanged
- `prompts/` — unchanged
- `backend/config/settings.py` — unchanged (no new settings needed)

### 6.4 Testing Requirements

1. **All 198 existing tests must remain green.** This is the hard regression constraint. The 60 Sprint 2 tests are the most critical — they verify that MockProvider's behavior is unchanged by the enriched prompt.

2. **New tests to add in `test_hope_engine.py`:**
   - Verify that `generate()` calls `StateManager.assess()` (inject a fake/spy).
   - Verify that `generate()` calls `StrategySelector.select()` (inject a fake/spy).
   - Verify that the state and strategy are passed to `PromptBuilder.build()`.
   - Verify that when using MockProvider, the response is still a valid Sprint 2-style response (the enriched prompt doesn't break MockProvider).
   - Verify that the fallback path still works when the provider fails (state/strategy are computed but the fallback is returned).
   - Verify that `HopeEngine.generate(message, history)` signature is unchanged (no new required params).

3. **Injection pattern for testing:** The coordinator already supports dependency injection via constructor params (`provider`, `persona_manager`, `prompt_builder`, `validator`). Phase 3.5 should add `state_manager` and `strategy_selector` as optional constructor params following the same pattern. Tests inject fakes; production uses defaults.

### 6.5 Constructor Signature (Expected After Phase 3.5)

```python
class HopeEngine:
    def __init__(
        self,
        provider: Optional[LLMProvider] = None,
        *,
        persona_manager: Optional[PersonaManager] = None,
        prompt_builder: Optional[PromptBuilder] = None,
        validator: Optional[ResponseValidator] = None,
        state_manager: Optional["StateManager"] = None,          # NEW
        strategy_selector: Optional["StrategySelector"] = None,  # NEW
    ) -> None:
        self._persona = persona_manager or PersonaManager()
        self._prompt_builder = prompt_builder or PromptBuilder(self._persona)
        self._provider = provider or self._default_provider()
        self._validator = validator or ResponseValidator()
        self._state_manager = state_manager or StateManager()              # NEW
        self._strategy_selector = strategy_selector or StrategySelector()  # NEW
```

---

## 7. Known Risks

### 7.1 Architecture Coupling

**Risk:** Wiring StateManager and StrategySelector into the coordinator creates a dependency from `coordinator.py` → `state/manager.py` and `strategy/selector.py`.

**Mitigation:**
- Both new modules are stateless and have no external dependencies (no DB, no LLM, no network).
- The dependency is one-way: coordinator imports them, not vice versa.
- Constructor injection allows tests to substitute fakes.
- The `HopeEngine.generate(message, history) → str` boundary is preserved — the caller never sees state/strategy.

**What to watch for:** Do not let the coordinator start passing state or strategy *out* of `generate()`. They are internal. If a future sprint needs them (e.g., for logging), add a separate diagnostic method, not a change to `generate()`'s return type.

### 7.2 Prompt Regression

**Risk:** The enriched system prompt (with state/strategy context) might cause DeepSeek to behave differently — potentially worse. The persona content is now followed by a "Conversation Context" section that the LLM might misinterpret.

**Mitigation:**
- The context section is clearly labeled ("Conversation Context:") and structured (State / Strategy / Guidance).
- The guidance texts are written in Chinese, matching the persona language.
- MockProvider ignores the system prompt entirely, so Sprint 2 tests are unaffected.
- Manual testing with `LLM_PROVIDER=deepseek` (Phase 3.6) is required to validate real LLM behavior.
- If the LLM misbehaves, the guidance texts can be tuned without code changes (they're just strings in `selector.py`).

**What to watch for:** If DeepSeek responses become more directive, less reflective, or start ignoring the persona, the issue is likely in the guidance text ordering or phrasing, not in the architecture.

### 7.3 MockProvider Regression

**Risk:** If Phase 3.5 accidentally changes how MockProvider receives messages, the 60 Sprint 2 tests could break.

**Mitigation:**
- MockProvider's `generate()` inspects only user turns — it does not read the system message. The enriched system prompt is invisible to it.
- The message list structure is unchanged: `[system, ...history, user]`. Only the system message's *content* is longer.
- The 60 Sprint 2 tests are the regression gate. If any of them fail after Phase 3.5, STOP and investigate — do not "fix" the tests to match new behavior.

**What to watch for:** The test `test_full_pipeline_with_real_prompts` in `test_hope_engine.py` is the most sensitive — it uses the real PersonaManager and PromptBuilder. If it fails, the issue is in how the prompt is assembled.

### 7.4 State/Strategy Integration Issues

**Risk:** The StateManager or StrategySelector might produce unexpected results when fed real conversation histories (as opposed to hand-crafted test inputs).

**Mitigation:**
- Both modules have extensive unit tests (49 + 57 tests) covering edge cases.
- The integration smoke tests in `test_prompt_builder.py` (`test_works_with_real_state_and_strategy_objects`) and `test_strategy_selector.py` (`test_works_with_real_state_manager_output`) verify that the three modules compose correctly.
- The stateless design means there's no accumulated state to drift — each call is independent.

**What to watch for:**
- Empty history → ARRIVAL state → LISTENING strategy. This is the first-turn case and must work.
- Crisis messages → SAFETY state → SAFETY strategy. This is safety-critical.
- Long histories (20+ turns) → performance. The StateManager scans the full history; with the 20-turn cap from PromptBuilder, this is fast, but verify no O(n²) behavior is introduced.

### 7.5 Performance

**Risk:** Adding two more function calls (assess + select) per `generate()` adds latency.

**Mitigation:**
- Both are pure Python, keyword/regex-based, no I/O. They run in microseconds.
- No LLM calls for classification (deliberately rejected in the Sprint 3 design — see SPRINT_03_REAL_INTELLIGENCE.md §3).
- The dominant latency is still the LLM provider call (3–10s for DeepSeek).

---

## 8. Test Inventory (After Phase 3.4)

| Test File | Count | Sprint |
|---|---|---|
| `test_persona_manager.py` | 8 | Sprint 2 |
| `test_prompt_builder.py` | 24 | Sprint 2 (11) + Sprint 3.4 (13) |
| `test_mock_provider.py` | 19 | Sprint 2 |
| `test_response_validator.py` | 17 | Sprint 2 |
| `test_hope_engine.py` | 9 | Sprint 2 |
| `test_deepseek_provider.py` | 19 | Sprint 3.1 |
| `test_state_manager.py` | 49 | Sprint 3.2 |
| `test_strategy_selector.py` | 57 | Sprint 3.3 |
| **Total** | **198** | |

After Phase 3.5, the `test_hope_engine.py` count should grow (new wiring tests added), and the total should be 198 + (new tests).

---

## 9. Quick Reference: Key File Paths

```
backend/
├── engine/
│   ├── coordinator.py              ← Phase 3.5 will modify this
│   ├── persona/manager.py          ← unchanged
│   ├── prompt/builder.py           ← Phase 3.4 (done)
│   ├── provider/
│   │   ├── base.py                 ← unchanged (LLMProvider ABC)
│   │   ├── mock.py                 ← unchanged
│   │   └── deepseek.py             ← Phase 3.1 (done)
│   ├── validator/response.py       ← unchanged
│   ├── state/manager.py            ← Phase 3.2 (done)
│   └── strategy/selector.py        ← Phase 3.3 (done)
├── config/settings.py              ← unchanged
├── services/conversation_service.py ← unchanged
├── api/conversation.py             ← unchanged
└── tests/test_engine/
    ├── test_hope_engine.py         ← Phase 3.5 will modify this
    ├── test_prompt_builder.py      ← Phase 3.4 (done)
    ├── test_deepseek_provider.py   ← Phase 3.1 (done)
    ├── test_state_manager.py       ← Phase 3.2 (done)
    └── test_strategy_selector.py   ← Phase 3.3 (done)
```

---

## 10. Phase 3.5 Exit Criteria

Phase 3.5 is complete when ALL of the following are true:

1. `HopeEngine.generate(message, history) → str` signature is unchanged.
2. `HopeEngine.__init__()` accepts optional `state_manager` and `strategy_selector` params.
3. `generate()` calls `StateManager.assess()` and `StrategySelector.select()` internally.
4. The results are passed to `PromptBuilder.build(message, history, state=state, strategy=strategy)`.
5. All 198 existing tests pass (zero regressions).
6. New tests in `test_hope_engine.py` verify the wiring (state/strategy are computed and passed).
7. With `LLM_PROVIDER=mock`, the system behaves identically to Sprint 2 (MockProvider ignores the enriched prompt).
8. With `LLM_PROVIDER=deepseek` (manual test), the system produces state-aware, strategy-shaped responses.
9. No files outside `coordinator.py` and `test_hope_engine.py` were modified.
10. ConversationService, API, frontend, and prompts/ are untouched.

---

*End of Phase 3.4 Context Handoff Summary. This document is a permanent record — do not modify it after Phase 3.5 begins. Create a new `SPRINT_03_PHASE_35_CONTEXT_SUMMARY.md` for the next handoff.*
