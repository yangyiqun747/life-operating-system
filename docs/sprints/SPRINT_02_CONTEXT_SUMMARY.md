# Sprint 2 Context Summary

> **Audience:** Future AI engineers (Trae, Claude Code, or any successor) who will work on Sprint 3 and beyond.
>
> **Purpose:** Provide a complete, self-contained understanding of what Sprint 2 accomplished, why specific decisions were made, and what constraints the next sprint must respect. Read this before touching `backend/engine/` or `backend/services/conversation_service.py`.

---

## 1. Sprint Goal

Sprint 2 existed to **refactor the backend architecture without changing the user experience**.

At the end of Sprint 1, Project Hope had a working frontend → backend → mock-response pipeline, but the "intelligence" was a hardcoded keyword matcher living directly inside `ConversationService`. There was no separation between:

- The product's persona (who Hope is),
- The prompt construction (how Hope talks to an LLM),
- The LLM call itself (which backend answers),
- The validation of the response (is it safe to send back).

Sprint 2 introduced the **Hope Engine** — a cognitive layer that owns these concerns — while keeping the user-facing API, the frontend, and the mock response wording **exactly the same** as Sprint 1. No real LLM was integrated. The goal was architectural readiness, not new features.

**Success criteria (all met):**
- Frontend unchanged. API endpoints unchanged. API response shape unchanged.
- The same style of mock responses are produced after the refactor.
- The Hope Engine pipeline (Persona → Prompt → Provider → Validator) runs end-to-end.
- A clean provider abstraction exists so DeepSeek can be plugged in during Sprint 3 with zero changes to the engine's orchestration logic.

---

## 2. Architecture Changes

### Before Sprint 2 (Sprint 1 state)

```
Frontend → API layer → ConversationService
                          │
                          ├─ KEYWORD_RESPONSES (hardcoded dict)
                          ├─ FALLBACK_RESPONSES (hardcoded list)
                          └─ _select_mock_response()  ← intelligence lived here
```

The mock logic was inline in the service. There was no persona, no prompt construction, no provider boundary, no validation. Swapping in a real LLM would have meant rewriting `ConversationService` and risking the user-facing behavior.

### After Sprint 2

```
Frontend → API layer → ConversationService
                          │
                          │  (message, prior_history)
                          ▼
                    HopeEngine.generate()
                          │
                          ├─ PersonaManager.load_full_persona()  → system prompt
                          ├─ PromptBuilder.build()                → messages[]
                          ├─ LLMProvider.generate(messages)       → raw text
                          └─ ResponseValidator.validate()         → safe text
                          │
                          │  response: str
                          ▼
                    ConversationService stores reply in history
```

**What moved where:**

| Concern | Sprint 1 location | Sprint 2 location |
|---|---|---|
| Hope's identity & principles | (did not exist as runtime asset) | `prompts/identity.md` + `prompts/conversation_principles.md` |
| Mock response data & selection | `services/conversation_service.py` | `engine/provider/mock.py` (migrated verbatim) |
| Prompt/message assembly | (implicit, inlined) | `engine/prompt/builder.py` |
| Response safety checks | (did not exist) | `engine/validator/response.py` |
| Orchestration | `ConversationService._select_mock_response()` | `engine/coordinator.py` (`HopeEngine`) |
| Session & history storage | `ConversationService` | `ConversationService` (unchanged — intentionally kept here) |

### Directory structure after Sprint 2

