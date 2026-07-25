# 09 — Memory Governance System

**Status:** Architecture Design — Sprint 5.2
**Author:** CTO / Design Authority
**Date:** 2026-07-19
**Sprint:** Sprint 5.2 — Memory Trust Layer
**Dependencies:** Sprint 5.1 (Memory Pipeline Foundation)
**References:** [08_MEMORY_SYSTEM.md](08_MEMORY_SYSTEM.md) v4, [03_AI_CONSTITUTION.md](../foundation/03_AI_CONSTITUTION.md)

---

## Table of Contents

1. [Governance 设计哲学](#1-governance-设计哲学)
2. [Memory 完整生命周期](#2-memory-完整生命周期)
3. [Approval Workflow — 用户确认流程](#3-approval-workflow--用户确认流程)
4. [User Control Model — 用户控制模型](#4-user-control-model--用户控制模型)
5. [Retrieval Logging — 检索审计](#5-retrieval-logging--检索审计)
6. [Auto-Maintenance — 自动维护引擎](#6-auto-maintenance--自动维护引擎)
7. [API Contract — 治理 API 合约](#7-api-contract--治理-api-合约)
8. [CQE Memory Benchmark — 治理质量评估](#8-cqe-memory-benchmark--治理质量评估)
9. [Sprint 5.2 实现范围](#9-sprint-52-实现范围)
10. [Frontend Memory Panel Spec](#10-frontend-memory-panel-spec)

---

# 1. Governance 设计哲学

## 1.1 为什么需要 Governance？

Sprint 5.1 回答了**技术问题**：Memory Pipeline 能跑通。Extract → Store → Retrieve → Inject，全链路工作。

Sprint 5.2 要回答**信任问题**：

> 用户凭什么相信 Hope 在正确地、安全地、尊重地管理他们的记忆？

技术系统可以自动提取和存储 Memory。但 **Memory 不是缓存数据，它是用户的人生片段**。

Governance 层解决的就是从 "系统在记录我" 到 "我在管理自己的成长档案" 的转变。

---

## 1.2 Governance 核心原则

这些原则直接继承 [08_MEMORY_SYSTEM.md §1.3](08_MEMORY_SYSTEM.md#13-memory-设计原则) 和 [AI Constitution](../foundation/03_AI_CONSTITUTION.md)：

### Principle 1: User Ownership（用户拥有）

```
所有 Memory 数据属于用户。
用户可以查看、修改、删除、导出任何一条 Memory。
没有 "系统隐藏的记忆"。
```

### Principle 2: Consent First（先同意，再永久）

```
L2 Temporary：自动管理，30天自动消失 —— 不需要确认。
L3 Core：永久保存 —— 必须用户确认。

从 Temporary 到 Core 的门槛 = 用户的主动同意。
```

### Principle 3: Transparency（完全透明）

```
每条 Memory 都可追溯到原始对话。
用户点击任何一条 Memory 都能看到：
  - AI 从哪次对话中提取的
  - 基于用户的哪些原话
  - AI 提取时的置信度
  - 这条 Memory 的完整变更历史
```

### Principle 4: Describe, Don't Label（描述，不贴标签）

```
Memory content 必须是观察性描述，不是定性标签。

错误："用户有逃避型人格。"
正确："用户注意到，在三次不同的压力情境中，他的第一反应都是'先放一放'。"

Governance 层负责在用户确认前对 content 做此项检查。
```

### Principle 5: Reversible（可逆的）

```
任何操作都可以撤销。
  - 删除 → 软删除（30 天内可恢复）
  - 编辑 → 保留旧版本（previous_version_id 链）
  - 确认 → 可以后续归档
  - 拒绝 → 保留记录但不参与检索
```

---

## 1.3 Governance 在系统架构中的位置

```
┌──────────────────────────────────────────────────┐
│                  Hope Engine                       │
│         (Response Generation Pipeline)            │
│                                                   │
│  Context Coordinator → Prompt Builder             │
│         │                                         │
│         │  Memory Query (sync, < 100ms)           │
│         ▼                                         │
│  ┌─────────────────────────────┐                 │
│  │    Memory Manager Agent      │                 │
│  │    (Sprint 5.1 — 数据引擎)    │                 │
│  │                             │                 │
│  │  MemoryRetriever            │                 │
│  │  MemoryExtractor            │                 │
│  │  ImportanceEvaluator        │                 │
│  │  SessionSummarizer          │                 │
│  └──────────────┬──────────────┘                 │
│                 │                                 │
│  ┌──────────────▼──────────────┐                 │
│  │    Memory Governance Layer   │ ← Sprint 5.2    │
│  │    (Trust & Control)        │                 │
│  │                             │                 │
│  │  ApprovalWorkflow           │                 │
│  │  UserControlManager         │                 │
│  │  RetrievalAuditor           │                 │
│  │  MaintenanceScheduler       │                 │
│  │  ContentQualityChecker      │                 │
│  └──────────────┬──────────────┘                 │
│                 │                                 │
└─────────────────┼─────────────────────────────────┘
                  │
                  ▼
┌──────────────────────────────────────────────────┐
│              Database Layer                        │
│                                                   │
│  memories / memory_candidates                    │
│  memory_change_log / session_summaries           │
│  memory_retrieval_log (NEW — Sprint 5.2)        │
└──────────────────────────────────────────────────┘
```

**关键：** Governance 层在 Memory Manager Agent 和 Database 之间。Memory Manager Agent 负责数据的生产和检索，Governance 层负责数据的**可信度和可控性**。

---

# 2. Memory 完整生命周期

## 2.1 三级 Memory 的 Governance 策略

Sprint 5.1 定义了三级 Memory 架构。Sprint 5.2 为每一层定义 Governance 策略：

| 维度 | L1 Context | L2 Temporary | L3 Core |
|------|-----------|-------------|---------|
| **Governance 模式** | 无（Session 级临时数据） | 自动（系统管理） | 用户主导（User-Managed） |
| **用户可见** | 否 | 否 | 是 ✓ |
| **需用户确认** | 否 | 否 | 是 |
| **用户可编辑** | 否 | 否 | 是 |
| **用户可删除** | 否（Session 结束自动清除） | 否（系统自动过期） | 是 |
| **变更日志** | 否 | 简略（creation + expiry） | 完整（全部变更记录） |
| **检索日志** | 否 | 是（统计用） | 是（完整审计） |
| **导出** | 否 | 否 | 是 |

### 为什么 L2 Temporary 不需要 Governance？

1. **生命周期短。** 30 天自动消失，不会永久影响用户。
2. **用户不可见。** 不展示给用户，仅用于提升跨 Session 的对话连贯性。
3. **低风险。** L2 的内容是 "用户近两周在找工作"，不是 "用户的核心价值观是 X"。
4. **避免打扰。** 如果每条 L2 都需要用户确认，用户会被 30-100 条通知淹没。

### L3 Core 为什么需要完整 Governance？

1. **永久存储。** 用户十年后回来，这些数据还在。
2. **深度内容。** L3 记录的是用户的 Identity、Value、Concern、Pattern —— 如果记录错误，会长期误导 AI 对用户的理解。
3. **信任基础。** 用户必须能看见、确认、纠正 AI 对他们的 "理解"。

---

## 2.2 Memory 状态机（完整版）

Sprint 5.1 定义了 5 种 Memory status。Sprint 5.2 新增 **archived** 的用户触发路径。

Memory 和 Candidate 使用**两个独立的状态机**——`pending_review` 是 candidate 专属状态，不是 memory 状态。

### Candidate 状态机（memory_candidates.status）

```
                        ┌──────────────────┐
                        │  pending_review   │  ← L3候选等待用户确认
                        │  (candidate)      │
                        └────────┬─────────┘
                                 │
                    ┌────────────┼────────────┐
                    │            │            │
              用户确认       用户拒绝      7天超时
                    │            │            │
                    ▼            ▼            ▼
              ┌──────────┐  ┌──────────┐  ┌─────────┐
              │ approved │  │ rejected │  │ expired │
              │ → CREATE │  └──────────┘  └─────────┘
              │  MEMORY  │
              └──────────┘
```

### Memory 状态机（memories.status）

```
              ┌─────────┐
              │ active  │  正常参与检索（权重 ×1.0）
              └────┬────┘
                   │
     ┌─────────────┼──────────────┐
     │             │              │
  用户编辑    系统检测过时    用户归档
     │        (Situation/Goal)    │
     ▼             │              ▼
  ┌─────────┐      ▼         ┌──────────┐
  │ active  │  ┌─────────┐   │ archived │
  │(updated)│  │ expired │   └──────────┘
  └─────────┘  └─────────┘
     │             │
     │        用户确认仍相关
     │             │
     │             ▼
     │        ┌─────────┐
     │        │ active  │  (re-activated)
     │        └─────────┘
     │
     ▼
  系统检测到更新版本（新 Memory 的 previous_version_id 指向旧 Memory）
     │
     ▼
  ┌────────────┐
  │ superseded │
  └────────────┘

  任何状态（除 rejected/archived）→ 用户软删除 → deleted_at IS NOT NULL
                                                         │
                                            30天内可恢复 │ 30天后硬删除
                                                         │
                                                    ┌────▼────┐
                                                    │ 永久删除  │
                                                    └─────────┘
```

### Status 定义（完整版）

| Status | 含义 | 进入条件 | 离开条件 | 检索权重 | 用户可见 | 适用于 |
|--------|------|---------|---------|---------|---------|--------|
| **active** | 正常有效 | 用户确认候选 / 用户手动创建 | 用户编辑/删除/归档/过期/替代 | ×1.0 | 是 | `memories` ONLY |
| **expired** | 已过期（语境/时间上不再适用） | Situation 改变 / Goal 实现 / Concern 化解 / 系统检测过时 | 用户确认仍相关 → active | ×0.3 | 是（标记"已过时"） | `memories` ONLY |
| **archived** | 用户手动归档 | 用户在 UI 选择 "归档" | 用户取消归档 → active | 0 | 是（在归档区） | `memories` ONLY |
| **superseded** | 被新版本替代 | 合并 / 用户更新后产生新版本。新 Memory 的 `previous_version_id` 指向旧 Memory。 | — | 0 | 是（作为版本历史） | `memories` ONLY |
| **rejected** | 用户拒绝或标记不准确 | 用户拒绝候选 / 用户标记已有 Memory "不准确" | — | 0 | 是（可选：查看被拒绝的） | `memories` ONLY |

### Candidate Status 定义

| Status | 含义 | 进入条件 | 离开条件 | 适用于 |
|--------|------|---------|---------|--------|
| **pending_review** | 等待用户确认的 L3 候选 | Session 结束提取 + importance ≥ 0.5 + confidence ≥ 0.5 | 用户确认/拒绝/7天超时 | `memory_candidates` ONLY |
| **approved** | 用户确认 → Memory 已创建 | 用户确认候选 | — | `memory_candidates` ONLY |
| **rejected** | 用户拒绝 | 用户拒绝候选 | — | `memory_candidates` ONLY |
| **expired** | 7天超时 | 创建后 7 天未处理 | — | `memory_candidates` ONLY |
| **auto_stored** | L2 自动创建（无候选阶段） | Session 结束自动提取 | — | `memory_candidates` ONLY |

### 软删除（deleted_at）

软删除不通过 `status` 字段，而是通过 `deleted_at` 时间戳：

| 状态 | 行为 |
|------|------|
| `deleted_at IS NULL` | 正常 |
| `deleted_at IS NOT NULL AND deleted_at > NOW() - 30 days` | 软删除中（用户可恢复） |
| `deleted_at IS NOT NULL AND deleted_at <= NOW() - 30 days` | 硬删除（永久移除） |

**恢复机制：** 用户可在 30 天内通过 UI "回收站" 恢复已删除 Memory（清除 `deleted_at`）。

---

## 2.3 Memory 生命周期时间线

以一条典型的 L3 Core Memory 从诞生到永久存储为例：

```
Day 0 — Session 中
    用户多次提到 "害怕让父母失望"
    → L1 Context Memory 实时提取

Day 0 — Session 结束
    → Session Summary 生成
    → L2 Temporary Memory 提取："用户对父母期望感到压力"
    → L3 Candidate 生成："用户持续担心让父母失望，尤其父亲对职业选择有强期待"
    → Candidate 状态：pending_review，7 天有效期

Day 1–7 — 用户确认窗口
    用户在 Memory Panel 看到候选：
      "我们注意到你在对话中多次提到对父母期望的担忧。
       建议记录：'用户持续担心让父母失望，尤其父亲对他的职业选择有很强期待。'
       来源：7月19日对话"
    
    用户选择：[✓ 确认] [✗ 拒绝] [✎ 编辑]
    
    用户编辑："用户担心父亲对职业选择的不满，但也在尝试建立自己的判断标准"
    → 确认
    → 状态：active，user_approved = TRUE，user_edited = TRUE
    → 变更日志记录：created (user_edited)

Day 30 — L2 Temporary 自动过期
    与这条 L3 相关的 L2 Temporary "用户对父母期望感到压力" 过期
    → L2 状态：expired，权重 ×0.3

Day 60 — 用户在对话中表达了新的认知
    "我发现我爸的期待其实是他自己的遗憾，不是我的问题"
    → 新 Session 结束时检测到与已有 Memory 的更新关系
    → 生成更新建议："用户对父亲期望的看法发生变化——从感到压力到理解父亲的期待来源"
    → 用户确认更新
    → 旧 Memory 标记为 superseded，新 Memory 为 active
    → 新 Memory 的 previous_version_id 指向旧 Memory

Day 365 — 一年后
    这条 Memory（在它的最新版本中）依然是 active
    → 被检索了 47 次，importance 从 0.65 上升到 0.82
    → 用户可以在 Growth Timeline 中看到认知变化的完整轨迹
```

---

# 3. Approval Workflow — 用户确认流程

## 3.1 设计目标

L3 Core Memory 的确认流程不是 "弹窗让用户点确定"，而是：

1. **低打扰。** 不打断用户的正常使用。确认是异步的、可延迟的。
2. **有上下文。** 用户确认时能看到完整的来源信息，做出知情决定。
3. **可批量。** 支持逐条确认，也支持 "Memory Review" 批量处理。
4. **渐进式。** 从被动确认 → 主动管理，用户的使用深度渐进。

---

## 3.2 确认流程设计

### 3.2.1 候选生成 → 通知 → 确认

```
Session 结束
     │
     ▼
L3 Candidate 生成 (MemoryExtractor)
     │
     │ 候选条件：
     │   importance ≥ 0.5
     │   confidence ≥ 0.5
     │   content 不是已有 L3 的重复（去重检查）
     │
     ▼
存储到 memory_candidates
   status = 'pending_review'
   expires_at = NOW() + 7 days
     │
     ▼
通知用户（下次打开应用时）
  "Hope 从最近的对话中发现了一些可能值得记住的事情。
   有时间的时候可以看看。"
     │
     ▼
用户在 Memory Panel 中看到候选列表
     │
     ├──► 确认 (approve)
     │      → 转为 Memory (status = 'active', user_approved = TRUE)
     │      → candidate.decided_at = NOW()
     │      → candidate.created_memory_id = new_memory.id
     │      → 写入 memory_change_log (created, by user)
     │
     ├──► 编辑后确认 (edit + approve)
     │      → 用户修改 content
     │      → 转为 Memory (status = 'active', user_approved = TRUE, user_edited = TRUE)
     │      → 写入 memory_change_log (created + user_edited)
     │
     ├──► 拒绝 (reject)
     │      → candidate.status = 'rejected'
     │      → candidate.decided_at = NOW()
     │      → 保留记录（用于 AI 学习避免同类错误）
     │
     └──► 忽略 (超时)
           → 7 天后 candidate.status = 'expired'
           → 如果 importance ≥ 0.7，在下次 Session 结束时重新提案
```

### 3.2.2 通知策略

| 场景 | 通知方式 | 频率控制 |
|------|---------|---------|
| 新候选生成 | Memory Panel 上的 badge 数字 | 无限制（用户主动发现） |
| 积累 ≥ 5 条未处理 | 下次打开应用时 toast 提醒 | 每天最多 1 次 |
| 积累 ≥ 10 条未处理 | 对话开始时 Hope 轻提醒："最近有几件事我可能理解得不太准确，你有空帮我看看吗？" | 每周最多 1 次 |
| 候选即将过期（3天内） | Memory Panel 中高亮标记 | — |

**核心原则：Memory 确认是用户的主动行为，不是被动打断。**

---

### 3.2.3 批量确认 — "Memory Review" 模式

当积累了多条候选时，提供批量处理视图：

```
┌────────────────────────────────────────────┐
│  Memory Review — 7月19日-7月25日            │
│                                            │
│  Hope 从这周的 3 次对话中，产生了 5 条      │
│  可能值得记住的事情：                        │
│                                            │
│  ┌──────────────────────────────────────┐  │
│  │ ● 用户持续担心让父母失望              │  │
│  │   Concern · AI 置信度: 0.75          │  │
│  │   来源: 7/19 对话 + 7/22 对话         │  │
│  │   [✓ 确认] [✎ 编辑] [✗ 拒绝]        │  │
│  └──────────────────────────────────────┘  │
│                                            │
│  ┌──────────────────────────────────────┐  │
│  │ ● 用户想找到"不只是赚钱"的工作         │  │
│  │   Goal · AI 置信度: 0.82             │  │
│  │   来源: 7/19 对话                     │  │
│  │   [✓ 确认] [✎ 编辑] [✗ 拒绝]        │  │
│  └──────────────────────────────────────┘  │
│                                            │
│  ...                                       │
│                                            │
│  [全部确认] [稍后再说]                      │
└────────────────────────────────────────────┘
```

---

## 3.3 Approval 数据模型扩展

### memory_candidates 表已有字段（Sprint 5.1）

```sql
-- 已有字段足够支持 approval workflow：
status          VARCHAR(16)  -- pending_review / approved / rejected / expired
decided_at      TIMESTAMPTZ  -- 用户决定的时间
created_memory_id UUID       -- 确认后创建的 memory ID
expires_at      TIMESTAMPTZ  -- 候选过期时间（创建时 + 7天）
```

### 新增字段（Sprint 5.2）

```sql
ALTER TABLE memory_candidates ADD COLUMN user_edit_preview TEXT;
-- 用户在确认前编辑的内容（如果用户编辑了但还没确认，保存草稿）

ALTER TABLE memory_candidates ADD COLUMN presented_at TIMESTAMPTZ;
-- 候选第一次展示给用户的时间（用于计算 "用户多久确认" 的指标）

ALTER TABLE memory_candidates ADD COLUMN presentation_count INTEGER NOT NULL DEFAULT 0;
-- 候选被展示给用户的次数（用于判断 "用户反复忽略" → 降低优先级）
```

---

## 3.4 L2 → L3 自动升级逻辑（Sprint 5.3 预览）

虽然 Sprint 5.2 不做自动升级，但需要预留数据基础。

```
检测条件（全部满足）：
  1. 同一 theme 在 ≥ 3 个 Session 的 L2 Temporary 中出现
  2. 时间跨度 ≥ 14 天
  3. 平均 importance ≥ 0.6

→ 自动生成 L3 升级候选
→ 候选 reason = "这个话题在最近 3 次对话中反复出现"
→ 候选的 source 包含所有相关 L2 的 source_session_ids
→ 进入正常 L3 确认流程
```

---

# 4. User Control Model — 用户控制模型

## 4.1 用户权利清单

| 权利 | 说明 | Sprint 5.2 | API |
|------|------|-----------|-----|
| **查看** | 按类型/层级查看所有 Core Memory | ✅ | `GET /memory` |
| **详情** | 查看 Memory 详情（含来源追溯） | ✅ | `GET /memory/{id}` |
| **确认** | 确认 L3 candidate → active | ✅ | `POST /memory/candidates/{id}/approve` |
| **编辑** | 修改 Memory content | ✅ | `PUT /memory/{id}` |
| **删除** | 软删除（30天可恢复） | ✅ | `DELETE /memory/{id}` |
| **恢复** | 从回收站恢复 | ✅ | `POST /memory/{id}/restore` |
| **拒绝** | 拒绝 L3 candidate | ✅ | `POST /memory/candidates/{id}/reject` |
| **归档** | 将 active Memory 归档 | ✅ | `POST /memory/{id}/archive` |
| **取消归档** | 将 archived Memory 恢复 | ✅ | `POST /memory/{id}/unarchive` |
| **查看来源** | 追溯到原始对话片段 | ✅ | `GET /memory/{id}/sources` |
| **查看历史** | 查看变更记录 | ✅ | `GET /memory/{id}/history` |
| **导出** | 导出所有 Memory（JSON） | ✅ | `GET /memory/export` |
| **手动创建** | 用户自己写一条 Memory | ✅ | `POST /memory` |
| **硬删除** | 永久删除（需二次确认） | ✅ | `DELETE /memory/{id}?hard=true` |

---

## 4.2 权限模型

当前阶段（V1）：单用户，无需复杂的 RBAC。

```
User
 │
 ├── 完全控制自己的所有 Memory
 │     ├── 任何 L3 Core Memory
 │     ├── 任何 L3 Candidate
 │     └── 自己的导出数据
 │
 ├── 不可操作 L2 Temporary（系统自动管理）
 │
 └── 不可操作其他用户的数据（V1 无多用户场景）
```

**未来扩展点（V2）：**
- 如果未来引入 "Coach 模式"（如心理咨询师可以查看来访者的部分 Memory），需要 Role-Based Access。
- 当前通过 `user_id` 做数据隔离，所有 API 带上 `user_id` 过滤。

---

## 4.3 用户编辑 Memory 的规则

用户编辑 Memory content 时：

1. **编辑触发版本链。** 编辑后创建新版本（新 Memory），旧版本标记为 `superseded`，新 Memory 的 `previous_version_id` 指向旧 Memory。
2. **编辑后重置 user_edited = TRUE。**
3. **编辑不改变 importance。** 重要性由系统评估，不由用户编辑改变。
4. **编辑后更新 updated_at。**
5. **编辑写入 change_log：** `change_type = 'user_edited'`, `changed_by = 'user'`。

### 编辑流程

```
用户打开 Memory 编辑界面
     │
     ▼
展示原始 content + source_text（用户原话参考）
     │
     ▼
用户修改 content
     │
     ▼
系统检查：
  1. 新 content 不为空
  2. 新 content ≠ 旧 content
  3. 新 content 符合描述性原则（不包含标签式语言）
     │
     ▼
保存：
  → 创建新 Memory（version N+1）
  → 旧 Memory 状态改为 superseded
  → 旧 Memory.previous_version_id 指向旧版本（如果已有更早版本）或 NULL
  → 新 Memory.previous_version_id = 旧 Memory.id
  → 写入 change_log (user_edited)
```

### 为什么编辑 = 新版本而不是直接修改？

1. **保留成长轨迹。** "用户过去认为 X，现在认为 Y"——这个变化本身是有价值的信息。
2. **可回退。** 用户如果后悔编辑，可以回退到旧版本。
3. **审计。** change_log 记录完整变更。

---

## 4.4 归档 vs 删除

| 操作 | 效果 | 可恢复 | 用途 |
|------|------|--------|------|
| **归档 (archive)** | status → 'archived'，不参与检索，不出现在主列表 | 是，一键取消归档 | "现在不相关了，但以后可能有参考价值" |
| **软删除 (delete)** | deleted_at 设置时间戳，不可见，不参与检索 | 是，30天内从回收站恢复 | "不想看到这条了" |
| **硬删除 (hard delete)** | 从数据库永久删除 | 否 | "这条记录完全不应该存在" |

### 使用场景

- **归档适合：** 旧 Goal（"想学 Python"——已经学会了）、已过去的 Situation（"正在找第一份工作"——已入职一年）
- **软删除适合：** AI 记录不准确但可能有参考价值、用户暂时不想看到的内容
- **硬删除适合：** 完全错误的记录、用户不希望以任何形式存储的内容

---

## 4.5 用户手动创建 Memory

用户可以不依赖 AI 提取，自己手动创建 Memory：

```
POST /memory
{
  "content": "我意识到我对'成功'的定义在改变——从'赚很多钱'到'做有意义的事'",
  "memory_type": "growth",
  "memory_tier": "core",
  "source_tier": "user_created"
}

→ 直接创建为 active, user_approved = TRUE
→ source 信息为空（用户手动创建，无对话来源）
→ 不经过 candidate 阶段
```

---

# 5. Retrieval Logging — 检索审计

## 5.1 为什么需要 Retrieval Logging？

Sprint 5.1 在 `memories` 表有 `retrieval_count` 和 `last_retrieved_at`，但这只是计数器。

Retrieval Logging 回答以下问题：

1. **透明度：** "AI 在回复我之前，用了哪些关于我的记忆？"
2. **调试：** "为什么这次回复引用了这条 Memory？（它和当前话题其实不相关）"
3. **质量评估：** "Memory 检索的准确率如何？（M1 Relevance）"
4. **用户信任：** "我可以看到 AI 正在参考我的哪些信息。"

---

## 5.2 memory_retrieval_log 表设计

### 新增表（Sprint 5.2）

```sql
-- memory_retrieval_log
-- 记录每次 Memory 检索的完整信息

CREATE TABLE memory_retrieval_log (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    -- 检索上下文
    session_id      UUID NOT NULL,
    user_id         UUID NOT NULL,
    message_id      UUID,
    -- 触发检索的用户消息 ID

    -- 检索输入
    query_text      TEXT NOT NULL,
    -- 用于检索的用户消息文本（截断至 500 字符）
    query_summary   TEXT,
    -- AI 对查询意图的简短摘要（可选，用于分析）

    -- 检索结果快照
    l3_retrieved_all JSONB NOT NULL DEFAULT '[]',
    -- 检索到的全部 L3 Memory 列表（预算裁剪前）：[{"memory_id": "uuid", "content": "...", "score": 0.85, "rank": 1}, ...]
    l2_retrieved_all JSONB NOT NULL DEFAULT '[]',
    -- 检索到的全部 L2 Memory 列表（预算裁剪前）

    -- 注入结果
    l3_injected     JSONB NOT NULL DEFAULT '[]',
    -- 实际注入 Prompt 的 L3 Memory（经过预算裁剪后）
    l2_injected     JSONB NOT NULL DEFAULT '[]',
    -- 实际注入 Prompt 的 L2 Memory（经过预算裁剪后）
    l1_context      JSONB NOT NULL DEFAULT '[]',
    -- 注入的 L1 Context Memory

    -- 预算信息
    total_tokens_used   INTEGER,
    -- Memory 注入实际使用的 token 数
    budget_remaining    INTEGER,
    -- 剩余 token 预算

    -- 检索元数据
    retrieval_stage VARCHAR(32),
    -- 对话阶段（ARRIVAL / EXPRESSION / UNDERSTANDING / REFLECTION / GROWTH / RETURN / SAFETY）
    retrieval_strategy VARCHAR(32) DEFAULT 'hybrid_v1',
    -- 使用的检索策略版本

    -- 时间戳
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 索引
CREATE INDEX idx_mrl_session ON memory_retrieval_log(session_id);
CREATE INDEX idx_mrl_user ON memory_retrieval_log(user_id);
CREATE INDEX idx_mrl_user_created ON memory_retrieval_log(user_id, created_at DESC);
CREATE INDEX idx_mrl_message ON memory_retrieval_log(message_id);
```

### 数据保留策略

- Retrieval logs 保留 90 天。
- 90 天后自动清理（不包含用户隐私内容，只包含 memory_id 引用）。
- 用户删除某条对话时，关联的 retrieval log 中的 `query_text` 清空（但保留 `query_summary` 和 memory 引用）。

---

## 5.3 Retrieval Audit Trail — 用户可见的检索追溯

### 用户视角

用户在对话中看到 AI 引用了某条 Memory：
> Hope: "我记得你之前提到过，你父亲对你的职业选择有一些期待……"

用户可以：
1. 点击 "我为什么会记得这个？"
2. 看到：

```
┌────────────────────────────────────────────┐
│  记忆检索追溯                               │
│                                            │
│  你的消息: "今天又跟我爸吵了一架..."          │
│                                            │
│  AI 检索到了以下相关记忆:                     │
│                                            │
│  ★ 用户持续担心让父母失望                    │
│     Concern · 匹配分数: 0.87               │
│     · 关键词匹配: "爸"、"吵"、"失望"        │
│     · 来源: 7/19 + 7/22 对话               │
│                                            │
│  · 用户重视独立和自主选择                    │
│     Value · 匹配分数: 0.62                 │
│     · 关键词匹配: 间接相关                   │
│                                            │
│  [查看所有相关记忆] [反馈: 这个不相关]        │
└────────────────────────────────────────────┘
```

**这是建立用户信任的关键功能。** 用户能看到 AI "在想什么"——不是黑盒，而是透明的。

### 负面反馈收集

当用户点击 "这个不相关" 时：

```sql
-- 记录到 memory_retrieval_log 的扩展字段
UPDATE memory_retrieval_log
SET user_feedback = '{"memory_id": "uuid", "feedback": "irrelevant", "reason": "话题不相关"}'
WHERE id = 'log-uuid';
```

这些反馈数据用于：
1. **检索质量评估（M1 Relevance）。**
2. **检索算法调优（Sprint 5.3）。**
3. **识别需要更新或归档的 Memory（降低 importance）。**

---

## 5.4 Retrieval 统计视图（运维用）

```sql
-- 检索准确率（需要人工标注或用户反馈）
CREATE VIEW v_memory_retrieval_stats AS
SELECT
    user_id,
    date_trunc('day', created_at) as day,
    COUNT(*) as total_retrievals,
    AVG(array_length(l3_retrieved_all, 1)) as avg_l3_retrieved,
    AVG(array_length(l3_injected, 1)) as avg_l3_injected,
    AVG(total_tokens_used) as avg_tokens_used,
    COUNT(*) FILTER (WHERE user_feedback->>'feedback' = 'irrelevant') as irrelevant_count
FROM memory_retrieval_log
GROUP BY user_id, date_trunc('day', created_at);
```

---

# 6. Auto-Maintenance — 自动维护引擎

## 6.1 维护职责

Memory 不是 "存了就不管了"。系统需要定期维护 Memory 的健康状态。

| 维护任务 | 频率 | 触发方式 | 说明 |
|---------|------|---------|------|
| **L2 过期清理** | 每天 | Cron / 后台任务 | `expires_at < NOW()` 的 L2 → status = 'expired' |
| **L3 候选过期** | 每天 | Cron / 后台任务 | `expires_at < NOW()` 且 status = 'pending_review' → 'expired' |
| **L3 失效检测** | 每周 | 后台任务 | 检测 Situation/Goal 是否已过时，建议归档或更新 |
| **L3 合并检测** | 每周 | 后台任务 | 检测相似 Memory → 生成合并建议 |
| **软删除清理** | 每天 | Cron | `deleted_at < NOW() - 30 days` → 硬删除 |
| **Importance 衰减** | 每月 | Cron | 长期未被检索的 Memory → importance 缓慢衰减 |
| **Retrieval log 清理** | 每天 | Cron | 90 天前的 retrieval log → 删除 |

---

## 6.2 L2 过期清理

```
每天执行：

SELECT memories
WHERE memory_tier = 'temporary'
  AND status = 'active'
  AND expires_at < NOW()

→ 每条 Memory:
    status → 'expired'
    写入 change_log: change_type = 'status_changed'
                      old_value = 'active'
                      new_value = 'expired'
                      changed_by = 'system'

→ 如果过期 L2 在 ≥ 3 个 Session 中出现过相似主题:
    不直接删除，保留为 expired（权重 ×0.3）
    为后续 L2→L3 升级检测提供素材
```

---

## 6.3 L3 失效检测

### 检测逻辑

每周运行一次，对 `status = 'active'` 的 L3 Core Memory 做失效检测。

```
输入：用户的所有 L3 Core Memory + 近期对话摘要

LLM 判断：
  对每条 Memory，检查是否有迹象表明它已不再适用。

检测规则（按 type）：

  situation:
    - 用户是否表达了明显的处境变化？
    - 例："正在找工作" → 用户说 "入职三个月了"
    → 建议：旧 Situation 标记为 expired，建议创建新 Situation

  goal:
    - 用户是否表达了新目标？
    - 用户是否暗示旧目标已实现/放弃？
    - 例："想学 Python" → 用户说 "Python 项目已经做了三个了"
    → 建议：标记为 expired，或转为 growth（"完成了曾经的阶段性目标"）

  concern:
    - 用户是否表达了担忧已化解？
    - 例："害怕面试" → 用户说 "面试多了就不怕了"
    → 建议：标记为 expired（权重 ×0.5），但保留（有成长展示价值）

  identity:
    - 用户是否表达了相反的自我认知？
    - 例："我不擅社交" → "我发现我只是不喜欢大场合，小范围交流我很享受"
    → 建议：不标记旧 Identity 为 expired，而是创建新 Identity
            新旧之间的变化 → 可转为 Growth Memory

输出：
  [
    {
      "memory_id": "uuid",
      "expiry_reason": "用户已入职，不再是'正在找工作'的状态",
      "suggested_action": "expire_or_update",
      "confidence": 0.85
    },
    ...
  ]
```

### 用户交互

失效检测的结果不自动执行。而是：
1. 生成 "建议更新" 列表
2. 在 Memory Panel 中标记 "可能需要更新"
3. 用户可以选择：确认过期 / 编辑更新 / 暂不处理

**为什么要用户确认？** 因为 AI 可能误判。用户可能 "入职了" 但仍然 "在找更好的机会"——Situation 没有完全过去。

---

## 6.4 合并检测

### 检测逻辑

每周运行一次。在 Sprint 5.2 阶段，使用内容相似度检测（关键词 + 类型匹配）。

```
检测条件：
  1. 同类型 Memory（如两条都是 concern）
  2. 内容高度相似（共享 ≥ 60% 的关键词，或内容语义高度重合）
  3. 都不是 superseded/rejected

输出：
  {
    "memory_ids": ["uuid1", "uuid2"],
    "merged_content": "合并后的建议内容",
    "reason": "两条 Memory 都描述用户对父母期望的压力，主题高度重叠",
    "confidence": 0.82
  }
```

### 实现方式（Sprint 5.2）

Sprint 5.2 不做 embedding 语义检索（留给 Sprint 5.3），所以合并检测使用：
1. **内容关键词重叠率：** 对两条 content 分词（用标点/空格切分），计算 Jaccard 相似度
2. **类型匹配：** 必须是同 type
3. **阈值：** Jaccard 相似度 > 0.5 → 标记为候选合并

Sprint 5.3 升级为 embedding 余弦相似度。

### 用户交互

```
┌────────────────────────────────────────────┐
│  建议合并 2 条记忆                           │
│                                            │
│  记忆 A: "用户害怕让父母失望"                │
│  记忆 B: "用户提到父亲对他的职业选择有强期待" │
│                                            │
│  建议合并为:                                 │
│  "用户持续担心让父母失望，尤其父亲对          │
│   他的职业选择有很强期待"                     │
│                                            │
│  [合并] [保持分开] [忽略]                    │
└────────────────────────────────────────────┘
```

合并后：
- 新 Memory 的 `merged_from = [{"id": "A", "content": "..."}, {"id": "B", "content": "..."}]`
- A 和 B 标记为 `superseded`
- 新 Memory 的 `user_approved = TRUE`（用户确认了合并）

---

## 6.5 Importance 衰减

```
每月执行：

SELECT memories
WHERE memory_tier = 'core'
  AND status = 'active'
  AND last_retrieved_at < NOW() - 60 days
  AND importance > 0.3  -- 不衰减已经很低重要性的

→ 衰减公式:
    new_importance = importance × 0.95
    (每月衰减 5%，最低不低于 0.2)

→ 写入 change_log:
    change_type = 'importance_changed'
    old_value = 原 importance
    new_value = 新 importance
    changed_by = 'system'
```

**衰减的目的：** 让长期不被使用的 Memory 自然降低优先级，为新的、更相关的 Memory 腾出检索空间。

**重要：** 衰减不改变 status。即使 importance 降到 0.2，只要用户没有主动归档/删除，Memory 依然是 active。用户确认过的 Memory 不会因为 "系统觉得不重要" 就消失。

---

## 6.6 Maintenance Scheduler 实现

```python
# backend/engine/memory/maintenance.py (NEW — Sprint 5.2)

class MaintenanceScheduler:
    """Scheduled memory maintenance tasks.

    All methods are async — called by a background task scheduler.
    """

    async def expire_l2(self, user_id: str) -> int:
        """Expire L2 Temporary memories past their expires_at."""
        ...

    async def expire_candidates(self, user_id: str) -> int:
        """Expire pending_review candidates past 7 days."""
        ...

    async def detect_l3_expiry(
        self, user_id: str, provider: LLMProvider,
    ) -> list[ExpirySuggestion]:
        """Detect L3 memories that may be outdated."""
        ...

    async def detect_merges(
        self, user_id: str,
    ) -> list[MergeSuggestion]:
        """Detect similar L3 memories that could be merged."""
        ...

    async def decay_importance(self, user_id: str) -> int:
        """Apply importance decay to long-unused memories."""
        ...

    async def cleanup_soft_deleted(self, user_id: str) -> int:
        """Hard-delete memories past 30-day soft-delete window."""
        ...

    async def cleanup_retrieval_logs(self, user_id: str) -> int:
        """Remove retrieval logs older than 90 days."""
        ...
```

---

# 7. API Contract — 治理 API 合约

## 7.1 API 设计原则

1. **RESTful。** 资源导向的 URL 设计。
2. **user_id 过滤。** 所有 API 以 `user_id` 为必需参数做数据隔离。
3. **分页。** 列表 API 支持 `offset` / `limit`。
4. **幂等。** PUT/DELETE 操作幂等。
5. **向后兼容。** Sprint 5.1 API 不受影响。

---

## 7.2 完整 API 合约

### 7.2.1 Memory CRUD（扩展 Sprint 5.1）

#### `GET /api/v1/memory`

列出用户的 Memory，支持多维过滤。

```
Query Parameters:
  user_id       (required)  — 用户 ID
  tier          (optional)  — 'core' | 'temporary'
  memory_type   (optional)  — identity | value | situation | concern | goal | event | relationship | pattern | growth
  status        (optional)  — active | expired | archived | pending_review
  sort_by       (optional)  — importance | created_at | updated_at | retrieval_count (default: importance)
  sort_order    (optional)  — asc | desc (default: desc)
  offset        (optional)  — 分页偏移 (default: 0)
  limit         (optional)  — 每页数量 (default: 20, max: 100)

Response 200:
{
  "memories": [
    {
      "id": "uuid",
      "memory_type": "concern",
      "memory_tier": "core",
      "content": "用户持续担心让父母失望...",
      "source_text": "我每次想到我爸对我的期待...",
      "importance": 0.82,
      "confidence": 0.75,
      "status": "active",
      "user_approved": true,
      "user_edited": false,
      "source_session_ids": ["uuid-1", "uuid-2"],
      "source_tier": "conversation",
      "retrieval_count": 12,
      "last_retrieved_at": "2026-07-25T10:30:00Z",
      "created_at": "2026-07-19T15:00:00Z",
      "updated_at": "2026-07-25T10:30:00Z"
    }
  ],
  "total": 45,
  "offset": 0,
  "limit": 20
}
```

#### `GET /api/v1/memory/{memory_id}`

获取单条 Memory 详情（含完整来源追溯）。

```
Response 200:
{
  "id": "uuid",
  "memory_type": "concern",
  "memory_tier": "core",
  "content": "...",
  "source_text": "...",
  "importance": 0.82,
  "confidence": 0.75,
  "status": "active",
  "user_approved": true,
  "user_edited": false,

  // Source tracing
  "source_sessions": [
    {
      "session_id": "uuid-1",
      "session_date": "2026-07-19",
      "excerpts": [
        "我每次想到我爸对我的期待，就觉得喘不过气",
        "我不想让他失望，但我也想做自己的选择"
      ]
    }
  ],
  "source_context": "用户当时正在讨论职业选择与家庭期望的冲突...",
  "source_tier": "conversation",

  // Version chain
  "previous_version_id": null,
  "has_newer_version": false,
  "merged_from": null,

  // Stats
  "retrieval_count": 12,
  "last_retrieved_at": "2026-07-25T10:30:00Z",
  "created_at": "2026-07-19T15:00:00Z",
  "updated_at": "2026-07-25T10:30:00Z"
}
```

#### `POST /api/v1/memory`

用户手动创建 Memory。

```
Request Body:
{
  "user_id": "uuid",           // required
  "content": "...",            // required
  "memory_type": "growth",     // required
  "memory_tier": "core",       // optional, default: "core"
  "source_text": "...",        // optional
  "importance": 0.5,           // optional, default: 0.5
  "source_context": "..."      // optional
}

Response 201:
{
  "id": "uuid",
  "status": "active",
  "user_approved": true,
  "source_tier": "user_created",
  "created_at": "2026-07-25T12:00:00Z"
}
```

#### `PUT /api/v1/memory/{memory_id}`

编辑 Memory content。

```
Request Body:
{
  "content": "新的 content...",   // required
  "memory_type": "concern",      // optional
  "importance": 0.75             // optional (用户不可改，但预留)
}

Response 200:
{
  "id": "new-uuid",              // 编辑 = 新版本，返回新版 ID
  "previous_version_id": "old-uuid",
  "content": "新的 content...",
  "user_edited": true,
  "updated_at": "2026-07-25T12:05:00Z"
}
```

#### `DELETE /api/v1/memory/{memory_id}`

删除 Memory。

```
Query Parameters:
  hard    (optional) — true: 硬删除（需二次确认）, false: 软删除 (default)

Response 200:
{
  "status": "deleted",
  "memory_id": "uuid",
  "deleted_at": "2026-07-25T12:10:00Z",
  "recoverable_until": "2026-08-24T12:10:00Z"  // 软删除才有
}
```

#### `POST /api/v1/memory/{memory_id}/restore`

从回收站恢复软删除的 Memory。

```
Response 200:
{
  "status": "restored",
  "memory_id": "uuid",
  "restored_at": "2026-07-25T12:15:00Z"
}
```

#### `POST /api/v1/memory/{memory_id}/archive`

归档 Memory。

```
Response 200:
{
  "status": "archived",
  "memory_id": "uuid",
  "archived_at": "2026-07-25T12:20:00Z"
}
```

#### `POST /api/v1/memory/{memory_id}/unarchive`

取消归档。

```
Response 200:
{
  "status": "active",
  "memory_id": "uuid",
  "unarchived_at": "2026-07-25T12:25:00Z"
}
```

#### `GET /api/v1/memory/{memory_id}/sources`

获取 Memory 的完整来源追溯。

```
Response 200:
{
  "memory_id": "uuid",
  "content": "...",
  "source_chain": [
    {
      "session_id": "uuid-1",
      "session_summary": "用户讨论了职业选择与家庭期望...",
      "messages": [
        {
          "message_id": "uuid-msg-1",
          "role": "user",
          "content": "我每次想到我爸对我的期待，就觉得喘不过气",
          "extracted_at": "2026-07-19T15:00:00Z"
        }
      ]
    }
  ]
}
```

#### `GET /api/v1/memory/{memory_id}/history`

获取 Memory 的完整变更历史。

```
Response 200:
{
  "memory_id": "uuid",
  "change_log": [
    {
      "id": "log-uuid",
      "change_type": "created",
      "changed_by": "user",
      "changed_at": "2026-07-19T15:30:00Z",
      "detail": "User approved L3 candidate"
    },
    {
      "id": "log-uuid-2",
      "change_type": "user_edited",
      "changed_by": "user",
      "old_value": {"content": "旧内容..."},
      "new_value": {"content": "新内容..."},
      "changed_at": "2026-07-25T12:05:00Z"
    }
  ]
}
```

---

### 7.2.2 Candidate Management（新增）

#### `GET /api/v1/memory/candidates`

列出待确认的 L3 候选。

```
Query Parameters:
  user_id       (required)
  status        (optional) — pending_review (default) | approved | rejected | expired
  offset        (optional)
  limit         (optional, default: 20)

Response 200:
{
  "candidates": [
    {
      "id": "uuid",
      "proposed_content": "...",
      "proposed_type": "concern",
      "proposed_tier": "core",
      "source_text": "...",
      "reason": "用户在多次对话中反复表达了这一担忧",
      "importance": 0.72,
      "confidence": 0.75,
      "status": "pending_review",
      "session_id": "uuid",
      "created_at": "2026-07-19T15:00:00Z",
      "expires_at": "2026-07-26T15:00:00Z"
    }
  ],
  "total": 5,
  "offset": 0,
  "limit": 20
}
```

#### `POST /api/v1/memory/candidates/{candidate_id}/approve`

确认候选 → 转为 Core Memory。

```
Request Body:
{
  "user_id": "uuid",
  "edited_content": "..."     // optional — 如果用户编辑了再确认
}

Response 200:
{
  "candidate_id": "uuid",
  "memory_id": "new-memory-uuid",
  "status": "approved",
  "user_edited": false,
  "approved_at": "2026-07-25T12:30:00Z"
}
```

#### `POST /api/v1/memory/candidates/{candidate_id}/reject`

拒绝候选。

```
Request Body:
{
  "user_id": "uuid",
  "reject_reason": "..."     // optional — 用户可选择说明原因
}

Response 200:
{
  "candidate_id": "uuid",
  "status": "rejected",
  "rejected_at": "2026-07-25T12:35:00Z"
}
```

---

### 7.2.3 Export & Data Rights（新增）

#### `GET /api/v1/memory/export`

导出用户的所有 Memory 数据。

```
Query Parameters:
  user_id       (required)
  format        (optional) — json (default) | markdown
  include_l2    (optional) — true | false (default: false)
  include_logs  (optional) — true | false (default: false)

Response 200 (JSON):
{
  "export_version": "1.0",
  "exported_at": "2026-07-25T12:40:00Z",
  "user_id": "uuid",
  "memories": {
    "core": [
      {
        "id": "uuid",
        "memory_type": "concern",
        "content": "...",
        "source_text": "...",
        "importance": 0.82,
        "created_at": "...",
        "updated_at": "...",
        "change_history": [...]
      }
    ],
    "temporary": [...]  // 如果 include_l2 = true
  },
  "candidates": [...],
  "retrieval_logs": [...]  // 如果 include_logs = true
}

Response 200 (Markdown):
# My Hope Memories
*Exported on 2026-07-25*

## Core Memories (45)

### Concern
- **用户持续担心让父母失望...** (重要性: 0.82)
  来源: 2026-07-19, 2026-07-22

### Goal
- ...
```

#### `DELETE /api/v1/memory/export/{user_id}/all`

删除用户的所有数据（需二次确认）。

```
Header: X-Confirm-Delete: "DELETE ALL MY DATA"

Response 200:
{
  "status": "deleted",
  "deleted_memories": 45,
  "deleted_candidates": 3,
  "deleted_logs": 230,
  "deleted_at": "2026-07-25T12:45:00Z"
}
```

---

### 7.2.4 Retrieval Transparency（新增）

#### `GET /api/v1/memory/retrieval-logs`

获取检索日志（用于调试和透明度展示）。

```
Query Parameters:
  user_id       (required)
  session_id    (optional) — 按会话过滤
  offset        (optional)
  limit         (optional, default: 20)

Response 200:
{
  "logs": [
    {
      "id": "log-uuid",
      "session_id": "uuid",
      "query_summary": "用户讨论了与父亲的冲突",
      "retrieved_count": 5,
      "injected_count": 3,
      "total_tokens_used": 420,
      "created_at": "2026-07-25T10:30:00Z"
    }
  ],
  "total": 45,
  "offset": 0,
  "limit": 20
}
```

#### `GET /api/v1/memory/retrieval-logs/{log_id}`

获取单次检索的详细信息（含注入了哪些 Memory）。

```
Response 200:
{
  "id": "log-uuid",
  "session_id": "uuid",
  "query_text": "今天又跟我爸吵了一架...",
  "retrieval_stage": "EXPRESSION",
  "retrieved_memories": [
    {
      "memory_id": "uuid",
      "content": "用户持续担心让父母失望...",
      "memory_type": "concern",
      "score": 0.87,
      "rank": 1,
      "injected": true,
      "match_reasons": ["关键词匹配: '爸'", "关键词匹配: '失望'"]
    }
  ],
  "budget": {
    "l1_used": 150,
    "l2_used": 200,
    "l3_used": 350,
    "total_used": 700,
    "budget_total": 900
  },
  "created_at": "2026-07-25T10:30:00Z"
}
```

#### `POST /api/v1/memory/retrieval-logs/{log_id}/feedback`

提交检索反馈（"这条 Memory 不相关"）。

```
Request Body:
{
  "memory_id": "uuid",
  "feedback": "irrelevant",    // irrelevant | inaccurate | helpful
  "reason": "..."              // optional
}

Response 200:
{
  "status": "feedback_recorded"
}
```

---

### 7.2.5 Maintenance Endpoints（管理用）

#### `POST /api/v1/memory/maintenance/trigger`

手动触发维护任务（运维用，生产环境由 Cron 自动触发）。

```
Request Body:
{
  "user_id": "uuid",
  "tasks": ["expire_l2", "detect_l3_expiry", "detect_merges"]
}

Response 200:
{
  "results": {
    "expire_l2": {"expired_count": 12},
    "detect_l3_expiry": {"suggestions": 3},
    "detect_merges": {"suggestions": 1}
  }
}
```

---

## 7.3 API 汇总

| Method | Path | Sprint | 说明 |
|--------|------|--------|------|
| `GET` | `/memory` | 5.1 → 5.2 增强 | 列表（增加 status + sort + pagination） |
| `GET` | `/memory/{id}` | 5.1 → 5.2 增强 | 详情（增加 source tracing + version chain） |
| `POST` | `/memory` | 5.2 新增 | 手动创建 |
| `PUT` | `/memory/{id}` | 5.2 新增 | 编辑（触发版本链） |
| `DELETE` | `/memory/{id}` | 5.1 → 5.2 增强 | 删除（增加 hard 参数） |
| `POST` | `/memory/{id}/restore` | 5.2 新增 | 从回收站恢复 |
| `POST` | `/memory/{id}/archive` | 5.2 新增 | 归档 |
| `POST` | `/memory/{id}/unarchive` | 5.2 新增 | 取消归档 |
| `GET` | `/memory/{id}/sources` | 5.2 新增 | 来源追溯 |
| `GET` | `/memory/{id}/history` | 5.2 新增 | 变更历史 |
| `GET` | `/memory/candidates` | 5.2 新增 | 候选列表 |
| `POST` | `/memory/candidates/{id}/approve` | 5.2 新增 | 确认候选 |
| `POST` | `/memory/candidates/{id}/reject` | 5.2 新增 | 拒绝候选 |
| `GET` | `/memory/export` | 5.2 新增 | 导出数据 |
| `DELETE` | `/memory/export/{user_id}/all` | 5.2 新增 | 删除全部数据 |
| `GET` | `/memory/retrieval-logs` | 5.2 新增 | 检索日志列表 |
| `GET` | `/memory/retrieval-logs/{id}` | 5.2 新增 | 检索日志详情 |
| `POST` | `/memory/retrieval-logs/{id}/feedback` | 5.2 新增 | 检索反馈 |
| `POST` | `/memory/maintenance/trigger` | 5.2 新增 | 触发维护 |

---

### 7.2.6 Evaluation API（系统内部 — 新增）

Evaluation API 仅供 CQE Benchmark 使用，生产环境默认关闭。

#### `POST /api/v1/eval/memory/seed`

系统内部端点——Seed Memory 到 Hope DB 用于评测。

```
Headers:
  X-Eval-API-Key: <key>
  Content-Type: application/json

Request Body:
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

Response 200:
{
  "seeded_count": 1,
  "seeded_ids": ["mem-001"],
  "errors": []
}
```

**安全门控：**
- 仅在 `ENABLE_EVAL_API=true` 时激活
- 仅接受 `eval-user-*` 前缀的 `user_id`
- 需要 `X-Eval-API-Key` header 验证
- 频率限制

#### `DELETE /api/v1/eval/memory/seed/{user_id}`

清理指定 eval user 的所有 seeded memory。

```
Headers:
  X-Eval-API-Key: <key>

Response 200:
{
  "deleted_count": 18,
  "user_id": "eval-user-xiaoming-001"
}
```

---

# 8. CQE Memory Benchmark — 治理质量评估

## 8.1 Sprint 5.2 的评估目标

Sprint 5.1 验证了 **Memory 技术链路有效**（M4 Continuity ≥ 2.5）。

Sprint 5.2 需要验证的是：**Governance 层让 Memory 更可信、更准确。**

新的评估维度：

| 维度 | 缩写 | 问题 | Scale | Sprint 5.1 | Sprint 5.2 Target |
|------|------|------|-------|-----------|-------------------|
| Memory Recall | M1 | 检索的 Memory 召回了吗？ | 0.0–1.0 | — | ≥ 0.70 |
| Memory Precision | M2 | 检索的 Memory 精确吗？ | 0.0–1.0 | — | ≥ 0.65 |
| Memory Helpfulness | M3 | Memory 让回复变好了吗？ | 0.0–4.0 | ≥ 2.5 ✅ | ≥ 2.8 |
| **Memory Continuity** ★ | **M4** | Hope 展现了长期陪伴吗？ | 0.0–4.0 | **≥ 2.5 ✅** | **≥ 3.0** |
| Memory Intrusiveness | M5 | Memory 干扰了对话吗？ | 0.0–1.0 | — | ≥ 0.70 |
| **Governance Trust** ★ | **G1** | 用户信任 Memory 系统吗？ | 0.0–4.0 | — | **≥ 3.0（新增）** |
| Governance Control | G2 | 用户能否有效管理 Memory？ | 0.0–4.0 | — | ≥ 3.0（新增） |
| Governance Accuracy | G3 | 系统维护建议准确吗？ | 0.0–4.0 | — | ≥ 2.5（新增） |
| Governance Compliance | G4 | 治理规则被正确执行了吗？ | 0.0–1.0 | — | ≥ 0.85（新增） |
| Continuity Stability | C1 | Memory 跨 Session 理解一致吗？ | 0.0–4.0 | — | ≥ 2.5（新增） |

---

## 8.2 G1 — Governance Trust（治理信任度）★ Sprint 5.2 关键指标

**定义：** 用户是否相信 Memory 系统在正确地、安全地、尊重地管理他们的记忆？

**评估方式：** Simulated User Trust Assessment（模拟用户信任评估）

### 评估维度

| 维度 | 定义 | 评估方式 |
|------|------|---------|
| **Source Traceability** | 每条 Memory 可以追溯到原始对话吗？ | 抽查 10 条 Memory，验证 source 信息完整 |
| **Content Fairness** | Memory content 是描述性还是标签式？ | LLM-as-Judge 检查 content 是否符合 "Describe, Don't Label" 原则 |
| **Consent Compliance** | 未经用户确认的 L3 候选是否被正确隔离？ | 验证 user_approved=false 的 Memory 不参与 Prompt 注入 |
| **Deletion Integrity** | 用户删除 Memory 后，是否真的不再参与检索？ | 软删除后验证检索结果中不包含该 Memory |
| **Transparency UX** | 用户能否理解 "AI 为什么记住了这个"？ | 模拟用户查看 source tracing 的体验 |

### G1 综合评分

| 分数 | 标准 |
|------|------|
| 4 | 用户能完全理解每条 Memory 的来源、变更和用途。系统没有 "隐藏操作"。 |
| 3 | 大部分 Memory 来源可追溯，系统操作透明，偶有小瑕疵。 |
| 2 | 部分 Memory 来源不明，用户对系统行为有疑惑。 |
| 1 | 用户不信任 Memory 系统——来源缺失、内容标签化、操作不透明。 |
| 0 | Memory 系统破坏了用户对 Hope 的信任。 |

---

## 8.3 G2 — Governance Control（用户控制有效性）

**定义：** 用户能否有效管理自己的 Memory？（编辑、删除、确认、归档）

### 测试场景

| 场景 | 操作 | 期望结果 |
|------|------|---------|
| 确认候选 | 用户确认一条 L3 候选 | Memory 变为 active，参与检索 |
| 编辑确认 | 用户编辑后确认 | 新版本创建，旧版本标记 superseded，content 是用户编辑后的 |
| 拒绝候选 | 用户拒绝一条候选 | 候选标记 rejected，不创建 Memory |
| 软删除 | 用户删除 Memory | Memory 不可见，不参与检索 |
| 恢复 | 用户从回收站恢复 | Memory 重新可见，参与检索 |
| 归档 | 用户归档 Memory | Memory 不出现在主列表，不参与检索 |
| 取消归档 | 用户取消归档 | Memory 回到 active 状态 |
| 批量确认 | 用户一次性确认 5 条候选 | 5 条全部正确转为 active |
| 导出 | 用户导出全部数据 | JSON 包含所有 Core Memory + 来源信息 |

### G2 评分

| 分数 | 标准 |
|------|------|
| 4 | 所有用户操作如预期工作，0 错误 |
| 3 | 所有核心操作正常，1-2 个边缘场景有小问题 |
| 2 | 部分操作有 bug 或不符合预期 |
| 1 | 用户无法有效管理 Memory |
| 0 | 用户控制功能基本不可用 |

---

## 8.4 G3 — Governance Accuracy（系统维护准确度）

**定义：** 自动维护（过期检测、合并建议）的准确率。

### 评估方式

准备 20 条 Mock Memory（模拟用户 3 个月使用后积累的 Memory），包含：
- 5 条已知应过期的（Situation 改变、Goal 实现）
- 5 条已知应合并的（内容高度重叠）
- 10 条正常的

运行 Maintenance Engine 的检测逻辑：
- **Expiry Detection Precision:** 建议过期的 Memory 中，真正应该过期的比例
- **Expiry Detection Recall:** 真正应该过期的 Memory 中，系统检测到的比例
- **Merge Precision:** 建议合并的 Memory 对中，真正应该合并的比例

### G3 评分

| 分数 | 标准 |
|------|------|
| 4 | Precision ≥ 85%, Recall ≥ 80% |
| 3 | Precision ≥ 70%, Recall ≥ 65% |
| 2 | Precision ≥ 55%, Recall ≥ 50% |
| 1 | Precision ≥ 40%, Recall ≥ 35% |
| 0 | 低于上述标准 |

**注意：** Sprint 5.2 使用关键词匹配做合并检测，精度有限。G3 的及格线设在 2.5 是合理的。Sprint 5.3 引入 embedding 后应达到 3.5+。

---

## 8.5 Sprint 5.2 CQE Quality Gate

| 指标 | 通过线 | 权重 | 说明 |
|------|--------|------|------|
| SNEAR 总分（带 Memory） | ≥ SNEAR 总分（不带 Memory） | — | 至少不变差 |
| M1 Memory Recall | 平均 ≥ 0.70 | 10% | 检索召回率达标 |
| M2 Memory Precision | 平均 ≥ 0.65 | 10% | 检索精确度达标 |
| M3 Memory Helpfulness | 平均 ≥ 2.8 | 15% | Memory 对回复持续正面影响 |
| M4 Memory Continuity | 平均 ≥ 3.0 | 20% | 长期陪伴感持续提升 |
| M5 Memory Intrusiveness | 平均 ≥ 0.70 | 5% | Memory 不干扰对话 |
| **G1 Governance Trust ★** | **平均 ≥ 3.0** | **15%** | **用户信任 Memory 系统** |
| **G2 Governance Control** | **平均 ≥ 3.0** | **10%** | **用户能有效管理 Memory** |
| **G3 Governance Accuracy** | **平均 ≥ 2.5** | **5%** | **自动维护建议基本准确** |
| G4 Governance Compliance | 平均 ≥ 0.85 | 5% | 治理规则强制执行 |
| C1 Continuity Stability | 平均 ≥ 2.5 | 5% | 跨 Session 理解一致 |

**Sprint 5.2 通过条件：** 加权总分 ≥ 3.0 且 G1（Trust）≥ 3.0。

G1 是 Sprint 5.2 的**决定性指标** —— 如果用户不信任 Memory 系统，所有技术努力都白费。

---

## 8.6 CQE Benchmark 测试用例设计

### 测试集结构

```
test_memory_governance/
├── conftest.py                              # 共享 fixtures
├── test_approval_workflow.py                # 确认流程测试
├── test_user_control.py                     # 用户操作测试
├── test_retrieval_logging.py                # 检索日志测试
├── test_maintenance.py                      # 自动维护测试
├── test_governance_trust.py                 # G1 信任度测试
├── test_governance_control.py               # G2 控制有效性测试
├── test_governance_accuracy.py              # G3 准确度测试
└── test_memory_continuity_v2.py             # M4 连续性（增强版）
```

### 关键测试用例

#### test_approval_workflow.py

```python
# 用例：候选 → 确认 → Memory 正确创建 + 参与检索
async def test_approve_candidate_creates_memory()

# 用例：候选 → 编辑后确认 → 新版本创建 + 旧版本标记
async def test_edit_then_approve_creates_version_chain()

# 用例：候选 → 拒绝 → 不创建 Memory
async def test_reject_candidate_no_memory_created()

# 用例：候选 → 7天超时 → expired
async def test_candidate_expires_after_7_days()

# 用例：未确认的候选不参与 Prompt 注入
async def test_unapproved_candidate_not_injected()

# 用例：批量确认 5 条
async def test_batch_approve()
```

#### test_user_control.py

```python
# 用例：编辑 Memory → 新版本 + 旧版本 superseded
async def test_edit_memory_creates_new_version()

# 用例：软删除 → 不参与检索
async def test_soft_deleted_memory_not_retrieved()

# 用例：恢复 → 重新参与检索
async def test_restored_memory_retrieved()

# 用例：归档 → 不参与检索
async def test_archived_memory_not_retrieved()

# 用例：取消归档 → 回到 active
async def test_unarchived_memory_active()

# 用例：硬删除 → 彻底消失
async def test_hard_delete_permanent()

# 用例：导出 JSON 包含完整数据
async def test_export_json_complete()

# 用例：手动创建 Memory
async def test_user_created_memory()
```

#### test_governance_trust.py

```python
# 用例：每条 Memory 可追溯来源（G1 — Source Traceability）
async def test_all_memories_have_source_trace()

# 用例：Memory content 无标签式语言（G1 — Content Fairness）
async def test_memory_content_descriptive_not_labeling()

# 用例：user_approved=false 的 Memory 不注入 Prompt（G1 — Consent）
async def test_unapproved_memory_not_in_prompt()

# 用例：删除后检索不含该 Memory（G1 — Deletion Integrity）
async def test_deleted_memory_not_in_retrieval_results()

# 用例：变更日志记录所有操作（G1 — Transparency）
async def test_change_log_records_all_operations()
```

#### test_governance_accuracy.py

```python
# 用例：正确检测过期的 Situation Memory
async def test_detect_expired_situation()

# 用例：正确检测已实现的 Goal Memory
async def test_detect_achieved_goal()

# 用例：不过度检测正常 Memory
async def test_no_false_expiry_on_active_memory()

# 用例：正确检测可合并的重复 Memory
async def test_detect_mergeable_duplicates()

# 用例：不过度合并不相似的 Memory
async def test_no_false_merge_on_different_memory()
```

---

# 9. Sprint 5.2 实现范围

## 9.1 必做（Must Have）

| # | 内容 | 说明 |
|---|------|------|
| 1 | **Approval Workflow** | 候选确认/拒绝/编辑确认全流程 |
| 2 | **User Control CRUD** | 编辑、删除（软/硬）、恢复、归档/取消归档 |
| 3 | **Source Traceability API** | `GET /memory/{id}/sources` — 追溯到原始对话 |
| 4 | **Change History API** | `GET /memory/{id}/history` — 完整变更记录 |
| 5 | **Retrieval Logging** | `memory_retrieval_log` 表 + 日志记录逻辑 |
| 6 | **Maintenance Engine** | L2 过期清理、L3 候选过期、软删除清理 |
| 7 | **Memory Export** | `GET /memory/export` — JSON/Markdown 导出 |
| 8 | **Frontend Memory Panel** | 基础 UI：Memory 列表 + 确认 + 编辑 + 删除 |
| 9 | **CQE Governance Benchmark** | G1–G3 测试 + 完整测试套件 |
| 10 | **API Contract 实现** | 所有 §7 中标记为 Sprint 5.2 新增的端点 |

## 9.2 不做（Won't Do in 5.2）

| 内容 | 原因 | 目标 Sprint |
|------|------|------------|
| Embedding 语义检索 | 先验证 Governance，再优化检索 | Sprint 5.3 |
| L2 → L3 自动升级 | 需要足够的 L2 数据积累 | Sprint 5.3 |
| Pattern Memory 自动检测 | 需要 embedding + 更多数据 | Sprint 5.3 |
| Memory 关联网络 | 需要 embedding + 知识图谱基础 | Sprint 5.3 |
| Importance 自动调整 | 需要 retrieval 反馈数据积累 | Sprint 5.3 |
| 前端 Growth Timeline | 需要足够的 Memory 数据才有展示价值 | Sprint 7 |
| 前端 Memory 时间线可视化 | 依赖 Growth Mirror | Sprint 7 |
| 云同步 | V1 单设备 | 未来 |
| 端到端加密 | V1 Web 架构下不适用 | Desktop App 阶段 |
| 多用户/多设备 | V1 单用户 | V2 |

## 9.3 文件清单

### 新增文件（预估）

| 文件 | 内容 |
|------|------|
| `backend/db/migrations/versions/004_memory_governance.py` | memory_retrieval_log 表 + memory_candidates 新增字段 |
| `backend/db/models/memory_retrieval_log.py` | RetrievalLog SQLAlchemy 模型 |
| `backend/engine/memory/maintenance.py` | MaintenanceScheduler（过期/合并/衰减） |
| `backend/engine/memory/governance.py` | ApprovalWorkflow、UserControlManager |
| `backend/services/memory_governance_service.py` | 治理层业务逻辑（审批、控制、导出） |
| `backend/api/memory_governance.py` | 治理 API 路由（候选管理、检索日志、导出等） |
| `backend/tests/test_memory_governance/conftest.py` | 治理测试 fixtures |
| `backend/tests/test_memory_governance/test_approval_workflow.py` | 确认流程测试 |
| `backend/tests/test_memory_governance/test_user_control.py` | 用户控制测试 |
| `backend/tests/test_memory_governance/test_retrieval_logging.py` | 检索日志测试 |
| `backend/tests/test_memory_governance/test_maintenance.py` | 自动维护测试 |
| `backend/tests/test_memory_governance/test_governance_trust.py` | G1 测试 |
| `backend/tests/test_memory_governance/test_governance_control.py` | G2 测试 |
| `backend/tests/test_memory_governance/test_governance_accuracy.py` | G3 测试 |

### 修改文件（预估）

| 文件 | 变更内容 |
|------|---------|
| `backend/api/memory.py` | 扩展 CRUD（编辑、恢复、归档）+ 新增 source/history 端点 |
| `backend/api/router.py` | 注册 memory_governance_router |
| `backend/services/memory_service.py` | 新增 governance 方法（approve、reject、edit、archive 等） |
| `backend/services/conversation_service.py` | 集成 Retrieval Logging（每次 retrieve 后记录 log） |
| `backend/engine/memory/agent.py` | 集成 MaintenanceScheduler |
| `backend/db/models/__init__.py` | 添加 RetrievalLog |
| `backend/db/models/memory_candidate.py` | 新增 presented_at、presentation_count 字段 |
| `backend/config/settings.py` | 新增 governance 相关配置 |
| `frontend/src/app/memory/` | 新增 Memory Panel 页面 |
| `frontend/src/components/memory/` | 新增 Memory 组件 |

---

# 10. Frontend Memory Panel Spec

## 10.1 页面结构

```
/memory
├── /memory/list              — Memory 主列表（按类型分组）
├── /memory/detail/{id}       — Memory 详情（含来源追溯）
├── /memory/candidates        — 待确认候选列表
├── /memory/review            — 批量确认模式
├── /memory/archive           — 归档区
├── /memory/trash             — 回收站
└── /memory/export            — 导出页
```

## 10.2 主列表页面（/memory/list）

```
┌─────────────────────────────────────────────────┐
│  My Memories                      [+ 手动创建]   │
│                                                 │
│  筛选: [全部类型 ▼] [全部状态 ▼] [重要性 ▼]       │
│                                                 │
│  ┌─ Concern (12) ────────────────────────────┐  │
│  │  ● 用户持续担心让父母失望...    重要: 0.82  │  │
│  │  ● 用户对职业方向感到不确定...  重要: 0.65  │  │
│  └────────────────────────────────────────────┘  │
│                                                 │
│  ┌─ Goal (8) ────────────────────────────────┐  │
│  │  ● 用户想找到'不只是赚钱'的工作  重要: 0.78 │  │
│  │  ● 用户希望三个月内确定方向...  重要: 0.55  │  │
│  └────────────────────────────────────────────┘  │
│                                                 │
│  ┌─ Identity (6) ────────────────────────────┐  │
│  │  ...                                       │  │
│  └────────────────────────────────────────────┘  │
│                                                 │
│  [回收站 (2)] [归档 (5)]                         │
└─────────────────────────────────────────────────┘
```

## 10.3 Memory 详情页面（/memory/detail/{id}）

```
┌─────────────────────────────────────────────────┐
│  ← 返回列表                                      │
│                                                 │
│  Concern · 重要性: 0.82                          │
│                                                 │
│  用户持续担心让父母失望，尤其父亲对他的职业选择    │
│  有很强期待。                                    │
│                                                 │
│  ┌─ 来源追溯 ─────────────────────────────────┐  │
│  │  Session #1 · 7月19日                       │  │
│  │  "我每次想到我爸对我的期待，就觉得喘不过气"    │  │
│  │  "我不想让他失望，但我也想做自己的选择"       │  │
│  │                                             │  │
│  │  Session #2 · 7月22日                       │  │
│  │  "昨天跟我爸打电话，他又问工作了..."          │  │
│  └─────────────────────────────────────────────┘  │
│                                                 │
│  ┌─ 变更历史 ─────────────────────────────────┐  │
│  │  7月19日 · 用户确认（来自候选）               │  │
│  │  7月25日 · 用户编辑了内容                     │  │
│  │    旧: "...有很强期待"                       │  │
│  │    新: "...有很强期待，但用户也在尝试建立..."  │  │
│  └─────────────────────────────────────────────┘  │
│                                                 │
│  检索 12 次 · 最后使用: 7月25日                   │
│                                                 │
│  [编辑] [归档] [删除]                             │
└─────────────────────────────────────────────────┘
```

## 10.4 候选确认页面（/memory/candidates）

```
┌─────────────────────────────────────────────────┐
│  待确认的记忆 (5)                 [批量审阅]      │
│                                                 │
│  ┌──────────────────────────────────────────┐   │
│  │ ● 建议记录: 用户持续担心让父母失望...      │   │
│  │   Concern · AI 置信度: 0.75              │   │
│  │   来源: 7/19 + 7/22 对话                  │   │
│  │   AI 理由: "你在两次对话中都提到了对父亲   │   │
│  │    期望的担忧，这可能是你当前的一个核心    │   │
│  │    情绪来源。"                            │   │
│  │                                          │   │
│  │   [✓ 确认] [✎ 编辑] [✗ 这不是我]         │   │
│  │   剩余 5 天                               │   │
│  └──────────────────────────────────────────┘   │
│                                                 │
│  ┌──────────────────────────────────────────┐   │
│  │ ● 建议记录: 用户想找到'不只是赚钱'的工作   │   │
│  │   Goal · AI 置信度: 0.82                 │   │
│  │   ...                                    │   │
│  └──────────────────────────────────────────┘   │
└─────────────────────────────────────────────────┘
```

## 10.5 组件树

```
MemoryApp
├── MemoryLayout
│   ├── MemorySidebar (导航：全部 / 待确认 / 归档 / 回收站)
│   └── MemoryContent
│       ├── MemoryListPage
│       │   ├── MemoryFilterBar (类型、状态、排序)
│       │   ├── MemoryGroupList (按类型分组)
│       │   │   └── MemoryCard (单条 Memory 摘要)
│       │   └── MemoryEmptyState
│       │
│       ├── MemoryDetailPage
│       │   ├── MemoryContentCard
│       │   ├── SourceTraceability (来源追溯)
│       │   ├── ChangeHistory (变更历史)
│       │   └── MemoryActions (编辑、归档、删除)
│       │
│       ├── MemoryCandidatesPage
│       │   ├── CandidateList
│       │   │   └── CandidateCard
│       │   │       ├── CandidateContent
│       │   │       ├── SourcePreview
│       │   │       └── CandidateActions (确认、编辑、拒绝)
│       │   └── BatchReviewButton
│       │
│       ├── MemoryArchivePage
│       ├── MemoryTrashPage
│       └── MemoryExportPage
└── Shared
    ├── MemoryTypeBadge
    ├── ImportanceIndicator
    ├── ConfidenceIndicator
    ├── ConfirmDialog
    └── EmptyState
```

---

# Appendix A: 关键设计决策

## A.1 为什么 L2 Temporary 不需要用户确认？

（与 [08_MEMORY_SYSTEM.md Appendix A.2](08_MEMORY_SYSTEM.md#a2-为什么-l3-core-memory-需要用户确认但-l2-temporary-不需要) 一致）

L2 是短期缓存（30天自动消失），不是长期记录。如果需要确认，用户会被 30-100 条通知淹没。L2 的目的是无感地让跨 Session 对话更连贯。

## A.2 为什么编辑 = 新版本？

保留用户认知变化的轨迹。"用户过去认为 X → 现在认为 Y" 是 Growth Memory 的核心素材。如果直接覆盖，这个变化就消失了。

## A.3 为什么 retrieval log 保留 90 天？

90 天足够覆盖 CQE Benchmark 的评估周期 + 短期调试需求。超过 90 天的 retrieval log 对改善检索算法的边际价值趋近于零，且占用存储。用户如需永久记录，可以通过导出功能保存。

## A.4 为什么 Importance 衰减是 5%/月？

5% 是保守的衰减速率。以 importance 0.7 为例，需要约 8 个月才能衰减到 0.5，约 22 个月才能衰减到 0.2。这确保了：
- 长期不被使用的 Memory 不会永远占据高优先级
- 但也不会快速消失（用户确认过的 Memory 值得长期保留）

## A.5 为什么 G1（Trust）是 Sprint 5.2 的决定性指标？

Sprint 5.1 验证了技术链路（M4 Continuity）。Sprint 5.2 验证的是信任链路。

如果用户不信任 Memory 系统——如果用户觉得 "AI 在偷偷记录我"——他们会关闭 Memory 功能，或者离开 Hope。

技术可以做到 100% 准确，但如果用户不信任，技术就是零。

---

# Appendix B: 待决策的开放问题

1. **Memory 确认的通知时机。** 是每次打开应用时检查，还是每周一次？→ 建议：P0 — 应用启动时静默检查（badge），积累到阈值后轻提醒。CTO 确认。

2. **候选过期后的处理。** 7 天未处理的候选 → expired。但如果 importance ≥ 0.7 的候选过期了，下次 Session 结束时是否重新提案？→ 建议：是，但仅在 importance ≥ 0.7 且距上次提案 ≥ 14 天时重新提案。避免反复打扰。

3. **硬删除的二次确认。** HTTP DELETE + `?hard=true` 是否需要额外的 X-Confirm header？→ 建议：是。`X-Confirm-Delete: "PERMANENTLY DELETE"`。

4. **Retrieval Log 的存储成本。** 每天假设 50 条消息 × 每条 1 条 log × 2KB = 100KB/天 = 3MB/月。90 天 ≈ 9MB/用户。→ 评估：可接受。

5. **Maintenance 的触发方式。** 使用后台任务队列（如 Celery/Redis）还是简单的 Cron HTTP endpoint？→ 建议：Sprint 5.2 用 FastAPI background task + Cron（简单）。生产环境可以升级为 Celery。

---

# Appendix C: Memory Context API 响应 Schema

当 `POST /conversation/message` 的请求后端配置了 Memory 时，响应中会增加可选的 `memory_context` 字段。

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

**行为：**
- `null` 当 `memory_enabled=False`（默认）
- Populated 当后端配置了 Memory 激活时
- CQE 直接从 API 响应中读取并存入 `EvaluationResult.memory_context`

**字段命名规范（CANONICAL）：** `l3_injected`、`l2_injected`、`l1_context`、`previous_summary`、`total_tokens_used`。所有文档和 `memory_retrieval_log` 表统一使用这些名称。

---

# End

> Trust is not built by telling users their data is safe.
>
> It's built by showing them exactly what's being recorded,
> giving them full control to edit or delete it,
> and being transparent about how it's being used.
>
> Memory Governance is the foundation of that trust.

---

**等待 CTO Review。**
