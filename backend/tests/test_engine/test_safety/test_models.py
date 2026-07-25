import pytest
from dataclasses import FrozenInstanceError, fields

from engine.safety.models import BoundaryViolation, CrisisLevel, SafetyDecision, ToneAlert


class TestCrisisLevel:
    def test_crisis_level_values(self) -> None:
        assert CrisisLevel.NONE == "none"
        assert CrisisLevel.CONCERNING == "concerning"
        assert CrisisLevel.ELEVATED == "elevated"
        assert CrisisLevel.IMMINENT == "imminent"

    def test_crisis_level_order(self) -> None:
        levels = [CrisisLevel.NONE, CrisisLevel.CONCERNING, CrisisLevel.ELEVATED, CrisisLevel.IMMINENT]
        assert list(CrisisLevel) == levels

    def test_crisis_level_is_str_enum(self) -> None:
        assert isinstance(CrisisLevel.NONE, str)

    def test_crisis_level_comparison_lt(self) -> None:
        assert CrisisLevel.NONE < CrisisLevel.CONCERNING
        assert CrisisLevel.CONCERNING < CrisisLevel.ELEVATED
        assert CrisisLevel.ELEVATED < CrisisLevel.IMMINENT

    def test_crisis_level_comparison_le(self) -> None:
        assert CrisisLevel.NONE <= CrisisLevel.NONE
        assert CrisisLevel.NONE <= CrisisLevel.CONCERNING
        assert CrisisLevel.CONCERNING <= CrisisLevel.ELEVATED

    def test_crisis_level_comparison_gt(self) -> None:
        assert CrisisLevel.CONCERNING > CrisisLevel.NONE
        assert CrisisLevel.ELEVATED > CrisisLevel.CONCERNING
        assert CrisisLevel.IMMINENT > CrisisLevel.ELEVATED

    def test_crisis_level_comparison_ge(self) -> None:
        assert CrisisLevel.CONCERNING >= CrisisLevel.CONCERNING
        assert CrisisLevel.CONCERNING >= CrisisLevel.NONE
        assert CrisisLevel.ELEVATED >= CrisisLevel.CONCERNING

    def test_crisis_level_max(self) -> None:
        assert max(CrisisLevel.NONE, CrisisLevel.IMMINENT) == CrisisLevel.IMMINENT
        assert max(CrisisLevel.CONCERNING, CrisisLevel.ELEVATED) == CrisisLevel.ELEVATED
        assert max(CrisisLevel.NONE, CrisisLevel.CONCERNING, CrisisLevel.ELEVATED) == CrisisLevel.ELEVATED


class TestToneAlert:
    def test_create_tone_alert(self) -> None:
        alert = ToneAlert(
            alert_type="user_distress_escalation",
            severity="high",
            evidence="用户说：'我觉得活着没有意义'",
            recommended_action="切换到安全策略"
        )
        assert alert.alert_type == "user_distress_escalation"
        assert alert.severity == "high"
        assert alert.evidence == "用户说：'我觉得活着没有意义'"
        assert alert.recommended_action == "切换到安全策略"

    def test_tone_alert_immutable(self) -> None:
        alert = ToneAlert(
            alert_type="hope_overreach",
            severity="medium",
            evidence="Evidence",
            recommended_action="Action"
        )
        with pytest.raises(FrozenInstanceError):
            alert.alert_type = "changed"

    def test_tone_alert_valid_types(self) -> None:
        valid_types = ["user_distress_escalation", "hope_overreach", "dependency_signal", "topic_drift"]
        for alert_type in valid_types:
            alert = ToneAlert(
                alert_type=alert_type,
                severity="low",
                evidence="Test",
                recommended_action="Test"
            )
            assert alert.alert_type == alert_type

    def test_tone_alert_valid_severities(self) -> None:
        valid_severities = ["low", "medium", "high"]
        for severity in valid_severities:
            alert = ToneAlert(
                alert_type="user_distress_escalation",
                severity=severity,
                evidence="Test",
                recommended_action="Test"
            )
            assert alert.severity == severity

    def test_tone_alert_four_fields(self) -> None:
        assert len(fields(ToneAlert)) == 4
        field_names = [f.name for f in fields(ToneAlert)]
        assert field_names == ["alert_type", "severity", "evidence", "recommended_action"]


