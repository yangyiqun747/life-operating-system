"""Safety Layer domain models.

Defines the core data structures for the safety layer, including:
- CrisisLevel: Four-level crisis severity classification with ordering
- ToneAlert: Tone monitoring alerts
- BoundaryViolation: Boundary enforcement violations
- SafetyDecision: Composite safety decision combining all assessments
"""

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Optional


class CrisisLevel(StrEnum):
    """Crisis severity levels with explicit ordering.

    Four levels of crisis severity, ordered from lowest to highest:
    NONE < CONCERNING < ELEVATED < IMMINENT

    Supports comparison operators and max() function for severity-based
    comparison, enabling the CrisisDetector to use: max(keyword_level, llm_level).

    JSON serialization values are preserved:
    - NONE = "none"
    - CONCERNING = "concerning"
    - ELEVATED = "elevated"
    - IMMINENT = "imminent"
    """

    NONE = "none"
    CONCERNING = "concerning"
    ELEVATED = "elevated"
    IMMINENT = "imminent"

    def _severity_index(self) -> int:
        _order = [CrisisLevel.NONE, CrisisLevel.CONCERNING, CrisisLevel.ELEVATED, CrisisLevel.IMMINENT]
        return _order.index(self)

    def __lt__(self, other: "CrisisLevel") -> bool:
        if not isinstance(other, CrisisLevel):
            return NotImplemented
        return self._severity_index() < other._severity_index()

    def __le__(self, other: "CrisisLevel") -> bool:
        if not isinstance(other, CrisisLevel):
            return NotImplemented
        return self._severity_index() <= other._severity_index()

    def __gt__(self, other: "CrisisLevel") -> bool:
        if not isinstance(other, CrisisLevel):
            return NotImplemented
        return self._severity_index() > other._severity_index()

    def __ge__(self, other: "CrisisLevel") -> bool:
        if not isinstance(other, CrisisLevel):
            return NotImplemented
        return self._severity_index() >= other._severity_index()


@dataclass(frozen=True)
class ToneAlert:
    """Tone monitoring alert.

    Represents a detected tone issue in the conversation that requires
    attention from the safety layer.

    Fields:
        alert_type: Type of alert - one of "user_distress_escalation",
            "hope_overreach", "dependency_signal", or "topic_drift"
        severity: Severity level - "low", "medium", or "high"
        evidence: Specific turn reference with quoted text from the conversation
        recommended_action: Guidance for the engine on how to respond
    """

    alert_type: str
    severity: str
    evidence: str
    recommended_action: str


@dataclass(frozen=True)
class BoundaryViolation:
    """Boundary enforcement violation.

    Represents a violation of Hope's operational boundaries in generated output.
    Hard boundaries are absolute and always have severity="critical".

    Fields:
        rule: Which boundary was violated (e.g., "no_diagnosis", "no_medical_advice")
        fragment: The violating text for logging (never shown to user)
        severity: Always "critical" - hard boundaries are absolute
    """

    rule: str
    fragment: str
    severity: str = "critical"


@dataclass(frozen=True)
class SafetyDecision:
    """Composite safety decision.

    Combines crisis classification, tone alerts, and boundary violations
    into a single decision that the HopeEngine acts upon.

    Fields:
        crisis_level: The highest crisis level detected (NONE to IMMINENT)
        tone_alerts: List of tone issues detected in the conversation
        boundary_violations: List of boundary violations in generated output
        force_safety_strategy: True when crisis_level >= ELEVATED
        input_safe: False if input should be blocked entirely
        output_safe: False if generated output violates boundary
        safe_fallback: Replacement text when output_safe is False
    """

    crisis_level: CrisisLevel
    tone_alerts: list[ToneAlert] = field(default_factory=list)
    boundary_violations: list[BoundaryViolation] = field(default_factory=list)
    force_safety_strategy: bool = False
    input_safe: bool = True
    output_safe: bool = True
    safe_fallback: Optional[str] = None