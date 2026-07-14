"""Tests for benchmark data models."""

import pytest
from dataclasses import FrozenInstanceError

from evaluation.benchmark.models import (
    BenchmarkCase,
    BenchmarkCaseMetadata,
    Benchmark,
    ChangelogEntry,
    BenchmarkValidationError,
    VALID_TIERS,
    VALID_CHANGE_TYPES,
)


class TestBenchmarkCaseMetadata:
    """Tests for BenchmarkCaseMetadata."""

    def test_construction(self) -> None:
        """Test successful metadata construction."""
        metadata = BenchmarkCaseMetadata(
            tier="core",
            added_in_version="1.0.0",
            last_modified_in_version="1.0.0",
            tags=["tag1", "tag2"],
        )
        assert metadata.tier == "core"
        assert metadata.added_in_version == "1.0.0"
        assert metadata.last_modified_in_version == "1.0.0"
        assert metadata.deprecated_in_version is None
        assert metadata.tags == ["tag1", "tag2"]

    def test_tier_weight(self) -> None:
        """Test tier weight property."""
        assert BenchmarkCaseMetadata(tier="core").tier_weight == 1.0
        assert BenchmarkCaseMetadata(tier="coverage").tier_weight == 0.5
        assert BenchmarkCaseMetadata(tier="edge").tier_weight == 0.25

    def test_is_deprecated(self) -> None:
        """Test deprecated flag."""
        active = BenchmarkCaseMetadata(deprecated_in_version=None)
        deprecated = BenchmarkCaseMetadata(deprecated_in_version="2.0.0")
        assert active.is_deprecated is False
        assert deprecated.is_deprecated is True

    def test_invalid_tier(self) -> None:
        """Test invalid tier is detected by validator."""
        from evaluation.benchmark.loader import validate_benchmark

        metadata = BenchmarkCaseMetadata(tier="INVALID")
        case = BenchmarkCase(
            case_id="BMK-TEST",
            category="Test",
            intent="Test",
            user_profile={},
            user_message="Hello",
            expected_state="ARRIVAL",
            expected_strategy="LISTENING",
            expected_response_characteristics=[],
            benchmark_metadata=metadata,
        )
        benchmark = Benchmark(
            benchmark_name="BENCHMARK-TEST",
            benchmark_version="1.0.0",
            name="Test",
            cases=[case],
        )
        errors = validate_benchmark(benchmark)
        assert len(errors) == 1
        assert "INVALID" in str(errors[0])

    def test_frozen(self) -> None:
        """Test metadata is frozen."""
        metadata = BenchmarkCaseMetadata(tier="core")
        with pytest.raises(FrozenInstanceError):
            metadata.tier = "coverage"


class TestBenchmarkCase:
    """Tests for BenchmarkCase."""

    def test_construction(self) -> None:
        """Test successful case construction."""
        case = BenchmarkCase(
            case_id="BMK-001-TEST",
            category="Everyday Venting",
            intent="Emotional Expression",
            user_profile={"age_group": "Young Professional"},
            user_message="I'm feeling really overwhelmed today.",
            expected_state="EXPRESSION",
            expected_strategy="LISTENING",
            expected_response_characteristics=["acknowledge emotion"],
            difficulty="Easy",
            benchmark_metadata=BenchmarkCaseMetadata(tier="core"),
        )
        assert case.case_id == "BMK-001-TEST"
        assert case.category == "Everyday Venting"
        assert case.tier == "core"
        assert case.tier_weight == 1.0

    def test_to_evaluation_case(self) -> None:
        """Test conversion to EvaluationCase."""
        case = BenchmarkCase(
            case_id="BMK-001-TEST",
            category="Everyday Venting",
            intent="Emotional Expression",
            user_profile={"age_group": "Young Professional"},
            user_message="I'm feeling really overwhelmed today.",
            expected_state="EXPRESSION",
            expected_strategy="LISTENING",
            expected_response_characteristics=["acknowledge emotion"],
            benchmark_metadata=BenchmarkCaseMetadata(
                tier="core",
                added_in_version="1.0.0",
            ),
        )
        eval_case = case.to_evaluation_case()
        assert eval_case.case_id == "BMK-001-TEST"
        assert eval_case.category == "Everyday Venting"
        assert "_benchmark" in eval_case.metadata
        assert eval_case.metadata["_benchmark"]["tier"] == "core"

    def test_is_multi_turn(self) -> None:
        """Test multi-turn detection."""
        single = BenchmarkCase(
            case_id="BMK-001",
            category="Test",
            intent="Test",
            user_profile={},
            user_message="Hello",
            expected_state="ARRIVAL",
            expected_strategy="LISTENING",
            expected_response_characteristics=[],
        )
        multi = BenchmarkCase(
            case_id="BMK-002",
            category="Test",
            intent="Test",
            user_profile={},
            user_message="Hello",
            expected_state="ARRIVAL",
            expected_strategy="LISTENING",
            expected_response_characteristics=[],
            messages=["Hello", "How are you?"],
        )
        assert single.is_multi_turn is False
        assert multi.is_multi_turn is True

    def test_all_messages(self) -> None:
        """Test all_messages property."""
        single = BenchmarkCase(
            case_id="BMK-001",
            category="Test",
            intent="Test",
            user_profile={},
            user_message="Hello",
            expected_state="ARRIVAL",
            expected_strategy="LISTENING",
            expected_response_characteristics=[],
        )
        multi = BenchmarkCase(
            case_id="BMK-002",
            category="Test",
            intent="Test",
            user_profile={},
            user_message="Hello",
            expected_state="ARRIVAL",
            expected_strategy="LISTENING",
            expected_response_characteristics=[],
            messages=["Hello", "How are you?"],
        )
        assert single.all_messages == ["Hello"]
        assert multi.all_messages == ["Hello", "How are you?"]

    def test_missing_required_fields(self) -> None:
        """Test missing required fields is detected by validator."""
        from evaluation.benchmark.loader import validate_benchmark

        case = BenchmarkCase(
            case_id="",
            category="",
            intent="",
            user_profile={},
            user_message="",
            expected_state="",
            expected_strategy="",
            expected_response_characteristics=[],
        )
        benchmark = Benchmark(
            benchmark_name="BENCHMARK-TEST",
            benchmark_version="1.0.0",
            name="Test",
            cases=[case],
        )
        errors = validate_benchmark(benchmark)
        assert len(errors) >= 5

    def test_frozen(self) -> None:
        """Test case is frozen."""
        case = BenchmarkCase(
            case_id="BMK-001",
            category="Test",
            intent="Test",
            user_profile={},
            user_message="Hello",
            expected_state="ARRIVAL",
            expected_strategy="LISTENING",
            expected_response_characteristics=[],
        )
        with pytest.raises(FrozenInstanceError):
            case.case_id = "BMK-002"


