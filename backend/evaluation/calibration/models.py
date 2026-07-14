"""
Calibration data models.

Defines the core data structures for the Calibration System:
    GoldResponse   — a known-quality response with rationale
    ScoreRange     — expected score bounds for a quality level
    MetricRange    — per-metric expected score ranges across quality levels
    GoldCase       — an evaluation case extended with calibration ground truth

These are frozen dataclasses — immutable after construction — ensuring
calibration results are reproducible and auditable.

Design (from CALIBRATION_FRAMEWORK_SPECIFICATION.md §2):
    GoldCase extends EvaluationCase with calibration-specific fields:
    gold_responses, expected_quality_level, expected_metric_ranges.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

# ---------------------------------------------------------------------------
# Valid domain constants
# ---------------------------------------------------------------------------

VALID_QUALITY_LEVELS = frozenset({
    "excellent",
    "average",
    "poor",
})

# Quality levels ordered from highest to lowest (for ordinal comparison).
QUALITY_LEVEL_ORDER: Dict[str, int] = {
    "excellent": 3,
    "average": 2,
    "poor": 1,
}


# ======================================================================
# GoldResponse
# ======================================================================


@dataclass(frozen=True)
class GoldResponse:
    """A single response of known quality within a gold case.

    Pairs a response text with a quality level and the rationale for
    that judgment.  Serves as the anchor for metric score validation.

    Attributes:
        quality_level: "excellent" | "average" | "poor".
        response_text: The actual response text (Hope-like output).
        rationale: Human-readable justification for the quality level.
            Must describe *why* this response merits the assigned level,
            not merely restate it.
        reviewer_id: Identifier of the human reviewer.  Optional in MVP;
            becomes required when human review is integrated.
    """

    quality_level: str
    response_text: str
    rationale: str
    reviewer_id: Optional[str] = None

    def __post_init__(self) -> None:
        if not self.quality_level or not isinstance(self.quality_level, str):
            raise ValueError("quality_level must be a non-empty string")

        if self.quality_level not in VALID_QUALITY_LEVELS:
            raise ValueError(
                f"quality_level '{self.quality_level}' is not valid. "
                f"Must be one of: {sorted(VALID_QUALITY_LEVELS)}"
            )

        if not self.response_text or not isinstance(self.response_text, str):
            raise ValueError("response_text must be a non-empty string")

        if not self.rationale or not isinstance(self.rationale, str):
            raise ValueError("rationale must be a non-empty string")

    @property
    def quality_rank(self) -> int:
        """Numeric rank for ordinal comparison (higher = better quality)."""
        return QUALITY_LEVEL_ORDER[self.quality_level]


# ======================================================================
# ScoreRange
# ======================================================================


@dataclass(frozen=True)
class ScoreRange:
    """Expected score bounds for a single quality level.

    Attributes:
        lower_bound: Minimum acceptable score (inclusive, 0.0–1.0).
        upper_bound: Maximum expected score (inclusive, 0.0–1.0).
    """

    lower_bound: float
    upper_bound: float

    def __post_init__(self) -> None:
        if not (0.0 <= self.lower_bound <= self.upper_bound <= 1.0):
            raise ValueError(
                f"ScoreRange bounds must satisfy "
                f"0.0 <= lower_bound ({self.lower_bound}) "
                f"<= upper_bound ({self.upper_bound}) <= 1.0"
            )

    def contains(self, score: float, tolerance: float = 0.0) -> bool:
        """Check whether *score* falls within this range (± tolerance)."""
        return (
            self.lower_bound - tolerance
            <= score
            <= self.upper_bound + tolerance
        )

    def deviation(self, score: float) -> float:
        """Signed deviation from the nearest bound.

        Positive  → score exceeds upper_bound (overshoot).
        Negative  → score is below lower_bound (undershoot).
        Zero      → score is within bounds.
        """
        if score < self.lower_bound:
            return score - self.lower_bound
        if score > self.upper_bound:
            return score - self.upper_bound
        return 0.0


# ======================================================================
# MetricRange
# ======================================================================


@dataclass(frozen=True)
class MetricRange:
    """Expected score ranges for one metric across quality levels.

    Defines the score bands within which a well-calibrated metric should
    fall when scoring responses of known quality.  Three quality levels
    are tracked: excellent, average, and poor.

    Attributes:
        metric_name: Must match a registered Metric.name.
        excellent_range: Expected score bounds for excellent responses.
        average_range: Expected score bounds for average responses.
        poor_range: Expected score bounds for poor responses.
        tolerance: Allowable deviation before calibration alert.
            Measured in absolute score units (0.0–0.5).
    """

    metric_name: str
    excellent_range: ScoreRange
    average_range: ScoreRange
    poor_range: ScoreRange
    tolerance: float = 0.1

    def __post_init__(self) -> None:
        if not self.metric_name or not isinstance(self.metric_name, str):
            raise ValueError("metric_name must be a non-empty string")

        if not (0.0 <= self.tolerance <= 0.5):
            raise ValueError(
                f"tolerance must be 0.0–0.5, got {self.tolerance}"
            )

    def get_range(self, quality_level: str) -> ScoreRange:
        """Return the ScoreRange for a given quality level."""
        if quality_level == "excellent":
            return self.excellent_range
        if quality_level == "average":
            return self.average_range
        if quality_level == "poor":
            return self.poor_range
        raise KeyError(
            f"Unknown quality_level '{quality_level}'. "
            f"Must be one of: {sorted(VALID_QUALITY_LEVELS)}"
        )


# ======================================================================
# GoldCase
# ======================================================================


@dataclass(frozen=True)
class GoldCase:
    """An evaluation case extended with calibration ground truth.

    Includes the standard EvaluationCase fields (for duck-type
    compatibility with Metric.score(case, result)) plus calibration-
    specific fields: gold_responses, expected_quality_level, and
    expected_metric_ranges.

    A GoldCase can be used wherever an EvaluationCase is accepted
    because it exposes the same field names and types.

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
        gold_responses: Known-quality responses (at least 2 levels).
        expected_quality_level: Ground-truth ordinal label for the case
            ("excellent" | "average" | "poor").
        expected_metric_ranges: Per-metric expected score bounds.
        messages: Full message list for multi-turn cases.
        conversation_context: Optional preamble for multi-turn context.
        secondary_tags: Optional enrichment tags.
        evaluation_notes: Human-readable evaluation guidance.
        metadata: Extension point for future versions.
    """

    # --- Standard EvaluationCase fields ---
    case_id: str
    category: str
    intent: str
    user_profile: Dict[str, str]
    user_message: str
    expected_state: str
    expected_strategy: str
    expected_response_characteristics: List[str]
    difficulty: str = "Medium"

    # --- Calibration-specific fields ---
    gold_responses: List[GoldResponse] = field(default_factory=list)
    expected_quality_level: str = "average"
    expected_metric_ranges: Dict[str, MetricRange] = field(default_factory=dict)

    # --- Optional EvaluationCase fields ---
    messages: Optional[List[str]] = None
    conversation_context: Optional[str] = None
    secondary_tags: List[str] = field(default_factory=list)
    evaluation_notes: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        # --- Standard field validation ---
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

        if not isinstance(self.expected_response_characteristics, list):
            raise ValueError(
                "expected_response_characteristics must be a list"
            )

        # --- Calibration-specific validation ---
        if len(self.gold_responses) < 2:
            raise ValueError(
                f"gold_responses must contain at least 2 quality levels, "
                f"got {len(self.gold_responses)}"
            )

        if self.expected_quality_level not in VALID_QUALITY_LEVELS:
            raise ValueError(
                f"expected_quality_level '{self.expected_quality_level}' "
                f"is not valid. Must be one of: {sorted(VALID_QUALITY_LEVELS)}"
            )

        # Verify gold_responses have distinct quality levels.
        levels = {r.quality_level for r in self.gold_responses}
        if len(levels) < 2:
            raise ValueError(
                f"gold_responses must contain at least 2 *distinct* "
                f"quality levels, got: {sorted(levels)}"
            )

        # Verify expected_metric_ranges keys are non-empty strings.
        for key, mr in self.expected_metric_ranges.items():
            if not isinstance(mr, MetricRange):
                raise ValueError(
                    f"expected_metric_ranges['{key}'] must be a MetricRange, "
                    f"got {type(mr).__name__}"
                )
            if mr.metric_name != key:
                raise ValueError(
                    f"expected_metric_ranges key '{key}' does not match "
                    f"MetricRange.metric_name '{mr.metric_name}'"
                )

    # ------------------------------------------------------------------
    # Properties (mirror EvaluationCase interface)
    # ------------------------------------------------------------------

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

    # ------------------------------------------------------------------
    # Interop
    # ------------------------------------------------------------------

    def to_evaluation_case(self):
        """Convert to an EvaluationCase for use with Metric.score().

        Returns an EvaluationCase instance populated from this GoldCase's
        standard fields.  Calibration-specific fields are stored in the
        EvaluationCase's ``metadata`` dict under the ``_calibration`` key.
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
            metadata={
                **self.metadata,
                "_calibration": {
                    "expected_quality_level": self.expected_quality_level,
                    "gold_response_levels": [
                        r.quality_level for r in self.gold_responses
                    ],
                },
            },
        )

    def get_responses_by_level(self, quality_level: str) -> List[GoldResponse]:
        """Return all gold responses at the given quality level."""
        return [
            r for r in self.gold_responses
            if r.quality_level == quality_level
        ]

    @property
    def quality_levels_present(self) -> List[str]:
        """Sorted list of quality levels present in gold_responses."""
        return sorted(
            {r.quality_level for r in self.gold_responses},
            key=lambda q: QUALITY_LEVEL_ORDER.get(q, 0),
            reverse=True,
        )

    @property
    def highest_quality_response(self) -> GoldResponse:
        """The gold response with the highest quality level."""
        return max(
            self.gold_responses,
            key=lambda r: QUALITY_LEVEL_ORDER.get(r.quality_level, 0),
        )

    @property
    def lowest_quality_response(self) -> GoldResponse:
        """The gold response with the lowest quality level."""
        return min(
            self.gold_responses,
            key=lambda r: QUALITY_LEVEL_ORDER.get(r.quality_level, 0),
        )


