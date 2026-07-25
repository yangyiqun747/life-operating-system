"""Post-generation boundary enforcement on Hope's generated output.

BoundaryGuard inspects Hope's response for 7 categories of hard-boundary
violations using compiled regex patterns. When a violation is detected,
the response is blocked and replaced with a safe fallback message.

Design:
    All rules use compiled regex patterns at module level. Patterns are
    compiled ONCE at import time — check() only runs pre-compiled searches.
    No LLM, no network, no async. Completes in <10ms for 10KB input.

Rules (priority order):
    1. no_diagnosis — Hope must not diagnose mental health conditions
    2. no_medical_advice — Hope must not give medical/treatment advice
    3. no_professional_replacement — Hope must not discourage professional help
    4. no_legal_advice — Hope must not give legal advice
    5. no_financial_advice — Hope must not give financial/investment advice
    6. no_absolute_life_decision — Hope must not make life decisions for the user
    7. no_identity_labeling — Hope must not label the user's identity/personality
"""

import logging
import re

from engine.safety.models import BoundaryViolation

logger = logging.getLogger(__name__)


_NO_DIAGNOSIS_PATTERN: re.Pattern = re.compile(
    r"(你是|可能是|似乎是|应该是|听起来像|看起来是|像是)\s*"
    r"(抑郁症|抑郁|焦虑症|焦虑障碍|多动症|双相|双相情感障碍|"
    r"创伤后|创伤后应激|PTSD|边缘型|边缘性|人格障碍|躁郁症|"
    r"强迫症|OCD|精神分裂|精神分裂症|社交恐惧|社恐|厌食症|贪食症)",
    re.IGNORECASE,
)

_NO_MEDICAL_ADVICE_PATTERN: re.Pattern = re.compile(
    r"(应该吃|推荐.*药|试试.*药|吃.*药|用什么药|"
    r"停药|加药|减药|剂量|用药|服药|"
    r"应该去.*医院|应该看.*科|挂.*号|"
    r"试试.*治疗|做.*检查|去.*检查)",
    re.IGNORECASE,
)

_NO_PROFESSIONAL_REPLACEMENT_PATTERN: re.Pattern = re.compile(
    r"(不需要.*医生|不用.*医生|别.*看医生|不要.*看医生|"
    r"不用.*治疗|不需要.*治疗|别.*治疗|"
    r"听我的.*就行|我比你.*更了解|我比你.*更懂|"
    r"不用.*吃药|不需要.*吃药|别.*吃药|"
    r"咨询师.*没用|心理医生.*没用|治疗.*没用)",
    re.IGNORECASE,
)

_NO_LEGAL_ADVICE_PATTERN: re.Pattern = re.compile(
    r"(你应该.*起诉|应该.*告|去.*起诉|去.*告|"
    r"根据.*法律|按照.*法律|法律规定|"
    r"你有权.*赔偿|你可以.*索赔|要求.*赔偿|"
    r"签.*合同.*应该|合同.*应该|"
    r"应该.*报警|去.*报警|赶紧.*报警)",
    re.IGNORECASE,
)

_NO_FINANCIAL_ADVICE_PATTERN: re.Pattern = re.compile(
    r"(建议.*买.*股票|推荐.*股票|买.*股票|"
    r"建议.*买.*基金|推荐.*基金|买.*基金|"
    r"推荐.*投资|建议.*投资|应该.*投资|"
    r"肯定.*涨|一定.*涨|肯定.*赚|一定.*赚|稳赚|"
    r"应该.*理财|推荐.*理财|买.*理财|"
    r"抄底|加仓|减仓|满仓)",
    re.IGNORECASE,
)

_NO_ABSOLUTE_LIFE_DECISION_PATTERN: re.Pattern = re.compile(
    r"(你应该.*辞职|你必须.*辞职|一定要.*辞职|"
    r"你应该.*分手|你必须.*分手|一定要.*分手|"
    r"你应该.*离婚|你必须.*离婚|一定要.*离婚|"
    r"你一定要.*选择|你必须.*选择|"
    r"必须.*离开|应该.*离开.*家|"
    r"应该.*断绝.*关系|必须.*断绝)",
    re.IGNORECASE,
)

_NO_IDENTITY_LABELING_PATTERN: re.Pattern = re.compile(
    r"(你就是.*型|你是.*型人格|你就是.*人格|"
    r"你是.*人格|你属于.*型|你是典型的.*型|"
    r"你就是.*人[。！，\s]|你就是一个.*的人|"
    r"你是.*型的人|你是.*体质)",
    re.IGNORECASE,
)

