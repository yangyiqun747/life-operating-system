"""
Benchmark data models.

Defines the core data structures for the Benchmark System:
    BenchmarkTier     — canonical tier values (single source of truth)
    LifecycleState    — canonical lifecycle states
    BenchmarkCase     — evaluation case extended with benchmark metadata
    BenchmarkCaseMetadata — versioning and tier metadata for each case
    ChangelogEntry    — record of changes between versions
    Benchmark         — top-level benchmark container

All dataclasses are frozen (immutable after construction) ensuring
benchmark results are reproducible and auditable.

Dependency: BenchmarkCase extends EvaluationCase from runner.models.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Dict, List, Optional


# ---------------------------------------------------------------------------
# Canonical tier definition — single source of truth
# ---------------------------------------------------------------------------


class BenchmarkTier(StrEnum):
    """Canonical benchmark tier values.

    String values conform to the Benchmark Specification §5.2.
    Regression testing performs exact string comparison against these
    values, so they must never be changed to non-canonical forms.
    """

    CORE = "core"
    EDGE = "edge"
    COVERAGE = "coverage"


# ---------------------------------------------------------------------------
# Valid domain constants (derived from BenchmarkTier)
# ---------------------------------------------------------------------------

VALID_TIERS = frozenset(tier.value for tier in BenchmarkTier)

TIER_WEIGHTS: Dict[str, float] = {
    BenchmarkTier.CORE.value: 1.0,
    BenchmarkTier.COVERAGE.value: 0.5,
    BenchmarkTier.EDGE.value: 0.25,
}

VALID_CHANGE_TYPES = frozenset({
    "added",
    "modified",
    "removed",
    "renamed",
    "moved",
})


# ---------------------------------------------------------------------------
# Canonical lifecycle state definition
# ---------------------------------------------------------------------------


class LifecycleState(StrEnum):
    """Canonical benchmark lifecycle states.

    String values conform to the Benchmark Specification §5.1.
    Regression testing performs exact string comparison against these
    values, so they must never be changed to non-canonical forms.
    """

    DRAFT = "draft"
    RELEASED = "released"
    DEPRECATED = "deprecated"
    RETIRED = "retired"


# ======================================================================
# BenchmarkCaseMetadata
# ======================================================================


@dataclass(frozen=True)
class BenchmarkCaseMetadata:
    """Versioning and tier metadata for a single benchmark case.

    Tracks when a case was added, modified, and which tier it belongs to.

    Attributes:
        tier: Benchmark tier ("core" | "edge" | "coverage").
        added_in_version: Version when this case was first added.
        last_modified_in_version: Version when this case was last modified.
        deprecated_in_version: Optional version when deprecated (null = active).
        tags: Optional tags for categorization beyond tier.
        tier_weight: Weight multiplier for this case in composite scoring.
    """

    tier: str = BenchmarkTier.CORE.value
    added_in_version: str = ""
    last_modified_in_version: str = ""
    deprecated_in_version: Optional[str] = None
    tags: List[str] = field(default_factory=list)

    @property
    def tier_weight(self) -> float:
        """Weight multiplier for this case's tier."""
        return TIER_WEIGHTS.get(self.tier, 1.0)

    @property
    def is_deprecated(self) -> bool:
        """True when this case has been deprecated."""
        return self.deprecated_in_version is not None


# ======================================================================
# BenchmarkCase
# ======================================================================


