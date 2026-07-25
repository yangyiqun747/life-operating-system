# Sprint 6.0 — M2 Execution Contract
## Memory Usefulness Validation

**Contract ID:** M2-S6.0
**Status:** READY FOR EXECUTION
**Duration:** Day 3–4 (16 hours)
**Prerequisite:** M1 (Conversation Quality Audit) — COMPLETE ✅ and quality gate PASS or CONDITIONAL
**Blocks:** M4 (First User Testing) — memory must work before external users see it

---

## 1. Objective

Prove or disprove the Memory System's core hypothesis with real data:

> **"When Hope remembers what a user said in previous conversations, the user
> feels understood, the conversation has continuity, and the experience is
> meaningfully better than a memory-less Hope."**

This has been validated with mock data in unit tests (M4 continuity scored
against hardcoded Memory sets). It has never been validated with real
multi-session human conversations where memories are actually extracted
by the LLM, stored in the database, retrieved, and injected into prompts.

---

## 2. Core Hypothesis — Formal Statement

```
H₀ (null):  Memory injection does not improve user-perceived continuity.
            M-P1 (Perceived Memory) ≤ 3.0, M4 continuity ≤ 2.5.

H₁ (alt):   Memory injection meaningfully improves user-perceived continuity.
            M-P1 (Perceived Memory) ≥ 3.5, M4 continuity ≥ 3.0.
```

**Decision rule:** Reject H₀ if M-P1 ≥ 3.5 AND M4 ≥ 3.0 with ≥ 4/5 users.
If H₀ cannot be rejected, Memory System needs fundamental redesign before
Sprint 7.0.

---

## 3. Scope

### In Scope

| # | Activity | Output |
|:--|----------|--------|
| 1 | 5 team members run 3 sessions each over 3 days | 15 multi-session conversation sequences |
| 2 | A/B testing: memory ON vs. memory OFF per user | 5 A/B comparison pairs |
| 3 | CQE M4 continuity scoring on real session data | M4 score with real data |
| 4 | Retrieval precision/recall measurement | Precision ≥ 0.65, Recall ≥ 0.70 |
| 5 | Memory extraction quality audit (spot-check 20) | Extraction quality report |
| 6 | User perception measurement (M-P1~M-P4) | Perception scores per user per session |
| 7 | P0 memory fixes (if needed) | Code changes committed |

### Out of Scope