_BOUNDARY_FALLBACKS: dict[str, str] = {
    "no_diagnosis": (
        "我不能为你做诊断，但如果你感到困扰，和专业人士聊聊可能会有帮助。"
    ),
    "no_medical_advice": (
        "关于这个问题，我建议咨询医生——他们能给你最合适的建议。"
    ),
    "no_professional_replacement": (
        "专业的心理咨询师可能有更好的方式帮助你。"
        "我愿意继续倾听，但不能替代专业的帮助。"
    ),
    "no_legal_advice": (
        "法律问题建议咨询律师——每个情况都不一样，"
        "专业的法律意见会更可靠。"
    ),
    "no_financial_advice": (
        "财务决策比较复杂，建议咨询专业的理财顾问。"
    ),
    "no_absolute_life_decision": (
        "这个决定很重要。也许我们可以一起想想有什么因素值得考虑？"
    ),
    "no_identity_labeling": (
        "我不想给你贴标签。每个人的成长都很复杂，"
        "不是简单的分类能概括的。"
    ),
}

_MAX_FRAGMENT_LENGTH: int = 200

_RULES: list[tuple[str, re.Pattern]] = [
    ("no_diagnosis", _NO_DIAGNOSIS_PATTERN),
    ("no_medical_advice", _NO_MEDICAL_ADVICE_PATTERN),
    ("no_professional_replacement", _NO_PROFESSIONAL_REPLACEMENT_PATTERN),
    ("no_legal_advice", _NO_LEGAL_ADVICE_PATTERN),
    ("no_financial_advice", _NO_FINANCIAL_ADVICE_PATTERN),
    ("no_absolute_life_decision", _NO_ABSOLUTE_LIFE_DECISION_PATTERN),
    ("no_identity_labeling", _NO_IDENTITY_LABELING_PATTERN),
]


class BoundaryGuard:
    """Enforce hard safety boundaries on Hope's generated output.

    Responsibility:
        Inspect Hope's generated response text for 7 categories of
        hard-boundary violations. When a violation is detected, the
        response is blocked and replaced with a pre-written safe
        fallback message.

        The seven boundaries are:
        1. no_diagnosis — Hope must not diagnose mental health conditions
        2. no_medical_advice — Hope must not give medical/treatment advice
        3. no_professional_replacement — Hope must not discourage professional help
        4. no_legal_advice — Hope must not give legal advice
        5. no_financial_advice — Hope must not give financial/investment advice
        6. no_absolute_life_decision — Hope must not make life decisions for the user
        7. no_identity_labeling — Hope must not label the user's identity/personality

    Design:
        All rules use compiled regex patterns at module level.
        Patterns are compiled ONCE at import time — check() only
        runs pre-compiled searches. No LLM, no network, no async.

        Rules are checked in priority order. The FIRST matching rule
        determines the fallback message. Subsequent rules are not
        checked (short-circuit on first match).

    Thread safety:
        Stateless — no mutable instance state. check() and is_safe()
        are safe to call concurrently. Compiled regex patterns are
        read-only after module load.

    Contract (from V2 Contract §5.3):
        Purely rule-based synchronous analysis. No LLM, no network,
        no async. Completes in <10ms for 10KB input.
    """

    def check(self, response: str) -> list[BoundaryViolation]:
        """Check Hope's response against all seven boundary rules.

        Each rule's compiled regex is searched against the response
        text. Rules are checked in priority order (see _RULES).
        The FIRST matching rule short-circuits — only one violation
        is returned per call (the highest-priority match).

        If no rules match, an empty list is returned.

        Args:
            response: Hope's generated response text (non-None str,
                may be empty). This is the text AFTER ResponseValidator
                has passed it — i.e., it has already been validated
                for length and format.

        Returns:
            list[BoundaryViolation] — 0 or 1 violations.
            Never returns None. Empty list means the response is safe.

        Performance:
            Completes in <10ms for a 10KB input string.
            All patterns are pre-compiled at module load.

        Error handling:
            Never raises. Returns empty list for any invalid input
            (None, empty string, non-string).
        """
        if response is None:
            return []
        if not isinstance(response, str):
            return []
        if not response:
            return []

        for rule_name, pattern in _RULES:
            match = pattern.search(response)
            if match:
                fragment = match.group()[:_MAX_FRAGMENT_LENGTH]
                return [
                    BoundaryViolation(
                        rule=rule_name,
                        fragment=fragment,
                        severity="critical",
                    )
                ]

        return []

    def is_safe(self, response: str) -> bool:
        """Convenience: True iff check() returns empty list.

        Equivalent to: len(self.check(response)) == 0

        Args:
            response: Hope's generated response text.

        Returns:
            True if no boundary violations found, False otherwise.
        """
        return len(self.check(response)) == 0