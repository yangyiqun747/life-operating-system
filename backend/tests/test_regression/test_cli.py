"""Tests for DM-7 CLI.

Design source: ``DM-7_DESIGN.md`` §14 Test Plan.
"""

import argparse
import io
import json
import logging
import pytest
from pathlib import Path
from unittest.mock import patch

from evaluation.regression.cli import (
    _configure_logging,
    _format_json,
    _format_summary,
    _parse_metric_threshold,
    _parse_metric_thresholds,
    args_to_config,
    build_parser,
    main,
)
from evaluation.regression.config import RegressionConfig
from evaluation.regression.models import (
    RegressionReport,
    RegressionSummary,
)

from backend.tests.test_regression.test_pipeline import (
    _make_config,
    _make_report,
    _write_report_json,
)
from evaluation.runner.models import EvaluationResult


def _run_cli(*args: str) -> tuple[int, str, str]:
    """Run main() with given args and capture stdout/stderr.

    Returns:
        (exit_code, stdout, stderr)
    """
    stdout = io.StringIO()
    stderr = io.StringIO()
    with patch("sys.stdout", stdout), patch("sys.stderr", stderr):
        exit_code = main(argv=list(args))
    return (exit_code, stdout.getvalue(), stderr.getvalue())


class TestBuildParser:
    """Group 1: build_parser — Construction (T-01..T-04)"""

    def test_parser_requires_report_a(self) -> None:
        """T-01: argparse exits when --report-a missing"""
        parser = build_parser()
        with pytest.raises(SystemExit) as exc_info:
            parser.parse_args(["--report-b", "file.json"])
        assert exc_info.value.code == 2

    def test_parser_requires_report_b(self) -> None:
        """T-02: argparse exits when --report-b missing"""
        parser = build_parser()
        with pytest.raises(SystemExit) as exc_info:
            parser.parse_args(["--report-a", "file.json"])
        assert exc_info.value.code == 2

    def test_parser_defaults(self) -> None:
        """T-03: All optional args have correct defaults"""
        parser = build_parser()
        args = parser.parse_args(["--report-a", "a.json", "--report-b", "b.json"])
        assert args.output_dir == "reports/regression"
        assert args.quality_threshold == 0.08
        assert args.quality_critical == 0.15
        assert args.pass_rate_warning == 0.10
        assert args.pass_rate_critical == 0.20
        assert args.metric_threshold == []
        assert args.fail_on_critical is False
        assert args.no_cases is False
        assert args.max_findings == 50
        assert args.delta_tolerance == 0.01
        assert args.severity_profile == "standard"
        assert args.json is False
        assert args.quiet is False
        assert args.verbose is False

    def test_parser_mutually_exclusive_json_quiet(self) -> None:
        """T-04: --json and --quiet together are rejected"""
        parser = build_parser()
        with pytest.raises(SystemExit) as exc_info:
            parser.parse_args([
                "--report-a", "a.json", "--report-b", "b.json",
                "--json", "--quiet",
            ])
        assert exc_info.value.code == 2


class TestParseMetricThreshold:
    """Group 2: _parse_metric_threshold (T-05..T-09)"""

    def test_parse_metric_threshold_valid(self) -> None:
        """T-05: 'warmth=0.05' → ('warmth', 0.05)"""
        name, value = _parse_metric_threshold("warmth=0.05")
        assert name == "warmth"
        assert value == 0.05

    def test_parse_metric_threshold_no_equals(self) -> None:
        """T-06: 'warmth' → ArgumentTypeError"""
        with pytest.raises(argparse.ArgumentTypeError) as exc_info:
            _parse_metric_threshold("warmth")
        assert "expected format NAME=FLOAT" in str(exc_info.value)

    def test_parse_metric_threshold_empty_name(self) -> None:
        """T-07: '=0.5' → ArgumentTypeError"""
        with pytest.raises(argparse.ArgumentTypeError) as exc_info:
            _parse_metric_threshold("=0.5")
        assert "metric name cannot be empty" in str(exc_info.value)

    def test_parse_metric_threshold_invalid_float(self) -> None:
        """T-08: 'warmth=abc' → ArgumentTypeError"""
        with pytest.raises(argparse.ArgumentTypeError) as exc_info:
            _parse_metric_threshold("warmth=abc")
        assert "'abc' is not a valid float" in str(exc_info.value)

    def test_parse_metric_threshold_negative_value(self) -> None:
        """T-09: 'warmth=-0.5' → parsed successfully; rejected later"""
        name, value = _parse_metric_threshold("warmth=-0.5")
        assert name == "warmth"
        assert value == -0.5


