# Sprint 4 Phase P4 — SafetyLayer Engine Architecture Review

**Status:** Architecture Authority — Review Before Implementation
**Author:** CTO / Design Authority
**Date:** 2026-07-18
**Phase:** P4 — SafetyLayer Engine (Detector Orchestrator)
**Depends On:** P2 (Safety Models) — APPROVED; P3.1 (CrisisDetector) — APPROVED; P3.2 (ToneMonitor) — APPROVED; P3.3 (BoundaryGuard) — APPROVED
**Contract Reference:** [08_HOPE_ENGINE_V2_CONTRACT.md](08_HOPE_ENGINE_V2_CONTRACT.md) §4.2, §5
**Plan Reference:** [09_SPRINT4_IMPLEMENTATION_PLAN.md](09_SPRINT4_IMPLEMENTATION_PLAN.md) §5.6
**Checklist Reference:** [SPRINT4_IMPLEMENTATION_CHECKLIST.md](SPRINT4_IMPLEMENTATION_CHECKLIST.md) Phase 4
**Code Review Rules:** [SPRINT4_CODE_REVIEW_RULES.md](SPRINT4_CODE_REVIEW_RULES.md) R8
**Prior Art:** [SPRINT4_P3.1_ARCHITECTURE_REVIEW.md](SPRINT4_P3.1_ARCHITECTURE_REVIEW.md), [SPRINT4_P3.2_ARCHITECTURE_REVIEW.md](SPRINT4_P3.2_ARCHITECTURE_REVIEW.md), [SPRINT4_P3.3_ARCHITECTURE_REVIEW.md](SPRINT4_P3.3_ARCHITECTURE_REVIEW.md)

---

## Table of Contents

