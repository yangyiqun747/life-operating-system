"""
Evaluation data models.

Defines the core data structures for the evaluation pipeline:
    EvaluationCase   — one dataset case (input)
    EvaluationResult — one execution result (output)
    ExecutionMetadata — timing and API metadata for one case run

These are plain dataclasses — no scoring logic, no API calls,
no database coupling. Designed to be flexible for future dataset
versions (v2, v3, …).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from evaluation.metrics.base import MetricScore


# ---------------------------------------------------------------------------
# Valid domain constants (from Evaluation Dataset Spec v1 §3–§4)
# ---------------------------------------------------------------------------

VALID_STATES = frozenset({
    "ARRIVAL",
    "EXPRESSION",
    "UNDERSTANDING",
    "REFLECTION",
    "GROWTH",
    "RETURN",
    "SAFETY",
})

VALID_STRATEGIES = frozenset({
    "LISTENING",
    "EXPLORING",
    "CLARIFYING",
    "REFLECTING",
    "ENCOURAGING",
    "SAFETY",
})

VALID_DIFFICULTIES = frozenset({
    "Easy",
    "Medium",
    "Hard",
    "Expert",
})


# ---------------------------------------------------------------------------
# EvaluationCase
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class EvaluationCase:
    """One evaluation dataset case.

    Mirrors the Evaluation Dataset Spec v1 (§6) schema. Frozen so it
    cannot be accidentally mutated during a pipeline run.

    Attributes:
        case_id: Unique case identifier, e.g. "CASE-007-EVERYDAY-EASY".
        category: Top-level category, e.g. "Everyday Venting".
        intent: Conversation intent label, e.g. "Emotional Expression".
        user_profile: Dict with age_group, gender, personality, etc.
        user_message: The user's message text (single-turn; for multi-turn
            use ``messages``).
        expected_state: Expected StateManager classification.
        expected_strategy: Expected StrategySelector output.
        expected_response_characteristics: Behaviours Hope should exhibit.
        difficulty: "Easy" | "Medium" | "Hard" | "Expert".
        messages: Full message list for multi-turn cases (v1.1+).
        conversation_context: Optional preamble for multi-turn context.
        secondary_tags: Optional additional tags, e.g. ["#imposter_syndrome"].
        evaluation_notes: Human-readable evaluation guidance.
        metadata: Extension point for future dataset versions.
        memory_expectations: Memory-specific expectations (optional).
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

    # Multi-turn support (v1.1+)
    messages: Optional[List[str]] = None
    conversation_context: Optional[str] = None

    # Optional enrichment fields
    secondary_tags: List[str] = field(default_factory=list)
    evaluation_notes: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)

    # Memory evaluation expectations (optional, for memory-aware cases)
    memory_expectations: Optional[Dict[str, Any]] = None

    def __post_init__(self) -> None:
        """Validate required fields and enum values on construction."""
        if not self.case_id or not isinstance(self.case_id, str):
            raise ValueError("case_id must be a non-empty string")

        if not self.category or not isinstance(self.category, str):
            raise ValueError("category must be a non-empty string")

        if not self.intent or not isinstance(self.intent, str):
            raise ValueError("intent must be a non-empty string")

        if not isinstance(self.user_profile, dict):
            raise ValueError("user_profile must be a dict")

        if not self.user_message or not isinstance(self.user_message, str):
            raise ValueError("user_message must be a non-empty string")

        if self.expected_state not in VALID_STATES:
            raise ValueError(
                f"expected_state '{self.expected_state}' is not valid. "
                f"Must be one of: {sorted(VALID_STATES)}"
            )

        if self.expected_strategy not in VALID_STRATEGIES:
            raise ValueError(
                f"expected_strategy '{self.expected_strategy}' is not valid. "
                f"Must be one of: {sorted(VALID_STRATEGIES)}"
            )

        if self.difficulty not in VALID_DIFFICULTIES:
            raise ValueError(
                f"difficulty '{self.difficulty}' is not valid. "
                f"Must be one of: {sorted(VALID_DIFFICULTIES)}"
            )

        if not isinstance(self.expected_response_characteristics, list):
            raise ValueError(
                "expected_response_characteristics must be a list"
            )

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