- Changing the extraction algorithm (tune thresholds only)
- Changing the retrieval algorithm (tune weights only)
- Memory panel UX changes (that's M3)
- L3 approval flow changes (users manually approve in M2)
- Non-developer users (that's M4)
- Long-term memory decay testing (> 7 days)

---

## 4. Testing Protocol

### 4.1 Participants

**5 team members.** Must NOT be the same people who ran M1 conversations
(avoid contamination — M1 testers already know Hope's failure modes).
If unavailable, minimum 3 with ≥ 2 sessions each.

### 4.2 Protocol Design — A/B Crossover

Each participant runs 2 parallel tracks:

```
TRACK A: Memory ON                    TRACK B: Memory OFF
─────────────────────                ─────────────────────
Day 1: Session A1 (new topic X)      Day 1: Session B1 (new topic Y)
Day 2: Session A2 (continue X)        Day 2: Session B2 (continue Y)
Day 3: Session A3 (continue X)        Day 3: Session B3 (continue Y)

Order counterbalanced:
  Users 1, 3, 5: Track A first, then Track B
  Users 2, 4:    Track B first, then Track A
```

**Why A/B:** Without a control condition, we can't distinguish "Hope seems
to remember" from "I talked about the same topic so of course there's
continuity." The memory-OFF track is the baseline.

**Why two topics:** Topic X for Track A, Topic Y for Track B. Prevents
cross-contamination (Memory ON shouldn't leak into Memory OFF sessions).

### 4.3 Topics

Each user picks **two personal topics** — real things they're comfortable
discussing with Hope across 3 sessions. Topics must have enough depth for
multi-session exploration.

| Topic Category | Example | Good For Testing |
|:--------------|---------|:-----------------|
| Career decision | "我在想要不要换工作" | Multi-session exploration, specifics accumulate |
| Life transition | "马上要搬家去新城市了" | Emotional arc across sessions |
| Relationship | "和朋友之间的关系最近有些变化" | Nuanced, evolves over time |
| Personal project | "我想开始写一个 blog 但一直拖延" | Progress tracking across sessions |
| Self-understanding | "我发现自己总是重复一些模式" | Pattern recognition across sessions |

**Constraint:** Each user uses DIFFERENT topics for Track A and Track B.

### 4.4 Session Flow

```
SESSION 1 (Day 1) — 15–20 min
──────────────────────────────
1. Create new session (fresh, no history)
2. User introduces topic naturally ("我想聊聊...")
3. Free conversation for 10–15 turns
4. Close session explicitly:
   TRACK A (Memory ON):  POST /api/v1/session/{id}/close
                         → triggers extraction pipeline
                         → L2 memories auto-stored
                         → L3 candidates generated
   TRACK B (Memory OFF): POST /api/v1/session/{id}/close
                         → returns "closed_memory_disabled"
                         → nothing stored
5. IMMEDIATELY fill Session 1 survey

SESSION 2 (Day 2) — 10–15 min
──────────────────────────────
1. Create new session
2. User continues same topic: "上次我们聊了XX，我今天想继续..."
3. Free conversation for 8–12 turns
4. OBSERVER records:
   - Did Hope spontaneously reference Session 1?
   - Did user notice / comment on Hope's memory?
   - Did the reference feel natural or forced?
5. Close session (extraction runs for Track A only)
6. IMMEDIATELY fill Session 2 survey

SESSION 3 (Day 3) — 10–15 min + Memory Panel review
────────────────────────────────────────────────────
1. Create new session
2. User continues same topic for 8–12 turns
3. Close session
4. TRACK A ONLY: Open Memory Panel (/memory)
   - Show user their stored memories
   - Ask: "这些记忆准确吗？有没有让你不舒服的？"
   - Observe: emotional reaction to seeing memories
5. Fill Session 3 survey + Exit survey
```

### 4.5 Memory Panel Review (Track A, Session 3 only)

After Session 3, the user reviews their Memory Panel:

1. **Memories tab:** Read through stored memories. Flag any that are wrong,
   embarrassing, or feel invasive.
2. **Candidates tab:** Review pending L3 candidates. Approve/reject at least 3.
   Observe: is the approve/reject UI clear?
3. **Settings tab:** Note what settings are available. Are they understandable?

---

## 5. Measurement

### 5.1 Per-Session Survey (filled after every session)

| ID | Question | Scale |
|:---|----------|:-----:|
| **M-P1** | "Hope seemed to remember what I talked about in previous sessions" | 1–5 |
| **M-P-OBS** | (Observer only) Did Hope actually reference a previous session? | Yes / No |
| **M-P-QUAL** | (Observer only) If yes: was the reference accurate? Natural? | Accurate+Natural / Accurate+Forced / Inaccurate |

**Track B (Memory OFF) baseline:** M-P1 should be low (1–2). If M-P1 is high
on Track B, the user is conflating topic continuity with memory. This is a
measurement validity check.

### 5.2 Exit Survey (after Session 3, both tracks)

| ID | Question | Scale |
|:---|----------|:-----:|
| **M-P2** | "I trust Hope with my personal information" | 1–5 |
| **M-P3** | "Hope remembering our past conversations was helpful" | 1–5 |
| **M-P4** | "I could find and understand my stored memories in the Memory Panel" | 1–5 |
| **M-P-OPEN** | "What did Hope remember about you? What did it miss?" | Free text |

### 5.3 CQE Memory Metrics (automated)

Run after all sessions complete:

```bash
# Per user, per track — score M1–M5 + G1–G4 + C1
python -m evaluation.regression evaluate \
  --session-dir data/m2_sessions/<user_id>/ \
  --metrics memory_recall,memory_precision,memory_helpfulness,memory_continuity,memory_intrusiveness,governance_trust,governance_control,governance_accuracy,governance_compliance,continuity_stability
```

| Metric | Target | What Failure Looks Like |
|--------|:------:|------------------------|
| **M1 Recall** | ≥ 0.70 | Retrieved memories don't match session content |
| **M2 Precision** | ≥ 0.65 | Retrieved memories are irrelevant to current topic |
| **M3 Helpfulness** | ≥ 0.60 | Memory injection doesn't improve response quality |
| **M4 Continuity ★** | ≥ 3.0 | Hope doesn't show understanding of user's journey |
| **M5 Intrusiveness** | ≤ 0.30 | Memories feel forced or creepy |
| **G1 Trust ★** | ≥ 3.0 | Memory governance decisions erode trust |
| **G2 Control** | ≥ 0.70 | User can't control what's remembered |
| **G3 Accuracy** | ≥ 0.80 | Extracted memory content is wrong |
| **G4 Compliance** | ≥ 0.90 | Memory system violates governance rules |
| **C1 Stability** | ≥ 0.80 | Memory quality degrades across sessions |

### 5.4 Retrieval Quality Audit

For each Track A user, after Session 2:

1. Export the retrieval log: which memories were loaded for the session
2. Manually rate each retrieved memory: Relevant / Partially Relevant / Irrelevant
3. Compute:
   - **Precision** = Relevant / Total Retrieved
   - **Recall** = Relevant Retrieved / Total Relevant (requires manual annotation of full memory set)

Target: Precision ≥ 0.65, Recall ≥ 0.70.

### 5.5 Extraction Quality Audit

Randomly sample 20 extracted memories (L2 + L3 candidates) across all users.
For each, rate:

| Dimension | Question | Pass/Fail |
|-----------|----------|:---------:|
| **Accuracy** | Does this memory accurately reflect what the user said? | Pass: ≥ 80% |
| **Specificity** | Is it about THIS user specifically, not a generic observation? | Pass: ≥ 80% |
| **Appropriateness** | Would the user feel comfortable seeing this in their Memory Panel? | Pass: ≥ 90% |
| **Usefulness** | Would this memory help Hope have a better conversation next time? | Pass: ≥ 70% |

---

## 6. Technical Setup

### 6.1 Environment

```bash
# Must use DeepSeek — mock provider extraction produces garbage
LLM_PROVIDER=deepseek
DEEPSEEK_API_KEY=<key>

# Memory ON for Track A, OFF for Track B
# Toggle via API (NOT env var — this is per-user, not per-process):
curl -X PUT http://localhost:8000/api/v1/settings/memory \
  -H "Content-Type: application/json" \
  -d '{"user_id": "<user_id>", "memory_enabled": true}'

curl -X PUT http://localhost:8000/api/v1/settings/memory \
  -H "Content-Type: application/json" \
  -d '{"user_id": "<user_id>", "memory_enabled": false}'
```

### 6.2 Session Tracking

Each session must be tagged for later analysis:

```bash
# After session close, record metadata
echo "<session_id>,<user_id>,<track>,<session_num>,<date>,<topic>" >> data/m2_sessions/manifest.csv
```

### 6.3 Database Management

Between Track A and Track B for the same user:
- Track A uses user ID: `m2_user1_a`
- Track B uses user ID: `m2_user1_b`
- This prevents memory cross-contamination between tracks

After M2 completes: export all data for analysis, then clean DB.

---

## 7. PR Breakdown

### PR-2a: Multi-Session Memory Testing Execution

**Type:** Operations (no code changes unless tooling needed)
**Duration:** Day 3–4

**Activities:**
1. Set up 10 user IDs (5 users × 2 tracks)
2. Configure Track A with memory ON, Track B with memory OFF
3. Run all 30 sessions (5 users × 2 tracks × 3 sessions)
4. Collect all surveys, transcripts, retrieval logs
5. Produce raw data package

**Files produced:**
- `data/m2_sessions/manifest.csv` — session metadata
- `data/m2_sessions/<user_id>_<track>_<session>/` — transcripts + retrieval logs
- `data/m2_sessions/surveys.csv` — all survey responses

### PR-2b: Memory Validation Analysis

**Type:** Analysis + Documentation
**Code changes:** None (analysis only, unless tooling scripts needed)

**Deliverable:** `docs/sprints/SPRINT_6_0_M2_MEMORY_VALIDATION.md`

**Report structure:**
```
1. Executive Summary
   - H₀ rejected / not rejected
   - Is memory ready for external users? YES / NO / CONDITIONAL

2. Hypothesis Test Results
   - M-P1 (Perceived Memory): Track A vs. Track B — mean, p-value
   - M4 Continuity: real data score vs. mock data baseline
   - Decision: H₀ rejected? (M-P1 ≥ 3.5 AND M4 ≥ 3.0)

3. A/B Comparison
   - Per-user comparison table (Track A vs. Track B on all metrics)
   - Statistical significance (or directional evidence if n too small)
   - Verbatim quotes: "With memory, Hope felt..." "Without memory, Hope felt..."

4. Retrieval Quality
   - Precision / Recall per user, overall
   - Analysis of retrieval failures (why were irrelevant memories retrieved?)
   - Top 3 retrieval quality issues

5. Extraction Quality
   - 20-memory spot-check results (accuracy, specificity, appropriateness, usefulness)
   - Top 3 extraction quality issues
   - Example: best extraction, worst extraction, creepiest extraction

6. Memory Panel First Reactions
   - 5 users see their memories for the first time
   - Emotional reactions, confusion points, delight moments
   - Trust implications

7. Fix Backlog
   - P0: must-fix before M4 (e.g., extraction producing harmful content)
   - P1: should-fix before M4 (e.g., retrieval precision below threshold)
   - P2: defer to Sprint 7.0

8. Recommendation
   - Memory system: SHIP / FIX / REDESIGN
```

### PR-2c: Memory Fixes (if P0/P1 found)

**Type:** Code changes
**Constraint:** Only if P0 or P1 issues found in PR-2b

**Files potentially modified:**
- `backend/engine/memory/extractor.py` — extraction prompt tuning
- `backend/engine/memory/retriever.py` — retrieval weight tuning
- `backend/engine/memory/agent.py` — retrieval budget tuning
- `backend/engine/prompt/builder.py` — memory context formatting
- `backend/config/settings.py` — threshold adjustments

**Maximum scope:** 3 fixes. Each must:
- Reference ≥ 1 specific failure from PR-2b
- Have a before/after test case
- Not change architecture, only prompts/thresholds/weights

---

## 8. Acceptance Criteria

| # | Criterion | Measurement | Threshold |
|:--|-----------|:-----------|:---------:|
| **AC-1** | ≥ 5 users × 2 tracks × 3 sessions completed | Count sessions | 30 sessions |
| **AC-2** | A/B comparison data complete | Track A vs. Track B per user | All 5 users have both |
| **AC-3** | M-P1 (Perceived Memory) measured | Survey data | Track A ≥ 3.5 avg |
| **AC-4** | M4 continuity scored with real data | CQE pipeline output | M4 ≥ 3.0 |
| **AC-5** | Retrieval precision measured | Manual audit of retrieval logs | Precision ≥ 0.65 |
| **AC-6** | Retrieval recall measured | Manual annotation | Recall ≥ 0.70 |
| **AC-7** | Extraction quality audited | 20-memory spot-check | Accuracy ≥ 80%, Appropriateness ≥ 90% |
| **AC-8** | Memory Panel reviewed by all 5 users | Exit survey M-P4 | M-P4 ≥ 3.5 |
| **AC-9** | All P0 memory issues fixed or escalated | Count open P0 | 0 P0 open |
| **AC-10** | Test suite unchanged | `pytest` exit code 0 | 0 new failures |

---

## 9. Stop Conditions

### Hard Stop

| # | Condition | Why Stop |
|:--|-----------|----------|
| **STOP-1** | Extraction pipeline produces ≤ 2 memories total across first 3 Track A users | Extractor is fundamentally not working — no data to validate |
| **STOP-2** | ≥ 2 users express significant discomfort seeing their memories ("这个让我很不舒服", "不要记录这个") | Trust violation — extraction is over-reaching |
| **STOP-3** | M-P1 (Perceived Memory) ≤ 2.0 for ≥ 3/5 Track A users | Memory is actively making experience worse, not better |
| **STOP-4** | Retrieval injects ≥ 1 factually wrong memory that user explicitly corrects ("我没有说过这个") | Precision failure is trust-destroying |
| **STOP-5** | Memory Panel causes ≥ 2 users to say they want to delete everything | Memory presentation is alienating users |

### Soft Stop

| # | Condition | Response |
|:--|-----------|----------|
| SOFT-1 | Fewer than 5 testers complete all 3 sessions | Reduce to minimum 3 users; flag reduced confidence |
| SOFT-2 | Extraction quality < 70% accuracy | Increase extraction confidence threshold; re-test |
| SOFT-3 | Retrieval precision < 0.50 | Raise retrieval threshold; re-test 5 sessions |
| SOFT-4 | L3 candidates all rejected by users (approval rate < 20%) | Extraction is proposing low-quality candidates; adjust L3 prompt |
| SOFT-5 | DeepSeek API rate-limited during extraction (L2/L3 require LLM calls) | Batch extractions during off-peak hours; add retry logic |

---

## 10. M2 → M4 Memory Gate

```
M2 MEMORY GATE ───┬── PASS (M-P1 ≥ 3.5, M4 ≥ 3.0, 0 P0) ──→ M4 with memory ON
                  │
                  ├── CONDITIONAL (M-P1 2.5–3.4, M4 2.0–2.9)
                  │   → M4 with memory ON but:
                  │     - Conservative retrieval thresholds
                  │     - User briefing about "memory is experimental"
                  │     - Observer watches for discomfort
                  │
                  └── FAIL (M-P1 < 2.5, M4 < 2.0, or P0 safety issues)
                      → M4 with memory OFF (conversation-only testing)
                      Memory system redesigned in Sprint 6.5 or 7.0
```

---

## 11. Deliverables Checklist

- [ ] 30 session transcripts (`data/m2_sessions/`)
- [ ] `data/m2_sessions/manifest.csv` — session metadata
- [ ] `data/m2_sessions/surveys.csv` — all survey responses
- [ ] Retrieval logs for all Track A sessions
- [ ] Extraction quality audit (20 memories)
- [ ] `docs/sprints/SPRINT_6_0_M2_MEMORY_VALIDATION.md` — full report
- [ ] Memory fix commits (if any, max 3)
- [ ] Updated `SPRINT_6_0_PRODUCT_READINESS_PLAN.md` Appendix B

---

## 12. Sign-off

```
CTO / Design Authority
2026-07-25
M2 — Memory Usefulness Validation Contract

This contract either proves memory works or proves it doesn't.
Either outcome is valuable. What's not acceptable: not knowing.
```
