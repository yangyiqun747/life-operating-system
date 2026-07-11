# Sprint 3 Phase 3.5 — Context Handoff Summary

> **Purpose:** This document is a permanent handoff for future AI coding agents implementing **Phase 3.6 (Tests and Validation)** and **Sprint 4**. It captures the exact architecture state after Phase 3.5, the complete runtime pipeline, what is wired, what must not change, and the precise requirements for the next phase.
>
> **Read this before writing any code for Phase 3.6 or Sprint 4.**

---

## 1. Current Architecture State After Phase 3.5

### 1.1 The Complete Hope Engine Runtime Pipeline

Phase 3.5 connected the last missing pieces. The Hope Engine now runs the **full 7-stage workflow** on every `generate()` call. All intelligence modules (StateManager, StrategySelector) and the enriched PromptBuilder are wired into the coordinator and exercised on every turn — even when the MockProvider is used.

```
User sends: POST /api/v1/conversation/message
             {"session_id": "...", "message": "我很迷茫"}

    ┌─────────────────────────────────────────────────────────────────┐
    │ API layer (api/conversation.py)                                  │
    │   Validates MessageRequest (Pydantic)                            │
    │   Calls conversation_service.process_message(session_id, msg)    │
    └──────────────────────────────┬──────────────────────────────────┘
                                   ▼
    ┌─────────────────────────────────────────────────────────────────┐
    │ ConversationService.process_message()                            │
    │   1. Validate session exists (SessionService)                    │
    │   2. Snapshot prior_history (without current message)            │
    │   3. Append user message to history (owned here)                 │
    │   4. Call hope_engine.generate(message, prior_history)           │
    │   5. Append Hope's reply to history                              │
    │   6. Return MessageResponse                                      │
    └──────────────────────────────┬──────────────────────────────────┘
                                   │  (message, prior_history)
                                   ▼
    ┌─────────────────────────────────────────────────────────────────┐
    │ HopeEngine.generate(message, history)                            │
    │                                                                  │
    │   ┌──────────────────────────────────────────────────────────┐  │
    │   │ Step 1+2: StateManager.assess(message, history)          │  │
    │   │   → ConversationState(stage, turn_count, confidence,     │  │
    │   │                        signals)                           │  │
    │   │   Stateless: recomputed from scratch every call.          │  │
    │   │   7 stages: ARRIVAL, SAFETY, EXPRESSION, UNDERSTANDING,   │  │
    │   │            REFLECTION, GROWTH, RETURN                      │  │
    │   └────────────────────────┬─────────────────────────────────┘  │
    │                            ▼                                     │
    │   ┌──────────────────────────────────────────────────────────┐  │
    │   │ Step 3: StrategySelector.select(state, message)          │  │
    │   │   → Strategy(name, guidance, priority)                    │  │
    │   │   Stateless: deterministic function of (state, message).  │  │
    │   │   6 strategies: LISTENING, EXPLORING, CLARIFYING,         │  │
    │   │                 REFLECTING, ENCOURAGING, SAFETY            │  │
    │   └────────────────────────┬─────────────────────────────────┘  │
    │                            ▼                                     │
    │   ┌──────────────────────────────────────────────────────────┐  │
    │   │ Step 4+5: PromptBuilder.build(                            │  │
    │   │     message, history,                                     │  │
    │   │     state=state, strategy=strategy                        │  │
    │   │   )                                                       │  │
    │   │   → [                                                     │  │
    │   │       {system: identity + principles +                    │  │
    │   │               Conversation Context (State + Strategy +    │  │
    │   │               Guidance)},                                  │  │
    │   │       {user: ...}, {assistant: ...}, ...,                 │  │
    │   │       {user: <current message>}                           │  │
    │   │     ]                                                     │  │
    │   └────────────────────────┬─────────────────────────────────┘  │
    │                            ▼                                     │
    │   ┌──────────────────────────────────────────────────────────┐  │
    │   │ Step 6: provider.generate(messages, max_tokens=...)       │  │
    │   │   → raw: str                                              │  │
    │   │   MockProvider: inspects user turns only, ignores system  │  │
    │   │                 message content (Sprint 2 behavior).       │  │
    │   │   DeepSeekProvider: sends full messages to DeepSeek API.  │  │
    │   │   On ProviderError → return _PROVIDER_FAILURE_FALLBACK.   │  │
    │   └────────────────────────┬─────────────────────────────────┘  │
    │                            ▼                                     │
    │   ┌──────────────────────────────────────────────────────────┐  │
    │   │ Step 7: ResponseValidator.validate(raw)                   │  │
    │   │   → ValidationResult(is_valid, sanitized, error)          │  │
    │   │   Checks: non-string, empty, too short (<5), too long     │  │
    │   │   (>2000, truncated), leaked meta prefixes.               │  │
    │   │   On valid → return sanitized.                            │  │
    │   │   On invalid but salvageable → return sanitized.          │  │
    │   │   On invalid and not salvageable → return fallback.       │  │
    │   └────────────────────────┬─────────────────────────────────┘  │
    │                            ▼                                     │
    │   return response: str                                           │
    └──────────────────────────────┬──────────────────────────────────┘
                                   │  response: str
                                   ▼
    ┌─────────────────────────────────────────────────────────────────┐
    │ ConversationService                                              │
    │   Appends {"role": "assistant", "content": reply} to history     │
    │   Returns MessageResponse(reply=reply, session_id=session_id)     │
    └─────────────────────────────────────────────────────────────────┘
```