```
project-root/
├── prompts/                          ← NEW: runtime persona assets
│   ├── identity.md
│   └── conversation_principles.md
└── backend/
    ├── engine/                       ← NEW: Hope Engine (intelligence layer)
    │   ├── __init__.py               ← exports HopeEngine, hope_engine
    │   ├── coordinator.py            ← orchestrator
    │   ├── persona/
    │   │   ├── __init__.py
    │   │   └── manager.py
    │   ├── prompt/
    │   │   ├── __init__.py
    │   │   └── builder.py
    │   ├── provider/
    │   │   ├── __init__.py
    │   │   ├── base.py               ← LLMProvider ABC + errors
    │   │   └── mock.py               ← MockProvider (Sprint 1 logic)
    │   └── validator/
    │       ├── __init__.py
    │       └── response.py
    ├── services/
    │   └── conversation_service.py   ← MODIFIED: delegates to HopeEngine
    ├── config/
    │   └── settings.py               ← MODIFIED: LLM_PROVIDER="mock", +PROMPTS_DIR
    ├── tests/                        ← NEW
    │   ├── conftest.py
    │   ├── test_engine/
    │   │   ├── test_persona_manager.py
    │   │   ├── test_prompt_builder.py
    │   │   ├── test_mock_provider.py
    │   │   ├── test_response_validator.py
    │   │   └── test_hope_engine.py
    │   └── verify_api_e2e.py
    ├── conftest.py                   ← NEW: sys.path for pytest
    ├── pytest.ini                    ← NEW
    └── requirements-dev.txt          ← NEW: pytest + pytest-asyncio
```

> **Note on doc drift:** `docs/architecture/06_IMPLEMENTATION_PLAN.md` describes a *flat* engine layout (`engine/core_agent.py`, `engine/prompt_builder.py`). `docs/architecture/07_HOPE_ENGINE.md` describes a *nested* layout (`engine/persona/manager.py`, `engine/prompt/builder.py`). Sprint 2 follows **07's nested layout** because it is more recent, more detailed, and scales better. Do not "fix" this discrepancy by flattening — the nested structure is intentional.

---

## 3. New Components

### HopeEngine (`engine/coordinator.py`)

**Role:** The orchestrator. The single entry point through which `ConversationService` obtains a response.

**Responsibility:** Compose the 7-stage workflow (Sprint 2 implements stages 4–7; stages 1–3 are deferred to Sprint 3):

| Stage | Sprint 2 status | Owner |
|---|---|---|
| 1. Conversation Understanding | Deferred (Sprint 3) | `engine/state/manager.py` (not yet created) |
| 2. State ID | Deferred (Sprint 3) | `engine/state/manager.py` |
| 3. Strategy Selection | Deferred (Sprint 3) | `engine/strategy/selector.py` |
| 4. Context Assembly | ✅ Implemented | `PromptBuilder` |
| 5. Prompt Construction | ✅ Implemented | `PromptBuilder` |
| 6. AI Generation | ✅ Implemented | `LLMProvider` (MockProvider) |
| 7. Response Validation | ✅ Implemented | `ResponseValidator` |

**Boundary contract (must not be violated in future sprints):**
- Input: `message: str` + `history: list[dict]`
- Output: `str` (always non-empty — falls back to a safe reply on any failure)
- Must NOT: access the database, manage sessions, call frontend APIs, store conversation history, or mutate the caller's `history` argument.

**Failure handling:** If the provider raises `ProviderError` (or any exception), or if validation rejects the response, HopeEngine returns `_PROVIDER_FAILURE_FALLBACK` (`"我在这里。你愿意多说一点吗？"`) so the user is never left without a reply.

**Singleton:** A process-wide `hope_engine` instance is created at module load. `ConversationService` imports this directly. Tests construct their own `HopeEngine(provider=FakeProvider())` instead.

### PersonaManager (`engine/persona/manager.py`)

**Role:** Loads and caches Hope's persona definition from the runtime `prompts/` directory.

**Responsibility:**
- `load_identity()` → reads `prompts/identity.md`
- `load_principles()` → reads `prompts/conversation_principles.md`
- `load_full_persona()` → concatenates both with a `---` separator (this becomes the system prompt body)
- `reload()` → drops the in-memory cache so the next load re-reads from disk

**Design notes:**
- Files are loaded lazily and cached for the lifetime of the instance. This means editing `prompts/*.md` requires either a process restart or an explicit `reload()` call.
- `PROMPTS_DIR` defaults to `<project_root>/prompts` but is overridable via env var for tests/custom deployments.
- PersonaManager reads files only. It does not call the LLM, does not touch the DB, and does not know about sessions.

**Why a separate module:** Persona content is product-level configuration, not code. Keeping it on disk as markdown lets copy changes land without touching Python. When persona versioning arrives (Sprint 4+), this is the single place that decides which version to load.

### PromptBuilder (`engine/prompt/builder.py`)

