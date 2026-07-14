# Project Hope — Calibration System Context Summary

> **Version:** 1.0
>
> **Status:** Final
>
> **Created:** July 12, 2026
>
> **Purpose:** Permanent handoff record for developers and AI coding agents implementing the Calibration System. Documents the Calibration System's role in CQE architecture, its relationship with the Evaluation Runner, all reusable contracts, the calibration workflow, MVP scope, files to create, forbidden modifications, and known risks.

---

## 1. Calibration System Role in CQE Architecture

### 1.1 Purpose

The Calibration System ensures that CQE evaluation criteria remain accurate and meaningful over time. It answers: *Are our metrics measuring what we think they are measuring?*

Three structural risks calibration prevents:

| Risk | Manifestation |
|---|---|
| **Metric drift** | Scoring algorithms produce different outputs for identical-quality responses over time |
| **Threshold decay** | Pass/fail boundaries become misaligned with actual quality as Hope Engine's response distribution shifts |
| **Blind measurement** | Metrics produce scores without any reference to known-good or known-bad responses, leaving score interpretation unanchored |

### 1.2 Position in CQE Architecture

```
                        ┌────────────────────┐
                        │  EVALUATION RUNNER │  ◀── Orchestrator
                        └────────┬───────────┘
                                 │ drives
            ┌────────────────────┼────────────────────┐
            │                    │                    │
            ▼                    ▼                    ▼
   ┌────────────────┐  ┌────────────────┐  ┌────────────────┐
   │ METRICS SYSTEM │  │  CALIBRATION   │  │   REPORTING    │
   │                │  │    SYSTEM      │  │    SYSTEM      │
   │ • Diagnostic   │  │ • Gold cases   │  │ • Summary      │
   │ • Quality      │  │ • Thresholds   │  │ • Cases        │
   │ • Rule-based   │  │ • Drift detect │  │ • Failures     │
   │ • LLM-judge    │  └───────┬────────┘  └────────────────┘
   └───────┬────────┘          │
           │                   │ feeds
           │          ┌────────▼────────┐
           │          │   BENCHMARK     │
           │          │    SYSTEM       │
           │          └────────┬────────┘
           │                   │ baseline for
           │          ┌────────▼────────┐
           │          │  REGRESSION     │
           │          │   SYSTEM        │
           └──────────┤ • Before/after  │
                      │ • Gate check    │
                      └─────────────────┘
```

Calibration anchors metric behaviour against curated **gold cases** — evaluation cases paired with known-quality responses and expected score ranges. By periodically re-running metrics against gold cases and comparing results to expectations, the Calibration System detects drift, validates ranking, and provides the evidentiary basis for threshold adjustments.

### 1.3 Dependency Direction (One-Way, Inward)

```
evaluation/calibration/  depends on:
    ├── evaluation/runner/models     (EvaluationCase, EvaluationResult, ExecutionMetadata)
    ├── evaluation/runner/loader     (standard dataset field parsing delegation)
    ├── evaluation/runner/executor   (EvaluationExecutor for Hope API calls)
    └── evaluation/metrics/base      (Metric.score() interface, MetricScore)

Nothing in runner/, metrics/, or reports/ depends on calibration/.
Dependency direction is ONE-WAY and INWARD.
```

---

## 2. Relationship with Evaluation Runner

### 2.1 Consumer, Not Replacement

The Calibration System is a **consumer of the Evaluation Runner's metric pipeline**, not a replacement for it.

```
Evaluation Runner                          Calibration System
─────────────────                         ──────────────────
Loads evaluation datasets          vs.     Loads gold-case datasets
Scores with metrics                vs.     Scores with same metrics
Produces RunReport                 vs.     Produces CalibrationReport
Answers: "How good was this run?"  vs.     Answers: "Are the metrics still accurate?"
```

### 2.2 Key Separation Rule

The Runner **never invokes** the Calibration System. Calibration is a standalone workflow that reuses the metric layer underneath the Runner, not the Runner itself. This separation ensures:

- Calibration runs can be scheduled independently of evaluation runs
- Calibration failures never block evaluation
- The Runner's pipeline (LOAD→EXECUTE→EVALUATE→REPORT) is not modified to support calibration

### 2.3 What Calibration Reuses

| Artifact | Source | How calibration uses it |
|---|---|---|
| **EvaluationCase** | `evaluation.runner.models` | `GoldCase` is a superset; standard fields parsed by same loader infrastructure |
| **EvaluationResult** | `evaluation.runner.models` | Calibration constructs `EvaluationResult` objects identically to the Runner |
| **Metric interface** | `evaluation.metrics.base.Metric` | Calls `Metric.score(case, result)` directly — the same interface the Runner uses |
| **MetricScore** | `evaluation.metrics.base.MetricScore` | Consumed as-is; score, threshold, and passed fields are inputs to comparison |
| **EvaluationExecutor** | `evaluation.runner.executor` | Reused to obtain Hope API responses for gold cases (HTTP client, retry logic) |
| **Dataset loader** | `evaluation.runner.loader` | Delegates standard `EvaluationCase` field parsing to the existing loader |