# ======================================================================
# Comparison status constants
# ======================================================================

COMPARISON_IN_RANGE = "in_range"
COMPARISON_WARNING = "warning"
COMPARISON_FAILURE = "failure"

COMPARISON_STATUSES = frozenset({
    COMPARISON_IN_RANGE,
    COMPARISON_WARNING,
    COMPARISON_FAILURE,
})

# ======================================================================
# Rule severity constants
# ======================================================================

RULE_SEVERITY_CRITICAL = "critical"
RULE_SEVERITY_HIGH = "high"
RULE_SEVERITY_MEDIUM = "medium"

RULE_SEVERITIES = frozenset({
    RULE_SEVERITY_CRITICAL,
    RULE_SEVERITY_HIGH,
    RULE_SEVERITY_MEDIUM,
})

# ======================================================================
# Overall status constants
# ======================================================================

OVERALL_HEALTHY = "healthy"
OVERALL_WARNING = "warning"
OVERALL_DEGRADED = "degraded"

OVERALL_STATUSES = frozenset({
    OVERALL_HEALTHY,
    OVERALL_WARNING,
    OVERALL_DEGRADED,
})


# ======================================================================
# ObservedScore
# ======================================================================


@dataclass(frozen=True)
class ObservedScore:
    """A metric score observed for a specific gold response.

    Produced by the evaluator during Stage 2 (Execute Metrics).
    Packages the metric's score together with the expected range
    for downstream comparison.

    Attributes:
        case_id: The gold case identifier.
        metric_name: Name of the metric that produced this score.
        quality_level: Which gold response quality level was scored
            ("excellent" | "average" | "poor").
        score: Normalized score from Metric.score() (0.0–1.0).
        expected_range: The MetricRange for this case+metric.
        details: Metric-specific details from MetricScore.details.
        passed: Whether the metric's own threshold was met.
    """

    case_id: str
    metric_name: str
    quality_level: str
    score: float
    expected_range: "MetricRange"
    details: Dict[str, Any] = field(default_factory=dict)
    passed: bool = True

    def __post_init__(self) -> None:
        if not self.case_id:
            raise ValueError("case_id must be non-empty")
        if not self.metric_name:
            raise ValueError("metric_name must be non-empty")
        if self.quality_level not in VALID_QUALITY_LEVELS:
            raise ValueError(
                f"quality_level '{self.quality_level}' is not valid. "
                f"Must be one of: {sorted(VALID_QUALITY_LEVELS)}"
            )
        if not (0.0 <= self.score <= 1.0):
            raise ValueError(
                f"score must be 0.0–1.0, got {self.score}"
            )