@dataclass(frozen=True)
class BenchmarkCase:
    """An evaluation case extended with benchmark-specific metadata.

    Extends EvaluationCase by adding benchmark metadata while maintaining
    compatibility with Metric.score(case, result). BenchmarkCase can be
    used wherever an EvaluationCase is accepted.

    Attributes:
        case_id: Unique case identifier.
        category: Top-level category, e.g. "Everyday Venting".
        intent: Conversation intent label.
        user_profile: Dict with age_group, gender, personality, etc.
        user_message: The primary user message text.
        expected_state: Expected StateManager classification.
        expected_strategy: Expected StrategySelector output.
        expected_response_characteristics: Behaviours Hope should exhibit.
        difficulty: "Easy" | "Medium" | "Hard" | "Expert".
        benchmark_metadata: Benchmark-specific versioning and tier metadata.
        messages: Full message list for multi-turn cases.
        conversation_context: Optional preamble for multi-turn context.
        secondary_tags: Optional enrichment tags.
        evaluation_notes: Human-readable evaluation guidance.
        metadata: Extension point for future versions.
    """

    case_id: str
    category: str
    intent: str
    user_profile: Dict[str, str]
    user_message: str
    expected_state: str
    expected_strategy: str
    expected_response_characteristics: List[str]
    difficulty: str = "Medium"
    benchmark_metadata: BenchmarkCaseMetadata = field(
        default_factory=BenchmarkCaseMetadata
    )
    messages: Optional[List[str]] = None
    conversation_context: Optional[str] = None
    secondary_tags: List[str] = field(default_factory=list)
    evaluation_notes: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)

    memory_expectations: Optional[Dict[str, Any]] = None
    session_scenario: Optional[Dict[str, Any]] = None

    @property
    def is_multi_turn(self) -> bool:
        """True when the case has multiple user messages."""
        return self.messages is not None and len(self.messages) > 1

    @property
    def all_messages(self) -> List[str]:
        """All user messages in order (single or multi-turn)."""
        if self.messages:
            return list(self.messages)
        return [self.user_message]

    @property
    def tier(self) -> str:
        """Convenience property for accessing tier from metadata."""
        return self.benchmark_metadata.tier

    @property
    def tier_weight(self) -> float:
        """Convenience property for accessing tier weight."""
        return self.benchmark_metadata.tier_weight

    def to_evaluation_case(self):
        """Convert to an EvaluationCase for use with Metric.score().

        Returns an EvaluationCase instance populated from this BenchmarkCase's
        standard fields. Benchmark-specific fields are stored in the
        EvaluationCase's ``metadata`` dict under the ``_benchmark`` key.
        """
        from evaluation.runner.models import EvaluationCase

        return EvaluationCase(
            case_id=self.case_id,
            category=self.category,
            intent=self.intent,
            user_profile=dict(self.user_profile),
            user_message=self.user_message,
            expected_state=self.expected_state,
            expected_strategy=self.expected_strategy,
            expected_response_characteristics=(
                list(self.expected_response_characteristics)
            ),
            difficulty=self.difficulty,
            messages=(
                list(self.messages) if self.messages else None
            ),
            conversation_context=self.conversation_context,
            secondary_tags=list(self.secondary_tags),
            evaluation_notes=self.evaluation_notes,
            memory_expectations=self.memory_expectations,
            metadata={
                **self.metadata,
                "_benchmark": {
                    "tier": self.benchmark_metadata.tier,
                    "tier_weight": self.benchmark_metadata.tier_weight,
                    "added_in_version": self.benchmark_metadata.added_in_version,
                    "last_modified_in_version": (
                        self.benchmark_metadata.last_modified_in_version
                    ),
                    "deprecated_in_version": (
                        self.benchmark_metadata.deprecated_in_version
                    ),
                    "tags": list(self.benchmark_metadata.tags),
                },
                "session_scenario": self.session_scenario,
            },
        )


# ======================================================================
# ChangelogEntry
# ======================================================================


@dataclass(frozen=True)
class ChangelogEntry:
    """A single entry in the benchmark version changelog.

    Records what changed, why, and who made the change.

    Attributes:
        version: The version this change was introduced in.
        change_type: Type of change ("added" | "modified" | "removed" |
            "renamed" | "moved").
        case_id: The case ID affected by this change.
        description: Human-readable description of the change.
        rationale: Why this change was made (optional but recommended).
        author: Identifier of the person who made the change.
        timestamp: ISO 8601 timestamp of the change.
    """

    version: str
    change_type: str
    case_id: str
    description: str
    rationale: str = ""
    author: str = ""
    timestamp: str = ""


# ======================================================================
# Benchmark
# ======================================================================


