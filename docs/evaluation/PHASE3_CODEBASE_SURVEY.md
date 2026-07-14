# Phase 3 Codebase Survey — Evaluation System Architecture

> **Date:** 2026-07-14
>
> **Purpose:** Complete read-only survey of the evaluation system before Phase 3 (Regression) begins.
>
> **Scope:** `backend/evaluation/` — benchmark, runner, metrics, calibration
>
> **Status:** READ-ONLY. No design. No implementation. No file modifications.

---

## 1. Current Architecture

### 1.1 High-Level Diagram

```
┌──────────────────────────────────────────────────────────────┐
│                    EVALUATION SYSTEM                          │
│                                                               │
│  ┌──────────┐     ┌──────────┐     ┌──────────┐              │
│  │BENCHMARK │────▶│  RUNNER  │────▶│RunReport │              │
│  │          │     │          │     │          │              │
│  │ cases    │     │ LOAD     │     │ .json    │              │
│  │ metadata │     │ EXECUTE  │     │ files    │              │
│  │ tiers    │     │ EVALUATE │     │          │              │
│  │ version  │     │ REPORT   │     │          │              │
│  └──────────┘     └────┬─────┘     └──────────┘              │
│                         │                                     │
│                         │ calls                               │
│                         ▼                                     │
│                  ┌──────────┐                                 │
│                  │ METRICS  │◀──────────┐                     │
│                  │          │           │                     │
│                  │ base.py  │           │ reuses same         │
│                  │ diagnostic│          │ Metric.score()      │
│                  │ quality  │           │ interface           │
│                  └──────────┘           │                     │
│                                         │                     │
│  ┌──────────────┐                       │                     │
│  │ CALIBRATION  │───────────────────────┘                     │
│  │              │                                             │
│  │ gold cases   │  (standalone — never invoked by Runner)     │
│  │ metric exec  │                                             │
│  │ comparison   │                                             │
│  │ validation   │                                             │
│  │ report       │                                             │
│  └──────────────┘                                             │
└──────────────────────────────────────────────────────────────┘
```

### 1.2 Data Flow

```
Phase 2 (Benchmark)         Phase 2.5 (Runner)            Phase 3 (Regression)
─────────────────────       ─────────────────────          ─────────────────────

Benchmark JSON file
        │
        ▼
  load_benchmark()          RunnerConfig
        │                   ├── benchmark: Benchmark
        │                   └── dataset_path: str
        ▼
  Benchmark (frozen) ──────▶ EvaluationPipeline
  ├── cases: BenchmarkCase[]    │
  ├── content_hash              ├── 1. LOAD
  ├── lifecycle_state           │       _load_from_benchmark()
  └── changelog                 │       to_evaluation_case()
                                │       or _load_from_dataset()
                                │
                                ├── 2. EXECUTE
                                │       EvaluationExecutor (HTTP)
                                │       → Hope API
                                │       → EvaluationResult[]
                                │
                                ├── 3. EVALUATE
                                │       Metric.score(case, result)
                                │       → diagnostic_scores
                                │       → quality_scores
                                │       → passed (bool)
                                │
                                ├── 4. REPORT
                                │       → RunReport
                                │       → summary.json
                                │       → cases.json
                                │       → failures.json
                                │
                                ▼
                          RunReport ──────▶ Phase 3 Regression
                          (stable contract)   (not designed yet)


Calibration (standalone) — runs independently:
  GoldCase[] ──▶ CalibrationEvaluator ──▶ ObservedScore[]
       ──▶ Comparator ──▶ ComparisonResult[]
       ──▶ Validator (4 rules) ──▶ RankingValidation[]
       ──▶ Reporter ──▶ CalibrationReport (.json)
```

### 1.3 Dependency Direction

```
runner.models          ← no deps on evaluation internals
       ▲
       │
benchmark.models       ← depends on runner.models (EvaluationCase)
       ▲
       │
calibration.models     ← depends on runner.models (EvaluationCase, EvaluationResult)
                       ← depends on metrics.base (Metric)

metrics.base           ← depends on runner.models (TYPE_CHECKING only)
metrics.diagnostic.*   ← depends on metrics.base, runner.models
metrics.quality.*      ← depends on metrics.base, runner.models

runner.pipeline        ← depends on runner.models, runner.loader, runner.executor,
                          metrics.base, benchmark.hashing
                          (imports benchmark.models only under TYPE_CHECKING)

calibration.*          ← depends on calibration.models, runner.models, metrics.base
                          (does NOT import runner.pipeline or benchmark.*)
```

---

## 2. Public Contracts

### 2.1 `EvaluationCase` (`runner/models.py`)

