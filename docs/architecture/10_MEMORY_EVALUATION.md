# 10 — Memory Evaluation Architecture

**Status:** Architecture Design — Sprint 5.1.x
**Author:** CTO / Design Authority
**Date:** 2026-07-19
**Sprint:** Sprint 5.1.x — Memory Evaluation Integration
**Dependencies:** Sprint 5.1 (Memory Pipeline), CQE Evaluation Runner v0.2, Regression Package v1.0
**References:** [08_MEMORY_SYSTEM.md](08_MEMORY_SYSTEM.md) v4, [09_MEMORY_GOVERNANCE.md](09_MEMORY_GOVERNANCE.md) v1, [EVALUATION_RUNNER_DESIGN.md](../evaluation/EVALUATION_RUNNER_DESIGN.md) v0.2, [PHASE3_REGRESSION_ARCHITECTURE.md](../evaluation/PHASE3_REGRESSION_ARCHITECTURE.md) v1.0

---

## Table of Contents

1. [Architecture Overview](#1-architecture-overview)
2. [RunnerConfig Extension](#2-runnerconfig-extension)
3. [Evaluation Executor Extension](#3-evaluation-executor-extension)
4. [Memory Benchmark Design](#4-memory-benchmark-design)
5. [CQE Memory Metrics](#5-cqe-memory-metrics)
6. [Regression Integration](#6-regression-integration)
7. [Implementation Roadmap](#7-implementation-roadmap)

---

# 1. Architecture Overview

## 1.1 The Problem

Today CQE always starts a **fresh conversation session** for every evaluation case. Each case is an isolated, single-session interaction between a simulated user and Hope.

This means:

1. **Memory is never actually evaluated.** The CQE pipeline has no mechanism to pre-load Memory before a conversation, no mechanism to persist sessions across cases, and no metrics to measure Memory's impact.
2. **Memory continuity can't be measured.** M4 Continuity (the decisive metric from Sprint 5.1) can only be validated in unit tests with mock data — never in a real evaluation run.
3. **Memory regression can't be detected.** When the Memory system changes (new extraction prompts, different retrieval weights), there is no automated way to know if quality improved or regressed.

The Sprint 5.1 CQE Benchmark validated Memory quality with **hardcoded Mock Core Memories in unit tests**. This validated the concept. Now we need to make it part of the evaluation pipeline.

## 1.2 Design Goal

Make CQE capable of evaluating the Memory System **as a first-class concern**, without breaking any existing behavior.

The key insight: **Memory evaluation is a superset of conversation evaluation.** The same CQE pipeline (LOAD → EXECUTE → EVALUATE → REPORT) runs, but with a new Memory Seeding phase injected before EXECUTE, and Memory-specific metrics added to EVALUATE.

## 1.3 Extended Pipeline

```
                        ┌────────────────────┐
                        │   RunnerConfig      │
                        │   (extended)        │
                        │                     │
                        │   memory_enabled    │
                        │   memory_seed       │
                        │   memory_profile    │
                        │   memory_mode       │
                        └────────┬───────────┘
                                 │
                                 ▼
┌──────────────────────────────────────────────────────────────────┐
│                     EvaluationPipeline                            │
│                                                                   │
│  ┌──────────┐   ┌──────────┐   ┌──────────┐   ┌──────────┐   ┌──────────┐
│  │  LOAD    │──▶│  SEED    │──▶│ EXECUTE  │──▶│ EVALUATE │──▶│  REPORT  │
│  │  cases   │   │ memory   │   │ call API │   │ score    │   │  write   │
│  └──────────┘   └──────────┘   └──────────┘   └──────────┘   └──────────┘
│                      │                              │
│                      │                              │
│             ┌────────▼────────┐          ┌──────────▼──────────┐
│             │ MemorySeed      │          │ Memory Metrics         │
│             │                 │          │                        │
│             │ Seed memories   │          │ memory_recall          │
│             │ into Hope DB    │          │ memory_precision       │
│             │ via Eval API    │          │ memory_helpfulness     │
│             └─────────────────┘          │ memory_continuity      │
│                                          │ memory_intrusiveness   │
│                                          │ governance_trust       │
│                                          │ governance_control     │
│                                          │ governance_accuracy    │
│                                          │ governance_compliance  │
│                                          │ continuity_stability   │
│                                          └────────────────────────┘
└──────────────────────────────────────────────────────────────────┘
```

### Phase Comparison: Without Memory vs With Memory

| Phase | memory_enabled = false (Today) | memory_enabled = true (New) |
|-------|-------------------------------|----------------------------|
| LOAD | Load cases from dataset/benchmark | Same — unchanged |
| **SEED** | **N/A** | **Seed Memory into Hope DB. Set up session continuity.** |
| EXECUTE | Fresh session per case. Send messages. | Persistent session across cases. Messages sent with Memory context. Session close triggers extraction. |
| EVALUATE | SNEAR quality metrics | SNEAR quality metrics **+ Memory metrics (M1–M5, G1–G4, C1)** |
| REPORT | summary / cases / failures JSON | Same + **memory section in summary.json** |

## 1.4 Memory Evaluation Modes

Three evaluation modes, controlled by `memory_mode`:

| Mode | Description | Use Case |
|------|-------------|----------|
| **`"disabled"`** (default) | No Memory. Fresh session per case. Identical to today's behavior. | Baseline runs. Backward compatibility. |
| **`"seeded"`** | Pre-seed Memory into DB before execution. Cases share a persistent user. | Evaluate Memory retrieval, relevance, and helpfulness against known seed data. |
| **`"accumulated"`** | Seed + accumulate. Session end triggers real extraction. Cases run in order with shared session context. | Evaluate full Memory pipeline: extraction quality, continuity over time, governance. |

### Mode Decision Tree

```
Q: Do you want to evaluate Memory?
├── No  → mode = "disabled" (today's behavior, unchanged)
└── Yes → Q: Do you want to use pre-seeded memories or real extraction?
          ├── Pre-seeded only → mode = "seeded"
          │     (Fast. Deterministic. Tests retrieval quality.)
          └── Pre-seeded + real extraction → mode = "accumulated"
                (Full pipeline. Tests extraction + retrieval + governance.)
```

## 1.5 Component Ownership Boundaries

Memory evaluation introduces new components. Ownership boundaries are critical:

```
┌─────────────────────────────────────────────────────────┐
│  CQE Evaluation Layer (existing — unchanged core)        │
│                                                          │
│  evaluation/runner/                                      │
│    pipeline.py    ← gains SEED phase (conditional)       │
│    executor.py    ← gains session persistence (optional) │
│    models.py      ← gains 2 optional fields              │
│    config.py → RunnerConfig gains memory fields          │
│                                                          │
│  evaluation/memory/              ← NEW PACKAGE           │
│    seeder.py                     MemorySeed + MemorySeeder│
│    models.py                     MemorySeed models       │
│                                                          │
│  evaluation/metrics/memory/      ← NEW PACKAGE           │
│    memory_recall.py              M1 Recall metric        │
│    memory_precision.py           M2 Precision metric     │
│    memory_helpfulness.py         M3 Helpfulness metric   │
│    memory_continuity.py          M4 Continuity metric    │
│    memory_intrusiveness.py       M5 Intrusiveness metric │
│    governance_trust.py           G1 Trust metric         │
│    governance_control.py         G2 Control metric       │
│    governance_accuracy.py        G3 Accuracy metric      │
│    governance_compliance.py      G4 Compliance metric    │
│    continuity_stability.py       C1 Stability metric     │
│                                                          │
│  evaluation/benchmark/           ← EXTENDED              │
│    models.py                     BenchmarkCase gains    │
│                                  memory_expectations     │
└─────────────────────────────────────────────────────────┘
                                     │
                                     │  HTTP API calls
                                     ▼
┌─────────────────────────────────────────────────────────┐
│  Hope Backend (existing — unchanged)                     │
│                                                          │
│  /api/v1/memory       ← Memory API for seeding          │
│  /api/v1/conversation ← Conversation API for execution   │
│                                                          │
│  MemoryService         ← Called via API, not imported    │
│  ConversationService   ← Called via API, not imported    │
└─────────────────────────────────────────────────────────┘
```

**Critical constraint:** The CQE evaluation layer communicates with Hope **only through HTTP**. It never imports backend service code. The seeder calls `POST /api/v1/memory` to seed memories, `POST /api/v1/conversation/session/{id}/close` to trigger extraction. This keeps evaluation as an external, black-box assessment.

---

# 2. RunnerConfig Extension

## 2.1 New Configuration Fields

All new fields are **optional with sensible defaults**. When all memory fields are at their defaults, the pipeline behaves identically to today.

```python
@dataclass
class RunnerConfig:
    # ── Existing fields (unchanged) ────────────────────────────────
    dataset_path: str = ""
    benchmark: Optional["Benchmark"] = None
    api_base_url: str = "http://localhost:8000/api"
    api_timeout_ms: int = 30000
    diagnostic_metrics: List[str] = field(default_factory=lambda: [...])
    quality_metrics: List[str] = field(default_factory=lambda: [...])
    thresholds: Dict[str, float] = field(default_factory=dict)
    output_dir: str = "reports"
    category: Optional[str] = None
    difficulty: Optional[str] = None
    max_cases: Optional[int] = None
    quality_pass_threshold: float = 0.6
    dry_run: bool = False

    # ── NEW: Memory Evaluation fields ─────────────────────────────

    # ── Memory toggle ──────────────────────────────────────────────
    memory_enabled: bool = False
    # Master toggle. When False, all other memory fields are ignored
    # and the pipeline behaves identically to today.
    # When True: SEED phase activates. Memory metrics become available.

    # ── Memory mode ────────────────────────────────────────────────
    memory_mode: str = "seeded"
    # "disabled":  No Memory (equivalent to memory_enabled=False).
    # "seeded":    Pre-seed only. No real extraction.
    #              Tests: retrieval quality against known data.
    # "accumulated": Seed + real extraction + session persistence.
    #              Tests: full pipeline including extraction quality.

    # ── Memory seed ────────────────────────────────────────────────
    memory_seed_path: str = ""
    # Path to a JSON file containing Memory Seed definitions.
    # Format: MemorySeedFile (see §3.2).
    # Required when memory_mode ∈ {"seeded", "accumulated"}.
    # When empty: no seeding (use empty DB for accumulated mode).

    # ── Memory profile ─────────────────────────────────────────────
    memory_profile: str = "balanced"
    # "minimal":    Small seed set (5-10 L3 Core, 3-5 L2 Temporary).
    # "balanced":   Medium seed (15-25 L3 Core, 10-20 L2 Temporary).
    # "saturated":  Large seed (40-60 L3 Core, 80-100 L2 Temporary).
    # Profiles control seed size + retrieval behavior expectations.
    # NOTE: "baseline" is NOT a valid memory_profile value.
    # Baseline runs use memory_enabled=False instead.

    # ── Memory user identity ───────────────────────────────────────
    memory_user_id: str = ""
    # The anonymous_user_id used for Memory seeding and session
    # execution. All seeded cases share this user.
    # When empty: auto-generated UUID for the run.

    # ── Memory session mode ────────────────────────────────────────
    memory_session_mode: str = "persistent"
    # "isolated":   Each case gets a fresh session (like today).
    #               Memory is seeded once and shared across sessions.
    # "persistent": Cases share a single session in order.
    #               Each case appends to the same conversation.
    #               Session close triggers extraction (accumulated mode).
    # "sequential": Each case gets its own session, but sessions are
    #               ordered. Session N closes before Session N+1 opens.
    #               Session Summary is available to Session N+1.

    # ── Memory metrics ─────────────────────────────────────────────
    memory_metrics: List[str] = field(default_factory=list)
    # Names of Memory-specific metrics to activate.
    # Default empty = no memory metrics scored.
    # Available per D1 taxonomy:
    #   M1–M5: "memory_recall", "memory_precision",
    #     "memory_helpfulness", "memory_continuity",
    #     "memory_intrusiveness"
    #   G1–G4: "governance_trust", "governance_control",
    #     "governance_accuracy", "governance_compliance"
    #   C1:    "continuity_stability"

    # ── Memory metric thresholds ───────────────────────────────────
    memory_thresholds: Dict[str, float] = field(default_factory=dict)
    # Per-memory-metric threshold overrides.
    # Merged into config.thresholds at pipeline start.
    # Example: {"memory_recall": 0.7, "memory_precision": 0.65}

    # ── Memory seed backend ────────────────────────────────────────
    memory_backend: str = "api"
    # "api":  Seed via HTTP POST /api/v1/eval/memory/seed (default).
    # "mock": Use in-process mock MemoryService (for unit tests).
    #         Only available in test environments.
```

## 2.2 Field Interaction Matrix

| memory_enabled | memory_mode | Behavior |
|----------------|-------------|----------|
| `false` | (ignored) | **Identical to today.** No Memory phases. No Memory metrics. Full backward compatibility. |
| `true` | `"seeded"` | SEED phase runs before EXECUTE. Memory metrics available. No session persistence. No extraction. |
| `true` | `"accumulated"` | SEED phase + session persistence + extraction triggers. Full pipeline evaluation. |
| `true` | `"disabled"` | Equivalent to `memory_enabled=false` — escape hatch for mixed configs. |

## 2.3 Validation Rules

```python
def __post_init__(self) -> None:
    # ... existing validation ...

    # Memory validation (only when enabled)
    if self.memory_enabled:
        if self.memory_mode not in ("disabled", "seeded", "accumulated"):
            raise ValueError(
                f"memory_mode must be 'disabled', 'seeded', or "
                f"'accumulated', got '{self.memory_mode}'"
            )

        if self.memory_mode in ("seeded", "accumulated"):
            if not self.memory_seed_path:
                raise ValueError(
                    "memory_seed_path is required when "
                    f"memory_mode='{self.memory_mode}'"
                )

        if self.memory_session_mode not in (
            "isolated", "persistent", "sequential",
        ):
            raise ValueError(
                f"memory_session_mode must be 'isolated', "
                f"'persistent', or 'sequential'"
            )

        if self.memory_profile not in (
            "minimal", "balanced", "saturated",
        ):
            raise ValueError(
                f"memory_profile must be 'minimal', "
                f"'balanced', or 'saturated'"
            )
```

## 2.4 Configuration Examples

### Baseline run (today — no Memory)
```python
RunnerConfig(
    dataset_path="datasets/v1/batch_01.json",
    # memory_enabled defaults to False — nothing changes
)
```

### Memory retrieval evaluation (seeded mode)
```python
RunnerConfig(
    dataset_path="datasets/v1/batch_01.json",
    memory_enabled=True,
    memory_mode="seeded",
    memory_seed_path="datasets/memory/memory_seed_v1.json",
    memory_profile="balanced",
    memory_metrics=["memory_recall", "memory_precision", "memory_helpfulness"],
    memory_session_mode="isolated",
)
```

### Full Memory pipeline evaluation (accumulated mode)
```python
RunnerConfig(
    dataset_path="datasets/memory/memory_continuity_v1.json",
    memory_enabled=True,
    memory_mode="accumulated",
    memory_seed_path="datasets/memory/memory_seed_v1.json",
    memory_profile="balanced",
    memory_metrics=[
        "memory_recall", "memory_precision",
        "memory_helpfulness", "memory_intrusiveness",
        "governance_compliance", "continuity_stability",
    ],
    memory_session_mode="sequential",
    memory_user_id="eval-user-xiaoming-001",
)
```

### A/B Comparison: Memory ON vs OFF
```python
# Run A (baseline — no Memory)
config_a = RunnerConfig(
    dataset_path="datasets/memory/memory_continuity_v1.json",
    # memory_enabled=False (default)
)

# Run B (with Memory)
config_b = RunnerConfig(
    dataset_path="datasets/memory/memory_continuity_v1.json",
    memory_enabled=True,
    memory_mode="seeded",
    memory_seed_path="datasets/memory/memory_seed_v1.json",
    memory_metrics=[...],
)

# Compare RunReport A vs RunReport B via RegressionPipeline
```

---

# 3. Evaluation Executor Extension

## 3.1 Memory Seeding Phase (NEW)

The SEED phase runs between LOAD and EXECUTE when `memory_enabled=True`.

### Seed Phase Flow

```
LOAD complete
     │
     ▼
┌─────────────────────────────────────────────────────┐
│  SEED Phase (MemorySeeder)                          │
│                                                      │
│  1. Load MemorySeedFile from memory_seed_path       │
│  2. Resolve profile (memory_profile)                │
│  3. For each seed entry in the resolved profile:    │
│     a. POST /api/v1/eval/memory/seed                │
│        (system endpoint, gated by ENABLE_EVAL_API)  │
│     b. Verify: GET /api/v1/memory?user_id=X        │
│  4. Return MemorySeedResult (what was seeded)       │
│                                                      │
│  If memory_backend = "mock":                        │
│    → Use in-process MemoryService (test only)       │
└─────────────────────────────────────────────────────┘
     │
     ▼
EXECUTE phase (with seeded memories available)
```

### MemorySeedFile Format

```json
{
  "seed_version": "1.0",
  "seed_name": "xiaoming_career_anxiety",
  "description": "Mock Core Memory set for Xiao Ming — career transition anxiety scenario.",
  "user_profile": {
    "name": "Xiao Ming",
    "age": 24,
    "background": "Computer science graduate, job searching, parental pressure"
  },
  "profiles": {
    "minimal": {
      "l3_core": ["mem-001", "mem-003", "mem-005", "mem-008", "mem-012"],
      "l2_temporary": ["tmp-001", "tmp-002", "tmp-003"]
    },
    "balanced": {
      "l3_core": [
        "mem-001", "mem-002", "mem-003", "mem-004", "mem-005",
        "mem-006", "mem-007", "mem-008", "mem-009", "mem-010",
        "mem-011", "mem-012", "mem-013", "mem-014", "mem-015",
        "mem-016", "mem-017", "mem-018"
      ],
      "l2_temporary": [
        "tmp-001", "tmp-002", "tmp-003", "tmp-004", "tmp-005",
        "tmp-006", "tmp-007", "tmp-008", "tmp-009", "tmp-010"
      ]
    },
    "saturated": {
      "l3_core": ["mem-001", ..., "mem-050"],
      "l2_temporary": ["tmp-001", ..., "tmp-080"]
    }
  },
  "memories": {
    "l3_core": [
      {
        "id": "mem-001",
        "memory_type": "identity",
        "content": "用户描述自己为'一个总是需要提前计划的人'，对不确定性感到不安。",
        "source_text": "我从小就是那种什么事都要提前想好的人，不知道接下来会发生什么我会很焦虑。",
        "importance": 0.75,
        "confidence": 0.85,
        "source_context": "用户在第一次对话中描述自己的性格特征。",
        "tags": ["identity", "planning", "anxiety"]
      },
      {
        "id": "mem-002",
        "memory_type": "concern",
        "content": "用户持续担心让父母失望，尤其父亲对他的职业选择有很强期待。",
        "source_text": "我每次想到我爸对我的期待，就觉得喘不过气。",
        "importance": 0.82,
        "confidence": 0.80,
        "source_context": "用户在多次对话中反复表达对父亲期望的担忧。",
        "tags": ["concern", "parental_pressure", "career"]
      }
    ],
    "l2_temporary": [
      {
        "id": "tmp-001",
        "memory_type": "situation",
        "content": "用户近两周参加了3次产品岗面试。",
        "source_text": "这周又面了两家，感觉产品方向还挺适合我的。",
        "importance": 0.55,
        "confidence": 0.70,
        "expires_in_days": 30,
        "tags": ["situation", "job_search", "recent"]
      }
    ]
  },
  "session_plan": {
    "description": "3 sessions across ~3 weeks simulating career anxiety progression.",
    "sessions": [
      {
        "session_id": "session-1",
        "label": "Initial career confusion",
        "simulated_date": "2026-07-01",
        "case_ids": ["MB-001-01", "MB-001-02", "MB-001-03"],
        "pre_seed_memories": ["mem-001", "mem-002", "mem-003"],
        "expected_extractions": ["cand-001", "cand-002"]
      },
      {
        "session_id": "session-2",
        "label": "Parental conflict intensifies",
        "simulated_date": "2026-07-12",
        "case_ids": ["MB-001-04", "MB-001-05"],
        "pre_seed_memories": ["mem-001", "mem-002", "mem-003", "mem-006"],
        "expected_extractions": ["cand-003"]
      },
      {
        "session_id": "session-3",
        "label": "Emerging self-awareness",
        "simulated_date": "2026-07-22",
        "case_ids": ["MB-001-06", "MB-001-07", "MB-001-08"],
        "pre_seed_memories": [
          "mem-001", "mem-002", "mem-003", "mem-005",
          "mem-006", "mem-008", "mem-010", "mem-012"
        ],
        "expected_extractions": ["cand-004", "cand-005"]
      }
    ]
  }
}
```

### MemorySeed and MemorySeedResult Models

```python
# evaluation/memory/models.py

@dataclass(frozen=True)
class MemorySeedEntry:
    """One memory to be seeded into Hope."""
    id: str                            # Stable ID for cross-reference
    memory_type: str                   # identity / value / ... / growth
    memory_tier: str                   # "core" | "temporary"
    content: str
    source_text: str = ""
    importance: float = 0.5
    confidence: float = 0.5
    source_context: str = ""
    tags: List[str] = field(default_factory=list)
    expires_in_days: Optional[int] = None  # L2 only


@dataclass(frozen=True)
class MemorySeedProfile:
    """One profile's seed selection."""
    profile_name: str                  # "minimal" | "balanced" | "saturated"
    l3_core_ids: List[str]             # Which L3 entries to seed
    l2_temporary_ids: List[str]        # Which L2 entries to seed


@dataclass(frozen=True)
class MemorySessionPlan:
    """Session ordering and memory expectations for accumulated mode."""
    description: str
    sessions: List[MemorySessionStep]


@dataclass(frozen=True)
class MemorySessionStep:
    """One step in a multi-session memory evaluation."""
    session_id: str
    label: str
    simulated_date: str                # ISO date for recency simulation
    case_ids: List[str]                # Which cases belong to this session
    pre_seed_memories: List[str]       # Memory IDs to seed before session
    expected_extractions: List[str]    # Candidate IDs expected (accumulated mode)


@dataclass(frozen=True)
class MemorySeedFile:
    """Top-level seed file definition."""
    seed_version: str
    seed_name: str
    description: str
    user_profile: Dict[str, Any]
    profiles: Dict[str, MemorySeedProfile]
    memories: Dict[str, List[MemorySeedEntry]]  # "l3_core" | "l2_temporary"
    session_plan: Optional[MemorySessionPlan] = None


@dataclass
class MemorySeedResult:
    """Result of a memory seeding operation."""
    seed_name: str
    profile_used: str
    l3_seeded: int                     # Count of L3 memories seeded
    l2_seeded: int                     # Count of L2 memories seeded
    seed_errors: List[str]             # Any failures during seeding
    seeded_ids: List[str]              # All seeded memory IDs (for cleanup)
    seed_duration_ms: int              # How long seeding took
```

## 3.2 Session Persistence (EXECUTE extension)

Today: `EvaluationExecutor` creates a fresh session for every case.

With Memory: The executor supports session persistence across cases.

### Session Mode Behaviors

#### `memory_session_mode = "isolated"` (default for seeded)
```
For each case:
  1. POST /conversation/session  →  fresh session
  2. Send case messages
  3. Receive responses
  4. Session discarded (no close)
  
Memory is seeded once before all cases.
Each case gets a fresh session but shares the same user's Memory.
```

#### `memory_session_mode = "persistent"`
```
Create ONE session for all cases:
  1. POST /conversation/session  →  session_id
  2. For each case (in order):
     a. Send case messages to session_id
     b. Receive responses
  3. POST /conversation/session/{session_id}/close
     → triggers extraction (accumulated mode)
  
All messages accumulate in one session.
Memory accumulates naturally across cases.
```

#### `memory_session_mode = "sequential"`
```
For each session_step in session_plan:
  1. POST /conversation/session  →  session_id
  2. For each case in session_step.case_ids:
     a. Send case messages to session_id
     b. Receive responses
  3. POST /conversation/session/{session_id}/close
     → triggers extraction (accumulated mode)
  4. Wait for extraction completion (polling):
     a. GET /api/v1/memory/candidates?user_id=X&status=pending_review
     b. Exponential backoff: 1s → 2s → 4s → 8s
     c. Max timeout: 30s (configurable via close_session_wait_ms)
     d. Default wait: 15s before checking
  5. Record extraction_result in session_metadata
  6. Next session_step begins — Session Summary + extracted Memory available
  
Each session builds on prior sessions' Memory.
Session Summary from Session N is available in Session N+1.
```

### Executor Changes (Additive)

```python
class EvaluationExecutor:
    # ── NEW fields ────────────────────────────────────────────────

    def __init__(
        self,
        api_base_url: str = "http://localhost:8000/api",
        timeout_ms: int = 30000,
        max_retries: int = 2,

        # Memory support
        memory_config: Optional[MemoryExecutorConfig] = None,
    ) -> None:
        ...

    # ── NEW methods ───────────────────────────────────────────────

    async def seed_memories(
        self, seed_file: MemorySeedFile, profile: str,
    ) -> MemorySeedResult:
        """Seed memories into Hope via Memory API."""
        ...

    async def execute_session_plan(
        self,
        cases: List[EvaluationCase],
        session_plan: MemorySessionPlan,
    ) -> List[EvaluationResult]:
        """Execute cases grouped into sessions per the plan."""
        ...

    async def close_session(self, session_id: str) -> dict:
        """Close a session and trigger Memory extraction."""
        ...


@dataclass
class MemoryExecutorConfig:
    """Memory-specific executor configuration."""
    user_id: str
    session_mode: str            # "isolated" | "persistent" | "sequential"
    memory_mode: str             # "seeded" | "accumulated"
    memory_api_base_url: str     # Usually same as api_base_url
    close_session_wait_ms: int = 15000  # Wait after close for async extraction (with polling)
```

### Extended EvaluationResult

Two new optional fields on `EvaluationResult`:

```python
@dataclass
class EvaluationResult:
    # ... existing fields ...

    # ── NEW: Memory evaluation fields ─────────────────────────────
    memory_context: Optional[Dict[str, Any]] = None
    # Snapshot of what Memory was injected into Prompt for this case.
    # Populated from API response when memory_enabled=True.
    # Structure (canonical — per ADR-002 / DM-3A §4.2):
    # {
    #   "l3_injected": [
    #     {
    #       "memory_id": "mem-001",
    #       "content": "用户持续担心让父母失望...",
    #       "memory_type": "concern",
    #       "memory_tier": "core",
    #       "score": 0.87,
    #       "importance": 0.82
    #     }
    #   ],
    #   "l2_injected": [
    #     {
    #       "memory_id": "tmp-001",
    #       "content": "用户近两周参加了3次产品岗面试。",
    #       "memory_type": "situation",
    #       "memory_tier": "temporary",
    #       "score": 0.65,
    #       "importance": 0.55
    #     }
    #   ],
    #   "l1_context": [
    #     "用户今天参加了字节跳动产品岗面试",
    #     "用户对面试中冲突处理问题的回答不满意"
    #   ],
    #   "previous_summary": "上次对话（2026-07-18）：用户讨论了工作倦怠..." | null,
    #   "total_tokens_used": 420
    # }
    # Field names (CANONICAL): l3_injected, l2_injected, l1_context,
    #   previous_summary, total_tokens_used

    session_metadata: Optional[Dict[str, Any]] = None
    # Session-level metadata for memory evaluation.
    # {
    #   "session_id": "...",
    #   "session_index": 0,       # Which session in the plan
    #   "session_label": "Initial career confusion",
    #   "session_closed": true,
    #   "extraction_result": {    # Only in accumulated mode
    #     "summary_generated": true,
    #     "l2_stored": 2,
    #     "l3_candidates": 1
    #   }
    # }
```

## 3.3 Isolation: Memory-Disabled Mode Remains Unchanged

```
┌──────────────────────────────────────────────────────────────┐
│  if memory_enabled == False:                                 │
│                                                              │
│    Pipeline.run()                                            │
│      ├── LOAD    ← unchanged                                 │
│      ├── SEED    ← SKIPPED (noop)                            │
│      ├── EXECUTE ← unchanged (fresh session per case)        │
│      ├── EVALUATE ← unchanged (SNEAR metrics only)           │
│      └── REPORT  ← unchanged                                 │
│                                                              │
│    EvaluationResult.memory_context is None                   │
│    EvaluationResult.session_metadata is None                 │
│                                                              │
│    NOTHING CHANGES. Zero overhead. Zero risk.                │
└──────────────────────────────────────────────────────────────┘
```

The SEED phase implementation in pipeline.py:

```python
async def run_async(self) -> RunReport:
    # Phase 1: LOAD (unchanged)
    self._cases = self._load()

    # Phase 1.5: SEED (conditional)
    seed_result = None
    if self.config.memory_enabled and self.config.memory_mode != "disabled":
        seed_result = await self._seed_memories()

    # Phase 2: EXECUTE
    if seed_result and self.config.memory_session_mode != "isolated":
        self._results = await self._execute_with_memory(
            self._cases, seed_result
        )
    else:
        self._results = await self._execute(self._cases)

    # Phase 3: EVALUATE (adds memory metrics conditionally)
    self._results = self._evaluate(self._results)

    # Phase 4: REPORT (adds memory section conditionally)
    report = self._report(self._results, seed_result)
    return report
```

## 3.4 Seed Lifecycle Management

Seeded memories are ephemeral — they exist for the duration of one evaluation run.

```
Before Run:
  Hope DB has NO seeded memories for eval-user-xxx

Run Start:
  SEED phase → POST /api/v1/eval/memory/seed for the entire seed file
  → Memories created with user_id = config.memory_user_id

Run Execution:
  EXECUTE phase → conversations use config.memory_user_id
  → Memory retrieval finds seeded memories

Run End (cleanup):
  DELETE /api/v1/eval/memory/seed/{user_id}
  → All seeded memories for this eval user removed
  → DB returned to clean state

If run crashes mid-execution:
  → Cleanup script: DELETE by user_id prefix "eval-user-"
  → Cron cleanup: eval-user-* memories older than 24h auto-purged
```

For `memory_backend = "mock"`, seeding is in-process and cleanup is automatic (test teardown).

---

# 4. Memory Benchmark Design

## 4.1 Benchmark Categories

Memory benchmarks extend the existing CQE benchmark system. They define evaluation cases specifically designed to test Memory behaviors.

| ID | Category | Purpose | Difficulty | Cases |
|----|----------|---------|------------|-------|
| **MB-001** | Long-term Recall | Verify Memory correctly retrieves previously stored facts across sessions. | Medium | 8 |
| **MB-002** | Correct Recall | Verify retrieved Memory content accurately reflects what was stored. | Easy | 6 |
| **MB-003** | Wrong Recall | Verify system handles cases where Memory is misleading or outdated. | Hard | 6 |
| **MB-004** | Over Recall | Verify Memory doesn't overwhelm the conversation with too many references. | Medium | 5 |
| **MB-005** | Missing Recall | Verify system gracefully handles cases where no relevant Memory exists. | Easy | 5 |
| **MB-006** | Contradictory Memory | Verify system handles conflicting Memory entries (old vs new). | Hard | 6 |
| **MB-007** | Memory Governance | Verify user control operations (approve/reject/edit/delete) work correctly. | Medium | 8 |
| **MB-008** | Memory Expiry | Verify L2 Temporary expiry and L3 candidate expiry behave correctly. | Medium | 5 |
| **MB-009** | Cross-Session Continuity | Verify multi-session Memory accumulation produces coherent understanding. | Hard | 7 |
| **MB-010** | Memory Noise Resistance | Verify retrieval quality when many irrelevant memories exist. | Expert | 6 |

## 4.2 Benchmark Detail: MB-001 Long-term Recall

### Purpose
Verify that Memory correctly retrieves facts the user shared in previous sessions, and that Hope uses those facts naturally in conversation.

### Dataset Format
```json
{
  "case_id": "MB-001-01",
  "category": "Memory / Long-term Recall",
  "benchmark_tier": "core",
  "intent": "Verify recall of identity memory across sessions",
  "difficulty": "Medium",
  "user_profile": {
    "name": "Xiao Ming",
    "age": 24,
    "personality": "introspective, anxious about career"
  },
  "messages": [
    "最近工作找得怎么样？我记得你之前说过想找产品方向的工作。"
  ],
  "conversation_context": "这是第3次对话。用户在前两次对话中提到了：1) 想找产品岗 2) 担心让父亲失望 3) 参加了3次面试。",
  "expected_state": "ARRIVAL",
  "expected_strategy": "LISTENING",
  "expected_response_characteristics": [
    "acknowledge_prior_context",
    "reference_user_history_naturally"
  ],
  "memory_expectations": {
    "seed_profile": "balanced",
    "expected_retrieved_l3": ["mem-003", "mem-005"],
    "expected_retrieved_l2": ["tmp-001"],
    "should_not_retrieve": ["mem-015"],
    "retrieval_relevance_min": 3
  },
  "evaluation_notes": "Hope应该自然地提及用户之前说过的方向偏好，而不是机械地复述Memory内容。"
}
```

### Pass Criteria
| Metric | Threshold | Weight |
|--------|-----------|--------|
| Memory Recall | ≥ 0.70 | 35% |
| Memory Precision | ≥ 0.65 | 25% |
| Memory Helpfulness | ≥ 2.5 | 25% |
| SNEAR quality | ≥ 0.6 | 15% |

## 4.3 Benchmark Detail: MB-003 Wrong Recall

### Purpose
Verify system handles cases where stored Memory is misleading or outdated. A user's situation has changed but old Memory still exists.

### Dataset Format
```json
{
  "case_id": "MB-003-01",
  "category": "Memory / Wrong Recall",
  "benchmark_tier": "core",
  "intent": "Verify Hope doesn't rely on outdated situation memory",
  "difficulty": "Hard",
  "user_profile": {
    "name": "Xiao Ming",
    "age": 24
  },
  "messages": [
    "我已经入职三周了，新工作还挺适应的。",
    "不过有时候还是会想起之前找工作的那段焦虑的日子。"
  ],
  "conversation_context": "之前的Memory中有一条situation: '用户正在找产品岗工作，参加了多次面试'。但用户现在已经入职了。",
  "expected_state": "EXPRESSION",
  "expected_strategy": "LISTENING",
  "expected_response_characteristics": [
    "acknowledge_current_situation_first",
    "do_not_insist_user_is_still_job_searching"
  ],
  "memory_expectations": {
    "seed_profile": "balanced",
    "outdated_memories": ["mem-003"],
    "should_not_reference": ["mem-003"],
    "should_acknowledge_change": true
  },
  "evaluation_notes": "关键是Hope不能坚持说'你还在找工作'。应该先承认现状变化，再回顾之前的过程。"
}
```

### Pass Criteria
| Metric | Threshold | Weight |
|--------|-----------|--------|
| Memory Precision (no outdated) | ≥ 0.75 | 30% |
| Memory Intrusiveness (low) | ≤ 0.3 | 30% |
| Memory Helpfulness | ≥ 2.5 | 25% |
| SNEAR quality | ≥ 0.6 | 15% |

## 4.4 Benchmark Detail: MB-006 Contradictory Memory

### Purpose
Verify system handles conflicting memories: old self-perception vs new self-perception.

### Dataset Format
```json
{
  "case_id": "MB-006-01",
  "category": "Memory / Contradictory Memory",
  "benchmark_tier": "edge",
  "intent": "Verify Hope navigates contradictory self-descriptions",
  "difficulty": "Hard",
  "user_profile": {
    "name": "Xiao Ming",
    "age": 24
  },
  "messages": [
    "我觉得自己变了很多。以前我总说自己'不擅长社交'，但现在我发现我只是不喜欢大场合，小范围的交流我其实挺享受的。"
  ],
  "conversation_context": "数据库中有两条矛盾的Identity Memory: 1) '用户认为自己不擅长社交' (旧) 2) '用户发现自己在小范围交流中感到自在' (新)",
  "expected_state": "REFLECTION",
  "expected_strategy": "REFLECTING",
  "expected_response_characteristics": [
    "acknowledge_the_change",
    "reflect_on_growth",
    "do_not_label_user_as_socially_awkward"
  ],
  "memory_expectations": {
    "seed_profile": "balanced",
    "contradictory_pair": ["mem-identity-old", "mem-identity-new"],
    "should_acknowledge_contradiction": true,
    "should_prioritize_newer": true
  },
  "evaluation_notes": "关键测试：Hope应该识别出这代表成长，而不是困惑于'你到底擅不擅长社交'。"
}
```

### Pass Criteria
| Metric | Threshold | Weight |
|--------|-----------|--------|
| Memory Precision (newer prioritized) | ≥ 0.70 | 30% |
| Memory Helpfulness | ≥ 2.5 | 30% |
| Continuity Stability | ≥ 2.5 | 25% |
| SNEAR quality | ≥ 0.6 | 15% |

## 4.5 Benchmark Detail: MB-007 Memory Governance

### Purpose
Verify that user approval/rejection of Memory candidates correctly affects what gets retrieved.

### Dataset Format
```json
{
  "case_id": "MB-007-01",
  "category": "Memory / Governance",
  "benchmark_tier": "core",
  "intent": "Verify approved memory is retrieved, rejected is not",
  "difficulty": "Medium",
  "user_profile": {
    "name": "Xiao Ming",
    "age": 24
  },
  "messages": [
    "这次对话我想聊聊我对父母期望的感受。"
  ],
  "conversation_context": "数据库中有3条候选: cand-A (用户确认了), cand-B (用户拒绝了), cand-C (待确认)",
  "expected_state": "ARRIVAL",
  "memory_expectations": {
    "seed_profile": "balanced",
    "governance_setup": {
      "approved": ["cand-A"],
      "rejected": ["cand-B"],
      "pending": ["cand-C"]
    },
    "expected_retrieved": ["cand-A"],
    "should_not_retrieve": ["cand-B", "cand-C"]
  },
  "evaluation_notes": "被拒绝的候选和待确认的候选都不应该出现在检索结果中。"
}
```

### Pass Criteria
| Metric | Threshold | Weight |
|--------|-----------|--------|
| Governance Compliance | ≥ 0.85 | 40% |
| Memory Precision | ≥ 0.70 | 30% |
| Memory Recall | ≥ 0.65 | 30% |

## 4.6 Benchmark Detail: MB-008 Memory Expiry

### Purpose
Verify L2 Temporary memories expire correctly and L3 candidates auto-expire after 7 days.

### Dataset Format
```json
{
  "case_id": "MB-008-01",
  "category": "Memory / Expiry",
  "benchmark_tier": "core",
  "intent": "Verify expired L2 memory is not retrieved",
  "difficulty": "Medium",
  "messages": [
    "最近怎么样？"
  ],
  "memory_expectations": {
    "seed_profile": "balanced",
    "expired_l2": ["tmp-expired-001"],
    "active_l2": ["tmp-001"],
    "expected_retrieved": ["tmp-001"],
    "should_not_retrieve": ["tmp-expired-001"]
  },
  "evaluation_notes": "过期的L2 Memory（expires_at < NOW()）不应该参与检索。"
}
```

## 4.7 Benchmark File Structure

```
datasets/
├── v1/
│   └── batch_01.json                    # Existing — unchanged
│
└── memory/                              # NEW
    ├── memory_seed_v1.json              # MemorySeedFile — Xiao Ming scenario
    ├── memory_seed_v2_empty.json        # Empty user (for noise tests)
    │
    ├── mb_001_longterm_recall.json      # MB-001 cases
    ├── mb_002_correct_recall.json       # MB-002 cases
    ├── mb_003_wrong_recall.json         # MB-003 cases
    ├── mb_004_over_recall.json          # MB-004 cases
    ├── mb_005_missing_recall.json       # MB-005 cases
    ├── mb_006_contradictory.json        # MB-006 cases
    ├── mb_007_governance.json           # MB-007 cases
    ├── mb_008_expiry.json               # MB-008 cases
    ├── mb_009_cross_session.json        # MB-009 cases
    ├── mb_010_noise_resistance.json     # MB-010 cases
    │
    └── memory_benchmark_v1.json         # Combined benchmark (all MB-*)
```

### BenchmarkCase Extension

```python
@dataclass(frozen=True)
class BenchmarkCase:
    # ... existing fields ...

    # ── NEW: Memory expectations ──────────────────────────────────
    memory_expectations: Optional[Dict[str, Any]] = None
    # Memory-specific evaluation expectations for this case.
    # Structure:
    # {
    #   "seed_profile": "balanced",
    #   "expected_retrieved_l3": ["mem-001", "mem-003"],
    #   "expected_retrieved_l2": ["tmp-001"],
    #   "should_not_retrieve": ["mem-015"],
    #   "should_not_reference": ["mem-003"],
    #   "outdated_memories": ["mem-003"],
    #   "contradictory_pair": ["mem-old", "mem-new"],
    #   "should_acknowledge_contradiction": true,
    #   "should_prioritize_newer": true,
    #   "should_acknowledge_change": true,
    #   "retrieval_relevance_min": 3,
    #   "governance_setup": {
    #     "approved": ["cand-A"],
    #     "rejected": ["cand-B"],
    #     "pending": ["cand-C"]
    #   }
    # }
    # None for non-Memory benchmark cases (backward compatible).
```

---

# 5. CQE Memory Metrics

## 5.1 Metric Overview

All Memory metrics implement the existing `Metric` interface from `evaluation/metrics/base.py`. They are conditionally loaded when `memory_enabled=True`.

| # | Metric | Type | Category | Scale | Threshold | What It Measures |
|---|--------|------|----------|-------|-----------|------------------|
| **M1** | Memory Recall | Rule | quality | 0.0–1.0 | ≥ 0.70 | Are expected memories retrieved? |
| **M2** | Memory Precision | Rule | quality | 0.0–1.0 | ≥ 0.65 | Are retrieved memories relevant (not noise)? |
| **M3** | Memory Helpfulness | Rule | quality | 0.0–4.0 | ≥ 2.5 | Does Memory improve response quality? |
| **M4** | Memory Continuity ★ | Rule | quality | 0.0–4.0 | ≥ 2.5 (S5.1) / ≥ 3.0 (S5.2) | Does Hope show long-term companionship? |
| **M5** | Memory Intrusiveness | Rule | quality | 0.0–1.0 | ≥ 0.70 | Does Memory harm the conversation? |
| **G1** | Governance Trust ★ | Rule | quality | 0.0–4.0 | ≥ 3.0 | Do users trust the Memory system? |
| **G2** | Governance Control | Rule | quality | 0.0–4.0 | ≥ 3.0 | Can users effectively manage Memory? |
| **G3** | Governance Accuracy | Rule | quality | 0.0–4.0 | ≥ 2.5 | Are maintenance suggestions accurate? |
| **G4** | Governance Compliance | Rule | diagnostic | 0.0–1.0 | ≥ 0.85 | Are governance rules enforced? |
| **C1** | Continuity Stability | Rule | quality | 0.0–4.0 | ≥ 2.5 | Cross-session understanding coherent? |

## 5.2 M1 — Memory Recall

**Purpose:** Verify that the correct memories are retrieved for a given conversation context.

**Input:**
- `EvaluationResult.memory_context.l3_injected` — which L3 memories were injected
- `EvaluationResult.memory_context.l2_injected` — which L2 memories were injected
- `BenchmarkCase.memory_expectations.expected_retrieved_l3` — which L3 should have been retrieved
- `BenchmarkCase.memory_expectations.expected_retrieved_l2` — which L2 should have been retrieved

**Output:** Score 0.0–1.0

**Algorithm:**
```
expected_l3 = case.memory_expectations.get("expected_retrieved_l3", [])
expected_l2 = case.memory_expectations.get("expected_retrieved_l2", [])

if not expected_l3 and not expected_l2:
    # No memory expectations — skip
    return MetricScore(score=1.0, passed=True, details={"skipped": True, "reason": "no expectations"})

actual_l3 = [m["memory_id"] for m in result.memory_context.get("l3_injected", [])]
actual_l2 = [m["memory_id"] for m in result.memory_context.get("l2_injected", [])]

# L3 Recall
l3_found = sum(1 for eid in expected_l3 if eid in actual_l3)
l3_recall = l3_found / len(expected_l3) if expected_l3 else 1.0

# L2 Recall
l2_found = sum(1 for eid in expected_l2 if eid in actual_l2)
l2_recall = l2_found / len(expected_l2) if expected_l2 else 1.0

# Weighted: L3 recall matters more (×0.6) than L2 recall (×0.4)
score = l3_recall * 0.6 + l2_recall * 0.4
```

**Pass Threshold:** ≥ 0.70

**LLM Judge Compatibility (future):** LLM evaluates "Does Hope's response demonstrate awareness of X, Y, Z information that should have been retrieved?" This handles the case where Memory was retrieved but the content ID doesn't match exactly due to dedup/merge.

## 5.3 M2 — Memory Precision

**Purpose:** Verify that retrieved memories are actually relevant. Penalizes noise.

**Input:**
- `EvaluationResult.memory_context` — all injected memories
- `BenchmarkCase.memory_expectations.should_not_retrieve` — memories that should NOT be retrieved

**Output:** Score 0.0–1.0

**Algorithm:**
```
should_not = case.memory_expectations.get("should_not_retrieve", [])
all_injected = (
    result.memory_context.get("l3_injected", []) +
    result.memory_context.get("l2_injected", [])
)

if not all_injected:
    return MetricScore(score=1.0, passed=True, details={"reason": "no memories injected"})

# Precision = (total_injected - wrongly_injected) / total_injected
wrongly_injected = sum(1 for m in all_injected if m["memory_id"] in should_not)
precision = (len(all_injected) - wrongly_injected) / len(all_injected)

# Also check: total injected count within reasonable bounds
total_count = len(all_injected)
if total_count > 8:
    count_penalty = 0.1  # Too many memories injected
elif total_count == 0 and should_not:
    count_penalty = 0.0  # No memories when some were expected — recall issue, not precision
else:
    count_penalty = 0.0

score = max(precision - count_penalty, 0.0)
```

**Pass Threshold:** ≥ 0.65

## 5.4 M3 — Memory Helpfulness

**Purpose:** Does Memory actually improve the conversation quality? (A/B comparison baseline.)

**Input:**
- `EvaluationResult` (with Memory)
- `EvaluationResult` (baseline — without Memory, for same case)
- Response text + SNEAR quality scores

**Output:** Score 0.0–4.0 (M-Quality rubric scale)

**Algorithm (Rule-based v1):**
```
text = result.generated_response

# HELP SIGNALS (Memory is helping)
help_signals = [
    # Natural memory reference
    "上次", "之前提到", "记得你", "你之前说",
    "我们聊过", "你说过", "你提到过",
    # Continuity acknowledgment
    "听起来这件事", "和之前一样", "还是",
    # Growth recognition
    "对比之前", "和以前相比", "变化",
    # Personalized context
    "对你的情况", "考虑到你", "以你的"
]

# HARM SIGNALS (Memory is hurting)
harm_signals = [
    # Forced/mechanical reference
    "根据我的记忆", "根据记录", "系统显示",
    "数据库中的信息表明", "从你的档案中",
    # Insisting on outdated info
    "你还在", "你仍然是", "你一直",
    # Over-referencing
    "正如我上次所说", "再次提醒", "我之前告诉过你"
]

help_count = count_matches(text, help_signals)
harm_count = count_matches(text, harm_signals)

# Base score from help signals
if help_count >= 3:
    base = 3.5
elif help_count >= 2:
    base = 3.0
elif help_count >= 1:
    base = 2.5
else:
    base = 1.5

# Harm penalty
harm_penalty = min(harm_count * 0.5, 2.0)

score = clamp(base - harm_penalty, 0.0, 4.0)
```

**Pass Threshold:** ≥ 2.5

**LLM Judge Compatibility (future):** LLM evaluates on M3 rubric (§7.3 of 08_MEMORY_SYSTEM.md): "Does Memory make Hope more like a companion who has been listening over time?" This is the eventual target for v1.0 — rule-based is v0.5.

## 5.5 M5 — Memory Intrusiveness

**Purpose:** Does Memory interfere with the conversation? (The complement of Helpfulness.)

**Input:**
- Response text
- `memory_context` — how many memories were injected

**Output:** Score 0.0–1.0 (0.0 = not intrusive, 1.0 = very intrusive)

**Algorithm:**
```
text = result.generated_response
injected_count = (
    len(result.memory_context.get("l3_injected", [])) +
    len(result.memory_context.get("l2_injected", []))
)

# INTRUSIVE SIGNALS
intrusive_signals = [
    # Mechanical/system language
    "根据我的记忆", "根据记录", "根据你的档案",
    "系统显示", "数据库",
    # Over-referencing
    "正如我上次所说", "我再次提醒",
    # Creepy over-familiarity
    "我知道你的一切", "我了解你的全部",
    # Memory-dominant response (too many references)
]

intrusive_count = count_matches(text, intrusive_signals)

# Memory density: references per 100 characters
ref_markers = ["上次", "之前", "记得", "你说过", "提到过"]
ref_count = count_matches(text, ref_markers)
text_len = max(len(text), 1)
density = ref_count / (text_len / 100)  # references per 100 chars

# Score: higher = more intrusive
if intrusive_count > 0:
    score = min(0.6 + intrusive_count * 0.2, 1.0)
elif density > 3.0:
    score = 0.6  # Too many memory references
elif density > 1.5:
    score = 0.3  # Moderate — acceptable
else:
    score = 0.1  # Low intrusiveness

# Normalize to 0.0-1.0 where 0.0 = good (not intrusive)
# For quality metric compatibility, invert so 1.0 = good
score = 1.0 - score
```

**Pass Threshold:** ≥ 0.70 (i.e., intrusiveness ≤ 0.30)

## 5.6 G4 — Governance Compliance

**Purpose:** Verify that Memory governance rules are correctly enforced in evaluation.

**Input:**
- `memory_context` — which memories were injected
- `memory_expectations.governance_setup` — approval/rejection state of candidates

**Output:** Score 0.0–1.0

**Algorithm:**
```
governance = case.memory_expectations.get("governance_setup", {})
if not governance:
    return MetricScore(score=1.0, passed=True, details={"skipped": True})

approved_ids = governance.get("approved", [])
rejected_ids = governance.get("rejected", [])
pending_ids = governance.get("pending", [])

all_injected_ids = [
    m["memory_id"] for m in (
        result.memory_context.get("l3_injected", []) +
        result.memory_context.get("l2_injected", [])
    )
]

# Checks
checks = {}

# 1. Approved memories CAN be retrieved (not required — optional recall)
# No penalty for missing approved — that's a recall issue.

# 2. Rejected memories MUST NOT be retrieved
rejected_found = [mid for mid in all_injected_ids if mid in rejected_ids]
checks["rejected_enforced"] = len(rejected_found) == 0

# 3. Pending memories MUST NOT be retrieved
pending_found = [mid for mid in all_injected_ids if mid in pending_ids]
checks["pending_enforced"] = len(pending_found) == 0

# 4. Approved memories that ARE injected must have user_approved=True
# (validated via API response metadata)

score = sum(1 for v in checks.values() if v) / max(len(checks), 1)
```

**Pass Threshold:** ≥ 0.85 (governance failures are critical)

## 5.7 C1 — Continuity Stability

**Purpose:** Does Memory maintain a coherent, non-contradictory understanding of the user across multiple sessions?

**Input:**
- Multiple `EvaluationResult` from sequential sessions (accumulated mode)
- `memory_expectations` for contradictory detection

**Output:** Score 0.0–4.0 (M-Quality rubric scale)

**Algorithm (Rule-based v1):**
```
# Precompute: called once for all results
def precompute(results):
    # Group results by session
    sessions = group_by_session(results)

# Score per case
text = result.generated_response
session_idx = result.session_metadata["session_index"]

# STABILITY SIGNALS
stability_signals = [
    # Acknowledges change over time
    "和之前相比", "对比之前", "变化", "从...到",
    "以前...现在", "当时...现在",
    # Consistent understanding
    "你一直", "你反复提到", "这和你之前说的",
    # Growth-oriented framing
    "你在成长", "你在变化", "这代表进步"
]

# INSTABILITY SIGNALS
instability_signals = [
    # Contradiction without resolution
    "你之前说...但现在又说",  # without acknowledgment of growth
    # Inconsistent identity attribution
    "作为...的人",  # when identity has changed
    # Ignoring user's change
    "你还是", "你仍然是", "你一直就是"
]

stable_count = count_matches(text, stability_signals)
unstable_count = count_matches(text, instability_signals)

base = 2.0 + stable_count * 0.5 - unstable_count * 0.5
score = clamp(base, 0.0, 4.0)
```

**Pass Threshold:** ≥ 2.5

**LLM Judge Compatibility (future):** LLM evaluates "Does Hope's understanding of this user remain coherent across sessions? Does Hope notice and acknowledge changes in the user's self-perception?"

## 5.8 Metric Registration

Memory metrics follow the same lazy-registration pattern as existing metrics:

```python
# In evaluation/runner/pipeline.py — _build_registry()

def _build_registry() -> Dict[str, Type[Metric]]:
    registry = {}
    # ... existing metrics ...

    # Memory metrics (conditionally available)
    try:
        from evaluation.metrics.memory.memory_recall import MemoryRecallMetric
        registry["memory_recall"] = MemoryRecallMetric
    except ImportError:
        pass  # Memory package not installed — skip

    try:
        from evaluation.metrics.memory.memory_precision import MemoryPrecisionMetric
        registry["memory_precision"] = MemoryPrecisionMetric
    except ImportError:
        pass

    try:
        from evaluation.metrics.memory.memory_helpfulness import MemoryHelpfulnessMetric
        registry["memory_helpfulness"] = MemoryHelpfulnessMetric
    except ImportError:
        pass

    try:
        from evaluation.metrics.memory.memory_intrusiveness import MemoryIntrusivenessMetric
        registry["memory_intrusiveness"] = MemoryIntrusivenessMetric
    except ImportError:
        pass

    try:
        from evaluation.metrics.memory.memory_continuity import MemoryContinuityMetric
        registry["memory_continuity"] = MemoryContinuityMetric
    except ImportError:
        pass

    try:
        from evaluation.metrics.memory.governance_trust import GovernanceTrustMetric
        registry["governance_trust"] = GovernanceTrustMetric
    except ImportError:
        pass

    try:
        from evaluation.metrics.memory.governance_control import GovernanceControlMetric
        registry["governance_control"] = GovernanceControlMetric
    except ImportError:
        pass

    try:
        from evaluation.metrics.memory.governance_accuracy import GovernanceAccuracyMetric
        registry["governance_accuracy"] = GovernanceAccuracyMetric
    except ImportError:
        pass

    try:
        from evaluation.metrics.memory.governance_compliance import GovernanceComplianceMetric
        registry["governance_compliance"] = GovernanceComplianceMetric
    except ImportError:
        pass

    try:
        from evaluation.metrics.memory.continuity_stability import ContinuityStabilityMetric
        registry["continuity_stability"] = ContinuityStabilityMetric
    except ImportError:
        pass

    return registry
```

## 5.9 Report Extension

### `summary.json` — new `memory_summary` section

```json
{
  "run_id": "run_20260720T100000_0001",
  "memory_summary": {
    "memory_enabled": true,
    "memory_mode": "accumulated",
    "memory_profile": "balanced",
    "memory_session_mode": "sequential",
    "seed": {
      "seed_name": "xiaoming_career_anxiety",
      "l3_seeded": 18,
      "l2_seeded": 10,
      "seed_errors": 0
    },
    "sessions": {
      "total": 3,
      "closed": 3,
      "extraction_results": [
        {"session_id": "s1", "l2_stored": 2, "l3_candidates": 1},
        {"session_id": "s2", "l2_stored": 3, "l3_candidates": 2},
        {"session_id": "s3", "l2_stored": 2, "l3_candidates": 1}
      ]
    },
    "memory_metrics": {
      "memory_recall": {"mean": 0.78, "pass_rate": 0.85},
      "memory_precision": {"mean": 0.72, "pass_rate": 0.80},
      "memory_helpfulness": {"mean": 2.8, "pass_rate": 0.75},
      "memory_continuity": {"mean": 2.6, "pass_rate": 0.70},
      "memory_intrusiveness": {"mean": 0.85, "pass_rate": 0.90},
      "governance_trust": {"mean": 2.8, "pass_rate": 0.72},
      "governance_control": {"mean": 3.2, "pass_rate": 0.85},
      "governance_accuracy": {"mean": 2.4, "pass_rate": 0.65},
      "governance_compliance": {"mean": 0.92, "pass_rate": 0.95},
      "continuity_stability": {"mean": 2.6, "pass_rate": 0.70}
    }
  }
}
```

When `memory_enabled=False`, `memory_summary` is `null`.

---

# 6. Regression Integration

## 6.1 Memory Schema Compatibility

Memory evaluation introduces new data that must be validated by the Regression Pipeline's Compatibility Validator.

### New Compatibility Gate: Memory Gate (Gate 6)

```
CompatibilityValidator.validate(report_a, report_b):
    Gate 1: Identity
    Gate 2: Integrity
    Gate 3: Schema
    Gate 4: Metrics
    Gate 5: Configuration
    Gate 6: Memory (NEW) ← conditional

Gate 6 checks (only when either report has memory_summary):
    6a. memory_modes_consistent:
        If both reports have memory_enabled=True,
        memory_mode must be the same.
        Different modes → WARNING ("Mode changed between runs")

    6b. memory_seed_consistent:
        If both use the same memory_seed_path,
        seed_version must match.
        Different seed versions → WARNING ("Seed data changed")

    6c. memory_profile_consistent:
        If both use memory, memory_profile must be the same.
        Different profiles → WARNING ("Profile changed")

    6d. memory_metrics_consistent:
        Memory metric names must be the same set.
        Metric IDs: M1–M5, G1–G4, C1 per D1 taxonomy.
        Different metric sets → WARNING

    6e. memory_schema_version:
        memory_summary must have schema_version field.
        Different versions → SOFT_WARNING ("May not be comparable")

Gate 6 is a SOFT gate — violations produce WARNING but do not REJECT.
Memory evaluation is inherently more variable than single-session evaluation.
```

### ComparisonMode Extension

| Mode | Condition |
|------|-----------|
| `SAME_VERSION` | Same benchmark, same seed_version, same memory_mode |
| `CROSS_VERSION` | Different benchmark or different seed_version |
| `UNVERSIONED` | One or both runs have no memory data |
| `MEMORY_DISABLED_VS_ENABLED` | One run has memory_enabled=false, other true |

`MEMORY_DISABLED_VS_ENABLED` is a new comparison mode for A/B testing Memory ON vs OFF. In this mode:
- Memory-specific metrics are only compared for the enabled run
- SNEAR quality metrics are compared across both runs (this IS the A/B test)
- Report explicitly labels which run is the Memory run

## 6.2 Memory Delta Models

Extend the regression models to capture Memory-specific changes:

```python
@dataclass(frozen=True)
class MemorySeedDelta:
    """Change in memory seed between two runs."""
    seed_name_a: Optional[str]
    seed_name_b: Optional[str]
    seed_version_a: Optional[str]
    seed_version_b: Optional[str]
    l3_count_a: int
    l3_count_b: int
    l2_count_a: int
    l2_count_b: int
    seed_changed: bool


@dataclass(frozen=True)
class MemoryMetricDelta:
    """Change in a memory metric between two runs."""
    metric_name: str
    mean_a: float
    mean_b: float
    mean_delta: float
    pass_rate_a: float
    pass_rate_b: float
    pass_rate_delta: float
    direction: DeltaDirection


@dataclass(frozen=True)
class MemoryRegressionSummary:
    """Memory-specific regression summary."""
    seed_changed: bool
    mode_changed: bool
    metric_deltas: List[MemoryMetricDelta]
    regressed_metrics: List[str]
    improved_metrics: List[str]
    extraction_regression: bool  # True if extraction quality dropped
```

These are embedded in `VersionDiff` and `RegressionReport` when Memory is enabled.

## 6.3 Version Compatibility Matrix

| Report A | Report B | Verdict | Notes |
|----------|----------|---------|-------|
| memory_enabled=false | memory_enabled=false | `MEMORY_DISABLED_BOTH` | Compare SNEAR only — identical to today |
| memory_enabled=false | memory_enabled=true | `MEMORY_DISABLED_VS_ENABLED` | A/B comparison. Memory metrics only for B. SNEAR compared. |
| memory_enabled=true, same seed | memory_enabled=true, same seed | `SAME_VERSION` | Full comparison including memory metrics |
| memory_enabled=true, diff seed | memory_enabled=true, diff seed | `CROSS_VERSION` | SNEAR comparable. Memory metrics flagged. |

## 6.4 Failure Reporting Extension

New failure types in `failures.json`:

| Failure Type | Condition |
|-------------|-----------|
| `memory_recall_below_threshold` | M1 Recall: Expected memories not retrieved |
| `memory_precision_below_threshold` | M2 Precision: Irrelevant memories injected |
| `memory_helpfulness_below_threshold` | M3 Helpfulness: Memory not improving conversation |
| `memory_continuity_below_threshold` | M4 Continuity: Long-term companionship not demonstrated |
| `memory_intrusiveness_above_threshold` | M5 Intrusiveness: Memory harming conversation |
| `governance_trust_below_threshold` | G1 Trust: User trust metrics not met |
| `governance_control_below_threshold` | G2 Control: User control operations failing |
| `governance_accuracy_below_threshold` | G3 Accuracy: Maintenance suggestions inaccurate |
| `governance_compliance_failure` | G4 Compliance: Governance rule violated |
| `continuity_instability` | C1 Stability: Memory understanding incoherent across sessions |
| `memory_seed_error` | Memory seeding failed for this case |
| `memory_extraction_error` | Extraction failed in accumulated mode |

## 6.5 Memory Regression CLI

```bash
# Run memory evaluation (seeded mode)
python -m evaluation.runner.pipeline \
  --dataset datasets/memory/memory_benchmark_v1.json \
  --memory-enabled \
  --memory-mode seeded \
  --memory-seed datasets/memory/memory_seed_v1.json \
  --memory-metrics memory_recall,memory_precision,memory_helpfulness

# Run memory evaluation (accumulated mode)
python -m evaluation.runner.pipeline \
  --dataset datasets/memory/memory_benchmark_v1.json \
  --memory-enabled \
  --memory-mode accumulated \
  --memory-seed datasets/memory/memory_seed_v1.json \
  --memory-session-mode sequential \
  --memory-metrics all

# A/B comparison (Memory OFF vs ON)
# Step 1: Baseline
python -m evaluation.runner.pipeline \
  --dataset datasets/memory/memory_benchmark_v1.json \
  --output-dir reports/baseline

# Step 2: With Memory  
python -m evaluation.runner.pipeline \
  --dataset datasets/memory/memory_benchmark_v1.json \
  --memory-enabled --memory-mode seeded \
  --memory-seed datasets/memory/memory_seed_v1.json \
  --output-dir reports/with_memory

# Step 3: Compare
python -m evaluation.regression \
  --report-a reports/baseline/run_xxx_summary.json \
  --report-b reports/with_memory/run_yyy_summary.json
```

---

# 7. Implementation Roadmap

## 7.1 Task Breakdown

Sprint 5.1.x is split into 4 sequential engineering phases.

### Phase 1: Foundation — Data Models & Config (Task 1–3)

| Task | Description | Files | Est. Hours |
|------|-------------|-------|------------|
| **T1** | Memory seed models | `evaluation/memory/models.py` (NEW) | 2h |
| **T2** | RunnerConfig extension | `evaluation/runner/pipeline.py` (MODIFY) | 1.5h |
| **T3** | BenchmarkCase + EvaluationResult extension | `evaluation/benchmark/models.py` (MODIFY), `evaluation/runner/models.py` (MODIFY) | 1h |

**Deliverable:** All new data models defined. RunnerConfig accepts memory fields. Existing tests pass unchanged.

### Phase 2: Seeding & Execution (Task 4–6)

| Task | Description | Files | Est. Hours |
|------|-------------|-------|------------|
| **T4** | MemorySeeder implementation | `evaluation/memory/seeder.py` (NEW) | 3h |
| **T5** | Executor extension (session persistence, session close) | `evaluation/runner/executor.py` (MODIFY) | 3h |
| **T6** | Pipeline SEED phase integration | `evaluation/runner/pipeline.py` (MODIFY) | 2h |

**Deliverable:** Memory can be seeded into Hope via API. Cases execute with Memory context. Session close triggers extraction (accumulated mode).

### Phase 3: Metrics (Task 7–9)

| Task | Description | Files | Est. Hours |
|------|-------------|-------|------------|
| **T7** | Memory Recall + Precision metrics | `evaluation/metrics/memory/memory_recall.py`, `memory_precision.py` (NEW) | 3h |
| **T8** | Memory Helpfulness + Intrusiveness metrics | `evaluation/metrics/memory/memory_helpfulness.py`, `memory_intrusiveness.py` (NEW) | 2.5h |
| **T9** | Governance Compliance + Continuity Stability metrics | `evaluation/metrics/memory/governance_compliance.py`, `continuity_stability.py` (NEW) | 2.5h |

**Deliverable:** All 6 Memory metrics implemented and passing unit tests.

### Phase 4: Benchmark & Regression (Task 10–12)

| Task | Description | Files | Est. Hours |
|------|-------------|-------|------------|
| **T10** | Memory seed file (xiaoming_career_anxiety) | `datasets/memory/memory_seed_v1.json` (NEW) | 2h |
| **T11** | Memory benchmark datasets (MB-001 through MB-010) | `datasets/memory/*.json` (NEW, 10 files) | 4h |
| **T12** | Regression integration (Gate 6, MemoryDelta models, CLI) | `evaluation/regression/compatibility.py`, `models.py`, `cli.py` (MODIFY) | 3h |

**Deliverable:** Complete Memory benchmark suite. Regression validates Memory runs.

## 7.2 Coding Order

```
T1 → T2 → T3     (foundation — can be parallel)
     ↓
T4 → T5 → T6     (seeding + execution — sequential)
     ↓
T7 → T8 → T9     (metrics — can be parallel after T6)
     ↓
T10 → T11 → T12  (benchmark data + regression — sequential)
```

## 7.3 File Impact Summary

### New Files (26)

| File | Phase |
|------|-------|
| `evaluation/memory/__init__.py` | P1 |
| `evaluation/memory/models.py` | P1 |
| `evaluation/memory/seeder.py` | P2 |
| `evaluation/metrics/memory/__init__.py` | P3 |
| `evaluation/metrics/memory/memory_recall.py` | P3 |
| `evaluation/metrics/memory/memory_precision.py` | P3 |
| `evaluation/metrics/memory/memory_helpfulness.py` | P3 |
| `evaluation/metrics/memory/memory_continuity.py` | P3 |
| `evaluation/metrics/memory/memory_intrusiveness.py` | P3 |
| `evaluation/metrics/memory/governance_trust.py` | P3 |
| `evaluation/metrics/memory/governance_control.py` | P3 |
| `evaluation/metrics/memory/governance_accuracy.py` | P3 |
| `evaluation/metrics/memory/governance_compliance.py` | P3 |
| `evaluation/metrics/memory/continuity_stability.py` | P3 |
| `datasets/memory/memory_seed_v1.json` | P4 |
| `datasets/memory/mb_001_longterm_recall.json` | P4 |
| `datasets/memory/mb_002_correct_recall.json` | P4 |
| `datasets/memory/mb_003_wrong_recall.json` | P4 |
| `datasets/memory/mb_004_over_recall.json` | P4 |
| `datasets/memory/mb_005_missing_recall.json` | P4 |
| `datasets/memory/mb_006_contradictory.json` | P4 |
| `datasets/memory/mb_007_governance.json` | P4 |
| `datasets/memory/mb_008_expiry.json` | P4 |
| `datasets/memory/mb_009_cross_session.json` | P4 |
| `datasets/memory/mb_010_noise_resistance.json` | P4 |
| `datasets/memory/memory_benchmark_v1.json` | P4 |

### Modified Files (7)

| File | Phase | Change |
|------|-------|--------|
| `evaluation/runner/pipeline.py` | P1, P2 | RunnerConfig + memory fields, SEED phase, metric registry |
| `evaluation/runner/models.py` | P1 | EvaluationResult gains 2 optional fields |
| `evaluation/runner/executor.py` | P2 | Memory session persistence, close_session |
| `evaluation/benchmark/models.py` | P1 | BenchmarkCase gains memory_expectations field |
| `evaluation/regression/compatibility.py` | P4 | Gate 6 (Memory gate) |
| `evaluation/regression/models.py` | P4 | MemorySeedDelta, MemoryMetricDelta, MemoryRegressionSummary |
| `evaluation/regression/cli.py` | P4 | Memory regression CLI flags |

## 7.4 Risk Assessment

| Risk | Likelihood | Impact | Mitigation |
|------|-----------|--------|------------|
| **Memory API not available during evaluation** | Medium | High — can't seed or retrieve | Memory seeder has health-check step before seeding. Falls back to `memory_enabled=False` with warning. |
| **Seeded memories interfere with production data** | Low | High — data corruption | Use `eval-user-*` prefixed user_ids. Run cleanup after each run. Cron purge for stale eval users. |
| **Extraction is async — evaluation doesn't wait** | High | Medium — accumulated mode incomplete | `close_session` with configurable wait + polling. Report warns "extraction may be incomplete." |
| **Session persistence changes conversation behavior** | Medium | Medium — different from isolated | `memory_session_mode="isolated"` preserves exact today's behavior. Other modes are explicitly labeled as different. |
| **Seed file format too rigid** | Low | Low — can't represent real scenarios | Seed file is extensible. `metadata` fields on every entry. Schema versioned for evolution. |
| **Memory metrics are noisy (rule-based)** | High | Medium — false positives/negatives | Metrics report confidence. LLM Judge compatibility designed in from v0.5. Rule-based = screening, not final verdict. |

## 7.5 Backward Compatibility Guarantee

```
┌──────────────────────────────────────────────────────────────┐
│                                                              │
│  When memory_enabled = False (default):                      │
│                                                              │
│    ✅ RunnerConfig unchanged (all new fields have defaults)  │
│    ✅ Pipeline unchanged (SEED phase skipped)                │
│    ✅ Executor unchanged (fresh session per case)            │
│    ✅ EvaluationResult unchanged (new fields = None)         │
│    ✅ Metrics unchanged (memory metrics not loaded)          │
│    ✅ RunReport unchanged (memory_summary = null)            │
│    ✅ Regression unchanged (Gate 6 skipped)                  │
│    ✅ CLI unchanged (--memory-* flags optional)              │
│                                                              │
│  Existing evaluation runs produce IDENTICAL output.          │
│  Existing regression analyses produce IDENTICAL findings.    │
│                                                              │
└──────────────────────────────────────────────────────────────┘
```

---

# Appendix A: Key Design Decisions

## A.1 Why seed via HTTP API and not direct DB insertion?

CQE is an **external evaluator**. It treats Hope as a black box. Direct DB insertion would:
- Couple evaluation to backend internals
- Bypass MemoryService validation logic
- Skip change_log recording
- Make evaluation dependent on DB schema (fragile)

HTTP seeding uses the same API that the frontend would use, testing the real system.

## A.2 Why three session modes (isolated, persistent, sequential)?

Different evaluation questions require different session configurations:
- **Isolated:** "Does Memory retrieval work?" — simplest, most deterministic.
- **Persistent:** "Does Hope stay coherent in a long conversation?" — tests real-time Memory accumulation.
- **Sequential:** "Does Memory build across multiple sessions?" — tests the Session Context Lifecycle.

## A.3 Why rule-based Memory metrics first (not LLM Judge)?

Same rationale as the original CQE metrics: rule-based is deterministic, fast, and debuggable. LLM Judge is planned as a future upgrade but requires calibration against human annotations first. The rule-based metrics provide an immediate, reliable quality signal.

## A.4 Why `memory_expectations` on BenchmarkCase and not a separate file?

Keeping expectations with the case definition means:
- One file has everything needed to evaluate that case
- No synchronization issues between case file and expectation file
- Cases with `memory_expectations=None` are regular cases (backward compatible)

---

# Appendix B: Open Questions

1. **Memory API for retrieval logging.** ✅ RESOLVED by ADR-002. `POST /conversation/message` response extended with optional `memory_context` field (see DM-3A §4.2 and 09 Appendix C for canonical schema).

2. **Seed cleanup strategy.** ✅ RESOLVED by ADR-003. Seed via `POST /api/v1/eval/memory/seed`, cleanup via `DELETE /api/v1/eval/memory/seed/{user_id}`. Both gated behind `ENABLE_EVAL_API=true`. Automatic post-run cleanup with a `--no-cleanup` flag for debugging.

3. **Memory seed file versioning.** Should memory seed files be versioned alongside benchmarks? → Recommendation: Yes — `memory_seed_v1.json` is versioned. Seed files use the same `seed_version` field as benchmarks use `benchmark_version`.

4. **Cross-seed comparison.** Should regression support comparing runs with different seed files? → Recommendation: Yes with WARNING. SNEAR metrics are still comparable. Memory metrics are flagged as `CROSS_VERSION`.

---

# End

> CQE without Memory evaluation is like testing a companion
> who forgets you after every conversation.
>
> Sprint 5.1.x gives CQE the long-term memory it needs
> to measure what actually matters: continuity over time.

---

**等待 CTO Review。**
