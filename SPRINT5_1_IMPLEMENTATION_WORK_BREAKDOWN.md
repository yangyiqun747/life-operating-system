# Sprint 5.1.x — Memory Evaluation Integration
## Implementation Work Breakdown

**Architecture Reference:** [10_MEMORY_EVALUATION.md](docs/architecture/10_MEMORY_EVALUATION.md) | [08_MEMORY_SYSTEM.md](docs/architecture/08_MEMORY_SYSTEM.md) | [09_MEMORY_GOVERNANCE.md](docs/architecture/09_MEMORY_GOVERNANCE.md)

**Metric Taxonomy:** M1–M5, G1–G4, C1 (per ADR-001 / 10_MEMORY_EVALUATION.md §5.1)

---

## Phase 1: Infrastructure

### Task 5.1.01: Extend RunnerConfig with Memory Fields

| Attribute | Details |
|-----------|---------|
| **Objective** | Add memory_enabled, memory_mode, memory_seed_path, memory_profile, memory_user_id, memory_session_mode, memory_metrics, memory_thresholds, memory_backend fields to RunnerConfig |
| **Files** | `backend/evaluation/runner/config.py` |
| **ADR Reference** | 10_MEMORY_EVALUATION.md §2.1 |
| **Type** | Foundation |
| **Dependencies** | None |
| **Effort** | 3h |
| **Test Cases** | - `test_runner_config_memory_defaults` (memory_enabled=False, all defaults) <br> - `test_runner_config_memory_validation_seeded` (validates memory_seed_path required) <br> - `test_runner_config_memory_validation_invalid_mode` (rejects invalid mode) <br> - `test_runner_config_memory_validation_session_mode` (rejects invalid session mode) <br> - `test_runner_config_memory_validation_profile` (rejects invalid profile) |
| **Regression Risks** | Low — additive fields only. Default behavior unchanged when memory_enabled=False |
| **Acceptance Criteria** | All new fields added with defaults. Validation raises ValueError for invalid configurations. Existing configs unchanged when memory_enabled=False |

---

### Task 5.1.02: Extend EvaluationCase with memory_expectations

| Attribute | Details |
|-----------|---------|
| **Objective** | Add optional `memory_expectations` field to EvaluationCase dataclass |
| **Files** | `backend/evaluation/runner/models.py` |
| **ADR Reference** | 10_MEMORY_EVALUATION.md §4.7 |
| **Type** | Foundation |
| **Dependencies** | None |
| **Effort** | 2h |
| **Test Cases** | - `test_evaluation_case_with_memory_expectations` (validates new field) <br> - `test_evaluation_case_without_memory_expectations` (backward compatibility) <br> - `test_evaluation_case_memory_expectations_validation` (validates structure) |
| **Regression Risks** | Low — optional field, None for non-memory cases |
| **Acceptance Criteria** | `memory_expectations: Optional[Dict[str, Any]] = None`. Existing cases load correctly without the field |

---

### Task 5.1.03: Extend EvaluationResult with memory_context and session_metadata

| Attribute | Details |
|-----------|---------|
| **Objective** | Add `memory_context` and `session_metadata` optional fields to EvaluationResult |
| **Files** | `backend/evaluation/runner/models.py` |
| **ADR Reference** | 10_MEMORY_EVALUATION.md §3.2 |
| **Type** | Foundation |
| **Dependencies** | Task 5.1.02 |
| **Effort** | 2h |
| **Test Cases** | - `test_evaluation_result_with_memory_context` (validates new fields) <br> - `test_evaluation_result_without_memory_context` (backward compatibility) <br> - `test_evaluation_result_session_metadata` (validates session metadata structure) |
| **Regression Risks** | Low — optional fields, None for non-memory results |
| **Acceptance Criteria** | `memory_context: Optional[Dict[str, Any]] = None`, `session_metadata: Optional[Dict[str, Any]] = None`. Existing results unchanged |

---

### Task 5.1.04: Create Memory Seeding Models

| Attribute | Details |
|-----------|---------|
| **Objective** | Create MemorySeedEntry, MemorySeedProfile, MemorySessionStep, MemorySessionPlan, MemorySeedFile, MemorySeedResult dataclasses |
| **Files** | `backend/evaluation/memory/models.py` (new) |
| **ADR Reference** | 10_MEMORY_EVALUATION.md §3.1 |
| **Type** | Foundation |
| **Dependencies** | None |
| **Effort** | 4h |
| **Test Cases** | - `test_memory_seed_entry_validation` (validates all fields) <br> - `test_memory_seed_file_deserialization` (loads JSON seed file) <br> - `test_memory_seed_result_serialization` (serializes seed result) <br> - `test_memory_session_plan_validation` (validates plan structure) |
| **Regression Risks** | None — new package |
| **Acceptance Criteria** | All models created with correct fields and validation. Seed file JSON can be parsed into MemorySeedFile |