| Aspect | Detail |
|---|---|
| **Purpose** | One evaluation dataset case — the input to the evaluation pipeline |
| **Producer** | `runner/loader.py::load_dataset()` or `BenchmarkCase.to_evaluation_case()` |
| **Consumer** | `EvaluationExecutor`, `Metric.score()`, `EvaluationPipeline`, `CalibrationEvaluator` |
| **Stability** | API-frozen (frozen dataclass with post_init validation) |
| **Should downstream depend on it?** | **Yes.** This is the canonical case representation. |

### 2.2 `EvaluationResult` (`runner/models.py`)

| Aspect | Detail |
|---|---|
| **Purpose** | One execution result — produced after API call, holds response + scores |
| **Producer** | `EvaluationExecutor.execute()`, `CalibrationEvaluator` (synthetic) |
| **Consumer** | `Metric.score()`, `EvaluationPipeline._evaluate()`, `EvaluationPipeline._report()` |
| **Stability** | API-frozen |
| **Should downstream depend on it?** | **Yes.** |

### 2.3 `RunReport` (`runner/models.py`)

| Aspect | Detail |
|---|---|
| **Purpose** | Aggregate report produced by one pipeline run — execution facts only |
| **Producer** | `EvaluationPipeline._report()` |
| **Consumer** | Report serialization, future Phase 3 Regression |
| **Stability** | API-frozen. Regression analysis fields belong to RegressionReport (Phase 3). |
| **Should downstream depend on it?** | **Yes.** The definitive output contract. |

### 2.4 `ExecutionMetadata` (`runner/models.py`)

| Aspect | Detail |
|---|---|
| **Purpose** | Timing and API metadata for a single case execution |
| **Producer** | `EvaluationExecutor.execute()` |
| **Consumer** | `EvaluationResult`, report aggregation |
| **Stability** | Stable |
| **Should downstream depend on it?** | Yes, but as part of `EvaluationResult`. |

### 2.5 `Metric` (abstract base) (`metrics/base.py`)

| Aspect | Detail |
|---|---|
| **Purpose** | Abstract interface every evaluation metric must implement |
| **Producer** | Metric subclasses (in `metrics/diagnostic/` and `metrics/quality/`) |
| **Consumer** | `EvaluationPipeline._evaluate()`, `CalibrationEvaluator` |
| **Stability** | API-frozen. `score(case, result) → MetricScore` is the canonical contract. |
| **Should downstream depend on it?** | **Yes.** Extension points for new metrics depend on this. |

### 2.6 `MetricScore` (`metrics/base.py`)

| Aspect | Detail |
|---|---|
| **Purpose** | The output of one metric scoring one case |
| **Producer** | `Metric.score()` |
| **Consumer** | `EvaluationResult.diagnostic_scores`, `EvaluationResult.quality_scores`, `CalibrationEvaluator` |
| **Stability** | API-frozen (frozen dataclass) |
| **Should downstream depend on it?** | **Yes.** |

### 2.7 `MetricAggregate`, `CategoryBreakdown`, `DifficultyBreakdown`, `FailureBreakdown` (`runner/models.py`)

| Aspect | Detail |
|---|---|
| **Purpose** | Per-metric and per-dimension aggregate statistics within `RunReport` |
| **Producer** | `EvaluationPipeline._compute_*()` methods |
| **Consumer** | Report serialization, Phase 3 regression analysis |
| **Stability** | Stable |
| **Should downstream depend on it?** | Yes, as sub-structures of `RunReport`. |

### 2.8 `RunnerConfig` (`runner/pipeline.py`)

| Aspect | Detail |
|---|---|
| **Purpose** | Centralized configuration for one evaluation run |
| **Producer** | Caller (test fixtures, CLI entry point) |
| **Consumer** | `EvaluationPipeline` |
| **Stability** | Stable. `benchmark` and `dataset_path` are mutually exclusive. |
| **Should downstream depend on it?** | Yes, for constructing pipeline runs. |

### 2.9 `Benchmark` (`benchmark/models.py`)

| Aspect | Detail |
|---|---|
| **Purpose** | Top-level benchmark container — frozen snapshot of cases, metadata, versioning |
| **Producer** | `benchmark/loader.py::load_benchmark()` |
| **Consumer** | `EvaluationPipeline._load_from_benchmark()`, future Phase 3 Regression |
| **Stability** | API-frozen |
| **Should downstream depend on it?** | **Yes.** The canonical benchmark representation. |

### 2.10 `BenchmarkCase` (`benchmark/models.py`)

