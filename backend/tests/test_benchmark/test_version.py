"""Tests for benchmark versioning utilities."""

import pytest

from evaluation.benchmark.version import (
    BenchmarkVersion,
    parse_version,
    compare_versions,
    is_comparable,
    is_valid_version,
)
from evaluation.benchmark.models import BenchmarkVersionError


class TestBenchmarkVersion:
    """Tests for BenchmarkVersion dataclass."""

    def test_construction(self) -> None:
        """Test successful version construction."""
        v = BenchmarkVersion(major=1, minor=0, patch=0)
        assert v.major == 1
        assert v.minor == 0
        assert v.patch == 0
        assert v.prerelease is None
        assert v.build is None

    def test_construction_with_prerelease(self) -> None:
        """Test version with pre-release identifier."""
        v = BenchmarkVersion(major=1, minor=0, patch=0, prerelease="alpha.1")
        assert v.prerelease == "alpha.1"
        assert v.is_prerelease is True
        assert v.is_stable is False

    def test_construction_with_build(self) -> None:
        """Test version with build metadata."""
        v = BenchmarkVersion(major=1, minor=0, patch=0, build="build.123")
        assert v.build == "build.123"

    def test_construction_with_prerelease_and_build(self) -> None:
        """Test version with both pre-release and build."""
        v = BenchmarkVersion(
            major=1, minor=0, patch=0, prerelease="beta.2", build="ci.456"
        )
        assert v.prerelease == "beta.2"
        assert v.build == "ci.456"

    def test_to_string(self) -> None:
        """Test string representation."""
        assert str(BenchmarkVersion(1, 0, 0)) == "1.0.0"
        assert str(BenchmarkVersion(1, 0, 0, prerelease="alpha")) == "1.0.0-alpha"
        assert str(BenchmarkVersion(1, 0, 0, build="build.1")) == "1.0.0+build.1"
        assert (
            str(BenchmarkVersion(1, 0, 0, prerelease="beta.1", build="build.123"))
            == "1.0.0-beta.1+build.123"
        )

    def test_bump_major(self) -> None:
        """Test major version bump."""
        v = BenchmarkVersion(1, 2, 3).bump_major()
        assert str(v) == "2.0.0"

    def test_bump_minor(self) -> None:
        """Test minor version bump."""
        v = BenchmarkVersion(1, 2, 3).bump_minor()
        assert str(v) == "1.3.0"

    def test_bump_patch(self) -> None:
        """Test patch version bump."""
        v = BenchmarkVersion(1, 2, 3).bump_patch()
        assert str(v) == "1.2.4"

    def test_with_prerelease(self) -> None:
        """Test adding pre-release to existing version."""
        v = BenchmarkVersion(1, 0, 0).with_prerelease("rc.1")
        assert str(v) == "1.0.0-rc.1"

    def test_with_build(self) -> None:
        """Test adding build metadata to existing version."""
        v = BenchmarkVersion(1, 0, 0).with_build("test")
        assert str(v) == "1.0.0+test"

    def test_invalid_negative_version(self) -> None:
        """Test negative version components raise error."""
        with pytest.raises(ValueError):
            BenchmarkVersion(major=-1, minor=0, patch=0)

    def test_to_tuple(self) -> None:
        """Test conversion to tuple."""
        v = BenchmarkVersion(1, 2, 3, "alpha", "build")
        assert v.to_tuple() == (1, 2, 3, "alpha", "build")


class TestParseVersion:
    """Tests for parse_version function."""

    def test_parse_simple_version(self) -> None:
        """Test parsing simple version string."""
        v = parse_version("1.0.0")
        assert v.major == 1
        assert v.minor == 0
        assert v.patch == 0
        assert v.prerelease is None
        assert v.build is None

    def test_parse_with_prerelease(self) -> None:
        """Test parsing version with pre-release."""
        v = parse_version("1.0.0-alpha")
        assert v.prerelease == "alpha"

    def test_parse_with_numeric_prerelease(self) -> None:
        """Test parsing version with numeric pre-release."""
        v = parse_version("1.0.0-alpha.1")
        assert v.prerelease == "alpha.1"

    def test_parse_with_build(self) -> None:
        """Test parsing version with build metadata."""
        v = parse_version("1.0.0+build.123")
        assert v.build == "build.123"

    def test_parse_full_version(self) -> None:
        """Test parsing version with both pre-release and build."""
        v = parse_version("2.1.3-beta.2+ci.456")
        assert v.major == 2
        assert v.minor == 1
        assert v.patch == 3
        assert v.prerelease == "beta.2"
        assert v.build == "ci.456"

    def test_parse_invalid_version(self) -> None:
        """Test parsing invalid version raises error."""
        with pytest.raises(BenchmarkVersionError):
            parse_version("invalid")

    def test_parse_empty_version(self) -> None:
        """Test parsing empty string raises error."""
        with pytest.raises(BenchmarkVersionError):
            parse_version("")

    def test_parse_non_string(self) -> None:
        """Test parsing non-string raises error."""
        with pytest.raises(BenchmarkVersionError):
            parse_version(123)  # type: ignore