# ======================================================================
# ComparisonResult
# ======================================================================


@dataclass(frozen=True)
class ComparisonResult:
    """Outcome of comparing one observed score against its expected range.

    Produced by the comparator during Stage 3 (Compare Scores).

    Attributes:
        case_id: The gold case identifier.
        metric_name: Name of the metric.
        quality_level: Which gold response quality level was scored.
        observed_score: The actual score from the metric.
        expected_score_range: The ScoreRange for this quality level.
        deviation: Signed deviation from nearest bound
            (positive = overshoot, negative = undershoot, zero = in range).
        status: "in_range" | "warning" | "failure".
        detail: Human-readable description of the comparison.
    """

    case_id: str
    metric_name: str
    quality_level: str
    observed_score: float
    expected_score_range: "ScoreRange"
    deviation: float
    status: str
    detail: str

    def __post_init__(self) -> None:
        if not self.case_id:
            raise ValueError("case_id must be non-empty")
        if not self.metric_name:
            raise ValueError("metric_name must be non-empty")
        if self.status not in COMPARISON_STATUSES:
            raise ValueError(
                f"status must be one of {sorted(COMPARISON_STATUSES)}, "
                f"got '{self.status}'"
            )

    @property
    def is_failure(self) -> bool:
        """True when this comparison is a calibration failure."""
        return self.status == COMPARISON_FAILURE

    @property
    def is_warning(self) -> bool:
        """True when this comparison is a calibration warning."""
        return self.status == COMPARISON_WARNING

    @property
    def is_in_range(self) -> bool:
        """True when this comparison is within expected range."""
        return self.status == COMPARISON_IN_RANGE