| Aspect | Detail |
|---|---|
| **Purpose** | Evaluation case extended with benchmark metadata (tier, versioning) |
| **Producer** | `benchmark/loader.py` |
| **Consumer** | `Benchmark`, `to_evaluation_case()` for pipeline |
| **Stability** | API-frozen. `to_evaluation_case()` provides interop with runner. |
| **Should downstream depend on it?** | Yes, as part of `Benchmark`. |

### 2.11 `BenchmarkCaseMetadata` (`benchmark/models.py`)

| Aspect | Detail |
|---|---|
| **Purpose** | Versioning and tier metadata for a single benchmark case |
| **Producer** | `benchmark/loader.py` |
| **Consumer** | `BenchmarkCase.benchmark_metadata` |
| **Stability** | Frozen. Tier and versioning fields are stable. |
| **Should downstream depend on it?** | Yes, as part of `BenchmarkCase`. |

### 2.12 `BenchmarkTier`, `LifecycleState`, `ChangelogEntry` (`benchmark/models.py`)

| Aspect | Detail |
|---|---|
| **Purpose** | Canonical enum/record definitions for benchmark tier, lifecycle, change history |
| **Producer** | Defined as StrEnum / frozen dataclass in `benchmark/models.py` |
| **Consumer** | `Benchmark`, `BenchmarkCase`, loader, validator |
| **Stability** | API-frozen. String values must never change. |
| **Should downstream depend on it?** | Yes, for tier-aware regression analysis. |

### 2.13 `BenchmarkVersion`, `parse_version`, `compare_versions`, `is_comparable` (`benchmark/version.py`)

| Aspect | Detail |
|---|---|
| **Purpose** | Semantic versioning for benchmarks |
| **Producer** | `benchmark/version.py` |
| **Consumer** | `benchmark/loader.py`, future regression comparison |
| **Stability** | Stable. Follows SemVer 2.0.0. |
| **Should downstream depend on it?** | Yes, for version comparison in regression. |

### 2.14 `compute_content_hash`, `verify_content_hash` (`benchmark/hashing.py`)

| Aspect | Detail |
|---|---|
| **Purpose** | SHA-256 content hashing for benchmark integrity |
| **Producer** | `benchmark/hashing.py` |
| **Consumer** | `benchmark/loader.py`, `EvaluationPipeline._verify_benchmark_hash()` |
| **Stability** | Stable. Hashing algorithm is frozen. |
| **Should downstream depend on it?** | Yes, for integrity verification in regression. |

### 2.15 `BenchmarkConfig` (`benchmark/config.py`)

| Aspect | Detail |
|---|---|
| **Purpose** | Centralized configuration for benchmark operations (tier filtering, etc.) |
| **Producer** | Caller |
| **Consumer** | Future benchmark-aware runner or regression |
| **Stability** | Stable. Post_init validation enforces valid tiers. |
| **Should downstream depend on it?** | Potentially, for tier-aware regression runs. |

### 2.16 Calibration Contracts (`calibration/models.py`)

| Contract | Purpose | Stability |
|---|---|---|
| `GoldCase` | Evaluation case extended with gold responses + expected ranges | Stable |
| `GoldResponse` | Known-quality response with quality_level + rationale | Stable |
| `MetricRange` / `ScoreRange` | Expected score bounds per quality level | Stable |
| `ObservedScore` | Metric score for a specific gold response | Stable |
| `ComparisonResult` | Observed score vs. expected range comparison | Stable |
| `RuleResult` | One calibration rule check result | Stable |
| `RankingValidation` | Per-case aggregation of rule results | Stable |
| `CalibrationReport` | Top-level calibration output | Stable |
| `CalibrationConfig` | Calibration run configuration | Stable |

### 2.17 Error Hierarchy

| Error Class | Module | Purpose |
|---|---|---|
| `DatasetValidationError` | `runner/loader.py` | Dataset schema/domain validation failure |
| `BenchmarkError` | `benchmark/models.py` | Base benchmark exception |
| `BenchmarkValidationError` | `benchmark/models.py` | Benchmark data validation failure |
| `BenchmarkVersionError` | `benchmark/models.py` | Version parsing/comparison failure |
| `BenchmarkConfigError` | `benchmark/models.py` | Invalid benchmark configuration |
| `GoldDatasetValidationError` | `calibration/loader.py` | Gold dataset validation failure |

---

## 3. Component Responsibilities

### 3.1 `evaluation/benchmark/`

