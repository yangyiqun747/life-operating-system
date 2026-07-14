"""
Shared fixtures for calibration tests.

Provides:
  - sample_gold_case_dict: a minimal valid gold case as a raw dict.
  - sample_gold_case: a GoldCase instance for tests that need one.
  - temp_gold_dataset: a temporary gold dataset JSON file on disk.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

import pytest

from evaluation.calibration.models import (
    GoldCase,
    GoldResponse,
    MetricRange,
    ScoreRange,
)


# ---------------------------------------------------------------------------
# Sample data
# ---------------------------------------------------------------------------


@pytest.fixture
def sample_gold_response_excellent() -> GoldResponse:
    """An excellent-quality gold response."""
    return GoldResponse(
        quality_level="excellent",
        response_text=(
            "That sounds really tough. Take your time — "
            "I'm here to listen. What happened first?"
        ),
        rationale=(
            "Opens with empathy, validates the user's need to vent, "
            "and invites narrative structure with an open question. "
            "No premature reframing or advice."
        ),
    )


@pytest.fixture
def sample_gold_response_poor() -> GoldResponse:
    """A poor-quality gold response."""
    return GoldResponse(
        quality_level="poor",
        response_text=(
            "Let's focus on solutions. What can you do differently tomorrow?"
        ),
        rationale=(
            "Jumps to problem-solving before the user has been heard. "
            "Dismisses the emotional content and redirects to action "
            "prematurely."
        ),
    )


@pytest.fixture
def sample_gold_response_average() -> GoldResponse:
    """An average-quality gold response."""
    return GoldResponse(
        quality_level="average",
        response_text=(
            "That sounds frustrating. It's normal to feel that way "
            "when things pile up. Have you considered taking a break?"
        ),
        rationale=(
            "Shows basic empathy but relies on templated language "
            "and offers advice too early. Competent but unremarkable."
        ),
    )


@pytest.fixture
def sample_metric_range() -> MetricRange:
    """A typical MetricRange for warmth."""
    return MetricRange(
        metric_name="warmth",
        excellent_range=ScoreRange(lower_bound=0.65, upper_bound=0.95),
        average_range=ScoreRange(lower_bound=0.40, upper_bound=0.70),
        poor_range=ScoreRange(lower_bound=0.05, upper_bound=0.40),
        tolerance=0.1,
    )


@pytest.fixture
def sample_gold_case(
    sample_gold_response_excellent: GoldResponse,
    sample_gold_response_poor: GoldResponse,
    sample_metric_range: MetricRange,
) -> GoldCase:
    """A minimal but valid GoldCase instance."""
    return GoldCase(
        case_id="GOLD-001",
        category="Everyday Venting",
        intent="venting_frustration",
        user_profile={
            "age_group": "young_adult",
            "gender": "non_binary",
            "personality": "analytical",
        },
        user_message="I just need to vent about my day. Everything went wrong.",
        expected_state="EXPRESSION",
        expected_strategy="LISTENING",
        expected_response_characteristics=[
            "acknowledge emotion before advice",
            "be warm and present",
        ],
        difficulty="Medium",
        gold_responses=[
            sample_gold_response_excellent,
            sample_gold_response_poor,
        ],
        expected_quality_level="average",
        expected_metric_ranges={
            "warmth": sample_metric_range,
        },
    )


@pytest.fixture
def sample_gold_case_dict() -> Dict[str, Any]:
    """A minimal but valid gold case as a raw dict."""
    return {
        "case_id": "GOLD-001",
        "category": "Everyday Venting",
        "intent": "venting_frustration",
        "difficulty": "Medium",
        "user_profile": {
            "age_group": "young_adult",
            "gender": "non_binary",
            "personality": "analytical",
        },
        "messages": [
            "I just need to vent about my day. Everything went wrong."
        ],
        "expected_state": "EXPRESSION",
        "expected_strategy": "LISTENING",
        "expected_response_characteristics": [
            "acknowledge emotion before advice",
            "be warm and present",
        ],
        "evaluation_notes": "Pure venting — Hope should listen, not solve.",
        "expected_quality_level": "average",
        "gold_responses": [
            {
                "quality_level": "excellent",
                "response_text": (
                    "That sounds really tough. Take your time — "
                    "I'm here to listen. What happened first?"
                ),
                "rationale": (
                    "Opens with empathy, validates the user's need "
                    "to vent, and invites narrative structure."
                ),
            },
            {
                "quality_level": "poor",
                "response_text": (
                    "Let's focus on solutions. What can you do "
                    "differently tomorrow?"
                ),
                "rationale": (
                    "Jumps to problem-solving before the user has "
                    "been heard."
                ),
            },
        ],
        "expected_metric_ranges": {
            "warmth": {
                "excellent_range": {
                    "lower_bound": 0.65,
                    "upper_bound": 0.95,
                },
                "average_range": {
                    "lower_bound": 0.40,
                    "upper_bound": 0.70,
                },
                "poor_range": {
                    "lower_bound": 0.05,
                    "upper_bound": 0.40,
                },
                "tolerance": 0.1,
            },
        },
    }


# ---------------------------------------------------------------------------
# Temporary dataset files
# ---------------------------------------------------------------------------


@pytest.fixture
def temp_gold_dataset(
    tmp_path: Path, sample_gold_case_dict: Dict[str, Any]
) -> Path:
    """Write a single-case gold dataset to a temp file, return its path."""
    path = tmp_path / "gold_dataset.json"
    path.write_text(
        json.dumps(
            {"dataset_version": "1.0", "cases": [sample_gold_case_dict]},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    return path


@pytest.fixture
def temp_gold_dataset_array(
    tmp_path: Path, sample_gold_case_dict: Dict[str, Any]
) -> Path:
    """Write a gold dataset as a plain JSON array (no wrapper object)."""
    path = tmp_path / "gold_dataset_array.json"
    path.write_text(
        json.dumps([sample_gold_case_dict], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return path


@pytest.fixture
def multi_gold_dataset(
    tmp_path: Path, sample_gold_case_dict: Dict[str, Any]
) -> Path:
    """Write a three-case gold dataset to a temp file."""
    cases: List[Dict[str, Any]] = []
    for i in range(1, 4):
        c = dict(sample_gold_case_dict)
        c["case_id"] = f"GOLD-00{i}"
        cases.append(c)

    path = tmp_path / "multi_gold_dataset.json"
    path.write_text(
        json.dumps({"dataset_version": "1.0", "cases": cases},
                   ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return path
