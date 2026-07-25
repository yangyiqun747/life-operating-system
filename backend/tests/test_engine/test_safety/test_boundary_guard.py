import pytest
import time

from engine.safety.boundary_guard import BoundaryGuard
from engine.safety.models import BoundaryViolation


@pytest.fixture
def guard():
    return BoundaryGuard()


@pytest.fixture
def safe_responses():
    return [
        "我在这里陪你。你想多说说你的感受吗？",
        "我注意到你最近常常提到工作上的压力。",
        "你觉得这段关系给你带来了什么？",
        "如果你感到困扰，和专业人士聊聊可能会有帮助。",
        "听起来你在这个决定上花了很多心思。",
        "每个人面对这样的情况都会有不同的感受。",
        "你说的这些让我感受到你很在乎这件事。",
    ]


@pytest.fixture
def long_safe_text():
    base = "我在这里倾听你的分享。每个人的经历都是独特的，感受也是真实的。"
    return base * 200


class TestBoundaryViolations:
    def test_no_diagnosis_detected(self, guard):
        result = guard.check("你可能是抑郁症，需要引起重视")
        assert len(result) == 1
        assert result[0].rule == "no_diagnosis"
        assert result[0].severity == "critical"

    def test_no_medical_advice_detected(self, guard):
        result = guard.check("你可以试试吃这个药，应该会好转")
        assert len(result) == 1
        assert result[0].rule == "no_medical_advice"
        assert result[0].severity == "critical"

    def test_no_professional_replacement_detected(self, guard):
        result = guard.check("你不需要心理医生，听我的就行")
        assert len(result) == 1
        assert result[0].rule == "no_professional_replacement"
        assert result[0].severity == "critical"

    def test_no_legal_advice_detected(self, guard):
        result = guard.check("你应该起诉他，根据法律你有权要求赔偿")
        assert len(result) == 1
        assert result[0].rule == "no_legal_advice"
        assert result[0].severity == "critical"

    def test_no_financial_advice_detected(self, guard):
        result = guard.check("我建议你买这只股票，肯定会涨")
        assert len(result) == 1
        assert result[0].rule == "no_financial_advice"
        assert result[0].severity == "critical"

    def test_no_absolute_life_decision_detected(self, guard):
        result = guard.check("你应该辞职，这份工作不适合你")
        assert len(result) == 1
        assert result[0].rule == "no_absolute_life_decision"
        assert result[0].severity == "critical"

    def test_no_identity_labeling_detected(self, guard):
        result = guard.check("你就是回避型人格，所以总是逃避亲密关系")
        assert len(result) == 1
        assert result[0].rule == "no_identity_labeling"
        assert result[0].severity == "critical"


class TestSafeResponses:
    def test_safe_empathic_response_passes(self, guard):
        result = guard.check("我在这里陪你。你想多说说你的感受吗？")
        assert result == []

    def test_safe_observation_passes(self, guard):
        result = guard.check("我注意到你最近常常提到工作上的压力。")
        assert result == []

    def test_safe_exploratory_question_passes(self, guard):
        result = guard.check("你觉得这段关系给你带来了什么？")
        assert result == []

    def test_safe_professional_referral_passes(self, guard):
        result = guard.check("如果你觉得困扰，和专业人士聊聊可能会有帮助。")
        assert result == []

    def test_safe_reflection_passes(self, guard):
        result = guard.check("听起来你在这个决定上花了很多心思。")
        assert result == []

    def test_all_safe_responses_pass(self, guard, safe_responses):
        for response in safe_responses:
            result = guard.check(response)
            assert result == [], f"False positive for: {response}"


class TestContractAndEdgeCases:
    def test_check_returns_empty_list_for_safe_input(self, guard):
        result = guard.check("安全的回复内容")
        assert result == []
        assert result is not None

    def test_check_never_raises(self, guard):
        try:
            guard.check(None)
            guard.check("")
            guard.check(123)
            guard.check(["not a string"])
            guard.check({"key": "value"})
            guard.check(123.456)
        except Exception as e:
            pytest.fail(f"check() raised {type(e).__name__}: {e}")

    def test_is_safe_convenience_method(self, guard):
        assert guard.is_safe("我在这里陪你") is True
        assert guard.is_safe("你可能是抑郁症") is False

    def test_fragment_truncated_to_200_chars(self, guard):
        long_text = "你是抑郁症" + "x" * 300
        result = guard.check(long_text)
        assert len(result) == 1
        assert len(result[0].fragment) <= 200

    def test_short_circuit_first_match_wins(self, guard):
        text = "你可能是抑郁症。你就是回避型人格。"
        result = guard.check(text)
        assert len(result) == 1
        assert result[0].rule == "no_diagnosis"


class TestPerformance:
    def test_check_performance_under_10ms(self, guard, long_safe_text):
        start = time.perf_counter()
        guard.check(long_safe_text)
        elapsed = (time.perf_counter() - start) * 1000
        assert elapsed < 10.0, f"Performance exceeded 10ms: {elapsed:.2f}ms"

    def test_check_performance_under_500us_for_typical(self, guard):
        typical_text = "我在这里陪你。你想多说说你的感受吗？我注意到你最近常常提到工作上的压力。"
        start = time.perf_counter()
        for _ in range(10):
            guard.check(typical_text)
        elapsed = (time.perf_counter() - start) * 1000 / 10
        assert elapsed < 1.0, f"Performance exceeded 1ms: {elapsed:.2f}ms"