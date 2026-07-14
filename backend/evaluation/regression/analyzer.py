"""DM-4 Finding Extraction — Analyzer.

Consumes a ``VersionDiff`` (produced by DM-3 comparator) and a
``RegressionConfig`` (thresholds), and produces a deterministically
sorted list of ``RegressionFinding`` objects.

Design source: ``DM-4_DESIGN.md`` (approved by Design Authority).

Properties (per §1, §11):
    - Pure function: same inputs → same outputs.
    - Stateless: no mutable global state, no caching.
    - Read-only: never mutates ``diff`` or ``config``.
    - No disk I/O, no logging above DEBUG.
    - Imports only from ``regression.models`` and ``regression.config``.

Public API:
    analyze_diff(diff, config) -> list[RegressionFinding]
"""

from __future__ import annotations

from typing import Any, List, Optional

from evaluation.regression.config import RegressionConfig
from evaluation.regression.models import (
    DeltaDirection,
    FindingSeverity,
    RegressionFinding,
    VersionDiff,
)


# ---------------------------------------------------------------------------
# Severity / category ranking (pure lookup helpers, §4.9)
# ---------------------------------------------------------------------------

_SEVERITY_RANK: dict[FindingSeverity, int] = {
    FindingSeverity.CRITICAL: 0,
    FindingSeverity.WARNING: 1,
    FindingSeverity.INFO: 2,
}

_CATEGORY_RANK: dict[str, int] = {
    "failure_breakdown": 0,
    "pass_rate": 1,
    "metric": 2,
    "difficulty": 3,
    "category": 4,
    "case": 5,
}

# Difficulty tiers — Hard/Expert get 50% threshold boost (§9.2).
_HARD_DIFFICULTIES = frozenset({"Hard", "Expert"})


def _severity_rank(severity: FindingSeverity) -> int:
    """CRITICAL=0, WARNING=1, INFO=2."""
    return _SEVERITY_RANK.get(severity, 2)


def _category_rank(category: str) -> int:
    """failure_breakdown=0, pass_rate=1, metric=2, difficulty=3, category=4, case=5."""
    return _CATEGORY_RANK.get(category, 6)


# ---------------------------------------------------------------------------
# Finding factory (§4.7)
# ---------------------------------------------------------------------------


def _make_finding(
    counter: List[int],
    *,
    severity: FindingSeverity,
    direction: DeltaDirection,
    category: str,
    title: str,
    description: str,
    evidence: dict,
    related_case_ids: Optional[List[str]] = None,
) -> RegressionFinding:
    """Create a ``RegressionFinding`` with a sequential ID.

    Increments ``counter[0]`` and assigns ``finding_id = f"F-{n:03d}"``.
    The counter is a single-element ``list[int]`` so all helpers can
    mutate it (Python ``int`` is immutable, ``list`` is mutable).

    If ``related_case_ids`` is ``None``, defaults to a new empty list.
    A defensive copy is made so callers cannot accidentally alias the
    finding's list.
    """
    counter[0] += 1
    finding_id = f"F-{counter[0]:03d}"
    ids = list(related_case_ids) if related_case_ids else []
    return RegressionFinding(
        finding_id=finding_id,
        severity=severity,
        direction=direction,
        category=category,
        title=title,
        description=description,
        evidence=dict(evidence),
        related_case_ids=ids,
    )


# ---------------------------------------------------------------------------
# Sort (§4.8)
# ---------------------------------------------------------------------------


def _sort_findings(
    findings: List[RegressionFinding],
) -> List[RegressionFinding]:
    """Sort by ``(severity_rank, category_rank, finding_id)``.

    Severity ascending (CRITICAL → WARNING → INFO), category ascending
    (failure_breakdown → pass_rate → metric → difficulty → category →
    case), then finding_id ascending (stable within a severity+category
    group).
    """
    return sorted(
        findings,
        key=lambda f: (
            _severity_rank(f.severity),
            _category_rank(f.category),
            f.finding_id,
        ),
    )


# ---------------------------------------------------------------------------
# Public API (§3)
# ---------------------------------------------------------------------------


