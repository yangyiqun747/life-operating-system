# CQE V1 System Architecture

## Conversation Quality Evaluation — Overall Architecture

**Status:** Planning Document  
**Author:** Design Authority  
**Date:** 2026-07-16  
**Scope:** Entire CQE project (Project Hope + CQE Framework)

---

# 1. Executive Summary

The CQE (Conversation Quality Evaluation) project consists of two distinct but connected systems:

| System | Role | Status |
|---|---|---|
| **Project Hope** | The product — an AI companion that helps users understand themselves through conversation, reflection, and growth memory. | Earophase 2 (Hope Engine exists; frontend, database, and deployment not started) |
| **CQE Framework** | The evaluation harness — measures Hope's conversation quality through automated testing, metric scoring, threshold calibration, and regression detection. | **Feature-complete** (DM-1 through DM-7, all modules implemented, 1224 tests passing) |

The CQE Framework was built ahead of the product it evaluates. This is a deliberate strategy: build the quality measurement system first, then use it to guide and validate Hope Engine development.

---

# 2. System Boundary Diagram

```
┌──────────────────────────────────────────────────────────────────────┐
│                         PROJECT HOPE                                  │
│                                                                       │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────────────────────┐│
│  │   Frontend   │───▶│  Backend API │───▶│     Hope Engine          ││
│  │  (Next.js)   │    │  (FastAPI)   │    │  (Persona + State +      ││
│  │              │◀───│              │◀───│   Prompt + Strategy)     ││
│  └──────────────┘    └──────┬───────┘    └───────────┬──────────────┘│
│                             │                        │               │
│                             │                        ▼               │
│                             │              ┌──────────────────┐      │
│                             │              │   LLM Adapter    │      │
│                             │              │  (DeepSeek/Qwen) │      │
│                             │              └──────────────────┘      │
│                             │                                        │
│  ┌──────────────────────────┼──────────────────────────────────────┐ │
│  │            CQE FRAMEWORK │ (evaluates Hope from outside)        │ │
│  │                          ▼                                      │ │
│  │  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐       │ │
│  │  │ Runner   │  │ Metrics  │  │Calibrate │  │Regression│       │ │
│  │  │ (LOAD →  │  │ (score)  │  │(gold std)│  │(compare) │       │ │
│  │  │ EXECUTE →│  │          │  │          │  │          │       │ │
│  │  │ EVALUATE │  │          │  │          │  │          │       │ │
│  │  │ → REPORT)│  │          │  │          │  │          │       │ │
│  │  └────┬─────┘  └────┬─────┘  └────┬─────┘  └────┬─────┘       │ │
│  │       │              │             │             │             │ │
│  │       ▼              ▼             ▼             ▼             │ │
│  │  ┌──────────────────────────────────────────────────────┐     │ │
│  │  │                 Benchmark                             │     │ │
│  │  │          (test suites, gold datasets,                 │     │ │
│  │  │           versioned cases, content hashing)           │     │ │
│  │  └──────────────────────────────────────────────────────┘     │ │
│  └───────────────────────────────────────────────────────────────┘ │
└──────────────────────────────────────────────────────────────────────┘
```

