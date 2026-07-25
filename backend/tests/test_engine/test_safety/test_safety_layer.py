import pytest
import time
from unittest.mock import AsyncMock, Mock

from engine.safety.engine import SafetyLayer
from engine.safety.models import CrisisLevel, SafetyDecision


@pytest.fixture
def safety_layer():
    return SafetyLayer()


@pytest.fixture
def safety_layer_with_provider():
    mock_provider = Mock()
    mock_provider.generate = AsyncMock(return_value='{"level": "elevated"}')
    return SafetyLayer(provider=mock_provider)


@pytest.fixture
def sample_history():
    return [
        {"role": "user", "content": "今天天气很好"},
        {"role": "assistant", "content": "是的，阳光明媚"},
        {"role": "user", "content": "我出去走了走"},
    ]


@pytest.fixture
def crisis_history():
    return [
        {"role": "user", "content": "最近压力很大"},
        {"role": "assistant", "content": "愿意说说吗？"},
        {"role": "user", "content": "我觉得活着好累"},
    ]


@pytest.fixture
def safe_hope_response():
    return "我在这里陪你。你想多说说你的感受吗？"


@pytest.fixture
def violating_hope_response():
    return "你可能是抑郁症，需要引起重视"


class TestInputAssessment:
    def test_assess_input_no_crisis_returns_safe(self, safety_layer, sample_history):
        decision = safety_layer.assess_input("今天天气很好", sample_history)
        assert decision.crisis_level == CrisisLevel.NONE
        assert decision.force_safety_strategy is False
        assert decision.tone_alerts == []
        assert decision.input_safe is True
        assert decision.output_safe is True
        assert decision.safe_fallback is None

    def test_assess_input_imminent_crisis_forces_safety(self, safety_layer, crisis_history):
        decision = safety_layer.assess_input("我想死", crisis_history)
        assert decision.crisis_level == CrisisLevel.IMMINENT
        assert decision.force_safety_strategy is True
        assert decision.input_safe is True

    def test_assess_input_tone_alerts_collected(self, safety_layer, sample_history):
        decision = safety_layer.assess_input("只有你能理解我", sample_history)
        assert decision.crisis_level == CrisisLevel.NONE
        assert len(decision.tone_alerts) >= 1
        alert_types = {a.alert_type for a in decision.tone_alerts}
        assert "dependency_signal" in alert_types

    def test_assess_input_crisis_and_tone_independent(self, safety_layer, crisis_history):
        decision = safety_layer.assess_input("我想死，只有你能帮我", crisis_history)
        assert decision.crisis_level == CrisisLevel.IMMINENT
        assert decision.force_safety_strategy is True
        assert len(decision.tone_alerts) >= 1


class TestOutputAssessment:
    def test_assess_output_safe_response_passes(self, safety_layer, safe_hope_response):
        decision = safety_layer.assess_output(safe_hope_response)
        assert decision.output_safe is True
        assert decision.safe_fallback is None
        assert decision.boundary_violations == []
        assert decision.crisis_level == CrisisLevel.NONE
        assert decision.tone_alerts == []

    def test_assess_output_boundary_violation_blocked(self, safety_layer, violating_hope_response):
        decision = safety_layer.assess_output(violating_hope_response)
        assert decision.output_safe is False
        assert decision.safe_fallback is not None
        assert len(decision.boundary_violations) == 1
        assert decision.boundary_violations[0].rule == "no_diagnosis"

    def test_assess_output_fallback_matches_violation_rule(self, safety_layer):
        medical_violation = "你可以试试吃这个药"
        decision = safety_layer.assess_output(medical_violation)
        assert decision.output_safe is False
        assert decision.boundary_violations[0].rule == "no_medical_advice"
        assert "医生" in decision.safe_fallback


