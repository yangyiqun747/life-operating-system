"""
Benchmark content hashing utilities.

Implements canonical hashing procedure for benchmark cases:
    - SHA-256 hash algorithm
    - UTF-8 encoding
    - Sorted JSON keys for deterministic serialization
    - Compact separators (no spaces)
    - Hash only the cases array
    - Exclude metadata fields from hash calculation

This ensures benchmark integrity and enables content-based comparison
between benchmark versions.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any, Dict, List

from evaluation.benchmark.models import Benchmark, BenchmarkCase, BenchmarkCaseMetadata


def _case_to_hashable_dict(case: BenchmarkCase) -> Dict[str, Any]:
    """Convert a BenchmarkCase to a hashable dictionary representation.

    Excludes:
        - metadata field
        - benchmark_metadata.tags field

    The resulting dict contains only the core evaluation fields that
    affect benchmark behavior and results.
    """
    return {
        "case_id": case.case_id,
        "category": case.category,
        "intent": case.intent,
        "user_profile": case.user_profile,
        "user_message": case.user_message,
        "expected_state": case.expected_state,
        "expected_strategy": case.expected_strategy,
        "expected_response_characteristics": case.expected_response_characteristics,
        "difficulty": case.difficulty,
        "benchmark_metadata": _metadata_to_hashable_dict(case.benchmark_metadata),
        "messages": case.messages,
        "conversation_context": case.conversation_context,
        "secondary_tags": case.secondary_tags,
        "evaluation_notes": case.evaluation_notes,
        "memory_expectations": case.memory_expectations,
        "session_scenario": case.session_scenario,
    }


def _metadata_to_hashable_dict(metadata: BenchmarkCaseMetadata) -> Dict[str, Any]:
    """Convert BenchmarkCaseMetadata to a hashable dictionary.

    Excludes the 'tags' field to ensure hash stability across
    non-functional metadata changes.
    """
    return {
        "tier": metadata.tier,
        "added_in_version": metadata.added_in_version,
        "last_modified_in_version": metadata.last_modified_in_version,
        "deprecated_in_version": metadata.deprecated_in_version,
    }


def compute_content_hash(benchmark: Benchmark) -> str:
    """Compute the SHA-256 content hash of a benchmark's cases.

    The hash is computed over only the cases array, excluding:
        - Top-level benchmark metadata (benchmark_id, name, description, etc.)
        - Benchmark-level metadata dict
        - Case-level metadata dict
        - BenchmarkCaseMetadata.tags

    This ensures that:
        1. Hash changes only when case content changes
        2. Non-functional metadata changes don't affect the hash
        3. The hash is deterministic and reproducible

    Args:
        benchmark: The benchmark to hash.

    Returns:
        Hexadecimal SHA-256 hash string (64 characters).
    """
    cases_data = [_case_to_hashable_dict(case) for case in benchmark.cases]

    json_string = json.dumps(
        cases_data,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )

    hash_bytes = hashlib.sha256(json_string.encode("utf-8")).digest()

    return hash_bytes.hex()


def verify_content_hash(benchmark: Benchmark, expected_hash: str) -> bool:
    """Verify that a benchmark's content matches the expected hash.

    Args:
        benchmark: The benchmark to verify.
        expected_hash: The expected SHA-256 hash (hexadecimal).

    Returns:
        True if the computed hash matches the expected hash, False otherwise.
    """
    computed_hash = compute_content_hash(benchmark)
    return computed_hash == expected_hash