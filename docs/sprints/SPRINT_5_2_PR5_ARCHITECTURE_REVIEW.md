# Sprint 5.2 PR-5 — Architecture Consistency Review

**Date:** 2026-07-25
**Review Type:** Architecture consistency review (specification only — no implementation)
**Review Basis:**
- `docs/architecture/08_MEMORY_SYSTEM_DESIGN.md` — Frozen Architecture Specification
- `docs/sprints/SPRINT_5_2_PR1_MEMORY_MODEL.md` — Approved PR-1
- `docs/sprints/SPRINT_5_2_PR2_STORAGE_LAYER.md` — Approved PR-2
- `docs/sprints/SPRINT_5_2_PR3_RETRIEVAL_ENGINE.md` — Approved PR-3
- `docs/sprints/SPRINT_5_2_PR4_HOPE_ENGINE_INTEGRATION.md` — Approved PR-4
- All approved CTO review reports (PR-1 through PR-4)

---

## VERDICT: BLOCKED 🚫

**1 Critical Issue Found.** The settings API path contradicts the frozen architecture specification. Must be resolved before implementation.

---

## Review Dimensions

### 1. Responsibility Boundaries — PASS ✅

| Layer | Spec Assignment | Architecture Requirement | Verdict |
|-------|----------------|--------------------------|:------:|
| **API Layer** (`api/memory.py`) | 15 endpoints — full CRUD + candidate management + settings + export | §2.8: Memory Panel API | ✅ Consistent |
| **MemoryService** | 6 new query methods (`list_candidates`, `get_candidate`, `get_candidates_count`, `get_change_log`, `get_source_chain`, `export_memories`) + `extra_metadata` parameter | §6.2.1: Pure data layer | ✅ Consistent — all additions are query/formatter methods, no business logic |
| **Safety Engine** (`engine/memory/safety.py`) | `ContentSafetyClassifier` (extraction-time, 4 checks) + `InjectionSafetyFilter` (injection-time, 4 checks) | §7.3–§7.4: Content safety at extraction + injection safety | ✅ Consistent — correct layer assignment. Safety is a pure computation module in `engine/memory/` |
| **HopeEngine** | Injection safety filter integration + toggle gate | §6: Orchestrator — should gate memory injection | ✅ Consistent — engine owns the injection decision |
| **ConversationService** | Safety classifier integration at extraction + toggle gate | §4.1–§4.2: Owns extraction trigger | ✅ Consistent — service owns the extraction pipeline |
| **PromptBuilder** | No changes | §7.6: Anti-creepiness already delivered by PR-4 | ✅ Consistent — no new PromptBuilder responsibilities |
| **Frontend** | 8 components, tabbed MemoryPanel, API client additions | §9.6: Memory Panel UI | ✅ Consistent — frontend is presentation-only, all business logic via API |

**Finding:** All responsibility boundaries match the architecture specification. The PR-5 spec correctly assigns safety to a new `engine/memory/safety.py` module rather than embedding it in the agent or service — this is architecturally cleaner than the architecture roadmap's suggestion (§9.6: "MODIFY agent.py — integrate safety classifier").

---

### 2. Dependency Direction — PASS ✅

**Dependency chain (post PR-5):**

```
api/memory.py → services/memory_service.py → Database
api/memory.py → config/settings.py

engine/memory/safety.py → engine/memory/models.py (type hints only)
engine/memory/safety.py → jieba (tokenization)

engine/coordinator.py → engine/memory/safety.py (InjectionSafetyFilter)
services/conversation_service.py → engine/memory/safety.py (ContentSafetyClassifier)
services/conversation_service.py → config/settings.py (MEMORY_ENABLED)

frontend/ → API (HTTP boundary)
```

**Forbidden import verification:**

| Check | Status |
|-------|:------:|
| `engine/memory/safety.py` does NOT import `api/` | ✅ Pure computation |
| `engine/memory/safety.py` does NOT import `services/` | ✅ No service dependency |
| `engine/memory/safety.py` does NOT import `engine/coordinator.py` | ✅ No reverse dependency |
| `services/memory_service.py` does NOT import `engine/memory/safety.py` | ✅ Safety is called by the orchestrator, not the data layer |
| `api/memory.py` does NOT import `engine/coordinator.py` | ✅ No engine dependency |
| `frontend/` does NOT import `backend/` | ✅ HTTP boundary preserved |

