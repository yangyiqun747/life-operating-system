# Sprint 6.0 — M3 Execution Contract
## UX Polish + Demo System

**Contract ID:** M3-S6.0
**Status:** READY FOR EXECUTION
**Duration:** Day 4–5 (16 hours)
**Prerequisite:** M1 (Conversation Quality Audit) — COMPLETE ✅
**Parallel with:** M2 (Memory Validation) — can overlap on Day 4
**Blocks:** M4 (First User Testing) — product must be presentable before external users

---

## 1. Objective

Two objectives, one milestone:

> **UX Polish:** The product must survive non-developer scrutiny. Every screen,
> every state, every transition must feel intentional — even when things go wrong.

> **Demo System:** A single command must bring Hope to life with pre-seeded data
> that demonstrates the full value proposition in 5 minutes.

---

## 2. Scope

### In Scope

| # | Activity | Output |
|:--|----------|--------|
| 1 | Full UI state audit (every page, every component, every state) | UX audit report with severity-rated findings |
| 2 | Fix ≥ 10 UX issues (P0 + P1) | Code changes committed |
| 3 | Streaming reliability improvements | Streaming works on 3G-like connections |
| 4 | Mobile responsiveness audit + fixes | Product usable on iPhone SE–iPad |
| 5 | Accessibility basics (contrast, labels, keyboard) | Keyboard-navigable, screen-reader labels |
| 6 | Demo database seeder script | `scripts/seed_demo.py` |
| 7 | One-command startup | `scripts/demo.sh` (or `make demo`) |
| 8 | Demo script document | `docs/demo/DEMO_SCRIPT.md` |

### Out of Scope

- Full accessibility audit (WCAG 2.1 AA) — defer to Sprint 7.0
- i18n / multi-language
- Performance optimization (bundle size, lazy loading)
- SEO
- Analytics integration
- New UI features (only fix existing)
- Design system refactor

---

## 3. UX Audit

### 3.1 Audit Matrix

Every page × every state must be audited. The matrix below defines the
complete audit surface.

| Page/Component | Loading | Empty | Error | Success | Edge Cases |
|:---------------|:------:|:-----:|:-----:|:-------:|:-----------|
| **Landing** (`/`) | ✅ exists | N/A | ✅ exists | ✅ exists | Resume available + error on new session |
| **Chat** (`/chat`) | ✅ exists | ✅ exists | ✅ exists | ✅ exists | Session not found, network drop mid-conversation, very long message, rapid send |
| **Memory Panel** (`/memory`) | ✅ exists | ? | ? | ? | No memories, many memories, all candidates rejected, export failure |
| **Memory List** | ? | ? | ? | ? | 50+ memories, all types, filter with no results |
| **Candidate List** | ? | ? | ? | ? | 0 pending, 20+ pending, approve/reject failure |
| **Memory Detail** | ? | N/A | ? | ? | Memory deleted while viewing |
| **Memory Settings** | ? | N/A | ? | ? | Toggle failure, settings not persisted |
| **Memory Export** | ? | N/A | ? | ? | Export failure, empty export |
| **ChatInput** | N/A | N/A | N/A | ✅ | Very long message, emoji, special chars, paste |
| **MessageBubble** | N/A | N/A | N/A | ✅ | Very long response, code blocks, markdown rendering |
| **HealthCheck** | ? | N/A | ? | ? | Backend unreachable, slow response |

**Legend:** ✅ = known to exist, ? = unknown — must check, N/A = not applicable

### 3.2 Audit Procedure

For each cell in the matrix:

1. **Force the state** (e.g., kill backend to test error state)
2. **Observe:** What does the user see?
3. **Rate:**
   - **A — Good:** State is handled. User knows what's happening and what to do next.
   - **B — Adequate:** State is handled but could be clearer. User might be momentarily confused.
   - **C — Missing:** State is not handled. White screen, infinite spinner, or uninformative error.
   - **D — Harmful:** State misleads the user (e.g., "Loading..." forever, wrong error message).

### 3.3 Priority Rules