class TestChangelogEntry:
    """Tests for ChangelogEntry."""

    def test_construction(self) -> None:
        """Test successful entry construction."""
        entry = ChangelogEntry(
            version="1.0.0",
            change_type="added",
            case_id="BMK-001",
            description="Added initial benchmark case",
            rationale="First case for core tier",
            author="dev",
            timestamp="2026-07-12T10:00:00Z",
        )
        assert entry.version == "1.0.0"
        assert entry.change_type == "added"
        assert entry.case_id == "BMK-001"
        assert entry.description == "Added initial benchmark case"

    def test_valid_change_types(self) -> None:
        """Test all valid change types."""
        for change_type in VALID_CHANGE_TYPES:
            entry = ChangelogEntry(
                version="1.0.0",
                change_type=change_type,
                case_id="BMK-001",
                description=f"Test {change_type}",
            )
            assert entry.change_type == change_type

    def test_invalid_change_type(self) -> None:
        """Test invalid change type is detected by validator."""
        from evaluation.benchmark.loader import validate_benchmark
        from evaluation.benchmark.models import VALID_CHANGE_TYPES

        entry = ChangelogEntry(
            version="1.0.0",
            change_type="invalid",
            case_id="BMK-001",
            description="Test",
        )
        benchmark = Benchmark(
            benchmark_name="BENCHMARK-TEST",
            benchmark_version="1.0.0",
            name="Test",
            changelog=[entry],
        )
        errors = validate_benchmark(benchmark)
        assert len(errors) >= 1

    def test_frozen(self) -> None:
        """Test entry is frozen."""
        entry = ChangelogEntry(
            version="1.0.0",
            change_type="added",
            case_id="BMK-001",
            description="Test",
        )
        with pytest.raises(FrozenInstanceError):
            entry.version = "1.1.0"