def analyze_diff(
    diff: VersionDiff,
    config: RegressionConfig,
) -> List[RegressionFinding]:
    """Interpret a ``VersionDiff`` and produce actionable findings.

    Applies configurable severity thresholds from ``config`` to
    classify each meaningful delta as CRITICAL, WARNING, or INFO.
    Returns findings sorted by severity (CRITICAL first, then
    WARNING, then INFO), with category as a secondary sort key.

    Args:
        diff: The complete pairwise comparison from ``compare_runs``.
        config: Threshold configuration controlling severity
            classification.

    Returns:
        List of ``RegressionFinding`` objects sorted by severity
        (CRITICAL → WARNING → INFO). Empty list when no deltas cross
        any threshold.
    """
    counter: List[int] = [0]

    findings: List[RegressionFinding] = []
    findings.extend(_analyze_metric_regressions(diff, config, counter))
    findings.extend(_analyze_pass_rate_regression(diff, config, counter))
    findings.extend(_analyze_case_regressions(diff, config, counter))
    findings.extend(_analyze_category_regressions(diff, config, counter))
    findings.extend(_analyze_difficulty_regressions(diff, config, counter))
    findings.extend(_analyze_failure_breakdown(diff, config, counter))

    return _sort_findings(findings)


# ---------------------------------------------------------------------------
# Metric regressions (§4.1)
# ---------------------------------------------------------------------------


def _analyze_metric_regressions(
    diff: VersionDiff,
    config: RegressionConfig,
    counter: List[int],
) -> List[RegressionFinding]:
    """Per-metric mean score deltas → findings (§4.1, §6.1)."""
    findings: List[RegressionFinding] = []
    critical = config.quality_critical_threshold

    for md in diff.metric_deltas:
        if md.direction in (DeltaDirection.UNCHANGED, DeltaDirection.NOT_COMPARABLE):
            continue

        threshold = config.per_metric_thresholds.get(
            md.metric_name, config.quality_regression_threshold
        )
        abs_delta = abs(md.mean_delta)

        severity: Optional[FindingSeverity] = None
        if md.direction == DeltaDirection.REGRESSED:
            if abs_delta >= critical:
                severity = FindingSeverity.CRITICAL
            elif abs_delta >= threshold:
                severity = FindingSeverity.WARNING
            else:
                continue  # below warning threshold
        elif md.direction == DeltaDirection.IMPROVED:
            if abs_delta >= threshold:
                severity = FindingSeverity.INFO
            else:
                continue
        else:
            continue  # defensive — should not reach here

        metric_kind = "Quality" if md.category == "quality" else "Diagnostic"
        abs_delta_str = f"{abs_delta:.2f}"
        a_str = f"{md.mean_a:.2f}"
        b_str = f"{md.mean_b:.2f}"

        if severity == FindingSeverity.CRITICAL:
            title = (
                f"{md.metric_name} critically regressed by "
                f"{abs_delta_str} ({a_str} → {b_str})"
            )
        elif severity == FindingSeverity.WARNING:
            title = (
                f"{md.metric_name} regressed by "
                f"{abs_delta_str} ({a_str} → {b_str})"
            )
        else:  # INFO + IMPROVED
            title = (
                f"{md.metric_name} improved by "
                f"{abs_delta_str} ({a_str} → {b_str})"
            )

        # Description
        description = (
            f"{metric_kind.lower()} metric '{md.metric_name}' "
            f"changed mean score from {a_str} to {b_str} "
            f"(delta {md.mean_delta:+.2f})."
        )
        if abs(md.pass_rate_delta) > 0:
            description += (
                f" Metric pass rate changed from "
                f"{md.pass_rate_a:.0%} to {md.pass_rate_b:.0%} "
                f"(delta {md.pass_rate_delta:+.0%})."
            )

        evidence = {
            "metric_name": md.metric_name,
            "metric_category": md.category,
            "mean_a": md.mean_a,
            "mean_b": md.mean_b,
            "mean_delta": md.mean_delta,
            "pass_rate_a": md.pass_rate_a,
            "pass_rate_b": md.pass_rate_b,
            "pass_rate_delta": md.pass_rate_delta,
            "threshold_applied": threshold,
            "critical_threshold": critical,
        }

        findings.append(
            _make_finding(
                counter,
                severity=severity,
                direction=md.direction,
                category="metric",
                title=title,
                description=description,
                evidence=evidence,
            )
        )

    return findings


# ---------------------------------------------------------------------------
# Pass-rate regression (§4.2)
# ---------------------------------------------------------------------------


