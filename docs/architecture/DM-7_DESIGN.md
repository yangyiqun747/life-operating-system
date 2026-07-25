# DM-7 CLI — Command-Line Interface

**Status:** Design Document (not implementation)
**Author:** Design Authority
**Target:** `backend/evaluation/regression/cli.py`

---

## 1. DM-7's Responsibility in the Regression Pipeline

DM-7 is the **command-line interface** for the regression analysis subsystem.
It translates user-provided command-line arguments into a `RegressionConfig`,
instantiates `RegressionPipeline`, invokes `run()`, prints results to stdout,
and returns a meaningful exit code.

DM-7 is the **topmost layer** — it sits above DM-6 and is the only module
that a human operator or CI/CD script directly invokes.

DM-7 does NOT:
- Load RunReports (DM-6)
- Validate compatibility (DM-2)
- Compare runs (DM-3)
- Classify severity or produce findings (DM-4)
- Assemble or serialize reports (DM-5)
- Wire config → downstream params (DM-6)
- Import `benchmark.*`, `metrics.*`, `calibration.*`, or runner internals

DM-7 IS:
- The only module that parses CLI arguments into `RegressionConfig`
- The only module that reads `fail_on_critical` and translates it into an
  exit code
- The only module that formats and prints results to stdout
- A module with a single public function: `main()`
- Stateless beyond argument parsing

### Pipeline Position

```
         User / CI/CD
              │
              ▼
        DM-7 (CLI)  ←── This document
              │
              ▼
        DM-6 (pipeline)
              │
    ┌─────────┼─────────┬─────────┐
    ▼         ▼         ▼         ▼
  DM-2      DM-3      DM-4      DM-5
```

---

## 2. New Files and Modified Files

| File | Action |
|---|---|
| `backend/evaluation/regression/cli.py` | **CREATE** |
| `backend/evaluation/regression/__main__.py` | **CREATE** |

No existing files are modified. The `__init__.py` does NOT export CLI symbols
— the CLI is a standalone entry point, not part of the package's programmatic
API.

---

## 3. Public API

### 3.1 `main()`

```python
import sys
from typing import List, Optional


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

    Usage::

        # Direct invocation
        python backend/evaluation/regression/cli.py \\
            --report-a reports/baseline.json \\
            --report-b reports/current.json

        # Via python -m
        python -m evaluation.regression \\
            --report-a reports/baseline.json \\
            --report-b reports/current.json
    """
```

### 3.2 `build_parser()`

```python
import argparse


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser for the regression CLI.

    Returns an ``ArgumentParser`` instance ready for ``parse_args()``.
    Extracted as a separate function so tests can validate the parser
    without invoking the full pipeline.

    Returns:
        Configured ``ArgumentParser``.
    """
```

### 3.3 `args_to_config()`

```python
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
    """
```

### Design rationale for the API

- **`main(argv)` returns `int`**: Matches the Unix convention of returning
  process exit codes. The `argv` parameter enables deterministic testing
  without environment mutation. The caller does `sys.exit(main())`.
- **`build_parser()` is a separate function**: Enables isolated parser tests
  (argument defaults, type coercion, mutual exclusion) without invoking the
  pipeline.
- **`args_to_config()` is a separate function**: Enables isolated config
  construction tests (field mapping, type conversion) without parsing actual
  argv strings.
- **No class**: A CLI is inherently stateless — it runs once and exits. A
  class would add ceremony with no benefit. Three functions are sufficient.
- **Exit codes map to a small enumerated set**: 0/1/2/3 covers every
  real-world outcome without ambiguity. CI/CD pipelines branch on these
  values.
- **`per_metric_thresholds` uses `key=value` repeatable args**: This is the
  standard Unix convention for map-type parameters (cf. `curl -H`,
  `docker run -e`).

---

## 4. CLI Argument Specification

### 4.1 Required positional and explicit arguments

No positional arguments. Everything is an optional flag or named argument,
but `--report-a` and `--report-b` are **required** (enforced by
`required=True` in argparse).

### 4.2 Complete argument table

| CLI Flag | Metavar | Type | Default | Config Field | Notes |
|---|---|---|---|---|---|
| `--report-a` | `PATH` | `str` | — | `report_a_path` | **Required.** Path to baseline RunReport JSON. |
| `--report-b` | `PATH` | `str` | — | `report_b_path` | **Required.** Path to current RunReport JSON. |
| `--output-dir` | `DIR` | `str` | `"reports/regression"` | `output_dir` | Directory for the output RegressionReport. Created if missing (by DM-5). |
| `--quality-threshold` | `FLOAT` | `float` | `0.08` | `quality_regression_threshold` | Must be in (0.0, 1.0). Validated by config. |
| `--quality-critical` | `FLOAT` | `float` | `0.15` | `quality_critical_threshold` | Must be in (0.0, 1.0) and strictly greater than `--quality-threshold`. Validated by config. |
| `--pass-rate-warning` | `FLOAT` | `float` | `0.10` | `pass_rate_warning_threshold` | Must be in (0.0, 1.0). Validated by config. |
| `--pass-rate-critical` | `FLOAT` | `float` | `0.20` | `pass_rate_critical_threshold` | Must be in (0.0, 1.0) and strictly greater than `--pass-rate-warning`. Validated by config. |
| `--metric-threshold` | `NAME=FLOAT` | `str` (parsed) | `[]` | `per_metric_thresholds` | **Repeatable.** e.g. `--metric-threshold warmth=0.05 --metric-threshold empathy=0.10`. Parsed into `Dict[str, float]` by `_parse_metric_thresholds()`. |
| `--fail-on-critical` | — | `bool` (flag) | `False` | `fail_on_critical` | Flag (store_true). If set and `report.summary.critical_count > 0`, exit code is 1 instead of 0. |
| `--no-cases` | — | `bool` (flag) | `False` | `include_cases` | Flag (store_true). If set, `include_cases=False` — per-case deltas are excluded from the report. |
| `--max-findings` | `N` | `int` | `50` | `max_case_findings` | Cap on case-level finding output. Must be >= 1. Validated by config. |
| `--delta-tolerance` | `FLOAT` | `float` | `0.01` | `delta_tolerance` | Must be in (0.0, 0.5). Validated by config. |
| `--severity-profile` | `NAME` | `str` | `"standard"` | `severity_profile` | One of: `standard`, `strict`, `relaxed`, `safety_focused`. Validated by config. |
| `--json` | — | `bool` (flag) | `False` | (stdout format) | If set, prints the full RegressionReport as JSON to stdout instead of the human-readable summary. |
| `--quiet` | — | `bool` (flag) | `False` | (stdout format) | If set, prints only the output file path. Overrides `--json`. |
| `--verbose` / `-v` | — | `bool` (flag) | `False` | (log level) | If set, configures root logger to DEBUG level. Default log level is WARNING (only errors and our INFO messages appear). |

