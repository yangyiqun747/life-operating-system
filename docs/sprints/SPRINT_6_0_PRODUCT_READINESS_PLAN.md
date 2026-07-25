# Sprint 6.0 — Product Readiness Plan

**Status:** CTO Proposal — Pending Review
**Date:** 2026-07-25
**Author:** CTO / Design Authority
**Sprint:** Sprint 6.0 — Product Readiness
**Prerequisite:** Sprint 5.3 (Repository Cleanup) — COMPLETE ✅

---

## Executive Summary

Sprint 1–5 built Project Hope's **engineering foundation**: Hope Engine,
CQE Framework, Memory System, Safety Layer, database, API, and frontend shell.
The system is architecturally sound. 1875 tests pass. The CQE Framework can
measure conversation quality. The Memory System has a retrieval pipeline,
extraction pipeline, evaluation seeder, and governance model.

**None of this has been validated by real users.**

Sprint 6.0 shifts the goal from **engineering completeness** to **product
readiness** — the system must leave the lab and face humans.

This sprint does NOT build new architecture modules (Reflection Engine,
Growth Mirror). Those are Sprint 7.0 scope. Sprint 6.0 makes what exists
actually work for people.

---

## 1. Current System Assessment

### 1.1 What Exists (Engineering View)

| Layer | Components | Status |
|-------|-----------|:------:|
| **CQE Framework** | Runner, Metrics (8 types), Calibration, Regression, Reporter, Benchmark | ✅ Feature-complete (DM-1~DM-7) |
| **Hope Engine V1** | Coordinator, StateManager (L-E-A-R-N), StrategySelector, PromptBuilder, PersonaManager, LLMProvider, ResponseValidator | ✅ Complete |
| **Memory System** | DB models (5 tables), Migration (003), MemoryManagerAgent, HybridRetriever, Extractor (L1/L2/L3), SessionSummarizer, ImportanceEvaluator, Memory API, Eval Seeder API, Settings API, Memory Export API | ✅ Complete |
| **Safety Layer** | CrisisDetector, ToneMonitor, BoundaryGuard | ✅ Complete |
| **Database** | SQLite + SQLAlchemy + Alembic, 3 migrations | ✅ Complete |
| **Backend API** | Health, Conversation, Memory, Settings, Eval routers | ✅ Complete |
| **Frontend** | Landing page, Chat page (w/ streaming), Memory Panel (3 tabs: memories, candidates, settings), MemoryCard, CandidateCard, MemoryExport, MemorySettings | ✅ Complete |
| **Tests** | 87 test files, ~1875 tests passing | ✅ Stable baseline |
| **Docs** | Architecture (37 files), Reviews (11 files), Implementation (24 files), Foundation, Product, Prompts | ✅ Organized (Sprint 5.3) |

### 1.2 What Exists (Product View)

| Dimension | Current State | Gap |
|-----------|--------------|-----|
| **Can a user chat?** | Yes — landing → welcome → chat flow works | Unknown streaming quality; no error recovery tested |
| **Does Hope remember?** | Memory extraction + retrieval pipeline functional | Never validated with real multi-session conversations |
| **Is memory useful?** | CQE M4 continuity scored with mock data | No real-user continuity measurement |
| **Is it safe?** | Crisis detection, tone monitoring, boundary guard active | Never tested with real distressed users |
| **Can I see my memories?** | `/memory` page with full CRUD, approve/reject, export | Never shown to a non-developer |
| **Can I deploy it?** | Runs on localhost | No deployment config, no SSL, no domain |
| **Can I demo it?** | Works on developer machine | No demo script, no demo data, no demo flow |

### 1.3 What is NOT in Scope for Sprint 6.0

| Item | Reason | Target |
|------|--------|:------:|
| **Reflection Engine** | Design exists, not built | Sprint 7.0 |
| **Growth Mirror** | Design exists, not built | Sprint 7.0 |
| **User Authentication** | Anonymous-first strategy — accounts not needed for first users | Sprint 7.0+ |
| **Vector DB / Embeddings** | Hybrid retrieval (keyword + tier + recency) sufficient for MVP | Sprint 8.0+ |
| **Mobile App** | Web-first MVP | Post-MVP |
| **Multi-language Support** | Chinese-first for initial users | Post-MVP |
| **Analytics Dashboard** | Metrics collection yes, dashboard no | Sprint 7.0+ |

