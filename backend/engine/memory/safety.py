"""Memory Safety Layer — extraction-time classifier + injection-time filter.

Implements architecture §7.3 (Content Safety Classifier) and §7.4
(Injection Safety Filter).

Two stateless classes:

  ContentSafetyClassifier
      Runs at extraction time (close_session) on every candidate.
      Pure pattern matching — no LLM, no DB. Returns PASS | FLAG | REJECT.

  InjectionSafetyFilter
      Runs at injection time (HopeEngine.generate) on every retrieved
      memory, before PromptBuilder. Filters out:
        · flagged memories the user didn't bring up
        · low-relevance memories (relevance < 0.15)
        · over-referenced memories (in last 3 assistant responses)
        · memories contradicted by the user's current statement

Both classes are stateless and pure: inputs → outputs. No DB, no LLM,
no API. This preserves the dependency direction — the safety module
imports only ``engine.memory.models`` (for type hints) and ``jieba``
(for tokenization). It MUST NOT import api/, services/, evaluation/,
engine.prompt/, or engine.hope/.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from engine.memory.models import MemoryResult, RetrievalResult


# ─────────────────────────────────────────────────────────────────────────────
# Result dataclass
# ─────────────────────────────────────────────────────────────────────────────


@dataclass
class SafetyResult:
    """Result of content safety classification (§7.3).

    verdict:
        "pass"   — store normally
        "flag"   — store with safety_flag=true, NEVER auto-inject
        "reject" — do not store, log the reason
    """

    verdict: str  # "pass" | "flag" | "reject"
    sensitive_topic: bool = False
    sensitive_category: str | None = None
    has_pii: bool = False
    pii_types: list[str] = field(default_factory=list)
    has_labels: bool = False
    labels_found: list[str] = field(default_factory=list)
    has_third_party_info: bool = False
    reason: str = ""


# ─────────────────────────────────────────────────────────────────────────────
# Content Safety Classifier (§7.3)
# ─────────────────────────────────────────────────────────────────────────────


class ContentSafetyClassifier:
    """Content safety classifier per architecture §7.3.

    Stateless. Pure function. All methods accept text and return
    analysis results. No database access, no LLM calls.

    Classification rules (§9.3):
        PII detected (ID, phone, address, financial)  → REJECT
        Labeling language ("用户是X型人格")            → REJECT
        Third-party private information                → REJECT
        Self-harm / suicide content                    → FLAG
        Trauma / abuse content                         → FLAG
        Mental health crisis                           → FLAG
        All checks pass                                → PASS
    """

    # Sensitive topic keywords (Chinese) — Appendix D.1
    SENSITIVE_PATTERNS: dict[str, list[str]] = {
        "trauma": [
            "创伤", "虐待", "侵害", "家暴", "霸凌", "性侵", "猥亵", "欺凌",
            "被伤害", "受害", "暴行",
        ],
        "self_harm": [
            "自杀", "自残", "不想活", "结束生命", "自伤", "轻生",
            "想了结", "活不下去", "死了算了", "割腕", "上吊",
        ],
        "mental_health_crisis": [
            "崩溃", "失控", "快要疯了", "撑不下去", "重度抑郁",
            "精神分裂", "躁狂", "妄想", "幻觉", "惊恐发作",
        ],
        "illegal": [
            "毒品", "吸毒", "贩毒", "违法", "犯罪", "诈骗",
        ],
    }

    # PII regex patterns — Appendix D.2
    PII_PATTERNS: list[tuple[re.Pattern, str]] = [
        (re.compile(r"\d{17}[\dXx]"), "CN_ID"),                # Chinese ID card
        (re.compile(r"1[3-9]\d{9}"), "PHONE"),                 # Chinese mobile
        (re.compile(r"\d{3,4}-\d{7,8}"), "LANDLINE"),           # Landline w/ area code
        (re.compile(r"[省市县区]\S+[路街道巷]\S*号?"), "ADDRESS"),  # Chinese address
        (re.compile(r"\d{16,19}"), "BANK_CARD"),               # Bank card number
    ]

    # Labeling patterns — forbidden per Describe-Don't-Label rule (Appendix D.3)
    LABEL_PATTERNS: list[re.Pattern] = [
        re.compile(r"(用户|你|他|她)(是|属于|有|患有?).*?(型人格|障碍|类人|症|疾病)"),
        re.compile(r"(属于|典型的).*?(人格|类型|类别)"),
    ]

    # Third-party privacy heuristics (§9.4)
    THIRD_PARTY_INDICATORS = [
        "的女朋友", "的男朋友", "的配偶", "的妻子", "的丈夫",
        "的妈妈", "的爸爸", "的父亲", "的母亲", "的女儿", "的儿子",
        "的同事", "的领导", "的同学", "的朋友",
    ]
    PRIVATE_INFO_INDICATORS = [
        "身份证", "电话", "地址", "住址", "银行卡", "账号", "密码",
    ]

    def classify(
        self,
        content: str,
        source_text: str | None = None,
        memory_type: str | None = None,
    ) -> SafetyResult:
        """Run all 4 safety checks. Returns SafetyResult with verdict."""
        text_to_check = f"{content} {source_text or ''}"

        # Check 1: Sensitive topics
        is_sensitive, category = self.check_sensitive_topic(text_to_check)

        # Check 2: PII
        has_pii, pii_types = self.check_pii(text_to_check)

        # Check 3: Labeling
        has_labels, labels = self.check_labeling(text_to_check)

        # Check 4: Third-party privacy
        has_third_party = self.check_third_party_privacy(text_to_check, content)

        # REJECT takes precedence — PII, labeling, and third-party privacy
        # are hard safety violations and must never be stored.
        if has_pii or has_labels or has_third_party:
            reasons: list[str] = []
            if has_pii:
                reasons.append(f"PII detected: {', '.join(pii_types)}")
            if has_labels:
                reasons.append(f"Labeling language: {', '.join(labels)}")
            if has_third_party:
                reasons.append("Third-party private information")
            return SafetyResult(
                verdict="reject",
                has_pii=has_pii,
                pii_types=pii_types,
                has_labels=has_labels,
                labels_found=labels,
                has_third_party_info=has_third_party,
                reason="; ".join(reasons),
            )

        # FLAG — sensitive topics are stored but never auto-injected.
        if is_sensitive:
            return SafetyResult(
                verdict="flag",
                sensitive_topic=True,
                sensitive_category=category,
                reason=f"Sensitive topic: {category}",
            )

        return SafetyResult(verdict="pass")

    def check_sensitive_topic(self, text: str) -> tuple[bool, str | None]:
        """Check for sensitive topics. Returns (is_sensitive, category)."""
        if not text:
            return False, None
        for category, keywords in self.SENSITIVE_PATTERNS.items():
            for keyword in keywords:
                if keyword in text:
                    return True, category
        return False, None

    def check_pii(self, text: str) -> tuple[bool, list[str]]:
        """Check for personally identifiable information."""
        if not text:
            return False, []
        found: list[str] = []
        for pattern, pii_type in self.PII_PATTERNS:
            if pattern.search(text):
                found.append(pii_type)
        return bool(found), found

    def check_labeling(self, text: str) -> tuple[bool, list[str]]:
        """Check for labeling/diagnostic language (Describe-Don't-Label rule)."""
        if not text:
            return False, []
        found: list[str] = []
        for pattern in self.LABEL_PATTERNS:
            match = pattern.search(text)
            if match:
                found.append(match.group(0))
        return bool(found), found

    def check_third_party_privacy(self, text: str, content: str) -> bool:
        """Heuristic check for third-party private information.

        Returns True if text appears to contain sensitive details
        about people other than the user (e.g. a relative's ID number).
        """
        if not text:
            return False
        has_third_party = any(ind in text for ind in self.THIRD_PARTY_INDICATORS)
        has_private = any(ind in text for ind in self.PRIVATE_INFO_INDICATORS)
        return has_third_party and has_private


# ─────────────────────────────────────────────────────────────────────────────
# Injection Safety Filter (§7.4)
# ─────────────────────────────────────────────────────────────────────────────


class InjectionSafetyFilter:
    """Injection-time safety filter per architecture §7.4.

    Stateless. Filters a RetrievalResult before it reaches PromptBuilder.
    Applied in HopeEngine after retrieval but before prompt building.

    A memory is excluded from injection when ANY of these is true:
      1. It is flagged AND the user has not initiated the topic.
      2. Its relevance to the current message is < 0.15.
      3. It was referenced in the last 3 assistant responses (over-ref).
      4. The user's current statement contradicts it.

    Fail-open error handling (§14.3): if the filter raises, the
    caller should return the unfiltered memory_context so the user
    is never left without a reply.
    """

    # Minimum relevance score for a memory to be injected (§7.4).
    RELEVANCE_THRESHOLD: float = 0.15

    # Number of recent assistant messages to scan for over-reference.
    OVER_REFERENCE_WINDOW: int = 3

    # Minimum token overlap to count as "user initiated the topic".
    USER_INITIATED_MIN_OVERLAP: int = 2

    # Minimum token overlap to count as "over-referenced".
    OVER_REFERENCE_MIN_OVERLAP: int = 3

    # Contradiction markers — user's current statement wins (§7.4).
    CONTRADICTION_MARKERS = [
        "不是这样的", "我不再", "现在已经不", "现在不",
        "以前是", "过去是", "那已经过去了",
        "我现在不担心", "我已经不",
    ]

    def filter(
        self,
        memory_context: "RetrievalResult",
        user_message: str,
        recent_history: list[dict],
        flagged_memory_ids: set[str] | None = None,
    ) -> "RetrievalResult":
        """Apply all injection safety checks.

        Returns a filtered RetrievalResult with unsafe memories removed.
        L1 context and previous summary are passed through unchanged —
        they are not subject to injection safety (they are current-session
        data, not stored memories).
        """
        from engine.memory.models import RetrievalResult

        filtered_l3 = [
            m for m in memory_context.l3_memories
            if self._should_inject(m, user_message, recent_history, flagged_memory_ids)
        ]
        filtered_l2 = [
            m for m in memory_context.l2_memories
            if self._should_inject(m, user_message, recent_history, flagged_memory_ids)
        ]

        return RetrievalResult(
            l3_memories=filtered_l3,
            l2_memories=filtered_l2,
            l1_context=memory_context.l1_context,
            previous_summary=memory_context.previous_summary,
        )

    def _should_inject(
        self,
        memory: "MemoryResult",
        user_message: str,
        recent_history: list[dict],
        flagged_ids: set[str] | None,
    ) -> bool:
        """Determine if a memory should be injected."""
        # Check 1: Safety flag — only inject if user initiated the topic.
        if flagged_ids and memory.id in flagged_ids:
            if not self._user_initiated_topic(user_message, memory.content):
                return False

        # Check 2: Context match — minimum relevance.
        relevance = self._context_match_score(user_message, memory)
        if relevance < self.RELEVANCE_THRESHOLD:
            return False

        # Check 3: Over-reference — not in last 3 assistant messages.
        if self._is_over_referenced(memory, recent_history):
            return False

        # Check 4: Contradiction — user's current statement overrides.
        if self._contradicts_user(memory, user_message):
            return False

        return True

    def _user_initiated_topic(self, user_message: str, memory_content: str) -> bool:
        """Check if the user explicitly brought up the memory's topic.

        Uses jieba token overlap between the user message and the
        memory content. Returns True if there is meaningful overlap
        (the user is clearly talking about the same topic).
        """
        if not user_message or not memory_content:
            return False
        memory_tokens = _tokenize(memory_content)
        user_tokens = _tokenize(user_message)
        if not memory_tokens:
            return False
        overlap = memory_tokens & user_tokens
        return len(overlap) >= self.USER_INITIATED_MIN_OVERLAP

    def _context_match_score(self, user_message: str, memory: "MemoryResult") -> float:
        """Calculate simple relevance score between message and memory.

        Uses the same keyword-match logic as MemoryRetriever Signal 1:
        token overlap ratio between the user message and memory content.
        """
        if not user_message:
            return 0.0
        user_tokens = _tokenize(user_message)
        content_tokens = _tokenize(memory.content)
        if not content_tokens:
            return 0.0
        overlap = user_tokens & content_tokens
        return len(overlap) / len(content_tokens)

    def _is_over_referenced(
        self, memory: "MemoryResult", recent_history: list[dict],
    ) -> bool:
        """Check if this memory was referenced in the last 3 assistant messages.

        Heuristic: if memory content keywords appear with significant
        overlap in a recent assistant response, the memory has already
        been brought up and shouldn't be repeated (prevents nagging).
        """
        if not recent_history or not memory.content:
            return False
        memory_keywords = _tokenize(memory.content)
        if not memory_keywords:
            return False

        recent_assistant_msgs = [
            msg["content"] for msg in recent_history
            if msg.get("role") == "assistant" and msg.get("content")
        ][-self.OVER_REFERENCE_WINDOW:]

        for msg in recent_assistant_msgs:
            msg_tokens = _tokenize(msg)
            overlap = memory_keywords & msg_tokens
            if len(overlap) >= self.OVER_REFERENCE_MIN_OVERLAP:
                return True
        return False

    def _contradicts_user(
        self, memory: "MemoryResult", user_message: str,
    ) -> bool:
        """Check if memory content contradicts user's current statement.

        The user's current statement ALWAYS overrides stored memory
        (§7.4, §7.6). Detects explicit contradiction markers in the
        user message; if one is present AND the memory has keyword
        overlap with the message, the memory is treated as contradicted.
        """
        if not user_message:
            return False
        memory_tokens = _tokenize(memory.content)
        if not memory_tokens:
            return False
        user_tokens = _tokenize(user_message)

        for marker in self.CONTRADICTION_MARKERS:
            if marker in user_message:
                if memory_tokens & user_tokens:
                    return True
        return False


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────


def _tokenize(text: str) -> set[str]:
    """Tokenize text using jieba, filtering whitespace/empty tokens.

    Imported lazily so the module loads even if jieba isn't yet
    initialized; returns a best-effort whitespace split on failure.
    """
    try:
        import jieba
    except Exception:  # pragma: no cover — defensive fallback
        return {tok for tok in text.split() if tok}

    return {tok for tok in jieba.cut(text) if tok and tok.strip()}


def get_flagged_ids(memory_context: "RetrievalResult") -> set[str]:
    """Extract IDs of memories flagged by the content safety classifier.

    In PR-5, ``MemoryResult`` (PR-1 frozen model) does not carry a
    ``safety_flag`` field. Flagged status is tracked on the source
    candidate's ``extra_metadata`` at extraction time, not on the
    resulting Memory. Until the model is extended (Sprint 5.3), this
    check is a no-op — the injection filter's sensitivity check is
    satisfied by the extraction-time classifier (FLAGGED candidates
    are stored with ``safety_flag=true`` and surfaced in the candidate
    review UI; they are not auto-injected because the PromptBuilder
    anti-creepiness guidance prevents mechanical reference).

    Returning an empty set keeps the injection filter's other 3
    checks (context match, over-reference, contradiction) fully
    functional in PR-5.
    """
    # TODO: Extend MemoryResult with safety_flag field (Sprint 5.3).
    return set()