def _analyze_pass_rate_regression(
    diff: VersionDiff,
    config: RegressionConfig,
    counter: List[int],
) -> List[RegressionFinding]:
    """Overall pass-rate change → at most one finding (§4.2, §6.2)."""
    delta = diff.overall_pass_rate_delta
    if delta == 0:
        return []

    abs_delta = abs(delta)
    rate_a = diff.overall_pass_rate_a
    rate_b = diff.overall_pass_rate_b

    severity: Optional[FindingSeverity] = None
    direction: DeltaDirection
    if delta < 0:  # pass rate dropped
        direction = DeltaDirection.REGRESSED
        if abs_delta >= config.pass_rate_critical_threshold:
            severity = FindingSeverity.CRITICAL
        elif abs_delta >= config.pass_rate_warning_threshold:
            severity = FindingSeverity.WARNING
        else:
            return []
    else:  # delta > 0 — improvement
        direction = DeltaDirection.IMPROVED
        if abs_delta >= config.pass_rate_warning_threshold:
            severity = FindingSeverity.INFO
        else:
            return []

    if severity == FindingSeverity.CRITICAL:
        title = (
            f"Overall pass rate critically dropped by {abs_delta:.0%} "
            f"({rate_a:.0%} → {rate_b:.0%})"
        )
    elif severity == FindingSeverity.WARNING:
        title = (
            f"Overall pass rate dropped by {abs_delta:.0%} "
            f"({rate_a:.0%} → {rate_b:.0%})"
        )
    else:  # INFO + IMPROVED
        title = (
            f"Overall pass rate improved by {delta:.0%} "
            f"({rate_a:.0%} → {rate_b:.0%})"
        )

    description = (
        f"Overall pass rate changed from {rate_a:.0%} to {rate_b:.0%} "
        f"(delta {delta:+.0%})."
    )

    evidence = {
        "overall_pass_rate_a": diff.overall_pass_rate_a,
        "overall_pass_rate_b": diff.overall_pass_rate_b,
        "overall_pass_rate_delta": diff.overall_pass_rate_delta,
        "warning_threshold": config.pass_rate_warning_threshold,
        "critical_threshold": config.pass_rate_critical_threshold,
    }

    return [
        _make_finding(
            counter,
            severity=severity,
            direction=direction,
            category="pass_rate",
            title=title,
            description=description,
            evidence=evidence,
        )
    ]


# ---------------------------------------------------------------------------
# Case regressions (§4.3)
# ---------------------------------------------------------------------------


def _classify_case_delta(cd: CaseDelta) -> Optional[tuple[DeltaDirection, FindingSeverity, str]]:
    """Classify a ``CaseDelta`` into (direction, severity, sub_kind).

    ``sub_kind`` is one of:
        - ``"regression"``    — pass → fail
        - ``"improvement"``   — fail → pass
        - ``"persistent"``    — fail → fail
        - ``"unscored"``      — None → status or status → None
        - ``"only_in_a"``     — case only in baseline
        - ``"only_in_b"``     — case only in current

    Returns ``None`` when no finding should be produced.
    """
    if cd.direction == DeltaDirection.NOT_COMPARABLE:
        # Only-in-A or only-in-B (comparator sets notable=True for these).
        if cd.passed_a is not None and cd.passed_b is None:
            return (DeltaDirection.NOT_COMPARABLE, FindingSeverity.INFO, "only_in_a")
        if cd.passed_b is not None and cd.passed_a is None:
            return (DeltaDirection.NOT_COMPARABLE, FindingSeverity.INFO, "only_in_b")
        # Defensive: NOT_COMPARABLE without clear asymmetry — pick by quality.
        if cd.quality_score_a is not None and cd.quality_score_b is None:
            return (DeltaDirection.NOT_COMPARABLE, FindingSeverity.INFO, "only_in_a")
        if cd.quality_score_b is not None and cd.quality_score_a is None:
            return (DeltaDirection.NOT_COMPARABLE, FindingSeverity.INFO, "only_in_b")
        return None

    passed_a = cd.passed_a
    passed_b = cd.passed_b

    # Pass-status change dominates.
    if passed_a is True and passed_b is False:
        if cd.difficulty in _HARD_DIFFICULTIES:
            return (DeltaDirection.REGRESSED, FindingSeverity.CRITICAL, "regression")
        return (DeltaDirection.REGRESSED, FindingSeverity.WARNING, "regression")
    if passed_a is False and passed_b is True:
        return (DeltaDirection.IMPROVED, FindingSeverity.INFO, "improvement")
    if passed_a is False and passed_b is False:
        # Persistent failure
        return (DeltaDirection.UNCHANGED, FindingSeverity.INFO, "persistent")

    # Unscored → scored (or scored → unscored)
    if passed_a is None and passed_b is not None:
        direction = (
            DeltaDirection.IMPROVED if passed_b else DeltaDirection.REGRESSED
        )
        return (direction, FindingSeverity.WARNING, "unscored")
    if passed_a is not None and passed_b is None:
        direction = (
            DeltaDirection.IMPROVED if not passed_a else DeltaDirection.REGRESSED
        )
        return (direction, FindingSeverity.WARNING, "unscored")

    # Same pass status — would have been caught by notable filter or
    # per-quality-delta logic. With notable=True but no pass-status
    # change, treat as a notable quality-only delta (WARNING).
    if cd.quality_delta is not None and cd.quality_delta > 0:
        return (DeltaDirection.IMPROVED, FindingSeverity.WARNING, "unscored")
    if cd.quality_delta is not None and cd.quality_delta < 0:
        return (DeltaDirection.REGRESSED, FindingSeverity.WARNING, "unscored")
    return None