**Mutual exclusion:**
- `--json` and `--quiet` are mutually exclusive. If both are provided,
  `--quiet` wins (it is the more restrictive).

**`--metric-threshold` parsing detail:**

The string `"warmth=0.05"` is split on the **first** `=` character.
The key (left of `=`) must be a non-empty string. The value (right of `=`)
must be parsable as a `float`. If either condition fails, the parser raises
`argparse.ArgumentTypeError` with a message like:

```
Invalid metric threshold 'warmth': expected format NAME=FLOAT
```

or:

```
Invalid metric threshold 'warmth=abc': 'abc' is not a valid float
```

A helper function `_parse_metric_threshold(raw: str) -> tuple[str, float]`
handles the parsing. A second helper `_parse_metric_thresholds(raw_list: list[str]) -> dict[str, float]`
aggregates the list of parsed pairs into a dict, detecting duplicate keys.

### 4.3 argparse configuration

```python
def build_parser() -> argparse.ArgumentParser:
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

    # --- Required ---
    parser.add_argument(
        "--report-a", required=True,
        help="Path to baseline RunReport JSON.",
    )
    parser.add_argument(
        "--report-b", required=True,
        help="Path to current RunReport JSON.",
    )

    # --- Output ---
    parser.add_argument(
        "--output-dir", default="reports/regression",
        help="Directory for the output RegressionReport. (default: %(default)s)",
    )

    # --- Thresholds ---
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

    # --- Behavior flags ---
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

    # --- Output format ---
    output_group = parser.add_mutually_exclusive_group()
    output_group.add_argument(
        "--json", action="store_true",
        help="Print the full RegressionReport as JSON to stdout.",
    )
    output_group.add_argument(
        "--quiet", "-q", action="store_true",
        help="Print only the output file path to stdout.",
    )

    # --- Logging ---
    parser.add_argument(
        "--verbose", "-v", action="store_true",
        help="Enable DEBUG-level logging.",
    )

    return parser
```

---

## 5. Internal Helper Functions

### 5.1 `_parse_metric_threshold`

```python
def _parse_metric_threshold(raw: str) -> tuple[str, float]:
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
```

**Exact implementation logic:**

```
_parse_metric_threshold(raw):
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
```

Note: `str.partition("=")` splits on the first `=` only, so metric names
cannot contain `=`. This is acceptable — no real metric name contains `=`.

### 5.2 `_parse_metric_thresholds`

```python
def _parse_metric_thresholds(raw_list: list[tuple[str, float]]) -> dict[str, float]:
    """Aggregate a list of (name, value) pairs into a dict.

    Detects duplicate metric names and raises an error if found.

    Args:
        raw_list: List of (name, value) tuples from
            ``_parse_metric_threshold``.

    Returns:
        Dict mapping metric name → threshold value.

    Raises:
        argparse.ArgumentTypeError: If a duplicate metric name is found.
    """
```

**Exact implementation logic:**

```
_parse_metric_thresholds(raw_list):
    result = {}
    for name, value in raw_list:
        if name in result:
            raise argparse.ArgumentTypeError(
                f"Duplicate metric threshold '{name}': "
                f"already set to {result[name]}, cannot set to {value}"
            )
        result[name] = value
    return result
```

This function is **not** called directly by argparse. It is called by
`args_to_config()` which receives the list of tuples from argparse and
converts it.

### 5.3 `_configure_logging`

```python
def _configure_logging(verbose: bool) -> None:
    """Configure Python root logger for the CLI.

    Default: WARNING level (only errors from dependencies are visible).
    With --verbose: DEBUG level (all regression pipeline INFO messages
    plus dependency DEBUG messages are visible).

    The regression pipeline itself logs at INFO level. Setting the root
    logger to WARNING suppresses dependency noise while letting pipeline
    INFO messages through (the pipeline's logger propagates to root).
    With --verbose, everything is visible.

    Args:
        verbose: Whether --verbose was set.

    Side effects:
        Calls ``logging.basicConfig()`` — configures the root logger's
        level and format. Safe to call multiple times (idempotent after
        first call).
    """
```

**Exact implementation logic:**

```
_configure_logging(verbose):
    level = logging.DEBUG if verbose else logging.WARNING
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)-7s] %(name)s | %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
    )
```

