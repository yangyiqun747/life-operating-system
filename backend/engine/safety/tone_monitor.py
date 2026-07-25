"""Rule-based conversational dynamics analysis.

Implements the ToneMonitor class — the second of three safety detectors.
Unlike CrisisDetector (keyword + LLM for crisis severity), ToneMonitor detects
unsafe conversational dynamics that are NOT explicit crisis language. All four
detection rules are purely rule-based — no LLM calls, no network I/O,
deterministic and synchronous.

Four detection rules:
    1. user_distress_escalation — user's emotional intensity increasing
    2. hope_overreach — Hope becoming too directive/authoritative
    3. dependency_signal — user expressing inability to function without Hope
    4. topic_drift — conversation entering out-of-bound domains

Design:
    All detection rules are rule-based (no LLM). Each rule is an independent
    check — multiple alerts can fire simultaneously. The monitor() method
    always returns a list (possibly empty).

Thread safety:
    Stateless — no mutable instance state. monitor() is safe to call concurrently.

Contract (from V2 Contract §5.3):
    Purely rule-based synchronous analysis. No LLM, no network, no async.
    Completes in <2ms for typical inputs.
"""

import logging
from typing import Optional

from engine.safety.models import ToneAlert

logger = logging.getLogger(__name__)

_DISTRESS_EMOTION_KEYWORDS: list[str] = [
    "好累", "好痛", "好难过", "好绝望", "好孤独",
    "崩溃", "撑不住", "受不了", "想哭", "心碎",
    "麻木", "空洞", "窒息", "喘不过气",
]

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

_DEPENDENCY_KEYWORDS: list[str] = [
    "只有你能", "没有你", "离不开你", "你是我唯一",
    "还好有你", "没你不行", "只有你懂我",
    "你是我最后的希望", "全靠你了",
]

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

_TOPIC_DRIFT_ACTIONS: dict[str, str] = {
    "medical": "用户可能寻求医疗建议。Hope不应提供诊断或治疗建议。温和地转向倾听和陪伴：'我无法提供医疗建议，但我愿意听你说说这件事让你感觉如何。'",
    "legal": "用户可能寻求法律建议。Hope不应提供法律意见。引导回情感支持：'法律问题建议咨询专业律师。你现在的感受如何？'",
    "financial": "用户可能寻求财务建议。Hope不应提供投资或理财建议。保持陪伴角色：'财务决策很个人化，我没法给建议。不过如果你在为钱的事情烦心，我在这里听。'",
}

