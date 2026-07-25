"""Tests for memory_benchmark_v1.json dataset."""

import json
import pytest
from pathlib import Path

from evaluation.benchmark.loader import load_benchmark, validate_benchmark
from evaluation.benchmark.hashing import compute_content_hash, verify_content_hash


_BENCHMARK_DIR = Path(__file__).resolve().parent.parent.parent / "evaluation" / "benchmark" / "data"
_SEED_DIR = Path(__file__).resolve().parent.parent.parent / "evaluation" / "datasets" / "memory"


class TestMemoryBenchmarkV1:
    """Tests for the memory benchmark v1 dataset."""

    @pytest.fixture(scope="class")
    def benchmark(self):
        """Load the memory benchmark v1 dataset."""
        benchmark_path = _BENCHMARK_DIR / "memory_benchmark_v1.json"
        return load_benchmark(str(benchmark_path))

    def test_dataset_loads(self, benchmark):
        """Test that the dataset loads correctly."""
        assert benchmark is not None
        assert benchmark.benchmark_name == "hope-memory-cqe-v1"
        assert benchmark.benchmark_version == "1.0.0"
        assert benchmark.name == "Hope Memory CQE Benchmark v1"

    def test_schema_validates(self, benchmark):
        """Test that schema validation passes without errors."""
        errors = validate_benchmark(benchmark)
        assert len(errors) == 0, f"Validation errors: {errors}"

    def test_hash_remains_stable(self, benchmark):
        """Test that content hash remains stable."""
        expected_hash = "59601a8510a625d086e69a710fd4ccc6a608b27b22dea5358d577bf42bdab590"
        computed_hash = compute_content_hash(benchmark)
        assert computed_hash == expected_hash
        assert verify_content_hash(benchmark, expected_hash) is True

    def test_benchmark_count(self, benchmark):
        """Test total benchmark count."""
        assert len(benchmark.cases) == 50

    def test_tier_distribution(self, benchmark):
        """Test tier distribution meets requirements."""
        tiers = {case.benchmark_metadata.tier for case in benchmark.cases}
        assert tiers == {"core", "coverage", "edge"}

        core_count = sum(1 for case in benchmark.cases if case.benchmark_metadata.tier == "core")
        coverage_count = sum(1 for case in benchmark.cases if case.benchmark_metadata.tier == "coverage")
        edge_count = sum(1 for case in benchmark.cases if case.benchmark_metadata.tier == "edge")

        assert core_count >= 15, f"CORE cases: {core_count} < 15"
        assert coverage_count >= 15, f"COVERAGE cases: {coverage_count} < 15"
        assert edge_count >= 10, f"EDGE cases: {edge_count} < 10"

        assert core_count == 16
        assert coverage_count == 24
        assert edge_count == 10

    def test_memory_expectations_parse_correctly(self, benchmark):
        """Test that memory_expectations fields parse correctly."""
        for case in benchmark.cases:
            if case.memory_expectations is not None:
                assert isinstance(case.memory_expectations, dict)
                assert case.memory_expectations.get("schema_version") == "1.0"
                assert isinstance(case.memory_expectations.get("expected_retrieved_l3"), list)
                assert isinstance(case.memory_expectations.get("expected_retrieved_l2"), list)
                assert isinstance(case.memory_expectations.get("should_not_retrieve"), list)
                assert isinstance(case.memory_expectations.get("expected_memory_types"), list)

    def test_session_scenario_parse_correctly(self, benchmark):
        """Test that session_scenario fields parse correctly."""
        cases_with_session = [case for case in benchmark.cases if case.session_scenario is not None]
        assert len(cases_with_session) > 0

        for case in cases_with_session:
            assert isinstance(case.session_scenario, dict)
            assert case.session_scenario.get("scenario_id") is not None
            assert case.session_scenario.get("session_index") >= 1
            assert case.session_scenario.get("total_sessions") >= case.session_scenario.get("session_index")

    def test_unique_case_ids(self, benchmark):
        """Test that all case IDs are unique."""
        case_ids = [case.case_id for case in benchmark.cases]
        assert len(case_ids) == len(set(case_ids)), "Duplicate case IDs found"

    def test_unique_case_names(self, benchmark):
        """Test that all case names are unique."""
        case_names = [f"{case.category}-{case.intent}" for case in benchmark.cases]
        assert len(case_names) == len(set(case_names)), "Duplicate case names found"

    def test_no_placeholder_text(self, benchmark):
        """Test that no case contains placeholder text or TODO."""
        for case in benchmark.cases:
            for field in ["case_id", "category", "intent", "user_message"]:
                value = getattr(case, field)
                if isinstance(value, str):
                    assert "TODO" not in value, f"TODO found in {field} of {case.case_id}"
                    assert "placeholder" not in value.lower(), f"Placeholder text found in {field} of {case.case_id}"

    def test_memory_expectations_for_all_cases(self, benchmark):
        """Test that all applicable cases have memory_expectations."""
        for case in benchmark.cases:
            assert case.memory_expectations is not None, f"Missing memory_expectations for {case.case_id}"

    def test_metrics_coverage(self, benchmark):
        """Test that all five metrics are covered."""
        covered_metrics = set()
        for case in benchmark.cases:
            tags = case.benchmark_metadata.tags or []
            for tag in tags:
                if tag.startswith("m") and tag[1:].isdigit():
                    covered_metrics.add(tag)

        assert covered_metrics == {"m1", "m2", "m3", "m4", "m5"}

    def test_changelog_entries(self, benchmark):
        """Test that changelog entries exist for all cases."""
        changelog_case_ids = {entry.case_id for entry in benchmark.changelog if entry.change_type == "added"}
        case_ids = {case.case_id for case in benchmark.cases}
        assert changelog_case_ids == case_ids


