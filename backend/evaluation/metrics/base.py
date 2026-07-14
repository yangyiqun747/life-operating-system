"""
Metric interface — abstract base for all evaluation metrics.

Every metric (diagnostic or quality, rule-based or LLM-judge) must
implement this interface. This keeps the pipeline decoupled from
specific scoring algorithms and allows new metrics to be added
without touching the runner.

Design (from EVALUATION_RUNNER_DESIGN.md §4.2):

    interface Metric {
      name:        string
      version:     string
      type:        string  // "rule" | "llm_judge" | "human"
      score(result: Result): MetricScore
    }

    interface MetricScore {
      score:       number   // 0.0 – 1.0 normalized
      raw_score:   number
      details:     object
      threshold:   number
      passed:      boolean
    }
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from evaluation.runner.models import EvaluationCase, EvaluationResult

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# MetricScore
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class MetricScore:
    """The output of one metric scoring one case.

    Frozen — scores are computed once and should never be mutated.

    Attributes:
        metric_name: Name of the metric that produced this score
            (e.g. "warmth", "state_accuracy").
        score: Normalized score 0.0–1.0 (maps to 1–5 rubric scale).
        raw_score: Raw measurement before normalization.
        details: Metric-specific debugging information. Always
            human-readable.
        threshold: Score below which this is considered a failure.
        passed: True when ``score >= threshold``.
        category: "diagnostic" or "quality" — indicates which
            section of the report this belongs in.
    """

    metric_name: str
    score: float
    raw_score: float = 0.0
    details: Dict[str, Any] = field(default_factory=dict)
    threshold: float = 0.5
    passed: bool = True
    category: str = "quality"

    def __post_init__(self) -> None:
        if not self.metric_name:
            raise ValueError("metric_name must be non-empty")
        if not (0.0 <= self.score <= 1.0):
            raise ValueError(
                f"score must be 0.0–1.0, got {self.score}"
            )
        if not (0.0 <= self.threshold <= 1.0):
            raise ValueError(
                f"threshold must be 0.0–1.0, got {self.threshold}"
            )
        if self.category not in ("diagnostic", "quality"):
            raise ValueError(
                f"category must be 'diagnostic' or 'quality', "
                f"got '{self.category}'"
            )

    @classmethod
    def skipped(
        cls,
        metric_name: str,
        reason: str = "not applicable",
        *,
        category: str = "quality",
    ) -> "MetricScore":
        """Factory for cases where a metric is not applicable.

        Returns a perfect score with ``passed=True`` so it does not
        drag down aggregate results.
        """
        return cls(
            metric_name=metric_name,
            score=1.0,
            raw_score=1.0,
            details={"skipped": True, "reason": reason},
            threshold=0.0,
            passed=True,
            category=category,
        )


# ---------------------------------------------------------------------------
# Metric (abstract base)
# ---------------------------------------------------------------------------


class Metric(ABC):
    """Abstract interface that every evaluation metric must implement.

    Subclass this for each metric:
        - Diagnostic metrics → ``category="diagnostic"``
        - Quality metrics     → ``category="quality"``

    Usage::

        class WarmthMetric(Metric):
            name    = "warmth"
            version = "1.0"
            type    = "rule"
            category = "quality"

            def score(
                self,
                case: EvaluationCase,
                result: EvaluationResult,
            ) -> MetricScore:
                # … scoring logic …
                return MetricScore(
                    metric_name=self.name,
                    score=0.75,
                    details={"cold_matches": [...]},
                )
    """

    # Subclasses MUST override these class-level attributes.
    name: str = ""
    version: str = "0.1"
    type: str = "rule"  # "rule" | "llm_judge" | "human"
    category: str = "quality"  # "diagnostic" | "quality"

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        if not cls.name:
            raise TypeError(
                f"Metric subclass {cls.__name__} must define 'name'"
            )

    @abstractmethod
    def score(
        self,
        case: "EvaluationCase",
        result: "EvaluationResult",
    ) -> MetricScore:
        """Score one evaluation result against its case expectations.

        Args:
            case: The EvaluationCase with expected_state, expected_strategy,
                user messages, and expected_response_characteristics.
            result: An EvaluationResult with a generated_response
                (and optionally generated_state / generated_strategy).

        Returns:
            A MetricScore with the computed score, details, and
            pass/fail determination.
        """
        ...

    def precompute(
        self, results: list["EvaluationResult"]
    ) -> None:
        """Optional hook: precompute data across all results before scoring.

        Called once before any ``score()`` invocations in a pipeline run.
        Useful for metrics that need global statistics (e.g. average
        response length for normalization).

        The default implementation is a no-op.
        """
        pass

    def __repr__(self) -> str:
        return (
            f"<{type(self).__name__} name={self.name!r} "
            f"v{self.version} type={self.type!r}>"
        )
