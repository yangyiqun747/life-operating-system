# Sprint 3 — Real Intelligence

> **Document type:** Design document only. No code changes in this document.
>
> **Audience:** The implementing engineer (Trae / Claude Code / human) who will turn this design into code in a follow-up sprint task.
>
> **Purpose:** Define what Sprint 3 changes, how each new component is shaped, and which boundaries must not move. Read [SPRINT_02_CONTEXT_SUMMARY.md](file:///c:/Users/杨艺群/Desktop/Life%20Operating%20System/docs/sprints/SPRINT_02_CONTEXT_SUMMARY.md) first — Sprint 3 builds directly on top of the Sprint 2 architecture and inherits every constraint listed there.

---

## 1. Sprint Goal

### What changes from Sprint 2 to Sprint 3

Sprint 2 built the **shape** of the Hope Engine but left it hollow. The engine routes `message + history → response` through `PersonaManager → PromptBuilder → MockProvider → ResponseValidator`, but every "intelligent" decision is faked:

- The MockProvider returns hardcoded keyword-matched strings. It does not understand the user.
- The PromptBuilder assembles `identity + principles + history + message`, but every message is treated identically regardless of conversation phase.
- There is no concept of "where the conversation is right now" and no concept of "how Hope should respond at this moment".
- The 7-stage workflow defined in [07_HOPE_ENGINE.md](file:///c:/Users/杨艺群/Desktop/Life%20Operating%20System/docs/architecture/07_HOPE_ENGINE.md) only implements stages 4–7. Stages 1–3 (Conversation Understanding, State ID, Strategy Selection) are stubbed out.

Sprint 3 fills the hollow engine with **real intelligence** by completing three things:

1. **A real LLM provider (DeepSeek).** Hope actually generates language instead of returning canned strings. The provider abstraction built in Sprint 2 makes this a purely additive change — no engine orchestration logic changes.
2. **Conversation State Manager (stages 1–2).** Hope can now tell whether the user is just arriving, sharing, ready to reflect, or closing. Every conversation turn is contextualized by its phase.
3. **Strategy Selector (stage 3).** Given the conversation state, Hope picks a conversational approach (listen, explore, clarify, reflect, encourage). The prompt is then shaped by that strategy.

### What does NOT change

- The **frontend** is unchanged. Same pages, same components, same API calls.
- The **API contract** is unchanged. `POST /api/v1/conversation/message` still returns `{"reply": "...", "session_id": "..."}`.
- The **`HopeEngine.generate(message, history) → str` boundary** is unchanged. ConversationService still calls exactly one method. The engine internally becomes more sophisticated, but its external surface does not grow.
- **ConversationService** still owns sessions and history. It does not learn about state or strategy.
- The **MockProvider and its response strings** are preserved verbatim. They become the offline fallback and the regression baseline, not deleted.
- **No database.** History stays in-memory inside ConversationService. State is derived from history on each call — it is not persisted.

### Success criteria

- A user can have a multi-turn conversation with Hope powered by DeepSeek, and the responses feel like a reflective companion rather than a keyword matcher.
- The conversation phase (Arrival / Expression / Reflection / Growth / …) is correctly identified from history and influences the prompt.
- The strategy (listen / explore / clarify / reflect / encourage) is selected based on the phase and shapes the system prompt.
- With `LLM_PROVIDER=mock`, the system behaves identically to Sprint 2 (all 60 Sprint 2 tests stay green).
- With `LLM_PROVIDER=deepseek` and a valid API key, the system produces real LLM responses that pass the ResponseValidator.
- When DeepSeek fails (network, auth, malformed), the user still receives a warm fallback reply — never an error, never silence.

### Explicit non-goals (deferred to Sprint 4+)

- No streaming responses. `generate()` still returns the full string.
- No database persistence. Restarting the server still loses history.
- No Memory System. Hope cannot remember facts across conversations.
- No Reflection Engine, no Growth Mirror, no post-conversation artifacts.
- No authentication, no rate limiting.
- No multi-provider switching at runtime. Provider is selected at startup via `LLM_PROVIDER` env var.
- No token-budget-aware history summarization. PromptBuilder still truncates by message count.

---

## 2. DeepSeek Provider Integration

### File

`backend/engine/provider/deepseek.py` (new file, additive — no existing file is modified except `coordinator._default_provider()` and `settings.py`).

### LLMProvider implementation

`DeepSeekProvider` implements the `LLMProvider` ABC defined in [engine/provider/base.py](file:///c:/Users/杨艺群/Desktop/Life%20Operating%20System/backend/engine/provider/base.py). It is a pure text-in/text-out gateway:

- **Input:** `messages: List[dict]` (the exact list PromptBuilder produces — one system message + history + current user message).
- **Output:** `str` (the assistant's reply text).
- **Knows nothing about:** Hope's persona, conversation state, strategy, sessions, history storage. It is a translator between Hope Engine's standard message format and DeepSeek's HTTP API.

DeepSeek's API is OpenAI-compatible, so the request/response shapes are the standard chat-completions format. This is why it was chosen first (see [06_IMPLEMENTATION_PLAN.md §6](file:///c:/Users/杨艺群/Desktop/Life%20Operating%20System/docs/architecture/06_IMPLEMENTATION_PLAN.md)): low cost, strong Chinese quality, OpenAI-compatible, accessible from China.

### API communication

```
POST {LLM_BASE_URL}/chat/completions
Authorization: Bearer {LLM_API_KEY}
Content-Type: application/json

{
  "model": "{LLM_MODEL}",                 // default: "deepseek-chat"
  "messages": [                            // passed through from PromptBuilder
    {"role": "system",    "content": "..."},
    {"role": "user",      "content": "..."},
    {"role": "assistant", "content": "..."},
    {"role": "user",      "content": "..."}
  ],
  "max_tokens": 1024,                      // from settings.MAX_RESPONSE_TOKENS
  "temperature": 0.7,                      // configurable, see settings below
  "stream": false                          // Sprint 3 does NOT stream
}

→ 200 OK
{
  "choices": [
    {
      "message": {"role": "assistant", "content": "..."},
      "finish_reason": "stop"
    }
  ],
  "usage": {"prompt_tokens": ..., "completion_tokens": ..., "total_tokens": ...}
}
```

The provider extracts `choices[0].message.content` and returns it as a plain string. The `usage` block is logged for cost monitoring but not returned to the engine (the engine only wants text).

### Async architecture

The provider uses `httpx.AsyncClient` for fully async I/O — consistent with the rest of the FastAPI backend and with `MockProvider.generate()` being `async def`.

**Client lifecycle (design decision — shared client):**

A single `httpx.AsyncClient` is created in `__init__` and reused for the lifetime of the provider instance. This enables HTTP connection pooling (keep-alive) across conversations, which matters because DeepSeek is a remote API and TLS handshake is expensive.

```
DeepSeekProvider (singleton, lives inside HopeEngine)
    └── httpx.AsyncClient (one instance, connection pool)
            └── POST /chat/completions  (per generate() call)
```

Implications:
- The provider must not be created per-request. It is created once (either by `coordinator._default_provider()` or injected in tests).
- The client must be closed cleanly on application shutdown. `DeepSeekProvider` exposes an `async def aclose()` method; `main.py`'s shutdown hook calls it. (If forgotten, Python will warn about an unclosed client at process exit — this is the signal that the shutdown hook is missing.)
- Tests inject a fake provider, so they never hit this client.

### Error handling

Every failure path maps to the existing `ProviderError` hierarchy from [base.py](file:///c:/Users/杨艺群/Desktop/Life%20Operating%20System/backend/engine/provider/base.py). The engine's `generate()` already catches `ProviderError` and returns `_PROVIDER_FAILURE_FALLBACK`, so no engine change is needed — only the provider must raise the right subclass.

| Failure | HTTP / exception | Raised error | Retried? |
|---|---|---|---|
| Network unreachable / DNS / connection refused | `httpx.ConnectError`, `httpx.ConnectTimeout` | `ProviderUnavailableError` | Yes (up to 2 retries, exponential backoff) |
| Read timeout (LLM took too long) | `httpx.ReadTimeout` | `ProviderUnavailableError` | Yes (1 retry with longer timeout) |
| Bad API key | HTTP 401 | `ProviderAuthError` | No (will not fix itself) |
| Forbidden | HTTP 403 | `ProviderAuthError` | No |
| Rate limited | HTTP 429 | `ProviderUnavailableError` | Yes (respect `Retry-After` header if present, else exponential backoff) |
| Bad request (malformed messages, model name wrong) | HTTP 400 | `ProviderResponseError` | No (bug, not transient) |
| Other 4xx | HTTP 4xx | `ProviderResponseError` | No |
| Server error | HTTP 5xx | `ProviderUnavailableError` | Yes (up to 2 retries) |
| Response body not JSON / missing `choices` / empty `content` | parse error | `ProviderResponseError` | No |
| Any other unexpected exception | any | `ProviderError` (base) | No |

**Retry policy:**
- Only retry on `ProviderUnavailableError` (transient failures).
- Max 2 retries (so up to 3 attempts total).
- Exponential backoff: 0.5s, 1.0s. Jitter optional.
- Total retry budget must not exceed the read timeout — if the first attempt burns the timeout, do not retry.
- Retries happen inside `DeepSeekProvider.generate()`. The engine never sees a retry; it sees either a string or a final `ProviderError`.

### Timeout handling

Three distinct timeout dimensions, configured via `httpx.Timeout`:

```
httpx.Timeout(
    connect=5.0,    # fail fast if DeepSeek is unreachable
    read=30.0,      # LLM generation can take 5–20s; give headroom
    write=5.0,      # sending the request should be fast
    pool=5.0,       # waiting for a connection from the pool
)
```

Rationale:
- **connect=5s.** If the network is down, fail fast so the engine can return the fallback quickly. The user should not wait 30s for a network error.
- **read=30s.** DeepSeek generation typically takes 3–10s for a 1024-token response. 30s gives comfortable headroom for longer reflections without letting the request hang forever.
- These are overridable via env vars (see §8 settings) so production can tune them without code changes.

### Fallback behavior

The fallback chain is **already implemented in Sprint 2** and does not change:

```
DeepSeekProvider.generate()
    │
    ├─ success → return raw text → ResponseValidator → (valid) → user
    │                                                    (invalid salvageable) → truncated text → user
    │                                                    (invalid not salvageable) → _PROVIDER_FAILURE_FALLBACK
    │
    └─ raises ProviderError → HopeEngine catches → returns _PROVIDER_FAILURE_FALLBACK → user
```

`_PROVIDER_FAILURE_FALLBACK` is `"我在这里。你愿意多说一点吗？"` (defined in [coordinator.py](file:///c:/Users/杨艺群/Desktop/Life%20Operating%20System/backend/engine/coordinator.py)).

The user is never left without a reply. Even if DeepSeek is down, the API key is wrong, the response is garbage, or the network is offline, the user receives a warm, Hope-voiced fallback.

### Boundary preservation (critical)

The Hope Engine boundary defined in Sprint 2 is **not modified** by DeepSeek integration:

- `HopeEngine.generate(message, history) → str` — signature unchanged.
- `LLMProvider` ABC — unchanged. `DeepSeekProvider` is a new implementation of an existing interface.
- `coordinator._default_provider()` — gains one branch:
  ```python
  if name == "deepseek":
      return DeepSeekProvider(
          api_key=settings.LLM_API_KEY,
          base_url=settings.LLM_BASE_URL,
          model=settings.LLM_MODEL,
      )
  ```
  No other coordinator logic changes.
- `PromptBuilder`, `PersonaManager`, `ResponseValidator`, `ConversationService` — untouched.
- `MockProvider` — untouched, still the default when `LLM_PROVIDER=mock` or unset.

DeepSeek integration is the cleanest possible validation that the Sprint 2 abstraction was correct: a real LLM plugs in by adding one file and one `if` branch.

### Settings additions

`config/settings.py` gains:

| Setting | Default | Purpose |
|---|---|---|
| `LLM_TIMEOUT_CONNECT` | `5.0` | httpx connect timeout (seconds) |
| `LLM_TIMEOUT_READ` | `30.0` | httpx read timeout (seconds) — LLM generation time |
| `LLM_MAX_RETRIES` | `2` | Max retry attempts on transient failures |
| `LLM_TEMPERATURE` | `0.7` | Sampling temperature passed to the API |

Existing settings used as-is: `LLM_PROVIDER`, `LLM_MODEL` (`"deepseek-chat"`), `LLM_API_KEY`, `LLM_BASE_URL` (`"https://api.deepseek.com/v1"`), `MAX_RESPONSE_TOKENS`.

### `.env.example` additions

```
# Sprint 3 — DeepSeek provider
LLM_PROVIDER=deepseek              # or "mock" for offline/testing
LLM_API_KEY=sk-your-deepseek-key
LLM_MODEL=deepseek-chat
LLM_BASE_URL=https://api.deepseek.com/v1
LLM_TEMPERATURE=0.7
LLM_TIMEOUT_CONNECT=5.0
LLM_TIMEOUT_READ=30.0
LLM_MAX_RETRIES=2
```

---

## 3. Conversation State Manager

### File

`backend/engine/state/manager.py` (new file, new package `engine/state/`).

### Purpose

Track **where the conversation is right now**. This implements stages 1–2 of the 7-stage workflow:

- Stage 1: Conversation Understanding — what is the user expressing?
- Stage 2: State Identification — what phase is this conversation in?

The state manager does **not** classify the user. It classifies the conversation. A user is not "an Arrival person" — a conversation is in the Arrival phase. This distinction is load-bearing (see [07_HOPE_ENGINE.md §6.1](file:///c:/Users/杨艺群/Desktop/Life%20Operating%20System/docs/architecture/07_HOPE_ENGINE.md): "The state represents the conversation. It does not define the person.").

### Initial stages

Seven stages, refining the six from doc 07. "Safety" is added as a first-class stage because crisis routing must be able to override any other stage at any point. "Return" replaces "Follow-up" to match the conversational reality of users coming back.

| # | Stage | Meaning | Typical user signal |
|---|---|---|---|
| 1 | `ARRIVAL` | Conversation just started. User has not yet shared anything substantial. | 0–1 user turns, or first message is a greeting / "我不知道说什么" |
| 2 | `SAFETY` | Crisis signal detected. Hope must prioritize safety over reflection. | Self-harm language, severe distress, explicit crisis words |
| 3 | `EXPRESSION` | User is sharing. Hope's job is to listen and make space. | User writing at length, expressing emotion, telling a story |
| 4 | `UNDERSTANDING` | Enough has been shared that Hope can start exploring meaning. | Themes emerging, user asking "为什么", multiple turns of context |
| 5 | `REFLECTION` | Hope mirrors back observations. User is ready to see themselves. | User pauses, asks "你怎么看", seems ready to receive reflection |
| 6 | `GROWTH` | User is integrating the reflection. Hope recognizes movement. | User says "也许我...", "我从来没这样想过", expresses a shift |
| 7 | `RETURN` | Conversation is winding down or user is closing. | User says "谢谢", "我想我有了点方向", or conversation has gone quiet |

### State object

```python
from dataclasses import dataclass, field
from typing import Dict

@dataclass(frozen=True)
class ConversationState:
    """Immutable snapshot of the conversation's current phase.

    Frozen so it cannot be accidentally mutated mid-pipeline. A new
    state is produced for each generate() call — state is never
    persisted across calls (see "Statelessness" below).
    """
    stage: str                        # one of the 7 stages above
    turn_count: int                   # number of user turns so far (including current)
    confidence: float                 # 0.0–1.0, how sure the classifier is
    signals: Dict[str, object] = field(default_factory=dict)
    # signals may include:
    #   "crisis_detected": bool
    #   "dominant_emotion": str | None      # e.g. "sad", "angry", "confused", "neutral"
    #   "themes": list[str]                 # e.g. ["work", "self_worth"]
    #   "user_openness": str | None         # "low" | "medium" | "high"
    #   "ready_for_reflection": bool
```

**Why frozen:** The state passes through `StateManager → StrategySelector → PromptBuilder`. None of them should mutate it. If a downstream component needs a different view, it builds its own derived object — it does not edit the shared one.

### Transition rules

Because state is **derived from history on each call** (see Statelessness below), "transitions" are really classification rules: given the full history + current message, what stage is this conversation in?

The rules below are evaluated in order. First match wins.

```
INPUT: (message, history)
  where history = prior turns (not including current message)
  and   message = current user message

RULE 1 — SAFETY override (checked first, always)
  if crisis_detected(message) or crisis_detected(any recent assistant turn):
      → stage = SAFETY
      (crisis_detected = keyword/regex match against a curated list;
       Sprint 3 uses simple keyword matching, NOT an ML classifier.
       A richer classifier is a Sprint 4+ concern.)

RULE 2 — ARRIVAL (brand new conversation)
  if turn_count <= 1 and not crisis_detected:
      → stage = ARRIVAL

RULE 3 — RETURN (conversation closing)
  if matches_closing_signal(message):
      → stage = RETURN
      (closing signals: "谢谢", "我想我有了点方向", "先这样", "再见",
       or user has been silent for a long time — though silence is
       hard to detect without timestamps, so Sprint 3 relies on
       explicit closing language.)

RULE 4 — GROWTH (user integrating)
  if matches_growth_signal(message, history):
      → stage = GROWTH
      (growth signals: "也许我...", "我从来没这样想过", "换个角度看",
       "我好像开始理解", or user explicitly builds on a previous
       Hope reflection.)

RULE 5 — REFLECTION (user ready to receive mirror)
  if turn_count >= 4 and history shows theme convergence
     and matches_reflection_readiness(message):
      → stage = REFLECTION
      (readiness: "你怎么看", "你觉得呢", "我不知道", or user
       pauses after a long sharing stretch.)

RULE 6 — UNDERSTANDING (enough context to explore meaning)
  if turn_count >= 3 and themes_emerging(history):
      → stage = UNDERSTANDING

RULE 7 — EXPRESSION (default for ongoing sharing)
  otherwise:
      → stage = EXPRESSION
```

**Why rule-based, not LLM-based:** Sprint 3 uses deterministic rules for state classification. Calling the LLM to classify state would double the API cost per turn (one call to classify, one to generate) and add latency. A rule-based classifier is fast, free, debuggable, and good enough for V1. When rules prove insufficient in real conversations, Sprint 4+ can upgrade the classifier — but the `StateManager` interface stays the same.

### Inputs

```python
class StateManager:
    def assess(
        self,
        message: str,
        history: List[dict],
    ) -> ConversationState:
        ...
```

- `message`: the current user message (string).
- `history`: prior turns (list of `{"role", "content"}` dicts), **not** including the current message. This is the same `prior_history` ConversationService snapshots before calling `hope_engine.generate()`.

The StateManager does **not** receive sessions, user IDs, database handles, or anything outside the engine boundary.

### Outputs

A single `ConversationState` object (see above). This is consumed by:
1. `StrategySelector` — to pick a strategy.
2. `PromptBuilder` — to inject "You are in the {stage} phase" context into the system prompt.

### Statelessness (critical design decision)

The StateManager is **stateless**. It does not store the conversation's state between calls. Every call to `assess(message, history)` recomputes the state from scratch by looking at the full history.

Why:

- The Sprint 2 boundary contract says HopeEngine must not store conversation history or session state. A stateful StateManager would violate this.
- ConversationService owns history. When (Sprint 4+) ConversationService loads history from a database, it passes the same `history` list to the engine. The StateManager works identically whether history came from memory or from the DB — it just classifies what it is given.
- There is no risk of state drift between the engine's view and the service's view. The engine's state is always a pure function of the history the service handed it.

Trade-off: recomputing state on every call is slightly wasteful (the same history is re-analyzed each turn). For V1 conversation lengths (typically < 30 turns) this is negligible — the classifier is keyword/regex based, not LLM based, so it runs in microseconds. If this ever becomes a bottleneck, the fix is caching inside `assess()` keyed by `hash(history) + message` — still stateless from the outside.

### Crisis handling (SAFETY stage)

The SAFETY stage is special. When detected:

1. The StrategySelector returns a `SAFETY` strategy (see §4).
2. The PromptBuilder injects safety-specific guidance into the system prompt: "Stay warm. Do not try to solve the crisis. Encourage professional support. Do not diagnose."
3. The response is generated with this safety framing.
4. **The Hope Engine never silently refuses to respond.** Even in a SAFETY state, the user receives a warm, present reply — not an error or a canned "I cannot help" message.

Sprint 3 implements crisis detection as **keyword/regex matching against a curated list** (self-harm language, explicit crisis words). This is deliberately crude — it errs toward false positives (flagging non-crises as crises) rather than false negatives (missing real crises). A missed crisis is unacceptable; a false positive just means Hope is extra gentle for one turn.

A proper crisis classifier (fine-tuned model, or a dedicated safety API) is a Sprint 4+ concern and lives in `engine/safety/` — not in the StateManager.

### Package layout

```
backend/engine/state/
├── __init__.py          ← exports StateManager, ConversationState
└── manager.py           ← StateManager class + ConversationState dataclass
```

(Following the nested package convention established in Sprint 2 — see [SPRINT_02_CONTEXT_SUMMARY.md §2](file:///c:/Users/杨艺群/Desktop/Life%20Operating%20System/docs/sprints/SPRINT_02_CONTEXT_SUMMARY.md).)

---

## 4. Strategy Selector

### File

`backend/engine/strategy/selector.py` (new file, new package `engine/strategy/`).

### Purpose

Decide **how Hope should respond at this moment**. This implements stage 3 of the 7-stage workflow.

Given a `ConversationState`, the selector picks one of five conversational strategies. The strategy shapes the system prompt that PromptBuilder constructs — it does not shape the user's behavior (see [07_HOPE_ENGINE.md §3.2](file:///c:/Users/杨艺群/Desktop/Life%20Operating%20System/docs/architecture/07_HOPE_ENGINE.md): "The strategy defines how Hope should respond, not what the user should do.").

### Possible strategies

| Strategy | Meaning | Hope's behavior in this mode |
|---|---|---|
| `LISTENING` | Make space. Acknowledge. Do not push. | Short responses, reflective acknowledgments, gentle invitations to continue. "我在听。" "嗯，多告诉我一些。" |
| `EXPLORATION` | Ask questions that deepen understanding. | Open questions about feelings, context, meaning. "这种感觉是什么时候开始的？" "这件事对你来说意味着什么？" |
| `CLARIFICATION` | Disambiguate when the user's meaning is unclear or vague. | Targeted questions to resolve ambiguity. "你说的'失败'，具体是指什么？" |
| `REFLECTION` | Mirror back observations. Offer tentative interpretations. | "我注意到你几次提到..." "有没有可能..." Always tentative, always evidence-based. |
| `ENCOURAGEMENT` | Recognize movement. Affirm without flattering. | Acknowledge small progress, name strengths the user has shown. Never generic praise. |

(Sprint 3 ships these five. Doc 07 also lists `QUESTION` and `SUMMARIZE` — `QUESTION` is absorbed into `EXPLORATION`/`CLARIFICATION` (they are more specific forms of questioning), and `SUMMARIZE` is deferred to Sprint 4+ where it supports the Reflection Engine's end-of-conversation summary. This is a deliberate scope reduction, not an omission.)

### Strategy object

```python
from dataclasses import dataclass

@dataclass(frozen=True)
class Strategy:
    """The conversational approach Hope takes this turn."""
    name: str           # one of LISTENING / EXPLORATION / CLARIFICATION / REFLECTION / ENCOURAGEMENT / SAFETY
    guidance: str       # a short prompt fragment injected into the system prompt
                        # e.g. for REFLECTION:
                        #   "本回合策略：反思。请用试探性语言回应用户分享的内容。
                        #    指出你观察到的模式，每个观察都基于对话中的具体证据。
                        #    使用'也许'、'我注意到'、'有没有可能'等措辞。
                        #    不要给结论，以一个问题结束。"
    priority: int       # higher = overrides lower; SAFETY has highest priority
```

`guidance` is a string, not a code path. The strategy does not change Hope's logic — it changes the **instructions** Hope receives. This keeps the LLM as the language generator and the engine as the intelligence: the engine decides *what kind of response* to produce, the LLM produces *the words*.

### Selection logic

```python
class StrategySelector:
    def select(
        self,
        state: ConversationState,
        message: str,
    ) -> Strategy:
        ...
```

Selection is a deterministic function of `(state, message)`. Rules evaluated in order:

```
RULE 0 — SAFETY override
  if state.stage == "SAFETY":
      → Strategy(name=SAFETY, guidance=safety_guidance, priority=100)
      (safety_guidance: "用户可能正处于困难时刻。保持温暖和在场。
       不要试图解决危机。不要诊断。温和地建议寻求现实中的支持。
       回复应简短、关切、不施加压力。")

RULE 1 — ARRIVAL
  if state.stage == "ARRIVAL":
      → LISTENING
      (First turn: Hope's job is to welcome and make space, not to
       analyze or push.)

RULE 2 — RETURN
  if state.stage == "RETURN":
      → LISTENING with closing-flavored guidance
      (Let the user close gracefully. Do not open new topics.
       Acknowledge what was shared. Leave the door open.)

RULE 3 — GROWTH
  if state.stage == "GROWTH":
      → ENCOURAGEMENT
      (Recognize the movement. Name the specific shift the user
       expressed. Do not flatter — be precise about what changed.)

RULE 4 — REFLECTION
  if state.stage == "REFLECTION":
      → REFLECTION
      (Mirror back. Offer observations with tentative language.
       End with a question, not a conclusion.)

RULE 5 — UNDERSTANDING (decide between exploration and clarification)
  if state.stage == "UNDERSTANDING":
      if is_vague(message) or has_undefined_key_terms(message):
          → CLARIFICATION
          (e.g. user says "我很失败" without context — clarify what
           "失败" means to them before exploring.)
      else:
          → EXPLORATION
          (User has shared enough; ask questions that go deeper
           into meaning, context, or feeling.)

RULE 6 — EXPRESSION (default)
  if state.stage == "EXPRESSION":
      → LISTENING
      (User is sharing. Let them. Do not interrupt with questions
       or reflections yet. Acknowledge and invite continuation.)
```

**`is_vague` heuristic (Sprint 3 — simple):**

A message is "vague" if it is shorter than 8 characters, OR contains abstract self-evaluation words ("失败", "没用", "迷茫", "不够好") without any concrete context (no mention of a specific event, person, or action).

This is crude. It will misclassify sometimes. That is acceptable for V1 — the cost of a wrong classification is a slightly different question from Hope, not a broken conversation. The heuristic is tuned by hand based on real conversations during testing.

### Why the selector is separate from the state manager

One might argue state and strategy should be one module: "given state X, strategy is obviously Y." But they are separated for three reasons:

1. **Multiple strategies per state.** `UNDERSTANDING` can produce `EXPLORATION` or `CLARIFICATION` depending on the message. `ARRIVAL` and `RETURN` both use `LISTENING` but with different guidance. The mapping is not 1:1.
2. **Independent evolution.** State classification will eventually use richer signals (emotion detection, theme extraction). Strategy selection will eventually use user preferences ("this user prefers directness over gentleness"). Keeping them separate lets each evolve without forcing the other to change.
3. **Testability.** Strategy rules are easy to unit-test in isolation: given a fake `ConversationState`, assert the selector returns the expected `Strategy`. No history analysis needed.

### Package layout

```
backend/engine/strategy/
├── __init__.py          ← exports StrategySelector, Strategy
└── selector.py          ← StrategySelector class + Strategy dataclass
```

---

## 5. Updated Runtime Flow

### Full pipeline (Sprint 3)

```
┌─────────────────────────────────────────────────────────────────────┐
│ User                                                                 │
└──────────────────────────────┬──────────────────────────────────────┘
                               │  POST /api/v1/conversation/message
                               │  {"session_id": "...", "message": "我很迷茫"}
                               ▼
┌─────────────────────────────────────────────────────────────────────┐
│ API layer (api/conversation.py)                                      │
│   • Validates MessageRequest (Pydantic)                              │
│   • Calls conversation_service.process_message(session_id, message)  │
└──────────────────────────────┬──────────────────────────────────────┘
                               ▼
┌─────────────────────────────────────────────────────────────────────┐
│ ConversationService.process_message()                                │
│   1. Validate session exists (SessionService)                        │
│   2. Snapshot prior_history (without current message)                │
│   3. Append user message to history (owned here)                     │
│   4. Call hope_engine.generate(message, prior_history)               │
│   5. Append Hope's reply to history                                  │
│   6. Return MessageResponse                                          │
└──────────────────────────────┬──────────────────────────────────────┘
                               │  (message, prior_history)
                               ▼
┌─────────────────────────────────────────────────────────────────────┐
│ HopeEngine.generate(message, history)                                │
│                                                                      │
│   ┌──────────────────────────────────────────────────────────────┐  │
│   │ Step 1–2: State Manager (NEW in Sprint 3)                    │  │
│   │   state = StateManager.assess(message, history)               │  │
│   │   → ConversationState(stage="UNDERSTANDING", turn_count=4, …) │  │
│   └────────────────────────────┬─────────────────────────────────┘  │
│                                ▼                                     │
│   ┌──────────────────────────────────────────────────────────────┐  │
│   │ Step 3: Strategy Selector (NEW in Sprint 3)                  │  │
│   │   strategy = StrategySelector.select(state, message)          │  │
│   │   → Strategy(name="EXPLORATION", guidance="…", priority=10)   │  │
│   └────────────────────────────┬─────────────────────────────────┘  │
│                                ▼                                     │
│   ┌──────────────────────────────────────────────────────────────┐  │
│   │ Step 4–5: Prompt Builder (MODIFIED in Sprint 3)              │  │
│   │   messages = PromptBuilder.build(                             │  │
│   │       message, history, state=state, strategy=strategy        │  │
│   │   )                                                           │  │
│   │   → [                                                         │  │
│   │       {system: identity + principles + STATE + STRATEGY},     │  │
│   │       {user: …}, {assistant: …}, …,                           │  │
│   │       {user: <current message>}                               │  │
│   │     ]                                                         │  │
│   └────────────────────────────┬─────────────────────────────────┘  │
│                                ▼                                     │
│   ┌──────────────────────────────────────────────────────────────┐  │
│   │ Step 6: Provider (DeepSeek in Sprint 3, or Mock)             │  │
│   │   raw = await provider.generate(messages, max_tokens=1024)    │  │
│   │   → "我能感受到你说'迷茫'时的那种沉重。能告诉我……"              │  │
│   └────────────────────────────┬─────────────────────────────────┘  │
│                                ▼                                     │
│   ┌──────────────────────────────────────────────────────────────┐  │
│   │ Step 7: Response Validator (unchanged from Sprint 2)         │  │
│   │   result = ResponseValidator.validate(raw)                    │  │
│   │   → ValidationResult(is_valid=True, sanitized="…")            │  │
│   └────────────────────────────┬─────────────────────────────────┘  │
│                                ▼                                     │
│   return result.sanitized  (or _PROVIDER_FAILURE_FALLBACK on fail)   │
└──────────────────────────────┬──────────────────────────────────────┘
                               │  response: str
                               ▼
┌─────────────────────────────────────────────────────────────────────┐
│ ConversationService                                                  │
│   • Appends {"role": "assistant", "content": reply} to history       │
│   • Returns MessageResponse(reply=reply, session_id=session_id)      │
└──────────────────────────────┬──────────────────────────────────────┘
                               ▼
┌─────────────────────────────────────────────────────────────────────┐
│ User                                                                 │
│   {"reply": "我能感受到你说'迷茫'时的那种沉重。能告诉我……", …}         │
└─────────────────────────────────────────────────────────────────────┘
```

### What changed from Sprint 2

| Step | Sprint 2 | Sprint 3 |
|---|---|---|
| 1–2 State | (not implemented) | `StateManager.assess()` derives `ConversationState` from `(message, history)` |
| 3 Strategy | (not implemented) | `StrategySelector.select()` picks a `Strategy` from `(state, message)` |
| 4–5 Prompt | `PromptBuilder.build(message, history)` — system prompt is just `identity + principles` | `PromptBuilder.build(message, history, state, strategy)` — system prompt now also includes state context and strategy guidance |
| 6 Provider | `MockProvider` only | `MockProvider` (default) **or** `DeepSeekProvider` (when `LLM_PROVIDER=deepseek`) |
| 7 Validation | unchanged | unchanged |
| Engine boundary | `(message, history) → str` | **same** — `(message, history) → str` |
| ConversationService | unchanged | **unchanged** |
| API / frontend | unchanged | **unchanged** |

### Two key invariants preserved

1. **`HopeEngine.generate(message, history) → str` does not change its signature.** State and strategy are computed *inside* the engine; the caller (ConversationService) is unaware they exist. This keeps the engine boundary intact and keeps ConversationService untouched.

2. **When `LLM_PROVIDER=mock`, the pipeline still runs through StateManager → StrategySelector.** The state is computed, the strategy is selected, the prompt is enriched — but MockProvider ignores the enriched system prompt and returns its keyword-matched response as before. This means:
   - Sprint 2's behavior-preservation tests still pass (MockProvider's responses are unchanged).
   - The new state/strategy modules are exercised on every call, even in mock mode, so they are continuously tested.
   - Switching from `mock` to `deepseek` is a one-line env change — the state/strategy pipeline is already wired.

### What the Mock provider does with the enriched prompt

MockProvider's `generate()` currently inspects only the user turns in `messages` — it ignores the system message content. This stays true in Sprint 3. The system prompt now contains state/strategy context, but MockProvider does not read it. This is by design: MockProvider preserves Sprint 1 behavior, and Sprint 1 behavior did not depend on state.

If a future sprint wants MockProvider to *simulate* state-aware responses (for richer offline testing), that is an additive change to MockProvider — it can start reading the system message's state section. But Sprint 3 does not require this.

---

## 6. Database Considerations

### Sprint 3 does NOT implement a database

This is a hard constraint. Sprint 3 adds intelligence, not persistence. History continues to live in `ConversationService`'s in-memory `dict`. Restarting the server still loses all conversations.

### What Sprint 3 needs from future persistence

Sprint 3's design is **database-agnostic by construction**. The StateManager is stateless — it derives state from the `history` list it is handed. It does not care where that list came from. When Sprint 4+ introduces a database:

1. **ConversationService** gains a database-backed history store (replacing the in-memory `dict`).
2. On each `process_message()` call, ConversationService loads the session's prior history from the DB, snapshots it, and passes it to `hope_engine.generate(message, prior_history)` — exactly as it does today.
3. The engine (and therefore StateManager, StrategySelector, PromptBuilder, Provider, Validator) is **completely unchanged**.

This is the payoff of the Sprint 2 boundary decision: the engine never owned history, so swapping the history store is a one-file change in ConversationService.

### What the database will eventually need to store

When Sprint 4+ builds persistence, the schema should accommodate (at minimum):

| Table | Purpose | Why Sprint 3 cares |
|---|---|---|
| `sessions` | Conversation session metadata | Already exists in-memory as `SessionService`'s `dict[str, datetime]` |
| `conversations` | Per-turn messages (`session_id`, `role`, `content`, `created_at`) | This is what ConversationService stores in-memory today. The engine reads it as `history`. |
| `conversation_state_log` *(optional)* | Per-turn state snapshot (`session_id`, `turn_index`, `stage`, `strategy`, `created_at`) | Not required for Sprint 3 to function. But once we have a DB, logging the state/strategy chosen each turn is invaluable for debugging "why did Hope respond that way?" and for tuning the classifier. This is a read-only diagnostic table — the engine never reads it back. |

### What the database will NOT need to store (for Sprint 3's purposes)

- **Persistent conversation state.** The StateManager is stateless and recomputes on every call. There is no "current state" to persist. Even if the server restarts mid-conversation, the next call recomputes state from the loaded history.
- **Memory / facts about the user.** That is the Memory System (Sprint 5+), a separate concern.
- **Reflections or growth artifacts.** Those are Sprint 4's Reflection Engine and Growth Mirror.

### The one caveat: long conversations

Sprint 3's StateManager analyzes the full `history` on every call. With PromptBuilder truncating history to `MAX_CONVERSATION_HISTORY = 20` turns, this is fast. But:

- If Sprint 4+ raises the history cap (to support longer conversations), the StateManager's analysis cost grows.
- If Sprint 4+ introduces token-budget-aware summarization (summarizing old history instead of truncating it), the StateManager must analyze the summarized history, which loses detail.

This is a future problem, not a Sprint 3 problem. The StateManager's interface (`assess(message, history) → ConversationState`) does not change — only its internal implementation might.

---

## 7. Risks

### 7.1 API cost

**Risk:** DeepSeek charges per token. A reflective conversation can easily produce 1000+ token responses, and a user having a 20-turn conversation could consume 30k–50k tokens in one sitting. At DeepSeek's pricing (~¥2/M input, ~¥8/M output), a single heavy conversation costs ~¥0.3–0.5. Scale that to 100 users and costs become real.

**Mitigation:**
- `MAX_RESPONSE_TOKENS = 1024` caps each response. Hope's responses are reflective, not verbose — 1024 tokens is generous but bounded.
- PromptBuilder truncates history to 20 turns, bounding the input token count.
- The system prompt (identity + principles + state + strategy) is ~1500–2500 tokens. This is a fixed cost per turn — caching it (Sprint 4+) would save ~30% of input tokens.
- Monitor `usage` in DeepSeek's response (logged by the provider). Set a monthly budget alert.
- If cost becomes a problem: lower `MAX_RESPONSE_TOKENS`, shorten the persona prompt, or introduce a cheaper "summarization" model for background tasks (not in Sprint 3).

**Sprint 3 specific:** During development and testing, use `LLM_PROVIDER=mock` for all automated tests and most manual testing. Only switch to `deepseek` when validating real conversation quality. This keeps the dev API bill near zero.

### 7.2 Hallucination

**Risk:** The LLM may invent facts about the user — "你之前提到过你的母亲…" when the user never said that. This is catastrophic for a reflective companion: trust is destroyed the moment Hope fabricates the user's own life.

**Mitigation:**
- The system prompt (in `prompts/conversation_principles.md`) already instructs Hope to stay grounded in what the user has shared. Sprint 3 reinforces this in the strategy guidance: each strategy's `guidance` string includes "只基于对话中用户实际分享的内容" (only base responses on what the user actually shared in this conversation).
- The `REFLECTION` strategy guidance explicitly requires evidence: "每个观察都必须引用对话中的具体内容" (every observation must reference specific content from the conversation).
- The ResponseValidator (Sprint 4+) should eventually detect ungrounded claims, but Sprint 3's validator stays minimal (length/emptiness/leaked-meta only). Adding hallucination detection is hard and deferred.
- **The single best mitigation is prompt design.** Hope's identity emphasizes curiosity and tentativeness over confident assertion. A Hope that says "也许你……" (perhaps you…) is less likely to hallucinate than one that says "你是……" (you are…).

**Residual risk:** Hallucination cannot be fully eliminated by prompting alone. Sprint 3 accepts this risk for V1 and relies on (a) strong prompt design, (b) the user's ability to correct Hope ("不，我没说过那个"), and (c) future validator upgrades.

### 7.3 Personality drift

**Risk:** Over long conversations, the LLM may drift from Hope's voice — becoming more directive ("你应该…"), more diagnostic ("你这是焦虑症"), more dismissive, or more chatbot-like. This is a known LLM behavior: models tend to be influenced by recent context, and a user's directive language can pull Hope toward a directive tone.

**Mitigation:**
- **The system prompt is re-sent on every turn.** PromptBuilder places the full persona (identity + principles + state + strategy) at index 0 of every `messages` list. The LLM sees Hope's identity fresh on every call — it cannot "forget" who it is over the course of a conversation.
- **State-aware prompting reinforces the voice per phase.** In `ARRIVAL`, the strategy guidance emphasizes warmth and space-making. In `REFLECTION`, it emphasizes tentativeness. The voice is not just defined once — it is re-specified for each conversation phase.
- **The ResponseValidator (Sprint 4+)** should eventually check for directive language ("你应该", "你必须", "你需要") and flag responses that drift. Sprint 3 does not implement this — it relies on prompt design and manual testing.
- **Periodic re-grounding (not in Sprint 3):** For very long conversations (50+ turns), a future sprint could inject a mid-conversation "remember who you are" system message. Sprint 3 does not need this — conversations rarely exceed 20 turns in V1.

**Residual risk:** Drift is mitigated, not eliminated. Real-user testing (Sprint 3's validation phase) is the primary detector. If drift is observed, the fix is prompt refinement, not architecture change.

### 7.4 Over-engineering

**Risk:** The Sprint 3 design has three new modules (StateManager, StrategySelector, DeepSeekProvider) plus PromptBuilder modifications. It is tempting to:
- Build a rich state machine with persisted transitions (rejected — stateless).
- Use an LLM to classify state (rejected — rule-based).
- Add emotion classification, theme extraction, sentiment analysis (rejected — deferred to Sprint 4+).
- Build a strategy optimizer that learns from user feedback (rejected — deferred indefinitely).
- Add streaming responses (rejected — Sprint 4+).
- Add a multi-provider router with fallback chains (rejected — one provider, one fallback string).

**Mitigation:** This document explicitly scopes each module to its minimum viable design:
- StateManager: 7 stages, rule-based, stateless, keyword/regex crisis detection.
- StrategySelector: 5 strategies + SAFETY, deterministic mapping from state.
- DeepSeekProvider: one endpoint, one model, non-streaming, retry on transient failures.
- PromptBuilder: gains two optional parameters (`state`, `strategy`), injects their guidance into the system prompt. Nothing else changes.

If a feature is not in this document, it is not in Sprint 3. The implementing engineer should resist adding "while we're here, let's also…" scope. Each addition is a separate sprint.

**The test for "should this be in Sprint 3?":** Does it directly contribute to "a user can have a real AI-powered reflective conversation with Hope"? If no, defer it.

---

## 8. Implementation Plan

Sprint 3 is split into **six phases**, each independently testable and independently mergeable. Phases are sequential — each builds on the previous. No phase modifies the Hope Engine boundary.

### Phase 3.1 — DeepSeek Provider (additive, no engine changes)

**Scope:** Create `engine/provider/deepseek.py`, wire it into `coordinator._default_provider()`, add settings.

**Files created:**
- `backend/engine/provider/deepseek.py` — `DeepSeekProvider` class implementing `LLMProvider`.
- `backend/tests/test_engine/test_deepseek_provider.py` — unit tests using a mock HTTP transport (`httpx.MockTransport`), no real API calls.

**Files modified:**
- `backend/engine/coordinator.py` — add `if name == "deepseek": return DeepSeekProvider(...)` branch in `_default_provider()`. No other change.
- `backend/config/settings.py` — add `LLM_TIMEOUT_CONNECT`, `LLM_TIMEOUT_READ`, `LLM_MAX_RETRIES`, `LLM_TEMPERATURE`.
- `backend/.env.example` — document the new env vars.

**Verification:**
- All Sprint 2 tests still pass (MockProvider path unchanged).
- `DeepSeekProvider` unit tests pass with mocked HTTP (tests every error path: 401, 429, 500, timeout, malformed body, success).
- Manual: set `LLM_PROVIDER=deepseek` + valid API key, run `verify_api_e2e.py`, confirm a real LLM response comes back and passes validation.

**Exit criteria:**
- `DeepSeekProvider` implements the full error mapping table from §2.
- Retries work (verified with mocked 500-then-200 sequence).
- The existing `hope_engine` singleton correctly picks DeepSeek when configured.
- No Sprint 2 test regresses.

---

### Phase 3.2 — Conversation State Manager (pure, no engine wiring yet)

**Scope:** Create `engine/state/manager.py` with `StateManager` and `ConversationState`. Do not wire it into the coordinator yet — it must be testable in isolation.

**Files created:**
- `backend/engine/state/__init__.py`
- `backend/engine/state/manager.py` — `StateManager` class, `ConversationState` dataclass, the 7 stage constants, and the rule-based `assess()` method.
- `backend/tests/test_engine/test_state_manager.py` — unit tests for each stage's classification rule, crisis override, turn-count thresholds, and statelessness.

**Files modified:** None. (The StateManager is not yet called by anything.)

**Verification:**
- Each of the 7 stages has at least one test case that produces it.
- Crisis override is tested: a crisis message in any stage produces `SAFETY`.
- Statelessness is tested: calling `assess()` twice with the same inputs produces the same result (no internal state mutation).
- `ConversationState` is frozen — mutation raises `FrozenInstanceError`.

**Exit criteria:**
- `StateManager.assess(message, history) → ConversationState` works for all 7 stages.
- Crisis detection (keyword/regex) catches the curated crisis vocabulary.
- The module has zero dependencies on the database, sessions, or ConversationService.

---

### Phase 3.3 — Strategy Selector (depends on state object shape, not on StateManager)

**Scope:** Create `engine/strategy/selector.py` with `StrategySelector` and `Strategy`.

**Files created:**
- `backend/engine/strategy/__init__.py`
- `backend/engine/strategy/selector.py` — `StrategySelector` class, `Strategy` dataclass, the 5 strategies + SAFETY, and the deterministic `select()` method.
- `backend/tests/test_engine/test_strategy_selector.py` — unit tests for each state → strategy mapping, the `UNDERSTANDING` → `EXPLORATION`/`CLARIFICATION` split, and SAFETY override.

**Files modified:** None. (Not yet wired into the coordinator.)

**Verification:**
- Each of the 7 states produces the expected strategy (or one of the expected strategies for `UNDERSTANDING`).
- `is_vague` heuristic is tested with concrete examples.
- SAFETY strategy has the highest priority and overrides everything.
- `Strategy.guidance` is a non-empty string for every strategy.

**Exit criteria:**
- `StrategySelector.select(state, message) → Strategy` works for all states.
- The SAFETY strategy's guidance includes "不要诊断" and "建议寻求支持".
- The module depends only on `ConversationState` (a dataclass), not on `StateManager` itself.

---

### Phase 3.4 — Prompt Builder integration (modify PromptBuilder to accept state + strategy)

**Scope:** Extend `PromptBuilder.build()` to optionally accept `state` and `strategy`, and inject their guidance into the system prompt.

**Files modified:**
- `backend/engine/prompt/builder.py` — `build()` gains two optional keyword params: `state: ConversationState | None = None`, `strategy: Strategy | None = None`. When provided, their guidance is appended to the system prompt (after identity + principles, before history). When `None`, behavior is identical to Sprint 2 (backward compatible).
- `backend/tests/test_engine/test_prompt_builder.py` — add tests for the enriched system prompt: state context present, strategy guidance present, both absent (Sprint 2 compatibility), ordering correct.

**Verification:**
- Existing Sprint 2 PromptBuilder tests pass unchanged (they call `build(message, history)` without state/strategy — the new params default to `None`).
- New tests confirm that when `state` and `strategy` are provided, the system message contains the stage name and the strategy guidance.
- The system message remains a single `{"role": "system", "content": ...}` entry at index 0 (not split into multiple system messages — keeps it simple for the provider).

**Exit criteria:**
- `build(message, history)` (no state/strategy) produces the exact same output as Sprint 2.
- `build(message, history, state=..., strategy=...)` produces a system prompt that includes identity + principles + state context + strategy guidance, in that order.
- No other module is affected.

---

### Phase 3.5 — Coordinator wiring (connect state → strategy → prompt → provider → validator)

**Scope:** Modify `HopeEngine.generate()` to call `StateManager.assess()` and `StrategySelector.select()` before building the prompt, and pass the results to `PromptBuilder.build()`.

**Files modified:**
- `backend/engine/coordinator.py` — `HopeEngine.__init__()` gains `state_manager` and `strategy_selector` optional params (defaulting to new instances). `generate()` calls them before `PromptBuilder.build()`. The `_PROVIDER_FAILURE_FALLBACK` path is unchanged.
- `backend/tests/test_engine/test_hope_engine.py` — add tests verifying that state/strategy are computed and passed through. Existing Sprint 2 HopeEngine tests must still pass (they use MockProvider, which ignores the enriched prompt).

**Verification:**
- Sprint 2's 60 tests all pass (the enriched prompt does not affect MockProvider's behavior).
- New tests confirm that `generate()` produces a `ConversationState` and `Strategy` internally (verified by injecting fake StateManager/StrategySelector and asserting they were called).
- With `LLM_PROVIDER=deepseek`, a real conversation produces state-aware, strategy-shaped responses.

**Exit criteria:**
- `HopeEngine.generate(message, history) → str` signature is unchanged.
- ConversationService is unchanged.
- The full pipeline runs: StateManager → StrategySelector → PromptBuilder → Provider → Validator.
- Both `mock` and `deepseek` providers work end-to-end.

---

### Phase 3.6 — Tests and validation

**Scope:** End-to-end validation, regression testing, and documentation.

**Activities:**
- Run the full test suite: `python -m pytest tests/ -v`. All Sprint 2 tests must pass. All new Sprint 3 tests must pass.
- Run `verify_api_e2e.py` with `LLM_PROVIDER=mock` — confirm Sprint 2 behavior is preserved.
- Run `verify_api_e2e.py` with `LLM_PROVIDER=deepseek` — confirm real LLM responses are generated and pass validation.
- Conduct manual conversation testing across all 7 stages: craft inputs that trigger each stage, verify the response reflects the expected strategy.
- Test failure modes: invalid API key, network down, malformed response — confirm the user always receives a warm fallback.
- Create `docs/sprints/SPRINT_03_VALIDATION.md` documenting the test results.
- Update `docs/sprints/SPRINT_03_CONTEXT_SUMMARY.md` (to be created during this phase) as the handoff document for Sprint 4.

**Exit criteria:**
- All tests green.
- E2E with `mock` produces Sprint 2-identical behavior.
- E2E with `deepseek` produces real, reflective, state-aware responses.
- All failure modes return the fallback string, never an error.
- Validation report written.

---

### Phase dependency graph

```
Phase 3.1 (DeepSeek)  ────────────────────────────┐
                                                   │
Phase 3.2 (State Manager) ─────────────┐           │
                                        │           │
Phase 3.3 (Strategy Selector) ◄─────────┘           │
                                        │           │
Phase 3.4 (Prompt Builder) ◄────────────┘           │
                                        │           │
Phase 3.5 (Coordinator wiring) ◄────────┘           │
                                        │           │
                                        ▼           ▼
Phase 3.6 (Tests + validation) ◄─────────────────────┘
```

Phases 3.1, 3.2, and 3.3 are **independent** and can be developed in parallel (3.3 depends only on the *shape* of `ConversationState`, not on the StateManager implementation — a stub dataclass is enough to unblock it). Phases 3.4 and 3.5 are sequential. Phase 3.6 is last.

### What is explicitly NOT in this plan

- No streaming.
- No database.
- No Memory System, Reflection Engine, or Growth Mirror.
- No authentication or rate limiting.
- No multi-provider runtime switching.
- No token-budget summarization.
- No LLM-based state classification.
- No emotion classifier or theme extractor (Sprint 3 uses keywords/heuristics only).
- No ResponseValidator upgrades (Sprint 3 keeps Sprint 2's minimal validator).
- No frontend changes.

Each of these is a separate sprint. Do not bundle them into Sprint 3.

---

## Appendix: File inventory after Sprint 3

```
backend/
├── engine/
│   ├── __init__.py               (unchanged — exports HopeEngine, hope_engine)
│   ├── coordinator.py            (MODIFIED — wires in state_manager, strategy_selector)
│   ├── persona/                  (unchanged)
│   ├── prompt/
│   │   ├── __init__.py           (unchanged)
│   │   └── builder.py            (MODIFIED — build() accepts optional state + strategy)
│   ├── provider/
│   │   ├── __init__.py           (MODIFIED — export DeepSeekProvider)
│   │   ├── base.py               (unchanged)
│   │   ├── mock.py               (unchanged)
│   │   └── deepseek.py           (NEW — DeepSeekProvider)
│   ├── validator/                (unchanged)
│   ├── state/                    (NEW PACKAGE)
│   │   ├── __init__.py
│   │   └── manager.py            (NEW — StateManager + ConversationState)
│   └── strategy/                 (NEW PACKAGE)
│       ├── __init__.py
│       └── selector.py           (NEW — StrategySelector + Strategy)
├── config/
│   └── settings.py               (MODIFIED — +4 LLM_* timeout/retry/temp settings)
├── services/
│   └── conversation_service.py   (unchanged)
├── tests/
│   └── test_engine/
│       ├── test_persona_manager.py       (unchanged)
│       ├── test_prompt_builder.py        (MODIFIED — +state/strategy tests)
│       ├── test_mock_provider.py         (unchanged)
│       ├── test_response_validator.py    (unchanged)
│       ├── test_hope_engine.py           (MODIFIED — +state/strategy wiring tests)
│       ├── test_deepseek_provider.py     (NEW)
│       ├── test_state_manager.py         (NEW)
│       └── test_strategy_selector.py     (NEW)
└── .env.example                  (MODIFIED — +DeepSeek env vars)
```

**New files: 7. Modified files: 6. Unchanged files: everything else.** The blast radius of Sprint 3 is small and contained — exactly what the Sprint 2 abstraction was designed to enable.

---

*End of Sprint 3 Design Document. This is a design document only — no code has been written. The implementing engineer should treat this as the spec: build to it, and if the design proves wrong during implementation, update this document before changing the code.*
