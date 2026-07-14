"""
Tests for the RunReport field additions (DM-1 prerequisite).

Covers Phase 3.3 §1.1.13 testing strategy for the two additive fields
added to ``RunReport``:
  - ``schema_version: str = "1.0"``
  - ``content_hash: Optional[str] = None``

These tests verify defaults, explicit assignment, backward compatibility
(constructing without the new kwargs still works), and that existing
RunReport behavior is preserved. Pipeline population and serialization
of these fields are deferred to a later milestone (§1.2 out of scope for
DM-1) and are therefore not tested here.
"""

from __future__ import annotations

from evaluation.runner.models import RunReport


class TestRunReportNewFields:
    def test_defaults(self) -> None:
        """RunReport() applies defaults for both new fields."""
        report = RunReport()
        assert report.schema_version == "1.0"
        assert report.content_hash is None

    def test_explicit_schema_version(self) -> None:
        report = RunReport(schema_version="1.1")
        assert report.schema_version == "1.1"

    def test_explicit_content_hash(self) -> None:
        report = RunReport(content_hash="abc123def456")
        assert report.content_hash == "abc123def456"

    def test_both_new_fields_set(self) -> None:
        report = RunReport(schema_version="2.0", content_hash="deadbeef")
        assert report.schema_version == "2.0"
        assert report.content_hash == "deadbeef"

    def test_content_hash_can_be_none_explicitly(self) -> None:
        report = RunReport(content_hash=None)
        assert report.content_hash is None

    def test_backward_compat_no_new_kwargs(self) -> None:
        """Constructing RunReport without new kwargs still works.

        Existing test code and pipeline code that does not pass the new
        kwargs must continue to function — both fields have defaults.
        """
        report = RunReport(run_id="RUN-001", cases_total=10)
        assert report.run_id == "RUN-001"
        assert report.cases_total == 10
        assert report.schema_version == "1.0"
        assert report.content_hash is None

    def test_existing_fields_unchanged(self) -> None:
        """The new fields do not alter existing RunReport fields."""
        report = RunReport(
            run_id="RUN-002",
            benchmark_name="hope-bench",
            benchmark_version="1.0.0",
            content_hash_verified=True,
            cases_total=5,
            cases_passed=4,
        )
        assert report.run_id == "RUN-002"
        assert report.benchmark_name == "hope-bench"
        assert report.benchmark_version == "1.0.0"
        assert report.content_hash_verified is True
        assert report.cases_total == 5
        assert report.cases_passed == 4

    def test_content_hash_distinct_from_content_hash_verified(self) -> None:
        """content_hash (the value) is distinct from content_hash_verified
        (whether verification was attempted)."""
        report = RunReport(
            content_hash_verified=True,
            content_hash="sha256:abcd",
        )
        assert report.content_hash_verified is True
        assert report.content_hash == "sha256:abcd"

    def test_dataset_run_has_none_content_hash(self) -> None:
        """Dataset-based runs (no benchmark) keep content_hash=None."""
        report = RunReport(dataset_path="datasets/test.json")
        assert report.benchmark_name is None
        assert report.content_hash is None
        assert report.schema_version == "1.0"


class TestRunReportUnfrozen:
    """RunReport is intentionally mutable (existing behavior, not frozen).

    The new fields are plain dataclass fields with defaults, matching the
    existing RunReport mutability contract.
    """

    def test_new_fields_are_mutable(self) -> None:
        report = RunReport()
        report.schema_version = "1.2"
        report.content_hash = "newhash"
        assert report.schema_version == "1.2"
        assert report.content_hash == "newhash"