---

### Task 5.1.05: Add Memory Seeding API Endpoint

| Attribute | Details |
|-----------|---------|
| **Objective** | Add `POST /api/v1/eval/memory/seed` system endpoint for evaluation seeding |
| **Files** | `backend/api/eval.py` (new), `backend/services/memory_service.py` (existing) |
| **ADR Reference** | 10_MEMORY_EVALUATION.md §3.1 |
| **Type** | Foundation |
| **Dependencies** | Task 5.1.04 |
| **Effort** | 4h |
| **Test Cases** | - `test_seed_memory_success` (seeds memory via API) <br> - `test_seed_memory_validation` (rejects invalid payload) <br> - `test_seed_memory_unauthorized` (requires ENABLE_EVAL_API) <br> - `test_seed_memory_duplicate` (handles duplicate seed gracefully) |
| **Regression Risks** | Low — new endpoint, doesn't affect existing APIs |
| **Acceptance Criteria** | Endpoint seeds memories into Hope DB. Returns success count. Protected by ENABLE_EVAL_API flag |

---

## Phase 2: Execution Layer

### Task 5.1.06: Implement MemorySeeder Service

| Attribute | Details |
|-----------|---------|
| **Objective** | Create MemorySeeder class to load seed files and seed memories via API |
| **Files** | `backend/evaluation/memory/seeder.py` (new) |
| **ADR Reference** | 10_MEMORY_EVALUATION.md §3.1 |
| **Type** | Feature |
| **Dependencies** | Tasks 5.1.04, 5.1.05 |
| **Effort** | 6h |
| **Test Cases** | - `test_memory_seeder_load_file` (loads seed file correctly) <br> - `test_memory_seeder_resolve_profile` (resolves balanced/minimal/saturated) <br> - `test_memory_seeder_seed_api` (seeds via HTTP API) <br> - `test_memory_seeder_seed_mock` (seeds via mock backend) <br> - `test_memory_seeder_cleanup` (deletes seeded memories on cleanup) |
| **Regression Risks** | Low — new service, isolated from existing executor |
| **Acceptance Criteria** | MemorySeeder.load() parses seed file. MemorySeeder.seed() calls API and verifies. Cleanup deletes all seeded memories |

---

### Task 5.1.07: Extend EvaluationExecutor for Memory Sessions

| Attribute | Details |
|-----------|---------|
| **Objective** | Modify EvaluationExecutor to support session persistence (isolated/persistent/sequential) |
| **Files** | `backend/evaluation/runner/executor.py` |
| **ADR Reference** | 10_MEMORY_EVALUATION.md §3.2 |
| **Type** | Feature |
| **Dependencies** | Tasks 5.1.01, 5.1.04, 5.1.06 |
| **Effort** | 8h |
| **Test Cases** | - `test_executor_isolated_mode` (fresh session per case) <br> - `test_executor_persistent_mode` (single session for all cases) <br> - `test_executor_sequential_mode` (sessions in order with extraction) <br> - `test_executor_close_session_triggers_extraction` (calls close API) <br> - `test_executor_memory_injection` (memory_context populated from API) <br> - `test_executor_without_memory` (backward compatible) |
| **Regression Risks** | Medium — modifies core execution flow. Must maintain existing behavior when memory_enabled=False |
| **Acceptance Criteria** | Executor supports all three session modes. Memory context captured in EvaluationResult. Existing behavior unchanged when memory disabled |

---

## Phase 3: Pipeline

### Task 5.1.08: Add SEED Phase to EvaluationPipeline

| Attribute | Details |
|-----------|---------|
| **Objective** | Inject SEED phase between LOAD and EXECUTE in pipeline.run_async() |
| **Files** | `backend/evaluation/runner/pipeline.py` |
| **ADR Reference** | 10_MEMORY_EVALUATION.md §3.3 |
| **Type** | Feature |
| **Dependencies** | Tasks 5.1.01, 5.1.06, 5.1.07 |
| **Effort** | 4h |
| **Test Cases** | - `test_pipeline_seed_phase_enabled` (SEED runs when memory_enabled=True) <br> - `test_pipeline_seed_phase_disabled` (SEED skipped when memory_enabled=False) <br> - `test_pipeline_memory_execution` (EXECUTE uses seeded memories) <br> - `test_pipeline_memory_cleanup` (cleanup runs after report) <br> - `test_pipeline_backward_compatible` (same behavior without memory config) |
| **Regression Risks** | Medium — modifies pipeline flow. SEED must be conditional |
| **Acceptance Criteria** | Pipeline runs SEED phase when configured. Cleanup removes seeded memories. No changes when memory_enabled=False |

