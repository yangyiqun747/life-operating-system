"""
Tests for the gold dataset loader.

Covers:
  - Loading a valid single-case gold dataset (object wrapper)
  - Loading a valid gold dataset as a plain JSON array
  - Loading a multi-case gold dataset (sorted order)
  - Empty dataset error
  - File not found error
  - Invalid JSON error
  - Missing required fields
  - Invalid gold_responses
  - Invalid expected_metric_ranges
  - filter_gold_cases behaviour
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

import pytest

from evaluation.calibration.loader import (
    GoldDatasetValidationError,
    filter_gold_cases,
    load_gold_dataset,
)
from evaluation.calibration.models import GoldCase


class TestLoadGoldDatasetHappy:
    """Happy-path gold dataset loading."""

    def test_load_single_case_wrapped(
        self, temp_gold_dataset: Path,
        sample_gold_case_dict: Dict[str, Any],
    ) -> None:
        """Load a gold dataset with the { cases: [...] } wrapper."""
        cases = load_gold_dataset(temp_gold_dataset)
        assert len(cases) == 1
        case = cases[0]
        assert case.case_id == sample_gold_case_dict["case_id"]
        assert case.category == sample_gold_case_dict["category"]
        assert len(case.gold_responses) == 2
        assert "warmth" in case.expected_metric_ranges

    def test_load_single_case_array(
        self, temp_gold_dataset_array: Path,
        sample_gold_case_dict: Dict[str, Any],
    ) -> None:
        """Load a gold dataset as a plain JSON array (no wrapper)."""
        cases = load_gold_dataset(temp_gold_dataset_array)
        assert len(cases) == 1
        assert cases[0].case_id == sample_gold_case_dict["case_id"]

    def test_load_multi_case_sorted(
        self, multi_gold_dataset: Path,
    ) -> None:
        cases = load_gold_dataset(multi_gold_dataset)
        assert len(cases) == 3
        ids = [c.case_id for c in cases]
        assert ids == sorted(ids)

    def test_returns_gold_case_objects(
        self, temp_gold_dataset: Path,
    ) -> None:
        cases = load_gold_dataset(temp_gold_dataset)
        for case in cases:
            assert isinstance(case, GoldCase)

    def test_metric_range_parsed_correctly(
        self, temp_gold_dataset: Path,
    ) -> None:
        cases = load_gold_dataset(temp_gold_dataset)
        mr = cases[0].expected_metric_ranges["warmth"]
        assert mr.metric_name == "warmth"
        assert mr.excellent_range.lower_bound == 0.65
        assert mr.excellent_range.upper_bound == 0.95
        assert mr.average_range.lower_bound == 0.40
        assert mr.poor_range.lower_bound == 0.05
        assert mr.tolerance == 0.1

    def test_gold_responses_parsed_correctly(
        self, temp_gold_dataset: Path,
    ) -> None:
        cases = load_gold_dataset(temp_gold_dataset)
        responses = cases[0].gold_responses
        assert len(responses) == 2
        levels = {r.quality_level for r in responses}
        assert "excellent" in levels
        assert "poor" in levels
        # All responses must have non-empty rationale.
        for r in responses:
            assert r.rationale

    def test_score_range_array_format(
        self, tmp_path: Path, sample_gold_case_dict: Dict[str, Any],
    ) -> None:
        """Score ranges can be specified as [lower, upper] arrays."""
        data = dict(sample_gold_case_dict)
        data["case_id"] = "GOLD-ARRAY-FORMAT"
        data["expected_metric_ranges"] = {
            "warmth": {
                "excellent_range": [0.65, 0.95],
                "average_range": [0.40, 0.70],
                "poor_range": [0.05, 0.40],
                "tolerance": 0.1,
            },
        }
        path = tmp_path / "array_format.json"
        path.write_text(
            json.dumps(
                {"dataset_version": "1.0", "cases": [data]},
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        cases = load_gold_dataset(path)
        mr = cases[0].expected_metric_ranges["warmth"]
        assert mr.excellent_range.lower_bound == 0.65
        assert mr.excellent_range.upper_bound == 0.95

    def test_messages_fallback_to_user_message(
        self, tmp_path: Path, sample_gold_case_dict: Dict[str, Any],
    ) -> None:
        """If 'messages' is absent, 'user_message' is used as fallback."""
        data = dict(sample_gold_case_dict)
        data["case_id"] = "GOLD-USER-MSG"
        del data["messages"]
        data["user_message"] = "Hello from user_message field."
        path = tmp_path / "user_message_fallback.json"
        path.write_text(
            json.dumps(
                {"dataset_version": "1.0", "cases": [data]},
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        cases = load_gold_dataset(path)
        assert cases[0].user_message == "Hello from user_message field."


class TestLoadGoldDatasetErrors:
    """Error cases for gold dataset loading."""

    def test_file_not_found(self) -> None:
        with pytest.raises(FileNotFoundError):
            load_gold_dataset("/nonexistent/gold.json")

    def test_invalid_json(self, tmp_path: Path) -> None:
        path = tmp_path / "bad.json"
        path.write_text("not valid json {{{", encoding="utf-8")
        with pytest.raises(json.JSONDecodeError):
            load_gold_dataset(path)

    def test_empty_array(self, tmp_path: Path) -> None:
        path = tmp_path / "empty.json"
        path.write_text("[]", encoding="utf-8")
        with pytest.raises(GoldDatasetValidationError, match="empty"):
            load_gold_dataset(path)

    def test_empty_cases_wrapper(self, tmp_path: Path) -> None:
        path = tmp_path / "empty_wrapper.json"
        path.write_text(
            '{"dataset_version": "1.0", "cases": []}',
            encoding="utf-8",
        )
        with pytest.raises(GoldDatasetValidationError, match="empty"):
            load_gold_dataset(path)

    def test_missing_required_fields(
        self, tmp_path: Path, sample_gold_case_dict: Dict[str, Any],
    ) -> None:
        data = dict(sample_gold_case_dict)
        data["case_id"] = "GOLD-MISSING"
        del data["gold_responses"]
        path = tmp_path / "missing_fields.json"
        path.write_text(
            json.dumps(
                {"dataset_version": "1.0", "cases": [data]},
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        with pytest.raises(GoldDatasetValidationError, match="failed validation"):
            load_gold_dataset(path)

    def test_empty_gold_responses_raises(
        self, tmp_path: Path, sample_gold_case_dict: Dict[str, Any],
    ) -> None:
        data = dict(sample_gold_case_dict)
        data["case_id"] = "GOLD-EMPTY-RESPONSES"
        data["gold_responses"] = []
        path = tmp_path / "empty_responses.json"
        path.write_text(
            json.dumps(
                {"dataset_version": "1.0", "cases": [data]},
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        with pytest.raises(GoldDatasetValidationError):
            load_gold_dataset(path)

    def test_invalid_quality_level_in_response(
        self, tmp_path: Path, sample_gold_case_dict: Dict[str, Any],
    ) -> None:
        data = dict(sample_gold_case_dict)
        data["case_id"] = "GOLD-BAD-LEVEL"
        data["gold_responses"] = [
            {
                "quality_level": "terrible",
                "response_text": "Bad response.",
                "rationale": "It's bad.",
            },
            {
                "quality_level": "excellent",
                "response_text": "Good response.",
                "rationale": "It's good.",
            },
        ]
        path = tmp_path / "bad_level.json"
        path.write_text(
            json.dumps(
                {"dataset_version": "1.0", "cases": [data]},
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        with pytest.raises(GoldDatasetValidationError):
            load_gold_dataset(path)

    def test_missing_expected_metric_ranges(
        self, tmp_path: Path, sample_gold_case_dict: Dict[str, Any],
    ) -> None:
        data = dict(sample_gold_case_dict)
        data["case_id"] = "GOLD-NO-RANGES"
        del data["expected_metric_ranges"]
        path = tmp_path / "no_ranges.json"
        path.write_text(
            json.dumps(
                {"dataset_version": "1.0", "cases": [data]},
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        with pytest.raises(GoldDatasetValidationError, match="failed validation"):
            load_gold_dataset(path)

    def test_non_dict_case_entry(
        self, tmp_path: Path,
    ) -> None:
        path = tmp_path / "non_dict.json"
        path.write_text(
            '{"dataset_version": "1.0", "cases": ["not an object"]}',
            encoding="utf-8",
        )
        with pytest.raises(GoldDatasetValidationError, match="Expected object"):
            load_gold_dataset(path)


class TestFilterGoldCases:
    """filter_gold_cases behaviour."""

    def test_filter_by_category(
        self, multi_gold_dataset: Path,
    ) -> None:
        cases = load_gold_dataset(multi_gold_dataset)
        filtered = filter_gold_cases(
            cases, category="Everyday Venting"
        )
        assert len(filtered) == 3
        for c in filtered:
            assert c.category == "Everyday Venting"

    def test_filter_by_category_no_match(
        self, multi_gold_dataset: Path,
    ) -> None:
        cases = load_gold_dataset(multi_gold_dataset)
        filtered = filter_gold_cases(
            cases, category="Nonexistent"
        )
        assert len(filtered) == 0

    def test_filter_by_difficulty(
        self, multi_gold_dataset: Path,
    ) -> None:
        cases = load_gold_dataset(multi_gold_dataset)
        filtered = filter_gold_cases(cases, difficulty="Medium")
        assert len(filtered) == 3

    def test_filter_by_quality_level(
        self, multi_gold_dataset: Path,
    ) -> None:
        cases = load_gold_dataset(multi_gold_dataset)
        filtered = filter_gold_cases(cases, quality_level="average")
        assert len(filtered) == 3

    def test_filter_max_cases(
        self, multi_gold_dataset: Path,
    ) -> None:
        cases = load_gold_dataset(multi_gold_dataset)
        filtered = filter_gold_cases(cases, max_cases=1)
        assert len(filtered) == 1

    def test_filter_max_cases_zero(
        self, multi_gold_dataset: Path,
    ) -> None:
        cases = load_gold_dataset(multi_gold_dataset)
        filtered = filter_gold_cases(cases, max_cases=0)
        assert len(filtered) == 0

    def test_filter_no_filters_returns_all(
        self, multi_gold_dataset: Path,
    ) -> None:
        cases = load_gold_dataset(multi_gold_dataset)
        filtered = filter_gold_cases(cases)
        assert len(filtered) == len(cases)