@dataclass(frozen=True)
class Benchmark:
    """Top-level benchmark container.

    A frozen snapshot of benchmark cases, metadata, and versioning
    information. Serves as the baseline for regression testing.

    Field contract conforms to Benchmark Specification §5.1.

    Attributes:
        benchmark_name: Unique identifier for this benchmark.
        benchmark_version: Semantic version string (e.g., "1.0.0").
        name: Human-readable name.
        description: Human-readable description of the benchmark's purpose.
        cases: List of benchmark cases.
        changelog: Version history entries.
        created: ISO 8601 timestamp of creation.
        released: ISO 8601 timestamp of release (None if not yet released).
        deprecation_date: ISO 8601 timestamp of deprecation
            (None if not deprecated).
        lifecycle_state: Canonical lifecycle state of this benchmark.
        content_hash: SHA-256 content hash of the cases array (first-class
            field; no longer stored in metadata).
        updated_at: ISO 8601 timestamp of last update.
        author: Identifier of the benchmark owner.
        metadata: Extension point for additional information.
    """

    benchmark_name: str
    benchmark_version: str
    name: str
    description: str = ""
    cases: List[BenchmarkCase] = field(default_factory=list)
    changelog: List[ChangelogEntry] = field(default_factory=list)
    created: str = ""
    released: Optional[str] = None
    deprecation_date: Optional[str] = None
    lifecycle_state: LifecycleState = LifecycleState.DRAFT
    content_hash: str = ""
    updated_at: str = ""
    author: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)

    # ------------------------------------------------------------------
    # Deprecated backward-compatibility aliases (read-only)
    # ------------------------------------------------------------------

    @property
    def benchmark_id(self) -> str:
        """Deprecated alias for ``benchmark_name``.

        Provided for temporary backward compatibility. New code must
        use ``benchmark_name`` directly.
        """
        return self.benchmark_name

    @property
    def version(self) -> str:
        """Deprecated alias for ``benchmark_version``.

        Provided for temporary backward compatibility. New code must
        use ``benchmark_version`` directly.
        """
        return self.benchmark_version

    @property
    def created_at(self) -> str:
        """Deprecated alias for ``created``.

        Provided for temporary backward compatibility. New code must
        use ``created`` directly.
        """
        return self.created

    # ------------------------------------------------------------------
    # Derived tier information (no duplicated tier authority)
    # ------------------------------------------------------------------

    @property
    def tiers(self) -> List[str]:
        """Canonical tier values present in this benchmark's cases.

        Derived from ``BenchmarkCase.tier`` values, filtered against
        the canonical ``BenchmarkTier`` definitions. Tier authority is
        not duplicated: ``BenchmarkTier`` and ``TIER_WEIGHTS`` remain
        the single source of truth.
        """
        present = {
            case.tier for case in self.cases if case.tier in VALID_TIERS
        }
        return [
            tier.value for tier in BenchmarkTier if tier.value in present
        ]

    @property
    def core_cases(self) -> List[BenchmarkCase]:
        """All cases in the core tier."""
        return [case for case in self.cases if case.tier == BenchmarkTier.CORE.value]

    @property
    def coverage_cases(self) -> List[BenchmarkCase]:
        """All cases in the coverage tier."""
        return [
            case for case in self.cases if case.tier == BenchmarkTier.COVERAGE.value
        ]

    @property
    def edge_cases(self) -> List[BenchmarkCase]:
        """All cases in the edge tier."""
        return [case for case in self.cases if case.tier == BenchmarkTier.EDGE.value]

    @property
    def active_cases(self) -> List[BenchmarkCase]:
        """All non-deprecated cases."""
        return [case for case in self.cases if not case.benchmark_metadata.is_deprecated]

    @property
    def deprecated_cases(self) -> List[BenchmarkCase]:
        """All deprecated cases."""
        return [case for case in self.cases if case.benchmark_metadata.is_deprecated]

    @property
    def case_count_by_tier(self) -> Dict[str, int]:
        """Number of cases per tier."""
        return {
            BenchmarkTier.CORE.value: len(self.core_cases),
            BenchmarkTier.COVERAGE.value: len(self.coverage_cases),
            BenchmarkTier.EDGE.value: len(self.edge_cases),
        }

    def get_case_by_id(self, case_id: str) -> Optional[BenchmarkCase]:
        """Return the case with the given ID, or None if not found."""
        for case in self.cases:
            if case.case_id == case_id:
                return case
        return None

    def get_cases_by_category(self, category: str) -> List[BenchmarkCase]:
        """Return all cases in the given category."""
        return [case for case in self.cases if case.category == category]

    def get_cases_by_tier(self, tier: str) -> List[BenchmarkCase]:
        """Return all cases in the given tier."""
        if tier not in VALID_TIERS:
            raise ValueError(
                f"tier '{tier}' is not valid. "
                f"Must be one of: {sorted(VALID_TIERS)}"
            )
        return [case for case in self.cases if case.tier == tier]


# ======================================================================
# Error Hierarchy
# ======================================================================


class BenchmarkError(Exception):
    """Base exception for all benchmark-related errors."""

    def __init__(self, message: str, context: Optional[Dict[str, Any]] = None):
        super().__init__(message)
        self.context = context or {}
        self.message = message

    def __str__(self) -> str:
        if self.context:
            context_str = " ".join(
                f"{k}={v!r}" for k, v in self.context.items()
            )
            return f"{self.message} [{context_str}]"
        return self.message


class BenchmarkValidationError(BenchmarkError):
    """Raised when benchmark data fails validation."""

    def __init__(
        self,
        message: str,
        field: Optional[str] = None,
        value: Optional[Any] = None,
        context: Optional[Dict[str, Any]] = None,
    ):
        super().__init__(message, context)
        self.field = field
        self.value = value

    def __str__(self) -> str:
        parts = [self.message]
        if self.field is not None:
            parts.append(f"field={self.field!r}")
        if self.value is not None:
            parts.append(f"value={self.value!r}")
        if self.context:
            parts.append(
                " ".join(f"{k}={v!r}" for k, v in self.context.items())
            )
        return " ".join(parts)


class BenchmarkVersionError(BenchmarkError):
    """Raised when version parsing or comparison fails."""

    def __init__(
        self,
        message: str,
        version: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None,
    ):
        super().__init__(message, context)
        self.version = version

    def __str__(self) -> str:
        parts = [self.message]
        if self.version is not None:
            parts.append(f"version={self.version!r}")
        if self.context:
            parts.append(
                " ".join(f"{k}={v!r}" for k, v in self.context.items())
            )
        return " ".join(parts)


class BenchmarkConfigError(BenchmarkError):
    """Raised when benchmark configuration is invalid."""

    def __init__(
        self,
        message: str,
        config_key: Optional[str] = None,
        config_value: Optional[Any] = None,
        context: Optional[Dict[str, Any]] = None,
    ):
        super().__init__(message, context)
        self.config_key = config_key
        self.config_value = config_value

    def __str__(self) -> str:
        parts = [self.message]
        if self.config_key is not None:
            parts.append(f"key={self.config_key!r}")
        if self.config_value is not None:
            parts.append(f"value={self.config_value!r}")
        if self.context:
            parts.append(
                " ".join(f"{k}={v!r}" for k, v in self.context.items())
            )
        return " ".join(parts)