class TestCompareVersions:
    """Tests for compare_versions function."""

    def test_equal_versions(self) -> None:
        """Test equal versions compare to 0."""
        v1 = BenchmarkVersion(1, 0, 0)
        v2 = BenchmarkVersion(1, 0, 0)
        assert compare_versions(v1, v2) == 0

    def test_major_difference(self) -> None:
        """Test major version difference."""
        assert compare_versions(BenchmarkVersion(1, 0, 0), BenchmarkVersion(2, 0, 0)) == -1
        assert compare_versions(BenchmarkVersion(2, 0, 0), BenchmarkVersion(1, 0, 0)) == 1

    def test_minor_difference(self) -> None:
        """Test minor version difference."""
        assert compare_versions(BenchmarkVersion(1, 0, 0), BenchmarkVersion(1, 1, 0)) == -1
        assert compare_versions(BenchmarkVersion(1, 1, 0), BenchmarkVersion(1, 0, 0)) == 1

    def test_patch_difference(self) -> None:
        """Test patch version difference."""
        assert compare_versions(BenchmarkVersion(1, 0, 0), BenchmarkVersion(1, 0, 1)) == -1
        assert compare_versions(BenchmarkVersion(1, 0, 1), BenchmarkVersion(1, 0, 0)) == 1

    def test_prerelease_lower_than_stable(self) -> None:
        """Test pre-release versions are lower than stable."""
        assert compare_versions(
            BenchmarkVersion(1, 0, 0, prerelease="alpha"),
            BenchmarkVersion(1, 0, 0),
        ) == -1

    def test_prerelease_ordering(self) -> None:
        """Test pre-release ordering."""
        assert compare_versions(
            BenchmarkVersion(1, 0, 0, prerelease="alpha"),
            BenchmarkVersion(1, 0, 0, prerelease="beta"),
        ) == -1
        assert compare_versions(
            BenchmarkVersion(1, 0, 0, prerelease="beta.1"),
            BenchmarkVersion(1, 0, 0, prerelease="beta.2"),
        ) == -1

    def test_comparison_with_build_ignored(self) -> None:
        """Test build metadata is ignored in comparison."""
        assert compare_versions(
            BenchmarkVersion(1, 0, 0, build="build.1"),
            BenchmarkVersion(1, 0, 0, build="build.2"),
        ) == 0

    def test_invalid_comparison_arguments(self) -> None:
        """Test non-BenchmarkVersion arguments raise error."""
        v = BenchmarkVersion(1, 0, 0)
        with pytest.raises(BenchmarkVersionError):
            compare_versions(v, "1.0.0")  # type: ignore

    def test_operator_comparisons(self) -> None:
        """Test version operator comparisons."""
        v1 = BenchmarkVersion(1, 0, 0)
        v2 = BenchmarkVersion(1, 1, 0)
        v3 = BenchmarkVersion(1, 0, 0)

        assert v1 < v2
        assert v1 <= v2
        assert v2 > v1
        assert v2 >= v1
        assert v1 == v3
        assert v1 != v2


class TestIsComparable:
    """Tests for is_comparable function."""

    def test_same_major_version(self) -> None:
        """Test same major versions are comparable."""
        v1 = BenchmarkVersion(1, 0, 0)
        v2 = BenchmarkVersion(1, 2, 3)
        assert is_comparable(v1, v2) is True

    def test_different_major_version(self) -> None:
        """Test different major versions are not comparable."""
        v1 = BenchmarkVersion(1, 0, 0)
        v2 = BenchmarkVersion(2, 0, 0)
        assert is_comparable(v1, v2) is False

    def test_same_full_version(self) -> None:
        """Test identical versions are comparable."""
        v1 = BenchmarkVersion(1, 0, 0)
        v2 = BenchmarkVersion(1, 0, 0)
        assert is_comparable(v1, v2) is True

    def test_invalid_arguments(self) -> None:
        """Test non-BenchmarkVersion arguments raise error."""
        v = BenchmarkVersion(1, 0, 0)
        with pytest.raises(BenchmarkVersionError):
            is_comparable(v, "1.0.0")  # type: ignore


class TestIsValidVersion:
    """Tests for is_valid_version helper function."""

    def test_valid_versions(self) -> None:
        """Test valid version strings."""
        assert is_valid_version("1.0.0") is True
        assert is_valid_version("1.2.3") is True
        assert is_valid_version("1.0.0-alpha") is True
        assert is_valid_version("1.0.0+build") is True
        assert is_valid_version("0.1.0") is True
        assert is_valid_version("10.20.30") is True

    def test_invalid_versions(self) -> None:
        """Test invalid version strings."""
        assert is_valid_version("") is False
        assert is_valid_version("invalid") is False
        assert is_valid_version("1.0") is False
        assert is_valid_version("1") is False
        assert is_valid_version("v1.0.0") is False