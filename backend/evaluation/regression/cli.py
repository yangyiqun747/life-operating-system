"""DM-7 CLI — Command-Line Interface.

Design source: ``DM-7_DESIGN.md`` (approved by Design Authority).

Properties (per §1):
    - The only module that parses CLI arguments into ``RegressionConfig``.
    - The only module that reads ``fail_on_critical`` and translates it into
      an exit code.
    - The only module that formats and prints results to stdout.
    - Single public function: ``main()``.
    - Stateless beyond argument parsing.

Public API:
    main(argv=None) -> int
        CLI entry point. Returns exit code for ``sys.exit()``.

Design notes:
    - No ``__init__.py`` modification — CLI is a standalone entry point.
    - ``_report_to_dict`` is imported from DM-5 as the only private import.
      See DM-7 §5.5 for justification.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import traceback
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from evaluation.regression.config import RegressionConfig
from evaluation.regression.models import RegressionReport
from evaluation.regression.pipeline import (
    RegressionPipeline,
    RegressionPipelineError,
)
from evaluation.regression.reporter import _report_to_dict


logger = logging.getLogger(__name__)


def _parse_metric_threshold(raw: str) -> Tuple[str, float]:
    """Parse a single 'NAME=FLOAT' argument.

    Called by argparse as the ``type=`` callback for each
    ``--metric-threshold`` occurrence.

    Args:
        raw: The raw string value from the command line.

    Returns:
        (name, value) tuple.

    Raises:
        argparse.ArgumentTypeError: If the format is invalid or the
            value is not a valid float.
    """
    if "=" not in raw:
        raise argparse.ArgumentTypeError(
            f"Invalid metric threshold '{raw}': expected format NAME=FLOAT"
        )

    name, _, value_str = raw.partition("=")
    name = name.strip()

    if not name:
        raise argparse.ArgumentTypeError(
            f"Invalid metric threshold '{raw}': metric name cannot be empty"
        )

    try:
        value = float(value_str.strip())
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"Invalid metric threshold '{raw}': "
            f"'{value_str.strip()}' is not a valid float"
        )

    return (name, value)


def _parse_metric_thresholds(raw_list: List[Tuple[str, float]]) -> Dict[str, float]:
    """Aggregate a list of (name, value) pairs into a dict.

    Detects duplicate metric names and raises an error if found.

    Args:
        raw_list: List of (name, value) tuples from
            ``_parse_metric_threshold``.

    Returns:
        Dict mapping metric name → threshold value.

    Raises:
        ValueError: If a duplicate metric name is found.
            This is caught by ``main()``'s ValueError handler → exit code 2.
    """
    result: Dict[str, float] = {}
    for name, value in raw_list:
        if name in result:
            raise ValueError(
                f"Duplicate metric threshold '{name}': "
                f"already set to {result[name]}, cannot set to {value}"
            )
        result[name] = value
    return result


def _configure_logging(verbose: bool) -> None:
    """Configure Python root logger for the CLI.

    Default: INFO level (pipeline progress messages visible).
    With --verbose: DEBUG level (all regression pipeline INFO messages
    plus dependency DEBUG messages are visible).

    Args:
        verbose: Whether --verbose was set.

    Side effects:
        Calls ``logging.basicConfig()`` — configures the root logger's
        level and format. Safe to call multiple times (idempotent after
        first call).
    """
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)-7s] %(name)s | %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
    )


def _format_summary(report: RegressionReport, written_path: str) -> str:
    """Format a human-readable summary of the regression report.

    Args:
        report: The RegressionReport returned by the pipeline.
        written_path: The absolute path to the written report file.

    Returns:
        A multi-line string suitable for printing to stdout.
    """
    s = report.summary

    lines = []
    lines.append("=== Regression Report ===")
    lines.append(f"Run ID:       {report.run_id}")
    lines.append(f"Baseline:     {report.report_a_run_id}")
    lines.append(f"Current:      {report.report_b_run_id}")
    lines.append(f"Compatibility: {report.compatibility_status}")
    lines.append(f"Verdict:      {s.overall_verdict} "
                 f"(confidence: {s.verdict_confidence})")
    lines.append("")
    lines.append("Findings:")
    lines.append(f"  Critical: {s.critical_count}")
    lines.append(f"  Warning:  {s.warning_count}")
    lines.append(f"  Info:     {s.info_count}")
    lines.append(f"  Total:    {s.total_regressions + s.total_improvements}")
    lines.append("")

    if s.metrics_regressed:
        lines.append(f"Metrics regressed: {', '.join(s.metrics_regressed)}")
    if s.metrics_improved:
        lines.append(f"Metrics improved:  {', '.join(s.metrics_improved)}")
    if s.metrics_regressed or s.metrics_improved:
        lines.append("")

    if report.compatibility_warnings:
        lines.append("Compatibility warnings:")
        for w in report.compatibility_warnings:
            lines.append(f"  - {w}")
        lines.append("")

    lines.append(f"Output: {written_path}")
    return "\n".join(lines)


def _format_json(report: RegressionReport) -> str:
    """Format a RegressionReport as JSON for stdout.

    Delegates to the report serialization logic. Uses the same format
    as DM-5's ``write_report()`` output.

    Args:
        report: The RegressionReport returned by the pipeline.

    Returns:
        A JSON string (with indentation, UTF-8 safe).
    """
    data = _report_to_dict(report)
    return json.dumps(data, ensure_ascii=False, indent=2)


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser for the regression CLI.

    Returns an ``ArgumentParser`` instance ready for ``parse_args()``.
    Extracted as a separate function so tests can validate the parser
    without invoking the full pipeline.

    Returns:
        Configured ``ArgumentParser``.
    """
    parser = argparse.ArgumentParser(
        prog="python -m evaluation.regression",
        description="Run regression analysis between two evaluation runs.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python -m evaluation.regression \\
      --report-a reports/baseline.json \\
      --report-b reports/current.json

  python -m evaluation.regression \\
      --report-a reports/v1.json \\
      --report-b reports/v2.json \\
      --output-dir reports/regression \\
      --fail-on-critical \\
      --json

  python -m evaluation.regression \\
      --report-a reports/v1.json \\
      --report-b reports/v2.json \\
      --quality-threshold 0.05 \\
      --quality-critical 0.10 \\
      --metric-threshold warmth=0.03 \\
      --metric-threshold empathy=0.04
        """,
    )

    parser.add_argument(
        "--report-a", required=True,
        help="Path to baseline RunReport JSON.",
    )
    parser.add_argument(
        "--report-b", required=True,
        help="Path to current RunReport JSON.",
    )

    parser.add_argument(
        "--output-dir", default="reports/regression",
        help="Directory for the output RegressionReport. (default: %(default)s)",
    )

    parser.add_argument(
        "--quality-threshold", type=float, default=0.08,
        help="Quality delta triggering WARNING. (default: %(default)s)",
    )
    parser.add_argument(
        "--quality-critical", type=float, default=0.15,
        help="Quality delta triggering CRITICAL. (default: %(default)s)",
    )
    parser.add_argument(
        "--pass-rate-warning", type=float, default=0.10,
        help="Pass-rate drop triggering WARNING. (default: %(default)s)",
    )
    parser.add_argument(
        "--pass-rate-critical", type=float, default=0.20,
        help="Pass-rate drop triggering CRITICAL. (default: %(default)s)",
    )
    parser.add_argument(
        "--metric-threshold", action="append", default=[],
        type=_parse_metric_threshold,
        metavar="NAME=FLOAT",
        help="Per-metric threshold override. Repeatable. (default: none)",
    )

    parser.add_argument(
        "--fail-on-critical", action="store_true",
        help="Exit with code 1 if critical regressions are found.",
    )
    parser.add_argument(
        "--no-cases", action="store_true",
        help="Exclude per-case deltas from the report.",
    )
    parser.add_argument(
        "--max-findings", type=int, default=50,
        help="Cap on case-level findings. (default: %(default)s)",
    )
    parser.add_argument(
        "--delta-tolerance", type=float, default=0.01,
        help="Minimum delta to classify as changed. (default: %(default)s)",
    )
    parser.add_argument(
        "--severity-profile", default="standard",
        choices=["standard", "strict", "relaxed", "safety_focused"],
        help="Preset threshold profile. (default: %(default)s)",
    )

    output_group = parser.add_mutually_exclusive_group()
    output_group.add_argument(
        "--json", action="store_true",
        help="Print the full RegressionReport as JSON to stdout.",
    )
    output_group.add_argument(
        "--quiet", "-q", action="store_true",
        help="Print only the output file path to stdout.",
    )

    parser.add_argument(
        "--verbose", "-v", action="store_true",
        help="Enable DEBUG-level logging.",
    )

    return parser


def args_to_config(args: argparse.Namespace) -> RegressionConfig:
    """Convert parsed CLI arguments to a RegressionConfig.

    All validation is deferred to ``RegressionConfig.__post_init__``.
    This function only maps argument names to config field names.

    Args:
        args: Parsed argument namespace from ``build_parser().parse_args()``.

    Returns:
        A ``RegressionConfig`` instance. May raise ``ValueError`` from
        ``RegressionConfig.__post_init__`` if values are invalid.

    Raises:
        ValueError: If ``RegressionConfig.__post_init__`` rejects any
            value (threshold out of range, invalid profile name, etc.).
            Caught by ``main()`` and converted to exit code 2.
        ValueError: If duplicate metric thresholds are specified.
    """
    per_metric_thresholds = _parse_metric_thresholds(args.metric_threshold)

    return RegressionConfig(
        report_a_path=args.report_a,
        report_b_path=args.report_b,
        output_dir=args.output_dir,
        quality_regression_threshold=args.quality_threshold,
        quality_critical_threshold=args.quality_critical,
        pass_rate_warning_threshold=args.pass_rate_warning,
        pass_rate_critical_threshold=args.pass_rate_critical,
        per_metric_thresholds=per_metric_thresholds,
        fail_on_critical=args.fail_on_critical,
        include_cases=not args.no_cases,
        max_case_findings=args.max_findings,
        delta_tolerance=args.delta_tolerance,
        severity_profile=args.severity_profile,
    )


def main(argv: Optional[List[str]] = None) -> int:
    """CLI entry point for regression analysis.

    Parses command-line arguments, constructs a RegressionConfig,
    runs the regression pipeline, prints results to stdout, and
    returns an exit code suitable for ``sys.exit()``.

    Args:
        argv: Command-line argument list. If ``None``, reads from
            ``sys.argv[1:]``. This parameter exists solely for
            testability — every test can pass a custom argv without
            monkeypatching ``sys.argv``.

    Returns:
        Exit code:
            0 — Success. Report generated and written to disk.
                No critical regressions (or fail_on_critical is False).
            1 — Critical regressions found AND --fail-on-critical
                was set. Report was still generated and written to disk.
            2 — Pipeline error. ``RegressionPipelineError`` caught
                (bad paths, invalid JSON, incompatible structure).
                No report written.
            3 — Unexpected error. Unhandled exception propagated from
                DM-2/3/4/5/6 (indicates a bug). No report written
                (or partial report may exist on disk from DM-5 before
                the error).
    """
    try:
        parser = build_parser()
        args = parser.parse_args(argv)

        _configure_logging(verbose=args.verbose)

        try:
            config = args_to_config(args)
        except ValueError as e:
            print(f"Error: invalid configuration: {e}", file=sys.stderr)
            return 2

        pipeline = RegressionPipeline(config)
        report = pipeline.run()

        written_path = Path(config.output_dir) / f"regression_report_{report.run_id}.json"
        written_path = str(written_path.resolve())

        if args.quiet:
            print(written_path)
        elif args.json:
            print(_format_json(report))
        else:
            print(_format_summary(report, written_path))

        if args.fail_on_critical and report.summary.critical_count > 0:
            return 1

        return 0

    except RegressionPipelineError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2

    except ValueError as e:
        print(f"Error: invalid configuration: {e}", file=sys.stderr)
        return 2

    except Exception:
        print("Internal error (unexpected exception):", file=sys.stderr)
        traceback.print_exc()
        return 3


if __name__ == "__main__":
    sys.exit(main())