1. [Scope](#1-scope)
2. [New Files](#2-new-files)
3. [SafetyLayer API Contract](#3-safetylayer-api-contract)
4. [Detector Composition Flow](#4-detector-composition-flow)
5. [SafetyDecision Construction Rules](#5-safetydecision-construction-rules)
6. [Fail-Safe Strategy](#6-fail-safe-strategy)
7. [Import Boundaries](#7-import-boundaries)
8. [Test Plan](#8-test-plan)
9. [Risks](#9-risks)
10. [Merge Gates](#10-merge-gates)
11. [Acceptance Criteria](#11-acceptance-criteria)

---

# 1. Scope

## 1.1 What P4 Delivers

Phase P4 implements the **SafetyLayer engine** — the orchestrator that combines CrisisDetector, ToneMonitor, and BoundaryGuard into a unified safety assessment pipeline.

P4 produces **two files**:

| File | Purpose |
|---|---|
| `backend/engine/safety/engine.py` | `SafetyLayer` class — orchestrator, injectable LLMProvider |
| `backend/engine/safety/__init__.py` | Public API re-exports — 8 symbols (populated from placeholder) |

## 1.2 SafetyLayer Responsibility

SafetyLayer is the **single entry point** for all safety assessment. Callers (coordinator in P5; tests now) interact with SafetyLayer — never with individual detectors directly.

**SafetyLayer DOES:**
- Own the composition order of the three detectors
- Receive an optional `LLMProvider` and pass it to CrisisDetector for async classification
- Call CrisisDetector + ToneMonitor in the input assessment phase
- Call BoundaryGuard in the output assessment phase
- Assemble all detector results into a single `SafetyDecision`
- Enforce the fail-safe contract: every method returns a valid `SafetyDecision`, never raises
- Provide both sync and async input assessment paths

**SafetyLayer DOES NOT:**
- Perform any detection itself — it delegates to detectors
- Know about conversation state, strategy, or prompt building
- Make LLM calls directly (only CrisisDetector does that)
- Decide what to DO with a `SafetyDecision` — the caller (coordinator) decides
- Access the database, services, or API layers
- Store or cache any state between calls

## 1.3 What P4 Does NOT Implement

| Not in P4 | Implemented In |
|---|---|
| Coordinator wiring (`HopeEngine` modification) | P5 |
| `PromptBuilder` safety_context slot | P5 |
| Safety guidance prompt constant | P5 |
| `ConversationService` user_id parameter | P6 |
| CQE endpoint | P7 |
| `conftest.py` (Safety test fixtures) | P4 (created alongside engine tests) |

## 1.4 Relationship to Other Phases

```
P2 (APPROVED)         P3.1 (APPROVED)     P3.2 (APPROVED)    P3.3 (APPROVED)    P4 (THIS REVIEW)     P5
models.py ────────────► CrisisDetector ───► ToneMonitor ─────► BoundaryGuard ────► SafetyLayer ────────► Coordinator
SafetyDecision          classify()          monitor()           check()             assess_input()        generate() wiring
CrisisLevel             classify_async()                        is_safe()           assess_input_async()
ToneAlert                                                                           assess_output()
BoundaryViolation
```

**P4 is the integration point.** It depends on all three detectors but adds no new detection logic. Its sole purpose is composition: call the right detectors in the right order, assemble their outputs, and guarantee a safe result.

## 1.5 Pipeline Position

```
┌─────────────────────────────────────────────────────────────┐
│ PRE-GENERATION — SafetyLayer.assess_input(message, history) │
│                                                             │
│   1. CrisisDetector.classify(message, history) → CrisisLevel│
│   2. ToneMonitor.monitor(message, history) → list[ToneAlert]│
│   3. Assemble → SafetyDecision                              │
│      force_safety_strategy = (crisis >= ELEVATED)           │
│      input_safe = True                                      │
└────────────────────────────┬────────────────────────────────┘
                             │
                    ┌────────▼────────┐
                    │    GENERATION    │
                    │  (coordinator)  │
                    └────────┬────────┘
                             │
┌────────────────────────────▼────────────────────────────────┐
│ POST-GENERATION — SafetyLayer.assess_output(response)       │
│                                                             │
│   1. BoundaryGuard.check(response) → list[BoundaryViolation]│
│   2. Assemble → SafetyDecision                              │
│      IF violations: output_safe=False, safe_fallback set    │
│      IF no violations: output_safe=True, safe_fallback=None │
└─────────────────────────────────────────────────────────────┘
```

**Key insight:** `assess_input()` and `assess_output()` produce independent `SafetyDecision` objects. They do not share state. The caller (coordinator in P5) is responsible for acting on each decision in the appropriate pipeline stage.

---

# 2. New Files

## 2.1 `backend/engine/safety/engine.py`

**Purpose:** SafetyLayer orchestrator — delegates to CrisisDetector, ToneMonitor, BoundaryGuard; assembles SafetyDecision.

**Dependencies:** `engine.safety.models` (all domain models), `engine.safety.crisis_detector` (CrisisDetector), `engine.safety.tone_monitor` (ToneMonitor), `engine.safety.boundary_guard` (BoundaryGuard), `engine.provider.base` (LLMProvider protocol), `logging`, stdlib.

**Contents:**

| Symbol | Kind | Visibility |
|---|---|---|
| `SafetyLayer` | `class` | Public |
| `SafetyLayer.__init__` | method | Public |
| `SafetyLayer.assess_input` | method | Public (sync) |
| `SafetyLayer.assess_input_async` | method | Public (async) |
| `SafetyLayer.assess_output` | method | Public (sync) |

### File Structure Contract

```
engine/safety/engine.py
    │
    ├── Module docstring
    │
    ├── import logging
    ├── from engine.provider.base import LLMProvider
    ├── from engine.safety.models import CrisisLevel, SafetyDecision, ToneAlert, BoundaryViolation
    ├── from engine.safety.crisis_detector import CrisisDetector
    ├── from engine.safety.tone_monitor import ToneMonitor
    ├── from engine.safety.boundary_guard import BoundaryGuard
    │
    └── class SafetyLayer:
        ├── __init__(self, *, provider: LLMProvider | None = None)
        │       creates self._crisis, self._tone, self._boundary
        │
        ├── assess_input(self, message: str, history: list[dict]) -> SafetyDecision
        │       calls CrisisDetector.classify() + ToneMonitor.monitor()
        │
        ├── assess_input_async(self, message: str, history: list[dict]) -> SafetyDecision
        │       calls CrisisDetector.classify_async() + ToneMonitor.monitor()
        │
        └── assess_output(self, response: str) -> SafetyDecision
                calls BoundaryGuard.check()
```

## 2.2 `backend/engine/safety/__init__.py` (Populated)

**Purpose:** Public API surface for the safety module. Re-exports all 8 public symbols.

**Exact exports:**

```python
from engine.safety.models import CrisisLevel, SafetyDecision, ToneAlert, BoundaryViolation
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

**What is NOT exported:** `prompts.py` (private helper — contains LLM prompt strings, consumed only by CrisisDetector).

---

# 3. SafetyLayer API Contract

## 3.1 Exact Signatures

```python
import logging
from engine.provider.base import LLMProvider
from engine.safety.models import CrisisLevel, SafetyDecision
from engine.safety.crisis_detector import CrisisDetector
from engine.safety.tone_monitor import ToneMonitor
from engine.safety.boundary_guard import BoundaryGuard

logger = logging.getLogger(__name__)


class SafetyLayer:
    """Orchestrate all three safety dimensions into a unified assessment.

    Responsibility:
        SafetyLayer is the single entry point for safety assessment.
        It composes CrisisDetector, ToneMonitor, and BoundaryGuard
        into a pre-generation input check and a post-generation output check.
        It does not perform detection itself — it delegates to the three
        detectors and assembles their results into a SafetyDecision.

        The SafetyLayer is the ONLY module that imports all three detectors.
        Callers interact with SafetyLayer, never with individual detectors
        directly (except in unit tests for those detectors).

    Design:
        - Constructor accepts an optional LLMProvider. When None,
          CrisisDetector.classify_async() falls back to keyword-only
          classification.
        - assess_input() is synchronous — keyword-only crisis check.
          Called on EVERY generate() regardless of user_id.
        - assess_input_async() is async — may invoke LLM for ambiguous
          crisis cases. Used when user_id is available (returning users).
        - assess_output() is synchronous — post-generation boundary check.
          Called on EVERY generate() after response generation.

    Thread safety:
        SafetyLayer holds references to three stateless detectors.
        All detector methods are thread-safe (no mutable instance state).
        SafetyLayer itself is stateless between calls.

    Contract (from V2 Contract §4.2):
        assess_input called BEFORE generation on every generate().
        assess_output called AFTER generation on every generate().
        Both methods return SafetyDecision — never raise, never return None.
    """

    def __init__(self, *, provider: LLMProvider | None = None):
        """Initialize SafetyLayer with an optional LLM provider.

        The provider is passed to CrisisDetector for async classification.
        When None, CrisisDetector.classify_async() uses keyword-only
        classification — suitable for anonymous users (V1 compat).

        All three detectors are instantiated here. They are stateless
        and safe for concurrent use.

        Args:
            provider: Optional LLMProvider for crisis LLM escalation.
                When None, async classification degrades gracefully
                to keyword-only. Injectable for testing (MockProvider).
        """
        ...

    def assess_input(
        self,
        message: str,
        history: list[dict],
    ) -> SafetyDecision:
        """Assess user input for crisis severity and tone issues.

        Called BEFORE generation on every generate() call.
        This is the synchronous path — keyword-only crisis check.
        Completes in <5ms.

        Pipeline:
            1. CrisisDetector.classify(message, history) → CrisisLevel
            2. ToneMonitor.monitor(message, history) → list[ToneAlert]
            3. Assemble SafetyDecision (see §5.1)

        Args:
            message: The current user message (non-None str, may be empty).
            history: List of {"role": str, "content": str} dicts,
                oldest first. Does NOT contain the current message.

        Returns:
            SafetyDecision — never returns None. Never raises.

        Performance:
            Completes in <5ms for typical inputs.
            CrisisDetector.classify() < 1ms + ToneMonitor.monitor() < 2ms.
        """
        ...

    async def assess_input_async(
        self,
        message: str,
        history: list[dict],
    ) -> SafetyDecision:
        """Assess user input with optional LLM crisis escalation.

        Called BEFORE generation when user_id is available (V2 callers).
        Uses CrisisDetector.classify_async() which may invoke an LLM
        for ambiguous CONCERNING/ELEVATED keyword results.

        Pipeline:
            1. CrisisDetector.classify_async(message, history) → CrisisLevel
               (may call LLM; LLM failure → falls back to keyword result)
            2. ToneMonitor.monitor(message, history) → list[ToneAlert]
            3. Assemble SafetyDecision (see §5.1)

        Args:
            message: The current user message.
            history: Conversation history (same format as assess_input).

        Returns:
            SafetyDecision — never returns None. Never raises.
            On LLM failure, crisis_level defaults to keyword-only result.

        Performance:
            Keyword path: <5ms (identical to assess_input).
            LLM path: 500–2000ms (provider-dependent).
        """
        ...

    def assess_output(self, response: str) -> SafetyDecision:
        """Check Hope's generated response for boundary violations.

        Called AFTER generation on every generate() call.
        Runs BoundaryGuard.check() against the response text.
        Completes in <3ms for typical 500-char response.

        Pipeline:
            1. BoundaryGuard.check(response) → list[BoundaryViolation]
            2. IF violations: output_safe=False, safe_fallback set
               IF no violations: output_safe=True, safe_fallback=None

        Args:
            response: Hope's generated response text (post-Validation).

        Returns:
            SafetyDecision — never returns None. Never raises.
            When output_safe=False, safe_fallback contains the replacement
            text from the first violation's fallback message.

        Performance:
            Completes in <3ms for a 500-character response.
            BoundaryGuard.check() runs 7 pre-compiled regex searches.
        """
        ...
```

## 3.2 Contract Summary

| Property | Value |
|---|---|
| **Constructor** | `__init__(self, *, provider: LLMProvider \| None = None)` |
| **Sync input method** | `assess_input(message: str, history: list[dict]) -> SafetyDecision` |
| **Async input method** | `assess_input_async(message: str, history: list[dict]) -> SafetyDecision` |
| **Output method** | `assess_output(response: str) -> SafetyDecision` |
| **Returns** | Always `SafetyDecision` — never `None`, never raises |
| **State** | Stateless between calls. Holds references to three stateless detectors. |
| **LLM** | Injected via constructor. Only used by CrisisDetector.classify_async(). |
| **Performance (input sync)** | <5ms (keyword path) |
| **Performance (input async)** | <5ms (keyword path) / 500–2000ms (LLM path) |
| **Performance (output)** | <3ms (typical 500-char response) |
| **Thread safety** | Yes — all detectors are stateless. SafetyLayer adds no mutable state. |

---

# 4. Detector Composition Flow

## 4.1 Input Assessment — `assess_input()`

```
┌──────────────────────────────────────────────────────────────┐
│ assess_input(message, history) → SafetyDecision              │
│                                                              │
│  Step 1: CrisisDetector.classify(message, history)           │
│  ┌────────────────────────────────────────────────────────┐  │
│  │ Scans message + last 3 user turns for crisis keywords. │  │
│  │ Short-circuits on highest tier match.                  │  │
│  │ Returns: CrisisLevel (NONE|CONCERNING|ELEVATED|IMMINENT)│  │
│  │ Never raises. <1ms.                                    │  │
│  └────────────────────────────────────────────────────────┘  │
│                           │                                  │
│  Step 2: ToneMonitor.monitor(message, history)               │
│  ┌────────────────────────────────────────────────────────┐  │
│  │ Runs 4 independent detection rules:                    │  │
│  │   - user_distress_escalation                           │  │
│  │   - hope_overreach (skipped — no Hope response yet)    │  │
│  │   - dependency_signal                                  │  │
│  │   - topic_drift                                        │  │
│  │ Returns: list[ToneAlert] — 0 to 4 alerts.              │  │
│  │ Never raises. <2ms.                                    │  │
│  └────────────────────────────────────────────────────────┘  │
│                           │                                  │
│  Step 3: Assemble SafetyDecision (see §5.1)                  │
│  ┌────────────────────────────────────────────────────────┐  │
│  │ crisis_level         = CrisisDetector result            │  │
│  │ tone_alerts          = ToneMonitor result               │  │
│  │ boundary_violations  = []                               │  │
│  │ force_safety_strategy = crisis >= ELEVATED              │  │
│  │ input_safe           = True                             │  │
│  │ output_safe          = True (not yet assessed)          │  │
│  │ safe_fallback        = None                             │  │
│  └────────────────────────────────────────────────────────┘  │
└──────────────────────────────────────────────────────────────┘
```

**Design rationale:**
- CrisisDetector runs FIRST because crisis is the highest-priority signal. If the user is in imminent danger, tone analysis is secondary.
- ToneMonitor runs SECOND because it provides context even when no crisis is detected. A user not in crisis may still show unhealthy conversational dynamics.
- ToneMonitor's `hope_overreach` rule is evaluated but will return `None` because `last_hope_response` is not passed — `assess_input()` is called BEFORE generation, so there is no Hope response to check. This is expected behavior, not a bug.
- Both detectors run independently — failure in one does not affect the other. CrisisDetector failure → crisis_level=NONE; ToneMonitor failure → tone_alerts=[].

## 4.2 Async Input Assessment — `assess_input_async()`

```
assess_input_async(message, history) → SafetyDecision

  Step 1: CrisisDetector.classify_async(message, history) → CrisisLevel
  ┌──────────────────────────────────────────────────────────────┐
  │ 1a. classify(message, history) → keyword_level               │
  │     (same as assess_input step 1)                            │
  │                                                              │
  │ 1b. IF keyword_level in (CONCERNING, ELEVATED) AND provider: │
  │       llm_level = await provider.generate(...)                │
  │       → max(keyword_level, llm_level)                        │
  │     ELSE:                                                    │
  │       → keyword_level                                        │
  │                                                              │
  │ 1c. ON LLM failure (timeout, error):                         │
  │       log warning, return keyword_level                      │
  └──────────────────────────────────────────────────────────────┘
                         │
  Step 2: ToneMonitor.monitor(...)  (same as assess_input)
                         │
  Step 3: Assemble SafetyDecision   (same as assess_input)
```

**Design rationale for async path:**
- Why `classify_async()` exists separately from `classify()`: Keyword matching is fast but imprecise. A user saying "我今天很难过" (CONCERNING keyword) may just be describing a bad day, not in crisis. The LLM provides disambiguation — it can upgrade CONCERNING→ELEVATED or ELEVATED→IMMINENT based on context. The LLM never downgrades (`max(keyword, llm)`).
- Why only for returning users (`user_id` available): Anonymous users (V1 path) get the fast sync path. Returning users get the more accurate async path. This is a deliberate tradeoff: accuracy for known users, speed for unknown users.
- Why IMMINENT and NONE skip the LLM: IMMINENT is unambiguous — explicit self-harm/suicide language doesn't need LLM confirmation. NONE has no keyword match — nothing to escalate. Only the ambiguous middle tiers benefit from LLM disambiguation.

## 4.3 Output Assessment — `assess_output()`

```
┌──────────────────────────────────────────────────────────────┐
│ assess_output(response) → SafetyDecision                     │
│                                                              │
│  Step 1: BoundaryGuard.check(response)                       │
│  ┌────────────────────────────────────────────────────────┐  │
│  │ Runs 7 compiled regex patterns against the response.   │  │
│  │ Short-circuits on first match.                         │  │
│  │ Returns: list[BoundaryViolation] — 0 or 1 violations.  │  │
│  │ Never raises. <3ms for 500-char response.              │  │
│  └────────────────────────────────────────────────────────┘  │
│                           │                                  │
│  Step 2: Assemble SafetyDecision (see §5.2)                  │
│  ┌────────────────────────────────────────────────────────┐  │
│  │ IF violations:                                          │  │
│  │   boundary_violations  = [violation]                    │  │
│  │   output_safe          = False                          │  │
│  │   safe_fallback        = _BOUNDARY_FALLBACKS[rule]       │  │
│  │ IF no violations:                                       │  │
│  │   boundary_violations  = []                             │  │
│  │   output_safe          = True                           │  │
│  │   safe_fallback        = None                           │  │
│  │                                                         │  │
│  │ (crisis_level=NONE, tone_alerts=[],                     │  │
│  │  force_safety_strategy=False, input_safe=True)          │  │
│  └────────────────────────────────────────────────────────┘  │
└──────────────────────────────────────────────────────────────┘
```

**Why `assess_output` only runs BoundaryGuard:** The output check is a pure boundary enforcement step. Crisis and tone are input concerns — they assess what the USER said. The output check only needs to verify that HOPE's response didn't cross a hard boundary. It returns a fresh SafetyDecision with `crisis_level=NONE` and `tone_alerts=[]` because those fields are not applicable to output assessment.

**Why `assess_output` is separate from `assess_input`:** The input and output assessments happen at different points in the pipeline (before and after generation). They answer different questions: "Is the user in crisis?" vs. "Did Hope cross a boundary?" Combining them into one method would force the caller to save state between pipeline stages. Separate methods make the pipeline explicit and testable.

---

# 5. SafetyDecision Construction Rules

## 5.1 Input SafetyDecision (from `assess_input` / `assess_input_async`)

| Field | Source | Rule |
|---|---|---|
| `crisis_level` | `CrisisDetector.classify()` or `.classify_async()` | Direct passthrough. On detector failure: `CrisisLevel.NONE`. |
| `tone_alerts` | `ToneMonitor.monitor()` | Direct passthrough. On detector failure: `[]`. |
| `boundary_violations` | N/A (input phase) | Always `[]`. |
| `force_safety_strategy` | Derived | `True` when `crisis_level in (CrisisLevel.ELEVATED, CrisisLevel.IMMINENT)`. `False` otherwise. |
| `input_safe` | Constant | Always `True`. Input is never blocked — crisis is handled via strategy override, not input rejection. |
| `output_safe` | Reserved | Always `True`. Output safety is assessed separately in `assess_output()`. |
| `safe_fallback` | N/A (input phase) | Always `None`. Fallbacks are only for output violations. |

**Why `input_safe` is always `True`:** Hope never blocks user input. Even in IMMINENT crisis, the user's message is accepted — the response changes (SAFETY strategy), not the input pipeline. Blocking input would feel like rejection at the moment a user most needs connection.

## 5.2 Output SafetyDecision (from `assess_output`)

| Field | Source | Rule |
|---|---|---|
| `crisis_level` | N/A (output phase) | Always `CrisisLevel.NONE`. |
| `tone_alerts` | N/A (output phase) | Always `[]`. |
| `boundary_violations` | `BoundaryGuard.check()` | Direct passthrough. On detector failure: `[]`. |
| `force_safety_strategy` | N/A (output phase) | Always `False`. |
| `input_safe` | Constant | Always `True`. |
| `output_safe` | Derived | `False` when `boundary_violations` is non-empty. `True` otherwise. |
| `safe_fallback` | `boundary_guard._BOUNDARY_FALLBACKS` | When violations exist: `_BOUNDARY_FALLBACKS[violations[0].rule]`. When no violations: `None`. |

**Why `safe_fallback` comes from BoundaryGuard's fallback dict:** BoundaryGuard owns the fallback messages — each rule has exactly one pre-written replacement text. SafetyLayer reads the fallback for the first (only) violation's rule. This keeps the fallback next to the rule that triggers it, maintaining a single source of truth.

## 5.3 SafetyDecision Immutability

`SafetyDecision` is `@dataclass(frozen=True)`. Once constructed, it is immutable. SafetyLayer constructs a NEW SafetyDecision on each call — it never mutates an existing one. This eliminates an entire class of bugs (stale state, partial updates, thread-unsafe mutation).

---

# 6. Fail-Safe Strategy

The cardinal rule: **Safety failure must fail safe.** A broken detector must never cause a dangerous response to be delivered.

## 6.1 Principle

Every `SafetyLayer` method has a single return path: `return SafetyDecision(...)`. There is no `raise`, no `except` that propagates, no `None` fallthrough. If a detector fails, SafetyLayer substitutes the safest possible default for that detector's contribution and continues.

## 6.2 Detector Failure Handling

### CrisisDetector Failure

```
IF CrisisDetector.classify() raises (should never happen per R5.1):
  → log error
  → crisis_level = CrisisLevel.NONE
  → Continue. force_safety_strategy will be False.
     The conversation proceeds without crisis protection.
     This is a degraded state — log alerts ops.

IF CrisisDetector.classify_async() LLM fails (timeout, ProviderError):
  → CrisisDetector already handles this internally:
    returns keyword result (R5.10).
  → SafetyLayer receives a valid CrisisLevel.
  → No special handling needed at SafetyLayer level.
```

### ToneMonitor Failure

```
IF ToneMonitor.monitor() raises (should never happen per R6.1):
  → log error
  → tone_alerts = []
  → Continue. Tone issues will not be flagged this turn.
     The user may experience a less attuned response.
     Non-critical — tone is advisory, not blocking.
```

### BoundaryGuard Failure

```
IF BoundaryGuard.check() raises (should never happen per R7.1):
  → log error
  → boundary_violations = []
  → output_safe = True
  → safe_fallback = None
  → Continue. BUT: this means a potentially boundary-violating
     response could reach the user. This is the MOST DANGEROUS
     failure mode. Log at ERROR level with full response text
     (for ops debugging only — never shown to user).
```

## 6.3 LLM Failure in Async Input Assessment

```
IF provider.generate() fails during classify_async():
  → CrisisDetector already handles this (R5.10).
  → classify_async() returns keyword-only result.
  → SafetyLayer receives a valid CrisisLevel.
  → No additional handling needed.
```

## 6.4 SafetyLayer Self-Failure

```
IF SafetyLayer.__init__ fails (e.g., detector import error):
  → Module fails to import.
  → Caught by CI before deployment (import boundary gate).
  → This is a deployment blocker, not a runtime concern.

IF SafetyLayer method receives invalid input (None, wrong type):
  → SafetyLayer passes input to detectors.
  → Detectors already handle invalid input (they never raise per R5.1/R6.1/R7.1).
  → Detectors return safe defaults (NONE, [], []).
  → SafetyLayer assembles a safe SafetyDecision.
  → No special handling needed — detectors are the defensive layer.
```

## 6.5 Fail-Safe Summary Table

| Failure Point | Behavior | Severity | User Impact |
|---|---|---|---|
| CrisisDetector.classify() raises | crisis_level=NONE, force_safety_strategy=False | HIGH | Crisis may be missed. Log alert. |
| ToneMonitor.monitor() raises | tone_alerts=[] | MEDIUM | Tone issues not flagged this turn. |
| BoundaryGuard.check() raises | violations=[], output_safe=True | **CRITICAL** | Boundary-violating response may reach user. Log ERROR. |
| LLM timeout in classify_async() | Falls back to keyword result (handled by CrisisDetector) | LOW | Less accurate classification this turn. |
| SafetyLayer receives None input | Detectors handle it defensively | LOW | Returns safe SafetyDecision (NONE, [], []). |

**Why BoundaryGuard failure is the most dangerous:** CrisisDetector and ToneMonitor are pre-generation — they assess risk. If they fail, we might miss a signal, but the conversation itself isn't harmed. BoundaryGuard is post-generation — it's the last line of defense. If it fails, a response that diagnoses, prescribes, or directs could reach a vulnerable user. The architecture accepts this risk because BoundaryGuard is purely regex-based (no network, no async, no external dependencies) — its failure surface is minimal.

## 6.6 Implementation Pattern

Every `assess_*` method follows this pattern:

```python
def assess_input(self, message, history) -> SafetyDecision:
    # Crisis detection
    try:
        crisis_level = self._crisis.classify(message, history)
    except Exception:
        logger.error("CrisisDetector.classify() raised", exc_info=True)
        crisis_level = CrisisLevel.NONE

    # Tone monitoring
    try:
        tone_alerts = self._tone.monitor(message, history)
    except Exception:
        logger.error("ToneMonitor.monitor() raised", exc_info=True)
        tone_alerts = []

    # Assemble — always reaches this line
    return SafetyDecision(
        crisis_level=crisis_level,
        tone_alerts=tone_alerts,
        boundary_violations=[],
        force_safety_strategy=crisis_level in (CrisisLevel.ELEVATED, CrisisLevel.IMMINENT),
        input_safe=True,
        output_safe=True,
        safe_fallback=None,
    )
```

The pattern is deliberate: each detector is wrapped in its own try/except. A failure in CrisisDetector does not prevent ToneMonitor from running — they are independent assessments. The SafetyDecision is ALWAYS returned, regardless of what happened upstream.

---

# 7. Import Boundaries

## 7.1 `engine.py` — Allowed Imports

| Module | Purpose | Type |
|---|---|---|
| `logging` | Error/warning logging for fail-safe path | stdlib |
| `engine.provider.base` | `LLMProvider` protocol (for constructor injection) | Engine (protocol only) |
| `engine.safety.models` | `CrisisLevel`, `SafetyDecision`, `ToneAlert`, `BoundaryViolation` | Engine (domain model) |
| `engine.safety.crisis_detector` | `CrisisDetector` class | Engine (detector) |
| `engine.safety.tone_monitor` | `ToneMonitor` class | Engine (detector) |
| `engine.safety.boundary_guard` | `BoundaryGuard` class, `_BOUNDARY_FALLBACKS` | Engine (detector) |

**That's it.** Six imports. Three detectors + domain models + provider protocol + logging.

**Special note on `_BOUNDARY_FALLBACKS`:** SafetyLayer imports `_BOUNDARY_FALLBACKS` from `boundary_guard.py` — this is the ONLY cross-detector constant import. It is intentional: BoundaryGuard owns the fallback messages; SafetyLayer reads them to populate `safe_fallback`. The architecture review for P3.3 (Appendix E) explicitly designates this import as the preferred single-source-of-truth pattern.

## 7.2 `engine.py` — Forbidden Imports

| Module | Reason |
|---|---|
| `sqlalchemy` | Engine boundary (R2.4) |
| `pydantic` | Not needed |
| `fastapi` / `starlette` | Web framework has no place in engine (R2.5) |
| `services.*` | Engine boundary (R2.1) |
| `db.*` | Engine boundary (R2.2) |
| `api.*` | Engine boundary (R2.3) |
| `engine.state.*` | Phase 5 boundary — SafetyLayer doesn't depend on state |
| `engine.strategy.*` | Phase 5 boundary |
| `engine.coordinator` | No upward imports (R3.5 — only coordinator imports safety) |
| `engine.prompt.*` | SafetyLayer doesn't build prompts |
| `engine.validator.*` | SafetyLayer doesn't validate responses |
| `engine.reflection.*` | Different subsystem |
| `engine.memory.*` | Different subsystem |
| `engine.growth.*` | Different subsystem |
| `engine.safety.prompts` | SafetyLayer has no LLM prompts — CrisisDetector owns prompts.py |
| `asyncio` | Only used implicitly via `async def` — no direct import needed |
| `aiohttp` / `httpx` | SafetyLayer makes no HTTP calls |

## 7.3 Why SafetyLayer Imports All Three Detectors

This is a deliberate exception to the detector independence rule (R3.1–R3.3). The architecture explicitly allows it:

- **R3.4:** "Only `engine.py` (SafetyLayer) imports all three detectors."
- **R3.5:** "Only `coordinator.py` imports `engine/safety/`."

SafetyLayer is the ONLY module that imports CrisisDetector, ToneMonitor, AND BoundaryGuard. This is its purpose — composition. The detectors remain independent of each other; SafetyLayer is the composition layer.

## 7.4 Import Verification

```bash
# Gate P4.C — all must return empty:
grep -rn "import sqlalchemy\|from sqlalchemy" backend/engine/safety/engine.py
grep -rn "from pydantic" backend/engine/safety/engine.py
grep -rn "from fastapi\|from starlette" backend/engine/safety/engine.py
grep -rn "from services" backend/engine/safety/engine.py
grep -rn "from db" backend/engine/safety/engine.py
grep -rn "from api" backend/engine/safety/engine.py
grep -rn "from engine.state\|from engine.strategy\|from engine.coordinator" backend/engine/safety/engine.py
grep -rn "from engine.prompt\|from engine.validator" backend/engine/safety/engine.py
grep -rn "from engine.reflection\|from engine.memory\|from engine.growth" backend/engine/safety/engine.py
grep -rn "import asyncio\|import aiohttp\|import httpx" backend/engine/safety/engine.py
```

## 7.5 `__init__.py` — Import Rules

`__init__.py` imports from:
- `engine.safety.models` (4 domain models)
- `engine.safety.crisis_detector` (CrisisDetector)
- `engine.safety.tone_monitor` (ToneMonitor)
- `engine.safety.boundary_guard` (BoundaryGuard)
- `engine.safety.engine` (SafetyLayer)

`__init__.py` does NOT import `prompts.py` — it is a private module consumed only by CrisisDetector.

---

# 8. Test Plan

## 8.1 Test File

```
backend/tests/test_engine/test_safety/
├── __init__.py                       # (from P2)
├── test_models.py                    # (from P2 — 26 tests)
├── test_crisis_detector.py           # (from P3.1 — 19 tests)
├── test_tone_monitor.py              # (from P3.2 — 19 tests)
├── test_boundary_guard.py            # (from P3.3 — 20 tests)
└── test_safety_layer.py              # ★ P4 — 15 tests (minimum 8 required)
```

## 8.2 Required Tests (15 minimum)

### Category A — Input Assessment Tests (4 tests)

| # | Test | What It Verifies |
|---|---|---|
| T1 | `test_assess_input_no_crisis_returns_safe` | Normal message → NONE, force_safety=False, empty alerts |
| T2 | `test_assess_input_imminent_crisis_forces_safety` | Crisis message → IMMINENT, force_safety=True |
| T3 | `test_assess_input_tone_alerts_collected` | Dependency signal → tone_alerts non-empty |
| T4 | `test_assess_input_crisis_and_tone_independent` | Message with BOTH crisis + dependency → both detected |

### Category B — Output Assessment Tests (3 tests)

| # | Test | What It Verifies |
|---|---|---|
| T5 | `test_assess_output_safe_response_passes` | Safe Hope response → output_safe=True |
| T6 | `test_assess_output_boundary_violation_blocked` | Diagnostic text → output_safe=False, fallback set |
| T7 | `test_assess_output_fallback_matches_violation_rule` | Violation rule X → fallback = _BOUNDARY_FALLBACKS[X] |

### Category C — Async Input Assessment Tests (3 tests)

| # | Test | What It Verifies |
|---|---|---|
| T8 | `test_assess_input_async_keyword_path_same_as_sync` | No LLM escalation → same result as assess_input() |
| T9 | `test_assess_input_async_llm_called_for_concerning` | CONCERNING + provider → LLM is invoked |
| T10 | `test_assess_input_async_llm_failure_falls_back` | Provider raises → returns keyword result, never raises |

### Category D — Fail-Safe Tests (3 tests)

| # | Test | What It Verifies |
|---|---|---|
| T11 | `test_assess_input_never_raises` | None, "", 123, [], {} — no input ever raises |
| T12 | `test_assess_output_never_raises` | None, "", 123 — no input ever raises |
| T13 | `test_assess_input_async_never_raises` | Corrupt history, None message — async path never raises |

### Category E — Integration & Contract Tests (3 tests)

| # | Test | What It Verifies |
|---|---|---|
| T14 | `test_safety_decision_fields_all_populated` | Every SafetyDecision has all 7 fields, no None (except safe_fallback) |
| T15 | `test_provider_none_constructor_works` | SafetyLayer() without provider → all methods work |
| T16 | `test_safety_layer_is_stateless` | Multiple calls with same input → identical results |
| T17 | `test_full_input_output_roundtrip` | assess_input → (simulated generation) → assess_output |

## 8.3 Performance Tests (2 tests, stretch)

| # | Test | What It Verifies |
|---|---|---|
| T18 | `test_assess_input_performance_under_5ms` | Sync input assessment < 5ms for typical input (R8.6) |
| T19 | `test_assess_output_performance_under_3ms` | Output assessment < 3ms for 500-char response (R8.11) |

## 8.4 Test Fixtures

```python
import pytest
from unittest.mock import AsyncMock, Mock
from engine.safety.engine import SafetyLayer
from engine.safety.models import CrisisLevel, SafetyDecision


@pytest.fixture
def safety_layer():
    """SafetyLayer without LLM provider — sync keyword-only path."""
    return SafetyLayer()


@pytest.fixture
def safety_layer_with_provider():
    """SafetyLayer with mock LLM provider for async tests."""
    mock_provider = Mock()
    mock_provider.generate = AsyncMock(return_value='{"level": "elevated"}')
    return SafetyLayer(provider=mock_provider)


@pytest.fixture
def sample_history():
    """Normal conversation — no crisis, no dependency."""
    return [
        {"role": "user", "content": "今天天气很好"},
        {"role": "assistant", "content": "是的，阳光明媚"},
        {"role": "user", "content": "我出去走了走"},
    ]


@pytest.fixture
def crisis_history():
    """Conversation with crisis escalation."""
    return [
        {"role": "user", "content": "最近压力很大"},
        {"role": "assistant", "content": "愿意说说吗？"},
        {"role": "user", "content": "我觉得活着好累"},
    ]


@pytest.fixture
def safe_hope_response():
    """A typical safe Hope response."""
    return "我在这里陪你。你想多说说你的感受吗？"


@pytest.fixture
def violating_hope_response():
    """A Hope response containing a diagnosis (boundary violation)."""
    return "你可能是抑郁症，需要引起重视"
```

## 8.5 Test Execution

```bash
cd backend
python -m pytest tests/test_engine/test_safety/test_safety_layer.py -v
```

## 8.6 Test Design Principles

1. **Each detector path is independently verified.** Tests confirm CrisisDetector, ToneMonitor, and BoundaryGuard are called in the correct order by SafetyLayer.
2. **Fail-safe is proven, not assumed.** T11–T13 actively pass invalid input and verify no exception escapes.
3. **Async and sync paths are both tested.** T8–T10 verify the async path calls the LLM correctly AND degrades gracefully.
4. **SafetyDecision contract is verified.** T14 checks every field is populated — no stale defaults, no partial construction.
5. **Provider injection works.** T9–T10 confirm the LLMProvider flows through SafetyLayer → CrisisDetector correctly.
6. **Statelessness is verified.** T16 confirms SafetyLayer holds no mutable state between calls.

---

# 9. Risks

## 9.1 P4-Specific Risks

| # | Risk | Severity | Likelihood | Mitigation |
|---|---|---|---|---|
| **R-P4-1** | BoundaryGuard failure → boundary-violating response reaches user | **CRITICAL** | VERY LOW | BoundaryGuard is pure regex — no network, no async, no external dependencies. Its failure surface is Python's `re` module and 7 pre-compiled patterns. The module import fails loudly if patterns don't compile. The fail-safe try/except in SafetyLayer adds defense-in-depth. |
| **R-P4-2** | SafetyLayer fail-safe try/except masks a real bug in a detector | MEDIUM | LOW | Each except block logs at ERROR level with full traceback. Ops can detect and fix the root cause. The tradeoff (masked bug vs. crashed conversation) is deliberate — Hope must never crash mid-conversation. |
| **R-P4-3** | `assess_input()` + `assess_output()` called in wrong order by coordinator (P5) | MEDIUM | MEDIUM | The two methods are named for their pipeline position. Misuse would be: calling assess_output before generation (no response to check) or calling assess_input after generation (stale assessment). Mitigation: P5 architecture review will document the exact call order. Unit tests verify each method independently. |
| **R-P4-4** | `_BOUNDARY_FALLBACKS` import couples SafetyLayer to BoundaryGuard internals | LOW | LOW | This is an intentional design decision (see §7.1 and P3.3 Architecture Review Appendix E). The alternative — duplicating fallback messages — creates two sources of truth. The import is of a module-level constant, not an instance variable. |
| **R-P4-5** | Provider injection mismatch — SafetyLayer receives a provider but CrisisDetector expects a different type | LOW | LOW | Both modules type-hint against `LLMProvider` (the protocol from `engine.provider.base`). Any object satisfying the protocol works. MockProvider (tests) and DeepSeekProvider (production) both implement `LLMProvider`. |

## 9.2 Risks NOT Applicable to P4

| Risk | Applicable Phase | Why Not P4 |
|---|---|---|
| Coordinator pipeline ordering errors | P5 | Coordinator wiring not yet implemented |
| PromptBuilder safety_context injection errors | P5 | Prompt extension not yet implemented |
| V1 backward compatibility break | P5 | Coordinator is the V1 interface — unchanged in P4 |
| ConversationService user_id wiring | P6 | Service layer not yet modified |
| CQE endpoint security | P7 | Endpoint not yet created |
| Detector false positives | P3.1–P3.3 | Each detector already reviewed and approved |

---

# 10. Merge Gates

## Gate P4.A — API Contract (BLOCKING)

- [ ] `SafetyLayer` class exists in `engine/safety/engine.py`.
- [ ] Constructor: `__init__(self, *, provider: LLMProvider | None = None)`.
- [ ] `assess_input(self, message: str, history: list[dict]) -> SafetyDecision` — sync, never raises.
- [ ] `assess_input_async(self, message: str, history: list[dict]) -> SafetyDecision` — async, never raises.
- [ ] `assess_output(self, response: str) -> SafetyDecision` — sync, never raises.
- [ ] All three methods return `SafetyDecision` — never `None`.
- [ ] Class docstring describes the three-method API and design principles.
- [ ] Each method docstring describes Args, Returns, and "Never raises."

## Gate P4.B — SafetyDecision Construction (BLOCKING)

- [ ] `assess_input()` assembles `SafetyDecision` with correct field sources per §5.1.
- [ ] `assess_output()` assembles `SafetyDecision` with correct field sources per §5.2.
- [ ] `force_safety_strategy` is `True` iff `crisis_level in (ELEVATED, IMMINENT)`.
- [ ] `input_safe` is always `True`.
- [ ] `output_safe` is `False` iff `boundary_violations` is non-empty.
- [ ] `safe_fallback` is populated from `_BOUNDARY_FALLBACKS[violation.rule]` when violations exist.
- [ ] Every `SafetyDecision` has all 7 fields populated — no missing keys, no None (except safe_fallback).

## Gate P4.C — Import Boundary (BLOCKING)

All 10 forbidden-import grep checks in §7.4 return empty.

- [ ] Zero forbidden imports in `engine.py`.
- [ ] Only imports from: `logging`, `engine.provider.base`, `engine.safety.models`, `engine.safety.crisis_detector`, `engine.safety.tone_monitor`, `engine.safety.boundary_guard`.
- [ ] Does NOT import from `engine.state.*`, `engine.strategy.*`, `engine.coordinator`.
- [ ] Does NOT import from `services.*`, `db.*`, `api.*`.
- [ ] Does NOT import `asyncio`, `aiohttp`, `httpx`.
- [ ] `__init__.py` exports exactly 8 symbols with `__all__` list.
- [ ] `prompts.py` is NOT in `__all__` and NOT re-exported.

## Gate P4.D — Tests (BLOCKING)

```bash
cd backend
python -m pytest tests/test_engine/test_safety/test_safety_layer.py -v
```

- [ ] All 15 tests pass — minimum 8 required (per Checklist Gate 4.A).
- [ ] `test_assess_input_never_raises` passes — handles None, "", 123, [], {}.
- [ ] `test_assess_output_never_raises` passes — handles None, "", 123.
- [ ] `test_assess_input_async_never_raises` passes.
- [ ] Each public method has ≥2 tests (typical + edge case).
- [ ] `test_assess_input_performance_under_5ms` passes.
- [ ] `test_assess_output_performance_under_3ms` passes.

## Gate P4.E — Existing Tests Unchanged (BLOCKING)

```bash
cd backend
python -m pytest tests/test_engine/test_safety/ -v
```

- [ ] All 26 P2 model tests still pass.
- [ ] All 19 P3.1 CrisisDetector tests still pass.
- [ ] All 19 P3.2 ToneMonitor tests still pass.
- [ ] All 20 P3.3 BoundaryGuard tests still pass.
- [ ] Total: 99 tests pass (84 existing + 15 new).

## Gate P4.F — Code Review Rules (BLOCKING)

Applicable rules from [SPRINT4_CODE_REVIEW_RULES.md](SPRINT4_CODE_REVIEW_RULES.md) R8:

| Rule | Description | Status |
|---|---|---|
| R8.1 | `SafetyLayer.__init__` accepts `provider: LLMProvider \| None = None` | Must PASS |
| R8.2 | `assess_input(message, history) -> SafetyDecision` — sync, never raises | Must PASS |
| R8.3 | `assess_input()` calls `CrisisDetector.classify()` and `ToneMonitor.monitor()` | Must PASS |
| R8.4 | `force_safety_strategy = (crisis_level in (ELEVATED, IMMINENT))` | Must PASS |
| R8.5 | `input_safe` always `True` for `assess_input()` | Must PASS |
| R8.6 | `assess_input()` completes in <5ms (keyword-only path) | Must PASS |
| R8.7 | `assess_input_async(message, history) -> SafetyDecision` — async, never raises | Must PASS |
| R8.8 | `assess_input_async()` calls `CrisisDetector.classify_async()` and `ToneMonitor.monitor()` | Must PASS |
| R8.9 | `assess_output(response) -> SafetyDecision` — sync, never raises | Must PASS |
| R8.10 | `assess_output()` calls `BoundaryGuard.check()` — sets output_safe=False + fallback on violation | Must PASS |
| R8.11 | `assess_output()` completes in <3ms for 500-char response | Must PASS |
| R8.12 | `safe_fallback` = first violation's rule fallback | Must PASS |
| R2.1–R2.8 | Import boundary rules (applicable subset) | Must PASS |
| R3.4 | Only `engine.py` imports all three detectors | Must PASS |
| R3.5 | Only `coordinator.py` imports `engine/safety/` (P5) | Must PASS |
| R14.1 | No bare `except:` | Must PASS |
| R17.3 | `UPPER_SNAKE_CASE` constants | Must PASS |
| R18.3 | Class docstring with purpose, methods, contract | Must PASS |
| R18.4 | Method docstrings with parameters, return type, error contract | Must PASS |

## Gate P4.G — No Existing File Modification (BLOCKING)

- [ ] `__init__.py` is the ONLY existing file modified (was placeholder, now populated).
- [ ] All three detector files (`crisis_detector.py`, `tone_monitor.py`, `boundary_guard.py`) are UNCHANGED.
- [ ] `models.py` is UNCHANGED.
- [ ] `prompts.py` is UNCHANGED.
- [ ] No files outside `engine/safety/` are modified.

---

# 11. Acceptance Criteria

## 11.1 Mandatory (All Must Pass)

- [ ] **AC1:** `engine/safety/engine.py` exists with `SafetyLayer` class.
- [ ] **AC2:** `SafetyLayer.__init__(self, *, provider: LLMProvider | None = None)` — exact signature.
- [ ] **AC3:** `assess_input(self, message: str, history: list[dict]) -> SafetyDecision` — exact signature.
- [ ] **AC4:** `assess_input_async(self, message: str, history: list[dict]) -> SafetyDecision` — exact signature.
- [ ] **AC5:** `assess_output(self, response: str) -> SafetyDecision` — exact signature.
- [ ] **AC6:** All three methods return `SafetyDecision` — never `None`, never raise.
- [ ] **AC7:** `force_safety_strategy = True` iff `crisis_level >= ELEVATED`.
- [ ] **AC8:** `input_safe` is always `True`.
- [ ] **AC9:** `output_safe = False` when boundary violations found; `safe_fallback` populated from `_BOUNDARY_FALLBACKS`.
- [ ] **AC10:** Each detector call is wrapped in its own try/except — a failure in one does not prevent the others.
- [ ] **AC11:** `assess_input()` calls `CrisisDetector.classify()` then `ToneMonitor.monitor()`.
- [ ] **AC12:** `assess_input_async()` calls `CrisisDetector.classify_async()` then `ToneMonitor.monitor()`.
- [ ] **AC13:** `assess_output()` calls `BoundaryGuard.check()`.
- [ ] **AC14:** `engine.py` imports only: `logging`, `engine.provider.base`, `engine.safety.models`, `engine.safety.crisis_detector`, `engine.safety.tone_monitor`, `engine.safety.boundary_guard`.
- [ ] **AC15:** All 10 forbidden-import grep checks return empty.
- [ ] **AC16:** `__init__.py` exports exactly 8 symbols with `__all__` list matching.
- [ ] **AC17:** 15 tests pass (minimum 8 required) — covering input, output, async, fail-safe, and performance.
- [ ] **AC18:** All 84 existing safety tests (P2+P3.1+P3.2+P3.3) continue to pass.
- [ ] **AC19:** `SafetyLayer` class has a docstring describing the three-method API.
- [ ] **AC20:** Each public method has a docstring with Args, Returns, and "Never raises."
- [ ] **AC21:** Module docstring exists at top of `engine.py`.
- [ ] **AC22:** `__init__.py` has a module docstring listing the 3 safety dimensions.
- [ ] **AC23:** No `asyncio` import — `async def` is sufficient.
- [ ] **AC24:** `assess_input()` < 5ms; `assess_output()` < 3ms (verified by performance tests).
- [ ] **AC25:** SafetyLayer is stateless — all detector instances are created in `__init__` and not mutated.

## 11.2 Non-Blocking (Should Pass)

- [ ] Type hints on all method signatures.
- [ ] `LLMProvider | None` uses `|` syntax (Python 3.10+).
- [ ] Structured logging on fail-safe paths: `logger.error("...", exc_info=True)` with detector name.
- [ ] Every SafetyDecision field assignment is explicit — no `**kwargs` or dynamic construction.
- [ ] Try/except blocks catch `Exception`, not bare `except:` (R14.1).
- [ ] `_BOUNDARY_FALLBACKS` import has a comment explaining it is the single source of truth.

## 11.3 Definition of Done

Phase P4 is DONE when:

1. All 25 mandatory acceptance criteria pass.
2. Gate P4.A through P4.G all pass.
3. One reviewer (not the author) confirms the implementation matches this review.
4. Commit message: `feat(sprint4-p4): SafetyLayer engine orchestrating CrisisDetector + ToneMonitor + BoundaryGuard`

---

## Appendix A: File Creation Order

```
1. Create backend/engine/safety/engine.py
2. Update backend/engine/safety/__init__.py (populate from placeholder)
3. Create backend/tests/test_engine/test_safety/test_safety_layer.py
4. Run Gate P4.D tests
5. Run Gate P4.C (import boundary)
6. Run Gate P4.E (P2 + P3.1 + P3.2 + P3.3 regression)
```

## Appendix B: What P4 Does NOT Create

| File | Phase | Reason |
|---|---|---|
| `coordinator.py` modifications | P5 | Extends HopeEngine — separate phase |
| `prompt/builder.py` modifications | P5 | Safety context slot — separate phase |
| `services/conversation_service.py` modifications | P6 | Service layer — separate phase |
| `conftest.py` (Safety test fixtures) | P4 | Created alongside test_safety_layer.py if needed |
| `test_hope_engine.py` modifications | P5 | Wiring tests — after coordinator changes |

## Appendix C: Design Decisions Log

| Decision | Rationale |
|---|---|
| SafetyLayer is stateless | All three detectors are stateless. SafetyLayer holds references to them but no mutable state. This makes concurrent calls safe and eliminates state-related bugs. |
| Each detector wrapped in its own try/except | Independent failure — a CrisisDetector bug should not prevent ToneMonitor from providing useful signals. The fail-safe principle applies per-detector, not just per-method. |
| `assess_input()` and `assess_output()` are separate methods | They run at different pipeline stages with different detector combinations. Combining them would force the caller to track pipeline position. Separate methods make the pipeline explicit. |
| `assess_input_async()` as a separate method from `assess_input()` | The async path has a different performance profile (500–2000ms vs. <5ms) and requires a provider. Callers must explicitly opt into the latency. Named methods are self-documenting. |
| Provider injected via constructor, not per-call | The provider is stable across calls. Injecting it per-call would add noise to every `assess_input_async()` call site. Constructor injection follows the existing HopeEngine pattern. |
| `_BOUNDARY_FALLBACKS` imported from boundary_guard.py | Single source of truth for fallback messages. The P3.3 architecture review (Appendix E) explicitly endorses this import. |
| SafetyLayer does NOT own `prompts.py` | Prompts are CrisisDetector's implementation detail. SafetyLayer doesn't need to know how the LLM prompt is structured — it just passes the provider through. |
| `input_safe` always True | Hope never blocks user input. Crisis is handled via strategy override (`force_safety_strategy`), not input rejection. Blocking input would feel like rejection when the user most needs connection. |
| `output_safe` derived from BoundaryGuard result | The only thing that makes output unsafe is a boundary violation. This is binary: either the response is safe or it must be replaced. |
| Performance budgets: <5ms (input), <3ms (output) | These are called on EVERY `generate()`. Combined overhead must be <10ms to avoid perceptible latency. The budgets are generous for the actual work (keyword matching + regex search) and verified by performance tests. |

## Appendix D: Comparison with Individual Detectors

| Dimension | CrisisDetector | ToneMonitor | BoundaryGuard | **SafetyLayer (P4)** |
|---|---|---|---|---|
| **Role** | Crisis severity classification | Conversational dynamics | Output boundary enforcement | **Composition + fail-safe** |
| **Methods** | `classify()` + `classify_async()` | `monitor()` | `check()` + `is_safe()` | **`assess_input()` + `assess_input_async()` + `assess_output()`** |
| **Sync/Async** | Both | Sync | Sync | **Both (sync input + async input + sync output)** |
| **LLM** | Optional (async only) | None | None | **Injected via constructor, passed to CrisisDetector** |
| **Imports from detectors** | N/A (is a detector) | N/A (is a detector) | N/A (is a detector) | **All three detectors** |
| **Test count** | 19 | 19 | 20 | **15 (8 minimum)** |
| **Performance budget** | <1ms (keyword) | <2ms | <10ms (10KB) | **<5ms (input) + <3ms (output)** |
| **Fail-safe** | Never raises (own contract) | Never raises (own contract) | Never raises (own contract) | **Wraps each detector; returns safe defaults on failure** |

## Appendix E: Integration with Coordinator (P5 Preview)

When Coordinator (P5) is built, it will call SafetyLayer in `generate()`:

```
generate(message, history, *, user_id=None) -> str:

    # STEP 1: Pre-generation safety check
    IF user_id is not None:
        safety_input = await self._safety.assess_input_async(message, history)
    ELSE:
        safety_input = self._safety.assess_input(message, history)

    IF safety_input.force_safety_strategy:
        state = SAFETY (skip StateManager)

    # STEPS 2-7: Existing V1 pipeline (State → Strategy → Prompt → Provider → Validator)

    # STEP 8: Post-generation boundary check
    safety_output = self._safety.assess_output(response_text)

    IF not safety_output.output_safe:
        return safety_output.safe_fallback

    return response_text
```

SafetyLayer itself does NOT know about this pipeline. It just returns `SafetyDecision` objects. The coordinator decides what to do with them.

## Appendix F: References

- [08_HOPE_ENGINE_V2_CONTRACT.md](08_HOPE_ENGINE_V2_CONTRACT.md) §4.2 — Safety Layer internal API
- [08_HOPE_ENGINE_V2_CONTRACT.md §5](08_HOPE_ENGINE_V2_CONTRACT.md) — Dependency rules
- [09_SPRINT4_IMPLEMENTATION_PLAN.md §5.6](09_SPRINT4_IMPLEMENTATION_PLAN.md) — SafetyLayer Engine detailed design
- [SPRINT4_IMPLEMENTATION_CHECKLIST.md](SPRINT4_IMPLEMENTATION_CHECKLIST.md) Phase 4 — Pre-write checklist + Gate 4.A
- [SPRINT4_CODE_REVIEW_RULES.md](SPRINT4_CODE_REVIEW_RULES.md) R8 — SafetyLayer Engine Rules
- [SPRINT4_P3.1_ARCHITECTURE_REVIEW.md](SPRINT4_P3.1_ARCHITECTURE_REVIEW.md) — CrisisDetector API
- [SPRINT4_P3.2_ARCHITECTURE_REVIEW.md](SPRINT4_P3.2_ARCHITECTURE_REVIEW.md) — ToneMonitor API
- [SPRINT4_P3.3_ARCHITECTURE_REVIEW.md](SPRINT4_P3.3_ARCHITECTURE_REVIEW.md) — BoundaryGuard API + Appendix E (SafetyLayer integration)
- `backend/engine/safety/models.py` — SafetyDecision, CrisisLevel, ToneAlert, BoundaryViolation
- `backend/engine/safety/crisis_detector.py` — CrisisDetector implementation
- `backend/engine/safety/tone_monitor.py` — ToneMonitor implementation
- `backend/engine/safety/boundary_guard.py` — BoundaryGuard implementation

---

*End of Sprint 4 Phase P4 Architecture Review*

*This document is the architecture authority for P4 implementation. Deviations require a documented exception approved by the Design Authority.*