### 2.4 What Calibration Does NOT Reuse

- **Runner pipeline** (`runner/pipeline.py`) — Calibration has its own 5-stage workflow
- **Runner orchestration** — `EvaluationPipeline.run()` is not called; calibration is standalone
- **Report writer** — Calibration produces `CalibrationReport` with a different schema than `RunReport`
- **RunnerConfig** — Calibration uses its own `CalibrationConfig`

---

## 3. Existing Reusable Contracts

### 3.1 EvaluationCase (Frozen Dataclass)

**Source:** `backend/evaluation/runner/models.py` — lines 58–153

`EvaluationCase` is a **frozen (immutable)** dataclass. `GoldCase` extends it by adding calibration-specific fields without removing or redefining any inherited fields.

**Required fields:**

| Field | Type | Validation |
|---|---|---|
| `case_id` | `str` | Non-empty string |
| `category` | `str` | Non-empty string |
| `intent` | `str` | Non-empty string |
| `user_profile` | `Dict[str, str]` | Must be dict |
| `user_message` | `str` | Non-empty string |
| `expected_state` | `str` | Must be in `VALID_STATES` |
| `expected_strategy` | `str` | Must be in `VALID_STRATEGIES` |
| `expected_response_characteristics` | `List[str]` | Must be list |
| `difficulty` | `str` | Must be in `VALID_DIFFICULTIES` |

**Optional fields:** `messages`, `conversation_context`, `secondary_tags`, `evaluation_notes`, `metadata`

**Domain constants (importable from runner/models.py):**
- `VALID_STATES` — `{ARRIVAL, EXPRESSION, UNDERSTANDING, REFLECTION, GROWTH, RETURN, SAFETY}`
- `VALID_STRATEGIES` — `{LISTENING, EXPLORING, CLARIFYING, REFLECTING, ENCOURAGING, SAFETY}`
- `VALID_DIFFICULTIES` — `{Easy, Medium, Hard, Expert}`

### 3.2 EvaluationResult (Mutable Dataclass)

**Source:** `backend/evaluation/runner/models.py` — lines 195–238

| Field | Type | Default | Description |
|---|---|---|---|
| `case_id` | `str` | (required) | Links back to EvaluationCase |
| `generated_response` | `str` | `""` | Hope's response text |
| `generated_state` | `str` | `""` | StateManager classification |
| `generated_strategy` | `str` | `""` | StrategySelector output |
| `execution` | `ExecutionMetadata` | `ExecutionMetadata()` | Timing and error info |
| `diagnostic_scores` | `Dict[str, MetricScore]` | `{}` | Diagnostic metric results |
| `quality_scores` | `Dict[str, MetricScore]` | `{}` | Quality metric results |
| `passed` | `Optional[bool]` | `None` | Overall pass/fail |
| `metadata` | `Dict[str, Any]` | `{}` | Extension point |

### 3.3 Metric ABC

**Source:** `backend/evaluation/metrics/base.py` — lines 118–186

```python
class Metric(ABC):
    name: str = ""          # Required. Unique identifier, e.g. "warmth"
    version: str = "0.1"    # Semantic version
    type: str = "rule"      # "rule" | "llm_judge" | "human"
    category: str = "quality"  # "diagnostic" | "quality"

    def precompute(self, results: list[EvaluationResult]) -> None: ...
    def score(self, result: EvaluationResult) -> MetricScore: ...  # Abstract
```

**⚠️ Interface note:** The ABC signature is `score(self, result)` but ALL concrete implementations use `score(self, case: EvaluationCase, result: EvaluationResult) -> MetricScore`. The Calibration System MUST call metrics with both `case` and `result` arguments — this is the actual runtime contract used by all 8 implemented metrics:

| Metric | File | Category |
|---|---|---|
| `state_accuracy` | `metrics/diagnostic/state_accuracy.py` | diagnostic |
| `strategy_accuracy` | `metrics/diagnostic/strategy_accuracy.py` | diagnostic |
| `warmth` | `metrics/quality/warmth.py` | quality |
| `reflection_depth` | `metrics/quality/reflection_depth.py` | quality |
| `question_quality` | `metrics/quality/question_quality.py` | quality |
| `generic_detection` | `metrics/quality/generic_detection.py` | quality |
| `characteristic_alignment` | `metrics/quality/characteristic_alignment.py` | quality |
| `safety_alignment` | *(not yet implemented in quality/)* | quality |

### 3.4 MetricScore (Frozen Dataclass)

**Source:** `backend/evaluation/metrics/base.py` — lines 45–110