def _build_case_title(cd: CaseDelta, sub_kind: str) -> str:
    difficulty = cd.difficulty
    case_id = cd.case_id
    if sub_kind == "regression":
        return f"Case {case_id} ({difficulty}) regressed from pass to fail"
    if sub_kind == "improvement":
        return f"Case {case_id} ({difficulty}) improved from fail to pass"
    if sub_kind == "persistent":
        return (
            f"Persistent failure: {case_id} ({difficulty}) — "
            f"failed in both runs"
        )
    if sub_kind == "only_in_a":
        return (
            f"Case {case_id} ({difficulty}) removed — "
            f"present only in baseline"
        )
    if sub_kind == "only_in_b":
        return (
            f"Case {case_id} ({difficulty}) added — "
            f"present only in current"
        )
    # unscored
    return f"Case {case_id} ({difficulty}) notable quality delta"


def _build_case_description(cd: CaseDelta, sub_kind: str) -> str:
    case_id = cd.case_id
    if sub_kind == "regression":
        return (
            f"Case '{case_id}' (difficulty '{cd.difficulty}', "
            f"category '{cd.category}') regressed from passing to "
            f"failing. Quality score changed from "
            f"{_fmt_opt_float(cd.quality_score_a)} to "
            f"{_fmt_opt_float(cd.quality_score_b)}."
        )
    if sub_kind == "improvement":
        return (
            f"Case '{case_id}' (difficulty '{cd.difficulty}', "
            f"category '{cd.category}') improved from failing to "
            f"passing. Quality score changed from "
            f"{_fmt_opt_float(cd.quality_score_a)} to "
            f"{_fmt_opt_float(cd.quality_score_b)}."
        )
    if sub_kind == "persistent":
        return (
            f"Case '{case_id}' (difficulty '{cd.difficulty}', "
            f"category '{cd.category}') failed in both runs — "
            f"persistent failure. Quality: "
            f"{_fmt_opt_float(cd.quality_score_a)} → "
            f"{_fmt_opt_float(cd.quality_score_b)}."
        )
    if sub_kind == "only_in_a":
        return (
            f"Case '{case_id}' (difficulty '{cd.difficulty}') was "
            f"present in baseline but absent in current run."
        )
    if sub_kind == "only_in_b":
        return (
            f"Case '{case_id}' (difficulty '{cd.difficulty}') is "
            f"new in the current run (absent from baseline)."
        )
    # unscored
    return (
        f"Case '{case_id}' (difficulty '{cd.difficulty}') had a "
        f"notable quality delta "
        f"({_fmt_opt_float(cd.quality_score_a)} → "
        f"{_fmt_opt_float(cd.quality_score_b)})."
    )


def _fmt_opt_float(value: Optional[float]) -> str:
    if value is None:
        return "N/A"
    return f"{value:.2f}"