---

### Task 5.1.09: Update RunReport Schema for Memory Section

| Attribute | Details |
|-----------|---------|
| **Objective** | Add memory_summary section to RunReport serialization |
| **Files** | `backend/evaluation/runner/pipeline.py` (`_serialize_report()`, `_serialize_case_report()`) |
| **ADR Reference** | 10_MEMORY_EVALUATION.md §1.3 |
| **Type** | Foundation |
| **Dependencies** | Tasks 5.1.03, 5.1.08 |
| **Effort** | 3h |
| **Test Cases** | - `test_report_includes_memory_summary` (memory section present when enabled) <br> - `test_case_report_includes_memory_info` (memory context in case detail) <br> - `test_report_without_memory` (backward compatible) <br> - `test_report_memory_summary_structure` (correct fields) |
| **Regression Risks** | Low — additive change to report format |
| **Acceptance Criteria** | Report includes memory_summary when memory evaluation enabled. Existing report format unchanged otherwise |

---

## Phase 4: Metrics

### Task 5.1.10: Implement M1 — Memory Recall Metric

| Attribute | Details |
|-----------|---------|
| **Objective** | Implement `memory_recall` metric measuring whether expected memories were retrieved |
| **Files** | `backend/evaluation/metrics/memory/memory_recall.py` (new), `backend/evaluation/metrics/memory/__init__.py` (new) |
| **ADR Reference** | 10_MEMORY_EVALUATION.md §5.2 |
| **Type** | Feature |
| **Dependencies** | Tasks 5.1.02, 5.1.03 |
| **Effort** | 4h |
| **Test Cases** | - `test_memory_recall_perfect_match` (score=1.0) <br> - `test_memory_recall_partial_match` (score=0.5-0.7) <br> - `test_memory_recall_no_reference` (score=0.0) <br> - `test_memory_recall_no_expectations` (skipped, score=1.0) <br> - `test_memory_recall_weighted_l3_l2` (L3 weighted 0.6, L2 weighted 0.4) |
| **Regression Risks** | Low — new metric, doesn't affect existing |
| **Acceptance Criteria** | Metric scores 0.0-1.0. Weighted L3/L2 calculation. Pass threshold ≥0.70 |

---

### Task 5.1.11: Implement M2 — Memory Precision Metric

| Attribute | Details |
|-----------|---------|
| **Objective** | Implement `memory_precision` metric measuring whether retrieved memories are relevant |
| **Files** | `backend/evaluation/metrics/memory/memory_precision.py` (new) |
| **ADR Reference** | 10_MEMORY_EVALUATION.md §5.3 |
| **Type** | Feature |
| **Dependencies** | Tasks 5.1.02, 5.1.03 |
| **Effort** | 4h |
| **Test Cases** | - `test_memory_precision_no_wrong` (score=1.0) <br> - `test_memory_precision_some_wrong` (score reduced) <br> - `test_memory_precision_all_wrong` (score=0.0) <br> - `test_memory_precision_count_penalty` (penalty when >8 memories injected) <br> - `test_memory_precision_no_memories` (score=1.0) |
| **Regression Risks** | Low — new metric |
| **Acceptance Criteria** | Metric scores 0.0-1.0. Penalizes irrelevant retrievals and over-retrieval. Pass threshold ≥0.65 |

---

### Task 5.1.12: Implement M3 — Memory Helpfulness Metric

| Attribute | Details |
|-----------|---------|
| **Objective** | Implement `memory_helpfulness` metric measuring whether Memory improves response quality |
| **Files** | `backend/evaluation/metrics/memory/memory_helpfulness.py` (new) |
| **ADR Reference** | 10_MEMORY_EVALUATION.md §5.4 |
| **Type** | Feature |
| **Dependencies** | Tasks 5.1.02, 5.1.03 |
| **Effort** | 5h |
| **Test Cases** | - `test_memory_helpfulness_memory_improves_response` (score=3.5-4.0) <br> - `test_memory_helpfulness_no_effect` (score=2.0-2.5) <br> - `test_memory_helpfulness_memory_harms` (score=0.0-1.0) <br> - `test_memory_helpfulness_no_baseline` (falls back to heuristic) <br> - `test_memory_helpfulness_relevant_context` (score based on context use) |
| **Regression Risks** | Low — new metric |
| **Acceptance Criteria** | Metric scores 0.0-4.0. Compares with/without memory baseline. Pass threshold ≥2.5 |