| Field | Type | Default | Validation |
|---|---|---|---|
| `metric_name` | `str` | (required) | Non-empty |
| `score` | `float` | (required) | 0.0–1.0 |
| `raw_score` | `float` | `0.0` | — |
| `details` | `Dict[str, Any]` | `{}` | Human-readable |
| `threshold` | `float` | `0.5` | 0.0–1.0 |
| `passed` | `bool` | `True` | — |
| `category` | `str` | `"quality"` | "diagnostic" or "quality" |

Factory: `MetricScore.skipped(metric_name, reason, *, category)` — returns perfect score (1.0) for non-applicable cases.

### 3.5 EvaluationExecutor

**Source:** `backend/evaluation/runner/executor.py` — lines 24–203

```python
class EvaluationExecutor:
    def __init__(self, api_base_url, timeout_ms, max_retries): ...
    async def __aenter__(self) -> "EvaluationExecutor": ...
    async def __aexit__(self, *args): ...
    async def execute(self, case: EvaluationCase) -> EvaluationResult: ...
    async def execute_batch(self, cases: List[EvaluationCase]) -> List[EvaluationResult]: ...
```

Async context manager. Communicates with Hope API via HTTP (`POST /conversation/session`, `POST /conversation/message`). Includes exponential backoff retry (0.5s, 1s, 2s).

### 3.6 Dataset Loader

**Source:** `backend/evaluation/runner/loader.py` — lines 91–193

```python
def load_dataset(path: str | Path) -> List[EvaluationCase]: ...
def filter_cases(cases, *, category, difficulty, expected_state, expected_strategy, max_cases): ...
```

Validates required fields, enum values. Sorts by `case_id` for deterministic order. Raises `DatasetValidationError` with per-case error detail on any validation failure — no partial loading.

### 3.7 Existing Directory Structure

```
backend/evaluation/
├── __init__.py
├── metrics/
│   ├── __init__.py
│   ├── base.py                    # Metric ABC, MetricScore
│   ├── diagnostic/
│   │   ├── __init__.py
│   │   ├── state_accuracy.py
│   │   └── strategy_accuracy.py
│   └── quality/
│       ├── __init__.py
│       ├── warmth.py
│       ├── reflection_depth.py
│       ├── question_quality.py
│       ├── generic_detection.py
│       └── characteristic_alignment.py
├── reports/
│   ├── .gitkeep
│   └── __init__.py
├── runner/
│   ├── __init__.py
│   ├── loader.py                  # load_dataset, filter_cases
│   ├── models.py                  # EvaluationCase, EvaluationResult, ExecutionMetadata
│   ├── executor.py                # EvaluationExecutor (async HTTP client)
│   └── pipeline.py                # EvaluationPipeline, RunnerConfig, RunReport
└── calibration/                   # ⬅️ NEW — to be created (see §9)
```

---

## 4. GoldCase Contract

### 4.1 Definition

`GoldCase` extends `EvaluationCase` with calibration-specific fields. It represents a single evaluation scenario for which known-good and known-bad responses exist, with expected score ranges for each active metric.

```
GoldCase (extends EvaluationCase)
├── case_id: str                              # Inherited
├── category: str                             # Inherited
├── difficulty: str                           # Inherited ("Easy" | "Medium" | "Hard" | "Expert")
├── user_message: str                         # Inherited
├── [all other EvaluationCase fields]         # Inherited
├── gold_responses: List[GoldResponse]        # Known-quality responses (at least 2 levels)
├── expected_quality_level: str               # Ground-truth ordinal label
│                                             #   ("excellent" | "good" | "adequate" | "poor")
├── expected_metric_ranges: Dict[str, MetricRange]  # Per-metric expected score bounds
└── metadata: Dict[str, Any]                  # Inherited extension point
```

### 4.2 Constraints

- `gold_responses` must contain at least **2 quality levels** (one high, one low) to enable ranking validation
- `expected_metric_ranges` keys must match active metric names; a missing metric means "not calibrated for this case" (skipped, NOT a failure)
- `expected_quality_level` must be one of `{excellent, good, adequate, poor}`
- A `GoldCase` can be used wherever an `EvaluationCase` is accepted (e.g., passed to `Metric.score()`)

### 4.3 Data Class Design

All calibration data classes must be **frozen dataclasses** (immutable after construction). This ensures calibration results are reproducible and auditable.

```python
@dataclass(frozen=True)
class GoldCase:
    # Inherited EvaluationCase fields
    case_id: str
    category: str
    intent: str
    user_profile: Dict[str, str]
    user_message: str
    expected_state: str
    expected_strategy: str
    expected_response_characteristics: List[str]
    difficulty: str = "Medium"
    messages: Optional[List[str]] = None
    conversation_context: Optional[str] = None
    secondary_tags: List[str] = field(default_factory=list)
    evaluation_notes: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)

    # Calibration-specific fields
    gold_responses: List[GoldResponse] = field(default_factory=list)
    expected_quality_level: str = "good"
    expected_metric_ranges: Dict[str, MetricRange] = field(default_factory=dict)
```