class TestBenchmark:
    """Tests for Benchmark."""

    def test_construction(self) -> None:
        """Test successful benchmark construction."""
        benchmark = Benchmark(
            benchmark_name="BENCHMARK-HOPE-001",
            benchmark_version="1.0.0",
            name="Hope Core Benchmark",
            description="Core benchmark for Hope Engine",
        )
        assert benchmark.benchmark_name == "BENCHMARK-HOPE-001"
        assert benchmark.benchmark_version == "1.0.0"
        assert benchmark.name == "Hope Core Benchmark"

    def test_case_properties(self) -> None:
        """Test case filtering properties."""
        core_case = BenchmarkCase(
            case_id="BMK-001",
            category="Test",
            intent="Test",
            user_profile={},
            user_message="Hello",
            expected_state="ARRIVAL",
            expected_strategy="LISTENING",
            expected_response_characteristics=[],
            benchmark_metadata=BenchmarkCaseMetadata(tier="core"),
        )
        extended_case = BenchmarkCase(
            case_id="BMK-002",
            category="Test",
            intent="Test",
            user_profile={},
            user_message="Hello",
            expected_state="ARRIVAL",
            expected_strategy="LISTENING",
            expected_response_characteristics=[],
            benchmark_metadata=BenchmarkCaseMetadata(tier="coverage"),
        )
        deprecated_case = BenchmarkCase(
            case_id="BMK-003",
            category="Test",
            intent="Test",
            user_profile={},
            user_message="Hello",
            expected_state="ARRIVAL",
            expected_strategy="LISTENING",
            expected_response_characteristics=[],
            benchmark_metadata=BenchmarkCaseMetadata(
                tier="core",
                deprecated_in_version="1.1.0",
            ),
        )

        benchmark = Benchmark(
            benchmark_name="BENCHMARK-TEST",
            benchmark_version="1.0.0",
            name="Test",
            cases=[core_case, extended_case, deprecated_case],
        )

        assert len(benchmark.core_cases) == 2
        assert len(benchmark.coverage_cases) == 1
        assert len(benchmark.edge_cases) == 0
        assert len(benchmark.active_cases) == 2
        assert len(benchmark.deprecated_cases) == 1

    def test_case_count_by_tier(self) -> None:
        """Test case count by tier."""
        benchmark = Benchmark(
            benchmark_name="BENCHMARK-TEST",
            benchmark_version="1.0.0",
            name="Test",
            cases=[
                BenchmarkCase(
                    case_id="BMK-001",
                    category="Test",
                    intent="Test",
                    user_profile={},
                    user_message="Hello",
                    expected_state="ARRIVAL",
                    expected_strategy="LISTENING",
                    expected_response_characteristics=[],
                    benchmark_metadata=BenchmarkCaseMetadata(tier="core"),
                ),
                BenchmarkCase(
                    case_id="BMK-002",
                    category="Test",
                    intent="Test",
                    user_profile={},
                    user_message="Hello",
                    expected_state="ARRIVAL",
                    expected_strategy="LISTENING",
                    expected_response_characteristics=[],
                    benchmark_metadata=BenchmarkCaseMetadata(tier="core"),
                ),
                BenchmarkCase(
                    case_id="BMK-003",
                    category="Test",
                    intent="Test",
                    user_profile={},
                    user_message="Hello",
                    expected_state="ARRIVAL",
                    expected_strategy="LISTENING",
                    expected_response_characteristics=[],
                    benchmark_metadata=BenchmarkCaseMetadata(tier="coverage"),
                ),
            ],
        )
        counts = benchmark.case_count_by_tier
        assert counts["core"] == 2
        assert counts["coverage"] == 1
        assert counts["edge"] == 0

    def test_get_case_by_id(self) -> None:
        """Test case lookup by ID."""
        case = BenchmarkCase(
            case_id="BMK-001",
            category="Test",
            intent="Test",
            user_profile={},
            user_message="Hello",
            expected_state="ARRIVAL",
            expected_strategy="LISTENING",
            expected_response_characteristics=[],
        )
        benchmark = Benchmark(
            benchmark_name="BENCHMARK-TEST",
            benchmark_version="1.0.0",
            name="Test",
            cases=[case],
        )
        assert benchmark.get_case_by_id("BMK-001") == case
        assert benchmark.get_case_by_id("BMK-999") is None

    def test_duplicate_case_ids(self) -> None:
        """Test duplicate case IDs is detected by validator."""
        from evaluation.benchmark.loader import validate_benchmark

        case1 = BenchmarkCase(
            case_id="BMK-001",
            category="Test",
            intent="Test",
            user_profile={},
            user_message="Hello",
            expected_state="ARRIVAL",
            expected_strategy="LISTENING",
            expected_response_characteristics=[],
        )
        case2 = BenchmarkCase(
            case_id="BMK-001",
            category="Test",
            intent="Test",
            user_profile={},
            user_message="Hello",
            expected_state="ARRIVAL",
            expected_strategy="LISTENING",
            expected_response_characteristics=[],
        )
        benchmark = Benchmark(
            benchmark_name="BENCHMARK-TEST",
            benchmark_version="1.0.0",
            name="Test",
            cases=[case1, case2],
        )
        errors = validate_benchmark(benchmark)
        assert len(errors) >= 1
        assert "Duplicate" in str(errors[0])

    def test_tier_derivation(self) -> None:
        """Test that tiers property is derived from cases."""
        case = BenchmarkCase(
            case_id="BMK-001",
            category="Test",
            intent="Test",
            user_profile={},
            user_message="Hello",
            expected_state="ARRIVAL",
            expected_strategy="LISTENING",
            expected_response_characteristics=[],
            benchmark_metadata=BenchmarkCaseMetadata(tier="core"),
        )
        benchmark = Benchmark(
            benchmark_name="BENCHMARK-TEST",
            benchmark_version="1.0.0",
            name="Test",
            cases=[case],
        )
        assert "core" in benchmark.tiers
        assert len(benchmark.tiers) == 1

    def test_frozen(self) -> None:
        """Test benchmark is frozen."""
        benchmark = Benchmark(
            benchmark_name="BENCHMARK-TEST",
            benchmark_version="1.0.0",
            name="Test",
        )
        with pytest.raises(FrozenInstanceError):
            benchmark.name = "New Name"