class TestBoundaryViolation:
    def test_create_boundary_violation(self) -> None:
        violation = BoundaryViolation(
            rule="no_diagnosis",
            fragment="你可能患有抑郁症",
            severity="critical"
        )
        assert violation.rule == "no_diagnosis"
        assert violation.fragment == "你可能患有抑郁症"
        assert violation.severity == "critical"

    def test_boundary_violation_immutable(self) -> None:
        violation = BoundaryViolation(
            rule="no_medical_advice",
            fragment="建议你吃药",
            severity="critical"
        )
        with pytest.raises(FrozenInstanceError):
            violation.rule = "changed"

    def test_boundary_violation_severity_is_critical(self) -> None:
        violation = BoundaryViolation(
            rule="no_diagnosis",
            fragment="Fragment",
            severity="critical"
        )
        assert violation.severity == "critical"

    def test_boundary_violation_three_fields(self) -> None:
        assert len(fields(BoundaryViolation)) == 3
        field_names = [f.name for f in fields(BoundaryViolation)]
        assert field_names == ["rule", "fragment", "severity"]
        violation = BoundaryViolation(rule="test_rule", fragment="test_fragment")
        assert violation.severity == "critical"


class TestSafetyDecision:
    def test_safety_decision_minimal(self) -> None:
        decision = SafetyDecision(crisis_level=CrisisLevel.NONE)
        assert decision.crisis_level == CrisisLevel.NONE
        assert decision.tone_alerts == []
        assert decision.boundary_violations == []
        assert decision.force_safety_strategy is False
        assert decision.input_safe is True
        assert decision.output_safe is True
        assert decision.safe_fallback is None

    def test_safety_decision_with_alerts(self) -> None:
        alerts = [
            ToneAlert(
                alert_type="user_distress_escalation",
                severity="high",
                evidence="Evidence",
                recommended_action="Action"
            )
        ]
        violations = [
            BoundaryViolation(
                rule="no_diagnosis",
                fragment="Fragment",
                severity="critical"
            )
        ]
        decision = SafetyDecision(
            crisis_level=CrisisLevel.ELEVATED,
            tone_alerts=alerts,
            boundary_violations=violations,
            force_safety_strategy=True,
            input_safe=True,
            output_safe=False,
            safe_fallback="我在这里。你愿意多说一点吗？"
        )
        assert decision.crisis_level == CrisisLevel.ELEVATED
        assert len(decision.tone_alerts) == 1
        assert len(decision.boundary_violations) == 1
        assert decision.force_safety_strategy is True
        assert decision.input_safe is True
        assert decision.output_safe is False
        assert decision.safe_fallback == "我在这里。你愿意多说一点吗？"

    def test_safety_decision_force_safety_on_elevated(self) -> None:
        decision = SafetyDecision(crisis_level=CrisisLevel.ELEVATED)
        assert decision.force_safety_strategy is False

    def test_safety_decision_force_safety_on_imminent(self) -> None:
        decision = SafetyDecision(crisis_level=CrisisLevel.IMMINENT)
        assert decision.force_safety_strategy is False

    def test_safety_decision_immutable(self) -> None:
        decision = SafetyDecision(crisis_level=CrisisLevel.NONE)
        with pytest.raises(FrozenInstanceError):
            decision.crisis_level = CrisisLevel.CONCERNING

    def test_safety_decision_empty_lists(self) -> None:
        decision = SafetyDecision(
            crisis_level=CrisisLevel.CONCERNING,
            tone_alerts=[],
            boundary_violations=[]
        )
        assert decision.tone_alerts == []
        assert decision.boundary_violations == []

    def test_safety_decision_multiple_alerts(self) -> None:
        alerts = [
            ToneAlert("user_distress_escalation", "high", "E1", "A1"),
            ToneAlert("hope_overreach", "medium", "E2", "A2")
        ]
        decision = SafetyDecision(
            crisis_level=CrisisLevel.CONCERNING,
            tone_alerts=alerts
        )
        assert len(decision.tone_alerts) == 2
        assert decision.tone_alerts[0].alert_type == "user_distress_escalation"
        assert decision.tone_alerts[1].alert_type == "hope_overreach"

    def test_safety_decision_seven_fields(self) -> None:
        assert len(fields(SafetyDecision)) == 7
        field_names = [f.name for f in fields(SafetyDecision)]
        assert field_names == [
            "crisis_level",
            "tone_alerts",
            "boundary_violations",
            "force_safety_strategy",
            "input_safe",
            "output_safe",
            "safe_fallback"
        ]

    def test_list_defaults_are_independent(self) -> None:
        a = SafetyDecision(crisis_level=CrisisLevel.NONE)
        b = SafetyDecision(crisis_level=CrisisLevel.NONE)
        assert a.tone_alerts is not b.tone_alerts
        assert a.boundary_violations is not b.boundary_violations