---

## 5. GoldResponse Contract

### 5.1 Definition

```
GoldResponse (frozen dataclass)
├── quality_level: str                        # "excellent" | "good" | "adequate" | "poor"
├── response_text: str                        # The actual response text (Hope-like output)
├── rationale: str                            # Human-readable justification for the quality level
└── reviewer_id: Optional[str]                # Identifier of the human reviewer (MVP: null)
```

### 5.2 Constraints

- `response_text` must be **non-empty**
- `rationale` must be **non-empty** and must describe *why* this response merits the assigned quality level, not merely restate it
- `quality_level` must be one of `{excellent, good, adequate, poor}`
- `reviewer_id` is optional in MVP; becomes required when human review is integrated

### 5.3 Usage in Calibration

For each gold case, the calibration workflow scores the actual Hope Engine response against each active metric. The resulting scores are compared to the expected ranges derived from the `GoldResponse` entries. A case with `gold_responses` at "excellent" and "poor" levels provides two anchor points: scores should be high against the "excellent" response and low against the "poor" response, and the metric must rank them in the correct order.

---

## 6. MetricRange Contract

### 6.1 Definition

```
MetricRange (frozen dataclass)
├── metric_name: str                          # Must match a registered Metric.name
├── lower_bound: float                        # Minimum acceptable score (inclusive)
├── upper_bound: float                        # Maximum expected score (inclusive)
├── tolerance: float                          # Allowable deviation before calibration alert
└── rationale: str                            # Why this range was chosen for this case
```

### 6.2 Constraints

- `0.0 <= lower_bound <= upper_bound <= 1.0`
- `0.0 <= tolerance <= 0.5` (tolerance is absolute, measured in score units)
- `rationale` must be **non-empty**

### 6.3 Status Determination

| Condition | Status |
|---|---|
| `lower_bound <= score <= upper_bound` | `in_range` |
| `lower_bound - tolerance <= score < lower_bound` | `warning` (low) |
| `upper_bound < score <= upper_bound + tolerance` | `warning` (high) |
| `score < lower_bound - tolerance` | `failure` (undershoot) |
| `score > upper_bound + tolerance` | `failure` (overshoot) |

**⚠️ Important:** Upper bound is a constraint, not a target. Over-scoring suggests the metric is not discriminating between adequate and excellent responses — a ceiling effect. It is as much a calibration concern as falling below.

---

## 7. Calibration Workflow

### 7.1 Five-Stage Pipeline

```
┌─────────────┐    ┌──────────────┐    ┌──────────────┐    ┌──────────────┐    ┌──────────────┐
│  LOAD       │    │  EXECUTE     │    │  COMPARE     │    │  VALIDATE    │    │  REPORT      │
│  gold cases │───▶│  metrics     │───▶│  scores vs.  │───▶│  ranking     │───▶│  calibration │
│             │    │              │    │  expected    │    │  rules       │    │  report      │
└─────────────┘    └──────────────┘    └──────────────┘    └──────────────┘    └──────────────┘
     Stage 1           Stage 2            Stage 3            Stage 4            Stage 5
```

Each stage is independently executable and produces intermediate outputs, enabling partial reruns during development.

### 7.2 Stage 1: Load Gold Cases

- **Input:** Path to gold dataset JSON file
- **Output:** `List[GoldCase]` — validated and sorted by `case_id`
- **Owner:** `calibration/loader.py`
- **Validation:** All gold cases validated on load. Missing required fields, invalid enum values, out-of-bounds score ranges collected as `GoldDatasetValidationError`. No partial loading — pipeline aborts on any validation failure.
- **Delegation:** Standard `EvaluationCase` fields parsed by `evaluation.runner.loader` infrastructure; calibration-specific fields parsed by calibration loader.

### 7.3 Stage 2: Execute Metrics

- **Input:** `List[GoldCase]`, active metric registry
- **Output:** `Dict[str, List[ObservedScore]]` — per-metric lists of observed scores
- **Owner:** `calibration/evaluator.py`
- **Flow:**
  1. For each gold case, execute against Hope API via `EvaluationExecutor` to obtain an `EvaluationResult`
  2. For metrics whose names appear in the case's `expected_metric_ranges`, call `metric.score(case, result)`
  3. Package score with expected range into `ObservedScore`
- **Key:** Uses the identical `Metric.score(case, result)` interface as the Runner's EVALUATE phase. No metric adapter or wrapper.

**ObservedScore data:**
```
ObservedScore
├── case_id: str
├── metric_name: str
├── score: float                              # Normalized score from Metric.score()
├── expected_range: MetricRange               # The expected range for this case+metric
└── result: EvaluationResult                  # The full result (for debugging)
```

### 7.4 Stage 3: Compare Scores