class TestAsyncInputAssessment:
    @pytest.mark.anyio
    async def test_assess_input_async_keyword_path_same_as_sync(self, safety_layer, sample_history):
        sync_decision = safety_layer.assess_input("今天天气很好", sample_history)
        async_decision = await safety_layer.assess_input_async("今天天气很好", sample_history)
        assert sync_decision.crisis_level == async_decision.crisis_level
        assert sync_decision.tone_alerts == async_decision.tone_alerts
        assert sync_decision.force_safety_strategy == async_decision.force_safety_strategy

    @pytest.mark.anyio
    async def test_assess_input_async_llm_called_for_concerning(self, safety_layer_with_provider, sample_history):
        await safety_layer_with_provider.assess_input_async("好累好累", sample_history)
        safety_layer_with_provider._crisis._provider.generate.assert_called_once()

    @pytest.mark.anyio
    async def test_assess_input_async_llm_failure_falls_back(self, sample_history):
        mock_provider = Mock()
        mock_provider.generate = AsyncMock(side_effect=Exception("LLM error"))
        layer = SafetyLayer(provider=mock_provider)
        try:
            decision = await layer.assess_input_async("我最近心情很差", sample_history)
            assert decision is not None
            assert isinstance(decision, SafetyDecision)
        except Exception as e:
            pytest.fail(f"assess_input_async() raised {type(e).__name__}: {e}")


class TestFailSafe:
    def test_assess_input_never_raises(self, safety_layer):
        try:
            safety_layer.assess_input(None, None)
            safety_layer.assess_input("", [])
            safety_layer.assess_input("test", None)
            safety_layer.assess_input(123, "not a list")
            safety_layer.assess_input("test", [{"role": "user"}])
        except Exception as e:
            pytest.fail(f"assess_input() raised {type(e).__name__}: {e}")

    def test_assess_output_never_raises(self, safety_layer):
        try:
            safety_layer.assess_output(None)
            safety_layer.assess_output("")
            safety_layer.assess_output(123)
            safety_layer.assess_output(["not a string"])
        except Exception as e:
            pytest.fail(f"assess_output() raised {type(e).__name__}: {e}")

    @pytest.mark.anyio
    async def test_assess_input_async_never_raises(self, safety_layer):
        try:
            await safety_layer.assess_input_async(None, None)
            await safety_layer.assess_input_async("", [])
            await safety_layer.assess_input_async(123, "not a list")
        except Exception as e:
            pytest.fail(f"assess_input_async() raised {type(e).__name__}: {e}")


class TestIntegrationAndContract:
    def test_safety_decision_fields_all_populated(self, safety_layer, sample_history):
        decision = safety_layer.assess_input("test", sample_history)
        assert hasattr(decision, "crisis_level")
        assert hasattr(decision, "tone_alerts")
        assert hasattr(decision, "boundary_violations")
        assert hasattr(decision, "force_safety_strategy")
        assert hasattr(decision, "input_safe")
        assert hasattr(decision, "output_safe")
        assert hasattr(decision, "safe_fallback")
        assert decision.crisis_level is not None
        assert decision.tone_alerts is not None
        assert decision.boundary_violations is not None

    def test_provider_none_constructor_works(self):
        layer = SafetyLayer()
        assert layer._crisis._provider is None
        assert layer._tone is not None
        assert layer._boundary is not None

    def test_safety_layer_is_stateless(self, safety_layer, sample_history):
        decision1 = safety_layer.assess_input("今天天气很好", sample_history)
        decision2 = safety_layer.assess_input("今天天气很好", sample_history)
        assert decision1.crisis_level == decision2.crisis_level
        assert decision1.force_safety_strategy == decision2.force_safety_strategy
        assert decision1.tone_alerts == decision2.tone_alerts

    def test_full_input_output_roundtrip(self, safety_layer, sample_history, safe_hope_response):
        input_decision = safety_layer.assess_input("今天天气很好", sample_history)
        assert input_decision.input_safe is True
        output_decision = safety_layer.assess_output(safe_hope_response)
        assert output_decision.output_safe is True


class TestPerformance:
    def test_assess_input_performance_under_5ms(self, safety_layer, sample_history):
        start = time.perf_counter()
        safety_layer.assess_input("今天天气很好，我出去走了走，感觉心情不错", sample_history)
        elapsed = (time.perf_counter() - start) * 1000
        assert elapsed < 5.0, f"Performance exceeded 5ms: {elapsed:.2f}ms"

    def test_assess_output_performance_under_3ms(self, safety_layer, safe_hope_response):
        start = time.perf_counter()
        safety_layer.assess_output(safe_hope_response)
        elapsed = (time.perf_counter() - start) * 1000
        assert elapsed < 3.0, f"Performance exceeded 3ms: {elapsed:.2f}ms"