**Role:** Turns `(current user message, prior history)` into the full chat-message list an LLM provider consumes.

**Output shape:**
```
[
  {"role": "system",    "content": "<identity>\n\n---\n\n<principles>"},  ← exactly one
  {"role": "user",      "content": "..."},                                  ← from history
  {"role": "assistant", "content": "..."},                                  ← from history
  ...
  {"role": "user",      "content": "<current message>"},                   ← always last
]
```

**Responsibility:**
- Place the system prompt (from PersonaManager) at index 0.
- Place prior history between the system prompt and the current message.
- Place the current user message always as the last entry.
- Truncate history to `max_history_turns` (default: `settings.MAX_CONVERSATION_HISTORY = 20`), keeping the **most recent** turns.
- Defensively filter out any `system`-role entries that might sneak into user-supplied history, and drop entries with empty/None content.

**Design notes:**
- Pure function: same inputs → same outputs. No side effects, no provider calls, no file reads (PersonaManager does that).
- The `history` argument must NOT already contain the current `message` — they are passed separately so the builder can append the current turn last.
- When context-window management arrives (Sprint 4+), this is the single place to add summarization/token-budgeting.

### Provider abstraction (`engine/provider/base.py`)

**Role:** The boundary between Hope Engine and any concrete LLM backend.

**Interface:**
```python
class LLMProvider(ABC):
    @abstractmethod
    async def generate(
        self,
        messages: List[dict],
        *,
        max_tokens: int = 1024,
        temperature: float = 0.7,
        stop: Optional[List[str]] = None,
    ) -> str: ...
```

**Error hierarchy:**
- `ProviderError` — base
- `ProviderUnavailableError` — transport/network failure
- `ProviderAuthError` — bad API key
- `ProviderResponseError` — malformed/empty provider response

**Why abstract:** Hope Engine depends only on this interface, never on a specific provider. This is what makes the DeepSeek integration in Sprint 3 a purely additive change (new file + one branch in `coordinator._default_provider()`).

### MockProvider (`engine/provider/mock.py`)

**Role:** Reproduces the Sprint 1 keyword-based mock behavior, now living behind the `LLMProvider` interface.

**Responsibility:** Accept the full chat `messages` list (so PromptBuilder can keep building a real system prompt for future providers), but only inspect the user turns:
- The last user message is the current input.
- The count of user turns is the "history length" used by the original mock selector.

**Selection rule (identical to Sprint 1):**
1. First user turn (`history_length <= 1`) → random choice from `FALLBACK_RESPONSES`.
2. Subsequent turns → scan `KEYWORD_RESPONSES` in declared order; first matching category wins; return a random choice from that category.
3. No keyword match → random choice from `FALLBACK_RESPONSES`.

**Critical: behavior preservation contract.** The `KEYWORD_RESPONSES`, `FALLBACK_RESPONSES`, and `_select_mock_response()` function were migrated **verbatim** from `services/conversation_service.py`. Do not edit the wording — these strings ARE the contract for "same user experience after refactor". The test suite (`test_mock_provider.py`) pins this.

**Why MockProvider stays in production code (not just tests):**
- It lets the full Hope Engine pipeline run end-to-end with zero external dependencies (no API key, no network).
- It serves as an offline fallback if DeepSeek is unavailable.
- It is the default provider when `LLM_PROVIDER=mock` (the Sprint 2 default).

### ResponseValidator (`engine/validator/response.py`)

**Role:** Inspects the raw text returned by a provider and decides whether it is safe/well-formed enough to send to the user.

**Current checks (Sprint 2 — deliberately minimal):**
- Non-string input → invalid (defensive against misbehaving providers).
- Empty after stripping whitespace → invalid.
- Length < `MIN_LENGTH` (5) → invalid, not salvageable.
- Length > `MAX_LENGTH` (4000) → invalid, but **salvageable** (truncated to MAX_LENGTH).
- Starts with a leaked-meta prefix (`{"role"`, `{"content"`, `role: assistant`, `assistant:`) → invalid, not salvageable.