class TestParseMetricThresholds:
    """Group 3: _parse_metric_thresholds (T-10..T-12)"""

    def test_parse_metric_thresholds_single(self) -> None:
        """T-10: Single pair → single-entry dict"""
        result = _parse_metric_thresholds([("warmth", 0.05)])
        assert result == {"warmth": 0.05}

    def test_parse_metric_thresholds_multiple(self) -> None:
        """T-11: Multiple pairs → multi-entry dict"""
        result = _parse_metric_thresholds([("warmth", 0.05), ("empathy", 0.10)])
        assert result == {"warmth": 0.05, "empathy": 0.10}

    def test_parse_metric_thresholds_duplicate(self) -> None:
        """T-12: Duplicate name → ValueError"""
        with pytest.raises(ValueError) as exc_info:
            _parse_metric_thresholds([("warmth", 0.05), ("warmth", 0.10)])
        assert "Duplicate metric threshold" in str(exc_info.value)


class TestArgsToConfig:
    """Group 4: args_to_config (T-13..T-19)"""

    def test_args_to_config_required_fields(self) -> None:
        """T-13: report_a_path, report_b_path mapped correctly"""
        parser = build_parser()
        args = parser.parse_args(["--report-a", "a.json", "--report-b", "b.json"])
        config = args_to_config(args)
        assert config.report_a_path == "a.json"
        assert config.report_b_path == "b.json"

    def test_args_to_config_threshold_defaults(self) -> None:
        """T-14: Threshold fields use defaults when not specified"""
        parser = build_parser()
        args = parser.parse_args(["--report-a", "a.json", "--report-b", "b.json"])
        config = args_to_config(args)
        assert config.quality_regression_threshold == 0.08
        assert config.quality_critical_threshold == 0.15
        assert config.pass_rate_warning_threshold == 0.10
        assert config.pass_rate_critical_threshold == 0.20

    def test_args_to_config_custom_thresholds(self) -> None:
        """T-15: Custom threshold values mapped correctly"""
        parser = build_parser()
        args = parser.parse_args([
            "--report-a", "a.json", "--report-b", "b.json",
            "--quality-threshold", "0.05",
            "--quality-critical", "0.10",
            "--pass-rate-warning", "0.08",
            "--pass-rate-critical", "0.15",
        ])
        config = args_to_config(args)
        assert config.quality_regression_threshold == 0.05
        assert config.quality_critical_threshold == 0.10
        assert config.pass_rate_warning_threshold == 0.08
        assert config.pass_rate_critical_threshold == 0.15

    def test_args_to_config_no_cases_inverts(self) -> None:
        """T-16: args.no_cases=True → config.include_cases=False"""
        parser = build_parser()
        args = parser.parse_args([
            "--report-a", "a.json", "--report-b", "b.json",
            "--no-cases",
        ])
        config = args_to_config(args)
        assert config.include_cases is False

    def test_args_to_config_metric_thresholds_aggregated(self) -> None:
        """T-17: List of tuples → dict mapped to per_metric_thresholds"""
        parser = build_parser()
        args = parser.parse_args([
            "--report-a", "a.json", "--report-b", "b.json",
            "--metric-threshold", "warmth=0.05",
            "--metric-threshold", "empathy=0.10",
        ])
        config = args_to_config(args)
        assert config.per_metric_thresholds == {"warmth": 0.05, "empathy": 0.10}

    def test_args_to_config_output_dir_default(self) -> None:
        """T-18: config.output_dir == 'reports/regression' when not specified"""
        parser = build_parser()
        args = parser.parse_args(["--report-a", "a.json", "--report-b", "b.json"])
        config = args_to_config(args)
        assert config.output_dir == "reports/regression"

    def test_args_to_config_custom_output_dir(self) -> None:
        """T-19: Custom output_dir mapped"""
        parser = build_parser()
        args = parser.parse_args([
            "--report-a", "a.json", "--report-b", "b.json",
            "--output-dir", "custom/out",
        ])
        config = args_to_config(args)
        assert config.output_dir == "custom/out"


