"""
Memory Extractor — L1 / L2 / L3 extraction via LLM (§3.3, §5.6).

- L1 Context: real-time, called after each user message (lightweight)
- L2 Temporary: session-end extraction from L1 + Session Summary
- L3 Core candidate: session-end extraction from L1 + L2 + existing L3

None of these methods persist data — they only produce domain objects.
The caller (MemoryService) handles persistence.
"""

from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING

from engine.memory.models import ExtractionCandidate

if TYPE_CHECKING:
    from engine.provider.base import LLMProvider


# ── L1 Context Extraction Prompt (§3.3) ────────────────────────
_L1_EXTRACTION_PROMPT = """Extract key facts from the current conversation so far.
Focus only on what the user has explicitly said about:
- Their current situation
- Their feelings about it
- Specific people, events, or decisions mentioned

Keep each fact brief (one sentence).
Do NOT interpret or infer — only extract what was said.

Output as JSON array of strings:
["fact 1", "fact 2", ...]

Current conversation:
{messages}
"""

# ── L2 Temporary Extraction Prompt (§3.3) ──────────────────────
_L2_EXTRACTION_PROMPT = """Review the user's conversation context from this session.

Identify information that may be relevant in the NEXT 7-30 days:
- Current life situation (job search, relationship stage, etc.)
- Recent emotional trends (not single-session emotions)
- Short-term goals or decisions the user is facing
- Repeated themes across this session's messages

Exclude:
- One-time events that won't affect future conversations
- General small talk
- Information the user explicitly asked not to remember

For each item, output a JSON object with:
  content: concise description (one sentence, in Chinese)
  memory_type: one of [identity, value, situation, concern, goal, event, relationship, pattern, growth]
  importance: 0.0-1.0 score
  confidence: 0.0-1.0 score (how certain are you?)
  source_text: the user's original words (if available)
  reason: why this might matter in future conversations
  proposed_tier: "temporary"

Output as JSON array of objects. If nothing worth keeping, output empty array [].

Session Context:
{session_context}

Existing Temporary Memories (avoid duplicates):
{existing_l2}
"""

# ── L3 Core Candidate Extraction Prompt (§3.3) ─────────────────
_L3_EXTRACTION_PROMPT = """Analyze the user's conversation and identify information
that may have LONG-TERM value for understanding this person.

Input includes:
1. Current session context (L1)
2. Recent temporary memories (L2, from past 30 days)
3. Existing core memories (L3, for comparison — do NOT duplicate)

Return ONLY:
- New memories not yet covered by existing Core Memories
- Updates to existing Core Memories (deeper detail, changed perspective)
- Merges of similar Temporary Memories into a Core Memory

For each candidate, output a JSON object with:
  content: concise description (one sentence, in Chinese)
  memory_type: one of [identity, value, situation, concern, goal, event, relationship, pattern, growth]
  importance: 0.0-1.0 score
  confidence: 0.0-1.0 score
  source_text: the user's original words (if available)
  reason: why this has long-term value
  proposed_tier: "core"

Output as JSON array of objects. If nothing worth keeping permanently, output empty array [].

Current Session Context:
{session_context}

Existing Temporary Memories (L2):
{existing_l2}

Existing Core Memories (L3 — do NOT duplicate):
{existing_l3}
"""


class MemoryExtractor:
    """Stateless memory extractor.

    Each method takes content + LLM provider, returns structured results.
    Does NOT persist — that's the MemoryService's job.
    """

    # ── L1 Context Extraction ───────────────────────────────────

    @staticmethod
    def format_l1_prompt(messages: list[dict]) -> str:
        """Format recent messages for L1 extraction."""
        formatted = []
        for m in messages[-10:]:  # Last 10 messages
            role = "用户" if m.get("role") == "user" else "Hope"
            formatted.append(f"{role}: {m.get('content', '')}")
        return _L1_EXTRACTION_PROMPT.format(
            messages="\n".join(formatted),
        )

    @staticmethod
    def parse_l1_response(raw: str) -> list[str]:
        """Parse the LLM response into a list of context strings."""
        return _parse_string_array(raw)

    # ── L2 Temporary Extraction ─────────────────────────────────

    @staticmethod
    def format_l2_prompt(
        session_context: list[str],
        existing_l2: list[str] | None = None,
    ) -> str:
        """Format L2 extraction prompt."""
        return _L2_EXTRACTION_PROMPT.format(
            session_context="\n".join(f"- {c}" for c in session_context),
            existing_l2="\n".join(f"- {m}" for m in (existing_l2 or [])) or "(none)",
        )

    @staticmethod
    def parse_l2_response(raw: str) -> list[ExtractionCandidate]:
        """Parse the LLM response into L2 candidates."""
        return _parse_candidates(raw)

    # ── L3 Core Candidate Extraction ────────────────────────────

    @staticmethod
    def format_l3_prompt(
        session_context: list[str],
        existing_l2: list[str] | None = None,
        existing_l3: list[str] | None = None,
    ) -> str:
        """Format L3 extraction prompt."""
        return _L3_EXTRACTION_PROMPT.format(
            session_context="\n".join(f"- {c}" for c in session_context),
            existing_l2="\n".join(f"- {m}" for m in (existing_l2 or [])) or "(none)",
            existing_l3="\n".join(f"- {m}" for m in (existing_l3 or [])) or "(none)",
        )

    @staticmethod
    def parse_l3_response(raw: str) -> list[ExtractionCandidate]:
        """Parse the LLM response into L3 candidates."""
        return _parse_candidates(raw)


# ── Parsing helpers ──────────────────────────────────────────────


def _parse_string_array(raw: str) -> list[str]:
    """Parse LLM response as JSON array of strings. Robust fallback."""
    try:
        data = _extract_json(raw)
        if isinstance(data, list):
            return [str(item) for item in data if item]
    except (json.JSONDecodeError, ValueError):
        pass
    return []


def _parse_candidates(raw: str) -> list[ExtractionCandidate]:
    """Parse LLM response as JSON array of candidate objects."""
    try:
        data = _extract_json(raw)
        if isinstance(data, list):
            candidates = []
            for item in data:
                if not isinstance(item, dict):
                    continue
                candidates.append(ExtractionCandidate(
                    content=str(item.get("content", "")),
                    memory_type=str(item.get("memory_type", "situation")),
                    importance=float(item.get("importance", 0.5)),
                    confidence=float(item.get("confidence", 0.5)),
                    source_text=item.get("source_text"),
                    reason=item.get("reason"),
                    proposed_tier=str(item.get("proposed_tier", "temporary")),
                ))
            return candidates
    except (json.JSONDecodeError, ValueError):
        pass
    return []


def _extract_json(raw: str):
    """Extract JSON from LLM response (may be wrapped in markdown code blocks)."""
    # Try to find JSON array in markdown code block
    code_match = re.search(r"```(?:json)?\s*(\[.*?\])\s*```", raw, re.DOTALL)
    if code_match:
        return json.loads(code_match.group(1))
    # Try raw parse
    return json.loads(raw)
