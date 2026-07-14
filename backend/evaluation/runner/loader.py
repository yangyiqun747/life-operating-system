"""
Dataset loader — read, validate, and normalize evaluation datasets.

Loads JSON datasets conforming to the Evaluation Dataset Spec v1 (§6)
and produces validated ``EvaluationCase`` objects.

Design (from EVALUATION_RUNNER_DESIGN.md §5.2):

    load_dataset(path: str) -> Case[]
      - Reads JSON file
      - Validates schema (required fields, valid enum values)
      - Returns list of validated Case objects
      - Raises DatasetValidationError with details on invalid cases

No hardcoded paths — the caller always supplies the dataset path.
Supports future dataset versions through the ``metadata`` extension
field and tolerant parsing.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

from evaluation.runner.models import EvaluationCase

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Required fields per dataset spec
# ---------------------------------------------------------------------------

_REQUIRED_FIELDS = frozenset({
    "case_id",
    "category",
    "intent",
    "user_profile",
    "expected_state",
    "expected_strategy",
    "expected_response_characteristics",
    "difficulty",
})

# Fields that must be present but may be empty/zero.
_OPTIONAL_WITH_DEFAULTS: Dict[str, Any] = {
    "messages": None,
    "conversation_context": "",
    "secondary_tags": [],
    "evaluation_notes": "",
    "metadata": {},
}


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------


class DatasetValidationError(Exception):
    """Raised when a dataset file fails validation.

    Carries a list of per-case error messages so the caller can
    report exactly which cases are invalid and why.
    """

    def __init__(self, message: str, errors: Optional[List[str]] = None):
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


def load_dataset(path: str | Path) -> List[EvaluationCase]:
    """Load and validate an evaluation dataset from a JSON file.

    Args:
        path: Filesystem path to the dataset JSON file.  Relative
            paths are resolved against the current working directory.

    Returns:
        List of validated ``EvaluationCase`` objects, sorted by
        ``case_id`` for deterministic execution order.

    Raises:
        FileNotFoundError: The path does not exist.
        json.JSONDecodeError: The file is not valid JSON.
        DatasetValidationError: One or more cases failed schema or
            domain validation.  The exception carries per-case error
            messages.
    """
    file_path = Path(path).expanduser().resolve()
    if not file_path.exists():
        raise FileNotFoundError(f"Dataset not found: {file_path}")

    raw_cases = _read_json(file_path)
    if not isinstance(raw_cases, list):
        raise DatasetValidationError(
            f"Dataset must be a JSON array, got {type(raw_cases).__name__}"
        )

    if not raw_cases:
        raise DatasetValidationError("Dataset is empty")

    cases: List[EvaluationCase] = []
    errors: List[str] = []

    for i, raw in enumerate(raw_cases):
        if not isinstance(raw, dict):
            errors.append(f"[index {i}] Expected object, got {type(raw).__name__}")
            continue

        try:
            case = _parse_case(raw, i)
            cases.append(case)
        except ValueError as exc:
            case_id = raw.get("case_id", f"<unknown>")
            errors.append(f"[{case_id}] {exc}")

    if errors:
        raise DatasetValidationError(
            f"{len(errors)} case(s) failed validation "
            f"(out of {len(raw_cases)} total)",
            errors=errors,
        )

    # Deterministic ordering.
    cases.sort(key=lambda c: c.case_id)

    logger.info(
        "Loaded %d cases from %s (0 invalid).",
        len(cases),
        file_path.name,
    )
    return cases


def filter_cases(
    cases: List[EvaluationCase],
    *,
    category: Optional[str] = None,
    difficulty: Optional[str] = None,
    expected_state: Optional[str] = None,
    expected_strategy: Optional[str] = None,
    max_cases: Optional[int] = None,
) -> List[EvaluationCase]:
    """Filter a case list for targeted evaluation runs.

    Args:
        cases: The full case list from ``load_dataset``.
        category: If set, only include cases with this exact category.
        difficulty: If set, only include cases with this difficulty.
        expected_state: If set, only include cases expecting this state.
        expected_strategy: If set, only include cases expecting this strategy.
        max_cases: If set, truncate to at most this many cases (useful
            for quick smoke-test runs).

    Returns:
        Filtered list (may be empty).
    """
    result = cases

    if category is not None:
        result = [c for c in result if c.category == category]
    if difficulty is not None:
        result = [c for c in result if c.difficulty == difficulty]
    if expected_state is not None:
        result = [c for c in result if c.expected_state == expected_state]
    if expected_strategy is not None:
        result = [c for c in result if c.expected_strategy == expected_strategy]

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


def _parse_case(raw: Dict[str, Any], index: int) -> EvaluationCase:
    """Parse a single raw dict into an EvaluationCase.

    Args:
        raw: The JSON object for one case.
        index: Position in the array (for error messages).

    Returns:
        A validated EvaluationCase.

    Raises:
        ValueError: If any required field is missing or invalid.
    """
    _check_required_fields(raw)

    # Extract messages — the dataset uses "messages" (array) as the
    # canonical form.  The first message is also exposed as
    # ``user_message`` for single-turn convenience.
    messages: Optional[List[str]] = raw.get("messages")
    if messages is not None and not isinstance(messages, list):
        raise ValueError("'messages' must be a list of strings if present")

    user_message: str
    if messages:
        if not all(isinstance(m, str) for m in messages):
            raise ValueError("All entries in 'messages' must be strings")
        user_message = messages[0]
    else:
        raise ValueError("'messages' is required and must contain at least one string")

    return EvaluationCase(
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
        messages=messages if messages and len(messages) > 1 else None,
        conversation_context=raw.get("conversation_context") or None,
        secondary_tags=list(raw.get("secondary_tags", [])),
        evaluation_notes=raw.get("evaluation_notes", ""),
        metadata=raw.get("metadata", {}),
    )


def _check_required_fields(raw: Dict[str, Any]) -> None:
    """Raise ValueError if any required field is missing."""
    missing = _REQUIRED_FIELDS - set(raw.keys())
    if missing:
        raise ValueError(f"Missing required fields: {sorted(missing)}")


def _coerce_user_profile(raw: Any) -> Dict[str, str]:
    """Ensure user_profile is a dict of strings.

    Tolerates non-string values by converting them to strings —
    the dataset spec says these are all strings, but datasets evolve.
    """
    if not isinstance(raw, dict):
        raise ValueError(
            f"'user_profile' must be an object, got {type(raw).__name__}"
        )
    return {str(k): str(v) for k, v in raw.items()}