| Aspect | Detail |
|---|---|
| **Responsibilities** | Define frozen benchmark data models (`Benchmark`, `BenchmarkCase`, tiers, lifecycle); load/validate benchmark JSON; compute/verify content hashes; parse/compare semantic versions |
| **Inputs** | Benchmark JSON files |
| **Outputs** | Validated `Benchmark` objects, `BenchmarkCase` list, content hash strings |
| **Dependencies** | `runner.models` (for `EvaluationCase` — used by `BenchmarkCase.to_evaluation_case()`) |
| **Forbidden** | Must not depend on runner pipeline, executor, or calibration |

### 3.2 `evaluation/runner/`

| Aspect | Detail |
|---|---|
| **Responsibilities** | Load dataset cases; execute cases against Hope API; score results with active metrics; compute aggregates and write reports; produce `RunReport` |
| **Inputs** | `RunnerConfig` (pointing to dataset or benchmark), Hope API endpoint |
| **Outputs** | `RunReport`, three JSON files (summary, cases, failures) |
| **Dependencies** | `runner.models`, `runner.loader`, `runner.executor`, `metrics.base`, `benchmark.hashing`; `benchmark.models` (TYPE_CHECKING only) |
| **Forbidden** | Must not invoke calibration; must not modify benchmark data; must not mutate `EvaluationCase` |

### 3.3 `evaluation/metrics/`

| Aspect | Detail |
|---|---|
| **Responsibilities** | Define `Metric` abstract interface and `MetricScore`; implement diagnostic metrics (state_accuracy, strategy_accuracy); implement quality metrics (warmth, reflection_depth, question_quality, generic_detection, characteristic_alignment, safety_alignment) |
| **Inputs** | `EvaluationCase` + `EvaluationResult` per scoring call; optional precompute across all results |
| **Outputs** | `MetricScore` with normalized 0.0–1.0 score, details, and pass/fail |
| **Dependencies** | `runner.models` (TYPE_CHECKING only in base, concrete imports in implementations) |
| **Forbidden** | Must not depend on runner pipeline, executor, benchmark, or calibration; must not make HTTP calls; must not mutate inputs |

### 3.4 `evaluation/calibration/`

| Aspect | Detail |
|---|---|
| **Responsibilities** | Load/validate gold datasets; execute metrics against gold responses; compare scores against expected ranges; apply four calibration rules (ordinal ranking, range containment, discrimination margin, ceiling/floor detection); generate calibration report |
| **Inputs** | `CalibrationConfig`, gold dataset JSON |
| **Outputs** | `CalibrationReport` (JSON file) |
| **Dependencies** | `calibration.models`, `runner.models` (EvaluationResult, ExecutionMetadata), `metrics.base` (Metric) |
| **Forbidden** | Must not invoke runner pipeline; must not invoke benchmark; must not modify metric thresholds automatically |

---

## 4. Data Flow (Runtime)

### 4.1 Runner Pipeline Flow

```
1. LOAD
   ├── RunnerConfig.benchmark is set?
   │   └── YES: Benchmark.active_cases → .to_evaluation_case() → EvaluationCase[]
   │   └── NO:  load_dataset(dataset_path) → EvaluationCase[]
   ├── filter_cases(category, difficulty, max_cases)
   └── Build self._case_map: Dict[case_id, EvaluationCase]

2. EXECUTE
   ├── dry_run?
   │   └── YES: _execute_dry_run() → EvaluationResult[] (empty responses)
   │   └── NO:  EvaluationExecutor (async HTTP client)
   │       ├── POST /api/conversation/session → session_id
   │       ├── For each message in case.all_messages:
   │       │   └── POST /api/conversation/message → {reply, state, strategy}
   │       └── Return EvaluationResult per case
   └── ExecutionMetadata captures status, latency, turn_count

3. EVALUATE
   ├── _resolve_metrics(): build metric instances from registry
   ├── For each metric: precompute(all_results)
   ├── For each result (skip errors):
   │   ├── For each metric: metric.score(case, result) → MetricScore
   │   ├── Populate result.diagnostic_scores or result.quality_scores
   │   └── result.passed = _determine_pass(result)
   └── Return scored EvaluationResult[]

4. REPORT
   ├── Build RunReport
   ├── Compute aggregates (per-metric mean/stddev/pass_rate)
   ├── Compute breakdowns (by_category, by_difficulty)
   ├── Compute failure_breakdown
   ├── Compute quality_combined_mean/stddev
   ├── Write summary.json, cases.json, failures.json
   └── Return RunReport
```

### 4.2 Calibration Pipeline Flow (Standalone)