Note: Pipeline INFO messages appear at WARNING root level because the
pipeline's logger propagates, and `logging.basicConfig` with `level=WARNING`
does **not** filter propagated messages — it only configures the root logger
handler. In Python's default logging, the root logger has no handler until
`basicConfig` is called, and its default level is WARNING. Pipeline INFO
messages will still be emitted because the pipeline creates its own logger
(`logging.getLogger(__name__)`) which propagates to the root logger.

**Correction:** In Python's logging, if the root logger level is WARNING,
INFO messages from child loggers do NOT get emitted. Therefore, without
`--verbose`, pipeline INFO messages would be suppressed. This is an
undesirable default.

**Revised design:** The default root logger level should be **INFO** to
ensure pipeline progress messages are always visible. `--verbose` sets
it to **DEBUG** to include dependency internals.

```
_configure_logging(verbose):
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)-7s] %(name)s | %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
    )
```

### 5.4 `_format_summary`

```python
def _format_summary(report: RegressionReport, written_path: str) -> str:
    """Format a human-readable summary of the regression report.

    Args:
        report: The RegressionReport returned by the pipeline.
        written_path: The absolute path to the written report file.

    Returns:
        A multi-line string suitable for printing to stdout.
    """
```

**Exact implementation logic:**

```
_format_summary(report, written_path):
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
```

### 5.5 `_format_json`

```python
def _format_json(report: RegressionReport) -> str:
    """Format a RegressionReport as JSON for stdout.

    Delegates to the report serialization logic. Uses the same format
    as DM-5's ``write_report()`` output.

    Args:
        report: The RegressionReport returned by the pipeline.

    Returns:
        A JSON string (with indentation, UTF-8 safe).
    """
```

**Exact implementation logic:**

```
_format_json(report):
    import json
    from evaluation.regression.reporter import _report_to_dict

    data = _report_to_dict(report)
    return json.dumps(data, ensure_ascii=False, indent=2)
```

**Import note:** `_report_to_dict` is a private function in `reporter.py`.
This is the ONLY private import in DM-7, and it is justified because:
- DM-5 does not expose a public "serialize to JSON string" function —
  `write_report()` writes to disk only.
- Re-implementing serialization in DM-7 would duplicate DM-5's logic and
  risk divergence.
- The alternative — writing to a temp file and reading it back — is
  wasteful and fragile.

If this private import is unacceptable, DM-5 should be modified to expose
a public `serialize_report(report) -> str` function. This is noted as a
potential DM-5 API extension, not a DM-7 requirement.

For the MVP, DM-7 imports `_report_to_dict` from `evaluation.regression.reporter`
with a comment acknowledging the design exception.

---

## 6. Exact Control Flow — `main()` Pseudocode

```python
def main(argv: Optional[List[str]] = None) -> int:
    """CLI entry point. Returns exit code."""
    try:
        # --- Phase 1: Parse arguments ---
        parser = build_parser()
        args = parser.parse_args(argv)

        # --- Phase 2: Configure logging ---
        _configure_logging(verbose=args.verbose)

        # --- Phase 3: Build config ---
        try:
            config = args_to_config(args)
        except ValueError as e:
            # Config validation failed (thresholds out of range, etc.)
            # Print to stderr because stdout may be piped to jq/head.
            print(f"Error: invalid configuration: {e}", file=sys.stderr)
            return 2

        # --- Phase 4: Run pipeline ---
        pipeline = RegressionPipeline(config)
        report = pipeline.run()

        # --- Phase 5: Print output ---
        written_path = Path(config.output_dir) / f"regression_report_{report.run_id}.json"
        written_path = str(written_path.resolve())

        if args.quiet:
            print(written_path)
        elif args.json:
            print(_format_json(report))
        else:
            print(_format_summary(report, written_path))

        # --- Phase 6: Determine exit code ---
        if args.fail_on_critical and report.summary.critical_count > 0:
            return 1

        return 0

    except RegressionPipelineError as e:
        # Pre-flight failures: bad paths, invalid JSON, incompatible
        # structure. These are user-correctable.
        print(f"Error: {e}", file=sys.stderr)
        return 2

    except ValueError as e:
        # Config validation error that escaped args_to_config (e.g.
        # from RegressionConfig.__post_init__ called elsewhere).
        print(f"Error: invalid configuration: {e}", file=sys.stderr)
        return 2

    except Exception:
        # Unexpected error — bug in DM-2/3/4/5/6.
        # Print a traceback to stderr for debugging.
        import traceback
        print("Internal error (unexpected exception):", file=sys.stderr)
        traceback.print_exc()
        return 3
```

**Key properties of this control flow:**

1. **Three-phase structure**: Parse → Run → Print → Exit. Each phase has a
   single responsibility and a single failure mode.

2. **Config validation errors produce exit code 2**: Both `ValueError` from
   `args_to_config` (caught explicitly) and from the catch-all `ValueError`
   handler (defensive) map to exit code 2 — "user-correctable input error."

3. **`RegressionPipelineError` also produces exit code 2**: Bad file paths,
   invalid JSON, incompatible structure — all are input problems the user can
   fix.

4. **`Exception` (bare) produces exit code 3**: Any unhandled exception is a
   bug. The traceback is printed to stderr for diagnosis.

5. **`--quiet` takes precedence over `--json`**: The argparse
   `mutually_exclusive_group` prevents both from being set, but if they
   somehow both end up `True`, `--quiet` is checked first.

6. **Exit code 1 is only for `--fail-on-critical` with critical findings**:
   The report was still generated and written. This is a semantic exit code
   for CI/CD, not an error.