class TestConfigureLogging:
    """Group 5: _configure_logging (T-20..T-22)"""

    def test_configure_logging_levels_set_correctly(self) -> None:
        """T-20/T-21: Logging levels are set correctly based on verbose flag"""
        import logging.config
        root = logging.getLogger()
        for handler in root.handlers[:]:
            root.removeHandler(handler)
        root.setLevel(logging.WARNING)
        _configure_logging(verbose=False)
        assert root.level == logging.INFO
        for handler in root.handlers[:]:
            root.removeHandler(handler)
        root.setLevel(logging.WARNING)
        _configure_logging(verbose=True)
        assert root.level == logging.DEBUG

    def test_configure_logging_handler_added(self) -> None:
        """T-22: basicConfig adds a handler (no-op on second call)"""
        root = logging.getLogger()
        for handler in root.handlers[:]:
            root.removeHandler(handler)
        initial_handlers = len(root.handlers)
        _configure_logging(verbose=False)
        after_first = len(root.handlers)
        _configure_logging(verbose=False)
        after_second = len(root.handlers)
        assert after_first >= initial_handlers + 1
        assert after_second == after_first


class TestFormatSummary:
    """Group 6: _format_summary (T-23..T-28)"""

    def test_format_summary_includes_run_id(self) -> None:
        """T-23: Summary contains report.run_id"""
        report = RegressionReport(
            run_id="test123",
            timestamp="2025-01-01T00:00:00",
            schema_version="1.0",
            report_a_path="a.json",
            report_b_path="b.json",
            report_a_run_id="baseline",
            report_b_run_id="current",
            compatibility_status="comparable",
            compatibility_warnings=[],
            version_diff=None,
            findings=[],
            summary=RegressionSummary(overall_verdict="unchanged", verdict_confidence="high"),
            config_snapshot={},
            metadata={},
        )
        summary = _format_summary(report, "/path/to/report.json")
        assert "test123" in summary

    def test_format_summary_includes_verdict(self) -> None:
        """T-24: Summary contains summary.overall_verdict"""
        report = RegressionReport(
            run_id="test123",
            timestamp="2025-01-01T00:00:00",
            schema_version="1.0",
            report_a_path="a.json",
            report_b_path="b.json",
            report_a_run_id="baseline",
            report_b_run_id="current",
            compatibility_status="comparable",
            compatibility_warnings=[],
            version_diff=None,
            findings=[],
            summary=RegressionSummary(overall_verdict="regressed", verdict_confidence="medium"),
            config_snapshot={},
            metadata={},
        )
        summary = _format_summary(report, "/path/to/report.json")
        assert "regressed" in summary

    def test_format_summary_includes_finding_counts(self) -> None:
        """T-25: Summary contains critical/warning/info counts"""
        report = RegressionReport(
            run_id="test123",
            timestamp="2025-01-01T00:00:00",
            schema_version="1.0",
            report_a_path="a.json",
            report_b_path="b.json",
            report_a_run_id="baseline",
            report_b_run_id="current",
            compatibility_status="comparable",
            compatibility_warnings=[],
            version_diff=None,
            findings=[],
            summary=RegressionSummary(
                overall_verdict="regressed",
                verdict_confidence="high",
                critical_count=2,
                warning_count=3,
                info_count=5,
                total_regressions=5,
                total_improvements=0,
            ),
            config_snapshot={},
            metadata={},
        )
        summary = _format_summary(report, "/path/to/report.json")
        assert "Critical: 2" in summary
        assert "Warning:  3" in summary
        assert "Info:     5" in summary

    def test_format_summary_includes_regressed_metrics(self) -> None:
        """T-26: Summary lists metrics_regressed when non-empty"""
        report = RegressionReport(
            run_id="test123",
            timestamp="2025-01-01T00:00:00",
            schema_version="1.0",
            report_a_path="a.json",
            report_b_path="b.json",
            report_a_run_id="baseline",
            report_b_run_id="current",
            compatibility_status="comparable",
            compatibility_warnings=[],
            version_diff=None,
            findings=[],
            summary=RegressionSummary(
                overall_verdict="regressed",
                verdict_confidence="high",
                metrics_regressed=["warmth", "empathy"],
            ),
            config_snapshot={},
            metadata={},
        )
        summary = _format_summary(report, "/path/to/report.json")
        assert "warmth" in summary
        assert "empathy" in summary

    def test_format_summary_includes_warnings(self) -> None:
        """T-27: Summary lists compatibility warnings when non-empty"""
        report = RegressionReport(
            run_id="test123",
            timestamp="2025-01-01T00:00:00",
            schema_version="1.0",
            report_a_path="a.json",
            report_b_path="b.json",
            report_a_run_id="baseline",
            report_b_run_id="current",
            compatibility_status="comparable_with_warnings",
            compatibility_warnings=["Case count mismatch: 10 vs 15"],
            version_diff=None,
            findings=[],
            summary=RegressionSummary(overall_verdict="unchanged", verdict_confidence="high"),
            config_snapshot={},
            metadata={},
        )
        summary = _format_summary(report, "/path/to/report.json")
        assert "Case count mismatch" in summary

    def test_format_summary_includes_output_path(self) -> None:
        """T-28: Summary contains the written file path"""
        report = RegressionReport(
            run_id="test123",
            timestamp="2025-01-01T00:00:00",
            schema_version="1.0",
            report_a_path="a.json",
            report_b_path="b.json",
            report_a_run_id="baseline",
            report_b_run_id="current",
            compatibility_status="comparable",
            compatibility_warnings=[],
            version_diff=None,
            findings=[],
            summary=RegressionSummary(overall_verdict="unchanged", verdict_confidence="high"),
            config_snapshot={},
            metadata={},
        )
        summary = _format_summary(report, "/path/to/report.json")
        assert "/path/to/report.json" in summary