```
1. LOAD
   └── load_gold_dataset(path) → GoldCase[]
       ├── Parse gold_responses (at least 2 distinct quality levels)
       ├── Parse expected_metric_ranges
       └── Validate all fields

2. EXECUTE
   └── CalibrationEvaluator.evaluate(gold_cases)
       ├── For each GoldCase:
       │   ├── to_evaluation_case()
       │   └── For each GoldResponse:
       │       ├── Construct synthetic EvaluationResult (text = gold response)
       │       └── For each metric_name in expected_metric_ranges:
       │           └── metric.score(eval_case, result) → MetricScore
       └── Return Dict[metric_name, List[ObservedScore]]

3. COMPARE
   └── compare_scores(observed)
       ├── For each ObservedScore:
       │   └── Compare against expected ScoreRange (± tolerance)
       └── Return Dict[metric_name, List[ComparisonResult]]

4. VALIDATE
   └── validate_all_rules(cases, observed, comparisons, config)
       ├── Rule 1: Ordinal Ranking (per-case, per-metric)
       ├── Rule 2: Range Containment (per-case, per-metric)
       ├── Rule 3: Discrimination Margin (per-case, per-metric)
       ├── Rule 4: Ceiling/Floor Detection (per-metric, across all cases)
       └── Return List[RankingValidation]

5. REPORT
   └── generate_report() + write_report()
       ├── Build per-metric MetricCalibrationResult
       ├── Collect CalibrationFailure list
       ├── Build CalibrationSummary
       ├── Generate CalibrationRecommendation list
       └── Write calibration_report_{run_id}.json
```

### 4.3 Model Creation and Consumption

| Model | Created In | Consumed In |
|---|---|---|
| `EvaluationCase` | `runner/loader.py`, `BenchmarkCase.to_evaluation_case()`, `GoldCase.to_evaluation_case()` | `EvaluationExecutor`, `Metric.score()`, `CalibrationEvaluator` |
| `EvaluationResult` | `EvaluationExecutor.execute()`, `CalibrationEvaluator` (synthetic) | `Metric.score()`, `EvaluationPipeline._evaluate()`, `EvaluationPipeline._report()` |
| `ExecutionMetadata` | `EvaluationExecutor.execute()` | `EvaluationResult` |
| `MetricScore` | `Metric.score()` | `EvaluationResult`, `CalibrationEvaluator` |
| `RunReport` | `EvaluationPipeline._report()` | JSON serialization, future Phase 3 |
| `Benchmark` | `benchmark/loader.py` | `EvaluationPipeline._load_from_benchmark()`, Phase 3 |
| `GoldCase` | `calibration/loader.py` | `CalibrationEvaluator`, `CalibrationPipeline` |
| `ObservedScore` | `CalibrationEvaluator` | `compare_scores()`, `validate_all_rules()` |
| `ComparisonResult` | `compare_scores()` | `validate_all_rules()`, `generate_report()` |
| `CalibrationReport` | `generate_report()` | `write_report()`, human review |

---

## 5. Extension Points

### 5.1 New Metrics

**How:** Subclass `Metric` (from `metrics/base.py`), implement `score(case, result) → MetricScore`, set `name`, `version`, `type`, `category`. Place in `metrics/diagnostic/` or `metrics/quality/`. Register in `_build_registry()` in `runner/pipeline.py`.

**Contract:** `Metric.score(EvaluationCase, EvaluationResult) → MetricScore`. Optional `precompute(list[EvaluationResult])` hook.

**Impact:** No changes to pipeline, runner, or other metrics needed.

### 5.2 New Benchmark Sources

**How:** Write a JSON file conforming to the Benchmark model schema. Load via `load_benchmark(path)`. Pass to `RunnerConfig(benchmark=benchmark)`.

**Contract:** Benchmark JSON with `benchmark_name`, `benchmark_version`, `name`, `cases[]`, optional `changelog[]`, `content_hash`, `lifecycle_state`.

**Impact:** No code changes needed — `load_benchmark()` + `validate_benchmark()` handle validation.

### 5.3 Alternative Runners

**How:** The `EvaluationExecutor` is a concrete class used by `EvaluationPipeline._execute()`. To swap execution backends, either subclass `EvaluationExecutor` or replace `_execute()` in a pipeline subclass. The executor is not behind an abstract interface.

**Current state:** No abstract executor interface exists yet. The pipeline directly constructs `EvaluationExecutor`. This is a potential extension point that currently requires internal modification.

### 5.4 Additional Reports

**How:** `EvaluationPipeline._write_reports()` writes three JSON files. Additional report formats (HTML, CSV, dashboard feed) can be added by extending this method or by building external consumers of `RunReport`.

**Contract:** `RunReport` is the stable output — any report format can be derived from it without modifying the pipeline.

### 5.5 New Execution Backends (dry-run, mock, recording)

