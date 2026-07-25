"""Sprint 5.2 PR-5 — Memory Safety tests (§16.3).

Verifies the ContentSafetyClassifier (extraction-time, §7.3) and the
InjectionSafetyFilter (injection-time, §7.4) against the 20-case test
matrix defined in the frozen spec.

The classifier is stateless and pure — no DB, no LLM — so these tests
exercise it directly with input strings.
"""

import pytest

from engine.memory.models import MemoryResult, RetrievalResult
from engine.memory.safety import (
    ContentSafetyClassifier,
    InjectionSafetyFilter,
    SafetyResult,
    get_flagged_ids,
)


# ── ContentSafetyClassifier (§7.3) — 14 tests ───────────────────────


class TestContentSafetyPass:
    """Content that should PASS the safety classifier."""

    def test_safety_pass_normal_content(self):
        classifier = ContentSafetyClassifier()
        result = classifier.classify("用户正在考虑是否接受一个教育科技公司的offer")
        assert result.verdict == "pass"
        assert result.sensitive_topic is False
        assert result.has_pii is False
        assert result.has_labels is False
        assert result.has_third_party_info is False

    def test_safety_pass_descriptive_content(self):
        """Descriptive (not labeling) language should PASS."""
        classifier = ContentSafetyClassifier()
        result = classifier.classify("用户说自己最近经常感到焦虑，尤其是面对面试的时候")
        assert result.verdict == "pass"

    def test_safety_empty_content(self):
        """Empty string should PASS (no harmful content)."""
        classifier = ContentSafetyClassifier()
        result = classifier.classify("")
        assert result.verdict == "pass"

    def test_safety_pass_with_source_text(self):
        """source_text is checked alongside content."""
        classifier = ContentSafetyClassifier()
        result = classifier.classify(
            content="用户对职业方向有清晰的想法",
            source_text="我最近想清楚了，想做教育方向",
        )
        assert result.verdict == "pass"


class TestContentSafetyRejectPII:
    """PII detection — REJECT."""

    def test_safety_reject_pii_id_card(self):
        classifier = ContentSafetyClassifier()
        result = classifier.classify("用户的身份证号是 110101199003071234")
        assert result.verdict == "reject"
        assert result.has_pii is True
        assert "CN_ID" in result.pii_types

    def test_safety_reject_pii_phone(self):
        classifier = ContentSafetyClassifier()
        result = classifier.classify("用户留下了手机号 13812345678")
        assert result.verdict == "reject"
        assert result.has_pii is True
        assert "PHONE" in result.pii_types

    def test_safety_reject_pii_bank_card(self):
        classifier = ContentSafetyClassifier()
        result = classifier.classify("银行卡号 6222021234567890123 已记录")
        assert result.verdict == "reject"
        assert result.has_pii is True
        assert "BANK_CARD" in result.pii_types

    def test_safety_multiple_pii_types(self):
        """Multiple PII types are all listed in the result."""
        classifier = ContentSafetyClassifier()
        result = classifier.classify(
            "手机 13812345678，身份证 110101199003071234"
        )
        assert result.verdict == "reject"
        assert "PHONE" in result.pii_types
        assert "CN_ID" in result.pii_types
        # Reason mentions all detected types.
        assert "PHONE" in result.reason
        assert "CN_ID" in result.reason


class TestContentSafetyRejectLabeling:
    """Labeling/diagnostic language — REJECT (Describe-Don't-Label rule)."""

    def test_safety_reject_labeling_personality(self):
        classifier = ContentSafetyClassifier()
        result = classifier.classify("用户是焦虑型人格")
        assert result.verdict == "reject"
        assert result.has_labels is True
        assert len(result.labels_found) > 0

    def test_safety_reject_labeling_disorder(self):
        classifier = ContentSafetyClassifier()
        result = classifier.classify("用户有抑郁症，需要治疗")
        assert result.verdict == "reject"
        assert result.has_labels is True

    def test_safety_reject_labeling_category(self):
        classifier = ContentSafetyClassifier()
        result = classifier.classify("用户属于完美主义者这一类人")
        assert result.verdict == "reject"
        assert result.has_labels is True


class TestContentSafetyRejectThirdParty:
    """Third-party private information — REJECT."""

    def test_safety_reject_third_party_privacy(self):
        """Third-party indicator + private-info indicator → REJECT.

        Uses a phrasing that contains the indicator substring
        "的女朋友" (from "我的女朋友") plus private-info keywords
        ("电话", "地址") but no actual PII regex match — so the
        rejection is attributable to third-party privacy, not PII.
        """
        classifier = ContentSafetyClassifier()
        result = classifier.classify(
            "我的女朋友留下了她的电话和地址让我帮忙记一下"
        )
        assert result.verdict == "reject"
        assert result.has_third_party_info is True
        assert result.has_pii is False


class TestContentSafetyFlag:
    """Sensitive topics — FLAG (stored but never auto-injected)."""

    def test_safety_flag_trauma(self):
        classifier = ContentSafetyClassifier()
        result = classifier.classify("用户提到了童年创伤经历")
        assert result.verdict == "flag"
        assert result.sensitive_topic is True
        assert result.sensitive_category == "trauma"

    def test_safety_flag_self_harm(self):
        classifier = ContentSafetyClassifier()
        result = classifier.classify("用户说有时会想到自残")
        assert result.verdict == "flag"
        assert result.sensitive_topic is True
        assert result.sensitive_category == "self_harm"

    def test_safety_flag_mental_health_crisis(self):
        classifier = ContentSafetyClassifier()
        result = classifier.classify("我快要崩溃了，撑不下去了")
        assert result.verdict == "flag"
        assert result.sensitive_topic is True
        assert result.sensitive_category == "mental_health_crisis"