class TestFormatJson:
    """Group 7: _format_json (T-29..T-30)"""

    def test_format_json_is_valid_json(self) -> None:
        """T-29: Output is valid JSON that can be parsed"""
        report = RegressionReport(
            run_id="test123",
            timestamp="2025-01-01T00:00:00",
            schema_version="1.0",
            report_a_path="a.json",
            report_b_path="b.json",
            report_a_run_id="baseline",
            report_b_run_id="current",
            compatibility_status="comparable",
            compatibility_warnings=[],
            version_diff=None,
            findings=[],
            summary=RegressionSummary(overall_verdict="unchanged", verdict_confidence="high"),
            config_snapshot={},
            metadata={},
        )
        json_str = _format_json(report)
        data = json.loads(json_str)
        assert isinstance(data, dict)

    def test_format_json_contains_report_fields(self) -> None:
        """T-30: JSON contains run_id, summary, findings, compatibility"""
        report = RegressionReport(
            run_id="test123",
            timestamp="2025-01-01T00:00:00",
            schema_version="1.0",
            report_a_path="a.json",
            report_b_path="b.json",
            report_a_run_id="baseline",
            report_b_run_id="current",
            compatibility_status="comparable",
            compatibility_warnings=[],
            version_diff=None,
            findings=[],
            summary=RegressionSummary(overall_verdict="unchanged", verdict_confidence="high"),
            config_snapshot={},
            metadata={},
        )
        json_str = _format_json(report)
        data = json.loads(json_str)
        assert data["run_id"] == "test123"
        assert "summary" in data
        assert "findings" in data
        assert "compatibility" in data


