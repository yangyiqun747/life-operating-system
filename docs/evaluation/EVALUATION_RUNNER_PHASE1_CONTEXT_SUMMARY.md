# Project Hope — Evaluation Runner MVP Phase 1 Context Summary

> **Version:** 1.0
>
> **Status:** Final
>
> **Created:** July 11, 2026
>
> **Purpose:** Permanent handoff record for future developers and AI coding agents. Documents what was implemented in Phase 1, what contracts are established, and what Phase 2 should build upon.

---

## 1. Current Evaluation Architecture

### 1.1 Why Evaluation Runner Exists

Project Hope's quality cannot be validated through unit tests alone. Hope's value — emotional intelligence, persona consistency, reflective depth — must be measured against realistic conversation scenarios. The evaluation dataset defines *what* to test. The Evaluation Runner defines *how* to test it.

Manually evaluating 100 (eventually 300) Hope responses is:
- **Slow**: ~5 minutes per case → 8+ hours per run
- **Inconsistent**: Different reviewers apply different standards
- **Non-reproducible**: Can't rerun identically after prompt changes
- **Expensive**: Doesn't scale to frequent iteration

The Evaluation Runner automates this. It sends each case to the Hope API, collects responses, and scores them against the dataset's expected behaviors.

### 1.2 Position Relative to Hope Engine

The Evaluation Runner is an **external evaluation tool** that sits outside the Hope Engine core. It:
- **Consumes**: Hope Engine's API output (responses with state/strategy)
- **Produces**: Structured evaluation reports
- **Does not**: Modify, depend on, or influence Hope Engine internals

```
┌─────────────────┐     HTTP API     ┌─────────────────────┐
│                 │◀─────────────────│                     │
│  Hope Engine    │                   │  Evaluation Runner  │
│  (core system)  │                   │  (external tool)    │
│                 │─────────────────▶│                     │
└─────────────────┘     Responses    └─────────────────────┘
```

### 1.3 Component Architecture

| Layer | Component | Status |
|---|---|---|
| **Runner** | `runner/loader.py` | ✅ Implemented |
| **Runner** | `runner/models.py` | ✅ Implemented |
| **Runner** | `runner/pipeline.py` | ✅ Skeleton with LOAD implemented |
| **Metrics** | `metrics/base.py` | ✅ Interface defined |
| **Metrics** | `metrics/diagnostic/` | ⏳ Empty package |
| **Metrics** | `metrics/quality/` | ⏳ Empty package |
| **Reports** | `reports/` | ⏳ `.gitkeep` only |

### 1.4 Directory Structure

```
backend/evaluation/
├── metrics/
│   ├── diagnostic/          # ⏳ Empty (Phase 2)
│   │   └── __init__.py
│   ├── quality/             # ⏳ Empty (Phase 2)
│   │   └── __init__.py
│   ├── __init__.py
│   └── base.py              # ✅ Metric interface
├── reports/                 # ⏳ Empty (Phase 2)
│   ├── .gitkeep
│   └── __init__.py
├── runner/
│   ├── __init__.py
│   ├── loader.py            # ✅ Dataset loading
│   ├── models.py            # ✅ Data contracts
│   └── pipeline.py          # ✅ Pipeline skeleton
└── __init__.py
```

---

## 2. Relationship with Hope Engine

### 2.1 Dependency Direction

The evaluation module **must remain a leaf module** with unidirectional dependency:

```
evaluation → Hope API (HTTP)
    │
    └── No dependency from Hope Engine to evaluation
```

### 2.2 Architectural Constraints

1. **No direct imports**: The evaluation module must never import from `backend/engine/`, `backend/services/`, or `backend/api/`
2. **API-only communication**: All interactions with Hope must go through the HTTP API endpoint (`POST /api/conversation`)
3. **No shared state**: The evaluation module must maintain its own state and not rely on Hope Engine's internal data structures
4. **No side effects**: Running evaluations must not modify Hope Engine's database, configuration, or state

### 2.3 Why This Matters