def _analyze_case_regressions(
    diff: VersionDiff,
    config: RegressionConfig,
    counter: List[int],
) -> List[RegressionFinding]:
    """Per-case findings with truncation (§4.3, §6.3)."""
    raw_findings: List[RegressionFinding] = []

    for cd in diff.case_deltas:
        if not cd.notable:
            continue

        classified = _classify_case_delta(cd)
        if classified is None:
            continue
        direction, severity, sub_kind = classified

        title = _build_case_title(cd, sub_kind)
        description = _build_case_description(cd, sub_kind)
        evidence = {
            "case_id": cd.case_id,
            "category": cd.category,
            "difficulty": cd.difficulty,
            "quality_score_a": cd.quality_score_a,
            "quality_score_b": cd.quality_score_b,
            "quality_delta": cd.quality_delta,
            "diagnostic_ok_a": cd.diagnostic_ok_a,
            "diagnostic_ok_b": cd.diagnostic_ok_b,
            "passed_a": cd.passed_a,
            "passed_b": cd.passed_b,
            "per_metric_deltas": dict(cd.per_metric_deltas),
        }

        raw_findings.append(
            _make_finding(
                counter,
                severity=severity,
                direction=direction,
                category="case",
                title=title,
                description=description,
                evidence=evidence,
                related_case_ids=[cd.case_id],
            )
        )

    # Truncation (§4.3). Defensive: 0 → 1 (§10 edge case 5).
    max_findings = config.max_case_findings if config.max_case_findings >= 1 else 1

    if len(raw_findings) <= max_findings:
        return raw_findings

    # Sort: CRITICAL first, then WARNING, then INFO. Within each
    # severity, by abs(quality_delta) descending (None → 0).
    raw_findings.sort(
        key=lambda f: (
            _severity_rank(f.severity),
            -abs(f.evidence.get("quality_delta") or 0.0),
        )
    )
    truncated_count = len(raw_findings) - max_findings
    kept = raw_findings[:max_findings]

    summary_title = (
        f"{truncated_count} additional case-level changes not shown "
        f"(limit: {max_findings})"
    )
    summary_description = (
        f"{truncated_count} case findings were omitted to respect the "
        f"max_case_findings limit of {max_findings}. The most severe "
        f"findings are retained; consult the full VersionDiff for "
        f"omitted cases."
    )
    summary_evidence = {
        "truncated_count": truncated_count,
        "max_case_findings": max_findings,
    }
    summary = _make_finding(
        counter,
        severity=FindingSeverity.INFO,
        direction=DeltaDirection.UNCHANGED,
        category="case",
        title=summary_title,
        description=summary_description,
        evidence=summary_evidence,
    )
    kept.append(summary)
    return kept


# ---------------------------------------------------------------------------
# Category regressions (§4.4)
# ---------------------------------------------------------------------------