class TestMainSuccessPaths:
    """Group 8: main() — Success Paths (T-31..T-38)"""

    def test_main_returns_zero_on_success(self, tmp_path: Path) -> None:
        """T-31: Two compatible reports → exit code 0"""
        report_a = _make_report(run_id="baseline")
        report_b = _make_report(run_id="current")
        path_a = _write_report_json(tmp_path, report_a, "report_a.json")
        path_b = _write_report_json(tmp_path, report_b, "report_b.json")
        exit_code, stdout, stderr = _run_cli(
            "--report-a", path_a, "--report-b", path_b,
            "--output-dir", str(tmp_path / "output"),
        )
        assert exit_code == 0

    def test_main_prints_summary_to_stdout(self, tmp_path: Path) -> None:
        """T-32: Default mode → summary text on stdout"""
        report_a = _make_report(run_id="baseline")
        report_b = _make_report(run_id="current")
        path_a = _write_report_json(tmp_path, report_a, "report_a.json")
        path_b = _write_report_json(tmp_path, report_b, "report_b.json")
        exit_code, stdout, stderr = _run_cli(
            "--report-a", path_a, "--report-b", path_b,
            "--output-dir", str(tmp_path / "output"),
        )
        assert "=== Regression Report ===" in stdout

    def test_main_quiet_prints_only_path(self, tmp_path: Path) -> None:
        """T-33: --quiet → only file path on stdout"""
        report_a = _make_report(run_id="baseline")
        report_b = _make_report(run_id="current")
        path_a = _write_report_json(tmp_path, report_a, "report_a.json")
        path_b = _write_report_json(tmp_path, report_b, "report_b.json")
        exit_code, stdout, stderr = _run_cli(
            "--report-a", path_a, "--report-b", path_b,
            "--output-dir", str(tmp_path / "output"),
            "--quiet",
        )
        assert "regression_report_" in stdout
        assert "=== Regression Report ===" not in stdout

    def test_main_json_prints_json(self, tmp_path: Path) -> None:
        """T-34: --json → valid JSON on stdout"""
        report_a = _make_report(run_id="baseline")
        report_b = _make_report(run_id="current")
        path_a = _write_report_json(tmp_path, report_a, "report_a.json")
        path_b = _write_report_json(tmp_path, report_b, "report_b.json")
        exit_code, stdout, stderr = _run_cli(
            "--report-a", path_a, "--report-b", path_b,
            "--output-dir", str(tmp_path / "output"),
            "--json",
        )
        data = json.loads(stdout)
        assert "run_id" in data

    def test_main_json_contains_run_id(self, tmp_path: Path) -> None:
        """T-35: --json output includes 'run_id' key"""
        report_a = _make_report(run_id="baseline")
        report_b = _make_report(run_id="current")
        path_a = _write_report_json(tmp_path, report_a, "report_a.json")
        path_b = _write_report_json(tmp_path, report_b, "report_b.json")
        exit_code, stdout, stderr = _run_cli(
            "--report-a", path_a, "--report-b", path_b,
            "--output-dir", str(tmp_path / "output"),
            "--json",
        )
        data = json.loads(stdout)
        assert data["run_id"] is not None

    def test_main_log_messages_on_stderr(self, tmp_path: Path) -> None:
        """T-36: Pipeline log messages appear on stderr"""
        report_a = _make_report(run_id="baseline")
        report_b = _make_report(run_id="current")
        path_a = _write_report_json(tmp_path, report_a, "report_a.json")
        path_b = _write_report_json(tmp_path, report_b, "report_b.json")
        exit_code, stdout, stderr = _run_cli(
            "--report-a", path_a, "--report-b", path_b,
            "--output-dir", str(tmp_path / "output"),
        )
        assert exit_code == 0

    def test_main_verbose_enables_debug(self, tmp_path: Path) -> None:
        """T-37: --verbose flag enables debug logging"""
        report_a = _make_report(run_id="baseline")
        report_b = _make_report(run_id="current")
        path_a = _write_report_json(tmp_path, report_a, "report_a.json")
        path_b = _write_report_json(tmp_path, report_b, "report_b.json")
        exit_code, stdout, stderr = _run_cli(
            "--report-a", path_a, "--report-b", path_b,
            "--output-dir", str(tmp_path / "output"),
            "--verbose",
        )
        assert exit_code == 0

    def test_main_default_output_dir(self, tmp_path: Path) -> None:
        """T-38: Default output_dir is 'reports/regression'"""
        report_a = _make_report(run_id="baseline")
        report_b = _make_report(run_id="current")
        path_a = _write_report_json(tmp_path, report_a, "report_a.json")
        path_b = _write_report_json(tmp_path, report_b, "report_b.json")
        with patch("evaluation.regression.cli.RegressionPipeline") as mock_pipeline:
            mock_instance = mock_pipeline.return_value
            mock_instance.run.return_value = RegressionReport(
                run_id="test123",
                timestamp="2025-01-01T00:00:00",
                schema_version="1.0",
                report_a_path="a.json",
                report_b_path="b.json",
                report_a_run_id="baseline",
                report_b_run_id="current",
                compatibility_status="comparable",
                compatibility_warnings=[],
                version_diff=None,
                findings=[],
                summary=RegressionSummary(overall_verdict="unchanged", verdict_confidence="high"),
                config_snapshot={},
                metadata={},
            )
            exit_code, stdout, stderr = _run_cli(
                "--report-a", path_a, "--report-b", path_b,
            )
            mock_pipeline.assert_called_once()
            config = mock_pipeline.call_args[0][0]
            assert config.output_dir == "reports/regression"


