# DM-4 — Milestone Execution Plan

**Date:** 2026-07-19
**Author:** CTO / Design Authority
**Status:** Pending CTO Approval
**Input:** DM-3A Approved ADRs · DM-3B Synchronized Specs · DM-4 Analyzer Design · Sprint 5.1.x Work Breakdown
**Output:** 6 independently mergeable milestones spanning ~179h / ~28 SP / ~16 PRs

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [Scope Inventory](#2-scope-inventory)
3. [Milestone Map](#3-milestone-map)
4. [M1 — Architecture Compliance & Analyzer](#4-m1--architecture-compliance--analyzer)
5. [M2 — Memory Evaluation Core](#5-m2--memory-evaluation-core)
6. [M3 — Memory Quality Metrics M1–M5](#6-m3--memory-quality-metrics-m1m5)
7. [M4 — Governance & Continuity Metrics G1–G4, C1](#7-m4--governance--continuity-metrics-g1g4-c1)
8. [M5 — Memory Benchmark Datasets](#8-m5--memory-benchmark-datasets)
9. [M6 — Integration, Regression & Final Validation](#9-m6--integration-regression--final-validation)
10. [Risk Matrix](#10-risk-matrix)
11. [PR Cadence & Merge Order](#11-pr-cadence--merge-order)
12. [Rollback Strategy Summary](#12-rollback-strategy-summary)

---

## 1. Executive Summary

This plan splits all remaining DM-4 implementation work — architecture compliance fixes, the DM-4 Analyzer, and the Sprint 5.1.x Memory Evaluation pipeline — into **6 independently mergeable milestones**. Each milestone:

| Property | Requirement |
|----------|-------------|
| **Independent** | Mergeable without waiting for the next milestone |
| **Backward Compatible** | `memory_enabled=False` path is identical to today |
| **Green Suite** | All existing tests pass at milestone boundary |
| **Defined Rollback** | Revert the merge — no data migration rollback needed |

### What's In Scope

| Source | Items | Status |
|--------|-------|--------|
| DM-3B §6 (IMP-1..4) | 4 architecture compliance fixes | Not started |
| DM-4 Design | `analyzer.py` + 65 tests | Not started |
| Sprint 5.1.x Phase 1 | 5 infrastructure tasks | Not started |
| Sprint 5.1.x Phase 2 | 2 execution layer tasks | Not started |
| Sprint 5.1.x Phase 3 | 2 pipeline tasks | Not started |
| Sprint 5.1.x Phase 4 | 8 metric implementation tasks | Not started |
| Sprint 5.1.x Phase 5 | 12 benchmark dataset tasks | Not started |
| Sprint 5.1.x Phase 6 | 2 regression tasks | Not started |
| Sprint 5.1.x Phase 7 | 2 testing tasks | Not started |
| **Total** | **37 work items** | |

### What's Out of Scope (by design)

- Frontend Memory UI (Sprint 5.2)
- User confirmation flow (Sprint 5.2)
- `memory_retrieval_log` table creation (Sprint 5.2)
- `presented_at` / `presentation_count` fields (Sprint 5.2)
- Embedding / semantic retrieval (Sprint 5.3)
- Vector database (Sprint 5.3)
- jieba / TF-IDF tokenization (Sprint 5.3)
- L2→L3 auto-upgrade (Sprint 5.3)
- Pattern Memory auto-detection (Sprint 5.3+)

---

## 2. Scope Inventory

### 2.1 Architecture Compliance (from DM-3B §6)

| ID | File | Change | Effort |
|----|------|--------|--------|
| IMP-1 | `backend/db/models/memory_candidate.py:34` | `server_default="pending"` → `server_default="pending_review"` | 1h |
| IMP-2 | `backend/db/migrations/versions/004_memory_governance.py` | Canonical field names for `memory_retrieval_log` | 2h |
| IMP-3 | `backend/models/conversation.py` | `MessageResponse` gains optional `memory_context: dict \| None = None` | 2h |
| IMP-4 | `backend/evaluation/runner/models.py` | `EvaluationResult` gains `memory_context` + `session_metadata` optional fields | 2h |
| | | **Subtotal** | **7h** |

### 2.2 DM-4 Analyzer (from DM-4_DESIGN.md)

| ID | File | Change | Effort |
|----|------|--------|--------|
| A-1 | `backend/evaluation/regression/analyzer.py` | `analyze_diff()` + 9 private helpers | 12h |
| A-2 | `backend/tests/test_regression/test_analyzer.py` | 65 test cases | 8h |
| | | **Subtotal** | **20h** |

### 2.3 Sprint 5.1.x (from [SPRINT5_1_IMPLEMENTATION_WORK_BREAKDOWN.md](SPRINT5_1_IMPLEMENTATION_WORK_BREAKDOWN.md))

| Phase | Tasks | Effort |
|-------|-------|--------|
| Phase 1: Infrastructure | 5.1.01–5.1.05 | 18h |
| Phase 2: Execution Layer | 5.1.06–5.1.07 | 14h |
| Phase 3: Pipeline | 5.1.08–5.1.09 | 7h |
| Phase 4: Metrics | 5.1.10–5.1.17 | 38h |
| Phase 5: Benchmark | 5.1.18–5.1.29 | 53h |
| Phase 6: Regression | 5.1.30–5.1.31 | 7h |
| Phase 7: Testing | 5.1.32–5.1.33 | 8h |
| | **Subtotal** | **145h** |

### 2.4 Grand Total: ~172h

---

## 3. Milestone Map

```
M1: Compliance + Analyzer        M2: Eval Core              M3: M1–M5 Metrics
     (27h / 4 SP / 3 PRs)         (39h / 5 SP / 4 PRs)       (25h / 4 SP / 3 PRs)
         │                            │                            │
         ▼                            ▼                            ▼
    ┌─────────┐                 ┌──────────┐                 ┌──────────┐
    │ IMP-1..4 │                │ Config   │                 │ M1 Recall │
    │ Analyzer │                │ Models   │                 │ M2 Prec.  │
    │ 65 tests │                │ Seed API │                 │ M3 Help.  │
    └─────────┘                 │ Seeder   │                 │ M4 Cont.  │
         │                      │ Executor │                 │ M5 Intr.  │
         │                      │ Pipeline │                 └──────────┘
         │                      └──────────┘                      │
         │                           │                            │
         ▼                           ▼                            ▼
    ┌─────────────────────────────────────────────────────────────────┐
    │                         MERGE ORDER                              │
    │  M1 ──► M2 ──► M3 ──► M4 ──► M5 ──► M6                         │
    └─────────────────────────────────────────────────────────────────┘
                              │                            │
                              ▼                            ▼
                    M4: G1–G4, C1 Metrics        M5: Benchmark Datasets
                     (23h / 3 SP / 3 PRs)         (53h / 8 SP / 5 PRs)
                              │                            │
                              ▼                            ▼
                         ┌──────────┐              ┌──────────────┐
                         │ G1 Trust │              │ Seed v1 JSON │
                         │ G2 Ctrl  │              │ MB-001..010  │
                         │ G3 Acc.  │              │ Combined     │
                         │ G4 Comp. │              └──────────────┘
                         │ C1 Stab. │                     │
                         │ Registry │                     │
                         └──────────┘                     │
                              │                          │
                              ▼                          ▼
                    ┌──────────────────────────────────────────┐
                    │  M6: Integration + Regression + Validate  │
                    │  (15h / 3 SP / 2 PRs)                     │
                    │  RegressionPipeline · Memory Regress ·    │
                    │  Integration Test · Full Suite            │
                    └──────────────────────────────────────────┘
```

| # | Milestone | Effort | SP | PRs | Depends On | Delivers |
|---|-----------|--------|----|-----|------------|----------|
| M1 | Architecture Compliance & Analyzer | 27h | 4 | 3 | — | IMP fixes + DM-4 Analyzer green |
| M2 | Memory Evaluation Core | 39h | 5 | 4 | M1 | Pipeline runs memory flow, seeding works |
| M3 | Memory Quality Metrics M1–M5 | 25h | 4 | 3 | M2 | 5 quality metrics produce scores |
| M4 | Governance & Continuity Metrics | 23h | 3 | 3 | M2 (parallel OK with M3) | All 10 D1 metrics registered |
| M5 | Memory Benchmark Datasets | 53h | 8 | 5 | M1 | 56 cases + seed data |
| M6 | Integration & Final Validation | 15h | 3 | 2 | M2–M5 | Full pipeline green, ~500+ tests |

---

## 4. M1 — Architecture Compliance & Analyzer

### Objective

Bring implementation into compliance with the Architecture Freeze (DM-3A ADRs). Deliver the DM-4 Analyzer — a pure function that converts `VersionDiff` into actionable `RegressionFinding` objects.

### Scope

#### Part A: Architecture Compliance (7h)

| ID | File | What Changes |
|----|------|-------------|
| IMP-1 | `backend/db/models/memory_candidate.py` | `server_default="pending"` → `server_default="pending_review"` |
| IMP-2 | `backend/db/migrations/versions/004_memory_governance.py` | JSONB columns: `retrieved_l3`→`l3_retrieved_all`, `injected_l3`→`l3_injected`, `injected_l2`→`l2_injected`, `l1_context_used`→`l1_context` |
| IMP-3 | `backend/models/conversation.py` | `MessageResponse.memory_context: Optional[Dict[str, Any]] = None` |
| IMP-4 | `backend/evaluation/runner/models.py` | `EvaluationResult.memory_context` + `EvaluationResult.session_metadata` |

#### Part B: DM-4 Analyzer (20h)

| File | What |
|------|------|
| `backend/evaluation/regression/analyzer.py` (NEW) | `analyze_diff()` public function + 9 private helpers |
| `backend/tests/test_regression/test_analyzer.py` (NEW) | 65 test cases covering all 6 finding categories |

### Dependencies

- None. This milestone is the foundation.
- IMP-1 requires the `memory_candidate` table to exist (it does — Sprint 5.1).
- IMP-2 requires migration `004_memory_governance.py` to exist. If it doesn't exist yet, create a stub and apply the canonical field names.

### Files

| Action | File |
|--------|------|
| MODIFY | `backend/db/models/memory_candidate.py` |
| MODIFY | `backend/db/migrations/versions/004_memory_governance.py` |
| MODIFY | `backend/models/conversation.py` |
| MODIFY | `backend/evaluation/runner/models.py` |
| **NEW** | `backend/evaluation/regression/analyzer.py` |
| **NEW** | `backend/tests/test_regression/test_analyzer.py` |

### Acceptance Criteria

1. `memory_candidate.py` default status is `"pending_review"` — grep confirms no bare `"pending"` default
2. Migration `004_memory_governance.py` uses canonical field names: `l3_retrieved_all`, `l3_injected`, `l2_injected`, `l1_context`
3. `MessageResponse` has `memory_context: Optional[Dict[str, Any]] = None` — existing code compiles without change
4. `EvaluationResult` has `memory_context` and `session_metadata` optional fields — existing serialization unchanged
5. `analyze_diff()` returns empty list for empty `VersionDiff`
6. `analyze_diff()` returns CRITICAL finding for metric regression ≥ critical threshold
7. `analyze_diff()` returns WARNING for pass rate drop ≥ warning threshold
8. `analyze_diff()` returns INFO for case improvement (fail→pass)
9. `analyze_diff()` finds are sorted: CRITICAL → WARNING → INFO
10. All 65 analyzer tests pass
11. All existing tests continue to pass (zero regressions)

### Rollback Strategy

Revert the merge commit. No data migration runs in this milestone — `IMP-2` only touches a migration file that hasn't been applied yet. `IMP-3` and `IMP-4` add optional fields with `None` defaults — removing them breaks nothing. The analyzer is a new file with no callers yet (DM-6 pipeline wires it later).

### Risks

| Risk | Likelihood | Impact | Mitigation |
|------|-----------|--------|------------|
| `004_memory_governance.py` doesn't exist yet | Medium | Low | Create stub migration with just the `memory_retrieval_log` table + canonical columns |
| Analyzer edge cases not covered by 65 tests | Low | Medium | Run against real DM-3 output from existing regression reports |
| `MessageResponse` serialization breaks existing API consumers | Low | High | `None` default → field absent from JSON when null. Verify with existing API tests |

---

## 5. M2 — Memory Evaluation Core

### Objective

Wire the evaluation pipeline to support Memory evaluation. When `memory_enabled=False` (default), the pipeline is identical to today. When `memory_enabled=True`, the pipeline seeds memories, executes cases with session persistence, and captures `memory_context` from API responses.

### Scope

| Task | Source | Description | Effort |
|------|--------|-------------|--------|
| 5.1.01 | Phase 1 | Extend `RunnerConfig` with memory fields | 3h |
| 5.1.02 | Phase 1 | Extend `EvaluationCase` with `memory_expectations` | 2h |
| 5.1.03 | Phase 1 | Extend `EvaluationResult` with `memory_context` + `session_metadata` | 2h |
| 5.1.04 | Phase 1 | Create memory seeding models (`MemorySeedFile`, etc.) | 4h |
| 5.1.05 | Phase 1 | Add `POST /api/v1/eval/memory/seed` endpoint | 4h |
| 5.1.06 | Phase 2 | Implement `MemorySeeder` service | 6h |
| 5.1.07 | Phase 2 | Extend `EvaluationExecutor` for memory sessions | 8h |
| 5.1.08 | Phase 3 | Add SEED phase to `EvaluationPipeline` | 4h |
| 5.1.09 | Phase 3 | Update `RunReport` schema for memory section | 3h |
| | | **Subtotal** | **36h** |

Note: Task 5.1.03 (EvaluationResult extension) partially overlaps with IMP-4 in M1. In M2, build on M1's foundation — if M1 already added the fields, M2 validates they work correctly in the full pipeline flow.

### Dependencies

- **M1** — IMP-3 (`MessageResponse.memory_context`) and IMP-4 (`EvaluationResult` fields) are consumed by the executor.
- **Sprint 5.1** — `MemoryService`, `POST /session/{id}/close`, and `engine/memory/` package must exist (they do).

### Files

| Action | File |
|--------|------|
| MODIFY | `backend/evaluation/runner/config.py` |
| MODIFY | `backend/evaluation/runner/models.py` |
| MODIFY | `backend/evaluation/runner/executor.py` |
| MODIFY | `backend/evaluation/runner/pipeline.py` |
| **NEW** | `backend/evaluation/memory/__init__.py` |
| **NEW** | `backend/evaluation/memory/models.py` |
| **NEW** | `backend/evaluation/memory/seeder.py` |
| **NEW** | `backend/api/eval.py` |
| MODIFY | `backend/api/router.py` |
| MODIFY | `backend/config/settings.py` (`ENABLE_EVAL_API`) |

### Acceptance Criteria

1. `RunnerConfig` has `memory_enabled`, `memory_mode`, `memory_seed_path`, `memory_profile`, `memory_user_id`, `memory_session_mode`, `memory_metrics`, `memory_thresholds`, `memory_backend` — all with safe defaults
2. `memory_enabled=False` pipeline produces identical results to pre-M2 pipeline (A/B comparison)
3. `POST /api/v1/eval/memory/seed` returns 201 on valid payload, 403 when `ENABLE_EVAL_API=False`
4. `DELETE /api/v1/eval/memory/seed/{user_id}` cleans up seeded memories
5. `MemorySeeder.load()` parses a seed JSON file into `MemorySeedFile`
6. `MemorySeeder.seed()` calls the eval API and verifies memories landed
7. `EvaluationExecutor` supports `isolated`, `persistent`, and `sequential` session modes
8. `EvaluationResult.memory_context` is populated from `POST /conversation/message` response when memory is active
9. `RunReport` includes `memory_summary` section when memory evaluation is enabled
10. SEED phase is skipped when `memory_enabled=False`
11. All existing tests pass

### Rollback Strategy

Revert the merge. The `memory_enabled` flag defaults to `False` — all new code paths are gated behind this flag. If seed data was written to the DB during testing, it's scoped to `eval-user-*` user IDs and won't affect production data. `ENABLE_EVAL_API` defaults to `False` in production config.

### Risks

| Risk | Likelihood | Impact | Mitigation |
|------|-----------|--------|------------|
| Executor session mode changes break existing execution flow | Medium | High | A/B test: run existing benchmark with `memory_enabled=False`, compare results byte-for-byte |
| Seed API endpoint security bypass | Low | Critical | Automated test: assert 403 when `ENABLE_EVAL_API=False`. Assert 403 when `X-Eval-API-Key` missing |
| Sequential mode extraction polling hangs | Medium | Medium | Configurable timeout (30s max). Log warning and continue if polling times out |
| `RunReport` schema change breaks DM-3 comparator | Medium | Medium | Additive field — DM-3 comparator skips unknown keys. Verify with existing regression reports |

---

## 6. M3 — Memory Quality Metrics M1–M5

### Objective

Implement the 5 Memory Quality metrics (D1 taxonomy: M1–M5). Each metric is a pure scoring function that consumes `EvaluationResult` data and produces a 0-1 or 0-4 score. Metrics are conditionally registered — they only load when `memory_enabled=True`.

### Scope

| Task | Source | Metric | Scale | Threshold | Effort |
|------|--------|--------|-------|-----------|--------|
| 5.1.10 | Phase 4 | M1 — Memory Recall | 0.0–1.0 | ≥ 0.70 | 4h |
| 5.1.11 | Phase 4 | M2 — Memory Precision | 0.0–1.0 | ≥ 0.65 | 4h |
| 5.1.12 | Phase 4 | M3 — Memory Helpfulness | 0.0–4.0 | ≥ 2.5 | 5h |
| 5.1.13 | Phase 4 | M4 — Memory Continuity ★ | 0.0–4.0 | ≥ 2.5 | 6h |
| 5.1.14 | Phase 4 | M5 — Memory Intrusiveness | 0.0–1.0 | ≥ 0.70 | 4h |
| — | Phase 4 | Partial metric registry (M1–M5 only) | — | — | 2h |
| | | **Subtotal** | | | **25h** |

### Dependencies

- **M2** — `EvaluationResult.memory_context` and `EvaluationResult.session_metadata` must be populated for metrics to score.
- M2's `RunnerConfig` provides `memory_metrics` and `memory_thresholds` that drive which metrics load.

### Files

| Action | File |
|--------|------|
| **NEW** | `backend/evaluation/metrics/memory/__init__.py` |
| **NEW** | `backend/evaluation/metrics/memory/memory_recall.py` |
| **NEW** | `backend/evaluation/metrics/memory/memory_precision.py` |
| **NEW** | `backend/evaluation/metrics/memory/memory_helpfulness.py` |
| **NEW** | `backend/evaluation/metrics/memory/memory_continuity.py` |
| **NEW** | `backend/evaluation/metrics/memory/memory_intrusiveness.py` |
| MODIFY | `backend/evaluation/runner/pipeline.py` (`_build_registry()` — conditional memory metric loading) |

### Acceptance Criteria

1. M1 Recall: scores 1.0 when all expected memories retrieved; 0.0 when none. Weighted L3 (×0.6) + L2 (×0.4)
2. M2 Precision: scores 1.0 when zero irrelevant memories; decreases with noise. Penalty for >8 memories injected
3. M3 Helpfulness: scores ≥3.0 when memory clearly improves response vs. baseline. Falls back to heuristic when no baseline available
4. M4 Continuity ★: scores ≥3.0 for explicit cross-session reference. Scores ≥2.5 for implicit. Scores ≤1.5 when relevant memory forgotten
5. M5 Intrusiveness: scores 1.0 when no memory intrusion. Scores ≤0.3 for heavy intrusion (repetitive references, unnatural injections)
6. All metrics return `None` (skipped) when `memory_context` is `None` (non-memory runs)
7. `_build_registry()` loads M1–M5 only when `memory_enabled=True`
8. All metric unit tests pass (≥25 tests across 5 metrics)
9. Existing non-memory metrics unaffected

### Rollback Strategy

Revert the merge. Metrics are registered conditionally — removing them returns the pipeline to M2 state. M2's evaluation pipeline still functions; it just won't score memory metrics.

### Risks

| Risk | Likelihood | Impact | Mitigation |
|------|-----------|--------|------------|
| M3 Helpfulness heuristic is unreliable without LLM judge | High | Medium | Document as known limitation. M3 uses LLM judge in Sprint 5.3. For now, keyword-based heuristic with conservative scoring (default 2.0 when uncertain) |
| M4 Continuity requires multi-session data | Medium | Medium | Metric returns `None` (skipped) when only 1 session. Sequential mode enables M4 |
| Metric outputs not comparable to SNEAR metrics due to different scales | Low | Low | Each metric documents its scale. Quality Gates in M6 apply per-metric thresholds |

---

## 7. M4 — Governance & Continuity Metrics G1–G4, C1

### Objective

Implement the 5 Governance + Continuity metrics (D1 taxonomy: G1–G4, C1). Complete the metric registry so all 10 D1 metrics are loadable. M4 can run in parallel with M3 if staffed separately — they share no code, only the registry merge at the end.

### Scope

| Task | Source | Metric | Scale | Threshold | Effort |
|------|--------|--------|-------|-----------|--------|
| 5.1.15a | Phase 4 | G1 — Governance Trust ★ | 0.0–4.0 | ≥ 3.0 | 2h |
| 5.1.15b | Phase 4 | G2 — Governance Control | 0.0–4.0 | ≥ 3.0 | 2h |
| 5.1.15c | Phase 4 | G3 — Governance Accuracy | 0.0–4.0 | ≥ 2.5 | 2h |
| 5.1.15d | Phase 4 | G4 — Governance Compliance | 0.0–1.0 | ≥ 0.85 | 2h |
| 5.1.16 | Phase 4 | C1 — Continuity Stability | 0.0–4.0 | ≥ 2.5 | 5h |
| 5.1.17 | Phase 4 | Complete metric registry (all 10 D1 + conditional load) | — | — | 2h |
| | | **Subtotal** | | | **15h** |

Note: M3 implements M1-M5 as standalone files with unit tests — no registry wiring. M4 implements G1-G4 + C1 AND wires the complete 10-metric registry. This avoids a merge conflict on `_build_registry()`.

### Dependencies

- **M2** — metrics consume `EvaluationResult.memory_context`.
- **M3 is NOT a hard dependency** — M4 can develop in parallel with M3. Merge order is M3 then M4 only because the registry wire-up in M4 references M3's metric classes.

### Files

| Action | File |
|--------|------|
| **NEW** | `backend/evaluation/metrics/memory/governance_trust.py` |
| **NEW** | `backend/evaluation/metrics/memory/governance_control.py` |
| **NEW** | `backend/evaluation/metrics/memory/governance_accuracy.py` |
| **NEW** | `backend/evaluation/metrics/memory/governance_compliance.py` |
| **NEW** | `backend/evaluation/metrics/memory/continuity_stability.py` |
| MODIFY | `backend/evaluation/metrics/memory/__init__.py` |
| MODIFY | `backend/evaluation/runner/pipeline.py` (`_build_registry()` — final wiring) |

### Acceptance Criteria

1. G1 Trust: scores ≥3.0 when memories have traceable sources and fair content. Scores ≤1.0 when source untraceable
2. G2 Control: scores ≥3.0 when user can approve/reject/edit/delete. Scores ≤1.0 when operations fail
3. G3 Accuracy: scores ≥2.5 when maintenance suggestions are correct. Scores ≤1.0 when suggestions are irrelevant
4. G4 Compliance: scores 1.0 when only approved memories retrieved. Scores 0.0 when rejected/pending memories leak
5. C1 Stability: scores ≥3.0 for consistent cross-session understanding. Scores ≤2.0 for contradictory understanding
6. All 10 D1 metrics loadable from `_build_registry()` when `memory_enabled=True`
7. Zero metrics load when `memory_enabled=False`
8. All metric unit tests pass (≥15 tests across 5 metrics)
9. Existing non-memory metrics unaffected

### Rollback Strategy

Revert the merge. Metrics are conditionally loaded — removing them returns the pipeline to M2/M3 state. No data migration.

### Risks

| Risk | Likelihood | Impact | Mitigation |
|------|-----------|--------|------------|
| G1-G4 need data that doesn't exist yet (no retrieval logs, no user operations in eval mode) | High | Medium | G1-G4 mostly return `None` (skipped) in seeded mode. Full scoring requires Accumulated mode (Sprint 5.2). Document this limitation |
| C1 needs multi-session data | Medium | Medium | Returns `None` (skipped) for isolated mode. Active in sequential mode only |
| 2h per governance metric is aggressive | Medium | Low | Start with stub implementation returning conservative defaults. Iterate in Sprint 5.2 |

---

## 8. M5 — Memory Benchmark Datasets

### Objective

Create the complete Memory Evaluation benchmark: a seed dataset with the Xiao Ming scenario, 10 benchmark categories (MB-001 through MB-010) totaling 56 cases, and a combined benchmark file. This is purely data creation — no code changes.

### Scope

| Task | Source | Deliverable | Cases | Effort |
|------|--------|-------------|-------|--------|
| 5.1.18 | Phase 5 | `memory_seed_v1.json` — Xiao Ming seed dataset | — | 6h |
| 5.1.19 | Phase 5 | `mb_001_longterm_recall.json` | 8 | 6h |
| 5.1.20 | Phase 5 | `mb_002_correct_recall.json` | 6 | 4h |
| 5.1.21 | Phase 5 | `mb_003_wrong_recall.json` | 6 | 5h |
| 5.1.22 | Phase 5 | `mb_004_over_recall.json` | 5 | 4h |
| 5.1.23 | Phase 5 | `mb_005_missing_recall.json` | 5 | 3h |
| 5.1.24 | Phase 5 | `mb_006_contradictory.json` | 6 | 5h |
| 5.1.25 | Phase 5 | `mb_007_governance.json` | 8 | 6h |
| 5.1.26 | Phase 5 | `mb_008_expiry.json` | 5 | 3h |
| 5.1.27 | Phase 5 | `mb_009_cross_session.json` | 7 | 6h |
| 5.1.28 | Phase 5 | `mb_010_noise_resistance.json` | 6 | 5h |
| 5.1.29 | Phase 5 | `memory_benchmark_v1.json` — combined | 56 | 2h |
| | | **Subtotal** | **56** | **55h** |

### Dependencies

- **M1** — `EvaluationCase.memory_expectations` field must exist (added in M1 IMP-4).
- **M2 is NOT a hard dependency** — benchmark JSON files can be authored against the spec without a working pipeline. However, validation tests (`test_mb_*_cases_load`) need M2's models to parse.
- **Recommended:** Run M5 after M2 (models exist) but before M3/M4 (metrics ready to consume the benchmark).

### Files

| Action | File |
|--------|------|
| **NEW** | `backend/evaluation/datasets/memory/memory_seed_v1.json` |
| **NEW** | `backend/evaluation/datasets/memory/mb_001_longterm_recall.json` |
| **NEW** | `backend/evaluation/datasets/memory/mb_002_correct_recall.json` |
| **NEW** | `backend/evaluation/datasets/memory/mb_003_wrong_recall.json` |
| **NEW** | `backend/evaluation/datasets/memory/mb_004_over_recall.json` |
| **NEW** | `backend/evaluation/datasets/memory/mb_005_missing_recall.json` |
| **NEW** | `backend/evaluation/datasets/memory/mb_006_contradictory.json` |
| **NEW** | `backend/evaluation/datasets/memory/mb_007_governance.json` |
| **NEW** | `backend/evaluation/datasets/memory/mb_008_expiry.json` |
| **NEW** | `backend/evaluation/datasets/memory/mb_009_cross_session.json` |
| **NEW** | `backend/evaluation/datasets/memory/mb_010_noise_resistance.json` |
| **NEW** | `backend/evaluation/datasets/memory/memory_benchmark_v1.json` |
| **NEW** | `backend/tests/test_datasets/test_memory_datasets.py` |

### Acceptance Criteria

1. `memory_seed_v1.json` contains ≥18 L3 Core memories and ≥10 L2 Temporary memories
2. Seed file defines 3 profiles: minimal (5-8 L3), balanced (12-15 L3), saturated (18-25 L3)
3. Seed file includes a session plan with 3-5 sessions
4. Xiao Ming scenario is coherent: a fictional user dealing with career transition anxiety, consistent across all memories
5. All 10 MB-* files parse correctly and produce valid `EvaluationCase` objects
6. No duplicate case IDs across all 56 cases (IDs follow MB-XXX-XX pattern)
7. Each case has `memory_expectations` with `expected_retrieved_l3` and/or `expected_retrieved_l2`
8. MB-003 (Wrong Recall) cases include `should_not_reference` lists
9. MB-006 (Contradictory) cases include `should_acknowledge_contradiction` and `should_prioritize_newer` flags
10. MB-007 (Governance) cases include `governance_setup` with approved/rejected/pending memory lists
11. MB-009 (Cross-Session) cases reference the seed file's session plan
12. `memory_benchmark_v1.json` is the union of all 10 MB-* files — loads as a single `List[EvaluationCase]`
13. All dataset validation tests pass

### Rollback Strategy

Datasets are pure data files. Reverting the merge removes them. No code depends on them until M6 wires them into integration tests.

### Risks

| Risk | Likelihood | Impact | Mitigation |
|------|-----------|--------|------------|
| Xiao Ming scenario feels inauthentic or stereotyped | Medium | Medium | Review by native Chinese speaker. Use realistic dialog patterns, avoid caricature |
| Seed memories don't match what Hope's extractor would produce | Medium | Low | Documented limitation. v1 seed is hand-crafted; v2 seed (Sprint 5.3) generated from actual extraction output |
| Case expectations too strict — minor wording differences cause false failures | High | Medium | Expectations use keyword matching (same as retriever v1). Document tolerance: partial keyword match = partial credit |
| 56 cases insufficient for statistical significance | Low | Low | This is v1. Benchmark grows with system maturity. M1-M5 metrics are the primary quality signal, not per-case pass rate |

---

## 9. M6 — Integration, Regression & Final Validation

### Objective

Wire everything together. Extend the regression pipeline to compare Memory metrics. Run the full integration test (pipeline + seeded memories + metrics). Execute the complete test suite and confirm zero regressions.

### Scope

| Task | Source | Description | Effort |
|------|--------|-------------|--------|
| 5.1.30 | Phase 6 | Extend `RegressionPipeline` for memory comparison | 4h |
| 5.1.31 | Phase 6 | Add memory regression test cases | 3h |
| 5.1.32 | Phase 7 | Memory evaluation integration test | 6h |
| 5.1.33 | Phase 7 | Full regression test validation | 2h |
| | | **Subtotal** | **15h** |

### Dependencies

- **M2** — pipeline, executor, seeder
- **M3** — M1-M5 metrics
- **M4** — G1-G4, C1 metrics + full registry
- **M5** — benchmark datasets (integration test needs cases to run)

### Files

| Action | File |
|--------|------|
| MODIFY | `backend/evaluation/regression/pipeline.py` |
| **NEW** | `backend/tests/test_regression/test_memory_regression.py` |
| **NEW** | `backend/tests/test_evaluation/test_memory_integration.py` |

### Acceptance Criteria

1. `RegressionPipeline` compares `memory_summary` sections between two `RunReport`s
2. Memory regression tests detect drops in M1 (Recall), M2 (Precision), M4 (Continuity), G4 (Compliance)
3. Integration test: full pipeline runs with `memory_enabled=True`, seeded memories, 56 benchmark cases
4. All 10 metrics produce scores (M1-M5 in seeded mode; G1-G4, C1 may return `None` for non-applicable cases — this is expected)
5. SEED → EXECUTE → EVALUATE → CLEANUP lifecycle completes without errors
6. Cleanup removes all seeded memories (verified by GET /memory after cleanup)
7. Pipeline with `memory_enabled=False` produces identical results to pre-M6 pipeline
8. Full test suite: **all existing tests pass** (baseline: ≥436 tests from Sprint 5.1 + 65 analyzer tests + ≥40 metric tests + ≥12 dataset tests + integration tests ≈ **≥550 tests**)

### Rollback Strategy

Revert the merge. Regression pipeline changes are additive (new `if memory_enabled` branches). Integration test is a new file — removing it doesn't affect production code.

### Risks

| Risk | Likelihood | Impact | Mitigation |
|------|-----------|--------|------------|
| Integration test requires a running Hope instance | High | Medium | Use Mock API (same pattern as existing CQE tests). Test against mock, not live server |
| Seed cleanup fails, leaving orphaned memories in shared test DB | Medium | Low | Use `eval-user-*` prefix. Cleanup is `DELETE /api/v1/eval/memory/seed/{user_id}` — idempotent. Run before-suite cleanup |
| Regression pipeline memory comparison breaks existing non-memory regression | Low | High | A/B test: run regression on pre-M6 report pair, compare output byte-for-byte |
| Test suite grows beyond CI timeout | Medium | Medium | Profile slowest tests. Parallelize with `pytest -n auto` if needed. Memory tests are fast (mock provider) |

---

## 10. Risk Matrix

### Cross-Milestone Risks

| # | Risk | Severity | Milestones Affected | Mitigation |
|----|------|----------|---------------------|------------|
| R1 | `memory_enabled=False` regression — new code paths accidentally activate | **CRITICAL** | M2–M6 | Every milestone gates new behavior behind `memory_enabled`. A/B comparison test in M2, M6 |
| R2 | Architecture spec divergence — implementation drifts from DM-3A ADRs during long build | **HIGH** | All | Pre-merge checklist: grep for canonical field names, metric IDs, status values against DM-3B freeze checklist |
| R3 | Test environment pollution — seeded eval data leaks between test runs | **MEDIUM** | M2, M6 | `eval-user-*` namespace isolation. Before-suite cleanup. In-memory SQLite for unit tests |
| R4 | M3/M4 merge conflict — both touch `_build_registry()` | **MEDIUM** | M3, M4 | M3 does NOT touch registry. M4 does all registry wiring. Clear contract |
| R5 | Benchmark data quality — poorly written cases produce misleading metrics | **MEDIUM** | M5, M6 | Peer review of Xiao Ming scenario. Run metrics against benchmark and sanity-check scores |
| R6 | Scope creep — "while we're here" additions in M5/M6 | **LOW** | M5, M6 | Strict milestone scope checklist. New ideas → Sprint 5.2 backlog |
| R7 | G1-G4 metrics mostly return None — governance evaluation not meaningful without user operations | **LOW** | M4, M6 | Documented limitation. Governance metrics become active in Accumulated mode (Sprint 5.2) |

### Milestone-Specific Risks

| M# | Risk | Mitigation |
|----|------|------------|
| M1 | Analyzer edge cases not covered | Run against real DM-3 output as integration smoke test |
| M2 | Executor session modes break existing flow | A/B byte-for-byte comparison with `memory_enabled=False` |
| M3 | M3 Helpfulness heuristic unreliable | Conservative scoring, document limitation, LLM judge in Sprint 5.3 |
| M4 | 2h per governance metric too aggressive | Stub implementations acceptable for M4. Full logic in Sprint 5.2 |
| M5 | 56 cases take longer than estimated | Prioritize MB-001, 002, 007, 009. Others can be slim v1 |
| M6 | CI timeout with full suite | Profile + parallelize. Integration tests use mock API |

---

## 11. PR Cadence & Merge Order

### Recommended Merge Sequence

```
main
  │
  ├─► PR #1: M1a — IMP-1 + IMP-2 (model + migration fixes)
  ├─► PR #2: M1b — IMP-3 + IMP-4 (MessageResponse + EvaluationResult)
  ├─► PR #3: M1c — DM-4 Analyzer + 65 tests
  │
  ├─► PR #4: M2a — RunnerConfig + EvaluationCase/Result extensions + seed models
  ├─► PR #5: M2b — Eval API endpoint + MemorySeeder
  ├─► PR #6: M2c — EvaluationExecutor + session modes
  ├─► PR #7: M2d — SEED phase + RunReport schema
  │
  ├─► PR #8: M3a — M1 Recall + M2 Precision
  ├─► PR #9: M3b — M3 Helpfulness + M4 Continuity
  ├─► PR #10: M3c — M5 Intrusiveness + metric __init__.py
  │
  ├─► PR #11: M4a — G1 Trust + G2 Control + G3 Accuracy
  ├─► PR #12: M4b — G4 Compliance + C1 Stability
  ├─► PR #13: M4c — Full registry wiring (all 10 D1 metrics)
  │
  ├─► PR #14: M5a — Seed dataset + MB-001, 002, 003
  ├─► PR #15: M5b — MB-004, 005, 006
  ├─► PR #16: M5c — MB-007, 008
  ├─► PR #17: M5d — MB-009, 010
  ├─► PR #18: M5e — Combined benchmark + dataset tests
  │
  └─► PR #19: M6a — RegressionPipeline memory extension + regression tests
  └─► PR #20: M6b — Integration test + final validation
```

**Total: 20 PRs across 6 milestones.**

### Parallelization Opportunities

| Pair | Rationale |
|------|-----------|
| M3 ∥ M4 | Different metrics, different files. Only merge-order dependency (M4 registry references M3 classes). M4 can develop against M3's interface |
| M5a ∥ M5b ∥ M5c ∥ M5d | Different JSON files, zero code conflicts. Only combined file (M5e) must wait for all four |
| M3 + M5 | Metrics (M3) and datasets (M5) are independent. Metrics are tested with mock data; datasets are pure JSON |

### CI Gating (per PR)

```
PR opened
  ├── pytest backend/tests/  (full suite, must be green)
  ├── grep checks (canonical field names, no old metric names)
  └── ruff check backend/  (no new lint)
```

---

## 12. Rollback Strategy Summary

All milestones share the same rollback mechanism: **revert the merge commit.** Rationale:

| Property | Why Safe |
|----------|----------|
| No destructive migrations | IMP-2 touches migration file but doesn't apply it. M2 creates `eval` API table entries scoped to `eval-user-*` |
| All new behavior gated | `memory_enabled=False` (default) → new code paths never execute |
| New files have no callers | Analyzer called only by DM-6 pipeline (already gated). Metrics called only by pipeline registry (gated) |
| Optional fields | `memory_context`, `session_metadata`, `memory_expectations` are all `Optional` with `None` default |

### Rollback per milestone

```
git revert <milestone-merge-commit> --no-edit
pytest backend/tests/  # confirm green
```

No data migration rollback. No config rollback. No API contract rollback (additive endpoints behind `ENABLE_EVAL_API` flag).

---

## Appendix A: Effort Summary

| Milestone | Content | Effort | SP | PRs |
|-----------|---------|--------|----|-----|
| M1 | Compliance fixes + DM-4 Analyzer | 27h | 4 | 3 |
| M2 | Memory Eval Core (infra + execution + pipeline) | 36h | 5 | 4 |
| M3 | M1–M5 Memory Quality Metrics | 23h | 4 | 3 |
| M4 | G1–G4, C1 Governance + Continuity Metrics | 15h | 3 | 3 |
| M5 | Memory Benchmark Datasets (seed + 10 categories) | 55h | 8 | 5 |
| M6 | Integration + Regression + Final Validation | 15h | 3 | 2 |
| **Total** | | **171h** | **27 SP** | **20 PRs** |

### Story Point Methodology

- 1 SP ≈ 4–6 hours of focused development (including tests)
- M5 gets higher SP due to creative/design effort (scenario writing) even though it's "just JSON"
- M4 gets lower SP because governance metrics are simpler (stubs acceptable, full logic in Sprint 5.2)

---

## Appendix B: Test Count Projection

| Milestone | New Tests | Cumulative |
|-----------|-----------|------------|
| Pre-DM-4 baseline | ~436 | 436 |
| M1 | +65 (analyzer) | ~501 |
| M2 | +20 (config, models, seeder, executor, pipeline) | ~521 |
| M3 | +25 (M1-M5 metrics) | ~546 |
| M4 | +15 (G1-G4, C1 metrics) | ~561 |
| M5 | +12 (dataset validation) | ~573 |
| M6 | +15 (regression + integration) | ~588 |
| **Projected total** | | **~588** |

---

## Appendix C: What "Done" Means for Each Milestone

| M# | Done = |
|----|--------|
| M1 | `pytest backend/tests/test_regression/test_analyzer.py` → 65 passed. `pytest backend/tests/` → same count as pre-M1. grep confirms `pending_review` in candidate model |
| M2 | Pipeline runs with `memory_enabled=False` → identical output. Pipeline runs with `memory_enabled=True` + mock seed → SEED/EXECUTE complete, `memory_context` populated |
| M3 | 5 metric files, each with unit tests. Metrics return valid scores for mock data, `None` for non-memory data |
| M4 | 10 metrics registered. `_build_registry()` loads all 10 when `memory_enabled=True`, zero when `False` |
| M5 | 12 JSON files valid. `memory_benchmark_v1.json` loads 56 cases. Xiao Ming scenario reviewed |
| M6 | `pytest backend/tests/` → all green. Integration test: full pipeline with memory → SEED/EXECUTE/EVALUATE/CLEANUP complete |

---

> Milestones are promises, not predictions.
>
> Each one says: "merge this, and the system is better than before."
>
> No partial state. No "works on my machine."
>
> Green suite at every boundary.

---

**等待 CTO Approval。** — DM-4 Milestone Execution Plan
