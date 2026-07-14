"""Tests for benchmark configuration."""

import pytest
from dataclasses import FrozenInstanceError

from evaluation.benchmark.config import BenchmarkConfig
from evaluation.benchmark.models import BenchmarkConfigError


class TestBenchmarkConfig:
    """Tests for BenchmarkConfig."""

    def test_default_construction(self) -> None:
        """Test config with default values."""
        config = BenchmarkConfig()
        assert config.benchmark_path == ""
        assert config.output_dir == "reports/benchmark"
        assert config.active_tiers is None
        assert config.excluded_tiers is None
        assert config.max_cases == 0
        assert config.include_deprecated is False
        assert config.strict_validation is True

    def test_custom_construction(self) -> None:
        """Test config with custom values."""
        config = BenchmarkConfig(
            benchmark_path="benchmark/core.json",
            output_dir="custom/output",
            active_tiers=["core"],
            max_cases=50,
            include_deprecated=True,
            strict_validation=False,
        )
        assert config.benchmark_path == "benchmark/core.json"
        assert config.output_dir == "custom/output"
        assert config.active_tiers == ["core"]
        assert config.max_cases == 50
        assert config.include_deprecated is True
        assert config.strict_validation is False

    def test_get_tier_weight(self) -> None:
        """Test tier weight retrieval."""
        config = BenchmarkConfig()
        assert config.get_tier_weight("core") == 1.0
        assert config.get_tier_weight("coverage") == 0.5
        assert config.get_tier_weight("edge") == 0.25

    def test_get_tier_weight_with_override(self) -> None:
        """Test tier weight with override."""
        config = BenchmarkConfig(tier_weights={"core": 0.8})
        assert config.get_tier_weight("core") == 0.8
        assert config.get_tier_weight("coverage") == 0.5

    def test_is_tier_active_default(self) -> None:
        """Test tier activation with default config."""
        config = BenchmarkConfig()
        assert config.is_tier_active("core") is True
        assert config.is_tier_active("coverage") is True
        assert config.is_tier_active("edge") is True

    def test_is_tier_active_with_excluded(self) -> None:
        """Test tier activation with excluded tiers."""
        config = BenchmarkConfig(excluded_tiers=["edge"])
        assert config.is_tier_active("core") is True
        assert config.is_tier_active("edge") is False

    def test_is_tier_active_with_active(self) -> None:
        """Test tier activation with active tiers."""
        config = BenchmarkConfig(active_tiers=["core", "coverage"])
        assert config.is_tier_active("core") is True
        assert config.is_tier_active("edge") is False

    def test_is_category_active(self) -> None:
        """Test category activation."""
        config = BenchmarkConfig(active_categories=["Everyday Venting"])
        assert config.is_category_active("Everyday Venting") is True
        assert config.is_category_active("Work & Career") is False

    def test_is_difficulty_active(self) -> None:
        """Test difficulty activation."""
        config = BenchmarkConfig(active_difficulties=["Easy", "Medium"])
        assert config.is_difficulty_active("Easy") is True
        assert config.is_difficulty_active("Hard") is False

    def test_invalid_tier_in_active_tiers(self) -> None:
        """Test invalid tier in active_tiers raises error."""
        with pytest.raises(BenchmarkConfigError):
            BenchmarkConfig(active_tiers=["INVALID"])

    def test_invalid_tier_in_excluded_tiers(self) -> None:
        """Test invalid tier in excluded_tiers raises error."""
        with pytest.raises(BenchmarkConfigError):
            BenchmarkConfig(excluded_tiers=["INVALID"])

    def test_tier_both_active_and_excluded(self) -> None:
        """Test tier cannot be both active and excluded."""
        with pytest.raises(BenchmarkConfigError):
            BenchmarkConfig(
                active_tiers=["core", "coverage"],
                excluded_tiers=["coverage"],
            )

    def test_invalid_tier_weight(self) -> None:
        """Test invalid tier weight raises error."""
        with pytest.raises(BenchmarkConfigError):
            BenchmarkConfig(tier_weights={"core": 1.5})

    def test_invalid_max_cases(self) -> None:
        """Test negative max_cases raises error."""
        with pytest.raises(BenchmarkConfigError):
            BenchmarkConfig(max_cases=-1)

    def test_frozen(self) -> None:
        """Test config is frozen."""
        config = BenchmarkConfig()
        with pytest.raises(FrozenInstanceError):
            config.benchmark_path = "new/path"