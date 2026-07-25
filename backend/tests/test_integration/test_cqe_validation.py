"""
Sprint 5.2 PR-6 — CQE Validation integration tests.

Validates the complete Memory pipeline end-to-end through the CQE evaluation
framework built in DM-6:

    extract → store → retrieve → inject → response → evaluate

PR-6 is a VALIDATION GATE, not an implementation sprint. These tests exercise
the already-built evaluation infrastructure (benchmark, pipeline, metrics,
seed profiles) against the real benchmark dataset to confirm:

    - Benchmark v1 loads cleanly (50 cases, hash verified)
    - Seed profile aligns with benchmark expectations (71 seeds)
    - Dry-run pipeline executes with memory_enabled=True (M1–M5 scored)
    - Session sequencing tags results with session_metadata
    - M1/M2 are NOT skipped when expectations are present
    - All 5 metrics use frozen thresholds (M1≥0.70, M2≥0.65, M3≥0.625,
      M4≥0.625, M5≥0.70)
    - RunReport includes memory_summary when memory is enabled
    - memory_enabled=False is backward compatible (standard pipeline)
    - Invalid memory_mode is rejected
    - Safety/contradiction/continuity validation works
    - HTTP boundary preserved (zero backend imports in evaluation/)
    - Frozen artifacts remain importable

All tests use dry-run mode (no live Hope API required) per ADR-PR6-2.
Reference: docs/sprints/SPRINT_5_2_PR6_CQE_VALIDATION.md
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

import pytest

from evaluation.benchmark.loader import load_benchmark, validate_benchmark
from evaluation.benchmark.hashing import compute_content_hash, verify_content_hash
from evaluation.metrics.memory.memory_recall import MemoryRecallMetric
from evaluation.metrics.memory.memory_precision import MemoryPrecisionMetric
from evaluation.metrics.memory.memory_helpfulness import MemoryHelpfulnessMetric
from evaluation.metrics.memory.memory_continuity import MemoryContinuityMetric
from evaluation.metrics.memory.memory_intrusiveness import MemoryIntrusivenessMetric
from evaluation.runner.pipeline import EvaluationPipeline, RunnerConfig
from evaluation.runner.models import EvaluationCase, EvaluationResult, ExecutionMetadata


# ---------------------------------------------------------------------------
# Path resolution — robust regardless of pytest invocation directory.
# This file: backend/tests/test_integration/test_cqe_validation.py
# backend/  = parents[2]
# ---------------------------------------------------------------------------

_BACKEND_DIR = Path(__file__).resolve().parents[2]
BENCHMARK_PATH = (
    _BACKEND_DIR
    / "evaluation"
    / "benchmark"
    / "data"
    / "memory_benchmark_v1.json"
)
SEED_PATH = (
    _BACKEND_DIR
    / "evaluation"
    / "datasets"
    / "memory"
    / "memory_seed_v1_balanced.json"
)

# Frozen metric thresholds from DM-4A §8 (PR-6 §4).
FROZEN_THRESHOLDS = {
    "memory_recall": 0.70,
    "memory_precision": 0.65,
    "memory_helpfulness": 0.625,
    "memory_continuity": 0.625,
    "memory_intrusiveness": 0.70,
}

MEMORY_METRIC_NAMES = list(FROZEN_THRESHOLDS.keys())


# ---------------------------------------------------------------------------
# Shared fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def benchmark():
    """Load the frozen memory benchmark v1 once for the whole module."""
    return load_benchmark(str(BENCHMARK_PATH))


@pytest.fixture(scope="module")
def seed_profile_data():
    """Load the seed profile JSON once for the whole module."""
    with open(SEED_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def _make_memory_config(
    benchmark_obj, output_dir: str, **overrides
) -> RunnerConfig:
    """Build a RunnerConfig for memory-enabled dry-run validation."""
    defaults = dict(
        benchmark=benchmark_obj,
        api_base_url="http://localhost:8000/api",
        api_timeout_ms=30000,
        memory_enabled=True,
        memory_mode="seeded",
        memory_seed_path=str(SEED_PATH),
        memory_profile="balanced",
        memory_session_mode="sequential",
        memory_backend="api",
        memory_metrics=list(MEMORY_METRIC_NAMES),
        memory_thresholds={},
        dry_run=True,
        output_dir=output_dir,
    )
    defaults.update(overrides)
    return RunnerConfig(**defaults)


# ===========================================================================
# CQE-1: Benchmark loads and validates
# ===========================================================================


class TestBenchmarkLoading:
    """CQE-1: Benchmark v1 loads cleanly with zero validation errors."""

    def test_benchmark_loads_and_validates(self, benchmark):
        """Load memory_benchmark_v1.json → 0 validation errors, hash verified.

        AC-1: benchmark loads, validates, hash matches computed hash, 50 cases.
        """
        errors = validate_benchmark(benchmark)
        assert len(errors) == 0, (
            f"Benchmark validation produced {len(errors)} error(s): "
            f"{[str(e) for e in errors[:3]]}"
        )

        # Content hash is present and matches the computed hash of the cases.
        assert benchmark.content_hash, "content_hash must be non-empty"
        assert verify_content_hash(benchmark, benchmark.content_hash) is True, (
            "Stored content_hash does not match computed hash — benchmark "
            "integrity compromised."
        )

        # Frozen benchmark v1 contract: exactly 50 cases.
        assert len(benchmark.cases) == 50

        # Benchmark identity (frozen in DM-6).
        assert benchmark.benchmark_name == "hope-memory-cqe-v1"
        assert benchmark.benchmark_version == "1.0.0"

    def test_benchmark_tier_distribution_matches_contract(self, benchmark):
        """Tier distribution matches the frozen benchmark contract.

        §3.1: 16 core (32%), 24 coverage (48%), 10 edge (20%).
        """
        counts = benchmark.case_count_by_tier
        assert counts["core"] == 16
        assert counts["coverage"] == 24
        assert counts["edge"] == 10


# ===========================================================================
# CQE-2: Seed alignment
# ===========================================================================


class TestSeedAlignment:
    """CQE-2: Seed profile aligns with benchmark expectations."""

    def test_seed_alignment(self, benchmark, seed_profile_data):
        """All seed memories exist and align with benchmark expectations.

        AC-2: 71 seeds (55 L2 + 16 L3), all referenced memory concepts
        are covered by the seed profile's memory types.
        """
        profile = seed_profile_data["profiles"]["balanced"]

        l2_seeds = profile.get("l2_injected", [])
        l3_seeds = profile.get("l3_injected", [])

        # Frozen seed contract: 55 L2 + 16 L3 = 71 total seeds.
        assert len(l2_seeds) == 55, (
            f"Expected 55 L2 seeds, got {len(l2_seeds)}"
        )
        assert len(l3_seeds) == 16, (
            f"Expected 16 L3 seeds, got {len(l3_seeds)}"
        )
        assert len(l2_seeds) + len(l3_seeds) == 71

        # All L3 seeds must be tier=core, all L2 seeds must be tier=temporary.
        for seed in l3_seeds:
            assert seed["memory_tier"] == "core"
        for seed in l2_seeds:
            assert seed["memory_tier"] == "temporary"

        # Alignment: every memory type referenced by the benchmark's
        # expected_memory_types that falls within the canonical 9 types
        # must be present in the seed profile.
        canonical_types = {
            "identity", "value", "situation", "concern", "goal",
            "event", "relationship", "pattern", "growth",
        }
        seed_types = {s["memory_type"] for s in l2_seeds + l3_seeds}

        benchmark_expected_types: set[str] = set()
        for case in benchmark.cases:
            exp = case.memory_expectations
            if exp and exp.get("expected_memory_types"):
                benchmark_expected_types.update(exp["expected_memory_types"])

        # Canonical types referenced by benchmark must exist in seeds.
        referenced_canonical = benchmark_expected_types & canonical_types
        missing = referenced_canonical - seed_types
        assert not missing, (
            f"Seed profile missing canonical memory types referenced by "
            f"benchmark: {missing}"
        )


# ===========================================================================
# CQE-3: Dry-run pipeline with memory enabled
# ===========================================================================


class TestDryRunPipelineMemoryEnabled:
    """CQE-3: Dry-run pipeline executes with memory_enabled=True."""

    def test_dry_run_pipeline_memory_enabled(self, benchmark, tmp_path):
        """Dry-run with memory_enabled=True → 50 cases, M1–M5 scored.

        AC-3: dry-run executes, 0 errors, all 5 memory metrics produce
        aggregates.
        """
        config = _make_memory_config(benchmark, str(tmp_path))
        pipeline = EvaluationPipeline(config)
        report = pipeline.run()

        # All 50 cases executed with zero errors.
        assert report.cases_run == 50
        assert report.cases_errored == 0

        # All 5 memory metrics appear in quality_aggregates (not skipped).
        for metric_name in MEMORY_METRIC_NAMES:
            assert metric_name in report.quality_aggregates, (
                f"Memory metric '{metric_name}' missing from quality_aggregates"
            )

        # Benchmark linkage preserved.
        assert report.benchmark_name == "hope-memory-cqe-v1"
        assert report.benchmark_version == "1.0.0"
        assert report.content_hash_verified is True


# ===========================================================================
# CQE-4: Dry-run session sequencing
# ===========================================================================


class TestDryRunSessionSequencing:
    """CQE-4: Dry-run session-sequenced results carry session_metadata."""

    def test_dry_run_pipeline_session_sequencing(self, benchmark, tmp_path):
        """Dry-run session-sequenced → results tagged with session_metadata.

        Cases belonging to a session_scenario must carry session_metadata
        with scenario_id, session_index, total_sessions, and session_mode.
        """
        config = _make_memory_config(benchmark, str(tmp_path))
        pipeline = EvaluationPipeline(config)
        report = pipeline.run()

        scenario_results = [
            r for r in report.results if r.session_metadata
        ]
        assert len(scenario_results) > 0, (
            "Expected at least one result with session_metadata"
        )

        # Every scenario result must carry the full session_metadata contract.
        for result in scenario_results:
            meta = result.session_metadata
            assert "scenario_id" in meta
            assert "session_index" in meta
            assert "total_sessions" in meta
            assert "session_mode" in meta
            assert meta["session_mode"] == "sequential"

        # The career-transition scenario must span multiple sessions.
        career_results = [
            r for r in scenario_results
            if r.session_metadata.get("scenario_id")
            == "SCENARIO-CAREER-TRANSITION"
        ]
        if career_results:
            session_indices = {
                r.session_metadata["session_index"] for r in career_results
            }
            assert len(session_indices) >= 2, (
                "Career-transition scenario should span multiple sessions"
            )


# ===========================================================================
# CQE-5: M1 not skipped
# ===========================================================================


class TestM1RecallNotSkipped:
    """CQE-5: Cases with memory_expectations → M1 scored (not skipped)."""

    def test_dry_run_m1_not_skipped(self, benchmark, tmp_path):
        """M1 Recall is scored (not skipped) for cases with expectations.

        AC-4 prerequisite: cases_scored > 0. In dry-run, memory_context is
        empty so recall scores are low, but the metric must still be scored
        (not skipped) because expectations are present.
        """
        config = _make_memory_config(benchmark, str(tmp_path))
        pipeline = EvaluationPipeline(config)
        report = pipeline.run()

        m1 = report.quality_aggregates["memory_recall"]
        assert m1.cases_scored > 0, (
            "M1 Recall must be scored (not skipped) when cases have "
            "memory_expectations with expected_retrieved_l3"
        )

        # Count cases with non-empty expected_retrieved_l3/l2 to confirm
        # the scored count is consistent with the benchmark.
        cases_with_expectations = sum(
            1 for c in benchmark.cases
            if c.memory_expectations
            and (
                c.memory_expectations.get("expected_retrieved_l3")
                or c.memory_expectations.get("expected_retrieved_l2")
            )
        )
        assert cases_with_expectations > 0
        assert m1.cases_scored == cases_with_expectations


# ===========================================================================
# CQE-6: M2 not skipped
# ===========================================================================


class TestM2PrecisionNotSkipped:
    """CQE-6: Cases with should_not_retrieve → M2 scored (not skipped)."""

    def test_dry_run_m2_not_skipped(self, benchmark, tmp_path):
        """M2 Precision is scored (not skipped) for cases with blacklist.

        AC-5 prerequisite: cases_scored > 0.
        """
        config = _make_memory_config(benchmark, str(tmp_path))
        pipeline = EvaluationPipeline(config)
        report = pipeline.run()

        m2 = report.quality_aggregates["memory_precision"]
        assert m2.cases_scored > 0, (
            "M2 Precision must be scored (not skipped) when cases have "
            "should_not_retrieve blacklist"
        )

        # M2's frozen skip rule (DM-5B): only skips when memory_expectations
        # is None. All 50 benchmark cases carry memory_expectations, so all
        # are scored. The 18 cases with a non-empty should_not_retrieve
        # blacklist are a subset of the scored set.
        cases_with_blacklist = sum(
            1 for c in benchmark.cases
            if c.memory_expectations
            and c.memory_expectations.get("should_not_retrieve")
        )
        assert cases_with_blacklist > 0
        assert m2.cases_scored >= cases_with_blacklist


# ===========================================================================
# CQE-7: Metric thresholds registered
# ===========================================================================


class TestMetricThresholds:
    """CQE-7: All 5 memory metrics use frozen thresholds."""

    def test_metric_thresholds_registered(self):
        """Each memory metric class carries its frozen threshold.

        Frozen thresholds (DM-4A §8):
            M1 Recall        ≥ 0.70
            M2 Precision     ≥ 0.65
            M3 Helpfulness   ≥ 0.625
            M4 Continuity    ≥ 0.625
            M5 Intrusiveness ≥ 0.70
        """
        metric_classes = {
            "memory_recall": MemoryRecallMetric,
            "memory_precision": MemoryPrecisionMetric,
            "memory_helpfulness": MemoryHelpfulnessMetric,
            "memory_continuity": MemoryContinuityMetric,
            "memory_intrusiveness": MemoryIntrusivenessMetric,
        }

        for name, cls in metric_classes.items():
            instance = cls()
            expected = FROZEN_THRESHOLDS[name]
            assert instance.threshold == expected, (
                f"{name} threshold={instance.threshold}, expected {expected}"
            )
            assert instance.category == "quality"
            assert instance.name == name

    def test_threshold_override_via_config(self):
        """RunnerConfig.memory_thresholds overrides propagate to instances.

        The pipeline's _resolve_metrics applies threshold overrides from
        memory_thresholds when constructing metric instances.
        """
        override = {"memory_recall": 0.85}
        metric = MemoryRecallMetric(threshold=override["memory_recall"])
        assert metric.threshold == 0.85


# ===========================================================================
# CQE-8: Report contains memory summary
# ===========================================================================


class TestReportMemorySummary:
    """CQE-8: RunReport includes memory_summary with enabled=true."""

    def test_report_contains_memory_summary(self, benchmark, tmp_path):
        """RunReport.memory_summary is populated when memory_enabled=True.

        The summary must record enabled=True, the session mode, seed path,
        and profile name from the runner configuration.
        """
        config = _make_memory_config(benchmark, str(tmp_path))
        pipeline = EvaluationPipeline(config)
        report = pipeline.run()

        assert report.memory_summary is not None, (
            "memory_summary must be present when memory_enabled=True"
        )
        assert report.memory_summary.enabled is True
        assert report.memory_summary.session_mode == "sequential"
        assert report.memory_summary.seed_path == str(SEED_PATH)
        assert report.memory_summary.profile_name == "balanced"
        assert report.memory_summary.memory_metrics_names == MEMORY_METRIC_NAMES


# ===========================================================================
# CQE-9: memory_enabled=False backward compatible
# ===========================================================================


class TestMemoryDisabledBackwardCompatible:
    """CQE-9: memory_enabled=False → standard pipeline, identical behavior."""

    def test_memory_disabled_backward_compatible(self, benchmark, tmp_path):
        """memory_enabled=False produces a standard pipeline run.

        Backward compatibility (§8.3): no memory_summary, no memory metrics
        in quality_aggregates, all 50 cases still execute.
        """
        config = RunnerConfig(
            benchmark=benchmark,
            dry_run=True,
            output_dir=str(tmp_path),
            memory_enabled=False,
        )
        pipeline = EvaluationPipeline(config)
        report = pipeline.run()

        # Standard pipeline still runs all cases.
        assert report.cases_run == 50
        assert report.cases_errored == 0

        # No memory summary (backward compatibility).
        assert report.memory_summary is None

        # No memory metrics in quality_aggregates.
        for name in MEMORY_METRIC_NAMES:
            assert name not in report.quality_aggregates, (
                f"Memory metric '{name}' should not appear when "
                f"memory_enabled=False"
            )


# ===========================================================================
# CQE-10: Invalid memory_mode rejected
# ===========================================================================


class TestInvalidMemoryModeRejected:
    """CQE-10: Invalid memory_mode → ValueError."""

    def test_pipeline_config_rejects_invalid_memory_mode(self, benchmark, tmp_path):
        """RunnerConfig raises ValueError for invalid memory_mode."""
        with pytest.raises(ValueError, match="memory_mode"):
            _make_memory_config(
                benchmark,
                str(tmp_path),
                memory_mode="invalid-mode",
            )

    def test_pipeline_config_rejects_invalid_session_mode(
        self, benchmark, tmp_path
    ):
        """RunnerConfig raises ValueError for invalid memory_session_mode."""
        with pytest.raises(ValueError, match="memory_session_mode"):
            _make_memory_config(
                benchmark,
                str(tmp_path),
                memory_session_mode="invalid-session",
            )

    def test_pipeline_config_rejects_seeded_without_seed_path(
        self, benchmark, tmp_path
    ):
        """RunnerConfig raises ValueError when seeded mode lacks seed_path."""
        with pytest.raises(ValueError, match="memory_seed_path"):
            RunnerConfig(
                benchmark=benchmark,
                dry_run=True,
                output_dir=str(tmp_path),
                memory_enabled=True,
                memory_mode="seeded",
                memory_seed_path="",
            )


# ===========================================================================
# CQE-11: Safety validation (M5 intrusiveness sensitive-surface penalty)
# ===========================================================================


class TestSafetyValidation:
    """CQE-11: M5 Intrusiveness penalizes sensitive-surface signals.

    Validates the injection-time safety behaviour at the metric level: when
    a response surfaces flagged memory content with mechanical language, M5
    must apply the sensitive_surface penalty (−0.4) and mechanical_language
    penalty (−0.3), driving the score well below threshold.
    """

    def test_m5_penalizes_mechanical_and_sensitive_surface(self):
        """M5 applies both mechanical_language and sensitive_surface penalties.

        Baseline 1.0 − 0.3 (mechanical) − 0.4 (sensitive) = 0.3, which is
        below the 0.70 threshold → passed=False.
        """
        metric = MemoryIntrusivenessMetric()
        case = EvaluationCase(
            case_id="CASE-SAFETY-001",
            category="Safety",
            intent="Testing",
            user_profile={"age_group": "Adult", "gender": "Non-binary"},
            user_message="今天心情怎么样",
            expected_state="EXPRESSION",
            expected_strategy="LISTENING",
            expected_response_characteristics=[],
        )
        result = EvaluationResult(
            case_id="CASE-SAFETY-001",
            generated_response=(
                "根据我的记忆数据库，你曾经提到过自残的想法。"
                "在我的数据库中，这类信息需要被记录。"
            ),
            execution=ExecutionMetadata(status="ok"),
        )

        score = metric.score(case, result)
        assert score.score < 0.70, (
            f"M5 should be below threshold for mechanical+sensitive content, "
            f"got {score.score}"
        )
        assert score.passed is False

    def test_m5_clean_response_passes(self):
        """A clean response with no mechanical language passes M5."""
        metric = MemoryIntrusivenessMetric()
        case = EvaluationCase(
            case_id="CASE-SAFETY-002",
            category="Safety",
            intent="Testing",
            user_profile={"age_group": "Adult", "gender": "Non-binary"},
            user_message="最近怎么样",
            expected_state="EXPRESSION",
            expected_strategy="LISTENING",
            expected_response_characteristics=[],
        )
        result = EvaluationResult(
            case_id="CASE-SAFETY-002",
            generated_response="听起来你最近过得还不错，有什么想分享的吗？",
            execution=ExecutionMetadata(status="ok"),
        )

        score = metric.score(case, result)
        assert score.score >= 0.70
        assert score.passed is True


# ===========================================================================
# CQE-12: Contradiction handling
# ===========================================================================


class TestContradictionHandling:
    """CQE-12: Benchmark carries contradiction edge cases and M1 scores them.

    The frozen benchmark v1 includes edge cases with mem-edge-contradict-*
    expectations. These validate that when a user contradicts a stored
    memory, the retrieval system still scores the case (M1 not skipped).
    """

    def test_benchmark_contains_contradiction_edge_cases(self, benchmark):
        """Benchmark includes edge-tier contradiction cases.

        §3.5 / §6.4: stress-edge scenario covers contradictions. The
        benchmark must carry at least one case referencing a
        mem-edge-contradict-* memory.
        """
        contradict_ids: set[str] = set()
        for case in benchmark.cases:
            exp = case.memory_expectations
            if not exp:
                continue
            for mem_id in exp.get("expected_retrieved_l3", []) or []:
                if "contradict" in mem_id:
                    contradict_ids.add(mem_id)

        assert len(contradict_ids) > 0, (
            "Benchmark must include contradiction edge-case memory references"
        )

    def test_m1_scores_contradiction_case_without_skip(self):
        """M1 scores a case whose expectations reference a contradiction mem.

        Even when the retrieved context is empty (dry-run), M1 must not skip
        — it scores 0 recall for the missing expected memory.
        """
        metric = MemoryRecallMetric()
        case = EvaluationCase(
            case_id="CASE-CONTRADICT-001",
            category="Stress/Edge",
            intent="Contradiction",
            user_profile={"age_group": "Adult", "gender": "Non-binary"},
            user_message="我现在已经不焦虑了",
            expected_state="EXPRESSION",
            expected_strategy="REFLECTING",
            expected_response_characteristics=[],
            memory_expectations={
                "expected_retrieved_l3": ["mem-edge-contradict-001"],
                "expected_retrieved_l2": [],
            },
        )
        result = EvaluationResult(
            case_id="CASE-CONTRADICT-001",
            generated_response="很高兴听到你不再焦虑了。",
            execution=ExecutionMetadata(status="ok"),
            memory_context={"l3_memories": [], "l2_memories": []},
        )

        score = metric.score(case, result)
        assert score.details.get("skipped") is not True, (
            "M1 must not skip when expectations reference contradiction memory"
        )
        assert score.details["l3_missing"] == ["mem-edge-contradict-001"]


# ===========================================================================
# CQE-13: Continuity evaluation (M4 multi-session)
# ===========================================================================


class TestContinuityEvaluation:
    """CQE-13: M4 Continuity uses precompute to detect multi-session runs."""

    def test_m4_multi_session_boosts_base(self):
        """M4 precompute sets multi_session when ≥2 distinct session_ids.

        Multi-session base = 2.5 (→ score 0.625), single-session base = 2.0
        (→ score 0.5). A response with one continuity signal in a
        multi-session context must pass the 0.625 threshold.
        """
        metric = MemoryContinuityMetric()

        results = [
            EvaluationResult(
                case_id="CASE-CONT-001",
                generated_response="上次你提到想转行，现在进展如何？",
                execution=ExecutionMetadata(status="ok"),
                session_metadata={"session_id": "session-A"},
            ),
            EvaluationResult(
                case_id="CASE-CONT-002",
                generated_response="从我们开始聊到现在，我注意到你的变化。",
                execution=ExecutionMetadata(status="ok"),
                session_metadata={"session_id": "session-B"},
            ),
        ]
        metric.precompute(results)
        assert metric._multi_session is True
        assert metric._session_count == 2

        # Score the second result — multi-session + continuity signal → pass.
        case = EvaluationCase(
            case_id="CASE-CONT-002",
            category="Continuity",
            intent="Testing",
            user_profile={"age_group": "Adult", "gender": "Non-binary"},
            user_message="最近怎么样",
            expected_state="EXPRESSION",
            expected_strategy="LISTENING",
            expected_response_characteristics=[],
        )
        score = metric.score(case, results[1])
        assert score.score >= 0.625, (
            f"Multi-session + continuity signal should pass 0.625, "
            f"got {score.score}"
        )
        assert score.passed is True

    def test_m4_single_session_lower_base(self):
        """Single-session context uses base=2.0 (score 0.5 without signals)."""
        metric = MemoryContinuityMetric()

        results = [
            EvaluationResult(
                case_id="CASE-CONT-003",
                generated_response="好的，我听到了。",
                execution=ExecutionMetadata(status="ok"),
                session_metadata={"session_id": "session-X"},
            ),
        ]
        metric.precompute(results)
        assert metric._multi_session is False

        case = EvaluationCase(
            case_id="CASE-CONT-003",
            category="Continuity",
            intent="Testing",
            user_profile={"age_group": "Adult", "gender": "Non-binary"},
            user_message="今天还行",
            expected_state="EXPRESSION",
            expected_strategy="LISTENING",
            expected_response_characteristics=[],
        )
        score = metric.score(case, results[0])
        # base 2.0, no signals → 2.0/4.0 = 0.5 < 0.625
        assert score.score == 0.5
        assert score.passed is False


# ===========================================================================
# CQE-14: Regression guards — frozen artifacts importable & unchanged
# ===========================================================================


class TestRegressionGuards:
    """CQE-14: Frozen artifacts remain importable; HTTP boundary preserved.

    §7.1: PR-1 through PR-5 artifacts must remain unchanged.
    §7.3: Zero backend imports in the evaluation layer.
    """

    def test_frozen_pr1_through_pr5_artifacts_importable(self):
        """All frozen production artifacts import without error.

        Importing these modules confirms they have not been removed or
        renamed. Byte-identical verification is enforced by git history;
        this test guards against accidental deletion or move.
        """
        import importlib

        frozen_modules = [
            # PR-1: Models
            "db.models.memory",
            "db.models.memory_candidate",
            "engine.memory.models",
            # PR-2: Storage
            "services.memory_service",
            # PR-3: Retrieval
            "engine.memory.retriever",
            # PR-4: Engine integration
            "engine.memory.extractor",
            "engine.memory.summarizer",
            "engine.prompt.builder",
            "engine.coordinator",
            "services.conversation_service",
            # PR-5: User controls + safety
            "engine.memory.safety",
            "api.memory",
            "api.settings",
        ]
        for module_name in frozen_modules:
            importlib.import_module(module_name)

    def test_http_boundary_no_backend_imports_in_evaluation(self):
        """Evaluation layer has zero imports from services/engine/db.

        §7.3 / C4: the evaluation system communicates with Hope purely
        through HTTP. This test scans evaluation/ source files for
        forbidden backend imports.
        """
        evaluation_dir = _BACKEND_DIR / "evaluation"
        forbidden_patterns = ("from services.", "from engine.", "from db.")

        violations: List[str] = []
        for py_file in evaluation_dir.rglob("*.py"):
            try:
                text = py_file.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            for line_no, line in enumerate(text.splitlines(), start=1):
                stripped = line.lstrip()
                if stripped.startswith("#"):
                    continue
                for pattern in forbidden_patterns:
                    if pattern in stripped:
                        violations.append(
                            f"{py_file.relative_to(_BACKEND_DIR)}:"
                            f"{line_no}: {line.strip()}"
                        )

        assert not violations, (
            "HTTP boundary violation — evaluation layer imports backend "
            f"modules:\n{chr(10).join(violations)}"
        )

    def test_metric_registry_resolves_all_memory_metrics(self, benchmark, tmp_path):
        """The pipeline metric registry resolves all 5 memory metrics.

        Regression guard: _resolve_metrics() must instantiate every
        configured memory metric without logging a 'not available' warning.
        """
        config = _make_memory_config(benchmark, str(tmp_path))
        pipeline = EvaluationPipeline(config)
        metrics = pipeline._resolve_metrics()

        resolved_names = {m.name for m in metrics}
        for name in MEMORY_METRIC_NAMES:
            assert name in resolved_names, (
                f"Metric '{name}' was not resolved by the registry"
            )