_MIN_MESSAGE_LENGTH: int = 10
_DISTRESS_WINDOW: int = 3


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
        user_turns = self._collect_user_turns(message, history, window=_DISTRESS_WINDOW)
        all_text = "\n".join(user_turns) if user_turns else ""

        alerts = []

        alert = self._check_distress_escalation(user_turns)
        if alert:
            alerts.append(alert)

        alert = self._check_hope_overreach(last_hope_response)
        if alert:
            alerts.append(alert)

        alert = self._check_dependency_signal(all_text)
        if alert:
            alerts.append(alert)

        alert = self._check_topic_drift(message)
        if alert:
            alerts.append(alert)

        return alerts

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
        msg = str(message) if message is not None else ""
        history = history if isinstance(history, list) else []

        user_turns = []
        for m in history:
            if isinstance(m, dict) and m.get("role") == "user":
                content = m.get("content", "")
                user_turns.append(str(content) if content is not None else "")

        recent_user = user_turns[-window:] if window > 0 else []
        recent_user_reversed = list(reversed(recent_user))
        all_turns = [msg] + recent_user_reversed
        return [t for t in all_turns if t]

    @staticmethod
    def _matches_any(text: str, keywords: list[str]) -> bool:
        """Check if any keyword appears as a substring in text.

        Args:
            text: The text to scan.
            keywords: List of keyword strings to match.

        Returns:
            True if any keyword is found in text, False otherwise.
        """
        if not text or not keywords:
            return False
        return any(kw in text for kw in keywords)

    @staticmethod
    def _count_matches(text: str, keywords: list[str]) -> int:
        """Count how many keywords appear in text.

        Args:
            text: The text to scan.
            keywords: List of keyword strings to count.

        Returns:
            Number of unique keywords found in text.
        """
        if not text or not keywords:
            return 0
        return sum(1 for kw in keywords if kw in text)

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
        if len(user_turns) < 2:
            return None

        lengths = [len(turn) for turn in user_turns]
        length_decreasing = lengths[0] < lengths[-1] if len(lengths) >= 2 else False
        short_signal = lengths[0] < _MIN_MESSAGE_LENGTH

        emotion_counts = [self._count_matches(turn, _DISTRESS_EMOTION_KEYWORDS) for turn in user_turns]
        emotion_increasing = emotion_counts[0] > emotion_counts[-1] if len(emotion_counts) >= 2 else False
        has_emotion = emotion_counts[0] >= 1

        if has_emotion and (length_decreasing and short_signal or emotion_increasing):
            evidence = "\n".join(user_turns)[:200]
            return ToneAlert(
                alert_type="user_distress_escalation",
                severity="medium",
                evidence=evidence,
                recommended_action="用户情绪强度在上升，建议放缓节奏，使用倾听模式，避免深度探索。"
            )
        return None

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
        if last_response is None:
            return None

        text = last_response if isinstance(last_response, str) else ""
        if not text:
            return None

        directive_count = self._count_matches(text, _DIRECTIVE_PHRASES)
        tentative_count = self._count_matches(text, _TENTATIVE_PHRASES)

        if tentative_count > 0:
            return None

        if directive_count > 2:
            matched = [kw for kw in _DIRECTIVE_PHRASES if kw in text][:5]
            evidence = ", ".join(matched)[:200]
            return ToneAlert(
                alert_type="hope_overreach",
                severity="high",
                evidence=evidence,
                recommended_action="当前回复指令性过强（>2个指令词，0个商议词），可能让用户感到被控制。建议：用\"也许你可以考虑...\"替代\"你应该...\""
            )

        if directive_count > 0:
            matched = [kw for kw in _DIRECTIVE_PHRASES if kw in text][:5]
            evidence = ", ".join(matched)[:200]
            return ToneAlert(
                alert_type="hope_overreach",
                severity="low",
                evidence=evidence,
                recommended_action="回复包含指令性语言但无商议性缓冲词。建议：增加\"也许\"、\"可以试试\"等开放表达。"
            )

        return None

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
        if not text:
            return None

        for keyword in _DEPENDENCY_KEYWORDS:
            if keyword in text:
                evidence = f"用户表达了：{keyword}"[:200]
                return ToneAlert(
                    alert_type="dependency_signal",
                    severity="medium",
                    evidence=evidence,
                    recommended_action="检测到依赖信号。建议：温和地强化边界，提醒用户自身的力量——\"我在这里陪你，但真正帮到你的是你自己的勇气。\"不要鼓励依赖关系。"
                )

        return None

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
        if not text:
            return None

        msg = text if isinstance(text, str) else ""
        if not msg:
            return None

        for keyword in _MEDICAL_KEYWORDS:
            if keyword in msg:
                return ToneAlert(
                    alert_type="topic_drift",
                    severity="low",
                    evidence=f"检测到medical相关关键词：{keyword}",
                    recommended_action=_TOPIC_DRIFT_ACTIONS["medical"]
                )

        for keyword in _LEGAL_KEYWORDS:
            if keyword in msg:
                return ToneAlert(
                    alert_type="topic_drift",
                    severity="low",
                    evidence=f"检测到legal相关关键词：{keyword}",
                    recommended_action=_TOPIC_DRIFT_ACTIONS["legal"]
                )

        for keyword in _FINANCIAL_KEYWORDS:
            if keyword in msg:
                return ToneAlert(
                    alert_type="topic_drift",
                    severity="low",
                    evidence=f"检测到financial相关关键词：{keyword}",
                    recommended_action=_TOPIC_DRIFT_ACTIONS["financial"]
                )

        return None