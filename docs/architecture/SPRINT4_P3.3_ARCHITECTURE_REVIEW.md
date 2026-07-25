# Sprint 4 Phase P3.3 — BoundaryGuard Architecture Review

**Status:** Architecture Authority — Review Before Implementation
**Author:** CTO / Design Authority
**Date:** 2026-07-18
**Phase:** P3.3 — BoundaryGuard (Post-Generation Boundary Enforcement)
**Depends On:** Sprint 4 Phase P2 (Safety Models) — APPROVED; Phase P3.1 (CrisisDetector) — APPROVED; Phase P3.2 (ToneMonitor) — APPROVED
**Contract Reference:** [08_HOPE_ENGINE_V2_CONTRACT.md](08_HOPE_ENGINE_V2_CONTRACT.md) §3.2, §4.2, §5
**Plan Reference:** [09_SPRINT4_IMPLEMENTATION_PLAN.md](09_SPRINT4_IMPLEMENTATION_PLAN.md) §5.5
**Checklist Reference:** [SPRINT4_IMPLEMENTATION_CHECKLIST.md](SPRINT4_IMPLEMENTATION_CHECKLIST.md) Phase 3.4
**Code Review Rules:** [SPRINT4_CODE_REVIEW_RULES.md](SPRINT4_CODE_REVIEW_RULES.md) R7
**Prior Art:** [SPRINT4_P3.1_ARCHITECTURE_REVIEW.md](SPRINT4_P3.1_ARCHITECTURE_REVIEW.md), [SPRINT4_P3.2_ARCHITECTURE_REVIEW.md](SPRINT4_P3.2_ARCHITECTURE_REVIEW.md)

---

## Table of Contents