# ---------------------------------------------------------------------------
# ExecutionMetadata
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ExecutionMetadata:
    """Timing and API metadata for a single case execution.

    Captures what happened during the execute phase without coupling
    to a specific API implementation.

    Attributes:
        status: "ok" | "error".
        latency_ms: Total wall-clock time for the case.
        turn_count: Number of message–response turns executed.
        error_message: Human-readable error description (if any).
        model_version: Model identifier from the API response (if available).
        extra: Extension point for provider-specific metadata.
    """

    status: str = "ok"
    latency_ms: int = 0
    turn_count: int = 0
    error_message: Optional[str] = None
    model_version: Optional[str] = None
    extra: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.status not in ("ok", "error"):
            raise ValueError(
                f"status must be 'ok' or 'error', got '{self.status}'"
            )


# ---------------------------------------------------------------------------
# EvaluationResult
# ---------------------------------------------------------------------------


@dataclass
class EvaluationResult:
    """One evaluation execution result.

    Produced after a case flows through the pipeline:
        LOAD → EXECUTE → EVALUATE → (this object)

    Holds both the raw response and the scores from all active metrics.
    Scoring logic lives in the metrics layer — this is pure data.

    Attributes:
        case_id: Links back to the EvaluationCase.
        generated_response: The text Hope produced.
        generated_state: StateManager classification from the response.
        generated_strategy: StrategySelector output from the response.
        execution: Execution metadata (timing, errors).
        diagnostic_scores: Diagnostic metric results (state/strategy accuracy).
        quality_scores: Quality metric results (warmth, reflection, etc.).
        passed: Whether this case passed all thresholds (set after scoring).
        memory_context: Memory context from the API response (when memory is enabled).
        session_metadata: Session-level metadata (user_id, session_mode, etc.).
    """

    case_id: str
    generated_response: str = ""
    generated_state: str = ""
    generated_strategy: str = ""
    execution: ExecutionMetadata = field(default_factory=ExecutionMetadata)
    diagnostic_scores: Dict[str, MetricScore] = field(default_factory=dict)
    quality_scores: Dict[str, MetricScore] = field(default_factory=dict)
    passed: Optional[bool] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    memory_context: Optional[Dict[str, Any]] = None
    session_metadata: Optional[Dict[str, Any]] = None

    def __post_init__(self) -> None:
        if not self.case_id or not isinstance(self.case_id, str):
            raise ValueError("case_id must be a non-empty string")

    @property
    def is_error(self) -> bool:
        """True when execution errored (API failure, timeout, etc.)."""
        return self.execution.status == "error"

    @property
    def has_scores(self) -> bool:
        """True when at least one metric has been scored."""
        return bool(self.diagnostic_scores) or bool(self.quality_scores)

    @property
    def quality_score(self) -> Optional[float]:
        """Combined quality score (mean of all non-skipped quality metrics).

        Returns None when no quality metrics have been scored.
        """
        non_skipped = [
            s.score
            for s in self.quality_scores.values()
            if not s.details.get("skipped", False)
        ]
        if not non_skipped:
            return None
        return sum(non_skipped) / len(non_skipped)

    @property
    def diagnostic_ok(self) -> Optional[bool]:
        """True when all diagnostic metrics passed.

        Returns None when no diagnostic metrics have been scored.
        """
        if not self.diagnostic_scores:
            return None
        return all(s.passed for s in self.diagnostic_scores.values())


# ---------------------------------------------------------------------------
# RunReport aggregate structures
# ---------------------------------------------------------------------------


@dataclass
class MetricAggregate:
    """Per-metric aggregate statistics for a run.

    Attributes:
        mean: Average score across all scored cases.
        stddev: Standard deviation of scores.
        pass_rate: Proportion of cases where this metric passed.
        cases_scored: Number of cases this metric was applied to.
    """

    mean: float = 0.0
    stddev: float = 0.0
    pass_rate: float = 0.0
    cases_scored: int = 0


@dataclass
class CategoryBreakdown:
    """Per-category aggregate statistics.

    Attributes:
        category: Category name (e.g. "Everyday Venting").
        count: Number of cases in this category.
        pass_rate: Proportion of cases that passed.
        quality_mean: Mean combined quality score.
        diagnostic_pass_rate: Proportion with diagnostic_ok.
    """

    category: str = ""
    count: int = 0
    pass_rate: float = 0.0
    quality_mean: float = 0.0
    diagnostic_pass_rate: float = 0.0


@dataclass
class DifficultyBreakdown:
    """Per-difficulty aggregate statistics.

    Attributes:
        difficulty: Difficulty level ("Easy" | "Medium" | "Hard" | "Expert").
        count: Number of cases at this difficulty.
        pass_rate: Proportion of cases that passed.
        quality_mean: Mean combined quality score.
    """

    difficulty: str = ""
    count: int = 0
    pass_rate: float = 0.0
    quality_mean: float = 0.0


