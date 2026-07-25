"""Benchmark system data model layer.

Defines the core data structures for benchmark case storage, versioning,
and configuration. The Benchmark System serves as the baseline reference
for the Regression System, tracking Hope Engine's performance over time.

Design principles:
    - BenchmarkCase extends EvaluationCase for compatibility with metrics
    - All dataclasses are frozen (immutable after construction)
    - Dependency direction: benchmark → runner.models only
    - Versioning follows semantic versioning with tier-based categorization
"""

from evaluation.benchmark.models import (
    Benchmark,
    BenchmarkCase,
    BenchmarkCaseMetadata,
    BenchmarkTier,
    LifecycleState,
    ChangelogEntry,
    BenchmarkError,
    BenchmarkValidationError,
    BenchmarkVersionError,
    BenchmarkConfigError,
)
from evaluation.benchmark.version import (
    BenchmarkVersion,
    parse_version,
    compare_versions,
    is_comparable,
)
from evaluation.benchmark.config import BenchmarkConfig
from evaluation.benchmark.hashing import compute_content_hash, verify_content_hash
from evaluation.benchmark.loader import load_benchmark, validate_benchmark
from evaluation.benchmark.schemas import (
    validate_memory_expectations,
    validate_session_scenario,
)

__all__ = [
    "Benchmark",
    "BenchmarkCase",
    "BenchmarkCaseMetadata",
    "BenchmarkTier",
    "LifecycleState",
    "ChangelogEntry",
    "BenchmarkError",
    "BenchmarkValidationError",
    "BenchmarkVersionError",
    "BenchmarkConfigError",
    "BenchmarkVersion",
    "parse_version",
    "compare_versions",
    "is_comparable",
    "BenchmarkConfig",
    "compute_content_hash",
    "verify_content_hash",
    "load_benchmark",
    "validate_benchmark",
    "validate_memory_expectations",
    "validate_session_scenario",
]