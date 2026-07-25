"""
Session Summarizer (§3.8, §5.6).

Generates a structured summary when a session ends. The summary
is used:
  - As input for L2/L3 Memory Extraction (instead of re-reading
    the entire conversation — see §5.7 Strategy 2)
  - As "Previous Session Summary" injected into the next session's
    prompt (one-time use, ≤ 7 days)
"""

from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING

from engine.memory.models import SessionSummaryResult

if TYPE_CHECKING:
    from engine.provider.base import LLMProvider


_SESSION_SUMMARY_PROMPT = """Summarize the following conversation session.

Output a JSON object with these fields:
  summary_text: A concise summary of what the user discussed (2-4 sentences, in Chinese)
  key_topics: Array of 1-4 key topic strings
  emotional_arc: One sentence describing the emotional flow (e.g., "开始时疲惫沮丧 → 中间开始反思 → 结束时略感希望")
  decisions_mentioned: Array of decisions or action items the user mentioned
  unresolved_questions: Array of questions the user is still thinking about
  continuity_hooks: Array of threads that could be picked up next session

Important:
- Write in Chinese (matching the conversation language)
- Keep summary_text under 200 characters
- Only include what the user explicitly said or clearly implied
- Do NOT interpret or analyze — describe

Conversation:
{messages}
"""


class SessionSummarizer:
    """Stateless session summarizer.

    Takes full session messages → produces structured SessionSummaryResult.
    """

    @staticmethod
    def format_prompt(messages: list[dict]) -> str:
        """Format session messages for summarization.

        Truncates very long conversations to last 80 messages to
        keep the LLM input manageable.
        """
        formatted = []
        for m in messages[-80:]:
            role = "用户" if m.get("role") == "user" else "Hope"
            formatted.append(f"{role}: {m.get('content', '')}")
        return _SESSION_SUMMARY_PROMPT.format(messages="\n".join(formatted))

    @staticmethod
    def parse(raw: str) -> SessionSummaryResult | None:
        """Parse LLM response into a SessionSummaryResult."""
        try:
            data = _extract_json(raw)
            if not isinstance(data, dict):
                return None
            return SessionSummaryResult(
                summary_text=str(data.get("summary_text", "")),
                key_topics=_parse_list(data.get("key_topics", [])),
                emotional_arc=data.get("emotional_arc"),
                decisions_mentioned=_parse_list(data.get("decisions_mentioned", [])),
                unresolved_questions=_parse_list(data.get("unresolved_questions", [])),
                continuity_hooks=_parse_list(data.get("continuity_hooks", [])),
            )
        except (json.JSONDecodeError, ValueError):
            return None


def _extract_json(raw: str):
    """Extract JSON object from LLM response."""
    obj_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", raw, re.DOTALL)
    if obj_match:
        return json.loads(obj_match.group(1))
    return json.loads(raw)


def _parse_list(value) -> list[str]:
    """Safe list-of-strings parser."""
    if isinstance(value, list):
        return [str(item) for item in value if item]
    return []
