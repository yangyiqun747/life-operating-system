# Phase 3.0 — Regression Compatibility Contract

> **Version:** 1.0
>
> **Status:** Design (no implementation)
>
> **Date:** 2026-07-14
>
> **Purpose:** Define the complete compatibility policy that determines whether two `RunReport` objects can be meaningfully compared. This document is the foundation of the Regression subsystem.
>
> **Scope:** Design only. No code. No file modifications.

---

## 1. Comparison Preconditions

### 1.1 What "Comparable" Means

Two `RunReport` objects are **comparable** when a difference in their scores can be attributed to a change in Hope's behavior, not to a change in what was measured or how it was measured.

Three outcomes exist for each compatibility check:

| Outcome | Meaning | Comparison proceeds? |
|---|---|---|
| **Hard Failure** | The reports measure fundamentally different things. Any comparison would be misleading. | **No.** Comparison is forbidden. |
| **Soft Warning** | The reports are comparable but with caveats. Differences may be partially attributable to configuration changes, not only to Hope behavior. | **Yes, with warnings.** Every regression finding carries the warning context. |
| **Ignored** | The field varies by nature (timestamp, run_id) or does not affect scoring. | **Yes, silently.** |

### 1.2 Field-by-Field Analysis

#### 1.2.1 `run_id`

| Aspect | Value |
|---|---|
| **Category** | Ignored |
| **Reasoning** | Every run produces a unique identifier. This is always different by design. |

#### 1.2.2 `timestamp`

| Aspect | Value |
|---|---|
| **Category** | Ignored |
| **Reasoning** | Every run occurs at a different time. Timestamps are metadata, not measurement. |

#### 1.2.3 `dataset_path`

| Aspect | Value |
|---|---|
| **Category** | Ignored when `benchmark_name` is set; Soft Warning when both runs use raw datasets |
| **Reasoning** | When running against a benchmark, `dataset_path` is irrelevant — the benchmark is the authoritative source. When running against raw datasets, different paths may indicate different datasets, which would invalidate comparison — but we cannot verify this without content hashing, so we warn. |

#### 1.2.4 `benchmark_name`

| Aspect | Value |
|---|---|
| **Category** | Hard Failure |
| **Reasoning** | Different benchmarks test different things. Comparing scores from different benchmarks is meaningless — one benchmark may be intrinsically harder than another. The `benchmark_name` is the namespace for comparison. |

**Rule:** `report_a.benchmark_name == report_b.benchmark_name` is required. Both must be non-`None`.

**Special case:** Both reports have `benchmark_name == None` (raw dataset runs). See §1.2.5.

#### 1.2.5 `benchmark_version`

| Aspect | Value |
|---|---|
| **Category** | Depends on comparison mode (see §1.3) |
| **Reasoning** | Within the same benchmark version, cases are identical — comparison is straightforward. Across benchmark versions, cases may differ (added, removed, modified) — comparison must restrict to common cases. |

**Rule for same-version comparison:** `report_a.benchmark_version == report_b.benchmark_version` → comparison proceeds. If both are `None` (raw dataset runs with no benchmark), comparison proceeds with a Soft Warning about unversioned data.

**Rule for cross-version comparison:** versions may differ. The `is_comparable()` function from `benchmark/version.py` determines whether major versions match. If major versions differ, comparison is a Hard Failure.

#### 1.2.6 `content_hash_verified`

| Aspect | Value |
|---|---|
| **Category** | Hard Failure if either is `False` or `None` |
| **Reasoning** | If content hash verification failed, the benchmark data may have been tampered with or corrupted. Unverified data cannot be trusted for regression analysis. If `None` (raw dataset run), we cannot verify integrity at all. |

**Rule:** Both reports must have `content_hash_verified == True`.

**Relaxation for Phase 3 MVP:** If both reports have `content_hash_verified == None` (raw dataset runs), comparison may proceed with a Hard Warning — the user accepts the risk of unverified data. This allows regression on dataset-based runs during development.

#### 1.2.7 Benchmark Content Hash (within same version)

| Aspect | Value |
|---|---|
| **Category** | Hard Failure |
| **Reasoning** | Within the same benchmark version, the content hash must match. If it doesn't, the benchmark data has been modified between runs — the runs tested different cases. |