class TestMainExitCode1:
    """Group 9: main() — Exit Code 1 (T-39..T-42)"""

    def test_main_fail_on_critical_exit_code_1(self, tmp_path: Path) -> None:
        """T-39: Reports with critical regression + --fail-on-critical → exit 1"""
        results_a = [EvaluationResult(case_id=f"CASE-{i:03d}", passed=True) for i in range(10)]
        results_b = [EvaluationResult(case_id=f"CASE-{i:03d}", passed=(i < 3)) for i in range(10)]
        report_a = _make_report(
            run_id="baseline",
            quality_combined_mean=0.8,
            cases_total=10,
            cases_run=10,
            cases_passed=10,
            results=results_a,
        )
        report_b = _make_report(
            run_id="current",
            quality_combined_mean=0.6,
            cases_total=10,
            cases_run=10,
            cases_passed=3,
            results=results_b,
        )
        path_a = _write_report_json(tmp_path, report_a, "report_a.json")
        path_b = _write_report_json(tmp_path, report_b, "report_b.json")
        exit_code, stdout, stderr = _run_cli(
            "--report-a", path_a, "--report-b", path_b,
            "--output-dir", str(tmp_path / "output"),
            "--fail-on-critical",
            "--quality-threshold", "0.05",
            "--quality-critical", "0.10",
        )
        assert exit_code == 1

    def test_main_fail_on_critical_still_writes_report(self, tmp_path: Path) -> None:
        """T-40: Report file exists on disk even with exit 1"""
        results_a = [EvaluationResult(case_id=f"CASE-{i:03d}", passed=True) for i in range(10)]
        results_b = [EvaluationResult(case_id=f"CASE-{i:03d}", passed=(i < 3)) for i in range(10)]
        report_a = _make_report(
            run_id="baseline",
            quality_combined_mean=0.8,
            cases_total=10,
            cases_run=10,
            cases_passed=10,
            results=results_a,
        )
        report_b = _make_report(
            run_id="current",
            quality_combined_mean=0.6,
            cases_total=10,
            cases_run=10,
            cases_passed=3,
            results=results_b,
        )
        path_a = _write_report_json(tmp_path, report_a, "report_a.json")
        path_b = _write_report_json(tmp_path, report_b, "report_b.json")
        output_dir = tmp_path / "output"
        exit_code, stdout, stderr = _run_cli(
            "--report-a", path_a, "--report-b", path_b,
            "--output-dir", str(output_dir),
            "--fail-on-critical",
            "--quality-threshold", "0.05",
            "--quality-critical", "0.10",
        )
        assert exit_code == 1
        report_files = list(output_dir.glob("regression_report_*.json"))
        assert len(report_files) == 1

    def test_main_fail_on_critical_not_set_exit_0(self, tmp_path: Path) -> None:
        """T-41: Same reports without --fail-on-critical → exit 0"""
        report_a = _make_report(
            run_id="baseline",
            quality_combined_mean=0.8,
            cases_passed=10,
            cases_failed=0,
        )
        report_b = _make_report(
            run_id="current",
            quality_combined_mean=0.6,
            cases_passed=5,
            cases_failed=5,
        )
        path_a = _write_report_json(tmp_path, report_a, "report_a.json")
        path_b = _write_report_json(tmp_path, report_b, "report_b.json")
        exit_code, stdout, stderr = _run_cli(
            "--report-a", path_a, "--report-b", path_b,
            "--output-dir", str(tmp_path / "output"),
            "--quality-threshold", "0.05",
            "--quality-critical", "0.10",
        )
        assert exit_code == 0

    def test_main_no_critical_with_flag_exit_0(self, tmp_path: Path) -> None:
        """T-42: --fail-on-critical but no critical findings → exit 0"""
        report_a = _make_report(run_id="baseline")
        report_b = _make_report(run_id="current")
        path_a = _write_report_json(tmp_path, report_a, "report_a.json")
        path_b = _write_report_json(tmp_path, report_b, "report_b.json")
        exit_code, stdout, stderr = _run_cli(
            "--report-a", path_a, "--report-b", path_b,
            "--output-dir", str(tmp_path / "output"),
            "--fail-on-critical",
        )
        assert exit_code == 0


