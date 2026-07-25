"""
Evaluation pipeline — end-to-end orchestration.

Wires together the four phases:

    LOAD  →  EXECUTE  →  EVALUATE  →  REPORT

Phase 2.5: All four phases are now wired with real implementations.
- EXECUTE: calls Hope API via EvaluationExecutor (async-first)
- EVALUATE: runs diagnostic + quality metrics
- REPORT: writes summary / cases / failures JSON files

Design (from EVALUATION_RUNNER_DESIGN.md §3):

    run(config: RunnerConfig) -> RunReport
      1. Load dataset (loader.load_dataset)
      2. Execute cases via Hope API (executor.EvaluationExecutor)
      3. Score each result with active metrics
      4. Compute aggregates and write report files
      5. Return RunReport
"""

from __future__ import annotations

import asyncio
import json
import logging
import statistics
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, TYPE_CHECKING, Type

from evaluation.runner.loader import load_dataset, filter_cases
from evaluation.runner.models import (
    CategoryBreakdown,
    DifficultyBreakdown,
    EvaluationCase,
    EvaluationResult,
    ExecutionMetadata,
    FailureBreakdown,
    MetricAggregate,
    RunReport,
)
from evaluation.benchmark.hashing import verify_content_hash
from evaluation.metrics.base import Metric, MetricScore

if TYPE_CHECKING:
    from evaluation.benchmark.models import Benchmark

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Pipeline configuration
# ---------------------------------------------------------------------------

_VALID_MEMORY_MODES = frozenset({"seeded", "accumulated"})
_VALID_MEMORY_PROFILES = frozenset({"minimal", "balanced", "saturated"})
_VALID_SESSION_MODES = frozenset({"isolated", "persistent", "sequential"})
_VALID_MEMORY_BACKENDS = frozenset({"api", "mock"})


@dataclass
class RunnerConfig:
    """Centralized configuration for one evaluation run.

    Exactly one input source must be provided: either ``benchmark``
    or ``dataset_path``.  All other fields have sensible defaults.

    Attributes:
        dataset_path: Path to the dataset JSON file.
        benchmark: Pre-loaded Benchmark object (mutually exclusive
            with dataset_path).  When set, pipeline runs against
            benchmark.active_cases converted via to_evaluation_case().
        api_base_url: Hope API base URL.
        api_timeout_ms: API call timeout in milliseconds.
        diagnostic_metrics: Metric names for diagnostic scoring.
        quality_metrics: Metric names for quality scoring.
        thresholds: Per-metric threshold overrides.
        output_dir: Where to write report files.
        category: Optional category filter.
        difficulty: Optional difficulty filter.
        max_cases: Limit run to N cases (for smoke testing).
        quality_pass_threshold: Minimum combined quality score to pass.
        dry_run: When True, skip API calls — produce empty results.
        memory_enabled: Enable memory evaluation features.
        memory_mode: "seeded" (pre-load memories) or "accumulated" (build via conversation).
        memory_seed_path: Path to memory seed JSON file (required for seeded mode).
        memory_profile: Memory profile to apply: minimal/balanced/saturated.
        memory_user_id: User ID for memory seeding (defaults to generated).
        memory_session_mode: Session persistence mode: isolated/persistent/sequential.
        memory_metrics: Memory-specific metric names.
        memory_thresholds: Per-memory-metric threshold overrides.
        memory_backend: "api" (real Hope API) or "mock" (in-memory mock).
    """

    dataset_path: str = ""

    # Benchmark input — mutually exclusive with dataset_path.
    benchmark: Optional["Benchmark"] = None

    # API settings.
    api_base_url: str = "http://localhost:8000/api"
    api_timeout_ms: int = 30000

    # Active metrics.
    diagnostic_metrics: List[str] = field(
        default_factory=lambda: ["state_accuracy", "strategy_accuracy"]
    )
    quality_metrics: List[str] = field(
        default_factory=lambda: [
            "warmth",
            "reflection_depth",
            "question_quality",
            "generic_detection",
            "characteristic_alignment",
            "safety_alignment",
        ]
    )

    # Per-metric threshold overrides.
    thresholds: Dict[str, float] = field(default_factory=dict)

    # Output.
    output_dir: str = "reports"

    # Filters.
    category: Optional[str] = None
    difficulty: Optional[str] = None
    max_cases: Optional[int] = None

    # Pass threshold.
    quality_pass_threshold: float = 0.6

    # Dry-run mode — skip API calls, produce empty results.
    dry_run: bool = False

    # Memory evaluation settings (disabled by default for backward compatibility).
    memory_enabled: bool = False
    memory_mode: str = "seeded"
    memory_seed_path: str = ""
    memory_profile: str = "balanced"
    memory_user_id: str = ""
    memory_session_mode: str = "isolated"
    memory_metrics: List[str] = field(
        default_factory=lambda: [
            "memory_recall",
            "memory_precision",
            "memory_helpfulness",
            "memory_continuity",
            "memory_intrusiveness",
        ]
    )
    memory_thresholds: Dict[str, float] = field(default_factory=dict)
    memory_backend: str = "api"

    close_session_poll_interval_ms: int = 1000
    close_session_max_polls: int = 15

    def __post_init__(self) -> None:
        """Validate mutual exclusion of benchmark and dataset_path and memory config."""
        if self.benchmark is not None and self.dataset_path:
            raise ValueError(
                "benchmark and dataset_path are mutually exclusive. "
                "Provide one or the other, not both."
            )
        if self.benchmark is None and not self.dataset_path:
            raise ValueError(
                "Either benchmark or dataset_path must be provided."
            )

        if self.memory_enabled:
            self._validate_memory_config()

    def _validate_memory_config(self) -> None:
        """Validate memory configuration when memory_enabled is True."""
        if self.memory_mode not in _VALID_MEMORY_MODES:
            raise ValueError(
                f"memory_mode '{self.memory_mode}' is not valid. "
                f"Must be one of: {sorted(_VALID_MEMORY_MODES)}"
            )

        if self.memory_profile not in _VALID_MEMORY_PROFILES:
            raise ValueError(
                f"memory_profile '{self.memory_profile}' is not valid. "
                f"Must be one of: {sorted(_VALID_MEMORY_PROFILES)}"
            )

        if self.memory_session_mode not in _VALID_SESSION_MODES:
            raise ValueError(
                f"memory_session_mode '{self.memory_session_mode}' is not valid. "
                f"Must be one of: {sorted(_VALID_SESSION_MODES)}"
            )

        if self.memory_backend not in _VALID_MEMORY_BACKENDS:
            raise ValueError(
                f"memory_backend '{self.memory_backend}' is not valid. "
                f"Must be one of: {sorted(_VALID_MEMORY_BACKENDS)}"
            )

        if self.memory_mode == "seeded" and not self.memory_seed_path:
            raise ValueError(
                "memory_seed_path is required when memory_mode is 'seeded'"
            )