**Note:** `RunReport` does not currently store the benchmark content hash directly. It stores `content_hash_verified: bool`. To enforce this check, `RunReport` must also capture `content_hash: str` when running against a benchmark. This is a **prerequisite change** to `RunReport` before Phase 3 implementation.

**Rule:** For same-version comparison, `report_a.content_hash == report_b.content_hash`.

**Cross-version:** Content hashes will differ by design (cases changed). This is expected and not a failure. The regression system must handle partial case overlap.

#### 1.2.8 `cases_total` / `cases_run` / `cases_errored`

| Aspect | Value |
|---|---|
| **Category** | Soft Warning |
| **Reasoning** | Different case counts may indicate different filters were applied (category, difficulty, max_cases). If one run tested 100 cases and another tested 50, aggregate scores are not directly comparable — but per-case comparison on overlapping cases remains valid. |

**Rule:** If `cases_total` differs between runs, emit a Soft Warning. The regression analysis should compare only cases present in both runs.

#### 1.2.9 Metric List — Diagnostic

| Aspect | Value |
|---|---|
| **Category** | Mixed (see sub-rules) |
| **Reasoning** | Diagnostic metrics are reported independently from quality metrics. Adding or removing a diagnostic metric does not affect quality scores. |

**Sub-rules:**

| Situation | Severity | Reasoning |
|---|---|---|
| Same diagnostic metrics in both runs | Ignored | Normal |
| Metric added in run B (present in B, absent in A) | Soft Warning | New metric cannot be compared historically. Comparison excludes this metric. |
| Metric removed in run B (present in A, absent in B) | Soft Warning | Historical metric has no current counterpart. Comparison excludes this metric. |
| Zero common diagnostic metrics | Hard Failure | Nothing to compare. |

#### 1.2.10 Metric List — Quality

| Aspect | Value |
|---|---|
| **Category** | Mixed (see sub-rules) |
| **Reasoning** | Quality metrics form the primary evaluation signal. Changes to the quality metric set directly affect `quality_combined_mean` and overall pass rates. |

**Sub-rules:**

| Situation | Severity | Reasoning |
|---|---|---|
| Same quality metrics in both runs | Ignored | Normal |
| Metric added in run B | Soft Warning | Combined quality scores are not directly comparable — the new metric adds a dimension. Per-metric comparison on common metrics remains valid. |
| Metric removed in run B | Soft Warning | Historical combined score included a dimension no longer measured. |
| Zero common quality metrics | Hard Failure | Nothing to compare. |

#### 1.2.11 `quality_pass_threshold`

| Aspect | Value |
|---|---|
| **Category** | Soft Warning |
| **Reasoning** | The pass threshold determines `cases_passed` / `cases_failed` and `overall_pass_rate`. If thresholds differ, pass/fail comparisons are misleading — but raw scores and aggregates remain comparable. |

**Rule:** If `quality_pass_threshold` differs, emit a Soft Warning. Per-metric mean scores and distributions are unaffected and remain valid. Pass-rate comparisons should be annotated with the threshold difference.

#### 1.2.12 Per-Metric `thresholds`

| Aspect | Value |
|---|---|
| **Category** | Soft Warning per affected metric |
| **Reasoning** | A metric's threshold determines whether individual cases passed or failed that metric. If the warmth threshold changed from 0.5 to 0.6, a case scoring 0.55 would pass in run A but fail in run B — even though the score is identical. |

**Rule:** For each metric where `thresholds[name]` differs between runs, emit a Soft Warning. Score values are still comparable; pass/fail determinations are not. The regression report must distinguish "score regression" from "threshold change."

#### 1.2.13 `dry_run`

| Aspect | Value |
|---|---|
| **Category** | Hard Failure if either run is dry-run |
| **Reasoning** | A dry run produces empty responses with placeholder scores. Comparing a dry run against a real run — or two dry runs — produces meaningless results. |

**Rule:** Both reports must have `dry_run == False`. Dry-run comparison is forbidden.

**Relaxation:** If both runs are dry runs from the same benchmark version with identical configuration, comparison could be allowed for pipeline validation — but this is a development tool, not a regression use case. The default is Hard Failure.

#### 1.2.14 `input_source`

| Aspect | Value |
|---|---|
| **Category** | Ignored (derived from benchmark presence) |
| **Reasoning** | `input_source` is `"benchmark"` when `benchmark_name` is set and `"dataset"` otherwise. It is a derived field — the authoritative check is on `benchmark_name`. |