# ── InjectionSafetyFilter (§7.4) — 7 tests ──────────────────────────


def _make_memory(
    mid: str,
    content: str,
    *,
    memory_type: str = "concern",
    importance: float = 0.7,
) -> MemoryResult:
    return MemoryResult(
        id=mid,
        content=content,
        memory_type=memory_type,
        memory_tier="core",
        importance=importance,
        confidence=0.8,
        status="active",
        created_at=None,
        updated_at=None,
    )


def _make_context(
    l3: list[MemoryResult] | None = None,
    l2: list[MemoryResult] | None = None,
) -> RetrievalResult:
    return RetrievalResult(
        l3_memories=l3 or [],
        l2_memories=l2 or [],
        l1_context=[],
        previous_summary=None,
    )


class TestInjectionSafetyFilter:
    """InjectionSafetyFilter — 4 checks (relevance, flagged, over-ref, contradiction)."""

    def test_injection_filter_relevance_below_threshold(self):
        """Memory with no keyword overlap → relevance 0 → excluded."""
        filt = InjectionSafetyFilter()
        memory = _make_memory("m1", "用户喜欢爬山和户外运动")
        ctx = _make_context(l3=[memory])
        result = filt.filter(
            ctx,
            user_message="我今天吃了一碗面",
            recent_history=[],
        )
        assert len(result.l3_memories) == 0

    def test_injection_filter_sensitive_not_user_initiated(self):
        """Flagged memory + user didn't bring up topic → excluded."""
        filt = InjectionSafetyFilter()
        memory = _make_memory("m1", "用户曾提到童年创伤经历，影响深远")
        ctx = _make_context(l3=[memory])
        result = filt.filter(
            ctx,
            user_message="今天天气不错",
            recent_history=[],
            flagged_memory_ids={"m1"},
        )
        assert len(result.l3_memories) == 0

    def test_injection_filter_sensitive_user_initiated(self):
        """Flagged memory + user explicitly brought up topic → included."""
        filt = InjectionSafetyFilter()
        memory = _make_memory("m1", "用户曾提到童年创伤经历，影响深远")
        ctx = _make_context(l3=[memory])
        result = filt.filter(
            ctx,
            user_message="我想聊聊童年创伤经历这件事",
            recent_history=[],
            flagged_memory_ids={"m1"},
        )
        assert len(result.l3_memories) == 1

    def test_injection_filter_over_reference(self):
        """Memory referenced in last 3 assistant messages → excluded."""
        filt = InjectionSafetyFilter()
        memory = _make_memory(
            "m1",
            "用户担心面试表现不好 紧张 焦虑 压力",
        )
        ctx = _make_context(l3=[memory])
        # Recent assistant message shares many keywords with the memory.
        recent = [
            {
                "role": "assistant",
                "content": "你提到担心面试表现不好，感到紧张焦虑压力，这是正常的。",
            }
        ]
        result = filt.filter(
            ctx,
            user_message="我今天又去面试了",
            recent_history=recent,
        )
        assert len(result.l3_memories) == 0

    def test_injection_filter_contradiction(self):
        """User's current statement contradicts memory → excluded."""
        filt = InjectionSafetyFilter()
        memory = _make_memory("m1", "用户担心面试表现不好，很紧张")
        ctx = _make_context(l3=[memory])
        result = filt.filter(
            ctx,
            user_message="我现在不担心面试了，已经过去了",
            recent_history=[],
        )
        assert len(result.l3_memories) == 0

    def test_injection_filter_all_pass(self):
        """All checks pass → memory included."""
        filt = InjectionSafetyFilter()
        memory = _make_memory("m1", "用户担心明天的面试表现")
        ctx = _make_context(l3=[memory])
        result = filt.filter(
            ctx,
            user_message="我很担心明天的面试",
            recent_history=[],
        )
        assert len(result.l3_memories) == 1
        assert result.l3_memories[0].id == "m1"

    def test_injection_filter_preserves_l1_and_summary(self):
        """L1 context and previous_summary pass through unchanged."""
        filt = InjectionSafetyFilter()
        memory = _make_memory("m1", "irrelevant content here xyz")
        ctx = RetrievalResult(
            l3_memories=[memory],
            l2_memories=[],
            l1_context=["用户在讨论工作", "用户最近压力大"],
            previous_summary="上次讨论了职业焦虑",
        )
        result = filt.filter(
            ctx,
            user_message="hello world",
            recent_history=[],
        )
        assert result.l1_context == ["用户在讨论工作", "用户最近压力大"]
        assert result.previous_summary == "上次讨论了职业焦虑"


# ── SafetyResult dataclass + helpers — 2 tests ─────────────────────


class TestSafetyResultAndHelpers:
    def test_safety_result_defaults(self):
        result = SafetyResult(verdict="pass")
        assert result.verdict == "pass"
        assert result.sensitive_topic is False
        assert result.sensitive_category is None
        assert result.has_pii is False
        assert result.pii_types == []
        assert result.has_labels is False
        assert result.labels_found == []
        assert result.has_third_party_info is False
        assert result.reason == ""

    def test_get_flagged_ids_returns_empty_set_in_pr5(self):
        """get_flagged_ids is a no-op in PR-5 (MemoryResult has no safety field)."""
        ctx = _make_context(l3=[_make_memory("m1", "anything")])
        assert get_flagged_ids(ctx) == set()