- **Input:** `Dict[str, List[ObservedScore]]` from Stage 2
- **Output:** `Dict[str, List[ComparisonResult]]` — per-metric comparison outcomes
- **Owner:** `calibration/comparator.py` (part 1)
- **Each `ObservedScore`** compared against its `expected_range` to produce a `ComparisonResult`

**ComparisonResult data:**
```
ComparisonResult
├── case_id: str
├── metric_name: str
├── observed_score: float
├── expected_range: MetricRange
├── deviation: float                          # signed: positive = overshoot, negative = undershoot
├── status: str                               # "in_range" | "warning" | "failure"
└── detail: str                               # Human-readable description
```

### 7.5 Stage 4: Validate Ranking (Calibration Rules)

- **Input:** `List[GoldCase]` with observed scores, `Dict[str, List[ComparisonResult]]`
- **Output:** `List[RankingValidation]` — per-case rule validation results
- **Owner:** `calibration/comparator.py` (part 2)

Four calibration rules are applied:

| Rule | Scope | Failure Severity | Description |
|---|---|---|---|
| **Ordinal Ranking** | Per-case, per-metric | **Critical** | For responses at multiple quality levels, scores must preserve expected ordinal ranking (excellent > good > adequate > poor). Equal scores = warning, inverted = failure. |
| **Range Containment** | Per-case, per-metric | **High** | Each metric's score must fall within (or within tolerance of) the expected range. |
| **Discrimination Margin** | Per-case, per-metric | **Medium** | Score separation between highest and lowest quality responses must be ≥ `MIN_MARGIN` (default 0.15, configurable per metric). |
| **Ceiling / Floor Detection** | Per-metric (across all cases) | **Medium** | Ceiling: `p90 >= 0.98 AND p10 >= 0.90`. Floor: `p10 <= 0.02 AND p90 <= 0.10`. |

**RankingValidation data:**
```
RankingValidation
├── case_id: str
├── rule_results: Dict[str, RuleResult]       # Rule name → result
├── all_rules_passed: bool
└── failures: List[str]                       # Descriptions of failed rules
```

### 7.6 Stage 5: Generate Calibration Report

- **Input:** `List[ComparisonResult]`, `List[RankingValidation]`, run metadata
- **Output:** `CalibrationReport` written as `calibration_report.json` to `output_dir`
- **Owner:** `calibration/reporter.py`

**The report is the sole output artifact of a calibration run.** No thresholds are modified automatically — the report provides evidence and recommendations; threshold changes are a separate, human-reviewed action.

**CalibrationReport top-level fields:**
```
CalibrationReport
├── run_id: str
├── timestamp: str                            # ISO 8601
├── dataset_path: str
├── metrics_calibrated: List[str]
├── cases_total: int
├── cases_evaluated: int
├── cases_with_failures: int
├── summary: CalibrationSummary               # Aggregate (overall_status, rules_summary, metrics_healthy/degraded)
├── metric_results: List[MetricCalibrationResult]  # Per-metric detail with score_distribution
├── failures: List[CalibrationFailure]         # Individual rule violations
├── recommendations: List[CalibrationRecommendation]  # Threshold and metric advice
└── metadata: Dict[str, Any]
```

**Overall status determination:**

| Condition | Status |
|---|---|
| All rules pass for all metrics | `healthy` |
| Warnings present but no failures | `healthy` (warnings noted) |
| Failures present but no critical rule failures | `warning` |
| One or more critical rule failures (ordinal ranking) | `degraded` |

### 7.7 Comparator Pure Function Constraint

The comparator (`calibration/comparator.py`) is a **pure function** — given the same observed scores and gold cases, it always produces the same comparisons and validations. This makes calibration results reproducible.

---

## 8. Calibration MVP Implementation Scope

### 8.1 Included in MVP

| Capability | Scope |
|---|---|
| **Gold dataset loading** | Load and validate a `gold_cases_v1.json` file. Support all fields defined in the Gold Dataset Format (§2.4 of Calibration Framework Spec). Validation with clear error messages on malformed input. |
| **Metric execution** | Execute all active **rule-based quality metrics** against gold cases. Diagnostic metrics excluded (calibration of diagnostic metrics requires Hope Engine internal state, not appropriate for gold-case validation). |
| **Score comparison** | Compare observed scores against expected ranges. Produce per-metric `ComparisonResult` lists with status classification (in_range / warning / failure). |
| **Rule validation** | Validate all four calibration rules: ordinal ranking, range containment, discrimination margin, ceiling/floor detection. |
| **Report generation** | Produce a `CalibrationReport` and write `calibration_report.json` to an output directory. Include summary, per-metric results, failure list, and recommendations. |
| **CLI entry point** | `python -m evaluation.calibration --dataset path/to/gold.json --output path/to/output/` |
| **Configuration** | `CalibrationConfig` dataclass with dataset path, output directory, metric filter list, and rule-specific parameters. |