### 1.2 What Changed From Phase 3.4 to Phase 3.5

| Step | Phase 3.4 (before wiring) | Phase 3.5 (after wiring) |
|---|---|---|
| 1+2 State | StateManager built but **not called** by coordinator | `StateManager.assess(message, history)` called inside `generate()` |
| 3 Strategy | StrategySelector built but **not called** by coordinator | `StrategySelector.select(state, message)` called inside `generate()` |
| 4+5 Prompt | `PromptBuilder.build(message, history)` — no state/strategy passed | `PromptBuilder.build(message, history, state=state, strategy=strategy)` — enriched |
| 6 Provider | unchanged | unchanged (receives enriched messages) |
| 7 Validation | unchanged | unchanged |
| Engine boundary | `(message, history) → str` | **same** — `(message, history) → str` |
| ConversationService | unchanged | **unchanged** |
| API / frontend | unchanged | **unchanged** |

### 1.3 What Is Now Fully Connected

| Component | Status | Connected To |
|---|---|---|
| `PersonaManager` | ✅ Connected | Used by `PromptBuilder` (constructor) |
| `PromptBuilder` | ✅ Connected | Called by `HopeEngine.generate()` **with state + strategy** |
| `StateManager` | ✅ Connected | Called by `HopeEngine.generate()` — produces `ConversationState` |
| `StrategySelector` | ✅ Connected | Called by `HopeEngine.generate()` — produces `Strategy` |
| `LLMProvider` (Mock/DeepSeek) | ✅ Connected | Called by `HopeEngine.generate()` — receives enriched messages |
| `ResponseValidator` | ✅ Connected | Called by `HopeEngine.generate()` — final validation layer |
| `DeepSeekProvider` | ✅ Connected | Available via `coordinator._default_provider()` when `LLM_PROVIDER=deepseek` |

**The Sprint 3 intelligence pipeline is fully wired.** All 7 stages of the Hope Engine workflow are now operational. No module is left disconnected.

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
- **Key design:** Strategy is a frozen dataclass with `name`, `guidance` (prompt fragment), `priority` (SAFETY=100, others=10). The `is_vague` heuristic splits UNDERSTANDING into CLARIFYING (vague) vs EXPLORING (specific). SAFETY override checked first, before the None message guard.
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
- **Tests:** 24 tests (11 existing + 13 new).
- **Key design:** Both-or-nothing injection (context section only added when BOTH state and strategy are non-None). Single system message preserved. `TYPE_CHECKING` imports for loose coupling.
- **Context section format:**
  ```
  Conversation Context:

  State:
  {state.stage}

  Strategy:
  {strategy.name}

  Guidance:
  {strategy.guidance}
  ```

### Phase 3.5 — Coordinator Wiring ✅

