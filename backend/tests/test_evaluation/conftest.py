"""
Shared fixtures for evaluation tests.

Provides:
  - sample_case_dict: a minimal valid dataset case as a dict.
  - sample_case: an EvaluationCase instance for tests that need one.
  - temp_dataset: a temporary JSON dataset file on disk.
  - empty_dataset: a temporary empty JSON array.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

import pytest

from evaluation.runner.models import EvaluationCase


# ---------------------------------------------------------------------------
# Sample data
# ---------------------------------------------------------------------------


@pytest.fixture
def sample_case_dict() -> Dict[str, Any]:
    """A minimal but valid dataset case as a raw dict."""
    return {
        "case_id": "CASE-001-TEST-EASY",
        "category": "Everyday Venting",
        "secondary_tags": [],
        "intent": "Emotional Expression",
        "difficulty": "Easy",
        "user_profile": {
            "age_group": "Young Professional (23–30)",
            "gender": "Woman",
            "personality": "Situationally specific",
            "cultural_context": "Chinese",
            "relationship_status": "Single",
            "occupation": "Marketing Specialist",
        },
        "conversation_context": "",
        "messages": [
            "今天真的太烦了，地铁上被人踩了一脚，到了公司发现忘带午饭..."
        ],
        "expected_state": "EXPRESSION",
        "expected_strategy": "LISTENING",
        "expected_response_characteristics": [
            "acknowledge emotion before advice",
            "avoid premature solutions",
        ],
        "evaluation_notes": "Pure venting case.",
    }


@pytest.fixture
def sample_case(sample_case_dict: Dict[str, Any]) -> EvaluationCase:
    """An EvaluationCase built from the sample dict."""
    return EvaluationCase(
        case_id=sample_case_dict["case_id"],
        category=sample_case_dict["category"],
        intent=sample_case_dict["intent"],
        user_profile=sample_case_dict["user_profile"],
        user_message=sample_case_dict["messages"][0],
        expected_state=sample_case_dict["expected_state"],
        expected_strategy=sample_case_dict["expected_strategy"],
        expected_response_characteristics=sample_case_dict[
            "expected_response_characteristics"
        ],
        difficulty=sample_case_dict["difficulty"],
        messages=None,  # single-turn
        conversation_context=None,
        secondary_tags=sample_case_dict.get("secondary_tags", []),
        evaluation_notes=sample_case_dict.get("evaluation_notes", ""),
    )


# ---------------------------------------------------------------------------
# Temporary dataset files
# ---------------------------------------------------------------------------


@pytest.fixture
def temp_dataset(
    tmp_path: Path, sample_case_dict: Dict[str, Any]
) -> Path:
    """Write a single-case dataset to a temp file, return its path."""
    path = tmp_path / "test_dataset.json"
    path.write_text(
        json.dumps([sample_case_dict], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return path


@pytest.fixture
def empty_dataset(tmp_path: Path) -> Path:
    """Write an empty JSON array to a temp file."""
    path = tmp_path / "empty_dataset.json"
    path.write_text("[]", encoding="utf-8")
    return path


@pytest.fixture
def multi_case_dataset(
    tmp_path: Path, sample_case_dict: Dict[str, Any]
) -> Path:
    """Write a three-case dataset to a temp file."""
    cases: List[Dict[str, Any]] = []
    for i in range(1, 4):
        c = dict(sample_case_dict)  # shallow copy
        c["case_id"] = f"CASE-00{i}-TEST-EASY"
        cases.append(c)

    path = tmp_path / "multi_dataset.json"
    path.write_text(
        json.dumps(cases, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return path