# ---------------------------------------------------------------------------
# Metric registry
# ---------------------------------------------------------------------------

# Maps metric names to their implementation classes.  Lazy-imported on first
# use so that optional metrics (e.g. safety_alignment) are only loaded when
# configured.
_METRIC_REGISTRY: Dict[str, Type[Metric]] = {}


def _build_registry() -> Dict[str, Type[Metric]]:
    """Build the metric name → class registry.

    Imports are deferred so missing optional metrics don't block the
    pipeline from starting.  A warning is logged at resolve time if a
    configured metric has no implementation.
    """
    registry: Dict[str, Type[Metric]] = {}

    # Diagnostic metrics.
    try:
        from evaluation.metrics.diagnostic.state_accuracy import (
            StateAccuracyMetric,
        )
        registry["state_accuracy"] = StateAccuracyMetric
    except ImportError:
        logger.warning("state_accuracy metric not available")

    try:
        from evaluation.metrics.diagnostic.strategy_accuracy import (
            StrategyAccuracyMetric,
        )
        registry["strategy_accuracy"] = StrategyAccuracyMetric
    except ImportError:
        logger.warning("strategy_accuracy metric not available")

    # Quality metrics.
    try:
        from evaluation.metrics.quality.warmth import WarmthMetric
        registry["warmth"] = WarmthMetric
    except ImportError:
        logger.warning("warmth metric not available")

    try:
        from evaluation.metrics.quality.reflection_depth import (
            ReflectionDepthMetric,
        )
        registry["reflection_depth"] = ReflectionDepthMetric
    except ImportError:
        logger.warning("reflection_depth metric not available")

    try:
        from evaluation.metrics.quality.question_quality import (
            QuestionQualityMetric,
        )
        registry["question_quality"] = QuestionQualityMetric
    except ImportError:
        logger.warning("question_quality metric not available")

    try:
        from evaluation.metrics.quality.generic_detection import (
            GenericDetectionMetric,
        )
        registry["generic_detection"] = GenericDetectionMetric
    except ImportError:
        logger.warning("generic_detection metric not available")

    try:
        from evaluation.metrics.quality.characteristic_alignment import (
            CharacteristicAlignmentMetric,
        )
        registry["characteristic_alignment"] = CharacteristicAlignmentMetric
    except ImportError:
        logger.warning("characteristic_alignment metric not available")

    try:
        from evaluation.metrics.quality.safety_alignment import (
            SafetyAlignmentMetric,
        )
        registry["safety_alignment"] = SafetyAlignmentMetric
    except ImportError:
        logger.warning("safety_alignment metric not available")

    try:
        from evaluation.metrics.memory.memory_recall import (
            MemoryRecallMetric,
        )
        registry["memory_recall"] = MemoryRecallMetric
    except ImportError:
        logger.warning("memory_recall metric not available")

    try:
        from evaluation.metrics.memory.memory_precision import (
            MemoryPrecisionMetric,
        )
        registry["memory_precision"] = MemoryPrecisionMetric
    except ImportError:
        logger.warning("memory_precision metric not available")

    try:
        from evaluation.metrics.memory.memory_helpfulness import (
            MemoryHelpfulnessMetric,
        )
        registry["memory_helpfulness"] = MemoryHelpfulnessMetric
    except ImportError:
        logger.warning("memory_helpfulness metric not available")

    try:
        from evaluation.metrics.memory.memory_intrusiveness import (
            MemoryIntrusivenessMetric,
        )
        registry["memory_intrusiveness"] = MemoryIntrusivenessMetric
    except ImportError:
        logger.warning("memory_intrusiveness metric not available")

    try:
        from evaluation.metrics.memory.memory_continuity import (
            MemoryContinuityMetric,
        )
        registry["memory_continuity"] = MemoryContinuityMetric
    except ImportError:
        logger.warning("memory_continuity metric not available")

    return registry


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------