#### 1.2.15 API Configuration (`api_base_url`, `api_timeout_ms`)

| Aspect | Value |
|---|---|
| **Category** | Not currently captured in `RunReport.metadata` |
| **Reasoning** | API configuration affects execution but not scoring. Different API URLs may indicate different Hope versions — but this is the very thing regression is trying to detect. |

**Current state:** These fields are in `RunnerConfig` but NOT serialized into `RunReport.metadata`. They should be captured for diagnostic context but do not gate comparison.

**Recommendation:** Add `api_base_url` to `RunReport.metadata.runner_config` for traceability. Do not use it as a comparison gate.

### 1.3 Comparison Modes

The compatibility policy distinguishes three comparison modes:

| Mode | Condition | Purpose |
|---|---|---|
| **Same-version** | Same `benchmark_name` + same `benchmark_version` + matching content hash | Detect regressions from configuration changes, prompt changes, or model drift on identical test cases |
| **Cross-version** | Same `benchmark_name` + different `benchmark_version` + compatible major versions | Detect regressions when benchmark cases have changed (added, removed, modified) |
| **Unversioned** | Both `benchmark_name` is `None` (raw dataset runs) | Development-time comparison with reduced guarantees |

Each mode applies the compatibility rules above with different strictness for version-related fields.

### 1.4 Prerequisite: Fields RunReport Must Additionally Capture

Before Phase 3 implementation, `RunReport` must be extended with two fields that are currently absent but required for compatibility validation:

| Field | Type | Currently Present? | Required For |
|---|---|---|---|
| `schema_version` | `str` | ❌ | Schema evolution (§3) |
| `content_hash` | `Optional[str]` | ❌ (only `content_hash_verified: bool` exists) | Same-version hash matching (§1.2.7) |

These are the **only** additions to `RunReport` proposed by this design. They are metadata fields, not behavioral changes. They do not affect the runner pipeline's logic — only what it records.

---

## 2. Compatibility Matrix

### 2.1 Complete Matrix

For every possible mismatch between `report_a` and `report_b`:

| # | Field | Mismatch | Detection | Severity | User-Facing Message | Regression Continues? |
|---|---|---|---|---|---|---|
| 1 | `benchmark_name` | Different values | String comparison | **HARD FAILURE** | "Cannot compare: reports are from different benchmarks ('{a}' vs '{b}')." | **No** |
| 2 | `benchmark_name` | One is None, other is set | Presence check | **HARD FAILURE** | "Cannot compare: one report is benchmark-based, the other is dataset-based." | **No** |
| 3 | `benchmark_name` | Both None | Presence check | SOFT WARNING | "Both reports are from unversioned dataset runs. Content identity cannot be verified." | Yes |
| 4 | `benchmark_version` | Different (same major) | `is_comparable()` | SOFT WARNING | "Comparing across benchmark versions ({a} → {b}). Only common cases will be compared." | Yes (common cases only) |
| 5 | `benchmark_version` | Different (different major) | `is_comparable()` | **HARD FAILURE** | "Cannot compare: benchmark major versions differ ({a} vs {b}). Breaking changes in benchmark." | **No** |
| 6 | `content_hash_verified` | Either is False | Boolean check | **HARD FAILURE** | "Cannot compare: content hash verification failed for report '{run_id}'. Data integrity cannot be guaranteed." | **No** |
| 7 | `content_hash_verified` | Both None | Presence check | HARD WARNING | "Content hash verification unavailable for both reports. Proceeding without integrity guarantee." | Yes (user accepts risk) |
| 8 | `content_hash` | Different (same version) | String comparison | **HARD FAILURE** | "Cannot compare: benchmark content hash mismatch within version {version}. The benchmark data changed between runs." | **No** |
| 9 | `content_hash` | Different (different version) | Expected | Ignored | (No message — expected for cross-version) | Yes |
| 10 | `cases_total` | Different counts | Integer comparison | SOFT WARNING | "Case counts differ ({a} vs {b} total). Aggregates may not be directly comparable. Only {n} common cases will be analyzed." | Yes (common cases only) |
| 11 | `cases_errored` | >0 in either run | Integer comparison | SOFT WARNING | "Run '{run_id}' has {n} errored case(s). Errored cases are excluded from comparison." | Yes (errors excluded) |
| 12 | `dry_run` | Either is True | Boolean check | **HARD FAILURE** | "Cannot compare: run '{run_id}' is a dry run with empty responses." | **No** |
| 13 | `quality_pass_threshold` | Different values | Float comparison | SOFT WARNING | "Quality pass threshold changed ({a} → {b}). Pass/fail rates are not directly comparable. Score values are unaffected." | Yes (scores valid; pass rates annotated) |
| 14 | Diagnostic metrics | Metric present in A only | Set comparison | SOFT WARNING | "Diagnostic metric '{name}' was removed. No historical comparison available." | Yes (metric excluded) |
| 15 | Diagnostic metrics | Metric present in B only | Set comparison | SOFT WARNING | "Diagnostic metric '{name}' is new. No baseline for comparison." | Yes (metric excluded) |
| 16 | Diagnostic metrics | Zero common metrics | Set intersection empty | **HARD FAILURE** | "Cannot compare: no common diagnostic metrics between runs." | **No** |
| 17 | Quality metrics | Metric present in A only | Set comparison | SOFT WARNING | "Quality metric '{name}' was removed. Combined quality scores may differ in composition." | Yes (metric excluded from combined; per-metric valid) |
| 18 | Quality metrics | Metric present in B only | Set comparison | SOFT WARNING | "Quality metric '{name}' is new. Combined quality scores may differ in composition." | Yes (metric excluded from combined; per-metric valid) |
| 19 | Quality metrics | Zero common metrics | Set intersection empty | **HARD FAILURE** | "Cannot compare: no common quality metrics between runs." | **No** |
| 20 | `thresholds[name]` | Different value for metric `name` | Dict comparison per key | SOFT WARNING | "Threshold for '{name}' changed ({a} → {b}). Pass/fail for this metric is not directly comparable. Raw scores are unaffected." | Yes (scores valid; pass annotated) |
| 21 | `schema_version` | Different (compatible) | Version comparison | SOFT WARNING | "Report schema versions differ ({a} vs {b}). Some fields may not be comparable." | Yes (best-effort) |
| 22 | `schema_version` | Different (incompatible) | Version comparison | **HARD FAILURE** | "Cannot compare: report schema version {b} is incompatible with version {a}." | **No** |
| 23 | `dataset_path` | Different (benchmark runs) | N/A | Ignored | (No message — benchmark is authoritative) | Yes |
| 24 | `dataset_path` | Different (unversioned runs) | String comparison | SOFT WARNING | "Reports loaded from different dataset paths. Content identity cannot be verified." | Yes (user accepts risk) |
| 25 | `metadata` keys | Missing expected keys | Key presence check | SOFT WARNING | "Report '{run_id}' is missing metadata key '{key}'. Some compatibility checks could not be performed." | Yes (best-effort) |

### 2.2 Severity Summary

| Severity | Count in Matrix | Typical Cause |
|---|---|---|
| **HARD FAILURE** (comparison forbidden) | 9 | Different benchmark, unverified data, incompatible schemas, dry runs, zero common metrics |
| **HARD WARNING** (proceed with user risk) | 1 | Unversioned runs with no content verification |
| SOFT WARNING (proceed with caveats) | 12 | Configuration drift, metric changes, threshold changes, case count differences |
| Ignored | 3 | run_id, timestamp, dataset_path (benchmark runs) |

---

## 3. Report Schema Versioning

### 3.1 Recommendation: Add `schema_version` to RunReport

`RunReport` currently lacks a schema version field. Without it, any future change to the report structure creates ambiguity: does a field's absence mean "not applicable" or "old format"?

**Proposed field:**

```python
# In RunReport:
schema_version: str = "1.0"
```

Set by the pipeline at report creation time. Bumped when the report schema changes in a way that affects comparability.

### 3.2 Versioning Strategy

Follow `MAJOR.MINOR` (not SemVer — no patch):

| Bump | Trigger | Effect on Compatibility |
|---|---|---|
| **MAJOR** | Fields removed or renamed; semantics of existing fields changed; new required fields added | Incompatible with prior major versions. Cross-major comparison is a Hard Failure. |
| **MINOR** | New optional fields added; new metadata keys; new aggregate structures; new breakdowns | Backward compatible. Older reports missing new fields can still be compared — missing fields are treated as absent, not as errors. |

