"""
Benchmark loader and validator.

Implements:
    - load_benchmark(): Load benchmark from JSON file
    - validate_benchmark(): Validate benchmark integrity

Validations performed:
    - Schema: required fields exist with correct types
    - Lifecycle state: benchmark lifecycle consistency and case deprecation
    - Version format: semantic version string validation
    - Tier assignment: all cases have valid tier assignments
    - Content hash: verify integrity if hash is provided
    - Required fields: all mandatory fields are present

Design:
    - validate_benchmark() collects validation errors and returns them
    - load_benchmark() raises aggregated errors if validation fails
    - BenchmarkCase.tier is the single source of truth
    - BenchmarkTier is the canonical tier authority
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from evaluation.benchmark.models import (
    Benchmark,
    BenchmarkCase,
    BenchmarkCaseMetadata,
    BenchmarkValidationError,
    BenchmarkVersionError,
    BenchmarkTier,
    LifecycleState,
    ChangelogEntry,
    VALID_CHANGE_TYPES,
    VALID_TIERS,
)
from evaluation.benchmark.schemas import (
    validate_memory_expectations,
    validate_session_scenario,
)
from evaluation.benchmark.version import parse_version, is_valid_version


def _parse_benchmark_case_metadata(data: Dict[str, Any]) -> BenchmarkCaseMetadata:
    """Parse benchmark case metadata from JSON dict."""
    return BenchmarkCaseMetadata(
        tier=data.get("tier", BenchmarkTier.CORE.value),
        added_in_version=data.get("added_in_version", ""),
        last_modified_in_version=data.get("last_modified_in_version", ""),
        deprecated_in_version=data.get("deprecated_in_version"),
        tags=data.get("tags", []),
    )


def _parse_benchmark_case(data: Dict[str, Any]) -> BenchmarkCase:
    """Parse a single benchmark case from JSON dict."""
    metadata_data = data.get("benchmark_metadata", {})
    metadata = _parse_benchmark_case_metadata(metadata_data)

    return BenchmarkCase(
        case_id=data["case_id"],
        category=data["category"],
        intent=data["intent"],
        user_profile=data.get("user_profile", {}),
        user_message=data["user_message"],
        expected_state=data["expected_state"],
        expected_strategy=data["expected_strategy"],
        expected_response_characteristics=data.get(
            "expected_response_characteristics", []
        ),
        difficulty=data.get("difficulty", "Medium"),
        benchmark_metadata=metadata,
        messages=data.get("messages"),
        conversation_context=data.get("conversation_context"),
        secondary_tags=data.get("secondary_tags", []),
        evaluation_notes=data.get("evaluation_notes", ""),
        metadata=data.get("metadata", {}),
        memory_expectations=data.get("memory_expectations"),
        session_scenario=data.get("session_scenario"),
    )


def _parse_changelog_entry(data: Dict[str, Any]) -> ChangelogEntry:
    """Parse changelog entry from JSON dict."""
    return ChangelogEntry(
        version=data["version"],
        change_type=data["change_type"],
        case_id=data["case_id"],
        description=data["description"],
        rationale=data.get("rationale", ""),
        author=data.get("author", ""),
        timestamp=data.get("timestamp", ""),
    )


def validate_benchmark(benchmark: Benchmark) -> List[BenchmarkValidationError]:
    """Validate a benchmark for integrity and correctness.

    Performs the following validations:
        1. Required fields: benchmark_name, benchmark_version, name
        2. Version format: benchmark_version must be valid semantic version
        3. Tier assignment: all cases must have valid tier
        4. Case lifecycle: deprecated cases must have valid version transitions
        5. Case integrity: all cases must have required fields
        6. Duplicate case IDs: no duplicate case identifiers
        7. Changelog entries: valid change types and required fields
        8. Content hash: if present, verify hash matches content
        9. Benchmark lifecycle: lifecycle_state consistency with dates

    Args:
        benchmark: The benchmark to validate.

    Returns:
        List of validation errors (empty if validation passes).
    """
    errors: List[BenchmarkValidationError] = []

    errors.extend(_validate_required_fields(benchmark))
    errors.extend(_validate_version_format(benchmark))
    errors.extend(_validate_tier_assignment(benchmark))
    errors.extend(_validate_lifecycle_state(benchmark))
    errors.extend(_validate_case_integrity(benchmark))
    errors.extend(_validate_duplicate_case_ids(benchmark))
    errors.extend(_validate_changelog_entries(benchmark))
    errors.extend(_validate_content_hash(benchmark))
    errors.extend(_validate_benchmark_lifecycle(benchmark))
    errors.extend(_validate_memory_fields(benchmark))

    return errors


def _validate_required_fields(benchmark: Benchmark) -> List[BenchmarkValidationError]:
    """Validate that required top-level fields are present."""
    errors: List[BenchmarkValidationError] = []

    if not benchmark.benchmark_name:
        errors.append(
            BenchmarkValidationError(
                "benchmark_name is required",
                field="benchmark_name",
                value=benchmark.benchmark_name,
            )
        )

    if not benchmark.benchmark_version:
        errors.append(
            BenchmarkValidationError(
                "benchmark_version is required",
                field="benchmark_version",
                value=benchmark.benchmark_version,
            )
        )

    if not benchmark.name:
        errors.append(
            BenchmarkValidationError(
                "name is required",
                field="name",
                value=benchmark.name,
            )
        )

    return errors


def _validate_version_format(benchmark: Benchmark) -> List[BenchmarkValidationError]:
    """Validate that version is a valid semantic version."""
    errors: List[BenchmarkValidationError] = []

    if not is_valid_version(benchmark.benchmark_version):
        errors.append(
            BenchmarkVersionError(
                "Invalid semantic version format",
                version=benchmark.benchmark_version,
            )
        )

    for case in benchmark.cases:
        metadata = case.benchmark_metadata
        if metadata.added_in_version and not is_valid_version(metadata.added_in_version):
            errors.append(
                BenchmarkVersionError(
                    f"Invalid added_in_version format for case {case.case_id}",
                    version=metadata.added_in_version,
                    context={"case_id": case.case_id},
                )
            )

        if metadata.last_modified_in_version and not is_valid_version(
            metadata.last_modified_in_version
        ):
            errors.append(
                BenchmarkVersionError(
                    f"Invalid last_modified_in_version format for case {case.case_id}",
                    version=metadata.last_modified_in_version,
                    context={"case_id": case.case_id},
                )
            )

        if metadata.deprecated_in_version and not is_valid_version(
            metadata.deprecated_in_version
        ):
            errors.append(
                BenchmarkVersionError(
                    f"Invalid deprecated_in_version format for case {case.case_id}",
                    version=metadata.deprecated_in_version,
                    context={"case_id": case.case_id},
                )
            )

    return errors


def _validate_tier_assignment(benchmark: Benchmark) -> List[BenchmarkValidationError]:
    """Validate that all cases have valid tier assignments.

    BenchmarkCase.tier is the single source of truth.
    """
    errors: List[BenchmarkValidationError] = []

    for case in benchmark.cases:
        tier = case.tier
        if tier not in VALID_TIERS:
            errors.append(
                BenchmarkValidationError(
                    f"Invalid tier for case {case.case_id}",
                    field="tier",
                    value=tier,
                    context={"case_id": case.case_id},
                )
            )

    return errors


def _validate_lifecycle_state(benchmark: Benchmark) -> List[BenchmarkValidationError]:
    """Validate case-level lifecycle state transitions.

    Rules:
        - If deprecated, deprecated_in_version must be set
        - added_in_version must be <= last_modified_in_version (if both set)
        - deprecated_in_version must be >= added_in_version (if both set)
    """
    errors: List[BenchmarkValidationError] = []

    for case in benchmark.cases:
        metadata = case.benchmark_metadata

        if metadata.is_deprecated and not metadata.deprecated_in_version:
            errors.append(
                BenchmarkValidationError(
                    f"Case {case.case_id} is deprecated but has no deprecated_in_version",
                    field="deprecated_in_version",
                    value=None,
                    context={"case_id": case.case_id},
                )
            )

        if metadata.added_in_version and metadata.last_modified_in_version:
            try:
                added = parse_version(metadata.added_in_version)
                modified = parse_version(metadata.last_modified_in_version)
                if added > modified:
                    errors.append(
                        BenchmarkValidationError(
                            f"added_in_version ({metadata.added_in_version}) "
                            f"is greater than last_modified_in_version ({metadata.last_modified_in_version}) "
                            f"for case {case.case_id}",
                            field="last_modified_in_version",
                            value=metadata.last_modified_in_version,
                            context={"case_id": case.case_id},
                        )
                    )
            except BenchmarkVersionError:
                pass

        if metadata.added_in_version and metadata.deprecated_in_version:
            try:
                added = parse_version(metadata.added_in_version)
                deprecated = parse_version(metadata.deprecated_in_version)
                if added > deprecated:
                    errors.append(
                        BenchmarkValidationError(
                            f"added_in_version ({metadata.added_in_version}) "
                            f"is greater than deprecated_in_version ({metadata.deprecated_in_version}) "
                            f"for case {case.case_id}",
                            field="deprecated_in_version",
                            value=metadata.deprecated_in_version,
                            context={"case_id": case.case_id},
                        )
                    )
            except BenchmarkVersionError:
                pass

    return errors


def _validate_case_integrity(benchmark: Benchmark) -> List[BenchmarkValidationError]:
    """Validate that all cases have required fields."""
    errors: List[BenchmarkValidationError] = []

    for case in benchmark.cases:
        if not case.case_id:
            errors.append(
                BenchmarkValidationError(
                    "case_id is required",
                    field="case_id",
                    value=case.case_id,
                    context={"case_id": case.case_id},
                )
            )

        if not case.category:
            errors.append(
                BenchmarkValidationError(
                    f"category is required for case {case.case_id}",
                    field="category",
                    value=case.category,
                    context={"case_id": case.case_id},
                )
            )

        if not case.intent:
            errors.append(
                BenchmarkValidationError(
                    f"intent is required for case {case.case_id}",
                    field="intent",
                    value=case.intent,
                    context={"case_id": case.case_id},
                )
            )

        if not case.user_message:
            errors.append(
                BenchmarkValidationError(
                    f"user_message is required for case {case.case_id}",
                    field="user_message",
                    value=case.user_message,
                    context={"case_id": case.case_id},
                )
            )

        if not case.expected_state:
            errors.append(
                BenchmarkValidationError(
                    f"expected_state is required for case {case.case_id}",
                    field="expected_state",
                    value=case.expected_state,
                    context={"case_id": case.case_id},
                )
            )

        if not case.expected_strategy:
            errors.append(
                BenchmarkValidationError(
                    f"expected_strategy is required for case {case.case_id}",
                    field="expected_strategy",
                    value=case.expected_strategy,
                    context={"case_id": case.case_id},
                )
            )

    return errors


def _validate_content_hash(benchmark: Benchmark) -> List[BenchmarkValidationError]:
    """Validate content hash.

    Benchmark.content_hash is the canonical source. If it is non-empty,
    the computed hash must match.
    """
    errors: List[BenchmarkValidationError] = []

    if benchmark.content_hash:
        from evaluation.benchmark.hashing import compute_content_hash

        computed_hash = compute_content_hash(benchmark)
        if computed_hash != benchmark.content_hash:
            errors.append(
                BenchmarkValidationError(
                    f"Content hash mismatch: expected {benchmark.content_hash}, "
                    f"got {computed_hash}",
                    field="content_hash",
                    value=benchmark.content_hash,
                    context={"computed_hash": computed_hash},
                )
            )

    return errors


def _validate_duplicate_case_ids(benchmark: Benchmark) -> List[BenchmarkValidationError]:
    """Validate that there are no duplicate case IDs."""
    errors: List[BenchmarkValidationError] = []

    case_ids = {}
    for case in benchmark.cases:
        if case.case_id in case_ids:
            errors.append(
                BenchmarkValidationError(
                    f"Duplicate case_id found: {case.case_id}",
                    field="case_id",
                    value=case.case_id,
                    context={"duplicate_count": case_ids[case.case_id] + 1},
                )
            )
        case_ids[case.case_id] = case_ids.get(case.case_id, 0) + 1

    return errors


def _validate_changelog_entries(benchmark: Benchmark) -> List[BenchmarkValidationError]:
    """Validate changelog entries."""
    errors: List[BenchmarkValidationError] = []

    for entry in benchmark.changelog:
        if not entry.version:
            errors.append(
                BenchmarkValidationError(
                    "version is required for changelog entry",
                    field="version",
                    value=entry.version,
                )
            )

        if entry.change_type not in VALID_CHANGE_TYPES:
            errors.append(
                BenchmarkValidationError(
                    f"Invalid change_type: {entry.change_type!r}. "
                    f"Must be one of: {sorted(VALID_CHANGE_TYPES)}",
                    field="change_type",
                    value=entry.change_type,
                )
            )

        if not entry.case_id:
            errors.append(
                BenchmarkValidationError(
                    "case_id is required for changelog entry",
                    field="case_id",
                    value=entry.case_id,
                )
            )

        if not entry.description:
            errors.append(
                BenchmarkValidationError(
                    "description is required for changelog entry",
                    field="description",
                    value=entry.description,
                )
            )

    return errors


def _validate_benchmark_lifecycle(
    benchmark: Benchmark,
) -> List[BenchmarkValidationError]:
    """Validate benchmark-level lifecycle state consistency.

    Rules:
        - RELEASED state requires a released date.
        - DEPRECATED state requires a deprecation_date.
        - released date must not be before created date.
        - deprecation_date must not be before released date.
    """
    errors: List[BenchmarkValidationError] = []

    state = benchmark.lifecycle_state

    if state == LifecycleState.RELEASED and not benchmark.released:
        errors.append(
            BenchmarkValidationError(
                "released date is required when lifecycle_state is 'released'",
                field="released",
                value=benchmark.released,
            )
        )

    if state == LifecycleState.DEPRECATED and not benchmark.deprecation_date:
        errors.append(
            BenchmarkValidationError(
                "deprecation_date is required when lifecycle_state is 'deprecated'",
                field="deprecation_date",
                value=benchmark.deprecation_date,
            )
        )

    if benchmark.released and benchmark.created:
        if benchmark.released < benchmark.created:
            errors.append(
                BenchmarkValidationError(
                    f"released date ({benchmark.released}) is before "
                    f"created date ({benchmark.created})",
                    field="released",
                    value=benchmark.released,
                    context={"created": benchmark.created},
                )
            )

    if benchmark.deprecation_date and benchmark.released:
        if benchmark.deprecation_date < benchmark.released:
            errors.append(
                BenchmarkValidationError(
                    f"deprecation_date ({benchmark.deprecation_date}) is before "
                    f"released date ({benchmark.released})",
                    field="deprecation_date",
                    value=benchmark.deprecation_date,
                    context={"released": benchmark.released},
                )
            )

    return errors


def _validate_memory_fields(benchmark: Benchmark) -> List[BenchmarkValidationError]:
    """Validate memory_expectations and session_scenario fields on cases.

    Performs schema validation for DM-6 memory benchmark fields:
        - memory_expectations: schema v1 validation
        - session_scenario: schema v1 validation

    Both fields are optional. Validation only runs when fields are present.
    """
    errors: List[BenchmarkValidationError] = []

    for case in benchmark.cases:
        errors.extend(
            validate_memory_expectations(case.memory_expectations, case.case_id)
        )
        errors.extend(validate_session_scenario(case.session_scenario, case.case_id))

    return errors


def load_benchmark(file_path: str) -> Benchmark:
    """Load a benchmark from a JSON file.

    Args:
        file_path: Path to the benchmark JSON file.

    Returns:
        A Benchmark object constructed from the JSON data.

    Raises:
        FileNotFoundError: If the file does not exist.
        json.JSONDecodeError: If the file contains invalid JSON.
        BenchmarkValidationError: If validation fails (aggregated errors).
        BenchmarkVersionError: If version format is invalid.
    """
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"Benchmark file not found: {file_path}")

    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)

    return _construct_benchmark(data)


def _construct_benchmark(data: Dict[str, Any]) -> Benchmark:
    """Construct a Benchmark object from parsed JSON data.

    Performs validation and raises aggregated errors if validation fails.
    """
    cases: List[BenchmarkCase] = []
    for case_data in data.get("cases", []):
        cases.append(_parse_benchmark_case(case_data))

    changelog: List[ChangelogEntry] = []
    for entry_data in data.get("changelog", []):
        changelog.append(_parse_changelog_entry(entry_data))

    # content_hash: top-level field is canonical; fall back to
    # metadata.content_hash for backward compatibility with older
    # benchmark files that stored it under metadata.
    content_hash = data.get("content_hash", "")
    if not content_hash:
        content_hash = data.get("metadata", {}).get("content_hash", "")

    # lifecycle_state: parse string into LifecycleState enum.
    lifecycle_state_str = data.get("lifecycle_state", LifecycleState.DRAFT.value)
    try:
        lifecycle_state = LifecycleState(lifecycle_state_str)
    except ValueError:
        raise BenchmarkValidationError(
            f"Invalid lifecycle_state: {lifecycle_state_str!r}. "
            f"Must be one of: {[s.value for s in LifecycleState]}",
            field="lifecycle_state",
            value=lifecycle_state_str,
        )

    benchmark = Benchmark(
        benchmark_name=data["benchmark_name"],
        benchmark_version=data["benchmark_version"],
        name=data["name"],
        description=data.get("description", ""),
        cases=cases,
        changelog=changelog,
        created=data.get("created", ""),
        released=data.get("released"),
        deprecation_date=data.get("deprecation_date"),
        lifecycle_state=lifecycle_state,
        content_hash=content_hash,
        updated_at=data.get("updated_at", ""),
        author=data.get("author", ""),
        metadata=data.get("metadata", {}),
    )

    validation_errors = validate_benchmark(benchmark)
    if validation_errors:
        error_messages = [str(err) for err in validation_errors]
        raise BenchmarkValidationError(
            f"Benchmark validation failed with {len(validation_errors)} errors: "
            f"{'; '.join(error_messages)}",
            context={"error_count": len(validation_errors)},
        )

    return benchmark