- **Files:** `backend/engine/coordinator.py` (modified), `backend/tests/test_engine/test_hope_engine.py` (modified)
- **What it does:** Wired `StateManager.assess()` and `StrategySelector.select()` into `HopeEngine.generate()`. The coordinator now executes the full 7-stage pipeline on every call.
- **Tests:** 33 tests in `test_hope_engine.py` (9 Sprint 2 + 24 Phase 3.5). Full suite: **221 tests passing**.
- **Key design:** `state_manager` and `strategy_selector` added as optional constructor params (defaulting to real instances). `generate()` calls `assess()` → `select()` → `build(state=, strategy=)` before the provider call. Public signature `generate(message, history) → str` unchanged.
- **Constructor signature after Phase 3.5:**
  ```python
  class HopeEngine:
      def __init__(
          self,
          provider: Optional[LLMProvider] = None,
          *,
          persona_manager: Optional[PersonaManager] = None,
          prompt_builder: Optional[PromptBuilder] = None,
          validator: Optional[ResponseValidator] = None,
          state_manager: Optional[StateManager] = None,          # NEW in 3.5
          strategy_selector: Optional[StrategySelector] = None,  # NEW in 3.5
      ) -> None:
  ```

---

## 3. Files Modified in Phase 3.5

| File | Change |
|---|---|
| `backend/engine/coordinator.py` | Added `StateManager` + `StrategySelector` imports. Extended `__init__()` with `state_manager` and `strategy_selector` optional params (defaulting to new instances). Modified `generate()` to call `assess()` → `select()` → `build(state=, strategy=)`. Updated module docstring with the full 7-stage architecture diagram. Updated class docstring. |
| `backend/tests/test_engine/test_hope_engine.py` | Added 24 new tests. Updated module docstring and imports. Added spy/stub/recording fake classes (`_SpyStateManager`, `_SpyStrategySelector`, `_SpyPromptBuilder`, `_RecordingProvider`, `_StubStateManager`, `_StubStrategySelector`). Added `_make_state()` and `_make_strategy()` helpers. |

**No other files were modified.** Verified via `git status` — exactly 2 files changed. Specifically, these were NOT touched:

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

---

## 4. HopeEngine New Responsibilities

### 4.1 What HopeEngine Owns Now (After Phase 3.5)

The HopeEngine orchestrator now owns the **complete 7-stage conversation intelligence pipeline**:

1. **Conversation Understanding + State Identification** — Calls `StateManager.assess(message, history)` to derive a `ConversationState` on every turn. The state captures which of the 7 stages the conversation is in (ARRIVAL, SAFETY, EXPRESSION, UNDERSTANDING, REFLECTION, GROWTH, RETURN).

2. **Strategy Selection** — Calls `StrategySelector.select(state, message)` to pick a `Strategy` that determines how Hope should respond this turn (LISTENING, EXPLORING, CLARIFYING, REFLECTING, ENCOURAGING, SAFETY).

3. **Context Assembly + Prompt Construction** — Calls `PromptBuilder.build(message, history, state=state, strategy=strategy)` to assemble the full message list for the LLM, including the enriched system prompt with Hope's identity, principles, conversation state, and strategy guidance.

4. **AI Generation** — Calls `provider.generate(messages, max_tokens=...)` to get a raw response string. Catches `ProviderError` and any unexpected exception, returning `_PROVIDER_FAILURE_FALLBACK` on failure.

5. **Response Validation** — Calls `ResponseValidator.validate(raw)` to check the response is safe and well-formed. Returns sanitized text on success, truncated text if too long, or the fallback string if not salvageable.

6. **Dependency wiring** — Owns the lifecycle of its dependencies via constructor injection. All six dependencies (`provider`, `persona_manager`, `prompt_builder`, `validator`, `state_manager`, `strategy_selector`) are optional and default-constructed if not injected.

### 4.2 What HopeEngine Still Does NOT Own

The Sprint 2 boundary contract remains fully in force. HopeEngine does NOT:

