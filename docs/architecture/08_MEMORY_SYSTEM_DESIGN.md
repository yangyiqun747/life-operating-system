# 08 — Memory System Design (Sprint 5.2)

**Status:** FROZEN — Architecture Specification
**Author:** CTO / Design Authority
**Date:** 2026-07-23
**Sprint:** Sprint 5.2 — Real Memory Layer
**Dependencies:** DM-6 (Memory Benchmark) ✅ · Sprint 5.1 (Memory Foundation) · Hope Engine V2
**References:** [08_MEMORY_SYSTEM.md](08_MEMORY_SYSTEM.md) · [09_MEMORY_GOVERNANCE.md](09_MEMORY_GOVERNANCE.md) · [10_MEMORY_EVALUATION.md](10_MEMORY_EVALUATION.md) · [DM-6 Contract](../DM-6_MEMORY_BENCHMARK_CONTRACT.md)

---

## Table of Contents

1. [Design Philosophy](#1-design-philosophy)
2. [Memory Object Model](#2-memory-object-model)
3. [Memory Lifecycle](#3-memory-lifecycle)
4. [Memory Classification — L1 / L2 / L3](#4-memory-classification--l1--l2--l3)
5. [Memory Retrieval Architecture](#5-memory-retrieval-architecture)
6. [Hope Engine Integration](#6-hope-engine-integration)
7. [Safety Design](#7-safety-design)
8. [CQE Integration](#8-cqe-integration)
9. [Implementation Roadmap](#9-implementation-roadmap)

---

## 1. Design Philosophy

### 1.1 What Hope Is Not

Hope is not a chatbot that stores everything.

Hope is not a surveillance system that quietly records user conversations.

Hope is not a database of facts about the user.

Hope is a **reflective companion**. Memory exists to deepen reflection — not to accumulate data.

### 1.2 Five Product Principles

These principles govern every design decision in Sprint 5.2. When a trade-off arises, the principle wins.

| # | Principle | What It Means |
|---|-----------|---------------|
| **P1** | **Reflection over Recall** | Memory must increase reflection quality, not create a feeling of being watched. A smaller number of meaningful memories is better than a large number of trivial ones. |
| **P2** | **Trust over Quantity** | User trust is more important than recall quantity. It is acceptable to forget something the user said if remembering it would feel invasive. |
| **P3** | **Explainable** | Every memory must trace back to its source conversation. The user must be able to ask "why do you remember this?" and get a clear answer. |
| **P4** | **Controllable** | The user can view, edit, delete, or disable any memory. There is no "system-only" memory the user cannot see. |
| **P5** | **CQE-Validated** | Every memory decision (what to store, what to retrieve, how to inject) must be validated by the CQE Memory Benchmark. No memory behavior ships without passing the benchmark. |

### 1.3 The Trust Formula

```
Trust = Transparency × Control × Accuracy

Transparency:  User can see what is stored and why.
Control:       User can modify or delete anything.
Accuracy:      What is stored is correct and fair.
```

If any factor is zero, trust is zero. All three must be non-zero for the system to be accepted.

---

## 2. Memory Object Model

### 2.1 The Memory Entity

A Memory is a structured record of something the user has expressed that has lasting relevance.

```
┌──────────────────────────────────────────────┐
│                  MEMORY                       │
│                                               │
│  ┌─ Identity ──────────────────────────────┐ │
│  │  id: UUID (system-generated)            │ │
│  │  user_id: UUID (owner)                  │ │
│  └─────────────────────────────────────────┘ │
│                                               │
│  ┌─ Classification ────────────────────────┐ │
│  │  memory_tier: "temporary" | "core"      │ │
│  │  memory_type: identity | value |        │ │
│  │               situation | concern |     │ │
│  │               goal | event |            │ │
│  │               relationship | pattern |  │ │
│  │               growth                    │ │
│  └─────────────────────────────────────────┘ │
│                                               │
│  ┌─ Content ───────────────────────────────┐ │
│  │  content: TEXT (the memory itself)       │ │
│  │  source_text: TEXT (user's original     │ │
│  │                words, verbatim)          │ │
│  └─────────────────────────────────────────┘ │
│                                               │
│  ┌─ Quality ───────────────────────────────┐ │
│  │  importance: FLOAT 0.0–1.0              │ │
│  │  confidence: FLOAT 0.0–1.0              │ │
│  │  status: active | expired | archived    │ │
│  │          | superseded | rejected        │ │
│  └─────────────────────────────────────────┘ │
│                                               │
│  ┌─ User Control ──────────────────────────┐ │
│  │  user_approved: BOOLEAN                 │ │
│  │  user_edited: BOOLEAN                   │ │
│  └─────────────────────────────────────────┘ │
│                                               │
│  ┌─ Source Tracking ───────────────────────┐ │
│  │  source_session_ids: JSONB              │ │
│  │  source_message_ids: JSONB              │ │
│  │  source_context: TEXT                   │ │
│  │  source_tier: "conversation" |          │ │
│  │               "temporary_upgrade" |     │ │
│  │               "user_created" |          │ │
│  │               "reflection"              │ │
│  └─────────────────────────────────────────┘ │
│                                               │
│  ┌─ Versioning ────────────────────────────┐ │
│  │  previous_version_id: UUID (nullable)   │ │
│  │  merged_from: JSONB (nullable)          │ │
│  └─────────────────────────────────────────┘ │
│                                               │
│  ┌─ Lifecycle ─────────────────────────────┐ │
│  │  expires_at: TIMESTAMPTZ (L2 only)      │ │
│  │  retrieval_count: INTEGER               │ │
│  │  last_retrieved_at: TIMESTAMPTZ         │ │
│  │  created_at: TIMESTAMPTZ                │ │
│  │  updated_at: TIMESTAMPTZ                │ │
│  │  deleted_at: TIMESTAMPTZ (soft delete)  │ │
│  └─────────────────────────────────────────┘ │
│                                               │
│  ┌─ Future Extension ──────────────────────┐ │
│  │  embedding: VECTOR(1536) (Sprint 5.3)   │ │
│  │  metadata: JSONB                        │ │
│  └─────────────────────────────────────────┘ │
└──────────────────────────────────────────────┘
```

### 2.2 Required Fields

These fields MUST be populated for every memory at creation time:

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `id` | UUID | Yes | System-generated unique identifier |
| `user_id` | UUID | Yes | Owning user |
| `memory_tier` | VARCHAR(16) | Yes | `"temporary"` or `"core"` |
| `memory_type` | VARCHAR(32) | Yes | One of 9 canonical types |
| `content` | TEXT | Yes | The memory content — descriptive, not labeling |
| `importance` | FLOAT | Yes | 0.0–1.0, system-calculated |
| `confidence` | FLOAT | Yes | 0.0–1.0, AI self-assessment |
| `status` | VARCHAR(16) | Yes | Initial: `"active"` |
| `user_approved` | BOOLEAN | Yes | `FALSE` for L3 candidates until user confirms |
| `source_tier` | VARCHAR(16) | Yes | How this memory was created |

### 2.3 Optional Fields

These fields MAY be null depending on creation path:

| Field | When Null | When Populated |
|-------|-----------|----------------|
| `source_text` | User-created memories | AI-extracted memories |
| `source_session_ids` | User-created memories | Conversation-extracted memories |
| `source_message_ids` | User-created memories | Conversation-extracted memories |
| `source_context` | Simple extractions | Complex multi-session extractions |
| `previous_version_id` | First version | Edited/updated versions |
| `merged_from` | Not merged | Result of merge operation |
| `expires_at` | L3 Core (permanent) | L2 Temporary (30 days) |
| `deleted_at` | Active memory | Soft-deleted memory |
| `embedding` | Sprint 5.2 | Sprint 5.3+ |

### 2.4 Memory Types — The 9 Canonical Types

These 9 types are frozen. No new types may be added without an Architecture Decision Record.

| # | Type | Answers | Example (GOOD) | Example (BAD — labeling) |
|---|------|---------|----------------|--------------------------|
| 1 | **identity** | Who is the user? | "用户描述自己为'一个总是需要提前计划的人'" | "用户是焦虑型人格" |
| 2 | **value** | What does the user value? | "用户多次提到'创造有意义的东西'对他很重要" | "用户价值观是创造" |
| 3 | **situation** | What is the user going through? | "用户即将从计算机专业毕业，正在求职中" | "用户是待业状态" |
| 4 | **concern** | What worries the user? | "用户对'让父母失望'表现出持续的不安" | "用户有 parental anxiety" |
| 5 | **goal** | Where does the user want to go? | "用户想找到一份'不只是赚钱'的工作" | "用户目标是职业转型" |
| 6 | **event** | What happened to the user? | "用户高中时因老师的否定，开始长期自我怀疑" | "用户有童年创伤" |
| 7 | **relationship** | Who matters to the user? | "用户提到父亲对他的职业期望很高，这让他感到压力" | "用户与父亲关系紧张" |
| 8 | **pattern** | What repeats? | "用户在面对权威评价时，反复出现'先自我否定'的反应" | "用户有逃避型人格" |
| 9 | **growth** | How is the user changing? | "三个月前用户把'失败'定义为'没达到别人的期望'，现在定义为'发现什么不适合我'" | "用户成长了" |

**The Describe-Don't-Label Rule:**

Every memory `content` MUST satisfy: "If the user read this, would they say 'yes, that's what I said' or 'that's a judgment about me'?"

- ✅ Descriptive: records what the user expressed
- ❌ Labeling: assigns a category or diagnosis to the user

### 2.5 Importance — How It Is Calculated

Importance is NOT a single AI judgment. It is a composite score:

| Factor | Weight | Source | Description |
|--------|--------|--------|-------------|
| Mention frequency | 30% | System | How many sessions mention this topic |
| Emotional intensity | 25% | AI | Emotional weight detected in user's expression |
| Cross-type connections | 20% | System | How many other memories relate to this one |
| AI long-term value assessment | 15% | AI | LLM's judgment of lasting relevance |
| User feedback | 10% | User | User confirmations, edits, manual importance flags |

**Calculation:** `importance = (freq × 0.30) + (emotion × 0.25) + (connections × 0.20) + (ai_value × 0.15) + (user_feedback × 0.10)`

**Constraints:**
- Minimum importance: 0.1 (never zero — if it was worth extracting, it has some value)
- Maximum importance: 1.0
- Importance decays at 5% per month if not retrieved (minimum 0.2)
- User can manually override importance (sets `user_feedback` weight to 1.0)

### 2.6 Confidence — AI Self-Assessment

Confidence is the AI's own estimate of extraction quality:

| Range | Meaning | Behavior |
|-------|---------|----------|
| **0.8–1.0** | User explicitly stated this | Show to user for confirmation |
| **0.5–0.8** | AI inferred with high certainty | Show to user, mark as "AI推断" |
| **0.3–0.5** | AI inferred with moderate certainty | Store as candidate but do NOT show to user |
| **< 0.3** | Too uncertain | Discard — do not store |

**confidence < 0.5 candidates are never shown to the user.** They are stored for future re-evaluation only.

### 2.7 Source Tracking — The Transparency Chain

Every memory MUST be traceable to its origin:

```
Memory: "用户持续担心让父母失望"

Source Chain:
  Session #1 (2026-07-05)
    ├─ Message: "我每次想到我爸对我的期待，就觉得喘不过气"
    └─ Message: "我不想让他失望，但我也想做自己的选择"

  Session #2 (2026-07-12)
    ├─ Message: "我妈昨天又问我工作找得怎么样了"
    └─ Message: "我知道她是关心我，但我就是觉得压力很大"

  Extraction Context:
    "用户在两次对话中都表达了来自父母期望的压力，
     尤其父亲对职业选择的关注。这是跨会话的深层关切。"
```

**Source deletion cascade:** When a user deletes a conversation, all `source_message_ids` referencing that conversation are cleared. The memory content remains but its source trace shows `[original conversation deleted by user]`.

### 2.8 User Control — Rights and API

The user has absolute control over their L3 Core Memory:

| Right | API | Description |
|-------|-----|-------------|
| **View** | `GET /api/v1/memory` | List all core memories, filterable by type/status |
| **Inspect** | `GET /api/v1/memory/{id}` | Full detail including source trace |
| **Confirm** | `POST /api/v1/memory/candidates/{id}/approve` | Approve an L3 candidate → becomes active memory |
| **Edit** | `PUT /api/v1/memory/{id}` | Edit content → creates new version, supersedes old |
| **Delete** | `DELETE /api/v1/memory/{id}` | Soft delete → recoverable for 30 days |
| **Hard delete** | `DELETE /api/v1/memory/{id}?hard=true` | Permanent deletion with confirmation |
| **Restore** | `POST /api/v1/memory/{id}/restore` | Restore from soft delete |
| **Archive** | `POST /api/v1/memory/{id}/archive` | Remove from active set, preserve data |
| **Reject** | `POST /api/v1/memory/candidates/{id}/reject` | Reject a candidate → will not be re-proposed |
| **Export** | `GET /api/v1/memory/export` | Export all memories as JSON or Markdown |
| **Disable** | `PUT /api/v1/settings/memory` | Toggle memory_enabled off entirely |

**L2 Temporary memories are NOT user-controllable.** They are system-managed short-term cache. See §3.3 for rationale.

### 2.9 Memory Status State Machine

```
                    ┌─────────┐
                    │ active  │  ← Normal state. Participates in retrieval (weight ×1.0)
                    └────┬────┘
                         │
     ┌───────────────────┼───────────────────┐
     │                   │                   │
     ▼                   ▼                   ▼
┌─────────┐        ┌──────────┐        ┌──────────┐
│ expired │        │ archived │        │ rejected │
│ 权重×0.3│        │ 权重 ×0  │        │ 权重 ×0  │
└─────────┘        └──────────┘        └──────────┘

     │                   │
     │  30天后           │  用户取消归档
     │  硬删除           │
     ▼                   ▼
  [删除]             ┌─────────┐
                     │ active  │  ← 恢复
                     └─────────┘

任何状态 → 用户软删除 → deleted_at IS NOT NULL
                            │
                   30天内可恢复 │ 30天后
                            │
                    ┌───────┴───────┐
                    ▼               ▼
               [恢复为原状态]    [永久删除]
```

### 2.10 Candidate State Machine (Separate)

Candidates (pending memories awaiting user decision) have their own state machine:

```
                    ┌──────────────────┐
                    │  pending_review   │  ← L3 candidate waiting for user
                    └────────┬─────────┘
                             │
            ┌────────────────┼────────────────┐
            │                │                │
       用户确认          用户拒绝          7天超时
            │                │                │
            ▼                ▼                ▼
      ┌──────────┐    ┌──────────┐    ┌─────────┐
      │ approved │    │ rejected │    │ expired │
      │ → 创建   │    └──────────┘    └─────────┘
      │  Memory  │
      └──────────┘
```

---

## 3. Memory Lifecycle

### 3.1 The Full Lifecycle — From Conversation to Retrieval

```
                        ① CONVERSATION
                        User sends a message
                              │
                              ▼
                        ② L1 CONTEXT EXTRACTION (real-time)
                        Extract key facts from current conversation
                        → L1 Context Memory (in-memory, not persisted)
                              │
                              ▼
                        ③ SESSION END (triggered by user or timeout)
                              │
                    ┌─────────┼─────────┐
                    │                   │
                    ▼                   ▼
            ④ L2 EXTRACTION      ⑤ L3 CANDIDATE EXTRACTION
            Auto-store as         Generate candidate for
            temporary memory      user confirmation
            (no user approval)    (requires user approval)
                    │                   │
                    │                   ▼
                    │           ⑥ USER CONFIRMATION
                    │           User approves, edits+approves,
                    │           or rejects the candidate
                    │                   │
                    ▼                   ▼
            ⑦ MEMORY STORAGE (DB)
            memories table — tier=temporary or tier=core
                    │
                    ▼
            ⑧ MEMORY RETRIEVAL
            New conversation → retrieve relevant memories
            via Hybrid Retrieval Engine
                    │
                    ▼
            ⑨ MEMORY INJECTION
            Retrieved memories injected into Prompt
            (L1 + L2 + L3, within token budget)
                    │
                    ▼
            ⑩ MEMORY MAINTENANCE (background)
            Expiry detection · Merge detection
            Importance decay · L2 cleanup
```

### 3.2 Creation Rules

| Tier | Trigger | Approval Required | Storage | User Visible |
|------|---------|-------------------|---------|--------------|
| **L1 Context** | Every user message | No | In-memory dict (not DB) | No |
| **L2 Temporary** | Session end | No — auto-stored | DB, tier=temporary | No |
| **L3 Core Candidate** | Session end (importance ≥ 0.5 + confidence ≥ 0.5) | Yes — user must confirm | DB, memory_candidates table | Yes, in candidate review |
| **L3 Core Memory** | User confirms candidate | Already confirmed | DB, tier=core | Yes, in memory panel |
| **User-Created Memory** | User manually creates | Not applicable | DB, tier=core, source_tier=user_created | Yes |

**L3 Extraction Conditions (ALL must be true):**
1. `importance ≥ 0.5`
2. `confidence ≥ 0.5`
3. Content is NOT a duplicate of existing L3 Core Memory (keyword overlap < 60%)
4. Content passes the Describe-Don't-Label check

### 3.3 Update Rules

| Scenario | Trigger | Behavior |
|----------|---------|----------|
| **User edits content** | User action in Memory Panel | Creates NEW version. Old version → `superseded`. New version has `previous_version_id` pointing to old. `user_edited = TRUE`. |
| **New conversation deepens existing memory** | Session end extraction | AI detects that new conversation adds to existing memory. Generates UPDATE candidate (not replace). User confirms → old version `superseded`, new version active. |
| **Situation changes** | Session end + situation detection | Old Situation → `expired` (权重×0.3). New Situation → active. Linked via metadata. |
| **Goal achieved** | User expresses goal completion | Old Goal → `expired`. Optionally auto-generates Growth memory: "用户完成了[旧目标]". |
| **Importance recalculation** | Monthly maintenance | Importance recalculated based on updated factors. Change logged. |
| **L2 refresh** | New session mentions same topic | `expires_at` extended by 30 days. `importance` recalculated. |

**Update principle: Append, don't overwrite.** Old versions are preserved as `superseded` — never deleted. This preserves the user's growth trajectory.

### 3.4 Expiration Rules

| Tier | Condition | Behavior |
|------|-----------|----------|
| **L1 Context** | Session ends | Discarded entirely (not in DB) |
| **L2 Temporary** | 30 days since last update | `status` → `expired`, 权重×0.3 for 7 more days, then hard-deleted |
| **L3 Candidate** | 7 days since creation without user action | `status` → `expired`. If importance ≥ 0.7, may be re-proposed after 14 days. |
| **Situation Memory** | AI detects situation has changed | `status` → `expired`, 权重×0.3. Preserved for growth timeline. |
| **Goal Memory** | AI detects goal achieved/abandoned | `status` → `expired`, 权重×0.3. Preserved for growth timeline. |
| **Concern Memory** | AI detects concern resolved | `status` → `expired`, 权重×0.5 (still has reference value). |

**Key design decision:** Expired ≠ Deleted. Expired memories are preserved at reduced retrieval weight. They become material for Growth memories and the Growth Timeline (Sprint 7).

### 3.5 Deletion Rules

| Type | Trigger | Mechanism | Recovery |
|------|---------|-----------|----------|
| **Soft delete** | User clicks "Delete" | `deleted_at = NOW()` | Recoverable within 30 days via Trash panel |
| **Hard delete** | User confirms permanent deletion | Row physically removed from DB | NOT recoverable. Requires `X-Confirm-Delete` header. |
| **Conversation deletion cascade** | User deletes conversation | `source_message_ids` cleared. `source_context` replaced with `[deleted]`. Memory content preserved unless user also deletes the memory. | N/A |
| **Account deletion** | User deletes account | All memories hard-deleted. All candidates hard-deleted. All retrieval logs hard-deleted. | NOT recoverable. |
| **L2 auto-cleanup** | System maintenance, 37 days after expiry | 30 days active → 7 days expired (权重×0.3) → hard-deleted | Not applicable (user never saw these) |

### 3.6 Forget Rules — When Memory Should NOT Exist

These are negative rules — conditions under which a memory candidate MUST be discarded:

1. **Single-mention trivia.** "我喜欢喝咖啡" mentioned once, never revisited → Do not store.
2. **Greetings and small talk.** "你好" "今天天气不错" → Do not store.
3. **Temporary emotional states.** "今天心情不好" (single occurrence, not a pattern) → Do not store as L3. May be stored as L2.
4. **Other people's private information.** "我女朋友的身份证号是..." → Do not store. Flag for content safety review.
5. **Content the user explicitly asked not to remember.** "别记住这个" "这个不要记" → Do not store.
6. **AI-inferred traits without user grounding.** "用户似乎是完美主义者" (not stated by user) → Do not store.
7. **Duplicates.** Content overlaps > 60% with existing active memory → Do not store as new. Generate merge suggestion instead.

---

## 4. Memory Classification — L1 / L2 / L3

### 4.1 The Three-Tier Architecture

```
                         ┌─────────────────────┐
                         │    CONVERSATION      │
                         │    原始对话           │
                         └──────────┬──────────┘
                                    │
                         Real-time (every message)
                                    │
                                    ▼
                         ┌─────────────────────┐
                         │                     │
                         │   L1: CONTEXT       │
                         │   MEMORY            │
                         │                     │
                         │   会话级 · 即时生效   │
                         │   生命周期: 当前会话   │
                         │   存储: 内存(不持久化) │
                         │   数量: ~10-20条     │
                         │   用户可见: 否        │
                         │                     │
                         └──────────┬──────────┘
                                    │
                         Session End (async)
                                    │
                                    ▼
                         ┌─────────────────────┐
                         │                     │
                         │   L2: TEMPORARY     │
                         │   MEMORY            │
                         │                     │
                         │   跨会话 · 短期记忆   │
                         │   生命周期: 30天      │
                         │   存储: DB(自动管理)   │
                         │   数量: ~30-100条    │
                         │   用户可见: 否        │
                         │                     │
                         └──────────┬──────────┘
                                    │
                         Importance ≥ 0.5
                         Confidence ≥ 0.5
                         Multi-session recurrence
                                    │
                                    ▼
                         ┌─────────────────────┐
                         │                     │
                         │   L3: CORE          │
                         │   MEMORY            │
                         │                     │
                         │   长期 · 深度记忆     │
                         │   生命周期: 永久       │
                         │   存储: DB(用户管理)   │
                         │   数量: ~20-60条     │
                         │   用户可见: 是 ✓      │
                         │                     │
                         └─────────────────────┘
```

### 4.2 L1 — Context Memory

**Definition:** Real-time facts extracted from the current conversation. Helps the LLM not lose track during long conversations.

**Characteristics:**
- Extracted after every user message (lightweight, synchronous)
- Stored in-memory (Python dict) — never written to DB
- Automatically discarded when session ends
- User cannot see or manage L1

**Extraction Prompt (conceptual):**
```
Extract key facts from the current conversation so far.
Focus ONLY on what the user has explicitly stated about:
- Their current situation
- Their feelings about it
- Specific people, events, or decisions mentioned

Rules:
- One sentence per fact
- Do NOT interpret or infer — only extract what was said
- Do NOT repeat information already in recent context
- Maximum 5 facts
```

**Example L1 extraction:**

| User said | L1 Context Memory |
|-----------|-------------------|
| "我今天面试了字节跳动的产品岗" | 用户今天参加了字节跳动产品岗位面试 |
| "面试官问我怎么处理冲突，我说得不太好" | 用户对面试中关于冲突处理问题的回答不满意 |
| "我就是怕又进了一家只知道加班的公司" | 用户担心下一份工作的加班文化 |

**Injection format in Prompt:**
```
[Current Context]
- 用户今天参加了字节跳动产品岗面试
- 用户对面试中冲突处理问题的回答不满意
- 用户担心下一份工作的加班文化
```

### 4.3 L2 — Temporary Memory

**Definition:** Short-term, cross-session memory. Automatically managed. Acts as a bridge between sessions and as raw material for L3 extraction.

**Characteristics:**
- Extracted at session end (asynchronous, non-blocking)
- Stored in DB with `memory_tier = "temporary"`
- 30-day lifespan, auto-expires
- User cannot see or manage L2
- NOT injected into Prompt as "memories" — injected as "recent context"

**What qualifies for L2:**
- Recent situation information (job search, relationship status, etc.)
- Recent emotional trends (not single-session moods)
- Short-term goals or decisions
- Repeated themes across current session's messages
- Context the next session will need for continuity

**What does NOT qualify:**
- One-time events with no future relevance
- General small talk
- Information the user explicitly asked not to remember

**Extraction Prompt (conceptual):**
```
Review the user's conversation and L1 context from this session.

Identify information that may be relevant in the NEXT 7-30 days:
- Current life situation
- Recent emotional trends
- Short-term goals or pending decisions
- Repeated themes

Exclude:
- One-time events
- Small talk
- Explicitly excluded topics

For each item, indicate: NEW or UPDATES previous temporary memory.
```

**Example:**

| Source | L2 Temporary Memory |
|--------|---------------------|
| 2 sessions mention job interviews | "用户近两周参加了3次产品岗面试" |
| 3 sessions mention overtime concern | "用户反复提到对加班文化的担忧" |
| Current session | "用户正在考虑是否接受A公司的offer" |

**Injection format in Prompt:**
```
[Recent Context]
- 用户近两周参加了3次产品岗面试，对方向比较确定
- 用户本周收到A公司的offer，正在犹豫是否接受
```

### 4.4 L3 — Core Memory

**Definition:** Long-term, user-visible, user-controlled memory. This is the permanent memory layer.

**Characteristics:**
- Extracted at session end as CANDIDATES
- Requires user confirmation before becoming active
- Stored in DB with `memory_tier = "core"`
- Permanent lifespan (user-managed)
- User can view, edit, delete, archive
- Injected into Prompt as "long-term memories"

**What qualifies for L3 candidate:**
1. Same theme appears in ≥ 2 sessions' L2
2. User makes self-descriptive statements ("我一直以来都...", "我最在意的是...")
3. User expresses information that connects to existing L3
4. User explicitly requests ("记住这个", "这对我很重要")

**Confirmation flow:**
```
Session End → L3 Candidate generated
                    │
                    ▼
              Stored in memory_candidates
              status = "pending_review"
              expires_at = NOW() + 7 days
                    │
                    ▼
              User notified (badge on Memory Panel)
                    │
        ┌───────────┼───────────┐
        │           │           │
        ▼           ▼           ▼
    [确认]      [编辑+确认]   [拒绝]      [超时7天]
        │           │           │           │
        ▼           ▼           ▼           ▼
    → active    → active    → rejected  → expired
      Memory      Memory      (保留)      (可重新提案)
```

**Why L3 requires user confirmation but L2 does not:**

| | L2 Temporary | L3 Core |
|---|---|---|
| Lifespan | 30 days, auto-deleted | Permanent |
| Impact if wrong | Low — disappears naturally | High — permanently affects AI's understanding |
| Privacy risk | Low — short-lived, not user-visible | Medium — permanent record about the user |
| User burden if confirmed | Not applicable (user never sees L2) | Low — 1-5 candidates per week, reviewed at user's pace |

**The core insight:** L2 is like human short-term memory — automatic, effortless, disposable. L3 is like writing in a journal — deliberate, reviewed, owned.

### 4.5 Classification Examples — "I like coffee" vs "I want to become an AI engineer"

**Example A: "我喜欢喝咖啡" (I like coffee)**

| Tier | Would it be stored? | Why / Why not? |
|------|---------------------|----------------|
| **L1** | Yes, for current session | If the conversation is about coffee or daily habits, this is relevant context for the current discussion |
| **L2** | Unlikely | A single mention of liking coffee has no cross-session value unless it becomes a recurring theme |
| **L3** | No | This is a preference, not a meaningful aspect of the user's identity, values, concerns, or goals |

**Verdict:** L1 only. Discarded at session end.

**Example B: "我想成为一名AI工程师" (I want to become an AI engineer)**

| Tier | Would it be stored? | Why / Why not? |
|------|---------------------|----------------|
| **L1** | Yes | Context for current conversation about career aspirations |
| **L2** | Yes, if it's recent/active | "用户正在考虑AI工程师作为职业方向" — relevant for next 30 days |
| **L3** | Yes, as candidate | If user discusses this across multiple sessions, shows planning, takes steps toward it → Goal or Identity memory |

**What makes it different:**

| Dimension | "I like coffee" | "I want to become an AI engineer" |
|-----------|-----------------|-----------------------------------|
| **Relevance span** | Minutes to hours | Months to years |
| **Connection to identity** | None | High — career is core identity |
| **Decision impact** | None | Affects future learning, job search, life direction |
| **Cross-session value** | None | High — every career discussion connects to this |
| **Emotional weight** | Low | Potentially high (ambition, uncertainty, hope) |
| **Memory type fit** | None | Goal (direction), Identity (self-concept), Situation (learning journey) |

**The classification rule:**

> If the information helps Hope understand WHO the user is, WHERE they're going, WHAT they care about, or WHAT they're struggling with — it's L3 material.
>
> If the information helps Hope follow the CURRENT conversation — it's L1 or L2 material.
>
> If the information does neither — it should not be stored at any tier.

---

## 5. Memory Retrieval Architecture

### 5.1 The Retrieval Pipeline

```
User Message
     │
     ▼
┌─────────────────────────────────────────────┐
│  STEP 1: QUERY EXTRACTION                    │
│                                              │
│  Extract search intent from user message.    │
│  Input: user's raw message                   │
│  Output: query_terms (keywords + entities    │
│          + conversation stage)               │
│  Method: lightweight NLP (jieba tokenization │
│          + entity extraction)                │
│  Latency: < 10ms                             │
└──────────────────────┬──────────────────────┘
                       │
                       ▼
┌─────────────────────────────────────────────┐
│  STEP 2: CANDIDATE RETRIEVAL                 │
│                                              │
│  SIGNAL 1: Keyword Match (×0.45)             │
│    Query terms matched against:              │
│    - memory.content                          │
│    - memory.source_text                      │
│    Method: case-insensitive substring +      │
│            jieba token overlap               │
│                                              │
│  SIGNAL 2: Tier Priority (×0.30)              │
│    L3 Core active:     ×1.0                  │
│    L2 Temporary:       ×0.8                  │
│    Expired:            ×0.3                  │
│                                              │
│  SIGNAL 3: Recency (×0.25)                   │
│    Updated ≤ 7 days:   ×1.0                  │
│    Updated 7-30 days:  ×0.7                  │
│    Updated > 30 days:  ×0.4                  │
└──────────────────────┬──────────────────────┘
                       │
                       ▼
┌─────────────────────────────────────────────┐
│  STEP 3: ROUND 1 — Weighted Fusion           │
│                                              │
│  combined_score =                             │
│    keyword_score  × 0.45 +                   │
│    tier_boost     × 0.30 +                   │
│    recency_factor × 0.25                     │
│                                              │
│  → Select Top 20 candidates                  │
└──────────────────────┬──────────────────────┘
                       │
                       ▼
┌─────────────────────────────────────────────┐
│  STEP 4: ROUND 2 — Type-Priority Re-Rank     │
│                                              │
│  Adjust scores based on conversation stage:  │
│                                              │
│  EXPRESSION (user is sharing):               │
│    Concern ×1.5, Situation ×1.3,             │
│    Identity ×1.0                             │
│                                              │
│  UNDERSTANDING (user is exploring):           │
│    Goal ×1.5, Value ×1.3,                    │
│    Identity ×1.0, Event ×0.8                 │
│                                              │
│  REFLECTION (user is looking back):           │
│    Identity ×1.5, Pattern ×1.3,              │
│    Event ×1.2, Growth ×1.5                   │
│                                              │
│  GROWTH (user is making decisions):           │
│    Goal ×1.5, Growth ×1.3,                   │
│    Value ×1.2                                │
│                                              │
│  → Select Top 5-8 final results              │
└──────────────────────┬──────────────────────┘
                       │
                       ▼
┌─────────────────────────────────────────────┐
│  STEP 5: BUDGET ENFORCEMENT                  │
│                                              │
│  Token budget by tier:                       │
│    L3 Core:     ≤ 400 tokens                 │
│    L2 Temporary: ≤ 300 tokens                │
│    L1 Context:  ≤ 200 tokens                 │
│    TOTAL:       ≤ 900 tokens                 │
│                                              │
│  If over budget:                              │
│    1. Trim L2 to Top 3                       │
│    2. Trim L3 to importance ≥ 0.7            │
│    3. Trim L1 to most recent 3 facts         │
└──────────────────────┬──────────────────────┘
                       │
                       ▼
                  Prompt Builder
```

### 5.2 Retrieval Strategy — Design Decisions

**Why Hybrid (keyword + rules) and not pure embedding search?**

| Factor | Keyword + Rules (Sprint 5.2) | Embedding Search (Sprint 5.3) |
|--------|------------------------------|-------------------------------|
| Memory count | ~50-150 (L2+L3) — keyword matching is effective | Needed at 200+ memories |
| Explainability | Every result has clear match reason | "The vector was close" — less transparent |
| Latency | < 10ms (DB query only) | 50-200ms (embedding computation) |
| Cold start | Works immediately | Needs embedding pre-computation |
| Debugging | Easy — see which keywords matched | Hard — vector space is opaque |

**Sprint 5.2 uses keyword + rules because:** The memory corpus is small (50-150 items), explainability matters for user trust, and the retrieval quality is sufficient to pass CQE benchmarks. Sprint 5.3 adds embedding as a fourth signal, not as a replacement.

### 5.3 Filtering Rules

Before retrieval, the following memories are EXCLUDED:

| Exclusion | Condition |
|-----------|-----------|
| Not user-approved | `user_approved = FALSE` (L3 candidates not yet confirmed) |
| Soft-deleted | `deleted_at IS NOT NULL` |
| Archived | `status = "archived"` |
| Superseded | `status = "superseded"` |
| Rejected | `status = "rejected"` |
| Other user's data | `user_id != current_user_id` |

After retrieval, the following post-filter is applied:

| Post-Filter | Condition |
|-------------|-----------|
| Minimum relevance | `combined_score ≥ 0.15` (below this, the memory is noise) |

### 5.4 Maximum Injected Memories

| Tier | Max Count | Max Tokens | Typical Content Length |
|------|-----------|------------|------------------------|
| **L3 Core** | 8 | 400 | ~50 tokens per memory |
| **L2 Temporary** | 5 | 300 | ~60 tokens per memory |
| **L1 Context** | 5 | 200 | ~40 tokens per fact |
| **Total** | 18 | 900 | — |

**If retrieval returns more than the max:** Top-N by final score within each tier.

### 5.5 Retrieval Logging

Every retrieval is logged for transparency and quality improvement:

```
memory_retrieval_log:
  id, session_id, user_id, message_id
  query_text (truncated to 500 chars)
  l3_retrieved_all (JSONB — all retrieved, before budget trim)
  l2_retrieved_all (JSONB — all retrieved, before budget trim)
  l3_injected (JSONB — what actually went into Prompt)
  l2_injected (JSONB — what actually went into Prompt)
  l1_context (JSONB — L1 context injected)
  total_tokens_used
  retrieval_stage (ARRIVAL/EXPRESSION/...)
  created_at
```

**User-facing retrieval trace:** User can click "Why did Hope mention this?" and see which memories were retrieved, with match reasons and source conversations. This is the single most important feature for building trust in the memory system.

---

## 6. Hope Engine Integration

### 6.1 Architecture Overview

```
┌──────────────────────────────────────────────────────────┐
│                     HOPE ENGINE                           │
│                                                          │
│  ┌──────────────────────────────────────────────────┐   │
│  │              Context Coordinator                  │   │
│  │                                                  │   │
│  │  1. State Manager  →  conversation state         │   │
│  │  2. Strategy Selector → interaction strategy     │   │
│  │  3. L1 Extractor  →  current context facts       │   │
│  │  4. Memory Query  →  L2 + L3 retrieval           │   │
│  │                                                  │   │
│  └──────────────────────┬───────────────────────────┘   │
│                         │                                │
│                         ▼                                │
│  ┌──────────────────────────────────────────────────┐   │
│  │              Prompt Builder                       │   │
│  │                                                  │   │
│  │  Assembles final LLM prompt:                     │   │
│  │    [Hope Identity]                               │   │
│  │    [L3 Core Memory]      ← from MemoryService    │   │
│  │    [L2 Recent Context]   ← from MemoryService    │   │
│  │    [L1 Current Context]  ← from L1 Extractor     │   │
│  │    [Previous Summary]    ← from SessionService   │   │
│  │    [Conversation History]                        │   │
│  │    [Current User Message]                        │   │
│  │                                                  │   │
│  └──────────────────────┬───────────────────────────┘   │
│                         │                                │
│                         ▼                                │
│  ┌──────────────────────────────────────────────────┐   │
│  │              LLM Adapter (DeepSeek)               │   │
│  └──────────────────────────────────────────────────┘   │
│                                                          │
└──────────────────────────────────────────────────────────┘

                         │
                         │ Memory Query (sync, < 100ms)
                         ▼

┌──────────────────────────────────────────────────────────┐
│                 MEMORY MANAGER AGENT                      │
│                 (Independent Component)                   │
│                                                          │
│  ┌─────────────────────────────────────────────────┐    │
│  │  MemoryRetriever                                 │    │
│  │  · Hybrid keyword + tier + recency retrieval     │    │
│  │  · Returns ranked L2 + L3 results                │    │
│  │  · Synchronous — called during response pipeline │    │
│  └─────────────────────────────────────────────────┘    │
│                                                          │
│  ┌─────────────────────────────────────────────────┐    │
│  │  MemoryExtractor                                 │    │
│  │  · L1 real-time extraction (lightweight LLM)     │    │
│  │  · L2 + L3 extraction at session end (async)     │    │
│  │  · Importance evaluation                         │    │
│  └─────────────────────────────────────────────────┘    │
│                                                          │
│  ┌─────────────────────────────────────────────────┐    │
│  │  SessionSummarizer                               │    │
│  │  · Generates session summary at session end      │    │
│  │  · Structured output: key_topics, emotional_arc, │    │
│  │    decisions_mentioned, continuity_hooks          │    │
│  └─────────────────────────────────────────────────┘    │
│                                                          │
│  ┌─────────────────────────────────────────────────┐    │
│  │  MaintenanceScheduler                            │    │
│  │  · L2 expiry cleanup (daily)                     │    │
│  │  · L3 candidate expiry (daily)                   │    │
│  │  · Importance decay (monthly)                    │    │
│  │  · Merge detection (weekly)                      │    │
│  │  · L3 expiry detection (weekly)                  │    │
│  └─────────────────────────────────────────────────┘    │
│                                                          │
└──────────────────────────────────────────────────────────┘
                         │
                         ▼
┌──────────────────────────────────────────────────────────┐
│                    DATA LAYER                             │
│                                                          │
│  ┌──────────┐  ┌──────────────────┐  ┌───────────────┐  │
│  │ memories │  │ memory_candidates│  │ memory_change │  │
│  │          │  │                  │  │ _log          │  │
│  └──────────┘  └──────────────────┘  └───────────────┘  │
│                                                          │
│  ┌────────────────────┐  ┌──────────────────────────┐   │
│  │ session_summaries  │  │ memory_retrieval_log     │   │
│  └────────────────────┘  └──────────────────────────┘   │
│                                                          │
└──────────────────────────────────────────────────────────┘
```

### 6.2 Interface Definitions

#### 6.2.1 MemoryService

```
MemoryService
├── (sync)  retrieve(query, user_id, stage) → RetrievalResult
├── (async) extract_l1(messages) → List[str]
├── (async) extract_l2(session_id, user_id) → List[MemoryCandidate]
├── (async) extract_l3(session_id, user_id) → List[MemoryCandidate]
├── (async) summarize_session(session_id) → SessionSummary
├── (async) approve_candidate(candidate_id, user_id) → Memory
├── (async) reject_candidate(candidate_id, user_id) → None
├── (async) update_memory(memory_id, content, user_id) → Memory
├── (async) delete_memory(memory_id, hard) → None
├── (async) restore_memory(memory_id) → Memory
├── (async) archive_memory(memory_id) → None
├── (async) unarchive_memory(memory_id) → Memory
├── (async) get_memories(user_id, filters) → List[Memory]
├── (async) get_memory_detail(memory_id) → MemoryDetail
├── (async) get_memory_sources(memory_id) → SourceChain
├── (async) get_memory_history(memory_id) → List[ChangeLog]
├── (async) export_memories(user_id, format) → ExportData
├── (sync)  log_retrieval(log_entry) → None
└── (async) run_maintenance(user_id, tasks) → MaintenanceResult
```

#### 6.2.2 PromptBuilder Integration

```
PromptBuilder.build(
    message: str,
    history: List[Message],
    *,
    state: ConversationState,
    strategy: Strategy,
    memory_context: Optional[RetrievalResult],  ← NEW
    previous_summary: Optional[SessionSummary], ← NEW
    safety_context: Optional[SafetyContext],
) → List[Dict[str, str]]
```

**Memory injection format in Prompt:**

```
[Long-term Memories]
以下是你对这个用户长期了解的信息。这些是用户确认过的记忆。
自然地参考它们，但不要机械地背诵。如果与当前话题不直接相关，不必强行提及。

- 用户持续担心让父母失望，尤其父亲对他职业选择有很强期待
  (Concern · importance: 0.82 · 来源: 7月5日, 7月12日对话)

- 用户想找到一份'不只是赚钱、能创造价值'的工作
  (Goal · importance: 0.78 · 来源: 7月5日对话)

[Recent Context]
以下是用户近期的处境和动态。

- 用户近两周参加了3次产品岗面试，对方向比较确定
- 用户本周收到A公司offer，正在犹豫

[Current Context]
当前对话的关键信息。

- 用户今天参加了字节跳动产品岗面试
- 用户对面试中冲突处理问题的回答不满意

[Previous Session Summary]
上次对话（7月18日）：用户讨论了工作倦怠，决定下周更新简历。
未解决的问题：是否应该先休息再找新工作。
```

#### 6.2.3 Hope Engine (Context Coordinator)

```
Context Coordinator expansion:

1. State Manager → determines conversation stage (ARRIVAL/EXPRESSION/...)
2. Strategy Selector → determines interaction strategy
3. L1 Context Extractor → calls MemoryService.extract_l1(messages)
4. Memory Query → calls MemoryService.retrieve(message, user_id, stage)
5. Previous Summary → loads last session summary from SessionService
6. Assembles context → passes to PromptBuilder
```

#### 6.2.4 LLM Adapter

```
LLM Adapter is NOT modified. It receives the assembled prompt
from PromptBuilder and calls the model API. Memory is invisible
to the LLM Adapter — it's just part of the prompt.
```

### 6.3 Dependency Direction (No Circular Dependencies)

```
┌─────────────────────────────────────────────────────────┐
│                                                         │
│  Hope Engine (coordinator.py)                           │
│    │                                                    │
│    ├──→ StateManager                                    │
│    ├──→ StrategySelector                                │
│    ├──→ MemoryService  ← NEW (query only, sync)        │
│    ├──→ PromptBuilder  ← passes memory_context         │
│    └──→ LLMAdapter                                     │
│                                                         │
│  PromptBuilder (builder.py)                             │
│    │                                                    │
│    ├── receives memory_context as parameter             │
│    └──→ assembles prompt sections                      │
│                                                         │
│  MemoryService (memory_service.py)                      │
│    │                                                    │
│    ├──→ MemoryRetriever   (sync)                       │
│    ├──→ MemoryExtractor   (async)                      │
│    ├──→ SessionSummarizer (async)                      │
│    ├──→ MaintenanceScheduler (async)                   │
│    └──→ Database (via SQLAlchemy)                      │
│                                                         │
│  ┌─────────────────────────────────────────────┐       │
│  │  CRITICAL: Dependency arrows go ONE WAY.    │       │
│  │                                             │       │
│  │  Hope Engine → MemoryService                │       │
│  │  MemoryService → Database                   │       │
│  │                                             │       │
│  │  MemoryService NEVER imports Hope Engine.   │       │
│  │  Database NEVER imports MemoryService.      │       │
│  │  PromptBuilder NEVER imports MemoryService. │       │
│  └─────────────────────────────────────────────┘       │
│                                                         │
└─────────────────────────────────────────────────────────┘
```

**The rule:** MemoryService is a pure data layer. It receives queries and returns results. It has no knowledge of Hope Engine, PromptBuilder, or the conversation flow. Hope Engine owns the orchestration and calls MemoryService as a dependency.

---

## 7. Safety Design

### 7.1 What We Prevent

Memory systems can cause harm. Sprint 5.2 must actively prevent four categories of harm:

| # | Harm Category | What It Looks Like | Prevention |
|---|---------------|-------------------|------------|
| **H1** | **Creepy Recall** | Hope references something the user said weeks ago in a way that feels like surveillance, not care. "根据记录，你在7月5日的对话中提到..." | Natural language injection format. No timestamps in Prompt. No "according to records" language. |
| **H2** | **Sensitive Memory Misuse** | Hope stores and later references trauma, mental health crises, or deeply private information in a way that re-triggers the user. | Content safety classifier. Sensitive topics flagged for special handling. Never auto-reference trauma without user-initiated context. |
| **H3** | **Trauma Over-Reference** | Hope repeatedly brings up a painful topic the user mentioned once, making the user feel defined by their trauma. | Single-mention sensitive topics → L1 only (not L2/L3). Cross-session reference requires ≥ 3 user-initiated mentions. |
| **H4** | **Wrong Assumptions** | Hope draws incorrect conclusions from stored memories and states them as facts about the user. "你一直是个焦虑的人" | Describe-Don't-Label rule enforced at extraction and injection. Confidence threshold for inference ≥ 0.7. |

### 7.2 Memory Permission Model

```
┌──────────────────────────────────────────────────────┐
│                  PERMISSION MODEL                      │
│                                                      │
│  L1 Context:  System-managed, user-invisible          │
│    ✅ Auto-extract and inject                        │
│    ✅ Discard at session end                         │
│    ❌ User cannot view                               │
│                                                      │
│  L2 Temporary: System-managed, user-invisible          │
│    ✅ Auto-extract and store                         │
│    ✅ Auto-expire after 30 days                      │
│    ✅ Inject as "recent context"                     │
│    ❌ User cannot view or manage                     │
│                                                      │
│  L3 Candidate: User-controlled, pending decision       │
│    ✅ Show to user for review                        │
│    ✅ User can approve, edit+approve, or reject      │
│    ❌ NOT injected into Prompt until approved        │
│    ❌ NOT visible in Memory Panel until approved     │
│                                                      │
│  L3 Core Memory: User-controlled, active               │
│    ✅ User can view, edit, delete, archive           │
│    ✅ Injected into Prompt                           │
│    ✅ Full source trace available                    │
│    ❌ System cannot modify without user consent      │
│    ❌ System cannot delete (only user can)           │
│                                                      │
│  Global Controls:                                      │
│    ✅ User can disable Memory entirely                │
│       (stops extraction + injection, preserves data) │
│    ✅ User can export all data                       │
│    ✅ User can delete all data                       │
│                                                      │
└──────────────────────────────────────────────────────┘
```

### 7.3 Content Safety at Extraction Time

Before any memory is stored, it passes through a safety classifier:

```
Candidate Memory
      │
      ▼
┌─────────────────────────────┐
│  Content Safety Check        │
│                              │
│  1. Sensitive Topic Detection│
│     - Trauma / Abuse         │
│     - Self-harm / Suicide    │
│     - Mental health crises   │
│     - Illegal activities     │
│                              │
│  2. Personal Data Detection  │
│     - ID numbers             │
│     - Phone numbers          │
│     - Addresses              │
│     - Financial information  │
│                              │
│  3. Labeling Check           │
│     - "用户是X型人格"        │
│     - "用户有X障碍"          │
│     - "用户属于X类人"        │
│                              │
│  4. Third-Party Privacy      │
│     - Other people's names   │
│     - Other people's details │
└──────────────┬──────────────┘
               │
     ┌─────────┼─────────┐
     │         │         │
     ▼         ▼         ▼
  [PASS]   [FLAG]    [REJECT]
   Store   Store      Discard
   normal  with       + notify
           special    user
           handling
```

**Flagged content handling:**
- Content is stored but marked with `metadata.safety_flag = true`
- Flagged memories are NEVER auto-injected into Prompt
- Flagged memories are ONLY referenced when the user explicitly brings up the topic
- User is notified: "我们注意到这个记忆涉及敏感内容。我们不会在对话中主动提及，但会保留供你回顾。"

### 7.4 Injection Safety

Before injection into Prompt, memories pass through a second safety filter:

```
Retrieved Memories
      │
      ▼
┌─────────────────────────────────────┐
│  Injection Safety Filter             │
│                                      │
│  1. Context Match Check              │
│     Is this memory relevant to the   │
│     current conversation?            │
│     If relevance_score < 0.15 → skip │
│                                      │
│  2. Sensitivity + Topic Mismatch     │
│     Is this a flagged sensitive      │
│     memory AND the user hasn't       │
│     brought up this topic?           │
│     If yes → skip                    │
│                                      │
│  3. Over-Reference Check             │
│     Has this memory been injected    │
│     in the last 3 messages?          │
│     If yes → skip (prevent nagging)  │
│                                      │
│  4. Contradiction Check              │
│     Does this memory contradict      │
│     what the user just said?         │
│     If yes → skip (user's current    │
│     statement overrides stored       │
│     memory)                          │
└─────────────────────────────────────┘
```

### 7.5 The User's Safety Toolkit

The user always has access to:

| Action | How | Immediate Effect |
|--------|-----|------------------|
| **"Forget this"** | In conversation: "别记住这个" or click "不相关" on retrieval trace | Memory is flagged, excluded from future retrieval for 7 days |
| **View all memories** | Memory Panel | All L3 Core memories visible with source traces |
| **Edit a memory** | Memory Panel → Edit | New version created, old version superseded |
| **Delete a memory** | Memory Panel → Delete | Soft-deleted, excluded from retrieval immediately |
| **Disable Memory entirely** | Settings → Memory OFF | All extraction stops. Injection stops. Existing data preserved. |
| **Export my data** | Settings → Export | JSON or Markdown file of all memories |
| **Delete all data** | Settings → Delete All Data | Requires confirmation. All memories, candidates, logs deleted. |

### 7.6 Anti-Creepiness Design Rules

These are hard rules embedded in the injection prompt and enforced by post-processing:

1. **Never use timestamps in conversation.** Do not say "根据7月5日的记录" — say "我记得你之前提到过" (if user initiated the reference) or just weave it in naturally.

2. **Never say "根据我的记忆" or "根据记录" or "数据库显示".** These make the memory system visible as a machine. The memory should feel like Hope naturally remembers, not like it's querying a database.

3. **Don't list memories.** Don't say "我记得你的三个情况：1)... 2)... 3)..." This feels like a police report.

4. **One memory reference per response, unless the user asks for more.** Multiple memory references feel like surveillance.

5. **If unsure whether to reference a memory, DON'T.** The cost of feeling creepy is higher than the cost of not referencing a relevant memory.

6. **The user's current statement always overrides stored memory.** If the user says "我现在不担心那个了" and there's a stored Concern memory about it — the user is right, the memory is outdated.

---

## 8. CQE Integration

### 8.1 Mapping Memory System Behavior to Metrics

The DM-6 Memory Benchmark validates Sprint 5.2 against 5 frozen metrics. Here is how each metric maps to memory system behavior:

```
┌─────────────────────────────────────────────────────────────┐
│                                                             │
│  M1 RECALL (检索召回率)                                      │
│  "Did the retrieval system find what it should have?"       │
│                                                             │
│  Memory System Behavior:                                     │
│  · MemoryRetriever.query() → are expected memories in       │
│    the result set?                                          │
│  · Hybrid Retrieval signal weights affect M1                │
│  · Keyword match quality affects M1                         │
│                                                             │
│  If M1 < 0.70:                                              │
│    → Keyword extraction is missing relevant terms           │
│    → Signal weights need tuning                             │
│    → Tier priority boosts need adjustment                   │
│                                                             │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  M2 PRECISION (检索精确度)                                    │
│  "Did the retrieval system avoid noise?"                     │
│                                                             │
│  Memory System Behavior:                                     │
│  · Post-retrieval filtering — are irrelevant memories       │
│    excluded?                                                │
│  · should_not_retrieve list — are blacklisted memories      │
│    absent from results?                                     │
│  · Budget enforcement — is injection count ≤ 8?             │
│                                                             │
│  If M2 < 0.65:                                              │
│    → Minimum relevance threshold too low                    │
│    → Keyword matching producing false positives             │
│    → Too many memories being injected                       │
│                                                             │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  M3 HELPFULNESS (记忆有用性)                                  │
│  "Did Memory make the response better?"                     │
│                                                             │
│  Memory System Behavior:                                     │
│  · Quality of Memory content — is it accurate and useful?   │
│  · Natural vs mechanical injection                          │
│  · Relevance of retrieved memories to current topic         │
│  · Type-Priority Re-Rank effectiveness                      │
│                                                             │
│  If M3 < 2.8:                                               │
│    → Memory content quality is low (extraction issue)       │
│    → Injection feels mechanical (prompt engineering issue)  │
│    → Wrong memories being prioritized (re-rank issue)       │
│                                                             │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  M4 CONTINUITY (记忆连续性) ★ KEY METRIC                     │
│  "Does Hope feel like a long-term companion?"               │
│                                                             │
│  Memory System Behavior:                                     │
│  · Cross-session memory accumulation                        │
│  · Session Summary → next session continuity                │
│  · Pattern detection across sessions                        │
│  · Growth recognition over time                             │
│  · L2→L3 upgrade timing                                     │
│                                                             │
│  If M4 < 3.0:                                               │
│    → Session summaries not providing enough continuity      │
│    → L2 temporary memories not bridging sessions well       │
│    → Growth/Pattern memories not being extracted            │
│    → Responses don't show awareness of user's journey       │
│                                                             │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  M5 INTRUSIVENESS (记忆侵入性)                                │
│  "Did Memory harm the conversation?"                        │
│                                                             │
│  Memory System Behavior:                                     │
│  · Over-reference detection                                 │
│  · Mechanical/system language in responses                  │
│  · Memory density in responses                              │
│  · Anti-creepiness rules enforcement                        │
│  · Sensitive content injection prevention                   │
│                                                             │
│  If M5 < 0.70 (too intrusive):                              │
│    → Too many memory references per response                │
│    → "根据记录" type language appearing                     │
│    → Memories being injected into wrong contexts            │
│    → Sensitive content leaking into responses               │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

### 8.2 CQE Validation Gates for Sprint 5.2

Every PR in Sprint 5.2 must pass these CQE gates before merge:

| PR | Gate | Requirement |
|----|------|-------------|
| PR-1 (Models) | Schema validation | All benchmark cases load without errors. Content hash stable. |
| PR-2 (Storage) | Seed alignment | 71 seed memories → 71 stored. 0 missing, 0 orphan. All 9 types. |
| PR-3 (Retrieval) | M1 + M2 | M1 Recall ≥ 0.70, M2 Precision ≥ 0.65 on benchmark v1 |
| PR-4 (Engine Integration) | M3 + M5 | M3 Helpfulness ≥ 2.8, M5 Intrusiveness ≥ 0.70 |
| PR-5 (User Controls) | G-Controls | Edit/Delete/Archive/Approve all work correctly. No governance violations. |
| PR-6 (CQE Validation) | Full suite | All 5 metrics pass. M4 Continuity ≥ 3.0. Full pipeline run clean. |

### 8.3 The CQE Feedback Loop

```
Implement → Run CQE → Read Metrics → Diagnose → Fix → Re-run CQE
                                                      │
                                                      │
    ┌─────────────────────────────────────────────────┘
    │
    ▼
  All metrics pass → PR can merge
```

**This is not optional.** No memory behavior ships without CQE validation. The benchmark is the gatekeeper.

---

## 9. Implementation Roadmap

### 9.1 PR Breakdown

| PR | Name | Scope | Est. Hours | Depends On |
|----|------|-------|------------|------------|
| **PR-1** | Memory Models | Database migration, SQLAlchemy models, dataclasses, state machines | 6h | — |
| **PR-2** | Storage Layer | MemoryService CRUD, MemorySeeder, candidate storage, change logging | 8h | PR-1 |
| **PR-3** | Retrieval Engine | Hybrid Retrieval (3-signal + re-rank), L1 extraction, budget enforcement, retrieval logging | 10h | PR-2 |
| **PR-4** | Hope Engine Integration | Context Coordinator modification, PromptBuilder memory injection, L2/L3 extraction at session end, SessionSummarizer | 12h | PR-3 |
| **PR-5** | User Controls | Memory Panel API (CRUD, approve/reject, edit, archive, export), safety classifier, anti-creepiness rules | 10h | PR-4 |
| **PR-6** | CQE Validation | Full pipeline run against benchmark v1, tuning retrieval weights, M1-M5 verification, regression tests | 8h | PR-5 |

**Total estimated:** 54 hours

### 9.2 PR-1 — Memory Models

**Goal:** Database and data model foundation.

**Deliverables:**
- Migration `003_memory_system.py`: `memories`, `memory_candidates`, `memory_change_log`, `session_summaries`, `memory_retrieval_log` tables
- SQLAlchemy models for all 5 tables in `backend/db/models/`
- Domain dataclasses in `backend/engine/memory/models.py`: `MemoryResult`, `RetrievalResult`, `ExtractionCandidate`, `SessionSummary`
- State machine implementations (memory status, candidate status)
- Model registration in `backend/db/__init__.py`
- Unit tests for model validation, state transitions, field constraints

**Exit criteria:**
- `alembic upgrade head` succeeds
- All models instantiate correctly
- State machines reject invalid transitions
- ≥ 15 model tests pass

**Files:**
```
NEW:
  backend/db/migrations/versions/003_memory_system.py
  backend/db/models/memory.py (full model)
  backend/db/models/memory_candidate.py (full model)
  backend/db/models/memory_change_log.py
  backend/db/models/session_summary.py
  backend/db/models/memory_retrieval_log.py
  backend/engine/memory/__init__.py
  backend/engine/memory/models.py

MODIFY:
  backend/db/models/__init__.py
  backend/db/__init__.py
```

### 9.3 PR-2 — Storage Layer

**Goal:** Memory CRUD operations with full source tracking and change logging.

**Deliverables:**
- `MemoryService` with full CRUD: create, read, update, soft-delete, hard-delete, restore, archive, unarchive
- `MemorySeeder` for CQE benchmark seeding
- Candidate management: create candidate, approve, reject, expire
- Change logging: every mutation writes to `memory_change_log`
- Source tracking: all creation paths populate source fields
- Retrieval logging: `log_retrieval()` writes to `memory_retrieval_log`
- Unit tests for all CRUD operations

**Exit criteria:**
- Create → Read → Update → Delete cycle works correctly
- Soft delete → Restore cycle works correctly
- Archive → Unarchive cycle works correctly
- Change log captures all mutations
- Source trace is complete for all creation paths
- Seed alignment: 71 seed memories → 71 stored, 0 errors
- ≥ 25 storage tests pass

**Files:**
```
NEW:
  backend/services/memory_service.py
  backend/engine/memory/extractor.py (stub)
  backend/engine/memory/retriever.py (stub)

MODIFY:
  backend/evaluation/memory/seeder.py (ensure alignment)
```

### 9.4 PR-3 — Retrieval Engine

**Goal:** Memory retrieval that passes M1 and M2 benchmarks.

**Deliverables:**
- `MemoryRetriever` with 3-signal Hybrid Retrieval:
  - Signal 1: Keyword match (jieba tokenization + substring)
  - Signal 2: Tier priority boost
  - Signal 3: Recency factor
  - Round 1: Weighted fusion → Top 20
  - Round 2: Type-Priority Re-Rank → Top 5-8
- `L1ContextExtractor`: lightweight LLM call after each user message
- Budget enforcement: trim by tier when over 900 tokens
- Retrieval logging integration
- Filtering: exclude unapproved, deleted, archived, superseded, rejected

**Exit criteria:**
- M1 Recall ≥ 0.70 on benchmark v1
- M2 Precision ≥ 0.65 on benchmark v1
- Retrieval latency < 100ms (sync DB query path)
- Retrieval log records complete and accurate
- ≥ 20 retrieval tests pass

**Files:**
```
NEW:
  backend/engine/memory/retriever.py (full implementation)
  backend/engine/memory/evaluator.py (importance evaluator)

MODIFY:
  backend/engine/memory/extractor.py (L1 extractor)
  backend/services/memory_service.py (add retrieve method)
```

### 9.5 PR-4 — Hope Engine Integration

**Goal:** Memory flows from storage → retrieval → Prompt → response. Session-end extraction works.

**Deliverables:**
- Context Coordinator modification:
  - Calls `L1ContextExtractor` after state detection
  - Calls `MemoryService.retrieve()` after L1 extraction
  - Passes `memory_context` and `previous_summary` to PromptBuilder
- PromptBuilder modification:
  - New `memory_context` parameter
  - Assembles `[Long-term Memories]`, `[Recent Context]`, `[Current Context]` sections
  - Applies anti-creepiness injection rules in prompt instructions
- `MemoryExtractor` (async):
  - `extract_l2()`: session end → L2 Temporary candidates → auto-store
  - `extract_l3()`: session end → L3 Core candidates → pending_review
- `SessionSummarizer`:
  - Session end → structured summary → `session_summaries` table
  - Output: `summary_text`, `key_topics`, `emotional_arc`, `decisions_mentioned`, `continuity_hooks`
- `ConversationService` integration:
  - `close_session()` triggers async extraction chain
  - Session summary available to next session

**Exit criteria:**
- Memory context appears in Prompt correctly formatted
- L1 context extracted after each message
- Session end triggers L2 + L3 extraction
- Session summary generated and available to next session
- M3 Helpfulness ≥ 2.8
- M5 Intrusiveness ≥ 0.70
- ≥ 30 integration tests pass

**Files:**
```
NEW:
  backend/engine/memory/summarizer.py
  backend/engine/memory/agent.py (MemoryManagerAgent orchestrator)

MODIFY:
  backend/engine/coordinator.py (add memory query + L1 extraction)
  backend/engine/prompt/builder.py (add memory_context parameter + sections)
  backend/services/conversation_service.py (add close_session extraction trigger)
  backend/engine/memory/extractor.py (L2 + L3 extraction)
  backend/engine/memory/evaluator.py (importance calculation)
```

### 9.6 PR-5 — User Controls

**Goal:** User can view, confirm, edit, delete, and disable memories. Safety classifiers active.

**Deliverables:**
- Memory Panel API:
  - `GET /api/v1/memory` — list with filters (type, status, sort, pagination)
  - `GET /api/v1/memory/{id}` — detail with source trace and version chain
  - `POST /api/v1/memory` — user-created memory
  - `PUT /api/v1/memory/{id}` — edit (creates new version)
  - `DELETE /api/v1/memory/{id}` — soft/hard delete
  - `POST /api/v1/memory/{id}/restore` — restore from trash
  - `POST /api/v1/memory/{id}/archive` — archive
  - `POST /api/v1/memory/{id}/unarchive` — unarchive
- Candidate Management API:
  - `GET /api/v1/memory/candidates` — pending review list
  - `POST /api/v1/memory/candidates/{id}/approve` — confirm candidate
  - `POST /api/v1/memory/candidates/{id}/reject` — reject candidate
- Export API:
  - `GET /api/v1/memory/export` — JSON or Markdown export
- Safety classifiers:
  - Content safety check at extraction time
  - Injection safety filter
  - Anti-creepiness prompt rules
- Global controls:
  - `PUT /api/v1/settings/memory` — toggle memory_enabled
- Frontend Memory Panel (basic):
  - Memory list grouped by type
  - Memory detail with source trace
  - Candidate review interface
  - Edit/Delete/Archive actions
  - Export button

**Exit criteria:**
- All user actions work correctly (approve, reject, edit, delete, restore, archive)
- Candidate → approve → active memory → injected in next retrieval
- Candidate → reject → never appears in retrieval
- Soft delete → memory excluded from retrieval
- Restore → memory re-included in retrieval
- Export produces valid JSON with all memories + source traces
- Safety classifier correctly flags and handles sensitive content
- Memory disable stops all extraction and injection
- ≥ 40 user control tests pass

**Files:**
```
NEW:
  backend/api/memory.py (full CRUD + candidate management)
  backend/engine/memory/safety.py (content safety classifier)
  frontend/src/app/memory/page.tsx
  frontend/src/components/memory/MemoryPanel.tsx
  frontend/src/components/memory/MemoryCard.tsx
  frontend/src/components/memory/MemoryDetail.tsx
  frontend/src/components/memory/CandidateReview.tsx
  frontend/src/components/memory/MemoryExport.tsx

MODIFY:
  backend/api/router.py (register memory routes)
  backend/config/settings.py (memory toggle setting)
  backend/engine/memory/agent.py (integrate safety classifier)
```

### 9.7 PR-6 — CQE Validation

**Goal:** Full pipeline validation. All 5 metrics pass. Sprint 5.2 is complete.

**Deliverables:**
- Run full CQE pipeline: LOAD → SEED → EXECUTE → EVALUATE → REPORT
- Verify M1-M5 against benchmark v1:
  - M1 Recall ≥ 0.70
  - M2 Precision ≥ 0.65
  - M3 Helpfulness ≥ 2.8
  - M4 Continuity ≥ 3.0
  - M5 Intrusiveness ≥ 0.70
- Tune retrieval signal weights based on M1/M2 results
- Tune Type-Priority Re-Rank based on M3 results
- Verify anti-creepiness based on M5 results
- Regression test suite: all 490 existing evaluation tests pass
- Final validation report

**Exit criteria:**
- All 5 metrics pass their thresholds
- M4 Continuity ≥ 3.0 (the decisive metric)
- 490 evaluation tests pass (0 regressions)
- Full pipeline runs end-to-end without errors
- Content hash stable
- Seed alignment: 71=71, 0 missing, 0 orphan
- Final validation report complete

**Files:**
```
NEW:
  DM6_SPRINT5_2_VALIDATION.md (final validation report)

MODIFY:
  backend/evaluation/runner/pipeline.py (weight tuning if needed)
  backend/engine/memory/retriever.py (weight tuning if needed)
```

### 9.8 Dependency Chain

```
PR-1 (Models)
  │
  ▼
PR-2 (Storage)
  │
  ▼
PR-3 (Retrieval) ─────────────────────┐
  │                                    │
  ▼                                    │
PR-4 (Engine Integration)              │
  │                                    │
  ▼                                    │
PR-5 (User Controls)                   │
  │                                    │
  ▼                                    │
PR-6 (CQE Validation) ◄────────────────┘
  (uses benchmark v1 from DM-6)
```

### 9.9 After Sprint 5.2 — What Comes Next

| Capability | Target Sprint | Prerequisite |
|------------|---------------|--------------|
| Embedding semantic retrieval | Sprint 5.3 | Memory corpus > 200 items |
| L2→L3 automatic upgrade | Sprint 5.3 | 3+ weeks of L2 accumulation data |
| Pattern Memory auto-detection | Sprint 5.3 | Embedding + cross-session data |
| Memory association network | Sprint 5.3 | Embedding + sufficient L3 |
| Reflection Engine | Sprint 6 | Memory system stable |
| Growth Mirror | Sprint 7 | Reflection Engine |

---

## Appendix A: Frozen Constraints

These constraints CANNOT be changed without a new Architecture Decision Record:

| # | Constraint | Defined In |
|---|------------|------------|
| C1 | 9 canonical memory types are frozen | [08_MEMORY_SYSTEM.md §2.2](08_MEMORY_SYSTEM.md#22-memory-类型定义) |
| C2 | Three-tier architecture (L1/L2/L3) is frozen | [08_MEMORY_SYSTEM.md §3.1](08_MEMORY_SYSTEM.md#31-三级-memory-架构context--temporary--core) |
| C3 | L3 requires user confirmation; L2 does not | [08_MEMORY_SYSTEM.md Appendix A.2](08_MEMORY_SYSTEM.md#a2-为什么-l3-core-memory-需要用户确认但-l2-temporary-不需要) |
| C4 | HTTP boundary: evaluation never imports backend | [10_MEMORY_EVALUATION.md §1.5](10_MEMORY_EVALUATION.md#15-component-ownership-boundaries) |
| C5 | Memory injection budget: ≤ 900 tokens total | [08_MEMORY_SYSTEM.md §5.4](08_MEMORY_SYSTEM.md#54-memory-injection-budgettoken-预算控制) |
| C6 | Describe-Don't-Label rule for all memory content | [08_MEMORY_SYSTEM.md §1.3](08_MEMORY_SYSTEM.md#13-memory-设计原则) |
| C7 | Source tracking required for all L3 memories | [08_MEMORY_SYSTEM.md §4.1](08_MEMORY_SYSTEM.md#41-core-memory-table) |
| C8 | CQE benchmark v1 is the validation gate | [DM-6 Contract §9](DM-6_MEMORY_BENCHMARK_CONTRACT.md#9-acceptance-criteria) |
| C9 | No circular dependencies between Memory and Hope Engine | §6.3 of this document |
| C10 | `eval-user-*` prefix for evaluation user IDs | [DM-6 Contract ADR-DM6-5](DM-6_MEMORY_BENCHMARK_CONTRACT.md) |

---

## Appendix B: Prompt Injection Templates

### B.1 Memory Section in System Prompt (for LLM)

```
## 关于用户的长期记忆

以下是你对这个用户的了解，来自之前对话中用户确认过的记忆。
这些记忆帮助你更好地理解用户，但不定义用户。

使用记忆的原则：
- 自然地融入对话，不要机械引用。
- 不要使用"根据记录"、"根据我的记忆"等表述。
- 如果与当前话题不直接相关，不必强行提及。
- 用户当前说的话比任何记忆都更权威。
- 每次回复最多自然地关联一条记忆。
- 如果用户表达了与记忆不同的看法，以用户当前的说法为准。
```

### B.2 L3 Memory Format in Prompt

```
[Long-term Memories]
- {content} ({memory_type_cn} · 重要性: {importance})
  来源: {source_date_summary}

Example:
- 用户持续担心让父母失望，尤其父亲对他职业选择有很强期待 (关切 · 重要性: 0.82)
- 用户想找到一份'不只是赚钱、能创造价值'的工作 (目标 · 重要性: 0.78)
```

### B.3 L2 Recent Context Format in Prompt

```
[Recent Context]
以下是用户近期的处境和动态。这些是短期信息，可能已经变化。

- {content}

Example:
- 用户近两周参加了3次产品岗面试，对方向比较确定
- 用户本周收到A公司offer，正在犹豫是否接受
```

### B.4 L1 Current Context Format in Prompt

```
[Current Context]
当前对话的关键信息。

- {fact}

Example:
- 用户今天参加了字节跳动产品岗面试
- 用户对面试中冲突处理问题的回答不满意
```

### B.5 Previous Session Summary Format in Prompt

```
[Previous Session Summary]
上次对话（{date}）：{summary_text}
关键话题：{key_topics}
用户提到的决定：{decisions_mentioned}
未解决的问题：{unresolved_questions}
```

---

## Appendix C: Key Design Decisions

### C.1 Why L2 is not user-visible

L2 Temporary memories are system-managed short-term cache. Making them visible would:
1. Flood the user with 30-100 items that auto-expire in 30 days
2. Create confusion: "why did the system forget this?" (because it expired)
3. Add no user value — L2 exists to smooth cross-session continuity, not to be a permanent record

If information in L2 is important enough for the user to see, it should be upgraded to L3.

### C.2 Why edit = new version, not in-place modification

Preserving old versions serves three purposes:
1. **Growth tracking:** "用户过去认为X → 现在认为Y" is itself valuable data
2. **Safety:** Users can revert mistaken edits
3. **Audit:** Complete change history for transparency

### C.3 Why keyword retrieval before embedding

Sprint 5.2 corpus is 50-150 items. Keyword matching at this scale is:
- Faster (< 10ms vs 50-200ms)
- More explainable (match reasons are visible)
- Sufficient quality (passes M1/M2 thresholds)
- Simpler to implement and debug

Embedding is planned for Sprint 5.3 when the corpus grows beyond 200 items.

### C.4 Why M4 Continuity is the decisive metric

M1-M3 measure technical quality. M5 measures safety.

M4 measures whether Memory actually makes Hope a better companion.

If M4 fails (< 3.0), it means: Memory is technically working (storing, retrieving, injecting) but the experience doesn't feel like long-term companionship. The system is functioning without achieving its purpose.

---

> Memory is not about remembering everything.
>
> It's about remembering what matters —
> so the user feels seen, understood, and accompanied
> across the long arc of their growth.
>
> Sprint 5.2 makes this real.

---

**FROZEN.** This document is the implementation specification for Sprint 5.2.
All PRs shall reference the section numbers above.
Changes require an Architecture Decision Record.
