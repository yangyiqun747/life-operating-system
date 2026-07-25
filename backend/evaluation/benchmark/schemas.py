"""
JSON Schema definitions and validators for memory benchmark fields.

Implements:
    - validate_memory_expectations(): Validate memory_expectations schema v1
    - validate_session_scenario(): Validate session_scenario schema v1

Schema versions follow ADR-DM6-1 and ADR-DM6-2 from DM-6 Memory Benchmark Contract.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from evaluation.benchmark.models import BenchmarkValidationError

VALID_SESSION_MODES = frozenset({
    "sequential",
    "isolated",
    "persistent",
})


def validate_memory_expectations(
    expectations: Optional[Dict[str, Any]],
    case_id: Optional[str] = None,
) -> List[BenchmarkValidationError]:
    """Validate memory_expectations schema v1.

    Schema v1 fields:
        - schema_version: str (required)
        - expected_retrieved_l3: list[str] or absent
        - expected_retrieved_l2: list[str] or absent
        - should_not_retrieve: list[str] or absent
        - expected_memory_types: list[str] or absent
        - notes: str or absent

    Args:
        expectations: The memory_expectations dict to validate.
        case_id: Optional case ID for error context.

    Returns:
        List of validation errors (empty if valid).
    """
    errors: List[BenchmarkValidationError] = []
    context = {"case_id": case_id} if case_id else {}

    if expectations is None:
        return errors

    if not isinstance(expectations, dict):
        errors.append(
            BenchmarkValidationError(
                "memory_expectations must be a dict",
                field="memory_expectations",
                value=type(expectations).__name__,
                context=context,
            )
        )
        return errors

    if "schema_version" not in expectations:
        errors.append(
            BenchmarkValidationError(
                "memory_expectations requires schema_version",
                field="memory_expectations.schema_version",
                value=None,
                context=context,
            )
        )
    else:
        schema_version = expectations["schema_version"]
        if not isinstance(schema_version, str):
            errors.append(
                BenchmarkValidationError(
                    "memory_expectations.schema_version must be a string",
                    field="memory_expectations.schema_version",
                    value=type(schema_version).__name__,
                    context=context,
                )
            )

    if "expected_retrieved_l3" in expectations:
        value = expectations["expected_retrieved_l3"]
        if not isinstance(value, list):
            errors.append(
                BenchmarkValidationError(
                    "memory_expectations.expected_retrieved_l3 must be a list",
                    field="memory_expectations.expected_retrieved_l3",
                    value=type(value).__name__,
                    context=context,
                )
            )
        else:
            for idx, item in enumerate(value):
                if not isinstance(item, str):
                    errors.append(
                        BenchmarkValidationError(
                            f"memory_expectations.expected_retrieved_l3[{idx}] must be a string",
                            field="memory_expectations.expected_retrieved_l3",
                            value=repr(item),
                            context=context,
                        )
                    )

    if "expected_retrieved_l2" in expectations:
        value = expectations["expected_retrieved_l2"]
        if not isinstance(value, list):
            errors.append(
                BenchmarkValidationError(
                    "memory_expectations.expected_retrieved_l2 must be a list",
                    field="memory_expectations.expected_retrieved_l2",
                    value=type(value).__name__,
                    context=context,
                )
            )
        else:
            for idx, item in enumerate(value):
                if not isinstance(item, str):
                    errors.append(
                        BenchmarkValidationError(
                            f"memory_expectations.expected_retrieved_l2[{idx}] must be a string",
                            field="memory_expectations.expected_retrieved_l2",
                            value=repr(item),
                            context=context,
                        )
                    )

    if "should_not_retrieve" in expectations:
        value = expectations["should_not_retrieve"]
        if not isinstance(value, list):
            errors.append(
                BenchmarkValidationError(
                    "memory_expectations.should_not_retrieve must be a list",
                    field="memory_expectations.should_not_retrieve",
                    value=type(value).__name__,
                    context=context,
                )
            )
        else:
            for idx, item in enumerate(value):
                if not isinstance(item, str):
                    errors.append(
                        BenchmarkValidationError(
                            f"memory_expectations.should_not_retrieve[{idx}] must be a string",
                            field="memory_expectations.should_not_retrieve",
                            value=repr(item),
                            context=context,
                        )
                    )

    if "expected_memory_types" in expectations:
        value = expectations["expected_memory_types"]
        if not isinstance(value, list):
            errors.append(
                BenchmarkValidationError(
                    "memory_expectations.expected_memory_types must be a list",
                    field="memory_expectations.expected_memory_types",
                    value=type(value).__name__,
                    context=context,
                )
            )
        else:
            for idx, item in enumerate(value):
                if not isinstance(item, str):
                    errors.append(
                        BenchmarkValidationError(
                            f"memory_expectations.expected_memory_types[{idx}] must be a string",
                            field="memory_expectations.expected_memory_types",
                            value=repr(item),
                            context=context,
                        )
                    )

    if "notes" in expectations:
        value = expectations["notes"]
        if not isinstance(value, str):
            errors.append(
                BenchmarkValidationError(
                    "memory_expectations.notes must be a string",
                    field="memory_expectations.notes",
                    value=type(value).__name__,
                    context=context,
                )
            )

    return errors


def validate_session_scenario(
    scenario: Optional[Dict[str, Any]],
    case_id: Optional[str] = None,
) -> List[BenchmarkValidationError]:
    """Validate session_scenario schema v1.

    Schema v1 fields:
        - scenario_id: str (required)
        - session_index: int (required, ≥1)
        - total_sessions: int (required, ≥1)
        - session_label: str or absent
        - session_mode: str (required, one of: sequential, isolated, persistent)
        - previous_session_summary: str or None or absent
        - expected_continuity_signals: list[str] or absent
        - memory_seed_incremental: list[dict] or absent

    Constraints:
        - session_index ≤ total_sessions

    Args:
        scenario: The session_scenario dict to validate.
        case_id: Optional case ID for error context.

    Returns:
        List of validation errors (empty if valid).
    """
    errors: List[BenchmarkValidationError] = []
    context = {"case_id": case_id} if case_id else {}

    if scenario is None:
        return errors

    if not isinstance(scenario, dict):
        errors.append(
            BenchmarkValidationError(
                "session_scenario must be a dict",
                field="session_scenario",
                value=type(scenario).__name__,
                context=context,
            )
        )
        return errors

    if "scenario_id" not in scenario:
        errors.append(
            BenchmarkValidationError(
                "session_scenario requires scenario_id",
                field="session_scenario.scenario_id",
                value=None,
                context=context,
            )
        )
    else:
        scenario_id = scenario["scenario_id"]
        if not isinstance(scenario_id, str) or not scenario_id:
            errors.append(
                BenchmarkValidationError(
                    "session_scenario.scenario_id must be a non-empty string",
                    field="session_scenario.scenario_id",
                    value=repr(scenario_id),
                    context=context,
                )
            )

    if "session_index" not in scenario:
        errors.append(
            BenchmarkValidationError(
                "session_scenario requires session_index",
                field="session_scenario.session_index",
                value=None,
                context=context,
            )
        )
    else:
        session_index = scenario["session_index"]
        if not isinstance(session_index, int):
            errors.append(
                BenchmarkValidationError(
                    "session_scenario.session_index must be an integer",
                    field="session_scenario.session_index",
                    value=type(session_index).__name__,
                    context=context,
                )
            )
        elif session_index < 1:
            errors.append(
                BenchmarkValidationError(
                    "session_scenario.session_index must be ≥ 1",
                    field="session_scenario.session_index",
                    value=session_index,
                    context=context,
                )
            )

    if "total_sessions" not in scenario:
        errors.append(
            BenchmarkValidationError(
                "session_scenario requires total_sessions",
                field="session_scenario.total_sessions",
                value=None,
                context=context,
            )
        )
    else:
        total_sessions = scenario["total_sessions"]
        if not isinstance(total_sessions, int):
            errors.append(
                BenchmarkValidationError(
                    "session_scenario.total_sessions must be an integer",
                    field="session_scenario.total_sessions",
                    value=type(total_sessions).__name__,
                    context=context,
                )
            )
        elif total_sessions < 1:
            errors.append(
                BenchmarkValidationError(
                    "session_scenario.total_sessions must be ≥ 1",
                    field="session_scenario.total_sessions",
                    value=total_sessions,
                    context=context,
                )
            )

    if (
        "session_index" in scenario
        and "total_sessions" in scenario
        and isinstance(scenario["session_index"], int)
        and isinstance(scenario["total_sessions"], int)
        and scenario["session_index"] > scenario["total_sessions"]
    ):
        errors.append(
            BenchmarkValidationError(
                f"session_scenario.session_index ({scenario['session_index']}) "
                f"must be ≤ session_scenario.total_sessions ({scenario['total_sessions']})",
                field="session_scenario.session_index",
                value=scenario["session_index"],
                context={**context, "total_sessions": scenario["total_sessions"]},
            )
        )

    if "session_mode" not in scenario:
        errors.append(
            BenchmarkValidationError(
                "session_scenario requires session_mode",
                field="session_scenario.session_mode",
                value=None,
                context=context,
            )
        )
    else:
        session_mode = scenario["session_mode"]
        if session_mode not in VALID_SESSION_MODES:
            errors.append(
                BenchmarkValidationError(
                    f"session_scenario.session_mode '{session_mode}' is not valid. "
                    f"Must be one of: {sorted(VALID_SESSION_MODES)}",
                    field="session_scenario.session_mode",
                    value=session_mode,
                    context=context,
                )
            )

    if "session_label" in scenario:
        value = scenario["session_label"]
        if not isinstance(value, str):
            errors.append(
                BenchmarkValidationError(
                    "session_scenario.session_label must be a string",
                    field="session_scenario.session_label",
                    value=type(value).__name__,
                    context=context,
                )
            )

    if "previous_session_summary" in scenario:
        value = scenario["previous_session_summary"]
        if value is not None and not isinstance(value, str):
            errors.append(
                BenchmarkValidationError(
                    "session_scenario.previous_session_summary must be a string or null",
                    field="session_scenario.previous_session_summary",
                    value=type(value).__name__,
                    context=context,
                )
            )

    if "expected_continuity_signals" in scenario:
        value = scenario["expected_continuity_signals"]
        if not isinstance(value, list):
            errors.append(
                BenchmarkValidationError(
                    "session_scenario.expected_continuity_signals must be a list",
                    field="session_scenario.expected_continuity_signals",
                    value=type(value).__name__,
                    context=context,
                )
            )
        else:
            for idx, item in enumerate(value):
                if not isinstance(item, str):
                    errors.append(
                        BenchmarkValidationError(
                            f"session_scenario.expected_continuity_signals[{idx}] must be a string",
                            field="session_scenario.expected_continuity_signals",
                            value=repr(item),
                            context=context,
                        )
                    )

    if "memory_seed_incremental" in scenario:
        value = scenario["memory_seed_incremental"]
        if not isinstance(value, list):
            errors.append(
                BenchmarkValidationError(
                    "session_scenario.memory_seed_incremental must be a list",
                    field="session_scenario.memory_seed_incremental",
                    value=type(value).__name__,
                    context=context,
                )
            )

    return errors