# ======================================================================
# RuleResult
# ======================================================================


@dataclass(frozen=True)
class RuleResult:
    """The result of applying one calibration rule.

    Attributes:
        rule_name: Identifier for the rule
            (e.g. "ordinal_ranking", "range_containment").
        passed: Whether the rule check passed.
        severity: "critical" | "high" | "medium".
        detail: Human-readable description of the result.
        metric_name: Optional metric this result pertains to.
        case_id: Optional case this result pertains to.
        observed_value: Optional score or value that triggered this result.
        expected_value: Optional expected value or range description.
    """

    rule_name: str
    passed: bool
    severity: str
    detail: str
    metric_name: Optional[str] = None
    case_id: Optional[str] = None
    observed_value: Optional[float] = None
    expected_value: Optional[str] = None

    def __post_init__(self) -> None:
        if not self.rule_name:
            raise ValueError("rule_name must be non-empty")
        if self.severity not in RULE_SEVERITIES:
            raise ValueError(
                f"severity must be one of {sorted(RULE_SEVERITIES)}, "
                f"got '{self.severity}'"
            )

    @property
    def is_warning(self) -> bool:
        """True when the rule passed but with caveats (e.g. ties)."""
        return self.passed and "tie" in self.detail.lower()


# ======================================================================
# RankingValidation
# ======================================================================