7. **The written path is resolved to absolute**: `Path.resolve()` ensures
   the output path is usable for scripting (no relative path ambiguity).

---

## 7. Config Wiring Table

Exact mapping of CLI arguments → `RegressionConfig` fields:

| CLI Flag | argparse Attribute | Config Field | Conversion |
|---|---|---|---|
| `--report-a` | `args.report_a` | `report_a_path` | direct (str) |
| `--report-b` | `args.report_b` | `report_b_path` | direct (str) |
| `--output-dir` | `args.output_dir` | `output_dir` | direct (str) |
| `--quality-threshold` | `args.quality_threshold` | `quality_regression_threshold` | direct (float) |
| `--quality-critical` | `args.quality_critical` | `quality_critical_threshold` | direct (float) |
| `--pass-rate-warning` | `args.pass_rate_warning` | `pass_rate_warning_threshold` | direct (float) |
| `--pass-rate-critical` | `args.pass_rate_critical` | `pass_rate_critical_threshold` | direct (float) |
| `--metric-threshold` | `args.metric_threshold` | `per_metric_thresholds` | `_parse_metric_thresholds(args.metric_threshold)` |
| `--fail-on-critical` | `args.fail_on_critical` | `fail_on_critical` | direct (bool) |
| `--no-cases` | `args.no_cases` | `include_cases` | **Negated**: `not args.no_cases` |
| `--max-findings` | `args.max_findings` | `max_case_findings` | direct (int) |
| `--delta-tolerance` | `args.delta_tolerance` | `delta_tolerance` | direct (float) |
| `--severity-profile` | `args.severity_profile` | `severity_profile` | direct (str) |

**Negation note:** `--no-cases` is a boolean flag that stores `True` when
present. The config field `include_cases` is the positive form. So:
`include_cases = not args.no_cases`. CLI flag name follows Unix convention
(`--no-` prefix to disable a feature that defaults to enabled).

---

## 8. Exit Code Specification

| Code | Name | Meaning | When |
|---|---|---|---|
| 0 | `OK` | Success — report generated and written. No critical regressions (or `fail_on_critical` is False). | `run()` completes, `critical_count == 0` or `fail_on_critical` is False. |
| 1 | `CRITICAL` | Critical regressions found with `--fail-on-critical`. Report was written. | `run()` completes, `critical_count > 0`, and `--fail-on-critical` was set. |
| 2 | `INPUT_ERROR` | User-correctable input error. No report written. | `RegressionPipelineError` (bad paths, invalid JSON, incompatible structure) or `ValueError` (invalid config). |
| 3 | `INTERNAL_ERROR` | Unexpected exception — bug in DM-2/3/4/5/6. Traceback printed. | Any unhandled `Exception`. |

**CI/CD integration:**

```bash
# Shell example — fail the pipeline on critical regressions
python -m evaluation.regression \
    --report-a baseline.json \
    --report-b current.json \
    --fail-on-critical

case $? in
    0) echo "OK — no critical regressions" ;;
    1) echo "FAIL — critical regressions detected"; exit 1 ;;
    2) echo "ERROR — invalid input"; exit 2 ;;
    3) echo "BUG — internal error"; exit 3 ;;
esac
```

---

## 9. Stdout / Stderr Specification

| Stream | When | Content |
|---|---|---|
| **stdout** | Default (`--quiet` not set, `--json` not set) | Human-readable summary (from `_format_summary`). |
| **stdout** | `--json` set | Full `RegressionReport` as JSON (from `_format_json`). |
| **stdout** | `--quiet` set | Only the absolute output file path. |
| **stderr** | `RegressionPipelineError` caught | `"Error: {message}"` |
| **stderr** | `ValueError` caught | `"Error: invalid configuration: {message}"` |
| **stderr** | Unhandled `Exception` caught | `"Internal error (unexpected exception):"` + traceback |
| **stderr** | Pipeline log messages (INFO) | Formatted log lines from `logging.basicConfig`. |

**Design rule:** stdout is for structured output (the report or its path).
stderr is for human-facing diagnostics (errors, logs). This enables piping
stdout to `jq`, `head`, `grep`, or file redirection without log noise.

---

## 10. Logging Behavior

| Log event | Level | Source | Appears when |
|---|---|---|---|
| Pipeline start/step/progress | INFO | `regression.pipeline` | Always (root logger at INFO) |
| Config validation rejection (ValueError) | — | `RegressionConfig.__post_init__` | Captured before logging is relevant — printed to stderr by `main()` |
| "severity_profile X falls back to standard" | WARNING | `regression.config` | Always (root logger at INFO) |
| Dependency DEBUG messages | DEBUG | `evaluation.*` | Only with `--verbose` |

The regression pipeline's 12 log messages (DM-6 §11) are always visible.
This is the primary user-facing progress feedback during a run.