### 3.3 Backward Compatibility Policy

When comparing `schema_version 1.N` against `1.M` (same major):

1. Identify fields present in the newer version but absent in the older version.
2. Exclude those fields from comparison.
3. Emit a Soft Warning listing excluded fields.
4. Compare only the intersection of available fields.

When comparing `schema_version 1.x` against `2.x` (different major):

1. **Hard Failure.** Comparison is forbidden.
2. A migration tool may be offered to upconvert older reports, but the conversion is lossy and must carry warnings.

### 3.4 Forward Compatibility Policy

A consumer built for `schema_version 1.x` encountering a `2.x` report:

1. **Reject with a clear error message.** "Report schema version 2.0 is not supported by this version of the regression system. Please upgrade."
2. Do NOT attempt best-effort parsing — unknown fields may have different semantics.

### 3.5 Where `schema_version` Lives

The `schema_version` field belongs directly on `RunReport` as a top-level field — not buried in `metadata`. Rationale:

- It is a first-class property of the report, not ancillary metadata.
- It gates the entire compatibility check — extracting it from `metadata` adds unnecessary indirection.
- It mirrors how `benchmark_version` is a top-level field on `Benchmark`.

---

## 4. Validation Flow

### 4.1 Flow Diagram

```
RunReport A                    RunReport B
     │                               │
     └───────────┬───────────────────┘
                 │
                 ▼
     ┌─────────────────────┐
     │  GATE 1: Identity   │
     │  same benchmark?    │
     │  (name + version)   │
     └─────────┬───────────┘
               │
          ┌────┴────┐
          │ PASS    │ FAIL ──────▶ REJECT
          └────┬────┘            (Hard Failure)
               │
               ▼
     ┌─────────────────────┐
     │  GATE 2: Integrity  │
     │  hash verified?     │
     │  not dry-run?       │
     └─────────┬───────────┘
               │
          ┌────┴────┐
          │ PASS    │ FAIL ──────▶ REJECT
          └────┬────┘            (Hard Failure)
               │
               ▼
     ┌─────────────────────┐
     │  GATE 3: Schema     │
     │  compatible         │
     │  schema versions?   │
     └─────────┬───────────┘
               │
          ┌────┴────┐
          │ PASS    │ FAIL ──────▶ REJECT
          └────┬────┘            (Hard Failure)
               │
               ▼
     ┌─────────────────────┐
     │  GATE 4: Metrics    │
     │  common metrics     │
     │  exist in both?     │
     └─────────┬───────────┘
               │
          ┌────┴────┐
          │ PASS    │ FAIL ──────▶ REJECT
          └────┬────┘            (Hard Failure)
               │
               ▼
     ┌─────────────────────────┐
     │  GATE 5: Configuration  │
     │  thresholds, pass       │
     │  threshold, case counts,│
     │  metric list changes    │
     └─────────┬───────────────┘
               │
          ┌────┴────┐
          │ CLEAN   │ ISSUES ──▶ WARNINGS
          └────┬────┘            (Soft Warning)
               │                      │
               └──────────┬───────────┘
                          │
                          ▼
              ┌─────────────────────┐
              │  COMPATIBILITY      │
              │  RESULT             │
              │                     │
              │  status:            │
              │    COMPARABLE       │
              │    COMPARABLE_WITH  │
              │      _WARNINGS      │
              │                     │
              │  warnings: [...]    │
              │  common_metrics: [] │
              │  excluded_metrics:[]│
              │  common_cases: []   │
              └─────────┬───────────┘
                        │
                        ▼
              ┌─────────────────────┐
              │  REGRESSION         │
              │  ANALYSIS           │
              │  (Phase 3.1+)       │
              └─────────────────────┘
```

### 4.2 Gate Descriptions

#### Gate 1: Identity

**Check:** `report_a.benchmark_name == report_b.benchmark_name`

**Rationale:** Everything downstream depends on the reports measuring the same thing. This is the cheapest and most important check — fail fast.

**Special case:** Both `None` → proceed with Hard Warning (unversioned comparison).

**Cross-version:** `benchmark_name` matches but `benchmark_version` differs → check `is_comparable()`. Same major → Soft Warning. Different major → Hard Failure.