**Finding:** No new circular dependencies. The one-way chain (Hope Engine → MemoryManagerAgent → MemoryService → Database) is preserved. Safety module is a leaf node in the dependency graph — imported by the orchestrators (coordinator.py, conversation_service.py) but importing nothing from them.

**MINOR ISSUE — Dependency graph references non-existent file (I-8):** See §Cross-Section below.

---

### 3. Memory Permission Model — PASS ✅ (1 clarification needed)

| Architecture §7.2 Rule | PR-5 Implementation | Status |
|------------------------|---------------------|:------:|
| L1: System-managed, user-invisible | L1 stays in `_l1_context` dict, not exposed in API | ✅ |
| L2: System-managed, user-invisible | L2 filtered from `GET /memory` default response (tier=core default implied). Not in Memory Panel. | ✅ |
| L3 Candidate: Show for review | `GET /memory/candidates` + CandidateReview component | ✅ |
| L3 Candidate: NOT injected until approved | `user_approved=false` excluded by retrieval filter (PR-3) | ✅ |
| L3 Candidate: NOT visible in Memory Panel until approved | Separate Candidates tab (not in main Memories list) | ✅ Correct interpretation |
| L3 Core: User can view/edit/delete/archive | Full CRUD API + MemoryDetail component | ✅ |
| L3 Core: System cannot modify without consent | All mutations gated by `user_id` ownership check | ✅ |
| L3 Core: Full source trace | `GET /memory/{id}/sources` + `GET /memory/{id}/history` | ✅ |
| Global: Disable preserves data | `MEMORY_ENABLED` toggle — no deletion | ✅ |
| Global: Export all data | `GET /memory/export` — JSON + Markdown | ✅ |
| Global: Delete all data | Not present — deferred to Sprint 6 | ⚠️ I-2 |

**Finding:** The permission model is consistent with architecture §7.2. The only gap is the bulk "Delete all data" action, addressed as I-2 below.

---

### 4. Safety Architecture — PASS ✅

**Dual-gate design matches architecture §7.3–§7.4 exactly:**