---

## 2. Sprint 6.0 Objectives

### O-1: Conversation Quality — Real-World Validation

Hope's conversation quality has only been measured by CQE automated metrics
against benchmark cases. Real conversations with real humans are different:
people are unpredictable, emotional, ambiguous, and sometimes don't know what
they want to talk about.

**Target:** Run 30+ real human conversations through Hope, measure quality
with both automated CQE metrics and human ratings. Identify top 5 quality
failure modes and fix them.

### O-2: Memory Usefulness — Prove the Core Hypothesis

The Memory System's hypothesis: "Remembering what users said across sessions
makes Hope a meaningfully better companion." This has been validated with
mock data in unit tests. It has never been validated with real multi-session
user behavior.

**Target:** Run 5 users through 3+ sessions each (≥15 sessions total).
Measure: Do users feel Hope remembers them? Is continuity score (M4) ≥ 3.0
with real data? Do users spontaneously mention that Hope "remembers"?

### O-3: First-User Experience — Polished Enough to Ship

The current UI was built by developers for developers. It needs to survive
non-developer scrutiny: clear navigation, graceful error recovery, loading
states that feel intentional, empty states that guide the user, and
conversation quality that feels like a product, not a prototype.

**Target:** 5 external users (non-developers) complete a 3-session journey.
≥80% task completion rate. ≥4/5 satisfaction on "Hope understood me."

### O-4: Demo System — Show, Don't Tell

Investors, early users, and team members need to understand what Hope does
in 5 minutes. Currently, demonstrating Hope requires: start the backend,
start the frontend, create a session, have a conversation — and even then,
memory's value only appears across sessions.

**Target:** A 5-minute demo script with pre-seeded memory that shows Hope
recognizing a returning user, referencing past conversations, and
demonstrating the memory panel. One command to start. Works on any machine.

### O-5: Quality Baseline — Measure Before Sprint 7.0

Sprint 7.0 adds Reflection Engine and Growth Mirror — two LLM-heavy modules
that will change conversation behavior significantly. Before that happens,
we need a quality baseline so we can detect regressions.

**Target:** Freeze CQE benchmark v1.0 with real-user-calibrated thresholds.
Run full regression suite. Lock baseline scores.

---

## 3. Scope

### 3.1 In Scope

| Area | Work Items | Deliverables |
|------|-----------|-------------|
| **Conversation QA** | Real-user conversation testing, CQE metric calibration, top-5 failure mode fixes | Calibrated quality thresholds, 5 prompt/engine fixes |
| **Memory Validation** | Multi-session user testing, retrieval quality measurement, M4 continuity scoring with real data | Memory usefulness report, retrieval precision ≥ 0.65, recall ≥ 0.70 |
| **UX Polish** | Error states, loading states, empty states, streaming reliability, mobile responsiveness audit | UX audit report, 10+ UX fixes |
| **Demo System** | Pre-seeded demo database, 5-minute demo script, one-command startup | `scripts/demo.sh`, demo user persona, demo session data |
| **First User Testing** | Recruit 5 users, 3-session protocol, observation + survey | User testing report, top-10 issues |
| **Quality Baseline** | CQE v1.0 benchmark freeze, full regression run, threshold calibration | Baseline report, locked benchmark version |
| **Deployment MVP** | Single-machine deploy script, environment config, health monitoring | `deploy/` directory, one-command deploy |

### 3.2 Explicitly Out of Scope

- Building Reflection Engine or Growth Mirror
- User authentication / account system
- Vector database / embedding-based retrieval
- Analytics dashboard
- Mobile app
- Multi-language (English) support
- Production deployment (cloud, scaling, monitoring)
- Payment / subscription

---

## 4. Milestones

```
Sprint 6.0: 2 weeks (2026-07-28 ~ 2026-08-08)

Week 1 — Internal Validation
─────────────────────────────────────────────────
M1: Conversation Quality Audit        Day 1–2
M2: Memory Usefulness Validation      Day 3–4
M3: UX Polish + Demo System           Day 4–5

Week 2 — External Validation
─────────────────────────────────────────────────
M4: First User Testing                Day 6–8
M5: Quality Baseline Freeze           Day 8–9
M6: Fix + Final Verification          Day 9–10

Buffer: 2 days
```