class TestMemorySeedReferences:
    """Tests for memory reference validation between benchmark and seed."""

    @pytest.fixture(scope="class")
    def benchmark_memory_ids(self):
        """Extract all memory_ids referenced in the benchmark."""
        benchmark_path = _BENCHMARK_DIR / "memory_benchmark_v1.json"
        with open(benchmark_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        mem_ids = set()
        for case in data["cases"]:
            expectations = case.get("memory_expectations")
            if expectations:
                mem_ids.update(expectations.get("expected_retrieved_l3", []))
                mem_ids.update(expectations.get("expected_retrieved_l2", []))
                mem_ids.update(expectations.get("should_not_retrieve", []))
        return mem_ids

    @pytest.fixture(scope="class")
    def seed_profile(self):
        """Load the seed profile data."""
        seed_path = _SEED_DIR / "memory_seed_v1_balanced.json"
        with open(seed_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data.get("profiles", {}).get("balanced", {})

    def test_seed_profile_has_sufficient_memories(self, benchmark_memory_ids, seed_profile):
        """Test that the seed profile has enough memories for all benchmark references."""
        l2_count = len(seed_profile.get("l2_injected", []))
        l3_count = len(seed_profile.get("l3_injected", []))
        total_seed_memories = l2_count + l3_count
        
        l3_references = sum(1 for id in benchmark_memory_ids if id.startswith("mem-core"))
        l2_references = len(benchmark_memory_ids) - l3_references
        
        assert l3_count >= l3_references, f"Not enough L3 memories: {l3_count} < {l3_references}"
        assert l2_count >= l2_references, f"Not enough L2 memories: {l2_count} < {l2_references}"
        assert total_seed_memories >= len(benchmark_memory_ids), f"Not enough total memories: {total_seed_memories} < {len(benchmark_memory_ids)}"

    def test_seed_memories_have_required_fields(self, seed_profile):
        """Test that all seed memories have required fields."""
        required_fields = {"content", "memory_type", "memory_tier", "importance", "confidence"}
        
        for seed in seed_profile.get("l2_injected", []):
            missing = required_fields - set(seed.keys())
            assert len(missing) == 0, f"L2 memory missing fields: {missing}"
        
        for seed in seed_profile.get("l3_injected", []):
            missing = required_fields - set(seed.keys())
            assert len(missing) == 0, f"L3 memory missing fields: {missing}"

    def test_seed_memory_tiers_are_correct(self, seed_profile):
        """Test that L2 memories have temporary tier and L3 have core tier."""
        for seed in seed_profile.get("l2_injected", []):
            assert seed.get("memory_tier") == "temporary", f"L2 memory has wrong tier: {seed.get('memory_tier')}"
        
        for seed in seed_profile.get("l3_injected", []):
            assert seed.get("memory_tier") == "core", f"L3 memory has wrong tier: {seed.get('memory_tier')}"

    def test_referenced_memory_count(self, benchmark_memory_ids):
        """Test the total count of referenced memory IDs."""
        assert len(benchmark_memory_ids) > 0, "No memory IDs referenced in benchmark"
        print(f"\nTotal referenced memory IDs: {len(benchmark_memory_ids)}")