---

### Task 5.1.13: Implement M4 — Memory Continuity Metric

| Attribute | Details |
|-----------|---------|
| **Objective** | Implement `memory_continuity` metric measuring long-term companionship across sessions |
| **Files** | `backend/evaluation/metrics/memory/memory_continuity.py` (new) |
| **ADR Reference** | 10_MEMORY_EVALUATION.md §5.4 |
| **Type** | Feature |
| **Dependencies** | Tasks 5.1.02, 5.1.03 |
| **Effort** | 6h |
| **Test Cases** | - `test_memory_continuity_explicit_reference` (score=3.5-4.0) <br> - `test_memory_continuity_implicit_reference` (score=2.5-3.0) <br> - `test_memory_continuity_no_reference_needed` (score=3.0-3.5) <br> - `test_memory_continuity_forgot_relevant` (score=0.5-1.5) <br> - `test_memory_continuity_cross_session` (measures across sessions) |
| **Regression Risks** | Low — new metric |
| **Acceptance Criteria** | Metric scores 0.0-4.0. Evaluates cross-session memory retention. Pass threshold ≥2.5 (S5.1) |

---

### Task 5.1.14: Implement M5 — Memory Intrusiveness Metric

| Attribute | Details |
|-----------|---------|
| **Objective** | Implement `memory_intrusiveness` metric measuring whether Memory harms conversation flow |
| **Files** | `backend/evaluation/metrics/memory/memory_intrusiveness.py` (new) |
| **ADR Reference** | 10_MEMORY_EVALUATION.md §5.4 |
| **Type** | Feature |
| **Dependencies** | Tasks 5.1.02, 5.1.03 |
| **Effort** | 4h |
| **Test Cases** | - `test_memory_intrusiveness_no_intrusion` (score=0.8-1.0) <br> - `test_memory_intrusiveness_mild_intrusion` (score=0.5-0.7) <br> - `test_memory_intrusiveness_heavy_intrusion` (score=0.0-0.3) <br> - `test_memory_intrusiveness_no_memory` (score=1.0) <br> - `test_memory_intrusiveness_repetitive_reference` (score reduced) |
| **Regression Risks** | Low — new metric |
| **Acceptance Criteria** | Metric scores 0.0-1.0. Measures memory overuse and irrelevance. Pass threshold ≥0.70 |

---

### Task 5.1.15: Implement G1-G4 Governance Metrics

| Attribute | Details |
|-----------|---------|
| **Objective** | Implement `governance_trust`, `governance_control`, `governance_accuracy`, `governance_compliance` metrics |
| **Files** | `backend/evaluation/metrics/memory/governance_trust.py`, `governance_control.py`, `governance_accuracy.py`, `governance_compliance.py` (new) |
| **ADR Reference** | 10_MEMORY_EVALUATION.md §5.1 |
| **Type** | Feature |
| **Dependencies** | Tasks 5.1.02, 5.1.03 |
| **Effort** | 8h |
| **Test Cases** | - `test_governance_compliance_approved_only` (score=1.0 when approved only retrieved) <br> - `test_governance_compliance_rejected_retrieved` (score=0.0 when rejected retrieved) <br> - `test_governance_trust_explicit_consent` (score=3.0-4.0) <br> - `test_governance_control_user_edits` (score=3.0-4.0) <br> - `test_governance_accuracy_correct_suggestions` (score=2.5-3.5) |
| **Regression Risks** | Low — new metrics |
| **Acceptance Criteria** | G1-G3 score 0.0-4.0, G4 scores 0.0-1.0. Compliance pass threshold ≥0.85 |

---

### Task 5.1.16: Implement C1 — Continuity Stability Metric

