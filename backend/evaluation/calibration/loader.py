"""
Gold dataset loader — read, validate, and normalise gold-case datasets.

Loads JSON datasets conforming to the gold-case format and produces
validated ``GoldCase`` objects.

Design (from CALIBRATION_FRAMEWORK_SPECIFICATION.md §6.3):
    load_gold_dataset(path) → List[GoldCase]
      - Reads JSON file
      - Validates schema (required fields, valid enum values)
      - Validates calibration-specific fields (gold_responses, ranges)
      - Returns sorted list of validated GoldCase objects
      - Raises GoldDatasetValidationError with details on invalid cases

Delegates standard EvaluationCase field requirements to the pattern
established by evaluation.runner.loader without directly depending
on its internal parsing functions.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

from evaluation.calibration.models import (
    GoldCase,
    GoldResponse,
    MetricRange,
    ScoreRange,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Required fields per gold dataset spec
# ---------------------------------------------------------------------------

_GOLD_REQUIRED_FIELDS = frozenset({
    "case_id",
    "category",
    "intent",
    "user_profile",
    "expected_state",
    "expected_strategy",
    "expected_response_characteristics",
    "difficulty",
    "gold_responses",
    "expected_quality_level",
    "expected_metric_ranges",
})
# user_message is NOT required at top level — it is derived from
# messages[0] or supplied directly.  messages is validated separately.

# Fields that may be absent and will receive defaults.
_GOLD_OPTIONAL_DEFAULTS: Dict[str, Any] = {
    "messages": None,
    "conversation_context": None,
    "secondary_tags": [],
    "evaluation_notes": "",
    "metadata": {},
}


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------


class GoldDatasetValidationError(Exception):
    """Raised when a gold dataset file fails validation.

    Carries a list of per-case error messages so the caller can
    report exactly which cases are invalid and why.
    """

    def __init__(
        self, message: str, errors: Optional[List[str]] = None
    ) -> None:
        super().__init__(message)
        self.errors = errors or []

    def __str__(self) -> str:
        base = super().__str__()
        if self.errors:
            detail = "\n  - ".join([""] + self.errors[:10])
            suffix = (
                f"\n  ... and {len(self.errors) - 10} more"
                if len(self.errors) > 10
                else ""
            )
            return f"{base}{detail}{suffix}"
        return base


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def load_gold_dataset(path: str | Path) -> List[GoldCase]:
    """Load and validate a gold-case dataset from a JSON file.

    Args:
        path: Filesystem path to the gold dataset JSON file.

    Returns:
        List of validated ``GoldCase`` objects, sorted by ``case_id``
        for deterministic execution order.

    Raises:
        FileNotFoundError: The path does not exist.
        json.JSONDecodeError: The file is not valid JSON.
        GoldDatasetValidationError: One or more cases failed validation.
    """
    file_path = Path(path).expanduser().resolve()
    if not file_path.exists():
        raise FileNotFoundError(f"Gold dataset not found: {file_path}")

    raw_data = _read_json(file_path)

    # Support both array-of-cases and { "cases": [...] } wrappers.
    if isinstance(raw_data, dict):
        raw_cases = raw_data.get("cases", [])
        if not isinstance(raw_cases, list):
            raise GoldDatasetValidationError(
                "Gold dataset 'cases' field must be a JSON array, "
                f"got {type(raw_cases).__name__}"
            )
    elif isinstance(raw_data, list):
        raw_cases = raw_data
    else:
        raise GoldDatasetValidationError(
            f"Gold dataset must be a JSON array or object, "
            f"got {type(raw_data).__name__}"
        )

    if not raw_cases:
        raise GoldDatasetValidationError("Gold dataset is empty")

    cases: List[GoldCase] = []
    errors: List[str] = []

    for i, raw in enumerate(raw_cases):
        if not isinstance(raw, dict):
            errors.append(
                f"[index {i}] Expected object, got {type(raw).__name__}"
            )
            continue

        try:
            case = _parse_gold_case(raw, i)
            cases.append(case)
        except (ValueError, KeyError) as exc:
            case_id = raw.get("case_id", f"<unknown>")
            errors.append(f"[{case_id}] {exc}")

    if errors:
        raise GoldDatasetValidationError(
            f"{len(errors)} case(s) failed validation "
            f"(out of {len(raw_cases)} total)",
            errors=errors,
        )

    # Deterministic ordering.
    cases.sort(key=lambda c: c.case_id)

    logger.info(
        "Loaded %d gold cases from %s (0 invalid).",
        len(cases),
        file_path.name,
    )
    return cases


def filter_gold_cases(
    cases: List[GoldCase],
    *,
    category: Optional[str] = None,
    difficulty: Optional[str] = None,
    quality_level: Optional[str] = None,
    max_cases: Optional[int] = None,
) -> List[GoldCase]:
    """Filter a gold-case list for targeted calibration runs.

    Args:
        cases: The full case list from ``load_gold_dataset``.
        category: If set, only include cases with this exact category.
        difficulty: If set, only include cases with this difficulty.
        quality_level: If set, only include cases with this
            expected_quality_level.
        max_cases: If set, truncate to at most this many cases.

    Returns:
        Filtered list (may be empty).
    """
    result = cases

    if category is not None:
        result = [c for c in result if c.category == category]
    if difficulty is not None:
        result = [c for c in result if c.difficulty == difficulty]
    if quality_level is not None:
        result = [
            c for c in result
            if c.expected_quality_level == quality_level
        ]

    if max_cases is not None and max_cases >= 0:
        result = result[:max_cases]

    return result


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _read_json(path: Path) -> Any:
    """Read and parse a JSON file, re-raising decode errors with context."""
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except json.JSONDecodeError as exc:
        raise json.JSONDecodeError(
            f"Invalid JSON in {path.name} at line {exc.lineno}, "
            f"col {exc.colno}: {exc.msg}",
            exc.doc,
            exc.pos,
        )


def _parse_gold_case(raw: Dict[str, Any], index: int) -> GoldCase:
    """Parse a single raw dict into a GoldCase.

    Args:
        raw: The JSON object for one gold case.
        index: Position in the array (for error messages).

    Returns:
        A validated GoldCase.

    Raises:
        ValueError: If any required field is missing or invalid.
    """
    _check_required_fields(raw, _GOLD_REQUIRED_FIELDS)

    # --- Parse gold responses ---
    gold_responses_raw = raw["gold_responses"]
    if not isinstance(gold_responses_raw, list) or not gold_responses_raw:
        raise ValueError(
            "'gold_responses' must be a non-empty list"
        )
    gold_responses = [
        _parse_gold_response(gr, i)
        for i, gr in enumerate(gold_responses_raw)
    ]

    # --- Parse expected metric ranges ---
    metric_ranges_raw = raw["expected_metric_ranges"]
    if not isinstance(metric_ranges_raw, dict):
        raise ValueError(
            f"'expected_metric_ranges' must be an object, "
            f"got {type(metric_ranges_raw).__name__}"
        )
    expected_metric_ranges = {
        key: _parse_metric_range(key, mr)
        for key, mr in metric_ranges_raw.items()
    }

    # --- Parse messages ---
    messages: Optional[List[str]] = raw.get("messages")
    if messages is not None and not isinstance(messages, list):
        raise ValueError("'messages' must be a list of strings if present")

    user_message: str
    if messages:
        if not all(isinstance(m, str) for m in messages):
            raise ValueError(
                "All entries in 'messages' must be strings"
            )
        user_message = messages[0]
    else:
        # Check for standalone user_message field.
        um = raw.get("user_message", "")
        if not um or not isinstance(um, str):
            raise ValueError(
                "'messages' is required and must contain at least "
                "one string, or 'user_message' must be provided"
            )
        user_message = um

    return GoldCase(
        case_id=raw["case_id"],
        category=raw["category"],
        intent=raw["intent"],
        user_profile=_coerce_user_profile(raw.get("user_profile", {})),
        user_message=user_message,
        expected_state=raw["expected_state"],
        expected_strategy=raw["expected_strategy"],
        expected_response_characteristics=list(
            raw.get("expected_response_characteristics", [])
        ),
        difficulty=raw.get("difficulty", "Medium"),
        gold_responses=gold_responses,
        expected_quality_level=raw["expected_quality_level"],
        expected_metric_ranges=expected_metric_ranges,
        messages=(
            messages if messages and len(messages) > 1 else None
        ),
        conversation_context=(
            raw.get("conversation_context") or None
        ),
        secondary_tags=list(raw.get("secondary_tags", [])),
        evaluation_notes=raw.get("evaluation_notes", ""),
        metadata=raw.get("metadata", {}),
    )


def _parse_gold_response(
    raw: Dict[str, Any], index: int
) -> GoldResponse:
    """Parse a single raw dict into a GoldResponse."""
    if not isinstance(raw, dict):
        raise ValueError(
            f"gold_responses[{index}] must be an object, "
            f"got {type(raw).__name__}"
        )

    quality_level = raw.get("quality_level", "")
    if not quality_level:
        raise ValueError(
            f"gold_responses[{index}].quality_level is required"
        )

    response_text = raw.get("response_text", "")
    if not response_text:
        raise ValueError(
            f"gold_responses[{index}].response_text is required"
        )

    rationale = raw.get("rationale", "")
    if not rationale:
        raise ValueError(
            f"gold_responses[{index}].rationale is required"
        )

    reviewer_id = raw.get("reviewer_id")
    if reviewer_id is not None and not isinstance(reviewer_id, str):
        reviewer_id = str(reviewer_id)

    return GoldResponse(
        quality_level=quality_level,
        response_text=response_text,
        rationale=rationale,
        reviewer_id=reviewer_id,
    )


def _parse_metric_range(
    key: str, raw: Dict[str, Any]
) -> MetricRange:
    """Parse a single metric-range entry into a MetricRange."""
    if not isinstance(raw, dict):
        raise ValueError(
            f"expected_metric_ranges['{key}'] must be an object, "
            f"got {type(raw).__name__}"
        )

    tolerance = float(raw.get("tolerance", 0.1))

    return MetricRange(
        metric_name=key,
        excellent_range=_parse_score_range(
            raw, "excellent_range", key
        ),
        average_range=_parse_score_range(
            raw, "average_range", key
        ),
        poor_range=_parse_score_range(
            raw, "poor_range", key
        ),
        tolerance=tolerance,
    )


def _parse_score_range(
    raw: Dict[str, Any], field: str, metric_key: str
) -> ScoreRange:
    """Parse expected score bounds for a single quality level.

    Accepts two formats:
      1. Object: {"lower_bound": 0.6, "upper_bound": 0.9}
      2. Array:  [0.6, 0.9]
    """
    value = raw.get(field)
    if value is None:
        raise ValueError(
            f"expected_metric_ranges['{metric_key}'].{field} "
            f"is required"
        )

    if isinstance(value, dict):
        lower = float(value.get("lower_bound", 0.0))
        upper = float(value.get("upper_bound", 1.0))
    elif isinstance(value, list) and len(value) == 2:
        lower = float(value[0])
        upper = float(value[1])
    else:
        raise ValueError(
            f"expected_metric_ranges['{metric_key}'].{field} "
            f"must be an object with lower_bound/upper_bound "
            f"or a [lower, upper] array, "
            f"got {type(value).__name__}"
        )

    return ScoreRange(lower_bound=lower, upper_bound=upper)


def _check_required_fields(
    raw: Dict[str, Any], required: frozenset
) -> None:
    """Raise ValueError if any required field is missing."""
    missing = required - set(raw.keys())
    if missing:
        raise ValueError(
            f"Missing required fields: {sorted(missing)}"
        )


def _coerce_user_profile(raw: Any) -> Dict[str, str]:
    """Ensure user_profile is a dict of strings."""
    if not isinstance(raw, dict):
        raise ValueError(
            f"'user_profile' must be an object, "
            f"got {type(raw).__name__}"
        )
    return {str(k): str(v) for k, v in raw.items()}