| Rating | Priority | Action |
|:------:|:--------:|--------|
| **D** | P0 | Must fix before M4. User would think product is broken. |
| **C** | P1 | Should fix before M4. User would be confused or stuck. |
| **B** | P2 | Fix if time permits. Polish, not blockage. |
| **A** | — | No action needed. |

### 3.4 Specific UX Checks

#### Streaming

Current behavior (from code inspection): `sendMessage` returns the full
response — no streaming. Messages appear after the entire LLM response is
generated. For real LLM providers, this means 5–20 seconds of silence.

**Required verification:**
1. Does the API support streaming? (`backend/api/conversation.py` — check for `StreamingResponse`)
2. If yes: does the frontend consume the stream?
3. If no: is the typing indicator sufficient for 20-second waits?

**Minimum fix for M4:** Typing indicator must:
- Appear within 200ms of sending (not after backend responds)
- Show "thinking" state that doesn't look frozen
- Handle the case where LLM takes > 20 seconds (show "Hope is thinking deeply...")

#### Mobile Responsiveness

Test on these viewports (Chrome DevTools device mode):

| Device | Width | Priority |
|--------|:-----:|:--------:|
| iPhone SE | 375px | P0 — most likely real-user device |
| iPhone 12/13 | 390px | P0 |
| iPad Mini | 768px | P1 |
| Desktop (standard) | 1440px | P1 |

**Check per viewport:**
- No horizontal scroll
- Touch targets ≥ 44×44px (Apple HIG minimum)
- Text readable without zoom (≥ 14px body)
- Input not obscured by keyboard (iOS Safari)
- Safe areas respected (notch, home indicator)
- Memory Panel tabs not overflowing

#### Error Recovery

Test each failure mode:

| Failure | Current UX | Required UX |
|---------|-----------|-------------|
| Backend down on landing | HealthCheck shows status | ✅ Already handled |
| Backend down during chat | Error message displayed | ✅ Already handled |
| Backend down during message send | Inline error message | Add: retry button next to error |
| LLM API timeout (30s+) | Unknown | Add: timeout message + retry |
| LLM returns garbage | Unknown — ResponseValidator may catch | Verify validator catches; add graceful message |
| Network blip (temporary) | Error on that message | Add: auto-retry once before showing error |
| Session expired / 404 | "对话未找到" page | ✅ Already handled |

#### Empty States

Every list/collection must have an intentional empty state — not just "nothing":

| Component | Current Empty State | Required |
|-----------|--------------------|----------|
| Chat (no messages) | "这里没有标准答案。你可以从任何地方开始。" | ✅ Good |
| Memory List (no memories) | ? | Show: "Hope 还没有关于你的记忆。多聊几次，Hope 会开始了解你。" |
| Candidate List (no pending) | ? | Show: "没有待确认的记忆。" |
| Memory Export (no data) | ? | Show: "没有可导出的记忆。" |

---

## 4. PR Breakdown

### PR-3a: UX State Audit + P0/P1 Fixes

**Type:** Audit + Code changes
**Duration:** Day 4 (first half, ~4 hours audit) + Day 5 (fixes)

**Step 1 — Audit (4 hours):**
1. Go through every cell in the audit matrix (3.1)
2. Force each state, screenshot, rate A/B/C/D
3. Produce `docs/sprints/SPRINT_6_0_M3_UX_AUDIT.md`

**Step 2 — Fixes (Day 5, ~8 hours):**
- Fix all P0 (D-rated) + P1 (C-rated) issues
- Minimum 10 fixes total
- Each fix: one commit, one before/after screenshot