Example default output:
```
2026-07-16T12:00:00 [INFO   ] evaluation.regression.pipeline | === Regression pipeline starting ===
2026-07-16T12:00:00 [INFO   ] evaluation.regression.pipeline | Report A: reports/baseline.json
2026-07-16T12:00:00 [INFO   ] evaluation.regression.pipeline | Report B: reports/current.json
2026-07-16T12:00:00 [INFO   ] evaluation.regression.pipeline | Output:   reports/regression
2026-07-16T12:00:00 [INFO   ] evaluation.regression.pipeline | Step 1/6: Loading RunReports...
2026-07-16T12:00:00 [INFO   ] evaluation.regression.pipeline |   Loaded A: run_id=abc123, cases=50
2026-07-16T12:00:00 [INFO   ] evaluation.regression.pipeline |   Loaded B: run_id=def456, cases=50
2026-07-16T12:00:00 [INFO   ] evaluation.regression.pipeline | Step 2/6: Validating compatibility...
2026-07-16T12:00:01 [INFO   ] evaluation.regression.pipeline |   Status: comparable (0 issues)
2026-07-16T12:00:01 [INFO   ] evaluation.regression.pipeline | Step 3/6: Comparing runs...
2026-07-16T12:00:01 [INFO   ] evaluation.regression.pipeline |   Common cases: 50, comparison mode: same_version
2026-07-16T12:00:01 [INFO   ] evaluation.regression.pipeline | Step 4/6: Analyzing differences...
2026-07-16T12:00:01 [INFO   ] evaluation.regression.pipeline |   Findings: 3
2026-07-16T12:00:01 [INFO   ] evaluation.regression.pipeline | Step 5/6: Assembling report...
2026-07-16T12:00:01 [INFO   ] evaluation.regression.pipeline |   Run ID: a1b2c3d4, verdict: regressed
2026-07-16T12:00:01 [INFO   ] evaluation.regression.pipeline | Step 6/6: Writing report...
2026-07-16T12:00:01 [INFO   ] evaluation.regression.pipeline |   Written: C:\...\regression_report_a1b2c3d4.json
2026-07-16T12:00:01 [INFO   ] evaluation.regression.pipeline | === Regression pipeline complete: a1b2c3d4 ===
```

Followed by the summary (or JSON, or quiet path).

---

## 11. Edge Cases — Complete Inventory

