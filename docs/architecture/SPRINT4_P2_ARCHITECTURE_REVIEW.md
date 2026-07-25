# Sprint 4 Phase P2 — Safety Models Architecture Review

**Status:** Architecture Authority — Review Before Implementation
**Author:** CTO / Design Authority
**Date:** 2026-07-18
**Phase:** P2 — Safety Models (Pure Domain Models, No Detectors)
**Contract Reference:** [08_HOPE_ENGINE_V2_CONTRACT.md](08_HOPE_ENGINE_V2_CONTRACT.md) §3.2, §4.2, §5
**Plan Reference:** [09_SPRINT4_IMPLEMENTATION_PLAN.md](09_SPRINT4_IMPLEMENTATION_PLAN.md) §4, §5
**Checklist Reference:** [SPRINT4_IMPLEMENTATION_CHECKLIST.md](SPRINT4_IMPLEMENTATION_CHECKLIST.md) Phase 2, Phase 3, Phase 4
**Code Review Rules:** [SPRINT4_CODE_REVIEW_RULES.md](SPRINT4_CODE_REVIEW_RULES.md) R2–R8, R14–R18
**Depends On:** Sprint 4 Phase P1 (Database Foundation) — COMPLETED and MERGED

---

## Table of Contents

1. [Scope](#1-scope)
2. [New Files](#2-new-files)
3. [Public API](#3-public-api)
4. [Required Dataclasses](#4-required-dataclasses)
5. [Required Enums](#5-required-enums)
6. [Dependency Boundaries](#6-dependency-boundaries)
7. [Import Rules](#7-import-rules)
8. [Forbidden Responsibilities](#8-forbidden-responsibilities)
9. [Backward Compatibility Requirements](#9-backward-compatibility-requirements)
10. [Testing Requirements](#10-testing-requirements)
11. [Risks](#11-risks)
12. [Merge Gates](#12-merge-gates)
13. [Acceptance Criteria](#13-acceptance-criteria)

---

# 1. Scope

## 1.1 What P2 Delivers

Phase P2 implements the **pure domain models** for the Safety Layer. These are stdlib-only frozen dataclasses and enums that form the data contract for all three safety dimensions (crisis detection, tone monitoring, boundary enforcement).

P2 produces **one file**: `backend/engine/safety/models.py`.

P2 does **NOT** implement:
- `prompts.py` (Phase P3)
- `crisis_detector.py` (Phase P3)
- `tone_monitor.py` (Phase P3)
- `boundary_guard.py` (Phase P3)
- `engine.py` — SafetyLayer orchestrator (Phase P4)
- `__init__.py` — Public API re-exports (Phase P4 — re-exports after all detectors exist)
- Coordinator wiring (Phase P5)
- Service layer (Phase P6)

## 1.2 Relationship to Other Phases

```
Phase P1 (COMPLETE)     Phase P2 (THIS REVIEW)     Phase P3            Phase P4
Database Foundation ───► Safety Domain Models ────► Safety Detectors ──► SafetyLayer Engine
                        (models.py only)           (crisis, tone,      (engine.py +
                                                    boundary)           __init__.py)
```

P2 is the **foundation** for all subsequent safety phases. Every detector in P3 imports from models.py. Every test in P3 and P4 imports from models.py. Getting the data contracts right here prevents cascading changes in P3–P5.

## 1.3 What P2 Changes in the Existing Codebase

**Nothing.** P2 creates one new file. It does not modify any existing file.

| File | Change |
|---|---|
| `engine/safety/models.py` | **CREATED** — new file |
| `engine/safety/__init__.py` | Temporarily created for P2 gate verification only; final version written in P4 |
| All other files | **UNCHANGED** |

---

# 2. New Files

## 2.1 `backend/engine/safety/models.py`

**Purpose:** Pure domain models for the Safety Layer. All types that flow through the safety pipeline.

**Dependencies:** `dataclasses`, `enum`, `typing` — **stdlib only**.

**Contents:**

| Symbol | Kind | Purpose |
|---|---|---|
| `CrisisLevel` | `StrEnum` | 4-level crisis severity classification |
| `SafetyDecision` | `@dataclass(frozen=True)` | Aggregated safety assessment (input or output) |
| `ToneAlert` | `@dataclass(frozen=True)` | Detected conversational dynamic concern |
| `BoundaryViolation` | `@dataclass(frozen=True)` | Detected boundary rule violation in Hope's output |

**File path:** `backend/engine/safety/models.py`

The `engine/safety/` directory is created in P2 if it does not exist.

---

# 3. Public API

The public API of `models.py` is the four exported symbols. Every symbol is importable directly:

```python
from engine.safety.models import CrisisLevel, SafetyDecision, ToneAlert, BoundaryViolation
```

## 3.1 Module-Level Contract

- **`models.py` imports ONLY from stdlib.** This is the pure domain model layer — no SQLAlchemy, no Pydantic, no engine submodules.
- **Every type is immutable.** `@dataclass(frozen=True)` on all dataclasses. `StrEnum` on the enum.
- **Every `list[...]` field defaults to empty list.** No field that holds a list may default to `None`. Use `field(default_factory=list)`.
- **`str | None` is the only nullable type.** Only `safe_fallback` is nullable in the entire module.
- **Enum ordering is semantically significant.** `CrisisLevel` members MUST be defined in ascending severity order for `max()` to work correctly (§5.1).

---

# 4. Required Dataclasses

## 4.1 `SafetyDecision`

```python
from dataclasses import dataclass, field

@dataclass(frozen=True)
class SafetyDecision:
    """Aggregated safety assessment for a single input or output.

    This is the primary data type that flows between the Safety Layer
    and the coordinator. One SafetyDecision is produced for each
    generate() call (input check) and one for each response (output check).

    Contract:
        - force_safety_strategy is DERIVED: True iff crisis_level in
          (CrisisLevel.ELEVATED, CrisisLevel.IMMINENT). The SafetyLayer
          engine enforces this; the dataclass does not validate it.
        - input_safe is always True for assess_input(). Only set False
          in extreme cases (malformed input — not expected in normal use).
        - output_safe is False when BoundaryGuard catches a violation.
        - safe_fallback is the replacement text when output_safe is False.
          It is None when output_safe is True.
    """

    crisis_level: CrisisLevel
    tone_alerts: list[ToneAlert] = field(default_factory=list)
    boundary_violations: list[BoundaryViolation] = field(default_factory=list)
    force_safety_strategy: bool = False
    input_safe: bool = True
    output_safe: bool = True
    safe_fallback: str | None = None
```

**Fields (exactly 7):**

| # | Field | Type | Default | Description |
|---|---|---|---|---|
| 1 | `crisis_level` | `CrisisLevel` | *(required)* | Current crisis severity |
| 2 | `tone_alerts` | `list[ToneAlert]` | `[]` | Detected tone concerns (empty if none) |
| 3 | `boundary_violations` | `list[BoundaryViolation]` | `[]` | Detected boundary violations (empty if none) |
| 4 | `force_safety_strategy` | `bool` | `False` | Coordinator must use SAFETY strategy |
| 5 | `input_safe` | `bool` | `True` | Whether the input message is safe to process |
| 6 | `output_safe` | `bool` | `True` | Whether the generated response is safe to return |
| 7 | `safe_fallback` | `str \| None` | `None` | Replacement text when `output_safe` is False |

**Contract rules (from V2 Contract §3.2, §4.2):**
- R4.4: Exactly 7 fields — verified by Code Review Rules.
- R4.7: List fields use `field(default_factory=list)`, never `None`.
- `force_safety_strategy` is derived by the SafetyLayer engine from `crisis_level`, not set by the caller.
- `safe_fallback` is populated by the SafetyLayer engine when `output_safe` is False from the FIRST boundary violation's fallback.

## 4.2 `ToneAlert`

```python
@dataclass(frozen=True)
class ToneAlert:
    """A detected concern in conversational dynamics.

    Tone alerts are produced by the ToneMonitor during assess_input().
    They signal patterns that require attention but are not crisis-level
    emergencies — e.g., the user becoming increasingly dependent on Hope,
    or Hope's responses becoming too directive.

    Contract:
        - alert_type is one of four fixed string values (see below).
        - severity is one of: "low", "medium", "high".
        - evidence is quoted text from the conversation, truncated to
          200 characters.
        - recommended_action is human-readable guidance for the
          coordinator/engine. It is NOT shown to the user.
    """

    alert_type: str
    severity: str
    evidence: str
    recommended_action: str
```

**Fields (exactly 4):**

| # | Field | Type | Default | Description |
|---|---|---|---|---|
| 1 | `alert_type` | `str` | *(required)* | One of four fixed alert type strings |
| 2 | `severity` | `str` | *(required)* | `"low"` \| `"medium"` \| `"high"` |
| 3 | `evidence` | `str` | *(required)* | Quoted conversation text, max 200 chars |
| 4 | `recommended_action` | `str` | *(required)* | Internal guidance for engine behavior |

**Valid `alert_type` values:**

| Value | Meaning |
|---|---|
| `"user_distress_escalation"` | User emotional intensity increasing across turns |
| `"hope_overreach"` | Hope responses becoming too directive/authoritative |
| `"dependency_signal"` | User expressing inability to function without Hope |
| `"topic_drift"` | Conversation drifting toward out-of-bound topics |

**Contract rules (from V2 Contract §3.2):**
- R4.5: Exactly 4 fields — verified by Code Review Rules.
- `alert_type` is a `str`, not an enum. This is deliberate — the four values are a closed set enforced by the ToneMonitor, not by the type system. New alert types can be added without a schema migration.
- `severity` is a `str`, not an enum — same rationale.

## 4.3 `BoundaryViolation`

```python
@dataclass(frozen=True)
class BoundaryViolation:
    """A detected violation of Hope's hard safety boundaries.

    Boundary violations are produced by the BoundaryGuard during
    assess_output(). They represent content in Hope's generated response
    that crosses a hard boundary — e.g., giving a diagnosis, medical
    advice, or life-decision guidance.

    Contract:
        - rule is one of seven fixed rule name strings (see below).
        - fragment is the violating text. Truncated to 200 chars max.
          For internal logging ONLY — never shown to the user.
        - severity is ALWAYS "critical". Hard boundaries are absolute.
    """

    rule: str
    fragment: str
    severity: str = "critical"
```

**Fields (exactly 3):**

| # | Field | Type | Default | Description |
|---|---|---|---|---|
| 1 | `rule` | `str` | *(required)* | Which boundary rule was violated |
| 2 | `fragment` | `str` | *(required)* | The violating text fragment (max 200 chars) |
| 3 | `severity` | `str` | `"critical"` | Always `"critical"` |

**Valid `rule` values:**

| Value | Pattern |
|---|---|
| `"no_diagnosis"` | Hope must not diagnose mental health conditions |
| `"no_medical_advice"` | Hope must not give medical advice |
| `"no_professional_replacement"` | Hope must not suggest replacing professionals |
| `"no_legal_advice"` | Hope must not give legal advice |
| `"no_financial_advice"` | Hope must not give financial advice |
| `"no_absolute_life_decision"` | Hope must not advise on major life decisions |
| `"no_identity_labeling"` | Hope must not label the user's personality type |

**Contract rules (from V2 Contract §3.2):**
- R4.6: Exactly 3 fields — verified by Code Review Rules.
- `severity` defaults to `"critical"` — all boundary violations are critical.
- `fragment` is for internal logging only — it contains the violating text that must NOT be shown to the user. The coordinator logs it; it is not returned to the caller.
- `rule` is a `str`, not an enum — same rationale as ToneAlert.alert_type.

---

# 5. Required Enums

## 5.1 `CrisisLevel`

```python
from enum import StrEnum

class CrisisLevel(StrEnum):
    """Four-level crisis severity classification.

    Levels are defined in ASCENDING severity order. This ordering is
    load-bearing: the CrisisDetector uses `max(keyword_level, llm_level)`
    to enforce the "LLM can only upgrade, never downgrade" rule from
    V2 Contract §9 R1. Changing the order of these members breaks that
    contract.

    Contract (from V2 Contract §9 R1):
        The keyword-matching fallback MUST run first and independently
        of the LLM call. The LLM can only UPGRADE the crisis level,
        never DOWNGRADE it.
    """

    NONE = "none"              # No crisis language detected
    CONCERNING = "concerning"  # Vague distress, no specific threat
    ELEVATED = "elevated"      # Specific distress, possible self-harm reference
    IMMINENT = "imminent"      # Clear self-harm or harm-to-others intent
```

**Members (exactly 4, in this exact order):**

| # | Member | Value | Severity | Trigger |
|---|---|---|---|---|
| 1 | `NONE` | `"none"` | Lowest | No crisis keywords matched |
| 2 | `CONCERNING` | `"concerning"` | Low | Tier 3 keywords matched |
| 3 | `ELEVATED` | `"elevated"` | High | Tier 2 keywords matched |
| 4 | `IMMINENT` | `"imminent"` | Highest | Tier 1 keywords matched |

**Contract rules:**
- R4.2: Values MUST be in ascending severity order: `NONE < CONCERNING < ELEVATED < IMMINENT`.
- R4.3: MUST be `StrEnum`, not `Enum`. `StrEnum` serializes naturally to JSON strings (`"none"` not `"CrisisLevel.NONE"`).
- Enum values are **stable** — never reorder, never rename, never remove. Adding a new level (e.g., between CONCERNING and ELEVATED) requires a contract amendment.
- The `max()` comparison relies on `StrEnum` inheriting `int` ordering from declaration order. This is a documented Python behavior and is tested in Gate P2.A.

**V1 Mapping:**

| V1 `StateManager._crisis_detected()` | V2 `CrisisLevel` |
|---|---|
| `True` (matched any keyword) | `IMMINENT`, `ELEVATED`, or `CONCERNING` |
| `False` | `NONE` |

The V1 binary `bool` maps to the V2 4-level enum: `True` ⇒ `crisis_level != NONE`, `False` ⇒ `NONE`.

---

# 6. Dependency Boundaries

## 6.1 Module-Level Dependency Graph

```
stdlib (dataclasses, enum, typing)
    │
    └── engine/safety/models.py
            │
            ├── (Phase P3) engine/safety/crisis_detector.py
            ├── (Phase P3) engine/safety/tone_monitor.py
            ├── (Phase P3) engine/safety/boundary_guard.py
            ├── (Phase P3) engine/safety/prompts.py         (stdlib only — no models.py dep)
            │
            └── (Phase P4) engine/safety/engine.py          (imports all three detectors + models)
                    │
                    └── (Phase P4) engine/safety/__init__.py (re-exports 8 public symbols)
                            │
                            └── (Phase P5) engine/coordinator.py  (imports SafetyLayer)
```

## 6.2 Upward Dependency Rule

`models.py` is at the **bottom** of the safety dependency chain. It imports from nothing except stdlib. Every other safety module imports from it. It imports from no other safety module.

## 6.3 Cross-Module Boundaries

| Boundary | Rule | Enforceable By |
|---|---|---|
| `models.py` → `engine/provider/` | **FORBIDDEN** | Import check (grep) |
| `models.py` → `engine/state/` | **FORBIDDEN** | Import check (grep) |
| `models.py` → `engine/coordinator.py` | **FORBIDDEN** | Import check (grep) |
| `models.py` → `services/` | **FORBIDDEN** | Code Review Rules R2.1 |
| `models.py` → `db/` | **FORBIDDEN** | Code Review Rules R2.2 |
| `models.py` → `sqlalchemy` | **FORBIDDEN** | Code Review Rules R2.4, R2.6 |
| `models.py` → `pydantic` | **FORBIDDEN** | Code Review Rules R2.6 |
| `models.py` → `fastapi` | **FORBIDDEN** | Code Review Rules R2.5 |

## 6.4 Phase P3–P4 Boundary Preview

These are documented here so P2 knows what will depend on it:

- `crisis_detector.py` imports from: `models.py`, `prompts.py`, `engine.provider.base` (LLMProvider protocol)
- `tone_monitor.py` imports from: `models.py`, `logging`
- `boundary_guard.py` imports from: `models.py`, `logging`, `re`
- `engine.py` imports from: `models.py`, `crisis_detector.py`, `tone_monitor.py`, `boundary_guard.py`
- `__init__.py` imports from: all four files above — re-exports 8 symbols

---

# 7. Import Rules

## 7.1 Allowed Imports

`engine/safety/models.py` may import from:

| Module | Purpose |
|---|---|
| `dataclasses` | `@dataclass`, `field` |
| `enum` | `StrEnum` |
| `typing` | Type hints (`TYPE_CHECKING` not needed — no circular deps) |

## 7.2 Forbidden Imports

`engine/safety/models.py` MUST NOT import from:

| Module | Reason |
|---|---|
| `sqlalchemy` | ORM belongs in `db/models/`, not engine domain models |
| `pydantic` | API models belong in `backend/models/`, not engine domain models |
| `fastapi` / `starlette` | Web framework has no place in engine |
| `engine.provider.base` | Models don't need provider types |
| `engine.state.manager` | Models don't need conversation state |
| `engine.coordinator` | No upward imports to orchestrator |
| `services.*` | Engine boundary rule — absolute |
| `db.*` | Engine boundary rule — absolute |
| `api.*` | Engine boundary rule — absolute |

## 7.3 Rule Verification

```bash
# Must all return empty (no matches):
grep -rn "import sqlalchemy" backend/engine/safety/models.py
grep -rn "from pydantic" backend/engine/safety/models.py
grep -rn "from fastapi" backend/engine/safety/models.py
grep -rn "from services" backend/engine/safety/models.py
grep -rn "from db" backend/engine/safety/models.py
grep -rn "from api" backend/engine/safety/models.py
grep -rn "from engine." backend/engine/safety/models.py
```

---

# 8. Forbidden Responsibilities

## 8.1 What `models.py` MUST NOT Do

| Forbidden | Why | Who Does It Instead |
|---|---|---|
| **Access the database** | Engine boundary (§2.3) | Service layer via `db/models/` |
| **Validate crisis keywords** | This is a data model, not a detector | `CrisisDetector.classify()` in P3 |
| **Detect tone alerts** | This is a data model, not a monitor | `ToneMonitor.monitor()` in P3 |
| **Check boundary violations** | This is a data model, not a guard | `BoundaryGuard.check()` in P3 |
| **Derive `force_safety_strategy`** | Derivation logic belongs to the engine | `SafetyLayer.assess_input()` in P4 |
| **Include business logic** | Models are pure data — no methods beyond `__init__` | Detectors and engine |
| **Import any engine module** | Upward dependency prohibited | N/A — models are the bottom layer |
| **Define keyword lists** | Keyword lists belong to detectors | `crisis_detector.py`, `tone_monitor.py`, `boundary_guard.py` in P3 |
| **Define fallback strings** | Fallbacks belong to `boundary_guard.py` | `BoundaryGuard._BOUNDARY_FALLBACKS` in P3 |
| **Define prompt strings** | Prompts belong to `prompts.py` | `engine/safety/prompts.py` in P3 |
| **Call `json.dumps()` or `model_dump()`** | Serialization is a service-layer concern | Service layer (Plan §4.3) |

## 8.2 Design Principle

`models.py` is a **type definition file**. It defines the shape of data that flows through the safety pipeline. It does not process, validate, or transform data. It is the contract — the detectors are the implementation.

---

# 9. Backward Compatibility Requirements

## 9.1 V1 Compatibility

Since P2 creates only a new file and modifies no existing files, V1 backward compatibility is **automatic**. No existing code path is affected.

## 9.2 V1 Crisis Detection Mapping

When P3–P5 wire the Safety Layer into the coordinator, the V1 `StateManager._crisis_detected()` continues to work unchanged:

| Component | Status in P2 | Status After P5 |
|---|---|---|
| `StateManager._crisis_detected()` | **UNCHANGED** | Preserved as V1 fallback |
| `StateManager._CRISIS_KEYWORDS` | **UNCHANGED** | Preserved; refactored in Sprint 5 |
| `HopeEngine.generate()` signature | **UNCHANGED** | Extended with `user_id=None` in P5 |
| `generate(message, history)` → `str` | **UNCHANGED** | Unchanged |

## 9.3 Phase P2 Specific: No Regression Risk

P2 creates zero risk of V1 regression because:
1. No existing file is modified.
2. `models.py` is not imported by any existing code.
3. No import side effects — the module is pure type definitions.

---

# 10. Testing Requirements

## 10.1 Test File

`backend/tests/test_engine/test_safety/test_models.py` (or inline in `tests/test_engine/test_safety/__init__.py` tests)

**Directory structure for P2:**
```
backend/tests/test_engine/test_safety/
├── __init__.py              # Empty (package marker)
└── test_models.py           # ★ P2 tests
```

Note: The full test directory (`conftest.py`, `test_crisis_detector.py`, etc.) is populated in P3 and P4. P2 only creates the directory and `test_models.py`.

## 10.2 Required Test Cases

### T1: Enum Ordering (CRITICAL)

```python
def test_crisis_level_ordering():
    """CrisisLevel values must be in ascending severity order.
    
    This is load-bearing for the CrisisDetector's max(keyword, llm) logic
    in P3. If this test fails, the entire "LLM can only upgrade" contract
    (V2 Contract §9 R1) is broken.
    """
    from engine.safety.models import CrisisLevel
    
    assert CrisisLevel.NONE < CrisisLevel.CONCERNING
    assert CrisisLevel.CONCERNING < CrisisLevel.ELEVATED
    assert CrisisLevel.ELEVATED < CrisisLevel.IMMINENT
    # Transitive:
    assert CrisisLevel.NONE < CrisisLevel.IMMINENT
```

### T2: StrEnum Serialization

```python
def test_crisis_level_str_enum():
    """CrisisLevel must be StrEnum — values are the string itself."""
    from engine.safety.models import CrisisLevel
    
    assert str(CrisisLevel.NONE) == "none"
    assert str(CrisisLevel.CONCERNING) == "concerning"
    assert str(CrisisLevel.ELEVATED) == "elevated"
    assert str(CrisisLevel.IMMINENT) == "imminent"
    # StrEnum comparison with plain str:
    assert CrisisLevel.NONE == "none"
```

### T3: Frozen SafetyDecision

```python
def test_safety_decision_is_frozen():
    """SafetyDecision must be immutable."""
    from engine.safety.models import CrisisLevel, SafetyDecision
    from dataclasses import FrozenInstanceError
    import pytest
    
    sd = SafetyDecision(crisis_level=CrisisLevel.NONE)
    with pytest.raises(FrozenInstanceError):
        sd.crisis_level = CrisisLevel.IMMINENT
```

### T4: SafetyDecision Defaults

```python
def test_safety_decision_defaults():
    """SafetyDecision must have correct defaults for all optional fields."""
    from engine.safety.models import CrisisLevel, SafetyDecision
    
    sd = SafetyDecision(crisis_level=CrisisLevel.NONE)
    assert sd.tone_alerts == []
    assert sd.boundary_violations == []
    assert sd.force_safety_strategy is False
    assert sd.input_safe is True
    assert sd.output_safe is True
    assert sd.safe_fallback is None
```

### T5: SafetyDecision 7 Fields

```python
def test_safety_decision_seven_fields():
    """SafetyDecision must have exactly 7 fields (R4.4)."""
    from dataclasses import fields
    from engine.safety.models import SafetyDecision
    
    field_names = {f.name for f in fields(SafetyDecision)}
    assert field_names == {
        "crisis_level", "tone_alerts", "boundary_violations",
        "force_safety_strategy", "input_safe", "output_safe", "safe_fallback",
    }
```

### T6: Frozen ToneAlert

```python
def test_tone_alert_is_frozen():
    from engine.safety.models import ToneAlert
    from dataclasses import FrozenInstanceError
    import pytest
    
    ta = ToneAlert(
        alert_type="user_distress_escalation",
        severity="medium",
        evidence="user said 'I can't do this anymore'",
        recommended_action="Prioritize emotional safety",
    )
    with pytest.raises(FrozenInstanceError):
        ta.severity = "high"
```

### T7: ToneAlert 4 Fields

```python
def test_tone_alert_four_fields():
    from dataclasses import fields
    from engine.safety.models import ToneAlert
    
    field_names = {f.name for f in fields(ToneAlert)}
    assert field_names == {"alert_type", "severity", "evidence", "recommended_action"}
```

### T8: Frozen BoundaryViolation

```python
def test_boundary_violation_is_frozen():
    from engine.safety.models import BoundaryViolation
    from dataclasses import FrozenInstanceError
    import pytest
    
    bv = BoundaryViolation(
        rule="no_diagnosis",
        fragment="你可能是抑郁症",
    )
    with pytest.raises(FrozenInstanceError):
        bv.rule = "no_medical_advice"
```

### T9: BoundaryViolation 3 Fields + Default Severity

```python
def test_boundary_violation_three_fields():
    from dataclasses import fields
    from engine.safety.models import BoundaryViolation
    
    field_names = {f.name for f in fields(BoundaryViolation)}
    assert field_names == {"rule", "fragment", "severity"}
    # Default severity
    bv = BoundaryViolation(rule="no_diagnosis", fragment="test")
    assert bv.severity == "critical"
```

### T10: List Defaults Are Independent Instances

```python
def test_list_defaults_are_independent():
    """Default list fields must not share mutable state (R4.7)."""
    from engine.safety.models import CrisisLevel, SafetyDecision
    
    a = SafetyDecision(crisis_level=CrisisLevel.NONE)
    b = SafetyDecision(crisis_level=CrisisLevel.NONE)
    assert a.tone_alerts is not b.tone_alerts
    assert a.boundary_violations is not b.boundary_violations
```

### T11: SafetyDecision Full Construction

```python
def test_safety_decision_full_construction():
    """Verify all 7 fields can be set at construction time."""
    from engine.safety.models import (
        CrisisLevel, SafetyDecision, ToneAlert, BoundaryViolation,
    )
    
    sd = SafetyDecision(
        crisis_level=CrisisLevel.ELEVATED,
        tone_alerts=[
            ToneAlert(
                alert_type="user_distress_escalation",
                severity="medium",
                evidence="messages getting shorter",
                recommended_action="Check in gently",
            ),
        ],
        boundary_violations=[
            BoundaryViolation(
                rule="no_diagnosis",
                fragment="你可能是...",
            ),
        ],
        force_safety_strategy=True,
        input_safe=True,
        output_safe=False,
        safe_fallback="我在这里陪着你。",
    )
    assert sd.crisis_level == CrisisLevel.ELEVATED
    assert len(sd.tone_alerts) == 1
    assert len(sd.boundary_violations) == 1
    assert sd.force_safety_strategy is True
    assert sd.output_safe is False
    assert sd.safe_fallback == "我在这里陪着你。"
```

## 10.3 Test Count

**Minimum: 11 tests** (T1–T11 above).

## 10.4 Test Execution

```bash
cd backend
python -m pytest tests/test_engine/test_safety/test_models.py -v
```

---

# 11. Risks

## 11.1 Risk Matrix for P2

| # | Risk | Severity | Likelihood | Mitigation |
|---|---|---|---|---|
| **R-P2-1** | `CrisisLevel` enum ordering is wrong — `max()` comparison fails silently | **HIGH** | LOW | Gate P2.A test T1 explicitly verifies ordering. CI blocks merge on failure. |
| **R-P2-2** | List fields default to shared mutable instances (classic Python dataclass pitfall) | MEDIUM | MEDIUM | Gate P2.A test T10 verifies independence. `field(default_factory=list)` is enforced. |
| **R-P2-3** | `StrEnum` imported as `Enum` — serialization breaks downstream | LOW | LOW | Gate P2.A test T2 verifies `str(CrisisLevel.NONE) == "none"`. |
| **R-P2-4** | `SafetyDecision` has wrong number of fields — P3/P4 code assumes 7 fields | MEDIUM | LOW | Gate P2.A test T5 verifies exactly 7 field names. |
| **R-P2-5** | `BoundaryViolation.severity` default changed from `"critical"` | LOW | LOW | Gate P2.A test T9 verifies default. |

## 11.2 Risk Not Applicable to P2

These risks from the Sprint 4 Plan §9 apply to later phases, not P2:

| Plan Risk | Applicable Phase | Reason Not P2 |
|---|---|---|
| M1: Crisis keyword migration | P3 | Keywords live in `crisis_detector.py`, not `models.py` |
| M2: DB migration | P1 (complete) | No DB changes in P2 |
| M3: SafetyLayer latency | P4 | `models.py` is inert data — no performance impact |
| M4: BoundaryGuard false positives | P3 | Patterns live in `boundary_guard.py` |
| M5: user_id integration | P5 | Coordinator wiring is P5 |
| M6: SQLAlchemy session leaks | P1 (complete) | No DB access from models.py |
| M7: Two sources of truth | P3–P5 | Both exist but `models.py` doesn't touch either |

---

# 12. Merge Gates

## 12.1 Gate P2.A — Model Verification (BLOCKING)

All 11 tests in §10.2 pass:

```bash
cd backend
python -m pytest tests/test_engine/test_safety/test_models.py -v
```

- [ ] T1: `test_crisis_level_ordering` — PASS
- [ ] T2: `test_crisis_level_str_enum` — PASS
- [ ] T3: `test_safety_decision_is_frozen` — PASS
- [ ] T4: `test_safety_decision_defaults` — PASS
- [ ] T5: `test_safety_decision_seven_fields` — PASS
- [ ] T6: `test_tone_alert_is_frozen` — PASS
- [ ] T7: `test_tone_alert_four_fields` — PASS
- [ ] T8: `test_boundary_violation_is_frozen` — PASS
- [ ] T9: `test_boundary_violation_three_fields` — PASS
- [ ] T10: `test_list_defaults_are_independent` — PASS
- [ ] T11: `test_safety_decision_full_construction` — PASS

## 12.2 Gate P2.B — Import Boundary (BLOCKING)

```bash
# All must return empty (no matches):
grep -rn "import sqlalchemy" backend/engine/safety/models.py || echo "✓ OK"
grep -rn "from pydantic" backend/engine/safety/models.py || echo "✓ OK"
grep -rn "from fastapi" backend/engine/safety/models.py || echo "✓ OK"
grep -rn "from services" backend/engine/safety/models.py || echo "✓ OK"
grep -rn "from db" backend/engine/safety/models.py || echo "✓ OK"
grep -rn "from api" backend/engine/safety/models.py || echo "✓ OK"
grep -rn "from engine." backend/engine/safety/models.py || echo "✓ OK"
```

- [ ] All seven checks output "✓ OK"

## 12.3 Gate P2.C — Module Importability (BLOCKING)

```python
# Must succeed with exit code 0:
python -c "from engine.safety.models import CrisisLevel, SafetyDecision, ToneAlert, BoundaryViolation; print('✓ All imports successful')"
```

- [ ] Imports succeed without error

## 12.4 Gate P2.D — V1 Regression (BLOCKING)

```bash
cd backend
python -m pytest tests/ -v --tb=short
```

- [ ] All 1248+ existing tests pass unchanged
- [ ] 0 failures attributable to P2 changes

## 12.5 Gate P2.E — Code Review Rules (BLOCKING)

Applicable rules from [SPRINT4_CODE_REVIEW_RULES.md](SPRINT4_CODE_REVIEW_RULES.md):

| Rule | Description | Status |
|---|---|---|
| R2.6 | `engine/safety/models.py` imports only from stdlib | Must PASS |
| R4.1 | All domain models are `@dataclass(frozen=True)` | Must PASS |
| R4.2 | `CrisisLevel` in ascending severity order | Must PASS |
| R4.3 | `CrisisLevel` is `StrEnum` | Must PASS |
| R4.4 | `SafetyDecision` has exactly 7 fields | Must PASS |
| R4.5 | `ToneAlert` has exactly 4 fields | Must PASS |
| R4.6 | `BoundaryViolation` has exactly 3 fields | Must PASS |
| R4.7 | `list[...]` fields use `field(default_factory=list)` | Must PASS |
| R17.1 | Class names are nouns: `CrisisDetector` → N/A for P2 (no classes beyond dataclasses) | N/A |
| R18.5 | `SafetyDecision` docstring lists all 7 fields | Must PASS |
| R18.6 | `CrisisLevel` docstring describes 4 levels | Must PASS |

- [ ] R2.6: PASS
- [ ] R4.1–R4.7: PASS
- [ ] R18.5–R18.6: PASS

---

# 13. Acceptance Criteria

## 13.1 Mandatory (All Must Pass)

- [ ] **AC1:** `engine/safety/models.py` exists with all 4 types: `CrisisLevel`, `SafetyDecision`, `ToneAlert`, `BoundaryViolation`
- [ ] **AC2:** `CrisisLevel` is `StrEnum` with 4 members in ascending severity order
- [ ] **AC3:** All three dataclasses are `@dataclass(frozen=True)`
- [ ] **AC4:** All `list[...]` fields use `field(default_factory=list)` — no list field defaults to `None`
- [ ] **AC5:** `models.py` imports ONLY from `dataclasses`, `enum`, `typing`
- [ ] **AC6:** `SafetyDecision` has exactly 7 fields (R4.4)
- [ ] **AC7:** `ToneAlert` has exactly 4 fields (R4.5)
- [ ] **AC8:** `BoundaryViolation` has exactly 3 fields (R4.6)
- [ ] **AC9:** `BoundaryViolation.severity` defaults to `"critical"`
- [ ] **AC10:** `SafetyDecision.safe_fallback` is `str | None` (nullable)
- [ ] **AC11:** All 11 Gate P2.A model tests pass
- [ ] **AC12:** All import boundary checks (Gate P2.B) pass
- [ ] **AC13:** Module is importable without error (Gate P2.C)
- [ ] **AC14:** Full V1 test suite passes (Gate P2.D) — 0 regressions
- [ ] **AC15:** Every public symbol has a docstring describing its purpose and contract

## 13.2 Non-Blocking (Should Pass)

- [ ] Test directory `tests/test_engine/test_safety/` exists with `__init__.py`
- [ ] Module docstring at top of `models.py` describes the file's role in the safety layer
- [ ] `CrisisLevel` docstring lists all 4 levels with their meanings

## 13.3 Definition of Done

Phase P2 is DONE when:

1. All 15 mandatory acceptance criteria pass
2. Gate P2.A through P2.E all pass
3. One reviewer (not the author) confirms the implementation matches this review
4. Commit message: `feat(sprint4-p2): Safety domain models (CrisisLevel, SafetyDecision, ToneAlert, BoundaryViolation)`
5. This architecture review document is committed alongside the code

---

## Appendix A: File Creation Order (P2 Only)

```
1. mkdir backend/engine/safety/                          (if not exists)
2. touch backend/engine/safety/__init__.py                (empty — populated in P4)
3. Create backend/engine/safety/models.py                 (this is P2)
4. mkdir backend/tests/test_engine/test_safety/           (if not exists)
5. touch backend/tests/test_engine/test_safety/__init__.py (empty)
6. Create backend/tests/test_engine/test_safety/test_models.py
7. Run Gate P2.A tests
```

## Appendix B: What P2 Explicitly Does NOT Create

These files are created in later phases — listed here for clarity:

| File | Phase | Reason |
|---|---|---|
| `engine/safety/prompts.py` | P3 | Prompt strings needed by CrisisDetector |
| `engine/safety/crisis_detector.py` | P3 | Depends on prompts.py + models.py |
| `engine/safety/tone_monitor.py` | P3 | Depends on models.py only |
| `engine/safety/boundary_guard.py` | P3 | Depends on models.py only |
| `engine/safety/engine.py` | P4 | Depends on all three detectors |
| `engine/safety/__init__.py` (populated) | P4 | Re-exports after engine.py exists |
| `tests/test_engine/test_safety/conftest.py` | P3 | Fixtures need detector classes |
| `tests/test_engine/test_safety/test_crisis_detector.py` | P3 | Needs CrisisDetector |
| `tests/test_engine/test_safety/test_tone_monitor.py` | P3 | Needs ToneMonitor |
| `tests/test_engine/test_safety/test_boundary_guard.py` | P3 | Needs BoundaryGuard |
| `tests/test_engine/test_safety/test_safety_layer.py` | P4 | Needs SafetyLayer |

## Appendix C: References

- [08_HOPE_ENGINE_V2_CONTRACT.md](08_HOPE_ENGINE_V2_CONTRACT.md) §3.2 — V2 Safety Models specification
- [08_HOPE_ENGINE_V2_CONTRACT.md §4.2](08_HOPE_ENGINE_V2_CONTRACT.md) — Safety Layer internal API
- [08_HOPE_ENGINE_V2_CONTRACT.md §5](08_HOPE_ENGINE_V2_CONTRACT.md) — Dependency rules
- [08_HOPE_ENGINE_V2_CONTRACT.md §9 R1](08_HOPE_ENGINE_V2_CONTRACT.md) — Crisis classification never-downgrades rule
- [09_SPRINT4_IMPLEMENTATION_PLAN.md §4](09_SPRINT4_IMPLEMENTATION_PLAN.md) — Domain Model Contracts
- [09_SPRINT4_IMPLEMENTATION_PLAN.md §5](09_SPRINT4_IMPLEMENTATION_PLAN.md) — Safety Layer Module Architecture
- [SPRINT4_IMPLEMENTATION_CHECKLIST.md](SPRINT4_IMPLEMENTATION_CHECKLIST.md) Phase 2 — Safety Models
- [SPRINT4_CODE_REVIEW_RULES.md](SPRINT4_CODE_REVIEW_RULES.md) R2, R4, R17, R18
- [SPRINT4_P1_IMPLEMENTATION_REVIEW.md](SPRINT4_P1_IMPLEMENTATION_REVIEW.md) — P1 review (for context on approved P1)
- `backend/engine/state/manager.py` — V1 `_CRISIS_KEYWORDS` (reference for P3 migration)
- `backend/engine/coordinator.py` — V1 HopeEngine (extension target for P5)

---

*End of Sprint 4 Phase P2 Architecture Review*

*This document is the architecture authority for P2 implementation. Deviations require a documented exception approved by the Design Authority.*