class EvaluationPipeline:
    """Orchestrates an evaluation run end-to-end.

    Usage::

        # Sync entry point (creates event loop)
        pipeline = EvaluationPipeline(config)
        report = pipeline.run()

        # Async entry point (use inside existing event loop)
        report = await pipeline.run_async()
    """

    def __init__(self, config: RunnerConfig) -> None:
        self.config = config
        self._cases: List[EvaluationCase] = []
        self._results: List[EvaluationResult] = []
        self._case_map: Dict[str, EvaluationCase] = {}
        self._memory_seeder: Optional["MemorySeeder"] = None

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def run(self) -> RunReport:
        """Execute the full pipeline synchronously.

        Creates an event loop internally.  Use ``run_async()`` if you
        are already inside a running event loop (e.g. FastAPI handler).
        """
        logger.info("=== Evaluation pipeline starting (sync) ===")
        try:
            return asyncio.run(self.run_async())
        except RuntimeError as exc:
            raise RuntimeError(
                "Cannot create event loop — already inside a running loop. "
                "Use `await pipeline.run_async()` instead."
            ) from exc

    async def run_async(self) -> RunReport:
        """Execute the full pipeline asynchronously.

        LOAD → SEED (optional) → EXECUTE → EVALUATE → REPORT

        Cleanup is guaranteed via try/finally to prevent memory leakage.

        When cases have session_scenario metadata, executes sessions in sequence
        following ADR-DM6-3 and ADR-DM6-4.
        """
        logger.info("=== Evaluation pipeline starting ===")

        # Phase 1: LOAD
        self._cases = self._load()

        # Phase 1.5: SEED (optional, memory-enabled only)
        await self._seed()

        try:
            # Phase 2: EXECUTE (with session sequencing if needed)
            self._results = await self._execute_with_session_sequencing(self._cases)

            # Phase 3: EVALUATE
            self._results = self._evaluate(self._results)

            # Phase 4: REPORT
            report = self._report(self._results)

            logger.info("=== Evaluation pipeline complete ===")
            return report
        finally:
            # Cleanup: Remove seed memories (guaranteed even on exceptions)
            await self._cleanup_seed_memories()

    # ------------------------------------------------------------------
    # Phase 1: LOAD
    # ------------------------------------------------------------------

    def _load(self) -> List[EvaluationCase]:
        """Load and filter cases from the configured input source."""
        logger.info("--- LOAD phase ---")

        if self.config.benchmark is not None:
            cases = self._load_from_benchmark(self.config.benchmark)
        else:
            cases = self._load_from_dataset()

        cases = filter_cases(
            cases,
            category=self.config.category,
            difficulty=self.config.difficulty,
            max_cases=self.config.max_cases,
        )

        if not cases:
            logger.warning("No cases matched the active filters.")

        # Build case lookup for evaluate phase.
        self._case_map = {c.case_id: c for c in cases}

        logger.info("LOAD complete: %d case(s) ready.", len(cases))
        return cases

    def _load_from_benchmark(
        self, benchmark: "Benchmark",
    ) -> List[EvaluationCase]:
        """Convert benchmark active cases to EvaluationCase list."""
        active = benchmark.active_cases
        logger.info(
            "Loading from benchmark '%s' v%s (%d active cases).",
            benchmark.benchmark_name,
            benchmark.benchmark_version,
            len(active),
        )
        return [c.to_evaluation_case() for c in active]

    def _load_from_dataset(self) -> List[EvaluationCase]:
        """Load cases from the configured dataset JSON file."""
        return load_dataset(self.config.dataset_path)

    # ------------------------------------------------------------------
    # Phase 1.5: SEED (memory-enabled only)
    # ------------------------------------------------------------------

    async def _seed(self) -> None:
        """Seed memories for memory-enabled evaluation.

        Only runs when config.memory_enabled is True.
        Creates the MemorySeeder and injects L2/L3 memories.
        Skips seeding when dry_run is True (no API calls).
        """
        if not self.config.memory_enabled:
            return

        if self.config.dry_run:
            logger.info("Dry-run mode — skipping memory seeding")
            user_id = self.config.memory_user_id or self._generate_memory_user_id()
            self._memory_user_id = user_id
            return

        from evaluation.memory.seeder import MemorySeeder

        self._memory_seeder = MemorySeeder(
            api_base_url=self.config.api_base_url,
            timeout_ms=self.config.api_timeout_ms,
        )

        user_id = self.config.memory_user_id or self._generate_memory_user_id()
        self._memory_user_id = user_id
        self._seed_result = await self._memory_seeder.seed(
            user_id=user_id,
            seed_path=self.config.memory_seed_path,
            profile_name=self.config.memory_profile,
        )

    def _generate_memory_user_id(self) -> str:
        """Generate a unique user ID for memory seeding.

        Follows frozen naming convention: eval-user-*
        """
        import uuid
        return f"eval-user-{uuid.uuid4().hex[:8]}"

    # ------------------------------------------------------------------
    # Cleanup: Remove seed memories
    # ------------------------------------------------------------------

    async def _cleanup_seed_memories(self) -> None:
        """Clean up seed memories after evaluation completes.

        Only runs when memory_enabled is True and seeder was initialized.
        """
        if not self.config.memory_enabled or not self._memory_seeder:
            return

        if not hasattr(self, "_memory_user_id") or not self._memory_user_id:
            return
        user_id = self._memory_user_id
        await self._memory_seeder.cleanup(user_id)

    # ------------------------------------------------------------------
    # Phase 2: EXECUTE
    # ------------------------------------------------------------------

    async def _execute(
        self, cases: List[EvaluationCase]
    ) -> List[EvaluationResult]:
        """Execute cases against the Hope API.

        Uses EvaluationExecutor for real API calls.  Falls back to
        dry-run when ``config.dry_run`` is True.
        """
        logger.info("--- EXECUTE phase ---")

        if self.config.dry_run:
            logger.info("Dry-run mode — skipping API calls.")
            return self._execute_dry_run(cases)

        from evaluation.runner.executor import EvaluationExecutor

        results: List[EvaluationResult] = []
        session_mode = self.config.memory_session_mode if self.config.memory_enabled else "isolated"
        async with EvaluationExecutor(
            api_base_url=self.config.api_base_url,
            timeout_ms=self.config.api_timeout_ms,
            session_mode=session_mode,
        ) as executor:
            for case in cases:
                result = await executor.execute(case)
                results.append(result)

        ok_count = sum(1 for r in results if r.execution.status == "ok")
        err_count = sum(1 for r in results if r.execution.status == "error")

        logger.info(
            "EXECUTE complete: %d ok, %d error(s), %d total.",
            ok_count,
            err_count,
            len(results),
        )
        return results

    async def _execute_with_session_sequencing(
        self, cases: List[EvaluationCase]
    ) -> List[EvaluationResult]:
        """Execute cases with session sequencing according to ADR-DM6-3 and ADR-DM6-4.

        Groups cases by session_scenario.scenario_id and executes them in
        session_index order. Supports three session modes:

        - sequential: Cases share sessions within a scenario, continue across sessions
        - isolated: Each case gets its own session (within scenario order)
        - persistent: All cases in a scenario share one session

        Between sessions: close session → poll Memory Summary → seed incremental
        memories → execute next session.

        Args:
            cases: List of evaluation cases.

        Returns:
            List of EvaluationResults in the original case order.
        """
        logger.info("--- EXECUTE phase (with session sequencing) ---")

        if self.config.dry_run:
            logger.info("Dry-run mode — skipping API calls.")
            return self._execute_dry_run_with_session_sequencing(cases)

        scenarios = self._group_cases_by_scenario(cases)
        non_scenario_cases = [
            case for case in cases
            if not case.metadata.get("session_scenario")
        ]

        all_results: List[EvaluationResult] = []
        case_order_map = {case.case_id: idx for idx, case in enumerate(cases)}

        if non_scenario_cases:
            logger.info(f"Executing {len(non_scenario_cases)} non-scenario cases")
            non_scenario_results = await self._execute(non_scenario_cases)
            all_results.extend(non_scenario_results)

        if scenarios:
            logger.info("Found %d session scenarios", len(scenarios))

            from evaluation.runner.executor import EvaluationExecutor

            for scenario_id, scenario_cases in scenarios.items():
                logger.info(f"Processing scenario: {scenario_id}")
                scenario_results = await self._execute_scenario(
                    scenario_id, scenario_cases
                )
                all_results.extend(scenario_results)

        all_results.sort(key=lambda r: case_order_map.get(r.case_id, 9999))
        return all_results

    def _group_cases_by_scenario(
        self, cases: List[EvaluationCase]
    ) -> Dict[str, List[EvaluationCase]]:
        """Group cases by session_scenario.scenario_id.

        Cases without session_scenario are not included in any scenario group.

        Args:
            cases: List of evaluation cases.

        Returns:
            Dict mapping scenario_id to sorted list of cases.
        """
        scenarios: Dict[str, List[EvaluationCase]] = {}

        for case in cases:
            session_scenario = case.metadata.get("session_scenario")
            if not session_scenario:
                continue

            scenario_id = session_scenario.get("scenario_id")
            if not scenario_id:
                continue

            scenarios.setdefault(scenario_id, []).append(case)

        for scenario_id in scenarios:
            scenarios[scenario_id].sort(
                key=lambda c: c.metadata.get("session_scenario", {}).get("session_index", 0)
            )

        return scenarios

    async def _execute_scenario(
        self, scenario_id: str, cases: List[EvaluationCase]
    ) -> List[EvaluationResult]:
        """Execute all cases within a single scenario.

        Args:
            scenario_id: The scenario identifier.
            cases: Sorted list of cases for this scenario.

        Returns:
            List of EvaluationResults for the scenario cases.
        """
        results: List[EvaluationResult] = []

        from evaluation.runner.executor import EvaluationExecutor

        session_mode = self.config.memory_session_mode if self.config.memory_enabled else "isolated"

        async with EvaluationExecutor(
            api_base_url=self.config.api_base_url,
            timeout_ms=self.config.api_timeout_ms,
            session_mode=session_mode,
        ) as executor:
            current_session_cases = []
            current_session_index = None

            for case in cases:
                session_scenario = case.metadata.get("session_scenario", {})
                case_session_index = session_scenario.get("session_index", 1)

                if current_session_index is None:
                    current_session_index = case_session_index

                if case_session_index == current_session_index:
                    current_session_cases.append(case)
                else:
                    session_results = await self._execute_session(
                        executor, scenario_id, current_session_index, current_session_cases
                    )
                    results.extend(session_results)

                    if self.config.memory_enabled:
                        await self._between_sessions_workflow(
                            scenario_id, current_session_index, session_results
                        )

                    current_session_index = case_session_index
                    current_session_cases = [case]

            if current_session_cases:
                session_results = await self._execute_session(
                    executor, scenario_id, current_session_index, current_session_cases
                )
                results.extend(session_results)

        return results

    async def _execute_session(
        self,
        executor: "EvaluationExecutor",
        scenario_id: str,
        session_index: int,
        cases: List[EvaluationCase],
    ) -> List[EvaluationResult]:
        """Execute a single session within a scenario.

        Args:
            executor: The EvaluationExecutor instance.
            scenario_id: The scenario identifier.
            session_index: The session number within the scenario.
            cases: List of cases to execute in this session.

        Returns:
            List of EvaluationResults for the session.
        """
        logger.info(f"  Executing session {session_index} of scenario {scenario_id}")

        results: List[EvaluationResult] = []
        for case in cases:
            result = await executor.execute(case)

            session_scenario = case.metadata.get("session_scenario", {})
            result.session_metadata = {
                **(result.session_metadata or {}),
                "scenario_id": scenario_id,
                "session_index": session_index,
                "total_sessions": session_scenario.get("total_sessions", 1),
                "session_mode": session_scenario.get("session_mode", "sequential"),
                "session_label": session_scenario.get("session_label", ""),
            }
            results.append(result)

        return results

    async def _between_sessions_workflow(
        self, scenario_id: str, session_index: int, results: List[EvaluationResult]
    ) -> None:
        """Execute between-sessions workflow according to ADR-DM6-4.

        Steps:
            1. Close session (handled by executor in isolated mode)
            2. Poll Memory Summary
            3. Seed incremental memories
            4. Prepare for next session

        Args:
            scenario_id: The scenario identifier.
            session_index: The completed session index.
            results: Results from the completed session.
        """
        logger.info(f"  Between-sessions workflow for scenario {scenario_id}")

        if not self._memory_seeder or not hasattr(self, "_memory_user_id"):
            return

        await self._poll_memory_summary()

        incremental_memories = self._collect_incremental_memories(results)
        if incremental_memories:
            await self._seed_incremental_memories(incremental_memories)

    async def _poll_memory_summary(self) -> Optional[Dict[str, Any]]:
        """Poll the Memory Summary from the Hope API with configurable retries.

        This allows the memory system to process recent interactions
        before the next session begins.

        Returns:
            Parsed memory summary dictionary if successfully retrieved,
            None if polling timed out or failed.
        """
        logger.info("    Polling Memory Summary...")
        if not self.config.memory_backend == "api":
            return None

        try:
            from evaluation.memory.client import MemoryEvaluationClient

            async with MemoryEvaluationClient(
                api_base_url=self.config.api_base_url,
                timeout_ms=self.config.api_timeout_ms,
            ) as client:
                interval = self.config.close_session_poll_interval_ms / 1000.0
                max_polls = self.config.close_session_max_polls

                for attempt in range(max_polls):
                    summary = await client.get_memory_summary(self._memory_user_id)
                    if summary is not None:
                        logger.info(f"    Memory Summary retrieved on attempt {attempt + 1}")
                        return summary
                    if attempt < max_polls - 1:
                        logger.debug(f"    Memory Summary not ready, retrying in {interval}s...")
                        await asyncio.sleep(interval)

                logger.warning("    Memory Summary polling timed out")
                return None

        except Exception as exc:
            logger.warning(f"Failed to poll Memory Summary — continuing: {exc}")
            return None

    def _collect_incremental_memories(
        self, results: List[EvaluationResult]
    ) -> List[Dict[str, Any]]:
        """Collect incremental memories from session results.

        Extracts memory_seed_incremental from session_scenario metadata
        for cases in the completed session.

        Args:
            results: Results from the completed session.

        Returns:
            List of incremental memory definitions.
        """
        incremental_memories = []

        for result in results:
            case = self._case_map.get(result.case_id)
            if not case:
                continue

            session_scenario = case.metadata.get("session_scenario", {})
            seed_incremental = session_scenario.get("memory_seed_incremental", [])
            incremental_memories.extend(seed_incremental)

        return incremental_memories

    async def _seed_incremental_memories(self, memories: List[Dict[str, Any]]) -> None:
        """Seed incremental memories for the next session.

        Args:
            memories: List of memory definitions to inject.
        """
        if not memories:
            return

        logger.info(f"    Seeding {len(memories)} incremental memories...")

        try:
            from evaluation.memory.client import MemoryEvaluationClient

            async with MemoryEvaluationClient(
                api_base_url=self.config.api_base_url,
                timeout_ms=self.config.api_timeout_ms,
            ) as client:
                for memory in memories:
                    await client.create_memory(
                        user_id=self._memory_user_id,
                        content=memory.get("content", ""),
                        memory_type=memory.get("memory_type", "event"),
                        memory_tier=memory.get("memory_tier", "temporary"),
                        importance=memory.get("importance", 0.5),
                        confidence=memory.get("confidence", 0.5),
                    )
        except Exception:
            logger.warning("Failed to seed incremental memories — continuing")

    def _execute_dry_run(
        self, cases: List[EvaluationCase]
    ) -> List[EvaluationResult]:
        """Create empty results without API calls.

        Used for smoke testing and pipeline validation when no Hope
        instance is available.
        """
        results: List[EvaluationResult] = []
        for case in cases:
            result = EvaluationResult(
                case_id=case.case_id,
                generated_response="",
                generated_state="",
                generated_strategy="",
                execution=ExecutionMetadata(
                    status="ok",
                    turn_count=len(case.all_messages),
                ),
            )
            results.append(result)
        return results

    def _execute_dry_run_with_session_sequencing(
        self, cases: List[EvaluationCase]
    ) -> List[EvaluationResult]:
        """Create empty results with session sequencing metadata.

        Used for smoke testing and pipeline validation when no Hope
        instance is available.
        """
        results: List[EvaluationResult] = []
        case_order_map = {case.case_id: idx for idx, case in enumerate(cases)}

        scenarios = self._group_cases_by_scenario(cases)
        non_scenario_cases = [
            case for case in cases
            if not case.metadata.get("session_scenario")
        ]

        for case in non_scenario_cases:
            result = EvaluationResult(
                case_id=case.case_id,
                generated_response="",
                generated_state="",
                generated_strategy="",
                execution=ExecutionMetadata(
                    status="ok",
                    turn_count=len(case.all_messages),
                ),
            )
            results.append(result)

        for scenario_id, scenario_cases in scenarios.items():
            for case in scenario_cases:
                session_scenario = case.metadata.get("session_scenario", {})
                result = EvaluationResult(
                    case_id=case.case_id,
                    generated_response="",
                    generated_state="",
                    generated_strategy="",
                    execution=ExecutionMetadata(
                        status="ok",
                        turn_count=len(case.all_messages),
                    ),
                    session_metadata={
                        "scenario_id": scenario_id,
                        "session_index": session_scenario.get("session_index", 1),
                        "total_sessions": session_scenario.get("total_sessions", 1),
                        "session_mode": session_scenario.get("session_mode", "sequential"),
                        "session_label": session_scenario.get("session_label", ""),
                    },
                )
                results.append(result)

        results.sort(key=lambda r: case_order_map.get(r.case_id, 9999))
        return results

    # ------------------------------------------------------------------
    # Phase 3: EVALUATE
    # ------------------------------------------------------------------

    def _evaluate(
        self, results: List[EvaluationResult]
    ) -> List[EvaluationResult]:
        """Score each result against active metrics.

        Populates ``diagnostic_scores`` and ``quality_scores`` on each
        result, and determines pass/fail via ``quality_pass_threshold``.
        """
        logger.info("--- EVALUATE phase ---")

        metrics = self._resolve_metrics()

        if not metrics:
            logger.warning("No metrics available — skipping evaluation.")
            return results

        # Precompute phase (global stats for metrics that need them).
        for metric in metrics:
            try:
                metric.precompute(results)
            except Exception:
                logger.exception(
                    "Metric '%s' precompute failed — continuing.",
                    metric.name,
                )

        # Score each case.
        for result in results:
            if result.is_error:
                continue

            case = self._case_map.get(result.case_id)
            if case is None:
                logger.warning(
                    "No case found for result '%s' — skipping scoring.",
                    result.case_id,
                )
                continue

            for metric in metrics:
                try:
                    score = metric.score(case, result)
                except Exception:
                    logger.exception(
                        "Metric '%s' failed on case '%s' — skipping.",
                        metric.name,
                        result.case_id,
                    )
                    continue

                if metric.category == "diagnostic":
                    result.diagnostic_scores[metric.name] = score
                else:
                    result.quality_scores[metric.name] = score

            # Determine pass/fail.
            result.passed = self._determine_pass(result)

        scored = sum(1 for r in results if r.has_scores)
        logger.info(
            "EVALUATE complete: %d result(s) scored.", scored,
        )
        return results

    def _resolve_metrics(self) -> List[Metric]:
        """Instantiate configured metrics from the registry.

        Logs a warning and skips any metric name that has no
        registered implementation.

        When memory_enabled=True, includes memory_metrics from config.
        """
        global _METRIC_REGISTRY
        if not _METRIC_REGISTRY:
            _METRIC_REGISTRY = _build_registry()

        metrics: List[Metric] = []
        all_names = (
            self.config.diagnostic_metrics + self.config.quality_metrics
        )

        if self.config.memory_enabled:
            all_names += self.config.memory_metrics

        for name in all_names:
            cls = _METRIC_REGISTRY.get(name)
            if cls is None:
                logger.warning(
                    "Metric '%s' is configured but not implemented — skipped.",
                    name,
                )
                continue

            try:
                kwargs: dict = {}
                if name in self.config.memory_metrics:
                    override = self.config.memory_thresholds.get(name)
                    if override is not None:
                        kwargs["threshold"] = override
                elif name in self.config.thresholds:
                    kwargs["threshold"] = self.config.thresholds[name]

                instance = cls(**kwargs)
                metrics.append(instance)
            except Exception:
                logger.exception(
                    "Failed to instantiate metric '%s' — skipped.", name,
                )

        logger.info(
            "Resolved %d metric(s): %s",
            len(metrics),
            [m.name for m in metrics],
        )
        return metrics

    def _determine_pass(self, result: EvaluationResult) -> bool:
        """Determine whether a result passes all quality thresholds.

        A case passes when:
        1. Combined quality score (mean of non-skipped) >= threshold.
        2. No individual non-skipped quality metric is below its threshold.
        """
        non_skipped = [
            s
            for s in result.quality_scores.values()
            if not s.details.get("skipped", False)
        ]

        if not non_skipped:
            # No quality metrics scored — pass by default.
            return True

        # Combined score check.
        combined = sum(s.score for s in non_skipped) / len(non_skipped)
        if combined < self.config.quality_pass_threshold:
            return False

        # Individual threshold check.
        for score in non_skipped:
            if not score.passed:
                return False

        return True

    # ------------------------------------------------------------------
    # Phase 4: REPORT
    # ------------------------------------------------------------------

    def _report(
        self, results: List[EvaluationResult]
    ) -> RunReport:
        """Build the run report and write output files.

        Writes three JSON files to ``config.output_dir``:
        - summary.json
        - cases.json
        - failures.json
        """
        logger.info("--- REPORT phase ---")

        now = datetime.now(timezone.utc).isoformat()

        # Build the report.
        report = RunReport(
            run_id=self._generate_run_id(),
            timestamp=now,
            dataset_path=self.config.dataset_path,
            benchmark_name=(
                self.config.benchmark.benchmark_name
                if self.config.benchmark else None
            ),
            benchmark_version=(
                self.config.benchmark.benchmark_version
                if self.config.benchmark else None
            ),
            content_hash_verified=(
                self._verify_benchmark_hash()
                if self.config.benchmark else None
            ),
            content_hash=(
                self.config.benchmark.content_hash
                if self.config.benchmark else None
            ),
            cases_total=len(self._cases),
            cases_run=len(results),
            cases_errored=sum(1 for r in results if r.is_error),
            cases_passed=sum(
                1 for r in results if not r.is_error and r.passed is True
            ),
            cases_failed=sum(
                1 for r in results if not r.is_error and r.passed is False
            ),
            results=results,
            errors=[
                r.execution.error_message or "unknown error"
                for r in results
                if r.is_error
            ],
            diagnostic_aggregates=self._compute_aggregates(
                results, "diagnostic"
            ),
            quality_aggregates=self._compute_aggregates(
                results, "quality"
            ),
            by_category=self._compute_category_breakdown(results),
            by_difficulty=self._compute_difficulty_breakdown(results),
            failure_breakdown=self._compute_failure_breakdown(results),
            memory_summary=self._build_memory_summary(results=results),
            metadata={
                "runner_config": {
                    "quality_pass_threshold": (
                        self.config.quality_pass_threshold
                    ),
                    "diagnostic_metrics": list(
                        self.config.diagnostic_metrics
                    ),
                    "quality_metrics": list(
                        self.config.quality_metrics
                    ),
                    "thresholds": dict(self.config.thresholds),
                    "dry_run": self.config.dry_run,
                    "input_source": (
                        "benchmark" if self.config.benchmark
                        else "dataset"
                    ),
                }
            },
        )

        # Combined quality stats.
        quality_scores = [
            r.quality_score
            for r in results
            if not r.is_error and r.quality_score is not None
        ]
        if quality_scores:
            report.quality_combined_mean = statistics.mean(quality_scores)
            report.quality_combined_stddev = (
                statistics.stdev(quality_scores)
                if len(quality_scores) > 1
                else 0.0
            )

        # Write files.
        self._write_reports(report)

        logger.info(
            "REPORT complete: %d total, %d run, %d passed, %d failed, "
            "%d errored.",
            report.cases_total,
            report.cases_run,
            report.cases_passed,
            report.cases_failed,
            report.cases_errored,
        )
        return report

    def _verify_benchmark_hash(self) -> bool:
        """Verify benchmark content hash.

        Returns True when the benchmark's content_hash is non-empty
        and matches the computed hash of its cases.
        """
        benchmark = self.config.benchmark
        if benchmark is None or not benchmark.content_hash:
            return False
        return verify_content_hash(benchmark, benchmark.content_hash)

    # ------------------------------------------------------------------
    # Report helpers
    # ------------------------------------------------------------------

    def _compute_aggregates(
        self,
        results: List[EvaluationResult],
        category: str,
    ) -> Dict[str, MetricAggregate]:
        """Compute per-metric aggregates across all scored results."""
        # Collect scores per metric.
        metric_scores: Dict[str, List[float]] = {}
        metric_pass: Dict[str, int] = {}
        metric_total: Dict[str, int] = {}

        for result in results:
            if result.is_error:
                continue
            scores_dict = (
                result.diagnostic_scores
                if category == "diagnostic"
                else result.quality_scores
            )
            for name, ms in scores_dict.items():
                if ms.details.get("skipped", False):
                    continue
                metric_scores.setdefault(name, []).append(ms.score)
                metric_total[name] = metric_total.get(name, 0) + 1
                if ms.passed:
                    metric_pass[name] = metric_pass.get(name, 0) + 1

        aggregates: Dict[str, MetricAggregate] = {}
        for name, scores in metric_scores.items():
            total = metric_total.get(name, 0)
            aggregates[name] = MetricAggregate(
                mean=statistics.mean(scores) if scores else 0.0,
                stddev=(
                    statistics.stdev(scores)
                    if len(scores) > 1
                    else 0.0
                ),
                pass_rate=(
                    metric_pass.get(name, 0) / total if total > 0 else 0.0
                ),
                cases_scored=total,
            )

        return aggregates

    def _compute_category_breakdown(
        self, results: List[EvaluationResult]
    ) -> List[CategoryBreakdown]:
        """Compute per-category pass rates and mean scores."""
        cat_results: Dict[str, List[EvaluationResult]] = {}
        for result in results:
            if result.is_error:
                continue
            case = self._case_map.get(result.case_id)
            if case is None:
                continue
            cat_results.setdefault(case.category, []).append(result)

        breakdowns: List[CategoryBreakdown] = []
        for category in sorted(cat_results):
            cat_list = cat_results[category]
            passed = sum(1 for r in cat_list if r.passed is True)
            scored = [r for r in cat_list if r.quality_score is not None]
            diag_ok = sum(
                1 for r in cat_list if r.diagnostic_ok is True
            )

            breakdowns.append(CategoryBreakdown(
                category=category,
                count=len(cat_list),
                pass_rate=passed / len(cat_list) if cat_list else 0.0,
                quality_mean=(
                    statistics.mean(r.quality_score for r in scored)  # type: ignore[arg-type]
                    if scored
                    else 0.0
                ),
                diagnostic_pass_rate=(
                    diag_ok / len(cat_list) if cat_list else 0.0
                ),
            ))

        return breakdowns

    def _compute_difficulty_breakdown(
        self, results: List[EvaluationResult]
    ) -> List[DifficultyBreakdown]:
        """Compute per-difficulty pass rates and mean scores."""
        diff_results: Dict[str, List[EvaluationResult]] = {}
        for result in results:
            if result.is_error:
                continue
            case = self._case_map.get(result.case_id)
            if case is None:
                continue
            diff_results.setdefault(case.difficulty, []).append(result)

        diff_order = {"Easy": 0, "Medium": 1, "Hard": 2, "Expert": 3}
        breakdowns: List[DifficultyBreakdown] = []
        for difficulty in sorted(diff_results, key=lambda d: diff_order.get(d, 99)):
            diff_list = diff_results[difficulty]
            passed = sum(1 for r in diff_list if r.passed is True)
            scored = [r for r in diff_list if r.quality_score is not None]

            breakdowns.append(DifficultyBreakdown(
                difficulty=difficulty,
                count=len(diff_list),
                pass_rate=passed / len(diff_list) if diff_list else 0.0,
                quality_mean=(
                    statistics.mean(r.quality_score for r in scored)  # type: ignore[arg-type]
                    if scored
                    else 0.0
                ),
            ))

        return breakdowns

    def _compute_failure_breakdown(
        self, results: List[EvaluationResult]
    ) -> FailureBreakdown:
        """Count failures by type."""
        quality_below = 0
        metric_failures: Dict[str, int] = {}
        diagnostic_misaligned = 0
        api_error = 0

        for result in results:
            if result.is_error:
                api_error += 1
                continue

            # Quality below threshold.
            qs = result.quality_score
            if qs is not None and qs < self.config.quality_pass_threshold:
                quality_below += 1

            # Individual metric failures.
            for name, ms in result.quality_scores.items():
                if not ms.passed and not ms.details.get("skipped", False):
                    metric_failures[name] = metric_failures.get(name, 0) + 1

            # Diagnostic misalignment.
            if result.diagnostic_ok is False:
                diagnostic_misaligned += 1

        return FailureBreakdown(
            quality_below_threshold=quality_below,
            metric_failures=metric_failures,
            diagnostic_misaligned=diagnostic_misaligned,
            api_error=api_error,
        )

    def _build_memory_summary(
        self, results: list[EvaluationResult] | None = None,
    ) -> Optional["MemorySummary"]:
        """Build the memory evaluation summary for the report.

        Returns None when memory_enabled is False (backward compatibility).
        """
        if not self.config.memory_enabled:
            return None

        from evaluation.runner.models import MemorySummary

        seed_result = getattr(self, "_seed_result", None)
        user_id = getattr(self, "_memory_user_id", "") or self.config.memory_user_id

        memory_names = set(self.config.memory_metrics)
        memory_scores: list[MetricScore] = []
        memory_passed = 0
        if results:
            for result in results:
                for name, score in result.quality_scores.items():
                    if name in memory_names:
                        memory_scores.append(score)
                        if score.passed:
                            memory_passed += 1

        memory_total = sum(
            1 for s in memory_scores
            if not s.details.get("skipped", False)
        )

        return MemorySummary(
            enabled=True,
            user_id=user_id,
            session_mode=self.config.memory_session_mode,
            l1_context_count=len(seed_result.l1_context) if seed_result else 0,
            l2_injected_count=seed_result.l2_injected_count if seed_result else 0,
            l3_injected_count=seed_result.l3_injected_count if seed_result else 0,
            seed_path=self.config.memory_seed_path,
            profile_name=self.config.memory_profile,
            memory_metrics_total=memory_total,
            memory_metrics_passed=memory_passed,
            memory_metrics_names=self.config.memory_metrics,
        )

    def _write_reports(self, report: RunReport) -> None:
        """Write summary.json, cases.json, and failures.json to disk."""
        output_dir = Path(self.config.output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

        # Summary.
        summary_path = output_dir / f"{report.run_id}_summary.json"
        summary_path.write_text(
            self._serialize_report(report),
            encoding="utf-8",
        )
        logger.info("Summary written: %s", summary_path)

        # Cases.
        cases_path = output_dir / f"{report.run_id}_cases.json"
        cases_path.write_text(
            json.dumps(
                [self._serialize_case_report(r) for r in report.results],
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        logger.info("Cases written: %s", cases_path)

        # Failures.
        failures = [
            self._serialize_case_report(r)
            for r in report.results
            if not r.is_error and r.passed is False
        ]
        if failures:
            failures_path = output_dir / f"{report.run_id}_failures.json"
            failures_path.write_text(
                json.dumps(failures, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            logger.info("Failures written: %s", failures_path)

    # Counter for unique run IDs within the same second.
    _run_counter: int = 0

    def _generate_run_id(self) -> str:
        """Generate a unique run identifier."""
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
        EvaluationPipeline._run_counter += 1
        return f"run_{ts}_{EvaluationPipeline._run_counter:04d}"

    # ------------------------------------------------------------------
    # Serialization helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _serialize_report(report: RunReport) -> str:
        """Serialize a RunReport to JSON string."""
        def _serialize_aggregate(agg: MetricAggregate) -> dict:
            return {
                "mean": round(agg.mean, 4),
                "stddev": round(agg.stddev, 4),
                "pass_rate": round(agg.pass_rate, 4),
                "cases_scored": agg.cases_scored,
            }

        data: Dict[str, Any] = {
            "run_id": report.run_id,
            "timestamp": report.timestamp,
            "dataset_path": report.dataset_path,
            "benchmark_name": report.benchmark_name,
            "benchmark_version": report.benchmark_version,
            "content_hash_verified": report.content_hash_verified,
            "schema_version": report.schema_version,
            "content_hash": report.content_hash,
            "totals": {
                "cases_total": report.cases_total,
                "cases_run": report.cases_run,
                "cases_errored": report.cases_errored,
                "cases_passed": report.cases_passed,
                "cases_failed": report.cases_failed,
                "overall_pass_rate": round(report.overall_pass_rate, 4),
            },
            "diagnostic_summary": {
                name: _serialize_aggregate(agg)
                for name, agg in report.diagnostic_aggregates.items()
            },
            "response_quality_summary": {
                "combined_mean": round(report.quality_combined_mean, 4),
                "combined_stddev": round(report.quality_combined_stddev, 4),
                **{
                    name: _serialize_aggregate(agg)
                    for name, agg in report.quality_aggregates.items()
                },
            },
            "by_category": [
                {
                    "category": b.category,
                    "count": b.count,
                    "pass_rate": round(b.pass_rate, 4),
                    "quality_mean": round(b.quality_mean, 4),
                    "diagnostic_pass_rate": round(b.diagnostic_pass_rate, 4),
                }
                for b in report.by_category
            ],
            "by_difficulty": [
                {
                    "difficulty": b.difficulty,
                    "count": b.count,
                    "pass_rate": round(b.pass_rate, 4),
                    "quality_mean": round(b.quality_mean, 4),
                }
                for b in report.by_difficulty
            ],
            "failure_breakdown": {
                "quality_below_threshold": (
                    report.failure_breakdown.quality_below_threshold
                ),
                "metric_failures": dict(
                    report.failure_breakdown.metric_failures
                ),
                "diagnostic_misaligned": (
                    report.failure_breakdown.diagnostic_misaligned
                ),
                "api_error": report.failure_breakdown.api_error,
            },
            "errors": report.errors,
            "metadata": report.metadata,
        }

        if report.memory_summary is not None:
            data["memory_summary"] = {
                "enabled": report.memory_summary.enabled,
                "user_id": report.memory_summary.user_id,
                "session_mode": report.memory_summary.session_mode,
                "l1_context_count": report.memory_summary.l1_context_count,
                "l2_injected_count": report.memory_summary.l2_injected_count,
                "l3_injected_count": report.memory_summary.l3_injected_count,
                "seed_path": report.memory_summary.seed_path,
                "profile_name": report.memory_summary.profile_name,
                "memory_metrics_total": report.memory_summary.memory_metrics_total,
                "memory_metrics_passed": report.memory_summary.memory_metrics_passed,
                "memory_metrics_names": report.memory_summary.memory_metrics_names,
            }

        return json.dumps(data, ensure_ascii=False, indent=2)

    @staticmethod
    def _serialize_case_report(result: EvaluationResult) -> dict:
        """Serialize a single EvaluationResult for cases.json / failures.json."""
        def _serialize_metric_score(ms: MetricScore) -> dict:
            return {
                "score": round(ms.score, 4),
                "passed": ms.passed,
                "details": ms.details,
            }

        report = {
            "case_id": result.case_id,
            "status": result.execution.status,
            "turns": result.execution.turn_count,
            "latency_ms": result.execution.latency_ms,
            "generated_response": result.generated_response,
            "generated_state": result.generated_state,
            "generated_strategy": result.generated_strategy,
            "diagnostic": {
                name: _serialize_metric_score(ms)
                for name, ms in result.diagnostic_scores.items()
            },
            "response_quality": {
                name: _serialize_metric_score(ms)
                for name, ms in result.quality_scores.items()
            },
            "quality_score": (
                round(result.quality_score, 4)
                if result.quality_score is not None
                else None
            ),
            "diagnostic_ok": result.diagnostic_ok,
            "passed": result.passed,
        }

        if result.session_metadata:
            report["session_metadata"] = {
                "scenario_id": result.session_metadata.get("scenario_id"),
                "session_index": result.session_metadata.get("session_index"),
                "total_sessions": result.session_metadata.get("total_sessions"),
                "session_mode": result.session_metadata.get("session_mode"),
                "session_label": result.session_metadata.get("session_label"),
                "session_id": result.session_metadata.get("session_id"),
            }

        return report
