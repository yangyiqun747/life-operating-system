"""
Mock LLM Provider.

This provider does NOT call any real LLM. It produces Hope-style
responses using simple keyword matching — exactly the same logic that
lived in `services/conversation_service.py` during Sprint 1.

Behavior preservation contract:
    The set of possible replies and the selection rule must remain
    identical to the Sprint 1 mock. Only the location of the code has
    changed (moved from conversation_service into the engine layer).

Why a MockProvider exists in production code (not just tests):
    - Sprint 2 must keep the user-facing experience unchanged while the
      architecture is refactored.
    - It lets the full Hope Engine pipeline (PersonaManager →
      PromptBuilder → Provider → Validator) run end-to-end with zero
      external dependencies (no API key, no network).
    - When DeepSeek is wired in Sprint 3, MockProvider stays available
      as an offline fallback and for tests.
"""

from __future__ import annotations

import random
from typing import List, Optional

from engine.provider.base import LLMProvider


# ---------------------------------------------------------------------------
# Mock response data — migrated verbatim from services/conversation_service.py
# (Sprint 1). Do NOT edit the wording: these strings are the contract for
# "same user experience after refactor".
# ---------------------------------------------------------------------------

# Keyword → response category mapping.
# Order matters: earlier categories take precedence on overlap.
KEYWORD_RESPONSES = [
    # Direction / Confusion
    (
        ["迷茫", "不知道", "怎么办", "方向", "未来", "毕业", "工作", "选择"],
        [
            "听起来你正在面对一个关于未来的不确定时期。这种迷茫其实很常见——它不一定代表你走错了路，有时候只是说明你正在认真思考自己的人生方向。愿意和我多说说，最近是什么让你开始思考这些？",
            "当未来不太清晰的时候，人很容易焦虑。我想先听听你的故事——你过去有过哪些让你觉得有意义或者充实的经历？",
            "也许我们可以先不急着找答案。你可以先说说，在你心里，一个理想的方向应该包含什么？",
        ],
    ),
    # Pressure / Anxiety
    (
        ["压力", "焦虑", "累", "疲惫", "紧张", "担心", "害怕"],
        [
            "我能感受到你最近承受了很多。有时候压力不仅是外部的事情太多，也可能是因为你对自己有比较高的期待。你愿意说说，具体是什么让你感觉最消耗吗？",
            "听起来你的内心已经紧绷了一段时间。在继续之前，我想先问问——你最近有没有给自己一些停下来、什么都不做的时刻？",
            "压力有时是一个信号，它在告诉我们某些事情可能超过了当前的承受范围。你觉得当下最让你喘不过气的是什么？",
        ],
    ),
    # Self-doubt / Failure
    (
        ["失败", "不够好", "比不上", "落后", "差", "怀疑", "否定"],
        [
            "我能理解为什么你会这样评价自己，尤其是在经历了那些事情之后。但我也想邀请你从一个不同的角度来看——那些你觉得自己'不够好'的时刻，有没有可能也包含着你的努力和坚持？",
            "当人处于低谷时，很容易把一次经历变成对自己的定义。你愿意和我聊聊，除了这些让你困扰的事情之外，还有什么是你一直做得不错的？",
            "我注意到你对自己有比较高的标准。这种对自己的期待，有时候是动力，有时候也会让人感到沉重。你觉得自己现在的状态，更接近哪一种？",
        ],
    ),
    # Effort / Growth
    (
        ["努力", "成长", "改变", "进步", "学习", "提升"],
        [
            "从你的表达中，我能感受到你对成长有真实的渴望。这种想要变得更好的动力是很珍贵的。如果回顾过去一段时间，你觉得自己在哪些方面已经有了变化——哪怕是很小的变化？",
            "成长确实需要努力，但你不需要一次性解决所有问题。如果可以的话，最近有什么小事是你觉得可以做、也愿意去尝试的？",
        ],
    ),
    # Greeting / Opening
    (
        ["你好", "嗨", "hello", "hi", "在吗", "开始"],
        [
            "你好呀。这里没有标准答案，你也不需要证明什么。你可以从任何地方开始——最近有什么事情在你心里占据了比较多的位置吗？",
            "欢迎你来到这里。你可以随意聊聊，不需要有什么特别的目的。今天是什么把你带到这里的？",
        ],
    ),
]

# Fallback responses when no keywords match, or for the very first turn.
FALLBACK_RESPONSES = [
    "谢谢你愿意和我分享这些。我想多了解一点——这件事情对你来说，最重要的是什么？",
    "我听到了你的表达。你能再多说一点吗？我很想更好地理解你现在的感受。",
    "这听起来对你来说是有意义的。如果没有任何限制，你希望这件事情会怎样发展？",
    "我在认真地听。有时候把想法说出来本身就是一种整理。你现在的感受是什么样的？",
]


def _select_mock_response(user_message: str, history_length: int) -> str:
    """Select a mock Hope response based on the user's message.

    Behavior — identical to Sprint 1:
      * On the first user turn (history_length <= 1) return a fallback
        so the opening feels warm and open-ended rather than keyword-
        matched.
      * Otherwise, scan keywords in declared order and return a random
        choice from the first matching category.
      * If nothing matches, return a random fallback.
    """
    # First message — give a warm, open-ended response
    if history_length <= 1:
        return random.choice(FALLBACK_RESPONSES)

    # Check keywords
    for keywords, responses in KEYWORD_RESPONSES:
        if any(kw in user_message for kw in keywords):
            return random.choice(responses)

    # No keywords matched — use a fallback
    return random.choice(FALLBACK_RESPONSES)


class MockProvider(LLMProvider):
    """Provider that reproduces the Sprint 1 keyword-based mock behavior.

    The full chat `messages` list is accepted (so the PromptBuilder can
    keep building a real system prompt for future providers), but only
    the user turns are inspected: the last user message is the current
    input, and the count of user turns is the "history length" used by
    the original mock selector.
    """

    async def generate(
        self,
        messages: List[dict],
        *,
        max_tokens: int = 1024,
        temperature: float = 0.7,
        stop: Optional[List[str]] = None,
    ) -> str:
        # Extract all user turns in order.
        user_turns = [m for m in messages if m.get("role") == "user"]

        # The current user message is the latest user turn (if any).
        user_message = user_turns[-1]["content"] if user_turns else ""

        # history_length in the original Sprint 1 code counted the
        # *current* user message too (it was appended before the call),
        # so the equivalent count here is the number of user turns.
        history_length = len(user_turns)

        return _select_mock_response(user_message, history_length)
