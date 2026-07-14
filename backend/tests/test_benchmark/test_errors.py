"""Tests for benchmark error hierarchy."""

import pytest

from evaluation.benchmark.models import (
    BenchmarkError,
    BenchmarkValidationError,
    BenchmarkVersionError,
    BenchmarkConfigError,
)


class TestBenchmarkError:
    """Tests for BenchmarkError base class."""

    def test_construction(self) -> None:
        """Test basic error construction."""
        error = BenchmarkError("test error")
        assert str(error) == "test error"
        assert error.context == {}

    def test_construction_with_context(self) -> None:
        """Test error with context."""
        error = BenchmarkError("test error", {"key": "value"})
        assert "key='value'" in str(error)
        assert error.context == {"key": "value"}

    def test_message_attribute(self) -> None:
        """Test message attribute."""
        error = BenchmarkError("test error")
        assert error.message == "test error"


class TestBenchmarkValidationError:
    """Tests for BenchmarkValidationError."""

    def test_construction(self) -> None:
        """Test validation error construction."""
        error = BenchmarkValidationError("validation failed")
        assert str(error) == "validation failed"

    def test_construction_with_field(self) -> None:
        """Test validation error with field and value."""
        error = BenchmarkValidationError(
            "invalid value", field="tier", value="INVALID"
        )
        assert "field='tier'" in str(error)
        assert "value='INVALID'" in str(error)
        assert error.field == "tier"
        assert error.value == "INVALID"

    def test_construction_with_context(self) -> None:
        """Test validation error with context."""
        error = BenchmarkValidationError(
            "invalid value",
            field="tier",
            value="INVALID",
            context={"case_id": "BMK-001"},
        )
        assert "case_id='BMK-001'" in str(error)


class TestBenchmarkVersionError:
    """Tests for BenchmarkVersionError."""

    def test_construction(self) -> None:
        """Test version error construction."""
        error = BenchmarkVersionError("invalid version")
        assert str(error) == "invalid version"

    def test_construction_with_version(self) -> None:
        """Test version error with version string."""
        error = BenchmarkVersionError("invalid version", version="1.0")
        assert "version='1.0'" in str(error)
        assert error.version == "1.0"

    def test_is_subclass_of_benchmark_error(self) -> None:
        """Test version error is a subclass of BenchmarkError."""
        error = BenchmarkVersionError("test")
        assert isinstance(error, BenchmarkError)


class TestBenchmarkConfigError:
    """Tests for BenchmarkConfigError."""

    def test_construction(self) -> None:
        """Test config error construction."""
        error = BenchmarkConfigError("invalid config")
        assert str(error) == "invalid config"

    def test_construction_with_key_value(self) -> None:
        """Test config error with key and value."""
        error = BenchmarkConfigError(
            "invalid value", config_key="max_cases", config_value=-1
        )
        assert "key='max_cases'" in str(error)
        assert "value=-1" in str(error)
        assert error.config_key == "max_cases"
        assert error.config_value == -1

    def test_is_subclass_of_benchmark_error(self) -> None:
        """Test config error is a subclass of BenchmarkError."""
        error = BenchmarkConfigError("test")
        assert isinstance(error, BenchmarkError)


class TestErrorHierarchy:
    """Tests for error hierarchy relationships."""

    def test_validation_error_is_benchmark_error(self) -> None:
        """Test validation error inheritance."""
        assert issubclass(BenchmarkValidationError, BenchmarkError)

    def test_version_error_is_benchmark_error(self) -> None:
        """Test version error inheritance."""
        assert issubclass(BenchmarkVersionError, BenchmarkError)

    def test_config_error_is_benchmark_error(self) -> None:
        """Test config error inheritance."""
        assert issubclass(BenchmarkConfigError, BenchmarkError)

    def test_catch_all_benchmark_errors(self) -> None:
        """Test all benchmark errors can be caught by BenchmarkError."""
        errors = [
            BenchmarkError("base"),
            BenchmarkValidationError("validation"),
            BenchmarkVersionError("version"),
            BenchmarkConfigError("config"),
        ]
        for error in errors:
            try:
                raise error
            except BenchmarkError:
                pass
            else:
                pytest.fail(f"Expected {type(error).__name__} to be caught by BenchmarkError")