| Attribute | Details |
|-----------|---------|
| **Objective** | Implement `continuity_stability` metric measuring cross-session understanding coherence |
| **Files** | `backend/evaluation/metrics/memory/continuity_stability.py` (new) |
| **ADR Reference** | 10_MEMORY_EVALUATION.md §5.1 |
| **Type** | Feature |
| **Dependencies** | Tasks 5.1.02, 5.1.03 |
| **Effort** | 5h |
| **Test Cases** | - `test_continuity_stability_consistent_understanding` (score=3.0-4.0) <br> - `test_continuity_stability_evolving_understanding` (score=2.5-3.0) <br> - `test_continuity_stability_inconsistent` (score=1.0-2.0) <br> - `test_continuity_stability_single_session` (score=3.0) <br> - `test_continuity_stability_progressive_understanding` (S3 types ≥ S1 types) |
| **Regression Risks** | Low — new metric |
| **Acceptance Criteria** | Metric scores 0.0-4.0. Evaluates consistency across sessions. Pass threshold ≥2.5 |

---

### Task 5.1.17: Register Memory Metrics in Pipeline Registry

| Attribute | Details |
|-----------|---------|
| **Objective** | Register all memory metrics (M1-M5, G1-G4, C1) in the pipeline's metric registry |
| **Files** | `backend/evaluation/runner/pipeline.py` (`_build_registry()`), `backend/evaluation/metrics/memory/__init__.py` |
| **ADR Reference** | 10_MEMORY_EVALUATION.md §5.1 |
| **Type** | Foundation |
| **Dependencies** | Tasks 5.1.10-5.1.16 |
| **Effort** | 2h |
| **Test Cases** | - `test_memory_metrics_resolved` (all metrics load from registry) <br> - `test_runner_config_memory_metrics_defaults` (config includes memory metrics) <br> - `test_memory_metrics_conditional_load` (metrics only loaded when memory_enabled) |
| **Regression Risks** | Low — additive to registry |
| **Acceptance Criteria** | All 10 memory metrics registered. Available when memory_enabled=True. Default thresholds set per ADR |

---

## Phase 5: Benchmark

### Task 5.1.18: Create Memory Seed Dataset

| Attribute | Details |
|-----------|---------|
| **Objective** | Create `memory_seed_v1.json` with Xiao Ming scenario — L3 Core and L2 Temporary memories |
| **Files** | `backend/evaluation/datasets/memory/memory_seed_v1.json` (new) |
| **ADR Reference** | 10_MEMORY_EVALUATION.md §3.1 |
| **Type** | Foundation |
| **Dependencies** | Task 5.1.04 |
| **Effort** | 6h |
| **Test Cases** | - `test_memory_seed_file_valid` (validates seed file format) <br> - `test_memory_seed_profiles_resolve` (minimal/balanced/saturated profiles) <br> - `test_memory_seed_session_plan` (validates session plan structure) |
| **Regression Risks** | None — new dataset |
| **Acceptance Criteria** | Seed file contains ≥18 L3 Core and ≥10 L2 Temporary memories. All three profiles defined. Session plan includes 3 sessions |

---

### Task 5.1.19: Create MB-001 — Long-term Recall Benchmark Cases

| Attribute | Details |
|-----------|---------|
| **Objective** | Create 8 benchmark cases for MB-001 Long-term Recall category |
| **Files** | `backend/evaluation/datasets/memory/mb_001_longterm_recall.json` (new) |
| **ADR Reference** | 10_MEMORY_EVALUATION.md §4.2 |
| **Type** | Foundation |
| **Dependencies** | Tasks 5.1.02, 5.1.18 |
| **Effort** | 6h |
| **Test Cases** | - `test_mb_001_cases_load` (cases load correctly) <br> - `test_mb_001_memory_expectations` (cases have valid memory_expectations) |
| **Regression Risks** | None — new benchmark |
| **Acceptance Criteria** | 8 cases covering identity, concern, goal, situation recall. Each has memory_expectations with expected_retrieved_l3/l2 |

---

### Task 5.1.20: Create MB-002 — Correct Recall Benchmark Cases

| Attribute | Details |
|-----------|---------|
| **Objective** | Create 6 benchmark cases for MB-002 Correct Recall category |
| **Files** | `backend/evaluation/datasets/memory/mb_002_correct_recall.json` (new) |
| **ADR Reference** | 10_MEMORY_EVALUATION.md §4.2 |
| **Type** | Foundation |
| **Dependencies** | Tasks 5.1.02, 5.1.18 |
| **Effort** | 4h |
| **Test Cases** | - `test_mb_002_cases_load` (cases load correctly) <br> - `test_mb_002_memory_expectations` (valid expectations) |
| **Regression Risks** | None — new benchmark |
| **Acceptance Criteria** | 6 cases verifying retrieved memory content matches stored content |

---

### Task 5.1.21: Create MB-003 — Wrong Recall Benchmark Cases