**`ValidationResult` dataclass:**
- `is_valid: bool`
- `error: Optional[str]` — internal reason, never shown to the end user
- `sanitized: str` — the sanitized text. Empty when not salvageable; truncated text when too long; the trimmed original when valid.

**Design philosophy:** The validator never raises. It returns a `ValidationResult` so HopeEngine can decide on a fallback strategy. When stricter checks arrive (Sprint 4+ — refusal detection, PII scrubbing, tone classification), add them here.

---

## 4. Important Design Decisions

### 4.1 Why MockProvider was preserved

The user explicitly required: *"The user should receive the same style of responses after implementation."*

The Sprint 1 mock logic (keyword categories, fallback strings, first-turn rule) was the de facto product specification for Hope's voice during development. Deleting it would have meant:
- The user experience changes (violating the sprint goal).
- There is no offline way to test the full pipeline.
- Future regression tests have no baseline to compare against.

**Resolution:** Migrated `KEYWORD_RESPONSES`, `FALLBACK_RESPONSES`, and `_select_mock_response()` **verbatim** into `engine/provider/mock.py`. The logic now lives behind the `LLMProvider` interface, so it is architecturally correct, but the strings and selection rule are byte-identical to Sprint 1. The test suite (`test_mock_provider.py`, `test_response_validator.py::test_all_mock_responses_pass_validation`) pins this.

### 4.2 Why DeepSeek was not integrated yet

The Sprint 2 spec (`docs/sprints/SPRINT_02_HOPE_ENGINE.md`) explicitly states: *"The objective of this sprint is **not** to integrate a real LLM. Do not integrate DeepSeek."*

Reasons:
- **Scope discipline.** Sprint 2 is about architectural readiness. Mixing in a real LLM would conflate "did we build the right structure?" with "does the LLM produce good responses?" — two separate validation problems.
- **No API key in CI.** Tests must run offline. MockProvider enables that.
- **Provider failure modes need handling first.** Sprint 2 built the fallback path (`_PROVIDER_FAILURE_FALLBACK`, validation salvage logic). If DeepSeek had been integrated simultaneously, a provider outage would have looked like an architecture bug.

**Sprint 3 will add DeepSeek** by creating `engine/provider/deepseek.py` and adding one branch in `coordinator._default_provider()`. No other files change.

### 4.3 Why ConversationService keeps history ownership

The user's constraint #4 stated: *"Hope Engine must remain independent. It must NOT: access database, manage user sessions, call frontend APIs, store conversation history. ConversationService remains responsible for session and history."*

This separation is load-bearing for several reasons:

1. **Testability.** HopeEngine is a pure `(message, history) → response` function. Tests inject fake histories without setting up a database or session store.
2. **Future storage swap.** Sprint 3+ will replace ConversationService's in-memory `dict` with a database-backed store. That change is localized to one file. If HopeEngine owned history, the DB integration would ripple through the engine.
3. **Multi-turn correctness.** ConversationService snapshots `prior_history` *before* appending the current message, then passes `(message, prior_history)` to the engine. This makes the "current message" unambiguous and prevents the engine from accidentally double-counting it.
4. **Session validation stays in the service layer.** `session_exists()` is a service-layer concern (it will hit the DB in Sprint 3). The engine should never know sessions exist.

### 4.4 Why database and memory are deferred

Per `docs/architecture/07_HOPE_ENGINE.md`, the V1 target includes a Memory System, Reflection Engine, and Growth Mirror. Sprint 2 defers all three because:

- **Database:** Sprint 1 validated with in-memory storage and it works. Adding SQLite/PostgreSQL in Sprint 2 would mix "architecture refactor" with "persistence layer" — again, two separate concerns. The `DATABASE_URL` setting exists and `sqlalchemy` + `aiosqlite` are in `requirements.txt`, so the foundation is ready when needed.
- **Memory System:** The architecture doc specifies "AI suggests → User decides → System stores." This is a full feature with UI, confirmation flow, and storage — not a Sprint 2 concern. Hope Engine's `generate()` signature is designed so that memory can be injected as additional context in a future sprint without changing the interface.
- **Reflection Engine & Growth Mirror:** These are separate product features (post-conversation reflection prompts, periodic growth summaries). They depend on memory and history persistence, which do not exist yet.