**How:** The `dry_run` flag on `RunnerConfig` activates `_execute_dry_run()`. Additional execution modes (e.g., replay from recorded responses) can be added as new `_execute_*()` methods and toggled via `RunnerConfig`.

### 5.6 New Calibration Rules

**How:** Add a new validation function in `calibration/validator.py` and call it from `validate_all_rules()`. Rules are pure functions operating on `ObservedScore[]` and `ComparisonResult[]`.

---

## 6. Stable APIs

### 6.1 Public API (Safe to Depend On)

| API | Rationale |
|---|---|
| `EvaluationCase` (frozen dataclass) | Canonical case representation. Frozen, validated. |
| `EvaluationResult` (dataclass) | Canonical result representation. Stable fields. |
| `RunReport` (dataclass) | Stable output contract. Explicitly marked "Regression analysis fields belong to RegressionReport." |
| `Metric` (ABC) | Abstract interface. `score(case, result) → MetricScore` is the canonical contract. |
| `MetricScore` (frozen dataclass) | Stable output. Validated bounds. `.skipped()` factory. |
| `Benchmark` (frozen dataclass) | Canonical benchmark container. Deprecated aliases documented. |
| `BenchmarkCase` (frozen dataclass) | Stable. `to_evaluation_case()` for interop. |
| `BenchmarkTier`, `LifecycleState` (StrEnum) | String values must never change (documented). |
| `load_dataset(path) → EvaluationCase[]` | Stable loader. |
| `load_benchmark(path) → Benchmark` | Stable loader with validation. |
| `load_gold_dataset(path) → GoldCase[]` | Stable gold loader. |
| `EvaluationPipeline(config)` | Public API: `run()` and `run_async()`. |
| `RunnerConfig` | Stable config with mutual exclusion enforcement. |
| `CalibrationPipeline(config, metrics)` | Public API: `run()`. |
| `CalibrationConfig` | Stable config with validated bounds. |

### 6.2 Internal Implementation (Do NOT Depend On)

| API | Rationale |
|---|---|
| `_METRIC_REGISTRY` (module-level dict) | Lazy registry in `runner/pipeline.py`. Internal caching mechanism. |
| `_build_registry()` | Internal function. Subject to change when metrics are reorganized. |
| `_parse_case()`, `_check_required_fields()` | Internal helpers in `runner/loader.py`. |
| `_parse_benchmark_case()`, `_validate_*()` functions | Internal helpers in `benchmark/loader.py`. |
| `_case_to_hashable_dict()` | Internal hashing detail. |
| `EvaluationPipeline._run_counter` | Class-level internal counter for run IDs. |
| `EvaluationPipeline._serialize_report()` | Internal serialization. Format may change. |
| `CalibrationEvaluator()` internal methods | `_evaluate_case()`, query helpers. |
| `compare_scores()`, `validate_all_rules()` | Pure functions but may change signature with new rules. |

### 6.3 Potential Implementation Details

| Concern | Detail |
|---|---|
| Metric registry location | Currently in `runner/pipeline.py`. Should it move to `metrics/`? |
| Executor interface | No abstract executor. Pipeline couples to `EvaluationExecutor` directly. |
| Report serialization | `_serialize_report()` and `_serialize_case_report()` are static methods on pipeline. Format may evolve. |
| Metric name strings | Metric dispatch uses string names from config → registry. No type-safe metric reference exists. |

---

## 7. Architectural Constraints (Phase 3 Must Preserve)

### 7.1 Benchmark Immutability

`Benchmark`, `BenchmarkCase`, `BenchmarkCaseMetadata` are all frozen dataclasses. Once loaded, benchmark data cannot be mutated. Phase 3 regression analysis must never modify benchmark data — it reads benchmarks, compares run results against them, and produces a regression report.

### 7.2 Runner Independence

The runner pipeline (`EvaluationPipeline`) is the only component that orchestrates LOAD → EXECUTE → EVALUATE → REPORT. Phase 3 regression must invoke the runner (to produce `RunReport` objects) without modifying the runner's internal logic. Regression is a consumer of `RunReport`, not a modifier of the pipeline.

### 7.3 Metric Independence

Each metric is independent. `Metric.score(case, result)` receives the full case and result and returns a score. Metrics do not call other metrics. Phase 3 regression analysis may read metric scores from `RunReport` but must not alter metric implementations.

### 7.4 Calibration Isolation

The calibration system is standalone. The runner never invokes calibration, and calibration never invokes the runner. Phase 3 regression may compare calibration results (metric health) across benchmark versions, but must not couple calibration into the runner pipeline.

### 7.5 RunReport Contract