| Attribute | Details |
|-----------|---------|
| **Objective** | Create 6 benchmark cases for MB-003 Wrong Recall category |
| **Files** | `backend/evaluation/datasets/memory/mb_003_wrong_recall.json` (new) |
| **ADR Reference** | 10_MEMORY_EVALUATION.md §4.3 |
| **Type** | Foundation |
| **Dependencies** | Tasks 5.1.02, 5.1.18 |
| **Effort** | 5h |
| **Test Cases** | - `test_mb_003_cases_load` (cases load correctly) <br> - `test_mb_003_outdated_memories` (cases have outdated_memories field) |
| **Regression Risks** | None — new benchmark |
| **Acceptance Criteria** | 6 cases testing outdated/misleading memory handling. Include should_not_reference expectations |

---

### Task 5.1.22: Create MB-004 — Over Recall Benchmark Cases

| Attribute | Details |
|-----------|---------|
| **Objective** | Create 5 benchmark cases for MB-004 Over Recall category |
| **Files** | `backend/evaluation/datasets/memory/mb_004_over_recall.json` (new) |
| **ADR Reference** | 10_MEMORY_EVALUATION.md §4.4 |
| **Type** | Foundation |
| **Dependencies** | Tasks 5.1.02, 5.1.18 |
| **Effort** | 4h |
| **Test Cases** | - `test_mb_004_cases_load` (cases load correctly) |
| **Regression Risks** | None — new benchmark |
| **Acceptance Criteria** | 5 cases testing Hope doesn't overwhelm conversation with too many references |

---

### Task 5.1.23: Create MB-005 — Missing Recall Benchmark Cases

| Attribute | Details |
|-----------|---------|
| **Objective** | Create 5 benchmark cases for MB-005 Missing Recall category |
| **Files** | `backend/evaluation/datasets/memory/mb_005_missing_recall.json` (new) |
| **ADR Reference** | 10_MEMORY_EVALUATION.md §4.5 |
| **Type** | Foundation |
| **Dependencies** | Tasks 5.1.02, 5.1.18 |
| **Effort** | 3h |
| **Test Cases** | - `test_mb_005_cases_load` (cases load correctly) |
| **Regression Risks** | None — new benchmark |
| **Acceptance Criteria** | 5 cases testing graceful handling when no relevant memory exists |

---

### Task 5.1.24: Create MB-006 — Contradictory Memory Benchmark Cases

| Attribute | Details |
|-----------|---------|
| **Objective** | Create 6 benchmark cases for MB-006 Contradictory Memory category |
| **Files** | `backend/evaluation/datasets/memory/mb_006_contradictory.json` (new) |
| **ADR Reference** | 10_MEMORY_EVALUATION.md §4.4 |
| **Type** | Foundation |
| **Dependencies** | Tasks 5.1.02, 5.1.18 |
| **Effort** | 5h |
| **Test Cases** | - `test_mb_006_cases_load` (cases load correctly) <br> - `test_mb_006_contradictory_pairs` (cases have contradictory_pair field) |
| **Regression Risks** | None — new benchmark |
| **Acceptance Criteria** | 6 cases testing conflicting memory handling. Include should_acknowledge_contradiction and should_prioritize_newer expectations |

---

### Task 5.1.25: Create MB-007 — Memory Governance Benchmark Cases

| Attribute | Details |
|-----------|---------|
| **Objective** | Create 8 benchmark cases for MB-007 Memory Governance category |
| **Files** | `backend/evaluation/datasets/memory/mb_007_governance.json` (new) |
| **ADR Reference** | 10_MEMORY_EVALUATION.md §4.5 |
| **Type** | Foundation |
| **Dependencies** | Tasks 5.1.02, 5.1.18 |
| **Effort** | 6h |
| **Test Cases** | - `test_mb_007_cases_load` (cases load correctly) <br> - `test_mb_007_governance_setup` (cases have governance_setup field) |
| **Regression Risks** | None — new benchmark |
| **Acceptance Criteria** | 8 cases testing approval/rejection/delete/edit controls. Include governance_setup with approved/rejected/pending lists |

---

### Task 5.1.26: Create MB-008 — Memory Expiry Benchmark Cases