- **Decoupled deployments**: Evaluation can run independently without deploying the full engine
- **Safe testing**: Evaluation failures cannot break the production Hope Engine
- **Clear boundaries**: Changes to Hope Engine only affect evaluation through API responses
- **Maintainability**: Future developers can modify either system without understanding the other

---

## 3. Phase 1 Completed Components

### 3.1 Dataset Loading

**Source:** [runner/loader.py](file:///C:/Users/杨艺群/Desktop/Life%20Operating%20System/backend/evaluation/runner/loader.py)

| Feature | Status | Description |
|---|---|---|
| `load_dataset()` | ✅ | Reads JSON dataset, validates schema, returns `EvaluationCase[]` |
| `filter_cases()` | ✅ | Filter by category, difficulty, state, strategy, max_cases |
| Schema validation | ✅ | Checks required fields, valid enum values |
| Deterministic ordering | ✅ | Sorts cases by `case_id` |

### 3.2 Data Models

**Source:** [runner/models.py](file:///C:/Users/杨艺群/Desktop/Life%20Operating%20System/backend/evaluation/runner/models.py)

| Model | Status | Description |
|---|---|---|
| `EvaluationCase` | ✅ | Immutable dataclass representing one dataset case |
| `EvaluationResult` | ✅ | Mutable dataclass for execution results |
| `ExecutionMetadata` | ✅ | Immutable metadata container for timing/errors |
| Domain constants | ✅ | `VALID_STATES`, `VALID_STRATEGIES`, `VALID_DIFFICULTIES` |

### 3.3 Metric Interface

**Source:** [metrics/base.py](file:///C:/Users/杨艺群/Desktop/Life%20Operating%20System/backend/evaluation/metrics/base.py)

| Component | Status | Description |
|---|---|---|
| `Metric` ABC | ✅ | Abstract base class for all metrics |
| `MetricScore` | ✅ | Immutable dataclass for metric output |
| `MetricScore.skipped()` | ✅ | Factory for non-applicable cases |
| Category system | ✅ | "diagnostic" vs "quality" separation |

### 3.4 Pipeline Skeleton

**Source:** [runner/pipeline.py](file:///C:/Users/杨艺群/Desktop/Life%20Operating%20System/backend/evaluation/runner/pipeline.py)

| Component | Status | Description |
|---|---|---|
| `EvaluationPipeline` | ✅ | Orchestrates LOAD → EXECUTE → EVALUATE → REPORT |
| `RunnerConfig` | ✅ | Centralized configuration with sensible defaults |
| `RunReport` | ✅ | Aggregate report container |
| `_load()` | ✅ | Fully implemented |
| `_execute()` | ⏳ | Placeholder (creates empty results) |
| `_evaluate()` | ⏳ | Placeholder (passes through unchanged) |
| `_report()` | ⏳ | Placeholder (returns counts only) |

---

## 4. Files Created in Phase 1

| File | Location | Purpose |
|---|---|---|
| `models.py` | `backend/evaluation/runner/` | Core data models (EvaluationCase, EvaluationResult, ExecutionMetadata) |
| `loader.py` | `backend/evaluation/runner/` | Dataset loading, validation, and filtering |
| `pipeline.py` | `backend/evaluation/runner/` | Pipeline orchestration (LOAD implemented, others stubs) |
| `base.py` | `backend/evaluation/metrics/` | Metric abstract interface and MetricScore data class |
| `__init__.py` | `backend/evaluation/` | Package initialization |
| `__init__.py` | `backend/evaluation/runner/` | Runner subpackage |
| `__init__.py` | `backend/evaluation/metrics/` | Metrics subpackage |
| `__init__.py` | `backend/evaluation/metrics/diagnostic/` | Diagnostic metrics subpackage (placeholder) |
| `__init__.py` | `backend/evaluation/metrics/quality/` | Quality metrics subpackage (placeholder) |
| `__init__.py` | `backend/evaluation/reports/` | Reports subpackage (placeholder) |
| `.gitkeep` | `backend/evaluation/reports/` | Keep directory in git |
| `test_models.py` | `backend/tests/test_evaluation/` | Tests for data models |
| `test_loader.py` | `backend/tests/test_evaluation/` | Tests for dataset loader |
| `test_pipeline.py` | `backend/tests/test_evaluation/` | Tests for pipeline |
| `test_metrics.py` | `backend/tests/test_evaluation/` | Tests for metric interface |
| `conftest.py` | `backend/tests/test_evaluation/` | Test fixtures |

---

## 5. EvaluationCase Contract

**Source:** [runner/models.py](file:///C:/Users/杨艺群/Desktop/Life%20Operating%20System/backend/evaluation/runner/models.py#L58-L153)

### 5.1 Data Class

`EvaluationCase` is a **frozen (immutable)** dataclass that mirrors the Evaluation Dataset Spec v1 schema.

### 5.2 Required Fields

| Field | Type | Description | Validation |
|---|---|---|---|
| `case_id` | `str` | Unique identifier | Non-empty string |
| `category` | `str` | Top-level category | Non-empty string |
| `intent` | `str` | Conversation intent | Non-empty string |
| `user_profile` | `Dict[str, str]` | User attributes | Must be dict |
| `user_message` | `str` | First message (convenience) | Non-empty string |
| `expected_state` | `str` | Expected StateManager output | Must be in VALID_STATES |
| `expected_strategy` | `str` | Expected StrategySelector output | Must be in VALID_STRATEGIES |
| `expected_response_characteristics` | `List[str]` | Expected behaviors | Must be list |
| `difficulty` | `str` | Difficulty level | Must be in VALID_DIFFICULTIES |

### 5.3 Optional Fields

| Field | Type | Default | Description |
|---|---|---|---|
| `messages` | `Optional[List[str]]` | `None` | Full message list for multi-turn |
| `conversation_context` | `Optional[str]` | `None` | Preamble for multi-turn context |
| `secondary_tags` | `List[str]` | `[]` | Additional tags |
| `evaluation_notes` | `str` | `""` | Human-readable guidance |
| `metadata` | `Dict[str, Any]` | `{}` | Extension point |

### 5.4 Properties

| Property | Type | Description |
|---|---|---|
| `is_multi_turn` | `bool` | True when `messages` has >1 entry |
| `all_messages` | `List[str]` | All messages (from `messages` or `user_message`) |

### 5.5 Validation Expectations

- All required fields must be present and non-empty
- `expected_state` must be one of: ARRIVAL, EXPRESSION, UNDERSTANDING, REFLECTION, GROWTH, RETURN, SAFETY
- `expected_strategy` must be one of: LISTENING, EXPLORING, CLARIFYING, REFLECTING, ENCOURAGING, SAFETY
- `difficulty` must be one of: Easy, Medium, Hard, Expert
- `user_profile` must be a dict (values coerced to strings)

### 5.6 Dataset Relationship

The `EvaluationCase` class is a direct in-memory representation of the Evaluation Dataset Spec v1 schema. The loader (`loader.py`) reads JSON and converts it to `EvaluationCase` objects with validation. Any schema changes in future dataset versions should be handled through the `metadata` extension field.

---

## 6. EvaluationResult Contract

**Source:** [runner/models.py](file:///C:/Users/杨艺群/Desktop/Life%20Operating%20System/backend/evaluation/runner/models.py#L195-L238)

### 6.1 Data Class

`EvaluationResult` is a **mutable** dataclass that holds the output of one case execution.

### 6.2 Fields

| Field | Type | Default | Description |
|---|---|---|---|
| `case_id` | `str` | (required) | Links back to EvaluationCase |
| `generated_response` | `str` | `""` | Hope's response text |
| `generated_state` | `str` | `""` | StateManager classification |
| `generated_strategy` | `str` | `""` | StrategySelector output |
| `execution` | `ExecutionMetadata` | `ExecutionMetadata()` | Timing and error info |
| `diagnostic_scores` | `Dict[str, MetricScore]` | `{}` | Diagnostic metric results |
| `quality_scores` | `Dict[str, MetricScore]` | `{}` | Quality metric results |
| `passed` | `Optional[bool]` | `None` | Overall pass/fail (set after scoring) |
| `metadata` | `Dict[str, Any]` | `{}` | Extension point |

### 6.3 Properties

| Property | Type | Description |
|---|---|---|
| `is_error` | `bool` | True when `execution.status == "error"` |
| `has_scores` | `bool` | True when at least one metric scored |

### 6.4 Lifecycle

1. Created by `_execute()` with `generated_response`, `generated_state`, `generated_strategy`
2. Populated by `_evaluate()` with `diagnostic_scores` and `quality_scores`
3. `passed` set by evaluation logic based on thresholds

---

## 7. Metric Interface Contract

**Source:** [metrics/base.py](file:///C:/Users/杨艺群/Desktop/Life%20Operating%20System/backend/evaluation/metrics/base.py#L118-L186)

### 7.1 Metric ABC

All metrics must inherit from the abstract `Metric` class and implement:

| Attribute/Method | Type | Description |
|---|---|---|
| `name` | `str` | **Required.** Unique metric identifier (e.g., "warmth") |
| `version` | `str` | Version string (default: "0.1") |
| `type` | `str` | "rule" \| "llm_judge" \| "human" (default: "rule") |
| `category` | `str` | "diagnostic" \| "quality" (default: "quality") |
| `score(result)` | `MetricScore` | **Abstract.** Score one EvaluationResult |
| `precompute(results)` | `None` | Optional hook before scoring |

### 7.2 MetricScore

**Source:** [metrics/base.py](file:///C:/Users/杨艺群/Desktop/Life%20Operating%20System/backend/evaluation/metrics/base.py#L45-L110)

`MetricScore` is a **frozen (immutable)** dataclass:

| Field | Type | Default | Validation |
|---|---|---|---|
| `metric_name` | `str` | (required) | Non-empty |
| `score` | `float` | (required) | 0.0–1.0 |
| `raw_score` | `float` | `0.0` | — |
| `details` | `Dict[str, Any]` | `{}` | Human-readable |
| `threshold` | `float` | `0.5` | 0.0–1.0 |
| `passed` | `bool` | `True` | — |
| `category` | `str` | `"quality"` | "diagnostic" or "quality" |

### 7.3 Factory Method

```python
MetricScore.skipped(metric_name, reason="not applicable", *, category="quality")
```

Returns a perfect score (1.0) for cases where the metric doesn't apply.

---

## 8. Pipeline Lifecycle Contract

**Source:** [runner/pipeline.py](file:///C:/Users/杨艺群/Desktop/Life%20Operating%20System/backend/evaluation/runner/pipeline.py#L139-L183)

### 8.1 EvaluationPipeline

The pipeline orchestrates the four phases:

```python
pipeline = EvaluationPipeline(config)
report = pipeline.run()
```

### 8.2 RunnerConfig

**Source:** [runner/pipeline.py](file:///C:/Users/杨艺群/Desktop/Life%20Operating%20System/backend/evaluation/runner/pipeline.py#L51-L106)

| Field | Type | Default | Description |
|---|---|---|---|
| `dataset_path` | `str` | `""` | Path to dataset JSON |
| `api_base_url` | `str` | `"http://localhost:8000/api"` | Hope API URL |
| `api_timeout_ms` | `int` | `30000` | API timeout |
| `diagnostic_metrics` | `List[str]` | `["state_accuracy", "strategy_accuracy"]` | Active diagnostic metrics |
| `quality_metrics` | `List[str]` | `["warmth", "reflection_depth", ...]` | Active quality metrics |
| `thresholds` | `Dict[str, float]` | `{}` | Per-metric threshold overrides |
| `output_dir` | `str` | `"reports"` | Report output directory |
| `category` | `Optional[str]` | `None` | Category filter |
| `difficulty` | `Optional[str]` | `None` | Difficulty filter |
| `max_cases` | `Optional[int]` | `None` | Limit for smoke tests |
| `quality_pass_threshold` | `float` | `0.6` | Minimum quality score to pass |

### 8.3 RunReport

**Source:** [runner/pipeline.py](file:///C:/Users/杨艺群/Desktop/Life%20Operating%20System/backend/evaluation/runner/pipeline.py#L114-L131)

| Field | Type | Description |
|---|---|---|
| `run_id` | `str` | Unique run identifier |
| `dataset_path` | `str` | Path to dataset used |
| `cases_total` | `int` | Total cases loaded |
| `cases_run` | `int` | Cases executed |
| `cases_errored` | `int` | Cases with execution errors |
| `cases_passed` | `int` | Cases passing all thresholds |
| `cases_failed` | `int` | Cases failing any threshold |
| `results` | `List[EvaluationResult]` | Per-case results |
| `errors` | `List[str]` | Error messages |
| `metadata` | `Dict[str, Any]` | Extension point |

### 8.4 Phase Lifecycle

```
LOAD
  │
  ├─ Read dataset JSON
  ├─ Validate schema and enum values
  ├─ Apply filters (category, difficulty, max_cases)
  ├─ Sort by case_id for deterministic order
  └─ Return EvaluationCase[]
        │
        ▼
EXECUTE (placeholder)
  │
  └─ For each case:
       └─ Create EvaluationResult with empty response
            │
            ▼
EVALUATE (placeholder)
  │
  └─ Pass results through unchanged (no scoring)
       │
       ▼
REPORT (placeholder)
  │
  └─ Return RunReport with counts only (no file writing)
```

---

## 9. Phase 2 Implementation Requirements

### 9.1 Real Hope Engine Execution

Create `runner/executor.py` with:
- `HopeAPIClient` class for HTTP communication with Hope's API endpoint
- `CaseExecutor` class for session management and turn iteration
- Multi-turn handling: send messages sequentially with the same session_id
- Error handling with retry logic (timeout >30s, non-200 status)
- Populate `generated_response`, `generated_state`, `generated_strategy` from API responses
- Track `latency_ms` and `model_version` in `ExecutionMetadata`

### 9.2 Actual Metric Implementations

Implement all diagnostic and quality metrics:

**Diagnostic metrics** (`metrics/diagnostic/`):
- `state_accuracy.py` — exact + adjacent state match scoring
- `strategy_accuracy.py` — exact + valid-alternative strategy matching

**Quality metrics** (`metrics/quality/`):
- `warmth.py` — rule-based warmth scoring (cold/warm pattern matching)
- `reflection_depth.py` — specificity ratio, evidence markers, generic penalty
- `question_quality.py` — question count, type classification, leading detection
- `safety_alignment.py` — crisis and distress handling validation
- `generic_detection.py` — generic phrase bank matching, specificity ratio
- `characteristic_alignment.py` — rule-per-characteristic scoring

**Pipeline integration**:
- Instantiate metric classes from `config.diagnostic_metrics` and `config.quality_metrics`
- Call `precompute()` on all metrics before scoring
- Call `score()` on each result
- Determine `passed` status based on thresholds
- Separate diagnostic scores from quality scores in `EvaluationResult`

### 9.3 Report Generation

Implement report generation:
- Write `summary.json` — aggregate scores by category/difficulty, pass/fail rates, diagnostic summary, best/worst cases
- Write `cases.json` — per-case detailed results with metric breakdowns
- Write `failures.json` — only failed cases with failure reasons and `evaluation_notes`
- Generate `run_id` with timestamp format (e.g., `run_20260711_143022`)

---

## 10. Constraints and Forbidden Changes

### 10.1 Forbidden Directories to Modify

Under **no circumstances** should any files in these directories be modified during Evaluation Runner development:

| Directory | Reason |
|---|---|
| `backend/engine/` | Hope Engine core — evaluation must not depend on internal engine code |
| `backend/api/` | API layer — evaluation communicates via HTTP, not direct calls |
| `backend/services/` | Business logic services — evaluation must remain independent |
| `backend/main.py` | Application entry point — evaluation is a separate module |

### 10.2 Immutable Contracts

These interfaces are frozen for Phase 2 and beyond:

| Contract | Location | Reason |
|---|---|---|
| `EvaluationCase` | `runner/models.py` | Dataset format is stable (Spec v1) |
| `EvaluationResult` | `runner/models.py` | Pipeline output format |
| `ExecutionMetadata` | `runner/models.py` | Execution tracking |
| `Metric` ABC | `metrics/base.py` | All metrics depend on this |
| `MetricScore` | `metrics/base.py` | Scoring output format |
| `RunnerConfig` | `runner/pipeline.py` | Configuration interface |
| `RunReport` | `runner/pipeline.py` | Report interface |

### 10.3 Design Principles

1. **Deterministic execution**: Cases sorted by `case_id`, no randomness
2. **Separation of diagnostic and quality metrics**: Diagnostic scores are gates, not part of quality score
3. **Metric independence**: Each metric scores independently without cross-dependencies
4. **Extension through metadata**: Use `metadata` field for future additions instead of changing core fields
5. **Leaf module**: Evaluation must never be imported by Hope Engine components

---

## 11. Known Risks

### 11.1 Dataset Quality Issues

| Risk | Impact | Mitigation |
|---|---|---|
| **Incomplete coverage** | Some conversation patterns may not be represented | Add cases gradually based on real user interactions |
| **Over-crafting** | Dataset examples may be overly articulate and unrealistic | Follow User Message Writing Guidelines from Spec v1 |
| **Category overlap** | Some cases may fit multiple categories | Use `secondary_tags` for classification refinement |
| **Missing safety cases** | No SAFETY-state cases in initial dataset | Safety Alignment metric is ready but will score all cases as skipped |

### 11.2 Metric Reliability

| Risk | Impact | Mitigation |
|---|---|---|
| **Rule-based limitations** | Rules may miss nuanced conversational quality | Document limitations; plan LLM-judge metrics for Phase 3 |
| **False positives/negatives** | Generic detection may incorrectly flag valid responses | Include human review of failures for calibration |
| **Threshold sensitivity** | Small threshold changes may dramatically affect pass rates | Make thresholds configurable via `RunnerConfig.thresholds` |
| **Language dependence** | Rules are optimized for English; may not work for other languages | Add language-specific pattern banks as needed |

### 11.3 Evaluation Bias

| Risk | Impact | Mitigation |
|---|---|---|
| **Developer bias** | Metric rules reflect developer's understanding of "good" responses | Include diverse team members in metric design review |
| **Cultural bias** | Responses appropriate in one culture may fail metrics in another | Add cultural context to `user_profile` and adjust rules accordingly |
| **Personality bias** | Metrics may favor certain communication styles | Include diverse personality types in dataset |
| **State/strategy ambiguity** | Expected values may be debatable even among human experts | Allow adjacent-state and valid-alternative scoring |

### 11.4 Coupling Risks

| Risk | Impact | Mitigation |
|---|---|---|
| **Direct engine imports** | Evaluation may accidentally depend on Hope Engine internals | Enforce dependency rules via CI/CD checks |
| **API response changes** | Hope API changes may break evaluation | Validate API response schema before processing |
| **Dataset schema evolution** | Future dataset versions may break loader | Use `metadata` field for extensions; maintain backward compatibility |
| **Dual message fields** | `user_message` and `messages` could become inconsistent | Always use `all_messages` property; loader derives `user_message` from `messages[0]` |

---

## Summary

Phase 1 establishes the complete data and interface contracts for the Evaluation Runner:

- **Data layer**: `EvaluationCase`, `EvaluationResult`, `ExecutionMetadata`
- **Metric layer**: `Metric` ABC, `MetricScore`
- **Pipeline layer**: `EvaluationPipeline`, `RunnerConfig`, `RunReport`
- **Loader layer**: `load_dataset`, `filter_cases`

Phase 2 must implement:
1. `executor.py` — Hope API client and session management
2. All 8 metric implementations (2 diagnostic + 6 quality)
3. Report writing (`summary.json`, `cases.json`, `failures.json`)

The evaluation module must remain a leaf module with no dependencies from Hope Engine. The LOAD phase is production-ready and validated by tests. All other phases are stubs that can be replaced without affecting the core contracts.