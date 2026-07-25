"""
Tests for RunnerConfig memory fields.

Covers:
  - Memory field defaults (memory_enabled=False for backward compatibility)
  - Validation of memory configuration when memory_enabled=True
  - Invalid memory_mode, memory_profile, memory_session_mode, memory_backend
  - seeded mode requires memory_seed_path
"""

from __future__ import annotations

import pytest

from evaluation.runner.pipeline import RunnerConfig


class TestRunnerConfigMemoryDefaults:
    """Memory field defaults for backward compatibility."""

    def test_memory_disabled_by_default(self) -> None:
        """memory_enabled should default to False."""
        config = RunnerConfig(dataset_path="test.json")
        assert config.memory_enabled is False

    def test_memory_fields_have_defaults(self) -> None:
        """All memory fields should have sensible defaults."""
        config = RunnerConfig(dataset_path="test.json")
        assert config.memory_mode == "seeded"
        assert config.memory_seed_path == ""
        assert config.memory_profile == "balanced"
        assert config.memory_user_id == ""
        assert config.memory_session_mode == "isolated"
        assert config.memory_metrics == [
            "memory_recall",
            "memory_precision",
            "memory_helpfulness",
            "memory_continuity",
            "memory_intrusiveness",
        ]
        assert config.memory_thresholds == {}
        assert config.memory_backend == "api"

    def test_no_validation_when_memory_disabled(self) -> None:
        """Invalid memory config should not raise when memory_enabled=False."""
        config = RunnerConfig(
            dataset_path="test.json",
            memory_enabled=False,
            memory_mode="invalid_mode",
            memory_seed_path="",
        )
        assert config.memory_enabled is False
        assert config.memory_mode == "invalid_mode"

    def test_backward_compatible_without_memory_fields(self) -> None:
        """Config without memory fields should work exactly as before."""
        config = RunnerConfig(
            dataset_path="test.json",
            api_base_url="http://localhost:8000/api",
            diagnostic_metrics=["state_accuracy"],
            quality_metrics=["warmth"],
        )
        assert config.dataset_path == "test.json"
        assert config.api_base_url == "http://localhost:8000/api"
        assert config.diagnostic_metrics == ["state_accuracy"]
        assert config.quality_metrics == ["warmth"]
        assert config.memory_enabled is False


