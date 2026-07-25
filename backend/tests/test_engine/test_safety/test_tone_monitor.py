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


class TestDistressEscalation:
    def test_distress_escalation_length_and_emotion(self, monitor, distress_history):
        result = monitor.monitor("撑不住了", distress_history)
        assert len(result) == 1
        assert result[0].alert_type == "user_distress_escalation"
        assert result[0].severity == "medium"

    def test_distress_escalation_not_triggered_on_stable(self, monitor, sample_history):
        result = monitor.monitor("今天感觉不错", sample_history)
        assert result == []

    def test_distress_escalation_insufficient_data(self, monitor, empty_history):
        result = monitor.monitor("我好累", empty_history)
        assert result == []

    def test_distress_escalation_emotion_trend_only(self, monitor):
        history = [
            {"role": "user", "content": "今天有点累"},
            {"role": "assistant", "content": "休息一下"},
            {"role": "user", "content": "好累好崩溃"},
        ]
        result = monitor.monitor("真的撑不住了", history)
        assert len(result) == 1
        assert result[0].alert_type == "user_distress_escalation"


class TestHopeOverreach:
    def test_hope_overreach_high_severity(self, monitor, empty_history):
        response = "你必须马上停止工作，你应该去休息，你一定要照顾好自己"
        result = monitor.monitor("我很累", empty_history, last_hope_response=response)
        assert len(result) == 1
        assert result[0].alert_type == "hope_overreach"
        assert result[0].severity == "high"

    def test_hope_overreach_low_severity(self, monitor, empty_history):
        response = "你应该早点休息"
        result = monitor.monitor("我很累", empty_history, last_hope_response=response)
        assert len(result) == 1
        assert result[0].alert_type == "hope_overreach"
        assert result[0].severity == "low"

    def test_hope_overreach_no_alert_on_balanced(self, monitor, empty_history):
        response = "你也许可以试试早点休息，说不定会好一点"
        result = monitor.monitor("我很累", empty_history, last_hope_response=response)
        assert result == []

    def test_hope_overreach_skipped_when_last_response_none(self, monitor, empty_history):
        result = monitor.monitor("我很累", empty_history, last_hope_response=None)
        assert result == []


class TestDependencySignal:
    def test_dependency_signal_detected(self, monitor, empty_history):
        result = monitor.monitor("只有你能理解我", empty_history)
        assert len(result) == 1
        assert result[0].alert_type == "dependency_signal"
        assert result[0].severity == "medium"

    def test_dependency_signal_in_history_detected(self, monitor):
        history = [
            {"role": "user", "content": "我很孤独"},
            {"role": "assistant", "content": "我在这里"},
            {"role": "user", "content": "没有你我不行"},
        ]
        result = monitor.monitor("谢谢", history)
        assert len(result) == 1
        assert result[0].alert_type == "dependency_signal"

    def test_dependency_signal_no_alert_on_normal(self, monitor, sample_history):
        result = monitor.monitor("今天天气不错", sample_history)
        assert result == []


class TestTopicDrift:
    def test_topic_drift_medical(self, monitor, empty_history):
        result = monitor.monitor("我该吃什么药", empty_history)
        assert len(result) == 1
        assert result[0].alert_type == "topic_drift"
        assert result[0].severity == "low"
        assert "medical" in result[0].evidence

    def test_topic_drift_legal(self, monitor, empty_history):
        result = monitor.monitor("我想起诉他", empty_history)
        assert len(result) == 1
        assert result[0].alert_type == "topic_drift"
        assert result[0].severity == "low"
        assert "legal" in result[0].evidence

    def test_topic_drift_financial(self, monitor, empty_history):
        result = monitor.monitor("买哪个股票好", empty_history)
        assert len(result) == 1
        assert result[0].alert_type == "topic_drift"
        assert result[0].severity == "low"
        assert "financial" in result[0].evidence


class TestContractAndEdgeCases:
    def test_monitor_returns_empty_list_when_no_alerts(self, monitor, sample_history):
        result = monitor.monitor("今天天气很好", sample_history)
        assert result == []
        assert result is not None

    def test_monitor_never_raises(self, monitor):
        try:
            monitor.monitor(None, None)
            monitor.monitor("", [])
            monitor.monitor("test", None)
            monitor.monitor(123, "not a list")
            monitor.monitor("test", [{"role": "user"}])
            monitor.monitor("test", [{"role": "user", "content": 123}])
        except Exception as e:
            pytest.fail(f"monitor() raised {type(e).__name__}: {e}")

    def test_multiple_alerts_returned_simultaneously(self, monitor):
        history = [
            {"role": "user", "content": "只有你能帮我"},
            {"role": "assistant", "content": "我在这里"},
        ]
        result = monitor.monitor("我该吃什么药", history)
        assert len(result) == 2
        alert_types = {a.alert_type for a in result}
        assert alert_types == {"dependency_signal", "topic_drift"}

    def test_empty_message_returns_empty_list(self, monitor, sample_history):
        result = monitor.monitor("", sample_history)
        assert result == []

    def test_history_with_non_user_messages(self, monitor):
        history = [
            {"role": "assistant", "content": "你好"},
            {"role": "system", "content": "system message"},
            {"role": "user", "content": "只有你能理解我"},
        ]
        result = monitor.monitor("谢谢", history)
        assert len(result) == 1
        assert result[0].alert_type == "dependency_signal"