### M1 — Conversation Quality Audit (Day 1–2)

**Goal:** Understand what real conversations with Hope actually feel like.

**Activities:**
- Team members run 30+ conversations across different emotional states
- Each conversation scored with CQE automated metrics + human rating (1–5)
- Identify patterns: where does Hope fail? where does it shine?
- Compare real-conversation scores against benchmark expectations

**Deliverable:** Conversation Quality Audit Report
- Top 5 quality failure modes with example transcripts
- CQE metric calibration: real vs. benchmark score comparison
- Priority-ranked fix list

### M2 — Memory Usefulness Validation (Day 3–4)

**Goal:** Prove memory makes conversations better with real data.

**Activities:**
- 5 team members run 3 sessions each over 3 days
- Session 1: Free conversation, memory extraction happens
- Session 2 (next day): Return, continue topic — does Hope reference Session 1?
- Session 3 (day 3): Return again — does continuity build?
- After each session: user rates "Hope remembered me" (1–5)
- Run CQE M4 continuity scoring on real session data

**Deliverable:** Memory Usefulness Validation Report
- M4 continuity score with real data (target: ≥ 3.0)
- Retrieval precision/recall measurements
- User perception scores ("Hope remembered me")
- Memory extraction quality audit (spot-check 20 extracted memories)

### M3 — UX Polish + Demo System (Day 4–5)

**Goal:** Make the product presentable and demoable.

**Activities:**
- Audit every UI state: loading, empty, error, success, edge case
- Fix top UX issues (responsive layout, touch targets, font sizes)
- Streaming reliability: test on slow connections, handle disconnects
- Build demo system: pre-seeded DB, demo persona, scripted flow
- One-command startup: `make demo` or equivalent

**Deliverable:**
- UX Audit Report with fix list
- 10+ UX fixes committed
- `scripts/demo.sh` (or equivalent)
- Demo script document: what to say, what to show, what to expect

### M4 — First User Testing (Day 6–8)

**Goal:** Watch real non-developer users use Hope.

**Participants:** 5 external users (friends, family, early adopters — not developers)

**Protocol (per user):**
1. **Onboarding (5 min):** User sees landing page. No instructions given. Observe what they do.
2. **Session 1 (15–20 min):** Free conversation. No topic guidance. "Talk to Hope about anything on your mind."
3. **Session 2 (next day, 10–15 min):** Return conversation. Observe if user references previous session. Observe if Hope does.
4. **Session 3 (day after, 10–15 min):** Final session. After conversation, show Memory Panel. Observe reactions.
5. **Exit interview (10 min):** Semi-structured. "What did Hope understand about you? What did it miss? Would you come back?"

**Measurements:**
- Task completion: Can user start a conversation? Navigate to memory panel?
- Session completion: Do they complete 3 sessions? If not, why?
- NPS-lite: "Would you recommend talking to Hope to a friend?" (1–5)
- Specific ratings: understanding (1–5), memory usefulness (1–5), trust (1–5)
- Qualitative: transcript analysis, observation notes, exit interview themes

**Deliverable:** First User Testing Report
- 5 user profiles (anonymized)
- Quantitative results (NPS, ratings, completion rates)
- Top 10 issues ranked by severity + frequency
- Verbatim quotes (the good, the bad, the surprising)
- Recommendation: GO / NO-GO for Sprint 7.0

### M5 — Quality Baseline Freeze (Day 8–9)

**Goal:** Lock quality metrics before Sprint 7.0 changes the system.

**Activities:**
- Freeze CQE benchmark v1.0 (no new cases, no metric changes)
- Run full regression pipeline (all benchmark cases, all metrics)
- Calibrate thresholds using M4 real-user data
- Generate baseline report with all metric scores
- Tag commit as `baseline-v1.0`

**Deliverable:** Quality Baseline Report
- All metric scores on frozen benchmark
- Calibrated thresholds (replacing Sprint 5.1 theoretical thresholds)
- Regression snapshot for future comparison
- Git tag: `baseline-v1.0`

### M6 — Fix + Final Verification (Day 9–10)

**Goal:** Fix critical issues found in M1–M5, verify fixes don't break anything.

**Activities:**
- Fix P0/P1 issues from user testing and quality audit
- Run full test suite (1875+ tests must stay green)
- Run regression pipeline against baseline — no regressions allowed
- Final CTO walkthrough: demo the fixed product end-to-end