- **Access the database.** No DB connections, no ORM, no SQL. History is passed in by ConversationService.
- **Manage user sessions.** Session lifecycle is owned by `SessionService` / `ConversationService`.
- **Store conversation history.** History is received as an argument and never persisted. The engine does not keep references to history between calls.
- **Call frontend APIs.** The engine has no knowledge of UI rendering or frontend state.
- **Manage memory.** No Memory System exists yet (deferred to Sprint 5+). The engine cannot remember facts across conversations.
- **Mutate the caller's history.** The `history` list passed to `generate()` is never modified. Verified by `test_generate_does_not_mutate_history` and `test_engine_does_not_mutate_history_through_pipeline`.
- **Persist state across calls.** The StateManager is stateless — it recomputes `ConversationState` from `(message, history)` on every call. There is no "current state" stored in the engine. Verified by `test_engine_is_stateless_across_calls`.
- **Expose state/strategy to the caller.** State and strategy are computed *inside* `generate()` and never returned or exposed. The caller (`ConversationService`) is unaware they exist. The public signature remains `generate(message, history) → str`.

---

## 5. Runtime Contract

### 5.1 Public Signature

```python
class HopeEngine:
    async def generate(
        self,
        message: str,
        history: List[dict],
    ) -> str:
        ...
```

- **Input:** `message` (current user message string) + `history` (prior conversation turns as `list[dict]`, each `{"role": "user"|"assistant", "content": str}`, oldest first, NOT including the current message).
- **Output:** `str` — always a non-empty string. If the provider fails or validation rejects the response, a safe fallback (`"我在这里。你愿意多说一点吗？"`) is returned.
- **Async:** `generate()` is `async def`. The caller must `await` it.
- **No new required params.** State and strategy are computed internally — they are never passed as arguments to `generate()`.

### 5.2 Backward Compatibility Requirements

1. **The public signature `generate(message, history) → str` must never change** without a major-version discussion. Everything depends on this contract. State and strategy are internal implementation details.

2. **MockProvider behavior must remain unchanged.** When `LLM_PROVIDER=mock` (or unset), the system must behave identically to Sprint 2. MockProvider ignores the enriched system message (it inspects only user-role messages), so the enriched prompt is invisible to it. All Sprint 2 tests must remain green.

3. **The response is always a non-empty string.** Even on provider failure, validation failure, or unexpected exceptions, the user is never left without a reply. The fallback chain is: valid sanitized → truncated sanitized → `_PROVIDER_FAILURE_FALLBACK`.

4. **History is never mutated.** The `history` list passed by the caller must not be modified by any stage of the pipeline (StateManager, StrategySelector, PromptBuilder, Provider, Validator).

5. **Statelessness is preserved.** Two calls to `generate()` with the same `(message, history)` must produce the same state classification and strategy selection. The engine holds no mutable state that drifts between calls.

6. **Constructor injection pattern is preserved.** All six dependencies (`provider`, `persona_manager`, `prompt_builder`, `validator`, `state_manager`, `strategy_selector`) are optional keyword params. Tests inject fakes; production uses defaults. Future sprints must not remove this injection capability.

### 5.3 Internal Pipeline Order (Must Not Reorder)

The `generate()` method executes these steps in this exact order:

```python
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

# Step 6: Generate via provider
try:
    raw = await self._provider.generate(messages, max_tokens=...)
except ProviderError:
    return _PROVIDER_FAILURE_FALLBACK

# Step 7: Validate
result = self._validator.validate(raw)
if result.is_valid:
    return result.sanitized
if result.sanitized:
    return result.sanitized
return _PROVIDER_FAILURE_FALLBACK
```