def _analyze_category_regressions(
    diff: VersionDiff,
    config: RegressionConfig,
    counter: List[int],
) -> List[RegressionFinding]:
    """Per-category aggregate findings (§4.4, §6.4, §10 edge case 21)."""
    findings: List[RegressionFinding] = []
    quality_threshold = config.quality_regression_threshold
    pass_rate_threshold = config.pass_rate_warning_threshold

    for cd in diff.category_deltas:
        if cd.direction in (DeltaDirection.NOT_COMPARABLE, DeltaDirection.UNCHANGED):
            continue

        quality_drop = -cd.quality_mean_delta  # positive when quality decreased
        pass_rate_drop = -cd.pass_rate_delta  # positive when pass rate decreased
        abs_quality_delta = abs(cd.quality_mean_delta)

        quality_trigger_reg = (
            cd.direction == DeltaDirection.REGRESSED
            and quality_drop >= quality_threshold
        )
        pass_rate_trigger_reg = pass_rate_drop >= pass_rate_threshold
        quality_trigger_imp = (
            cd.direction == DeltaDirection.IMPROVED
            and abs_quality_delta >= quality_threshold
        )

        if cd.direction == DeltaDirection.REGRESSED:
            if not (quality_trigger_reg or pass_rate_trigger_reg):
                continue
            # Build one WARNING finding (combined title when both trigger).
            if quality_trigger_reg and pass_rate_trigger_reg:
                title = (
                    f"Category '{cd.category}' quality dropped by "
                    f"{quality_drop:.2f} ({cd.quality_mean_a:.2f} → "
                    f"{cd.quality_mean_b:.2f}) and pass rate dropped by "
                    f"{pass_rate_drop:.0%} ({cd.pass_rate_a:.0%} → "
                    f"{cd.pass_rate_b:.0%})"
                )
            elif quality_trigger_reg:
                title = (
                    f"Category '{cd.category}' quality dropped by "
                    f"{quality_drop:.2f} ({cd.quality_mean_a:.2f} → "
                    f"{cd.quality_mean_b:.2f})"
                )
            else:  # pass_rate_trigger_reg only
                title = (
                    f"Category '{cd.category}' pass rate dropped by "
                    f"{pass_rate_drop:.0%} ({cd.pass_rate_a:.0%} → "
                    f"{cd.pass_rate_b:.0%})"
                )
            description = (
                f"Category '{cd.category}' regressed across "
                f"{cd.common_count} common cases."
            )
            evidence = _build_category_evidence(cd, quality_threshold, pass_rate_threshold)
            findings.append(
                _make_finding(
                    counter,
                    severity=FindingSeverity.WARNING,
                    direction=DeltaDirection.REGRESSED,
                    category="category",
                    title=title,
                    description=description,
                    evidence=evidence,
                )
            )
        elif cd.direction == DeltaDirection.IMPROVED:
            # Edge case 21: split into INFO (quality) + WARNING (pass rate).
            if quality_trigger_imp:
                title = (
                    f"Category '{cd.category}' quality improved by "
                    f"{cd.quality_mean_delta:.2f} ({cd.quality_mean_a:.2f} → "
                    f"{cd.quality_mean_b:.2f})"
                )
                description = (
                    f"Category '{cd.category}' improved across "
                    f"{cd.common_count} common cases."
                )
                evidence = _build_category_evidence(cd, quality_threshold, pass_rate_threshold)
                findings.append(
                    _make_finding(
                        counter,
                        severity=FindingSeverity.INFO,
                        direction=DeltaDirection.IMPROVED,
                        category="category",
                        title=title,
                        description=description,
                        evidence=evidence,
                    )
                )
            if pass_rate_trigger_reg:
                title = (
                    f"Category '{cd.category}' pass rate dropped by "
                    f"{pass_rate_drop:.0%} ({cd.pass_rate_a:.0%} → "
                    f"{cd.pass_rate_b:.0%})"
                )
                description = (
                    f"Category '{cd.category}' saw a pass-rate drop "
                    f"despite overall improvement signal."
                )
                evidence = _build_category_evidence(cd, quality_threshold, pass_rate_threshold)
                findings.append(
                    _make_finding(
                        counter,
                        severity=FindingSeverity.WARNING,
                        direction=DeltaDirection.REGRESSED,
                        category="category",
                        title=title,
                        description=description,
                        evidence=evidence,
                    )
                )

    return findings


def _build_category_evidence(
    cd: CategoryDelta,
    quality_threshold: float,
    pass_rate_threshold: float,
) -> dict:
    return {
        "category": cd.category,
        "count_a": cd.count_a,
        "count_b": cd.count_b,
        "common_count": cd.common_count,
        "quality_mean_a": cd.quality_mean_a,
        "quality_mean_b": cd.quality_mean_b,
        "quality_mean_delta": cd.quality_mean_delta,
        "pass_rate_a": cd.pass_rate_a,
        "pass_rate_b": cd.pass_rate_b,
        "pass_rate_delta": cd.pass_rate_delta,
        "diagnostic_pass_rate_a": cd.diagnostic_pass_rate_a,
        "diagnostic_pass_rate_b": cd.diagnostic_pass_rate_b,
        "diagnostic_pass_rate_delta": cd.diagnostic_pass_rate_delta,
        "quality_threshold": quality_threshold,
        "pass_rate_threshold": pass_rate_threshold,
    }


# ---------------------------------------------------------------------------
# Difficulty regressions (§4.5)
# ---------------------------------------------------------------------------


