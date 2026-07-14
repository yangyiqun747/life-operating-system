"""
Calibration pipeline — end-to-end orchestration.

Wires together the five stages of a calibration run:

    LOAD  →  EXECUTE  →  COMPARE  →  VALIDATE  →  REPORT

Each stage is independently executable and produces intermediate
outputs, enabling partial reruns during development.

Design (from CALIBRATION_FRAMEWORK_SPECIFICATION.md §3, §6):
    The calibration pipeline is a standalone workflow that reuses the
    metric layer underneath the Evaluation Runner.  The Runner never
    invokes the Calibration System, and the Calibration System never
    invokes the Runner pipeline.

    The pipeline is resilient to per-case and per-metric failures.
    Only dataset-level validation failures abort the entire run.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from evaluation.calibration.comparator import compare_scores
from evaluation.calibration.config import CalibrationConfig
from evaluation.calibration.evaluator import CalibrationEvaluator
from evaluation.calibration.loader import load_gold_dataset
from evaluation.calibration.models import (
    CalibrationReport,
    ComparisonResult,
    GoldCase,
    ObservedScore,
    RankingValidation,
)
from evaluation.calibration.reporter import generate_report, write_report
from evaluation.calibration.validator import validate_all_rules
from evaluation.metrics.base import Metric

logger = logging.getLogger(__name__)


class CalibrationPipeline:
    """Orchestrate a calibration run end-to-end.

    Usage::

        config = CalibrationConfig(
            gold_dataset_path="datasets/gold_cases_v1.json",
            output_dir="reports/calibration",
        )
        pipeline = CalibrationPipeline(config, metrics)
        report = pipeline.run()

    The pipeline is deliberately simple — each stage is a separate
    method so future extensions can replace individual stages without
    refactoring the orchestration logic.
    """

    def __init__(
        self,
        config: CalibrationConfig,
        metrics: Dict[str, Metric],
        run_metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Initialise the pipeline.

        Args:
            config: Calibration configuration.
            metrics: Active metric registry (name → Metric instance).
            run_metadata: Optional run-level metadata (versions, env).
        """
        self.config = config
        self._metrics = metrics
        self._run_metadata = run_metadata or {}

        # Intermediate state (populated during run).
        self._gold_cases: List[GoldCase] = []
        self._observed: Dict[str, List[ObservedScore]] = {}
        self._comparisons: Dict[str, List[ComparisonResult]] = {}
        self._validations: List[RankingValidation] = []

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def run(self) -> CalibrationReport:
        """Execute the full calibration pipeline.

        Returns:
            A populated ``CalibrationReport``.  The report is also
            written to ``config.output_dir`` as JSON.

        Raises:
            FileNotFoundError: The gold dataset path does not exist.
            GoldDatasetValidationError: One or more gold cases failed
                validation.  The pipeline aborts — no partial loading.
        """
        logger.info("=== Calibration pipeline starting ===")
        logger.info("Dataset: %s", self.config.gold_dataset_path)
        logger.info("Output:  %s", self.config.output_dir)
        logger.info(
            "Metrics: %s",
            ", ".join(sorted(self._metrics.keys()))
            if self._metrics
            else "(none)",
        )

        # Stage 1: LOAD
        self._gold_cases = self._load()

        # Stage 2: EXECUTE
        self._observed = self._execute(self._gold_cases)

        # Stage 3: COMPARE
        self._comparisons = self._compare(self._observed)

        # Stage 4: VALIDATE
        self._validations = self._validate(
            self._gold_cases, self._observed, self._comparisons
        )

        # Stage 5: REPORT
        report = self._report(
            self._gold_cases,
            self._observed,
            self._comparisons,
            self._validations,
        )

        logger.info("=== Calibration pipeline complete ===")
        logger.info(
            "Status: %s, %d case(s), %d metric(s), %d failure(s).",
            report.summary.overall_status,
            report.cases_total,
            len(report.metric_results),
            len(report.failures),
        )
        return report

    # ------------------------------------------------------------------
    # Stage 1: LOAD
    # ------------------------------------------------------------------

    def _load(self) -> List[GoldCase]:
        """Load and validate the gold dataset.

        Applies metric filtering if ``active_metrics`` is configured.

        Returns:
            Validated gold cases sorted by case_id.

        Raises:
            GoldDatasetValidationError: If any case fails validation.
        """
        logger.info("--- Stage 1: LOAD ---")
        cases = load_gold_dataset(self.config.gold_dataset_path)

        # Apply metric filter if configured.
        if self.config.active_metrics is not None:
            allowed = set(self.config.active_metrics)
            for case in cases:
                # Filter expected_metric_ranges to only include
                # active metrics.  We must work around frozen
                # dataclass by using object.__setattr__.
                filtered = {
                    k: v
                    for k, v in case.expected_metric_ranges.items()
                    if k in allowed
                }
                object.__setattr__(
                    case, "expected_metric_ranges", filtered
                )

        logger.info(
            "LOAD complete: %d gold case(s) ready.", len(cases)
        )
        return cases

    # ------------------------------------------------------------------
    # Stage 2: EXECUTE
    # ------------------------------------------------------------------

    def _execute(
        self, cases: List[GoldCase]
    ) -> Dict[str, List[ObservedScore]]:
        """Score gold cases against active metrics.

        Constructs ``EvaluationResult`` objects from gold response
        text and calls ``Metric.score()`` for each applicable metric.
        """
        logger.info("--- Stage 2: EXECUTE ---")
        evaluator = CalibrationEvaluator(self._metrics)
        observed = evaluator.evaluate(cases)

        total = sum(len(v) for v in observed.values())
        logger.info(
            "EXECUTE complete: %d observed score(s) across %d metric(s).",
            total,
            len(observed),
        )
        return observed

    # ------------------------------------------------------------------
    # Stage 3: COMPARE
    # ------------------------------------------------------------------

    def _compare(
        self, observed: Dict[str, List[ObservedScore]]
    ) -> Dict[str, List[ComparisonResult]]:
        """Compare observed scores against expected ranges."""
        logger.info("--- Stage 3: COMPARE ---")
        comparisons = compare_scores(observed)

        total = sum(len(v) for v in comparisons.values())
        failures = sum(
            1 for cl in comparisons.values() for c in cl if c.is_failure
        )
        logger.info(
            "COMPARE complete: %d comparison(s), %d failure(s).",
            total,
            failures,
        )
        return comparisons

    # ------------------------------------------------------------------
    # Stage 4: VALIDATE
    # ------------------------------------------------------------------

    def _validate(
        self,
        cases: List[GoldCase],
        observed: Dict[str, List[ObservedScore]],
        comparisons: Dict[str, List[ComparisonResult]],
    ) -> List[RankingValidation]:
        """Apply all four calibration rules."""
        logger.info("--- Stage 4: VALIDATE ---")
        validations = validate_all_rules(
            cases, observed, comparisons, self.config
        )

        total_failures = sum(
            1 for v in validations
            for r in v.rule_results.values()
            if not r.passed
        )
        logger.info(
            "VALIDATE complete: %d case(s), %d rule failure(s).",
            len(validations),
            total_failures,
        )
        return validations

    # ------------------------------------------------------------------
    # Stage 5: REPORT
    # ------------------------------------------------------------------

    def _report(
        self,
        cases: List[GoldCase],
        observed: Dict[str, List[ObservedScore]],
        comparisons: Dict[str, List[ComparisonResult]],
        validations: List[RankingValidation],
    ) -> CalibrationReport:
        """Generate the calibration report and write to disk."""
        logger.info("--- Stage 5: REPORT ---")

        report = generate_report(
            gold_cases=cases,
            observed=observed,
            comparisons=comparisons,
            validations=validations,
            config=self.config,
            run_metadata=self._run_metadata,
        )

        # Write to disk.
        try:
            file_path = write_report(report, self.config.output_dir)
            logger.info("REPORT complete: written to %s.", file_path)
        except OSError as exc:
            logger.error("REPORT write failed: %s.", exc)
            # Report object is still returned even if write fails.

        return report