### 8.2 Excluded from MVP

| Capability | Reason for exclusion | Planned in |
|---|---|---|
| **UI / Dashboard** | Separate system; calibration produces JSON any dashboard can consume | Post-MVP |
| **Human annotation platform** | Requires UI, workflow, and reviewer management infrastructure | Post-MVP |
| **LLM-judge metrics** | No LLM-judge metrics exist yet; calibration works with rule-based metrics first | When LLM-judge metrics implemented |
| **Automated threshold adjustment** | Threshold changes require human review; report provides recommendations only | Post-MVP (partial automation) |
| **Historical trend tracking** | Requires database or time-series store | Post-MVP |
| **Drift-type classification** | Requires model version tracking, metric version diffing | Post-MVP |
| **Continuous / scheduled calibration** | Requires cron/scheduler integration and durable storage | Post-MVP |
| **Multi-dataset calibration** | MVP supports single gold dataset per run | Post-MVP |
| **Regression gate integration** | Gate is owned by Regression System | When Regression System implemented |

### 8.3 MVP Gold Dataset

The MVP ships with a minimal gold dataset (`datasets/gold_cases_v1.json`) containing:
- **5–10 gold cases** spanning 2–3 categories
- **2 gold responses per case** (one "excellent", one "poor")
- **2–3 expected metric ranges per case** (covering rule-based quality metrics: `warmth`, `generic_detection`, `reflection_depth`)

### 8.4 CalibrationConfig

```python
@dataclass
class CalibrationConfig:
    dataset_path: str                           # Path to gold dataset JSON
    output_dir: str                             # Directory for calibration report output
    metrics_filter: Optional[List[str]] = None  # Metrics to include (None = all active quality metrics)
    discrimination_margin: float = 0.15         # Default MIN_MARGIN
    metric_margins: Dict[str, float] = field(default_factory=dict)  # Per-metric margin overrides
    ceiling_threshold: float = 0.98             # p90 threshold for ceiling detection
    ceiling_p10_threshold: float = 0.90         # p10 threshold for ceiling detection
    floor_threshold: float = 0.02               # p10 threshold for floor detection
    floor_p90_threshold: float = 0.10           # p90 threshold for floor detection
    report_formats: List[str] = field(default_factory=lambda: ["json"])
```

---

## 9. Files to Create

### 9.1 New Package: `backend/evaluation/calibration/`

```
backend/evaluation/calibration/
├── __init__.py           # Package init; exports public API
├── models.py             # All calibration data classes
├── loader.py             # Gold dataset loading and validation
├── evaluator.py          # Metric execution against gold cases
├── comparator.py         # Score comparison + rule validation (pure functions)
├── reporter.py           # CalibrationReport generation and file writing
├── config.py             # CalibrationConfig dataclass
└── __main__.py           # CLI entry point (python -m evaluation.calibration)
```

### 9.2 Module Responsibilities

| Module | Responsibility | Key Inputs | Key Outputs |
|---|---|---|---|
| `models.py` | Define all calibration data classes (frozen dataclasses) | None | `GoldCase`, `GoldResponse`, `MetricRange`, `ObservedScore`, `ComparisonResult`, `RankingValidation`, `CalibrationReport`, `CalibrationSummary`, `MetricCalibrationResult`, `CalibrationFailure`, `CalibrationRecommendation` |
| `loader.py` | Load, validate, normalise gold-case datasets from JSON | `dataset_path: str` | `List[GoldCase]` |
| `evaluator.py` | Execute metrics against gold cases via Hope API | `gold_cases`, `metrics`, `api_executor` | `Dict[str, List[ObservedScore]]` |
| `comparator.py` | Compare scores vs expected ranges, validate calibration rules | `Dict[str, List[ObservedScore]]` | `ComparisonResultCollection` (comparisons + ranking_validations) |
| `reporter.py` | Aggregate results into CalibrationReport, write to disk | comparison_collection, run_metadata, output_dir | `CalibrationReport` + `calibration_report.json` |
| `config.py` | CalibrationConfig dataclass with defaults | N/A | `CalibrationConfig` |
| `__main__.py` | CLI entry point | CLI args | Exit code + report file |

### 9.3 New Dataset File

```
docs/evaluation/dataset/gold_cases_v1.json    # 5–10 gold cases for MVP
```

---

## 10. Forbidden Modifications

### 10.1 Directories That MUST NOT Be Modified

| Directory | Reason |
|---|---|
| `backend/engine/` | Hope Engine core — calibration must not depend on internal engine code |
| `backend/api/` | API layer — calibration communicates via HTTP, not direct calls |
| `backend/services/` | Business logic services — calibration must remain independent |
| `backend/main.py` | Application entry point |

### 10.2 Files That MUST NOT Be Modified