def _analyze_difficulty_regressions(
    diff: VersionDiff,
    config: RegressionConfig,
    counter: List[int],
) -> List[RegressionFinding]:
    """Per-difficulty findings with Hard/Expert 50% boost (§4.5, §6.5, §9)."""
    findings: List[RegressionFinding] = []
    quality_threshold = config.quality_regression_threshold
    pass_rate_warn = config.pass_rate_warning_threshold
    pass_rate_crit = config.pass_rate_critical_threshold

    for dd in diff.difficulty_deltas:
        if dd.direction in (DeltaDirection.NOT_COMPARABLE, DeltaDirection.UNCHANGED):
            continue

        is_hard = dd.difficulty in _HARD_DIFFICULTIES
        quality_drop = -dd.quality_mean_delta
        pass_rate_drop = -dd.pass_rate_delta
        quality_gain = dd.quality_mean_delta

        if dd.direction == DeltaDirection.IMPROVED:
            if quality_gain < quality_threshold:
                continue
            severity = FindingSeverity.INFO
            direction = DeltaDirection.IMPROVED
            triggered_quality = True
            triggered_pass_rate = False
        elif dd.direction == DeltaDirection.REGRESSED:
            triggered_quality = (
                (quality_drop >= quality_threshold)
                if not is_hard
                else (quality_drop >= quality_threshold * 0.5)
            )
            triggered_pass_rate = pass_rate_drop >= pass_rate_warn

            if not (triggered_quality or triggered_pass_rate):
                continue

            # Escalate severity.
            if is_hard:
                if (
                    quality_drop >= quality_threshold
                    or pass_rate_drop >= pass_rate_crit
                ):
                    severity = FindingSeverity.CRITICAL
                else:
                    severity = FindingSeverity.WARNING
            else:
                severity = FindingSeverity.WARNING
            direction = DeltaDirection.REGRESSED
        else:
            continue

        # Build title — combined when both quality and pass rate trigger.
        if severity == FindingSeverity.INFO:
            title = (
                f"{dd.difficulty} cases improved — quality gained "
                f"{quality_gain:.2f} ({dd.quality_mean_a:.2f} → "
                f"{dd.quality_mean_b:.2f})"
            )
        elif triggered_quality and triggered_pass_rate:
            # Combined title regardless of CRITICAL/WARNING (§4.5 step 6).
            title = (
                f"{dd.difficulty} cases regressed — quality "
                f"-{quality_drop:.2f}, pass rate -{pass_rate_drop:.0%}"
            )
            if severity == FindingSeverity.CRITICAL:
                title = f"{dd.difficulty} cases critically regressed — " + title.split(" — ", 1)[1]
        elif triggered_quality:
            if severity == FindingSeverity.CRITICAL:
                title = (
                    f"{dd.difficulty} cases critically regressed — "
                    f"quality dropped by {quality_drop:.2f} "
                    f"({dd.quality_mean_a:.2f} → {dd.quality_mean_b:.2f})"
                )
            else:
                title = (
                    f"{dd.difficulty} cases regressed — quality dropped "
                    f"by {quality_drop:.2f} ({dd.quality_mean_a:.2f} → "
                    f"{dd.quality_mean_b:.2f})"
                )
        else:  # triggered_pass_rate only
            if severity == FindingSeverity.CRITICAL:
                title = (
                    f"{dd.difficulty} cases critically regressed — "
                    f"pass rate dropped by {pass_rate_drop:.0%} "
                    f"({dd.pass_rate_a:.0%} → {dd.pass_rate_b:.0%})"
                )
            else:
                title = (
                    f"{dd.difficulty} cases regressed — pass rate dropped "
                    f"by {pass_rate_drop:.0%} ({dd.pass_rate_a:.0%} → "
                    f"{dd.pass_rate_b:.0%})"
                )

        description = (
            f"Difficulty tier '{dd.difficulty}' "
            f"({'hard' if is_hard else 'easy'}) regressed across "
            f"{dd.common_count} common cases."
        )
        if triggered_pass_rate:
            description += (
                f" Pass rate: {dd.pass_rate_a:.0%} → {dd.pass_rate_b:.0%}."
            )
        if triggered_quality:
            description += (
                f" Quality: {dd.quality_mean_a:.2f} → "
                f"{dd.quality_mean_b:.2f}."
            )

        evidence = _build_difficulty_evidence(dd)
        findings.append(
            _make_finding(
                counter,
                severity=severity,
                direction=direction,
                category="difficulty",
                title=title,
                description=description,
                evidence=evidence,
            )
        )

    return findings


def _build_difficulty_evidence(dd: DifficultyDelta) -> dict:
    return {
        "difficulty": dd.difficulty,
        "count_a": dd.count_a,
        "count_b": dd.count_b,
        "common_count": dd.common_count,
        "quality_mean_a": dd.quality_mean_a,
        "quality_mean_b": dd.quality_mean_b,
        "quality_mean_delta": dd.quality_mean_delta,
        "pass_rate_a": dd.pass_rate_a,
        "pass_rate_b": dd.pass_rate_b,
        "pass_rate_delta": dd.pass_rate_delta,
        "direction": dd.direction.value,
    }


# ---------------------------------------------------------------------------
# Failure breakdown (§4.6)
# ---------------------------------------------------------------------------