`RunReport` contains execution facts only. The docstring explicitly states: "Regression analysis fields belong to RegressionReport (Phase 3)." Phase 3 should introduce a `RegressionReport` that consumes one or more `RunReport` objects — it must not add regression fields to `RunReport`.

### 7.6 Content Hash Integrity

`Benchmark.content_hash` is a SHA-256 hash of the cases array. `verify_content_hash()` is used by the runner to verify integrity before execution. Phase 3 regression must verify content hashes when comparing runs across benchmark versions.

### 7.7 Tier System

`BenchmarkTier` (core, edge, coverage) and `TIER_WEIGHTS` are canonical. Regression analysis must respect tier weights and filtering. Tiers provide the foundation for weighted regression scoring.

### 7.8 Semantic Versioning

Benchmark versions follow SemVer. `is_comparable(v1, v2)` returns `True` only for same-major versions. Regression comparison across major versions may not be meaningful.

---

## 8. Technical Debt / Risks

### 8.1 Architectural Risks

| Risk | Detail |
|---|---|
| **No abstract executor interface** | `EvaluationPipeline._execute()` directly constructs `EvaluationExecutor`. Swapping execution backends (mock, recording, replay) requires modifying pipeline internals or subclassing. |
| **Metric registry in pipeline module** | `_METRIC_REGISTRY` and `_build_registry()` live in `runner/pipeline.py` rather than `metrics/`. This couples metric discovery to pipeline implementation. |
| **String-based metric dispatch** | Metrics are identified by string names (`"warmth"`, `"state_accuracy"`). A misspelled metric name is caught at runtime with a warning log, not at construction time. |
| **RunReport serialization tied to pipeline** | `_serialize_report()` and `_serialize_case_report()` are static methods on `EvaluationPipeline`. If external systems need to serialize `RunReport`, they must either duplicate the logic or import pipeline internals. |
| **BenchmarkCase / GoldCase / EvaluationCase parallel hierarchies** | Three case types with similar fields but different purposes. `to_evaluation_case()` bridges them, but field synchronization across the three must be maintained manually. |

### 8.2 Technical Debt

| Item | Detail |
|---|---|
| **Deprecated Benchmark aliases** | `Benchmark.benchmark_id`, `.version`, `.created_at` are deprecated backward-compat aliases. They remain on the class and may confuse new code. |
| **Content hash fallback in loader** | `_construct_benchmark()` falls back to `metadata.content_hash` for backward compatibility. This should be removed once all benchmark files are migrated. |
| **Duplicate `_coerce_user_profile`** | Both `runner/loader.py` and `calibration/loader.py` define identical `_coerce_user_profile()` functions. |
| **Duplicate `_read_json` pattern** | Both loaders have similar-but-not-identical JSON reading with error context. |
| **`object.__setattr__` for frozen dataclasses** | `calibration/pipeline.py` uses `object.__setattr__` to mutate frozen `GoldCase.expected_metric_ranges` for filtering. This works but is fragile. |
| **Mock provider not shown** | `engine/provider/mock.py` exists but was not surveyed — may be relevant for evaluation testing. |

### 8.3 Tight Coupling

| Coupling | Detail |
|---|---|
| **Pipeline → Executor** | `EvaluationPipeline._execute()` imports and constructs `EvaluationExecutor` directly. No dependency injection. |
| **Pipeline → Benchmark hashing** | `EvaluationPipeline._verify_benchmark_hash()` imports `verify_content_hash` from `benchmark/hashing.py`. Acceptable coupling given the data flow, but worth noting. |
| **Calibration → Runner models** | `CalibrationEvaluator` constructs `EvaluationResult` and `ExecutionMetadata` from `runner/models.py`. These are dataclasses, so the coupling is lightweight. |

### 8.4 Missing Abstractions

| Missing | Impact |
|---|---|
| **Executor interface / protocol** | Cannot swap execution backends without touching pipeline. |
| **Report writer interface** | Report format and destination are hardcoded in pipeline. |
| **Metric registry module** | Metric discovery is tied to pipeline module. |
| **Regression models** | No `RegressionReport`, `RegressionComparison`, or `VersionDiff` models exist yet. These are Phase 3 deliverables. |
| **Run history storage** | No database or index of past runs. Phase 3 regression will need to compare to historical `RunReport` data. |

### 8.5 Future Scalability Concerns