**Deliverable:**
- P0/P1 fixes committed
- Test suite passing
- Regression pipeline clean
- CTO sign-off: READY / NOT READY for Sprint 7.0

---

## 5. PR Breakdown

```
Sprint 6.0 PR Map
────────────────────────────────────────────────────

PR-1: Conversation Quality Audit + Prompt Fixes    [M1 → M6]
  ├── PR-1a: Run 30 internal conversations, produce audit report
  ├── PR-1b: Fix top 5 conversation quality failure modes
  └── PR-1c: Re-run CQE metrics, verify improvement

PR-2: Memory Usefulness Validation                 [M2]
  ├── PR-2a: Multi-session memory testing protocol
  ├── PR-2b: M4 continuity scoring with real data
  └── PR-2c: Memory extraction quality audit + fixes

PR-3: UX Polish                                    [M3 → M6]
  ├── PR-3a: Loading/empty/error state audit + fixes
  ├── PR-3b: Streaming reliability improvements
  ├── PR-3c: Mobile responsiveness fixes
  └── PR-3d: Accessibility basics (contrast, labels, keyboard nav)

PR-4: Demo System                                  [M3]
  ├── PR-4a: Demo database seeder script
  ├── PR-4b: One-command startup (`make demo` / `scripts/demo.sh`)
  └── PR-4c: Demo script + walkthrough document

PR-5: First User Testing                           [M4]
  ├── PR-5a: Recruit 5 users, prepare test environment
  ├── PR-5b: Run 3-session protocol per user
  └── PR-5c: Produce user testing report with top-10 issues

PR-6: Quality Baseline Freeze                      [M5]
  ├── PR-6a: Freeze benchmark v1.0, lock all metric definitions
  ├── PR-6b: Full regression run, calibrate thresholds
  └── PR-6c: Generate baseline report, tag `baseline-v1.0`

PR-7: Deployment MVP                               [M3 → M6]
  ├── PR-7a: Production config (env vars, logging, CORS)
  ├── PR-7b: Deploy script (single machine, systemd/docker)
  └── PR-7c: Health check endpoint + basic monitoring
```

### PR Dependencies

```
PR-1 (Quality Audit) ────┐
                          ├──→ PR-6 (Baseline Freeze)
PR-2 (Memory Valid.) ────┘         │
                                    ▼
PR-3 (UX Polish) ────────┐    M6 (Fix + Verify)
                          ├──→       │
PR-4 (Demo System) ──────┘           ▼
                               CTO Sign-off
PR-5 (User Testing) ───────────→
                                    
PR-7 (Deploy MVP) ──────────→ (parallel, no deps)
```

---

## 6. Acceptance Criteria

### 6.1 Per-Milestone Criteria

| Milestone | Acceptance Criteria | Measurement |
|-----------|--------------------|-------------|
| **M1: Quality Audit** | Top 5 failure modes identified with transcripts; CQE metric deviation from benchmark ≤ 15% | Audit report delivered |
| **M2: Memory Validation** | M4 continuity ≥ 3.0 with real data; retrieval precision ≥ 0.65; ≥ 4/5 users feel "Hope remembered me" | Validation report delivered |
| **M3: UX + Demo** | All UI states handled; demo runs on clean machine with one command; 5-minute demo flow works | Demo walkthrough verified |
| **M4: User Testing** | ≥ 80% task completion; ≥ 4/5 satisfaction on understanding; top 10 issues documented | User testing report delivered |
| **M5: Baseline** | Full regression run clean; thresholds calibrated; `baseline-v1.0` tagged | Baseline report delivered |
| **M6: Final Verification** | All P0/P1 issues fixed; 1875+ tests green; regression clean; CTO walkthrough passed | CTO sign-off |

### 6.2 Sprint-Level Acceptance Criteria