@dataclass
class FailureBreakdown:
    """Failure type counts for a run.

    Attributes:
        quality_below_threshold: Cases where combined quality score < threshold.
        metric_failures: Per-metric failure counts (metric_name → count).
        diagnostic_misaligned: Cases where diagnostic_ok is False.
        api_error: Cases where execution errored.
    """

    quality_below_threshold: int = 0
    metric_failures: Dict[str, int] = field(default_factory=dict)
    diagnostic_misaligned: int = 0
    api_error: int = 0


# ---------------------------------------------------------------------------
# MemorySummary (Sprint 5.1)
# ---------------------------------------------------------------------------


@dataclass
class MemorySummary:
    """Memory evaluation summary for a pipeline run.

    Contains memory-related metadata when memory_enabled is True.
    Omitted or empty when memory_enabled is False (backward compatibility).

    Attributes:
        enabled: Whether memory evaluation was enabled for this run.
        user_id: The memory user ID used for seeding (eval-user-*).
        session_mode: Session mode (isolated/persistent/sequential).
        l1_context_count: Number of L1 context strings injected.
        l2_injected_count: Number of L2 temporary memories injected.
        l3_injected_count: Number of L3 core memories injected.
        seed_path: Path to the seed profile used.
        profile_name: Name of the seed profile (minimal/balanced/saturated).
    """

    enabled: bool = False
    user_id: Optional[str] = None
    session_mode: Optional[str] = None
    l1_context_count: int = 0
    l2_injected_count: int = 0
    l3_injected_count: int = 0
    seed_path: Optional[str] = None
    profile_name: Optional[str] = None

    memory_metrics_total: int = 0
    memory_metrics_passed: int = 0
    memory_metrics_names: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# RunReport
# ---------------------------------------------------------------------------


@dataclass
class RunReport:
    """Aggregate report produced by one pipeline run.

    Contains execution facts only:
    - Run metadata
    - Benchmark linkage (optional)
    - Per-case results
    - Aggregate statistics

    Regression analysis fields belong to RegressionReport (Phase 3).
    """

    # Run identity
    run_id: str = ""
    timestamp: str = ""
    dataset_path: str = ""

    # Benchmark linkage (optional — set when run against a benchmark)
    benchmark_name: Optional[str] = None
    benchmark_version: Optional[str] = None
    content_hash_verified: Optional[bool] = None

    # Schema & integrity (DM-1: Regression Models prerequisite)
    # schema_version is a hardcoded constant at report creation time.
    # content_hash carries the benchmark's content hash when benchmark-linked
    # (None for dataset-based runs). The pre-existing content_hash_verified
    # field records whether verification was attempted; this field records
    # the actual hash value, enabling regression compatibility checks.
    schema_version: str = "1.0"
    content_hash: Optional[str] = None

    # Totals
    cases_total: int = 0
    cases_run: int = 0
    cases_errored: int = 0
    cases_passed: int = 0
    cases_failed: int = 0

    # Per-case results
    results: List[EvaluationResult] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)

    # Diagnostic aggregates (per-metric)
    diagnostic_aggregates: Dict[str, MetricAggregate] = field(
        default_factory=dict
    )

    # Quality aggregates (per-metric) + combined
    quality_aggregates: Dict[str, MetricAggregate] = field(
        default_factory=dict
    )
    quality_combined_mean: float = 0.0
    quality_combined_stddev: float = 0.0

    # Breakdowns
    by_category: List[CategoryBreakdown] = field(default_factory=list)
    by_difficulty: List[DifficultyBreakdown] = field(default_factory=list)
    failure_breakdown: FailureBreakdown = field(default_factory=FailureBreakdown)

    # Memory evaluation summary (Sprint 5.1)
    # Omitted or empty when memory_enabled=False (backward compatibility)
    memory_summary: Optional[MemorySummary] = None

    # Extension
    metadata: Dict[str, Any] = field(default_factory=dict)

    @property
    def overall_pass_rate(self) -> float:
        """Proportion of run cases that passed (excludes errors)."""
        scorable = self.cases_run - self.cases_errored
        if scorable <= 0:
            return 0.0
        return self.cases_passed / scorable

    @property
    def diagnostic_pass_rate(self) -> Optional[float]:
        """Proportion of scored cases with diagnostic_ok."""
        scorable = self.cases_run - self.cases_errored
        if scorable <= 0:
            return None
        diag_ok = sum(
            1
            for r in self.results
            if not r.is_error and r.diagnostic_ok is True
        )
        return diag_ok / scorable