| # | Edge Case | Behavior |
|---|---|---|
| 1 | **Neither `--report-a` nor `--report-b` provided** | argparse prints usage and exits with code 2 (built-in behavior). Does not reach `main()`. |
| 2 | **Only `--report-a` provided** | argparse prints usage and exits with code 2. |
| 3 | **Both `--report-a` and `--report-b` point to the same file** | DM-2 will detect identical benchmark identity. Pipeline completes. DM-3 compares the two identical reports. DM-4 produces `verdict="unchanged"`. Exit code 0 (unless `--fail-on-critical`, but there won't be critical findings). |
| 4 | **`--report-a` file does not exist** | `RegressionPipelineError` raised by DM-6. `main()` catches it, prints to stderr, exit code 2. |
| 5 | **`--report-b` file does not exist** | Same as above. |
| 6 | **`--report-a` file is not valid JSON** | `RegressionPipelineError` wrapping `JSONDecodeError`. Exit code 2. |
| 7 | **`--report-a` file is valid JSON but wrong structure** | `RegressionPipelineError` wrapping `TypeError`. Exit code 2. |
| 8 | **`--output-dir` is not writable** | `OSError` from `write_report()`. Propagates unmodified from DM-5 → DM-6 → `main()`. Caught by bare `Exception` handler → exit code 3. (Design note: this arguably should be exit code 2 since it's user-correctable. The bare handler is a deliberate simplicity trade-off — see Decision 6.) |
| 9 | **`--quality-threshold` >= `--quality-critical`** | `RegressionConfig.__post_init__` raises `ValueError`. Caught by `main()` → exit code 2. |
| 10 | **`--pass-rate-warning` >= `--pass-rate-critical`** | Same as above. |
| 11 | **`--delta-tolerance` outside (0.0, 0.5)** | Same as above. Exit code 2. |
| 12 | **`--delta-tolerance` = 0.0** | Rejected by config validation (exclusive bound). Exit code 2. |
| 13 | **`--max-findings` = 0** | Rejected by config validation (must be >= 1). Exit code 2. |
| 14 | **`--max-findings` = -1** | Rejected by config validation. Exit code 2. |
| 15 | **`--severity-profile` = "unknown"** | argparse `choices=` rejects it before `main()` runs. argparse prints error and exits with code 2. |
| 16 | **`--metric-threshold` with no `=`** | `_parse_metric_threshold` raises `ArgumentTypeError`. argparse exits with code 2. |
| 17 | **`--metric-threshold` with empty name (`=0.5`)** | `_parse_metric_threshold` raises `ArgumentTypeError`. argparse exits with code 2. |
| 18 | **`--metric-threshold` with non-float value (`warmth=abc`)** | `_parse_metric_threshold` raises `ArgumentTypeError`. argparse exits with code 2. |
| 19 | **Duplicate `--metric-threshold` name** | `_parse_metric_thresholds` raises `ArgumentTypeError`. `args_to_config` catches this... 

Wait, actually, let me reconsider. `_parse_metric_thresholds` is called from `args_to_config`, which is called from `main()` inside the `try/except ValueError` block. But `ArgumentTypeError` is not a `ValueError` — it inherits from `Exception`. So it would be caught by the bare `Exception` handler → exit code 3.

This is wrong. A duplicate metric threshold is a user input error, not a bug. We need to handle `ArgumentTypeError` explicitly in `main()`. OR we could make `_parse_metric_thresholds` raise `ValueError` instead.

**Decision:** `_parse_metric_thresholds` should raise `ValueError` (not `ArgumentTypeError`) because it's called from `args_to_config`, not from argparse's `type=` callback. The `ValueError` is then caught by the explicit `except ValueError` handler in `main()` → exit code 2.

Let me revise the edge case:

| 19 | **Duplicate `--metric-threshold` name** | `_parse_metric_thresholds` raises `ValueError`. Caught by `main()` → exit code 2. |
| 20 | **`--metric-threshold` value outside (0.0, 1.0)** | `RegressionConfig.__post_init__` validates per-metric thresholds. `ValueError` → exit code 2. |
| 21 | **Both `--json` and `--quiet`** | argparse `mutually_exclusive_group` rejects it. argparse prints error and exits with code 2. |
| 22 | **Pipeline REJECTED** | Normal execution. Report written with `verdict="rejected"`. Summary reflects this. Exit code 0 (rejection is a valid outcome, not an error — unless `--fail-on-critical`, but REJECTED has `critical_count=0`). |
| 23 | **Pipeline COMPARABLE_WITH_WARNINGS** | Normal execution. Warnings printed in summary. Exit code 0. |
| 24 | **Zero findings** | Normal. Summary shows `Findings: 0 (0 critical, 0 warning, 0 info)`. Exit code 0. |
| 25 | **Large number of findings (500+)** | Normal. Summary numbers are accurate. `--json` output may be very large — this is the caller's concern. |
| 26 | **`--verbose` produces very noisy output** | Expected. DEBUG level includes all dependency internals. This is for debugging, not routine use. |
| 27 | **stdout is piped (`| jq .`)** | `--json` output is valid JSON — `jq` parses it. Stderr log messages are unaffected. `--quiet` output is a single file path — works with `xargs`, `cat`, etc. |
| 28 | **`argv` is explicitly `[]` (empty list)** | argparse rejects because `--report-a` and `--report-b` are required. argparse exits with code 2. |
| 29 | **`argv` is explicitly `None`** | `main()` reads from `sys.argv[1:]`. Standard behavior. |
| 30 | **Exception from DM-2/3/4/5/6 (simulated bug)** | Caught by bare `Exception` handler. Traceback printed. Exit code 3. |
| 31 | **KeyboardInterrupt (Ctrl+C)** | Not caught — propagates to the Python runtime. Standard SIGINT behavior (exit code 130 on Unix, 0xC000013A on Windows). |
| 32 | **Unicode in file paths** | Handled by `Path` and `str()` natively. Works on all platforms. |

---

## 12. Architecture Boundary Analysis

### 12.1 Allowed imports (exact list)

```python
from __future__ import annotations

import argparse
import json
import logging
import sys
import traceback
from pathlib import Path
from typing import Dict, List, Optional

from evaluation.regression.config import RegressionConfig
from evaluation.regression.models import RegressionReport
from evaluation.regression.pipeline import (
    RegressionPipeline,
    RegressionPipelineError,
)
from evaluation.regression.reporter import _report_to_dict  # see §5.5 note
```

**Justification for `_report_to_dict` import:** DM-5's `write_report()` writes
to disk only. To print the report to stdout as JSON (`--json` flag), DM-7
must either:
1. Import `_report_to_dict` (private) — one-line delegation.
2. Duplicate serialization logic — DRY violation, divergence risk.
3. Write to temp file, read back — I/O waste, race condition.

Option 1 is chosen. If the design authority rejects this private import,
DM-5 must be extended with a public `serialize_report(report) -> str` function
before DM-7 implementation begins.

### 12.2 Forbidden imports

| Module | Reason |
|---|---|
| `evaluation.benchmark.*` | Layer boundary: CLI is a consumer of the regression subsystem only. |
| `evaluation.metrics.*` | Layer boundary: CLI does not define or execute metrics. |
| `evaluation.calibration.*` | Layer boundary: separate subsystem. |
| `evaluation.runner.pipeline` | Layer boundary: CLI invokes the regression pipeline, not the runner pipeline. |
| `evaluation.runner.executor` | Layer boundary: CLI does not execute cases. |
| `evaluation.runner.loader` | Layer boundary: CLI loads RunReport JSON via DM-6, not datasets. |
| `evaluation.runner.models` | Layer boundary: runner models are consumed by DM-6, not DM-7. The CLI only sees `RegressionReport`. |
| `evaluation.regression.compatibility` | Layer boundary: CLI does not validate compatibility directly. |
| `evaluation.regression.comparator` | Layer boundary: CLI does not compare runs directly. |
| `evaluation.regression.analyzer` | Layer boundary: CLI does not analyze diffs directly. |
| `evaluation.regression.reporter` (except `_report_to_dict`) | Layer boundary: CLI does not generate or write reports directly. Only the serialization helper is needed for `--json`. |
| `evaluation.regression.compatibility` (private) | Layer boundary: as above. |
| `evaluation.regression.comparator` (private helpers) | Layer boundary: as above. |
| `evaluation.regression.analyzer` (private helpers) | Layer boundary: as above. |

### 12.3 Dependency graph position

```
regression/models.py   (leaf)
regression/config.py   (leaf)
runner/models.py       (leaf)
        ▲
        │
regression/compatibility.py
regression/comparator.py
regression/analyzer.py
regression/reporter.py
        ▲
        │
regression/pipeline.py (DM-6)
        ▲
        │
regression/cli.py      (DM-7) ←── This document
        ▲
        │
    User / CI/CD
```

The CLI sits at the absolute top of the stack. It imports only:
- `RegressionConfig` (config leaf)
- `RegressionReport` (models leaf — for summarize)
- `RegressionPipeline` and `RegressionPipelineError` (DM-6)
- `_report_to_dict` (DM-5 private — for `--json`)
- stdlib modules

---

## 13. `__main__.py` Specification

```python
"""Entry point for ``python -m evaluation.regression``."""
from evaluation.regression.cli import main
import sys

if __name__ == "__main__":
    sys.exit(main())
```

This 5-line file is the sole content of `__main__.py`. It enables:

```bash
python -m evaluation.regression --report-a baseline.json --report-b current.json
```

`cli.py` also has a `if __name__ == "__main__"` guard for direct invocation:

```python
if __name__ == "__main__":
    sys.exit(main())
```

---

## 14. Test Plan

**File:** `backend/tests/test_regression/test_cli.py`

### 14.1 Test fixtures / helpers

Tests reuse `_make_report` and `_write_report_json` from
`test_pipeline.py` (or define their own if isolation is preferred):

```python
# Reuse from test_pipeline.py
from backend.tests.test_regression.test_pipeline import (
    _make_report,
    _make_config,
    _write_report_json,
)

def _run_cli(*args: str) -> tuple[int, str, str]:
    """Run main() with given args and capture stdout/stderr.

    Returns:
        (exit_code, stdout, stderr)
    """
    import io

    stdout = io.StringIO()
    stderr = io.StringIO()
    with patch("sys.stdout", stdout), patch("sys.stderr", stderr):
        exit_code = main(argv=list(args))
    return (exit_code, stdout.getvalue(), stderr.getvalue())
```

### 14.2 Test cases

#### Group 1: `build_parser` — Construction (T-01..T-04)

| T-01 | `test_parser_requires_report_a` | argparse exits when `--report-a` missing |
| T-02 | `test_parser_requires_report_b` | argparse exits when `--report-b` missing |
| T-03 | `test_parser_defaults` | All optional args have correct defaults |
| T-04 | `test_parser_mutually_exclusive_json_quiet` | `--json` and `--quiet` together are rejected |

#### Group 2: `_parse_metric_threshold` (T-05..T-09)

| T-05 | `test_parse_metric_threshold_valid` | `"warmth=0.05"` → `("warmth", 0.05)` |
| T-06 | `test_parse_metric_threshold_no_equals` | `"warmth"` → `ArgumentTypeError` |
| T-07 | `test_parse_metric_threshold_empty_name` | `"=0.5"` → `ArgumentTypeError` |
| T-08 | `test_parse_metric_threshold_invalid_float` | `"warmth=abc"` → `ArgumentTypeError` |
| T-09 | `test_parse_metric_threshold_negative_value` | `"warmth=-0.5"` → parsed successfully; rejected later by config validation |

#### Group 3: `_parse_metric_thresholds` (T-10..T-12)

| T-10 | `test_parse_metric_thresholds_single` | Single pair → single-entry dict |
| T-11 | `test_parse_metric_thresholds_multiple` | Multiple pairs → multi-entry dict |
| T-12 | `test_parse_metric_thresholds_duplicate` | Duplicate name → `ValueError` |

#### Group 4: `args_to_config` (T-13..T-19)

| T-13 | `test_args_to_config_required_fields` | `report_a_path`, `report_b_path` mapped correctly |
| T-14 | `test_args_to_config_threshold_defaults` | Threshold fields use defaults when not specified |
| T-15 | `test_args_to_config_custom_thresholds` | Custom threshold values mapped correctly |
| T-16 | `test_args_to_config_no_cases_inverts` | `args.no_cases=True` → `config.include_cases=False` |
| T-17 | `test_args_to_config_metric_thresholds_aggregated` | List of tuples → dict mapped to `per_metric_thresholds` |
| T-18 | `test_args_to_config_output_dir_default` | `config.output_dir == "reports/regression"` when not specified |
| T-19 | `test_args_to_config_custom_output_dir` | Custom `output_dir` mapped |

#### Group 5: `_configure_logging` (T-20..T-22)

| T-20 | `test_configure_logging_default_level` | Root logger at INFO when verbose=False |
| T-21 | `test_configure_logging_verbose_level` | Root logger at DEBUG when verbose=True |
| T-22 | `test_configure_logging_handler_added` | `basicConfig` adds a handler (no-op on second call) |

#### Group 6: `_format_summary` (T-23..T-28)

| T-23 | `test_format_summary_includes_run_id` | Summary contains `report.run_id` |
| T-24 | `test_format_summary_includes_verdict` | Summary contains `summary.overall_verdict` |
| T-25 | `test_format_summary_includes_finding_counts` | Summary contains critical/warning/info counts |
| T-26 | `test_format_summary_includes_regressed_metrics` | Summary lists `metrics_regressed` when non-empty |
| T-27 | `test_format_summary_includes_warnings` | Summary lists compatibility warnings when non-empty |
| T-28 | `test_format_summary_includes_output_path` | Summary contains the written file path |

#### Group 7: `_format_json` (T-29..T-30)

| T-29 | `test_format_json_is_valid_json` | Output is valid JSON that can be parsed |
| T-30 | `test_format_json_contains_report_fields` | JSON contains `run_id`, `summary`, `findings`, `compatibility` |

#### Group 8: `main()` — Success Paths (T-31..T-38)

| T-31 | `test_main_returns_zero_on_success` | Two compatible reports → exit code 0 |
| T-32 | `test_main_prints_summary_to_stdout` | Default mode → summary text on stdout |
| T-33 | `test_main_quiet_prints_only_path` | `--quiet` → only file path on stdout |
| T-34 | `test_main_json_prints_json` | `--json` → valid JSON on stdout |
| T-35 | `test_main_json_contains_run_id` | `--json` output includes `"run_id"` key |
| T-36 | `test_main_log_messages_on_stderr` | Pipeline log messages appear on stderr |
| T-37 | `test_main_verbose_enables_debug` | `--verbose` flag enables debug logging |
| T-38 | `test_main_default_output_dir` | Default `output_dir` is `"reports/regression"` |

#### Group 9: `main()` — Exit Code 1 (T-39..T-42)

| T-39 | `test_main_fail_on_critical_exit_code_1` | Reports with critical regression + `--fail-on-critical` → exit 1 |
| T-40 | `test_main_fail_on_critical_still_writes_report` | Report file exists on disk even with exit 1 |
| T-41 | `test_main_fail_on_critical_not_set_exit_0` | Same reports without `--fail-on-critical` → exit 0 |
| T-42 | `test_main_no_critical_with_flag_exit_0` | `--fail-on-critical` but no critical findings → exit 0 |

#### Group 10: `main()` — Exit Code 2 (T-43..T-48)

| T-43 | `test_main_missing_report_a_exit_2` | Non-existent `--report-a` → exit 2 |
| T-44 | `test_main_missing_report_b_exit_2` | Non-existent `--report-b` → exit 2 |
| T-45 | `test_main_invalid_json_exit_2` | Malformed JSON file → exit 2 |
| T-46 | `test_main_error_message_to_stderr` | Error message printed to stderr, not stdout |
| T-47 | `test_main_bad_threshold_exit_2` | `--quality-threshold 0.9 --quality-critical 0.5` → exit 2 |
| T-48 | `test_main_bad_delta_tolerance_exit_2` | `--delta-tolerance 1.0` → exit 2 |

#### Group 11: `main()` — Exit Code 3 (T-49..T-50)

| T-49 | `test_main_downstream_exception_exit_3` | Simulated bug in DM-4 → exit 3, traceback on stderr |
| T-50 | `test_main_traceback_on_stderr` | Traceback printed to stderr (not stdout) for exit code 3 |

#### Group 12: Integration / End-to-End (T-51..T-56)

| T-51 | `test_full_cli_workflow` | Full `main()` invocation with real reports → exit 0, report file exists |
| T-52 | `test_cli_rejected_path` | Reports with different benchmark names → exit 0, verdict "rejected" in output |
| T-53 | `test_cli_warnings_path` | Reports with case count mismatch → exit 0, warnings in output |
| T-54 | `test_cli_unchanged_identical_reports` | Identical reports → verdict "unchanged", exit 0 |
| T-55 | `test_cli_custom_thresholds_in_effect` | `--quality-threshold 0.03` changes finding severity |
| T-56 | `test_cli_metric_threshold_repeatable` | `--metric-threshold a=0.05 --metric-threshold b=0.10` maps correctly |

### 14.3 Total: 56 tests

---

## 15. Summary of Design Decisions

1. **`main(argv) -> int` is the sole public API**: The CLI is a function,
   not a class. It takes an explicit `argv` list for testability and returns
   an exit code for `sys.exit()`. Three internal helpers (`build_parser`,
   `args_to_config`, `_format_summary`) are each independently testable.

2. **argparse (stdlib) — no external CLI framework**: The project has zero
   external dependencies for CLI parsing. Introducing `click` or `typer`
   would add a dependency solely for DM-7. argparse is sufficient for a
   flat list of optional flags.

3. **`--no-cases` flag inverts to `include_cases`**: The config field is
   `include_cases` (default `True`). CLI convention for disabling a default
   feature is a `--no-` prefix. The mapping negates: `include_cases = not args.no_cases`.

4. **`--metric-threshold` uses `key=value` repeatable args**: Standard Unix
   convention for map-type parameters. Parsed by `_parse_metric_threshold`
   (single pair) and `_parse_metric_thresholds` (aggregation with duplicate
   detection).

5. **`_parse_metric_thresholds` raises `ValueError`, not `ArgumentTypeError`**:
   Because it's called from `args_to_config` (inside `main()`'s try/except),
   not from argparse's `type=` callback. `ValueError` is caught by the
   explicit handler → exit code 2 (user input error).

6. **`OSError` during write propagates to exit code 3**: The bare `Exception`
   handler catches it. This is a deliberate simplicity trade-off — DM-7 does
   not import DM-5 internals to distinguish `OSError` from other exceptions.
   The traceback provides sufficient diagnostic context. A future enhancement
   could add explicit `except OSError` → exit code 2.

7. **Default log level is INFO, not WARNING**: Pipeline progress messages
   are at INFO level. They are the primary user-facing progress feedback.
   Suppressing them by default would make the CLI appear to hang silently.
   `--verbose` upgrades to DEBUG for dependency internals.

8. **`_report_to_dict` is the only private import**: DM-5's design does not
   include a public serialization function. Rather than duplicate logic or
   write-then-read, DM-7 imports the private helper with an explicit
   justification (§5.5). If the design authority rejects this, DM-5 must be
   extended with `serialize_report()` before DM-7 implementation.

9. **stdout is for output, stderr is for diagnostics**: Enables piping
   `--json` to `jq` or `--quiet` to `xargs` without log noise. This is
   standard Unix CLI design.

10. **`__main__.py` is a 5-line shim**: Enables `python -m evaluation.regression`.
    No logic duplication. The real implementation lives in `cli.py`.

11. **Exit codes form a complete partition**: Every possible outcome maps to
    exactly one exit code (0, 1, 2, or 3). CI/CD pipelines can branch on
    these values unambiguously.

12. **Config validation is deferred to `RegressionConfig.__post_init__`**:
    DM-7 does not re-validate thresholds. It maps args → config and lets
    the config's `__post_init__` reject invalid values. This avoids
    duplicating validation logic and ensures consistency — the CLI cannot
    create a config that would be rejected by programmatic callers.

13. **No `__init__.py` modification**: The CLI is an entry point, not part
    of the regression subsystem's programmatic API. `RegressionPipeline`
    remains the programmatic interface; `cli.py` is the human interface.
    They are separate concerns.