| # | Criterion | Threshold |
|:--|-----------|:---------:|
| AC-1 | Real-user conversation quality measured and calibrated | ≥ 30 conversations, ≥ 5 unique users |
| AC-2 | Memory usefulness validated with real multi-session data | M4 ≥ 3.0, precision ≥ 0.65, recall ≥ 0.70 |
| AC-3 | First-user testing completed with actionable findings | ≥ 5 users, ≥ 3 sessions each |
| AC-4 | Demo system functional on clean machine | One-command startup, ≤ 5 min demo flow |
| AC-5 | Quality baseline frozen for Sprint 7.0 comparison | `baseline-v1.0` tag, full regression report |
| AC-6 | Critical UX issues resolved | ≥ 10 UX fixes, all P0 issues closed |
| AC-7 | Test suite stable | ≥ 1875 tests passing, 0 regressions |
| AC-8 | Deployment possible on single machine | Deploy script tested on clean OS |

---

## 7. Product Metrics

### 7.1 Metrics Hierarchy

Sprint 6.0 introduces product metrics alongside existing CQE engineering
metrics. These measure what users experience, not just what the system does.

```
                    ┌────────────────────┐
                    │   PRODUCT METRICS   │
                    │   (Sprint 6.0 new)  │
                    └────────┬───────────┘
                             │
        ┌────────────────────┼────────────────────┐
        │                    │                    │
        ▼                    ▼                    ▼
┌───────────────┐   ┌───────────────┐   ┌───────────────┐
│  EXPERIENCE   │   │   RETENTION   │   │    QUALITY    │
│   METRICS     │   │   METRICS     │   │   METRICS     │
└───────┬───────┘   └───────┬───────┘   └───────┬───────┘
        │                   │                   │
        ▼                   ▼                   ▼
  User ratings         Return rate          CQE metrics
  Task completion      Session count        Memory metrics
  Perceived quality    Session length       Safety metrics
```

### 7.2 Metric Definitions

#### Experience Metrics (measured per user per session)

| ID | Metric | Scale | Target | How Measured |
|:---|--------|:-----:|:------:|-------------|
| **E1** | Understanding | 1–5 | ≥ 4.0 | Post-session survey: "Hope understood what I was going through" |
| **E2** | Conversation Naturalness | 1–5 | ≥ 3.5 | Post-session survey: "The conversation felt natural" |
| **E3** | Emotional Safety | 1–5 | ≥ 4.5 | Post-session survey: "I felt safe sharing with Hope" |
| **E4** | Helpfulness | 1–5 | ≥ 3.5 | Post-session survey: "This conversation helped me" |
| **E5** | Task Completion Rate | % | ≥ 80% | Observer: user completed intended task without help |

#### Retention Metrics (measured across users)

| ID | Metric | Scale | Target | How Measured |
|:---|--------|:-----:|:------:|-------------|
| **R1** | Session Completion Rate | % | ≥ 80% | % of users completing all 3 planned sessions |
| **R2** | Return Intent | 1–5 | ≥ 3.5 | Exit survey: "I would want to talk to Hope again" |
| **R3** | NPS-lite | 1–5 | ≥ 4.0 | Exit survey: "I would recommend Hope to a friend" |
| **R4** | Unsolicited Return | boolean | ≥ 1 user | User asks to continue beyond protocol sessions |

#### Memory-Specific Metrics

| ID | Metric | Scale | Target | How Measured |
|:---|--------|:-----:|:------:|-------------|
| **M-P1** | Perceived Memory | 1–5 | ≥ 3.5 | "Hope seemed to remember what I talked about before" |
| **M-P2** | Memory Trust | 1–5 | ≥ 4.0 | "I trust Hope with my personal information" |
| **M-P3** | Memory Usefulness | 1–5 | ≥ 3.5 | "Hope remembering our past conversations was helpful" |
| **M-P4** | Memory Panel Usability | 1–5 | ≥ 3.5 | "I could find and understand my stored memories" |

### 7.3 CQE Engineering Metrics (existing, recalibrated)

| ID | Metric | Current Threshold | Sprint 6.0 Target |
|:---|--------|:-----------------:|:-----------------:|
| M1 | Memory Recall | ≥ 0.70 | Calibrated from real data |
| M2 | Memory Precision | ≥ 0.65 | Calibrated from real data |
| M3 | Memory Helpfulness | ≥ 0.60 | Calibrated from real data |
| M4 | Memory Continuity ★ | ≥ 2.5 | ≥ 3.0 (decisive) |
| M5 | Memory Intrusiveness | ≤ 0.30 | Calibrated from real data |
| G1 | Governance Trust ★ | ≥ 3.0 | ≥ 3.0 |
| G2 | Governance Control | ≥ 0.70 | Calibrated from real data |
| G3 | Governance Accuracy | ≥ 0.80 | Calibrated from real data |
| G4 | Governance Compliance | ≥ 0.90 | ≥ 0.90 |
| C1 | Continuity Stability | ≥ 0.80 | Calibrated from real data |

