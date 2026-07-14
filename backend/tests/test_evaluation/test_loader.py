"""
Tests for the dataset loader.

Covers:
  - Loading a valid single-case dataset
  - Loading a multi-case dataset (sorted order)
  - Empty dataset error
  - File not found error
  - Invalid JSON error
  - Missing required fields
  - Invalid enum values
  - filter_cases behaviour
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

import pytest

from evaluation.runner.loader import (
    DatasetValidationError,
    filter_cases,
    load_dataset,
)
from evaluation.runner.models import EvaluationCase


class TestLoadDatasetHappy:
    """Happy-path dataset loading."""

    def test_load_single_case(
        self, temp_dataset: Path, sample_case_dict: Dict[str, Any]
    ) -> None:
        cases = load_dataset(temp_dataset)
        assert len(cases) == 1
        case = cases[0]
        assert case.case_id == sample_case_dict["case_id"]
        assert case.category == sample_case_dict["category"]
        assert case.user_message == sample_case_dict["messages"][0]

    def test_load_multi_case_sorted(
        self, multi_case_dataset: Path,
    ) -> None:
        cases = load_dataset(multi_case_dataset)
        assert len(cases) == 3
        # Should be sorted by case_id.
        ids = [c.case_id for c in cases]
        assert ids == sorted(ids)

    def test_returns_evaluation_case_objects(
        self, temp_dataset: Path,
    ) -> None:
        cases = load_dataset(temp_dataset)
        for case in cases:
            assert isinstance(case, EvaluationCase)

    def test_multi_turn_case_parsed(
        self, tmp_path: Path, sample_case_dict: Dict[str, Any]
    ) -> None:
        """A case with multiple messages should set is_multi_turn."""
        data = dict(sample_case_dict)
        data["case_id"] = "CASE-MULTI-TURN"
        data["messages"] = ["First msg", "Second msg", "Third msg"]

        path = tmp_path / "multi_turn.json"
        path.write_text(
            json.dumps([data], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        cases = load_dataset(path)
        assert len(cases) == 1
        assert cases[0].is_multi_turn is True
        assert cases[0].all_messages == ["First msg", "Second msg", "Third msg"]

    def test_conversation_context_parsed(
        self, tmp_path: Path, sample_case_dict: Dict[str, Any]
    ) -> None:
        """Non-empty conversation_context should be preserved."""
        data = dict(sample_case_dict)
        data["case_id"] = "CASE-WITH-CONTEXT"
        data["conversation_context"] = "User has been discussing work stress."

        path = tmp_path / "with_context.json"
        path.write_text(
            json.dumps([data], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        cases = load_dataset(path)
        assert cases[0].conversation_context == "User has been discussing work stress."

    def test_empty_conversation_context_becomes_none(
        self, tmp_path: Path, sample_case_dict: Dict[str, Any]
    ) -> None:
        """Empty string conversation_context should become None."""
        data = dict(sample_case_dict)
        data["case_id"] = "CASE-NO-CONTEXT"
        data["conversation_context"] = ""

        path = tmp_path / "no_context.json"
        path.write_text(
            json.dumps([data], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        cases = load_dataset(path)
        assert cases[0].conversation_context is None


class TestLoadDatasetErrors:
    """Error cases for dataset loading."""

    def test_file_not_found(self) -> None:
        with pytest.raises(FileNotFoundError):
            load_dataset("nonexistent_file.json")

    def test_empty_dataset_raises(
        self, empty_dataset: Path,
    ) -> None:
        with pytest.raises(DatasetValidationError, match="empty"):
            load_dataset(empty_dataset)

    def test_invalid_json_raises(self, tmp_path: Path) -> None:
        path = tmp_path / "bad.json"
        path.write_text("{not valid json", encoding="utf-8")
        with pytest.raises(json.JSONDecodeError):
            load_dataset(path)

    def test_not_a_list_raises(self, tmp_path: Path) -> None:
        path = tmp_path / "not_list.json"
        path.write_text('{"key": "value"}', encoding="utf-8")
        with pytest.raises(DatasetValidationError, match="array"):
            load_dataset(path)

    def test_missing_required_field_raises(
        self, tmp_path: Path, sample_case_dict: Dict[str, Any]
    ) -> None:
        data = dict(sample_case_dict)
        del data["expected_state"]

        path = tmp_path / "missing_field.json"
        path.write_text(
            json.dumps([data], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        with pytest.raises(DatasetValidationError, match="expected_state"):
            load_dataset(path)

    def test_invalid_state_in_dataset(
        self, tmp_path: Path, sample_case_dict: Dict[str, Any]
    ) -> None:
        data = dict(sample_case_dict)
        data["expected_state"] = "INVALID"

        path = tmp_path / "invalid_state.json"
        path.write_text(
            json.dumps([data], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        with pytest.raises(DatasetValidationError, match="INVALID"):
            load_dataset(path)

    def test_invalid_strategy_in_dataset(
        self, tmp_path: Path, sample_case_dict: Dict[str, Any]
    ) -> None:
        data = dict(sample_case_dict)
        data["expected_strategy"] = "INVALID"

        path = tmp_path / "invalid_strategy.json"
        path.write_text(
            json.dumps([data], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        with pytest.raises(DatasetValidationError, match="INVALID"):
            load_dataset(path)

    def test_multiple_errors_aggregated(
        self, tmp_path: Path, sample_case_dict: Dict[str, Any]
    ) -> None:
        """All invalid cases should be listed in the error."""
        bad1 = dict(sample_case_dict)
        bad1["case_id"] = "BAD-001"
        del bad1["category"]

        bad2 = dict(sample_case_dict)
        bad2["case_id"] = "BAD-002"
        bad2["expected_state"] = "INVALID"

        path = tmp_path / "multi_error.json"
        path.write_text(
            json.dumps([bad1, bad2], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        with pytest.raises(DatasetValidationError) as exc_info:
            load_dataset(path)
        assert "2 case(s) failed" in str(exc_info.value)
        assert len(exc_info.value.errors) == 2

    def test_missing_messages_field(
        self, tmp_path: Path, sample_case_dict: Dict[str, Any]
    ) -> None:
        """A case without 'messages' should raise."""
        data = dict(sample_case_dict)
        del data["messages"]

        path = tmp_path / "no_messages.json"
        path.write_text(
            json.dumps([data], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        with pytest.raises(DatasetValidationError, match="messages"):
            load_dataset(path)


class TestFilterCases:
    """filter_cases behaviour."""

    def _make_case(
        self,
        case_id: str,
        category: str = "Everyday Venting",
        difficulty: str = "Easy",
        expected_state: str = "EXPRESSION",
        expected_strategy: str = "LISTENING",
    ) -> EvaluationCase:
        return EvaluationCase(
            case_id=case_id,
            category=category,
            intent="Emotional Expression",
            user_profile={"name": "Test"},
            user_message="Hello",
            expected_state=expected_state,
            expected_strategy=expected_strategy,
            expected_response_characteristics=[],
            difficulty=difficulty,
        )

    @pytest.fixture
    def case_list(self) -> List[EvaluationCase]:
        return [
            self._make_case("CASE-001", category="Everyday Venting", difficulty="Easy"),
            self._make_case("CASE-002", category="Everyday Venting", difficulty="Medium"),
            self._make_case("CASE-003", category="Anxiety & Overthinking", difficulty="Hard"),
            self._make_case("CASE-004", category="Anxiety & Overthinking", difficulty="Expert"),
        ]

    def test_no_filters_returns_all(self, case_list: List[EvaluationCase]) -> None:
        result = filter_cases(case_list)
        assert len(result) == 4

    def test_filter_by_category(self, case_list: List[EvaluationCase]) -> None:
        result = filter_cases(case_list, category="Anxiety & Overthinking")
        assert len(result) == 2
        assert all(c.category == "Anxiety & Overthinking" for c in result)

    def test_filter_by_difficulty(self, case_list: List[EvaluationCase]) -> None:
        result = filter_cases(case_list, difficulty="Expert")
        assert len(result) == 1
        assert result[0].case_id == "CASE-004"

    def test_filter_by_state(self, case_list: List[EvaluationCase]) -> None:
        """All test cases have EXPRESSION, so filtering by REFLECTION returns empty."""
        result = filter_cases(case_list, expected_state="REFLECTION")
        assert len(result) == 0

    def test_filter_by_strategy(self, case_list: List[EvaluationCase]) -> None:
        result = filter_cases(case_list, expected_strategy="LISTENING")
        assert len(result) == 4  # all test cases use LISTENING

    def test_max_cases_truncation(self, case_list: List[EvaluationCase]) -> None:
        result = filter_cases(case_list, max_cases=2)
        assert len(result) == 2

    def test_max_cases_zero(self, case_list: List[EvaluationCase]) -> None:
        result = filter_cases(case_list, max_cases=0)
        assert len(result) == 0

    def test_combined_filters(self, case_list: List[EvaluationCase]) -> None:
        result = filter_cases(
            case_list,
            category="Everyday Venting",
            difficulty="Easy",
            max_cases=1,
        )
        assert len(result) == 1
        assert result[0].case_id == "CASE-001"

    def test_filter_returns_new_list(self, case_list: List[EvaluationCase]) -> None:
        result = filter_cases(case_list, max_cases=2)
        assert result is not case_list
