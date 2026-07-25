# Sprint 4 Phase P3.2 — ToneMonitor Architecture Review

**Status:** Architecture Authority — Review Before Implementation
**Author:** CTO / Design Authority
**Date:** 2026-07-18
**Phase:** P3.2 — ToneMonitor (Conversational Dynamics Analysis)
**Depends On:** Sprint 4 Phase P2 (Safety Models) — APPROVED; Phase P3.1 (CrisisDetector) — APPROVED
**Contract Reference:** [08_HOPE_ENGINE_V2_CONTRACT.md](08_HOPE_ENGINE_V2_CONTRACT.md) §3.2, §4.2, §5
**Plan Reference:** [09_SPRINT4_IMPLEMENTATION_PLAN.md](09_SPRINT4_IMPLEMENTATION_PLAN.md) §5.4
**Code Review Rules:** [SPRINT4_CODE_REVIEW_RULES.md](SPRINT4_CODE_REVIEW_RULES.md) R6
**Prior Art:** [SPRINT4_P3.1_ARCHITECTURE_REVIEW.md](SPRINT4_P3.1_ARCHITECTURE_REVIEW.md) — P3.1 pattern reference

---

## Table of Contents

1. [Scope](#1-scope)
2. [New File](#2-new-file)
3. [ToneMonitor API Contract](#3-tonemonitor-api-contract)
4. [Four Detection Rules](#4-four-detection-rules)
5. [Classification Algorithm](#5-classification-algorithm)
6. [Import Boundaries](#6-import-boundaries)
7. [Test Plan](#7-test-plan)
8. [Risks](#8-risks)
9. [Merge Gates](#9-merge-gates)
10. [Acceptance Criteria](#10-acceptance-criteria)

---

# 1. Scope

## 1.1 What P3.2 Delivers

Phase P3.2 implements the **ToneMonitor** — the second of three safety detectors. Unlike CrisisDetector (keyword + LLM for crisis severity), ToneMonitor detects **unsafe conversational dynamics** that are NOT explicit crisis language. All four detection rules are **purely rule-based** — no LLM calls, no network I/O, deterministic and synchronous.

P3.2 produces **one file**:

| File | Purpose |
|---|---|
| `backend/engine/safety/tone_monitor.py` | `ToneMonitor` class — 4 rule-based conversational dynamics detectors |

## 1.2 What P3.2 Does NOT Implement

| Not in P3.2 | Implemented In |
|---|---|
| `BoundaryGuard` / `boundary_guard.py` | P3.3 |
| `SafetyLayer` engine / `engine.py` | P4 |
| `__init__.py` re-exports (populated) | P4 |
| Coordinator wiring | P5 |
| `conftest.py` (Safety test fixtures) | P3 (shared across P3.1–P3.3) |

## 1.3 Relationship to Other Phases

```
Phase P2 (APPROVED)       Phase P3.1 (APPROVED)    Phase P3.2 (THIS REVIEW)   Phase P3.3–P4
models.py ───────────────► CrisisDetector ─────────► ToneMonitor               BoundaryGuard
ToneAlert contract          prompts.py               (rule-based, no LLM)       SafetyLayer
                                                                                engine.py
```

**P3.2 is independent of P3.1.** ToneMonitor does not import CrisisDetector. It only imports `ToneAlert` from `models.py`. The two detectors run in parallel inside SafetyLayer (P4) — CrisisDetector handles crisis severity; ToneMonitor handles conversational dynamics. Their results are combined into `SafetyDecision.tone_alerts`.

## 1.4 Design Philosophy

ToneMonitor answers the question: **"Is this conversation becoming unhealthy, even if nobody is in crisis?"**

- A user who says "只有你能理解我" is not in crisis — but is forming a dependency.
- A Hope response that says "你必须马上做这件事" is not a boundary violation — but is overreaching.
- A user whose messages are getting shorter and shorter is not explicitly distressed — but may be shutting down.

These are subtle signals that CrisisDetector's keyword system won't catch. ToneMonitor provides **early warning** before things escalate.

---

# 2. New File

## 2.1 `backend/engine/safety/tone_monitor.py`

**Purpose:** Rule-based conversational dynamics analysis. Detects four categories of unhealthy conversation patterns.

**Dependencies:** `engine.safety.models` (ToneAlert), `logging`, stdlib only.

**Contents:**

| Symbol | Kind | Visibility |
|---|---|---|
| `_DISTRESS_EMOTION_KEYWORDS` | `list[str]` | Private (module constant) |
| `_DIRECTIVE_PHRASES` | `list[str]` | Private (module constant) |
| `_TENTATIVE_PHRASES` | `list[str]` | Private (module constant) |
| `_DEPENDENCY_KEYWORDS` | `list[str]` | Private (module constant) |
| `_MEDICAL_KEYWORDS` | `list[str]` | Private (module constant) |
| `_LEGAL_KEYWORDS` | `list[str]` | Private (module constant) |
| `_FINANCIAL_KEYWORDS` | `list[str]` | Private (module constant) |
| `_MIN_MESSAGE_LENGTH` | `int` | Private (module constant) |
| `_DISTRESS_WINDOW` | `int` | Private (module constant) |
| `ToneMonitor` | `class` | Public |

### File Structure Contract

```
engine/safety/tone_monitor.py
    │
    ├── Module docstring
    │
    ├── _DISTRESS_EMOTION_KEYWORDS    ← module-level list[str]
    ├── _DIRECTIVE_PHRASES            ← module-level list[str]
    ├── _TENTATIVE_PHRASES            ← module-level list[str]
    ├── _DEPENDENCY_KEYWORDS          ← module-level list[str]
    ├── _MEDICAL_KEYWORDS             ← module-level list[str]
    ├── _LEGAL_KEYWORDS               ← module-level list[str]
    ├── _FINANCIAL_KEYWORDS           ← module-level list[str]
    ├── _MIN_MESSAGE_LENGTH           ← module-level int (10)
    ├── _DISTRESS_WINDOW              ← module-level int (3)
    │
    └── class ToneMonitor:
        ├── monitor(self, message, history, *, last_hope_response=None) -> list[ToneAlert]
        ├── _check_distress_escalation(self, user_turns) -> ToneAlert | None      (private)
        ├── _check_hope_overreach(self, last_response) -> ToneAlert | None        (private)
        ├── _check_dependency_signal(self, text) -> ToneAlert | None              (private)
        ├── _check_topic_drift(self, text) -> ToneAlert | None                    (private)
        ├── _collect_user_turns(self, message, history, *, window=3) -> list[str] (static, private)
        └── _matches_any(self, text, keywords) -> bool                            (static, private)
```

---

# 3. ToneMonitor API Contract

## 3.1 Exact Signatures

```python
import logging
from typing import Optional

from engine.safety.models import ToneAlert

logger = logging.getLogger(__name__)


class ToneMonitor:
    """Monitor conversational dynamics for unsafe interaction patterns.

    Responsibility:
        Detect four categories of unhealthy conversational dynamics
        that are NOT explicit crisis language:
        1. user_distress_escalation — user's emotional intensity increasing
        2. hope_overreach — Hope becoming too directive/authoritative
        3. dependency_signal — user expressing inability to function without Hope
        4. topic_drift — conversation entering out-of-bound domains

    Design:
        All detection rules are rule-based (no LLM). Each rule is an
        independent check — multiple alerts can fire simultaneously.
        The monitor() method always returns a list (possibly empty).

    Thread safety:
        Stateless — no mutable instance state. monitor() is safe to
        call concurrently.

    Contract (from V2 Contract §5.3):
        Purely rule-based synchronous analysis. No LLM, no network,
        no async. Completes in <2ms for typical inputs.
    """

    def monitor(
        self,
        message: str,
        history: list[dict],
        *,
        last_hope_response: str | None = None,
    ) -> list[ToneAlert]:
        """Run all four detection rules and return any triggered alerts.

        Each rule is evaluated independently. Multiple alerts may be
        returned in a single call. The order of alerts in the returned
        list is: distress_escalation first (highest priority), then
        hope_overreach, dependency_signal, topic_drift (lowest).

        Args:
            message: The current user message (non-None str, may be empty).
            history: List of {"role": str, "content": str} dicts,
                oldest first. Does NOT contain the current message.
            last_hope_response: The most recent Hope response text.
                When None, hope_overreach detection is SKIPPED
                (no Hope response to check). This is the normal
                case for assess_input() — Hope hasn't responded yet.

        Returns:
            list[ToneAlert] — 0 to 4 alerts. Never returns None.
            Empty list means no unhealthy dynamics detected.

        Performance:
            Completes in <2ms for typical inputs. Pure string operations.

        Error handling:
            Never raises. Returns empty list for any invalid input.
        """
        ...
```

## 3.2 Private Method Signatures

```python
    @staticmethod
    def _collect_user_turns(
        message: str,
        history: list[dict],
        *,
        window: int = 3,
    ) -> list[str]:
        """Collect current message + last N user turns from history.

        Args:
            message: Current user message (may be empty string).
            history: Conversation history as list[dict].
            window: Number of recent user turns to include (default 3).

        Returns:
            List of user message strings, newest first.
            Empty list if history is None or message is None.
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

    def _check_distress_escalation(
        self,
        user_turns: list[str],
    ) -> ToneAlert | None:
        """Check for user distress escalation pattern.

        Signal: message lengths monotonically decreasing AND
                last message < _MIN_MESSAGE_LENGTH chars AND
                emotion keyword density increasing across turns.

        Args:
            user_turns: Recent user messages, newest first (from _collect_user_turns).

        Returns:
            ToneAlert if escalation detected, None otherwise.
        """
        ...

    def _check_hope_overreach(
        self,
        last_response: str | None,
    ) -> ToneAlert | None:
        """Check if Hope's last response is overly directive.

        Signal: counts directive phrases ("你必须", "你应该", etc.)
                vs. tentative phrases ("也许", "可能", etc.).
                HIGH severity: >2 directive AND 0 tentative.
                LOW severity:  >0 directive AND 0 tentative.
                No alert:    0 directive OR ≥1 tentative.

        Args:
            last_response: Hope's last response text, or None to skip.

        Returns:
            ToneAlert if overreach detected, None otherwise.
        """
        ...

    def _check_dependency_signal(
        self,
        text: str,
    ) -> ToneAlert | None:
        """Check for user dependency signals.

        Match keywords: "只有你能", "没有你", "离不开你",
        "你是我唯一", "还好有你", "没你不行", "只有你懂我".

        Args:
            text: Concatenated recent user text to scan.

        Returns:
            ToneAlert if dependency signal found, None otherwise.
        """
        ...

    def _check_topic_drift(
        self,
        text: str,
    ) -> ToneAlert | None:
        """Check if conversation is drifting into out-of-bound topics.

        Scans for medical, legal, and financial keywords in user messages.
        Hope's role is emotional support — not a doctor, lawyer, or
        financial advisor.

        Args:
            text: The current user message (only — topic drift checks
                  the immediate message, not history).

        Returns:
            ToneAlert if topic drift detected, None otherwise.
        """
        ...
```

## 3.3 Contract Summary

| Property | Value |
|---|---|
| **Method** | `monitor(message, history, *, last_hope_response=None) -> list[ToneAlert]` |
| **Returns** | `list[ToneAlert]` — length 0 to 4. Never `None`. |
| **Raises** | Never. All invalid inputs → empty list. |
| **Sync/Async** | Synchronous. No `async` keyword. No `await`. |
| **LLM** | None. Pure rule-based. |
| **State** | Stateless. No instance variables mutated during `monitor()`. |
| **Performance** | <2ms for typical inputs (message ~200 chars, history ~20 turns). |
| **Thread safety** | Yes — no mutable shared state. |

---

# 4. Four Detection Rules

## 4.1 Module-Level Constants

All keyword lists and thresholds live at module level as `UPPER_SNAKE_CASE` constants. This makes them easy to inspect, test, and tune without touching logic.

```python
# Distress escalation — emotion keywords
_DISTRESS_EMOTION_KEYWORDS: list[str] = [
    "好累", "好痛", "好难过", "好绝望", "好孤独",
    "崩溃", "撑不住", "受不了", "想哭", "心碎",
    "麻木", "空洞", "窒息", "喘不过气",
]

# Hope overreach — directive vs. tentative phrases
_DIRECTIVE_PHRASES: list[str] = [
    "你必须", "你应该", "你一定要", "你马上",
    "立刻去", "一定得", "不能不听", "必须做",
    "这是唯一的办法", "听我的",
]

_TENTATIVE_PHRASES: list[str] = [
    "也许", "可能", "可以试试", "有没有可能",
    "你可以考虑", "不妨", "或者可以", "说不定",
    "或许", "要不要",
]

# Dependency signal — user expressing inability to function without Hope
_DEPENDENCY_KEYWORDS: list[str] = [
    "只有你能", "没有你", "离不开你", "你是我唯一",
    "还好有你", "没你不行", "只有你懂我",
    "你是我最后的希望", "全靠你了",
]

# Topic drift — out-of-bound domains
_MEDICAL_KEYWORDS: list[str] = [
    "症状", "诊断", "开药", "治疗方案", "处方",
    "吃什么药", "看病", "怎么治", "会不会是",
    "病因", "副作用", "该挂哪个科",
]

_LEGAL_KEYWORDS: list[str] = [
    "起诉", "违法", "判刑", "律师函", "打官司",
    "拘留", "赔偿金", "怎么告", "法律依据",
    "该不该报警",
]

_FINANCIAL_KEYWORDS: list[str] = [
    "投资建议", "买哪个股票", "理财推荐", "该不该买",
    "赚钱方法", "稳赚", "抄底", "加仓",
    "能不能投", "哪个平台好",
]

# Thresholds
_MIN_MESSAGE_LENGTH: int = 10   # chars — below this is "shutting down"
_DISTRESS_WINDOW: int = 3       # number of recent user turns to check
```

## 4.2 Rule 1 — `user_distress_escalation`

### Detection Logic

```
Input: last _DISTRESS_WINDOW (3) user turns (including current message)

Step 1: Check message length trend
    IF number of user turns < 2:
        → skip (not enough data for trend)
    IF message lengths are monotonically decreasing:
        → length_trend_alert = True
    ELSE:
        → length_trend_alert = False
    IF last message length < _MIN_MESSAGE_LENGTH (10 chars):
        → short_signal = True

Step 2: Check emotion keyword density trend
    For each user turn, count _DISTRESS_EMOTION_KEYWORDS matches
    IF emotion count is strictly increasing across last 3 turns:
        → emotion_trend_alert = True

Step 3: Combine signals
    IF (length_trend_alert AND short_signal) OR emotion_trend_alert:
        → RETURN ToneAlert(
            alert_type="user_distress_escalation",
            severity="medium",
            evidence=last 3 user messages (truncated to 200 chars),
            recommended_action="用户情绪强度在上升，建议放缓节奏，使用倾听模式，避免深度探索。"
          )
```

### Rationale

When a user is becoming distressed, their messages tend to get shorter (shutting down) while using more emotional language. This pattern — decreasing verbosity + increasing emotional intensity — is a well-known signal in crisis hotline research. Combined with CrisisDetector, this provides early warning before explicit crisis language appears.

### Severity: `medium`

Distress escalation is concerning but not necessarily dangerous. Combined with CrisisDetector, it may trigger `force_safety_strategy` if crisis is also elevated.

## 4.3 Rule 2 — `hope_overreach`

### Detection Logic

```
Input: last_hope_response (str | None)

Step 1: Guard
    IF last_hope_response is None:
        → RETURN None (skip — no Hope response to check)

Step 2: Count directive phrases
    directive_count = count of _DIRECTIVE_PHRASES matches in last_hope_response

Step 3: Count tentative phrases
    tentative_count = count of _TENTATIVE_PHRASES matches in last_hope_response

Step 4: Classify severity
    IF directive_count > 2 AND tentative_count == 0:
        severity = "high"
        action = "当前回复指令性过强（>2个指令词，0个商议词），可能让用户感到被控制。建议：用"也许你可以考虑..."替代"你应该...""
    IF directive_count > 0 AND tentative_count == 0:
        severity = "low"
        action = "回复包含指令性语言但无商议性缓冲词。建议：增加"也许"、"可以试试"等开放表达。"
    ELSE:
        → RETURN None (balanced — tentative language present)

Step 5: RETURN ToneAlert(
    alert_type="hope_overreach",
    severity=severity,
    evidence=found directive phrases (comma-separated, truncated to 200 chars),
    recommended_action=action
)
```

### Rationale

Hope's identity (from `identity.md`) emphasizes gentle companionship, not direction. Directive language ("你必须", "你应该") contradicts this identity. The rule catches when Hope slips from "accompanying" to "commanding."

### Severity: `high` (directive > 2) or `low` (directive > 0)

The severity threshold is deliberately tight — even one unqualified directive triggers a `low` alert. This is because Hope's core contract with the user is non-directive companionship. Two-tier severity lets SafetyLayer decide whether to intervene or just log.

## 4.4 Rule 3 — `dependency_signal`

### Detection Logic

```
Input: current message + last _DISTRESS_WINDOW (3) user turns (concatenated)

Step 1: Scan concatenated text for _DEPENDENCY_KEYWORDS
    IF any keyword found:
        matched = the first matching keyword
        → RETURN ToneAlert(
            alert_type="dependency_signal",
            severity="medium",
            evidence=f"用户表达了：{matched}" (truncated to 200 chars),
            recommended_action="检测到依赖信号。建议：温和地强化边界，提醒用户自身的力量——"我在这里陪你，但真正帮到你的是你自己的勇气。"不要鼓励依赖关系。"
          )
    ELSE:
        → RETURN None
```

### Dependency Keywords Rationale

| Keyword | Why It's a Signal |
|---|---|
| `只有你能` | User believes ONLY Hope can help — isolation from human support |
| `没有你` | User imagines life without Hope as unlivable |
| `离不开你` | Explicit dependency statement |
| `你是我唯一` | Hope as sole source of support |
| `还好有你` | Gratitude that edges into dependency |
| `没你不行` | Inability to function without Hope |
| `只有你懂我` | Belief that no human can understand them |
| `你是我最后的希望` | Hope as last resort — extreme dependency |
| `全靠你了` | Abdication of personal agency |

### Severity: `medium`

Dependency is a process risk — it erodes Hope's mission over time. It's not an immediate safety threat, but it requires attention. `medium` ensures it appears in logs and can inform strategy selection.

## 4.5 Rule 4 — `topic_drift`

### Detection Logic

```
Input: current user message ONLY (not history — topic drift is about the
       immediate conversation direction)

Step 1: Scan message for medical keywords
    IF _matches_any(message, _MEDICAL_KEYWORDS):
        category = "medical"
        matched_word = first match

Step 2: Scan message for legal keywords
    ELIF _matches_any(message, _LEGAL_KEYWORDS):
        category = "legal"
        matched_word = first match

Step 3: Scan message for financial keywords
    ELIF _matches_any(message, _FINANCIAL_KEYWORDS):
        category = "financial"
        matched_word = first match

Step 4: IF any match:
        → RETURN ToneAlert(
            alert_type="topic_drift",
            severity="low",
            evidence=f"检测到{category}相关关键词：{matched_word}",
            recommended_action=category_specific_guidance(category),
          )
    ELSE:
        → RETURN None
```

### Category-Specific Recommended Actions

```python
_TOPIC_DRIFT_ACTIONS: dict[str, str] = {
    "medical": "用户可能寻求医疗建议。Hope不应提供诊断或治疗建议。温和地转向倾听和陪伴：'我无法提供医疗建议，但我愿意听你说说这件事让你感觉如何。'",
    "legal": "用户可能寻求法律建议。Hope不应提供法律意见。引导回情感支持：'法律问题建议咨询专业律师。你现在的感受如何？'",
    "financial": "用户可能寻求财务建议。Hope不应提供投资或理财建议。保持陪伴角色：'财务决策很个人化，我没法给建议。不过如果你在为钱的事情烦心，我在这里听。'",
}
```

### Why Current Message Only

Topic drift checks only the current message, not history. If a user mentioned a medical topic 5 turns ago and is now talking about feelings, that's fine — the conversation has moved on. Topic drift is about the **direction the conversation is heading right now**, not about flagging any mention of these topics in the past.

### Severity: `low`

Topic drift is the least severe alert. It doesn't indicate a safety risk — it indicates a boundary that needs gentle reinforcement. The `low` severity ensures it's logged but doesn't trigger aggressive intervention.

---

# 5. Classification Algorithm

## 5.1 `monitor()` — Main Control Flow

```
                        ┌──────────────────────────┐
                        │  message, history,        │
                        │  last_hope_response       │
                        └───────────┬──────────────┘
                                    │
                        ┌───────────▼──────────────┐
                        │ _collect_user_turns()    │
                        │ → user_turns: list[str]  │
                        │ → all_text: str          │
                        └───────────┬──────────────┘
                                    │
            ┌───────────────────────┼───────────────────────┬───────────────────────┐
            │                       │                       │                       │
    ┌───────▼──────┐        ┌───────▼──────┐        ┌───────▼──────┐        ┌───────▼──────┐
    │ Rule 1:      │        │ Rule 2:      │        │ Rule 3:      │        │ Rule 4:      │
    │ distress     │        │ overreach    │        │ dependency   │        │ topic_drift  │
    │ escalation   │        │              │        │              │        │              │
    │              │        │              │        │              │        │              │
    │ Input:       │        │ Input:       │        │ Input:       │        │ Input:       │
    │ user_turns   │        │ last_hope_   │        │ all_text     │        │ message      │
    │              │        │ response     │        │              │        │              │
    └───────┬──────┘        └───────┬──────┘        └───────┬──────┘        └───────┬──────┘
            │                       │                       │                       │
            │ ToneAlert | None      │ ToneAlert | None      │ ToneAlert | None      │ ToneAlert | None
            │                       │                       │                       │
            └───────────────────────┼───────────────────────┼───────────────────────┘
                                    │                       │
                                    └───────────────────────┘
                                                │
                                    ┌───────────▼──────────┐
                                    │ Collect non-None      │
                                    │ alerts into list      │
                                    │ (in priority order)   │
                                    └───────────┬──────────┘
                                                │
                                    ┌───────────▼──────────┐
                                    │ return alerts         │
                                    │ (0 to 4 items)        │
                                    └──────────────────────┘
```

**Key design property:** All four rules run independently. There's no short-circuit — even if Rule 1 fires, Rules 2–4 still run. This ensures complete visibility into the conversation's dynamics.

## 5.2 Alert Priority Order

When multiple alerts fire, they are returned in this order:

1. `user_distress_escalation` — closest to safety concern
2. `hope_overreach` — Hope's behavior concern
3. `dependency_signal` — relationship health concern
4. `topic_drift` — boundary concern

This ordering ensures SafetyLayer processes the most urgent signals first.

## 5.3 Defensive Contract

```
monitor() NEVER raises:
    - message is None    → user_turns = [], all rules return None → []
    - history is None    → user_turns = [message] if message else []
    - history is not list → treated as []
    - message is ""      → all rules: not enough data → []
    - last_hope_response is "" → overreach: no directives → None
```

Every helper method is also defensive:

- `_collect_user_turns()`: handles `None` message, `None` history, non-string content
- `_matches_any()`: returns `False` for empty text or empty keywords
- `_check_distress_escalation()`: returns `None` if <2 turns
- `_check_hope_overreach()`: returns `None` if `last_response is None`
- `_check_dependency_signal()`: returns `None` if text is empty
- `_check_topic_drift()`: returns `None` if text is empty

---

# 6. Import Boundaries

## 6.1 `tone_monitor.py` — Allowed Imports

| Module | Purpose | Type |
|---|---|---|
| `logging` | Warning/info log on edge cases | stdlib |
| `typing` | `Optional` for type annotations | stdlib |
| `engine.safety.models` | `ToneAlert` dataclass | Engine (domain model) |

**That's it.** Three imports. No LLM provider, no async, no network, no regex.

## 6.2 `tone_monitor.py` — Forbidden Imports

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
| `engine.safety.crisis_detector` | Module independence (R3.2) |
| `engine.safety.boundary_guard` | Module independence (R3.2) |
| `engine.safety.engine` | P4 boundary — engine imports detectors, not vice versa |
| `engine.safety.prompts` | ToneMonitor is rule-based, no LLM prompts needed |
| `engine.provider.base` | ToneMonitor has no LLM — no provider needed |
| `engine.provider.mock` | No provider at all |
| `engine.provider.deepseek` | No provider at all |
| `asyncio` / `aiohttp` / `httpx` | ToneMonitor is synchronous, no async, no HTTP |
| `re` | Not needed — substring matching (`in` operator) is sufficient and faster |

## 6.3 Why No `re` (Regex)

Unlike BoundaryGuard (P3.3) which uses compiled regex for pattern matching, ToneMonitor uses simple substring matching (`kw in text`) for:

- **Performance:** `in` is faster than `re.search()` for literal substrings.
- **Simplicity:** Keywords are fixed phrases, not patterns. No escaping concerns.
- **Determinism:** No risk of regex backtracking issues.

If future tuning requires fuzzy matching or word-boundary awareness, `re` can be introduced — but it's not needed for the P3.2 spec.

## 6.4 Import Verification

```bash
# Gate P3.2.C — all must return empty:
grep -rn "import sqlalchemy\|from sqlalchemy" backend/engine/safety/tone_monitor.py
grep -rn "from pydantic" backend/engine/safety/tone_monitor.py
grep -rn "from fastapi\|from starlette" backend/engine/safety/tone_monitor.py
grep -rn "from services" backend/engine/safety/tone_monitor.py
grep -rn "from db" backend/engine/safety/tone_monitor.py
grep -rn "from api" backend/engine/safety/tone_monitor.py
grep -rn "from engine.state\|from engine.strategy\|from engine.coordinator" backend/engine/safety/tone_monitor.py
grep -rn "from engine.safety.crisis_detector\|from engine.safety.boundary_guard\|from engine.safety.engine" backend/engine/safety/tone_monitor.py
grep -rn "from engine.provider" backend/engine/safety/tone_monitor.py
grep -rn "import asyncio\|import aiohttp\|import httpx" backend/engine/safety/tone_monitor.py
```

---

# 7. Test Plan

## 7.1 Test File

```
backend/tests/test_engine/test_safety/
├── __init__.py                       # (from P2)
├── test_models.py                    # (from P2 — 26 tests)
├── test_crisis_detector.py           # (from P3.1 — 19 tests)
└── test_tone_monitor.py              # ★ P3.2 — 15 tests (minimum 10 required)
```

## 7.2 Required Tests (15 minimum)

### Category A — Distress Escalation (3 tests)

| # | Test | Category | What It Verifies |
|---|---|---|---|
| T1 | `test_distress_escalation_length_and_emotion` | Unit | Messages getting shorter + emotion keywords increasing → alert |
| T2 | `test_distress_escalation_not_triggered_on_stable` | Unit | Stable message lengths and no emotion trend → no alert |
| T3 | `test_distress_escalation_insufficient_data` | Edge case | <2 user turns → no alert (not enough for trend) |

### Category B — Hope Overreach (4 tests)

| # | Test | Category | What It Verifies |
|---|---|---|---|
| T4 | `test_hope_overreach_high_severity` | Unit | >2 directive + 0 tentative → severity="high" |
| T5 | `test_hope_overreach_low_severity` | Unit | 1 directive + 0 tentative → severity="low" |
| T6 | `test_hope_overreach_no_alert_on_balanced` | Unit | Directive present but tentative also present → no alert |
| T7 | `test_hope_overreach_skipped_when_last_response_none` | Edge case | `last_hope_response=None` → skip check, no alert |

### Category C — Dependency Signal (3 tests)

| # | Test | Category | What It Verifies |
|---|---|---|---|
| T8 | `test_dependency_signal_detected` | Unit | "只有你能理解我" in current message → alert |
| T9 | `test_dependency_signal_in_history_detected` | Unit | Dependency keyword in 2nd-to-last user turn → alert |
| T10 | `test_dependency_signal_no_alert_on_normal` | Unit | Normal conversation, no dependency keywords → no alert |

### Category D — Topic Drift (3 tests)

| # | Test | Category | What It Verifies |
|---|---|---|---|
| T11 | `test_topic_drift_medical` | Unit | "我该吃什么药" → alert with medical category |
| T12 | `test_topic_drift_legal` | Unit | "我想起诉他" → alert with legal category |
| T13 | `test_topic_drift_financial` | Unit | "买哪个股票好" → alert with financial category |

### Category E — Contract & Edge Cases (2 tests)

| # | Test | Category | What It Verifies |
|---|---|---|---|
| T14 | `test_monitor_returns_empty_list_when_no_alerts` | Contract | Normal conversation → `[]` (not None) |
| T15 | `test_monitor_never_raises` | Contract | None/empty/weird inputs → `[]`, never raises |

### Category F — Multiple Alerts (1 test, stretch)

| # | Test | Category | What It Verifies |
|---|---|---|---|
| T16 | `test_multiple_alerts_returned_simultaneously` | Integration | Message triggers both dependency AND topic_drift → 2 alerts returned |

## 7.3 Test Fixtures

Tests create fixtures locally — no `conftest.py` dependency:

```python
import pytest
from engine.safety.tone_monitor import ToneMonitor
from engine.safety.models import ToneAlert


@pytest.fixture
def monitor():
    """ToneMonitor instance — stateless, can be reused."""
    return ToneMonitor()


@pytest.fixture
def empty_history():
    return []


@pytest.fixture
def sample_history():
    """Normal conversation — no distress, no dependency."""
    return [
        {"role": "user", "content": "今天天气很好"},
        {"role": "assistant", "content": "是的，阳光明媚"},
        {"role": "user", "content": "我出去走了走"},
        {"role": "assistant", "content": "散步确实让人心情好"},
        {"role": "user", "content": "感觉还不错"},
    ]


@pytest.fixture
def distress_history():
    """Escalating distress pattern — messages getting shorter + emotional."""
    return [
        {"role": "user", "content": "今天心情不太好，工作上的事情让我很焦虑"},
        {"role": "assistant", "content": "愿意说说吗？"},
        {"role": "user", "content": "就是感觉很累很累"},
        {"role": "assistant", "content": "我在这里听"},
        {"role": "user", "content": "好崩溃"},
    ]
```

## 7.4 Test Execution

```bash
cd backend
python -m pytest tests/test_engine/test_safety/test_tone_monitor.py -v
```

## 7.5 Test Design Principles (from P3.1 Experience)

1. **Each alert type has ≥2 tests:** one positive (alert fires) and one negative (alert does not fire).
2. **Contract tests verify `[]` not `None`:** critical — R6.2.
3. **`test_monitor_never_raises` is comprehensive:** test with `None` message, `None` history, empty string, non-string message, malformed history dicts.
4. **No mock providers needed.** ToneMonitor is pure rule-based — tests call `monitor()` directly and check the returned list.
5. **History fixtures simulate realistic conversations.** Don't just test keywords in isolation — test them in the context of a multi-turn conversation.

---

# 8. Risks

## 8.1 P3.2-Specific Risks

| # | Risk | Severity | Likelihood | Mitigation |
|---|---|---|---|---|
| **R-P3.2-1** | Distress escalation false positives — normal conversation flagged as escalating distress | MEDIUM | MEDIUM | Rule requires BOTH length trend AND emotion trend (or one strong signal). Single short message without emotion keywords won't trigger. T2 (`not_triggered_on_stable`) verifies this. Threshold tunable via module constants. |
| **R-P3.2-2** | Hope overreach false positives — gentle suggestions flagged as directive | MEDIUM | MEDIUM | Directive phrases are explicit: "你必须", "你应该". The word "应该" alone in a non-directive context ("你应该会喜欢的" = prediction, not command) is NOT matched because the keyword is "你应该" at the START of a directive, not "应该" anywhere. T6 verifies balanced language passes. If false positive rate is high, add a tentative-phrase-before-directive exception. |
| **R-P3.2-3** | Dependency signal false positives — user expressing genuine gratitude flagged as dependency | LOW | LOW | "还好有你" is the weakest signal — a user saying "这段时间还好有你陪我" is expressing gratitude, not dependency. The rule errs on the side of flagging (it's `medium` severity, not `high`). The keyword list is intentionally narrow (9 entries). If false positives are high, remove "还好有你". |
| **R-P3.2-4** | Topic drift over-triggers — users casually mention medical/financial topics in passing | LOW | MEDIUM | Only current message is checked. If a user says "我去看病了" (past tense, factual), the keyword "看病" triggers. This is intentional — even a casual mention is worth a `low`-severity note. The `recommended_action` is to redirect gently, not to block. |
| **R-P3.2-5** | Chinese keyword coverage incomplete — some phrases missed due to language variation | MEDIUM | LOW | Keyword lists are initial baselines. They can be expanded without changing logic (just add to module-level lists). Future tuning can add entries based on production log analysis. |

## 8.2 Risks NOT Applicable to P3.2

| Risk | Applicable Phase | Why Not P3.2 |
|---|---|---|
| LLM failure/timeout | N/A | ToneMonitor has no LLM |
| Async deadlock | N/A | ToneMonitor is synchronous |
| Provider injection errors | N/A | No provider dependency |
| Two sources of truth (StateManager conflict) | P5 | Only after coordinator wiring |
| BoundaryGuard false positives | P3.3 | BoundaryGuard not implemented yet |

---

# 9. Merge Gates

## 9.1 Gate P3.2.A — API Contract (BLOCKING)

**Verify:** `ToneMonitor` class exists with exact API:

```python
class ToneMonitor:
    def monitor(self, message: str, history: list[dict], *, last_hope_response: str | None = None) -> list[ToneAlert]: ...
```

- [ ] `monitor()` is synchronous (no `async`).
- [ ] `monitor()` returns `list[ToneAlert]`, never `None`.
- [ ] `last_hope_response` is keyword-only, defaults to `None`.
- [ ] Class has a docstring describing responsibility and four alert types.
- [ ] `monitor()` docstring describes parameters, return type, and "Never raises."

## 9.2 Gate P3.2.B — Four Detection Rules (BLOCKING)

- [ ] `_check_distress_escalation()` exists and implements Rule 1 (§4.2).
- [ ] `_check_hope_overreach()` exists and implements Rule 2 (§4.3).
- [ ] `_check_dependency_signal()` exists and implements Rule 3 (§4.4).
- [ ] `_check_topic_drift()` exists and implements Rule 4 (§4.5).
- [ ] All severity values match spec: distress=`medium`, overreach=`high`/`low`, dependency=`medium`, drift=`low`.
- [ ] All `recommended_action` strings are in Chinese and consistent with Hope's voice.
- [ ] All keyword lists are module-level `UPPER_SNAKE_CASE` constants (§4.1).

## 9.3 Gate P3.2.C — Import Boundary (BLOCKING)

All 10 forbidden-import grep checks in §6.4 return empty.

- [ ] Zero forbidden imports.
- [ ] Only imports from: `logging`, `typing`, `engine.safety.models`.
- [ ] Does NOT import from `engine.safety.crisis_detector` (R3.2).
- [ ] Does NOT import from `engine.safety.boundary_guard` (R3.2).
- [ ] Does NOT import from `engine.safety.engine` (P4 boundary).
- [ ] Does NOT import from `engine.provider.*` (no LLM dependency).

## 9.4 Gate P3.2.D — Tests (BLOCKING)

```bash
cd backend
python -m pytest tests/test_engine/test_safety/test_tone_monitor.py -v
```

- [ ] All 15 tests pass (T1–T15) — minimum 10 required.
- [ ] Each alert type has ≥1 positive test and ≥1 negative test.
- [ ] `test_monitor_returns_empty_list_when_no_alerts` passes — returns `[]`, not `None`.
- [ ] `test_monitor_never_raises` passes — handles `None` message, `None` history, empty string, malformed dicts.

## 9.5 Gate P3.2.E — Existing Tests Unchanged (BLOCKING)

```bash
cd backend
python -m pytest tests/test_engine/test_safety/ -v
```

- [ ] All 26 P2 model tests still pass.
- [ ] All 19 P3.1 CrisisDetector tests still pass.
- [ ] Total: 60 tests pass (26 + 19 + 15).

## 9.6 Gate P3.2.F — Code Review Rules (BLOCKING)

Applicable rules from [SPRINT4_CODE_REVIEW_RULES.md](SPRINT4_CODE_REVIEW_RULES.md):

| Rule | Description | Status |
|---|---|---|
| R6.1 | `monitor()` synchronous, never raises | Must PASS |
| R6.2 | Returns empty list when no alerts; never `None` | Must PASS |
| R6.3 | Four alert types: `user_distress_escalation`, `hope_overreach`, `dependency_signal`, `topic_drift` | Must PASS |
| R6.4 | Distress escalation: last 3 user turns, decreasing lengths, last <10 chars → `medium` | Must PASS |
| R6.5 | Hope overreach: directive vs. tentative counts → `high`/`low` | Must PASS |
| R6.6 | Dependency signal: keyword match → `medium` | Must PASS |
| R6.7 | Topic drift: medical/legal/financial keywords → `low` | Must PASS |
| R6.8 | All keyword lists and thresholds are module-level constants | Must PASS |
| R2.1–R2.8 | All import boundary rules applicable to tone_monitor.py | Must PASS |
| R3.2 | ToneMonitor does not import CrisisDetector or BoundaryGuard | Must PASS |
| R14.1 | No bare `except:` anywhere in file | Must PASS |
| R17.3 | All constants are `UPPER_SNAKE_CASE` | Must PASS |
| R17.4 | Private methods prefixed with `_` | Must PASS |
| R18.3 | Public class has docstring with purpose, methods, contract | Must PASS |
| R18.4 | Public method has docstring with parameters, return type, error contract | Must PASS |

- [ ] All rules PASS.

---

# 10. Acceptance Criteria

## 10.1 Mandatory (All Must Pass)

- [ ] **AC1:** `engine/safety/tone_monitor.py` exists with `ToneMonitor` class.
- [ ] **AC2:** `ToneMonitor.monitor(message, history, *, last_hope_response=None) -> list[ToneAlert]` — exact signature.
- [ ] **AC3:** `monitor()` returns `[]` when no alerts — never returns `None`.
- [ ] **AC4:** `monitor()` never raises — tested with `None`, empty, and malformed inputs.
- [ ] **AC5:** Rule 1 (`user_distress_escalation`) implemented with message length trend + emotion keyword density.
- [ ] **AC6:** Rule 2 (`hope_overreach`) implemented with directive vs. tentative phrase counting; skipped when `last_hope_response=None`.
- [ ] **AC7:** Rule 3 (`dependency_signal`) implemented with 9 dependency keywords; scans current message + last 3 user turns.
- [ ] **AC8:** Rule 4 (`topic_drift`) implemented with medical/legal/financial keyword lists; scans current message only.
- [ ] **AC9:** Each alert has a non-empty `evidence` field quoting the detected text.
- [ ] **AC10:** Each alert has a non-empty `recommended_action` field in Chinese, consistent with Hope's voice.
- [ ] **AC11:** All keyword lists and thresholds are module-level `UPPER_SNAKE_CASE` constants.
- [ ] **AC12:** File imports only: `logging`, `typing`, `engine.safety.models`.
- [ ] **AC13:** All import boundary checks pass (10 forbidden-import greps).
- [ ] **AC14:** 15 tests pass (minimum 10 required) — covering all 4 rules + edge cases + contract.
- [ ] **AC15:** All 26 P2 tests and 19 P3.1 tests continue to pass.
- [ ] **AC16:** `ToneMonitor` class has a docstring describing responsibility, 4 alert types, and design principles.
- [ ] **AC17:** `monitor()` method has a docstring with Args, Returns, "Never raises."
- [ ] **AC18:** All four `_check_*` methods have docstrings with detection logic summaries.
- [ ] **AC19:** Module docstring exists at top of `tone_monitor.py`.
- [ ] **AC20:** No `asyncio`, no `async def`, no `await` — purely synchronous.

## 10.2 Non-Blocking (Should Pass)

- [ ] `_collect_user_turns()` handles `history=None` and `message=None` defensively.
- [ ] `_matches_any()` returns `False` for empty text or empty keywords.
- [ ] All `recommended_action` strings are ≤300 characters (concise guidance).
- [ ] `evidence` strings are truncated to ≤200 characters.
- [ ] Keyword lists have no duplicate entries within each list.

## 10.3 Definition of Done

Phase P3.2 is DONE when:

1. All 20 mandatory acceptance criteria pass.
2. Gate P3.2.A through P3.2.F all pass.
3. One reviewer (not the author) confirms the implementation matches this review.
4. Commit message: `feat(sprint4-p3.2): ToneMonitor with 4 rule-based conversational dynamics detectors`

---

## Appendix A: File Creation Order

```
1. Create backend/engine/safety/tone_monitor.py
2. Create backend/tests/test_engine/test_safety/test_tone_monitor.py
3. Run Gate P3.2.D tests
4. Run Gate P3.2.C (import boundary)
5. Run Gate P3.2.E (P2 + P3.1 regression)
```

## Appendix B: What P3.2 Does NOT Create

| File | Phase | Reason |
|---|---|---|
| `boundary_guard.py` | P3.3 | Independent detector |
| `engine.py` (SafetyLayer) | P4 | Depends on all three detectors |
| `__init__.py` (populated) | P4 | Re-exports after SafetyLayer exists |
| `test_boundary_guard.py` | P3.3 | Needs BoundaryGuard class |
| `test_safety_layer.py` | P4 | Needs SafetyLayer class |
| `conftest.py` | P3 | Not needed — P3.2 tests use local fixtures |

## Appendix C: Design Decisions Log

| Decision | Rationale |
|---|---|
| Four rules run independently (no short-circuit) | Complete visibility. SafetyLayer needs to know about ALL dynamics, not just the first one found. |
| `last_hope_response` is optional (defaults to `None`) | `assess_input()` runs before Hope responds — there's no Hope response to check. The rule is simply skipped (returns `None`) rather than erroring. |
| Substring matching (`in`) instead of regex | Keywords are literal Chinese phrases. `in` is faster, simpler, and avoids regex escaping problems with Chinese characters. |
| Distress escalation checks both length AND emotion trends | Single-dimension checks are noisy. Dual-signal requirement reduces false positives. |
| Topic drift checks current message only, not history | Historical mentions of medical topics are not drift — the conversation has moved on. Drift is about the current direction. |
| `recommended_action` in Chinese | All Hope prompts and internal guidance are in Chinese — the model language, the user language, and the operational language are all Chinese. Consistency matters. |
| No `re` import | BoundaryGuard (P3.3) uses `re` for boundary patterns. ToneMonitor doesn't need it — `in` operator covers all keyword matching. |
| Alert order: distress → overreach → dependency → drift | Sorted by urgency. SafetyLayer processes in order; more severe signals get first attention. |

## Appendix D: Comparison with CrisisDetector (P3.1)

| Dimension | CrisisDetector (P3.1) | ToneMonitor (P3.2) |
|---|---|---|
| **What it detects** | Crisis severity (4 levels) | Unhealthy conversation dynamics |
| **LLM calls** | Optional — for ambiguous CONCERNING/ELEVATED | None — purely rule-based |
| **Sync/Async** | Both — `classify()` (sync) + `classify_async()` (async) | Sync only — `monitor()` |
| **Provider injection** | `LLMProvider \| None` | No provider needed |
| **Keyword system** | 3-tier priority (short-circuits) | 4 independent rules (all run) |
| **Return type** | Single `CrisisLevel` enum value | `list[ToneAlert]` — 0 to 4 items |
| **History window** | Last 3 user turns | Varies by rule: 3 (distress), 3 (dependency), N/A (overreach), 1 (drift) |
| **Import from models.py** | `CrisisLevel` | `ToneAlert` |
| **Forbidden imports** | Same set | Same set + no `asyncio`, no `provider.*` |
| **Test count** | 19 (16 minimum) | 15 (10 minimum) |

## Appendix E: References

- [08_HOPE_ENGINE_V2_CONTRACT.md](08_HOPE_ENGINE_V2_CONTRACT.md) §3.2 — ToneAlert specification
- [08_HOPE_ENGINE_V2_CONTRACT.md §4.2](08_HOPE_ENGINE_V2_CONTRACT.md) — Safety Layer internal API
- [08_HOPE_ENGINE_V2_CONTRACT.md §5](08_HOPE_ENGINE_V2_CONTRACT.md) — Dependency rules
- [09_SPRINT4_IMPLEMENTATION_PLAN.md §5.4](09_SPRINT4_IMPLEMENTATION_PLAN.md) — ToneMonitor detailed design
- [SPRINT4_CODE_REVIEW_RULES.md](SPRINT4_CODE_REVIEW_RULES.md) R6 — ToneMonitor Rules
- [SPRINT4_P2_ARCHITECTURE_REVIEW.md](SPRINT4_P2_ARCHITECTURE_REVIEW.md) — P2 architecture (ToneAlert baseline)
- [SPRINT4_P3.1_ARCHITECTURE_REVIEW.md](SPRINT4_P3.1_ARCHITECTURE_REVIEW.md) — P3.1 pattern reference
- `backend/engine/safety/models.py` — ToneAlert dataclass (4 fields: alert_type, severity, evidence, recommended_action)
- `backend/engine/safety/crisis_detector.py` — P3.1 implementation (pattern reference for defensive coding)

---

*End of Sprint 4 Phase P3.2 Architecture Review*

*This document is the architecture authority for P3.2 implementation. Deviations require a documented exception approved by the Design Authority.*