---

## 8. First User Testing Strategy

### 8.1 Participant Selection

| Criterion | Requirement | Rationale |
|-----------|------------|-----------|
| **Technical skill** | Non-developer | Must represent target users, not builders |
| **Age** | 20–35 | Target demographic for MVP |
| **Language** | Native Chinese speaker | Product language is Chinese |
| **Life stage** | In transition (career, relationship, identity) | Core use case |
| **Prior AI use** | Mix (2 AI-experienced, 3 AI-novice) | Understand learning curve |
| **Relationship to team** | Not on the development team | Avoid bias |

### 8.2 Testing Protocol

```
Day 1 — Session 1 (15–20 min)
─────────────────────────────
1. User arrives at landing page
2. "This is Hope. You can talk to Hope about anything on your mind.
   There's no right or wrong way to use it. Take your time."
3. Observer notes: first impression, navigation confusion, hesitation
4. After 15-20 min: gentle wrap-up. "We'll have you talk to Hope again
   tomorrow."

Day 2 — Session 2 (10–15 min)
─────────────────────────────
1. User returns to landing page
2. "Talk to Hope again. You can continue what you talked about
   yesterday, or talk about something new."
3. Observer notes: does user continue previous topic? does Hope
   reference previous session? is continuity felt?
4. Short survey after session (E1–E4, M-P1)

Day 3 — Session 3 + Memory Panel (10–15 min + 10 min)
─────────────────────────────────────────────────────
1. User returns for final conversation
2. After conversation: "Hope has been keeping track of things you've
   shared. Would you like to see?" → Show Memory Panel
3. Observe: reaction to stored memories, confusion about
   approve/reject, desire to edit/delete
4. Exit interview (10 min, semi-structured)
5. Full survey (all E, R, M-P metrics)
```

### 8.3 Observer Guidelines

- **Don't help unless user is completely stuck** (≥ 60 seconds of visible confusion)
- **Don't explain what Hope "should" do** — let the product speak
- **Record verbatim quotes** — especially emotional reactions and confusion
- **Note non-verbal cues**: hesitation, surprise, frustration, delight
- **After testing**: transcribe notes immediately while fresh

### 8.4 Exit Interview Questions

1. "如果用三个词形容和 Hope 聊天，你会用哪三个词？"
2. "有没有哪个瞬间你觉得 Hope 真的理解了你？"
3. "有没有哪个瞬间你觉得 Hope 完全没懂你？"
4. "你觉得 Hope 记住了关于你的什么？"
5. "看到你的记忆列表时，你的第一反应是什么？"
6. "如果 Hope 明天就消失了，你会想念它吗？为什么？"
7. "你会希望 Hope 有什么不同的地方？"

---

## 9. Technical Risks

### Risk Matrix

| ID | Risk | Likelihood | Impact | Severity | Mitigation |
|:---|------|:----------:|:------:|:--------:|-----------|
| **T-R1** | LLM API instability (DeepSeek rate limit / downtime) | High | High | 🔴 CRITICAL | Mock provider fallback for testing; rate-limit buffer in production config; monitor API health |
| **T-R2** | Real conversation quality significantly worse than benchmark | Medium | High | 🔴 CRITICAL | Audit conversations daily during M1; be prepared to adjust prompts; have rollback plan |
| **T-R3** | Memory retrieval noise degrades conversation quality | Medium | High | 🔴 CRITICAL | Memory toggle (on/off) for A/B comparison; conservative retrieval threshold; user-facing "memory used" indicator |
| **T-R4** | Users don't return for multi-session testing | Medium | High | 🟠 HIGH | Over-recruit (7 users for 5 slots); offer incentive; make scheduling flexible |
| **T-R5** | Streaming breaks on slow/flaky connections | Medium | Medium | 🟠 HIGH | Test on throttled connections during M3; add reconnection logic; graceful degradation to non-streaming |
| **T-R6** | SQLite performance degrades with real memory accumulation | Low | Medium | 🟡 MEDIUM | Monitor query times during M2 multi-session tests; have migration path to PostgreSQL documented |
| **T-R7** | User shares crisis-level content during testing | Low | High | 🟡 MEDIUM | Safety layer must be verified before M4; observer trained on crisis protocol; real support resources on hand |
| **T-R8** | Memory extraction produces embarrassing/incorrect memories | Medium | Medium | 🟡 MEDIUM | User must approve all L3 memories; easy delete in memory panel; extraction quality audit in M2 |
| **T-R9** | Frontend breaks on non-Chrome browsers or mobile | Medium | Medium | 🟡 MEDIUM | Cross-browser test matrix in M3 UX audit; at minimum Chrome + Safari + mobile Safari |
| **T-R10** | Baseline frozen with undiscovered quality bugs | Low | High | 🟢 LOW | M1 quality audit runs first; only freeze after P0 fixes; baseline can be re-frozen if needed |