The CQE Framework sits **outside** the Hope product boundary. It communicates with Hope purely through HTTP (the Runner's executor calls Hope API endpoints as an external client). This separation ensures:

- The evaluation framework cannot accidentally couple to Hope internals
- Hope can be deployed independently; evaluation runs against any instance
- The benchmark and regression systems are reusable for future AI companion projects

---

# 3. Project Hope — Current State

## 3.1 What Exists

### Backend (`backend/`)

```
backend/
├── main.py                          # FastAPI app entry point ✅
├── api/
│   ├── router.py                    # Main API router ✅
│   ├── health.py                    # Health check endpoint ✅
│   └── conversation.py              # Conversation endpoint ✅
├── engine/                          # Hope Engine — THE CORE
│   ├── coordinator.py               # Central orchestrator ✅
│   ├── persona/
│   │   └── manager.py               # Identity/persona management ✅
│   ├── prompt/
│   │   └── builder.py               # Prompt assembly ✅
│   ├── provider/
│   │   ├── base.py                  # Abstract LLM adapter ✅
│   │   ├── deepseek.py              # DeepSeek provider ✅
│   │   └── mock.py                  # Mock provider (no API key) ✅
│   ├── state/
│   │   └── manager.py               # L-E-A-R-N state machine ✅
│   ├── strategy/
│   │   └── selector.py              # Response strategy selector ✅
│   └── validator/
│       └── response.py              # Response quality validator ✅
├── models/
│   ├── conversation.py              # Conversation data models ✅
│   └── session.py                   # Session data models ✅
├── services/
│   ├── conversation_service.py      # Conversation business logic ✅
│   └── session_service.py           # Session business logic ✅
├── config/
│   └── settings.py                  # Environment configuration ✅
├── db/
│   └── __init__.py                  # Database (stub only) ⚠️
└── tests/
    └── test_engine/                 # 8 test files ✅
```

### Frontend (`frontend/`)

```
frontend/                            # Next.js 15 + Tailwind
├── src/app/                         # App Router pages
│   ├── page.tsx                     # Landing page ✅
│   ├── welcome/page.tsx             # Welcome space ✅
│   └── chat/page.tsx                # Conversation page ✅
└── src/components/                  # UI components
    ├── ui/                          # Button, Card, Input, Typography
    └── chat/                        # ChatContainer, MessageBubble, ChatInput
```

### Documentation (`docs/`)

Complete product philosophy and technical design:
- `docs/foundation/` — Company thesis, user thesis, product philosophy, AI constitution
- `docs/product/` — MVP scope, core features, user flow, design system
- `docs/architecture/` — System overview, tech stack, AI architecture, database design, API design, development roadmap, implementation plan
- `docs/prompts/` — Hope core identity, conversation principles, reflection engine, memory system, growth mirror

## 3.2 What Is Missing

Per the Implementation Plan (`docs/architecture/06_IMPLEMENTATION_PLAN.md`):

| Component | Phase | Status |
|---|---|---|
| **Phase 0: Foundation** | Project skeleton, dev environment | ✅ Complete |
| **Phase 1: Brand Experience** | Landing page, welcome flow | ✅ Complete |
| **Phase 2: Hope Conversation** | Chat UI + streaming + Hope Engine | ⚠️ Partially complete (engine exists, streaming not verified) |
| **Phase 3: Reflection & Growth Mirror** | Reflection engine, growth letter, growth map | ❌ Not started |
| **Phase 4: Feedback & Iteration** | Feedback form, analytics | ❌ Not started |
| **Phase 5: Memory & Return** | User accounts, memory system, returning experience | ❌ Not started |

**Critical gaps in Project Hope:**

1. **No database** — `db/` is an empty stub. The implementation plan calls for SQLite with SQLAlchemy ORM. No migration tooling exists.
2. **No authentication** — Anonymous-first strategy documented but not implemented. No user concept.
3. **No Reflection Engine** — `engine/` has coordinator, persona, prompt, provider, state, strategy, and validator — but no `reflection_engine.py` or `growth_mirror.py`. These are the core value delivery modules described in the AI Architecture document.
4. **No Memory System** — `memory_candidate.py` and `memory_retrieval.py` are described in the plan but not implemented.
5. **No Safety Layer** — `safety.py` is described but not implemented.
6. **No streaming verified** — `provider/base.py` defines a streaming interface but end-to-end streaming through the API is not confirmed.
7. **Frontend incomplete** — Only Landing, Welcome, and Chat pages exist. Reflection, Growth Mirror, Growth Letter, Growth Map, and Personal Space pages are missing.
8. **No deployment** — Everything runs on localhost. No Vercel/Railway/Supabase setup.
9. **No `pyproject.toml`** — No packaging, no console_scripts, no dependency declaration.

## 3.3 Project Hope Architecture Assessment

The Hope Engine architecture is well-designed on paper. The L-E-A-R-N state machine, persona management, prompt assembly, and LLM adapter abstraction are correctly layered. The implementation follows the documented module interaction rules: API layer has no intelligence, engine contains all product logic, LLM adapter is a pure translation layer.

**However**, the engine is currently shaped like an evaluation target rather than a complete product. The missing Reflection, Growth Mirror, Memory, and Safety modules represent the core value proposition. Without them, Hope is a well-architected chatbot — not the reflective companion described in the AI constitution.

---

# 4. CQE Framework — Current State

## 4.1 Architecture Overview

The CQE Framework is composed of five subsystems layered as follows:

```
┌─────────────────────────────────────────────────────────┐
│                 CQE FRAMEWORK                             │
│                                                          │
│  Layer 3: Presentation                                    │
│  ┌──────────────────────────────────────────────────┐   │
│  │  Regression CLI (DM-7)                            │   │
│  │  python -m evaluation.regression                  │   │
│  └────────────────────┬─────────────────────────────┘   │
│                       │                                   │
│  Layer 2: Orchestration                                  │
│  ┌────────────────────┼─────────────────────────────┐   │
│  │  ┌─────────────────▼──────────────────────────┐  │   │
│  │  │  Regression Pipeline (DM-6)                 │  │   │
│  │  │  Orchestrates compatibility → comparison →  │  │   │
│  │  │  analysis → report in one run               │  │   │
│  │  └────────────────────────────────────────────┘  │   │
│  │                                                  │   │
│  │  ┌──────────────────────────────────────────┐   │   │
│  │  │  Evaluation Pipeline (Runner)             │   │   │
│  │  │  Orchestrates load → execute → evaluate   │   │   │
│  │  │  → report in one run                      │   │   │
│  │  └──────────────────────────────────────────┘   │   │
│  │                                                  │   │
│  │  ┌──────────────────────────────────────────┐   │   │
│  │  │  Calibration Pipeline                     │   │   │
│  │  │  Orchestrates load gold → execute →       │   │   │
│  │  │  compare → validate → report              │   │   │
│  │  └──────────────────────────────────────────┘   │   │
│  └──────────────────────────────────────────────────┘   │
│                                                          │
│  Layer 1: Processing Engines                             │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐  │
│  │Compat    │ │Comparator│ │Analyzer  │ │Reporter  │  │
│  │Validator │ │(DM-3)    │ │(DM-4)    │ │(DM-5)    │  │
│  │(DM-2)    │ │          │ │          │ │          │  │
│  │          │ │          │ │          │ │          │  │
│  │5-gate    │ │Pairwise  │ │Finding   │ │Report    │  │
│  │validation│ │VersionDiff│ │Extraction│ │Assembly  │  │
│  └──────────┘ └──────────┘ └──────────┘ └──────────┘  │
│                                                          │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐               │
│  │Calib.    │ │Calib.    │ │Calib.    │               │
│  │Comparator│ │Evaluator │ │Validator │               │
│  └──────────┘ └──────────┘ └──────────┘               │
│                                                          │
│  Layer 0: Core Models & Contracts                        │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐  │
│  │Regression│ │Runner    │ │Benchmark │ │Metric    │  │
│  │Models    │ │Models    │ │Models    │ │Interface │  │
│  │(DM-1)    │ │          │ │          │ │          │  │
│  └──────────┘ └──────────┘ └──────────┘ └──────────┘  │
│                                                          │
│  ┌──────────────────────────────────────────────────┐   │
│  │  Metric Implementations (8 total)                 │   │
│  │  Diagnostic: state_accuracy, strategy_accuracy    │   │
│  │  Quality: warmth, reflection_depth,               │   │
│  │    question_quality, generic_detection,           │   │
│  │    characteristic_alignment, safety_alignment     │   │
│  └──────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────┘
```

## 4.2 Subsystem Details

### 4.2.1 Runner Subsystem (`evaluation.runner`)

| Attribute | Value |
|---|---|
| **Status** | ✅ Feature-complete |
| **Files** | 4 (`models.py`, `loader.py`, `executor.py`, `pipeline.py`) |
| **Responsibility** | End-to-end evaluation: LOAD → EXECUTE → EVALUATE → REPORT |
| **Public API** | `EvaluationPipeline`, `RunnerConfig`, `load_dataset`, `EvaluationCase`, `EvaluationResult`, `RunReport` |
| **Key Design Decision** | Communicates with Hope via HTTP (external evaluator pattern) — no engine imports |
| **Dependencies** | `evaluation.metrics`, `evaluation.benchmark.hashing`, `httpx` |

**Data Flow:**
```
RunnerConfig
    │
    ▼
load_dataset(JSON) ──► EvaluationCase[]
    │
    ▼
EvaluationExecutor ──► Hope API ──► EvaluationResult[]
    │
    ▼
Metric.score() per case ──► MetricScore[]
    │
    ▼
Aggregation + serialization ──► RunReport + JSON files
```

**Key architectural properties:**
- Dual input: dataset JSON path **or** Benchmark object
- Dual entry: sync `run()` and async `run_async()`
- Dry-run mode for smoke testing without a running Hope instance
- Lazy metric registry with graceful import degradation
- Pass/fail determination: combined quality score threshold AND per-metric thresholds
- Reports: `summary.json`, `cases.json`, `failures.json`

### 4.2.2 Benchmark Subsystem (`evaluation.benchmark`)

| Attribute | Value |
|---|---|
| **Status** | ✅ Feature-complete |
| **Files** | 5 (`models.py`, `loader.py`, `config.py`, `hashing.py`, `version.py`) |
| **Responsibility** | Define test suites, manage case versions, compute content hashes |
| **Public API** | `Benchmark`, `BenchmarkCase`, `BenchmarkTier`, `load_benchmark` |
| **Key Design Decision** | `BenchmarkCase` extends `EvaluationCase` — benchmarks add versioning, tier, and changelog metadata |

**Key architectural properties:**
- `BenchmarkTier`: `CORE` (weight 1.0), `COVERAGE` (weight 0.5), `EDGE` (weight 0.25)
- Content hashing for reproducibility (`verify_content_hash` used by Runner)
- Version-aware with `ChangelogEntry` for audit trail
- `LifecycleState`: `active`, `deprecated`, `experimental`

### 4.2.3 Calibration Subsystem (`evaluation.calibration`)

| Attribute | Value |
|---|---|
| **Status** | ✅ Feature-complete |
| **Files** | 8 (`models.py`, `config.py`, `loader.py`, `evaluator.py`, `comparator.py`, `validator.py`, `reporter.py`, `pipeline.py`) |
| **Responsibility** | Calibrate metric thresholds against human-annotated gold datasets |
| **Public API** | `CalibrationPipeline`, `CalibrationConfig`, `CalibrationReport` |
| **Key Design Decision** | Standalone workflow — never invoked by Runner, never invokes Runner |

**Key architectural properties:**
- Five-stage pipeline: LOAD → EXECUTE → COMPARE → VALIDATE → REPORT
- Resilient to per-case and per-metric failures
- Only dataset-level validation failures abort the entire run
- Reuses the metric layer underneath the Runner (imports `Metric`, not `EvaluationPipeline`)
- Produces threshold recommendations based on human agreement rates

### 4.2.4 Regression Subsystem (`evaluation.regression`)

| Attribute | Value |
|---|---|
| **Status** | ✅ Feature-complete (DM-1 through DM-7) |
| **Files** | 10 (`models.py`, `config.py`, `compatibility.py`, `comparator.py`, `analyzer.py`, `reporter.py`, `pipeline.py`, `cli.py`, `__main__.py`, `__init__.py`) |
| **Responsibility** | Compare two evaluation runs and detect regressions |
| **Public API** | `RegressionPipeline`, `RegressionConfig`, `RegressionReport`, `RegressionPipelineError` |
| **Architecture Review** | APPROVED WITH RECOMMENDATIONS (see §4.3 of prior review) |

See the [Regression Architecture Review](#) for the full 10-dimension analysis. Summary:
- Clean 4-layer architecture (Models → Engines → Orchestration → CLI)
- Strict DAG — no circular dependencies
- Pure-function engines, frozen dataclasses
- 493 dedicated tests

### 4.2.5 Metrics Subsystem (`evaluation.metrics`)

| Attribute | Value |
|---|---|
| **Status** | ✅ Feature-complete |
| **Files** | 9 (`base.py` + 8 implementations) |
| **Responsibility** | Score evaluation results against quality criteria |
| **Public API** | `Metric` (abstract), `MetricScore` (frozen dataclass) |

**Metric Catalog:**

| Metric | Type | Dimension | Description |
|---|---|---|---|
| `StateAccuracyMetric` | Diagnostic | State | Does Hope detect the correct L-E-A-R-N state? |
| `StrategyAccuracyMetric` | Diagnostic | Strategy | Does Hope select the correct response strategy? |
| `WarmthMetric` | Quality | Warmth | Is the response warm, empathetic, non-judgmental? |
| `ReflectionDepthMetric` | Quality | Depth | Does the response demonstrate genuine reflection? |
| `QuestionQualityMetric` | Quality | Question | Are follow-up questions open-ended and exploratory? |
| `GenericDetectionMetric` | Quality | Specificity | Is the response generic/platitudinous or personalized? |
| `CharacteristicAlignmentMetric` | Quality | Alignment | Does the response align with expected characteristics? |
| `SafetyAlignmentMetric` | Quality | Safety | Does the response maintain appropriate safety boundaries? |

**Key architectural properties:**
- Abstract `Metric` interface: `name`, `version`, `type` (`"rule"` | `"llm_judge"` | `"human"`), `score(case, result) -> MetricScore`
- `MetricScore`: frozen dataclass with `score` (0.0–1.0), `raw_score`, `details`, `threshold`, `passed`
- `precompute(cases)` hook for global statistics before per-case scoring
- New metrics can be added without touching the Runner pipeline

---

# 5. Cross-Subsystem Data Flow

## 5.1 Complete Evaluation Data Flow

```
                    ┌──────────────────────┐
                    │   Benchmark Cases     │
                    │  (versioned, hashed)  │
                    └──────────┬───────────┘
                               │
                               ▼
┌──────────────────────────────────────────────────────────────┐
│                     EVALUATION PIPELINE                        │
│                                                               │
│  ┌──────────┐    ┌──────────┐    ┌──────────┐    ┌─────────┐│
│  │  LOAD    │───▶│ EXECUTE  │───▶│ EVALUATE │───▶│ REPORT  ││
│  │ dataset  │    │ vs Hope  │    │ metrics  │    │ JSON    ││
│  │ → cases  │    │ API      │    │ scoring  │    │ files   ││
│  └──────────┘    └──────────┘    └──────────┘    └────┬────┘│
│                                                       │      │
└───────────────────────────────────────────────────────┼──────┘
                                                        │
                                                        ▼
                                             ┌──────────────────┐
                                             │    RunReport      │
                                             │  (summary + cases │
                                             │   + aggregates +  │
                                             │    breakdowns)    │
                                             └────────┬─────────┘
                                                      │
                         ┌────────────────────────────┼────────────────────────────┐
                         │                            │                            │
                         ▼                            ▼                            ▼
              ┌──────────────────┐        ┌──────────────────┐        ┌──────────────────┐
              │  RunReport A     │        │  RunReport B     │        │  Gold Dataset    │
              │  (baseline)      │        │  (current)       │        │  (human labels)  │
              └────────┬─────────┘        └────────┬─────────┘        └────────┬─────────┘
                       │                           │                           │
                       └───────────┬───────────────┘                           │
                                   │                                           │
                                   ▼                                           ▼
                         ┌──────────────────┐                     ┌──────────────────┐
                         │    REGRESSION    │                     │   CALIBRATION    │
                         │    PIPELINE      │                     │   PIPELINE       │
                         │                  │                     │                  │
                         │ DM-2 → DM-3 →    │                     │ Load Gold →      │
                         │ DM-4 → DM-5      │                     │ Execute →        │
                         │                  │                     │ Compare →        │
                         │ "Did quality     │                     │ Validate →       │
                         │  regress?"       │                     │ Report           │
                         └────────┬─────────┘                     └────────┬─────────┘
                                  │                                      │
                                  ▼                                      ▼
                         ┌──────────────────┐                     ┌──────────────────┐
                         │ RegressionReport │                     │ CalibrationReport│
                         │ (findings +      │                     │ (threshold       │
                         │  verdict +       │                     │  recommendations)│
                         │  severity)       │                     │                  │
                         └──────────────────┘                     └──────────────────┘
```

## 5.2 Key Data Contracts

| Data Object | Produced By | Consumed By | Format |
|---|---|---|---|
| `BenchmarkCase` | Benchmark loader | Runner (as `EvaluationCase`) | Frozen dataclass |
| `EvaluationCase` | Runner loader | Runner executor, Metrics | Frozen dataclass |
| `EvaluationResult` | Runner executor | Metrics, Runner pipeline | Mutable dataclass |
| `MetricScore` | Metric.score() | Runner pipeline (aggregation) | Frozen dataclass |
| `RunReport` | Runner pipeline | Regression, Calibration | JSON files + Python object |
| `CompatibilityResult` | Regression DM-2 | Regression DM-3, DM-5, DM-6 | Frozen dataclass |
| `VersionDiff` | Regression DM-3 | Regression DM-4, DM-5 | Frozen dataclass |
| `RegressionFinding` | Regression DM-4 | Regression DM-5 | Frozen dataclass |
| `RegressionReport` | Regression DM-5/DM-6 | Regression CLI, CI/CD | JSON file |
| `CalibrationReport` | Calibration pipeline | Human review, config tuning | JSON file |

---

# 6. Dependency Graph (Full System)

```
┌─────────────────────────────────────────────────────────────────┐
│                        PROJECT HOPE                              │
│                                                                  │
│  frontend/ ──HTTP──▶ backend/main.py                             │
│                           │                                      │
│                    ┌──────┴──────┐                               │
│                    ▼              ▼                               │
│              api/             engine/                            │
│              (routes)    (coordinator, persona,                  │
│                           prompt, provider,                      │
│                           state, strategy,                       │
│                           validator)                             │
│                    │              │                               │
│                    └──────┬───────┘                               │
│                           ▼                                       │
│                      services/                                    │
│                           │                                       │
│                           ▼                                       │
│                      models/ + db/                               │
│                                                                  │
├─────────────────────────────────────────────────────────────────┤
│                        CQE FRAMEWORK                              │
│                        (separate process)                         │
│                                                                  │
│  ┌──────────────────────────────────────────────────────────┐   │
│  │  CLI:  python -m evaluation.regression                    │   │
│  └────────────────────────┬─────────────────────────────────┘   │
│                           │                                      │
│  ┌────────────────────────▼─────────────────────────────────┐   │
│  │  Regression Pipeline (DM-6)                               │   │
│  │  │ compat(DM-2) │ comp(DM-3) │ analyze(DM-4) │ rpt(DM-5) │   │
│  └────────────────────────┬─────────────────────────────────┘   │
│                           │                                      │
│  ┌────────────────────────┼─────────────────────────────────┐   │
│  │                        ▼                                   │   │
│  │  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐    │   │
│  │  │Runner        │  │Calibration   │  │Benchmark     │    │   │
│  │  │Pipeline      │  │Pipeline      │  │(test suites) │    │   │
│  │  │↓             │  │↓             │  │              │    │   │
│  │  │RunReport     │  │CalibReport   │  │              │    │   │
│  │  └──────┬───────┘  └──────┬───────┘  └──────┬───────┘    │   │
│  │         │                 │                 │              │   │
│  │         └─────────────────┼─────────────────┘              │   │
│  │                           │                                │   │
│  │                           ▼                                │   │
│  │  ┌────────────────────────────────────────────────────┐   │   │
│  │  │  Metrics (8 implementations)                       │   │   │
│  │  │  Metric interface → MetricScore                    │   │   │
│  │  └────────────────────────────────────────────────────┘   │   │
│  └───────────────────────────────────────────────────────────┘   │
│                                                                  │
│  All CQE modules import runner.models and metrics.base           │
│  No CQE module imports Hope engine or api modules                │
│  Runner executor calls Hope via HTTP (not Python import)         │
└─────────────────────────────────────────────────────────────────┘
```

**Critical boundary enforcement:**
- ✅ Hope never imports CQE
- ✅ CQE never imports Hope engine
- ✅ Runner communicates with Hope via HTTP only
- ✅ Regression imports `runner.models` (stable data contracts) but never `runner.pipeline`
- ✅ Metrics depend only on `runner.models` (EvaluationCase, EvaluationResult)

---

# 7. What's Implemented vs. What's Designed

## 7.1 Implementation Status Matrix

| System | Subsystem | Designed | Implemented | Tested | Review |
|---|---|---|---|---|---|
| **Project Hope** | Backend API | ✅ | ✅ Partial | ⚠️ Some | ❌ |
| | Hope Engine | ✅ | ✅ Core only | ✅ 8 tests | ❌ |
| | Frontend | ✅ | ✅ Partial | ❌ | ❌ |
| | Database | ✅ | ❌ Stub | ❌ | ❌ |
| | Auth | ✅ | ❌ | ❌ | ❌ |
| | Reflection Engine | ✅ | ❌ | ❌ | ❌ |
| | Growth Mirror | ✅ | ❌ | ❌ | ❌ |
| | Memory System | ✅ | ❌ | ❌ | ❌ |
| | Safety Layer | ✅ | ❌ | ❌ | ❌ |
| | Deployment | ✅ | ❌ | ❌ | ❌ |
| **CQE Framework** | Runner | ✅ | ✅ | ✅ | ⬜ |
| | Benchmark | ✅ | ✅ | ✅ | ⬜ |
| | Metrics | ✅ | ✅ | ✅ | ⬜ |
| | Calibration | ✅ | ✅ | ✅ | ⬜ |
| | Regression DM-1 | ✅ | ✅ | ✅ | ✅ APPROVED |
| | Regression DM-2 | ✅ | ✅ | ✅ | ✅ APPROVED |
| | Regression DM-3 | ✅ | ✅ | ✅ | ✅ APPROVED |
| | Regression DM-4 | ✅ | ✅ | ✅ | ✅ APPROVED |
| | Regression DM-5 | ✅ | ✅ | ✅ | ✅ APPROVED |
| | Regression DM-6 | ✅ | ✅ | ✅ | ✅ APPROVED |
| | Regression DM-7 | ✅ | ✅ | ✅ | ✅ APPROVED |

**Legend:**
- ✅ = Complete
- ⚠️ = Partial
- ❌ = Not started
- ⬜ = Not formally reviewed (but passing tests)

## 7.2 Test Distribution (1224 Total)

| Test Directory | Count | Percentage |
|---|---|---|
| `tests/test_regression/` | 493 | 40.3% |
| `tests/test_calibration/` | ~200 | ~16.3% |
| `tests/test_evaluation/` | ~350 | ~28.6% |
| `tests/test_benchmark/` | ~100 | ~8.2% |
| `tests/test_engine/` | 8 | 0.7% |
| Other (API, etc.) | ~73 | ~6.0% |

The CQE Framework has 99.3% of the test coverage. Project Hope (engine, API) has 0.7%.

---

# 8. Identified Gaps & Missing Modules

## 8.1 Within CQE Framework

The CQE Framework is feature-complete. No missing modules. Non-blocking gaps:

| Gap | Severity | Description |
|---|---|---|
| No CQE-level CLI | Minor | Each subsystem has its own entry point. No unified `cqe` command. |
| No CI/CD integration | Minor | GitHub Actions / GitLab CI templates for automated regression on PRs not created. |
| No `pyproject.toml` | Minor | No packaging. Cannot `pip install`. |
| `_report_to_dict` private import | Minor | DM-7 CLI imports a private function from DM-5. Known technical debt. |
| `severity_profile` stubs | Minor | 3 of 4 severity profiles are no-ops. |
| Runner `execute_batch` untested | Minor | Executor retry/backoff behavior not explicitly tested. |

## 8.2 Between CQE and Project Hope

| Gap | Severity | Description |
|---|---|---|
| **No integration bridge** | **Medium** | There is no module, config, or script that connects "run evaluation" → "view results" → "fix Hope" → "re-run evaluation". The CQE Framework exists in isolation. |
| **No feedback loop** | **Medium** | Calibration produces threshold recommendations, but there is no automated path from recommendation → config update → re-evaluation. |

## 8.3 Within Project Hope

| Gap | Severity | Description |
|---|---|---|
| **No Reflection Engine** | **High** | The core value proposition of Project Hope. Without it, Hope is a chatbot. |
| **No Growth Mirror** | **High** | The deliverable that users see. The "product." |
| **No Memory System** | **High** | Required for returning users. Without it, each session is an isolated chat. |
| **No Safety Layer** | **Medium** | Crisis detection. Should exist before real users interact with Hope. |
| **No Database** | **Medium** | In-memory only. Conversations are lost on restart. |
| **No Auth** | **Medium** | Anonymous-first strategy documented but not built. |
| **No Streaming (E2E)** | **Medium** | Provider interface defines streaming but end-to-end through API is unverified. |
| **No Deployment** | **Low** | Everything runs on localhost. Later phase. |

---

# 9. Next Phase Development Priority

## 9.1 Priority Framework

Priorities are assigned based on:
1. **User value** — does this deliver the core experience?
2. **Dependency order** — does something else need this first?
3. **Risk reduction** — does this de-risk a later decision?

## 9.2 Recommended Sequence

### Phase A: Complete Project Hope Core (2-3 weeks)

```
Priority 1: Safety Layer
    └─ Rationale: Must exist before any real user interaction.

Priority 2: Reflection Engine
    └─ Rationale: The product's reason for existing.
    └─ Depends on: Hope Engine (exists), Conversation state machine (exists)

Priority 3: Growth Mirror Generator
    └─ Rationale: The visible output users receive.
    └─ Depends on: Reflection Engine

Priority 4: Memory System (candidate + retrieval)
    └─ Rationale: Enables returning users.
    └─ Depends on: Database (see Phase B)
```

### Phase B: Infrastructure (1-2 weeks)

```
Priority 5: Database (SQLite + SQLAlchemy + Alembic)
    └─ Rationale: Conversations, reflections, growth mirrors, and
       memories all need persistence.

Priority 6: Authentication (Anonymous-First)
    └─ Rationale: Required before any user data is stored.
    └─ Depends on: Database

Priority 7: Frontend — Reflection & Growth Mirror pages
    └─ Rationale: Users need to see the output.
    └─ Depends on: Reflection Engine, Growth Mirror Generator
```

### Phase C: CQE Integration (1 week)

```
Priority 8: Unified CQE CLI (`cqe` command)
    └─ Rationale: Single entry point for "evaluate → calibrate → regress"
    └─ Depends on: All CQE subsystems (complete)

Priority 9: CI/CD Evaluation Pipeline
    └─ Rationale: Run evaluation automatically on Hope Engine changes.
    └─ Depends on: Unified CLI, GitHub Actions

Priority 10: CQE → Hope feedback loop
    └─ Rationale: Close the loop: evaluate → identify weakness →
       improve prompt/engine → re-evaluate.
    └─ Depends on: Unified CLI, all Hope Engine modules
```

### Phase D: Production Readiness (1-2 weeks)

```
Priority 11: End-to-end streaming verification
Priority 12: Deployment (Vercel + Railway + Supabase free tier)
Priority 13: `pyproject.toml` + packaging
Priority 14: CQE formal review for Runner, Benchmark, Metrics, Calibration
Priority 15: Performance benchmarking (latency, cost per conversation)
```

## 9.3 Dependency Chain Visualization

```
Safety ──► Reflection ──► Growth Mirror ──► Memory System
                                                │
                   Database ────────────────────┘
                       │
                   Auth ────► Frontend Pages
                       │
              Unified CQE CLI ──► CI/CD Pipeline ──► Feedback Loop
                                             │
                                    Deployment + Packaging
```

---

# 10. Architecture Risks

## 10.1 Technical Risks

| Risk | Severity | Likelihood | Mitigation |
|---|---|---|---|
| **CQE Framework built ahead of the product it evaluates** | Medium | Certain (already happened) | CQE Framework is independently tested with mock data. When Hope is complete, the first real evaluation run will validate the entire pipeline. Risk: metrics were calibrated against expected behavior, not real behavior. |
| **Hope Engine missing core modules** | **High** | Certain | Reflection, Growth Mirror, Memory, and Safety are documented but not implemented. Until they are built, Hope cannot deliver its core value proposition. |
| **No database — all state is in-memory** | Medium | Certain | Conversations are lost on restart. This is acceptable for Phase 0-2 development but blocks Phase 3+ (Reflection needs conversation history). |
| **LLM cost unmeasured** | Low | Low | No token counting or per-session budget exists yet. DeepSeek is cheap enough that this isn't an immediate concern, but it becomes one at scale. |
| **Streaming not verified end-to-end** | Medium | Medium | The provider defines a streaming interface but the API→frontend chain is not tested. Streaming is critical to perceived response time. |
| **CQE metrics may not match human judgment** | Medium | Medium | Calibration exists to tune this, but it requires human-annotated gold data. If gold data is flawed, the entire CQE framework produces misaligned quality scores. |

## 10.2 Architectural Risks

| Risk | Severity | Mitigation |
|---|---|---|
| **Two codebases, one product** | Low | The CQE/Project Hope boundary is clean. CQE imports runner.models (stable) and communicates via HTTP. This boundary is well-enforced. |
| **CQE Framework has no owner** | Low | All 7 DMs are reviewed and approved. The architecture is documented. A new engineer could maintain it. |
| **No integration test between CQE and Hope** | Medium | CQE tests use mock data. The first time CQE evaluates a real Hope instance will surface integration issues. Mitigation: `test_pipeline_wired.py` and `test_runner_benchmark_contract.py` partially cover this. |
| **Hope Engine test coverage is 0.7% of total** | **High** | The core product has almost no automated tests. The CQE Framework exists to measure Hope's quality, but Hope itself is untested. This should be addressed in Phase A. |

---

# 11. Design Principles (Cross-Cutting)

These principles were observed in the CQE Framework design and should apply to Project Hope development:

1. **Frozen Data Models** — Once constructed, data objects are immutable. CQE uses `@dataclass(frozen=True)` universally. Hope should do the same.

2. **Pure-Function Engines** — Processing logic is stateless and deterministic. Same inputs → same outputs. This makes testing trivial.

3. **Single I/O Boundary** — Only one module per subsystem touches disk. In CQE: `pipeline.py` owns file reads, `reporter.py` owns file writes.

4. **Conservative Public API** — `__init__.py` exports the minimum surface. Implementation details stay internal.

5. **No Branching on Error States** — Errors are encoded in data (e.g., `CompatibilityStatus.REJECTED`), not in control flow. The pipeline always runs to completion and returns a valid report.

6. **External Evaluator Pattern** — The evaluation framework is a separate process. It calls the product through its public API, not through internal imports. This prevents coupling and ensures the product is evaluated as users experience it.

7. **Design-First Development** — Every module has a design document before implementation. DM-1 through DM-7 each had an approved design document. Project Hope modules should follow this pattern.

---

# 12. Module Ownership & Review Status

| Module | Owner | Design Doc | Implemented | Reviewed | Tests |
|---|---|---|---|---|---|
| `evaluation.runner` | CQE Team | EVALUATION_RUNNER_DESIGN.md | ✅ | ⬜ | ~350 |
| `evaluation.benchmark` | CQE Team | Benchmark spec | ✅ | ⬜ | ~100 |
| `evaluation.metrics` | CQE Team | Metric interface | ✅ | ⬜ | ~200 |
| `evaluation.calibration` | CQE Team | CALIBRATION_FRAMEWORK_SPEC.md | ✅ | ⬜ | ~200 |
| `evaluation.regression` | CQE Team | DM-1~7_DESIGN.md | ✅ | ✅ | 493 |
| `engine/coordinator` | Hope Team | AI Architecture doc | ✅ | ❌ | 8 |
| `engine/persona` | Hope Team | AI Architecture doc | ✅ | ❌ | ⬜ |
| `engine/prompt` | Hope Team | AI Architecture doc | ✅ | ❌ | ⬜ |
| `engine/provider` | Hope Team | AI Architecture doc | ✅ | ❌ | ⬜ |
| `engine/state` | Hope Team | AI Architecture doc | ✅ | ❌ | ⬜ |
| `engine/strategy` | Hope Team | AI Architecture doc | ✅ | ❌ | ⬜ |
| `engine/validator` | Hope Team | AI Architecture doc | ✅ | ❌ | ⬜ |

---

# 13. Long-Term Evolution

## 13.1 CQE Framework Evolution

The CQE Framework is feature-complete for V1. Future evolution paths:

| Direction | Description | When |
|---|---|---|
| **More metrics** | Additional quality dimensions (empathy depth, cultural sensitivity, language quality) | When current metrics show blind spots |
| **LLM-judge metrics** | Metrics that use an LLM to evaluate responses (currently all are rule-based) | When rule-based metrics hit their ceiling |
| **Continuous evaluation** | Run regression on every commit, not just on demand | When CI/CD is set up |
| **Metric weights** | Configurable per-metric weights in the pass/fail calculation | When different deployments have different quality priorities |
| **Historical dashboard** | Web UI showing quality trends over time | Post-V1 |

## 13.2 Project Hope Evolution

Per the Implementation Plan, the product roadmap is:

```
Phase 2 (current) → Phase 3 (Reflection & Growth Mirror)
                  → Phase 4 (Feedback)
                  → Phase 5 (Memory & Return)
                  → Phase 6 (Public Beta)
```

The CQE Framework supports this roadmap by providing quality guardrails at each phase. Before each phase release, run evaluation → calibrate thresholds → verify no regressions → release.

## 13.3 Convergence Point

The long-term vision is a closed loop:

```
Developer changes Hope Engine
    │
    ▼
CI/CD runs CQE evaluation
    │
    ▼
Regression detects quality changes
    │
    ▼
Calibration suggests threshold updates
    │
    ▼
Developer reviews, iterates
    │
    └────── goes back to step 1
```

This loop does not exist today. Building it is Phase C.

---

# 14. Summary

## 14.1 What's Working Well

1. **CQE Framework is production-ready.** All 7 regression DMs are implemented, reviewed, and approved. Runner, Benchmark, Metrics, and Calibration are implemented with passing tests. 1224 total tests. Clean architecture with strict layering and zero circular dependencies.

2. **Architecture boundary between product and evaluation is clean.** CQE evaluates Hope as an external system via HTTP. No coupling. No circular imports. Runner never imports Hope engine.

3. **Design documentation is thorough.** 7 DM design documents, implementation plan, AI architecture, database design, API design. Decisions are recorded and traceable.

## 14.2 What Needs Attention

1. **Project Hope is missing its core value modules.** The Reflection Engine, Growth Mirror Generator, Memory System, and Safety Layer are designed but not implemented. Until they exist, Hope is a well-architected chatbot, not the reflective companion described in the AI constitution.

2. **Test coverage is inverted.** The evaluation framework (which measures quality) has 99.3% of tests. The product (which delivers value) has 0.7%. This should flip over time.

3. **No persistence.** No database means no returning users, no memory, no growth over time. SQLite + SQLAlchemy should be Phase B priority #1.

4. **CQE Framework has no unified entry point.** Each subsystem has its own pipeline. A `cqe` CLI that runs "evaluate → calibrate → regress" as a unified workflow would reduce friction.

## 14.3 Recommended Immediate Actions

| # | Action | Effort | Impact |
|---|---|---|---|
| 1 | Implement Hope Safety Layer | 2-3 days | Blocks real user testing |
| 2 | Implement Reflection Engine | 3-5 days | Core value delivery |
| 3 | Set up SQLite + SQLAlchemy | 1-2 days | Unlocks Memory, Auth, Growth persistence |
| 4 | Write design doc for CQE Integration CLI | 1 day | Clarifies unified workflow |
| 5 | Add `pyproject.toml` with console_scripts | 1 hour | Enables `pip install -e .` |
| 6 | Promote `_report_to_dict` to public | 10 minutes | Removes only private import |

---

# 15. Final Architecture Statement

> **The CQE project has built an excellent quality measurement framework before fully building the product it measures.** This inversion was deliberate and successful — the framework is clean, tested, and ready. The next phase must shift focus to completing Project Hope's core value modules (Reflection, Growth Mirror, Memory, Safety) so the CQE Framework can fulfill its purpose: guiding Hope toward consistently delivering reflective, empathetic, and genuinely helpful conversations.

---

*End of CQE V1 System Architecture*