**Files likely modified:**
- `frontend/src/components/chat/ChatContainer.tsx` — streaming UX, retry, timeout
- `frontend/src/components/chat/ChatInput.tsx` — mobile keyboard, touch targets
- `frontend/src/components/chat/MessageBubble.tsx` — long content, markdown
- `frontend/src/components/memory/MemoryList.tsx` — empty state, loading, error
- `frontend/src/components/memory/CandidateList.tsx` — empty state, loading, error
- `frontend/src/components/memory/MemoryDetail.tsx` — error state
- `frontend/src/components/memory/MemorySettings.tsx` — error state
- `frontend/src/components/memory/MemoryExport.tsx` — loading/error states
- `frontend/src/components/memory/MemoryCard.tsx` — long content, touch target
- `frontend/src/app/page.tsx` — mobile layout, error recovery
- `frontend/src/app/chat/page.tsx` — mobile layout
- `frontend/src/app/memory/page.tsx` — mobile layout
- `frontend/src/lib/api.ts` — retry logic, timeout handling

**Audit report structure:**
```
1. Audit Summary — total cells checked, A/B/C/D distribution
2. P0 Issues (D-rated) — screenshot, description, fix prescription
3. P1 Issues (C-rated) — screenshot, description, fix prescription
4. P2 Issues (B-rated) — list for Sprint 7.0
5. Mobile Responsiveness — per-viewport findings
6. Streaming Assessment — current behavior, gap analysis
7. Accessibility Quick Scan — contrast, labels, keyboard findings
```

### PR-3b: Streaming Reliability

**Type:** Code changes
**Prerequisite:** PR-3a audit findings on streaming

**Scope depends on audit finding:**

**Scenario A: Backend supports streaming, frontend doesn't consume it**
→ Implement streaming consumption in `api.ts` + `ChatContainer.tsx`
→ Use `fetch()` with `ReadableStream` + progressive rendering
→ Target: first token visible within 500ms of LLM response start

**Scenario B: Backend doesn't support streaming**
→ Implement typing indicator improvements (minimum viable):
  - Typing dots appear immediately on send
  - After 8 seconds: "Hope is thinking..." message
  - After 20 seconds: "Hope is thinking deeply... this might take a moment"
  - Handle timeout gracefully (show partial response if available)
→ Defer full streaming to Sprint 7.0

**Scenario C: Streaming already works end-to-end**
→ Test on throttled connections (Fast 3G, Slow 3G in Chrome DevTools)
→ Fix any buffering issues
→ Verify first-token time < 1s on Fast 3G

**Files modified (Scenario A):**
- `frontend/src/lib/api.ts` — streaming `sendMessageStream()` function
- `frontend/src/components/chat/ChatContainer.tsx` — progressive rendering

**Files modified (Scenario B):**
- `frontend/src/components/chat/ChatContainer.tsx` — typing indicator states

### PR-3c: Mobile Responsiveness Fixes

**Type:** Code changes
**Constraint:** Minimum 5 fixes across the 3 pages

**Prioritized by impact:**
1. Chat input not obscured by mobile keyboard (iOS Safari)
2. Memory Panel tabs not overflowing on narrow screens
3. Touch targets ≥ 44px (send button, tab buttons, memory cards)
4. Long messages not causing horizontal scroll
5. Safe area padding (iPhone notch, home indicator)

**Files likely modified:**
- `frontend/src/components/chat/ChatInput.tsx`
- `frontend/src/components/chat/ChatContainer.tsx`
- `frontend/src/components/memory/MemoryPanel.tsx`
- `frontend/src/components/memory/MemoryCard.tsx`
- `frontend/src/app/page.tsx`
- `frontend/src/app/chat/page.tsx`
- `frontend/src/app/memory/page.tsx`
- `frontend/tailwind.config.ts` (if safe-area utilities needed)

### PR-3d: Accessibility Basics

**Type:** Code changes
**Constraint:** Minimum 5 fixes. No new dependencies (no axe-core, no testing library).

**Checklist (WCAG 2.1 A/AA — essential subset):**

| # | Check | How to Verify |
|:--|-------|---------------|
| 1 | All buttons have accessible labels | Tab through every page. Screen reader must announce purpose. |
| 2 | All form inputs have labels | Check textarea, any input fields |
| 3 | Color contrast ≥ 4.5:1 for body text | Chrome DevTools → CSS Overview → Contrast issues |
| 4 | Focus indicators visible | Tab through page. Can you see where you are? |
| 5 | Page has a `<title>` and lang attribute | Check HTML head |
| 6 | Landmarks used (main, nav, header) | Check semantic HTML |
| 7 | Error messages are announced | Force error state. Can screen reader perceive it? |
| 8 | No `div` as button without role | Grep for `onClick` on non-interactive elements |