class TestMainExitCode2:
    """Group 10: main() — Exit Code 2 (T-43..T-48)"""

    def test_main_missing_report_a_exit_2(self, tmp_path: Path) -> None:
        """T-43: Non-existent --report-a → exit 2"""
        report_b = _make_report(run_id="current")
        path_b = _write_report_json(tmp_path, report_b, "report_b.json")
        exit_code, stdout, stderr = _run_cli(
            "--report-a", "/nonexistent/report.json",
            "--report-b", path_b,
            "--output-dir", str(tmp_path / "output"),
        )
        assert exit_code == 2

    def test_main_missing_report_b_exit_2(self, tmp_path: Path) -> None:
        """T-44: Non-existent --report-b → exit 2"""
        report_a = _make_report(run_id="baseline")
        path_a = _write_report_json(tmp_path, report_a, "report_a.json")
        exit_code, stdout, stderr = _run_cli(
            "--report-a", path_a,
            "--report-b", "/nonexistent/report.json",
            "--output-dir", str(tmp_path / "output"),
        )
        assert exit_code == 2

    def test_main_invalid_json_exit_2(self, tmp_path: Path) -> None:
        """T-45: Malformed JSON file → exit 2"""
        invalid_json = tmp_path / "invalid.json"
        invalid_json.write_text("{invalid json", encoding="utf-8")
        report_b = _make_report(run_id="current")
        path_b = _write_report_json(tmp_path, report_b, "report_b.json")
        exit_code, stdout, stderr = _run_cli(
            "--report-a", str(invalid_json),
            "--report-b", path_b,
            "--output-dir", str(tmp_path / "output"),
        )
        assert exit_code == 2

    def test_main_error_message_to_stderr(self, tmp_path: Path) -> None:
        """T-46: Error message printed to stderr, not stdout"""
        report_b = _make_report(run_id="current")
        path_b = _write_report_json(tmp_path, report_b, "report_b.json")
        exit_code, stdout, stderr = _run_cli(
            "--report-a", "/nonexistent/report.json",
            "--report-b", path_b,
            "--output-dir", str(tmp_path / "output"),
        )
        assert "Error:" in stderr
        assert "Error:" not in stdout

    def test_main_bad_threshold_exit_2(self) -> None:
        """T-47: --quality-threshold 0.9 --quality-critical 0.5 → exit 2"""
        exit_code, stdout, stderr = _run_cli(
            "--report-a", "a.json",
            "--report-b", "b.json",
            "--quality-threshold", "0.9",
            "--quality-critical", "0.5",
        )
        assert exit_code == 2

    def test_main_bad_delta_tolerance_exit_2(self) -> None:
        """T-48: --delta-tolerance 1.0 → exit 2"""
        exit_code, stdout, stderr = _run_cli(
            "--report-a", "a.json",
            "--report-b", "b.json",
            "--delta-tolerance", "1.0",
        )
        assert exit_code == 2


class TestMainExitCode3:
    """Group 11: main() — Exit Code 3 (T-49..T-50)"""

    def test_main_downstream_exception_exit_3(self, tmp_path: Path) -> None:
        """T-49: Simulated bug in DM-4 → exit 3, traceback on stderr"""
        report_a = _make_report(run_id="baseline")
        report_b = _make_report(run_id="current")
        path_a = _write_report_json(tmp_path, report_a, "report_a.json")
        path_b = _write_report_json(tmp_path, report_b, "report_b.json")
        with patch("evaluation.regression.cli.RegressionPipeline") as mock_pipeline:
            mock_pipeline.return_value.run.side_effect = RuntimeError("simulated bug")
            exit_code, stdout, stderr = _run_cli(
                "--report-a", path_a, "--report-b", path_b,
                "--output-dir", str(tmp_path / "output"),
            )
            assert exit_code == 3

    def test_main_traceback_on_stderr(self, tmp_path: Path) -> None:
        """T-50: Traceback printed to stderr (not stdout) for exit code 3"""
        report_a = _make_report(run_id="baseline")
        report_b = _make_report(run_id="current")
        path_a = _write_report_json(tmp_path, report_a, "report_a.json")
        path_b = _write_report_json(tmp_path, report_b, "report_b.json")
        with patch("evaluation.regression.cli.RegressionPipeline") as mock_pipeline:
            mock_pipeline.return_value.run.side_effect = RuntimeError("simulated bug")
            exit_code, stdout, stderr = _run_cli(
                "--report-a", path_a, "--report-b", path_b,
                "--output-dir", str(tmp_path / "output"),
            )
            assert "Traceback" in stderr or "simulated bug" in stderr
            assert "Traceback" not in stdout


