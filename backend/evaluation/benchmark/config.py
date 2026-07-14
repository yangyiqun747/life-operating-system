"""
Benchmark configuration.

Defines BenchmarkConfig — the centralized configuration dataclass
for benchmark operations. Includes settings for dataset paths,
tier filtering, and versioning behavior.

Design follows the same pattern as CalibrationConfig and RunnerConfig.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional


# ---------------------------------------------------------------------------
# BenchmarkConfig
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class BenchmarkConfig:
    """Centralized configuration for benchmark operations.

    All fields have sensible defaults. The only required setting is
    ``benchmark_path`` — everything else is optional.

    Attributes:
        benchmark_path: Path to the benchmark JSON file.
        output_dir: Directory for benchmark output.
        active_tiers: Tiers to include in benchmark runs. None means
            "all tiers".
        excluded_tiers: Tiers to exclude from benchmark runs.
        active_categories: Categories to include. None means "all".
        active_difficulties: Difficulties to include. None means "all".
        max_cases: Maximum number of cases to run (0 = unlimited).
        include_deprecated: Whether to include deprecated cases.
        strict_validation: Whether to fail on validation errors.
        tier_weights: Per-tier weight overrides for composite scoring.
        metadata_filters: Key-value filters for case metadata.
    """

    benchmark_path: str = ""
    output_dir: str = "reports/benchmark"
    active_tiers: Optional[List[str]] = None
    excluded_tiers: Optional[List[str]] = None
    active_categories: Optional[List[str]] = None
    active_difficulties: Optional[List[str]] = None
    max_cases: int = 0
    include_deprecated: bool = False
    strict_validation: bool = True
    tier_weights: Dict[str, float] = field(default_factory=dict)
    metadata_filters: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        from evaluation.benchmark.models import (
            BenchmarkConfigError,
            VALID_TIERS,
        )

        if not isinstance(self.benchmark_path, str):
            raise BenchmarkConfigError(
                "benchmark_path must be a string",
                config_key="benchmark_path",
                config_value=self.benchmark_path,
            )

        if not isinstance(self.output_dir, str):
            raise BenchmarkConfigError(
                "output_dir must be a string",
                config_key="output_dir",
                config_value=self.output_dir,
            )

        if self.max_cases < 0:
            raise BenchmarkConfigError(
                "max_cases must be >= 0",
                config_key="max_cases",
                config_value=self.max_cases,
            )

        if self.active_tiers:
            for tier in self.active_tiers:
                if tier not in VALID_TIERS:
                    raise BenchmarkConfigError(
                        f"Invalid tier in active_tiers: {tier!r}",
                        config_key="active_tiers",
                        config_value=tier,
                    )

        if self.excluded_tiers:
            for tier in self.excluded_tiers:
                if tier not in VALID_TIERS:
                    raise BenchmarkConfigError(
                        f"Invalid tier in excluded_tiers: {tier!r}",
                        config_key="excluded_tiers",
                        config_value=tier,
                    )

        if self.active_tiers and self.excluded_tiers:
            overlap = set(self.active_tiers) & set(self.excluded_tiers)
            if overlap:
                raise BenchmarkConfigError(
                    f"Tiers cannot be both active and excluded: {sorted(overlap)}",
                    config_key="active_tiers",
                    config_value=self.active_tiers,
                )

        for tier, weight in self.tier_weights.items():
            if tier not in VALID_TIERS:
                raise BenchmarkConfigError(
                    f"Invalid tier in tier_weights: {tier!r}",
                    config_key="tier_weights",
                    config_value=tier,
                )
            if not (0.0 <= weight <= 1.0):
                raise BenchmarkConfigError(
                    f"Weight for tier {tier!r} must be 0.0–1.0, got {weight}",
                    config_key="tier_weights",
                    config_value=weight,
                )

    def get_tier_weight(self, tier: str) -> float:
        """Return the weight for a specific tier.

        Falls back to the default tier weight if no override exists.
        """
        from evaluation.benchmark.models import TIER_WEIGHTS

        return self.tier_weights.get(tier, TIER_WEIGHTS.get(tier, 1.0))

    def is_tier_active(self, tier: str) -> bool:
        """Check if a tier is active (should be included in runs)."""
        if self.excluded_tiers and tier in self.excluded_tiers:
            return False

        if self.active_tiers is None:
            return True

        return tier in self.active_tiers

    def is_category_active(self, category: str) -> bool:
        """Check if a category is active."""
        if self.active_categories is None:
            return True
        return category in self.active_categories

    def is_difficulty_active(self, difficulty: str) -> bool:
        """Check if a difficulty is active."""
        if self.active_difficulties is None:
            return True
        return difficulty in self.active_difficulties