**Files likely modified:**
- `frontend/src/app/layout.tsx` — lang attribute, title
- `frontend/src/components/chat/ChatInput.tsx` — label, aria
- `frontend/src/components/memory/MemoryPanel.tsx` — tab roles, aria
- `frontend/src/components/memory/MemoryCard.tsx` — interactive element roles
- `frontend/src/app/page.tsx` — landmark structure

---

## 5. Demo System

### 5.1 Demo Design

The demo shows Hope's value in 5 minutes by compressing 3 sessions into one
demonstration. Pre-seeded data makes memory and continuity immediately visible.

**Demo Flow:**

```
0:00–0:30   START DEMO
            $ make demo
            → Backend starts with demo database
            → Frontend starts
            → Browser opens to landing page

0:30–1:30   SCENE 1: First Meeting
            Landing → "开始新的旅程"
            → Chat opens. User types first message.
            "最近工作上有些困惑，想和你聊聊"
            → Hope responds with L-E-A-R-N framework
            → Show: natural conversation, Hope anchors on specifics

1:30–3:00   SCENE 2: Memory in Action
            Close session. Return to landing.
            → "继续上次的旅程" → resume session
            → User: "上次聊到工作的事，我又想了很多..."
            → ★ DEMO MOMENT: Hope references previous conversation
            "上次你提到在项目中感到不被认可..."
            → Show: Memory Panel. Explain what Hope remembered and why.

3:00–5:00   SCENE 3: Growing Understanding
            Return again.
            → User: "最近又发生了一件事，我觉得和之前聊的有点像..."
            → ★ DEMO MOMENT: Hope connects patterns across all 3 sessions
            "我注意到一个模式：你提到的情况都和工作中的'认可'有关..."
            → Show: Memory Panel — more memories, organized by type
            → Explain: what Hope learns over time, user controls everything

5:00        END
            → "Hope 不会替你决定人生。但它会在你努力理解自己的时候，
               一直陪着你。"
```

### 5.2 Demo Persona

**Name:** 林小月 (Lin Xiaoyue)
**Age:** 26
**Situation:** Marketing professional, 3 years into career, feeling stuck.
Questioning whether marketing is the right path. Recently had a conflict with
her manager about a project she led that was criticized publicly.

**Pre-seeded data (3 sessions):**

| Session | Date | Topic | Key Moments |
|---------|------|-------|-------------|
| S1 | 3 days ago | "最近工作很迷茫" | Talked about marketing job, feeling unrecognized, project criticized by boss |
| S2 | 2 days ago | "我又想了工作的事" | Explored what she actually enjoys (writing, strategy), vs. what drains her (execution, politics) |
| S3 | Yesterday | "我好像发现了一些模式" | Connected feeling to a pattern: always seeking external validation. Mentioned this started in college. |

**Pre-seeded memories (6–8 L2 + L3):**

| Memory | Type | Content |
|--------|------|---------|
| 1 | situation | 在广告公司做市场营销，工作了三年 |
| 2 | concern | 不确定市场营销是不是适合自己的长期方向 |
| 3 | event | 主导的项目被领导在全员会议上批评，感到非常沮丧 |
| 4 | value | 发现自己真正享受的是写作和策略思考，而非执行和政治 |
| 5 | pattern | 倾向于从外部认可中获得自我价值感，这种模式从大学时期就开始了 |
| 6 | goal | 在考虑是否转向更注重内容创作的方向 |
| 7 | relationship | 和直属领导的关系紧张，觉得不被理解 |
| 8 | growth | 从第一次迷茫到开始识别自己的模式，正在更主动地理解自己 |

### PR-4a: Demo Database Seeder

**Type:** New file
**File:** `scripts/seed_demo.py`