class TestRunnerConfigMemoryValidation:
    """Validation of memory configuration."""

    def test_valid_memory_enabled_config(self) -> None:
        """Valid memory config should pass without error."""
        config = RunnerConfig(
            dataset_path="test.json",
            memory_enabled=True,
            memory_mode="seeded",
            memory_seed_path="memory_seed.json",
            memory_profile="balanced",
            memory_session_mode="isolated",
            memory_backend="api",
        )
        assert config.memory_enabled is True
        assert config.memory_mode == "seeded"
        assert config.memory_seed_path == "memory_seed.json"

    def test_invalid_memory_mode_raises(self) -> None:
        """Invalid memory_mode should raise ValueError."""
        with pytest.raises(ValueError, match="memory_mode"):
            RunnerConfig(
                dataset_path="test.json",
                memory_enabled=True,
                memory_mode="invalid",
                memory_seed_path="memory_seed.json",
            )

    def test_invalid_memory_profile_raises(self) -> None:
        """Invalid memory_profile should raise ValueError."""
        with pytest.raises(ValueError, match="memory_profile"):
            RunnerConfig(
                dataset_path="test.json",
                memory_enabled=True,
                memory_mode="seeded",
                memory_seed_path="memory_seed.json",
                memory_profile="invalid",
            )

    def test_invalid_memory_session_mode_raises(self) -> None:
        """Invalid memory_session_mode should raise ValueError."""
        with pytest.raises(ValueError, match="memory_session_mode"):
            RunnerConfig(
                dataset_path="test.json",
                memory_enabled=True,
                memory_mode="seeded",
                memory_seed_path="memory_seed.json",
                memory_session_mode="invalid",
            )

    def test_invalid_memory_backend_raises(self) -> None:
        """Invalid memory_backend should raise ValueError."""
        with pytest.raises(ValueError, match="memory_backend"):
            RunnerConfig(
                dataset_path="test.json",
                memory_enabled=True,
                memory_mode="seeded",
                memory_seed_path="memory_seed.json",
                memory_backend="invalid",
            )

    def test_seeded_mode_requires_seed_path(self) -> None:
        """seeded mode should require memory_seed_path."""
        with pytest.raises(ValueError, match="memory_seed_path"):
            RunnerConfig(
                dataset_path="test.json",
                memory_enabled=True,
                memory_mode="seeded",
                memory_seed_path="",
            )

    def test_accumulated_mode_does_not_require_seed_path(self) -> None:
        """accumulated mode should not require memory_seed_path."""
        config = RunnerConfig(
            dataset_path="test.json",
            memory_enabled=True,
            memory_mode="accumulated",
            memory_seed_path="",
        )
        assert config.memory_enabled is True
        assert config.memory_mode == "accumulated"

    def test_all_valid_memory_modes_accepted(self) -> None:
        """All valid memory modes should be accepted."""
        for mode in ["seeded", "accumulated"]:
            config = RunnerConfig(
                dataset_path="test.json",
                memory_enabled=True,
                memory_mode=mode,
                memory_seed_path="memory_seed.json" if mode == "seeded" else "",
            )
            assert config.memory_mode == mode

    def test_all_valid_profiles_accepted(self) -> None:
        """All valid memory profiles should be accepted."""
        for profile in ["minimal", "balanced", "saturated"]:
            config = RunnerConfig(
                dataset_path="test.json",
                memory_enabled=True,
                memory_mode="seeded",
                memory_seed_path="memory_seed.json",
                memory_profile=profile,
            )
            assert config.memory_profile == profile

    def test_all_valid_session_modes_accepted(self) -> None:
        """All valid session modes should be accepted."""
        for session_mode in ["isolated", "persistent", "sequential"]:
            config = RunnerConfig(
                dataset_path="test.json",
                memory_enabled=True,
                memory_mode="seeded",
                memory_seed_path="memory_seed.json",
                memory_session_mode=session_mode,
            )
            assert config.memory_session_mode == session_mode

    def test_all_valid_backends_accepted(self) -> None:
        """All valid memory backends should be accepted."""
        for backend in ["api", "mock"]:
            config = RunnerConfig(
                dataset_path="test.json",
                memory_enabled=True,
                memory_mode="seeded",
                memory_seed_path="memory_seed.json",
                memory_backend=backend,
            )
            assert config.memory_backend == backend


class TestRunnerConfigMemoryMetrics:
    """Memory metrics configuration."""

    def test_memory_metrics_default(self) -> None:
        """memory_metrics should default to all memory quality metrics."""
        config = RunnerConfig(dataset_path="test.json", memory_enabled=True, memory_mode="accumulated")
        assert config.memory_metrics == [
            "memory_recall",
            "memory_precision",
            "memory_helpfulness",
            "memory_continuity",
            "memory_intrusiveness",
        ]

    def test_memory_metrics_custom(self) -> None:
        """memory_metrics should accept custom list."""
        config = RunnerConfig(
            dataset_path="test.json",
            memory_enabled=True,
            memory_mode="accumulated",
            memory_metrics=["memory_recall", "memory_precision", "memory_continuity"],
        )
        assert config.memory_metrics == ["memory_recall", "memory_precision", "memory_continuity"]

    def test_memory_thresholds(self) -> None:
        """memory_thresholds should accept custom thresholds."""
        config = RunnerConfig(
            dataset_path="test.json",
            memory_enabled=True,
            memory_mode="accumulated",
            memory_thresholds={"memory_recall": 0.7, "memory_precision": 0.65},
        )
        assert config.memory_thresholds == {"memory_recall": 0.7, "memory_precision": 0.65}

    def test_memory_user_id(self) -> None:
        """memory_user_id should be configurable."""
        config = RunnerConfig(
            dataset_path="test.json",
            memory_enabled=True,
            memory_mode="accumulated",
            memory_user_id="test-user-123",
        )
        assert config.memory_user_id == "test-user-123"