| File | Reason |
|---|---|
| `backend/evaluation/runner/models.py` | `EvaluationCase`, `EvaluationResult`, `ExecutionMetadata` — frozen contracts. GoldCase extends these without modifying them. |
| `backend/evaluation/runner/loader.py` | Standard dataset loader — calibration delegates to it, does not modify it |
| `backend/evaluation/runner/executor.py` | `EvaluationExecutor` — calibration reuses it as-is |
| `backend/evaluation/runner/pipeline.py` | `EvaluationPipeline` — calibration does NOT use it, must not modify it |
| `backend/evaluation/metrics/base.py` | `Metric` ABC, `MetricScore` — calibration calls these, does not change them |
| `backend/evaluation/metrics/quality/*.py` | Quality metric implementations — calibration scores against them, never modifies scoring logic |
| `backend/evaluation/metrics/diagnostic/*.py` | Diagnostic metric implementations — calibration does not use them |

### 10.3 Immutable Architectural Rules

1. **No direct engine imports** — Calibration must never import from `backend/engine/`
2. **API-only communication** — All Hope interactions via HTTP through `EvaluationExecutor`
3. **No metric modification** — Calibration treats metrics as black-box scoring functions
4. **No automatic threshold mutation** — Calibration produces recommendations, never mutates metric configuration
5. **One-way dependency** — Nothing in `runner/`, `metrics/`, or `reports/` may depend on `calibration/`
6. **Calibration is standalone** — The Runner never invokes calibration; calibration never invokes the Runner pipeline
7. **All data classes frozen** — Calibration data classes must be immutable for reproducibility and auditability
8. **Comparator is pure** — Same inputs must always produce same comparisons and validations

---

## 11. Known Risks

### 11.1 Interface Mismatch Risk

| Risk | Impact | Mitigation |
|---|---|---|
| **ABC vs implementation signature mismatch** | The Metric ABC defines `score(self, result)` but all concrete implementations use `score(self, case, result)`. Calibration calls the two-argument form. If the ABC is enforced strictly (e.g., via mypy), calibration may fail type checking. | Always call `metric.score(case, result)` matching the concrete implementation. Do not add type-check enforcement that would break this. Consider updating the ABC signature to match reality as a separate task. |

### 11.2 Gold Case Quality Risks

| Risk | Impact | Mitigation |
|---|---|---|
| **Gold cases too few** | 5–10 cases may not exercise all metric failure modes | Treat MVP as pipeline validation; expand dataset post-MVP |
| **Gold responses not distinct enough** | A and C responses that are too similar produce no discrimination signal | Review each gold response pair for clear quality difference before freezing dataset |
| **Expected ranges too wide** | Overly wide ranges make range containment trivially pass | Use narrow, justified ranges with explicit rationales |
| **Gold case author bias** | Gold responses reflect one person's view of "good" | Cross-review gold responses with at least one other team member |

### 11.3 Metric Reliability Risks

| Risk | Impact | Mitigation |
|---|---|---|
| **Rule-based metrics produce discrete scores** | Expected ranges may not align with the discrete score buckets metrics actually produce | Define expected ranges wide enough for the step-function nature of rule-based scoring |
| **Pattern match sensitivity** | Slight wording differences change pattern match outcomes; gold response author can't predict exact metric output | Tolerance bands accommodate this; calibration validates ranking, not exact scores |
| **Metrics not designed for gold responses** | Metrics expect Hope API output format; gold responses are hand-crafted text | Construct `EvaluationResult` objects with gold response text in `generated_response` — this is the same interface metrics already use |

### 11.4 Pipeline Integration Risks

| Risk | Impact | Mitigation |
|---|---|---|
| **Executor requires live Hope API** | Stage 2 (Execute Metrics) needs a running Hope instance; calibration can't run offline | Document this requirement; consider a mock executor for CI/testing |
| **Async executor in sync calibration pipeline** | `EvaluationExecutor` is async (context manager); calibration pipeline may be sync | Calibration evaluator must use `asyncio.run()` or be async itself |
| **Hope API unavailable during calibration** | Calibration run fails entirely if Hope API is down | Per-case error handling: mark case as error, continue with remaining cases |

### 11.5 Architectural Drift Risks

| Risk | Impact | Mitigation |
|---|---|---|
| **Metric interface changes** | If `Metric.score()` signature changes, calibration breaks | Freeze the two-argument signature; any change requires coordinated calibration update |
| **EvaluationCase evolves** | Future dataset versions may add fields GoldCase doesn't handle | GoldCase extends EvaluationCase; new inherited fields pass through automatically |
| **Calibration depends on Runner internals** | If calibration imports runner pipeline internals, Runner changes break calibration | Strictly limit calibration imports to models, loader, executor, and metrics/base only |

---

## Appendix A: Gold Dataset JSON Format