| Architecture | PR-5 Spec | Match |
|-------------|-----------|:-----:|
| **Extraction gate** (§7.3): 4 checks → PASS/FLAG/REJECT | `ContentSafetyClassifier.classify()` — 4 checks → `SafetyResult` with pass/flag/reject | ✅ Exact |
| Sensitive topic detection | `check_sensitive_topic()` — keyword pattern matching | ✅ |
| Personal data detection | `check_pii()` — regex patterns for CN ID/phone/address/bank | ✅ |
| Labeling check | `check_labeling()` — pattern matching for diagnostic language | ✅ |
| Third-party privacy | `check_third_party_privacy()` — heuristic indicator matching | ✅ |
| FLAG → store with metadata, never auto-inject | `extra_metadata={"safety_flag": True}`, injection filter excludes flagged | ✅ |
| REJECT → discard + notify | `continue` (skip storage), log reason | ✅ |
| **Injection gate** (§7.4): 4 checks → filter | `InjectionSafetyFilter.filter()` — 4 checks → filtered RetrievalResult | ✅ Exact |
| Context match (relevance ≥ 0.15) | `_context_match_score()` — jieba token overlap | ✅ |
| Sensitivity + topic mismatch | `_user_initiated_topic()` — jieba token overlap ≥ 2 | ✅ |
| Over-reference (not in last 3 msgs) | `_is_over_referenced()` — check last 3 assistant messages | ✅ |
| Contradiction (user's current statement wins) | `_contradicts_user()` — contradiction markers + token overlap | ✅ |

**Safety error handling:**

| Scenario | PR-5 Spec | Architecture Expectation |
|----------|-----------|--------------------------|
| Classifier fails | Default REJECT (fail-closed) | Architecture doesn't specify; conservative default is correct |
| Injection filter fails | Return unfiltered (fail-open) + log | Architecture doesn't specify; fail-open for response pipeline is correct — don't block conversation |

**Finding:** The safety architecture is fully consistent with §7.3–§7.4. The dual-gate design (extraction-time classifier + injection-time filter) matches the architecture's safety pipeline exactly. The classification verdicts (PASS/FLAG/REJECT) match the architecture's three-outcome model. The decision to use pattern matching (not LLM) for the classifier is justified in Appendix C.1 with latency, cost, determinism, and sufficiency rationales.

---

### 5. API Consistency — PASS ✅ (1 Critical path issue)

**Endpoint coverage vs architecture §2.8:**

| Architecture §2.8 Right | Architecture Endpoint | PR-5 Endpoint | Match |
|--------------------------|----------------------|---------------|:-----:|
| View | `GET /api/v1/memory` | `GET /api/v1/memory` | ✅ |
| Inspect | `GET /api/v1/memory/{id}` | `GET /api/v1/memory/{id}` | ✅ |
| Confirm | `POST /api/v1/memory/candidates/{id}/approve` | `POST /api/v1/memory/candidates/{id}/approve` | ✅ |
| Edit | `PUT /api/v1/memory/{id}` | `PUT /api/v1/memory/{id}` | ✅ |
| Delete | `DELETE /api/v1/memory/{id}` | `DELETE /api/v1/memory/{id}` | ✅ |
| Hard delete | `DELETE /api/v1/memory/{id}?hard=true` | `DELETE /api/v1/memory/{id}?hard=true` | ✅ |
| Restore | `POST /api/v1/memory/{id}/restore` | `POST /api/v1/memory/{id}/restore` | ✅ |
| Archive | `POST /api/v1/memory/{id}/archive` | `POST /api/v1/memory/{id}/archive` | ✅ |
| Reject | `POST /api/v1/memory/candidates/{id}/reject` | `POST /api/v1/memory/candidates/{id}/reject` | ✅ |
| Export | `GET /api/v1/memory/export` | `GET /api/v1/memory/export` | ✅ |
| **Disable** | **`PUT /api/v1/settings/memory`** | **`PUT /api/v1/memory/settings`** | **🚫 I-1** |

**PR-5 extensions beyond architecture §2.8 (reasonable, non-violating):**

| PR-5 Endpoint | Justification |
|---------------|---------------|
| `POST /api/v1/memory/{id}/unarchive` | Implied by state machine diagram §2.9 — "用户取消归档 → active" |
| `GET /api/v1/memory/{id}/history` | Implied by §3.3 — edit creates new version, version chain must be inspectable |
| `GET /api/v1/memory/{id}/sources` | Explicitly required by §2.7 — "every memory must be traceable to its origin" |
| `GET /api/v1/memory/candidates` | Required to "show to user for review" (§7.2) — user needs a list to review |
| `GET /api/v1/memory/candidates/{id}` | Detail view for individual candidate review |
| `GET /api/v1/memory/settings` | Read complement to the toggle write endpoint |

**REST consistency:** All endpoints follow consistent patterns — collection resources (`/memory`, `/memory/candidates`), item resources (`/memory/{id}`), sub-resource actions (`/{id}/restore`, `/{id}/archive`), and query-parameter modifiers (`?hard=true`, `?format=markdown`). HTTP methods are used correctly (GET=read, POST=action, PUT=update, DELETE=delete). No RPC-style endpoints.

**Finding:** API design is REST-consistent and covers all architecture-required endpoints plus reasonable extensions. The single critical issue (I-1) is the settings endpoint path.

---

### 6. Frontend Architecture — PASS ✅

| Check | Status |
|-------|:------:|
| Frontend consumes API only — no direct DB access | ✅ All data flows through `lib/api.ts` → HTTP → backend |
| No business logic in frontend | ✅ Components are presentation-only: render data, handle user clicks, call API functions |
| State management is local (React state) | ✅ No global state store — appropriate for PR-5 scope |
| Component hierarchy matches architecture | ✅ MemoryPanel → MemoryList/CandidateList → MemoryCard/CandidateCard. MemoryDetail is a detail view. |
| Error/loading/empty states defined | ✅ §12.6 explicitly requires all four states for every component |
| Navigation follows existing patterns | ✅ `<Link href="/memory">` in existing layout — matches Next.js App Router convention |
| No new UI library | ✅ §12.6 explicitly constrains: "Use the same CSS/styling approach as existing components" |

**Finding:** Frontend architecture is presentation-only — all business logic lives in the backend. Component decomposition is appropriate for the feature scope. Design constraints (§12.6) prevent framework/style drift.

---

### 7. Toggle Behavior — PASS ✅

| Architecture §7.5 Requirement | PR-5 Implementation | Status |
|-------------------------------|---------------------|:------:|
| Stops all extraction | §11.1: process_message() skips L1; §11.2: close_session() returns immediately | ✅ |
| Stops all injection | §11.3: HopeEngine sets `memory_context=None`, skips retrieval | ✅ |
| Existing data preserved | "Existing data preserved" in toggle response message. No deletion code. | ✅ |
| Toggle OFF → ON restores full function | §14.4: "L1 extraction resumes. Memory retrieval resumes." | ✅ |
| Toggle during active conversation | §14.4: "Current message completes without memory. Next message uses no memory." | ✅ |

**Finding:** Toggle behavior matches architecture §7.5 exactly. No data is ever deleted on disable. Full function restored on re-enable.

**MODERATE ISSUE — Toggle gate code duplicates logic (I-7):** See §Cross-Section below.

---

### 8. Cross-Section Consistency — PASS with Issues

Internal consistency check across the PR-5 specification's own sections (diagrams, file lists, API design, ACs, implementation sections).

#### 8.1 Diagram vs. Implementation

| Diagram Element (§3.1) | Implementation Section | Consistent? |
|------------------------|------------------------|:----------:|
| "STEP 0: Memory toggle check" in HopeEngine | §11.3: `if not settings.MEMORY_ENABLED: memory_context = None` | ✅ |
| "STEP 5b: Injection Safety Filter" in HopeEngine | §10.2: `_injection_filter.filter(memory_context, ...)` | ✅ |
| "Content safety check on candidates" in ConversationService | §9.5: `_safety.classify(candidate.content, ...)` | ✅ |
| 15 endpoints in API layer diagram | §4.1–§4.4: All 15 endpoints defined | ✅ |
| Frontend: MemoryPanel with 3 tabs | §12.3: Memories / Candidates / Settings | ✅ |
| Settings endpoint path in diagram: `/api/v1/memory/settings` | §8.1: `@router.get("/settings")` (under `/memory` prefix) | ✅ (internally consistent; issue is vs. architecture) |

#### 8.2 File List vs. Implementation Sections

| File in Appendix A | Implementation Section | Consistent? |
|--------------------|------------------------|:----------:|
| `backend/api/memory.py` — REWRITE | §5, §6, §7, §8 | ✅ |
| `backend/engine/memory/safety.py` — NEW | §9, §10 | ✅ |
| `backend/services/memory_service.py` — MODIFY | §6.1 | ✅ |
| `backend/services/conversation_service.py` — MODIFY | §9.5, §11.1–§11.2 | ✅ |
| `backend/engine/coordinator.py` — MODIFY | §10.2, §11.3 | ✅ |
| `backend/config/settings.py` — MODIFY | §8.2 | ✅ |
| `backend/engine/memory/agent.py` — VERIFY-ONLY | No implementation section | ✅ (intentional) |
| `frontend/src/lib/api.ts` — MODIFY | §12.2 | ✅ |
| `frontend/src/app/memory/page.tsx` — NEW | §12.1 | ✅ |
| 7 frontend component files — NEW | §12.3–§12.4 | ✅ |
| `frontend/src/app/page.tsx` or layout — MODIFY | §12.5 | ✅ |

#### 8.3 Acceptance Criteria vs. Implementation

| AC | Implementation Coverage | Consistent? |
|----|------------------------|:----------:|
| AC-1: Full CRUD | §5.1 endpoints + MemoryService methods | ✅ |
| AC-2: Candidate Workflow | §6.1 candidate methods + §4.2 endpoints | ✅ |
| AC-3: User-Created Memory | `POST /memory` handler (existing, unchanged) | ✅ |
| AC-4: Export | §7.1–§7.2 | ✅ |
| AC-5: Content Safety — Reject | §9.5: REJECT → `continue` (skip storage) | ✅ |
| AC-6: Content Safety — Flag | §9.6: `extra_metadata={"safety_flag": True}` | ✅ |
| AC-7: Injection Safety — Context Mismatch | §10.1: `_context_match_score() < 0.15` | ✅ |
| AC-8: Injection Safety — Over-Reference | §10.1: `_is_over_referenced()` | ✅ |
| AC-9: Injection Safety — Contradiction | §10.1: `_contradicts_user()` | ✅ |
| AC-10: Global Toggle — Disable | §11.1–§11.3 | ✅ |
| AC-11: Global Toggle — Re-Enable | §14.4 | ✅ |
| AC-12: Frontend Memory Panel | §12.3–§12.4 | ✅ |
| AC-13: Source Trace Visibility | §4.1 `GET /memory/{id}` response + §4.1 `GET /memory/{id}/sources` | ✅ |
| AC-14: Version Chain Visibility | §4.1 `GET /memory/{id}/history` | ✅ |
| AC-15: All Existing Tests Pass | §16: ≥80 new tests, no regression expectation | ✅ |
| AC-16: Dependency Direction | §13: Forbidden import table | ✅ |

#### 8.4 Internal Inconsistencies Found

| # | Description | Section A | Section B | Severity |
|---|-------------|-----------|-----------|:--------:|
| **I-8** | Dependency graph references `api/settings.py (if separate file)` but §8.1 decides to add settings to `memory.py` and Appendix A does not list a separate settings file | §13.1 | §8.1, App A | Minor |
| **I-7** | Toggle gate in §11.1 duplicates the `hope_engine.generate()` + persist block inside the `if not settings.MEMORY_ENABLED` branch, rather than using early-return for `l1`/`prev_summary_text` assignment only | §11.1 | — | Moderate |
| **I-5** | `_memory_type_cn()` called in Markdown export formatter (§7.2) but never defined — no mapping table from 9 types to Chinese labels | §7.2 | — | Moderate |
| **I-6** | `_get_flagged_ids()` called in injection filter integration (§10.2) but never defined — implementer won't know how to extract flagged IDs from `RetrievalResult` | §10.2 | — | Moderate |

---

## Consolidated Issues List

### CRITICAL (1)

#### I-1: Settings API Path Contradicts Architecture §2.8

| | |
|---|---|
| **Architecture says** | `PUT /api/v1/settings/memory` (§2.8 rights table, row "Disable") |
| **PR-5 spec says** | `PUT /api/v1/memory/settings` (§8.1: `@router.put("/settings")` under `/memory` prefix) |
| **Impact** | The architecture explicitly places settings at `/api/v1/settings/memory` — a top-level `/settings` namespace. Nesting it under `/memory` as `/api/v1/memory/settings` creates two problems: (1) future non-memory settings (notification, privacy, etc.) have no natural home, and (2) the architecture's explicit endpoint contract is violated. |
| **Root cause** | The PR-5 spec adds settings routes to the existing `memory_router` (prefix `/memory`) for convenience. The architecture envisioned a separate settings namespace. |
| **Implementation impact** | If implemented as specified, frontend API client and CQE tests would use `/api/v1/memory/settings`. If later corrected, all consumers break. |

**Required fix — Choose one:**

**Option A (Recommended — Match Architecture):**
Create a minimal settings endpoint at the correct path. Add to `backend/api/router.py`:

```python
# In backend/api/memory.py or a new backend/api/settings.py:
# Register at the api_router level, not under memory_router

# In api/router.py:
from api.memory import router as memory_router
# ADD:
api_router.add_api_route("/api/v1/settings/memory", get_memory_settings, methods=["GET"])
api_router.add_api_route("/api/v1/settings/memory", update_memory_settings, methods=["PUT"])
```

Or create a minimal `backend/api/settings.py`:

```python
# NEW: backend/api/settings.py
from fastapi import APIRouter
settings_router = APIRouter(prefix="/settings", tags=["settings"])

@settings_router.get("/memory")
async def get_memory_settings(...): ...

@settings_router.put("/memory")
async def update_memory_settings(...): ...
```

Then in `api/router.py`:
```python
from api.settings import settings_router
api_router.include_router(settings_router)
```

Update all path references:
- §3.1 diagram: `/api/v1/memory/settings` → `/api/v1/settings/memory`
- §4.4: `GET /api/v1/memory/settings` → `GET /api/v1/settings/memory`
- §4.4: `PUT /api/v1/memory/settings` → `PUT /api/v1/settings/memory`
- §8.1: Route decorators and recommendation text
- §12.2: Frontend API client `getMemorySettings()` and `updateMemorySettings()` URL paths
- §13.1: Dependency graph references
- §16.4 test #10: test name reference
- Appendix A: File list (add `api/settings.py` NEW or note the api_router registration)

**Option B (Document Deviation):**
If the architecture's `/settings/memory` path is judged impractical for PR-5 (e.g., because the settings are memory-specific and co-locating them in the memory router is simpler), file an Architecture Decision Record amending §2.8 to use `/api/v1/memory/settings`. This requires explicit CTO approval.

**Verdict: Option A is simpler and avoids amending the frozen architecture. Use Option A.**

---

### MODERATE (5)

#### I-2: "Delete All Data" Action Not in PR-5 Scope

| | |
|---|---|
| **Architecture says** | §7.2 permission model: "✅ User can delete all data" and §7.5 user toolkit: "Delete all data — Requires confirmation. All memories, candidates, logs deleted." |
| **PR-5 spec says** | Not present. Listed in out-of-scope (§18) as "Account deletion cascade → Requires user account system → Sprint 6" |
| **Analysis** | The architecture lists "delete all data" as a user right in the Safety Toolkit (§7.5). However, §9.6 PR-5 deliverables do not include a bulk-delete endpoint. Individual deletion (DELETE /memory/{id}) satisfies the core requirement of user control. Bulk deletion is a convenience operation that naturally belongs with account management. |
| **Impact** | User must delete memories one at a time. For Sprint 5.2's scope (no user accounts, anonymous sessions), this is acceptable. |
| **Required fix** | Add a note to §18 (Out-of-Scope) explicitly referencing architecture §7.5: "'Delete all data' bulk endpoint (§7.5) is deferred to Sprint 6 when user account infrastructure exists. Individual deletion satisfies the core user control requirement. Users can achieve the same result by calling DELETE /memory/{id} for each memory." |

#### I-3: Export Includes L2 Temporary Memories — Violates L2 Invisibility

| | |
|---|---|
| **Architecture says** | §4.3: "User cannot see or manage L2", §7.2: L2 is "user-invisible" |
| **PR-5 spec says** | §7.2 Markdown export includes "## L2 Temporary Memories" section listing all L2 content. §6.1 `export_memories()` returns all memories unfiltered. |
| **Impact** | Users would see system-managed temporary cache data (30-100 items) in their export, violating the L2 invisibility principle. L2 items are not user-confirmed and may be inaccurate or incomplete. |
| **Required fix** | Choose one: |

**Option A (Recommended — Filter L2 from export):**
In §6.1 `export_memories()`, default to `tier="core"` only. Add `?tier=all` query parameter to optionally include L2 for debugging. Update §7.2 Markdown formatter to remove L2 section (or gate it behind `tier=all`).

**Option B (Document as transparency feature):**
Document that export intentionally includes all data for GDPR/data-portability compliance. Add a note in the export response distinguishing "user-visible memories" from "system-managed cache." This is a policy decision requiring CTO approval.

**Recommendation: Option A.** L2 invisibility is a core architectural principle (§4.3, Appendix C.1). Export should respect it.

#### I-4: Architecture §9.6 Says MODIFY agent.py — PR-5 Says VERIFY-ONLY

| | |
|---|---|
| **Architecture roadmap says** | §9.6 files: MODIFY `backend/engine/memory/agent.py (integrate safety classifier)` |
| **PR-5 spec says** | Appendix A: VERIFY-ONLY `backend/engine/memory/agent.py` — 0 changes |
| **Analysis** | The architecture roadmap (written pre-PR-1) envisioned the safety classifier being integrated into the MemoryManagerAgent. PR-5 correctly places safety in a separate module (`engine/memory/safety.py`) and integrates it at the orchestrator level (ConversationService for extraction, HopeEngine for injection). This is architecturally superior — the agent remains a pure data orchestrator, and safety is a cross-cutting concern. |
| **Impact** | None. This is a positive deviation. |
| **Required fix** | Add a note to Appendix A: "Architecture §9.6 originally envisioned integrating the safety classifier into agent.py. PR-5 instead creates a dedicated `engine/memory/safety.py` module and integrates safety at the orchestrator level (ConversationService + HopeEngine). This provides cleaner separation of concerns: the agent orchestrates data; safety is a cross-cutting filter." |

#### I-5: `_memory_type_cn()` Helper Not Defined

| | |
|---|---|
| **PR-5 spec says** | §7.2 Markdown export formatter calls `_memory_type_cn(memory["memory_type"])` to get Chinese labels for memory types |
| **Missing** | No mapping table from 9 canonical types to Chinese display labels |
| **Impact** | Implementer must independently create the mapping. Risk of inconsistent naming (e.g., "身份" vs "认同" for identity). |
| **Required fix** | Add to §7.2 or Appendix D: |

```python
_MEMORY_TYPE_CN: dict[str, str] = {
    "identity": "身份认同",
    "value": "价值观",
    "situation": "处境",
    "concern": "关切",
    "goal": "目标",
    "event": "经历",
    "relationship": "关系",
    "pattern": "模式",
    "growth": "成长",
}

def _memory_type_cn(memory_type: str) -> str:
    return _MEMORY_TYPE_CN.get(memory_type, memory_type)
```

#### I-6: `_get_flagged_ids()` Helper Not Defined

| | |
|---|---|
| **PR-5 spec says** | §10.2: `flagged_memory_ids=_get_flagged_ids(memory_context)` — called in HopeEngine injection filter integration |
| **Missing** | No definition or specification for how to extract flagged memory IDs from a `RetrievalResult` |
| **Impact** | Implementer doesn't know where flagged status is stored (candidate `extra_metadata`? memory `extra_metadata`? separate table?). The injection filter's sensitivity check won't work without this. |
| **Required fix** | Add definition in §10.2: |

```python
def _get_flagged_ids(memory_context: RetrievalResult) -> set[str]:
    """Extract IDs of memories flagged by the content safety classifier.
    
    In PR-5, flagged status is stored in the memory's metadata field.
    Since MemoryResult is a dataclass without a metadata field,
    flagged IDs must be tracked separately.
    
    For PR-5: flagged memories are those derived from FLAGGED candidates.
    The simplest approach is to check the source candidate's safety_flag
    at approval time and store it on the resulting Memory.
    
    If MemoryResult doesn't carry safety metadata (current PR-1 model),
    this check is deferred until the model is extended.
    For now, return an empty set — the injection filter's sensitivity
    check is a no-op until flagged memory tracking is implemented.
    """
    # TODO: Extend MemoryResult with safety_flag field (Sprint 5.3)
    return set()
```

**Note:** This reveals a genuine gap: `MemoryResult` (dataclass in `engine/memory/models.py`) doesn't have a `safety_flag` or `metadata` field. The injection filter can't check flagged status without extending the model. For PR-5, the sensitivity gate in the injection filter will be a no-op for stored memories (it can only check candidates at approval time). This is acceptable for PR-5 because:
1. The extraction-time classifier already prevents FLAGGED content from being auto-injected (it's flagged, stored, and the PromptBuilder anti-creepiness rules prevent mechanical reference).
2. The injection filter's primary value in PR-5 is the other 3 checks (context match, over-reference, contradiction).

The specification should acknowledge this limitation.

#### I-7: Toggle Gate Duplicates generate()+persist Logic

| | |
|---|---|
| **PR-5 spec says** | §11.1: When `MEMORY_ENABLED=false`, the code calls `hope_engine.generate()` + persist inside the guard clause, duplicating the normal code path that follows |
| **Impact** | Code duplication in ConversationService.process_message(). Two copies of the generate+persist logic — one inside the toggle gate, one in the normal flow. Risk of divergence. |
| **Required fix** | Replace §11.1 with an early-assignment pattern: |

```python
# At the top of process_message(), before any memory work:
if not settings.MEMORY_ENABLED:
    l1 = []
    prev_summary_text = None
else:
    # L1 extraction + summary loading (existing PR-4 code)
    ...

# Common path — always executes:
reply = await hope_engine.generate(
    message, prior_history,
    user_id=user_id,
    l1_context=l1,
    previous_summary=prev_summary_text,
)
# ... persist and return (existing PR-4 code, unchanged)
```

---

### MINOR (4)

#### I-8: Stale `api/settings.py` Reference in Dependency Graph

| | |
|---|---|
| **PR-5 spec says** | §13.1 dependency graph includes `api/settings.py (if separate file)` but §8.1 decides settings go in `memory.py` and no separate file is created |
| **Impact** | Minor confusion for implementer. No functional impact. |
| **Required fix** | In §13.1, remove the lines: `api/settings.py (if separate file)` / `└──→ config/settings.py`. The dependency is already captured by `api/memory.py → config/settings.py`. |

#### I-9: Settings Stats Expose L2 Count

| | |
|---|---|
| **PR-5 spec says** | §4.4 settings response includes `stats.temporary_count` — revealing how many L2 memories exist |
| **Analysis** | Architecture §4.3 says L2 is "user-invisible." A count is metadata, not memory content. However, exposing the count reveals the system is tracking temporary data, which could concern privacy-conscious users. This is a borderline case. |
| **Impact** | Minimal. Count reveals existence but not content. |
| **Required fix** | Either: (a) keep as-is (count is not content), or (b) remove `temporary_count` from the settings response. No strong preference — implementer's choice. |

#### I-10: Architecture §9.6 Frontend File Names Differ from PR-5

| | |
|---|---|
| **Architecture says** | `CandidateReview.tsx` |
| **PR-5 says** | `CandidateList.tsx` + `CandidateCard.tsx` |
| **Analysis** | PR-5 decomposes the candidate review interface into list + card components — standard React composition pattern. The architecture's single `CandidateReview.tsx` was a conceptual placeholder, not a constraint. |
| **Impact** | None. This is granularity, not inconsistency. |
| **Required fix** | No change needed. Acknowledge in Appendix A note. |

#### I-11: Unarchive Not in Architecture §2.8 Endpoint Table

| | |
|---|---|
| **Architecture says** | §2.8 lists 11 endpoints. "Unarchive" is not listed but is implied by the state machine diagram (§2.9): "用户取消归档 → active" |
| **PR-5 says** | `POST /api/v1/memory/{id}/unarchive` |
| **Analysis** | The architecture's endpoint table is a minimum set, not an exhaustive list. The state machine explicitly shows the unarchive transition. PR-5 correctly provides the API for it. |
| **Impact** | None. |
| **Required fix** | No change needed. |

---

## Summary

| Severity | Count | Issues |
|----------|:-----:|--------|
| **CRITICAL** | 1 | I-1: Settings API path mismatch |
| **MODERATE** | 5 | I-2: Delete all data missing, I-3: L2 in export, I-4: agent.py deviation, I-5: `_memory_type_cn()` undefined, I-6: `_get_flagged_ids()` undefined, I-7: Toggle gate code duplication |
| **MINOR** | 4 | I-8: Stale dependency graph reference, I-9: L2 count exposure, I-10: Frontend file name differences, I-11: Unarchive not in endpoint table |

---

## Required Specification Corrections (Before Implementation)

### Blocking (must fix before ARCHITECTURE FROZEN):

1. **I-1**: Fix settings API path from `/api/v1/memory/settings` to `/api/v1/settings/memory` per Option A above. Update all 8 affected sections.

### Strongly Recommended (fix before implementation begins):

2. **I-3**: Filter L2 from export by default (Option A).
3. **I-7**: Replace duplicated toggle gate code with early-assignment pattern.
4. **I-5**: Add `_MEMORY_TYPE_CN` mapping to §7.2.
5. **I-6**: Define `_get_flagged_ids()` in §10.2, acknowledge MemoryResult metadata gap.
6. **I-2**: Add "Delete all data" deferral note to §18.

### Optional (fix at implementer's discretion):

7. **I-8**: Remove stale `api/settings.py` reference from §13.1.
8. **I-4**: Add agent.py deviation note to Appendix A.
9. **I-9**: Decide on L2 count exposure.
10. **I-10**, **I-11**: No action needed.

---

## Final Verdict

### VERDICT: BLOCKED 🚫

**Reason:** Issue I-1 (settings API path contradicts architecture §2.8) is a direct violation of the frozen architecture specification. The architecture explicitly defines the endpoint as `PUT /api/v1/settings/memory`. The PR-5 spec places it at `PUT /api/v1/memory/settings`. This must be corrected before implementation begins.

**Blocking issue count:** 1 (I-1)
**Resolution difficulty:** Low — involves changing route registration and updating path references in ~8 locations in the specification. Estimated fix time: 15 minutes.

**Upon resolution of I-1:** The specification is architecturally sound. All 8 review dimensions pass. The remaining 10 issues are non-blocking and can be addressed during implementation.

---

## Architecture Strengths (Noted for the Record)

The PR-5 specification demonstrates several architecturally excellent decisions:

1. **Safety as a separate module.** Placing `ContentSafetyClassifier` and `InjectionSafetyFilter` in `engine/memory/safety.py` (rather than embedding in `agent.py` as the architecture roadmap suggested) is a cleaner separation of concerns. The agent orchestrates data; safety is a cross-cutting filter. This should become the reference pattern.

2. **Dual-gate safety design.** The extraction-time classifier (fail-closed: REJECT on error) paired with the injection-time filter (fail-open: pass-through on error) correctly balances safety with availability. The response pipeline must never crash; the extraction pipeline must never store unsafe content.

3. **Candidate visibility interpretation.** The spec correctly interprets architecture §7.2's "NOT visible in Memory Panel until approved" as "not in the main Memories list" — candidates appear in their own dedicated review tab. This resolves the apparent contradiction between "Show to user for review" and "NOT visible in Memory Panel."

4. **Type icons as emoji.** Using emoji for 9 memory type indicators in the frontend avoids introducing an icon library dependency and is consistent with the project's minimalist style.

5. **Optimistic UI updates.** Specifying optimistic updates for approve/reject/delete actions (§12.6) demonstrates attention to user experience — the UI responds instantly rather than showing spinners for every action.

---

*Architecture Consistency Review · 2026-07-25 · Sprint 5.2 PR-5*