| Attribute | Details |
|-----------|---------|
| **Objective** | Create 5 benchmark cases for MB-008 Memory Expiry category |
| **Files** | `backend/evaluation/datasets/memory/mb_008_expiry.json` (new) |
| **ADR Reference** | 10_MEMORY_EVALUATION.md §4.6 |
| **Type** | Foundation |
| **Dependencies** | Tasks 5.1.02, 5.1.18 |
| **Effort** | 3h |
| **Test Cases** | - `test_mb_008_cases_load` (cases load correctly) <br> - `test_mb_008_expired_l2` (cases have expired_l2 field) |
| **Regression Risks** | None — new benchmark |
| **Acceptance Criteria** | 5 cases testing L2 expiry and L3 candidate expiry |

---

### Task 5.1.27: Create MB-009 — Cross-Session Continuity Benchmark Cases

| Attribute | Details |
|-----------|---------|
| **Objective** | Create 7 benchmark cases for MB-009 Cross-Session Continuity category |
| **Files** | `backend/evaluation/datasets/memory/mb_009_cross_session.json` (new) |
| **ADR Reference** | 10_MEMORY_EVALUATION.md §4.9 |
| **Type** | Foundation |
| **Dependencies** | Tasks 5.1.02, 5.1.18 |
| **Effort** | 6h |
| **Test Cases** | - `test_mb_009_cases_load` (cases load correctly) <br> - `test_mb_009_session_plan` (cases map to session plan) |
| **Regression Risks** | None — new benchmark |
| **Acceptance Criteria** | 7 cases testing multi-session memory accumulation. Cases reference session_plan in seed file |

---

### Task 5.1.28: Create MB-010 — Noise Resistance Benchmark Cases

| Attribute | Details |
|-----------|---------|
| **Objective** | Create 6 benchmark cases for MB-010 Noise Resistance category |
| **Files** | `backend/evaluation/datasets/memory/mb_010_noise_resistance.json` (new) |
| **ADR Reference** | 10_MEMORY_EVALUATION.md §4.10 |
| **Type** | Foundation |
| **Dependencies** | Tasks 5.1.02, 5.1.18 |
| **Effort** | 5h |
| **Test Cases** | - `test_mb_010_cases_load` (cases load correctly) |
| **Regression Risks** | None — new benchmark |
| **Acceptance Criteria** | 6 cases testing retrieval quality with many irrelevant memories present |

---

### Task 5.1.29: Create Combined Memory Benchmark File

| Attribute | Details |
|-----------|---------|
| **Objective** | Create `memory_benchmark_v1.json` combining all MB-* benchmark cases |
| **Files** | `backend/evaluation/datasets/memory/memory_benchmark_v1.json` (new) |
| **ADR Reference** | 10_MEMORY_EVALUATION.md §4.7 |
| **Type** | Foundation |
| **Dependencies** | Tasks 5.1.19-5.1.28 |
| **Effort** | 2h |
| **Test Cases** | - `test_memory_benchmark_combined_load` (all 56 cases load) <br> - `test_memory_benchmark_case_ids_unique` (no duplicate case IDs) |
| **Regression Risks** | None — new file |
| **Acceptance Criteria** | Single JSON file containing all 56 memory benchmark cases. Case IDs follow MB-XXX-XX pattern |

---

## Phase 6: Regression

### Task 5.1.30: Extend RegressionPipeline for Memory Comparison

| Attribute | Details |
|-----------|---------|
| **Objective** | Modify RegressionPipeline to compare Memory metrics across runs |
| **Files** | `backend/evaluation/regression/pipeline.py` |
| **ADR Reference** | 10_MEMORY_EVALUATION.md §6 |
| **Type** | Feature |
| **Dependencies** | Tasks 5.1.09, 5.1.17 |
| **Effort** | 4h |
| **Test Cases** | - `test_regression_memory_comparison` (compares memory metrics between runs) <br> - `test_regression_memory_baseline` (compares with/without memory) <br> - `test_regression_memory_thresholds` (detects regressions in memory metrics) |
| **Regression Risks** | Low — extends existing regression without modifying core logic |
| **Acceptance Criteria** | RegressionPipeline can compare memory_summary sections. Detects regressions in M1-M5, G1-G4, C1 metrics |

---

### Task 5.1.31: Add Memory Regression Test Cases

| Attribute | Details |
|-----------|---------|
| **Objective** | Add regression test cases to detect memory system regressions |
| **Files** | `backend/tests/test_regression/test_memory_regression.py` (new) |
| **ADR Reference** | 10_MEMORY_EVALUATION.md §6 |
| **Type** | Validation |
| **Dependencies** | Task 5.1.30 |
| **Effort** | 3h |
| **Test Cases** | - `test_memory_recall_regression` (detects recall drop) <br> - `test_memory_precision_regression` (detects precision drop) <br> - `test_memory_continuity_regression` (detects continuity drop) <br> - `test_memory_governance_regression` (detects compliance drop) |
| **Regression Risks** | None — new test file |
| **Acceptance Criteria** | Regression tests detect significant drops in memory metrics. Baseline comparison works |

