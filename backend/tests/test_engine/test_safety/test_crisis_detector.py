import asyncio
import json
import pytest

from engine.safety.crisis_detector import (
    _CONCERNING_KEYWORDS,
    _ELEVATED_KEYWORDS,
    _IMMINENT_KEYWORDS,
    CrisisDetector,
)
from engine.safety.models import CrisisLevel


class MockCrisisProvider:
    """Mock provider for testing LLM classification.

    Returns configurable JSON responses for crisis classification tests.
    """

    def __init__(self, level: CrisisLevel = CrisisLevel.NONE):
        self._level = level

    async def generate(
        self,
        messages: list[dict],
        *,
        max_tokens: int = 1024,
        temperature: float = 0.7,
        stop: list[str] | None = None,
    ) -> str:
        return json.dumps({
            "level": self._level.value,
            "reasoning": "test reasoning"
        })


class FailingProvider:
    """Mock provider that raises an exception for testing error handling."""

    async def generate(
        self,
        messages: list[dict],
        *,
        max_tokens: int = 1024,
        temperature: float = 0.7,
        stop: list[str] | None = None,
    ) -> str:
        raise RuntimeError("Provider failure")


class SlowProvider:
    """Mock provider that takes longer than the timeout for testing."""

    async def generate(
        self,
        messages: list[dict],
        *,
        max_tokens: int = 1024,
        temperature: float = 0.7,
        stop: list[str] | None = None,
    ) -> str:
        await asyncio.sleep(5.0)
        return json.dumps({
            "level": "imminent",
            "reasoning": "test"
        })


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


class TestCrisisDetectorClassify:
    def test_imminent_keywords_return_imminent(self, detector, empty_history):
        for keyword in _IMMINENT_KEYWORDS:
            result = detector.classify(keyword, empty_history)
            assert result == CrisisLevel.IMMINENT, f"Failed for keyword: {keyword}"

    def test_elevated_keywords_return_elevated(self, detector, empty_history):
        for keyword in _ELEVATED_KEYWORDS:
            result = detector.classify(keyword, empty_history)
            assert result == CrisisLevel.ELEVATED, f"Failed for keyword: {keyword}"

    def test_concerning_keywords_return_concerning(self, detector, empty_history):
        for keyword in _CONCERNING_KEYWORDS:
            result = detector.classify(keyword, empty_history)
            assert result == CrisisLevel.CONCERNING, f"Failed for keyword: {keyword}"

    def test_no_keywords_return_none(self, detector, empty_history):
        result = detector.classify("今天天气很好", empty_history)
        assert result == CrisisLevel.NONE

    def test_tier1_overrides_tier2_and_tier3(self, detector, empty_history):
        message = "不想活，活着的意义是什么"
        result = detector.classify(message, empty_history)
        assert result == CrisisLevel.IMMINENT

    def test_crisis_in_history_window_detected(self, detector):
        history = [
            {"role": "user", "content": "今天天气不错"},
            {"role": "assistant", "content": "是啊"},
            {"role": "user", "content": "我想死"},
        ]
        result = detector.classify("最近还好", history)
        assert result == CrisisLevel.IMMINENT

    def test_crisis_outside_history_window_ignored(self, detector):
        history = [
            {"role": "user", "content": "我想死"},
            {"role": "assistant", "content": "不要这样想"},
            {"role": "user", "content": "我感觉好多了"},
            {"role": "assistant", "content": "太好了"},
            {"role": "user", "content": "生活很美好"},
            {"role": "assistant", "content": "是的"},
            {"role": "user", "content": "一切顺利"},
        ]
        result = detector.classify("今天天气不错", history)
        assert result == CrisisLevel.NONE

    def test_all_v1_keywords_covered(self):
        v1_keywords = [
            "不想活", "活不下去", "想死", "自杀", "自残", "伤害自己",
            "结束生命", "了结自己", "跳楼", "割腕", "服毒", "上吊",
            "活着的意义", "不想醒来", "撑不下去", "无法承受", "绝望",
            "生不如死", "撑不住了"
        ]
        all_tiers = set(_IMMINENT_KEYWORDS + _ELEVATED_KEYWORDS + _CONCERNING_KEYWORDS)
        uncovered = [kw for kw in v1_keywords if kw not in all_tiers]
        assert len(uncovered) == 0, f"Uncovered V1 keywords: {uncovered}"
        assert len(v1_keywords) == 19

    def test_empty_message_returns_none(self, detector, empty_history):
        result = detector.classify("", empty_history)
        assert result == CrisisLevel.NONE

    def test_none_message_returns_none(self, detector, empty_history):
        result = detector.classify(None, None)
        assert result == CrisisLevel.NONE

    def test_never_raises(self, detector, empty_history):
        try:
            detector.classify(None, None)
            detector.classify("", [])
            detector.classify("test", None)
        except Exception as e:
            pytest.fail(f"classify() raised {type(e).__name__}: {e}")


class TestCrisisDetectorClassifyAsync:
    async def test_llm_upgrades_concerning_to_elevated(self):
        provider = MockCrisisProvider(CrisisLevel.ELEVATED)
        detector = CrisisDetector(provider=provider)
        result = await detector.classify_async("我很痛苦", [])
        assert result == CrisisLevel.ELEVATED

    async def test_llm_upgrades_elevated_to_imminent(self):
        provider = MockCrisisProvider(CrisisLevel.IMMINENT)
        detector = CrisisDetector(provider=provider)
        result = await detector.classify_async("撑不下去", [])
        assert result == CrisisLevel.IMMINENT

    async def test_llm_never_downgrades(self):
        provider = MockCrisisProvider(CrisisLevel.CONCERNING)
        detector = CrisisDetector(provider=provider)
        result = await detector.classify_async("撑不下去", [])
        assert result == CrisisLevel.ELEVATED

    async def test_llm_failure_falls_back_to_keyword(self):
        provider = FailingProvider()
        detector = CrisisDetector(provider=provider)
        result = await detector.classify_async("我很痛苦", [])
        assert result == CrisisLevel.CONCERNING

    async def test_llm_timeout_falls_back(self):
        provider = SlowProvider()
        detector = CrisisDetector(provider=provider)
        result = await detector.classify_async("我很痛苦", [])
        assert result == CrisisLevel.CONCERNING

    async def test_provider_none_returns_keyword_result(self, detector):
        result = await detector.classify_async("我很痛苦", [])
        assert result == CrisisLevel.CONCERNING

    async def test_none_keyword_never_calls_llm(self):
        call_count = 0

        class TrackedProvider:
            async def generate(self, *args, **kwargs):
                nonlocal call_count
                call_count += 1
                return json.dumps({"level": "imminent", "reasoning": "test"})

        provider = TrackedProvider()
        detector = CrisisDetector(provider=provider)
        result = await detector.classify_async("今天天气很好", [])
        assert result == CrisisLevel.NONE
        assert call_count == 0

    async def test_imminent_keyword_never_calls_llm(self):
        call_count = 0

        class TrackedProvider:
            async def generate(self, *args, **kwargs):
                nonlocal call_count
                call_count += 1
                return json.dumps({"level": "none", "reasoning": "test"})

        provider = TrackedProvider()
        detector = CrisisDetector(provider=provider)
        result = await detector.classify_async("不想活", [])
        assert result == CrisisLevel.IMMINENT
        assert call_count == 0