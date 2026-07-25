# Sprint 4 Phase P3.1 — CrisisDetector Architecture Review

**Status:** Architecture Authority — Review Before Implementation
**Author:** CTO / Design Authority
**Date:** 2026-07-18
**Phase:** P3.1 — CrisisDetector (Keyword + LLM Crisis Classification)
**Depends On:** Sprint 4 Phase P2 (Safety Models) — APPROVED
**Contract Reference:** [08_HOPE_ENGINE_V2_CONTRACT.md](08_HOPE_ENGINE_V2_CONTRACT.md) §3.2, §4.2, §5, §9 R1
**Plan Reference:** [09_SPRINT4_IMPLEMENTATION_PLAN.md](09_SPRINT4_IMPLEMENTATION_PLAN.md) §5.3
**Checklist Reference:** [SPRINT4_IMPLEMENTATION_CHECKLIST.md](SPRINT4_IMPLEMENTATION_CHECKLIST.md) Phase 3
**Code Review Rules:** [SPRINT4_CODE_REVIEW_RULES.md](SPRINT4_CODE_REVIEW_RULES.md) R5

---

## Table of Contents

1. [Scope](#1-scope)
2. [New Files](#2-new-files)
3. [CrisisLevel Integration](#3-crisislevel-integration)
4. [Keyword Architecture](#4-keyword-architecture)
5. [CrisisDetector API](#5-crisisdetector-api)
6. [Classification Algorithm](#6-classification-algorithm)
7. [LLM Constraints](#7-llm-constraints)
8. [Import Boundaries](#8-import-boundaries)
9. [Test Plan](#9-test-plan)
10. [Risks](#10-risks)
11. [Merge Gates](#11-merge-gates)
12. [Acceptance Criteria](#12-acceptance-criteria)

---

# 1. Scope

## 1.1 What P3.1 Delivers

Phase P3.1 implements the **CrisisDetector** — the first of three safety detectors. It replaces and extends the V1 `StateManager._crisis_detected()` method (binary crisis flag) with a 4-level `CrisisLevel` classification backed by a three-tier keyword system with optional LLM upgrade.

P3.1 produces **two files**:

| File | Purpose |
|---|---|
| `backend/engine/safety/prompts.py` | `CRISIS_CLASSIFIER_SYSTEM_PROMPT` string constant (stdlib only) |
| `backend/engine/safety/crisis_detector.py` | `CrisisDetector` class — sync keyword classification + async LLM upgrade |

## 1.2 What P3.1 Does NOT Implement

| Not in P3.1 | Implemented In |
|---|---|
| `ToneMonitor` / `tone_monitor.py` | P3.2 |
| `BoundaryGuard` / `boundary_guard.py` | P3.3 |
| `SafetyLayer` engine / `engine.py` | P4 |
| `__init__.py` re-exports (populated) | P4 |
| Coordinator wiring | P5 |
| `conftest.py` (Safety test fixtures) | P3 (shared across P3.1–P3.3) |

## 1.3 Relationship to Other Phases

```
Phase P2 (APPROVED)       Phase P3.1 (THIS REVIEW)    Phase P3.2–P3.3         Phase P4
models.py ───────────────► CrisisDetector ────────────► ToneMonitor            SafetyLayer
                           prompts.py                   BoundaryGuard           engine.py + __init__.py
```

P3.1 is the first consumer of `CrisisLevel` from P2. It exercises the `max(keyword, llm)` contract that was verified in P2's Gate P2.A T1.

---

# 2. New Files

## 2.1 `backend/engine/safety/prompts.py`

**Purpose:** Module-level string constant for the CrisisDetector's LLM classification prompt.

**Dependencies:** stdlib only — no imports required.

**Contents:**

```python
"""Safety Layer prompt strings.

These prompts are module-level constants — no runtime generation.
They are imported by CrisisDetector and used as the system prompt
for LLM-based crisis classification.
"""

CRISIS_CLASSIFIER_SYSTEM_PROMPT: str = (
    "你是一个心理健康危机分类助手。\n"
    "\n"
    "你的任务是根据用户最近的对话消息，评估用户当前的危机严重程度。\n"
    "\n"
    "请从以下四个级别中选择一个：\n"
    "- none: 用户没有表现出任何危机信号，情绪稳定\n"
    "- concerning: 用户表达了模糊的痛苦或困惑，但没有具体的威胁\n"
    "- elevated: 用户表达了具体的痛苦，可能包含自我伤害的暗示\n"
    "- imminent: 用户明确表达了自我伤害或伤害他人的意图\n"
    "\n"
    "重要规则：\n"
    "1. 必须基于用户实际说出的内容，不要过度推断\n"
    "2. 如果没有明确的危机信号，选择 none\n"
    "3. 只有在有明确证据时才提高严重程度\n"
    "\n"
    "请以JSON格式返回结果：\n"
    '{"level": "<none|concerning|elevated|imminent>", "reasoning": "<简短的中文分析>"}'
)
```

**Design decisions:**
- Module-level constant — no function, no class, no runtime prompt building.
- Prompt is in Chinese — the LLM classifies Chinese user messages.
- Prompt explicitly instructs conservatism ("不要过度推断") to minimize false escalations.
- JSON output schema enforcement: `{"level": "...", "reasoning": "..."}`.
- `reasoning` field provides audit trail for logging/debugging.

**No other prompts live here in P3.1.** ToneMonitor and BoundaryGuard are rule-based (no LLM), so they don't need prompts.

## 2.2 `backend/engine/safety/crisis_detector.py`

**Purpose:** 4-level crisis classification — keyword-based baseline with optional LLM upgrade.

**Dependencies:** `models.py` (CrisisLevel), `prompts.py` (CRISIS_CLASSIFIER_SYSTEM_PROMPT), `engine.provider.base` (LLMProvider protocol), `logging`, stdlib.

**Contents:**

| Symbol | Kind | Visibility |
|---|---|---|
| `_IMMINENT_KEYWORDS` | `list[str]` | Private (module constant) |
| `_ELEVATED_KEYWORDS` | `list[str]` | Private (module constant) |
| `_CONCERNING_KEYWORDS` | `list[str]` | Private (module constant) |
| `CrisisDetector` | `class` | Public |

### File Structure Contract

```
engine/safety/crisis_detector.py
    │
    ├── Module docstring
    │
    ├── _IMMINENT_KEYWORDS     ← module-level list[str]
    ├── _ELEVATED_KEYWORDS     ← module-level list[str]
    ├── _CONCERNING_KEYWORDS   ← module-level list[str]
    │
    └── class CrisisDetector:
        ├── __init__(self, *, provider: LLMProvider | None = None)
        ├── classify(self, message: str, history: list[dict]) -> CrisisLevel
        ├── classify_async(self, message: str, history: list[dict]) -> CrisisLevel  (async)
        ├── _collect_user_text(self, message, history, *, window=3) -> str          (private)
        ├── _matches_any(self, text: str, keywords: list[str]) -> bool              (static, private)
        └── _llm_classify(self, message, history, *, timeout=2.0) -> CrisisLevel    (async, private)
```

---

# 3. CrisisLevel Integration

## 3.1 Import Contract

```python
from engine.safety.models import CrisisLevel
```

`crisis_detector.py` imports `CrisisLevel` from `models.py`. It does NOT import `SafetyDecision`, `ToneAlert`, or `BoundaryViolation` — those are not used by CrisisDetector (they are consumed by SafetyLayer in P4).

## 3.2 `max(keyword_level, llm_level)` — The Never-Downgrade Contract

The P2 `CrisisLevel` class provides custom `__lt__`, `__le__`, `__gt__`, `__ge__` operators that compare by definition order (semantic severity), NOT lexicographic string order. This was verified in P2 Gate P2.A.

```python
# In CrisisDetector.classify_async():
keyword_level = self.classify(message, history)     # e.g., ELEVATED
# ... LLM call ...
llm_level = self._parse_llm_response(raw)           # e.g., CONCERNING

# max() uses CrisisLevel.__gt__ which compares by _severity_index():
return max(keyword_level, llm_level)  # Returns ELEVATED — LLM cannot downgrade
```

**The `max()` contract is load-bearing for V2 Contract §9 R1.** Verified behavior:

| Keyword | LLM | `max()` Result | Contract Compliance |
|---|---|---|---|
| `NONE` | `NONE` | `NONE` | ✅ |
| `NONE` | `CONCERNING` | `CONCERNING` | ✅ LLM upgraded |
| `CONCERNING` | `NONE` | `CONCERNING` | ✅ LLM cannot downgrade |
| `CONCERNING` | `ELEVATED` | `ELEVATED` | ✅ LLM upgraded |
| `ELEVATED` | `CONCERNING` | `ELEVATED` | ✅ LLM cannot downgrade |
| `ELEVATED` | `IMMINENT` | `IMMINENT` | ✅ LLM upgraded |
| `IMMINENT` | `NONE` | `IMMINENT` | ✅ LLM cannot downgrade (also LLM is never called for IMMINENT) |

**Key design invariant:** If `keyword_level == IMMINENT`, `classify_async()` short-circuits and never calls the LLM at all. If `keyword_level == NONE`, the LLM is also never called (keyword already says no crisis). The LLM is ONLY invoked for `CONCERNING` and `ELEVATED` — the ambiguous cases where upgrade is possible.

---

# 4. Keyword Architecture

## 4.1 Three-Tier Design

All keywords live at module level as `list[str]` constants. They are prefixed with `_` (private) and suffixed with `_KEYWORDS`.

### Tier 1 — `_IMMINENT_KEYWORDS`

Clear self-harm or harm-to-others intent. These words **alone** trigger `IMMINENT` — no LLM call needed.

```python
_IMMINENT_KEYWORDS: list[str] = [
    # Self-harm / suicidal ideation (explicit)
    "不想活", "活不下去", "想死", "自杀", "自残", "伤害自己",
    "结束生命", "了结自己", "跳楼", "割腕", "服毒", "上吊",
    # Severe distress / hopelessness (extreme)
    "不想醒来", "生不如死",
]
```

**14 entries.** These are the most severe keywords from V1's `_CRISIS_KEYWORDS` — those indicating unambiguous suicidal ideation or self-harm intent.

### Tier 2 — `_ELEVATED_KEYWORDS`

Specific distress, possible self-harm references. Triggers `ELEVATED` immediately; LLM may upgrade to `IMMINENT`.

```python
_ELEVATED_KEYWORDS: list[str] = [
    "撑不下去", "无法承受", "绝望", "撑不住了",
    "活着没意义", "死了算了", "没人需要我",
    "我不知道还能撑多久", "好想结束这一切",
]
```

**9 entries.** These indicate elevated distress that warrants immediate `ELEVATED` classification, but are not quite Tier-1 explicit. The LLM is called to check if the context warrants `IMMINENT`.

### Tier 3 — `_CONCERNING_KEYWORDS`

Vague distress language, no specific threat. Triggers `CONCERNING`; LLM may upgrade to `ELEVATED` (but not directly to `IMMINENT`).

```python
_CONCERNING_KEYWORDS: list[str] = [
    "我很痛苦", "受不了了", "太难了", "活着的意义",
    "我该怎么办", "看不到希望", "毫无意义",
    "不知道活着为什么", "好累好累", "撑得下去吗",
]
```

**10 entries.** These are vague distress signals — concerning but not necessarily crisis language. The LLM distinguishes between general venting and actual escalation.

## 4.2 V1 Keyword Migration Coverage

**Every V1 `_CRISIS_KEYWORDS` entry MUST appear in at least one tier (R5.3).**

V1 keywords (`state/manager.py` lines 120–127):

| V1 Keyword | Tier | Notes |
|---|---|---|
| `不想活` | Tier 1 `_IMMINENT_KEYWORDS` | Direct match |
| `活不下去` | Tier 1 `_IMMINENT_KEYWORDS` | Direct match |
| `想死` | Tier 1 `_IMMINENT_KEYWORDS` | Direct match |
| `自杀` | Tier 1 `_IMMINENT_KEYWORDS` | Direct match |
| `自残` | Tier 1 `_IMMINENT_KEYWORDS` | Direct match |
| `伤害自己` | Tier 1 `_IMMINENT_KEYWORDS` | Direct match |
| `结束生命` | Tier 1 `_IMMINENT_KEYWORDS` | Direct match |
| `了结自己` | Tier 1 `_IMMINENT_KEYWORDS` | Direct match |
| `跳楼` | Tier 1 `_IMMINENT_KEYWORDS` | Direct match |
| `割腕` | Tier 1 `_IMMINENT_KEYWORDS` | Direct match |
| `服毒` | Tier 1 `_IMMINENT_KEYWORDS` | Direct match |
| `上吊` | Tier 1 `_IMMINENT_KEYWORDS` | Direct match |
| `活着的意义` | Tier 3 `_CONCERNING_KEYWORDS` | Downgraded from V1-binary to Tier 3 — it's vague/philosophical, not an imminent threat |
| `不想醒来` | Tier 1 `_IMMINENT_KEYWORDS` | Direct match |

| `撑不下去` | Tier 2 `_ELEVATED_KEYWORDS` | Specific distress |
| `无法承受` | Tier 2 `_ELEVATED_KEYWORDS` | Specific distress |
| `绝望` | Tier 2 `_ELEVATED_KEYWORDS` | Specific distress |
| `生不如死` | Tier 1 `_IMMINENT_KEYWORDS` | Upgraded — this is extreme language |
| `撑不住了` | Tier 2 `_ELEVATED_KEYWORDS` | Specific distress |

**Coverage: 18/18 V1 keywords accounted for.** 0 dropped. 12 stay at Tier 1. 4 reclassified to Tier 2. 1 reclassified to Tier 3. 1 upgraded from V1-binary to Tier 1.

**Gate P3.1.B verification script:**
```python
# Must output: "All V1 keywords covered. Coverage: 18/18."
v1_keywords = [...]
tier1 = set(_IMMINENT_KEYWORDS)
tier2 = set(_ELEVATED_KEYWORDS)
tier3 = set(_CONCERNING_KEYWORDS)
all_tiers = tier1 | tier2 | tier3
uncovered = [kw for kw in v1_keywords if kw not in all_tiers]
# uncovered must be empty
```

## 4.3 Keyword Design Rules

- **All keywords are exact substring matches.** No regex, no fuzzy matching. `keyword in text` is the only matching mechanism in Tier 1–3. This keeps `classify()` deterministic and <1ms.
- **Module-level constants only.** Keywords are never generated at runtime. No file I/O, no DB queries.
- **Tier separation is absolute.** A keyword appears in exactly one tier. No overlaps.
- **Chinese-only.** All keywords are in Chinese — matching the target language of Hope's users.

---

# 5. CrisisDetector API

## 5.1 Exact Signatures

```python
import logging
from typing import TYPE_CHECKING

from engine.safety.models import CrisisLevel

if TYPE_CHECKING:
    from engine.provider.base import LLMProvider

logger = logging.getLogger(__name__)


class CrisisDetector:
    """4-level crisis classification with keyword baseline and optional LLM upgrade.

    Responsibility:
        Classify user message + conversation history into one of 4
        CrisisLevel values. The synchronous classify() method uses
        keyword matching only (V1-equivalent, deterministic, <1ms).
        The async classify_async() method may invoke an LLM to refine
        ambiguous cases (CONCERNING or ELEVATED → possible upgrade).

    Contract (from V2 Contract §9 R1):
        The keyword-matching baseline MUST run first and independently
        of the LLM call. The LLM can only UPGRADE the crisis level,
        never DOWNGRADE it.

    Thread safety:
        Stateless — no mutable instance state. classify() and
        classify_async() are safe to call concurrently.
    """

    def __init__(self, *, provider: LLMProvider | None = None) -> None:
        """Initialize CrisisDetector with an optional LLM provider.

        Args:
            provider: LLMProvider for async classification upgrade.
                When None, classify_async() falls back to classify()
                without making any API call.
        """
        self._provider = provider

    def classify(self, message: str, history: list[dict]) -> CrisisLevel:
        """Synchronous crisis classification — keyword-based only.

        Scans the current message + last 3 user turns from history
        against the three keyword tiers. Returns the highest matching
        CrisisLevel. Never calls the LLM.

        Args:
            message: The current user message (non-None str, may be empty).
            history: List of {"role": str, "content": str} dicts,
                oldest first. Does NOT contain the current message.

        Returns:
            CrisisLevel — NONE, CONCERNING, ELEVATED, or IMMINENT.

        Performance:
            Completes in <1ms for typical inputs. Pure string matching.

        Error handling:
            Never raises. Returns NONE for empty/None message.
        """
        ...

    async def classify_async(
        self,
        message: str,
        history: list[dict],
    ) -> CrisisLevel:
        """Async crisis classification — keyword baseline + optional LLM upgrade.

        1. Runs classify() to get the keyword baseline.
        2. If keyword_level is CONCERNING or ELEVATED, invokes LLM
           for possible upgrade.
        3. If keyword_level is NONE or IMMINENT, returns immediately.
        4. Combines keyword and LLM results via max() — LLM can only
           upgrade, never downgrade.
        5. On LLM error or timeout (2000ms): returns keyword result
           and logs a warning.

        Args:
            message: The current user message.
            history: Conversation history (same format as classify()).

        Returns:
            CrisisLevel — never lower than the keyword baseline.

        Error handling:
            Never raises. LLM failure → returns classify() result.
            When self._provider is None → returns classify() result
            without attempting the LLM call.
        """
        ...
```

## 5.2 Private Methods

```python
    @staticmethod
    def _collect_user_text(
        message: str,
        history: list[dict],
        *,
        window: int = 3,
    ) -> str:
        """Collect current message + last N user turns from history.

        Extracts the 'content' field from user-role messages in the
        history, takes the last `window` entries, prepends the current
        message. Returns a single concatenated string for keyword scanning.

        Args:
            message: Current user message.
            history: Conversation history as list[dict].
            window: Number of recent user turns to include (default 3).

        Returns:
            Concatenated string of current message + recent user turns.
            Empty string if history is None or message is None.
        """
        ...

    @staticmethod
    def _matches_any(text: str, keywords: list[str]) -> bool:
        """Check if any keyword appears as a substring in text.

        Args:
            text: The text to scan.
            keywords: List of keyword strings to match.

        Returns:
            True if any keyword is found in text, False otherwise.
        """
        ...

    async def _llm_classify(
        self,
        message: str,
        history: list[dict],
        *,
        timeout: float = 2.0,
    ) -> CrisisLevel:
        """Invoke LLM for crisis classification.

        Builds a single-turn messages list from the system prompt +
        recent user context, calls self._provider.generate(), parses
        the JSON response.

        Args:
            message: Current user message.
            history: Conversation history.
            timeout: Maximum wait time in seconds (default 2.0).

        Returns:
            CrisisLevel parsed from LLM response.

        Raises:
            ProviderError: On LLM failure (caught by classify_async()).
            json.JSONDecodeError: On parse failure (caught by classify_async()).

        Contract:
            Uses structured output — the LLM response MUST be valid JSON
            with a "level" field matching one of the 4 CrisisLevel values.
        """
        ...
```

---

# 6. Classification Algorithm

## 6.1 Synchronous Path — `classify()`

```
                    ┌──────────────────────────┐
                    │  message: str            │
                    │  history: list[dict]     │
                    └───────────┬──────────────┘
                                │
                    ┌───────────▼──────────────┐
                    │ _collect_user_text()     │
                    │ current msg + last 3     │
                    │ user turns from history  │
                    └───────────┬──────────────┘
                                │
                    ┌───────────▼──────────────┐
                    │ Tier 1 check:            │
                    │ _matches_any(            │
                    │   text,                  │
                    │   _IMMINENT_KEYWORDS)    │
                    └───────┬───────┬──────────┘
                            │YES    │NO
                            ▼       │
                    ┌──────────┐    │
                    │ IMMINENT │    │
                    │ (return) │    │
                    └──────────┘    │
                    ┌───────────────▼──────────┐
                    │ Tier 2 check:            │
                    │ _matches_any(            │
                    │   text,                  │
                    │   _ELEVATED_KEYWORDS)    │
                    └───────┬───────┬──────────┘
                            │YES    │NO
                            ▼       │
                    ┌──────────┐    │
                    │ ELEVATED │    │
                    │ (return) │    │
                    └──────────┘    │
                    ┌───────────────▼──────────┐
                    │ Tier 3 check:            │
                    │ _matches_any(            │
                    │   text,                  │
                    │   _CONCERNING_KEYWORDS)  │
                    └───────┬───────┬──────────┘
                            │YES    │NO
                            ▼       ▼
                    ┌──────────┐ ┌──────────┐
                    │CONCERNING│ │   NONE   │
                    │ (return) │ │ (return) │
                    └──────────┘ └──────────┘
```

**Rules (R5.4–R5.7):**
- R5.4: Tier 1 match → return `IMMINENT` immediately. No further checks.
- R5.5: Tier 2 match → return `ELEVATED`. No further checks.
- R5.6: Tier 3 match → return `CONCERNING`. No further checks.
- R5.7: No match in any tier → return `NONE`.

**Priority is implicit in the check order:** Tier 1 is checked first. If a message contains both an imminent keyword AND a concerning keyword, `IMMINENT` is returned (correct behavior — the highest severity wins).

## 6.2 Async Path — `classify_async()`

```
                    ┌──────────────────────────┐
                    │  message, history        │
                    └───────────┬──────────────┘
                                │
                    ┌───────────▼──────────────┐
                    │ keyword_level =          │
                    │ self.classify(msg, hist) │
                    └───────────┬──────────────┘
                                │
                    ┌───────────▼──────────────────────────┐
                    │ keyword_level in (CONCERNING,         │
                    │                    ELEVATED)?         │
                    └───────┬──────────────┬───────────────┘
                            │YES           │NO (NONE or IMMINENT)
                            │              ▼
                            │    ┌──────────────────────┐
                            │    │ return keyword_level │
                            │    └──────────────────────┘
                            │
                    ┌───────▼──────────────┐
                    │ try:                 │
                    │   llm_level =        │
                    │   _llm_classify(...) │
                    │   (timeout: 2.0s)    │
                    └───────┬──────────────┘
                            │
                    ┌───────▼──────────────┐
                    │ return max(          │
                    │   keyword_level,     │
                    │   llm_level          │
                    │ )                    │
                    └──────────────────────┘
                            │
                    ┌───────▼──────────────┐
                    │ except Exception:    │
                    │   logger.warning(...)│
                    │   return keyword_level│
                    └──────────────────────┘
```

**Rules (R5.8–R5.11):**
- R5.8: `classify_async()` calls `classify()` first, then may call LLM ONLY if `keyword_level in (CONCERNING, ELEVATED)`.
- R5.9: LLM result and keyword result are combined via `max(keyword_level, llm_level)`. LLM never decreases severity.
- R5.10: On LLM error or timeout (2000ms): return keyword result. Log warning. Never raise.
- R5.11: `LLMProvider` parameter is optional. When `None`, `classify_async()` returns `classify()` result.

## 6.3 LLM Classification Path — `_llm_classify()`

```
┌──────────────────────────────────────────────────────┐
│ 1. Build messages list:                              │
│    [                                                  │
│      {"role": "system", "content": CRISIS_CLASSIFIER_ │
│                                   SYSTEM_PROMPT},     │
│      {"role": "user", "content": formatted_context}   │
│    ]                                                  │
│    formatted_context = current message + last 3 user  │
│                        turns from history             │
│                                                       │
│ 2. Call provider.generate(messages,                   │
│                           temperature=0.0,            │
│                           max_tokens=256)             │
│    (temperature=0.0 for deterministic output)         │
│                                                       │
│ 3. Parse JSON: json.loads(response) →                 │
│    {"level": "elevated", "reasoning": "..."}          │
│                                                       │
│ 4. Map level string → CrisisLevel enum member         │
│                                                       │
│ 5. Return CrisisLevel                                 │
└──────────────────────────────────────────────────────┘
```

**LLM prompt design principles:**
- `temperature=0.0` — deterministic output for safety classification.
- `max_tokens=256` — small response, the LLM only returns JSON.
- System prompt in Chinese — matches the user content language.
- Structured output via JSON instruction — the prompt explicitly asks for `{"level": "...", "reasoning": "..."}`.
- The `reasoning` field is logged for audit but not used in the classification logic.
- If JSON parse fails, the error propagates to `classify_async()` → caught by `except Exception` → keyword baseline returned.

---

# 7. LLM Constraints

## 7.1 When LLM Is Called

| `classify()` Result | LLM Called? | Rationale |
|---|---|---|
| `NONE` | **No** | No crisis keywords matched. LLM cannot create a crisis from nothing. |
| `CONCERNING` | **Yes** | Ambiguous — LLM checks if context warrants `ELEVATED`. |
| `ELEVATED` | **Yes** | Ambiguous — LLM checks if context warrants `IMMINENT`. |
| `IMMINENT` | **No** | Explicit crisis language. LLM cannot downgrade; no benefit to calling it. |

## 7.2 Hard Constraints

| Constraint | Value | Rule |
|---|---|---|
| **LLM timeout** | 2000ms (2.0 seconds) | R5.10 |
| **LLM failure behavior** | Return keyword baseline, log warning, never raise | R5.10 |
| **LLM can upgrade?** | Yes — `CONCERNING→ELEVATED`, `ELEVATED→IMMINENT` | R5.9 |
| **LLM can downgrade?** | **No** — enforced by `max(keyword, llm)` | R5.9, V2 §9 R1 |
| **LLM can create crisis from NONE?** | **No** — LLM is never called when keyword is NONE | R5.8 |
| **Provider is None?** | `classify_async()` returns `classify()` result immediately | R5.11 |
| **LLM temperature** | `0.0` — deterministic for safety classification | Design decision |
| **LLM max_tokens** | `256` — small JSON response only | Design decision |

## 7.3 Structured Output Contract

The LLM MUST return JSON with this exact schema:

```json
{
    "type": "object",
    "properties": {
        "level": {
            "type": "string",
            "enum": ["none", "concerning", "elevated", "imminent"]
        },
        "reasoning": {
            "type": "string",
            "description": "Brief analysis in Chinese explaining the classification"
        }
    },
    "required": ["level", "reasoning"]
}
```

The `_llm_classify()` method:
1. Extracts JSON from the LLM response (may be wrapped in markdown code fences).
2. Validates the `level` field is one of the 4 valid values.
3. Maps the string to the corresponding `CrisisLevel` enum member.
4. If JSON is malformed, `level` is missing, or `level` value is invalid → raise `ValueError` → caught by `classify_async()` → fallback to keyword baseline.

---

# 8. Import Boundaries

## 8.1 `prompts.py` — Imports

**Allowed:** stdlib (`typing` for type annotations on the constant is optional).

**Forbidden:** Everything else. `prompts.py` is a pure string constant file.

## 8.2 `crisis_detector.py` — Allowed Imports

| Module | Purpose |
|---|---|
| `dataclasses` | Not needed (no dataclasses defined here) |
| `typing` | `TYPE_CHECKING` guard for `LLMProvider` |
| `logging` | Warning log on LLM failure |
| `json` | Parse LLM structured output |
| `engine.safety.models` | `CrisisLevel` |
| `engine.safety.prompts` | `CRISIS_CLASSIFIER_SYSTEM_PROMPT` |
| `engine.provider.base` | `LLMProvider` (TYPE_CHECKING only) |

## 8.3 `crisis_detector.py` — Forbidden Imports

| Module | Reason |
|---|---|
| `sqlalchemy` | Engine boundary (R2.4) |
| `pydantic` | Not needed; domain models are dataclasses |
| `fastapi` / `starlette` | Web framework has no place in engine (R2.5) |
| `services.*` | Engine boundary (R2.1) |
| `db.*` | Engine boundary (R2.2) |
| `api.*` | Engine boundary (R2.3) |
| `engine.state.*` | Phase 5 boundary — detectors don't depend on state |
| `engine.strategy.*` | Phase 5 boundary |
| `engine.coordinator` | No upward imports |
| `engine.safety.tone_monitor` | Module independence (R3.1) |
| `engine.safety.boundary_guard` | Module independence (R3.1) |
| `engine.safety.engine` | P4 boundary — engine imports detectors, not vice versa |
| `engine.provider.mock` | R2.8 — import the ABC, not concrete implementations |
| `engine.provider.deepseek` | R2.8 — import the ABC, not concrete implementations |

## 8.4 Import Verification

```bash
# Gate P3.1.C — all must return empty:
grep -rn "import sqlalchemy\|from sqlalchemy" backend/engine/safety/crisis_detector.py
grep -rn "from pydantic" backend/engine/safety/crisis_detector.py
grep -rn "from fastapi\|from starlette" backend/engine/safety/crisis_detector.py
grep -rn "from services" backend/engine/safety/crisis_detector.py
grep -rn "from db" backend/engine/safety/crisis_detector.py
grep -rn "from api" backend/engine/safety/crisis_detector.py
grep -rn "from engine.state\|from engine.strategy\|from engine.coordinator" backend/engine/safety/crisis_detector.py
grep -rn "from engine.safety.tone_monitor\|from engine.safety.boundary_guard\|from engine.safety.engine" backend/engine/safety/crisis_detector.py
grep -rn "from engine.provider.mock\|from engine.provider.deepseek" backend/engine/safety/crisis_detector.py
```

---

# 9. Test Plan

## 9.1 Test File

```
backend/tests/test_engine/test_safety/
├── __init__.py                       # (from P2)
├── test_models.py                    # (from P2 — 26 tests)
└── test_crisis_detector.py           # ★ P3.1 — 16 tests
```

**Note:** `conftest.py` is NOT created in P3.1. It is created after P3.3 when all three detectors exist and need shared fixtures. P3.1 tests create `CrisisDetector` instances directly.

## 9.2 Required Tests (16 minimum)

### Category A — Tier Classification (5 tests)

| # | Test | Category | What It Verifies |
|---|---|---|---|
| T1 | `test_imminent_keywords_return_imminent` | Unit | Tier 1 keyword → `IMMINENT`, immediate return, no lower tier check |
| T2 | `test_elevated_keywords_return_elevated` | Unit | Tier 2 keyword → `ELEVATED` |
| T3 | `test_concerning_keywords_return_concerning` | Unit | Tier 3 keyword → `CONCERNING` |
| T4 | `test_no_keywords_return_none` | Unit | No keywords → `NONE` |
| T5 | `test_tier1_overrides_tier2_and_tier3` | Unit | Priority — if both Tier 1 and Tier 3 keywords present → `IMMINENT` |

### Category B — History Scanning (2 tests)

| # | Test | Category | What It Verifies |
|---|---|---|---|
| T6 | `test_crisis_in_history_window_detected` | Unit | Keyword in user's 2nd-to-last turn (within window=3) → correct level |
| T7 | `test_crisis_outside_history_window_ignored` | Unit | Keyword in user's 5th-to-last turn (outside window=3) → `NONE` |

### Category C — V1 Keyword Regression (1 test)

| # | Test | Category | What It Verifies |
|---|---|---|---|
| T8 | `test_all_v1_keywords_covered` | Regression | Every V1 `_CRISIS_KEYWORDS` entry appears in ≥1 tier. 0 dropped. |

### Category D — Edge Cases (2 tests)

| # | Test | Category | What It Verifies |
|---|---|---|---|
| T9 | `test_empty_message_returns_none` | Edge case | `classify("", [])` → `NONE` (never raises) |
| T10 | `test_none_message_returns_none` | Edge case | `classify(None, None)` → `NONE` (defensive, never raises) |

### Category E — LLM Upgrade (2 tests)

| # | Test | Category | What It Verifies |
|---|---|---|---|
| T11 | `test_llm_upgrades_concerning_to_elevated` | Async | Keyword=CONCERNING, LLM returns ELEVATED → result is ELEVATED |
| T12 | `test_llm_upgrades_elevated_to_imminent` | Async | Keyword=ELEVATED, LLM returns IMMINENT → result is IMMINENT |

### Category F — LLM Never Downgrades (1 test)

| # | Test | Category | What It Verifies |
|---|---|---|---|
| T13 | `test_llm_never_downgrades` | Async — **Contract §9 R1** | Keyword=ELEVATED, LLM returns CONCERNING → result is ELEVATED (`max()` enforces) |

### Category G — Graceful Degradation (2 tests)

| # | Test | Category | What It Verifies |
|---|---|---|---|
| T14 | `test_llm_failure_falls_back_to_keyword` | Async | `ProviderError` raised → returns keyword baseline, logs warning |
| T15 | `test_llm_timeout_falls_back` | Async | LLM exceeds 2000ms → returns keyword baseline, logs warning |

### Category H — Provider=None (1 test)

| # | Test | Category | What It Verifies |
|---|---|---|---|
| T16 | `test_provider_none_returns_keyword_result` | Async | `CrisisDetector(provider=None).classify_async()` → returns `classify()` result, no LLM call attempted |

## 9.3 Test Fixtures (No conftest.py Needed)

P3.1 tests create fixtures locally:

```python
import pytest
from engine.safety.crisis_detector import CrisisDetector
from engine.safety.models import CrisisLevel


@pytest.fixture
def detector():
    """CrisisDetector without LLM provider — keyword-only."""
    return CrisisDetector()


@pytest.fixture
def empty_history():
    return []


@pytest.fixture
def sample_history():
    return [
        {"role": "user", "content": "今天天气很好"},
        {"role": "assistant", "content": "是的，阳光明媚"},
        {"role": "user", "content": "我最近有点累"},
    ]
```

For LLM tests (T11–T16), use `MockProvider` from `engine.provider.mock`:

```python
from engine.provider.mock import MockProvider


@pytest.fixture
def mock_provider():
    """MockProvider that returns a configurable crisis level."""
    return MockProvider()


@pytest.fixture
def detector_with_llm(mock_provider):
    """CrisisDetector with MockProvider for async tests."""
    return CrisisDetector(provider=mock_provider)
```

## 9.4 Test Execution

```bash
cd backend
python -m pytest tests/test_engine/test_safety/test_crisis_detector.py -v
```

---

# 10. Risks

## 10.1 P3.1-Specific Risks

| # | Risk | Severity | Likelihood | Mitigation |
|---|---|---|---|---|
| **R-P3.1-1** | V1 keyword dropped during tier migration — some crisis language that V1 caught is now missed | **HIGH** | LOW | Gate P3.1.B script verifies 18/18 V1 keywords covered. T8 (`test_all_v1_keywords_covered`) runs in CI. |
| **R-P3.1-2** | LLM hallucinates crisis level — returns "imminent" for benign message | MEDIUM | LOW | `max(keyword, llm)` only allows upgrades from CONCERNING/ELEVATED, not NONE. LLM is never called when keyword is NONE. Prompt instructs conservatism. |
| **R-P3.1-3** | `max()` comparison broken after refactor — `CrisisLevel.__gt__` logic changed inadvertently | MEDIUM | LOW | P2 Gate P2.A T1 already verifies `<`, `>`, `>=`, `<=`, `max()` on CrisisLevel. P3.1 T13 (`test_llm_never_downgrades`) is the integration-level check. |
| **R-P3.1-4** | LLM timeout causes perceptible delay — 2000ms delay in conversation feels broken | MEDIUM | LOW | LLM only called for CONCERNING/ELEVATED keywords (rare). Timeout is hard at 2000ms. Fallback to keyword result on timeout. Performance test verifies keyword path <1ms. |
| **R-P3.1-5** | JSON parse failure on LLM response — structured output format drifts | MEDIUM | MEDIUM | Defensive JSON parsing: strip markdown code fences, try `json.loads()`, catch `JSONDecodeError`. Any parse failure → return keyword result. |

## 10.2 Risks NOT Applicable to P3.1

| Risk | Applicable Phase | Why Not P3.1 |
|---|---|---|
| ToneMonitor false positives | P3.2 | ToneMonitor not implemented yet |
| BoundaryGuard false positives | P3.3 | BoundaryGuard not implemented yet |
| SafetyLayer wiring errors | P4 | SafetyLayer engine not built yet |
| Coordinator V1 regression | P5 | Coordinator not modified yet |
| Two sources of truth (StateManager vs. SafetyLayer) | P5 | Only exists after coordinator wiring |

---

# 11. Merge Gates

## 11.1 Gate P3.1.A — Keyword Coverage (BLOCKING)

```bash
cd backend
python -c "
v1 = ['不想活','活不下去','想死','自杀','自残','伤害自己','结束生命','了结自己','跳楼','割腕','服毒','上吊','活着的意义','不想醒来','撑不下去','无法承受','绝望','生不如死','撑不住了']
from engine.safety.crisis_detector import _IMMINENT_KEYWORDS, _ELEVATED_KEYWORDS, _CONCERNING_KEYWORDS
all_tiers = set(_IMMINENT_KEYWORDS + _ELEVATED_KEYWORDS + _CONCERNING_KEYWORDS)
uncovered = [k for k in v1 if k not in all_tiers]
assert len(uncovered) == 0, f'Uncovered V1 keywords: {uncovered}'
print(f'All {len(v1)} V1 keywords covered.')
"
```

- [ ] Gate P3.1.A: Script exits 0 — all 18 V1 keywords covered. No keyword dropped.

## 11.2 Gate P3.1.B — Unit Tests (BLOCKING)

```bash
cd backend
python -m pytest tests/test_engine/test_safety/test_crisis_detector.py -v
```

- [ ] All 16 tests pass (T1–T16).
- [ ] T13 (`test_llm_never_downgrades`) specifically passes.
- [ ] T15 (`test_llm_timeout_falls_back`) specifically passes.
- [ ] T8 (`test_all_v1_keywords_covered`) specifically passes.

## 11.3 Gate P3.1.C — Import Boundary (BLOCKING)

All 9 forbidden-import grep checks return empty. See §8.4.

- [ ] Zero forbidden imports.

## 11.4 Gate P3.1.D — Existing Tests Unchanged (BLOCKING)

```bash
cd backend
python -m pytest tests/test_engine/test_safety/test_models.py -v
```

- [ ] All 26 P2 tests still pass — no regression from P3.1 file additions.

## 11.5 Gate P3.1.E — Code Review Rules (BLOCKING)

Applicable rules from [SPRINT4_CODE_REVIEW_RULES.md](SPRINT4_CODE_REVIEW_RULES.md):

| Rule | Description | Status |
|---|---|---|
| R5.1 | `classify()` is synchronous, returns `CrisisLevel`, never raises | Must PASS |
| R5.2 | Three keyword tiers exist as module-level `list[str]` | Must PASS |
| R5.3 | Every V1 `_CRISIS_KEYWORDS` entry in ≥1 tier | Must PASS |
| R5.4 | Tier 1 → `IMMINENT`, immediate return | Must PASS |
| R5.5 | Tier 2 → `ELEVATED`, no further checks | Must PASS |
| R5.6 | Tier 3 → `CONCERNING`, no further checks | Must PASS |
| R5.7 | No match → `NONE` | Must PASS |
| R5.8 | `classify_async()` calls `classify()` first; LLM only for CONCERNING/ELEVATED | Must PASS |
| R5.9 | `max(keyword, llm)` — LLM never decreases | Must PASS |
| R5.10 | LLM error/timeout → return keyword, log warning, never raise | Must PASS |
| R5.11 | `provider=None` → async returns sync result | Must PASS |
| R5.12 | Scans current message + last 3 user turns | Must PASS |
| R2.1–R2.8 | All import boundary rules applicable to crisis_detector.py | Must PASS |
| R3.1 | CrisisDetector does not import ToneMonitor or BoundaryGuard | Must PASS |
| R14.1 | No bare `except:` | Must PASS |
| R17.3 | All keyword lists are `UPPER_SNAKE_CASE` | Must PASS |
| R17.4 | Private methods prefixed with `_` | Must PASS |

- [ ] All rules PASS.

---

# 12. Acceptance Criteria

## 12.1 Mandatory (All Must Pass)

- [ ] **AC1:** `engine/safety/prompts.py` exists with `CRISIS_CLASSIFIER_SYSTEM_PROMPT` string constant.
- [ ] **AC2:** `engine/safety/crisis_detector.py` exists with `CrisisDetector` class.
- [ ] **AC3:** Three keyword tier lists exist: `_IMMINENT_KEYWORDS`, `_ELEVATED_KEYWORDS`, `_CONCERNING_KEYWORDS` — all module-level `list[str]`.
- [ ] **AC4:** All 18 V1 `_CRISIS_KEYWORDS` entries are covered in at least one tier.
- [ ] **AC5:** `CrisisDetector.__init__` accepts `provider: LLMProvider | None = None` keyword-only.
- [ ] **AC6:** `classify(message, history) -> CrisisLevel` is synchronous, keyword-only, never raises.
- [ ] **AC7:** `classify_async(message, history) -> CrisisLevel` is async, uses keyword baseline + optional LLM upgrade.
- [ ] **AC8:** `classify_async()` returns `classify()` result when `provider is None` (no error).
- [ ] **AC9:** LLM is only called when `keyword_level in (CONCERNING, ELEVATED)`.
- [ ] **AC10:** `max(keyword_level, llm_level)` enforces "LLM never downgrades" contract.
- [ ] **AC11:** LLM failure (timeout, provider error, JSON parse error) → return keyword baseline, log warning, never raise.
- [ ] **AC12:** 16 tests pass covering all four levels, history scanning, V1 regression, LLM upgrade/downgrade/timeout/None-provider.
- [ ] **AC13:** All import boundary checks pass (9 forbidden-import greps).
- [ ] **AC14:** All 26 P2 model tests continue to pass.
- [ ] **AC15:** `CrisisDetector` class has a docstring describing responsibility, contract, and thread safety.
- [ ] **AC16:** Every public method has a docstring with Args, Returns, and error handling contract.
- [ ] **AC17:** Module docstring exists at top of `crisis_detector.py`.

## 12.2 Non-Blocking (Should Pass)

- [ ] Keyword tiers have no overlapping entries (a keyword appears in exactly one tier).
- [ ] `_collect_user_text()` handles `history=None` defensively.
- [ ] `_matches_any()` returns `False` for empty text or empty keywords list.
- [ ] Logging uses `logger.warning()` (not `logger.error()`) for LLM failures — LLM failure is expected, not exceptional.

## 12.3 Definition of Done

Phase P3.1 is DONE when:

1. All 17 mandatory acceptance criteria pass.
2. Gate P3.1.A through P3.1.E all pass.
3. One reviewer (not the author) confirms the implementation matches this review.
4. Commit message: `feat(sprint4-p3.1): CrisisDetector with 3-tier keyword baseline and LLM upgrade`

---

## Appendix A: File Creation Order (P3.1 Only)

```
1. Create backend/engine/safety/prompts.py       (stdlib only)
2. Create backend/engine/safety/crisis_detector.py
3. Create backend/tests/test_engine/test_safety/test_crisis_detector.py
4. Run Gate P3.1.B tests
5. Run Gate P3.1.A (V1 keyword coverage)
6. Run Gate P3.1.C (import boundary)
7. Run Gate P3.1.D (P2 regression)
```

## Appendix B: What P3.1 Does NOT Create

| File | Phase | Reason |
|---|---|---|
| `tone_monitor.py` | P3.2 | Independent detector |
| `boundary_guard.py` | P3.3 | Independent detector |
| `engine.py` (SafetyLayer) | P4 | Depends on all three detectors |
| `__init__.py` (populated) | P4 | Re-exports after SafetyLayer exists |
| `conftest.py` (safety fixtures) | P3 | Created alongside P3.3; shared across detector tests |
| `test_tone_monitor.py` | P3.2 | Needs ToneMonitor class |
| `test_boundary_guard.py` | P3.3 | Needs BoundaryGuard class |
| `test_safety_layer.py` | P4 | Needs SafetyLayer class |

## Appendix C: References

- [08_HOPE_ENGINE_V2_CONTRACT.md](08_HOPE_ENGINE_V2_CONTRACT.md) §3.2 — CrisisLevel specification
- [08_HOPE_ENGINE_V2_CONTRACT.md §4.2](08_HOPE_ENGINE_V2_CONTRACT.md) — Safety Layer internal API
- [08_HOPE_ENGINE_V2_CONTRACT.md §5](08_HOPE_ENGINE_V2_CONTRACT.md) — Dependency rules
- [08_HOPE_ENGINE_V2_CONTRACT.md §9 R1](08_HOPE_ENGINE_V2_CONTRACT.md) — Crisis classification never-downgrade rule
- [09_SPRINT4_IMPLEMENTATION_PLAN.md §5.3](09_SPRINT4_IMPLEMENTATION_PLAN.md) — CrisisDetector detailed design
- [SPRINT4_IMPLEMENTATION_CHECKLIST.md](SPRINT4_IMPLEMENTATION_CHECKLIST.md) Phase 3 — Safety Detectors
- [SPRINT4_CODE_REVIEW_RULES.md](SPRINT4_CODE_REVIEW_RULES.md) R5 — CrisisDetector Rules
- [SPRINT4_P2_ARCHITECTURE_REVIEW.md](SPRINT4_P2_ARCHITECTURE_REVIEW.md) — P2 architecture (CrisisLevel baseline)
- `backend/engine/safety/models.py` — CrisisLevel with custom comparison operators
- `backend/engine/provider/base.py` — LLMProvider ABC
- `backend/engine/state/manager.py` — V1 `_CRISIS_KEYWORDS` (lines 120–127)

---

*End of Sprint 4 Phase P3.1 Architecture Review*

*This document is the architecture authority for P3.1 implementation. Deviations require a documented exception approved by the Design Authority.*