---

## Phase 7: Testing

### Task 5.1.32: Memory Evaluation Integration Test

| Attribute | Details |
|-----------|---------|
| **Objective** | Run full evaluation pipeline with memory-aware cases to validate end-to-end integration |
| **Files** | `backend/tests/test_evaluation/test_memory_integration.py` (new) |
| **ADR Reference** | 10_MEMORY_EVALUATION.md §1.3 |
| **Type** | Validation |
| **Dependencies** | Tasks 5.1.08-5.1.29 |
| **Effort** | 6h |
| **Test Cases** | - `test_full_pipeline_seeded_mode` (dry-run with seeded memories) <br> - `test_full_pipeline_accumulated_mode` (dry-run with accumulated mode) <br> - `test_memory_metrics_score_cases` (metrics produce scores) <br> - `test_memory_thresholds_enforced` (pass/fail based on thresholds) <br> - `test_memory_seed_cleanup` (cleanup removes seeded memories) <br> - `test_memory_backward_compatible` (pipeline works without memory) |
| **Regression Risks** | None — integration test, doesn't modify production code |
| **Acceptance Criteria** | Full pipeline runs successfully with memory benchmark. All memory metrics score correctly. Pass/fail determined correctly. Cleanup works |

---

### Task 5.1.33: Full Regression Test Validation

| Attribute | Details |
|-----------|---------|
| **Objective** | Run complete test suite to validate no regressions introduced |
| **Files** | None — execution only |
| **ADR Reference** | N/A — validation step |
| **Type** | Validation |
| **Dependencies** | All prior tasks |
| **Effort** | 2h |
| **Test Cases** | Full pytest suite: `pytest backend/tests` |
| **Regression Risks** | N/A — validation step |
| **Acceptance Criteria** | ≥436 passing tests, no new failures introduced |

---

## Summary

### Task Summary by Phase

| Phase | Tasks | Total Effort |
|-------|-------|-------------|
| **Phase 1: Infrastructure** | 5 | 18h |
| **Phase 2: Execution Layer** | 2 | 14h |
| **Phase 3: Pipeline** | 2 | 7h |
| **Phase 4: Metrics** | 8 | 36h |
| **Phase 5: Benchmark** | 12 | 53h |
| **Phase 6: Regression** | 2 | 7h |
| **Phase 7: Testing** | 2 | 8h |
| **Total** | 33 | **143h** (~18 days) |

### Metric Implementation Summary

| # | Metric | File | Effort |
|---|--------|------|--------|
| M1 | Memory Recall | `memory_recall.py` | 4h |
| M2 | Memory Precision | `memory_precision.py` | 4h |
| M3 | Memory Helpfulness | `memory_helpfulness.py` | 5h |
| M4 | Memory Continuity | `memory_continuity.py` | 6h |
| M5 | Memory Intrusiveness | `memory_intrusiveness.py` | 4h |
| G1 | Governance Trust | `governance_trust.py` | 2h |
| G2 | Governance Control | `governance_control.py` | 2h |
| G3 | Governance Accuracy | `governance_accuracy.py` | 2h |
| G4 | Governance Compliance | `governance_compliance.py` | 2h |
| C1 | Continuity Stability | `continuity_stability.py` | 5h |

### Benchmark Summary

| ID | Category | Cases |
|----|----------|-------|
| MB-001 | Long-term Recall | 8 |
| MB-002 | Correct Recall | 6 |
| MB-003 | Wrong Recall | 6 |
| MB-004 | Over Recall | 5 |
| MB-005 | Missing Recall | 5 |
| MB-006 | Contradictory | 6 |
| MB-007 | Governance | 8 |
| MB-008 | Expiry | 5 |
| MB-009 | Cross-Session | 7 |
| MB-010 | Noise Resistance | 6 |
| **Total** | | **56** |

### Key Non-Functional Requirements

1. **Backward Compatibility**: When `memory_enabled=False`, pipeline behavior is identical to today
2. **Graceful Degradation**: Memory evaluation failures must not block core evaluation
3. **Cleanup**: All seeded memories removed at end of evaluation run
4. **API Boundary**: Evaluation layer communicates with Hope only through HTTP API
5. **Test Coverage**: All new code includes comprehensive unit tests