"""Tests for benchmark content hashing."""

import pytest

from evaluation.benchmark.models import Benchmark, BenchmarkCase, BenchmarkCaseMetadata
from evaluation.benchmark.hashing import compute_content_hash, verify_content_hash


class TestComputeContentHash:
    """Tests for compute_content_hash."""

    def test_hash_reproducibility(self) -> None:
        """Test that the same benchmark produces the same hash."""
        benchmark1 = Benchmark(
            benchmark_name="BENCHMARK-TEST",
            benchmark_version="1.0.0",
            name="Test Benchmark",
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
                ),
            ],
        )

        benchmark2 = Benchmark(
            benchmark_name="BENCHMARK-TEST",
            benchmark_version="1.0.0",
            name="Test Benchmark",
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
                ),
            ],
        )

        hash1 = compute_content_hash(benchmark1)
        hash2 = compute_content_hash(benchmark2)

        assert hash1 == hash2
        assert len(hash1) == 64

    def test_hash_changes_with_case_content(self) -> None:
        """Test that hash changes when case content changes."""
        benchmark1 = Benchmark(
            benchmark_name="BENCHMARK-TEST",
            benchmark_version="1.0.0",
            name="Test Benchmark",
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
                ),
            ],
        )

        benchmark2 = Benchmark(
            benchmark_name="BENCHMARK-TEST",
            benchmark_version="1.0.0",
            name="Test Benchmark",
            cases=[
                BenchmarkCase(
                    case_id="BMK-001",
                    category="Test",
                    intent="Test",
                    user_profile={},
                    user_message="Goodbye",
                    expected_state="ARRIVAL",
                    expected_strategy="LISTENING",
                    expected_response_characteristics=[],
                ),
            ],
        )

        hash1 = compute_content_hash(benchmark1)
        hash2 = compute_content_hash(benchmark2)

        assert hash1 != hash2

    def test_hash_not_affected_by_metadata(self) -> None:
        """Test that metadata changes don't affect hash."""
        benchmark1 = Benchmark(
            benchmark_name="BENCHMARK-TEST",
            benchmark_version="1.0.0",
            name="Test Benchmark",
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
                    metadata={"custom_field": "value1"},
                ),
            ],
            metadata={"description": "Original"},
        )

        benchmark2 = Benchmark(
            benchmark_name="BENCHMARK-TEST",
            benchmark_version="1.0.0",
            name="Test Benchmark",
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
                    metadata={"custom_field": "value2"},
                ),
            ],
            metadata={"description": "Modified"},
        )

        hash1 = compute_content_hash(benchmark1)
        hash2 = compute_content_hash(benchmark2)

        assert hash1 == hash2

    def test_hash_not_affected_by_benchmark_metadata_tags(self) -> None:
        """Test that benchmark_metadata.tags changes don't affect hash."""
        benchmark1 = Benchmark(
            benchmark_name="BENCHMARK-TEST",
            benchmark_version="1.0.0",
            name="Test Benchmark",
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
                    benchmark_metadata=BenchmarkCaseMetadata(
                        tier="core",
                        tags=["tag1"],
                    ),
                ),
            ],
        )

        benchmark2 = Benchmark(
            benchmark_name="BENCHMARK-TEST",
            benchmark_version="1.0.0",
            name="Test Benchmark",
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
                    benchmark_metadata=BenchmarkCaseMetadata(
                        tier="core",
                        tags=["tag1", "tag2"],
                    ),
                ),
            ],
        )

        hash1 = compute_content_hash(benchmark1)
        hash2 = compute_content_hash(benchmark2)

        assert hash1 == hash2

    def test_hash_affected_by_tier_change(self) -> None:
        """Test that tier changes affect hash."""
        benchmark1 = Benchmark(
            benchmark_name="BENCHMARK-TEST",
            benchmark_version="1.0.0",
            name="Test Benchmark",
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
            ],
        )

        benchmark2 = Benchmark(
            benchmark_name="BENCHMARK-TEST",
            benchmark_version="1.0.0",
            name="Test Benchmark",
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
                    benchmark_metadata=BenchmarkCaseMetadata(tier="coverage"),
                ),
            ],
        )

        hash1 = compute_content_hash(benchmark1)
        hash2 = compute_content_hash(benchmark2)

        assert hash1 != hash2

    def test_empty_cases_hash(self) -> None:
        """Test hash computation for empty cases list."""
        benchmark = Benchmark(
            benchmark_name="BENCHMARK-TEST",
            benchmark_version="1.0.0",
            name="Test Benchmark",
            cases=[],
        )

        hash_value = compute_content_hash(benchmark)
        assert len(hash_value) == 64

    def test_multiple_cases_hash(self) -> None:
        """Test hash computation for multiple cases."""
        benchmark = Benchmark(
            benchmark_name="BENCHMARK-TEST",
            benchmark_version="1.0.0",
            name="Test Benchmark",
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
                ),
                BenchmarkCase(
                    case_id="BMK-002",
                    category="Test",
                    intent="Test",
                    user_profile={},
                    user_message="World",
                    expected_state="EXPRESSION",
                    expected_strategy="EXPLORING",
                    expected_response_characteristics=["acknowledge emotion"],
                ),
            ],
        )

        hash_value = compute_content_hash(benchmark)
        assert len(hash_value) == 64


class TestVerifyContentHash:
    """Tests for verify_content_hash."""

    def test_hash_matches(self) -> None:
        """Test that hash verification succeeds when hash matches."""
        benchmark = Benchmark(
            benchmark_name="BENCHMARK-TEST",
            benchmark_version="1.0.0",
            name="Test Benchmark",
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
                ),
            ],
        )

        computed_hash = compute_content_hash(benchmark)
        assert verify_content_hash(benchmark, computed_hash) is True

    def test_hash_mismatch(self) -> None:
        """Test that hash verification fails when hash doesn't match."""
        benchmark = Benchmark(
            benchmark_name="BENCHMARK-TEST",
            benchmark_version="1.0.0",
            name="Test Benchmark",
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
                ),
            ],
        )

        wrong_hash = "0" * 64
        assert verify_content_hash(benchmark, wrong_hash) is False