#### Gate 2: Integrity

**Check:** `content_hash_verified == True` for both reports AND (if same version) `content_hash` values match.

**Rationale:** Unverified or tampered data produces false regressions that erode trust in the system.

**Special case:** Both reports unversioned (`None`) → proceed with Hard Warning.

#### Gate 3: Schema

**Check:** `schema_version` major versions compatible.

**Rationale:** Different major schema versions mean different report semantics. Reports must speak the same language.

**Implementation note:** If `schema_version` is absent (pre-schema-versioning reports), treat as `"1.0"` for backward compatibility during transition.

#### Gate 4: Metrics

**Check:** The intersection of quality metric names is non-empty AND the intersection of diagnostic metric names is non-empty.

**Rationale:** Zero common metrics means nothing to compare. This is a degenerate case that should never happen in practice but must be guarded.

#### Gate 5: Configuration

**Check:** Compare `quality_pass_threshold`, per-metric `thresholds`, metric lists, and case counts. Every difference produces a Soft Warning.

**Rationale:** Configuration drift is important context for interpreting regression results. A "regression" caused by a threshold change is very different from a "regression" caused by worse scores. The warnings ensure this distinction is preserved in the output.

### 4.3 Gate Ordering Rationale

Gates are ordered from cheapest to most expensive, and from most likely to fail to least likely:

1. **Identity** (string comparison, O(1)) — catches the most common mistake (wrong benchmark)
2. **Integrity** (boolean + string comparison, O(1)) — catches data corruption
3. **Schema** (version comparison, O(1)) — catches format incompatibility
4. **Metrics** (set intersection, O(n)) — catches configuration errors
5. **Configuration** (dict comparison, O(n)) — produces warnings, not rejections

Failing early (Gates 1–3) avoids wasted computation on reports that can never be compared.

---

## 5. Public API

### 5.1 `CompatibilitySeverity`

An enum with three values:

```
CompatibilitySeverity:
    HARD_FAILURE   — comparison is forbidden
    HARD_WARNING   — comparison proceeds but user accepts risk
    SOFT_WARNING   — comparison proceeds with annotated caveats
```

This maps to the three outcomes defined in §1.1, with the addition of `HARD_WARNING` for the unversioned-data case where the system cannot verify integrity but the user may override.

### 5.2 `CompatibilityIssue`

A single issue found during validation:

```
CompatibilityIssue:
    field: str              — which field triggered this issue
    severity: CompatibilitySeverity
    message: str            — user-facing description
    report_a_value: Any     — value in report A (for diagnostics)
    report_b_value: Any     — value in report B (for diagnostics)
```

### 5.3 `CompatibilityResult`

The aggregate output of compatibility validation:

```
CompatibilityResult:
    status: CompatibilityStatus
        COMPARABLE               — all gates passed, no warnings
        COMPARABLE_WITH_WARNINGS — gates passed, warnings present
        REJECTED                 — a Hard Failure gate blocked comparison

    issues: List[CompatibilityIssue]
        All issues found (failures + warnings). Empty for COMPARABLE.

    common_quality_metrics: List[str]
        Quality metric names present in both reports.

    common_diagnostic_metrics: List[str]
        Diagnostic metric names present in both reports.

    excluded_quality_metrics: List[str]
        Quality metrics present in only one report (with direction).

    excluded_diagnostic_metrics: List[str]
        Diagnostic metrics present in only one report (with direction).

    common_case_ids: List[str]
        Case IDs present in both reports (for cross-version comparison).

    case_count_a: int
    case_count_b: int
    common_case_count: int

    comparison_mode: ComparisonMode
        SAME_VERSION | CROSS_VERSION | UNVERSIONED

    report_a_run_id: str
    report_b_run_id: str
```

### 5.4 `CompatibilityValidator`

The entry point for compatibility validation:

```
CompatibilityValidator:
    validate(report_a: RunReport, report_b: RunReport) → CompatibilityResult

    Responsibility:
        Execute the 5-gate validation flow (§4).
        Collect all issues without aborting early (gather maximum
        diagnostic information).
        Determine comparison mode (same-version, cross-version,
        unversioned).
        Compute common metrics and common cases.

    Properties:
        Stateless — a pure function of its inputs.
        Read-only — never modifies the reports.
        Deterministic — same inputs always produce the same result.
```