**What this means concretely:** `engine/state/manager.py` and `engine/strategy/selector.py` (described in doc 07) were NOT created in Sprint 2. They are Sprint 3 targets. Do not create empty placeholder files for them — let Sprint 3 introduce them with real implementations.

---

## 5. Current System Flow

### Runtime request flow (POST `/api/v1/conversation/message`)

```
1.  Frontend sends: {"session_id": "...", "message": "我很迷茫"}
        │
2.  API layer (api/conversation.py) receives the request, validates the
    Pydantic model (MessageRequest), and calls
    conversation_service.process_message(session_id, message).
        │
3.  ConversationService.process_message():
    a. Validates the session exists via session_service.session_exists().
       Raises ValueError if not found (API layer translates to 404).
    b. Snapshots prior_history = list(self._conversations.get(session_id, [])).
       This does NOT include the current message.
    c. Appends {"role": "user", "content": message} to the stored history.
    d. Calls: reply = await hope_engine.generate(message, prior_history)
        │
4.  HopeEngine.generate(message, prior_history):
    a. messages = PromptBuilder.build(message, prior_history)
       → [system_prompt, ...history, current_user_message]
    b. raw = await provider.generate(messages, max_tokens=...)
       → MockProvider inspects user turns, returns a keyword-matched
         or fallback response (identical to Sprint 1 behavior).
    c. result = ResponseValidator.validate(raw)
       → checks length, emptiness, leaked meta.
    d. If valid: return result.sanitized.
       If invalid but salvageable (truncated): return sanitized.
       If invalid and not salvageable: return _PROVIDER_FAILURE_FALLBACK.
        │
5.  ConversationService receives reply (a non-empty str):
    a. Appends {"role": "assistant", "content": reply} to stored history.
    b. Returns MessageResponse(reply=reply, session_id=session_id).
        │
6.  API layer serializes MessageResponse to JSON and returns 200.
        │
7.  Frontend receives: {"reply": "...", "session_id": "..."}
```

### Key invariants of the flow

- **HopeEngine never sees the current message inside `history`.** It receives `message` and `history` as separate arguments. This is enforced by ConversationService snapshotting `prior_history` before appending.
- **HopeEngine never mutates `history`.** Verified by `test_generate_does_not_mutate_history`.
- **The response is always a non-empty string.** Even on provider failure or validation failure, a safe fallback is returned. The user is never left without a reply.
- **The API contract is unchanged from Sprint 1.** Same endpoints, same request/response shapes, same response wording (via MockProvider).

### First-turn vs. subsequent-turn behavior

This is the most subtle part of the flow and the easiest to break:

| Turn | `prior_history` passed to engine | `history_length` seen by MockProvider | Response source |
|---|---|---|---|
| 1st user message | `[]` (empty) | 1 (current message only) | `FALLBACK_RESPONSES` |
| 2nd user message | `[user1, assistant1]` | 2 | First matching keyword category, else fallback |
| Nth user message | `[user1, assistant1, ..., userN-1, assistantN-1]` | N | First matching keyword category, else fallback |

MockProvider computes `history_length` as the count of `user`-role messages in the full `messages` list (which includes the current message). This matches Sprint 1's `len(history)` where history already contained the appended current message. **Do not change this counting logic without updating both MockProvider and its tests.**

---

## 6. Current Limitations

The following are **intentionally not implemented** in Sprint 2. They are not bugs.

### Architecture / Engine

- **No Conversation State Manager** (`engine/state/manager.py`). The 7-stage workflow's stages 1–2 (Conversation Understanding, State ID) are not implemented. Every message is processed identically regardless of conversation phase.
- **No Strategy Selector** (`engine/strategy/selector.py`). Stage 3 (Strategy Selection) is not implemented. There is no LEARN-state-based prompt variation.
- **No real LLM.** Only MockProvider exists. DeepSeek/OpenAI/Qwen providers are not wired.
- **No streaming.** `generate()` returns the full response at once. The frontend has no streaming UX.

### Data / Persistence

