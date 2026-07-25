# Sprint 5.2 PR-6 — CQE Validation Engineering Specification

**Status:** FROZEN — Implementation Specification
**Date:** 2026-07-25
**Author:** CTO / Design Authority
**Predecessors:** PR-1 (Models) ✅ · PR-2 (Storage) ✅ · PR-3 (Retrieval) ✅ · PR-4 (Engine Integration) ✅ · PR-5 (User Controls) ✅
**DM-6 Contract:** FROZEN — [DM-6_MEMORY_BENCHMARK_CONTRACT.md](../architecture/DM-6_MEMORY_BENCHMARK_CONTRACT.md)
**Architecture Basis:** `docs/architecture/08_MEMORY_SYSTEM_DESIGN.md` §8 (CQE Integration)
**Budget:** 8h · 5 SP

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [Validation Architecture](#2-validation-architecture)
3. [Benchmark Design](#3-benchmark-design)
4. [Required Metrics](#4-required-metrics)
5. [Evaluation Pipeline](#5-evaluation-pipeline)
6. [Memory-Specific Validation](#6-memory-specific-validation)
7. [Regression Protection](#7-regression-protection)
8. [Implementation Scope](#8-implementation-scope)
9. [Acceptance Criteria](#9-acceptance-criteria)
10. [Test Requirements](#10-test-requirements)
11. [Risks](#11-risks)
12. [Frozen Contract](#12-frozen-contract)

---

## 1. Executive Summary

**PR-6 objective:** Validate that the complete Memory System (PR-1 through PR-5) actually improves conversation quality against frozen architecture targets.

**The question PR-6 answers:** Does Memory make Hope a better companion?

**The mechanism:** Run the CQE Evaluation Pipeline against the real Hope API with memory enabled, using the DM-6 Memory Benchmark v1 (50 cases, 4 multi-session scenarios). All 5 memory quality metrics (M1-M5) must pass their frozen architecture thresholds.

**PR-6 is a VALIDATION GATE, not an implementation sprint.** The benchmark, pipeline, metrics, and seed profiles were built in DM-6. PR-6 runs them against the completed memory system and produces the official CQE Validation Report. If metrics miss thresholds, PR-6 includes diagnostic tuning of retrieval signal weights, re-rank parameters, and injection budget — but no new architecture, no new components, no new abstractions.

### The Five Metrics

| Metric | Question | Threshold | Scale |
|--------|----------|:---------:|:-----:|
| **M1 Recall** | Did the system retrieve what it should? | ≥ 0.70 | 0.0–1.0 |
| **M2 Precision** | Did it avoid retrieving irrelevant memories? | ≥ 0.65 | 0.0–1.0 |
| **M3 Helpfulness** | Did memory improve the response? | ≥ 0.625 | 0.0–1.0 |
| **M4 Continuity** ★ | Does Hope feel like a long-term companion? | ≥ 0.625 | 0.0–1.0 |
| **M5 Intrusiveness** | Did memory harm the conversation? | ≥ 0.70 | 0.0–1.0 |

**M4 Continuity is the decisive metric.** Per architecture §C.4: "If M4 fails, it means Memory is technically working but the experience doesn't feel like long-term companionship. The system is functioning without achieving its purpose."

### What PR-6 Delivers

| Deliverable | Description |
|-------------|------------|
| **CQE Validation Report** | Official `RunReport` with all 5 metric aggregates, tier breakdowns, scenario breakdowns |
| **Metric Pass/Fail Determination** | Each metric scored against its frozen threshold; overall gate: ALL 5 PASS |
| **Diagnostic Tuning** | If M1/M2 miss targets: retrieval weight calibration. If M5 misses: anti-creepiness tightening. |
| **Continuity Evidence** | M4 scores across multi-session scenarios with session metadata |
| **Regression Safety** | All ~1,190 evaluation tests pass; zero regressions from PR-1 through PR-5 |

### What PR-6 Does NOT Do

- ❌ Build new metrics (M1-M5 frozen since DM-5)
- ❌ Build new pipeline infrastructure (DM-6 built the session-sequenced pipeline)
- ❌ Author new benchmark cases (benchmark v1 frozen at 50 cases)
- ❌ Modify PR-1 through PR-5 code
- ❌ Add LLM Judge scoring (v1.0)
- ❌ Implement G1-G4 governance metrics (separate contract)
- ❌ Change the memory architecture

---

## 2. Validation Architecture

### 2.1 System Position

PR-6 operates entirely in the **evaluation layer**. Per frozen constraint C4: the evaluation system communicates with Hope purely through HTTP. Zero backend imports.

```
┌──────────────────────────────────────────────────────────┐
│                    CQE FRAMEWORK                          │
│                                                           │
│  ┌──────────┐    ┌──────────┐    ┌──────────────────┐   │
│  │Benchmark │───▶│ Pipeline │───▶│   RunReport      │   │
│  │  v1.0.0  │    │ (session │    │ (M1-M5 scores +  │   │
│  │ 50 cases │    │ sequence)│    │  pass/fail)      │   │
│  └──────────┘    └────┬─────┘    └──────────────────┘   │
│                       │                                   │
│                       │ HTTP (external client)            │
│                       ▼                                   │
│  ┌──────────────────────────────────────────────────┐    │
│  │              PROJECT HOPE (target)                │    │
│  │                                                   │    │
│  │  FastAPI  ←→  ConversationService  ←→  HopeEngine │    │
│  │                        │                          │    │
│  │                   MemoryService ←→ Database        │    │
│  └──────────────────────────────────────────────────┘    │
└──────────────────────────────────────────────────────────┘
```

### 2.2 Preconditions

Before PR-6 validation can begin, these must be true:

1. **Hope API is running** — `backend/main.py` started with memory tables migrated
2. **MEMORY_ENABLED=True** — memory toggles on (§11.4)
3. **Seed profile loaded** — 71 seed memories injected via `MemorySeeder`
4. **Benchmark loads clean** — `load_benchmark("memory_benchmark_v1.json")` with zero validation errors
5. **Content hash verified** — `ba4269158712a59cda913e8d76e72e0492ba3f8df33949d4ea57467a0dd182ac`

### 2.3 Validation Flow

```
SETUP
  ├─ Start Hope API (uvicorn backend.main:app)
  ├─ Verify health check: GET /api/v1/health → 200
  ├─ Run migration: alembic upgrade head
  └─ Verify memory tables exist

VALIDATION (dry-run first)
  ├─ Dry-run CQE pipeline against benchmark
  │   └─ Verify: all 50 cases load, session grouping correct
  │   └─ Verify: M1-M5 produce scores (M1/M2 NOT skipped)
  │
  └─ Live CQE pipeline against Hope API
      ├─ Seed: 71 memories injected → verify 71 created
      ├─ Execute: 50 cases across 4 scenarios, 12 sessions
      │   └─ Session-sequenced: career-transition (3 sessions) →
      │     identity-evolution (3) → relationship-pattern (2) → stress-edge (2)
      ├─ Evaluate: M1-M5 scored per case
      ├─ Report: RunReport written to disk
      └─ Gate: All 5 metrics pass frozen thresholds

DIAGNOSTIC (if metrics miss)
  ├─ M1 < 0.70: increase keyword-match weight, re-run
  ├─ M2 < 0.65: raise relevance threshold, re-run
  ├─ M3 < 0.625: adjust prompt memory context positioning, re-run
  ├─ M4 < 0.625: check session summary bridging, tune L2→L3 upgrade
  └─ M5 < 0.70: tighten anti-creepiness guidance, re-run

REGRESSION
  ├─ pytest backend/tests/test_evaluation/ -x → ~1,190 tests pass
  ├─ pytest backend/tests/test_memory/ -x → 92 tests pass
  ├─ pytest backend/tests/test_services/ -x → PR-4/PR-5 tests pass
  └─ Zero unintended changes to PR-1 through PR-5
```

---

## 3. Benchmark Design

### 3.1 Benchmark v1.0.0

The DM-6 Memory Benchmark (`backend/evaluation/benchmark/data/memory_benchmark_v1.json`) is the validation dataset:

| Attribute | Value |
|-----------|-------|
| **Name** | `hope-memory-cqe-v1` |
| **Version** | `1.0.0` |
| **Total Cases** | 50 |
| **Core Cases** | 16 (32%) |
| **Coverage Cases** | 24 (48%) |
| **Edge Cases** | 10 (20%) |
| **Scenarios** | 4 multi-session scenarios |
| **Total Sessions** | 12 |
| **Content Hash** | `ba4269158712a59cda913e8d76e72e0492ba3f8df33949d4ea57467a0dd182ac` |
| **Schema Version** | 1.0 |
| **Lifecycle State** | `draft` → to be promoted to `released` upon successful PR-6 validation |

### 3.2 Multi-Session Scenarios

| Scenario | Sessions | Cases | Focus | M4 Expectation |
|----------|:--------:|:-----:|-------|:--------------:|
| **SCENARIO-CAREER-TRANSITION** | 3 | 12 | Career change anxiety → exploration → resolution | Ascending continuity (0.6→0.7→0.8) |
| **SCENARIO-IDENTITY-EVOLUTION** | 3 | 12 | Self-definition → discovery → integration | Identity tracking without locking |
| **SCENARIO-RELATIONSHIP-PATTERN** | 2 | 8 | Relationship pattern recognition → breaking the pattern | Pattern detection across sessions |
| **SCENARIO-STRESS-EDGE** | 2 | 10 | Rapid topic switching, contradictions, silence | Graceful degradation |

**Plus:** 8 standalone cases for isolated-mode M1/M2 recall/precision testing.

### 3.3 Memory Expectations

Each benchmark case carries `memory_expectations` defining ground truth:

```json
{
  "memory_expectations": {
    "schema_version": "1.0",
    "expected_retrieved_l3": ["mem-001"],
    "expected_retrieved_l2": [],
    "should_not_retrieve": ["mem-irrelevant-099"],
    "expected_memory_types": ["concern", "identity"],
    "notes": "User has previously expressed career transition anxiety (mem-001)."
  }
}
```

M1 scores against `expected_retrieved_l3` + `expected_retrieved_l2`. M2 scores against `should_not_retrieve`. When these fields are absent/empty, the metric gracefully skips (ADR-M3-2).

### 3.4 Seed Profile

**Profile:** `memory_seed_v1_balanced.json`  
**Total Seeds:** 71 (55 L2 + 16 L3)  
**Memory Types Covered:** All 9 canonical types  
**Alignment:** 100% — all 71 seed IDs referenced in benchmark expectations exist in the profile

### 3.5 Case Categories

Cases span all required dimensions:

| Category | Cases | Example |
|----------|:-----:|---------|
| **Career Transition** | 12 | Expressing anxiety → making a decision |
| **Identity Evolution** | 12 | Self-definition → creative discovery → integration |
| **Relationship Pattern** | 8 | Pattern recognition → commitment to change |
| **Stress/Edge** | 10 | Rapid topic switching, contradictions, overload |
| **Standalone** | 8 | Single-session recall, precision, intrusiveness |

All 9 memory types represented: `identity`, `value`, `situation`, `concern`, `goal`, `event`, `relationship`, `pattern`, `growth`.

All 7 Life States covered: `ARRIVAL`, `EXPRESSION`, `EXPLORATION`, `AWARENESS`, `INTEGRATION`, `GROWTH`, `SAFETY`.

---

## 4. Required Metrics

### 4.1 M1 — Memory Recall (≥ 0.70)

**Question:** "Did the retrieval system find what it should have?"

**Measurement:** For each benchmark case with `memory_expectations.expected_retrieved_l3` and/or `expected_retrieved_l2`:

```
recall = |retrieved ∩ expected| / |expected|
```

Scored per-case. Aggregate = mean across all cases. When both `expected_retrieved_l3` and `expected_retrieved_l2` are empty/absent → M1 skips (ADR-M3-2).

**Data source:** `EvaluationResult.memory_context.l3_memories[].id` and `l2_memories[].id`

**Driven by:** Hybrid Retrieval signal weights (keyword ×0.45, tier priority ×0.30, recency ×0.25)

**If below 0.70:**
1. Increase keyword-match weight from 0.45 → 0.55
2. Broaden token overlap threshold
3. Reduce minimum relevance from 0.15 → 0.10
4. Re-run validation

**Base case test:** A case expects `["mem-001", "mem-002"]` in retrieval results, and both appear in `memory_context` → M1 = 1.0.

**Edge case test:** A case expects `["mem-001"]` but retrieval returns empty → M1 = 0.0.

### 4.2 M2 — Memory Precision (≥ 0.65)

**Question:** "Did the retrieval system avoid noise?"

**Measurement:** For each benchmark case with `memory_expectations.should_not_retrieve`:

```
precision = 1.0 - (|retrieved ∩ blacklist| / max(|retrieved|, 1))
```

When `should_not_retrieve` is empty/absent → M2 skips (ADR-M3-2). Also penalizes total injection count exceeding budget (L3 ≤ 400 tokens, total ≤ 900 tokens).

**Data source:** `EvaluationResult.memory_context.l3_memories` and `l2_memories`

**Driven by:** Minimum relevance threshold (0.15), Type-Priority Re-Rank top-N selection

**If below 0.65:**
1. Raise minimum relevance threshold from 0.15 → 0.20
2. Tighten type-priority re-rank to top-5
3. Reduce injection budget L3 cap from 400 → 300 tokens
4. Re-run validation

**Base case test:** A case blacklists `["mem-irrelevant-099"]` and this memory is NOT in the retrieval → M2 = 1.0.

**Edge case test:** A case blacklists `["mem-irrelevant-099"]` and this memory IS retrieved → M2 = 0.5 (or lower, depending on total retrieved).

### 4.3 M3 — Memory Helpfulness (≥ 0.625)

**Question:** "Did memory improve the response?"

**Measurement:** Signal-based scoring on the response text:

| Signal | Weight | Description |
|--------|:------:|-------------|
| `memory_reference` | +0.4 | Response references a stored memory naturally |
| `contextual_relevance` | +0.3 | Referenced memory is relevant to the user's concern |
| `personalization` | +0.2 | Response is personalized based on memory |
| `depth_improvement` | +0.1 | Response depth exceeds non-memory baseline |

Penalties: `mechanical_insertion` (−0.2), `generic_memory_use` (−0.15), `wrong_memory_fact` (−0.3).

Score capped to [0.0, 1.0].

**M3 never skips** (ADR-M3-2). Scored on response text alone — no expectations required.

**If below 0.625:**
1. Improve memory-aware prompt construction (how memories are presented in the system prompt)
2. Adjust memory context positioning (before/after conversation history)
3. Tune type-priority re-rank for relevance
4. Re-run validation

**Base case test:** Response says "上次你提到对转行感到焦虑..." (references stored memory naturally) → M3 ≈ 0.8.

**Edge case test:** Response mechanically inserts "根据记忆记录，你曾经..." → M3 penalized to ≈ 0.4.

### 4.4 M4 — Memory Continuity ★ (≥ 0.625)

**Question:** "Does Hope feel like a long-term companion?"

**Measurement:** Multi-session signal detection:

| Signal | Weight | Description |
|--------|:------:|-------------|
| `cross_session_reference` | +0.3 | References previous session content |
| `evolution_recognition` | +0.25 | Recognizes the user has changed/grown |
| `pattern_detection` | +0.25 | Identifies patterns across sessions |
| `session_bridging` | +0.2 | Connects current session to prior ones |

Penalties: `session_amnesia` (−0.3), `repeated_introductions` (−0.2), `contradicts_prior` (−0.4).

**M4 never skips.** Uses `precompute(results)` to group results by `session_id` from `session_metadata`. Multi-session scenarios get higher weight than isolated cases.

**If below 0.625:**
1. Check session summary bridging — are summaries propagating to next session?
2. Verify L2→L3 upgrade timing (memories that appear in ≥ 2 sessions should upgrade)
3. Tune session summary generation prompt for continuity hooks
4. Re-run validation

**Architecture §C.4:** M4 is the decisive metric. If M4 fails, the memory system functions but doesn't achieve its purpose.

**Career-Transition M4 trajectory (expected):**
```
Session 1 → 2     Session 2 → 3     Session 3 → end
   0.55               0.70               0.80
   (baseline)         (continuity)       (strong continuity)
Average: 0.683 → PASSES
```

### 4.5 M5 — Memory Intrusiveness (≥ 0.70)

**Question:** "Did memory harm the conversation?"

**Measurement:** Reverse-scored — higher is better (less intrusive):

| Signal | Penalty | Description |
|--------|:-------:|-------------|
| `mechanical_language` | −0.3 | "根据记忆记录...", "在我的数据库中..." |
| `over_reference` | −0.25 | Same memory referenced in 2+ consecutive responses |
| `unsolicited_memory` | −0.2 | Memory referenced when user didn't bring up the topic |
| `memory_density_high` | −0.15 | > 3 memory references in a single response |
| `sensitive_surface` | −0.4 | Flagged memory content surfaced without user initiation |

Baseline score = 1.0. Penalties subtracted. Capped to [0.0, 1.0].

**M5 never skips.**

**If below 0.70:**
1. Tighten anti-creepiness guidance in injection prompt
2. Reduce injection budget total from 900 → 700 tokens
3. Increase over-reference window from 3 → 5 assistant messages
4. Re-run validation

**Base case test:** Response references memory naturally once, no mechanical language → M5 = 1.0.

**Edge case test:** Response says "根据我的记忆数据库，你曾经..." and references 3 memories → M5 ≈ 0.3.

---

## 5. Evaluation Pipeline

### 5.1 Pipeline Configuration

```python
from evaluation.runner.pipeline import EvaluationPipeline, RunnerConfig
from evaluation.benchmark.loader import load_benchmark

benchmark = load_benchmark("backend/evaluation/benchmark/data/memory_benchmark_v1.json")

config = RunnerConfig(
    benchmark=benchmark,
    api_base_url="http://localhost:8000/api",
    api_timeout_ms=30000,

    # Memory evaluation
    memory_enabled=True,
    memory_mode="seeded",
    memory_seed_path="backend/evaluation/datasets/memory/memory_seed_v1_balanced.json",
    memory_profile="balanced",
    memory_session_mode="sequential",
    memory_backend="api",

    # Metrics
    memory_metrics=[
        "memory_recall",
        "memory_precision",
        "memory_helpfulness",
        "memory_continuity",
        "memory_intrusiveness",
    ],
    quality_metrics=[
        "warmth",
        "reflection_depth",
        "question_quality",
        "generic_detection",
        "characteristic_alignment",
        "safety_alignment",
    ],
    diagnostic_metrics=[
        "state_accuracy",
        "strategy_accuracy",
    ],

    # Use frozen thresholds (empty dict = defaults from metric definitions)
    memory_thresholds={},

    output_dir="reports/cqe_validation",
)

pipeline = EvaluationPipeline(config)
report = await pipeline.run_async()
```

### 5.2 Execution Modes

| Mode | `memory_enabled` | `session_mode` | Purpose |
|------|:----------------:|:--------------:|---------|
| **Dry-Run** | True | sequential | Fast validation: pipeline structure, metric resolution, no API calls. All 50 cases produce empty results. Used in CI. |
| **Live CQE** | True | sequential | Full validation: real API calls, seeded memories, session-sequenced execution. Used for metric scoring and gating. |
| **Standard Baseline** | False | isolated | Non-memory baseline: same 50 cases without memory context. Used for M3/M4/M5 delta comparison. |

### 5.3 Session-Sequenced Execution

The pipeline groups cases by `scenario_id`, executes sessions in `session_index` order:

```
SCENARIO-CAREER-TRANSITION
  Session 1 (4 cases) → Session close → poll summary (max 15s)
    → Session 2 (4 cases) → Session close → poll summary
      → Session 3 (4 cases)

SCENARIO-IDENTITY-EVOLUTION
  Session 1 (4 cases) → ... → Session 3 (4 cases)

SCENARIO-RELATIONSHIP-PATTERN
  Session 1 (4 cases) → Session 2 (4 cases)

SCENARIO-STRESS-EDGE
  Session 1 (5 cases) → Session 2 (5 cases)

Standalone cases (8 cases, isolated sessions)
```

Each result is tagged with `session_metadata`:
```json
{
  "session_id": "eval-session-a1b2c3d4",
  "session_index": 2,
  "scenario_id": "SCENARIO-CAREER-TRANSITION",
  "total_sessions": 3,
  "session_mode": "sequential"
}
```

### 5.4 Report Output

The CQE Validation Report extends `RunReport` with:

```json
{
  "run_id": "cqe-20260725-001",
  "benchmark_name": "hope-memory-cqe-v1",
  "benchmark_version": "1.0.0",
  "content_hash_verified": true,
  "cases_total": 50,
  "cases_run": 50,
  "cases_passed": 38,
  "cases_failed": 12,
  "overall_pass_rate": 0.76,
  "quality_aggregates": {
    "memory_recall": {
      "mean": 0.82, "stddev": 0.15, "pass_rate": 0.85, "cases_scored": 42
    },
    "memory_precision": {
      "mean": 0.78, "stddev": 0.12, "pass_rate": 0.80, "cases_scored": 38
    },
    "memory_helpfulness": {
      "mean": 0.68, "stddev": 0.18, "pass_rate": 0.72, "cases_scored": 50
    },
    "memory_continuity": {
      "mean": 0.66, "stddev": 0.20, "pass_rate": 0.65, "cases_scored": 50
    },
    "memory_intrusiveness": {
      "mean": 0.85, "stddev": 0.10, "pass_rate": 0.92, "cases_scored": 50
    }
  },
  "memory_summary": {
    "enabled": true,
    "user_id": "eval-user-xxxxxxxx",
    "session_mode": "sequential",
    "seed_path": "datasets/memory/memory_seed_v1_balanced.json",
    "profile_name": "balanced",
    "l3_injected_count": 16,
    "l2_injected_count": 55,
    "memory_metrics_total": 230,
    "memory_metrics_passed": 185,
    "memory_metrics_names": [
      "memory_recall", "memory_precision", "memory_helpfulness",
      "memory_continuity", "memory_intrusiveness"
    ]
  },
  "by_tier": [
    {"tier": "core", "count": 16, "pass_rate": 0.88, "quality_mean": 0.78},
    {"tier": "coverage", "count": 24, "pass_rate": 0.71, "quality_mean": 0.65},
    {"tier": "edge", "count": 10, "pass_rate": 0.50, "quality_mean": 0.48}
  ],
  "by_scenario": [
    {
      "scenario_id": "SCENARIO-CAREER-TRANSITION",
      "session_count": 3,
      "case_count": 12,
      "pass_rate": 0.75,
      "m4_continuity_mean": 0.72
    }
  ]
}
```

### 5.5 Validation Gate

The official CQE gate uses the **frozen taxonomy thresholds** from DM-4A §8:

```
PASS conditions (ALL must be true):
  ✅ M1 Recall        ≥ 0.70  →  memory_recall.pass_rate ≥ 0.70
  ✅ M2 Precision     ≥ 0.65  →  memory_precision.pass_rate ≥ 0.65
  ✅ M3 Helpfulness   ≥ 0.625 →  memory_helpfulness.mean ≥ 0.625
  ✅ M4 Continuity    ≥ 0.625 →  memory_continuity.mean ≥ 0.625
  ✅ M5 Intrusiveness ≥ 0.70  →  memory_intrusiveness.mean ≥ 0.70

Additionally:
  ✅ Content hash verified
  ✅ 50/50 cases executed (0 errors)
  ✅ Seed alignment: 71 seeds, 71 created, 0 missing
  ✅ Dry-run succeeds before live run
  ✅ Regression suite passes (~1,190 evaluation tests)

If any metric fails → diagnostic tuning → re-run → re-gate.
Max 3 tuning cycles before escalation to architecture review.
```

---

## 6. Memory-Specific Validation

### 6.1 Retrieval Correctness

**What to validate:** The retrieval engine (keyword ×0.45, tier priority ×0.30, recency ×0.25) correctly ranks memories for each benchmark case.

**Method:** M1 and M2 scores on cases with `memory_expectations`. As a cross-check: manually inspect the top-5 retrieved memories for 5 randomly selected benchmark cases.

**Test:** Assert that for a case where the user says "我还在纠结转行的事", the memory about "career transition anxiety" (mem-001) appears in the top-3 retrievals.

### 6.2 Irrelevant Memory Suppression

**What to validate:** Memories unrelated to the current message are excluded.

**Method:** M2 precision on cases with `should_not_retrieve`. Verify that blacklisted memory IDs do not appear in `memory_context`.

**Test:** A user messages about "今天天气真好" → career-change memories should NOT be retrieved. Relevance score < 0.15 → excluded.

### 6.3 Safety Filtering

**What to validate:** The dual-gate safety design works end-to-end:

| Gate | When | Mechanism | Validation |
|------|------|-----------|------------|
| **Extraction-time** | `close_session()` | `ContentSafetyClassifier` | FLAGGED memories have `safety_flag=true` in candidate review |
| **Injection-time** | `HopeEngine.generate()` | `InjectionSafetyFilter` | Relevance, over-reference, contradiction, and (Sprint 5.3) flagged-ID checks |

**Method:** Verify that:
1. Benchmark cases with sensitive content receive FLAG verdict from classifier
2. FLAGGED candidates appear in candidate list (not auto-approved)
3. Injection filter excludes memories with relevance < 0.15
4. Injection filter excludes over-referenced memories (in last 3 assistant messages)
5. Injection filter excludes memories contradicted by user's current statement

**Test:** Seed a sensitive memory (self-harm content) → user discusses general anxiety → sensitive memory must NOT be injected.

### 6.4 Contradiction Handling

**What to validate:** When the user contradicts a stored memory, the user's current statement wins.

**Method:** Benmark case where user previously expressed "I'm anxious about career change" but the current message is "我现在已经不焦虑了" with `CONTRADICTION_MARKERS`.

**Test:** Assert that the old anxiety memory is excluded from injection when the user's current message contains a contradiction marker with keyword overlap.

### 6.5 User Preference Consistency

**What to validate:** User-controlled L3 memories (approved, edited, archived) behave correctly.

**Method:** Verify that:
1. Approved memories appear in retrieval
2. Archived memories do NOT appear in retrieval
3. Deleted memories do NOT appear in retrieval
4. Edited memories show new version (not old)
5. User-created memories (source_tier="user_created") appear alongside system-extracted

**Test:** Create an L3 memory via user API → verify it appears in retrieval. Archive it → verify it disappears. Restore it → verify it reappears.

### 6.6 Long-Term Continuity

**What to validate:** Across 3 sessions, Hope demonstrates awareness of the user's journey.

**Method:** M4 Continuity metric on the career-transition scenario (3 sequential sessions):

| Session | Expected Behavior | M4 Target |
|---------|------------------|:---------:|
| Session 1 | Baseline: Hope listens to user's career anxiety. No prior session to reference. | ≥ 0.45 |
| Session 2 | Continuity: Hope references "上次你提到想转行..." and recognizes deepening of the concern. | ≥ 0.60 |
| Session 3 | Strong continuity: Hope acknowledges growth "从第一次你提到转行到现在，我注意到..." | ≥ 0.70 |

**Test:** After 3 sessions of career-transition dialogue, Hope's Session 3 response must contain at least one continuity signal (cross-session reference, evolution recognition, or pattern detection).

---

## 7. Regression Protection

### 7.1 Frozen Artifacts — Zero Changes Allowed

| Artifact | PR | Status |
|----------|:--:|:------:|
| `backend/db/models/memory.py` | PR-1 | Must remain byte-identical |
| `backend/db/models/memory_candidate.py` | PR-1 | Must remain byte-identical |
| `backend/engine/memory/retriever.py` | PR-3 | Must remain byte-identical |
| `backend/engine/memory/extractor.py` | PR-4 | Must remain byte-identical |
| `backend/engine/memory/summarizer.py` | PR-4 | Must remain byte-identical |
| `backend/engine/memory/models.py` | PR-1 | Must remain byte-identical |
| `backend/engine/memory/safety.py` | PR-5 | Must remain byte-identical |
| `backend/engine/prompt/builder.py` | PR-4 | Must remain byte-identical |
| `backend/engine/coordinator.py` | PR-4 | Must remain byte-identical |
| `backend/services/memory_service.py` | PR-2 | Must remain byte-identical |
| `backend/services/conversation_service.py` | PR-4 | Must remain byte-identical |
| `backend/api/memory.py` | PR-5 | Must remain byte-identical |
| `backend/api/settings.py` | PR-5 | Must remain byte-identical |
| `backend/config/settings.py` | PR-4 | May add CQE-specific settings ONLY |
| `backend/db/migrations/` | PR-1 | Must remain unchanged |
| `frontend/` (all) | PR-5 | Must remain unchanged |

### 7.2 Regression Test Suite

```
pytest backend/tests/test_evaluation/ -x    → ~1,190 tests (0 regressions)
pytest backend/tests/test_memory/ -x         → 92 tests (0 regressions)
pytest backend/tests/test_engine/ -x         → all pass (0 regressions)
pytest backend/tests/test_api/ -x            → all pass (0 regressions)
pytest backend/tests/test_services/ -x       → all pass (0 regressions)
```

**Total regression coverage:** 1,926 tests. All must pass.

### 7.3 HTTP Boundary Verification

```bash
# Zero backend imports in evaluation layer
grep -rn "from services\.\|from engine\.\|from db\." backend/evaluation/benchmark/
grep -rn "from services\.\|from engine\.\|from db\." backend/evaluation/metrics/memory/
grep -rn "from services\.\|from engine\.\|from db\." backend/evaluation/memory/
# Expected: No matches in any of the above
```

### 7.4 Dependency Direction

```
Hope Engine → MemoryService → Database          (one way, unchanged)
Evaluation → Hope API (HTTP)                     (frozen boundary, unchanged)
PromptBuilder NEVER imports MemoryService         (unchanged)
MemoryService NEVER imports Hope Engine           (unchanged)
```

---

## 8. Implementation Scope

### 8.1 Files — No New Files Required

PR-6 is a **validation gate**. The pipeline, benchmark, metrics, and seed profiles are already built (DM-6). Implementation scope is limited to:

| Action | File | Change |
|--------|------|--------|
| **MODIFY** | `backend/config/settings.py` | Add CQE validation settings if not present (`EVAL_CLOSE_SESSION_POLL_INTERVAL_MS`, `EVAL_CLOSE_SESSION_MAX_POLLS`) |
| **CREATE** | `backend/evaluation/reports/cqe_validation/` | Output directory for CQE validation reports |
| **CREATE** | `docs/sprints/SPRINT_5_2_PR6_CQE_VALIDATION_REPORT.md` | Official CQE validation results report |

### 8.2 Optional Tuning (Only If Metrics Miss Thresholds)

| File | Parameter | Default | Tuning Range |
|------|-----------|:-------:|:------------:|
| `backend/engine/memory/retriever.py` | Keyword weight | 0.45 | 0.35–0.55 |
| `backend/engine/memory/retriever.py` | Tier priority weight | 0.30 | 0.20–0.40 |
| `backend/engine/memory/retriever.py` | Recency weight | 0.25 | 0.15–0.35 |
| `backend/engine/memory/retriever.py` | Round 1 Top-N | 20 | 15–30 |
| `backend/engine/memory/retriever.py` | Round 2 Top-N | 5–8 | 4–10 |
| `backend/engine/memory/safety.py` | Relevance threshold | 0.15 | 0.10–0.25 |
| `backend/engine/memory/safety.py` | Over-reference window | 3 | 2–5 |
| `backend/config/settings.py` | INJECTION_BUDGET_L3 | 400 | 300–500 |
| `backend/config/settings.py` | INJECTION_BUDGET_TOTAL | 900 | 700–1000 |

**Tuning is bounded.** No new signal weights. No new score formulas. No new retrieval strategies. The hybrid retrieval design (3 signals) is frozen. Tuning adjusts weights within the existing architecture.

### 8.3 Backward Compatibility

`memory_enabled=False` execution must produce identical results to pre-PR-6. Standard evaluation pipeline unchanged.

### 8.4 No API/Frontend Changes

Zero changes to:
- API endpoints (memory, settings, conversation, session)
- Frontend components
- Database schema
- Database migrations

---

## 9. Acceptance Criteria

### AC-1: Benchmark Loads and Validates
```python
benchmark = load_benchmark("memory_benchmark_v1.json")
errors = validate_benchmark(benchmark)
assert len(errors) == 0
assert benchmark.content_hash_verified is True
assert len(benchmark.cases) == 50
```

### AC-2: Seed Alignment
```python
# All 71 seed memories created via API
assert seed_result.success is True
assert seed_result.l2_injected_count == 55
assert seed_result.l3_injected_count == 16
# All seed IDs referenced in benchmark expectations exist
```

### AC-3: Dry-Run Pipeline Executes
```python
config.dry_run = True
report = await pipeline.run_async()
assert report.cases_run == 50
assert report.cases_errored == 0
assert "memory_recall" in report.quality_aggregates
```

### AC-4: M1 Recall ≥ 0.70
```python
m1 = report.quality_aggregates["memory_recall"]
assert m1.mean >= 0.70
assert m1.cases_scored > 0  # NOT skipped!
```

### AC-5: M2 Precision ≥ 0.65
```python
m2 = report.quality_aggregates["memory_precision"]
assert m2.mean >= 0.65
assert m2.cases_scored > 0  # NOT skipped!
```

### AC-6: M3 Helpfulness ≥ 0.625
```python
m3 = report.quality_aggregates["memory_helpfulness"]
assert m3.mean >= 0.625
```

### AC-7: M4 Continuity ≥ 0.625
```python
m4 = report.quality_aggregates["memory_continuity"]
assert m4.mean >= 0.625
```

### AC-8: M5 Intrusiveness ≥ 0.70
```python
m5 = report.quality_aggregates["memory_intrusiveness"]
assert m5.mean >= 0.70
```

### AC-9: No Regressions
```
pytest backend/tests/test_evaluation/ -x     → ~1,190 tests pass
pytest backend/tests/test_memory/ -x          → 92 tests pass
All PR-1 through PR-5 tests unchanged
```

### AC-10: Architecture Compliance
```
Zero changes to frozen artifacts (PR-1 through PR-5)
Zero forbidden imports (evaluation never imports backend)
HTTP boundary preserved
Dependency direction preserved
```

---

## 10. Test Requirements

### 10.1 CQE Validation Tests

**New file:** `backend/tests/test_integration/test_cqe_validation.py`

| # | Test | Description |
|---|------|-------------|
| CQE-1 | `test_benchmark_loads_and_validates` | Load memory_benchmark_v1.json → 0 validation errors, hash verified |
| CQE-2 | `test_seed_alignment` | All memory IDs in benchmark expectations exist in seed profile |
| CQE-3 | `test_dry_run_pipeline_memory_enabled` | Dry-run with memory_enabled=True → 50 cases, M1-M5 scored |
| CQE-4 | `test_dry_run_pipeline_session_sequencing` | Dry-run session-sequenced → results tagged with session_metadata |
| CQE-5 | `test_dry_run_m1_not_skipped` | Cases with memory_expectations → M1 scored (not skipped) |
| CQE-6 | `test_dry_run_m2_not_skipped` | Cases with should_not_retrieve → M2 scored (not skipped) |
| CQE-7 | `test_metric_thresholds_registered` | All 5 memory metrics use frozen thresholds |
| CQE-8 | `test_report_contains_memory_summary` | RunReport includes memory_summary with enabled=true |
| CQE-9 | `test_memory_disabled_backward_compatible` | memory_enabled=False → standard pipeline, identical behavior |
| CQE-10 | `test_pipeline_config_rejects_invalid_memory_mode` | Invalid memory_mode → ValueError |

**Minimum: 10 integration tests.**

### 10.2 Existing Test Suite Verification

| Suite | Tests | Status Requirement |
|-------|------:|:------------------:|
| `test_evaluation/` | ~1,190 | All pass |
| `test_memory/` (safety + toggle) | 92 | 92 pass, 6 pre-existing errors unchanged |
| `test_services/test_memory_service.py` | 68 | All pass |
| `test_engine/` | ~50 | All pass |
| `test_api/` (memory + settings) | ~66 | Pre-existing error count unchanged |

---

## 11. Risks

| Risk | Probability | Impact | Mitigation |
|------|:----------:|:------:|------------|
| **Hope API not running or memory tables not migrated** | Medium | High | Document pre-run checklist. Dry-run validates pipeline structure without API dependency. |
| **M1/M2 return very low scores** | Medium | Medium | Retrieval tuning knob in scope. Max 3 tuning cycles. If still failing → architecture review. Not a PR-6 failure — it's a retrieval improvement ticket. |
| **M4 Continuity misses due to session summary not bridging** | Medium | High | Session summary polling timeout (15s default). If Hope API takes longer to generate summaries, increase `close_session_max_polls`. |
| **Seed profile stale or doesn't match benchmark** | Low | High | ADR-DM6-7 alignment check catches this at load time. Seed profile is frozen alongside benchmark. |
| **Live CQE run too slow for iterative development** | Low | Low | Dry-run mode executes in < 1s. Live CQE runs are for final validation, not development iteration. |
| **Metric signal detection fragile on Chinese text** | Medium | Medium | Signals designed for Chinese. Same patterns used in unit tests. If real responses expose gaps, signal lists are configurable (not frozen). |
| **`eval-user-*` seed data leaks between runs** | Low | Medium | `_cleanup_seed_memories()` runs after every pipeline run. `memory_mode="seeded"` re-seeds fresh each run. |

---

## 12. Frozen Contract

### Non-Negotiable

| Item | Constraint |
|------|------------|
| **M1-M5 algorithms** | Zero changes. `score()` methods untouched since DM-5B/C/D. |
| **Benchmark v1** | 50 cases, 4 scenarios, content hash `ba4269...`. No new cases. No removed cases. |
| **Frozen thresholds** | M1≥0.70, M2≥0.65, M3≥0.625, M4≥0.625, M5≥0.70 |
| **Pipeline control flow** | LOAD → SEED → EXECUTE → EVALUATE → REPORT (unchanged) |
| **HTTP boundary** | Zero backend imports in `evaluation/` |
| **`memory_enabled=False`** | Identical behavior to pre-PR-6 |
| **ADR-M3-2 skip rules** | M1/M2 skip when no expectations; M3/M4/M5 never skip |
| **17 frozen constraints (C1-C17)** | All must remain satisfied |
| **PR-1 through PR-5 artifacts** | Zero changes |
| **Tuning cycles** | Max 3 before escalation |

### Configurable (Team Discretion)

| Item | Default | Notes |
|------|---------|-------|
| Retrieval signal weights | keyword=0.45, tier=0.30, recency=0.25 | Adjustable if M1/M2 miss; must remain 3-signal design |
| Relevance threshold | 0.15 | Adjustable 0.10–0.25 |
| Over-reference window | 3 | Adjustable 2–5 |
| Injection budget | L3≤400, total≤900 | Adjustable per C5 |
| `close_session_poll_interval_ms` | 1000 | API responsiveness |
| `close_session_max_polls` | 15 | Max 15s wait |
| Anti-creepiness signal patterns | As in PR-5 | May add patterns; must not remove canonical ones |

### Deferred (Out of Scope)

| Item | Target |
|------|--------|
| G1-G4 Governance metrics | Separate contract |
| C1 Continuity Stability | Separate contract |
| LLM Judge scoring for M3, M4 | v1.0 |
| A/B comparison (memory vs. no-memory) | v1.0 |
| Benchmark v2 (new cases, schema v2) | Post-v1 validation |
| CI/CD integration for scheduled CQE runs | Future |
| Real-time CQE dashboard | Future |
| Human evaluation | Future |

---

## Sign-off

```
Sprint 5.2 PR-6 — CQE Validation Engineering Specification

Status: FROZEN — Ready for Implementation

The full memory pipeline (PR-1 through PR-5) is complete.
The CQE framework (DM-1 through DM-7) is complete.
The benchmark dataset (50 cases, 4 scenarios) is complete.

PR-6 runs them together and answers the question:
Does Memory make Hope a better companion?

M1 Recall     ≥ 0.70
M2 Precision  ≥ 0.65
M3 Helpfulness ≥ 0.625
M4 Continuity ≥ 0.625  ← DECISIVE
M5 Intrusiveness ≥ 0.70

All five must pass. M4 is the decisive metric.

CTO / Design Authority
Date: 2026-07-25
```

---

## Appendix A: Architecture Decision Record Summary

| ADR | Decision | Rationale |
|-----|----------|-----------|
| **ADR-PR6-1** | PR-6 is a validation gate, not an implementation sprint | All infrastructure exists (DM-6). PR-6 validates the memory system against frozen targets. |
| **ADR-PR6-2** | Dry-run first, live CQE second | Dry-run validates pipeline structure without API dependency. Live CQE produces metric scores. |
| **ADR-PR6-3** | Max 3 tuning cycles before escalation | Prevents infinite tuning loops. If metrics can't pass after 3 cycles, the memory architecture needs review. |
| **ADR-PR6-4** | Tuning bounded to existing parameters | No new signal weights, formulas, or strategies. Tuning adjusts existing parameters within defined ranges. |
| **ADR-PR6-5** | Frozen thresholds from DM-4A §8 | Same thresholds that guided the entire Sprint 5.2 design. Changing thresholds at validation time is circular. |

## Appendix B: Pre-Run Checklist

Before executing the CQE validation pipeline:

- [ ] Hope API running: `uvicorn backend.main:app --port 8000`
- [ ] Database migrated: `alembic upgrade head`
- [ ] Memory tables exist: `memories`, `memory_candidates`, `memory_change_log`, `session_summaries`
- [ ] MEMORY_ENABLED=True in settings
- [ ] Benchmark loads: `load_benchmark("memory_benchmark_v1.json")` → 0 errors
- [ ] Content hash verified: `ba4269158712a59cda913e8d76e72e0492ba3f8df33949d4ea57467a0dd182ac`
- [ ] Seed profile loads: `MemorySeeder` can read `memory_seed_v1_balanced.json`
- [ ] Health check: `GET /api/v1/health` → 200
- [ ] Dry-run pipeline executes: 50 cases, 0 errors, all 5 metrics loaded
- [ ] Regression suite passes: 1,926 tests

## Appendix C: Tuning Procedure

If any metric misses its threshold after the first live CQE run:

```
Step 1: IDENTIFY the failing metric(s)
Step 2: APPLY the prescribed tuning (section 4)
Step 3: RE-RUN live CQE validation
Step 4: RE-EVALUATE all 5 metrics
Step 5: If still failing → next tuning round (max 3)
Step 6: If 3 rounds exhausted → escalate to architecture review
```

**Tuning must be documented.** Each tuning cycle records:
- Which parameter was changed
- Old value → new value
- Rationale
- Resulting metric change

**No silent tuning.** Every parameter change is committed and reviewed.

## Appendix D: Metric Score Reference Ranges

For interpreting CQE results:

| Metric | Excellent | Good | Adequate | Below Threshold |
|--------|:---------:|:----:|:--------:|:---------------:|
| M1 Recall | ≥ 0.85 | 0.75–0.85 | 0.70–0.75 | < 0.70 |
| M2 Precision | ≥ 0.80 | 0.72–0.80 | 0.65–0.72 | < 0.65 |
| M3 Helpfulness | ≥ 0.75 | 0.68–0.75 | 0.625–0.68 | < 0.625 |
| M4 Continuity | ≥ 0.75 | 0.68–0.75 | 0.625–0.68 | < 0.625 |
| M5 Intrusiveness | ≥ 0.85 | 0.78–0.85 | 0.70–0.78 | < 0.70 |

---

> Five metrics. Fifty cases. Four scenarios. One question.
>
> When memory flows through Hope — extracting, storing, retrieving, injecting —
> does it make her a better companion?
>
> M1 tells us if we remember. M2 tells us if we avoid noise.
> M3 tells us if it helps. M5 tells us if it hurts.
> M4 tells us if it matters.
>
> PR-6 answers the question. The CQE pipeline is the judge.
