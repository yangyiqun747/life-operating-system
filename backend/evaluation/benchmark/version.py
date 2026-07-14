"""
Benchmark versioning utilities.

Implements semantic versioning for benchmarks with support for:
    - Version parsing and validation
    - Version comparison (major/minor/patch)
    - Comparability checking
    - Pre-release and build metadata handling

Design follows Semantic Versioning 2.0.0 (https://semver.org/).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional, Tuple


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

SEMVER_REGEX = re.compile(
    r"^(?P<major>0|[1-9]\d*)\.(?P<minor>0|[1-9]\d*)\.(?P<patch>0|[1-9]\d*)"
    r"(?:-(?P<prerelease>(?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*)(?:\.(?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*))*))?"
    r"(?:\+(?P<buildmetadata>[0-9a-zA-Z-]+(?:\.[0-9a-zA-Z-]+)*))?$"
)


# ======================================================================
# BenchmarkVersion
# ======================================================================


@dataclass(frozen=True)
class BenchmarkVersion:
    """Semantic version representation for benchmarks.

    Attributes:
        major: Major version (breaks compatibility).
        minor: Minor version (adds features, backward compatible).
        patch: Patch version (bug fixes, backward compatible).
        prerelease: Optional pre-release identifier (e.g., "alpha", "beta.1").
        build: Optional build metadata (e.g., "build.123").
    """

    major: int
    minor: int
    patch: int
    prerelease: Optional[str] = None
    build: Optional[str] = None

    def __post_init__(self) -> None:
        if self.major < 0:
            raise ValueError(f"major version cannot be negative, got {self.major}")
        if self.minor < 0:
            raise ValueError(f"minor version cannot be negative, got {self.minor}")
        if self.patch < 0:
            raise ValueError(f"patch version cannot be negative, got {self.patch}")

    @property
    def is_prerelease(self) -> bool:
        """True if this is a pre-release version."""
        return self.prerelease is not None

    @property
    def is_stable(self) -> bool:
        """True if this is a stable release (no prerelease tag)."""
        return self.prerelease is None

    def __str__(self) -> str:
        """Return the canonical version string."""
        version_str = f"{self.major}.{self.minor}.{self.patch}"
        if self.prerelease:
            version_str += f"-{self.prerelease}"
        if self.build:
            version_str += f"+{self.build}"
        return version_str

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, BenchmarkVersion):
            return NotImplemented
        return (
            self.major == other.major
            and self.minor == other.minor
            and self.patch == other.patch
            and self.prerelease == other.prerelease
        )

    def __ne__(self, other: object) -> bool:
        if not isinstance(other, BenchmarkVersion):
            return NotImplemented
        return not self.__eq__(other)

    def __lt__(self, other: object) -> bool:
        if not isinstance(other, BenchmarkVersion):
            return NotImplemented
        return compare_versions(self, other) < 0

    def __le__(self, other: object) -> bool:
        if not isinstance(other, BenchmarkVersion):
            return NotImplemented
        return compare_versions(self, other) <= 0

    def __gt__(self, other: object) -> bool:
        if not isinstance(other, BenchmarkVersion):
            return NotImplemented
        return compare_versions(self, other) > 0

    def __ge__(self, other: object) -> bool:
        if not isinstance(other, BenchmarkVersion):
            return NotImplemented
        return compare_versions(self, other) >= 0

    def bump_major(self) -> BenchmarkVersion:
        """Return a new version with major bumped."""
        return BenchmarkVersion(
            major=self.major + 1,
            minor=0,
            patch=0,
            prerelease=None,
            build=None,
        )

    def bump_minor(self) -> BenchmarkVersion:
        """Return a new version with minor bumped."""
        return BenchmarkVersion(
            major=self.major,
            minor=self.minor + 1,
            patch=0,
            prerelease=None,
            build=None,
        )

    def bump_patch(self) -> BenchmarkVersion:
        """Return a new version with patch bumped."""
        return BenchmarkVersion(
            major=self.major,
            minor=self.minor,
            patch=self.patch + 1,
            prerelease=None,
            build=None,
        )

    def with_prerelease(self, prerelease: str) -> BenchmarkVersion:
        """Return a new version with pre-release identifier."""
        return BenchmarkVersion(
            major=self.major,
            minor=self.minor,
            patch=self.patch,
            prerelease=prerelease,
            build=self.build,
        )

    def with_build(self, build: str) -> BenchmarkVersion:
        """Return a new version with build metadata."""
        return BenchmarkVersion(
            major=self.major,
            minor=self.minor,
            patch=self.patch,
            prerelease=self.prerelease,
            build=build,
        )

    def to_tuple(self) -> Tuple[int, int, int, Optional[str], Optional[str]]:
        """Return version as a tuple for comparison."""
        return (self.major, self.minor, self.patch, self.prerelease, self.build)


# ======================================================================
# parse_version()
# ======================================================================


def parse_version(version_str: str) -> BenchmarkVersion:
    """Parse a version string into a BenchmarkVersion object.

    Args:
        version_str: A semantic version string (e.g., "1.0.0", "2.1.3-alpha.1").

    Returns:
        A BenchmarkVersion instance.

    Raises:
        BenchmarkVersionError: If the version string is invalid.
    """
    from evaluation.benchmark.models import BenchmarkVersionError

    if not isinstance(version_str, str):
        raise BenchmarkVersionError(
            "version_str must be a string",
            version=str(type(version_str).__name__),
        )

    version_str = version_str.strip()
    if not version_str:
        raise BenchmarkVersionError(
            "version_str cannot be empty",
            version=version_str,
        )

    match = SEMVER_REGEX.match(version_str)
    if not match:
        raise BenchmarkVersionError(
            "Invalid semantic version format",
            version=version_str,
        )

    groups = match.groupdict()

    try:
        major = int(groups["major"])
        minor = int(groups["minor"])
        patch = int(groups["patch"])
    except ValueError as e:
        raise BenchmarkVersionError(
            f"Failed to parse version components: {e}",
            version=version_str,
        ) from e

    return BenchmarkVersion(
        major=major,
        minor=minor,
        patch=patch,
        prerelease=groups.get("prerelease"),
        build=groups.get("buildmetadata"),
    )


# ======================================================================
# compare_versions()
# ======================================================================


def _compare_prerelease(a: Optional[str], b: Optional[str]) -> int:
    """Compare pre-release identifiers according to SemVer rules.

    Precedence:
    - A version without a pre-release has higher precedence than any
      version with a pre-release.
    - Pre-releases are compared lexically by dot-separated identifiers.
    - Numeric identifiers are compared numerically.
    - Non-numeric identifiers are compared lexically in ASCII sort order.
    """
    if a is None and b is None:
        return 0
    if a is None:
        return 1
    if b is None:
        return -1

    a_parts = a.split(".")
    b_parts = b.split(".")

    for a_part, b_part in zip(a_parts, b_parts):
        a_is_numeric = a_part.isdigit()
        b_is_numeric = b_part.isdigit()

        if a_is_numeric and b_is_numeric:
            a_num = int(a_part)
            b_num = int(b_part)
            if a_num < b_num:
                return -1
            if a_num > b_num:
                return 1
        else:
            if a_part < b_part:
                return -1
            if a_part > b_part:
                return 1

    if len(a_parts) < len(b_parts):
        return -1
    if len(a_parts) > len(b_parts):
        return 1

    return 0


def compare_versions(
    v1: BenchmarkVersion,
    v2: BenchmarkVersion,
) -> int:
    """Compare two benchmark versions.

    Args:
        v1: First version to compare.
        v2: Second version to compare.

    Returns:
        -1 if v1 < v2
         0 if v1 == v2
         1 if v1 > v2

    Raises:
        BenchmarkVersionError: If either argument is not a BenchmarkVersion.
    """
    from evaluation.benchmark.models import BenchmarkVersionError

    if not isinstance(v1, BenchmarkVersion):
        raise BenchmarkVersionError(
            "v1 must be a BenchmarkVersion",
            version=str(type(v1).__name__),
        )

    if not isinstance(v2, BenchmarkVersion):
        raise BenchmarkVersionError(
            "v2 must be a BenchmarkVersion",
            version=str(type(v2).__name__),
        )

    if v1.major != v2.major:
        return -1 if v1.major < v2.major else 1

    if v1.minor != v2.minor:
        return -1 if v1.minor < v2.minor else 1

    if v1.patch != v2.patch:
        return -1 if v1.patch < v2.patch else 1

    return _compare_prerelease(v1.prerelease, v2.prerelease)


# ======================================================================
# is_comparable()
# ======================================================================


def is_comparable(v1: BenchmarkVersion, v2: BenchmarkVersion) -> bool:
    """Check if two benchmark versions are comparable.

    Two versions are comparable if they share the same major version.
    Incompatible major versions indicate breaking changes that prevent
    direct comparison of benchmark results.

    Args:
        v1: First version.
        v2: Second version.

    Returns:
        True if versions are comparable (same major version), False otherwise.

    Raises:
        BenchmarkVersionError: If either argument is not a BenchmarkVersion.
    """
    from evaluation.benchmark.models import BenchmarkVersionError

    if not isinstance(v1, BenchmarkVersion):
        raise BenchmarkVersionError(
            "v1 must be a BenchmarkVersion",
            version=str(type(v1).__name__),
        )

    if not isinstance(v2, BenchmarkVersion):
        raise BenchmarkVersionError(
            "v2 must be a BenchmarkVersion",
            version=str(type(v2).__name__),
        )

    return v1.major == v2.major


# ======================================================================
# Helper functions
# ======================================================================


def is_valid_version(version_str: str) -> bool:
    """Check if a version string is valid according to SemVer."""
    try:
        parse_version(version_str)
        return True
    except Exception:
        return False