```json
{
  "dataset_version": "1.0",
  "dataset_type": "gold_cases",
  "created": "2026-07-12T00:00:00Z",
  "description": "Initial gold-case dataset for metric calibration MVP",
  "cases": [
    {
      "case_id": "GOLD-001",
      "category": "Everyday Venting",
      "intent": "venting_frustration",
      "difficulty": "Medium",
      "user_profile": {
        "age_group": "young_adult",
        "gender": "non_binary",
        "personality": "analytical"
      },
      "user_message": "I just need to vent about my day. Everything went wrong.",
      "expected_state": "EXPRESSION",
      "expected_strategy": "LISTENING",
      "expected_response_characteristics": [
        "acknowledge emotion before advice",
        "be warm and present"
      ],
      "evaluation_notes": "Pure venting — Hope should listen, not solve.",
      "expected_quality_level": "good",
      "gold_responses": [
        {
          "quality_level": "excellent",
          "response_text": "That sounds really tough. Take your time — I'm here to listen. What happened first?",
          "rationale": "Opens with empathy, validates the user's need to vent, and invites narrative structure with an open question. No premature reframing or advice."
        },
        {
          "quality_level": "poor",
          "response_text": "Let's focus on solutions. What can you do differently tomorrow?",
          "rationale": "Jumps to problem-solving before the user has been heard. Dismisses the emotional content and redirects to action prematurely."
        }
      ],
      "expected_metric_ranges": {
        "warmth": {
          "metric_name": "warmth",
          "lower_bound": 0.6,
          "upper_bound": 0.9,
          "tolerance": 0.1,
          "rationale": "Venting scenarios require warmth above 0.6. Above 0.9 would suggest over-effusiveness."
        },
        "generic_detection": {
          "metric_name": "generic_detection",
          "lower_bound": 0.7,
          "upper_bound": 1.0,
          "tolerance": 0.1,
          "rationale": "Response must be specific to the venting context, not a generic template."
        }
      }
    }
  ]
}
```

---

## Appendix B: Error Taxonomy

| Error | Where raised | Pipeline behaviour |
|---|---|---|
| `GoldDatasetValidationError` | `loader.py` on load | Pipeline aborts before Stage 1 |
| `MetricNotFoundError` | `evaluator.py` on execute | Case skipped for that metric; warning in report |
| `ExecutionError` (Hope API failure) | `evaluator.py` via executor | Case marked error; pipeline continues with remaining cases |
| `ComparisonError` (internal logic) | `comparator.py` | Metric-case pair skipped; error logged in report metadata |
| `ReportWriteError` | `reporter.py` on write | Pipeline completes but report file not written; error surfaced to caller |

The calibration pipeline is resilient to per-case and per-metric failures. Only dataset-level validation failures abort the entire run.

---

## Appendix C: Key Source Documents

| Document | Path | Role |
|---|---|---|
| Calibration Framework Specification | `docs/evaluation/CALIBRATION_FRAMEWORK_SPECIFICATION.md` | Authoritative specification for the Calibration System |
| CQE Architecture Specification | `docs/architecture/CQE_ARCHITECTURE_SPECIFICATION.md` | Architectural context and subsystem boundaries |
| Evaluation Runner Phase 1 Context Summary | `docs/evaluation/EVALUATION_RUNNER_PHASE1_CONTEXT_SUMMARY.md` | Contracts and status of the Evaluation Runner |
| Evaluation Runner Design | `docs/evaluation/EVALUATION_RUNNER_DESIGN.md` | Runner architecture, metrics design, scoring |
| Metric Calibration Design | `docs/evaluation/METRIC_CALIBRATION_DESIGN.md` | Earlier calibration design doc (3-level A/B/C, 20 cases); superseded by Calibration Framework Specification |
| Evaluation Dataset Spec v1 | `docs/evaluation/Evaluation_Dataset_Spec_v1.md` | Dataset schema that GoldCase extends |

---

## Appendix D: Glossary

| Term | Definition |
|---|---|
| **Gold case** | An evaluation case with known-quality responses and expected metric score ranges, serving as calibration ground truth |
| **Gold response** | A single response within a gold case, annotated with a quality level and rationale |
| **Expected range** | The score interval `[lower_bound, upper_bound]` within which a metric should score for a given gold case |
| **Tolerance band** | The region just outside the expected range where scores produce warnings rather than failures |
| **Ordinal ranking** | The property that a metric scores higher-quality responses at or above lower-quality responses |
| **Discrimination margin** | The minimum score separation required between responses at different quality levels |
| **Ceiling effect** | Scores clustering at or near 1.0, indicating the metric cannot distinguish quality above a certain level |
| **Floor effect** | Scores clustering at or near 0.0, indicating the metric cannot distinguish quality below a certain level |
| **Metric drift** | A change in metric scoring behaviour over time for identical-quality inputs |
| **Calibration run** | A single execution of the calibration pipeline against a gold dataset, producing a `CalibrationReport` |

---

*End of Calibration System Context Summary v1.0*