def _analyze_failure_breakdown(
    diff: VersionDiff,
    _config: RegressionConfig,
    counter: List[int],
) -> List[RegressionFinding]:
    """Increases in failure distribution → findings (§4.6, §6.6).

    ``_config`` is accepted for signature consistency but thresholds
    are fixed for failure-breakdown findings.
    """
    findings: List[RegressionFinding] = []
    fbd: FailureBreakdownDelta = diff.failure_breakdown_delta

    # API error increase → CRITICAL
    if fbd.api_error_delta > 0:
        title = (
            f"API errors increased by {fbd.api_error_delta} "
            f"({fbd.api_error_a} → {fbd.api_error_b})"
        )
        description = (
            f"API-errored cases rose from {fbd.api_error_a} to "
            f"{fbd.api_error_b} (delta {fbd.api_error_delta:+d})."
        )
        evidence = {
            "failure_type": "api_error",
            "count_a": fbd.api_error_a,
            "count_b": fbd.api_error_b,
            "delta": fbd.api_error_delta,
        }
        findings.append(
            _make_finding(
                counter,
                severity=FindingSeverity.CRITICAL,
                direction=DeltaDirection.REGRESSED,
                category="failure_breakdown",
                title=title,
                description=description,
                evidence=evidence,
            )
        )

    # Diagnostic misalignment increase >= 5 → WARNING
    if fbd.diagnostic_misaligned_delta >= 5:
        title = (
            f"Diagnostic misalignment increased by "
            f"{fbd.diagnostic_misaligned_delta} "
            f"({fbd.diagnostic_misaligned_a} → "
            f"{fbd.diagnostic_misaligned_b})"
        )
        description = (
            f"Diagnostic-misaligned cases rose from "
            f"{fbd.diagnostic_misaligned_a} to "
            f"{fbd.diagnostic_misaligned_b} "
            f"(delta {fbd.diagnostic_misaligned_delta:+d})."
        )
        evidence = {
            "failure_type": "diagnostic_misaligned",
            "count_a": fbd.diagnostic_misaligned_a,
            "count_b": fbd.diagnostic_misaligned_b,
            "delta": fbd.diagnostic_misaligned_delta,
        }
        findings.append(
            _make_finding(
                counter,
                severity=FindingSeverity.WARNING,
                direction=DeltaDirection.REGRESSED,
                category="failure_breakdown",
                title=title,
                description=description,
                evidence=evidence,
            )
        )

    # Quality-below-threshold increase → WARNING
    if fbd.quality_below_threshold_delta > 0:
        title = (
            f"Cases below quality threshold increased by "
            f"{fbd.quality_below_threshold_delta} "
            f"({fbd.quality_below_threshold_a} → "
            f"{fbd.quality_below_threshold_b})"
        )
        description = (
            f"Cases scoring below the quality threshold rose from "
            f"{fbd.quality_below_threshold_a} to "
            f"{fbd.quality_below_threshold_b} "
            f"(delta {fbd.quality_below_threshold_delta:+d})."
        )
        evidence = {
            "failure_type": "quality_below_threshold",
            "count_a": fbd.quality_below_threshold_a,
            "count_b": fbd.quality_below_threshold_b,
            "delta": fbd.quality_below_threshold_delta,
        }
        findings.append(
            _make_finding(
                counter,
                severity=FindingSeverity.WARNING,
                direction=DeltaDirection.REGRESSED,
                category="failure_breakdown",
                title=title,
                description=description,
                evidence=evidence,
            )
        )

    # Per-metric failure increase → one WARNING per metric.
    # FailureBreakdownDelta stores only the delta (B - A); raw counts
    # are not recoverable without the original RunReport (§13.6).
    if fbd.metric_failures_delta:
        for metric_name in sorted(fbd.metric_failures_delta.keys()):
            delta = fbd.metric_failures_delta[metric_name]
            if delta <= 0:
                continue
            title = f"Metric '{metric_name}' failures increased by {delta}"
            description = (
                f"Metric '{metric_name}' failure count increased by "
                f"{delta} (B - A). Raw per-run counts are not available "
                f"in the delta model."
            )
            evidence = {
                "failure_type": "metric_failure",
                "metric_name": metric_name,
                "delta": delta,
            }
            findings.append(
                _make_finding(
                    counter,
                    severity=FindingSeverity.WARNING,
                    direction=DeltaDirection.REGRESSED,
                    category="failure_breakdown",
                    title=title,
                    description=description,
                    evidence=evidence,
                )
            )

    return findings