### 5.5 `ComparisonMode`

```
ComparisonMode:
    SAME_VERSION   — same benchmark_name + same benchmark_version
                     + matching content hash
    CROSS_VERSION  — same benchmark_name + different but compatible
                     benchmark_version
    UNVERSIONED    — both reports lack benchmark linkage
```

### 5.6 Responsibilities Only

These are interface descriptions, not implementations. The validator:

- Does NOT load reports from disk (that is the caller's responsibility).
- Does NOT perform regression analysis (that is a separate component).
- Does NOT modify `RunReport` objects.
- Does NOT access the network or database.
- DOES produce a `CompatibilityResult` that downstream regression analysis consumes.

---

## 6. Extensibility

### 6.1 New Metrics

**Scenario:** A new quality metric `"emotional_understanding"` is added in v2.0 of the evaluation system.

**Behavior:** Reports from v1.x lack this metric. Reports from v2.x include it. The validator detects the metric set difference (Gate 5) and emits a Soft Warning. The metric is added to `excluded_quality_metrics`. Common metrics are compared normally.

**No breaking change.** Existing regression analyses continue to work — the new metric is simply excluded from comparison until both reports carry it.

### 6.2 New Report Fields

**Scenario:** `RunReport` gains a new optional field `model_version: Optional[str]` in schema version 1.1.

**Behavior:** `schema_version` is bumped to `"1.1"` (MINOR — new optional field). Both `"1.0"` and `"1.1"` reports are compatible. The validator detects the schema difference, emits a Soft Warning, and excludes the new field from comparison.

**No breaking change.** Old reports remain comparable.

### 6.3 Deprecated Metrics

**Scenario:** The `"generic_detection"` metric is deprecated and removed from default configuration.

**Behavior:** The metric name is removed from `quality_metrics` in `RunnerConfig`. New runs no longer include `"generic_detection"` scores. Comparison against historical runs that include it produces a Soft Warning ("metric was removed"). Per-metric comparison excludes it. Combined quality scores are annotated as having different composition.

**No breaking change.** The validator handles metric absence gracefully.

### 6.4 Optional Metadata

**Scenario:** `RunReport.metadata` gains a new optional key `"prompt_version"` for traceability.

**Behavior:** The validator does not inspect arbitrary metadata keys beyond `runner_config`. New metadata keys are silently ignored for compatibility purposes. If a future version needs to gate comparison on a metadata key, a MINOR schema version bump adds that check.

**No breaking change.** Unknown metadata is harmless.

### 6.5 Future Schema Versions (2.x)

**Scenario:** `RunReport` schema 2.0 makes a breaking change (e.g., renames `quality_combined_mean` to `combined_quality_score`).

**Behavior:** MAJOR version bump → `"2.0"`. Comparison against `"1.x"` reports is rejected with Hard Failure. A migration tool may be provided to upconvert `"1.x"` → `"2.0"` reports, but the conversion is explicit and lossy.

**Breaking by design.** Major version changes indicate semantic incompatibility. This is a feature, not a bug — it prevents silent misinterpretation of data.

### 6.6 Extending the Compatibility Matrix

**Scenario:** A new field is added to `RunReport` that should be checked for compatibility.

**Behavior:** Add a new entry to the compatibility matrix (§2). Add a check in Gate 5 (or a new Gate 6 if it's a hard gate). The validator's `validate()` method is extended. This is a MINOR change to the compatibility contract — existing comparisons are unaffected.

### 6.7 Principle: Conservative by Default

When a compatibility question is not covered by the matrix, the validator defaults to **Soft Warning** — comparison proceeds with annotation. This ensures that:

1. Unknowns do not block regression analysis.
2. Warnings accumulate and are visible to the user.
3. The matrix can be extended as new questions arise.

The only exception: if a Hard Failure condition is suspected but unverified, the validator emits a Hard Warning — comparison proceeds, but the user is told that results may be unreliable.

---

## 7. Self-Review

### 7.1 Is the Policy Too Strict?

**No.** The Hard Failure conditions are narrow and well-justified:

- Different benchmark → meaningless comparison. This is fundamental.
- Unverified data → untrustworthy comparison. This protects against a real failure mode (corrupted benchmark files).
- Incompatible schema versions → different report semantics. This is standard versioning practice.
- Dry runs → placeholder data. Comparing placeholders is useless.
- Zero common metrics → nothing to compare. This is a degenerate edge case.

Each Hard Failure condition answers the question: "Could a difference in scores be caused by something other than a change in Hope's behavior?" If the answer is yes, and the confounding factor is both detectable and severe, Hard Failure is appropriate.

The one exception is the unversioned-data case (§1.2.6): both reports have `content_hash_verified == None`. Here the policy uses Hard Warning rather than Hard Failure, allowing development-time comparison with user acknowledgment of risk. This is a pragmatic relaxation.

### 7.2 Is It Too Permissive?

**No, but with one caveat.** The Soft Warning system allows comparison across configuration changes (different thresholds, different metric lists, different case counts). Each warning is surfaced to the user. The concern is warning fatigue — if every comparison produces 5 warnings, users will ignore them.

**Mitigations:**
- Warnings are categorized by severity (SOFT vs HARD).
- The `CompatibilityResult` summary provides a one-line status.
- The regression report should highlight whether any regression finding is confounded by a configuration change.
- Future iterations may add a "strict mode" that promotes certain Soft Warnings to Hard Failures.

### 7.3 Will Future Report Versions Remain Comparable?

**Yes, within the same major version.** The MINOR version bump policy (§3.2) ensures that new optional fields and new metadata keys never break comparison. The cross-version Soft Warning and field exclusion logic (§3.3) ensures that old and new reports can be compared on their common subset of fields.

**Across major versions:** No, by design. Major version changes indicate semantic incompatibility. This is the correct behavior — attempting to compare semantically different data produces misleading results. A migration tool bridges the gap explicitly.

### 7.4 Does This Preserve Runner Independence?

**Yes.** The compatibility validator:

- Reads `RunReport` objects (the runner's output).
- Does not import `RunnerConfig`, `EvaluationPipeline`, or `EvaluationExecutor`.
- Does not invoke the runner pipeline.
- Does not modify how the runner produces reports.

The only runner change proposed is adding `schema_version` and `content_hash` fields to `RunReport` — these are passive data fields, not behavioral changes.

### 7.5 Does This Preserve Benchmark Immutability?

**Yes.** The validator:

- Reads `benchmark_name`, `benchmark_version`, and `content_hash` from `RunReport`.
- Does not read or modify `Benchmark` objects directly.
- Uses `is_comparable()` from `benchmark/version.py` — a pure function that does not mutate anything.
- Does not load, validate, or hash benchmark data.

Benchmark data is referenced indirectly through `RunReport` fields. The benchmark itself remains frozen and untouched.

### 7.6 Additional Review Questions

**Q: Could the `content_hash` check in Gate 2 produce false positives?**

**A:** Yes, if the hashing algorithm changes. The `compute_content_hash()` function in `benchmark/hashing.py` is considered frozen. If it must change (e.g., SHA-256 → SHA-512), a new `schema_version` would be required, and the hash algorithm version would be embedded in the report metadata. This is a future concern, not a current one.

**Q: What about partial runs where only some cases executed?**

**A:** `cases_total` vs `cases_run` captures this. If `cases_run < cases_total`, the run was truncated (by `max_cases` filter or by early termination). This produces a Soft Warning. The comparison uses only cases present in both runs.

**Q: What if a metric's implementation changed between runs?**

**A:** The metric `version` field (on `Metric`) is not currently captured in `RunReport`. This is a known gap. A metric with the same name but different scoring logic would produce incomparable scores without detection. **Recommendation for Phase 3.1:** Capture `metric_versions: Dict[str, str]` in `RunReport.metadata` and add a compatibility check.

**Q: What about API errors — can runs with errors be compared?**

**A:** Yes. Errored cases are excluded from comparison (they have no scores). The validator emits a Soft Warning noting how many cases were excluded. This is correct behavior — errors are a fact of execution, not a reason to reject the entire comparison.

---

## 8. Stop

This concludes the compatibility contract design.

No code has been written.
No files have been modified (beyond this design document).

The downstream deliverables are:

1. **Phase 3.1** — Add `schema_version` and `content_hash` to `RunReport` (prerequisite changes)
2. **Phase 3.2** — Implement `CompatibilityValidator` per this contract
3. **Phase 3.3+** — Regression analysis architecture and implementation

Wait for further instructions.
