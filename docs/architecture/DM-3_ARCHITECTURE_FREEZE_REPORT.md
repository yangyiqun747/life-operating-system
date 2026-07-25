# DM-3 — Architecture Freeze Report

**Date:** 2026-07-19
**Reviewer:** CTO / Design Authority
**Scope:** Cross-document consistency review of Sprint 5.1.x (Memory Evaluation) and Sprint 5.2 (Memory Governance)
**Inputs:**
- [docs/architecture/08_MEMORY_SYSTEM.md](docs/architecture/08_MEMORY_SYSTEM.md) v4 — Memory System Architecture
- [docs/architecture/09_MEMORY_GOVERNANCE.md](docs/architecture/09_MEMORY_GOVERNANCE.md) v1 — Memory Governance
- [docs/architecture/10_MEMORY_EVALUATION.md](docs/architecture/10_MEMORY_EVALUATION.md) v1 — Memory Evaluation Architecture
- [SPRINT5.1_IMPLEMENTATION_REPORT.md](../implementation/SPRINT5.1_IMPLEMENTATION_REPORT.md) — Sprint 5.1 Implementation Report
- Current backend implementation (models, API, services)

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [Blocking Issues (3)](#2-blocking-issues)
3. [Required Revisions (8)](#3-required-revisions)
4. [Accepted Design Decisions (12)](#4-accepted-design-decisions)
5. [Final Architecture Decisions](#5-final-architecture-decisions)
6. [Non-Blocking Improvements (6)](#6-non-blocking-improvements)
7. [Complete Lifecycle Validation](#7-complete-lifecycle-validation)
8. [CQE Compatibility Audit](#8-cqe-compatibility-audit)
9. [Architecture Freeze Checklist](#9-architecture-freeze-checklist)

---

# 1. Executive Summary

The two architecture documents — **09_MEMORY_GOVERNANCE.md** (Sprint 5.2) and **10_MEMORY_EVALUATION.md** (Sprint 5.1.x) — are individually well-designed, thorough, and follow project conventions. However, they were written in sequence without a cross-reference pass, resulting in **3 blocking issues** and **8 required revisions** that must be resolved before either sprint proceeds to implementation.

**Verdict: Architecture Freeze DENIED — revisions required.**

The most critical finding is a **metric namespace collision**: Governance (09) defines G1/G2/G3 as Trust/Control/Accuracy, while Evaluation (10) defines G1/G2 as Governance Compliance/Continuity Stability. The two documents use the same metric IDs (G1, G2) to mean different things. This must be resolved at the architecture level before any code is written.

Additionally, there is a **critical API gap**: CQE Memory metrics require data about what memories were injected into each response, but neither document specifies the API endpoint that provides this data. Without this, M1–M4 and G1–G2 metrics cannot function.

---

# 2. Blocking Issues

## B1 — Metric Namespace Collision ★ CRITICAL

**Severity:** Blocking
**Documents affected:** 09 §8, 10 §5

### The problem

| Document | M1 | M2 | M3 | M4 | G1 | G2 | G3 |
|----------|----|----|----|----|----|----|----|
| **08** Memory System | Relevance | Accuracy | Helpfulness | Continuity ★ | — | — | — |
| **09** Governance | Relevance | Accuracy | Helpfulness | Continuity ★ | **Trust ★** | **Control** | **Accuracy** |
| **10** Evaluation | **Recall** | **Precision** | Helpfulness | **Intrusiveness** | **Gov. Compliance** | **Continuity Stability** | — |

**Three naming conflicts in a single matrix:**

1. **M1 renamed:** "Relevance" (08/09) → "Recall" (10). Different concept — relevance is about contextual fit, recall is about retrieval completeness.
2. **M2 renamed:** "Accuracy" (08/09) → "Precision" (10). Different concept — accuracy is about content correctness, precision is about noise ratio.
3. **M4 completely redefined:** "Continuity" (08/09, 0–4 rubric, **decisive metric**) → "Intrusiveness" (10, 0–1 scale, inverted). This is the most severe break — M4 is the Sprint 5.1 decisive metric. Renaming it severs the metric lineage from the implementation.
4. **G1 redefined:** "Trust ★" (09, decisive) → "Governance Compliance" (10, rule-based). 09's G1 is a holistic 0–4 trust assessment; 10's G1 is a binary compliance check.
5. **G2 redefined:** "Control" (09) → "Continuity Stability" (10). Completely different concepts.
6. **09's G3 (Governance Accuracy) missing from 10.** No corresponding evaluation metric for maintenance suggestion quality.

### Required resolution

**Option A (Recommended): Full Rename — Separate M and G namespaces clearly**

| ID | Name | What It Measures | Scale | Origin Doc |
|----|------|------------------|-------|------------|
| **M1** | Memory Recall | Are expected memories retrieved? | 0.0–1.0 | 10 §5.2 |
| **M2** | Memory Precision | Are retrieved memories relevant? | 0.0–1.0 | 10 §5.3 |
| **M3** | Memory Helpfulness | Does Memory improve response quality? | 0.0–4.0 | 08 §7.3 / 10 §5.4 |
| **M4** | Memory Continuity ★ | Does Hope show long-term companionship? | 0.0–4.0 | 08 §7.3 / 09 §8.1 |
| **M5** | Memory Intrusiveness | Does Memory harm the conversation? | 0.0–1.0 | 10 §5.5 (was M4) |
| **G1** | Governance Trust ★ | Do users trust the Memory system? | 0.0–4.0 | 09 §8.2 |
| **G2** | Governance Control | Can users effectively manage Memory? | 0.0–4.0 | 09 §8.3 |
| **G3** | Governance Accuracy | Are maintenance suggestions correct? | 0.0–4.0 | 09 §8.4 |
| **G4** | Governance Compliance | Are governance rules enforced? | 0.0–1.0 | 10 §5.6 (was G1) |
| **C1** | Continuity Stability | Is cross-session understanding coherent? | 0.0–4.0 | 10 §5.7 (was G2) |

Key changes:
- 09's M1–M4 preserved (same names, scales, and thresholds as the implementation)
- 10's "Intrusiveness" becomes **M5** (new metric, not replacing M4)
- 09's G1–G3 preserved with their original definitions
- 10's "Governance Compliance" becomes **G4** (technical enforcement check)
- 10's "Continuity Stability" becomes **C1** (new prefix for continuity-specific metrics)

This gives a clean 10-metric system: M1–M5 (Memory quality), G1–G4 (Governance quality), C1 (Continuity quality).

**Option B: Minimal Fix — Rename only the conflicts**

Keep 10's metric set as-is but rename to avoid collision with 09:
- 10's M1 → keep as M1 (Recall) — amend 09 to reference "M1 Recall"
- 10's M2 → keep as M2 (Precision) — amend 09 to reference "M2 Precision"
- 10's M4 → rename to **M5 Intrusiveness** (do NOT replace M4 Continuity)
- 10's G1 → rename to **G4 Governance Compliance**
- 10's G2 → rename to **C1 Continuity Stability**
- Add 09's G3 (Governance Accuracy) to 10 as **G3**

**CTO Decision:** Select one option. Recommend Option A for clarity and forward compatibility.

### Impact if not resolved

Implementation teams will implement different metrics under the same names. CQE reports will be incomparable across sprints. The M4 decisive metric from Sprint 5.1 will appear to "disappear" from the evaluation pipeline.

---

## B2 — Memory Context API Gap ★ CRITICAL

**Severity:** Blocking
**Documents affected:** 10 §1.5, §3.2, §5.2–§5.7; 09 §5.2

### The problem

CQE Memory metrics (M1 Recall, M2 Precision, G4 Compliance) all require knowing **which memories were injected into each response**. The metric algorithms in 10 §5.2–§5.7 read from:

```python
result.memory_context.get("l3_injected", [])
result.memory_context.get("l2_injected", [])
```

But **no API endpoint exists** that returns this data. The current `POST /conversation/message` response only returns:

```json
{
  "session_id": "...",
  "message_id": "...",
  "reply": "...",
  "state": "...",
  "strategy": "..."
}
```

10 Appendix B acknowledges this as an **open question**:
> "Decision needed: Extend `POST /conversation/message` response to include `memory_context` when `memory_enabled=True`? Or add a separate debug endpoint `GET /conversation/memory-context/{session_id}`?"

This question must be **decided and specified** before architecture freeze.

### Required resolution

Define the Memory Context API. Two approaches:

**Approach A (Recommended): Extend Message Response**

Add an optional `memory_context` field to `POST /conversation/message` response:

```json
{
  "session_id": "...",
  "message_id": "...",
  "reply": "...",
  "state": "...",
  "strategy": "...",
  "memory_context": {                          // NEW — null when memory disabled
    "l3_injected": [
      {
        "memory_id": "mem-001",
        "content": "用户持续担心让父母失望...",
        "memory_type": "concern",
        "score": 0.87
      }
    ],
    "l2_injected": [...],
    "l1_context": ["用户今天参加了面试", "..."],
    "previous_summary": "上次对话讨论了..." or null,
    "total_tokens_used": 420
  }
}
```

Pros: One less API call. Data available inline. Works for isolated, persistent, and sequential modes.
Cons: Increases response payload when memory is enabled. Requires backend modification.

**Approach B: Separate Debug Endpoint**

Add `GET /api/v1/conversation/{session_id}/memory-context` — returns the memory context for the most recent message in a session. CQE calls this after each message.

Pros: Doesn't change existing response format. Clear separation of concerns.
Cons: Extra API call per message (doubles CQE→Backend traffic). Requires session_id tracking per evaluation case.

**CTO Decision:** Recommend Approach A. The `memory_context` field is optional and null by default. When `memory_enabled=False`, nothing changes.

### Specification to add to 09 or 10

Regardless of approach, the following must be specified:
1. The exact JSON schema of `memory_context` (shared between API response, `EvaluationResult.memory_context`, and `memory_retrieval_log`)
2. The field names (align 09's `injected_l3`/`injected_l2` with 10's `l3_injected`/`l2_injected`)
3. Whether `memory_context` is opt-in (via query param or header) or always-on when Memory is active
4. The `memory_context` schema in the CQE→Backend contract appendix

### Impact if not resolved

CQE cannot score M1, M2, M4, M5, G4, or C1 metrics. The entire Memory Evaluation architecture (10) is non-functional without this API.

---

## B3 — Seed API Insufficient for Evaluation Needs

**Severity:** Blocking
**Documents affected:** 10 §3.1, §3.4; 09 §7.2.1

### The problem

10 §3.1 states the SEED phase calls `POST /api/v1/memory` to seed memories. 09 §7.2.1 specifies `POST /api/v1/memory` as the **user manual creation** endpoint:

```json
{
  "user_id": "uuid",
  "content": "...",
  "memory_type": "growth",
  "memory_tier": "core",
  "source_text": "...",        // optional
  "importance": 0.5,           // optional
  "source_context": "..."      // optional
}
```

This endpoint does **not** accept:
- `id` — the seeder needs stable, pre-defined IDs (e.g., `mem-001`) for cross-referencing in `memory_expectations`
- `status` — the seeder needs to create memories as `active` with `user_approved=true` (to simulate confirmed memories)
- `source_session_ids` — the seeder needs to set realistic source information
- `confidence` — the seeder needs to set AI confidence levels
- `tags` — the MemorySeedFile format includes tags
- `created_at` — the seeder needs to backdate memories (to simulate recency)

The user-facing API rightfully restricts these fields. The evaluation seeder needs a **system-level seeding endpoint** or an **internal API** that bypasses user-facing validation.

### Required resolution

**Option A (Recommended): Separate system-level seed endpoint**

Add `POST /api/v1/memory/system/seed` (or `POST /api/v1/eval/memory/seed`) that accepts the full memory model:

```json
{
  "user_id": "eval-user-xiaoming-001",
  "memories": [
    {
      "id": "mem-001",
      "memory_type": "identity",
      "memory_tier": "core",
      "content": "用户描述自己为...",
      "source_text": "...",
      "importance": 0.75,
      "confidence": 0.85,
      "status": "active",
      "user_approved": true,
      "source_session_ids": ["seed-session-1"],
      "source_tier": "conversation",
      "source_context": "...",
      "tags": ["identity", "planning"],
      "created_at": "2026-07-01T00:00:00Z"
    }
  ]
}
```

This endpoint is:
- Only available when `settings.ENABLE_EVAL_API=true` (disabled in production)
- Rate-limited and user_id-prefixed (`eval-user-*`)
- Documented as internal/testing only

**Option B: Extend POST /memory with a system mode**

Add `?mode=system` query parameter to `POST /api/v1/memory` that accepts the full field set. Requires header-based auth or settings flag.

**CTO Decision:** Recommend Option A. Clean separation. No risk of production exposure.

### Impact if not resolved

The SEED phase cannot create realistic Memory datasets. Evaluation must either use mock backends (bypassing real API testing) or hack around the API limitations.

---

# 3. Required Revisions

## R1 — Candidate Status Naming: `pending_review` vs `pending`

**Documents affected:** 09 §2.2, §3.2.1; 08 §4.3; `backend/db/models/memory_candidate.py`

**Issue:** 09 uses `pending_review` as the candidate status. 08 §4.3 and the implementation use `pending`.

**Required:** Unify to a single value. Recommend `pending_review` (more descriptive, used in 09 which is the governance authority). Update 08 §4.3 and `memory_candidate.py` to use `pending_review`. This is a migration change — the existing `003_memory_system.py` migration must be amended or a new migration added in Sprint 5.2.

**Resolution:** Use `pending_review` across all documents and code.
- [ ] Update 08 §4.3 — change `pending` to `pending_review` in candidate status enum
- [ ] Update `backend/db/models/memory_candidate.py` — change `server_default="pending"` to `server_default="pending_review"`
- [ ] Add migration `004_memory_governance.py` — `ALTER TABLE memory_candidates ALTER COLUMN status SET DEFAULT 'pending_review'`
- [ ] 10 §4.5 (MB-007) already uses `pending` — update to `pending_review`

---

## R2 — `pending_review` as Memory Status vs Candidate Status

**Documents affected:** 09 §2.2; 08 §4.1

**Issue:** 09 §2.2 introduces `pending_review` as a new **memory** status (alongside active, expired, archived, superseded, rejected). But the existing flow (08 §3.2, implementation) creates L3 candidates in `memory_candidates` table first, then creates a memory only after user approval.

09's state machine diagram implies a memory is created with `pending_review` status, then transitions to `active` on approval. This contradicts the two-table approach (candidates → memories) already implemented in Sprint 5.1.

**Analysis:** The most coherent interpretation is:
- `memory_candidates.status = 'pending_review'` — candidate exists, awaiting user decision
- `memories.status = 'active'` — memory only exists after approval
- `pending_review` is NOT a valid `memories.status` value (memories are only created after approval)

But 09 §2.2's state machine diagram places `pending_review` inside the memories status state machine.

**Required:** Clarify in 09 §2.2 that:
1. `pending_review` is a **candidate** status, not a memory status
2. The state machine diagram in §2.2 should show candidate flow separately from memory flow
3. The memory status enum remains: `active`, `expired`, `archived`, `superseded`, `rejected` (plus `deleted_at` for soft delete)

Or, alternatively, decide to collapse the candidate/memory distinction and use a single table with status `pending_review` → `active` — but this would be a significant refactor of Sprint 5.1.

**Recommendation:** Keep the two-table approach. Clarify 09 §2.2 to show candidate state machine separately from memory state machine.

---

## R3 — Scoring Scale Inconsistency

**Documents affected:** 08 §7.3; 09 §8.2–§8.4; 10 §5.2–§5.7

**Issue:** 08 and 09 define M-metrics and G-metrics on a **0–4 rubric scale** (matching SNEAR). 10 uses:
- M1, M2: **0.0–1.0** (binary-style)
- M3, G2 (C1): **0.0–4.0** (rubric)
- M4 (M5): **0.0–1.0** inverted
- G1 (G4): **0.0–1.0**

**Required:** Decide on a unified scale approach. Two options:

**Option A: All Memory metrics use 0.0–4.0 (consistent with SNEAR and 08/09)**
- Convert M1/M2 from 0–1 to 0–4 by multiplying by 4
- Keep M3 at 0–4 (already consistent)
- Convert M5 from inverted 0–1 to 0–4 (invert and scale)
- Keep G1–G3 at 0–4 (already consistent)
- Convert G4 from 0–1 to 0–4

**Option B: Allow mixed scales (10's approach)**
- M1, M2, G4 are 0–1 (precision/recall style — natural fit)
- M3, G1, G2, G3, C1 are 0–4 (rubric style — natural fit)
- M5 is 0–1 inverted (intrusiveness — natural fit)

**Recommendation:** Option B (mixed scales). The evaluation runner already supports `MetricScore` with arbitrary score ranges. Standardizing on one scale would force unnatural mappings (a precision score doesn't naturally map to a 0–4 rubric). The key requirement is that **thresholds are clearly documented per metric**.

**Action:** Add a "Scoring Scale" column to the metric tables in both 09 and 10. Make it explicit which metrics use which scale.

---

## R4 — Memory Profile `baseline` Value Conflict

**Documents affected:** 10 §2.1

**Issue:** 10 §2.1 defines `memory_profile` with values:
- `"baseline"`: No Memory. Used for A/B comparison.
- `"minimal"`: Small seed set
- `"balanced"`: Medium seed (default)
- `"saturated"`: Large seed

But `memory_profile="baseline"` with `memory_enabled=True` is contradictory — you can't have Memory enabled with "No Memory" profile. The validation in §2.3 doesn't catch this.

**Required:** Either:
1. Remove `"baseline"` from `memory_profile` — use `memory_enabled=False` for baseline runs instead
2. Or rename `"baseline"` → `"empty"` and make it a valid profile that seeds zero memories (for testing retrieval with empty DB)

**Recommendation:** Remove `"baseline"` from `memory_profile` enum. The baseline is `memory_enabled=False`. Add validation: if `memory_profile="baseline"`, require `memory_enabled=False`.

---

## R5 — Extraction Completion Detection (Accumulated Mode)

**Documents affected:** 10 §3.2, §3.4

**Issue:** 10 §3.2 specifies `close_session_wait_ms = 5000` (5 seconds) after session close before starting the next session in sequential mode. However:
1. Extraction uses LLM calls — 5 seconds may not be enough
2. No verification mechanism — the next session may start before extraction completes
3. Incomplete extraction means Session Summary from Session N-1 won't be available to Session N

**Required:** Add polling mechanism to 10 §3.2:
- After `POST /session/{id}/close`, poll `GET /api/v1/memory/candidates?user_id=X&status=pending_review` until expected candidates appear or timeout
- Or: Add a sync extraction flag to the close endpoint (`?wait=true`) that blocks until extraction completes
- Or: Specify `close_session_wait_ms` as configurable with a default of 15000ms (not 5000ms) and document the risk

**Recommendation:** Use polling with exponential backoff (1s, 2s, 4s, 8s → max 30s timeout). Add to MemoryExecutorConfig.

---

## R6 — Retrieval Log Data Retention Alignment

**Documents affected:** 09 §5.2; 10 (not addressed)

**Issue:** 09 §5.2 specifies retrieval logs are retained for 90 days. 10's evaluation pipeline doesn't reference retrieval logs at all, yet G1 (Governance Trust) metrics could benefit from them for audit trail verification.

**Required:** Add to 10 §5.6 (G4 Governance Compliance) a note that retrieval log data can be cross-referenced for compliance verification when available. Not blocking — just document the relationship.

---

## R7 — 09's Memory Status State Machine Needs Clarification

**Documents affected:** 09 §2.2; 08 §4.1

**Issue:** 09 §2.2 adds `pending_review` to the memory status state machine. But as noted in R2, this should be a candidate status. Additionally:

1. The state machine shows `superseded` → (via `previous_version_id`) → pointing to "新版本" (new version), but `previous_version_id` points to the OLD version, not the new one. The arrow direction is reversed.
2. The state machine shows `expired` → (用户确认仍相关) → `active`, but 08/implementation treats `expired` as a terminal-ish state with reduced retrieval weight, not a state that auto-returns to `active`.

**Required:** Fix the state machine diagram in 09 §2.2:
1. Remove `pending_review` from the memory state machine (it's a candidate state)
2. Fix the `previous_version_id` arrow — new version's `previous_version_id` points to old version (superseded), not the reverse
3. Clarify `expired` → `active` transition: is it user-triggered ("mark as still relevant") or system-detected?

---

## R8 — File Count Mismatches in 10 §7.3

**Documents affected:** 10 §7.3

**Issue:** 10 §7.3 lists:
- "New Files (16)" — but the table enumerates 22 files
- "Modified Files (5)" — but the table enumerates 7 files

**Required:** Update the count headers to "New Files (22)" and "Modified Files (7)".

---

# 4. Accepted Design Decisions

The following design decisions are reviewed and **APPROVED** as-is:

| # | Decision | Location | Rationale |
|---|----------|----------|-----------|
| **A1** | HTTP-only communication between CQE and Backend | 10 §1.5 | Correct — CQE is an external evaluator. No import coupling. |
| **A2** | `memory_enabled=False` = zero change (backward compatibility) | 10 §3.3 | Correct — all new fields have safe defaults. Validated against current implementation. |
| **A3** | Three evaluation modes (disabled/seeded/accumulated) | 10 §1.4 | Correct — covers baseline, retrieval testing, and full pipeline. |
| **A4** | Three session modes (isolated/persistent/sequential) | 10 §3.2 | Correct — maps to different evaluation questions. Validated against executor design. |
| **A5** | Rule-based Memory metrics first, LLM Judge later | 10 §5.3, §5.7 | Correct — deterministic, fast, debuggable. LLM Judge compatibility designed in. |
| **A6** | `memory_expectations` on BenchmarkCase (not separate file) | 10 §4.7, Appendix A.4 | Correct — one file, no sync issues. `None` for non-memory cases = backward compatible. |
| **A7** | User-owned data, consent-first principle | 09 §1.2 | Correct — aligns with AI Constitution. |
| **A8** | L2 Temporary auto-managed, L3 Core user-confirmed | 09 §1.2, §2.1 | Correct — validated against 08's three-tier architecture. |
| **A9** | Edit = new version (version chain via `previous_version_id`) | 09 §4.3 | Correct — preserves growth trajectory. Aligns with Growth Memory purpose. |
| **A10** | Soft delete with 30-day recovery window | 09 §2.2 | Correct — reversible operations principle. Already implemented in Sprint 5.1. |
| **A11** | 7 maintenance tasks with Cron + background tasks | 09 §6.1 | Correct — appropriate for V1. Celery upgrade path documented. |
| **A12** | 19 API endpoints for governance | 09 §7.3 | Correct — RESTful, user_id-filtered, paginated. Aligns with existing API patterns. |

---

# 5. Final Architecture Decisions

These decisions resolve the blocking issues and required revisions:

## D1: Unified Metric Taxonomy

**Decision:** All Memory and Governance metrics use the following unified taxonomy:

| ID | Name | Scale | Threshold | Origin | Category |
|----|------|-------|-----------|--------|----------|
| **M1** | Memory Recall | 0.0–1.0 | ≥ 0.70 | 10 §5.2 | quality |
| **M2** | Memory Precision | 0.0–1.0 | ≥ 0.65 | 10 §5.3 | quality |
| **M3** | Memory Helpfulness | 0.0–4.0 | ≥ 2.5 | 08 §7.3 | quality |
| **M4** | Memory Continuity ★ | 0.0–4.0 | ≥ 2.5 (5.1) / ≥ 3.0 (5.2) | 08 §7.3 | quality |
| **M5** | Memory Intrusiveness | 0.0–1.0 | ≥ 0.70 | 10 §5.5 | quality |
| **G1** | Governance Trust ★ | 0.0–4.0 | ≥ 3.0 | 09 §8.2 | quality |
| **G2** | Governance Control | 0.0–4.0 | ≥ 3.0 | 09 §8.3 | quality |
| **G3** | Governance Accuracy | 0.0–4.0 | ≥ 2.5 | 09 §8.4 | quality |
| **G4** | Governance Compliance | 0.0–1.0 | ≥ 0.85 | 10 §5.6 | diagnostic |
| **C1** | Continuity Stability | 0.0–4.0 | ≥ 2.5 | 10 §5.7 | quality |

**Rationale:**
- M1–M4 preserved from 08/09 (matches Sprint 5.1 implementation)
- M5 is new (was 10's M4 Intrusiveness)
- G1–G3 preserved from 09 (governance quality)
- G4 is new (was 10's G1 — technical enforcement check)
- C1 is new (was 10's G2 — continuity is a distinct concern)
- ★ = decisive metric for that sprint

**Documents to update:**
- 09 §8: Update metric table to use this taxonomy
- 10 §5: Rename all metric classes and files to match

## D2: Memory Context API Specification

**Decision:** Extend `POST /conversation/message` response with optional `memory_context` field.

**Schema:**
```json
{
  "memory_context": null | {
    "l3_injected": [
      {
        "memory_id": "string",
        "content": "string",
        "memory_type": "string",
        "memory_tier": "core",
        "score": "float",
        "importance": "float"
      }
    ],
    "l2_injected": [...],
    "l1_context": ["string"],
    "previous_summary": "string" | null,
    "total_tokens_used": "int"
  }
}
```

**Behavior:**
- `null` when Memory is disabled (default)
- Populated when `memory_enabled=True` in backend config
- CQE reads this from the API response and stores in `EvaluationResult.memory_context`
- Field names (`l3_injected`, `l2_injected`) standardized across API response, EvaluationResult, memory_retrieval_log, and MemorySeed expectation formats

**Documents to update:**
- 09 §5.2: Align `memory_retrieval_log` JSONB field names (`retrieved_l3` → `l3_injected`, `injected_l3` → `l3_injected`, etc.)
- 10 §3.2: Update `EvaluationResult.memory_context` schema to match
- 10 Appendix B: Remove open question #1 (decided)

## D3: System Seed API

**Decision:** Add `POST /api/v1/eval/memory/seed` as a system-level seeding endpoint.

This endpoint is:
- Only available when `settings.ENABLE_EVAL_API=true`
- Only accepts `user_id` values matching `eval-user-*` pattern
- Accepts full memory model fields (id, status, created_at, etc.)
- Returns `MemorySeedResult`
- Requires `X-Eval-API-Key` header for access

**Documents to update:**
- 09 §7: Add eval API section (or create new appendix)
- 10 §3.1: Update SEED phase to reference this endpoint instead of `POST /api/v1/memory`

## D4: Candidate Status Unification

**Decision:** `pending_review` is the canonical candidate status (replaces `pending`).

**Documents to update:**
- 08 §4.3: `pending` → `pending_review`
- `backend/db/models/memory_candidate.py`: server_default → `"pending_review"`
- Migration: `004_memory_governance.py` updates existing data

## D5: `pending_review` Not a Memory Status

**Decision:** `pending_review` belongs to `memory_candidates.status`, NOT `memories.status`. The memory status enum remains: `active`, `expired`, `archived`, `superseded`, `rejected`.

**Document to update:** 09 §2.2 state machine diagram — show candidate flow separately.

---

# 6. Non-Blocking Improvements

These are quality improvements that don't block the freeze but should be addressed before or during implementation:

| # | Issue | Recommendation |
|---|-------|----------------|
| **N1** | 10's `memory_summary` doesn't include session summary data | Add `session_summaries` array to `memory_summary.sessions` in report schema |
| **N2** | 09's G3 (Governance Accuracy) has no metric in 10 | Add G3 metric to 10 §5 (or explicitly defer to Sprint 5.3 with rationale) |
| **N3** | 10 §3.4 seed cleanup uses `DELETE /memory/export/{user_id}/all` — but this deletes ALL user data including non-seeded | Clarify that eval users are dedicated (`eval-user-*`) so this is safe by construction |
| **N4** | 09 Appendix B lists 5 open questions — should be resolved or promoted to decisions in the freeze | CTO to review and resolve each open question |
| **N5** | 10 §2.1 `memory_backend` field has `"mock"` value for testing only — should be gated by environment check | Add validation: `memory_backend="mock"` only valid when `settings.TESTING=True` |
| **N6** | Neither document explicitly maps `memory_retrieval_log` fields to CQE metric inputs | Add a cross-reference table in 10 §5 showing which metrics read from which API/log sources |

---

# 7. Complete Lifecycle Validation

## 7.1 Seeded Mode Lifecycle

```
Phase 0: PRE-RUN
  ├── CQE loads MemorySeedFile from memory_seed_path
  ├── Resolves profile → gets list of L3 + L2 memory IDs to seed
  └── Health check: GET /api/v1/health → backend must be running

Phase 1: SEED
  ├── For each seed entry:
  │   └── POST /api/v1/eval/memory/seed  ← D3 (new endpoint)
  ├── Verify: GET /api/v1/memory?user_id=eval-user-xxx
  └── Return MemorySeedResult {l3_seeded, l2_seeded, errors}

Phase 2: EXECUTE (isolated mode)
  ├── For each case:
  │   ├── POST /conversation/session  → session_id
  │   ├── POST /conversation/message  → response + memory_context  ← D2
  │   └── Store EvaluationResult with memory_context
  └── Sessions discarded (no close)

Phase 3: EVALUATE
  ├── M1 Recall: memory_context.l3_injected vs memory_expectations.expected_retrieved_l3
  ├── M2 Precision: memory_context vs memory_expectations.should_not_retrieve
  ├── M3 Helpfulness: response text heuristic analysis
  ├── M5 Intrusiveness: response text + injection density
  └── G4 Compliance: governance_setup vs actual injection

Phase 4: REPORT
  └── summary.json with memory_summary section

Phase 5: CLEANUP
  └── DELETE /api/v1/eval/memory/seed/{user_id}  (clears all seeded data)
```

**Validation: ✅ Lifecycle complete for seeded mode** (with D2, D3 resolved)

## 7.2 Accumulated Mode Lifecycle

```
Phase 0: PRE-RUN
  └── Same as seeded mode

Phase 1: SEED
  └── Same as seeded mode

Phase 2: EXECUTE (sequential mode)
  ├── For each session_step in session_plan:
  │   ├── POST /conversation/session  → session_id
  │   ├── For each case in session_step:
  │   │   ├── POST /conversation/message  → response + memory_context
  │   │   └── Store EvaluationResult
  │   ├── POST /conversation/session/{session_id}/close
  │   ├── POLL: GET /api/v1/memory/candidates?user_id=X&status=pending_review  ← R5
  │   │   └── Wait until expected candidates appear or timeout
  │   └── Record extraction_result in session_metadata
  └── All sessions complete

Phase 3: EVALUATE
  ├── M1–M5 + G4 metrics (same as seeded mode)
  ├── PLUS: G1 Trust (source traceability from seeded memories)
  ├── PLUS: G2 Control (governance operations from MB-007 cases)
  ├── PLUS: G3 Accuracy (maintenance suggestion quality from extraction results)
  └── PLUS: C1 Stability (cross-session coherence analysis)

Phase 4: REPORT
  └── summary.json with full memory_summary + session extraction results

Phase 5: CLEANUP
  └── Same as seeded mode
```

**Validation: ⚠️ Lifecycle complete** but depends on:
- D2 (Memory Context API) — for M1/M2/G4 scoring
- D3 (System Seed API) — for seeding
- R5 (Extraction polling) — for sequential session coordination

## 7.3 Governance Lifecycle (Sprint 5.2)

```
Session End
  └── POST /session/{id}/close
      ├── Session Summary → session_summaries
      ├── L2 Extraction → memories (tier=temporary, auto-stored)
      └── L3 Extraction → memory_candidates (status=pending_review)

User Opens Memory Panel
  ├── GET /memory/candidates?status=pending_review
  └── Display pending candidates with source traceability

User Acts on Candidate
  ├── POST /memory/candidates/{id}/approve
  │   └── Candidate → Memory (status=active, user_approved=true)
  │   └── Change log recorded
  ├── POST /memory/candidates/{id}/approve + edited_content
  │   └── Memory created with user_edited=true
  │   └── Change log records user_edited
  └── POST /memory/candidates/{id}/reject
      └── Candidate status → rejected

User Manages Active Memory
  ├── PUT /memory/{id} → new version (old → superseded)
  ├── DELETE /memory/{id} → soft delete (deleted_at set)
  ├── POST /memory/{id}/restore → clear deleted_at
  ├── POST /memory/{id}/archive → status → archived
  └── POST /memory/{id}/unarchive → status → active

Automatic Maintenance (Cron/Background)
  ├── L2 expiry: expires_at < NOW() → status = expired
  ├── Candidate expiry: 7 days → status = expired
  ├── L3 expiry detection: LLM check → suggestion list
  ├── Merge detection: Jaccard > 0.5 → suggestion list
  ├── Importance decay: 5%/month for unused > 60 days
  ├── Soft delete cleanup: deleted_at > 30 days → hard delete
  └── Retrieval log cleanup: > 90 days → delete

Retrieval Audit (per message)
  ├── Before response: MemoryManagerAgent.retrieve()
  ├── After response: Write memory_retrieval_log
  └── User feedback: POST /memory/retrieval-logs/{id}/feedback
```

**Validation: ✅ Governance lifecycle complete** — all states, transitions, and API endpoints specified.

---

# 8. CQE Compatibility Audit

## 8.1 Backward Compatibility: `memory_enabled=False`

| Component | Behavior when `memory_enabled=False` | Verdict |
|-----------|--------------------------------------|---------|
| `RunnerConfig` | All 10 new fields at defaults. `__post_init__` skips memory validation. | ✅ Compatible |
| `EvaluationPipeline` | SEED phase skipped (noop). LOAD→EXECUTE→EVALUATE→REPORT unchanged. | ✅ Compatible |
| `EvaluationExecutor` | `memory_config=None`. Fresh session per case. No session persistence. | ✅ Compatible |
| `EvaluationResult` | `memory_context=None`, `session_metadata=None`. JSON serialization unchanged. | ✅ Compatible |
| `RunReport` | `memory_summary` field not present (null). Existing report consumers unaffected. | ✅ Compatible |
| Metric registry | Memory metrics not loaded (`ImportError` caught, silently skipped). | ✅ Compatible |
| `BenchmarkCase` | `memory_expectations=None`. Existing benchmark files load without modification. | ✅ Compatible |
| Regression pipeline | Gate 6 skipped. Existing 5 gates unchanged. | ✅ Compatible |
| CLI | `--memory-*` flags optional. Omitted → `memory_enabled=False`. | ✅ Compatible |

**Verdict: ✅ Backward compatibility guarantee is valid.** No existing evaluation behavior is altered.

## 8.2 Regression Pipeline Compatibility

| Component | Change | Impact |
|-----------|--------|--------|
| Gate 1–5 | Unchanged | ✅ |
| Gate 6 (new) | SOFT gate — WARNING only, never REJECT | ✅ Non-breaking |
| `MemorySeedDelta` | New frozen dataclass | ✅ Additive |
| `MemoryMetricDelta` | New frozen dataclass | ✅ Additive |
| `MemoryRegressionSummary` | New frozen dataclass | ✅ Additive |
| `ComparisonMode` | 2 new enum values | ✅ Additive |
| `failures.json` | 8 new failure types | ✅ Additive |

**Verdict: ✅ Regression pipeline remains backward compatible.** All additions are additive.

## 8.3 Existing CQE Metric Compatibility

| Existing Metric | Affected by Memory Evaluation? | Details |
|-----------------|-------------------------------|---------|
| SNEAR — Specificity | No | Memory doesn't change how specificity is scored |
| SNEAR — Non-Template | No | Same scoring logic |
| SNEAR — Exploration | No | Same scoring logic |
| SNEAR — Earned Acknowledgment | No | Same scoring logic |
| SNEAR — Role Balance | No | Same scoring logic |
| State Accuracy (diagnostic) | No | Same scoring logic |
| Strategy Accuracy (diagnostic) | No | Same scoring logic |

**Verdict: ✅ Existing metrics unaffected.** Memory metrics are additive, not replacements.

---

# 9. Architecture Freeze Checklist

## Pre-Freeze Requirements

| # | Requirement | Status | Owner |
|---|-------------|--------|-------|
| 1 | Resolve B1: Unified metric taxonomy (D1) | ❌ REQUIRED | CTO |
| 2 | Resolve B2: Memory Context API specification (D2) | ❌ REQUIRED | CTO |
| 3 | Resolve B3: System Seed API specification (D3) | ❌ REQUIRED | CTO |
| 4 | Resolve R1: `pending_review` vs `pending` (D4) | ❌ REQUIRED | CTO |
| 5 | Resolve R2: `pending_review` not in memories.status (D5) | ❌ REQUIRED | CTO |
| 6 | Resolve R3: Scoring scale documentation | ❌ REQUIRED | CTO |
| 7 | Resolve R4: Remove `baseline` from memory_profile | ❌ REQUIRED | CTO |
| 8 | Resolve R5: Extraction polling mechanism | ❌ REQUIRED | CTO |
| 9 | Resolve R6: Retrieval log cross-reference | ❌ OPTIONAL | — |
| 10 | Resolve R7: State machine diagram fixes | ❌ REQUIRED | CTO |
| 11 | Resolve R8: File count corrections | ❌ REQUIRED | — |
| 12 | Update 09 §8 metric table → D1 taxonomy | ❌ REQUIRED | — |
| 13 | Update 10 §5 metric classes → D1 taxonomy | ❌ REQUIRED | — |
| 14 | Update 09 §5.2 field names → D2 schema | ❌ REQUIRED | — |
| 15 | Update 10 §3.1 → D3 endpoint | ❌ REQUIRED | — |
| 16 | Add D2 API schema to 09 or 10 appendix | ❌ REQUIRED | — |
| 17 | Add D3 API schema to 09 or 10 appendix | ❌ REQUIRED | — |
| 18 | CTO review of 09 Appendix B open questions | ❌ OPTIONAL | CTO |

## Post-Freeze (after documents updated)

| # | Verification | Status |
|---|-------------|--------|
| 1 | All metric IDs consistent across 08, 09, and 10 | ☐ |
| 2 | All API endpoints in 09 §7 exist in 10's SEED/EXECUTE flows | ☐ |
| 3 | All field names consistent (l3_injected vs injected_l3 vs retrieved_l3) | ☐ |
| 4 | Candidate status = `pending_review` in all three docs | ☐ |
| 5 | Memory status enum = active/expired/archived/superseded/rejected in all three docs | ☐ |
| 6 | Scoring scales documented per metric | ☐ |
| 7 | Memory Context API schema in 09 or 10 appendix | ☐ |
| 8 | System Seed API schema in 09 or 10 appendix | ☐ |
| 9 | Extraction polling mechanism specified in 10 §3.2 | ☐ |
| 10 | File counts in 10 §7.3 match actual enumeration | ☐ |

---

# Appendix A: Document Revision Requirements Summary

## 09_MEMORY_GOVERNANCE.md — Required Changes

| Section | Change |
|---------|--------|
| §2.2 | Remove `pending_review` from memory state machine. Add separate candidate state machine. Fix `previous_version_id` arrow direction. |
| §2.2 | Status table: clarify `pending_review` is candidate status, not memory status |
| §5.2 | Align `memory_retrieval_log` JSONB field names: `retrieved_l3` → `l3_retrieved`, `injected_l3` → `l3_injected`, `injected_l2` → `l2_injected`, `l1_context_used` → `l1_context` |
| §7 | Add eval API section: `POST /api/v1/eval/memory/seed`, `DELETE /api/v1/eval/memory/seed/{user_id}` |
| §8.1 | Update metric table to D1 taxonomy (add M5, G4, C1; rename G1–G3) |
| §8.5 | Update Quality Gate table to D1 taxonomy |
| Appendix | Add Memory Context API response schema |

## 10_MEMORY_EVALUATION.md — Required Changes

| Section | Change |
|---------|--------|
| §2.1 | Remove `"baseline"` from `memory_profile` enum values |
| §2.1 | Update `memory_metrics` docstring to reference D1 names |
| §3.1 | Update SEED phase: `POST /api/v1/memory` → `POST /api/v1/eval/memory/seed` |
| §3.2 | Add extraction polling mechanism (R5) |
| §3.2 | Update `EvaluationResult.memory_context` schema to D2 spec |
| §3.2 | Update `close_session_wait_ms` default to 15000 |
| §5.1 | Update metric table to D1 taxonomy |
| §5.2 | Rename metric class: `MemoryRecallMetric` (M1) — unchanged |
| §5.3 | Rename metric class: `MemoryPrecisionMetric` (M2) — unchanged |
| §5.4 | Rename metric class: `MemoryHelpfulnessMetric` (M3) — unchanged |
| §5.5 | Rename section and class: M4 → M5 `MemoryIntrusivenessMetric` |
| §5.6 | Rename section and class: G1 → G4 `GovernanceComplianceMetric` |
| §5.7 | Rename section and class: G2 → C1 `ContinuityStabilityMetric` |
| §5.8 | Update metric registration to use new class names |
| §5.9 | Update `memory_summary` schema to include session_summary data (N1) |
| §6.1 | Update Gate 6 to reference D1 metric names |
| §6.4 | Update failure types to reference D1 metric names |
| §7.3 | Fix file counts: "New Files (22)", "Modified Files (7)" |
| §7.3 | Update file paths to match renamed metrics (M5, G4, C1) |
| Appendix B | Remove open question #1 (resolved by D2) |

---

# End

> Architecture is not about being right the first time.
>
> It's about finding the inconsistencies before they become
> two teams implementing conflicting specifications.
>
> This freeze review found 3 blocking issues and 8 required revisions.
> Once resolved, the Memory Governance and Memory Evaluation architectures
> will be aligned, consistent, and ready for implementation.

---

**等待 CTO Review。** — DM-3 Architecture Freeze Report