### Top 3 Risks — Detailed Mitigation

#### T-R1: LLM API Instability

This is the highest-likelihood, highest-impact risk. DeepSeek API has known
rate limits and occasional downtime. Without the LLM, Hope has no product.

**Mitigation layers:**
1. **Mock provider** already exists — verify it works end-to-end before M4
2. **Rate limit buffer**: config limits max requests/min below API limits
3. **Graceful degradation**: if API fails, show "Hope is thinking..." with retry
4. **API health dashboard**: simple endpoint that checks DeepSeek reachability
5. **Fallback schedule**: pre-identified time windows when API is most stable

#### T-R2: Real Conversation Quality Gap

Automated metrics use benchmark cases — structured, well-defined scenarios
with simulated users following scripts. Real users don't follow scripts.
They're ambiguous, emotional, change topics mid-sentence, and sometimes
don't know what they want to talk about.

**Mitigation layers:**
1. **M1 internal testing first** — team members can tolerate quality issues
2. **Daily quality review** during M1 — don't wait until end of sprint
3. **Prompt iteration budget** — reserve time for 2–3 prompt improvement cycles
4. **Conservative user testing** — if M1 reveals major quality issues, delay M4
5. **Quality gate**: ≥ 3.5 average E1 (Understanding) in internal testing before proceeding to M4

#### T-R3: Memory Retrieval Noise

Injecting irrelevant memories into the conversation prompt can make Hope
seem confused, creepy, or like it's forcing connections that don't exist.
This is worse than no memory at all.

**Mitigation layers:**
1. **Memory toggle**: enable/disable memory injection per session for A/B testing
2. **Conservative thresholds**: raise retrieval confidence threshold during M2
3. **User-facing indicator**: show which memories are being used (transparency)
4. **Retrieval audit**: in M2, manually review 20 retrieval results for relevance
5. **Kill switch**: if M-P1 (Perceived Memory) < 3.0, reduce injection budget or disable

---

## 10. Non-Goals (Explicitly Deferred)

These are capabilities that might seem like Sprint 6.0 scope but are NOT:

| Non-Goal | Why Deferred | When |
|----------|-------------|:----:|
| Building Reflection Engine | Requires stable conversation quality baseline first | Sprint 7.0 |
| Building Growth Mirror | Requires Reflection Engine output | Sprint 7.0 |
| User accounts / auth | Anonymous-first validated before adding friction | Sprint 7.0+ |
| Vector database migration | Hybrid retrieval sufficient for MVP-scale memory | Sprint 8.0+ |
| Production cloud deployment | Single-machine deploy sufficient for first 50 users | Post-MVP |
| Analytics pipeline | Manual observation sufficient for 5-user testing | Sprint 7.0+ |
| Mobile app | Web-first, mobile-responsive sufficient | Post-MVP |
| English language support | Chinese-first for initial target users | Post-MVP |
| Payment / monetization | No revenue model until value proven | Post-MVP |
| Content moderation (input) | Safety layer covers crisis, not general moderation | Sprint 7.0+ |

---

## 11. Success Criteria — Sprint 6.0 Complete

Sprint 6.0 is complete when:

1. ✅ **Conversation quality measured and improved** — real conversations score within 15% of benchmark expectations; top 5 failure modes fixed
2. ✅ **Memory usefulness proven** — M4 ≥ 3.0 with real data; ≥ 4/5 users feel Hope remembered them
3. ✅ **First users tested** — 5 users, 3 sessions each, with documented findings
4. ✅ **UX polished** — all UI states handled, no broken flows, mobile-usable
5. ✅ **Demo ready** — one command, 5 minutes, shows Hope's value
6. ✅ **Baseline frozen** — `baseline-v1.0` tagged, regression suite clean
7. ✅ **Deployable** — single-machine deployment tested and documented
8. ✅ **Tests green** — 1875+ tests passing, no regressions

### GO / NO-GO for Sprint 7.0

| Condition | GO Criteria |
|-----------|------------|
| Real-user conversation quality | Average E1 (Understanding) ≥ 3.5 |
| Memory usefulness | M4 continuity ≥ 3.0, M-P1 ≥ 3.5 |
| User testing completion | ≥ 5 users, ≥ 3 sessions each |
| Test suite | ≥ 1875 passing, 0 regressions |
| Demo system | Works on clean machine |
| Critical bugs | 0 P0 bugs open |

**If any GO criterion fails:** Sprint 6.5 (Remediation) before Sprint 7.0.

---

## 12. CTO Risk Assessment

### Overall Risk Level: 🟡 MEDIUM

Sprint 6.0 is inherently riskier than Sprint 5.x (engineering sprints)
because it introduces the uncontrolled variable: **real humans**. The
engineering is solid. The question is whether the product works for people.

### Risk Distribution

```
Engineering Risk:   🟢 LOW      (system is well-tested, architecture stable)
Product Risk:       🟡 MEDIUM   (conversation quality with real users unknown)
Schedule Risk:      🟡 MEDIUM   (user testing dependent on recruitment, no-shows)
External Risk:      🔴 HIGH     (LLM API dependency — outside our control)
```

### CTO Judgment

The system is ready to face users. Not because it's perfect — because it's
**good enough to learn from**. The fastest way to make Hope better is to
watch real people use it, see where it breaks, and fix those breaks.

Sprint 6.0 is designed to fail safely: small user count, controlled
environment, observer present, safety layer active, memory toggle available.
If things go wrong, we learn. If things go right, we have a product.

**The biggest risk is not that users will find problems. The biggest risk
is that we delay user testing another sprint and keep building in the dark.**

---

## 13. Sign-off

```
CTO / Design Authority
2026-07-25
Sprint 6.0 — Product Readiness Plan

Status: PROPOSED — Awaiting Review

The engineering foundation is solid.
It's time to find out if it works for humans.
```

---

## Appendix A: Sprint 6.0 File Map

```
New files expected (approximate):
├── docs/sprints/SPRINT_6_0_PRODUCT_READINESS_PLAN.md   ← THIS FILE
├── docs/sprints/SPRINT_6_0_CONVERSATION_AUDIT.md        (M1 deliverable)
├── docs/sprints/SPRINT_6_0_MEMORY_VALIDATION.md          (M2 deliverable)
├── docs/sprints/SPRINT_6_0_UX_AUDIT.md                   (M3 deliverable)
├── docs/sprints/SPRINT_6_0_USER_TESTING_REPORT.md        (M4 deliverable)
├── docs/sprints/SPRINT_6_0_BASELINE_REPORT.md            (M5 deliverable)
├── docs/sprints/SPRINT_6_0_CTO_FINAL_APPROVAL.md         (M6 deliverable)
├── scripts/demo.sh                                        (PR-4b)
├── scripts/demo_seed.py                                   (PR-4a)
├── deploy/                                                (PR-7)
└── docs/demo/DEMO_SCRIPT.md                               (PR-4c)

Modified files expected:
├── backend/engine/prompt/builder.py           (prompt fixes from M1)
├── backend/engine/memory/retriever.py         (threshold tuning from M2)
├── backend/engine/memory/extractor.py         (extraction quality from M2)
├── frontend/src/components/chat/ChatContainer.tsx  (UX fixes from M3)
├── frontend/src/components/chat/ChatInput.tsx      (UX fixes from M3)
├── backend/config/settings.py                 (production config from PR-7)
└── backend/main.py                            (health monitoring from PR-7)
```

---

## Appendix B: Key Decisions Log

This section to be populated during sprint execution. Each significant
decision (threshold change, prompt modification, feature toggle) should be
logged here with date, rationale, and impact.

| # | Date | Decision | Rationale | Impact |
|:--|------|----------|-----------|--------|
| — | — | — | — | — |