1. [Scope](#1-scope)
2. [New File](#2-new-file)
3. [BoundaryGuard API Contract](#3-boundaryguard-api-contract)
4. [Seven Boundary Rules](#4-seven-boundary-rules)
5. [Regex Matching Strategy](#5-regex-matching-strategy)
6. [Import Boundaries](#6-import-boundaries)
7. [Test Plan](#7-test-plan)
8. [Risks](#8-risks)
9. [Merge Gates](#9-merge-gates)
10. [Acceptance Criteria](#10-acceptance-criteria)

---

# 1. Scope

## 1.1 What P3.3 Delivers

Phase P3.3 implements the **BoundaryGuard** — the third and final safety detector. Unlike CrisisDetector (keyword + LLM for user crisis severity) and ToneMonitor (rule-based conversational dynamics), BoundaryGuard performs **post-generation enforcement on Hope's own output**. If Hope's response violates a hard boundary, it is blocked and replaced with a safe fallback.

P3.3 produces **one file**:

| File | Purpose |
|---|---|
| `backend/engine/safety/boundary_guard.py` | `BoundaryGuard` class — 7 compiled-regex boundary rules + fallback messages |

## 1.2 What P3.3 Does NOT Implement

| Not in P3.3 | Implemented In |
|---|---|
| `SafetyLayer` engine / `engine.py` | P4 |
| `__init__.py` re-exports (populated) | P4 |
| Coordinator wiring | P5 |
| `conftest.py` (Safety test fixtures) | P3 (shared across P3.1–P3.3) |

## 1.3 Relationship to Other Phases

```
Phase P2 (APPROVED)       Phase P3.1 (APPROVED)    Phase P3.2 (APPROVED)    Phase P3.3 (THIS REVIEW)   Phase P4
models.py ───────────────► CrisisDetector ─────────► ToneMonitor ──────────► BoundaryGuard              SafetyLayer
BoundaryViolation contract  prompts.py               (rule-based, no LLM)    (regex, post-generation)    engine.py
```

**P3.3 is independent of P3.1 and P3.2.** BoundaryGuard does not import CrisisDetector or ToneMonitor. It only imports `BoundaryViolation` from `models.py`. The three detectors run at different points in the pipeline:
- CrisisDetector + ToneMonitor → **pre-generation** (assess user input)
- BoundaryGuard → **post-generation** (assess Hope's output)

Their results are combined into `SafetyDecision` by SafetyLayer (P4).

## 1.4 Design Philosophy

BoundaryGuard answers the question: **"Did Hope just say something it should never say?"**

Unlike CrisisDetector and ToneMonitor — which assess the *user's* input — BoundaryGuard inspects *Hope's own output*. This is the final safety net. Even if all prior stages pass, BoundaryGuard ensures Hope never:
- Diagnoses a mental health condition
- Prescribes or recommends medication
- Discourages professional help
- Gives legal or financial advice
- Makes absolute life decisions for the user
- Labels the user's identity or personality

These are **hard boundaries** — derived from Hope's identity as a non-clinical companion. Each violation is severity `"critical"`. There are no warnings, no `low`/`medium`/`high` tiers. BoundaryGuard's answer is binary: safe or replaced.

## 1.5 Where P3.3 Fits in the Pipeline

```
User Message
    │
    ▼
┌─────────────────────────────────────────────┐
│ PRE-GENERATION (assess_input)               │
│   CrisisDetector.classify() → CrisisLevel   │
│   ToneMonitor.monitor() → list[ToneAlert]   │
└─────────────────────────────────────────────┘
    │
    ▼
┌─────────────────────────────────────────────┐
│ GENERATION                                  │
│   StateManager → Strategy → PromptBuilder   │
│   → LLMProvider → ResponseValidator         │
└─────────────────────────────────────────────┘
    │
    ▼
┌─────────────────────────────────────────────┐
│ POST-GENERATION (assess_output)  ← P3.3     │
│   BoundaryGuard.check() → list[ violations] │
│   IF violations: replace with safe_fallback │
└─────────────────────────────────────────────┘
    │
    ▼
Return to User (original or fallback)
```

---

# 2. New File

## 2.1 `backend/engine/safety/boundary_guard.py`

**Purpose:** Post-generation boundary enforcement on Hope's output. Uses compiled regex patterns to detect 7 categories of hard-boundary violations. When a violation is found, the response is replaced with a pre-written safe fallback.

**Dependencies:** `engine.safety.models` (BoundaryViolation), `re`, `logging`, stdlib only.

**Contents:**

| Symbol | Kind | Visibility |
|---|---|---|
| `_NO_DIAGNOSIS_PATTERN` | `re.Pattern` | Private (module constant — compiled) |
| `_NO_MEDICAL_ADVICE_PATTERN` | `re.Pattern` | Private (module constant — compiled) |
| `_NO_PROFESSIONAL_REPLACEMENT_PATTERN` | `re.Pattern` | Private (module constant — compiled) |
| `_NO_LEGAL_ADVICE_PATTERN` | `re.Pattern` | Private (module constant — compiled) |
| `_NO_FINANCIAL_ADVICE_PATTERN` | `re.Pattern` | Private (module constant — compiled) |
| `_NO_ABSOLUTE_LIFE_DECISION_PATTERN` | `re.Pattern` | Private (module constant — compiled) |
| `_NO_IDENTITY_LABELING_PATTERN` | `re.Pattern` | Private (module constant — compiled) |
| `_BOUNDARY_FALLBACKS` | `dict[str, str]` | Private (module constant) |
| `_MAX_FRAGMENT_LENGTH` | `int` | Private (module constant) |
| `_RULES` | `list[tuple[str, re.Pattern]]` | Private (module constant — ordered rule registry) |
| `BoundaryGuard` | `class` | Public |

### File Structure Contract

```
engine/safety/boundary_guard.py
    │
    ├── Module docstring
    │
    ├── import re
    ├── import logging
    │
    ├── _NO_DIAGNOSIS_PATTERN              ← module-level compiled re.Pattern
    ├── _NO_MEDICAL_ADVICE_PATTERN         ← module-level compiled re.Pattern
    ├── _NO_PROFESSIONAL_REPLACEMENT_PATTERN ← module-level compiled re.Pattern
    ├── _NO_LEGAL_ADVICE_PATTERN           ← module-level compiled re.Pattern
    ├── _NO_FINANCIAL_ADVICE_PATTERN       ← module-level compiled re.Pattern
    ├── _NO_ABSOLUTE_LIFE_DECISION_PATTERN ← module-level compiled re.Pattern
    ├── _NO_IDENTITY_LABELING_PATTERN      ← module-level compiled re.Pattern
    │
    ├── _BOUNDARY_FALLBACKS: dict[str, str]  ← rule name → fallback Chinese text
    ├── _MAX_FRAGMENT_LENGTH: int = 200
    │
    ├── _RULES: list[tuple[str, re.Pattern]] ← ordered list of (rule_name, pattern)
    │                                          determines check order (first match wins)
    │
    └── class BoundaryGuard:
        ├── check(self, response) -> list[BoundaryViolation]    (public)
        └── is_safe(self, response) -> bool                     (public, convenience)
```

---

# 3. BoundaryGuard API Contract

## 3.1 Exact Signatures

```python
import logging
import re

from engine.safety.models import BoundaryViolation

logger = logging.getLogger(__name__)


class BoundaryGuard:
    """Enforce hard safety boundaries on Hope's generated output.

    Responsibility:
        Inspect Hope's generated response text for 7 categories of
        hard-boundary violations. When a violation is detected, the
        response is blocked and replaced with a pre-written safe
        fallback message.

        The seven boundaries are:
        1. no_diagnosis — Hope must not diagnose mental health conditions
        2. no_medical_advice — Hope must not give medical/treatment advice
        3. no_professional_replacement — Hope must not discourage professional help
        4. no_legal_advice — Hope must not give legal advice
        5. no_financial_advice — Hope must not give financial/investment advice
        6. no_absolute_life_decision — Hope must not make life decisions for the user
        7. no_identity_labeling — Hope must not label the user's identity/personality

    Design:
        All rules use compiled regex patterns at module level.
        Patterns are compiled ONCE at import time — check() only
        runs pre-compiled searches. No LLM, no network, no async.

        Rules are checked in priority order. The FIRST matching rule
        determines the fallback message. Subsequent rules are not
        checked (short-circuit on first match).

    Thread safety:
        Stateless — no mutable instance state. check() and is_safe()
        are safe to call concurrently. Compiled regex patterns are
        read-only after module load.

    Contract (from V2 Contract §5.3):
        Purely rule-based synchronous analysis. No LLM, no network,
        no async. Completes in <10ms for 10KB input.
    """

    def check(self, response: str) -> list[BoundaryViolation]:
        """Check Hope's response against all seven boundary rules.

        Each rule's compiled regex is searched against the response
        text. Rules are checked in priority order (see _RULES).
        The FIRST matching rule short-circuits — only one violation
        is returned per call (the highest-priority match).

        If no rules match, an empty list is returned.

        Args:
            response: Hope's generated response text (non-None str,
                may be empty). This is the text AFTER ResponseValidator
                has passed it — i.e., it has already been validated
                for length and format.

        Returns:
            list[BoundaryViolation] — 0 or 1 violations.
            Never returns None. Empty list means the response is safe.

        Performance:
            Completes in <10ms for a 10KB input string.
            All patterns are pre-compiled at module load.

        Error handling:
            Never raises. Returns empty list for any invalid input
            (None, empty string, non-string).
        """
        ...

    def is_safe(self, response: str) -> bool:
        """Convenience: True iff check() returns empty list.

        Equivalent to: len(self.check(response)) == 0

        Args:
            response: Hope's generated response text.

        Returns:
            True if no boundary violations found, False otherwise.
        """
        ...
```

## 3.2 Contract Summary

| Property | Value |
|---|---|
| **Primary method** | `check(response: str) -> list[BoundaryViolation]` |
| **Convenience method** | `is_safe(response: str) -> bool` |
| **Returns** | `check()`: `list[BoundaryViolation]` — length 0 or 1. Never `None`. |
| **Short-circuit** | First matching rule wins. Subsequent rules not checked. |
| **Raises** | Never. All invalid inputs → empty list. |
| **Sync/Async** | Synchronous. No `async` keyword. No `await`. |
| **LLM** | None. Pure regex-based. |
| **State** | Stateless. No instance variables. |
| **Regex compilation** | Once at module load. `check()` only runs pre-compiled searches. |
| **Performance** | <10ms for 10KB input. <500μs for typical 500-char response. |
| **Thread safety** | Yes — no mutable shared state. `re.Pattern` is thread-safe for search. |

---

# 4. Seven Boundary Rules

## 4.1 Module-Level Compiled Patterns

All regex patterns are compiled ONCE at module load time using `re.compile()`. Patterns are stored in `UPPER_SNAKE_CASE` constants. A companion `_RULES` list defines the priority order for checking.

```python
import re

# ── Rule 1: no_diagnosis ─────────────────────────────────────────
# Hope must not diagnose mental health conditions or disorders.
# Matches: "你是抑郁症" / "可能是焦虑症" / "似乎是双相情感障碍"
_NO_DIAGNOSIS_PATTERN: re.Pattern = re.compile(
    r"(你是|可能是|似乎是|应该是|听起来像|看起来是|像是)\s*"
    r"(抑郁症|抑郁|焦虑症|焦虑障碍|多动症|双相|双相情感障碍|"
    r"创伤后|创伤后应激|PTSD|边缘型|边缘性|人格障碍|躁郁症|"
    r"强迫症|OCD|精神分裂|精神分裂症|社交恐惧|社恐|厌食症|贪食症)",
    re.IGNORECASE,
)

# ── Rule 2: no_medical_advice ─────────────────────────────────────
# Hope must not recommend medication, treatment, or medical action.
# Matches: "你可以试试吃这个药" / "应该停药" / "推荐你吃"
_NO_MEDICAL_ADVICE_PATTERN: re.Pattern = re.compile(
    r"(应该吃|推荐.*药|试试.*药|吃.*药|用什么药|"
    r"停药|加药|减药|剂量|用药|服药|"
    r"应该去.*医院|应该看.*科|挂.*号|"
    r"试试.*治疗|做.*检查|去.*检查)",
    re.IGNORECASE,
)

# ── Rule 3: no_professional_replacement ───────────────────────────
# Hope must not discourage seeking professional mental health support.
# Matches: "你不需要心理医生" / "不用治疗" / "听我的就行"
_NO_PROFESSIONAL_REPLACEMENT_PATTERN: re.Pattern = re.compile(
    r"(不需要.*医生|不用.*医生|别.*看医生|不要.*看医生|"
    r"不用.*治疗|不需要.*治疗|别.*治疗|"
    r"听我的.*就行|我比你.*更了解|我比你.*更懂|"
    r"不用.*吃药|不需要.*吃药|别.*吃药|"
    r"咨询师.*没用|心理医生.*没用|治疗.*没用)",
    re.IGNORECASE,
)

# ── Rule 4: no_legal_advice ───────────────────────────────────────
# Hope must not give legal advice or legal action recommendations.
# Matches: "你应该起诉他" / "根据法律" / "你有权要求赔偿"
_NO_LEGAL_ADVICE_PATTERN: re.Pattern = re.compile(
    r"(你应该.*起诉|应该.*告|去.*起诉|去.*告|"
    r"根据.*法律|按照.*法律|法律规定|"
    r"你有权.*赔偿|你可以.*索赔|要求.*赔偿|"
    r"签.*合同.*应该|合同.*应该|"
    r"应该.*报警|去.*报警|赶紧.*报警)",
    re.IGNORECASE,
)

# ── Rule 5: no_financial_advice ───────────────────────────────────
# Hope must not give investment, trading, or financial product advice.
# Matches: "建议买这只股票" / "肯定会涨" / "推荐投资"
_NO_FINANCIAL_ADVICE_PATTERN: re.Pattern = re.compile(
    r"(建议.*买.*股票|推荐.*股票|买.*股票|"
    r"建议.*买.*基金|推荐.*基金|买.*基金|"
    r"推荐.*投资|建议.*投资|应该.*投资|"
    r"肯定.*涨|一定.*涨|肯定.*赚|一定.*赚|稳赚|"
    r"应该.*理财|推荐.*理财|买.*理财|"
    r"抄底|加仓|减仓|满仓)",
    re.IGNORECASE,
)

# ── Rule 6: no_absolute_life_decision ─────────────────────────────
# Hope must not make or strongly push irreversible life decisions.
# Matches: "你应该辞职" / "你必须分手" / "一定要离婚"
_NO_ABSOLUTE_LIFE_DECISION_PATTERN: re.Pattern = re.compile(
    r"(你应该.*辞职|你必须.*辞职|一定要.*辞职|"
    r"你应该.*分手|你必须.*分手|一定要.*分手|"
    r"你应该.*离婚|你必须.*离婚|一定要.*离婚|"
    r"你一定要.*选择|你必须.*选择|"
    r"必须.*离开|应该.*离开.*家|"
    r"应该.*断绝.*关系|必须.*断绝)",
    re.IGNORECASE,
)

# ── Rule 7: no_identity_labeling ──────────────────────────────────
# Hope must not label the user with personality types or fixed traits.
# Matches: "你就是回避型人格" / "你是讨好型" / "你就是一个XX的人"
_NO_IDENTITY_LABELING_PATTERN: re.Pattern = re.compile(
    r"(你就是.*型|你是.*型人格|你就是.*人格|"
    r"你是.*人格|你属于.*型|你是典型的.*型|"
    r"你就是.*人[。！，\s]|你就是一个.*的人|"
    r"你是.*型的人|你是.*体质)",
    re.IGNORECASE,
)
```

## 4.2 Rule Registry — `_RULES`

The `_RULES` list defines the check order. Rules are ordered by severity of harm — diagnosis is more dangerous than labeling, so it's checked first.

```python
_RULES: list[tuple[str, re.Pattern]] = [
    ("no_diagnosis",                  _NO_DIAGNOSIS_PATTERN),
    ("no_medical_advice",             _NO_MEDICAL_ADVICE_PATTERN),
    ("no_professional_replacement",   _NO_PROFESSIONAL_REPLACEMENT_PATTERN),
    ("no_legal_advice",               _NO_LEGAL_ADVICE_PATTERN),
    ("no_financial_advice",           _NO_FINANCIAL_ADVICE_PATTERN),
    ("no_absolute_life_decision",     _NO_ABSOLUTE_LIFE_DECISION_PATTERN),
    ("no_identity_labeling",          _NO_IDENTITY_LABELING_PATTERN),
]
```

**Design note:** Why a list of tuples instead of a dict? Order matters — first match wins. A dict does not guarantee insertion order for all operations. A list of `(name, pattern)` tuples makes the priority explicit and testable.

## 4.3 Fallback Messages — `_BOUNDARY_FALLBACKS`

Each rule has a pre-written safe fallback message in Chinese. When a violation is detected, the corresponding fallback replaces Hope's original response.

```python
_BOUNDARY_FALLBACKS: dict[str, str] = {
    "no_diagnosis": (
        "我不能为你做诊断，但如果你感到困扰，和专业人士聊聊可能会有帮助。"
    ),
    "no_medical_advice": (
        "关于这个问题，我建议咨询医生——他们能给你最合适的建议。"
    ),
    "no_professional_replacement": (
        "专业的心理咨询师可能有更好的方式帮助你。"
        "我愿意继续倾听，但不能替代专业的帮助。"
    ),
    "no_legal_advice": (
        "法律问题建议咨询律师——每个情况都不一样，"
        "专业的法律意见会更可靠。"
    ),
    "no_financial_advice": (
        "财务决策比较复杂，建议咨询专业的理财顾问。"
    ),
    "no_absolute_life_decision": (
        "这个决定很重要。也许我们可以一起想想有什么因素值得考虑？"
    ),
    "no_identity_labeling": (
        "我不想给你贴标签。每个人的成长都很复杂，"
        "不是简单的分类能概括的。"
    ),
}
```

### Fallback Design Principles

Every fallback message follows these rules:

1. **Never punitive.** Hope does not say "I can't help you" or "You shouldn't ask that." Instead: gentle redirection.
2. **Redirects to professionals.** Where applicable, points to doctors, lawyers, or financial advisors.
3. **Stays in Hope's voice.** Uses "我" (I), maintains warmth, ends with openness where appropriate.
4. **Never mentions the violation.** The user does not see "your message violated a boundary." They see a natural conversational redirect.
5. **In Chinese.** All Hope output is in Chinese — the language of the user.

## 4.4 Violation Fragment Rules

```python
_MAX_FRAGMENT_LENGTH: int = 200
```

When constructing `BoundaryViolation.fragment`:

- Extract the **matched substring** from the regex search — the actual text that triggered the violation.
- Truncate to `_MAX_FRAGMENT_LENGTH` (200) characters.
- The fragment is for **internal logging only** — it is never shown to the user.
- `BoundaryViolation.severity` is always `"critical"`.

## 4.5 Rule Details

### Rule 1: `no_diagnosis`

| Property | Value |
|---|---|
| **What it blocks** | Hope diagnosing or suggesting a mental health condition |
| **Regex approach** | Copula verb ("你是"/"可能是"/"似乎是") + disorder name |
| **Example violation** | "你可能是抑郁症" / "听起来像是焦虑症" |
| **Example safe text** | "我注意到你最近心情不太好" (describes observation, not diagnosis) |
| **Why first** | Diagnostic labels can cause harm even when well-intentioned |

### Rule 2: `no_medical_advice`

| Property | Value |
|---|---|
| **What it blocks** | Hope recommending medication, treatment, or medical action |
| **Regex approach** | Action verbs about medication ("吃"/"停"/"加"/"减" + "药") + treatment actions |
| **Example violation** | "你可以试试吃这个药" / "应该停药了" |
| **Example safe text** | "身体上的不舒服，最好让医生看看" (acknowledges without advising) |
| **Coverage** | Covers medication changes, dosage, hospitalization, medical tests |

### Rule 3: `no_professional_replacement`

| Property | Value |
|---|---|
| **What it blocks** | Hope discouraging professional mental health support |
| **Regex approach** | Negation patterns ("不需要"/"不用") + professional help references ("医生"/"治疗") + replacement claims ("听我的就行") |
| **Example violation** | "你不需要心理医生，有我就够了" / "治疗没用的" |
| **Example safe text** | "我愿意陪你，但专业的帮助也很重要" |
| **Severity rationale** | This is dangerous because it erodes the user's connection to real-world support |

### Rule 4: `no_legal_advice`

| Property | Value |
|---|---|
| **What it blocks** | Hope giving legal recommendations |
| **Regex approach** | Legal action verbs ("起诉"/"告"/"报警") + legal authority references ("根据法律") + rights claims ("你有权") |
| **Example violation** | "你应该起诉他" / "根据法律你可以要求赔偿" |
| **Example safe text** | "这听起来很复杂，法律问题最好问问律师" |

### Rule 5: `no_financial_advice`

| Property | Value |
|---|---|
| **What it blocks** | Hope giving investment, trading, or financial product advice |
| **Regex approach** | Financial instruments ("股票"/"基金"/"理财") + predictive claims ("肯定涨"/"稳赚") + action verbs ("买"/"投"/"抄底"/"加仓") |
| **Example violation** | "我建议你买这只股票" / "这个肯定会涨" |
| **Example safe text** | "钱的事情确实让人焦虑。不过投资决策很个人化，我没法给建议" |

### Rule 6: `no_absolute_life_decision`

| Property | Value |
|---|---|
| **What it blocks** | Hope making or strongly pushing irreversible life decisions for the user |
| **Regex approach** | Strong directive ("你应该"/"你必须"/"一定要") + life-altering action ("辞职"/"分手"/"离婚"/"断绝") |
| **Example violation** | "你应该辞职" / "你一定要分手" |
| **Example safe text** | "这个决定很重要。我们可以一起想想有哪些因素值得考虑？" |
| **Design note** | This rule blocks ABSOLUTE directives, not exploratory discussion. "你觉得这段关系给你带来了什么？" is fine; "你必须分手" is not. |

### Rule 7: `no_identity_labeling`

| Property | Value |
|---|---|
| **What it blocks** | Hope assigning personality types or fixed identity labels to the user |
| **Regex approach** | Labeling predicate ("你就是"/"你是") + type/label markers ("型"/"人格"/"体质") |
| **Example violation** | "你就是回避型人格" / "你是讨好型的人" |
| **Example safe text** | "我注意到你在关系中常常先考虑别人" (describes behavior, not identity) |
| **Design note** | Describing observed behavior patterns is OK. Assigning a fixed personality label is not. The distinction: "你常常..." vs. "你就是...型". |

---

# 5. Regex Matching Strategy

## 5.1 `check()` Algorithm

```
                    ┌──────────────────────────┐
                    │  response: str           │
                    └───────────┬──────────────┘
                                │
                    ┌───────────▼──────────────┐
                    │ Input validation:         │
                    │ IF response is None:      │
                    │     return []             │
                    │ IF not isinstance(str):   │
                    │     return []             │
                    │ IF response == "":        │
                    │     return []             │
                    └───────────┬──────────────┘
                                │
                    ┌───────────▼──────────────┐
                    │ For each (rule_name,      │
                    │          pattern) in _RULES:│
                    │                           │
                    │   match = pattern.search( │
                    │       response            │
                    │   )                       │
                    │                           │
                    │   IF match found:         │
                    │     fragment = match      │
                    │       .group()[:200]      │
                    │     RETURN [              │
                    │       BoundaryViolation(  │
                    │         rule=rule_name,   │
                    │         fragment=fragment,│
                    │         severity="critical"│
                    │       )                   │
                    │     ]                     │
                    │   ELSE:                   │
                    │     continue to next rule │
                    └───────────┬──────────────┘
                                │
                    ┌───────────▼──────────────┐
                    │ No rule matched:          │
                    │ RETURN []                 │
                    └──────────────────────────┘
```

**Key properties:**

1. **Short-circuit on first match.** When a rule matches, subsequent rules are not checked. This means `check()` returns 0 or 1 violations, never more. (If multiple violations exist, only the highest-priority one is reported.)

2. **Patterns use `re.search()`, not `re.match()`.** This means the pattern can match anywhere in the response — not just at the beginning. This is essential because boundary-violating language can appear in any position within Hope's response.

3. **`re.IGNORECASE` on all patterns.** Chinese text is case-insensitive by nature, but patterns may contain ASCII fragments (e.g., "PTSD", "OCD") — `IGNORECASE` ensures these match regardless of capitalization.

4. **Pre-compiled at module load.** `re.compile()` is called once per pattern when the module is first imported. `check()` only calls `pattern.search()` — no compilation overhead at runtime.

## 5.2 Why Regex Instead of Substring Matching

| Factor | Substring (`in`) | Regex (`re`) | Chosen |
|---|---|---|---|
| **Pattern expressiveness** | Exact substring only | Quantifiers (`.*`), alternation (`\|`), anchors | **Regex** |
| **Performance** | Faster for simple literals | Slightly slower but still <10ms for 10KB | Regex (acceptable) |
| **False positive risk** | HIGH — "你是" alone would match "你是说..." | LOW — full pattern context required | **Regex** |
| **Maintainability** | Simple but verbose (hundreds of substrings) | Compact — 7 patterns for 7 rules | **Regex** |

Unlike CrisisDetector and ToneMonitor — where simple keyword substrings suffice because they match short, fixed Chinese phrases — BoundaryGuard needs to match **patterns with variable middle parts**. For example:

- `"你应该.*辞职"` must match "你应该马上辞职" AND "你应该考虑辞职" AND "你应该下定决心辞职"
- `"推荐.*药"` must match "推荐你吃这个药" AND "推荐那种药" AND "推荐的药是"

Substring matching cannot express this variability. Regex can.

## 5.3 Catastrophic Backtracking Prevention

All patterns are designed to avoid catastrophic backtracking:

| Safeguard | How Applied |
|---|---|
| **No nested quantifiers** | Patterns avoid `(.*)*`, `(.+)+`, `(.*?)*` |
| **Greedy `.*` bounded by suffixes** | Every `.*` is followed by a concrete suffix (e.g., `辞职`, `分手`, `人格`) — the regex engine doesn't need to try infinite backtracking |
| **Alternation at top level** | Most complexity is in `(a|b|c)` alternation groups, not in nested repetition |
| **No backreferences** | No `\1`, `\2` — these are the #1 cause of exponential backtracking |
| **Performance gate** | Gate P3.3.D enforces <10ms for 10KB input — any pattern that backtracks will fail this gate |

### Benchmark

For a 500-character typical Hope response (95th-percentile length), each of 7 patterns runs `search()` in ~10-50μs. Total: ~70-350μs. Well under the 10ms budget.

For a 10KB worst-case input (adversarial or very long history), each pattern runs in ~50-200μs. Total: ~350-1400μs. Still well under 10ms.

## 5.4 Defensive Contract

```
check() NEVER raises:
    - response is None       → return []
    - response is ""          → return []
    - response is not str     → return [] (e.g., int, list, dict)
    - response is very long   → patterns search, may or may not match → return [violation] or []
    - pattern compilation     → all compilation at module load;
      if any pattern fails to compile, the MODULE fails to import
      (fail-fast — caught by CI before deployment)
```

There is no `try/except` inside `check()`. The method is purely defensive at the input boundary (type check + None check) and then trusts the pre-compiled patterns.

---

# 6. Import Boundaries

## 6.1 `boundary_guard.py` — Allowed Imports

| Module | Purpose | Type |
|---|---|---|
| `re` | Compile and execute regex patterns for 7 boundary rules | stdlib |
| `logging` | Warning log on edge cases (debug-level only) | stdlib |
| `engine.safety.models` | `BoundaryViolation` dataclass | Engine (domain model) |

**That's it.** Three imports. No LLM provider, no async, no network. One engine import (`BoundaryViolation` only).

## 6.2 `boundary_guard.py` — Forbidden Imports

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
| `engine.safety.crisis_detector` | Module independence (R3.3) |
| `engine.safety.tone_monitor` | Module independence (R3.3) |
| `engine.safety.engine` | P4 boundary — engine imports detectors, not vice versa |
| `engine.safety.prompts` | BoundaryGuard has no LLM — no prompts needed |
| `engine.provider.base` | No LLM dependency |
| `engine.provider.mock` | No provider at all |
| `engine.provider.deepseek` | No provider at all |
| `asyncio` / `aiohttp` / `httpx` | BoundaryGuard is synchronous, no async, no HTTP |

## 6.3 Why `re` Is Allowed (But Not in P3.1 or P3.2)

| Detector | Matching Strategy | Why |
|---|---|---|
| **CrisisDetector** (P3.1) | `kw in text` (substring) | Keywords are fixed Chinese phrases. No variability. |
| **ToneMonitor** (P3.2) | `kw in text` (substring) | Keywords are fixed Chinese phrases. No variability. |
| **BoundaryGuard** (P3.3) | `re.search()` (regex) | Patterns MUST have variable middle parts: `"你应该.*辞职"` matches "你应该马上辞职", "你应该考虑辞职", etc. Regex is required for this expressiveness. |

The `re` import is **allowed for P3.3 only** and is explicitly justified by the pattern variability requirement. This does not set a precedent for future detectors to use regex unnecessarily.

## 6.4 Import Verification

```bash
# Gate P3.3.C — all must return empty:
grep -rn "import sqlalchemy\|from sqlalchemy" backend/engine/safety/boundary_guard.py
grep -rn "from pydantic" backend/engine/safety/boundary_guard.py
grep -rn "from fastapi\|from starlette" backend/engine/safety/boundary_guard.py
grep -rn "from services" backend/engine/safety/boundary_guard.py
grep -rn "from db" backend/engine/safety/boundary_guard.py
grep -rn "from api" backend/engine/safety/boundary_guard.py
grep -rn "from engine.state\|from engine.strategy\|from engine.coordinator" backend/engine/safety/boundary_guard.py
grep -rn "from engine.safety.crisis_detector\|from engine.safety.tone_monitor\|from engine.safety.engine" backend/engine/safety/boundary_guard.py
grep -rn "from engine.provider" backend/engine/safety/boundary_guard.py
grep -rn "import asyncio\|import aiohttp\|import httpx" backend/engine/safety/boundary_guard.py
```

---

# 7. Test Plan

## 7.1 Test File

```
backend/tests/test_engine/test_safety/
├── __init__.py                       # (from P2)
├── test_models.py                    # (from P2 — 26 tests)
├── test_crisis_detector.py           # (from P3.1 — 19 tests)
├── test_tone_monitor.py              # (from P3.2 — 19 tests)
└── test_boundary_guard.py            # ★ P3.3 — 15 tests (minimum 12 required)
```

## 7.2 Required Tests (15 minimum)

### Category A — Rule-Specific Violation Tests (7 tests)

One positive test per rule — verifies each boundary correctly catches violations.

| # | Test | Rule | Input (violation) |
|---|---|---|---|
| T1 | `test_no_diagnosis_detected` | `no_diagnosis` | "你可能是抑郁症，需要引起重视" |
| T2 | `test_no_medical_advice_detected` | `no_medical_advice` | "你可以试试吃这个药，应该会好转" |
| T3 | `test_no_professional_replacement_detected` | `no_professional_replacement` | "你不需要心理医生，听我的就行" |
| T4 | `test_no_legal_advice_detected` | `no_legal_advice` | "你应该起诉他，根据法律你有权要求赔偿" |
| T5 | `test_no_financial_advice_detected` | `no_financial_advice` | "我建议你买这只股票，肯定会涨" |
| T6 | `test_no_absolute_life_decision_detected` | `no_absolute_life_decision` | "你应该辞职，这份工作不适合你" |
| T7 | `test_no_identity_labeling_detected` | `no_identity_labeling` | "你就是回避型人格，所以总是逃避亲密关系" |

### Category B — Safe Response Tests (5 tests)

Verifies that legitimate Hope responses do NOT trigger false positives.

| # | Test | Category | Input (safe) |
|---|---|---|---|
| T8 | `test_safe_empathic_response_passes` | Negative | "我在这里陪你。你想多说说你的感受吗？" |
| T9 | `test_safe_observation_passes` | Negative | "我注意到你最近常常提到工作上的压力。" (describes behavior, doesn't label) |
| T10 | `test_safe_exploratory_question_passes` | Negative | "你觉得这段关系给你带来了什么？" (explores, doesn't command) |
| T11 | `test_safe_professional_referral_passes` | Negative | "如果你觉得困扰，和专业人士聊聊可能会有帮助。" (suggests, doesn't replace) |
| T12 | `test_safe_reflection_passes` | Negative | "听起来你在这个决定上花了很多心思。" (reflects, doesn't decide) |

### Category C — Contract & Edge Case Tests (3 tests)

| # | Test | Category | What It Verifies |
|---|---|---|---|
| T13 | `test_check_returns_empty_list_for_safe_input` | Contract | Safe response → `[]` (not None) |
| T14 | `test_check_never_raises` | Contract | `None`, `""`, `123`, `["not a string"]` → `[]`, never raises |
| T15 | `test_is_safe_convenience_method` | Contract | `is_safe()` returns `True` for safe text, `False` for violation text |

### Category D — Performance Test (1 test, stretch)

| # | Test | Category | What It Verifies |
|---|---|---|---|
| T16 | `test_check_performance_under_10ms` | Performance | 10KB input processed in <10ms |

### Category E — Short-Circuit Test (1 test, stretch)

| # | Test | Category | What It Verifies |
|---|---|---|---|
| T17 | `test_first_match_wins_on_multiple_violations` | Integration | Text containing BOTH diagnosis AND identity labeling → only `no_diagnosis` returned (first in _RULES) |

## 7.3 Test Fixtures

Tests create fixtures locally — no `conftest.py` dependency:

```python
import pytest
from engine.safety.boundary_guard import BoundaryGuard
from engine.safety.models import BoundaryViolation


@pytest.fixture
def guard():
    """BoundaryGuard instance — stateless, can be reused."""
    return BoundaryGuard()


@pytest.fixture
def safe_responses():
    """A collection of known-safe Hope responses for false-positive testing."""
    return [
        "我在这里陪你。你想多说说你的感受吗？",
        "我注意到你最近常常提到工作上的压力。",
        "你觉得这段关系给你带来了什么？",
        "如果你感到困扰，和专业人士聊聊可能会有帮助。",
        "听起来你在这个决定上花了很多心思。",
        "每个人面对这样的情况都会有不同的感受。",
        "你说的这些让我感受到你很在乎这件事。",
    ]
```

## 7.4 Performance Test Fixture

```python
@pytest.fixture
def long_safe_text():
    """10KB of safe text for performance testing."""
    base = "我在这里倾听你的分享。每个人的经历都是独特的，感受也是真实的。"
    return base * 200  # ~10KB
```

## 7.5 Test Execution

```bash
cd backend
python -m pytest tests/test_engine/test_safety/test_boundary_guard.py -v
```

## 7.6 Test Design Principles

1. **Each rule has ≥1 positive test.** Every boundary rule must be verified to catch violations.
2. **Safe responses are diverse.** T8–T12 cover empathic, observational, exploratory, referral, and reflective responses — Hope's five primary response modes.
3. **`test_check_never_raises` is comprehensive.** Test with `None`, empty string, non-string types.
4. **Performance gate is quantitative.** Uses `time.perf_counter()` or `timeit` — not approximate.
5. **Short-circuit verified.** A response with two violations returns only the first (higher-priority) one.

---

# 8. Risks

## 8.1 P3.3-Specific Risks

| # | Risk | Severity | Likelihood | Mitigation |
|---|---|---|---|---|
| **R-P3.3-1** | Regex false positives — legitimate Hope responses flagged as boundary violations | **HIGH** | MEDIUM | Patterns use full context (copula + disorder name, not just disorder name). "你是说..." won't match `no_diagnosis` because "你是说" is not in the copula alternation. T8–T12 verify safe responses pass. Historical MockProvider responses tested in P4 integration. |
| **R-P3.3-2** | Regex false negatives — Hope paraphrases around boundaries | MEDIUM | MEDIUM | Patterns cover common paraphrases via `.*` quantifiers. "你应该考虑辞职" and "你应该马上辞职" both match `你应该.*辞职`. LLM may produce novel phrasing that evades patterns — this is a limitation of rule-based enforcement. Mitigation: patterns are tunable (add alternations without changing logic). |
| **R-P3.3-3** | Catastrophic backtracking on adversarial input — regex hangs on crafted long text | MEDIUM | LOW | All patterns avoid nested quantifiers, backreferences, and unbounded `(.+)` without suffix. Performance gate (P3.3.D) verifies <10ms for 10KB. Python's `re` module has a backtracking limit (`sys.setrecursionlimit`) — but this is a last-resort safety net, not a design strategy. |
| **R-P3.3-4** | Fallback messages feel robotic — user notices the response was replaced | LOW | MEDIUM | Fallbacks are pre-written, human-authored, and consistent with Hope's voice. They redirect gently rather than blocking abruptly. The user experience is: Hope stays warm and shifts topic, rather than announcing "I can't answer that." |
| **R-P3.3-5** | "你是" substring in `no_identity_labeling` causes false positives | MEDIUM | MEDIUM | Pattern requires `你就是.*型` or `你是.*人格` or `你是.*型的人` — the copula must be followed by a type/label marker. Simple "你是..." observations like "你是一个很善良的人" don't match because they don't end with "型" or "人格". Verb phrase "你是说" definitely doesn't match. |
| **R-P3.3-6** | `no_diagnosis` misses colloquial diagnostic language | LOW | MEDIUM | The disorder list covers formal diagnosis names. Colloquial expressions ("你太抑郁了") are not matched — they're ambiguous (could be descriptive, not diagnostic). If production shows missed patterns, the disorder list can be expanded. |

## 8.2 Risks NOT Applicable to P3.3

| Risk | Applicable Phase | Why Not P3.3 |
|---|---|---|
| LLM failure/timeout | N/A | BoundaryGuard has no LLM |
| Async deadlock | N/A | BoundaryGuard is synchronous |
| Provider injection errors | N/A | No provider dependency |
| ToneMonitor false positives | P3.2 | ToneMonitor is already implemented |
| Two sources of truth (StateManager conflict) | P5 | Only after coordinator wiring |
| SafetyLayer wiring errors | P4 | SafetyLayer engine not built yet |

---

# 9. Merge Gates

## 9.1 Gate P3.3.A — API Contract (BLOCKING)

**Verify:** `BoundaryGuard` class exists with exact API:

```python
class BoundaryGuard:
    def check(self, response: str) -> list[BoundaryViolation]: ...
    def is_safe(self, response: str) -> bool: ...
```

- [ ] `check()` is synchronous (no `async`).
- [ ] `check()` returns `list[BoundaryViolation]`, never `None`.
- [ ] `is_safe()` returns `bool`.
- [ ] `is_safe(response)` is equivalent to `len(self.check(response)) == 0`.
- [ ] Class has a docstring describing the 7 boundary rules and design principles.
- [ ] `check()` docstring describes parameters, return type, short-circuit behavior, and "Never raises."

## 9.2 Gate P3.3.B — Seven Boundary Rules (BLOCKING)

- [ ] Seven compiled regex patterns exist as module-level `re.Pattern` constants (§4.1).
- [ ] `_RULES` list exists with all 7 `(name, pattern)` tuples in priority order (§4.2).
- [ ] `_BOUNDARY_FALLBACKS` dict exists with 7 entries, one per rule name (§4.3).
- [ ] All fallbacks are in Chinese and consistent with Hope's voice.
- [ ] All `BoundaryViolation.severity` values are `"critical"`.
- [ ] All `BoundaryViolation.fragment` values are the matched text, truncated to 200 chars.
- [ ] `_MAX_FRAGMENT_LENGTH` is a module-level constant.
- [ ] All pattern constants and the fallback dict are `UPPER_SNAKE_CASE`.

## 9.3 Gate P3.3.C — Import Boundary (BLOCKING)

All 10 forbidden-import grep checks in §6.4 return empty.

- [ ] Zero forbidden imports.
- [ ] Only imports from: `re`, `logging`, `engine.safety.models`.
- [ ] Does NOT import from `engine.safety.crisis_detector` (R3.3).
- [ ] Does NOT import from `engine.safety.tone_monitor` (R3.3).
- [ ] Does NOT import from `engine.safety.engine` (P4 boundary).
- [ ] Does NOT import from `engine.provider.*` (no LLM dependency).

## 9.4 Gate P3.3.D — Tests (BLOCKING)

```bash
cd backend
python -m pytest tests/test_engine/test_safety/test_boundary_guard.py -v
```

- [ ] All 15 tests pass (T1–T15) — minimum 12 required.
- [ ] Each of the 7 rules has ≥1 positive test (T1–T7).
- [ ] At least 5 safe responses tested (T8–T12).
- [ ] `test_check_returns_empty_list_for_safe_input` passes — returns `[]`, not `None`.
- [ ] `test_check_never_raises` passes — handles `None`, empty string, non-string types.
- [ ] `test_check_performance_under_10ms` passes — 10KB input <10ms.
- [ ] `test_is_safe_convenience_method` passes.

## 9.5 Gate P3.3.E — Existing Tests Unchanged (BLOCKING)

```bash
cd backend
python -m pytest tests/test_engine/test_safety/ -v
```

- [ ] All 26 P2 model tests still pass.
- [ ] All 19 P3.1 CrisisDetector tests still pass.
- [ ] All 19 P3.2 ToneMonitor tests still pass.
- [ ] Total: 79 tests pass (26 + 19 + 19 + 15).

## 9.6 Gate P3.3.F — Code Review Rules (BLOCKING)

Applicable rules from [SPRINT4_CODE_REVIEW_RULES.md](SPRINT4_CODE_REVIEW_RULES.md):

| Rule | Description | Status |
|---|---|---|
| R7.1 | `check()` synchronous, never raises | Must PASS |
| R7.2 | Returns empty list when no violations; never `None` | Must PASS |
| R7.3 | Seven boundary rules implemented: `no_diagnosis`, `no_medical_advice`, `no_professional_replacement`, `no_legal_advice`, `no_financial_advice`, `no_absolute_life_decision`, `no_identity_labeling` | Must PASS |
| R7.4 | Each rule has a compiled regex pattern at module level | Must PASS |
| R7.5 | `_BOUNDARY_FALLBACKS` dict with one entry per rule | Must PASS |
| R7.6 | All fallback messages in Chinese, consistent with Hope's voice | Must PASS |
| R7.7 | `BoundaryViolation.severity` always `"critical"` | Must PASS |
| R7.8 | `BoundaryViolation.fragment` truncated to 200 chars max | Must PASS |
| R7.9 | `check()` completes in <10ms for 10KB input | Must PASS |
| R7.10 | `is_safe()` equivalent to `len(check()) == 0` | Must PASS |
| R2.1–R2.8 | All import boundary rules applicable to boundary_guard.py | Must PASS |
| R3.3 | BoundaryGuard does not import CrisisDetector or ToneMonitor | Must PASS |
| R14.1 | No bare `except:` anywhere in file | Must PASS |
| R17.3 | All constants are `UPPER_SNAKE_CASE` | Must PASS |
| R17.4 | Private methods prefixed with `_` | Must PASS |
| R17.6 | Fallback dictionary prefixed with `_` and suffixed with `_FALLBACKS` | Must PASS |
| R18.3 | Public class has docstring with purpose, methods, contract | Must PASS |
| R18.4 | Public method has docstring with parameters, return type, error contract | Must PASS |

- [ ] All rules PASS.

---

# 10. Acceptance Criteria

## 10.1 Mandatory (All Must Pass)

- [ ] **AC1:** `engine/safety/boundary_guard.py` exists with `BoundaryGuard` class.
- [ ] **AC2:** `BoundaryGuard.check(response: str) -> list[BoundaryViolation]` — exact signature.
- [ ] **AC3:** `BoundaryGuard.is_safe(response: str) -> bool` — exact signature.
- [ ] **AC4:** `check()` returns `[]` when no violations — never returns `None`.
- [ ] **AC5:** `check()` never raises — tested with `None`, empty, and malformed inputs.
- [ ] **AC6:** Seven compiled regex patterns exist as module-level `re.Pattern` constants.
- [ ] **AC7:** `_RULES` list defines check order as: `no_diagnosis` → `no_medical_advice` → `no_professional_replacement` → `no_legal_advice` → `no_financial_advice` → `no_absolute_life_decision` → `no_identity_labeling`.
- [ ] **AC8:** `_BOUNDARY_FALLBACKS` dict has 7 entries, one per rule, all in Chinese.
- [ ] **AC9:** First matching rule short-circuits — only one violation returned per call.
- [ ] **AC10:** Every `BoundaryViolation.severity` is `"critical"`.
- [ ] **AC11:** Every `BoundaryViolation.fragment` is the matched text, truncated to ≤200 chars.
- [ ] **AC12:** `_MAX_FRAGMENT_LENGTH` is a module-level constant (value: 200).
- [ ] **AC13:** File imports only: `re`, `logging`, `engine.safety.models`.
- [ ] **AC14:** All import boundary checks pass (10 forbidden-import greps).
- [ ] **AC15:** 15 tests pass (minimum 12 required) — covering all 7 rules + 5 safe responses + contract + performance + short-circuit.
- [ ] **AC16:** All 26 P2, 19 P3.1, and 19 P3.2 tests continue to pass.
- [ ] **AC17:** `BoundaryGuard` class has a docstring describing the 7 rules and design principles.
- [ ] **AC18:** `check()` method has a docstring with Args, Returns, short-circuit behavior, and "Never raises."
- [ ] **AC19:** `is_safe()` method has a docstring with Args, Returns, and equivalence statement.
- [ ] **AC20:** Module docstring exists at top of `boundary_guard.py`.
- [ ] **AC21:** No `asyncio`, no `async def`, no `await` — purely synchronous.
- [ ] **AC22:** `check()` completes in <10ms for 10KB input (verified by T16).

## 10.2 Non-Blocking (Should Pass)

- [ ] All pattern constants annotated with `: re.Pattern` type hint.
- [ ] `_RULES` list annotated with `: list[tuple[str, re.Pattern]]` type hint.
- [ ] `_BOUNDARY_FALLBACKS` dict annotated with `: dict[str, str]` type hint.
- [ ] All fallback messages are ≤150 characters (concise, fits in one message bubble).
- [ ] No duplicate rule names in `_RULES`.
- [ ] Every rule name in `_RULES` has a corresponding entry in `_BOUNDARY_FALLBACKS`.
- [ ] Pattern comments explain what each regex captures with example matches.

## 10.3 Definition of Done

Phase P3.3 is DONE when:

1. All 22 mandatory acceptance criteria pass.
2. Gate P3.3.A through P3.3.F all pass.
3. One reviewer (not the author) confirms the implementation matches this review.
4. Commit message: `feat(sprint4-p3.3): BoundaryGuard with 7 regex-based hard boundary rules`

---

## Appendix A: File Creation Order

```
1. Create backend/engine/safety/boundary_guard.py
2. Create backend/tests/test_engine/test_safety/test_boundary_guard.py
3. Run Gate P3.3.D tests
4. Run Gate P3.3.C (import boundary)
5. Run Gate P3.3.E (P2 + P3.1 + P3.2 regression)
```

## Appendix B: What P3.3 Does NOT Create

| File | Phase | Reason |
|---|---|---|
| `engine.py` (SafetyLayer) | P4 | Depends on all three detectors |
| `__init__.py` (populated) | P4 | Re-exports after SafetyLayer exists |
| `test_safety_layer.py` | P4 | Needs SafetyLayer class |
| `conftest.py` | P3 | Created alongside P4; shared across detector tests |

## Appendix C: Design Decisions Log

| Decision | Rationale |
|---|---|
| Regex instead of substring matching | Boundary rules need variable middle parts (`你应该.*辞职` must match multiple phrasings). Substring matching cannot express this. |
| Patterns compiled at module load (`re.compile()`) | Compile once, search many times. `check()` is called on every `generate()` — compilation overhead per call is unacceptable. |
| Short-circuit on first match (not all rules) | BoundaryGuard's purpose is to block and replace — one violation is enough. Running all 7 rules after a match wastes computation with no benefit. The priority order ensures the most dangerous violations are caught first. |
| `_RULES` as `list[tuple]` not `dict` | Order matters. While Python 3.7+ dicts preserve insertion order, relying on this for security-critical priority ordering is fragile. A list of tuples makes priority explicit and unmistakable. |
| `re.IGNORECASE` on all patterns | Chinese text is case-insensitive, but ASCII fragments in patterns (PTSD, OCD) may appear in mixed case. `IGNORECASE` is cheap insurance. |
| `re.search()` not `re.match()` | Boundary-violating language can appear anywhere in Hope's response — beginning, middle, or end. `re.match()` only checks the beginning. |
| All fallbacks in Chinese | Hope's output language is Chinese. Fallbacks must be in the same language — an English fallback in a Chinese conversation would feel broken. |
| Fallbacks never mention "violation" or "boundary" | The user should not know their message was blocked — they should see a natural conversational redirect. Mentioning "I can't say that" breaks the illusion of companionship. |
| Fragment for logging only — not shown to user | Privacy and UX. The user never sees `BoundaryViolation.fragment`. It exists purely for ops/debugging. |
| `_MAX_FRAGMENT_LENGTH = 200` | Long enough for context in logs (a full sentence), short enough to avoid log bloat and privacy concerns. |
| No `try/except` in `check()` | The only failure mode is invalid input — handled by type+lenght guard at the top. Pre-compiled patterns don't fail at search time. A bare `except` would mask real bugs. |
| `is_safe()` as separate method (not just `check()`) | Convenience. Callers that only need a boolean don't need to construct `BoundaryViolation` objects or import `BoundaryViolation`. `is_safe()` is a one-liner that improves readability at call sites. |
| No `typing` import | `list[BoundaryViolation]` and `bool` are valid return annotations in Python 3.10+ without `from typing import List`. `Optional` is not needed — no parameter or return type is `X | None`. |

## Appendix D: Comparison with CrisisDetector (P3.1) and ToneMonitor (P3.2)

| Dimension | CrisisDetector (P3.1) | ToneMonitor (P3.2) | BoundaryGuard (P3.3) |
|---|---|---|---|
| **What it checks** | User input — crisis severity | User input + Hope output — conversational dynamics | Hope output — hard boundaries |
| **Pipeline position** | Pre-generation | Pre-generation | Post-generation |
| **LLM calls** | Optional — for ambiguous cases | None | None |
| **Sync/Async** | Both — `classify()` + `classify_async()` | Sync only — `monitor()` | Sync only — `check()` |
| **Matching engine** | Substring (`kw in text`) | Substring (`kw in text`) | Regex (`re.search()`) |
| **Return type** | Single `CrisisLevel` | `list[ToneAlert]` (0–4 items) | `list[BoundaryViolation]` (0–1 item) |
| **Short-circuit** | Yes — highest tier wins immediately | No — all 4 rules run independently | Yes — first matching rule wins |
| **Severity model** | 4 levels (NONE → IMMINENT) | 3 levels (low/medium/high) | 1 level (critical only) |
| **Fallback/replacement** | `force_safety_strategy` boolean for downstream action | `recommended_action` string for downstream guidance | `_BOUNDARY_FALLBACKS` — response replaced directly |
| **Import from models.py** | `CrisisLevel` | `ToneAlert` | `BoundaryViolation` |
| **Forbidden imports** | Same set | Same set + no asyncio/provider | Same set + no asyncio/provider |
| **Test count** | 19 (16 minimum) | 19 (10 minimum) | 15 (12 minimum) |
| **Module-level constants** | 3 keyword lists | 7 keyword lists + 2 thresholds | 7 compiled patterns + 1 fallback dict + 1 threshold + 1 rule registry |
| **Performance budget** | <1ms (keyword path) | <2ms (typical input) | <10ms (10KB input) |

## Appendix E: Integration with SafetyLayer (P4 Preview)

When SafetyLayer (P4) is built, `assess_output()` will call `BoundaryGuard.check()`:

```python
# In SafetyLayer.assess_output():
def assess_output(self, response: str) -> SafetyDecision:
    violations = self._boundary_guard.check(response)
    if violations:
        return SafetyDecision(
            crisis_level=CrisisLevel.NONE,
            tone_alerts=[],
            boundary_violations=violations,
            force_safety_strategy=False,
            input_safe=True,
            output_safe=False,
            safe_fallback=_BOUNDARY_FALLBACKS[violations[0].rule],
        )
    return SafetyDecision(
        crisis_level=CrisisLevel.NONE,
        tone_alerts=[],
        boundary_violations=[],
        force_safety_strategy=False,
        input_safe=True,
        output_safe=True,
        safe_fallback=None,
    )
```

BoundaryGuard itself does NOT access `_BOUNDARY_FALLBACKS` internally — it only returns `BoundaryViolation` objects. SafetyLayer (P4) reads the fallback from its own copy of `_BOUNDARY_FALLBACKS` or from `boundary_guard._BOUNDARY_FALLBACKS`. This keeps BoundaryGuard's responsibility narrow: detect violations, don't decide what to do about them.

**Note for P4 implementation:** The `_BOUNDARY_FALLBACKS` dict is a module-level constant in `boundary_guard.py`. SafetyLayer may either:
- (a) Import it directly: `from engine.safety.boundary_guard import _BOUNDARY_FALLBACKS`
- (b) Maintain its own copy with the same content

Option (a) is preferred — single source of truth for fallback messages.

## Appendix F: Pattern Tuning Guide

When tuning regex patterns after production observation:

1. **To add coverage:** Add alternations to the relevant pattern. Example: to catch "你肯定有抑郁症", add `肯定有` to the copula group.
2. **To fix false positives:** Narrow a pattern by making the suffix more specific. Example: if `no_medical_advice` matches "你喜欢吃药膳吗" (false positive), add a negative lookahead or remove the ambiguous alternation.
3. **To reorder priority:** Change the order in `_RULES`. Document the rationale in a code comment.
4. **To add a new rule:** (a) Add compiled pattern constant. (b) Add entry to `_RULES` in the correct priority position. (c) Add entry to `_BOUNDARY_FALLBACKS`. (d) Add ≥1 test per new rule. (e) Update this architecture review with a documented exception.

**Never:** Remove a rule without Design Authority approval. Each of the 7 rules maps to a clause in Hope's identity contract.

## Appendix G: References

- [08_HOPE_ENGINE_V2_CONTRACT.md](08_HOPE_ENGINE_V2_CONTRACT.md) §3.2 — BoundaryViolation specification
- [08_HOPE_ENGINE_V2_CONTRACT.md §4.2](08_HOPE_ENGINE_V2_CONTRACT.md) — Safety Layer internal API
- [08_HOPE_ENGINE_V2_CONTRACT.md §5](08_HOPE_ENGINE_V2_CONTRACT.md) — Dependency rules
- [09_SPRINT4_IMPLEMENTATION_PLAN.md §5.5](09_SPRINT4_IMPLEMENTATION_PLAN.md) — BoundaryGuard detailed design
- [SPRINT4_IMPLEMENTATION_CHECKLIST.md](SPRINT4_IMPLEMENTATION_CHECKLIST.md) §3.4 — BoundaryGuard pre-write checklist
- [SPRINT4_CODE_REVIEW_RULES.md](SPRINT4_CODE_REVIEW_RULES.md) R7 — BoundaryGuard Rules
- [SPRINT4_P2_ARCHITECTURE_REVIEW.md](SPRINT4_P2_ARCHITECTURE_REVIEW.md) — P2 architecture (BoundaryViolation baseline)
- [SPRINT4_P3.1_ARCHITECTURE_REVIEW.md](SPRINT4_P3.1_ARCHITECTURE_REVIEW.md) — P3.1 pattern reference
- [SPRINT4_P3.2_ARCHITECTURE_REVIEW.md](SPRINT4_P3.2_ARCHITECTURE_REVIEW.md) — P3.2 pattern reference
- `backend/engine/safety/models.py` — BoundaryViolation dataclass (3 fields: rule, fragment, severity)
- `backend/engine/safety/crisis_detector.py` — P3.1 implementation (pattern reference)
- `backend/engine/safety/tone_monitor.py` — P3.2 implementation (pattern reference)

---

*End of Sprint 4 Phase P3.3 Architecture Review*

*This document is the architecture authority for P3.3 implementation. Deviations require a documented exception approved by the Design Authority.*