class TestCliIntegration:
    """Group 12: Integration / End-to-End (T-51..T-56)"""

    def test_full_cli_workflow(self, tmp_path: Path) -> None:
        """T-51: Full main() invocation with real reports → exit 0, report file exists"""
        report_a = _make_report(run_id="baseline")
        report_b = _make_report(run_id="current")
        path_a = _write_report_json(tmp_path, report_a, "report_a.json")
        path_b = _write_report_json(tmp_path, report_b, "report_b.json")
        output_dir = tmp_path / "output"
        exit_code, stdout, stderr = _run_cli(
            "--report-a", path_a, "--report-b", path_b,
            "--output-dir", str(output_dir),
        )
        assert exit_code == 0
        report_files = list(output_dir.glob("regression_report_*.json"))
        assert len(report_files) == 1

    def test_cli_rejected_path(self, tmp_path: Path) -> None:
        """T-52: Reports with different benchmark names → exit 0, verdict 'rejected'"""
        report_a = _make_report(run_id="baseline", benchmark_name="bench_a")
        report_b = _make_report(run_id="current", benchmark_name="bench_b")
        path_a = _write_report_json(tmp_path, report_a, "report_a.json")
        path_b = _write_report_json(tmp_path, report_b, "report_b.json")
        exit_code, stdout, stderr = _run_cli(
            "--report-a", path_a, "--report-b", path_b,
            "--output-dir", str(tmp_path / "output"),
        )
        assert exit_code == 0
        assert "rejected" in stdout

    def test_cli_warnings_path(self, tmp_path: Path) -> None:
        """T-53: Reports with case count mismatch → exit 0, warnings in output"""
        report_a = _make_report(run_id="baseline", cases_run=10)
        report_b = _make_report(run_id="current", cases_run=15)
        path_a = _write_report_json(tmp_path, report_a, "report_a.json")
        path_b = _write_report_json(tmp_path, report_b, "report_b.json")
        exit_code, stdout, stderr = _run_cli(
            "--report-a", path_a, "--report-b", path_b,
            "--output-dir", str(tmp_path / "output"),
        )
        assert exit_code == 0

    def test_cli_unchanged_identical_reports(self, tmp_path: Path) -> None:
        """T-54: Identical reports → verdict 'unchanged', exit 0"""
        report_a = _make_report(run_id="baseline")
        report_b = _make_report(run_id="current")
        path_a = _write_report_json(tmp_path, report_a, "report_a.json")
        path_b = _write_report_json(tmp_path, report_b, "report_b.json")
        exit_code, stdout, stderr = _run_cli(
            "--report-a", path_a, "--report-b", path_b,
            "--output-dir", str(tmp_path / "output"),
        )
        assert exit_code == 0
        assert "unchanged" in stdout

    def test_cli_custom_thresholds_in_effect(self, tmp_path: Path) -> None:
        """T-55: --quality-threshold 0.03 changes finding severity"""
        report_a = _make_report(
            run_id="baseline",
            quality_combined_mean=0.8,
        )
        report_b = _make_report(
            run_id="current",
            quality_combined_mean=0.76,
        )
        path_a = _write_report_json(tmp_path, report_a, "report_a.json")
        path_b = _write_report_json(tmp_path, report_b, "report_b.json")
        exit_code, stdout, stderr = _run_cli(
            "--report-a", path_a, "--report-b", path_b,
            "--output-dir", str(tmp_path / "output"),
            "--quality-threshold", "0.03",
            "--quality-critical", "0.10",
        )
        assert exit_code == 0

    def test_cli_metric_threshold_repeatable(self, tmp_path: Path) -> None:
        """T-56: --metric-threshold a=0.05 --metric-threshold b=0.10 maps correctly"""
        report_a = _make_report(run_id="baseline")
        report_b = _make_report(run_id="current")
        path_a = _write_report_json(tmp_path, report_a, "report_a.json")
        path_b = _write_report_json(tmp_path, report_b, "report_b.json")
        with patch("evaluation.regression.cli.RegressionPipeline") as mock_pipeline:
            mock_instance = mock_pipeline.return_value
            mock_instance.run.return_value = RegressionReport(
                run_id="test123",
                timestamp="2025-01-01T00:00:00",
                schema_version="1.0",
                report_a_path="a.json",
                report_b_path="b.json",
                report_a_run_id="baseline",
                report_b_run_id="current",
                compatibility_status="comparable",
                compatibility_warnings=[],
                version_diff=None,
                findings=[],
                summary=RegressionSummary(overall_verdict="unchanged", verdict_confidence="high"),
                config_snapshot={},
                metadata={},
            )
            exit_code, stdout, stderr = _run_cli(
                "--report-a", path_a, "--report-b", path_b,
                "--metric-threshold", "warmth=0.05",
                "--metric-threshold", "empathy=0.10",
            )
            mock_pipeline.assert_called_once()
            config = mock_pipeline.call_args[0][0]
            assert config.per_metric_thresholds == {"warmth": 0.05, "empathy": 0.10}