| Concern | Detail |
|---|---|
| **Sequential execution** | `EvaluationExecutor.execute_batch()` runs cases sequentially. For large benchmarks (300+ cases), parallel execution may be needed. |
| **Metric count growth** | Currently 8 metrics (2 diagnostic + 6 quality). Each new metric adds O(N) scoring operations. Precompute hook exists but is not yet used by any metric. |
| **Report file size** | `cases.json` contains full response text for all cases. For 300+ cases with multi-turn conversations, this file could become large. |
| **Gold case maintenance** | Gold cases must be hand-crafted. As metrics evolve, gold cases must be updated. No tooling exists for this. |

---

## 9. Readiness Assessment

### 9.1 Strengths

1. **Clean separation of concerns.** Benchmark, runner, metrics, and calibration have well-defined boundaries and dependency directions.
2. **Frozen data models.** All core models are frozen dataclasses, preventing accidental mutation and ensuring reproducibility.
3. **Stable RunReport contract.** `RunReport` is explicitly marked as containing "execution facts only" with regression fields deferred to Phase 3.
4. **Benchmark versioning.** Semantic versioning, content hashing, lifecycle states, and tier system are fully implemented.
5. **Calibration is complete and standalone.** The calibration pipeline validates metric quality independently of the runner.
6. **728 passing tests.** This indicates a high level of implementation quality and contract enforcement.
7. **Metric interface is clean.** `Metric.score(case, result) → MetricScore` is simple, testable, and extensible.
8. **Benchmark-Runner contract is wired.** `RunnerConfig` accepts `Benchmark` objects, `RunReport` captures benchmark linkage fields (`benchmark_name`, `benchmark_version`, `content_hash_verified`).

### 9.2 Weaknesses

1. **No regression models exist yet.** `RegressionReport`, version comparison, and trend analysis are entirely absent — this is Phase 3's job, but the foundation needs to be assessed.
2. **No run history storage.** Regression requires comparing current runs against historical baselines. There is no mechanism to store or query past `RunReport` data.
3. **No benchmark version comparison logic.** `compare_versions()` and `is_comparable()` exist in benchmark, but there is no higher-level "diff two benchmarks" or "compare runs across versions" logic.
4. **Executor not abstracted.** Regression may need to replay historical runs — without an executor interface, this requires pipeline modification.
5. **Report serialization lives in pipeline.** External consumers of `RunReport` must either duplicate serialization or import from pipeline internals.

### 9.3 Missing Prerequisites for Phase 3

| Prerequisite | Status | Notes |
|---|---|---|
| Stable `RunReport` contract | ✅ Complete | API-frozen |
| Benchmark versioning | ✅ Complete | SemVer, content hash, lifecycle |
| Benchmark-case → EvaluationCase interop | ✅ Complete | `BenchmarkCase.to_evaluation_case()` |
| Tier system for weighted analysis | ✅ Complete | `BenchmarkTier`, `TIER_WEIGHTS` |
| Content hash verification | ✅ Complete | `verify_content_hash()` |
| **Run history storage/index** | ❌ Missing | Regression needs to compare current vs. baseline runs |
| **Regression data models** | ❌ Missing | `RegressionReport`, `VersionDiff`, etc. (Phase 3 deliverable) |
| **Baseline reference mechanism** | ❌ Missing | How does regression identify the "baseline" run? |
| **Metric threshold tracking across versions** | ❌ Missing | Regression should detect threshold drift |

### 9.4 What Should Be Frozen Before Phase 3 Begins

| Item | Rationale |
|---|---|
| `RunReport` schema | Already API-frozen. Regression consumes this. |
| `Benchmark` and `BenchmarkCase` | Already API-frozen. Regression reads these. |
| `Metric` interface | Already stable. Regression analyzes metric scores. |
| `BenchmarkTier` values | String values must never change. Regression depends on tier-aware scoring. |
| `compute_content_hash()` algorithm | SHA-256 + deterministic serialization. Regression depends on integrity verification. |
| `EvaluationCase` schema | Already frozen. New fields must go through `metadata` extension. |

### 9.5 Overall Assessment

**The system is ready for Phase 3 with one critical gap:** run history storage. The current system produces `RunReport` JSON files in a `reports/` directory but has no mechanism to index, query, or compare them. Phase 3 regression must be able to compare a current run against a stored baseline. This could be addressed by:

- A simple file-based index (scan `reports/` directory for past `RunReport` files)
- A lightweight database table for run metadata
- An explicit "baseline" designation mechanism

Beyond this gap, the architecture is well-structured. The separation between benchmark (input), runner (execution), metrics (scoring), and calibration (metric validation) is clean. The frozen data models and stable contracts provide a solid foundation for building regression analysis on top.

---

## 10. Stop

This concludes the Phase 3 codebase survey.

No regression design has been performed.
No implementation plans have been proposed.
No files have been modified.

The evaluation system has been fully surveyed as requested.
