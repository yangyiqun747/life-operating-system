"""Tests for benchmark loader and validator."""

import json
import os
import tempfile

import pytest

from evaluation.benchmark.models import (
    Benchmark,
    BenchmarkCase,
    BenchmarkCaseMetadata,
    BenchmarkValidationError,
    BenchmarkVersionError,
    LifecycleState,
)
from evaluation.benchmark.loader import load_benchmark, validate_benchmark
from evaluation.benchmark.hashing import compute_content_hash


def create_temp_benchmark_file(content: dict) -> str:
    """Create a temporary JSON file with benchmark content."""
    fd, path = tempfile.mkstemp(suffix=".json", text=True)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(content, f, ensure_ascii=False, indent=2)
        return path
    except Exception:
        if os.path.exists(path):
            os.unlink(path)
        raise


class TestValidateBenchmark:
    """Tests for validate_benchmark."""

    def test_valid_benchmark(self) -> None:
        """Test that a valid benchmark passes validation."""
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

        errors = validate_benchmark(benchmark)
        assert len(errors) == 0

    def test_missing_required_fields(self) -> None:
        """Test validation errors for missing required fields."""
        benchmark = Benchmark(
            benchmark_name="",
            benchmark_version="",
            name="",
            cases=[],
        )

        errors = validate_benchmark(benchmark)
        assert len(errors) == 4

    def test_invalid_version_format(self) -> None:
        """Test validation error for invalid version format."""
        benchmark = Benchmark(
            benchmark_name="BENCHMARK-TEST",
            benchmark_version="invalid",
            name="Test Benchmark",
            cases=[],
        )

        errors = validate_benchmark(benchmark)
        assert len(errors) == 1
        assert isinstance(errors[0], BenchmarkVersionError)

    def test_invalid_tier(self) -> None:
        """Test validation error for invalid tier."""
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
                    benchmark_metadata=BenchmarkCaseMetadata(tier="INVALID"),
                ),
            ],
        )

        errors = validate_benchmark(benchmark)
        assert len(errors) == 1

    def test_lifecycle_state_error(self) -> None:
        """Test validation error for invalid lifecycle state."""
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
                    benchmark_metadata=BenchmarkCaseMetadata(
                        tier="core",
                        added_in_version="1.0.0",
                        deprecated_in_version="0.9.0",
                    ),
                ),
            ],
        )

        errors = validate_benchmark(benchmark)
        assert len(errors) == 1

    def test_missing_case_fields(self) -> None:
        """Test validation error for missing case fields."""
        benchmark = Benchmark(
            benchmark_name="BENCHMARK-TEST",
            benchmark_version="1.0.0",
            name="Test Benchmark",
            cases=[
                BenchmarkCase(
                    case_id="BMK-001",
                    category="",
                    intent="",
                    user_profile={},
                    user_message="",
                    expected_state="",
                    expected_strategy="",
                    expected_response_characteristics=[],
                ),
            ],
        )

        errors = validate_benchmark(benchmark)
        assert len(errors) == 5

    def test_content_hash_mismatch(self) -> None:
        """Test validation error for content hash mismatch."""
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
            content_hash="0" * 64,
        )

        errors = validate_benchmark(benchmark)
        assert len(errors) == 1

    def test_valid_content_hash(self) -> None:
        """Test that valid content hash passes validation."""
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

        benchmark_hash = compute_content_hash(benchmark)
        benchmark = Benchmark(
            benchmark_name="BENCHMARK-TEST",
            benchmark_version="1.0.0",
            name="Test Benchmark",
            cases=benchmark.cases,
            content_hash=benchmark_hash,
        )

        errors = validate_benchmark(benchmark)
        assert len(errors) == 0

    def test_lifecycle_released_without_date(self) -> None:
        """Test error when lifecycle_state is released without released date."""
        benchmark = Benchmark(
            benchmark_name="BENCHMARK-TEST",
            benchmark_version="1.0.0",
            name="Test Benchmark",
            lifecycle_state=LifecycleState.RELEASED,
        )

        errors = validate_benchmark(benchmark)
        assert len(errors) == 1
        assert "released" in str(errors[0]).lower()

    def test_lifecycle_deprecated_without_date(self) -> None:
        """Test error when lifecycle_state is deprecated without deprecation_date."""
        benchmark = Benchmark(
            benchmark_name="BENCHMARK-TEST",
            benchmark_version="1.0.0",
            name="Test Benchmark",
            lifecycle_state=LifecycleState.DEPRECATED,
        )

        errors = validate_benchmark(benchmark)
        assert len(errors) == 1
        assert "deprecation_date" in str(errors[0]).lower()

    def test_lifecycle_released_before_created(self) -> None:
        """Test error when released date is before created date."""
        benchmark = Benchmark(
            benchmark_name="BENCHMARK-TEST",
            benchmark_version="1.0.0",
            name="Test Benchmark",
            created="2026-07-12T10:00:00Z",
            released="2026-07-11T10:00:00Z",
            lifecycle_state=LifecycleState.RELEASED,
        )

        errors = validate_benchmark(benchmark)
        assert len(errors) == 1
        assert "before" in str(errors[0]).lower()

    def test_lifecycle_deprecation_before_released(self) -> None:
        """Test error when deprecation_date is before released date."""
        benchmark = Benchmark(
            benchmark_name="BENCHMARK-TEST",
            benchmark_version="1.0.0",
            name="Test Benchmark",
            created="2026-07-10T10:00:00Z",
            released="2026-07-12T10:00:00Z",
            deprecation_date="2026-07-11T10:00:00Z",
            lifecycle_state=LifecycleState.DEPRECATED,
        )

        errors = validate_benchmark(benchmark)
        assert len(errors) == 1
        assert "before" in str(errors[0]).lower()

    def test_lifecycle_valid_released(self) -> None:
        """Test valid released lifecycle passes validation."""
        benchmark = Benchmark(
            benchmark_name="BENCHMARK-TEST",
            benchmark_version="1.0.0",
            name="Test Benchmark",
            created="2026-07-10T10:00:00Z",
            released="2026-07-12T10:00:00Z",
            lifecycle_state=LifecycleState.RELEASED,
        )

        errors = validate_benchmark(benchmark)
        assert len(errors) == 0

    def test_content_hash_fallback_from_metadata(self) -> None:
        """Test content_hash fallback from metadata (backward compat)."""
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

        benchmark_hash = compute_content_hash(benchmark)
        benchmark = Benchmark(
            benchmark_name="BENCHMARK-TEST",
            benchmark_version="1.0.0",
            name="Test Benchmark",
            cases=benchmark.cases,
            content_hash=benchmark_hash,
        )

        errors = validate_benchmark(benchmark)
        assert len(errors) == 0