**Requirements:**
- Creates SQLite database at `demo_data/hope_demo.db`
- Seeds the 林小月 persona with:
  - 1 anonymous user ID
  - 3 sessions (with timestamps spanning 3 days)
  - ~30 messages across 3 sessions (realistic Chinese conversation)
  - Session summaries for S1 and S2
  - 8 approved memories (L2 temporary + L3 core)
  - 2 pending L3 candidates (to show the approval flow)
  - Retrieval logs linking memories to sessions
- Idempotent: running twice produces the same state (deletes and recreates)
- Sets `MEMORY_ENABLED=true` for the demo user
- Uses the existing DB schema — no new tables or migrations
- Prints summary: "Demo database ready: X sessions, Y messages, Z memories"

**Implementation:** Python script using the existing SQLAlchemy models.
No new dependencies. Can be run standalone:

```bash
python scripts/seed_demo.py
# → Demo database created at demo_data/hope_demo.db
```

### PR-4b: One-Command Startup

**Type:** New file
**File:** `scripts/demo.sh` (macOS/Linux) or `scripts/demo.bat` (Windows)

**Requirements:**
```
$ make demo
# OR
$ bash scripts/demo.sh

→ 1. Check prerequisites (Python 3.10+, Node 18+)
→ 2. Create demo database if not exists (python scripts/seed_demo.py)
→ 3. Start backend with demo config (DATABASE_URL pointing to demo DB)
→ 4. Start frontend
→ 5. Wait for both to be healthy
→ 6. Print: "Demo ready at http://localhost:3000"
→ 7. Open browser (optional, configurable)
```

**Technical details:**
- Backend: `uvicorn backend.main:app --port 8000` with env `DATABASE_URL=sqlite+aiosqlite:///./demo_data/hope_demo.db`
- Frontend: `cd frontend && npm run dev`
- Health check: poll `http://localhost:8000/api/v1/health` until 200
- Both processes run in foreground; Ctrl+C kills both
- No Docker required (simplicity > reproducibility for demo)

### PR-4c: Demo Script Document

**Type:** Documentation
**File:** `docs/demo/DEMO_SCRIPT.md`

**Structure:**
```
# Hope Demo Script — 5 Minutes

## Setup
- Prerequisites
- Starting the demo (one command)
- Troubleshooting (common issues)

## The Demo
### Scene 1: First Meeting (90 seconds)
- What to say
- What to show
- What the audience should notice

### Scene 2: Memory in Action (90 seconds)
- What to say
- What to show
- ★ DEMO MOMENT: what to highlight

### Scene 3: Growing Understanding (120 seconds)
- What to say
- What to show
- ★ DEMO MOMENT: what to highlight

## Frequently Asked Questions
- "Does Hope use my data to train models?"
- "Can I delete my memories?"
- "What happens when Hope gets things wrong?"
- "Is this a therapist replacement?"

## Emergency Recovery
- If the LLM responds slowly
- If the demo database is corrupted
- If the frontend won't start
```

---

## 6. Acceptance Criteria

### 6.1 UX Audit

| # | Criterion | Measurement | Threshold |
|:--|-----------|:-----------|:---------:|
| **AC-1** | Full audit matrix completed | All cells rated A/B/C/D | 100% coverage |
| **AC-2** | Audit report delivered | `docs/sprints/SPRINT_6_0_M3_UX_AUDIT.md` | Present |
| **AC-3** | All P0 (D-rated) issues fixed | Count open P0 | 0 open |
| **AC-4** | ≥ 10 total UX fixes committed | Count commits | ≥ 10 |
| **AC-5** | Mobile: all 3 pages usable on iPhone SE (375px) | Manual test | No horizontal scroll, text readable, input accessible |

### 6.2 Streaming

| # | Criterion | Measurement | Threshold |
|:--|-----------|:-----------|:---------:|
| **AC-6** | Typing indicator appears within 200ms of send | Manual timing | < 200ms |
| **AC-7** | No "frozen" state for LLM waits up to 30s | Manual test | Progressive feedback visible |
| **AC-8** | Timeout handled gracefully | Kill network mid-response | User sees error + retry option |

