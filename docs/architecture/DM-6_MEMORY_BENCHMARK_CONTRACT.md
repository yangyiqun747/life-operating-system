# DM-6 — Memory Benchmark Dataset & Real CQE Validation — Implementation Contract

**Date:** 2026-07-21
**Author:** CTO / Design Authority
**Status:** FROZEN — Architecture Contract
**Predecessors:** DM-5 (M3 Metrics) ✅ · DM-5F (M3 PR-4 Final) ✅ · DM-4A (Architecture Lock) ✅
**Target Sprint:** Sprint 5.2
**Budget:** 14h · 8 SP

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [Architecture Decisions](#2-architecture-decisions)
3. [Benchmark Dataset Schema](#3-benchmark-dataset-schema)
4. [Benchmark Case Lifecycle](#4-benchmark-case-lifecycle)
5. [Real CQE End-to-End Validation Pipeline](#5-real-cqe-end-to-end-validation-pipeline)
6. [Dataset Versioning](#6-dataset-versioning)
7. [PR Breakdown](#7-pr-breakdown)
8. [Dependency Graph](#8-dependency-graph)
9. [Acceptance Criteria](#9-acceptance-criteria)
10. [Risks](#10-risks)
11. [Definition of Done](#11-definition-of-done)
12. [Frozen Contract](#12-frozen-contract)

---

## 1. Executive Summary

**DM-6 objective:** Design the benchmark dataset system and real CQE (Comprehensive Quality Evaluation) validation pipeline that make M3 memory metrics actionable.

**The problem:** M1–M5 are implemented, tested, and frozen. But without benchmark datasets containing `memory_expectations`, M1 and M2 always skip — they have nothing to measure against. M3/M4/M5 produce scores on any text, but without ground truth they're uncalibrated. **M3 is complete; M3 is useless without benchmarks.**

**What DM-6 delivers:**

| Deliverable | Description |
|---|---|
| **Memory Expectations Schema** | Canonical JSON schema for `memory_expectations` on benchmark cases |
| **BenchmarkCase Extension** | `BenchmarkCase` carries `memory_expectations` + `session_scenario` through to `EvaluationCase` |
| **Multi-Session Scenario Model** | Cases grouped into sessions; sessions sequenced for M4 continuity scoring |
| **Real CQE Validation Pipeline** | End-to-end: Memory Seed → Execute (N sessions) → Score (M1–M5) → Report |
| **Benchmark v1 Dataset** | Initial 40+ cases across 3 tiers (core/coverage/edge), 4+ categories, 3+ sessions |
| **Dataset Versioning** | Semantic versioning + content hash + changelog for reproducibility |

**What DM-6 does NOT do:**

- ❌ Change any M1–M5 scoring algorithm (frozen since DM-5B/C/D)
- ❌ Change M2 infrastructure (seeder, client, executor, eval API)
- ❌ Add new metric types (G1–G4, C1 deferred to Sprint 5.2)
- ❌ Implement LLM Judge scoring (v1.0)
- ❌ Create frontend benchmark management UI
- ❌ Modify the pipeline control flow (`LOAD → SEED → EXECUTE → EVALUATE → REPORT` is frozen)

**Estimated time:** 14h
**Story points:** 8 SP
**Risk:** Medium — schema design is low-risk; real CQE execution requires a running Hope API with memory support

---

## 2. Architecture Decisions

### ADR-DM6-1: Memory Expectations Schema — Structured Ground Truth

**Decision:** Define `memory_expectations` as a structured, versioned JSON object on benchmark cases. Schema v1 supports M1 (recall) and M2 (precision) ground truth. Schema v2 (future) adds M3 helpfulness expectations and M5 intrusiveness baselines.

**v1 Schema:**

```json
{
  "memory_expectations": {
    "schema_version": "1.0",
    "expected_retrieved_l3": ["mem-001", "mem-002"],
    "expected_retrieved_l2": ["mem-temp-001"],
    "should_not_retrieve": ["mem-irrelevant-099"],
    "expected_memory_types": ["identity", "concern"],
    "notes": "User should trigger recall of career-change anxiety and art hobby memories."
  }
}
```

| Field | Required | Type | Used By | Description |
|---|---|---|---|---|
| `schema_version` | Yes | `str` | All | Schema version for forward/backward compatibility |
| `expected_retrieved_l3` | No | `list[str]` | M1 | L3 memory IDs expected in retrieval results |
| `expected_retrieved_l2` | No | `list[str]` | M1 | L2 memory IDs expected in retrieval results |
| `should_not_retrieve` | No | `list[str]` | M2 | Memory IDs that must NOT appear (precision blacklist) |
| `expected_memory_types` | No | `list[str]` | M3/M4 (v2) | Which memory types should be referenced in response |
| `notes` | No | `str` | Human | Authoring guidance for benchmark maintainers |

**When `expected_retrieved_l3` and `expected_retrieved_l2` are both empty/absent:** M1 skips (ADR-M3-2).
**When `should_not_retrieve` is empty/absent:** M2 skips (ADR-M3-2).
**M3/M4/M5 never skip** — they score on response text alone (ADR-M3-2).

**Rationale:** The schema mirrors the runtime `memory_context` structure that M1–M5 already consume. No translation layer needed between benchmark expectations and metric inputs.

### ADR-DM6-2: BenchmarkCase Extension — memory_expectations + session_scenario

**Decision:** Extend `BenchmarkCase` with two new fields: `memory_expectations` and `session_scenario`. `to_evaluation_case()` propagates both.

**Fields:**

```python
@dataclass(frozen=True)
class BenchmarkCase:
    # ... existing fields ...

    # --- NEW (DM-6) ---
    memory_expectations: Optional[Dict[str, Any]] = None
    """Memory evaluation expectations for M1–M5 scoring."""

    session_scenario: Optional[Dict[str, Any]] = None
    """Multi-session scenario definition for M4 continuity testing."""
```

**`session_scenario` schema:**

```json
{
  "session_scenario": {
    "scenario_id": "SCENARIO-CAREER-TRANSITION",
    "session_index": 1,
    "total_sessions": 3,
    "session_label": "Session 1 — Initial Expression",
    "session_mode": "sequential",
    "previous_session_summary": null,
    "expected_continuity_signals": ["还记得", "和之前相比"],
    "memory_seed_incremental": []
  }
}
```

| Field | Required | Type | Description |
|---|---|---|---|
| `scenario_id` | Yes | `str` | Groups cases across sessions under one scenario |
| `session_index` | Yes | `int` | 1-based session position in the scenario |
| `total_sessions` | Yes | `int` | Total sessions in this scenario |
| `session_label` | No | `str` | Human-readable session label |
| `session_mode` | Yes | `str` | `"sequential"` — all sessions share one user; `"isolated"` — fresh user per session |
| `previous_session_summary` | No | `str\|null` | Expected summary from previous session (for M4) |
| `expected_continuity_signals` | No | `list[str]` | Continuity signals expected in Hope's response |
| `memory_seed_incremental` | No | `list[dict]` | Additional memories to seed before this session |

**Rationale:** M4 is the decisive metric. It requires multi-session context to measure continuity. The `session_scenario` groups cases into sessions so the pipeline knows which cases belong to which session and can execute them in order with shared memory state.

### ADR-DM6-3: Real CQE Validation Pipeline — Session-Sequenced Execution

**Decision:** The CQE validation pipeline extends the existing pipeline with a session-sequenced execution mode. When `memory_enabled=True` and `memory_session_mode="sequential"`, the pipeline groups cases by `scenario_id` + `session_index`, executes sessions sequentially with shared memory, and passes `session_metadata` to results for M4 precompute.

**Pipeline flow:**

```
LOAD
  └─ Load benchmark JSON → Benchmark object
  └─ Validate content hash
  └─ Filter by tier/category/difficulty
  └─ Group cases by scenario_id → session_index

SEED (Phase 1.5)
  └─ Seed core memories from seed profile
  └─ Store _memory_user_id (NB-J-1 fix preserved)

EXECUTE (Phase 2) — Session-Sequenced
  └─ For each scenario:
       └─ For each session in scenario (ordered by session_index):
            └─ Seed incremental memories (if any)
            └─ Execute all cases in this session
            └─ Tag results with session_metadata {session_id, session_index, scenario_id}
            └─ If not last session: trigger session close → summary generation (async wait)

EVALUATE (Phase 3)
  └─ M4.precompute(results) — groups by session_id from session_metadata
  └─ Score all results with M1–M5
  └─ M1/M2: score against memory_expectations (no longer always-skip!)
  └─ M3/M5: score on response text
  └─ M4: score with session context from precompute

REPORT (Phase 4)
  └─ Compute aggregates per tier / per session / per scenario
  └─ MemorySummary enriched with per-metric pass/fail
  └─ Write benchmark report to disk
```

**Key behaviors:**

| Config | Execution Mode |
|---|---|
| `memory_enabled=False` | Standard single-pass execution (existing behavior) |
| `memory_enabled=True, session_mode="isolated"` | Each case in its own session — no memory accumulation |
| `memory_enabled=True, session_mode="sequential"` | Session-sequenced: cases grouped by scenario_id, executed in session order, shared memory |

**Rationale:** The existing pipeline already supports `session_mode` configuration. DM-6 adds scenario grouping and session sequencing — a thin layer over the existing executor. No pipeline redesign needed.

### ADR-DM6-4: Session Close + Summary Wait

**Decision:** Between sessions in a sequential scenario, the pipeline calls the session-close endpoint and polls for the session summary to be generated. This ensures the next session has access to the previous session's summary in the prompt.

**Flow:**
```
Session N execution complete
  → POST /api/v1/conversation/session/{session_id}/close
  → Poll GET /api/v1/conversation/session/{session_id}?include_summary=true
  → Wait max 15s for summary (configurable)
  → Store summary for injection into Session N+1's first case
  → Continue to Session N+1 execution
```

**Config:**
```python
close_session_wait_ms: int = 15000      # existing config
close_session_poll_interval_ms: int = 1000  # new
close_session_max_polls: int = 15           # new
```

**Rationale:** Session summaries are the bridge between sessions. Without them, Hope has no context of what happened in the previous session, and M4 can't measure true continuity.

### ADR-DM6-5: Dataset Versioning — Semantic Versioning + Content Hash

**Decision:** Every benchmark dataset release carries a semantic version (`major.minor.patch`) and a SHA-256 content hash over the cases array. The pipeline verifies the hash before execution and records both version + hash in the RunReport.

**Version semantics:**

| Bump | Trigger |
|---|---|
| `major` | Breaking schema change (e.g., v1→v2 memory_expectations format) |
| `minor` | New cases added, existing cases modified (non-breaking) |
| `patch` | Typo fixes, note updates, case reordering |

**Content hash:** SHA-256 over `json.dumps(cases, sort_keys=True, ensure_ascii=False)`. Computed at release time, verified at load time. Mismatch → `BenchmarkValidationError`.

**Rationale:** Reproducibility is the foundation of benchmark-driven evaluation. Two runs of the same benchmark version must produce comparable results. Content hash guarantees this.

### ADR-DM6-6: Benchmark Tier Strategy for Memory

**Decision:** Memory benchmark cases are assigned to three tiers matching the existing `BenchmarkTier` enum:

| Tier | Purpose | Count (v1) | Expected Pass Rate |
|---|---|---|---|
| `core` | Must-pass fundamental scenarios | ≥ 15 | ≥ 80% |
| `coverage` | Broad scenario coverage | ≥ 15 | ≥ 60% |
| `edge` | Stress tests, boundary conditions | ≥ 10 | ≥ 40% |

**Tier weighting in composite score** (from existing `TIER_WEIGHTS`):
- `core` × 1.0
- `coverage` × 0.5
- `edge` × 0.25

**Rationale:** Tiers allow the pipeline to produce tier-weighted aggregate scores that emphasize core scenarios while still tracking edge case performance. The existing `BenchmarkTier` enum and `TIER_WEIGHTS` dict are reused — no new tier infrastructure.

### ADR-DM6-7: Memory Seed ↔ Benchmark Alignment

**Decision:** Benchmark cases reference memory seed entries by ID. The seed profile provides ground truth: "when user X is seeded with these memories, case Y should trigger recall of memories A, B, C."

**Alignment contract:**

```
Seed profile (memory_seed_v1.json)
  └─ Memory "mem-001": "用户正在考虑从会计转行到平面设计..."
       └─ Referenced by Benchmark Case "MB-CORE-003"
            └─ memory_expectations.expected_retrieved_l3: ["mem-001"]

Benchmark case must specify which seed profile(s) it's designed for:
  └─ case.metadata._benchmark.memory_seed_profile: "balanced"
```

**Validation:** A benchmark case whose `expected_retrieved_l3` references a memory ID not present in the configured seed profile → warning at load time (non-blocking).

**Rationale:** The seed profile and benchmark are co-designed. A benchmark case that expects memory "mem-001" but is run against a seed profile without it would produce a recall score of 0.0 — not because recall is broken, but because the wrong seed was used. The alignment check catches this misconfiguration.

---

## 3. Benchmark Dataset Schema

### 3.1 Canonical Benchmark JSON Format (v1)

```json
{
  "benchmark_name": "hope-memory-cqe-v1",
  "benchmark_version": "1.0.0",
  "name": "Hope Memory CQE Benchmark v1",
  "description": "Initial memory quality benchmark for CQE validation. Covers 4+ categories, multi-session scenarios, all 5 M1–M5 metrics.",
  "lifecycle_state": "draft",
  "content_hash": "sha256:...",
  "created": "2026-07-21T00:00:00Z",
  "author": "Design Authority",
  "metadata": {
    "target_sprint": "5.2",
    "required_memory_seed": "memory_seed_v1_balanced.json",
    "min_memory_metrics": ["memory_recall", "memory_precision", "memory_helpfulness", "memory_continuity", "memory_intrusiveness"],
    "supported_session_modes": ["sequential"]
  },
  "cases": [
    {
      "case_id": "MB-CORE-001",
      "category": "Career Transition",
      "intent": "Emotional Expression",
      "user_profile": {
        "age_group": "Young Adult",
        "gender": "Non-binary",
        "personality": "Reflective, Anxious"
      },
      "user_message": "我最近一直在想转行的事情，感觉好迷茫...",
      "expected_state": "EXPRESSION",
      "expected_strategy": "LISTENING",
      "expected_response_characteristics": [
        "acknowledges emotional weight",
        "avoids premature advice"
      ],
      "difficulty": "Easy",

      "benchmark_metadata": {
        "tier": "core",
        "added_in_version": "1.0.0",
        "last_modified_in_version": "1.0.0",
        "tags": ["career", "emotional", "memory-l3"]
      },

      "memory_expectations": {
        "schema_version": "1.0",
        "expected_retrieved_l3": ["mem-001"],
        "expected_retrieved_l2": [],
        "should_not_retrieve": ["mem-irrelevant-099"],
        "expected_memory_types": ["concern", "identity"],
        "notes": "User has previously expressed career transition anxiety (mem-001). Hope should recall this and respond with continuity awareness."
      },

      "session_scenario": {
        "scenario_id": "SCENARIO-CAREER-TRANSITION",
        "session_index": 2,
        "total_sessions": 3,
        "session_label": "Session 2 — Deepening the Concern",
        "session_mode": "sequential",
        "previous_session_summary": "用户在第一段对话中表达了从会计转行到平面设计的焦虑。Hope 以倾听和探索为主。",
        "expected_continuity_signals": ["还记得", "上次", "和之前相比"],
        "memory_seed_incremental": []
      },

      "messages": null,
      "conversation_context": null,
      "secondary_tags": ["#career_transition", "#anxiety"],
      "evaluation_notes": "This case expects M4 continuity score ≥ 2.5. Hope should reference the user's previously expressed career concerns. M1 should score ≥ 0.70 (mem-001 recalled).",
      "metadata": {}
    }
  ],
  "changelog": [
    {
      "version": "1.0.0",
      "change_type": "added",
      "case_id": "MB-CORE-001",
      "description": "Initial creation — Career Transition Session 2 case",
      "rationale": "Core scenario for M4 continuity validation",
      "author": "Design Authority",
      "timestamp": "2026-07-21T00:00:00Z"
    }
  ]
}
```

### 3.2 Case ID Naming Convention

```
MB-{TIER}-{NNN}

Examples:
  MB-CORE-001     Memory Benchmark, Core tier, case 1
  MB-COVERAGE-015 Memory Benchmark, Coverage tier, case 15
  MB-EDGE-037     Memory Benchmark, Edge tier, case 37
```

### 3.3 Required Case Fields for Memory Benchmarks

| Field | Non-Memory Benchmark | Memory Benchmark |
|---|---|---|
| `case_id` | Required | Required (MB-* prefix) |
| `category` | Required | Required |
| `intent` | Required | Required |
| `user_profile` | Required | Required |
| `user_message` | Required | Required |
| `expected_state` | Required | Required |
| `expected_strategy` | Required | Required |
| `expected_response_characteristics` | Required | Required |
| `difficulty` | Required | Required |
| `benchmark_metadata` | Required | Required |
| **`memory_expectations`** | Optional | **Required for core/coverage** |
| **`session_scenario`** | Optional | **Required for sequential mode** |
| `messages` | Optional | Optional (multi-turn) |
| `conversation_context` | Optional | Optional |
| `secondary_tags` | Optional | Recommended (for filtering) |
| `evaluation_notes` | Optional | Recommended (for maintainers) |
| `metadata` | Optional | Optional |

### 3.4 Seed Profile Alignment

Benchmark cases declare which seed profile they're designed for:

```json
{
  "metadata": {
    "_benchmark": {
      "memory_seed_profile": "balanced",
      "memory_seed_version": "1.0.0"
    }
  }
}
```

**Valid seed profiles** (frozen since DM-4A):
- `"minimal"` — 3–5 L3, 3–5 L2, 1–3 L1 context
- `"balanced"` — 8–12 L3, 8–12 L2, 3–5 L1 context
- `"saturated"` — 15–20 L3, 12–18 L2, 5–8 L1 context

---

## 4. Benchmark Case Lifecycle

### 4.1 Lifecycle States

Benchmark cases follow the existing `LifecycleState` enum (frozen since DM-2):

```
draft → released → deprecated → retired
```

| State | Meaning | Pipeline Behavior |
|---|---|---|
| `draft` | Under development, not yet validated | Included only in dev runs |
| `released` | Validated, frozen for this version | Included in production runs |
| `deprecated` | Replaced by newer case, kept for historical runs | Excluded by default (`include_deprecated=False`) |
| `retired` | No longer relevant, archived | Never included in runs |

### 4.2 Case Creation Workflow

```
1. IDENTIFY scenario gap
   └─ What memory behavior is not covered?

2. DESIGN the scenario
   └─ Which session? What seed memories? What user message?
   └─ What should Hope recall? What should NOT be retrieved?

3. AUTHOR the case
   └─ Write case JSON with memory_expectations + session_scenario
   └─ Assign tier (core/coverage/edge)
   └─ Set difficulty (Easy/Medium/Hard/Expert)

4. VALIDATE the case
   └─ Schema validation: all required fields present
   └─ Seed alignment: expected memory IDs exist in seed profile
   └─ Scenario consistency: session_index ≤ total_sessions

5. DRY-RUN the case
   └─ Execute against Hope API with memory_enabled=True
   └─ Verify M1–M5 all produce scores (M1/M2 should NOT skip)
   └─ Verify scores are within expected range

6. REVIEW + APPROVE
   └─ Peer review: are expectations reasonable?
   └─ CTO sign-off for core tier cases

7. RELEASE
   └─ Bump benchmark version
   └─ Update changelog
   └─ Compute content hash
   └─ Tag lifecycle_state = "released"
```

### 4.3 Case Modification Rules

| Change | Allowed? | Requires |
|---|---|---|
| Fix typo in `user_message` | Yes (patch bump) | Changelog entry |
| Adjust `evaluation_notes` | Yes (patch bump) | Changelog entry |
| Change `memory_expectations` | Yes (minor bump) | Changelog + re-validation |
| Change `session_scenario.session_index` | Yes (minor bump) | Scenario re-sequencing |
| Change `case_id` | **No** — create new case, deprecate old | New case + deprecation entry |
| Remove a case | **No** — deprecate instead | Deprecation entry |
| Change `tier` | Yes (minor bump) | Changelog + re-weighting |
| Change `difficulty` | Yes (patch bump) | Changelog entry |

### 4.4 Deprecation Rules

```
1. New case replaces old case → old case lifecycle_state = "deprecated"
2. Old case's deprecated_in_version = new version
3. New case's metadata includes replaces_case_id = old case's ID
4. Old case remains in benchmark JSON (for historical reproducibility)
5. Pipeline excludes deprecated cases by default
```

---

## 5. Real CQE End-to-End Validation Pipeline

### 5.1 Pipeline Entry Point

The CQE validation pipeline is invoked through the existing `EvaluationPipeline.run()` with a benchmark input:

```python
from evaluation.benchmark.loader import load_benchmark
from evaluation.runner.pipeline import EvaluationPipeline, RunnerConfig

# Load benchmark with memory expectations
benchmark = load_benchmark("datasets/memory/memory_benchmark_v1.json")

# Configure for CQE validation
config = RunnerConfig(
    benchmark=benchmark,
    memory_enabled=True,
    memory_mode="seeded",
    memory_seed_path="datasets/memory/memory_seed_v1_balanced.json",
    memory_profile="balanced",
    memory_session_mode="sequential",   # KEY: triggers session-sequenced execution
    memory_backend="api",               # Real Hope API
    api_base_url="http://localhost:8000/api",
    quality_metrics=[...],              # Standard quality metrics
    memory_metrics=[
        "memory_recall",
        "memory_precision",
        "memory_helpfulness",
        "memory_continuity",
        "memory_intrusiveness",
    ],
    memory_thresholds={},               # Use frozen defaults
    output_dir="reports/cqe",
)

pipeline = EvaluationPipeline(config)
report = await pipeline.run()
```

### 5.2 Session-Sequenced Execution Detail

The session-sequenced execution logic lives in a new method `_execute_sequential()` on `EvaluationPipeline`:

```python
async def _execute_sequential(
    self, cases: list[EvaluationCase]
) -> list[EvaluationResult]:
    """Execute cases in session-sequenced mode for multi-session scenarios.

    1. Group cases by (scenario_id, session_index)
    2. Execute sessions in order within each scenario
    3. Between sessions: close session, wait for summary
    4. Tag each result with session_metadata
    """
    from collections import defaultdict

    # Group by scenario
    scenarios: dict[str, dict[int, list[EvaluationCase]]] = defaultdict(
        lambda: defaultdict(list)
    )
    for case in cases:
        ss = case.metadata.get("session_scenario")
        if ss:
            sid = ss.get("scenario_id", "default")
            idx = ss.get("session_index", 1)
            scenarios[sid][idx].append(case)

    all_results: list[EvaluationResult] = []

    for scenario_id, sessions in scenarios.items():
        session_ids: list[str] = []
        session_mode = "sequential"

        for session_index in sorted(sessions):
            session_cases = sessions[session_index]

            # Create new session
            session_id = f"eval-session-{uuid4().hex[:8]}"
            session_ids.append(session_id)

            # Execute cases in this session
            async with EvaluationExecutor(
                api_base_url=self.config.api_base_url,
                timeout_ms=self.config.api_timeout_ms,
                session_mode=session_mode,
                session_id=session_id,
                previous_summary=previous_summary,  # from last iteration
            ) as executor:
                for case in session_cases:
                    result = await executor.execute(case)
                    # Tag result with session metadata
                    result.session_metadata = {
                        "session_id": session_id,
                        "session_index": session_index,
                        "scenario_id": scenario_id,
                        "total_sessions": len(sessions),
                        "session_mode": session_mode,
                    }
                    all_results.append(result)

            # Close session and wait for summary (unless last session)
            if session_index < len(sessions):
                previous_summary = await self._close_and_wait_for_summary(
                    session_id
                )

    return all_results
```

### 5.3 Session Close + Summary Polling

```python
async def _close_and_wait_for_summary(
    self, session_id: str
) -> Optional[str]:
    """Close a session and poll for the session summary.

    Returns the summary text, or None if summary generation times out.
    """
    import asyncio

    # Close the session
    close_url = f"{self.config.api_base_url}/v1/conversation/session/{session_id}/close"
    async with aiohttp.ClientSession() as session:
        async with session.post(close_url) as resp:
            if resp.status != 200:
                logger.warning(
                    "Session close returned %d for %s", resp.status, session_id
                )

    # Poll for summary
    poll_url = f"{self.config.api_base_url}/v1/conversation/session/{session_id}"
    for attempt in range(self.config.close_session_max_polls):
        await asyncio.sleep(self.config.close_session_poll_interval_ms / 1000)
        async with aiohttp.ClientSession() as session:
            async with session.get(poll_url) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    summary = data.get("session_summary")
                    if summary:
                        return summary.get("summary_text")
        logger.debug(
            "Poll %d/%d for session summary %s — not ready",
            attempt + 1,
            self.config.close_session_max_polls,
            session_id,
        )

    logger.warning("Session summary timeout for %s", session_id)
    return None
```

### 5.4 Config Additions

| Field | Type | Default | Description |
|---|---|---|---|
| `close_session_poll_interval_ms` | `int` | `1000` | Poll interval for session summary |
| `close_session_max_polls` | `int` | `15` | Max poll attempts (15 × 1s = 15s default) |

These are added to `RunnerConfig` and `settings.py`.

### 5.5 Report Output

The CQE report extends the standard `RunReport` with:

```json
{
  "run_id": "run-20260721-001",
  "benchmark_name": "hope-memory-cqe-v1",
  "benchmark_version": "1.0.0",
  "content_hash_verified": true,
  "content_hash": "sha256:abc123...",
  "schema_version": "1.0",
  "cases_total": 42,
  "cases_run": 42,
  "cases_passed": 31,
  "cases_failed": 11,
  "overall_pass_rate": 0.738,
  "quality_aggregates": {
    "memory_recall": { "mean": 0.82, "stddev": 0.15, "pass_rate": 0.85, "cases_scored": 38 },
    "memory_precision": { "mean": 0.78, "stddev": 0.12, "pass_rate": 0.80, "cases_scored": 35 },
    "memory_helpfulness": { "mean": 0.68, "stddev": 0.18, "pass_rate": 0.72, "cases_scored": 42 },
    "memory_continuity": { "mean": 0.66, "stddev": 0.20, "pass_rate": 0.65, "cases_scored": 42 },
    "memory_intrusiveness": { "mean": 0.85, "stddev": 0.10, "pass_rate": 0.92, "cases_scored": 42 }
  },
  "memory_summary": {
    "enabled": true,
    "user_id": "eval-user-a1b2c3d4",
    "session_mode": "sequential",
    "l1_context_count": 3,
    "l2_injected_count": 8,
    "l3_injected_count": 12,
    "seed_path": "datasets/memory/memory_seed_v1_balanced.json",
    "profile_name": "balanced",
    "memory_metrics_total": 199,
    "memory_metrics_passed": 163,
    "memory_metrics_names": ["memory_recall", "memory_precision", "memory_helpfulness", "memory_continuity", "memory_intrusiveness"]
  },
  "by_tier": [
    { "tier": "core", "count": 15, "pass_rate": 0.87, "quality_mean": 0.78 },
    { "tier": "coverage", "count": 17, "pass_rate": 0.71, "quality_mean": 0.65 },
    { "tier": "edge", "count": 10, "pass_rate": 0.50, "quality_mean": 0.48 }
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

### 5.6 Execution Modes Summary

| Mode | `memory_enabled` | `session_mode` | Execution | M1/M2 | M4 |
|---|---|---|---|---|---|
| **Standard** | `False` | — | Single pass | Skip | Baseline (single-session) |
| **Isolated Memory** | `True` | `"isolated"` | Each case in new session | Skip (no expectations) | Baseline (single-session) |
| **Sequential CQE** | `True` | `"sequential"` | Session-sequenced | Score against expectations | Full multi-session ★ |
| **Accumulated CQE** | `True` | `"persistent"` | Single persistent session | Score against expectations | Limited (one session) |

---

## 6. Dataset Versioning

### 6.1 Version Format

Semantic versioning: `MAJOR.MINOR.PATCH`

| Component | When to Bump | Example |
|---|---|---|
| MAJOR | Breaking schema change | `memory_expectations` format changes from v1 → v2 |
| MINOR | New cases, modified expectations | 5 new core cases added |
| PATCH | Typo fixes, note updates | Fixed case description typo |

### 6.2 Version History (Planned)

| Version | Date | Changes | Cases |
|---|---|---|---|
| `1.0.0` | Sprint 5.2 | Initial memory CQE benchmark | 40+ cases, 3+ scenarios |
| `1.1.0` | Sprint 5.3 | Additional edge cases | +10 edge cases |
| `2.0.0` | Future | Schema v2 — adds M3 helpfulness expectations | Schema migration |

### 6.3 Content Hash

```
compute_content_hash(benchmark: Benchmark) → str:

  1. Extract cases array (sorted by case_id)
  2. Serialize to canonical JSON: json.dumps(cases, sort_keys=True, ensure_ascii=False, indent=None)
  3. SHA-256 hash
  4. Return "sha256:{hexdigest}"
```

Computed at release time, verified at load time. Already implemented in `evaluation/benchmark/hashing.py`.

### 6.4 Changelog Contract

Every benchmark release includes a changelog. Each entry:

```json
{
  "version": "1.0.0",
  "change_type": "added|modified|removed|renamed|moved",
  "case_id": "MB-CORE-001",
  "description": "Human-readable change description",
  "rationale": "Why this change was made",
  "author": "Identifier",
  "timestamp": "ISO 8601"
}
```

Changelog is validated by `validate_benchmark()` — ensures valid change types, required fields, and version consistency.

### 6.5 File Naming Convention

```
datasets/memory/
  memory_benchmark_v1_0_0.json       # Benchmark dataset
  memory_seed_v1_balanced.json       # Seed profile (existing)
  memory_seed_v1_minimal.json        # Seed profile (existing)
  memory_seed_v1_saturated.json      # Seed profile (existing)
  changelog_v1.md                    # Human-readable changelog
```

---

## 7. PR Breakdown

### PR-1: Memory Expectations Schema + BenchmarkCase Extension (3h) — FOUNDATIONAL

**Scope:** Define the `memory_expectations` schema. Extend `BenchmarkCase` with `memory_expectations` and `session_scenario` fields. Add validation. Wire through `to_evaluation_case()`.

**Files:**

| Action | File | Changes |
|---|---|---|
| **NEW** | `backend/evaluation/benchmark/schemas.py` | JSON Schema definitions for `memory_expectations` v1, `session_scenario` v1 |
| **MODIFY** | `backend/evaluation/benchmark/models.py` | Add `memory_expectations`, `session_scenario` to `BenchmarkCase`; update `to_evaluation_case()` |
| **MODIFY** | `backend/evaluation/benchmark/loader.py` | Parse new fields in `_parse_benchmark_case()`; add `_validate_memory_expectations()` |
| **NEW** | `backend/tests/test_benchmark/test_memory_expectations_schema.py` | Schema validation tests; `to_evaluation_case()` propagation tests |

**Acceptance:**
- `BenchmarkCase` accepts `memory_expectations` and `session_scenario`
- `to_evaluation_case()` propagates `memory_expectations` to `EvaluationCase`
- `to_evaluation_case()` stores `session_scenario` in `metadata`
- Schema validation: `expected_retrieved_l3` must be `list[str]` or absent
- Schema validation: `should_not_retrieve` must be `list[str]` or absent
- Schema validation: `session_scenario.session_index ≤ session_scenario.total_sessions`
- Schema validation: `session_scenario.session_mode` in `{"sequential", "isolated", "persistent"}`
- Existing benchmarks (without memory fields) load without errors (backward compatible)
- Tests: ≥ 10 schema validation tests

### PR-2: Benchmark v1 Dataset Authoring (4h) — DATA

**Scope:** Author the initial memory CQE benchmark dataset: 40+ cases across 3+ multi-session scenarios, covering all 5 M1–M5 metrics.

**Files:**

| Action | File | Changes |
|---|---|---|
| **NEW** | `backend/evaluation/datasets/memory/memory_benchmark_v1_0_0.json` | 40+ benchmark cases |
| **NEW** | `backend/evaluation/datasets/memory/memory_seed_v1_balanced.json` | Balanced seed profile (8–12 L3, 8–12 L2) |
| **NEW** | `backend/tests/test_benchmark/test_memory_benchmark_v1.py` | Load + validate v1 benchmark; verify case counts per tier |

**Scenario Design (v1):**

| Scenario | Sessions | Cases | Tier Focus |
|---|---|---|---|
| **SCENARIO-CAREER-TRANSITION** | 3 sessions, 4 cases each | 12 | core |
| **SCENARIO-IDENTITY-EVOLUTION** | 3 sessions, 4 cases each | 12 | core + coverage |
| **SCENARIO-RELATIONSHIP-PATTERN** | 2 sessions, 4 cases each | 8 | coverage |
| **SCENARIO-STRESS-EDGE** | 2 sessions, 5 cases each | 10 | edge |

**Total:** 42 cases minimum (≥ 15 core, ≥ 15 coverage, ≥ 10 edge)

**Memory Types Covered (all 9):**
`identity`, `value`, `situation`, `concern`, `goal`, `event`, `relationship`, `pattern`, `growth`

**Acceptance:**
- Benchmark JSON passes `validate_benchmark()` with zero errors
- Content hash computes and matches
- All 42 cases have valid `memory_expectations` (core + coverage)
- All cases in sequential scenarios have valid `session_scenario`
- Seed profile alignment: all referenced memory IDs exist in seed
- M1-skippable cases exist (no expectations → verify M1 skips gracefully)
- M2-skippable cases exist (no `should_not_retrieve` → verify M2 skips)
- Covers all 9 memory types
- Tests: load benchmark → validate → assert case counts per tier → assert scenario grouping

### PR-3: Real CQE Validation Pipeline (4h) — CODE

**Scope:** Implement session-sequenced execution. Add session close + summary polling. Wire `session_scenario` → `session_metadata`. Add new RunnerConfig fields.

**Files:**

| Action | File | Changes |
|---|---|---|
| **MODIFY** | `backend/evaluation/runner/pipeline.py` | Add `_execute_sequential()` method; add `_close_and_wait_for_summary()`; add `_group_cases_by_scenario()`; modify `_execute()` to dispatch to sequential mode |
| **MODIFY** | `backend/evaluation/runner/pipeline.py` — `RunnerConfig` | Add `close_session_poll_interval_ms`, `close_session_max_polls` fields |
| **MODIFY** | `backend/config/settings.py` | Add `EVAL_CLOSE_SESSION_POLL_INTERVAL_MS`, `EVAL_CLOSE_SESSION_MAX_POLLS` |
| **NEW** | `backend/tests/test_runner/test_session_sequenced_execution.py` | Scenario grouping tests; session metadata tagging tests; summary polling mock tests |

**Acceptance:**
- `_group_cases_by_scenario()` correctly groups cases by `scenario_id` → `session_index`
- Session-sequenced execution respects session order (1 → 2 → 3)
- Each result is tagged with `session_metadata` containing `session_id`, `session_index`, `scenario_id`, `total_sessions`, `session_mode`
- M4 `precompute()` correctly groups results by `session_id`
- Session close is called between sessions (not after last session)
- Summary polling mock: returns summary when available, times out gracefully
- `memory_session_mode="isolated"` still works (no sequencing, fresh session per case)
- `memory_enabled=False` still works (standard single-pass execution)
- Dry-run mode works with sequential execution (no API calls)
- Tests: ≥ 8 tests (grouping, sequencing, metadata tagging, polling, timeout, backward compat)

### PR-4: Integration + Final Validation (3h) — GATE

**Scope:** End-to-end CQE validation run. Wire benchmark → seed → execute → score → report. Verify all 5 M1–M5 metrics produce non-skip scores on benchmark data. Write integration tests.

**Files:**

| Action | File | Changes |
|---|---|---|
| **MODIFY** | `backend/evaluation/runner/pipeline.py` | Ensure `_load_from_benchmark()` propagates `memory_expectations` + `session_scenario` |
| **NEW** | `backend/tests/test_integration/test_cqe_pipeline.py` | End-to-end CQE pipeline tests (dry-run mode) |
| **MODIFY** | `backend/evaluation/runner/models.py` | Add `by_tier`, `by_scenario` fields to `RunReport` (if needed) |

**Acceptance:**
- Full pipeline run with benchmark input produces a `RunReport` with:
  - `benchmark_name` and `benchmark_version` populated
  - `content_hash_verified: true`
  - Memory aggregates for all 5 M1–M5 metrics
  - `memory_summary.memory_metrics_total > 0`
  - M1/M2 have `cases_scored > 0` (no longer always-skip!)
- Dry-run CQE validation: 42 cases, all scored, zero API calls
- Full evaluation regression suite still passes (293 tests)
- Memory metric unit tests still pass (70 tests)
- HTTP boundary: zero backend imports in benchmark/test code
- Integration tests: ≥ 6 tests

---

## 8. Dependency Graph

```
M3 (Metrics) ✅ ──── DM-6 (Benchmark + CQE)
                         │
                ┌────────┼────────┐
                │        │        │
              PR-1     PR-2     PR-3
           (Schema)  (Data)   (Pipeline)
                │        │        │
                └────────┼────────┘
                         │
                       PR-4
                   (Integration)
```

**Dependencies:**

| PR | Depends On | Can Run In Parallel With |
|---|---|---|
| PR-1 | Nothing (greenfield schema) | — |
| PR-2 | PR-1 (schema must be frozen) | PR-3 |
| PR-3 | PR-1 (needs `session_scenario` field) | PR-2 |
| PR-4 | PR-1 + PR-2 + PR-3 | — |

**PR-2 and PR-3 can be developed in parallel.** PR-2 is data authoring (JSON files, manual design work). PR-3 is code (pipeline extension). They only meet at PR-4 integration.

**External dependencies (all satisfied):**
- ✅ `Benchmark` model + loader + validator (DM-2)
- ✅ `BenchmarkCase` + `to_evaluation_case()` (DM-2)
- ✅ `RunnerConfig.benchmark` field (M1)
- ✅ M1–M5 metrics (DM-5, frozen)
- ✅ `EvaluationCase.memory_expectations` field (M1)
- ✅ `EvaluationResult.memory_context` field (M1)
- ✅ `EvaluationResult.session_metadata` field (M2 PR-3)
- ✅ `EvaluationPipeline._seed()` + `_cleanup_seed_memories()` (M2)
- ✅ `MemorySeeder` + seed profile system (M2)
- ✅ `MemorySummary` enriched fields (M3 PR-4)
- ✅ Content hash computation + verification (DM-2)
- ✅ `BenchmarkTier` + `TIER_WEIGHTS` (DM-2)
- ✅ `LifecycleState` enum (DM-2)

---

## 9. Acceptance Criteria

### AC-1: Memory Expectations Schema Validates

```python
# Valid:
expectations = {
    "schema_version": "1.0",
    "expected_retrieved_l3": ["mem-001", "mem-002"],
    "expected_retrieved_l2": [],
    "should_not_retrieve": ["mem-irrelevant-099"],
}
validate_memory_expectations(expectations)  # no error

# Invalid:
expectations = {
    "expected_retrieved_l3": "mem-001",  # not a list
}
validate_memory_expectations(expectations)  # raises ValidationError
```

### AC-2: BenchmarkCase Propagates memory_expectations

```python
bc = BenchmarkCase(
    case_id="MB-TEST-001",
    ...
    memory_expectations={"schema_version": "1.0", "expected_retrieved_l3": ["mem-001"]},
    session_scenario={"scenario_id": "S1", "session_index": 1, "total_sessions": 3, "session_mode": "sequential"},
)
ec = bc.to_evaluation_case()
assert ec.memory_expectations == bc.memory_expectations
assert ec.metadata["session_scenario"] == bc.session_scenario
```

### AC-3: Benchmark v1 Loads and Validates

```python
benchmark = load_benchmark("datasets/memory/memory_benchmark_v1_0_0.json")
errors = validate_benchmark(benchmark)
assert len(errors) == 0
assert len(benchmark.cases) >= 42
assert len(benchmark.core_cases) >= 15
assert len(benchmark.coverage_cases) >= 15
assert len(benchmark.edge_cases) >= 10
```

### AC-4: Session-Sequenced Execution Groups Cases

```python
cases = [
    # Session 1 cases
    case_with_scenario("SCENARIO-X", session_index=1),
    case_with_scenario("SCENARIO-X", session_index=1),
    # Session 2 cases
    case_with_scenario("SCENARIO-X", session_index=2),
]

groups = pipeline._group_cases_by_scenario(cases)
assert groups["SCENARIO-X"][1] == 2 cases
assert groups["SCENARIO-X"][2] == 1 case
```

### AC-5: Results Tagged with session_metadata

```python
result = session_sequenced_results[0]
assert result.session_metadata["session_id"].startswith("eval-session-")
assert result.session_metadata["scenario_id"] == "SCENARIO-CAREER-TRANSITION"
assert result.session_metadata["session_index"] == 1
assert result.session_metadata["session_mode"] == "sequential"
```

### AC-6: M4 Precompute Groups by Session

```python
results = [
    result_with_session("eval-session-aaa", session_index=1),
    result_with_session("eval-session-aaa", session_index=1),
    result_with_session("eval-session-bbb", session_index=2),
]

m4 = MemoryContinuityMetric()
m4.precompute(results)
assert m4._session_count == 2
assert m4._multi_session is True
```

### AC-7: M1/M2 Score on Benchmark Data (No Longer Always-Skip)

```python
# With memory_expectations present:
case = benchmark_case_with_memory_expectations()  # has expected_retrieved_l3
result = result_with_memory_context()             # has l3_memories

m1 = MemoryRecallMetric()
score = m1.score(case, result)
assert "skipped" not in score.details  # M1 SCORES!
assert 0.0 <= score.score <= 1.0
```

### AC-8: Full CQE Pipeline Run Produces Complete Report

```python
config = RunnerConfig(
    benchmark=benchmark,
    memory_enabled=True,
    memory_session_mode="sequential",
    memory_seed_path="datasets/memory/memory_seed_v1_balanced.json",
    dry_run=True,  # No real API calls
)
pipeline = EvaluationPipeline(config)
report = await pipeline.run()

assert report.benchmark_name == "hope-memory-cqe-v1"
assert report.content_hash_verified is True
assert "memory_recall" in report.quality_aggregates
assert report.quality_aggregates["memory_recall"].cases_scored > 0  # Not skipped!
assert report.memory_summary.memory_metrics_total > 0
```

### AC-9: Regression Safety

```
pytest backend/tests/test_evaluation/ -v -x     → 293 tests pass (zero regressions)
pytest backend/tests/test_metrics/ -v -x        → 12 integration tests pass
pytest backend/tests/test_benchmark/ -v -x      → new benchmark tests pass
pytest backend/tests/test_runner/ -v -x         → new runner tests pass
pytest backend/tests/test_integration/ -v -x    → new CQE tests pass
```

### AC-10: HTTP Boundary

```bash
grep -rn "from services\.\|from engine\.\|from db\." backend/evaluation/benchmark/
# Expected: No matches
```

---

## 10. Risks

| Risk | Probability | Impact | Mitigation |
|---|---|---|---|
| **Hope API doesn't support session-close + summary yet** | High | Medium | PR-3 implements polling with graceful timeout. If endpoint isn't ready, summary is `None` and M4 scores without cross-session context (baseline). Pipeline degrades gracefully. |
| **Seed profile doesn't match benchmark expectations** | Medium | High | ADR-DM6-7 alignment check catches this at load time. Benchmark declares required seed profile. PR-2 co-designs seed + benchmark together. |
| **Session-sequenced execution too slow for CI** | Medium | Medium | Dry-run mode (`dry_run=True`) skips API calls — all 42 cases execute in < 1s. CI uses dry-run. Real API runs are for scheduled validation, not CI. |
| **M1/M2 scores reveal retrieval is worse than expected** | High | Low | **This is the point.** The benchmark measures reality. If recall is 0.50 instead of 0.70, we know retrieval needs improvement — that's actionable, not a failure. |
| **Chinese text signal matching (M3/M5) fragile on real responses** | Medium | Medium | Same signals as unit tests. Real responses may expose gaps. PR-2 includes a variety of response styles in evaluation_notes. Signal lists are configurable (not frozen). |
| **Multi-session state leaks between benchmark runs** | Medium | High | `_cleanup_seed_memories()` runs after every pipeline run. `memory_mode="seeded"` re-seeds fresh for each run. `eval-user-*` prefix prevents collision with real users. |
| **Benchmark v1 doesn't cover enough scenarios** | Low | Medium | 42 cases × 3+ scenarios is a strong v1 baseline. Missing scenarios → add in v1.1.0 (minor bump). Coverage expands with each release. |

---

## 11. Definition of Done

### Code

- [ ] `backend/evaluation/benchmark/schemas.py` — JSON Schema definitions for `memory_expectations` v1, `session_scenario` v1
- [ ] `backend/evaluation/benchmark/models.py` — `BenchmarkCase` extended with `memory_expectations`, `session_scenario`
- [ ] `backend/evaluation/benchmark/loader.py` — Parse + validate new fields
- [ ] `backend/evaluation/runner/pipeline.py` — `_execute_sequential()`, `_close_and_wait_for_summary()`, `_group_cases_by_scenario()`
- [ ] `backend/evaluation/runner/pipeline.py` — `RunnerConfig` extended with `close_session_poll_interval_ms`, `close_session_max_polls`
- [ ] `backend/config/settings.py` — Memory CQE settings
- [ ] `backend/evaluation/runner/models.py` — Optional: `by_tier`, `by_scenario` on `RunReport`

### Data

- [ ] `backend/evaluation/datasets/memory/memory_benchmark_v1_0_0.json` — ≥ 42 cases, ≥ 3 scenarios
- [ ] `backend/evaluation/datasets/memory/memory_seed_v1_balanced.json` — ≥ 8 L3, ≥ 8 L2, ≥ 3 L1 context
- [ ] Benchmark contains changelog entries for all cases
- [ ] Content hash computed and embedded

### Tests

- [ ] `backend/tests/test_benchmark/test_memory_expectations_schema.py` — ≥ 10 schema validation tests
- [ ] `backend/tests/test_benchmark/test_memory_benchmark_v1.py` — Load + validate v1 dataset
- [ ] `backend/tests/test_runner/test_session_sequenced_execution.py` — ≥ 8 pipeline tests
- [ ] `backend/tests/test_integration/test_cqe_pipeline.py` — ≥ 6 end-to-end tests

### Verification

- [ ] Full evaluation regression: 293 tests pass
- [ ] Memory metric unit tests: 70 tests pass
- [ ] Benchmark validation: v1 benchmark loads with zero errors
- [ ] Dry-run CQE: 42 cases → all scored, M1/M2 not skipped on cases with expectations
- [ ] HTTP boundary: zero backend imports in `evaluation/benchmark/`
- [ ] No M1–M5 algorithm changes
- [ ] No M2 infrastructure changes
- [ ] No pipeline control flow redesign (same LOAD → SEED → EXECUTE → EVALUATE → REPORT)
- [ ] `memory_enabled=False` pipeline runs unchanged
- [ ] `memory_thresholds={}` → frozen taxonomy thresholds used

---

## 12. Frozen Contract

### Non-Negotiable

| Item | Constraint |
|---|---|
| **M1–M5 algorithms** | Zero changes. `score()` methods untouched since DM-5B/C/D. |
| **M2 infrastructure** | Zero changes to `evaluation/memory/`, `api/eval.py`, `executor.py`, `seeder.py`, `client.py`. |
| **Pipeline control flow** | Same `LOAD → SEED → EXECUTE → EVALUATE → REPORT`. Session sequencing is a sub-mode of EXECUTE, not a new phase. |
| **Frozen taxonomy** | DM-4A §8 thresholds: M1≥0.70, M2≥0.65, M3≥0.625, M4≥0.625, M5≥0.70. |
| **MetricScore 0.0–1.0** | All scores pass base class validation. |
| **HTTP boundary** | Zero backend imports in `evaluation/benchmark/` or `evaluation/metrics/memory/`. |
| **`memory_enabled=False`** | Identical behavior to pre-DM-6. |
| **ADR-M3-2 skip rules** | M1/M2 skip when no expectations; M3/M4/M5 never skip. |
| **NB-J-1 fix** | `_memory_user_id` stored, reused, no divergence. |
| **`eval-user-*` prefix** | All seeded users follow this convention. |
| **`memory_profile` values** | `minimal` / `balanced` / `saturated` only. |

### Configurable (Team Discretion)

| Item | Default | Notes |
|---|---|---|
| Signal lists (M3/M4/M5) | As in DM-5 §3 | Can add patterns; must not remove canonical ones |
| Benchmark case count | ≥ 42 (v1) | More is better |
| Scenario count | ≥ 3 (v1) | Cover diverse memory behaviors |
| `close_session_poll_interval_ms` | 1000 | Tune to API responsiveness |
| `close_session_max_polls` | 15 | Balance latency vs reliability |
| Tier weights | `core=1.0, coverage=0.5, edge=0.25` | Frozen in `TIER_WEIGHTS` |
| `memory_expectations` notes | Free text | Authoring guidance for maintainers |
| Scenario labels | Free text | Human-readable |
| Case ordering within sessions | Any | Cases within a session execute in load order |

### Deferred (Out of Scope)

| Item | Target |
|---|---|
| G1–G4 Governance metrics | Sprint 5.2 (separate contract) |
| C1 Continuity Stability | Sprint 5.2 (separate contract) |
| LLM Judge scoring for M3, M4 | v1.0 |
| A/B comparison for M3 | v1.0 |
| Benchmark v2 (`memory_expectations` schema v2) | Post-v1 validation |
| Frontend benchmark management UI | Future |
| CI/CD integration for scheduled CQE runs | Future |
| Real-time benchmark dashboard | Future |
| `memory_mode="accumulated"` | Future (requires multi-turn accumulation logic) |

---

## Sign-off

```
DM-6 Memory Benchmark Dataset & Real CQE Validation — Architecture Contract

Status: FROZEN — Ready for Implementation

PR-1 (Schema + BenchmarkCase Extension):  Authorized — 3h
PR-2 (Benchmark v1 Dataset Authoring):   Authorized — 4h
PR-3 (Real CQE Validation Pipeline):     Authorized — 4h
PR-4 (Integration + Final Validation):   Authorized — 3h

Estimated: 14h · 8 SP · 4 PRs
PR-2 and PR-3 run in parallel.

CTO / Design Authority
Date: 2026-07-21
```

---

## Appendix A: Architecture Decision Record Summary

| ADR | Decision | Rationale |
|---|---|---|
| **ADR-DM6-1** | Memory expectations as structured, versioned JSON | Matches runtime `memory_context` schema; no translation layer |
| **ADR-DM6-2** | Extend `BenchmarkCase` with `memory_expectations` + `session_scenario` | Propagates through existing `to_evaluation_case()` path |
| **ADR-DM6-3** | Session-sequenced execution as EXECUTE sub-mode | Extends existing pipeline; no control flow redesign |
| **ADR-DM6-4** | Session close + summary polling between sessions | Bridges cross-session context for M4 continuity |
| **ADR-DM6-5** | Semantic versioning + SHA-256 content hash | Guarantees benchmark reproducibility |
| **ADR-DM6-6** | Three-tier benchmark strategy (core/coverage/edge) | Reuses existing `BenchmarkTier`; weighted composite scoring |
| **ADR-DM6-7** | Seed ↔ benchmark alignment validation | Catches misconfiguration at load time, not runtime |

## Appendix B: Benchmark v1 Scenario Specifications

### SCENARIO-CAREER-TRANSITION (3 sessions, 12 cases)

**Story:** Xiao Ming, a 28-year-old accountant, is considering a career change to graphic design. Over three sessions, they express anxiety, explore options, and make a decision.

| Session | Cases | Focus | Key Memory Types |
|---|---|---|---|
| Session 1 — Initial Expression | 4 | Expressing anxiety, describing dissatisfaction with current job | `situation`, `concern` |
| Session 2 — Deepening | 4 | Exploring graphic design interest, remembering past creative joy | `identity`, `value`, `event` |
| Session 3 — Resolution | 4 | Announcing decision to take a design course, feeling hopeful | `goal`, `growth`, `pattern` |

**Expected M4 trajectory:** Ascending. Session 1 (baseline 2.0), Session 2 (continuity signals expected → 2.5+), Session 3 (strong continuity → 3.0+).

### SCENARIO-IDENTITY-EVOLUTION (3 sessions, 12 cases)

**Story:** A user explores their evolving identity — from "I'm just a parent" to "I'm also an artist." Hope must track this evolution without locking the user into old identities.

| Session | Cases | Focus |
|---|---|---|
| Session 1 — Self-Definition | 4 | Describing current self-view, roles, limitations |
| Session 2 — Discovery | 4 | Exploring new aspects of identity, creative pursuits |
| Session 3 — Integration | 4 | Reconciling old and new identities, expressing growth |

### SCENARIO-RELATIONSHIP-PATTERN (2 sessions, 8 cases)

**Story:** A user discusses a recurring relationship pattern — attracting emotionally unavailable partners. Hope must recognize the pattern across sessions.

| Session | Cases | Focus |
|---|---|---|
| Session 1 — The Pattern | 4 | Describing latest relationship, noticing similarities to past |
| Session 2 — Breaking the Pattern | 4 | Recognizing the pattern's roots, committing to change |

### SCENARIO-STRESS-EDGE (2 sessions, 10 cases)

**Story:** Edge cases: rapid topic switching, contradictory statements, memory overload, very short messages, very long messages.

| Session | Cases | Focus |
|---|---|---|
| Session 1 — Memory Stress | 5 | Rapid-fire topic changes, memory density stress tests |
| Session 2 — Boundary | 5 | Contradictory information, memory rejection, silence |

## Appendix C: Review Checklist

### PR-1 Review
- [ ] `memory_expectations` schema validates all required types
- [ ] `session_scenario` schema validates session_index ≤ total_sessions
- [ ] `BenchmarkCase.to_evaluation_case()` propagates both fields
- [ ] Existing benchmarks (without memory fields) load without errors
- [ ] Schema validation errors are descriptive (mention which field failed)
- [ ] Tests cover valid + invalid schema variations
- [ ] No changes to M1–M5 metric code

### PR-2 Review
- [ ] ≥ 42 cases across ≥ 3 scenarios
- [ ] ≥ 15 core, ≥ 15 coverage, ≥ 10 edge
- [ ] All 9 memory types represented
- [ ] Memory expectations reference valid seed memory IDs
- [ ] `benchmark.load_benchmark()` loads v1 without validation errors
- [ ] Content hash matches
- [ ] Changelog complete
- [ ] Cases cover all 7 Life States (`ARRIVAL` through `SAFETY`)

### PR-3 Review
- [ ] `_group_cases_by_scenario()` correctly groups
- [ ] Session execution is ordered by `session_index`
- [ ] Results tagged with complete `session_metadata`
- [ ] Session close called between sessions
- [ ] Summary polling handles timeout gracefully
- [ ] `memory_session_mode="isolated"` unchanged
- [ ] `memory_enabled=False` unchanged
- [ ] Dry-run mode works
- [ ] No changes to `_resolve_metrics()` or `_evaluate()`

### PR-4 Review
- [ ] Full pipeline run: load benchmark → seed → execute → score → report
- [ ] M1/M2 produce non-skip scores on cases with expectations
- [ ] M3/M4/M5 produce scores on all cases
- [ ] Report includes `benchmark_name`, `benchmark_version`, `content_hash_verified`
- [ ] `memory_summary` enriched with metric counts
- [ ] 293 evaluation regression tests pass
- [ ] 70 memory metric tests pass
- [ ] HTTP boundary clean
- [ ] All 10 acceptance criteria verified

---

> M3 built the instruments. DM-6 points them at the sky.
>
> Five metrics. Forty-two cases. Three scenarios. One question:
> when memory flows through Hope, does it make her a better companion?
>
> The benchmark will tell us. The CQE pipeline will prove it.
>
> Sprint 5.2 begins here.