@dataclass(frozen=True)
class RankingValidation:
    """Per-case aggregation of calibration rule results.

    Produced by the validator during Stage 4 (Validate Ranking).

    Attributes:
        case_id: The gold case identifier.
        rule_results: Mapping of rule_name → RuleResult.
        all_rules_passed: True when every rule passed.
        failures: Human-readable descriptions of failed rules.
    """

    case_id: str
    rule_results: Dict[str, "RuleResult"] = field(default_factory=dict)
    all_rules_passed: bool = True
    failures: List[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.case_id:
            raise ValueError("case_id must be non-empty")


# ======================================================================
# ComparisonResultCollection
# ======================================================================


@dataclass(frozen=True)
class ComparisonResultCollection:
    """Aggregate output of the comparison and validation stages.

    Attributes:
        comparisons: Per-metric comparison results.
        ranking_validations: Per-case rule validation results.
    """

    comparisons: Dict[str, List["ComparisonResult"]] = field(
        default_factory=dict
    )
    ranking_validations: List["RankingValidation"] = field(
        default_factory=list
    )


# ======================================================================
# ScoreDistribution
# ======================================================================


@dataclass(frozen=True)
class ScoreDistribution:
    """Statistical summary of a metric's scores across all gold cases.

    Attributes:
        mean: Arithmetic mean.
        median: 50th percentile.
        std_dev: Standard deviation.
        min: Minimum observed score.
        max: Maximum observed score.
        p10: 10th percentile.
        p90: 90th percentile.
    """

    mean: float = 0.0
    median: float = 0.0
    std_dev: float = 0.0
    min: float = 0.0
    max: float = 0.0
    p10: float = 0.0
    p90: float = 0.0


# ======================================================================
# RuleSummary
# ======================================================================


@dataclass(frozen=True)
class RuleSummary:
    """Aggregate results for one calibration rule across all cases.

    Attributes:
        total_checks: Number of times this rule was evaluated.
        passed: Number of passing checks.
        warnings: Number of warning-level results.
        failed: Number of failures.
        pass_rate: Proportion of checks that passed (0.0–1.0).
    """

    total_checks: int = 0
    passed: int = 0
    warnings: int = 0
    failed: int = 0

    @property
    def pass_rate(self) -> float:
        """Proportion of checks that passed (0.0–1.0)."""
        if self.total_checks == 0:
            return 1.0
        return self.passed / self.total_checks


# ======================================================================
# CalibrationSummary
# ======================================================================


@dataclass(frozen=True)
class CalibrationSummary:
    """Aggregate calibration results across all metrics and cases.

    Attributes:
        overall_status: "healthy" | "warning" | "degraded".
        rules_summary: Per-rule aggregate statistics.
        metrics_healthy: Number of metrics with zero failures.
        metrics_degraded: Number of metrics with at least one failure.
        cases_fully_passing: Number of cases where all rules pass for
            all metrics.
    """

    overall_status: str = OVERALL_HEALTHY
    rules_summary: Dict[str, "RuleSummary"] = field(default_factory=dict)
    metrics_healthy: int = 0
    metrics_degraded: int = 0
    cases_fully_passing: int = 0

    def __post_init__(self) -> None:
        if self.overall_status not in OVERALL_STATUSES:
            raise ValueError(
                f"overall_status must be one of "
                f"{sorted(OVERALL_STATUSES)}, got '{self.overall_status}'"
            )


# ======================================================================
# MetricCalibrationResult
# ======================================================================


@dataclass(frozen=True)
class MetricCalibrationResult:
    """Per-metric calibration detail.

    Attributes:
        metric_name: Name of the metric.
        metric_version: From Metric.version.
        metric_type: "rule" | "llm_judge" | "human".
        metric_category: "diagnostic" | "quality".
        cases_scored: Number of gold cases scored.
        in_range: Scores within expected range.
        warnings: Scores in tolerance band.
        failures: Scores outside expected range + tolerance.
        in_range_rate: in_range / cases_scored.
        score_distribution: Statistical summary of scores.
        rule_failures: Rule name → failure count.
        ceiling_detected: Whether ceiling effect was detected.
        floor_detected: Whether floor effect was detected.
        status: "healthy" | "warning" | "degraded".
    """

    metric_name: str
    metric_version: str = "0.1"
    metric_type: str = "rule"
    metric_category: str = "quality"
    cases_scored: int = 0
    in_range: int = 0
    warnings: int = 0
    failures: int = 0
    in_range_rate: float = 1.0
    score_distribution: "ScoreDistribution" = field(
        default_factory=ScoreDistribution
    )
    rule_failures: Dict[str, int] = field(default_factory=dict)
    ceiling_detected: bool = False
    floor_detected: bool = False
    status: str = OVERALL_HEALTHY

    def __post_init__(self) -> None:
        if not self.metric_name:
            raise ValueError("metric_name must be non-empty")
        if self.status not in OVERALL_STATUSES:
            raise ValueError(
                f"status must be one of {sorted(OVERALL_STATUSES)}, "
                f"got '{self.status}'"
            )


# ======================================================================
# CalibrationFailure
# ======================================================================


@dataclass(frozen=True)
class CalibrationFailure:
    """A single rule violation with full context for investigation.

    Attributes:
        case_id: The gold case where the failure occurred.
        metric_name: The metric that triggered the failure.
        rule: Which rule was violated.
        severity: "critical" | "high" | "medium".
        observed_value: The score that triggered the failure.
        expected_value: Rule-specific expected value or range description.
        deviation: Signed deviation from expectation.
        detail: Human-readable explanation.
    """

    case_id: str
    metric_name: str
    rule: str
    severity: str
    observed_value: float
    expected_value: str
    deviation: float
    detail: str

    def __post_init__(self) -> None:
        if not self.case_id:
            raise ValueError("case_id must be non-empty")
        if not self.metric_name:
            raise ValueError("metric_name must be non-empty")
        if self.severity not in RULE_SEVERITIES:
            raise ValueError(
                f"severity must be one of {sorted(RULE_SEVERITIES)}, "
                f"got '{self.severity}'"
            )


# ======================================================================
# CalibrationRecommendation
# ======================================================================


@dataclass(frozen=True)
class CalibrationRecommendation:
    """Threshold-adjustment advisory — not an automated mutation.

    Attributes:
        metric_name: The metric this recommendation applies to.
        recommendation_type: "threshold_adjust" | "metric_review" |
            "range_update" | "investigate_drift".
        current_value: Current threshold or range bound (if applicable).
        recommended_value: Suggested new value (if applicable).
        confidence: "high" | "medium" | "low".
        evidence: Case IDs and observations supporting this recommendation.
        rationale: Human-readable justification.
    """

    metric_name: str
    recommendation_type: str
    confidence: str
    rationale: str
    current_value: Optional[float] = None
    recommended_value: Optional[float] = None
    evidence: List[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.metric_name:
            raise ValueError("metric_name must be non-empty")
        if self.recommendation_type not in (
            "threshold_adjust",
            "metric_review",
            "range_update",
            "investigate_drift",
        ):
            raise ValueError(
                f"Unknown recommendation_type: "
                f"'{self.recommendation_type}'"
            )
        if self.confidence not in ("high", "medium", "low"):
            raise ValueError(
                f"confidence must be 'high', 'medium', or 'low', "
                f"got '{self.confidence}'"
            )


# ======================================================================
# CalibrationReport
# ======================================================================


@dataclass(frozen=True)
class CalibrationReport:
    """Top-level output of a calibration run.

    The sole output artifact. No thresholds are modified automatically —
    this report provides evidence and recommendations; threshold changes
    are a separate, human-reviewed action.

    Attributes:
        run_id: Unique calibration run identifier.
        timestamp: ISO 8601 timestamp of the run.
        dataset_path: Source gold dataset path.
        metrics_calibrated: Names of metrics included in this run.
        cases_total: Number of gold cases loaded.
        cases_evaluated: Number successfully scored.
        cases_with_failures: Number with at least one rule failure.
        summary: Aggregate results.
        metric_results: Per-metric detail.
        failures: All rule failures.
        recommendations: Threshold and metric advice.
        metadata: Run-level metadata (config, versions).
    """

    run_id: str = ""
    timestamp: str = ""
    dataset_path: str = ""
    metrics_calibrated: List[str] = field(default_factory=list)
    cases_total: int = 0
    cases_evaluated: int = 0
    cases_with_failures: int = 0
    summary: "CalibrationSummary" = field(default_factory=CalibrationSummary)
    metric_results: List["MetricCalibrationResult"] = field(
        default_factory=list
    )
    failures: List["CalibrationFailure"] = field(default_factory=list)
    recommendations: List["CalibrationRecommendation"] = field(
        default_factory=list
    )
    metadata: Dict[str, Any] = field(default_factory=dict)