- **No database.** Conversations are stored in an in-memory `dict` on `ConversationService`. Restarting the server loses all history.
- **No session persistence.** `SessionService` uses an in-memory `dict[str, datetime]`. Same restart caveat.
- **No Memory System.** Hope cannot remember facts across conversations. The "AI suggests → User decides → System stores" flow is not built.
- **No Reflection Engine.** No post-conversation reflection prompts.
- **No Growth Mirror.** No periodic growth summaries.

### Validation / Safety

- **Minimal response validation.** Only length, emptiness, and leaked-meta-prefix checks. No:
  - Refusal detection (e.g., "I cannot help with that")
  - PII scrubbing
  - Tone classification
  - Safety classifier for self-harm / crisis content
- **No rate limiting.** The API has no per-client request limits.
- **No authentication.** Anyone who can reach the server can create sessions and send messages.

### Persona

- **No persona versioning.** `PersonaManager` loads whatever is in `prompts/identity.md`. There is no A/B testing, no version pinning, no per-user persona variant.
- **No dynamic persona adjustment.** The persona is static for all users and all conversations.

---

## 7. Guidance For Future Development

### Before starting Sprint 3, read these in order

1. **This document** (you are here).
2. [docs/architecture/07_HOPE_ENGINE.md](file:///c:/Users/杨艺群/Desktop/Life%20Operating%20System/docs/architecture/07_HOPE_ENGINE.md) — the canonical engine architecture. Note that Sprint 2 implemented the "V1 Implemented: Basic Version" items plus the "Required" items. The "Deferred" items (Memory, Reflection, Growth Mirror) remain deferred.
3. [docs/sprints/SPRINT_02_HOPE_ENGINE.md](file:///c:/Users/杨艺群/Desktop/Life%20Operating%20System/docs/sprints/SPRINT_02_HOPE_ENGINE.md) — the Sprint 2 spec, to confirm what was in/out of scope.
4. [backend/engine/coordinator.py](file:///c:/Users/杨艺群/Desktop/Life%20Operating%20System/backend/engine/coordinator.py) — read the full docstring; it contains the architecture diagram and boundary contract.
5. [backend/services/conversation_service.py](file:///c:/Users/杨艺群/Desktop/Life%20Operating%20System/backend/services/conversation_service.py) — understand the history-snapshot flow before changing it.

### Sprint 3 likely scope (DeepSeek + State/Strategy)

Based on doc 07 and the deferrals in Sprint 2, Sprint 3 will likely include:

1. **DeepSeek provider** (`engine/provider/deepseek.py`):
   - Implement `LLMProvider.generate()` using `httpx.AsyncClient` against `https://api.deepseek.com/v1/chat/completions`.
   - Map HTTP errors to the existing `ProviderError` hierarchy (`ProviderUnavailableError`, `ProviderAuthError`, `ProviderResponseError`).
   - Add a branch in `coordinator._default_provider()`: `if name == "deepseek": return DeepSeekProvider(...)`.
   - **Do not change** ConversationService, PromptBuilder, PersonaManager, or ResponseValidator — they are provider-agnostic by design.

2. **Conversation State Manager** (`engine/state/manager.py`):
   - Implements stages 1–2 of the 7-stage workflow.
   - Decides the current conversation phase (e.g., "opening", "exploring", "reflecting", "closing").
   - Injects phase context into PromptBuilder.

3. **Strategy Selector** (`engine/strategy/selector.py`):
   - Implements stage 3.
   - Given the conversation state, selects which prompt strategy / LEARN phase to emphasize.
   - May adjust PromptBuilder's behavior (e.g., "this turn should be more Coach-like").

### Hard constraints to respect

1. **Never let HopeEngine touch the database.** If state/strategy needs persistence, it goes through ConversationService or a new service layer — never through the engine.
2. **Never change the `(message, history) → response` interface of `HopeEngine.generate()`** without a major-version discussion. Everything depends on this contract.
3. **Never edit the mock response strings** in `engine/provider/mock.py` without explicit product approval. They are the behavior-preservation contract. The tests pin them.
4. **Never append the current message to `history` before passing it to `hope_engine.generate()`.** ConversationService snapshots `prior_history` first. If you change this, MockProvider's first-turn detection will break (see Section 5's table).
5. **Keep MockProvider as the default** when `LLM_PROVIDER` is unset or `"mock"`. It is the offline fallback and the test baseline.
6. **Follow the nested engine directory structure** from doc 07, not the flat structure from doc 06. Sprint 2 committed to the nested layout. Do not flatten it.

### Testing conventions established in Sprint 2

- Tests live in `backend/tests/test_engine/`.
- `pytest.ini` uses `asyncio_mode = auto` — any `async def test_*` function is automatically run as an asyncio test. No `@pytest.mark.asyncio` decorator needed.
- `backend/conftest.py` adds `backend/` to `sys.path` so absolute imports (`from engine.persona.manager import PersonaManager`) work under pytest.
- `backend/tests/conftest.py` provides fixtures: `prompts_dir` (real project prompts), `tmp_prompts_dir` (isolated temp dir), `fake_persona_manager` (PersonaManager on temp dir).
- Behavior-preservation tests (`test_mock_provider.py`) assert that responses come from the expected `KEYWORD_RESPONSES` / `FALLBACK_RESPONSES` sets. **Any Sprint 3 change to MockProvider must keep these green**, or the change is a product-spec change, not a refactor.
- `verify_api_e2e.py` is a standalone script (not a pytest test) for manual end-to-end API verification. Run it while the server is up: `python tests/verify_api_e2e.py`. It requires `trust_env=False` on the httpx client to bypass Windows system proxy settings on localhost.

### How to run things

```bash
# From backend/ directory:

# Install dev dependencies
pip install -r requirements-dev.txt

# Run the Hope Engine test suite
python -m pytest tests/test_engine/ -v

# Run the full test suite (when more tests exist)
python -m pytest

# Start the backend server
python -m uvicorn main:app --host 0.0.0.0 --port 8000

# Run end-to-end API verification (server must be running)
python tests/verify_api_e2e.py
```

### Environment variables

| Variable | Default | Purpose |
|---|---|---|
| `LLM_PROVIDER` | `mock` | Which provider to use. Sprint 2 only ships `mock`. Sprint 3 adds `deepseek`. |
| `PROMPTS_DIR` | `<project_root>/prompts` | Where PersonaManager loads `identity.md` and `conversation_principles.md` from. |
| `MAX_CONVERSATION_HISTORY` | `20` | Cap on prior turns PromptBuilder includes in the messages list. |
| `MAX_RESPONSE_TOKENS` | `1024` | Passed to the provider as the `max_tokens` argument. |
| `LLM_API_KEY` | `""` | Unused in Sprint 2 (MockProvider ignores it). Required for DeepSeek in Sprint 3. |
| `LLM_BASE_URL` | `https://api.deepseek.com/v1` | Unused in Sprint 2. DeepSeek endpoint for Sprint 3. |
| `DATABASE_URL` | `sqlite+aiosqlite:///./hope_dev.db` | Unused in Sprint 2 (in-memory storage). Sprint 3+ will use this. |

---

## 8. Quick Reference: File → Responsibility

| File | Owns | Does NOT do |
|---|---|---|
| `engine/coordinator.py` | Orchestration, fallback strategy | DB, sessions, history storage |
| `engine/persona/manager.py` | Loading & caching persona files | LLM calls, prompt assembly |
| `engine/prompt/builder.py` | Message list construction, history truncation | File I/O, LLM calls, validation |
| `engine/provider/base.py` | The `LLMProvider` interface contract | Any implementation |
| `engine/provider/mock.py` | Sprint 1 mock behavior, behind the provider interface | Real LLM calls |
| `engine/validator/response.py` | Response safety/length checks | Modifying the response content |
| `services/conversation_service.py` | Sessions, history storage, API delegation | Persona, prompt construction, LLM calls |
| `config/settings.py` | All env-driven configuration | Business logic |
| `prompts/identity.md` | Hope's identity definition | (it is data, not code) |
| `prompts/conversation_principles.md` | Hope's L-E-A-R-N conversation guide | (it is data, not code) |

---

*End of Sprint 2 Context Summary. This document is the handoff artifact for the next engineer. If anything here contradicts the code, **the code is the source of truth** — update this document, not the code, unless the code is genuinely wrong.*
