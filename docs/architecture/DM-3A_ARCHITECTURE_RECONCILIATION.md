# DM-3A — Architecture Reconciliation Proposal

**Date:** 2026-07-19
**Author:** CTO / Design Authority
**Status:** Pending CTO Approval
**Scope:** Cross-document architecture reconciliation — resolves all DM-3 blocking issues
**Inputs:**
- [DM-3_ARCHITECTURE_FREEZE_REPORT.md](DM-3_ARCHITECTURE_FREEZE_REPORT.md) — 3 blocking issues + 8 required revisions
- [docs/architecture/08_MEMORY_SYSTEM.md](docs/architecture/08_MEMORY_SYSTEM.md) v4 — ground truth
- [docs/architecture/09_MEMORY_GOVERNANCE.md](docs/architecture/09_MEMORY_GOVERNANCE.md) v1
- [docs/architecture/10_MEMORY_EVALUATION.md](docs/architecture/10_MEMORY_EVALUATION.md) v1
- [SPRINT5.1_IMPLEMENTATION_REPORT.md](../implementation/SPRINT5.1_IMPLEMENTATION_REPORT.md) — current implementation state
- `backend/db/models/memory.py`, `backend/db/models/memory_candidate.py` — implemented models
- `backend/api/memory.py`, `backend/api/conversation.py`, `backend/api/router.py` — implemented APIs

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [Unified Metric Taxonomy](#2-unified-metric-taxonomy)
3. [Canonical Memory Lifecycle](#3-canonical-memory-lifecycle)
4. [Canonical API Contract](#4-canonical-api-contract)
5. [Architecture Decision Records](#5-architecture-decision-records)
6. [Architecture Blockers vs Technical Debt](#6-architecture-blockers-vs-technical-debt)
7. [Required Document Changes](#7-required-document-changes)
8. [Final Architecture Freeze Checklist](#8-final-architecture-freeze-checklist)

---

# 1. Executive Summary

DM-3 identified 3 blocking issues and 8 required revisions across 09_MEMORY_GOVERNANCE.md and 10_MEMORY_EVALUATION.md. This document **reconciles all conflicts** and defines the single canonical specification that all three architecture documents (08, 09, 10) and all implementation code must align to.

**Reconciliation Verdict: Architecture Freeze APPROVED — subject to adoption of the decisions herein.**

All conflicts have clear resolutions. No new concepts are introduced. Every decision maps to an existing concept in one of the three documents or the implementation — we are selecting winners, not inventing new things.

### What This Document Does

| Concern | DM-3 Status | DM-3A Resolution |
|---------|------------|------------------|
| Metric namespace collision (B1) | BLOCKING | **Resolved** — D1 unified taxonomy below |
| Memory Context API gap (B2) | BLOCKING | **Resolved** — D2 API contract below |
| System Seed API gap (B3) | BLOCKING | **Resolved** — D3 API contract below |
| Candidate status naming (R1) | REQUIRED | **Resolved** — `pending_review` canonical |
| pending_review scope (R2) | REQUIRED | **Resolved** — candidate-only, not memory status |
| Scoring scale inconsistency (R3) | REQUIRED | **Resolved** — mixed scales, per-metric documentation |
| baseline profile conflict (R4) | REQUIRED | **Resolved** — remove baseline from memory_profile |
| Extraction polling (R5) | REQUIRED | **Resolved** — polling with configurable timeout |
| Retrieval log alignment (R6) | REQUIRED | **Resolved** — cross-reference in 10 §5 |
| State machine diagram (R7) | REQUIRED | **Resolved** — corrected diagram |
| File counts (R8) | REQUIRED | **Resolved** — correct counts noted |

---

# 2. Unified Metric Taxonomy

## 2.1 The Decision

**Adopt a 10-metric unified taxonomy.** All three architecture documents and all implementation code use this single namespace.

## 2.2 The Taxonomy

| ID | Name (EN) | Name (ZH) | Scale | Threshold | Category | Origin | Decisive |
|----|-----------|-----------|-------|-----------|----------|--------|----------|
| **M1** | Memory Recall | 记忆召回率 | 0.0–1.0 | ≥ 0.70 | quality | 10 §5.2 | — |
| **M2** | Memory Precision | 记忆精确度 | 0.0–1.0 | ≥ 0.65 | quality | 10 §5.3 | — |
| **M3** | Memory Helpfulness | 记忆有用性 | 0.0–4.0 | ≥ 2.5 | quality | 08 §7.3 | — |
| **M4** | Memory Continuity | 记忆连续性 | 0.0–4.0 | ≥ 2.5 (5.1) / ≥ 3.0 (5.2) | quality | 08 §7.3 | ★ S5.1 |
| **M5** | Memory Intrusiveness | 记忆侵入性 | 0.0–1.0 | ≥ 0.70 | quality | 10 §5.5 | — |
| **G1** | Governance Trust | 治理信任度 | 0.0–4.0 | ≥ 3.0 | quality | 09 §8.2 | ★ S5.2 |
| **G2** | Governance Control | 治理可控性 | 0.0–4.0 | ≥ 3.0 | quality | 09 §8.3 | — |
| **G3** | Governance Accuracy | 治理准确度 | 0.0–4.0 | ≥ 2.5 | quality | 09 §8.4 | — |
| **G4** | Governance Compliance | 治理合规性 | 0.0–1.0 | ≥ 0.85 | diagnostic | 10 §5.6 | — |
| **C1** | Continuity Stability | 连续性稳定性 | 0.0–4.0 | ≥ 2.5 | quality | 10 §5.7 | — |

## 2.3 Resolution of All Collisions

| Collision (from DM-3 B1) | Resolution |
|--------------------------|------------|
| M1 renamed "Relevance" → "Recall" in 10 | **M1 = Recall** (10's definition). 08/09 update to use "M1 Recall". The concept is retrieval completeness — does the system find what it should? This subsumes the old "Relevance" framing. |
| M2 renamed "Accuracy" → "Precision" in 10 | **M2 = Precision** (10's definition). 08/09 update to use "M2 Precision". The concept is noise ratio — are retrieved memories actually relevant? This subsumes the old "Accuracy" framing. |
| M4 redefined "Continuity" → "Intrusiveness" in 10 | **M4 = Continuity** (08/09 preserved). **M5 = Intrusiveness** (new ID). M4 is the Sprint 5.1 decisive metric. Its definition and scale are preserved from the implementation. Intrusiveness is a separate concern. |
| G1: 09's "Trust★" vs 10's "Governance Compliance" | **G1 = Trust★** (09 preserved). **G4 = Compliance** (new ID for 10's concept). Trust is holistic, Compliance is binary rule enforcement. Distinct concerns, distinct IDs. |
| G2: 09's "Control" vs 10's "Continuity Stability" | **G2 = Control** (09 preserved). **C1 = Continuity Stability** (new ID + new prefix for 10's concept). Control is user-facing management; Stability is cross-session coherence. |
| 09's G3 (Governance Accuracy) missing from 10 | **G3 = Governance Accuracy** (added to 10). Maintenance suggestion quality must be measurable. |

## 2.4 Why Mixed Scales (0–1 and 0–4)

| Metric | Scale | Rationale |
|--------|-------|-----------|
| M1, M2, M5, G4 | 0.0–1.0 | These are precision/recall/density-style metrics. Binary or ratio concepts map naturally to 0–1. Converting to 0–4 would be lossy and unnatural. |
| M3, M4, G1, G2, G3, C1 | 0.0–4.0 | These are rubric-style metrics matching SNEAR. Human evaluators use 0–4 naturally. Consistent with 08 §7.3 and all existing SNEAR metrics. |

**Key rule:** Every metric table in every document must include an explicit "Scale" column. No scale ambiguity.

## 2.5 Metric File Naming (10 Implementation)

The metric files in `evaluation/metrics/memory/` are renamed to match:

| Old Name (10) | New Name | Python Class |
|---------------|----------|--------------|
| `memory_recall.py` | `memory_recall.py` (unchanged) | `MemoryRecallMetric` |
| `memory_precision.py` | `memory_precision.py` (unchanged) | `MemoryPrecisionMetric` |
| `memory_helpfulness.py` | `memory_helpfulness.py` (unchanged) | `MemoryHelpfulnessMetric` |
| `memory_intrusiveness.py` | `memory_intrusiveness.py` | `MemoryIntrusivenessMetric` |
| `governance_compliance.py` | `governance_compliance.py` | `GovernanceComplianceMetric` |
| `continuity_stability.py` | `continuity_stability.py` | `ContinuityStabilityMetric` |

Registry keys: `"memory_recall"`, `"memory_precision"`, `"memory_helpfulness"`, `"memory_intrusiveness"`, `"governance_compliance"`, `"continuity_stability"`.

---

# 3. Canonical Memory Lifecycle

## 3.1 Status Taxonomy

### memory_candidates.status (Candidate states)

```
pending_review ──┬──► approved ──► (promoted to memories)
                 ├──► rejected
                 └──► expired  (7-day timeout)
```

| Status | Meaning | Valid For |
|--------|---------|-----------|
| `pending_review` | Awaiting user decision | `memory_candidates` ONLY |
| `approved` | User confirmed → Memory created | `memory_candidates` ONLY |
| `rejected` | User explicitly rejected | `memory_candidates` ONLY |
| `expired` | 7-day timeout without action | `memory_candidates` ONLY |
| `auto_stored` | L2 auto-created (no candidate phase) | `memory_candidates` ONLY |

**Canonical name: `pending_review`** (not `pending`). This is more descriptive and aligns with 09 which owns the governance specification.

### memories.status (Memory states)

```
active ──┬──► expired     (system: situation changed, goal achieved, L2 timeout)
         ├──► archived    (user: manual archive)
         ├──► superseded  (system: new version created)
         └──► rejected    (user: marked inaccurate)

Any state + deleted_at IS NOT NULL → soft-deleted (30-day recovery)
```

| Status | Meaning | Retrieval Weight | Valid For |
|--------|---------|-----------------|-----------|
| `active` | Normal, in use | ×1.0 | `memories` ONLY |
| `expired` | Past relevance (situation changed, goal achieved, L2 timeout) | ×0.3 | `memories` ONLY |
| `archived` | User manually archived | 0 | `memories` ONLY |
| `superseded` | Replaced by newer version | 0 | `memories` ONLY |
| `rejected` | User marked inaccurate | 0 | `memories` ONLY |

**`pending_review` IS NOT a valid `memories.status` value.** It belongs exclusively to `memory_candidates.status`. This resolves R1 and R2 permanently.

### Soft Delete (deleted_at)

| State | Behavior |
|-------|----------|
| `deleted_at IS NULL` | Normal |
| `deleted_at IS NOT NULL AND NOW() - deleted_at < 30 days` | Soft-deleted, recoverable |
| `deleted_at IS NOT NULL AND NOW() - deleted_at >= 30 days` | Hard-deleted permanently |

## 3.2 Canonical State Machine

```
                        ┌─────────────────────┐
                        │   memory_candidates  │
                        │                      │
                        │  pending_review ─────┼──────► approved ──► CREATE MEMORY
                        │       │              │                       (status=active,
                        │       │              │                        user_approved=true)
                        │       ▼              │
                        │    rejected          │
                        │       │              │
                        │       ▼              │
                        │    expired           │
                        │   (7-day timeout)    │
                        └──────────────────────┘

                        ┌─────────────────────┐
                        │     memories         │
                        │                      │
                        │     active ──────────┼──────► expired ──► (re-activated by user)
                        │       │              │              │
                        │       ├──────────────┼──────► archived ──► (unarchived by user)
                        │       │              │
                        │       ├──────────────┼──────► superseded
                        │       │              │         (previous_version_id
                        │       │              │          points FROM new TO old)
                        │       │              │
                        │       └──────────────┼──────► rejected
                        │                      │
                        │  Any status          │
                        │  + deleted_at ───────┼──────► soft-deleted ──► hard-deleted
                        └──────────────────────┘
```

**Note on `previous_version_id` direction:** The NEW memory's `previous_version_id` points to the OLD memory. The arrow in 09 §2.2 was reversed — this is corrected here.

## 3.3 Full Lifecycle (Seeded + Accumulated + Governance)

```
┌─ SEEDED MODE ─────────────────────────────────────────────────────────┐
│                                                                        │
│  PRE-RUN                                                               │
│    ├── CQE loads MemorySeedFile                                        │
│    └── Health check: GET /api/v1/health                                │
│                                                                        │
│  SEED                                                                  │
│    ├── POST /api/v1/eval/memory/seed  (system endpoint)               │
│    └── Verify: GET /api/v1/memory?user_id=eval-user-xxx               │
│                                                                        │
│  EXECUTE (isolated)                                                    │
│    ├── POST /conversation/session → session_id                        │
│    ├── POST /conversation/message → response + memory_context         │
│    └── Store EvaluationResult with memory_context                     │
│                                                                        │
│  EVALUATE                                                              │
│    ├── M1 Recall: memory_context vs memory_expectations               │
│    ├── M2 Precision: noise detection                                  │
│    ├── M3 Helpfulness: response text analysis                         │
│    ├── M5 Intrusiveness: density + system-language detection          │
│    └── G4 Compliance: governance rules enforced?                      │
│                                                                        │
│  CLEANUP                                                               │
│    └── DELETE /api/v1/eval/memory/seed/{user_id}                      │
└────────────────────────────────────────────────────────────────────────┘

┌─ ACCUMULATED MODE ─────────────────────────────────────────────────────┐
│                                                                        │
│  (Same as seeded, EXECUTE differs:)                                    │
│                                                                        │
│  EXECUTE (sequential)                                                  │
│    ├── For each session_step:                                         │
│    │   ├── POST /conversation/session → session_id                    │
│    │   ├── Send all cases in session_step                             │
│    │   │   └── POST /conversation/message → response + memory_context │
│    │   ├── POST /conversation/session/{session_id}/close              │
│    │   └── POLL: GET /api/v1/memory/candidates?status=pending_review  │
│    │       (exponential backoff: 1s, 2s, 4s, 8s → max 30s timeout)    │
│    └── Record extraction_result in session_metadata                   │
│                                                                        │
│  EVALUATE (adds G1-G3 + C1)                                           │
│    ├── G1 Trust: source traceability + content fairness               │
│    ├── G2 Control: all user operations work correctly                 │
│    ├── G3 Accuracy: maintenance suggestion precision/recall           │
│    └── C1 Stability: cross-session coherence                          │
└────────────────────────────────────────────────────────────────────────┘

┌─ GOVERNANCE LIFECYCLE (Sprint 5.2) ────────────────────────────────────┐
│                                                                        │
│  SESSION END                                                           │
│    ├── Session Summary → session_summaries                             │
│    ├── L2 Extraction → memories (tier=temporary, auto-stored)          │
│    └── L3 Candidate Extraction → memory_candidates (status=pending_review)│
│                                                                        │
│  USER REVIEW                                                           │
│    ├── GET /memory/candidates?status=pending_review                   │
│    ├── POST /memory/candidates/{id}/approve → CREATE memory (active)  │
│    ├── POST /memory/candidates/{id}/approve + edited_content           │
│    │   → CREATE memory (active, user_edited=true)                     │
│    └── POST /memory/candidates/{id}/reject → candidate rejected       │
│                                                                        │
│  USER MANAGEMENT                                                       │
│    ├── PUT /memory/{id} → new version (old → superseded)              │
│    ├── DELETE /memory/{id} → soft delete                              │
│    ├── DELETE /memory/{id}?hard=true → hard delete                    │
│    ├── POST /memory/{id}/restore → clear deleted_at                   │
│    ├── POST /memory/{id}/archive → status → archived                  │
│    └── POST /memory/{id}/unarchive → status → active                  │
│                                                                        │
│  AUTO-MAINTENANCE (Cron / Background)                                  │
│    ├── L2 expiry: expires_at < NOW() → expired                        │
│    ├── Candidate expiry: 7 days → expired                             │
│    ├── L3 expiry detection: LLM → suggestion list                     │
│    ├── Merge detection: Jaccard > 0.5 → suggestion list               │
│    ├── Importance decay: 5%/month for unused > 60 days                │
│    ├── Soft-delete cleanup: > 30 days → hard delete                   │
│    └── Retrieval log cleanup: > 90 days → delete                      │
│                                                                        │
│  PER-MESSAGE                                                            │
│    ├── Before response: MemoryManagerAgent.retrieve()                  │
│    ├── After response: Write memory_retrieval_log                      │
│    └── User feedback: POST /memory/retrieval-logs/{id}/feedback       │
└────────────────────────────────────────────────────────────────────────┘
```

---

# 4. Canonical API Contract

## 4.1 API Surface

All endpoints under `/api/v1`. Router registered in `backend/api/router.py`.

### 4.1.1 Conversation API (extended)

| Method | Path | Status | Description |
|--------|------|--------|-------------|
| `POST` | `/conversation/session` | ✅ Existing | Create session |
| `GET` | `/conversation/resume` | ✅ Existing | Resume session |
| `POST` | `/conversation/message` | ✅ MODIFIED | **Response gains `memory_context` field** |
| `GET` | `/conversation/{id}/history` | ✅ Existing | Get history |
| `POST` | `/conversation/session/{id}/close` | ✅ Existing | Close + trigger extraction |

### 4.1.2 Memory CRUD API

| Method | Path | Status | Sprint |
|--------|------|--------|--------|
| `GET` | `/memory` | ✅ Existing (5.1) | Enhanced in 5.2 |
| `GET` | `/memory/{id}` | ✅ Existing (5.1) | Enhanced in 5.2 |
| `POST` | `/memory` | ⬜ NEW | 5.2 |
| `PUT` | `/memory/{id}` | ⬜ NEW | 5.2 |
| `DELETE` | `/memory/{id}` | ✅ Existing (5.1) | Enhanced in 5.2 |
| `POST` | `/memory/{id}/restore` | ⬜ NEW | 5.2 |
| `POST` | `/memory/{id}/archive` | ⬜ NEW | 5.2 |
| `POST` | `/memory/{id}/unarchive` | ⬜ NEW | 5.2 |
| `GET` | `/memory/{id}/sources` | ⬜ NEW | 5.2 |
| `GET` | `/memory/{id}/history` | ⬜ NEW | 5.2 |

### 4.1.3 Candidate Management API

| Method | Path | Status |
|--------|------|--------|
| `GET` | `/memory/candidates` | ⬜ NEW (5.2) |
| `POST` | `/memory/candidates/{id}/approve` | ⬜ NEW (5.2) |
| `POST` | `/memory/candidates/{id}/reject` | ⬜ NEW (5.2) |

### 4.1.4 Retrieval Transparency API

| Method | Path | Status |
|--------|------|--------|
| `GET` | `/memory/retrieval-logs` | ⬜ NEW (5.2) |
| `GET` | `/memory/retrieval-logs/{id}` | ⬜ NEW (5.2) |
| `POST` | `/memory/retrieval-logs/{id}/feedback` | ⬜ NEW (5.2) |

### 4.1.5 Export & Data Rights API

| Method | Path | Status |
|--------|------|--------|
| `GET` | `/memory/export` | ⬜ NEW (5.2) |
| `DELETE` | `/memory/export/{user_id}/all` | ⬜ NEW (5.2) |

### 4.1.6 Maintenance API

| Method | Path | Status |
|--------|------|--------|
| `POST` | `/memory/maintenance/trigger` | ⬜ NEW (5.2) |

### 4.1.7 Evaluation API (NEW — system-internal)

| Method | Path | Status |
|--------|------|--------|
| `POST` | `/eval/memory/seed` | ⬜ NEW (5.1.x) |
| `DELETE` | `/eval/memory/seed/{user_id}` | ⬜ NEW (5.1.x) |

These endpoints are gated behind `settings.ENABLE_EVAL_API=true` and `X-Eval-API-Key` header. Only `eval-user-*` user_ids accepted.

## 4.2 Memory Context Response Schema (D2)

`POST /conversation/message` response gains an OPTIONAL `memory_context` field:

```json
{
  "session_id": "uuid",
  "message_id": "uuid",
  "reply": "Hope's response text...",
  "state": "EXPRESSION",
  "strategy": "LISTENING",
  "memory_context": null | {
    "l3_injected": [
      {
        "memory_id": "mem-001",
        "content": "用户持续担心让父母失望...",
        "memory_type": "concern",
        "memory_tier": "core",
        "score": 0.87,
        "importance": 0.82
      }
    ],
    "l2_injected": [
      {
        "memory_id": "tmp-001",
        "content": "用户近两周参加了3次产品岗面试。",
        "memory_type": "situation",
        "memory_tier": "temporary",
        "score": 0.65,
        "importance": 0.55
      }
    ],
    "l1_context": [
      "用户今天参加了字节跳动产品岗面试",
      "用户对面试中冲突处理问题的回答不满意"
    ],
    "previous_summary": "上次对话（2026-07-18）：用户讨论了工作倦怠..." | null,
    "total_tokens_used": 420
  }
}
```

**Behavior:**
- `null` when `memory_enabled=False` (default)
- Populated when backend is configured with Memory active
- CQE reads this directly from the API response and stores in `EvaluationResult.memory_context`

**Field name convention (CANONICAL):** `l3_injected`, `l2_injected`, `l1_context`, `previous_summary`, `total_tokens_used`. All documents and the `memory_retrieval_log` table must use these same names.

## 4.3 System Seed Endpoint (D3)

```
POST /api/v1/eval/memory/seed
Header: X-Eval-API-Key: <key>
```

```json
{
  "user_id": "eval-user-xiaoming-001",
  "memories": [
    {
      "id": "mem-001",
      "memory_type": "identity",
      "memory_tier": "core",
      "content": "用户描述自己为'一个总是需要提前计划的人'...",
      "source_text": "我从小就是那种什么事都要提前想好的人...",
      "importance": 0.75,
      "confidence": 0.85,
      "status": "active",
      "user_approved": true,
      "source_session_ids": ["seed-session-1"],
      "source_tier": "conversation",
      "source_context": "用户在第一次对话中描述自己的性格特征。",
      "tags": ["identity", "planning"],
      "created_at": "2026-07-01T00:00:00Z"
    }
  ]
}
```

**Security gating:**
- Only active when `settings.ENABLE_EVAL_API=true`
- Only accepts `user_id` matching `eval-user-*` pattern
- Requires `X-Eval-API-Key` header
- Rate-limited

## 4.4 Field Name Standardization

| 09 §5.2 (OLD) | 10 §3.2 (OLD) | CANONICAL (NEW) |
|---------------|---------------|-----------------|
| `retrieved_l3` | `l3_injected` | **`l3_injected`** |
| `retrieved_l2` | `l2_injected` | **`l2_injected`** |
| `injected_l3` | — | **`l3_injected`** (merged) |
| `injected_l2` | — | **`l2_injected`** (merged) |
| `l1_context_used` | `l1_context` | **`l1_context`** |

The `memory_retrieval_log` table JSONB columns are also renamed to match: `retrieved_l3` → `l3_retrieved_all`, `injected_l3` → `l3_injected`, `injected_l2` → `l2_injected`, `l1_context_used` → `l1_context`.

---

# 5. Architecture Decision Records

## ADR-001: Unified Metric Taxonomy

**Status:** DECIDED
**Date:** 2026-07-19

**Context:** 09 and 10 define conflicting metric IDs (G1, G2, M4). Implementation (Sprint 5.1) uses 08/09's M1-M4.

**Decision:** Adopt the 10-metric taxonomy in §2 of this document. M1-M5 (Memory quality), G1-G4 (Governance quality), C1 (Continuity quality). Mixed 0-1 and 0-4 scales allowed, documented per-metric.

**Consequences:**
- 09 §8: update metric table
- 10 §5: rename all metric classes/files
- Sprint 5.1 tests: M4 name unchanged (Continuity preserved)
- All future documents: use this taxonomy

---

## ADR-002: Memory Context API

**Status:** DECIDED
**Date:** 2026-07-19

**Context:** CQE metrics require knowing which memories were injected into each response. No current API endpoint provides this data.

**Decision:** Extend `POST /conversation/message` response with optional `memory_context` field. Schema defined in §4.2. When `memory_enabled=False`, `memory_context` is null.

**Alternatives considered:** Separate debug endpoint (`GET /conversation/{session_id}/memory-context`). Rejected — doubles API calls, requires session_id tracking per case.

**Consequences:**
- Backend: `conversation_service.py` populates `memory_context` in response
- Frontend: ignores the field (optional, no breaking change)
- CQE: reads `memory_context` from response, stores in `EvaluationResult`
- 10: update SEED/EXECUTE flows to reference this field
- 09: align `memory_retrieval_log` field names

---

## ADR-003: System Seed API

**Status:** DECIDED
**Date:** 2026-07-19

**Context:** `POST /api/v1/memory` is user-facing and doesn't accept `id`, `status`, `created_at`, `user_approved`, `tags`, etc. The evaluation seeder needs these fields.

**Decision:** Add `POST /api/v1/eval/memory/seed` as a system-internal endpoint, gated by `ENABLE_EVAL_API=true`. Schema defined in §4.3.

**Alternatives considered:** Extend `POST /memory` with `?mode=system`. Rejected — mixes user and system concerns on same endpoint, security risk.

**Consequences:**
- New API file: `backend/api/eval.py` with `eval_router`
- Settings: `ENABLE_EVAL_API` (default False)
- Seed cleanup: `DELETE /api/v1/eval/memory/seed/{user_id}`
- 10 §3.1: update SEED phase to use this endpoint
- 09 §7: add eval API section

---

## ADR-004: Candidate Status — `pending_review`

**Status:** DECIDED
**Date:** 2026-07-19

**Context:** 09 uses `pending_review`. 08 and implementation use `pending`.

**Decision:** `pending_review` is the canonical candidate status. Migration from `pending` → `pending_review`.

**Consequences:**
- `backend/db/models/memory_candidate.py`: `server_default="pending_review"`
- Migration: `ALTER TABLE memory_candidates ALTER COLUMN status SET DEFAULT 'pending_review'` + update existing rows
- 08 §4.3: `pending` → `pending_review`
- 10 §4.5 (MB-007): `pending` → `pending_review`

---

## ADR-005: `pending_review` Is NOT a Memory Status

**Status:** DECIDED
**Date:** 2026-07-19

**Context:** 09 §2.2 places `pending_review` in the memory status state machine. But the two-table design (candidates → memories) means memories are only created AFTER approval.

**Decision:** `pending_review` belongs exclusively to `memory_candidates.status`. `memories.status` remains: `active`, `expired`, `archived`, `superseded`, `rejected`.

**Consequences:**
- 09 §2.2: remove `pending_review` from memory state machine, add separate candidate state machine
- Implementation: no change to `memories` model status enum

---

## ADR-006: `memory_profile` — Remove `baseline`

**Status:** DECIDED
**Date:** 2026-07-19

**Context:** `memory_profile="baseline"` with `memory_enabled=True` is contradictory. Baseline (no memory) = `memory_enabled=False`.

**Decision:** Remove `"baseline"` from `memory_profile` enum. Valid values: `"minimal"`, `"balanced"`, `"saturated"`. Baseline runs use `memory_enabled=False`.

**Consequences:**
- 10 §2.1: remove `"baseline"` from enum values and docstring
- 10 §2.3: add validation: `if memory_profile == "baseline" and memory_enabled: raise ValueError`

---

## ADR-007: Extraction Polling

**Status:** DECIDED
**Date:** 2026-07-19

**Context:** Extraction is async (LLM calls). In sequential mode, session N+1 needs session N's extraction results.

**Decision:** CQE executor polls `GET /api/v1/memory/candidates?user_id=X&status=pending_review` after session close with exponential backoff (1s → 2s → 4s → 8s, max 30s timeout). `close_session_wait_ms` in MemoryExecutorConfig defaults to 15000ms (was 5000ms).

**Consequences:**
- 10 §3.2: add polling mechanism specification
- MemoryExecutorConfig: `close_session_wait_ms` default → 15000

---

## ADR-008: Retrieval Log Field Names

**Status:** DECIDED
**Date:** 2026-07-19

**Context:** 09 §5.2 uses `retrieved_l3`, `injected_l3`, `injected_l2`, `l1_context_used`. 10 §3.2 uses `l3_injected`, `l2_injected`, `l1_context`.

**Decision:** Standardize all field names to match the API response schema: `l3_injected`, `l2_injected`, `l1_context`. Add `l3_retrieved_all` and `l2_retrieved_all` for pre-budget retrieval (distinct from post-budget injection).

**Consequences:**
- 09 §5.2: update `memory_retrieval_log` JSONB column names
- 10 §3.2: field names already match
- Migration: `004_memory_governance.py` uses canonical field names

---

## ADR-009: State Machine Correction

**Status:** DECIDED
**Date:** 2026-07-19

**Context:** 09 §2.2 state machine has `previous_version_id` arrow pointing FROM old TO new (reversed) and places `pending_review` inside memory states.

**Decision:** Corrected state machine in §3.2 of this document. NEW memory's `previous_version_id` points to OLD memory. Candidate state machine is separate from memory state machine.

**Consequences:**
- 09 §2.2: replace state machine diagram with corrected version

---

## ADR-010: File Count Correction

**Status:** DECIDED
**Date:** 2026-07-19

**Context:** 10 §7.3 says "New Files (16)" but lists 22 files; "Modified Files (5)" but lists 7 files.

**Decision:** Correct to "New Files (22)" and "Modified Files (7)".

---

# 6. Architecture Blockers vs Technical Debt

## 6.1 Architecture Blockers (RESOLVED — require document changes before freeze)

| # | Blocker | Resolution | Document Changes |
|---|---------|------------|------------------|
| B1 | Metric namespace collision | Unified taxonomy D1 | 09 §8, 10 §5 |
| B2 | Memory Context API gap | Extend message response D2 | 10 §3.2, Appendix B |
| B3 | System Seed API gap | New eval endpoint D3 | 10 §3.1, 09 §7 |

## 6.2 Technical Debt (acknowledged — do not block freeze)

| # | Item | Why Not Blocking | When to Address |
|---|------|-----------------|-----------------|
| TD1 | Sprint 5.1 uses naive keyword matching (no jieba) | Documented limitation. Valid for < 200 memories. | Sprint 5.3 |
| TD2 | Extraction uses MockProvider in tests | Real LLM extraction validated in CQE pipeline | Sprint 5.2 |
| TD3 | L1 context not auto-extracted per message | Manual extraction sufficient for Sprint 5.1 scope | Sprint 5.2 |
| TD4 | ImportanceEvaluator uses Chinese hardcoded keywords | Works for initial benchmark scenario | Sprint 5.3 |
| TD5 | No jieba/TF-IDF/embedding | Sprint 5.1 goal was pipeline validation, not retrieval optimization | Sprint 5.3 |
| TD6 | `memory_retrieval_log` table not yet created | Specified in 09, implementation in 5.2 | Sprint 5.2 |
| TD7 | `memory_candidates.presented_at`/`presentation_count` not yet added | Specified in 09 §3.3 | Sprint 5.2 |

## 6.3 Non-Blocking Improvements (from DM-3 N1-N6)

| # | Item | Recommendation |
|---|------|----------------|
| N1 | `memory_summary` missing session summary data | Add `session_summaries` array to report schema in 10 §5.9 |
| N2 | G3 has no metric implementation in 10 | Add G3 to 10 §5 (or defer to Sprint 5.3 with explicit rationale) |
| N3 | Seed cleanup deletes ALL eval user data | Clarify eval-user-* prefix safety in 10 §3.4 |
| N4 | 09 Appendix B open questions unresolved | CTO to resolve 5 questions |
| N5 | `memory_backend="mock"` gating | Add validation: only valid when `TESTING=True` |
| N6 | No metric-to-source cross-reference | Add table in 10 §5 mapping metrics → API/log sources |

---

# 7. Required Document Changes

## 7.1 09_MEMORY_GOVERNANCE.md

| # | Section | Change | Priority |
|---|---------|--------|----------|
| 09-1 | §2.2 | Remove `pending_review` from memory state machine. Add separate candidate state machine. Fix `previous_version_id` arrow direction (new→old). | P0 |
| 09-2 | §2.2 | Status table: remove `pending_review` row from memory status table | P0 |
| 09-3 | §5.2 | Rename `memory_retrieval_log` JSONB columns: `retrieved_l3`→`l3_retrieved_all`, `injected_l3`→`l3_injected`, `injected_l2`→`l2_injected`, `l1_context_used`→`l1_context` | P0 |
| 09-4 | §7 | Add §7.4 "Evaluation API" section: `POST /api/v1/eval/memory/seed`, `DELETE /api/v1/eval/memory/seed/{user_id}` | P0 |
| 09-5 | §8.1 | Update metric table to D1 taxonomy: M1–M5, G1–G4, C1 with explicit Scale column | P0 |
| 09-6 | §8.5 | Update Quality Gate table to D1 taxonomy | P0 |
| 09-7 | Appendix | Add Memory Context API response schema (§4.2 of this document) | P1 |
| 09-8 | §2.2 | Fix `expired`→`active` transition: clarify it's user-triggered ("mark as still relevant") | P1 |
| 09-9 | §2.3 | Update lifecycle timeline to use `pending_review` | P1 |
| 09-10 | §3.2.1 | Update candidate flow: `status = 'pending_review'` (not `pending`) | P1 |

## 7.2 10_MEMORY_EVALUATION.md

| # | Section | Change | Priority |
|---|---------|--------|----------|
| 10-1 | §2.1 | Remove `"baseline"` from `memory_profile` enum values | P0 |
| 10-2 | §3.1 | Update SEED phase: `POST /api/v1/memory` → `POST /api/v1/eval/memory/seed` | P0 |
| 10-3 | §3.2 | Add extraction polling mechanism specification (exponential backoff, 30s timeout) | P0 |
| 10-4 | §3.2 | Update `EvaluationResult.memory_context` schema to match canonical D2 spec | P0 |
| 10-5 | §3.2 | Update `close_session_wait_ms` default: 5000 → 15000 | P0 |
| 10-6 | §5.1 | Replace metric overview table with D1 taxonomy (10 metrics with Scale column) | P0 |
| 10-7 | §5.2–§5.7 | Rename sections: M4→M5, G1→G4, G2→C1. Rename Python classes accordingly. | P0 |
| 10-8 | §5.8 | Update metric registration keys to D1 taxonomy | P0 |
| 10-9 | §5.9 | Update `memory_summary` schema to use D1 metric names | P0 |
| 10-10 | §6.1 | Update Gate 6 to reference D1 metric names | P1 |
| 10-11 | §6.4 | Update failure types to reference D1 metric names | P1 |
| 10-12 | §7.3 | Fix file counts: "New Files (22)", "Modified Files (7)" | P1 |
| 10-13 | §7.3 | Update file paths to match renamed metrics (M5, G4, C1) | P1 |
| 10-14 | Appendix B | Remove open question #1 (resolved by D2). Update question #2 with D3 endpoint. | P1 |
| 10-15 | §1.3 | Update pipeline diagram to show 6 metrics with D1 names | P1 |
| 10-16 | §2.1 | Update `memory_metrics` docstring to reference D1 names | P1 |
| 10-17 | §3.2 | Update field names in `EvaluationResult.memory_context` to canonical D2 schema | P0 |

## 7.3 08_MEMORY_SYSTEM.md

| # | Section | Change | Priority |
|---|---------|--------|----------|
| 08-1 | §4.3 | Change candidate status `pending` → `pending_review` in CREATE TABLE and status enum docs | P0 |
| 08-2 | §7.3 | Update M1, M2 headings: "Memory Relevance" → "Memory Recall", "Memory Accuracy" → "Memory Precision" | P1 |
| 08-3 | §7.6 | Update Quality Gate table to reference D1 taxonomy (M1 Recall, M2 Precision, M3 Helpfulness, M4 Continuity★) | P1 |

## 7.4 Implementation Files

| # | File | Change | Priority |
|---|------|--------|----------|
| IMP-1 | `backend/db/models/memory_candidate.py:34` | `server_default="pending"` → `server_default="pending_review"` | P0 |
| IMP-2 | `backend/db/migrations/versions/004_memory_governance.py` | Use canonical field names for `memory_retrieval_log` | P0 |
| IMP-3 | `backend/models/conversation.py` | `MessageResponse` gains optional `memory_context: dict \| None = None` | P0 |
| IMP-4 | `backend/evaluation/runner/models.py` | `EvaluationResult` gains `memory_context` and `session_metadata` optional fields | P1 |

---

# 8. Final Architecture Freeze Checklist

## 8.1 Pre-Freeze (must be complete before architecture is frozen)

| # | Requirement | Status | Verified By |
|---|-------------|--------|-------------|
| CF-1 | All metric IDs consistent across 08, 09, and 10 (D1 taxonomy) | ☐ | Cross-document grep |
| CF-2 | All API endpoints in 09 §7 exist in 10's SEED/EXECUTE flows | ☐ | Endpoint-by-endpoint trace |
| CF-3 | All field names consistent: `l3_injected`, `l2_injected`, `l1_context` across all docs + code | ☐ | Cross-document grep |
| CF-4 | Candidate status = `pending_review` in all three docs + `memory_candidate.py` | ☐ | Cross-document grep |
| CF-5 | Memory status enum = active/expired/archived/superseded/rejected in all three docs | ☐ | Cross-document grep |
| CF-6 | No `pending_review` in any memory status enum or state machine | ☐ | Visual inspection |
| CF-7 | Scoring scales documented per metric (Scale column in every metric table) | ☐ | Visual inspection |
| CF-8 | Memory Context API schema present in 09 or 10 appendix | ☐ | Visual inspection |
| CF-9 | System Seed API schema present in 09 or 10 | ☐ | Visual inspection |
| CF-10 | Extraction polling mechanism specified in 10 §3.2 | ☐ | Section review |
| CF-11 | File counts in 10 §7.3 match actual enumeration | ☐ | Count verification |
| CF-12 | `"baseline"` removed from `memory_profile` enum in 10 §2.1 | ☐ | Section review |
| CF-13 | State machine diagram in 09 §2.2 corrected (no pending_review, fixed arrows, separate candidate diagram) | ☐ | Visual inspection |
| CF-14 | `close_session_wait_ms` default = 15000 in 10 §3.2 | ☐ | Section review |
| CF-15 | 09 Appendix B open questions resolved or explicitly deferred | ☐ | CTO sign-off |

## 8.2 Post-Freeze (after document updates — Sprint 5.2 / 5.1.x implementation)

| # | Verification | Status |
|---|-------------|--------|
| PV-1 | Migration `004_memory_governance.py` uses canonical field names | ☐ |
| PV-2 | `MessageResponse.memory_context` field present and populated | ☐ |
| PV-3 | `POST /api/v1/eval/memory/seed` endpoint functional | ☐ |
| PV-4 | CQE can run seeded mode and receive memory_context in responses | ☐ |
| PV-5 | M1–M5, G1–G4, C1 metrics can all be scored against real API responses | ☐ |
| PV-6 | Extraction polling works for accumulated mode | ☐ |
| PV-7 | `ENABLE_EVAL_API=false` prevents eval seed endpoint in production | ☐ |

---

# Appendix A: Decision Traceability Matrix

| DM-3 Finding | DM-3A Resolution | ADR | Priority |
|-------------|-----------------|-----|----------|
| B1 — Metric namespace collision | §2 Unified taxonomy | ADR-001 | P0 |
| B2 — Memory Context API gap | §4.2 Response schema | ADR-002 | P0 |
| B3 — System Seed API gap | §4.3 Eval endpoint | ADR-003 | P0 |
| R1 — `pending` vs `pending_review` | §3.1 `pending_review` canonical | ADR-004 | P0 |
| R2 — `pending_review` as memory status | §3.1 Candidate-only | ADR-005 | P0 |
| R3 — Scoring scale inconsistency | §2.4 Mixed scales | ADR-001 | P0 |
| R4 — `baseline` profile conflict | Remove from enum | ADR-006 | P0 |
| R5 — Extraction completion detection | Polling with backoff | ADR-007 | P0 |
| R6 — Retrieval log alignment | Cross-reference in 10 §5 | N/A (N1) | P1 |
| R7 — State machine diagram | §3.2 Corrected diagram | ADR-009 | P0 |
| R8 — File count mismatches | Correct counts | ADR-010 | P1 |

---

# Appendix B: Canonical Glossary

| Term | Canonical Definition | Must NOT Be Called |
|------|---------------------|-------------------|
| M1 | Memory Recall | Relevance (deprecated) |
| M2 | Memory Precision | Accuracy (deprecated) |
| M3 | Memory Helpfulness | — |
| M4 | Memory Continuity ★ (S5.1 decisive) | — |
| M5 | Memory Intrusiveness | M4 Intrusiveness (old) |
| G1 | Governance Trust ★ (S5.2 decisive) | — |
| G2 | Governance Control | — |
| G3 | Governance Accuracy | — |
| G4 | Governance Compliance | G1 Compliance (old) |
| C1 | Continuity Stability | G2 Stability (old) |
| Candidate status | `pending_review` | `pending` |
| Memory status | `active`, `expired`, `archived`, `superseded`, `rejected` | `pending_review` (NOT a memory status) |
| Injected L3 | `l3_injected` | `retrieved_l3`, `injected_l3` |
| Injected L2 | `l2_injected` | `retrieved_l2`, `injected_l2` |
| L1 context | `l1_context` | `l1_context_used` |
| Previous session | `previous_summary` | — |
| Seed endpoint | `POST /api/v1/eval/memory/seed` | `POST /api/v1/memory` (user-facing) |
| Memory context | Response field `memory_context` | — |

---

# End

> Architecture reconciliation is not about being right.
>
> It's about choosing one truth from many valid truths,
> so that every team builds the same thing.
>
> This document is that one truth for Project Hope's Memory system.

---

**等待 CTO Approval。** — DM-3A Architecture Reconciliation Proposal