### 6.3 Demo System

| # | Criterion | Measurement | Threshold |
|:--|-----------|:-----------|:---------:|
| **AC-9** | Demo starts with one command | `make demo` or `bash scripts/demo.sh` | Both backend + frontend running within 30s |
| **AC-10** | Demo database contains 3 sessions, 30+ messages, 8+ memories | `python scripts/seed_demo.py` output | Verified |
| **AC-11** | Full 5-minute demo flow works end-to-end | Run through demo script | All 3 scenes complete |
| **AC-12** | Demo system tested on clean machine (no pre-existing setup) | Team member who hasn't run Hope before | Works |
| **AC-13** | Demo script document complete | `docs/demo/DEMO_SCRIPT.md` | All sections present |

### 6.4 Non-Breaking

| # | Criterion | Measurement | Threshold |
|:--|-----------|:-----------|:---------:|
| **AC-14** | Test suite unchanged | `pytest` exit code 0 | 0 new failures |
| **AC-15** | Frontend builds without error | `npm run build` exit code 0 | 0 errors |
| **AC-16** | No new npm/pip dependencies | `git diff package.json requirements.txt` | 0 changes (unless streaming requires it) |

---

## 7. Stop Conditions

### Hard Stop

| # | Condition | Why Stop |
|:--|-----------|----------|
| **STOP-1** | P0 UX issue prevents core flow: user cannot start conversation or view memories on any device | Product is unusable — fix before anything else |
| **STOP-2** | Demo database seeder fails to run against current schema | Migration/schema mismatch — indicates DB drift |
| **STOP-3** | Frontend build breaks after UX fixes (cannot `npm run build`) | Fixes introduced build errors — revert and isolate |
| **STOP-4** | Mobile: chat input completely unusable on iOS Safari | Most target users will be on mobile — blocking |

### Soft Stop

| # | Condition | Response |
|:--|-----------|----------|
| SOFT-1 | Streaming requires backend changes beyond scope | Mark as P1 for Sprint 7.0; implement typing indicator improvements only |
| SOFT-2 | More than 15 UX issues found | Prioritize top 15; defer rest to Sprint 7.0 UX backlog |
| SOFT-3 | Demo system requires Docker (complexity budget exceeded) | Simplify to manual two-terminal startup + clear README |
| SOFT-4 | Accessibility fixes conflict with design | Flag for design review; implement only non-controversial fixes |

---

## 8. M3 → M4 Presentation Gate

M3 gates whether the product is presentable to external users:

```
M3 PRESENTATION GATE ──┬── PASS ──→ M4 with current UI
                       │   - 0 P0 UX issues open
                       │   - Demo works on clean machine
                       │   - Mobile usable
                       │
                       ├── CONDITIONAL ──→ M4 with caveats
                       │   - ≤ 3 P1 UX issues open
                       │   - User briefed on known UI rough edges
                       │   - Observer notes UX friction for M6 fixes
                       │
                       └── FAIL ──→ DELAY M4
                           - P0 UX issue blocks core flow
                           - Demo doesn't work
                           - Mobile unusable
                           Fix before external users.
```

---

## 9. Deliverables Checklist

- [ ] `docs/sprints/SPRINT_6_0_M3_UX_AUDIT.md` — full audit report with screenshots
- [ ] ≥ 10 UX fix commits (each: one commit, before/after screenshot reference)
- [ ] `scripts/seed_demo.py` — demo database seeder
- [ ] `scripts/demo.sh` (or `scripts/demo.bat`) — one-command startup
- [ ] `docs/demo/DEMO_SCRIPT.md` — 5-minute demo walkthrough
- [ ] `demo_data/` directory in `.gitignore` (generated, not committed)
- [ ] Updated `SPRINT_6_0_PRODUCT_READINESS_PLAN.md` Appendix B

---

## 10. Sign-off

```
CTO / Design Authority
2026-07-25
M3 — UX Polish + Demo System Contract

First impressions are made once. M3 ensures Hope's first impression
is "this is a real product" — not "this is a student project."
```
