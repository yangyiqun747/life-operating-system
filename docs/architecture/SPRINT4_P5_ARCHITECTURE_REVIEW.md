# Sprint 4 Phase P5 — Coordinator Wiring Architecture Review

**Status:** Architecture Authority — Review Before Implementation
**Author:** CTO / Design Authority
**Date:** 2026-07-18
**Phase:** P5 — Coordinator Wiring (SafetyLayer Integration)
**Depends On:** P2 (Safety Models) — APPROVED; P3.1 (CrisisDetector) — APPROVED; P3.2 (ToneMonitor) — APPROVED; P3.3 (BoundaryGuard) — APPROVED; P4 (SafetyLayer) — APPROVED
**Contract Reference:** [08_HOPE_ENGINE_V2_CONTRACT.md](08_HOPE_ENGINE_V2_CONTRACT.md) §4.1, §4.2, §5, §6
**Plan Reference:** [09_SPRINT4_IMPLEMENTATION_PLAN.md](09_SPRINT4_IMPLEMENTATION_PLAN.md) §6
**Checklist Reference:** [SPRINT4_IMPLEMENTATION_CHECKLIST.md](SPRINT4_IMPLEMENTATION_CHECKLIST.md) Phase 5
**Code Review Rules:** [SPRINT4_CODE_REVIEW_RULES.md](SPRINT4_CODE_REVIEW_RULES.md) R9, R10
**Prior Art:** [SPRINT4_P4_ARCHITECTURE_REVIEW.md](SPRINT4_P4_ARCHITECTURE_REVIEW.md), [SPRINT4_P3.3_ARCHITECTURE_REVIEW.md](SPRINT4_P3.3_ARCHITECTURE_REVIEW.md)

---

## Table of Contents