**Why this order matters:**
- State MUST be computed before Strategy (strategy depends on state).
- Strategy MUST be computed before PromptBuilder (the builder needs the strategy guidance).
- PromptBuilder MUST run before the provider (the provider needs the messages).
- Validation MUST run after the provider (it validates the provider's output).
- The SAFETY state is detected at Step 1+2 and flows through the entire pipeline — the SAFETY strategy guidance reaches the provider, and the provider's response is still validated. The engine never silently refuses to respond.

---

## 6. What Must Remain Unchanged

These are **hard constraints** that Phase 3.6 and Sprint 4 must not violate:

### 6.1 ConversationService Ownership

- ConversationService owns sessions and history.
- It does NOT learn about state or strategy — those are engine-internal.
- It still calls `hope_engine.generate(message, prior_history)` — same signature, same arguments.
- It snapshots `prior_history` *before* appending the current message, then passes `(message, prior_history)` to the engine. This must not change.

### 6.2 API Contracts

- `POST /api/v1/conversation/message` still accepts `{"session_id": "...", "message": "..."}` and returns `{"reply": "...", "session_id": "..."}`.
- The frontend, API routes, request schemas, and response schemas are unchanged.
- No new endpoints, no new fields, no new status codes.

### 6.3 Frontend

- No frontend files may be modified. The frontend has no knowledge of state, strategy, or the internal pipeline.
- The frontend only sees `{"reply": "...", "session_id": "..."}`.

### 6.4 Provider Abstraction

- The `LLMProvider` ABC (`engine/provider/base.py`) is unchanged.
- The provider receives `messages: List[dict]` and returns `str`. It does not know about state or strategy.
- `MockProvider` and `DeepSeekProvider` are unchanged.
- Adding a new provider (Qwen, OpenAI) in a future sprint should only require: one new file implementing `LLMProvider`, and one new branch in `coordinator._default_provider()`. No other files should change.

### 6.5 MockProvider Behavior

- MockProvider's `generate()` inspects only user turns in `messages` — it ignores the system message content.
- The enriched system prompt (with Conversation Context) does NOT affect MockProvider's responses.
- The `KEYWORD_RESPONSES`, `FALLBACK_RESPONSES`, and selection logic are migrated verbatim from Sprint 1. They are the behavior-preservation contract.
- **All Sprint 2 tests (60 tests across persona, prompt, mock provider, validator, and engine) must remain green.** This is the regression gate.

### 6.6 Database Boundary

- HopeEngine must never directly access the database.
- When Sprint 4+ introduces database persistence, the change is localized to ConversationService (replacing the in-memory `dict` with a DB-backed store). The engine, StateManager, StrategySelector, PromptBuilder, Provider, and Validator are completely unchanged.
- The StateManager is stateless by design — it works identically whether history came from memory or from the DB. It just classifies what it is given.

---

## 7. Phase 3.6 Requirements

Phase 3.6 is the **final phase of Sprint 3** — end-to-end validation, regression testing, and documentation. No new code modules are expected; the focus is on verification and reporting.

### 7.1 End-to-End Validation

- Run `verify_api_e2e.py` with `LLM_PROVIDER=mock` — confirm Sprint 2 behavior is fully preserved. The mock path must produce identical responses to Sprint 2 for the same inputs.
- Run `verify_api_e2e.py` with `LLM_PROVIDER=deepseek` and a valid API key — confirm real LLM responses are generated, pass validation, and reflect state-aware, strategy-shaped behavior.
- Conduct manual conversation testing across all 7 stages: craft inputs that trigger each stage (ARRIVAL, SAFETY, EXPRESSION, UNDERSTANDING, REFLECTION, GROWTH, RETURN), verify the response reflects the expected strategy.

### 7.2 Real DeepSeek Testing

- Test with `LLM_PROVIDER=deepseek` and a valid `LLM_API_KEY`.
- Verify the enriched system prompt (identity + principles + Conversation Context) produces good LLM responses — reflective, non-directive, grounded in what the user shared.
- Test the SAFETY path: send a crisis message, verify the response is warm, present, and does not attempt to solve the crisis or diagnose.
- Test failure modes: invalid API key (401), network down, malformed response — confirm the user always receives the warm fallback string, never an error or silence.
- Verify the `usage` block in DeepSeek's response is logged for cost monitoring.

### 7.3 Regression Testing

- Run the full test suite: `python -m pytest tests/ -v`. All 221 tests must pass.
- Specifically verify:
  - All 60 Sprint 2 tests remain green (MockProvider behavior unchanged).
  - All 19 Sprint 3.1 DeepSeek provider tests pass.
  - All 49 Sprint 3.2 StateManager tests pass.
  - All 57 Sprint 3.3 StrategySelector tests pass.
  - All 24 Sprint 3.4 PromptBuilder tests pass.
  - All 33 Sprint 3.5 HopeEngine wiring tests pass.
- No test should be "fixed" to match new behavior — if a Sprint 2 test fails, the wiring is wrong, not the test.

### 7.4 Validation Report Creation

- Create `docs/sprints/SPRINT_03_VALIDATION.md` documenting:
  - Test environment (Python version, OS, dependencies).
  - Test scenarios (mock path, DeepSeek path, each of the 7 stages, failure modes).
  - Results (pass/fail for each scenario).
  - Passed items (what works correctly).
  - Observed limitations (what doesn't work well yet — e.g., state misclassification, strategy mismatch, LLM response quality issues).
  - Conclusion (is Sprint 3's goal achieved? Can we move to Sprint 4?).
- Follow the style of `docs/sprints/SPRINT_02_VALIDATION.md`.

### 7.5 Phase 3.6 Exit Criteria

Phase 3.6 (and therefore Sprint 3) is complete when ALL of the following are true:

1. All 221 tests pass (zero regressions).
2. E2E with `mock` produces Sprint 2-identical behavior.
3. E2E with `deepseek` produces real, reflective, state-aware responses.
4. All 7 conversation stages can be triggered and produce appropriate strategies.
5. All failure modes (401, 403, 429, 500, timeout, malformed) return the fallback string, never an error.
6. SAFETY path produces warm, present, non-diagnostic responses.
7. Validation report (`SPRINT_03_VALIDATION.md`) is written and documents results.
8. No code changes were needed during validation (if code changes are needed, they go through a new phase, not Phase 3.6).
9. The `SPRINT_03_CONTEXT_SUMMARY.md` (the Sprint 3 handoff for Sprint 4) is created if not already present.
10. Sprint 3 is ready to merge.

---

## 8. Known Risks

### 8.1 Prompt Quality

**Risk:** The enriched system prompt (identity + principles + Conversation Context: State + Strategy + Guidance) might cause DeepSeek to behave differently — potentially worse than the Sprint 2 prompt. The LLM might misinterpret the context section, become more directive, or drift from Hope's voice.

**Mitigation:**
- The context section is clearly labeled ("Conversation Context:") and structured (State / Strategy / Guidance).
- The guidance texts are written in Chinese, matching the persona language.
- MockProvider ignores the system prompt entirely, so Sprint 2 tests are unaffected.
- Manual testing with `LLM_PROVIDER=deepseek` (Phase 3.6) is required to validate real LLM behavior.
- If the LLM misbehaves, the guidance texts can be tuned without code changes (they're just strings in `selector.py`).

**What to watch for:** If DeepSeek responses become more directive, less reflective, or start ignoring the persona, the issue is likely in the guidance text ordering or phrasing, not in the architecture. Tune the guidance strings, not the pipeline.

### 8.2 State Classification Accuracy

**Risk:** The StateManager uses simple keyword/regex rules and turn-count thresholds. It will misclassify some conversations:
- A user in a REFLECTION phase might be classified as UNDERSTANDING if they don't use the readiness keywords.
- A user in EXPRESSION might be classified as ARRIVAL if their first message is short.
- The crisis keyword list may produce false positives (flagging non-crises as SAFETY) — this is by design (err toward safety), but may feel jarring.

**Mitigation:**
- False positives in SAFETY are acceptable — Hope is extra gentle for one turn. Better safe than sorry.
- The stateless design means the next turn recomputes from scratch — a single misclassification does not cascade.
- The `confidence` field in `ConversationState` indicates how sure the classifier is. Future sprints can use this for logging or for deciding whether to use a richer classifier.
- Real conversation data (collected during Phase 3.6 testing) will reveal which rules need tuning. The rules are in `state/manager.py` and are easy to adjust.

**What to watch for:** If a user's conversation consistently gets stuck in the wrong stage, the issue is in the classification rules, not in the architecture. Tune the rules, not the pipeline.

### 8.3 Strategy Quality

**Risk:** The 6 strategies and their guidance strings are hand-crafted. They may not be optimal:
- The `is_vague` heuristic (< 8 chars OR abstract self-eval words without context indicators) is crude and will misclassify some messages.
- The guidance strings are written once and applied to all conversations — they don't adapt to individual users.
- The LISTENING strategy is used for ARRIVAL, EXPRESSION, and RETURN, but with different guidance text. The distinction is subtle and the LLM might not pick up on it.

**Mitigation:**
- The `is_vague` heuristic is tested with concrete examples (19 parametrized tests in `test_strategy_selector.py`). Misclassifications are acceptable — the cost is a slightly different question, not a broken conversation.
- The guidance strings can be tuned without code changes (they're just strings in `selector.py`).
- Future sprints can add more strategies or make them adaptive (e.g., user-specific strategy preferences).

**What to watch for:** If Hope consistently asks the wrong type of question (e.g., exploring when it should be clarifying), the issue is in the strategy selection rules or the `is_vague` heuristic, not in the architecture. Tune the rules, not the pipeline.

### 8.4 LLM Response Consistency

**Risk:** The LLM (DeepSeek) may produce inconsistent responses across calls with similar inputs:
- **Hallucination:** The LLM may invent facts about the user ("你之前提到过你的母亲…" when the user never said that). This is catastrophic for trust.
- **Personality drift:** Over long conversations, the LLM may drift from Hope's voice — becoming more directive, diagnostic, or dismissive.
- **Length variance:** The LLM may produce very short or very long responses. The validator truncates at 2000 chars, but very short responses (< 5 chars) are rejected and replaced with the fallback.

**Mitigation:**
- The system prompt (with identity + principles + state + strategy) is re-sent on every turn. The LLM sees Hope's identity fresh on every call — it cannot "forget" who it is.
- The strategy guidance includes "只基于对话中用户实际分享的内容" (only base responses on what the user actually shared).
- The REFLECTING strategy guidance explicitly requires evidence: "每个观察都必须引用对话中的具体内容".
- The ResponseValidator catches empty, too-short, and too-long responses. Hallucination detection is harder and deferred to Sprint 4+.
- The user's ability to correct Hope ("不，我没说过那个") is the ultimate safety net.

**What to watch for:** If DeepSeek hallucinates or drifts, the issue is in the prompt design, not in the architecture. Tune the guidance strings or add validator checks, do not change the pipeline structure.

### 8.5 Cost Control

**Risk:** DeepSeek charges per token. The enriched system prompt (identity + principles + Conversation Context) is longer than Sprint 2's prompt, increasing input token cost per turn. A reflective conversation can easily produce 1000+ token responses, and a 20-turn conversation could consume 30k–50k tokens.

**Mitigation:**
- `MAX_RESPONSE_TOKENS = 1024` caps each response.
- PromptBuilder truncates history to 20 turns (`MAX_CONVERSATION_HISTORY`), bounding input tokens.
- The system prompt is ~1500–2500 tokens. This is a fixed cost per turn.
- The `usage` block in DeepSeek's response is logged by the provider. Set a monthly budget alert.
- During development and testing, use `LLM_PROVIDER=mock` for all automated tests. Only switch to `deepseek` for manual validation.
- If cost becomes a problem: lower `MAX_RESPONSE_TOKENS`, shorten the persona prompt, or introduce a cheaper "summarization" model for background tasks (not in Sprint 3).

**What to watch for:** Monitor the `usage` logs during Phase 3.6 DeepSeek testing. If a single conversation consumes unexpectedly high tokens, investigate whether the history cap is being bypassed or the system prompt is longer than expected.

---

## 9. Test Inventory (After Phase 3.5)

| Test File | Count | Sprint |
|---|---|---|
| `test_persona_manager.py` | 8 | Sprint 2 |
| `test_prompt_builder.py` | 24 | Sprint 2 (11) + Sprint 3.4 (13) |
| `test_mock_provider.py` | 19 | Sprint 2 |
| `test_response_validator.py` | 17 | Sprint 2 |
| `test_hope_engine.py` | 33 | Sprint 2 (9) + Sprint 3.5 (24) |
| `test_deepseek_provider.py` | 19 | Sprint 3.1 |
| `test_state_manager.py` | 49 | Sprint 3.2 |
| `test_strategy_selector.py` | 57 | Sprint 3.3 |
| **Total** | **221** | |

All 221 tests pass. After Phase 3.6, the count may grow slightly (if E2E tests are added to the suite) or stay the same (if validation is manual only).

### Phase 3.5 Test Categories (24 new tests in `test_hope_engine.py`)

| Category | Count | What they verify |
|---|---|---|
| Construction (defaults + injection) | 4 | `state_manager` / `strategy_selector` default to real instances; injection works |
| StateManager is called | 2 | `assess()` receives `(message, history)` verbatim; called on every turn |
| StrategySelector is called | 2 | `select()` receives `(state, message)`; state from assessor reaches selector |
| PromptBuilder receives state + strategy | 2 | `build()` gets non-None state/strategy objects; stubbed objects pass through identically |
| MockProvider backward compat | 3 | First-turn fallback, keyword match, enriched prompt ignored — all Sprint 2 behavior preserved |
| DeepSeek path receives enriched prompt | 3 | System message contains Conversation Context, strategy guidance, SAFETY context for crisis |
| Fallback path computes state/strategy | 2 | Provider failure and validation failure still compute state/strategy before returning fallback |
| HopeEngine statelessness | 2 | Same inputs → same state/strategy; history not mutated through pipeline |
| Full pipeline smoke tests | 3 | Real components compose; crisis message flows through; signature unchanged |
| Signature unchanged | 1 | Positional `generate("你好", [])` works — no new required params |

---

## 10. Quick Reference: Key File Paths

```
backend/
├── engine/
│   ├── coordinator.py              ← Phase 3.5 (done) — full 7-stage pipeline
│   ├── persona/manager.py          ← unchanged (Sprint 2)
│   ├── prompt/builder.py           ← Phase 3.4 (done) — accepts state + strategy
│   ├── provider/
│   │   ├── base.py                 ← unchanged (LLMProvider ABC + errors)
│   │   ├── mock.py                 ← unchanged (Sprint 1 mock behavior)
│   │   └── deepseek.py             ← Phase 3.1 (done) — real LLM provider
│   ├── validator/response.py       ← unchanged (Sprint 2)
│   ├── state/manager.py            ← Phase 3.2 (done) — 7-stage classifier
│   └── strategy/selector.py        ← Phase 3.3 (done) — 6-strategy selector
├── config/settings.py              ← unchanged (no new settings in 3.5)
├── services/conversation_service.py ← unchanged
├── api/conversation.py             ← unchanged
└── tests/test_engine/
    ├── test_hope_engine.py         ← Phase 3.5 (done) — 33 tests
    ├── test_prompt_builder.py      ← Phase 3.4 (done) — 24 tests
    ├── test_deepseek_provider.py   ← Phase 3.1 (done) — 19 tests
    ├── test_state_manager.py       ← Phase 3.2 (done) — 49 tests
    ├── test_strategy_selector.py   ← Phase 3.3 (done) — 57 tests
    ├── test_mock_provider.py       ← Sprint 2 — 19 tests
    ├── test_persona_manager.py     ← Sprint 2 — 8 tests
    └── test_response_validator.py  ← Sprint 2 — 17 tests
```

---

## 11. Sprint 3 Status Summary

| Phase | Status | Tests Added | Total Tests |
|---|---|---|---|
| Sprint 2 (baseline) | ✅ Complete | 60 | 60 |
| Phase 3.1 — DeepSeek Provider | ✅ Complete | 19 | 79 |
| Phase 3.2 — StateManager | ✅ Complete | 49 | 128 |
| Phase 3.3 — StrategySelector | ✅ Complete | 57 | 185 |
| Phase 3.4 — PromptBuilder Integration | ✅ Complete | 13 | 198 |
| Phase 3.5 — Coordinator Wiring | ✅ Complete | 24 | 221 |
| Phase 3.6 — Tests and Validation | ⏳ Not started | 0 (manual) | 221 |

**Sprint 3 is 5 of 6 phases complete.** Phase 3.6 (validation and reporting) is the only remaining phase. No code changes are expected in Phase 3.6 — it is purely verification and documentation.

---

*End of Phase 3.5 Context Handoff Summary. This document is a permanent record — do not modify it after Phase 3.6 begins. Create a new `SPRINT_03_CONTEXT_SUMMARY.md` (or `SPRINT_04_CONTEXT_SUMMARY.md`) for the next handoff.*