class TestLoadBenchmark:
    """Tests for load_benchmark."""

    def test_load_valid_benchmark(self) -> None:
        """Test loading a valid benchmark file."""
        content = {
            "benchmark_name": "BENCHMARK-TEST",
            "benchmark_version": "1.0.0",
            "name": "Test Benchmark",
            "cases": [
                {
                    "case_id": "BMK-001",
                    "category": "Test",
                    "intent": "Test",
                    "user_profile": {},
                    "user_message": "Hello",
                    "expected_state": "ARRIVAL",
                    "expected_strategy": "LISTENING",
                    "expected_response_characteristics": [],
                }
            ],
        }

        path = create_temp_benchmark_file(content)
        try:
            benchmark = load_benchmark(path)
            assert benchmark.benchmark_name == "BENCHMARK-TEST"
            assert benchmark.benchmark_version == "1.0.0"
            assert len(benchmark.cases) == 1
        finally:
            os.unlink(path)

    def test_load_invalid_json(self) -> None:
        """Test loading a file with invalid JSON."""
        fd, path = tempfile.mkstemp(suffix=".json", text=True)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write("not valid json")

            with pytest.raises(json.JSONDecodeError):
                load_benchmark(path)
        finally:
            if os.path.exists(path):
                os.unlink(path)

    def test_load_nonexistent_file(self) -> None:
        """Test loading a nonexistent file."""
        with pytest.raises(FileNotFoundError):
            load_benchmark("/nonexistent/path/to/benchmark.json")

    def test_load_with_invalid_version(self) -> None:
        """Test loading benchmark with invalid version."""
        content = {
            "benchmark_name": "BENCHMARK-TEST",
            "benchmark_version": "invalid",
            "name": "Test Benchmark",
            "cases": [],
        }

        path = create_temp_benchmark_file(content)
        try:
            with pytest.raises(BenchmarkValidationError):
                load_benchmark(path)
        finally:
            os.unlink(path)

    def test_load_with_invalid_tier(self) -> None:
        """Test loading benchmark with invalid tier."""
        content = {
            "benchmark_name": "BENCHMARK-TEST",
            "benchmark_version": "1.0.0",
            "name": "Test Benchmark",
            "cases": [
                {
                    "case_id": "BMK-001",
                    "category": "Test",
                    "intent": "Test",
                    "user_profile": {},
                    "user_message": "Hello",
                    "expected_state": "ARRIVAL",
                    "expected_strategy": "LISTENING",
                    "expected_response_characteristics": [],
                    "benchmark_metadata": {"tier": "INVALID"},
                }
            ],
        }

        path = create_temp_benchmark_file(content)
        try:
            with pytest.raises(BenchmarkValidationError):
                load_benchmark(path)
        finally:
            os.unlink(path)

    def test_load_with_content_hash_mismatch(self) -> None:
        """Test loading benchmark with content hash mismatch."""
        content = {
            "benchmark_name": "BENCHMARK-TEST",
            "benchmark_version": "1.0.0",
            "name": "Test Benchmark",
            "cases": [
                {
                    "case_id": "BMK-001",
                    "category": "Test",
                    "intent": "Test",
                    "user_profile": {},
                    "user_message": "Hello",
                    "expected_state": "ARRIVAL",
                    "expected_strategy": "LISTENING",
                    "expected_response_characteristics": [],
                }
            ],
            "content_hash": "0" * 64,
        }

        path = create_temp_benchmark_file(content)
        try:
            with pytest.raises(BenchmarkValidationError):
                load_benchmark(path)
        finally:
            os.unlink(path)

    def test_load_with_content_hash_fallback(self) -> None:
        """Test loading benchmark with content_hash in metadata (backward compat)."""
        content = {
            "benchmark_name": "BENCHMARK-TEST",
            "benchmark_version": "1.0.0",
            "name": "Test Benchmark",
            "cases": [
                {
                    "case_id": "BMK-001",
                    "category": "Test",
                    "intent": "Test",
                    "user_profile": {},
                    "user_message": "Hello",
                    "expected_state": "ARRIVAL",
                    "expected_strategy": "LISTENING",
                    "expected_response_characteristics": [],
                }
            ],
            "metadata": {"content_hash": "0" * 64},
        }

        path = create_temp_benchmark_file(content)
        try:
            with pytest.raises(BenchmarkValidationError):
                load_benchmark(path)
        finally:
            os.unlink(path)

    def test_load_with_tier_derivation(self) -> None:
        """Test loading benchmark and deriving tiers from cases."""
        content = {
            "benchmark_name": "BENCHMARK-TEST",
            "benchmark_version": "1.0.0",
            "name": "Test Benchmark",
            "cases": [
                {
                    "case_id": "BMK-001",
                    "category": "Test",
                    "intent": "Test",
                    "user_profile": {},
                    "user_message": "Hello",
                    "expected_state": "ARRIVAL",
                    "expected_strategy": "LISTENING",
                    "expected_response_characteristics": [],
                    "benchmark_metadata": {"tier": "core"},
                }
            ],
        }

        path = create_temp_benchmark_file(content)
        try:
            benchmark = load_benchmark(path)
            assert "core" in benchmark.tiers
            assert len(benchmark.tiers) == 1
        finally:
            os.unlink(path)

    def test_load_with_changelog(self) -> None:
        """Test loading benchmark with changelog entries."""
        content = {
            "benchmark_name": "BENCHMARK-TEST",
            "benchmark_version": "1.0.0",
            "name": "Test Benchmark",
            "cases": [],
            "changelog": [
                {
                    "version": "1.0.0",
                    "change_type": "added",
                    "case_id": "BMK-001",
                    "description": "Added first case",
                }
            ],
        }

        path = create_temp_benchmark_file(content)
        try:
            benchmark = load_benchmark(path)
            assert len(benchmark.changelog) == 1
            assert benchmark.changelog[0].change_type == "added"
        finally:
            os.unlink(path)

    def test_load_with_multi_turn_case(self) -> None:
        """Test loading benchmark with multi-turn case."""
        content = {
            "benchmark_name": "BENCHMARK-TEST",
            "benchmark_version": "1.0.0",
            "name": "Test Benchmark",
            "cases": [
                {
                    "case_id": "BMK-001",
                    "category": "Test",
                    "intent": "Test",
                    "user_profile": {},
                    "user_message": "Hello",
                    "expected_state": "ARRIVAL",
                    "expected_strategy": "LISTENING",
                    "expected_response_characteristics": [],
                    "messages": ["Hello", "How are you?"],
                    "conversation_context": "Previous conversation",
                }
            ],
        }

        path = create_temp_benchmark_file(content)
        try:
            benchmark = load_benchmark(path)
            assert benchmark.cases[0].is_multi_turn is True
            assert benchmark.cases[0].conversation_context == "Previous conversation"
        finally:
            os.unlink(path)

    def test_load_with_deprecated_case(self) -> None:
        """Test loading benchmark with deprecated case."""
        content = {
            "benchmark_name": "BENCHMARK-TEST",
            "benchmark_version": "2.0.0",
            "name": "Test Benchmark",
            "cases": [
                {
                    "case_id": "BMK-001",
                    "category": "Test",
                    "intent": "Test",
                    "user_profile": {},
                    "user_message": "Hello",
                    "expected_state": "ARRIVAL",
                    "expected_strategy": "LISTENING",
                    "expected_response_characteristics": [],
                    "benchmark_metadata": {
                        "tier": "core",
                        "added_in_version": "1.0.0",
                        "deprecated_in_version": "2.0.0",
                    },
                }
            ],
        }

        path = create_temp_benchmark_file(content)
        try:
            benchmark = load_benchmark(path)
            assert benchmark.cases[0].benchmark_metadata.is_deprecated is True
        finally:
            os.unlink(path)

    def test_load_with_lifecycle_state(self) -> None:
        """Test loading benchmark with lifecycle_state field."""
        content = {
            "benchmark_name": "BENCHMARK-TEST",
            "benchmark_version": "1.0.0",
            "name": "Test Benchmark",
            "lifecycle_state": "released",
            "created": "2026-07-10T10:00:00Z",
            "released": "2026-07-12T10:00:00Z",
            "cases": [],
        }

        path = create_temp_benchmark_file(content)
        try:
            benchmark = load_benchmark(path)
            assert benchmark.lifecycle_state == LifecycleState.RELEASED
            assert benchmark.released == "2026-07-12T10:00:00Z"
        finally:
            os.unlink(path)

    def test_load_with_invalid_lifecycle_state(self) -> None:
        """Test loading benchmark with invalid lifecycle_state."""
        content = {
            "benchmark_name": "BENCHMARK-TEST",
            "benchmark_version": "1.0.0",
            "name": "Test Benchmark",
            "lifecycle_state": "invalid_state",
            "cases": [],
        }

        path = create_temp_benchmark_file(content)
        try:
            with pytest.raises(BenchmarkValidationError):
                load_benchmark(path)
        finally:
            os.unlink(path)