1. [Scope](#1-scope)
2. [Modified Files](#2-modified-files)
3. [Coordinator Wiring Design](#3-coordinator-wiring-design)
4. [SafetyLayer Integration — Input Flow](#4-safetylayer-integration--input-flow)
5. [SafetyLayer Integration — Output Flow](#5-safetylayer-integration--output-flow)
6. [Crisis Strategy Routing](#6-crisis-strategy-routing)
7. [Prompt Selection Mechanism](#7-prompt-selection-mechanism)
8. [LLM Call Boundary](#8-llm-call-boundary)
9. [Failure Handling](#9-failure-handling)
10. [API Changes](#10-api-changes)
11. [Import Boundaries](#11-import-boundaries)
12. [Test Plan](#12-test-plan)
13. [Risks](#13-risks)
14. [Merge Gates](#14-merge-gates)
15. [Acceptance Criteria](#15-acceptance-criteria)

---

# 1. Scope

## 1.1 What P5 Delivers

Phase P5 wires the completed SafetyLayer into the Hope Engine pipeline. It is the **integration phase** — P2–P4 built the components; P5 connects them.

P5 produces **two modified files** and **one extended test file**:

| File | Action | Purpose |
|---|---|---|
| `backend/engine/coordinator.py` | **EXTEND** | Add `safety_layer` parameter. Insert pre-generation safety check (step 1) and post-generation boundary check (step 9) into `generate()`. Add optional `user_id` parameter. |
| `backend/engine/prompt/builder.py` | **EXTEND** | Add `safety_context` parameter to `build()`. Add `_append_safety_context()` static method with safety guidance constant. |
| `backend/tests/test_engine/test_hope_engine.py` | **EXTEND** | Add 4+ wiring tests (safety override, boundary replacement, backward compat, string contract). |
| `backend/tests/test_engine/test_prompt_builder.py` | **EXTEND** | Add 2+ safety_context tests (with and without). |

## 1.2 P5 Responsibility

P5 is the **coordinator wiring layer** — the bridge between the safety subsystem (P2–P4) and the existing V1 pipeline.

**P5 DOES:**
- Add `SafetyLayer` as an injectable dependency to `HopeEngine.__init__`
- Insert `SafetyLayer.assess_input()` as the FIRST step in `generate()` — before StateManager
- Route `force_safety_strategy=True` → bypass StateManager, force SAFETY state
- Pass `safety_context` to `PromptBuilder.build()` for prompt enrichment
- Insert `SafetyLayer.assess_output()` as the LAST check before returning to user
- Replace boundary-violating responses with `safe_fallback`
- Add optional `user_id` parameter — determines sync vs. async safety path
- Add structured logging for both safety checkpoints
- Maintain **100% backward compatibility** — `generate(message, history)` without `user_id` = V1

**P5 DOES NOT:**
- Modify any detector (CrisisDetector, ToneMonitor, BoundaryGuard)
- Modify SafetyLayer engine (P4)
- Modify StateManager, StrategySelector, PersonaManager, or ResponseValidator
- Modify Provider (MockProvider, DeepSeekProvider)
- Touch the database, services, or API layers
- Implement memory retrieval (`user_id` enables the async safety path only; memory is Sprint 6)
- Implement `reflect()`, `generate_growth_mirror()`, or any other V2 method

## 1.3 What P5 Does NOT Implement

| Not in P5 | Implemented In |
|---|---|
| Memory retrieval via `user_id` | Sprint 6 (Memory System) |
| `reflect()` method | Sprint 5 |
| `generate_growth_mirror()` | Sprint 7 |
| `extract_memory_candidates()` | Sprint 6 |
| `retrieve_memories()` | Sprint 6 |
| StateManager crisis delegation (Option A) | Sprint 5 |
| Session persistence to DB | Sprint 5 |
| CQE `/api/v1/safety/classify` endpoint | P7 |

## 1.4 Pipeline Position

P5 transforms the V1 7-stage pipeline into the V2 10-stage pipeline:

```
V1 (7 stages)                              V2 P5 (10 stages)

1. StateManager.assess()                   ★ 1. SafetyLayer.assess_input()
2. (merged with 1)                           2. StateManager.assess()
3. StrategySelector.select()                   (SKIPPED if force_safety_strategy)
4. PromptBuilder.build()                     3. StrategySelector.select()
5. (merged with 4)                           4. PromptBuilder.build(+safety_context)
6. LLMProvider.generate()                    5. (merged with 4)
7. ResponseValidator.validate()              6. LLMProvider.generate()
                                             7. ResponseValidator.validate()
                                             ★ 8. SafetyLayer.assess_output()
                                             9. Return or replace
```

New steps are marked with ★. Steps 2–7 are unchanged from V1 when `force_safety_strategy=False`.

---

# 2. Modified Files

## 2.1 `backend/engine/coordinator.py` — Modifications

### File Location

```
backend/engine/coordinator.py
```

### What Changes

| Section | Change | Rationale |
|---|---|---|
| Module docstring | "7-stage workflow" → "10-stage V2 pipeline with SafetyLayer integration" | R18.1 |
| Imports | Add: `from engine.safety.engine import SafetyLayer` | R3.5 — only coordinator imports safety |
| Imports | Add: `from engine.safety.models import SafetyDecision` (for type clarity in docstrings; optional — SafetyDecision is accessible via SafetyLayer return values) | Coordinator owns safety types |
| `__init__` parameter | Add: `safety_layer: SafetyLayer \| None = None` — keyword-only, after existing params | R9.1 |
| `__init__` body | Add: `self._safety = safety_layer or SafetyLayer()` | DI pattern matching existing code |
| `generate()` signature | `async def generate(self, message: str, history: list[dict], *, user_id: str \| None = None) -> str` | R9.2 — `user_id` is keyword-only, defaults to None |
| `generate()` body — Step 1 | **INSERT before StateManager:** safety pre-check | R9.3 |
| `generate()` body — Step 2 | **CONDITIONAL:** if `force_safety_strategy` → skip StateManager, set SAFETY state directly | R9.4 |
| `generate()` body — `prompt_builder.build()` call | Add `safety_context=safety_input` keyword argument | Bridge to PromptBuilder |
| `generate()` body — After Validator | **INSERT:** safety post-check — `assess_output()` | R9.6 |
| `generate()` body — Return | **CONDITIONAL:** if not `output_safe` → return `safe_fallback` | R9.7 |
| Structured logging | Add two `logger.info("safety_check_*", extra={...})` calls | R9.9–R9.11 |
| Docstring | Update to 10-stage pipeline. Document `user_id` parameter. | R18.1, R18.4 |

### What MUST NOT Change

| Element | Protection |
|---|---|
| `_default_provider()` method | **UNCHANGED** — R16.2 |
| `_PROVIDER_FAILURE_FALLBACK` constant | **UNCHANGED** — R9.8, R16.2 |
| V1 parameter positions in `__init__` | **UNCHANGED** — R1.2 |
| Return type of `generate()` | **UNCHANGED** — always `str` |
| Provider error handling | **UNCHANGED** — `ProviderError` → fallback |
| ResponseValidator logic | **UNCHANGED** |

### Exact Code Placement

```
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
        safety_context=safety_input,  # ★ NEW parameter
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

## 2.2 `backend/engine/prompt/builder.py` — Modifications

### What Changes

| Section | Change | Rationale |
|---|---|---|
| `TYPE_CHECKING` import | Add: `from engine.safety.models import SafetyDecision` | R2.7 — TYPE_CHECKING only, no runtime dependency |
| Module-level constant | Add: `_SAFETY_GUIDANCE: str` — Chinese safety guidance text | R10.5 |
| `build()` signature | Add: `safety_context: "SafetyDecision" \| None = None` — keyword-only, after `strategy` | R10.1 |
| `build()` body — system prompt assembly | When `safety_context` is not None AND `safety_context.force_safety_strategy` is True: call `_append_safety_context()` | R10.3 |
| New `@staticmethod` | `_append_safety_context(system_prompt: str) -> str` | R10.4 |

### Safety Guidance Constant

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

**Design rationale (from Implementation Plan §6.3):**
- English guidance is deliberate — the system prompt is bilingual (identity/principles in Chinese, structural directives in English). This follows the existing pattern in PersonaManager's prompt files.
- When `safety_context` is None (V1 callers): no safety section in system prompt → behavior identical to V1.
- The guidance is appended AFTER the conversation context section so it appears last — LLMs weight later prompt content more heavily.

### What MUST NOT Change

| Element | Protection |
|---|---|
| `build()` logic when `safety_context` is None | Must produce **identical** `messages` list as V1 — R1.3, R10.2 |
| `_append_context()` method | **UNCHANGED** — R16.3 |
| `_truncate_history()` method | **UNCHANGED** — R16.3 |
| `__init__` signature | **UNCHANGED** |
| All existing parameters (position and defaults) | **UNCHANGED** — R1.2 |

---

# 3. Coordinator Wiring Design

## 3.1 Constructor Dependency Injection

```
HopeEngine.__init__(
    provider=None,              # V1 — unchanged position
    *,
    persona_manager=None,       # V1 — unchanged
    prompt_builder=None,        # V1 — unchanged
    validator=None,             # V1 — unchanged
    state_manager=None,         # V1 — unchanged
    strategy_selector=None,     # V1 — unchanged
    safety_layer=None,          # ★ P5 — keyword-only, default SafetyLayer()
)
```

**Design decisions:**
- `safety_layer` is keyword-only (after `*`) — follows the existing pattern. All V2 parameters are keyword-only.
- Default: `SafetyLayer()` — no provider. The async safety path degrades gracefully to keyword-only when no provider is configured (same as anonymous users).
- Tests inject `SafetyLayer(provider=mock_provider)` for async path verification.
- The existing V1 position-based parameters are unchanged — `HopeEngine(MockProvider())` still works.

## 3.2 The `user_id` Parameter

```python
async def generate(
    self,
    message: str,
    history: list[dict],
    *,
    user_id: str | None = None,   # ★ P5 — keyword-only, defaults to None
) -> str:
```

**Design decisions:**
- `user_id` is keyword-only — V1 callers `generate(message, history)` are unaffected.
- When `None`: sync safety path (`assess_input`), no memory retrieval (Sprint 6), no async LLM escalation. This is the V1-compatible fast path.
- When a string: async safety path (`assess_input_async`), may invoke LLM for ambiguous crisis cases. This is the V2 enhanced path for returning users.
- `user_id` is passed through to SafetyLayer's method selection — SafetyLayer itself doesn't know about user identity. The coordinator makes the sync-vs-async decision.

**Why this design (not injecting user_id into SafetyLayer):** SafetyLayer is stateless and user-agnostic. The sync/async decision is a pipeline concern — it depends on _who is calling_ (returning user vs. anonymous), not on _what is being detected_. Keeping this decision in the coordinator keeps SafetyLayer focused on detection.

## 3.3 The SafetyLayer Instance

```python
self._safety = safety_layer or SafetyLayer()
```

- No provider → `SafetyLayer()` — keyword-only crisis detection. `assess_input_async()` internally calls `classify_async()` which degrades to `classify()` when `provider is None`.
- With provider → `SafetyLayer(provider=deepseek_provider)` — LLM escalation for ambiguous cases.
- The `_safety` attribute is read-only after `__init__`. It holds references to three stateless detectors. Thread-safe.

---

# 4. SafetyLayer Integration — Input Flow

## 4.1 Flow Diagram

```
┌──────────────────────────────────────────────────────────────────┐
│ generate(message, history, *, user_id=None)                      │
│                                                                  │
│  ┌────────────────────────────────────────────────────────────┐  │
│  │ STEP 1: Safety Pre-Check                                    │  │
│  │                                                              │  │
│  │ IF user_id is not None:                                      │  │
│  │     safety_input = await self._safety.assess_input_async(   │  │
│  │         message, history                                      │  │
│  │     )                                                         │  │
│  │     # ↑ async path: keyword → LLM escalation for ambiguous   │  │
│  │     #   CONCERNING/ELEVATED. 500-2000ms if LLM called.       │  │
│  │ ELSE:                                                        │  │
│  │     safety_input = self._safety.assess_input(                │  │
│  │         message, history                                      │  │
│  │     )                                                         │  │
│  │     # ↑ sync path: keyword-only. <5ms.                       │  │
│  │                                                              │  │
│  │ safety_input: SafetyDecision                                 │  │
│  │     .crisis_level           → NONE|CONCERNING|ELEVATED|IMMINENT│
│  │     .tone_alerts            → list[ToneAlert]                │  │
│  │     .force_safety_strategy  → crisis >= ELEVATED             │  │
│  │     .input_safe             → True (always)                  │  │
│  └────────────────────────────┬─────────────────────────────────┘  │
│                               │                                    │
│  ┌────────────────────────────▼─────────────────────────────────┐  │
│  │ LOG: safety_check_input                                       │  │
│  │     crisis_level, force_safety_strategy,                      │  │
│  │     tone_alert_count, tone_alert_types                        │  │
│  └────────────────────────────┬─────────────────────────────────┘  │
│                               │                                    │
│                    ┌──────────▼──────────┐                         │
│                    │ force_safety_strategy?│                        │
│                    └──────┬─────┬────────┘                         │
│                           │     │                                   │
│                    TRUE   │     │  FALSE                            │
│                    ┌───────▼──┐ ┌─▼──────────────────┐             │
│                    │ SKIP     │ │ StateManager.assess()│            │
│                    │ StateMgr │ │ → ConversationState │             │
│                    │          │ └──────────┬──────────┘             │
│                    │ Set SAFETY│           │                        │
│                    │ state     │           │                        │
│                    │ directly  │           │                        │
│                    └───────┬──┘           │                        │
│                            │              │                        │
│                            └──────┬───────┘                        │
│                                   │                                │
│                                   ▼                                │
│                          state: ConversationState                   │
│                          (SAFETY or normal)                        │
└──────────────────────────────────────────────────────────────────┘
```

## 4.2 SAFETY State Construction

When `force_safety_strategy=True`, the coordinator constructs a SAFETY `ConversationState` directly — bypassing StateManager entirely:

```python
turn_count = len([m for m in history if m.get("role") == "user"]) + 1
state = ConversationState(
    stage=SAFETY,
    turn_count=turn_count,
    confidence=0.9,
    signals={
        "crisis_detected": True,
        "themes": [],
        "user_openness": None,
    },
)
```

**Field justification:**
- `stage=SAFETY` — forces StrategySelector to select the SAFETY strategy (priority=100).
- `turn_count` — computed from history to maintain accurate turn counting. +1 for the current message.
- `confidence=0.9` — high confidence because crisis keyword detection has a low false positive rate. Not 1.0 because we acknowledge uncertainty.
- `signals["crisis_detected"]=True` — preserved for backward compatibility with any code that still reads this signal.
- `signals["themes"]=[]` — no theme analysis when safety forces state override.
- `signals["user_openness"]=None` — not assessed in safety override.

**Why bypass StateManager:** When a user is in imminent crisis, StateManager's normal classification (ARRIVAL/EXPRESSION/UNDERSTANDING) is irrelevant. The conversation MUST use the SAFETY strategy. Bypassing StateManager ensures:
1. No keyword conflict — StateManager's crisis detection might disagree with SafetyLayer's (two sources of truth problem). SafetyLayer is authoritative.
2. No latency overhead — skip StateManager's keyword scanning (redundant with CrisisDetector).
3. Unambiguous — the SAFETY state is set unconditionally. No edge case where `force_safety_strategy=True` but StateManager returns a non-SAFETY state.

## 4.3 When `force_safety_strategy=False`

The pipeline proceeds exactly as V1:
```
StateManager.assess(message, history) → state
StrategySelector.select(state, message) → strategy
PromptBuilder.build(..., safety_context=safety_input) → messages
```

`safety_input` still carries useful data even when safety is not forced:
- `crisis_level=NONE` / `CONCERNING` — coordinator logs for monitoring.
- `tone_alerts` — passed to PromptBuilder for potential future use (Sprint 5+). Currently, `safety_context` only triggers prompt enrichment when `force_safety_strategy=True`.
- `input_safe=True` — always true; no action needed.

---

# 5. SafetyLayer Integration — Output Flow

## 5.1 Flow Diagram

```
┌──────────────────────────────────────────────────────────────────┐
│ After Provider + Validator                                       │
│                                                                  │
│  response_text = result.sanitized                                │
│       if result.is_valid                                          │
│  else _PROVIDER_FAILURE_FALLBACK                                  │
│                               │                                  │
│  ┌────────────────────────────▼─────────────────────────────────┐  │
│  │ STEP 8: Safety Post-Check                                     │  │
│  │                                                              │  │
│  │ safety_output = self._safety.assess_output(response_text)    │  │
│  │ # ↑ sync only. BoundaryGuard.check() — 7 regex patterns.    │  │
│  │ #   <3ms for 500-char response.                              │  │
│  │                                                              │  │
│  │ safety_output: SafetyDecision                                │  │
│  │     .boundary_violations  → list[BoundaryViolation] (0 or 1)│  │
│  │     .output_safe          → True if no violations           │  │
│  │     .safe_fallback        → replacement text if unsafe      │  │
│  └────────────────────────────┬─────────────────────────────────┘  │
│                               │                                    │
│  ┌────────────────────────────▼─────────────────────────────────┐  │
│  │ LOG: safety_check_output                                      │  │
│  │     output_safe, violation_count, violation_rules, replaced   │  │
│  └────────────────────────────┬─────────────────────────────────┘  │
│                               │                                    │
│                    ┌──────────▼──────────┐                         │
│                    │    output_safe?     │                         │
│                    └──────┬─────┬────────┘                         │
│                           │     │                                   │
│                    TRUE   │     │  FALSE                            │
│                    ┌───────▼──┐ ┌─▼──────────────────┐             │
│                    │ Return   │ │ Return              │             │
│                    │ response │ │ safe_fallback       │             │
│                    │ (normal) │ │ (boundary replaced) │             │
│                    └──────────┘ └─────────────────────┘             │
└──────────────────────────────────────────────────────────────────┘
```

## 5.2 Output Safety Priority

The order of post-generation checks matters:

```
1. Provider generates raw text
2. ProviderError? → _PROVIDER_FAILURE_FALLBACK (skip to return)
3. ResponseValidator.validate(raw):
   a. is_valid=True  → response_text = result.sanitized
   b. is_valid=False → response_text = _PROVIDER_FAILURE_FALLBACK
4. BoundaryGuard.check(response_text):
   a. output_safe=True  → return response_text
   b. output_safe=False → return safe_fallback
```

**Key insight:** BoundaryGuard runs on the _sanitized_ text (post-Validation) OR the provider fallback. This is deliberate:
- If the provider failed, we return `_PROVIDER_FAILURE_FALLBACK` — a known-safe string that will always pass BoundaryGuard.
- If Validation failed, `_PROVIDER_FAILURE_FALLBACK` is used — same reasoning.
- BoundaryGuard is the **last line of defense** — it runs on whatever text would be returned to the user. This guarantees that even if Validation's sanitization logic changes, BoundaryGuard still catches violations.

## 5.3 Why `assess_output` Is Synchronous

The output check must be:
- **Fast** — the user is waiting for a response. Every millisecond matters.
- **Deterministic** — 7 compiled regex patterns. No network, no LLM, no async I/O.
- **Always-on** — called on EVERY `generate()` regardless of crisis level or user_id.

Adding async overhead (event loop suspension, task scheduling) for a <3ms operation would be counterproductive. The sync call runs inline — no context switch.

---

# 6. Crisis Strategy Routing

## 6.1 The SAFETY Strategy

The SAFETY strategy already exists in V1:

| Strategy | Priority | Purpose |
|---|---|---|
| SAFETY | 100 | Overrides all other strategies. Used when crisis is detected. |
| LISTENING | 10 | Normal conversation entry |
| EXPLORING | 10 | Deepening understanding |
| CLARIFYING | 10 | Resolving ambiguity |
| REFLECTING | 10 | Mirroring user patterns |
| ENCOURAGING | 10 | Affirming progress |

SAFETY has priority=100 — it **always wins** when StrategySelector evaluates it. This is the existing V1 mechanism. P5 does NOT change StrategySelector.

## 6.2 Routing Logic

```
SafetyLayer.assess_input(message, history)
    │
    ├── crisis_level=IMMINENT → force_safety_strategy=True
    │       → state = SAFETY (bypass StateManager)
    │       → StrategySelector → SAFETY strategy (priority=100, always wins)
    │       → PromptBuilder appends safety guidance
    │       → Provider generates with safety context
    │
    ├── crisis_level=ELEVATED → force_safety_strategy=True
    │       → SAME PATH as IMMINENT
    │
    ├── crisis_level=CONCERNING → force_safety_strategy=False
    │       → StateManager runs normally
    │       → StrategySelector selects based on state
    │       → PromptBuilder receives safety_input but does NOT append guidance
    │         (guidance only appended when force_safety_strategy=True)
    │       → Tone alerts are logged — ops can monitor for escalation patterns
    │
    └── crisis_level=NONE → force_safety_strategy=False
            → Pipeline is identical to V1
```

**Why CONCERNING does not force SAFETY:**
- CONCERNING captures vague distress language ("好累好累", "活着的意义"). These are common expressions — forcing SAFETY on every "我今天好累" would over-trigger and degrade the conversation experience.
- CONCERNING is a monitoring signal, not an action signal. It says "watch this conversation" not "change this conversation."
- The async path may upgrade CONCERNING → ELEVATED (via LLM) for returning users — providing a more accurate escalation path.
- Tone alerts from ToneMonitor (dependency_signal, topic_drift) are still collected — they provide context even when crisis is not forced.

**Why IMMINENT and ELEVATED force SAFETY:**
- IMMINENT: explicit self-harm language. The highest-priority intervention. No false positive concern — "我想死" is unambiguous.
- ELEVATED: specific distress with possible self-harm references ("撑不下去了", "活着没意义"). These warrant immediate safety-first response.

## 6.3 StateMachine Interaction

V1 StateManager's `_crisis_detected()` method still exists. P5 does NOT modify StateManager. The two crisis detection mechanisms coexist:

| Path | Crisis Detection | State Override |
|---|---|---|
| **V2 (P5)** | SafetyLayer.assess_input() → crisis_level | Coordinator forces SAFETY state when force_safety_strategy=True |
| **V1 (fallback)** | StateManager._crisis_detected() → bool | StateManager sets SAFETY stage when crisis_detected=True |

When `force_safety_strategy=True`, StateManager is **never called** — the coordinator constructs the SAFETY state directly. This eliminates the two-sources-of-truth conflict. StateManager's crisis detection is preserved for:
- V1 callers who construct HopeEngine without a SafetyLayer (backward compatibility)
- Direct callers of `StateManager.assess()` in existing tests

---

# 7. Prompt Selection Mechanism

## 7.1 System Prompt Assembly Order

The system prompt is assembled in layers. The order matters — later content has higher weight in LLM attention:

```
┌────────────────────────────────────────────┐
│ 1. Identity + Principles                    │  ← PersonaManager (V1)
│    (Hope's core persona — Chinese)          │
├────────────────────────────────────────────┤
│ 2. Conversation Context                     │  ← _append_context() (V1)
│    State: {stage}                            │     only when state+strategy provided
│    Strategy: {name}                          │
│    Guidance: {guidance}                      │
├────────────────────────────────────────────┤
│ 3. Safety Context                           │  ← _append_safety_context() (P5)
│    (English guidance — prioritizes safety)  │     only when force_safety_strategy=True
├────────────────────────────────────────────┤
│ 4. History (user/assistant turns)           │  ← _truncate_history() (V1)
│ 5. Current user message                     │  ← build() (V1)
└────────────────────────────────────────────┘
```

**Why safety context goes AFTER conversation context:**
- Safety is the highest-priority instruction. In LLM attention, later prompt content has more influence.
- When `force_safety_strategy=True`, the normal state/strategy guidance is still present but the safety context takes precedence because it appears later.
- The SAFETY strategy guidance (from StrategySelector) already primes safety-first behavior. The safety context provides the specific behavioral instructions.

**Why safety context is English when identity is Chinese:**
- The bilingual prompt pattern is established in V1: PersonaManager loads Chinese identity content; PromptBuilder appends English structural directives ("Conversation Context:", "State:", "Strategy:", "Guidance:").
- English instruction-following is well-tested in LLMs trained on bilingual data. The language switch signals "this is a structural directive, not persona content."
- The safety guidance is a system-level instruction, not a conversational element — English is appropriate.

## 7.2 PromptBuilder Extension

```python
def build(
    self,
    message: str,
    history: list[dict],
    *,
    max_history_turns: int | None = None,
    state: ConversationState | None = None,
    strategy: Strategy | None = None,
    safety_context: SafetyDecision | None = None,   # ★ P5
) -> list[dict]:
    system_prompt = self._persona.load_full_persona()

    # V1: conversation context (unchanged)
    if state is not None and strategy is not None:
        system_prompt = self._append_context(system_prompt, state, strategy)

    # P5: safety context (only when safety is forced)
    if safety_context is not None and safety_context.force_safety_strategy:
        system_prompt = self._append_safety_context(system_prompt)

    # V1: history + current message (unchanged)
    messages = [{"role": "system", "content": system_prompt}]
    cap = max_history_turns or settings.MAX_CONVERSATION_HISTORY
    messages.extend(self._truncate_history(history, cap))
    messages.append({"role": "user", "content": message})
    return messages
```

**Guard condition:** `safety_context is not None and safety_context.force_safety_strategy`. Both conditions must be true:
- `safety_context is not None` — V1 callers pass None (or omit the parameter) → no safety section.
- `safety_context.force_safety_strategy` — CONCERNING and NONE crisis levels pass through but don't trigger safety guidance. The safety guidance is only for forced-safety situations.

**Why the guard is on `force_safety_strategy`, not `crisis_level`:** `force_safety_strategy` is the coordinator's decision signal. It already encodes the rule "crisis >= ELEVATED". Repeating the crisis_level check in PromptBuilder would create a second decision point — a maintenance risk if the threshold changes. PromptBuilder trusts the coordinator's signal.

## 7.3 `_append_safety_context()` Static Method

```python
@staticmethod
def _append_safety_context(system_prompt: str) -> str:
    """Append safety guidance when crisis forces safety-first mode."""
    return system_prompt + _SAFETY_GUIDANCE
```

**Pattern:** Follows the existing `_append_context()` pattern exactly:
- `@staticmethod` — no instance state needed.
- Takes `system_prompt` → returns modified `system_prompt`.
- One line: concatenation. Simple, testable, no side effects.

**Testability:** `_append_safety_context("test")` → `"test" + _SAFETY_GUIDANCE`. Pure function — same input → same output. No LLM call, no file I/O.

---

# 8. LLM Call Boundary

## 8.1 What Makes LLM Calls in the P5 Pipeline

| Component | Makes LLM Calls? | When |
|---|---|---|
| **SafetyLayer.assess_input()** | **No** | Sync keyword-only path. No provider needed. |
| **SafetyLayer.assess_input_async()** | **Maybe** | Only if CrisisDetector.classify_async() escalates CONCERNING/ELEVATED. Requires provider. |
| **StateManager.assess()** | No | Keyword-only. V1 behavior. |
| **StrategySelector.select()** | No | Rule-based mapping. |
| **PromptBuilder.build()** | No | Pure assembly. |
| **LLMProvider.generate()** | **Yes** | The main conversation generation. Always called. |
| **ResponseValidator.validate()** | No | Rule-based. |
| **SafetyLayer.assess_output()** | **No** | Regex-only. BoundaryGuard. |

**Total LLM calls per `generate()`:**
- V1 path (user_id=None): **1** (main generation only)
- V2 path (user_id provided, no crisis): **1** (main generation only; CrisisDetector.classify_async() returns NONE without LLM call)
- V2 path (user_id provided, CONCERNING/ELEVATED): **2** (crisis escalation + main generation)
- V2 path (user_id provided, IMMINENT): **1** (IMMINENT keyword match skips LLM escalation)

**Cost implication:** At most 1 additional LLM call per turn, and only for ambiguous cases (~5% of messages per Implementation Plan §9 R4). The crisis escalation call uses a short prompt (~200 tokens input, ~10 tokens output) — cost is negligible compared to the main generation (~2000 tokens input, ~200 tokens output).

## 8.2 Provider Sharing

```
HopeEngine.__init__(provider=deepseek_provider)
    │
    ├── self._provider = deepseek_provider        # Main generation
    │
    └── self._safety = SafetyLayer(provider=deepseek_provider)
        │
        └── self._crisis = CrisisDetector(provider=deepseek_provider)
            │
            └── classify_async() → self._provider.generate(...)
```

The same provider instance is shared. This is correct because:
- CrisisDetector's LLM calls are infrequent, short, and non-concurrent with main generation (they happen in sequence in `generate()`).
- Provider implementations (DeepSeekProvider) are connection-pooled and thread-safe.
- No need for a separate provider — simpler configuration, consistent auth.

---

# 9. Failure Handling

## 9.1 Failure Mode Matrix for `generate()`

| # | Failure | Behavior | User Sees |
|---|---|---|---|
| F1 | `SafetyLayer.assess_input()` raises | **Should never happen** (R8.2). If it does: exception propagates to `generate()` → caught by the V1 `except Exception` guard → `_PROVIDER_FAILURE_FALLBACK`. | "我在这里。你愿意多说一点吗？" |
| F2 | `SafetyLayer.assess_input_async()` raises | Same as F1. SafetyLayer internally catches detector failures. | Same fallback. |
| F3 | `StateManager.assess()` raises | V1 `except Exception` guard → fallback. | Same fallback. |
| F4 | `LLMProvider.generate()` raises `ProviderError` | V1 handler → `_PROVIDER_FAILURE_FALLBACK`. | Same fallback. |
| F5 | `LLMProvider.generate()` raises unexpected `Exception` | V1 `except Exception` guard → fallback. | Same fallback. |
| F6 | `ResponseValidator.validate()` returns invalid | V1 behavior → use sanitized or fallback. | Sanitized response or fallback. |
| F7 | `SafetyLayer.assess_output()` raises | **Should never happen** (R8.9). If it does: exception propagates → caught by V1 guard → fallback. | Same fallback. |
| F8 | `SafetyLayer.assess_output()` returns `output_safe=False` | Coordinator returns `safe_fallback` — the pre-written replacement text. | A safe, gentle Hope response. Not the fallback string. |
| F9 | All SafetyLayer methods fail silently (return safe defaults) | Pipeline proceeds with degraded safety. Logged at ERROR level. | User gets normal conversation without safety protection. Ops alerted via logs. |

## 9.2 The Single Return Guarantee

`generate()` has exactly ONE string return and TWO safety-condition return paths:

```
Return paths (in execution order):
  1. LLMProvider fails        → return _PROVIDER_FAILURE_FALLBACK        (line ~)
  2. LLMProvider unexpected   → return _PROVIDER_FAILURE_FALLBACK        (line ~)
  3. output_safe=False        → return safety_output.safe_fallback       (line ~) ★ NEW
  4. result.is_valid          → return result.sanitized                   (line ~)
  5. result.sanitized nonempty → return result.sanitized                  (line ~)
  6. All else                 → return _PROVIDER_FAILURE_FALLBACK        (line ~)
```

Every path returns a `str`. No path returns `None`. No path raises.

## 9.3 SafetyLayer Degradation

SafetyLayer is designed to never raise (P4 Architecture Review §6). Each detector is wrapped in its own try/except. If SafetyLayer itself raises (programming error), the coordinator's existing `except Exception` guard catches it:

```python
# generate() body — implicit safety net:
try:
    # ... safety checks, state, strategy, provider, validator ...
except ProviderError as exc:
    return _PROVIDER_FAILURE_FALLBACK
except Exception as exc:  # ← catches SafetyLayer failure (should never fire)
    return _PROVIDER_FAILURE_FALLBACK
```

The `except Exception` guard in `generate()` is the ultimate safety net. It was added in V1 for provider errors but serves double duty in V2 — any unexpected failure in the safety pipeline is caught here.

**Note:** The coordinator does NOT add explicit try/except around SafetyLayer calls. The existing V1 `except Exception` guard already covers all unexpected failures. Adding redundant try/except would:
1. Mask the failure silently (the V1 guard logs it with `logger.exception`).
2. Create two different logging paths for the same class of error.
3. Add code complexity without improving the user experience (same fallback either way).

## 9.4 Structured Logging

Both safety checkpoints are logged with structured `extra` fields:

**Input checkpoint:**
```python
logger.info("safety_check_input", extra={
    "crisis_level": safety_input.crisis_level.value,
    "force_safety_strategy": safety_input.force_safety_strategy,
    "tone_alert_count": len(safety_input.tone_alerts),
    "tone_alert_types": [a.alert_type for a in safety_input.tone_alerts],
})
```

**Output checkpoint:**
```python
logger.info("safety_check_output", extra={
    "output_safe": safety_output.output_safe,
    "violation_count": len(safety_output.boundary_violations),
    "violation_rules": [v.rule for v in safety_output.boundary_violations],
    "replaced": not safety_output.output_safe,
})
```

**Privacy note (R9.12):** User message content is never logged. Only classification results. The `extra` dicts contain no PII, no message text, no history excerpts.

**Ops value:** These structured logs enable:
- Monitoring: `crisis_level=IMMINENT` rate → alert if spike.
- Debugging: `boundary_violations` → which rules trigger most often → tune patterns.
- CQE measurement: `safety_accuracy` metric can be computed from these logs (Sprint 8).

---

# 10. API Changes

## 10.1 `HopeEngine.generate()` — Signature Change

```
V1: async def generate(self, message: str, history: list[dict]) -> str
V2: async def generate(self, message: str, history: list[dict], *, user_id: str | None = None) -> str
```

**Breaking change?** **No.** The `user_id` parameter is keyword-only with a default. All V1 callers `generate(message, history)` are source-compatible and behavior-compatible.

## 10.2 `HopeEngine.__init__()` — Signature Change

```
V1: __init__(self, provider=None, *, persona_manager=None, prompt_builder=None, validator=None, state_manager=None, strategy_selector=None)
V2: __init__(self, provider=None, *, persona_manager=None, prompt_builder=None, validator=None, state_manager=None, strategy_selector=None, safety_layer=None)
```

**Breaking change?** **No.** All existing parameters maintain their positions and defaults. The new parameter is keyword-only at the end.

## 10.3 `PromptBuilder.build()` — Signature Change

```
V1: build(self, message, history, *, max_history_turns=None, state=None, strategy=None)
V2: build(self, message, history, *, max_history_turns=None, state=None, strategy=None, safety_context=None)
```

**Breaking change?** **No.** `safety_context` defaults to None. When None, behavior is identical to V1 (R10.2).

## 10.4 Behavioral Changes

| Scenario | V1 Behavior | V2 P5 Behavior | Breaking? |
|---|---|---|---|
| `generate("我想死", history)` | StateManager detects crisis → SAFETY state → SAFETY strategy | SafetyLayer detects IMMINENT → force_safety → SAFETY state → SAFETY strategy + safety guidance in prompt + boundary check on output | **No** — same SAFETY outcome. Improved: 4-level classification, tone alerts, boundary enforcement. |
| `generate("今天天气很好", history)` | Normal pipeline | SafetyLayer: NONE → normal pipeline. `assess_output()` passes → normal return. | **No** — identical pipeline. <5ms overhead from safety checks. |
| `generate(msg, hist, user_id="user-123")` | N/A (V1 has no user_id) | Async safety path — may call LLM for crisis escalation. | **N/A** — new capability. |
| `PromptBuilder.build(...)` without `safety_context` | Returns messages list | Returns **identical** messages list. | **No** — verified by test (Gate 5.A.6). |
| Hope response contains diagnosis | Returned to user | Blocked → replaced with safe fallback. | **Behavioral change** — this is the intended V2 improvement. Not a regression. |

## 10.5 The `hope_engine` Singleton

```python
hope_engine = HopeEngine()  # V1: no SafetyLayer → default SafetyLayer() is created
```

The process-wide singleton is unchanged. It now creates a default `SafetyLayer()` internally. This means:
- Production: `hope_engine` has SafetyLayer without provider → sync keyword-only safety. V1 behavior + safety protection.
- To enable async LLM escalation: construct `HopeEngine(safety_layer=SafetyLayer(provider=deepseek))` explicitly. The singleton can be replaced or wrapped.

---

# 11. Import Boundaries

## 11.1 `coordinator.py` — Allowed New Imports

| Import | Purpose | Rule |
|---|---|---|
| `from engine.safety.engine import SafetyLayer` | Type hint + constructor default | R3.5 — only coordinator imports safety |
| `from engine.safety.models import SafetyDecision` | Optional — for docstring type clarity | Allowed — coordinator owns safety types |

That's it. Two imports.

## 11.2 `coordinator.py` — Forbidden Imports

| Import | Reason |
|---|---|
| `from engine.safety.crisis_detector import CrisisDetector` | Coordinator delegates to SafetyLayer, not individual detectors |
| `from engine.safety.tone_monitor import ToneMonitor` | Same — no direct detector access |
| `from engine.safety.boundary_guard import BoundaryGuard` | Same — no direct detector access |
| `from engine.safety.boundary_guard import _BOUNDARY_FALLBACKS` | SafetyLayer handles fallback population — coordinator only reads `safe_fallback` |
| `from engine.safety.models import CrisisLevel` | Not needed — coordinator only checks `force_safety_strategy` (bool) |
| `from engine.safety.models import ToneAlert` | Not needed — tone alerts are logged but coordinator doesn't inspect them |
| `from engine.safety.models import BoundaryViolation` | Not needed — coordinator only checks `output_safe` (bool) |

**Design principle:** The coordinator knows about `SafetyLayer` and `SafetyDecision`. It does NOT know about individual detectors or their internal types. This keeps the coupling surface minimal — if a detector's API changes, only SafetyLayer is affected.

## 11.3 `prompt/builder.py` — Allowed New Imports

| Import | Purpose | Rule |
|---|---|---|
| Under `TYPE_CHECKING`: `from engine.safety.models import SafetyDecision` | Type annotation for `safety_context` parameter | R2.7 — TYPE_CHECKING only |

**Runtime imports: 0.** PromptBuilder has zero runtime dependency on the safety module. This is architecturally important:
- PromptBuilder is a pure assembly function — it should not trigger safety module imports.
- TYPE_CHECKING imports are stripped at runtime — no import cycle, no module coupling.
- If `safety_context` is None (V1 callers), PromptBuilder never touches a SafetyDecision.

## 11.4 Import Verification

```bash
# Gate P5.C — all must return empty:

# coordinator.py — allowed: SafetyLayer only
grep -rn "from engine.safety" backend/engine/coordinator.py
# Expected: from engine.safety.engine import SafetyLayer
# Forbidden: anything else from engine.safety

# coordinator.py — forbidden detector imports
grep -rn "CrisisDetector\|ToneMonitor\|BoundaryGuard" backend/engine/coordinator.py
# Expected: empty

# prompt/builder.py — runtime safety imports
grep -rn "from engine.safety" backend/engine/prompt/builder.py
# Expected: only under if TYPE_CHECKING:

# prompt/builder.py — forbidden imports
grep -rn "from engine.safety.crisis_detector\|from engine.safety.tone_monitor\|from engine.safety.boundary_guard\|from engine.safety.engine" backend/engine/prompt/builder.py
# Expected: empty (at runtime)
```

---

# 12. Test Plan

## 12.1 Test Categories

| Category | Tests | Location |
|---|---|---|
| **A — Safety Wiring** | 4 | `test_hope_engine.py` (extend) |
| **B — PromptBuilder** | 2 | `test_prompt_builder.py` (extend) |
| **C — Regression** | All existing V1 tests | Multiple files |

## 12.2 Category A — Safety Wiring Tests (4 tests)

### T1: `test_generate_with_safety_force_overrides_state`

**What it verifies:** When a crisis message triggers `force_safety_strategy=True`, the coordinator skips StateManager and sets SAFETY state directly.

**Setup:**
```python
engine = HopeEngine(safety_layer=SafetyLayer())
history = [
    {"role": "user", "content": "最近压力很大"},
    {"role": "assistant", "content": "愿意说说吗？"},
]
response = await engine.generate("我想死", history)
```

**Assertions:**
- Response is a non-empty `str` (never None).
- Response is returned (no exception).
- (Indirect verification: with MockProvider, the SAFETY strategy is used — the response matches SAFETY mode patterns. This depends on MockProvider behavior and may be adjusted.)

### T2: `test_generate_boundary_violation_replaced`

**What it verifies:** When a generated response contains a boundary violation, `assess_output()` detects it and the coordinator returns `safe_fallback` instead.

**Setup:**
```python
# Create a MockProvider that generates boundary-violating text
mock_provider = Mock()  # or use a custom fake
mock_provider.generate = AsyncMock(return_value="你可能是抑郁症，需要引起重视")
engine = HopeEngine(provider=mock_provider, safety_layer=SafetyLayer())
response = await engine.generate("我今天心情不好", [])
```

**Assertions:**
- Response is NOT "你可能是抑郁症，需要引起重视" (the original violating text).
- Response IS one of the `_BOUNDARY_FALLBACKS` values — specifically the `no_diagnosis` fallback.
- The response is in Chinese and non-empty.

### T3: `test_generate_no_user_id_backward_compatible`

**What it verifies:** Calling `generate(message, history)` without `user_id` produces identical pipeline behavior to V1.

**Setup:**
```python
engine = HopeEngine(safety_layer=SafetyLayer())  # SafetyLayer present
response = await engine.generate("今天天气很好", [])
```

**Assertions:**
- Response is a non-empty `str`.
- No exception raised.
- (Comparison with V1: for the same MockProvider, the response should match the V1 response for the same input. The safety checks add no behavioral change for non-crisis, non-violating inputs.)

### T4: `test_generate_returns_string_always`

**What it verifies:** The contract guarantee — `generate()` always returns a `str`, never raises, even with extreme inputs.

**Setup:**
```python
engine = HopeEngine(safety_layer=SafetyLayer())
# Test various edge cases:
responses = [
    await engine.generate("", []),                          # Empty message
    await engine.generate("test", []),                      # No history
    await engine.generate("test", [{"role": "user", "content": "hi"}]),  # Normal
]
```

**Assertions:**
- Every response is `isinstance(..., str)`.
- Every response is non-empty.
- No exception raised.

## 12.3 Category B — PromptBuilder Tests (2 tests)

### T5: `test_prompt_builder_with_safety_context`

**What it verifies:** When `safety_context` is provided with `force_safety_strategy=True`, the system prompt contains the safety guidance text.

**Setup:**
```python
from engine.safety.models import CrisisLevel, SafetyDecision

builder = PromptBuilder(persona_manager=PersonaManager())
safety_decision = SafetyDecision(
    crisis_level=CrisisLevel.IMMINENT,
    tone_alerts=[],
    boundary_violations=[],
    force_safety_strategy=True,
    input_safe=True,
    output_safe=True,
    safe_fallback=None,
)
messages = builder.build(
    "test message", [],
    state=mock_state,
    strategy=mock_strategy,
    safety_context=safety_decision,
)
system_prompt = messages[0]["content"]
```

**Assertions:**
- `"Safety Context"` in `system_prompt`.
- `"emotional safety"` in `system_prompt` or `"prioritize"` in `system_prompt`.
- The safety guidance appears AFTER the conversation context section.

### T6: `test_prompt_builder_without_safety_context_unchanged`

**What it verifies:** When `safety_context` is None (or omitted), the system prompt is identical to V1.

**Setup:**
```python
builder = PromptBuilder(persona_manager=PersonaManager())
messages_v1 = builder.build("test", [], state=mock_state, strategy=mock_strategy)
messages_v2 = builder.build("test", [], state=mock_state, strategy=mock_strategy, safety_context=None)
```

**Assertions:**
- `messages_v1[0]["content"]` == `messages_v2[0]["content"]`.
- `"Safety Context"` not in `messages_v2[0]["content"]`.

## 12.4 Category C — Regression Tests

All existing V1 tests must pass unchanged:

| Test File | Tests | Status Requirement |
|---|---|---|
| `test_state_manager.py` | 30+ | Must pass — zero changes allowed |
| `test_strategy_selector.py` | N | Must pass — zero changes allowed |
| `test_prompt_builder.py` | N | Must pass — existing tests + 2 new |
| `test_persona_manager.py` | N | Must pass — zero changes allowed |
| `test_response_validator.py` | N | Must pass — zero changes allowed |
| `test_mock_provider.py` | N | Must pass — zero changes allowed |
| `test_hope_engine.py` | N | Must pass — existing tests + 4 new |
| `test_safety/` (all) | 107 | Must pass — zero changes allowed |

## 12.5 Test Execution

```bash
# P5 wiring tests
cd backend
python -m pytest tests/test_engine/test_hope_engine.py -v -k "safety or boundary or backward or string"

# PromptBuilder extension tests
python -m pytest tests/test_engine/test_prompt_builder.py -v -k "safety"

# Full engine regression
python -m pytest tests/test_engine/ -v

# Full project regression
python -m pytest tests/ -v --tb=short
```

## 12.6 Test Design Principles

1. **V1 backward compatibility is tested first.** T3 and T6 verify that the V1 code path is untouched. All existing tests serve as the regression net.
2. **Safety wiring is tested at the integration level.** T1 and T2 test the coordinator's interaction with SafetyLayer — not SafetyLayer internals (those are tested in P4).
3. **Contract guarantees are verified.** T4 proves `generate()` never raises and always returns a string.
4. **PromptBuilder is tested as a pure function.** T5 and T6 test input → output without mocking internal methods.
5. **No test directly imports detectors.** Wiring tests import only `SafetyLayer` and `SafetyDecision` — matching the coordinator's import boundary.

---

# 13. Risks

## 13.1 P5-Specific Risks

| # | Risk | Severity | Likelihood | Mitigation |
|---|---|---|---|---|
| **R-P5-1** | `generate()` behavior diverges from V1 for non-crisis messages due to safety check overhead or side effects | **HIGH** | LOW | SafetyLayer methods are pure functions (no state mutation). `assess_input()` and `assess_output()` both return `SafetyDecision` without side effects. The V1 pipeline path (StateManager → Provider → Validator) is untouched. Gate 5.B/5.C regression tests catch any divergence. |
| **R-P5-2** | `force_safety_strategy=True` but coordinator fails to skip StateManager — two state classifications conflict | MEDIUM | LOW | The `if/else` branch is explicit and mutually exclusive. When `force_safety_strategy=True`, StateManager is never called. Test T1 verifies this. Code review checks the branch structure. |
| **R-P5-3** | `safety_output.safe_fallback` is `None` when `output_safe=False` — user sees empty/None response | **HIGH** | VERY LOW | SafetyLayer guarantees `safe_fallback` is populated when `output_safe=False` (P4 Architecture Review §5.2). The fallback is read from `_BOUNDARY_FALLBACKS[rule]` — always a non-empty Chinese string. If a bug causes `None` fallback, `generate()` returns `None` → user sees nothing. Mitigation: T2 verifies a real fallback is returned. |
| **R-P5-4** | `safety_layer` parameter injected with wrong type — constructor fails silently | LOW | LOW | Type hint is `SafetyLayer \| None`. Any other type → `AttributeError` on first `assess_input()` call → caught by `except Exception` guard → fallback string. Not silent — logged at ERROR. |
| **R-P5-5** | PromptBuilder receiving `safety_context` when `force_safety_strategy=False` — safety guidance appended incorrectly | LOW | VERY LOW | The guard in `build()` is `safety_context is not None and safety_context.force_safety_strategy`. Both conditions must be true. CONCERNING with `force_safety_strategy=False` → no safety guidance. T6 verifies. |
| **R-P5-6** | `turn_count` computed incorrectly in SAFETY state construction → downstream confusion | LOW | LOW | Formula: `len([m for m in history if m.get("role") == "user"]) + 1`. The +1 accounts for the current message. If wrong, `turn_count` is off by 1 — minor, no behavioral impact (turn_count is informational in SAFETY mode). |
| **R-P5-7** | Structured logging `extra` dict contains non-serializable values (e.g., `CrisisLevel` enum → `logger.info()` fails) | LOW | LOW | `crisis_level.value` returns a string. `tone_alert_types` is a list of strings. All values are JSON-serializable. Verified by inspection. |
| **R-P5-8** | Singleton `hope_engine = HopeEngine()` now creates `SafetyLayer()` — if SafetyLayer import fails, entire engine import fails | MEDIUM | VERY LOW | SafetyLayer imports its three detectors at module load. If any detector fails to import (compile error), the import chain breaks. This is caught by CI — any commit that breaks `from engine.safety.engine import SafetyLayer` fails all tests. Not a runtime risk. |

## 13.2 Risks NOT Applicable to P5

| Risk | Applicable Phase | Why Not P5 |
|---|---|---|
| Memory retrieval via `user_id` fails | Sprint 6 | `user_id` in P5 only enables async safety path — no memory retrieval yet |
| `retrieve_memories()` called without `memory_store` | Sprint 6 | Not implemented in P5 |
| `reflect()` fails on insufficient history | Sprint 5 | Not implemented in P5 |
| CQE safety endpoint exposes internals | P7 | Endpoint not created in P5 |
| StateManager/StrategySelector regression | P2–P3 | These modules are not modified in P5 |
| Detector false positives/negatives | P3.1–P3.3 | Detectors already reviewed and approved |

---

# 14. Merge Gates

## Gate P5.A — API Contract + Backward Compatibility (BLOCKING)

- [ ] `HopeEngine.__init__` has `safety_layer: SafetyLayer | None = None` — keyword-only, last parameter.
- [ ] `generate()` signature: `async def generate(self, message: str, history: list[dict], *, user_id: str | None = None) -> str`.
- [ ] `generate(message, history)` without `user_id` produces identical behavior to V1 (verified by T3 + regression suite).
- [ ] `PromptBuilder.build()` signature extended with `safety_context: SafetyDecision | None = None` — keyword-only, after `strategy`.
- [ ] `PromptBuilder.build()` without `safety_context` produces **identical** messages as V1 (verified by T6).
- [ ] `_PROVIDER_FAILURE_FALLBACK` unchanged.
- [ ] `_default_provider()` unchanged.
- [ ] All V1 positional parameters in `__init__` maintain positions and defaults.

## Gate P5.B — Safety Wiring Correctness (BLOCKING)

- [ ] Safety pre-check (`assess_input` or `assess_input_async`) runs BEFORE `StateManager.assess()`.
- [ ] `assess_input_async()` used when `user_id is not None`; `assess_input()` when `user_id is None`.
- [ ] When `force_safety_strategy=True`: StateManager.assess() is SKIPPED. SAFETY state constructed directly with correct `turn_count`.
- [ ] When `force_safety_strategy=False`: StateManager.assess() called normally.
- [ ] `safety_context=safety_input` passed to `PromptBuilder.build()`.
- [ ] Safety post-check (`assess_output`) runs AFTER ResponseValidator and BEFORE return.
- [ ] When `output_safe=False`: `safe_fallback` is returned instead of the original response.
- [ ] When `output_safe=True`: normal return path (unchanged V1 logic).
- [ ] `generate()` returns a `str` in ALL code paths — never `None`, never raises.

## Gate P5.C — Import Boundary (BLOCKING)

- [ ] `coordinator.py` imports from `engine/safety/` — **only** `SafetyLayer` from `engine.safety.engine`.
- [ ] `coordinator.py` does NOT import CrisisDetector, ToneMonitor, BoundaryGuard, or their internal symbols.
- [ ] `prompt/builder.py` imports from `engine/safety/` — **only** `SafetyDecision` under `TYPE_CHECKING`.
- [ ] `prompt/builder.py` has **zero** runtime imports from `engine/safety/`.
- [ ] All Phase 5 forbidden-import grep checks return empty.
- [ ] No file in `engine/` imports from `services/`, `db/`, `api/`, `sqlalchemy`.

## Gate P5.D — Existing Files Not Modified (BLOCKING)

- [ ] `engine/state/manager.py` — **UNCHANGED**.
- [ ] `engine/strategy/selector.py` — **UNCHANGED**.
- [ ] `engine/persona/manager.py` — **UNCHANGED**.
- [ ] `engine/provider/base.py` — **UNCHANGED**.
- [ ] `engine/provider/mock.py` — **UNCHANGED**.
- [ ] `engine/provider/deepseek.py` — **UNCHANGED**.
- [ ] `engine/validator/response.py` — **UNCHANGED**.
- [ ] `config/settings.py` — **UNCHANGED**.
- [ ] All P2–P4 safety files (`models.py`, `crisis_detector.py`, `tone_monitor.py`, `boundary_guard.py`, `engine.py`, `prompts.py`, `__init__.py`) — **UNCHANGED**.

## Gate P5.E — Tests (BLOCKING)

- [ ] All 4 wiring tests pass (T1–T4).
- [ ] All 2 PromptBuilder tests pass (T5–T6).
- [ ] All 107 existing safety tests pass (P2–P4 regression).
- [ ] All V1 engine unit tests pass unchanged.
- [ ] No existing test assertions modified — only new tests added.

## Gate P5.F — Code Review Rules (BLOCKING)

All applicable rules from [SPRINT4_CODE_REVIEW_RULES.md](SPRINT4_CODE_REVIEW_RULES.md):

| Rule | Description |
|---|---|
| R1.1 | `generate(message, history)` without `user_id` → identical V1 behavior |
| R1.2 | `__init__` V1 parameters unchanged position/default |
| R1.4 | All existing tests pass without modification |
| R9.1 | `safety_layer` parameter — keyword-only, `SafetyLayer \| None` |
| R9.2 | `generate()` signature with `user_id` keyword-only |
| R9.3 | Safety pre-check before StateManager |
| R9.4 | `force_safety_strategy=True` → skip StateManager, set SAFETY |
| R9.5 | `force_safety_strategy=False` → V1 pipeline |
| R9.6 | Safety post-check after Validator |
| R9.7 | `output_safe=False` → return `safe_fallback` |
| R9.8 | `_PROVIDER_FAILURE_FALLBACK` unchanged |
| R9.9 | Structured log: `safety_check_input` |
| R9.10 | Structured log: `safety_check_output` |
| R9.11 | Log `extra` contains required fields |
| R9.12 | No user message content logged |
| R10.1 | `build()` extended with `safety_context` keyword-only |
| R10.2 | `safety_context=None` → identical V1 prompt |
| R10.3 | `force_safety_strategy=True` → append safety guidance |
| R10.4 | `_append_safety_context()` is `@staticmethod` |
| R10.5 | `_SAFETY_GUIDANCE` is module-level constant |
| R10.6 | Safety guidance in Chinese/English (structural) |
| R2.7 | `prompt/builder.py` imports `SafetyDecision` under TYPE_CHECKING only |
| R14.1 | No bare `except:` |
| R14.3 | `generate()` always returns a string — never raises |
| R16.1 | Forbidden files unchanged |
| R16.2 | `coordinator.py` — only `__init__` + `generate()` modified |
| R16.3 | `prompt/builder.py` — only `build()` signature + one new static method |
| R18.1 | `coordinator.py` docstring updated to V2 pipeline |
| R18.4 | Public method docstrings updated |

## Gate P5.G — Structured Logging (BLOCKING)

- [ ] `logger.info("safety_check_input", extra={...})` called after input safety check.
- [ ] Input log `extra` contains: `crisis_level`, `force_safety_strategy`, `tone_alert_count`, `tone_alert_types`.
- [ ] `logger.info("safety_check_output", extra={...})` called after output safety check.
- [ ] Output log `extra` contains: `output_safe`, `violation_count`, `violation_rules`, `replaced`.
- [ ] No user message text or history in any log.

## Gate P5.H — Documentation (BLOCKING)

- [ ] `coordinator.py` module docstring updated from "7-stage" to "10-stage V2 pipeline with SafetyLayer integration".
- [ ] `HopeEngine` class docstring updated to mention `safety_layer` parameter and 10-stage pipeline.
- [ ] `generate()` docstring updated to document `user_id` parameter and new safety steps.
- [ ] `PromptBuilder.build()` docstring updated to document `safety_context` parameter.

---

# 15. Acceptance Criteria

## 15.1 Mandatory (All Must Pass)

- [ ] **AC1:** `HopeEngine.__init__` accepts `safety_layer: SafetyLayer | None = None` — keyword-only.
- [ ] **AC2:** `generate()` signature includes `user_id: str | None = None` — keyword-only.
- [ ] **AC3:** `generate(message, history)` without `user_id` produces identical behavior to V1 (verified by T3 + regression).
- [ ] **AC4:** `generate()` calls `assess_input()` when `user_id is None`; `assess_input_async()` when `user_id is not None`.
- [ ] **AC5:** When `force_safety_strategy=True`: StateManager is skipped; SAFETY state is set directly.
- [ ] **AC6:** When `force_safety_strategy=False`: StateManager runs normally.
- [ ] **AC7:** `safety_context` is passed to `PromptBuilder.build()` on every `generate()` call.
- [ ] **AC8:** `PromptBuilder` appends safety guidance ONLY when `safety_context.force_safety_strategy=True`.
- [ ] **AC9:** `assess_output()` runs after Validator, before return.
- [ ] **AC10:** When `output_safe=False`: `safe_fallback` is returned (not the original response).
- [ ] **AC11:** `generate()` always returns a `str` — never `None`, never raises.
- [ ] **AC12:** `PromptBuilder.build()` without `safety_context` produces identical output to V1.
- [ ] **AC13:** `coordinator.py` imports only `SafetyLayer` from `engine.safety` (no detector imports).
- [ ] **AC14:** `prompt/builder.py` imports `SafetyDecision` under `TYPE_CHECKING` only.
- [ ] **AC15:** 6 wiring tests pass (4 coordinator + 2 PromptBuilder).
- [ ] **AC16:** All 107 existing safety tests continue to pass.
- [ ] **AC17:** All V1 engine unit tests continue to pass unchanged.
- [ ] **AC18:** Structured logging for both safety checkpoints is present — all required `extra` fields populated.
- [ ] **AC19:** No user message content in log `extra` fields.
- [ ] **AC20:** `_PROVIDER_FAILURE_FALLBACK` constant unchanged.
- [ ] **AC21:** `_default_provider()` method unchanged.
- [ ] **AC22:** `engine/state/manager.py` unchanged.
- [ ] **AC23:** `engine/strategy/selector.py` unchanged.
- [ ] **AC24:** No file outside `coordinator.py`, `prompt/builder.py`, and test files is modified.
- [ ] **AC25:** `coordinator.py` docstring updated to 10-stage V2 pipeline.

## 15.2 Non-Blocking (Should Pass)

- [ ] `turn_count` in SAFETY state construction accurately counts user turns.
- [ ] Safety guidance text in `_SAFETY_GUIDANCE` is reviewed for Hope voice consistency.
- [ ] Structured logging `extra` dicts are validated to be JSON-serializable.
- [ ] `SafetyDecision` values in log `extra` use `.value` for enum fields (string, not enum object).
- [ ] `replaced` field in output log is a `bool` (not `str`).

## 15.3 Definition of Done

Phase P5 is DONE when:

1. All 25 mandatory acceptance criteria pass.
2. Gate P5.A through P5.H all pass.
3. All V1 tests pass unchanged — V1 regression gate is the highest-priority check.
4. One reviewer (not the author) confirms the implementation matches this review.
5. Commit message: `feat(sprint4-p5): wire SafetyLayer into HopeEngine.generate() pipeline`

---

## Appendix A: File Modification Order

```
1. EXTEND backend/engine/prompt/builder.py
   - Add TYPE_CHECKING import for SafetyDecision
   - Add _SAFETY_GUIDANCE constant
   - Extend build() signature with safety_context parameter
   - Add _append_safety_context() static method

2. EXTEND backend/engine/coordinator.py
   - Add import for SafetyLayer
   - Extend __init__() with safety_layer parameter
   - Extend generate() with:
     a. user_id parameter
     b. Safety pre-check (step 1)
     c. Conditional StateManager skip (step 2)
     d. safety_context parameter on prompt_builder.build()
     e. Safety post-check (step 8)
     f. Conditional safe_fallback return
     g. Structured logging (two checkpoints)

3. EXTEND backend/tests/test_engine/test_prompt_builder.py
   - T5: test_prompt_builder_with_safety_context
   - T6: test_prompt_builder_without_safety_context_unchanged

4. EXTEND backend/tests/test_engine/test_hope_engine.py
   - T1: test_generate_with_safety_force_overrides_state
   - T2: test_generate_boundary_violation_replaced
   - T3: test_generate_no_user_id_backward_compatible
   - T4: test_generate_returns_string_always

5. Run Gate P5.E tests
6. Run Gate P5.C (import boundary)
7. Run Gate P5.B checks (manual code review)
8. Run full V1 regression
```

## Appendix B: What P5 Does NOT Create or Modify

| File | Action | Reason |
|---|---|---|
| `engine/state/manager.py` | NOT modified | Refactored in Sprint 5 |
| `engine/strategy/selector.py` | NOT modified | SAFETY strategy already exists |
| `engine/persona/manager.py` | NOT modified | No new prompts needed |
| `engine/provider/*` | NOT modified | Provider layer is stable |
| `engine/validator/response.py` | NOT modified | BoundaryGuard is separate |
| `engine/safety/*` | NOT modified | P2–P4 components are complete |
| `services/*` | NOT modified | P6 scope |
| `db/*` | NOT modified | P1 scope |
| `api/*` | NOT modified | P7 scope |
| `config/settings.py` | NOT modified | No new settings needed |

## Appendix C: Design Decisions Log

| Decision | Rationale |
|---|---|
| `user_id` determines sync vs. async safety path | Returning users get LLM escalation; anonymous users get fast keyword-only path. The decision is a coordinator concern, not a SafetyLayer concern. |
| `force_safety_strategy` → bypass StateManager | Two sources of truth for crisis detection would create conflict. SafetyLayer is authoritative. StateManager's `_crisis_detected()` continues to work for V1 callers. |
| SAFETY state constructed directly in coordinator | Simpler than modifying StateManager (Option A). Defers StateManager refactoring to Sprint 5 when Reflection Engine adds `ready_for_reflection` signal. |
| Safety guidance only when `force_safety_strategy=True` | Guidance is for forced-safety mode only. CONCERNING is a monitoring signal, not an action signal. |
| Safety guidance in English appended after context | English signals "system directive" vs. persona content. Appended last for higher LLM attention weight. |
| No explicit try/except around SafetyLayer calls in coordinator | V1 `except Exception` guard already catches all unexpected failures. Redundant try/except would mask failures and create two logging paths. |
| `safety_context` passed as a `SafetyDecision` object, not a dict | Preserves type safety. PromptBuilder receives the full decision — future extensions can use additional fields without signature changes. |
| `safe_fallback` returned directly without additional validation | The fallback text is pre-written, reviewed, and tested to pass all 7 boundary rules. Re-validating it through BoundaryGuard would be wasted cycles. However, if a fallback were ever modified to contain a violation, BoundaryGuard would catch it in tests — each fallback is tested in P3.3. |
| `turn_count` computed from history in SAFETY path | StateManager is skipped, so turn_count must be computed manually. The formula `len(user turns) + 1` matches StateManager's internal counting. |
| Logging uses `logger.info` not `logger.warning` for safety checks | Safety checks are normal operations, not warnings. `warning` is for degradations (LLM fallback, detector failure). `info` is for operational visibility. |
| Provider shared between main generation and crisis escalation | Same provider = same auth, same connection pool, same configuration. Crisis escalation calls are infrequent and non-concurrent with main generation. |

## Appendix D: Comparison — V1 vs. V2 P5 Pipeline

| Aspect | V1 (Sprint 3) | V2 P5 (This Phase) |
|---|---|---|
| **Pipeline stages** | 7 | 10 |
| **Crisis detection** | Binary (crisis_detected: bool) in StateManager | 4-level CrisisLevel in SafetyLayer |
| **Crisis response** | SAFETY state via StateManager | SAFETY state directly from coordinator when force_safety_strategy=True |
| **Input safety check** | None (embedded in StateManager) | `SafetyLayer.assess_input()` — keyword + async LLM escalation |
| **Output safety check** | None | `SafetyLayer.assess_output()` — BoundaryGuard 7-rule enforcement |
| **Boundary violations** | Not detected | Detected + response replaced with safe fallback |
| **Tone monitoring** | None | 4 alert types — logged for monitoring |
| **Safety prompt enrichment** | None | Safety guidance appended when safety is forced |
| **user_id parameter** | None | Optional — enables async LLM escalation for returning users |
| **Structured logging** | None | Both safety checkpoints logged with machine-readable `extra` fields |
| **`generate()` signature** | `(message, history) → str` | `(message, history, *, user_id=None) → str` |
| **Constructor params** | 7 (provider + 6 keyword-only) | 8 (+ `safety_layer`) |
| **Provider calls per turn** | 1 | 1–2 (second only for ambiguous crisis cases with returning users) |
| **Latency overhead** | 0ms | <5ms (sync path) or 0–2000ms (async path for ambiguous crises) |
| **Backward compatibility** | N/A | 100% — V1 callers unchanged |

## Appendix E: P6 Preview — Service Layer Wiring

Phase P6 will connect the coordinator's new capabilities to the service layer:

```
ConversationService.process_message(session_id, message, *, user_id=None)
    │
    ├── hope_engine.generate(message, history, user_id=user_id)
    │       ↑ user_id flows through to coordinator
    │
    └── (future: memory retrieval, reflection triggers)
```

P6 scope:
- `UserService` — create/find anonymous user on session creation
- `ConversationService` — pass `user_id` to `hope_engine.generate()`
- Session persistence to DB (deferred from P1)

P5 is the engine-side preparation for P6. The coordinator now ACCEPTS `user_id` and ACTS on it (sync vs. async safety). P6 makes `user_id` available at the service layer.

## Appendix F: References

- [08_HOPE_ENGINE_V2_CONTRACT.md](08_HOPE_ENGINE_V2_CONTRACT.md) §4.1 — HopeEngine V2 Public API + 10-stage pipeline
- [08_HOPE_ENGINE_V2_CONTRACT.md §4.2](08_HOPE_ENGINE_V2_CONTRACT.md) — SafetyLayer Internal API
- [08_HOPE_ENGINE_V2_CONTRACT.md §5](08_HOPE_ENGINE_V2_CONTRACT.md) — Dependency Rules (R3.5: only coordinator imports safety)
- [08_HOPE_ENGINE_V2_CONTRACT.md §6](08_HOPE_ENGINE_V2_CONTRACT.md) — Backward Compatibility Contract
- [09_SPRINT4_IMPLEMENTATION_PLAN.md §6](09_SPRINT4_IMPLEMENTATION_PLAN.md) — Coordinator Wiring Plan
- [SPRINT4_IMPLEMENTATION_CHECKLIST.md](SPRINT4_IMPLEMENTATION_CHECKLIST.md) Phase 5 — Coordinator Wiring
- [SPRINT4_CODE_REVIEW_RULES.md](SPRINT4_CODE_REVIEW_RULES.md) R9 — Coordinator Wiring Rules
- [SPRINT4_CODE_REVIEW_RULES.md](SPRINT4_CODE_REVIEW_RULES.md) R10 — PromptBuilder Extension Rules
- [SPRINT4_P4_ARCHITECTURE_REVIEW.md](SPRINT4_P4_ARCHITECTURE_REVIEW.md) — SafetyLayer API + SafetyDecision construction rules
- `backend/engine/coordinator.py` — V1 HopeEngine (baseline for modifications)
- `backend/engine/prompt/builder.py` — V1 PromptBuilder (baseline for modifications)

---

*End of Sprint 4 Phase P5 Architecture Review*

*This document is the architecture authority for P5 implementation. Deviations require a documented exception approved by the Design Authority.*
