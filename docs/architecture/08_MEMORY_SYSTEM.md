# 08 — Memory System Architecture

**Status:** Architecture Design — Sprint 5
**Author:** CTO / Design Authority
**Date:** 2026-07-19
**Sprint:** Sprint 5 — Memory System
**Dependencies:** Sprint 4 (Safety Layer + Database Foundation), Sprint 4.5 (Conversation Persistence + Hope Engine V2)

---

## Table of Contents

1. [Memory System 产品目标](#1-memory-system-产品目标)
2. [Memory 分类设计](#2-memory-分类设计)
3. [Memory 生命周期](#3-memory-生命周期)
   - 3.1 [三级 Memory 架构：Context / Temporary / Core](#31-三级-memory-架构context--temporary--core)
   - 3.2 [完整流程](#32-完整流程)
   - 3.3 [何时产生 Memory？](#33-何时产生-memory)
   - 3.4 [何时更新 Memory？](#34-何时更新-memory)
   - 3.5 [何时删除 Memory？](#35-何时删除-memory)
   - 3.6 [何时 Memory 失效？](#36-何时-memory-失效)
   - 3.7 [Memory 合并](#37-memory-合并)
   - 3.8 [Session Context Lifecycle](#38-session-context-lifecycle)
4. [数据模型设计](#4-数据模型设计)
5. [Memory 与 Hope Engine 集成](#5-memory-与-hope-engine-集成)
   - 5.1 [当前 Prompt 结构](#51-当前-prompt-结构sprint-45)
   - 5.2 [引入 Memory 后的 Prompt 结构](#52-引入-memory-后的-prompt-结构sprint-5)
   - 5.3 [Hybrid Retrieval](#53-hybrid-retrievalmemory-进入-prompt-的方式)
   - 5.4 [Memory Injection Budget](#54-memory-injection-budgettoken-预算控制)
   - 5.5 [Context Coordinator 职责扩展](#55-context-coordinator-职责扩展)
   - 5.6 [Memory Manager Agent](#56-memory-manager-agent独立系统组件)
   - 5.7 [Cost Control Architecture](#57-cost-control-architecture)
6. [Privacy 和 Local-first 设计](#6-privacy-和-local-first-设计)
7. [与 CQE Benchmark 的关系](#7-与-cqe-benchmark-的关系)
   - 7.1 [核心问题](#71-核心问题)
   - 7.2 [Memory 如何影响 SNEAR](#72-memory-如何影响-snear-各维度)
   - 7.3 [M-Quality 评估维度](#73-新增评估维度m-qualitymemory-quality) (M1–M4)
   - 7.4 [Continuity Score ★](#m4--memory-continuity记忆连续性-★) 
   - 7.5 [集成到 Evaluation Pipeline](#75-集成到-cqe-evaluation-pipeline)
   - 7.6 [Memory Quality Gate](#76-memory-quality-gate)
8. [MVP 范围](#8-mvp-范围)

---

# 1. Memory System 产品目标

## 1.1 为什么 Hope 需要 Memory

Project Hope 不是一个问答工具。

用户来和 Hope 对话，不是为了获取一次性的信息。

用户来，是因为他们在经历一些事情——

毕业迷茫、职业转型、自我怀疑、关系困惑、对未来的不安。

这些事情不会在一次对话中解决。

它们会持续数周、数月、甚至数年。

一个没有 Memory 的 Hope 会发生什么？

```
第一次对话：
用户："我最近总是觉得自己不够好。"
Hope：深入倾听，理解用户的感受。

第二次对话（三天后）：
用户："今天又发生了类似的事。"
Hope："愿意跟我说说发生了什么吗？" ← 忘记了一切。重新开始。

第十次对话：
用户："我觉得我一直在重复同样的模式。"
Hope："能具体说说是什么样的模式吗？" ← 用户知道，但 AI 不知道。
```

没有 Memory 的 Hope，每一次对话都是全新的相遇。

**用户记得一切。**

**AI 却什么也不记得。**

这不是陪伴。这是反复的自我介绍。

Memory 是 Hope 区别于普通聊天机器人的核心能力。

---

## 1.2 Memory 对用户体验带来的变化

### 从 "AI 工具" 到 "陪伴者"

| 维度 | 没有 Memory | 有 Memory |
|------|------------|----------|
| **连续性** | 每次对话独立 | 跨对话有上下文 |
| **理解深度** | 表面倾听 | 逐渐认识用户 |
| **信任建立** | 每次重新建立 | 信任递进积累 |
| **用户表达** | 重复解释自己 | AI 记得，用户被看见 |
| **反思质量** | 只能基于当前对话 | 可以跨时间反思模式 |

### 具体体验变化

**场景 A：用户多次提到 "害怕让父母失望"**

没有 Memory：
> 每次都是："听起来这件事对你很重要。"

有 Memory：
> "我记得你之前提到过，你父亲对你的职业选择有一些期待。你现在感受到的压力，是不是和这方面有关？"

**场景 B：用户三个月后回来看成长轨迹**

没有 Memory：
> 无法提供。

有 Memory：
> "三个月前你提到自己'不知道想要什么'。后来你去尝试了 X，你说'至少排除了一个方向'。现在回头看，你觉得这三个月你对'方向'这件事的理解有什么变化吗？"

**Memory 的价值不是 "记住更多"，而是 "理解更深"。**

---

## 1.3 Memory 设计原则

这些原则继承自 [Hope Engine §2 Design Principles](07_HOPE_ENGINE.md#2-design-principles)，并针对 Memory 系统具体化：

### Principle 1: User Ownership（用户拥有自己的数据）

所有 Memory 属于用户。用户可以查看、修改、删除任何一条 Memory。

不是 "系统记录了用户信息"。

而是 "用户拥有一本自己的成长档案"。

### Principle 2: Consent First（先同意，再存储）

Memory 创建需要用户确认。

流程：

```
AI 建议 → 用户决定 → 系统存储
```

不是：

```
AI 自动记录
```

### Principle 3: Meaning Over Quantity（意义优于数量）

不存储所有聊天。

只提取有长期价值的信息。

目标：几十条高价值 Memory，而非几千条噪音。

### Principle 4: Describe, Don't Label（描述，不贴标签）

Memory 记录的是 "用户表达过什么"。

不是 "用户是什么样的人"。

错误：
> "用户缺乏安全感。"

正确：
> "用户多次提到在工作评价中感到不安，尤其在面对上级反馈时。"

### Principle 5: Growth-Oriented（面向成长）

Memory 的目的是帮助用户理解自己的变化。

记录 "过去的状态" 和 "现在的状态"，让用户看到自己的成长轨迹。

---

# 2. Memory 分类设计

## 2.1 设计思路

Memory 分类不是为了做一个完美的知识图谱。

而是为了回答几个核心问题，这些问题对应 Hope 陪伴用户时需要知道的不同信息：

| 核心问题 | 对应 Memory 类型 | 为什么重要 |
|---------|-----------------|-----------|
| **用户是谁？** | Identity | 让 AI 知道在跟什么样的人对话 |
| **用户重视什么？** | Value | 帮助用户发现自己的价值观 |
| **用户正在经历什么？** | Situation | 理解用户当下的处境 |
| **用户在担心什么？** | Concern | 识别跨时间的深层焦虑 |
| **用户想走向哪里？** | Goal | 锚定用户的方向 |
| **用户经历过什么？** | Event | 理解用户的人生故事 |
| **用户在乎谁？** | Relationship | 理解用户的重要关系 |
| **用户有什么重复模式？** | Pattern | 识别行为/情绪/思维的跨场景规律 |
| **用户在如何变化？** | Growth | 记录成长轨迹 |

---

## 2.2 Memory 类型定义

### Type 1 — Identity Memory（身份记忆）

**回答的问题：** 用户是谁？

**内容方向：**
- 用户如何描述自己
- 用户认为自己是什么样的人
- 用户的核心身份认同

**示例：**
- "用户描述自己为'一个总是需要提前计划的人'"
- "用户认为自己是'感性大于理性'的人"
- "用户说'帮助别人让我觉得有意义'"

**提取原则：**
- 只记录用户自己表达过的自我认知
- 不做 AI 的推测和归因
- 用户可以随时修正——"这个描述不准确"

**为什么需要：**
Hope 需要知道在跟什么样的人对话，才能做出有锚定感的回应。

---

### Type 2 — Value Memory（价值记忆）

**回答的问题：** 用户重视什么？

**内容方向：**
- 用户在多个场景中反复表达的价值观
- 用户做选择时提到的评判标准
- 用户感到满足或不满足的原因

**示例：**
- "用户多次提到'创造有意义的东西'对他很重要"
- "用户似乎把'独立'视为重要的个人品质"
- "用户说'我不想为了钱做我不认可的事'"

**提取条件：**
- 至少 2 次对话中提到相似的价值倾向
- 用户明确表达了 "这对我很重要"

**为什么需要：**
价值观是用户做选择的底层逻辑。当未来用户在犹豫时，Hope 可以帮助用户回到自己的价值原点。

---

### Type 3 — Situation Memory（处境记忆）

**回答的问题：** 用户现在正在经历什么？

**内容方向：**
- 用户当前的生活阶段
- 用户正在面对的具体挑战
- 用户的近期变化

**示例：**
- "用户即将从计算机专业毕业，正在求职中"
- "用户刚搬到新的城市，还没有建立起社交圈"
- "用户最近开始学习绘画，说是'一直想做但没做的事'"

**特点：**
- Situation Memory 是**有时效性**的
- 当处境发生变化时，旧 Situation 应标记为 "已过去"
- 它描述的是 "当前状态"，不是 "永久特征"

**为什么需要：**
理解用户的当下处境是提供有效陪伴的前提。当处境改变时，Hope 应该能感知到。

---

### Type 4 — Concern Memory（关切记忆）

**回答的问题：** 用户在长期担忧什么？

**内容方向：**
- 用户反复提到的焦虑和担忧
- 用户在意的深层问题
- 用户的未解心结

**示例：**
- "用户对'让父母失望'表现出持续的不安"
- "用户多次担心自己'不够聪明'，尽管客观上成绩不错"
- "用户提到害怕'像父亲一样失败'"

**与 Identity 的区分：**
- Identity 是 "我认为我是 X"
- Concern 是 "我害怕我是 X" 或 "我害怕变成 X"

**为什么需要：**
长期的担忧往往会反复影响用户的行为和情绪。识别它们，Hope 才能在关键时刻做出有洞察力的回应。

**重要约束：**
Concern 不应该被当作 "用户的问题"。

它的作用是：当用户再次表达相关感受时，Hope 可以建立联系——"我记得你之前也提到过类似的感受"——而不是："你的问题就是你太焦虑了"。

---

### Type 5 — Goal Memory（目标记忆）

**回答的问题：** 用户想走向哪里？

**内容方向：**
- 用户明确表达的目标
- 用户的探索方向
- 用户的阶段性计划

**示例：**
- "用户想找到一份'不只是赚钱'的工作"
- "用户打算在三个月内尝试三个不同的方向"
- "用户说'下一份工作我想试试和人打交道更多的'"

**特点：**
- Goal 可能是模糊的（探索方向），不一定是清晰的
- Goal 会变化——旧的 Goal 不删除，记录为 "过去的目标"，用于展示成长轨迹

**为什么需要：**
Hope 的产品价值是帮助用户找到方向。方向的前提是知道用户想去哪里。

---

### Type 6 — Event Memory（事件记忆）

**回答的问题：** 用户经历过什么重要的事？

**内容方向：**
- 用户自述对其有深远影响的经历
- 用户的人生转折点
- 用户的决定性时刻

**示例：**
- "用户高中时因为老师的否定，开始长期自我怀疑"
- "用户在大二实习中发现自己喜欢解决实际问题的过程"
- "用户说'那一次失败让我重新定义了什么是重要的'"

**与 Concern 的区分：**
- Event 是 "发生过什么"
- Concern 是 "因此在担心什么"

二者可以关联。

**为什么需要：**
人生事件是理解用户的核心线索。很多当下的焦虑和选择，其源头在过去的事件中。

---

### Type 7 — Relationship Memory（关系记忆）

**回答的问题：** 用户在乎的人是谁？

**内容方向：**
- 用户提到的重要他人
- 用户与重要他人的关系动态
- 这些关系如何影响用户

**示例：**
- "用户提到父亲对他的职业期望很高，这让他感到压力"
- "用户说女朋友是他'唯一能说真话的人'"
- "用户提到前领导对他的信任改变了他对自己的看法"

**注意：**
- 记录的是 "用户表达过的关系感受"，不是对他人的评价
- 不记录他人的具体信息（如姓名、联系方式等）

**为什么需要：**
人的自我认知往往在关系中形成。理解用户的重要关系，才能理解用户。

---

### Type 8 — Pattern Memory（模式记忆）

**回答的问题：** 用户有什么重复的行为/情绪/思维模式？

**内容方向：**
- 用户在多个不同场景中表现出的相似反应
- 用户在相似情况下反复出现的情绪或思维方式
- 用户自己注意到的行为规律

**示例：**
- "用户在面对权威评价时（老师、领导、父母），反复出现'先自我否定'的反应模式"
- "用户在每次做出重要决定后，会出现一个'反复质疑自己决定'的阶段"
- "用户注意到自己在压力大时总是'先切断社交联系'，然后'感到更孤独'"

**与 Concern 的区分：**
- Concern 是 "用户在担心什么"（担心内容）
- Pattern 是 "用户如何在应对"（应对方式）

**与 Identity 的区分：**
- Identity 是 "用户认为自己是什么样的人"（自我描述）
- Pattern 是 "用户在面对 X 时倾向于做 Y"（跨场景规律）

**提取条件：Evidence Count & Evidence Threshold**

Pattern Memory 有严格的**证据门槛**——单次观察不等于模式。

**Evidence Count（证据计数）：**
每条 Pattern Memory 内部跟踪 `evidence_count`——系统在多少个独立场景/对话中观察到了相似模式。

**Evidence Threshold（证据门槛）：**

| 门槛 | 值 | 含义 |
|------|---|------|
| **minimum_evidence** | ≥ 3 | 至少 3 次跨场景观察才生成 Pattern 候选 |
| **minimum_distinct_contexts** | ≥ 2 | 至少 2 个不同的生活领域（如工作 + 家庭，或学业 + 关系） |
| **minimum_time_span** | ≥ 7 天 | 观察跨越至少 7 天（排除短期情绪反应） |

**证据质量检查：**

```
一次观察 ≠ Pattern
同一场景多次 ≠ Pattern（可能是情境反应，不是个人模式）

跨场景 + 跨时间 + 行为/情绪/思维层面 = 才可能是 Pattern
```

**示例：**

- ✅ 通过门槛："用户面对权威评价时先自我否定"——观察到 4 次，分别在面对教授、前领导、父亲、面试官时，跨度 3 周
- ❌ 不通过："用户在面试中紧张"——观察到 2 次，都在面试场景，跨度 3 天（同场景、短时间）
- ❌ 不通过："用户这周情绪低落"——单次时段内观察，可能是临时状态

**证据记录格式（metadata 字段）：**

```json
{
  "evidence_count": 4,
  "evidence_entries": [
    {
      "session_id": "uuid-1",
      "context": "职场",
      "trigger": "前领导给出负面反馈",
      "observed_behavior": "立刻说'可能确实是我不行'",
      "observed_at": "2026-07-05"
    },
    {
      "session_id": "uuid-2",
      "context": "家庭",
      "trigger": "父亲询问工作找得怎么样",
      "observed_behavior": "先说'还没找到好的'，回避正面回答",
      "observed_at": "2026-07-10"
    }
  ],
  "distinct_contexts": ["职场", "家庭", "学业"],
  "first_observed_at": "2026-07-05",
  "last_observed_at": "2026-07-26",
  "threshold_met": true
}
```

**重要约束：**
Pattern 最容易滑向 "给用户贴标签"。

必须用观察性语言，不用定性语言。

错误：
> "用户有逃避型人格。"

正确：
> "用户注意到，在三次不同的压力情境（求职、与父亲沟通、朋友冲突）中，他的第一反应都是'先放一放，不去想'。"

**为什么需要：**
这是 Hope 从 "倾听" 走向 "洞察" 的关键 Memory 类型。

当 Hope 能识别用户的 Pattern，就能在关键时刻提供有深度的反馈：

> "我注意到一个可能有关联的事情——你之前提到在 X 和 Y 的情境下，你也出现过类似的感受。你觉得这之间有关联吗？"

这种反馈不是 AI 在判断用户，而是 AI 在帮助用户看见自己的规律。

---

### Type 9 — Growth Memory（成长记忆）

**回答的问题：** 用户在如何变化？

**内容方向：**
- 用户自述的变化
- 用户认知的转变
- 用户克服的困难
- AI 观察到的模式变化（需用户确认）

**示例：**
- 过去："用户说'我完全不敢在会议上发言'"
- 现在："用户说'最近我主动在团队会议上分享了一个想法'"
- Growth Memory 记录：用户的公开表达信心在发生变化

- "三个月前用户把'失败'定义为'没达到别人的期望'，现在用户说'失败是发现什么不适合我'"

**为什么需要：**
这是 Hope 产品最核心的价值输出之一。

用户往往意识不到自己的变化。Growth Memory 让变化变得可见。

---

## 2.3 Memory 类型关系

```
                    ┌─────────────┐
                    │   Identity  │
                    │   我是谁     │
                    └──────┬──────┘
                           │
          ┌────────────────┼────────────────┐
          │                │                │
          ▼                ▼                ▼
    ┌──────────┐    ┌──────────┐    ┌──────────┐
    │  Value   │    │ Concern  │    │  Goal    │
    │ 我重视什么 │    │ 我担心什么 │    │ 我想去哪里 │
    └────┬─────┘    └────┬─────┘    └────┬─────┘
         │               │               │
         └───────────────┼───────────────┘
                         │
                         ▼
                  ┌──────────────┐
                  │   Event      │
                  │ 我经历过什么   │
                  └──────┬───────┘
                         │
         ┌───────────────┼───────────────┐
         │               │               │
         ▼               ▼               ▼
   ┌───────────┐  ┌───────────┐  ┌───────────┐
   │Relationship│  │ Situation │  │  Pattern  │
   │ 重要的人    │  │ 当下处境    │  │ 重复模式   │
   └───────────┘  └─────┬─────┘  └─────┬─────┘
                         │               │
                         └───────┬───────┘
                                 │
                                 ▼
                          ┌───────────┐
                          │  Growth   │
                          │ 我在如何变 │
                          └───────────┘
```

**关系说明：**

- **Identity** 处于核心——其他 Memory 都从不同侧面帮助理解 "用户是谁"
- **Growth** 是动态层——它不是独立的，而是其他类型的变化轨迹
- **Event** 和 **Situation** 提供时间维度——过去 vs 现在
- **Value / Concern / Goal** 是三个方向——用户看重什么、担忧什么、想去哪里
- **Pattern** 是跨类型的横切层——从 Event、Situation、Relationship 等多个来源中识别重复规律
- **Pattern** 和 **Growth** 共同构成 Hope 的 "洞察引擎"——Pattern 识别规律，Growth 记录变化

---

# 3. Memory 生命周期

## 3.1 三级 Memory 架构：Context / Temporary / Core

Memory 不是扁平的。

不是所有 Memory 都应该永久保存。也不是所有 Memory 都应该在会话结束后消失。

Hope 的 Memory 系统采用**三级分层架构**，每一层有不同的生命周期、存储策略和使用方式：

```
                          ┌──────────────┐
                          │ Conversation │
                          │   原始对话     │
                          └──────┬───────┘
                                 │
                    Real-time Extraction
                    （每次用户消息后）
                                 │
                                 ▼
                    ┌─────────────────────┐
                    │                     │
                    │   L1: CONTEXT       │
                    │   MEMORY            │
                    │                     │
                    │   会话级 · 即时生效   │
                    │   生命周期: 当前会话   │
                    │   存储: 内存（不持久化）│
                    │   数量: ~10-20 条    │
                    │   用户可见: 否        │
                    │                     │
                    └──────────┬──────────┘
                               │
                  Session End Processing
                  （会话结束后，异步执行）
                               │
                               ▼
                    ┌─────────────────────┐
                    │                     │
                    │   L2: TEMPORARY     │
                    │   MEMORY            │
                    │                     │
                    │   跨会话 · 短期记忆   │
                    │   生命周期: 7-30 天   │
                    │   存储: DB（自动管理） │
                    │   数量: ~30-100 条   │
                    │   用户可见: 否        │
                    │                     │
                    └──────────┬──────────┘
                               │
              Importance Accumulation
              （多次出现 + 高重要性 → 升级）
                               │
                               ▼
                    ┌─────────────────────┐
                    │                     │
                    │   L3: CORE          │
                    │   MEMORY            │
                    │                     │
                    │   长期 · 深度记忆     │
                    │   生命周期: 永久       │
                    │   存储: DB（用户管理） │
                    │   数量: ~20-60 条    │
                    │   用户可见: 是 ✓      │
                    │                     │
                    └─────────────────────┘
```

---

### L1 — Context Memory（上下文记忆）

**一句话定义：** 当前对话中 AI 需要瞬时记住的内容。

**来源：**
- 每次用户消息后实时提取
- 从当前 session 的对话中提取关键事实

**内容特征：**
- 用户在本对话中刚提到的具体信息
- 当前的情绪状态
- 当前对话中提到的人、事、物
- 用户刚表达的需求

**示例：**
| 用户说了 | Context Memory 提取 |
|---------|-------------------|
| "我今天面试了字节跳动的产品岗" | 用户今天参加了字节跳动产品岗位面试 |
| "面试官问我怎么处理冲突，我说得不太好" | 用户对面试中关于冲突处理问题的回答不满意 |
| "我就是怕又进了一家只知道加班的公司" | 用户担心下一份工作的加班文化 |

**生命周期：**
- 创建：每次用户消息后，LLM 实时提取
- 更新：同一话题的新消息会覆盖旧的 Context Memory
- 销毁：Session 结束时全部清除

**存储位置：** 内存（Python dict / session state），不写入数据库

**用途：**
- 在 Prompt 中作为 "当前上下文" 注入
- 帮助 LLM 在长对话中不丢失关键信息
- 不需要用户确认——它们是临时的、服务于当前对话的

**设计理由：**
当前 Hope Engine 用 "Recent Conversation History" 解决这个问题。但随着对话变长，raw history 会超出 token 限制且充满噪音。Context Memory 是 compressed、structured 的对话摘要。

---

### L2 — Temporary Memory（临时记忆）

**一句话定义：** 跨多次对话的短期信息，自动管理，不需用户操心。

**来源：**
- Session 结束时，从 Context Memory 中筛选有跨会话价值的内容
- Importance Evaluation 自动判断

**内容特征：**
- 用户的近期处境（如 "正在找工作"）
- 用户的近期情绪趋势（如 "最近两周情绪比较低落"）
- 用户短期关注的事项（如 "这周有两个面试"）
- 用户正在探索的方向

**示例：**
| 内容 | 来源 (Context Memory → Temporary) |
|------|----------------------------------|
| "用户近两周参加了 3 次面试，对产品岗方向比较确定" | 来自 2 个 session 的多条 Context Memory |
| "用户最近反复提到对加班文化的担忧" | 来自 3 个 session 的多次提及 |
| "用户正在考虑是否接受 A 公司的 offer" | 来自最近 session 中用户明确表达的处境 |

**生命周期：**
- 创建：Session 结束时自动生成（无需用户确认）
- 更新：新 session 产生的新信息会刷新/合并旧 Temporary Memory
- 过期：30 天未更新 → 自动删除
- 升级：如果同一内容在多次 session 中被反复提及 → 可能升级为 Core Memory 候选

**存储位置：** 数据库（`memory_tier = 'temporary'`），用户不可见

**用途：**
- 在 Prompt 中注入 "近期上下文"
- 让跨 session 的对话有连续性（"上次我们聊到..."）
- 为 L3 Core Memory 的提取提供素材

**为什么用户不可见？**
Temporary Memory 是系统自动管理的短期缓存。
如果每条 Temporary Memory 都让用户确认，用户会被打扰到不想用。
它们就像人脑的 "短期记忆"——自动运作，不需要有意识地管理。

---

### L3 — Core Memory（核心记忆）

**一句话定义：** 用户确认过的、长期保存的深度记忆。

**这就是 V1 文档中讨论的 Memory。** L3 Core Memory 等于原来的 `memories` 表。

**来源：**
- 用户主动确认的 Memory 候选
- 从 Temporary Memory 中多次出现 + 高重要性 → 升级为候选 → 用户确认
- AI 从对话中提取 → 用户确认

**内容特征：** 见 [§2 Memory 分类设计](#2-memory-分类设计)——Identity, Value, Situation, Concern, Goal, Event, Relationship, Pattern, Growth

**生命周期：**
- 创建：用户确认后
- 更新：用户主动编辑 / AI 建议更新 → 用户确认
- 删除：用户主动删除 / 账号注销
- 失效：标记为 `expired`，降低检索权重

**存储位置：** 数据库（`memory_tier = 'core'`），用户完全可见、可管理

**用途：**
- 在 Prompt 中注入 "长期上下文"
- 用户可在 "My Memories" 面板中查看和编辑
- Reflection Engine (Sprint 6) 的分析素材
- Growth Mirror (Sprint 7) 的展示素材

---

### 三级对比总结

| 维度 | L1 Context | L2 Temporary | L3 Core |
|------|-----------|-------------|---------|
| **生命周期** | 当前 Session | 7–30 天 | 永久 |
| **数量** | ~10–20 条 | ~30–100 条 | ~20–60 条 |
| **存储** | 内存（不持久化） | DB（`tier=temporary`） | DB（`tier=core`） |
| **用户可见** | 否 | 否 | 是 ✓ |
| **用户可管理** | 否 | 否（自动） | 是 ✓（编辑/删除） |
| **需用户确认** | 否 | 否 | 是 |
| **提取方式** | 实时（每条消息后） | Session 结束时自动 | 用户确认 + Temporary 升级 |
| **典型内容** | "用户今天面试不顺利" | "用户近两周在找工作" | "用户重视独立和创造价值" |
| **Prompt 注入** | 作为当前上下文 | 作为近期上下文 | 作为长期上下文 |

---

### 三级之间的流动

```
Conversation Messages
        │
        │ 实时提取（每条消息后）
        ▼
   L1 Context Memory ─────────────────────► Prompt Context
        │                                    (当前对话上下文)
        │
        │ Session 结束时
        │ Importance ≥ 阈值 → 保留
        ▼
   L2 Temporary Memory ───────────────────► Prompt Context
        │                                    (近期上下文)
        │
        │ 多次出现 + 高重要性
        │ → 自动升级为候选
        │ → 用户确认
        ▼
   L3 Core Memory ─────────────────────────► Prompt Context
        │                                    (长期上下文)
        │
        │ 过期/失效
        ▼
   标记 expired
   （保留但权重降低）
```

**关键设计决策：**

1. **L1 → L2 是自动的，不需要用户干预。** 用户不会因为 "系统在你聊天后自动整理了笔记" 而感到被打扰。

2. **L2 → L3 需要用户确认。** 这是从 "系统自动管理" 到 "用户长期记忆" 的门槛。用户确认是信任的建立。

3. **L2 自动过期。** 30 天后的 Temporary Memory 如果不再被提及，说明它不重要，自动删除。

4. **L1 只存在于内存。** 一旦 Session 结束，Context Memory 全部蒸发。有价值的内容在 Session 结束时已经被提取为 L2。

---

## 3.2 完整流程

在三级架构下，Memory 的完整生命周期如下：

```
              ① Context Extraction（实时）
              Conversation 中每条用户消息后
              提取 → L1 Context Memory
                         │
                         ▼
              ② Session End Processing（会话结束）
              从 L1 筛选 → L2 Temporary Memory 候选
              同时：从 L1+L2 筛选 → L3 Core Memory 候选
                         │
                         ▼
              ③ Importance Evaluation（重要性评估）
              判断候选应进入 L2 还是 L3
              L2: 自动通过（低门槛）
              L3: 需要 importance ≥ 0.6 + 用户确认
                         │
                         ▼
         ┌───────────────┴───────────────┐
         │                               │
         ▼                               ▼
   L2 Auto-Store                    L3 Candidate
   (Temporary Memory)               (等待用户确认)
         │                               │
         │                               ▼
         │                      ④ User Confirmation
         │                      用户确认 → L3 Core Memory
         │                      用户拒绝 → 丢弃
         │                               │
         ▼                               ▼
  ⑤ Maintenance（维护）          ⑤ Maintenance（维护）
  自动过期 / 合并 / 升级          更新 / 合并 / 失效 / 删除
         │                               │
         ▼                               ▼
  ⑥ Retrieval — Hybrid（检索）
  新对话时：关键词 + 语义 + 类型优先级
  L2 + L3 都参与检索
         │
         ▼
  ⑦ Prompt Context（注入上下文）
  L1 Context  → 当前上下文
  L2 Temporary → 近期上下文
  L3 Core     → 长期上下文
```

---

## 3.3 何时产生 Memory？

### 不同层级的触发时机

| 层级 | 触发条件 | 说明 |
|------|---------|------|
| **L1 Context** | 每条用户消息后 | 实时、轻量、不可跳过 |
| **L2 Temporary** | Session 结束时 | 从 L1 中筛选有跨会话价值的内容 |
| **L3 Core** | 满足以下任一 | 需要用户确认后才存储 |

**L3 Core Memory 候选触发条件（满足任一）：**

1. **同一信息出现在 ≥ 2 个 Session 的 L2 中**
   - 系统自动检测到 Temporary Memory 中存在重复模式
   - 自动生成升级候选

2. **用户表达了自述性内容**
   - "我一直以来都……"
   - "我从小就是……"
   - "我最在意的是……"
   - "我经历过一件事……"

3. **用户表达了与已有 Core Memory 相关的内容**
   - 用户再次提到某个主题
   - 与已有 Core Memory 形成深化/更新

4. **用户主动请求**
   - "记住这个"
   - "这对我很重要"

### L1 Context Memory 提取

**时机：** 每条用户消息后，同步执行（轻量）。

**实现方式：** 由 Hope Engine 的 Prompt Builder 在构造 Prompt 之前，调用 LLM 对最近的对话进行摘要提取。

Context Memory 提取是轻量的——它不判断 "是否值得长期记住"，只做结构化摘要：

```
Extract key facts from the current conversation so far.
Focus only on what the user has explicitly said about:
- Their current situation
- Their feelings about it
- Specific people, events, or decisions mentioned

Keep each fact brief (one sentence).
Do NOT interpret or infer — only extract what was said.
```

**输出格式（不持久化，作为 Prompt 的一部分）：**

```
[Current Context]
- 用户今天参加了字节跳动产品岗面试
- 用户对面试中冲突处理问题的回答不满意
- 用户担心下一份工作的加班文化
```

### L2 Temporary Memory 提取

**时机：** Session 结束时，异步执行。

**实现方式：** 收集当次 Session 的所有 L1 Context Memory + 对话摘要，调用 LLM 提取有跨会话价值的信息：

```
Review the user's conversation and context from this session.

Identify information that may be relevant in the NEXT 7-30 days:
- Current life situation (job search, relationship stage, etc.)
- Recent emotional trends (not single-session emotions)
- Short-term goals or decisions the user is facing
- Repeated themes across this session's messages

Exclude:
- One-time events that won't affect future conversations
- General small talk
- Information the user explicitly asked not to remember

For each item, indicate if this is NEW or if it UPDATES a previous temporary memory.
```

### L3 Core Memory 候选提取

**时机：** 两种情况——

1. **Session 结束时：** 从 L1 + L2 中检测到 high-importance 信息
2. **L2 升级检测：** 同一信息在 ≥ 2 个 Session 中出现

**提取方式：** 见下方 Extraction Prompt（与 V1 版本相同，但增加了 Context 和 Temporary Memory 作为输入）。

Core Memory Extraction 现在有了更丰富的输入：

```
Input:
1. Current Session Context (L1)
2. Recent Temporary Memories (L2, from past 30 days)
3. Existing Core Memories (L3, for comparison)

Analyze and identify information that may have long-term value.

Return ONLY:
- New memories not yet covered by existing Core Memories
- Updates to existing Core Memories (deeper detail, changed perspective)
- Merges of similar Temporary Memories into a Core Memory

For each candidate, provide:
1. The memory content
2. The memory type (identity/value/situation/concern/goal/event/relationship/pattern/growth)
3. Why this has long-term value
4. Confidence level (0.0–1.0)
5. Source tier: from L2 (Temporary upgrade) or directly from conversation
```

---

## 3.4 何时更新 Memory？

### 更新触发场景

| 层级 | 场景 | 行为 |
|------|------|------|
| **L1 Context** | 同一话题的新消息 | 新 Context Memory 覆盖/补充旧的 |
| **L2 Temporary** | 新 Session 产生相关信息 | 自动合并、更新 importance、刷新 expiry |
| **L2 Temporary** | 30 天未被更新 | 自动删除 |
| **L3 Core** | 见下表 | 见下表 |

### L3 Core Memory 更新触发场景

| 场景 | 行为 | 示例 |
|------|------|------|
| **用户纠正** | 直接修改 content | "不是'害怕失败'，是'害怕让家人失望'" |
| **信息深化** | 追加 detail，保留原 content | 新增具体事例 |
| **状态变化（Situation）** | 旧 Situation → 标记为 `expired`，新建新 Situation | "求职中" → "已入职三个月" |
| **自我认知变化（Identity）** | 新建 Identity，旧 Identity 标记为 `expired` 并关联 | "我以前认为自己不擅长社交" → "现在觉得不擅长的只是大场合" |
| **目标变化（Goal）** | 旧 Goal → 标记为 `expired`，新建新 Goal | "想赚钱" → "想做有价值的事" |

### 更新原则

- **追加，不覆盖。** 旧的认知不会消失，因为它是用户成长轨迹的一部分。
- **用户确认。** 更新也需要用户同意（除非是 trivial update 如修改错别字）。
- **关联新旧。** 用 `previous_version_id` 字段关联旧版本 Memory。

---

## 3.5 何时删除 Memory？

### 删除触发场景

| 场景 | 触发者 | 行为 |
|------|--------|------|
| **用户主动删除** | 用户 | 硬删除 或 软删除（保留用于分析但不参与检索） |
| **用户删除账号** | 用户 | 级联删除所有 Memory |
| **Memory 被判断为不准确** | 用户 | 标记为 `rejected`，不参与检索 |
| **Situation 已过时** | 系统 | 标记为 `expired`，参与检索但权重降低 |
| **重复 Memory** | 系统 | 合并，旧的标记为 `superseded` |

### 删除方式

- **软删除（推荐）：** `deleted_at` 字段，不参与检索但保留数据
- **硬删除：** 用户确认后真正删除

---

## 3.6 何时 Memory 失效？

### 失效 ≠ 删除

失效的 Memory 仍然存在，但在检索时权重降低。

| 类型 | 失效条件 | 处理方式 |
|------|---------|---------|
| **Situation** | 用户表达了明显的新处境 | 标记为 `expired`，检索权重 ×0.3 |
| **Goal** | 用户表达了新目标或目标已实现 | 标记为 `expired`，检索权重 ×0.3 |
| **Identity** | 用户表达了相反的自我认知 | 旧 Identity 标记为 `expired`，新 Identity 正常 |
| **Concern** | 用户表达了担忧已化解 | 标记为 `expired`，检索权重 ×0.5（仍有参考价值） |

### "为什么不让失效的 Memory 完全消失？"

因为用户的成长轨迹本身就是有价值的信息。

"我曾经害怕失败" vs "我现在能接受失败是成长的一部分"——

这个变化，比 "我现在不害怕失败" 更有意义。

---

## 3.7 Memory 合并

当系统检测到两条 Memory 高度相似时：

```
旧 Memory: "用户害怕让父母失望"
新 Memory: "用户提到父亲对他的职业选择一直有很强的期待"

→ 合并为: "用户害怕让父母失望，尤其提到父亲对他的职业选择有很强期待"
```

合并规则：
- 同类型 Memory 才有可能合并
- 相似度阈值：embedding 相似度 > 0.85
- 合并后保留 `merged_from` 字段记录来源，旧 Memory 标记为 `superseded`

---

## 3.8 Session Context Lifecycle

### Session Context ≠ Memory

Memory 是长期存储的用户理解（L2 Temporary + L3 Core）。

Session Context 是**当前对话结束后生成的会话摘要**——它不是 Memory，而是 Memory 的输入素材。

| 维度 | Memory | Session Context |
|------|--------|----------------|
| **生命周期** | 跨 Session（7天–永久） | 单次 Session 结束后生成，供未来 Session 参考 |
| **存储** | DB（memories 表） | DB（session_summaries 表） |
| **用户可见** | L3: 是 / L2: 否 | 否（系统内部使用） |
| **提取时机** | Session 结束时 + 用户确认后 | Session 结束时（自动） |
| **用途** | 注入 Prompt 作为上下文 | 作为未来 Memory Extraction 的输入素材 |

### 为什么需要 Session Context？

当用户下一次开启新 Session 时，Hope 需要知道 "上次聊了什么"。

但上一次 Session 的完整对话记录太长（可能几百条消息），不能全部注入新 Session 的 Prompt。

Session Context 就是对上一次对话的精简摘要——让下一次对话有连续性，而不消耗过多 token。

### 完整生命周期

```
Session Active（对话进行中）
     │
     │ L1 Context Memory 实时生成
     │ （每条用户消息后）
     │
     ▼
Session End（用户结束对话）
     │
     ├──► ① Session Summary 生成
     │    输入: 完整的 Session 对话记录
     │    输出: 结构化摘要（≤ 500 tokens）
     │    存储: session_summaries 表
     │
     ├──► ② L2 Temporary Memory 提取
     │    输入: L1 Context Memory + Session Summary
     │    输出: L2 Temporary Memory 候选 → 自动存储
     │
     └──► ③ L3 Core Memory 候选提取
          输入: L1 + L2(Temporary) + 已有 L3(Core)
          输出: L3 Core Memory 候选 → 待用户确认
```

### Session Summary 格式

```json
{
  "session_id": "uuid",
  "summary_text": "用户本次对话主要讨论了三个话题：1) 对当前工作加班文化的持续不满，提到'已经连续三周每天工作到10点'；2) 开始认真考虑跳槽，但对市场不确定性感到焦虑；3) 提到女友建议他'先休息一下再决定'，用户对此感到矛盾。用户情绪整体疲惫但开始主动思考改变。",
  "key_topics": ["工作倦怠", "职业转型焦虑", "亲密关系中的支持"],
  "emotional_arc": "对话开始时疲惫和沮丧 → 中间段开始反思 → 结束时略感希望",
  "decisions_mentioned": ["决定下周更新简历", "打算和直属领导谈一次"],
  "unresolved_questions": ["是否应该先休息还是直接找新工作"],
  "continuity_hooks": [
    "用户说'下次再聊'关于如何和领导谈的具体策略",
    "用户提到下周有一个面试需要准备"
  ]
}
```

### Session Context 如何供未来 Session 使用

新 Session 开始时，Hope Engine 加载：

1. **上一次 Session 的 Session Summary**（如果存在且距今 ≤ 7 天）
2. **当前活跃的 L2 Temporary Memory**（自动过期管理）
3. **L3 Core Memory 检索结果**（与当前消息相关）

在 Prompt 中的位置：

```
[Previous Session Summary]
上次对话（2026-07-18）：用户讨论了工作倦怠和职业转型的想法。
决定下周更新简历。未解决的问题：是否应该先休息再找新工作。

[Recent Context]  ← L2 Temporary Memory
...

[Long-term Memories]  ← L3 Core Memory
...
```

### Session Summary 的过期

- Session Summary **不持久存储**——仅供下次 Session 使用。
- 上次 Session Summary 被使用一次后，不再重复注入。
- 超过 7 天未使用 → 自动删除。
- Session Summary 的内容如果重要，应该已经被提取为 L2 Temporary Memory。

### 与 Memory Extraction 的关系

Session Summary 不是 Memory 的替代品。

它是 Memory Extraction 的**高质量输入**——有了 Summary，LLM 在提取 L2/L3 Memory 时不需要回顾整个对话，只需要看 Summary + L1 Context。

这大幅降低了 Memory Extraction 的 token 成本（见 §5.7 Cost Control Architecture）。

---

# 4. 数据模型设计

## 4.1 Core Memory Table

```sql
-- memories
-- 核心 Memory 表

CREATE TABLE memories (
    -- 主键
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    -- 用户归属
    user_id         UUID NOT NULL REFERENCES users(id),

    -- Memory 分类
    memory_type     VARCHAR(32) NOT NULL,
    -- 可选值：identity, value, situation, concern,
    --        goal, event, relationship, pattern, growth

    -- Memory 层级（三级架构）
    memory_tier     VARCHAR(16) NOT NULL DEFAULT 'core',
    -- temporary: L2 短期记忆（7-30天，用户不可见，自动管理）
    -- core:      L3 核心记忆（永久，用户可见，需确认）
    -- L1 Context Memory 不存储在数据库

    -- Memory 内容
    content         TEXT NOT NULL,
    -- 以用户原话为基础，AI 整理后的简洁描述
    -- 例："用户多次对'让父母失望'表达持续的不安"

    -- 原始来源（可选）
    source_text     TEXT,
    -- 从对话中提取的用户原话片段，用于透明展示
    -- 例："我每次想到我爸对我的期待，就觉得喘不过气"

    -- 质量维度
    importance      FLOAT NOT NULL DEFAULT 0.5,
    -- 重要性评分：0.0 - 1.0
    -- 0.8+: 核心记忆（用户多次确认、与多个主题关联）
    -- 0.5-0.8: 重要记忆
    -- 0.3-0.5: 一般记忆
    -- 0.0-0.3: 低价值记忆（可能很快过期）

    confidence      FLOAT NOT NULL DEFAULT 0.5,
    -- AI 提取置信度：0.0 - 1.0
    -- 0.8+: AI 高度确信（用户明确表达）
    -- 0.5-0.8: AI 中等确信（基于多次对话推断）
    -- 0.3-0.5: AI 低确信（需要用户更多确认）

    -- 生命周期
    status          VARCHAR(16) NOT NULL DEFAULT 'active',
    -- active:     正常参与检索
    -- expired:    已过期（Situation 过时、Goal 已实现、Concern 已化解等）
    --              保留数据，检索权重 ×0.3（L2 Temporary 过期后自动标记为此状态）
    -- archived:   用户主动归档（保留数据，不参与检索）
    -- superseded: 已被新版 Memory 替代（previous_version_id 指向此处）
    --              保留数据用于成长轨迹展示，不参与检索
    -- rejected:   用户标记为不准确或拒绝的候选
    --              保留数据用于 AI 学习避免同类错误，不参与检索
    -- 软删除通过 deleted_at 字段处理，不占用 status 值

    -- 用户控制
    user_approved   BOOLEAN NOT NULL DEFAULT FALSE,
    -- 是否经过用户确认
    -- TRUE:  用户确认过的 Memory
    -- FALSE: 候选 Memory（待审核）
    -- 只有 user_approved = TRUE 的 Memory 参与 Prompt 上下文

    user_edited     BOOLEAN NOT NULL DEFAULT FALSE,
    -- 用户是否手动编辑过 content

    -- 关联
    previous_version_id UUID REFERENCES memories(id),
    -- 指向旧版 Memory，用于记录变化轨迹
    -- NULL if this is a new memory

    merged_from    JSONB,
    -- 合并来源：[{"id": "uuid1", "content": "..."}, ...]

    -- === 来源追踪 (Source Tracking) ===
    -- 完整记录 Memory 的提取来源，支持审计和追溯

    source_session_ids JSONB DEFAULT '[]',
    -- 来源会话 ID 列表
    -- [{"session_id": "uuid", "extracted_at": "2026-07-19T10:00:00Z"}]
    -- Core Memory 可能来自多个 session

    source_message_ids JSONB DEFAULT '[]',
    -- 来源消息 ID 列表
    -- [{"message_id": "uuid", "role": "user", "excerpt": "用户原话片段..."}]
    -- 可追溯到具体哪条消息

    source_context TEXT,
    -- 提取时 AI 看到的上下文摘要
    -- 用于未来审计："AI 当时看到了什么，所以提取了这条 Memory"

    source_tier VARCHAR(16) DEFAULT 'conversation',
    -- 来源层级：
    -- conversation: 直接从对话提取
    -- temporary_upgrade: 从 L2 Temporary Memory 升级而来
    -- user_created: 用户手动创建
    -- reflection: 由 Reflection Engine 生成（Sprint 6+）

    -- 失效/过期
    expires_at     TIMESTAMPTZ,
    -- L2 Temporary Memory 的过期时间
    -- 创建时 = NOW() + 30 days
    -- 每次更新时刷新
    -- L3 Core Memory: NULL（永久有效）

    -- 使用统计
    retrieval_count INTEGER NOT NULL DEFAULT 0,
    -- 被检索使用的次数

    last_retrieved_at TIMESTAMPTZ,
    -- 最后一次被检索使用的时间

    -- 时间戳
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    deleted_at      TIMESTAMPTZ,
    -- deleted_at IS NOT NULL 表示已删除

    -- 未来扩展
    embedding       VECTOR(1536),
    -- 向量嵌入（Sprint 5.3+），用于语义检索
    -- Sprint 5.1-5.2 使用关键词+类型匹配

    metadata        JSONB DEFAULT '{}'
    -- 扩展字段：未来可能存储 confidence_breakdown,
    -- extraction_context 等
);

-- 索引
CREATE INDEX idx_memories_user_id ON memories(user_id);
CREATE INDEX idx_memories_user_type ON memories(user_id, memory_type);
CREATE INDEX idx_memories_user_tier ON memories(user_id, memory_tier);
CREATE INDEX idx_memories_user_status ON memories(user_id, status);
CREATE INDEX idx_memories_user_approved ON memories(user_id, user_approved);
CREATE INDEX idx_memories_importance ON memories(user_id, importance DESC);
CREATE INDEX idx_memories_updated ON memories(user_id, updated_at DESC);
CREATE INDEX idx_memories_expires ON memories(expires_at) WHERE expires_at IS NOT NULL;
CREATE INDEX idx_memories_deleted ON memories(deleted_at) WHERE deleted_at IS NOT NULL;
```

## 4.2 字段说明

### `memory_type`

| 值 | 含义 | 示例 content |
|----|------|-------------|
| `identity` | 自我认知 | "用户认为自己是一个感性大于理性的人" |
| `value` | 价值观 | "用户重视'创造有意义的东西'" |
| `situation` | 当前处境 | "用户即将从计算机专业毕业，正在求职" |
| `concern` | 长期关切 | "用户持续担心让父母失望" |
| `goal` | 目标/方向 | "用户想找到一份不只是赚钱的工作" |
| `event` | 人生事件 | "用户高中时因老师否定开始长期自我怀疑" |
| `relationship` | 重要关系 | "用户提到父亲对他的职业期望很高" |
| `pattern` | 行为/情绪模式 | "用户在压力情境中倾向于先自我否定，再寻求独处" |
| `growth` | 成长变化 | "用户对'失败'的定义从'没达到别人期望'转变为'发现什么不适合我'" |

### `importance`（重要性）

重要性不是由 AI 单方面决定的。它由以下因素综合计算：

| 因素 | 权重 | 说明 |
|------|------|------|
| 用户提及次数 | 30% | 用户在多次对话中提及 |
| 情感强度 | 25% | 用户表达时的情感强度 |
| 与已有 Memory 的关联度 | 20% | 是否与用户其他 Memory 形成模式 |
| AI 判断的长期价值 | 15% | AI 对信息长期价值的评估 |
| 用户主动标记 | 10% | 用户是否手动提升/降低重要性 |

### `confidence`（置信度）

AI 对自己提取质量的自我评估：

- **0.8+：** 用户明确地说 "我重视 X"、"我经历过 Y"
- **0.5-0.8：** 用户隐含表达了某种倾向，AI 有较高把握
- **0.3-0.5：** AI 根据对话模式推断，需要更多确认
- **< 0.3：** 不应该成为候选

**confidence < 0.5 的 Memory 不展示给用户确认。**

### `status` 生命周期

```
                         ┌─────────┐
                         │ active  │  正常参与检索（权重 ×1.0）
                         └────┬────┘
                              │
        ┌─────────┬───────────┼───────────┬─────────┐
        │         │           │           │         │
        ▼         ▼           ▼           ▼         ▼
   ┌─────────┐ ┌─────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐
   │ expired │ │archived │ │superseded│ │ rejected │ │ deleted  │
   │ 已过期   │ │ 已归档   │ │ 已替代    │ │ 已拒绝    │ │ 已删除    │
   └────┬────┘ └────┬────┘ └────┬─────┘ └────┬─────┘ └────┬─────┘
        │          │           │            │            │
        ▼          ▼           ▼            ▼            ▼
   权重 ×0.3   不参与检索   不参与检索    不参与检索     不可见
   保留数据     保留数据     保留数据      保留数据      deleted_at
   (成长展示)   (用户控制)   (版本追溯)    (AI 学习)     软删除
```

**五种 status 定义：**

| Status | 含义 | 触发条件 | 检索权重 | 数据保留 |
|--------|------|---------|---------|---------|
| **active** | 正常有效 | 默认状态 | ×1.0 | 是 |
| **expired** | 已过期（时间或语境上不再适用） | Situation 改变、Goal 实现、Concern 化解、L2 Temporary 超过 30 天 | ×0.3 | 是（成长轨迹展示） |
| **archived** | 用户手动归档 | 用户在 UI 中选择 "归档" | 0 | 是（可恢复） |
| **superseded** | 被新版本替代 | 新 Memory 通过 `previous_version_id` 指向此处，或合并后原 Memory 被标记 | 0 | 是（版本追溯） |
| **rejected** | 用户拒绝或标记不准确 | 用户拒绝候选，或标记已有 Memory 为 "不准确" | 0 | 是（AI 学习避免同类错误） |

**删除策略：**
- `deleted` 不通过 status 字段管理，通过 `deleted_at` 时间戳实现软删除
- `deleted_at IS NOT NULL` → 不可见，不参与任何检索
- 用户可在 30 天内恢复（清除 deleted_at），30 天后硬删除

### `memory_tier`（三级分层）

| 值 | 含义 | 存储位置 | 用户可见 | 生命周期 |
|----|------|---------|---------|---------|
| `context` | L1 上下文记忆 | 内存（不存 DB） | 否 | 当前 Session |
| `temporary` | L2 临时记忆 | DB | 否 | 7–30 天，自动管理 |
| `core` | L3 核心记忆 | DB | 是 | 永久，用户管理 |

### Source Tracking（来源追踪）

每条 Core Memory 都完整记录其来源。用户在 "My Memories" 面板中点击任意一条 Memory，可以看到：

```
Memory: "用户持续担心让父母失望"

来源追踪:
┌────────────────────────────────────────────┐
│ Session #1 · 2026-07-05                    │
│ 用户: "我每次想到我爸对我的期待，就觉得喘不过气"    │
│ 用户: "我不想让他失望，但我也想做自己的选择"       │
├────────────────────────────────────────────┤
│ Session #2 · 2026-07-12                    │
│ 用户: "我妈昨天又问我工作找得怎么样了"            │
│ 用户: "我知道她是关心我，但我就是觉得压力很大"     │
└────────────────────────────────────────────┘
```

**设计理由：**

1. **用户信任。** 用户能看到每条 Memory 的来源，而不是 "AI 从不知道哪里推断出来的"。
2. **可纠正。** 如果 AI 误解了用户原话，用户可以追溯原话并纠正。
3. **可审计。** 用户删除某条对话记录时，可以级联标记相关 Memory 的 source 为已删除。
4. **演进支持。** Reflection Engine (Sprint 6) 可以利用 source tracking 做更深入的分析。

---

## 4.3 Memory Candidate Table（候选记忆）

```sql
-- memory_candidates
-- 待用户审核的 Memory 候选

CREATE TABLE memory_candidates (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         UUID NOT NULL REFERENCES users(id),
    session_id      UUID,

    -- 候选内容
    proposed_content TEXT NOT NULL,
    proposed_type   VARCHAR(32) NOT NULL,
    proposed_tier   VARCHAR(16) NOT NULL DEFAULT 'core',
    -- 候选目标层级：temporary（L2自动存储）或 core（L3需确认）
    source_text     TEXT,
    reason          TEXT,
    -- AI 解释为什么建议记住这个

    -- 质量
    importance      FLOAT NOT NULL DEFAULT 0.5,
    confidence      FLOAT NOT NULL DEFAULT 0.5,

    -- 状态
    status          VARCHAR(16) NOT NULL DEFAULT 'pending_review',
    -- pending_review: 等待用户决定（L3 候选）
    -- auto_stored:   L2 候选自动转为 Temporary Memory
    -- approved:     用户同意 → 转为 Core Memory
    -- rejected:     用户拒绝
    -- expired:      超时未处理（7 天）

    -- 转为正式 Memory
    created_memory_id UUID REFERENCES memories(id),

    -- 时间戳
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    decided_at      TIMESTAMPTZ,
    expires_at      TIMESTAMPTZ NOT NULL DEFAULT NOW() + INTERVAL '7 days'
);
```

---

## 4.4 Memory Change Log（变更日志）

```sql
-- memory_change_log
-- 记录 Memory 的所有变更，用于审计和回溯

CREATE TABLE memory_change_log (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    memory_id       UUID NOT NULL REFERENCES memories(id),
    user_id         UUID NOT NULL REFERENCES users(id),

    change_type     VARCHAR(32) NOT NULL,
    -- created, updated, superseded, status_changed,
    -- user_edited, deleted, importance_changed, tier_changed

    old_value       JSONB,
    new_value       JSONB,

    changed_by      VARCHAR(16) NOT NULL DEFAULT 'system',
    -- system: AI 自动变更
    -- user:   用户主动变更

    changed_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
```

---

## 4.5 为什么 `anonymous_user_id` 而不是真实身份？

V1（当前阶段）：用户是匿名的。

```
anonymous_user_id 是一个 UUID，在用户第一次访问时生成，
存储在本地（未来桌面端）/ Cookie（当前 Web 端）。

用户不需要创建账号。
用户的数据绑定到这个 anonymous_user_id。

当用户选择创建账号时：
anonymous_user_id → real_user_id 的迁移。
```

**为什么先匿名？**

1. **降低门槛。** 不需要注册就能使用完整功能。
2. **验证产品价值。** 先证明 Memory 有用，再要求用户注册。
3. **隐私优先。** 用户可以先体验，再决定是否 "正式" 加入。

---

# 5. Memory 与 Hope Engine 集成

## 5.1 当前 Prompt 结构（Sprint 4.5）

```
┌─────────────────────────┐
│  Hope Identity          │  系统身份 + 原则
├─────────────────────────┤
│  Conversation History   │  当前 Session 的历史消息
├─────────────────────────┤
│  Current User Message   │  用户刚说的话
└─────────────────────────┘
         ↓
    AI Prompt
         ↓
    AI Response
```

## 5.2 引入 Memory 后的 Prompt 结构（Sprint 5）

```
┌─────────────────────────┐
│  Hope Identity          │  系统身份 + 原则（不变）
├─────────────────────────┤
│  L3 Core Memory         │  ← 新增：用户确认过的长期记忆
│  (Long-term Context)    │     来自 Hybrid Retrieval
├─────────────────────────┤
│  L2 Temporary Memory    │  ← 新增：跨 Session 的短期记忆
│  (Recent Context)       │     来自 Hybrid Retrieval
├─────────────────────────┤
│  L1 Context Memory      │  ← 新增：当前对话的实时上下文
│  (Current Context)      │     来自 L1 Context Extractor
├─────────────────────────┤
│  Recent Conversation    │  当前 Session 的历史消息
│  (last N messages)      │  （保留最后几条以保持对话流）
├─────────────────────────┤
│  Current User Message   │  用户刚说的话
└─────────────────────────┘
         ↓
    AI Prompt
         ↓
    AI Response
```

## 5.3 Hybrid Retrieval：Memory 进入 Prompt 的方式

### 不是 "全部注入"

不能把所有 Memory 都塞进 Prompt。

Memory 越多，Prompt 越长，LLM 的注意力越分散。

### Hybrid Retrieval 架构

Hybrid Retrieval 组合三种检索信号 + 两轮排序：

```
用户消息
     │
     ▼
┌─────────────────────────────────────────┐
│  Signal 1: Keyword Match                │
│  简单字符串匹配（contains + substring）     │
│  对用户消息分词后，匹配 Memory.content     │
│  和 Memory.source_text                  │
│  得分: keyword_score (0.0–1.0)          │
│  Sprint 5.1: 朴素匹配                    │
│  Sprint 5.3: 可选升级为 jieba + TF-IDF   │
├─────────────────────────────────────────┤
│  Signal 2: Tier Priority Boost          │
│  Core Memory (L3): boost ×1.0           │
│  Temporary (L2):   boost ×0.8           │
│  Active status:    boost ×1.0           │
│  Expired status:   boost ×0.4           │
│  得分: tier_boost (0.4–1.0)             │
├─────────────────────────────────────────┤
│  Signal 3: Recency Factor               │
│  最近 7 天内更新:        ×1.0            │
│  7–30 天前更新:          ×0.7            │
│  30 天前更新:            ×0.4            │
│  得分: recency_factor (0.4–1.0)         │
└────────┬────────────────────────────────┘
         │
         ▼
┌─────────────────────────────────────────┐
│  Round 1: Weighted Fusion               │
│                                         │
│  combined_score =                        │
│    keyword_score   × 0.45 +             │
│    tier_boost      × 0.30 +             │
│    recency_factor  × 0.25               │
│                                         │
│  → Top 20 candidates                    │
└────────┬────────────────────────────────┘
         │
         ▼
┌─────────────────────────────────────────┐
│  Round 2: Type-Priority Re-Rank         │
│                                         │
│  根据对话阶段调整类型权重:                  │
│                                         │
│  用户倾诉阶段:                            │
│    Concern ×1.5, Situation ×1.3,         │
│    Identity ×1.0, Pattern ×0.8          │
│                                         │
│  用户探索阶段:                            │
│    Goal ×1.5, Value ×1.3,               │
│    Identity ×1.0, Event ×0.8            │
│                                         │
│  用户反思阶段:                            │
│    Identity ×1.5, Pattern ×1.3,         │
│    Event ×1.2, Growth ×1.5             │
│                                         │
│  → Top 5–8 final results                │
└────────┬────────────────────────────────┘
         │
         ▼
   Prompt Context
```

### Hybrid Retrieval 的渐进实现

| Sprint | 信号 | 说明 |
|--------|------|------|
| **Sprint 5.1** | Keyword Match + Tier Priority + Recency + Type-Priority Re-Rank | 四信号融合，验证 Memory→Prompt 链路 |
| **Sprint 5.2** | 同上 + 权重调优 | 基于 M-Quality 评估反馈调整各信号权重 |
| **Sprint 5.3** | + Semantic Similarity (embedding) | 引入第五信号（embedding 余弦相似度），升级 keyword 匹配为 jieba + TF-IDF |

### 为什么 Sprint 5.1 用简单 keyword match 而不是 TF-IDF/RAG？

1. **Memory 数量少（Sprint 5.1 仅 Mock ~20 条 + L2 ~30 条）。** 简单字符串匹配在 50 条规模下足够有效。TF-IDF 在数据量 < 200 时优势不明显。
2. **先验证链路，再优化算法。** Sprint 5.1 的核心问题是 "Memory 能否提升回复质量"，不是 "检索算法是否最优"。
3. **可解释性。** 简单 keyword match 的结果是透明的——"匹配到了 '面试' 这个词"。
4. **工程成本。** 不引入 jieba/TF-IDF 依赖，减少 Sprint 5.1 的工程复杂度。

当 Memory 积累到 ~200 条以上时（Sprint 5.3），简单 keyword match 的噪声会显著增加，此时升级到 jieba + TF-IDF + embedding。

### 检索结果注入 Prompt 的格式

```
[Relevant Memories]
L3 Core:
- 用户持续担心让父母失望，尤其父亲对他的职业选择有很强期待
  (Concern · importance: 0.8 · 来源: 2026-07-10, 2026-07-15)
- 用户想找到一份'不只是赚钱、能创造价值'的工作
  (Goal · importance: 0.7 · 来源: 2026-07-05)

L2 Recent:
- 用户近两周参加了 3 次产品岗面试，对方向比较确定
  (Temporary · 更新于: 2026-07-18)
- 用户本周收到 A 公司的 offer，正在犹豫是否接受
  (Temporary · 更新于: 2026-07-19)
```

格式设计原则：
- **分层展示：** L3 Core 和 L2 Temporary 分开标记，LLM 能区分长期记忆和近期记忆
- 简洁：每条一行
- 类型可见 + 时间可见 + 重要性可见 + **来源可见**（哪些 session 产生的）

## 5.4 Memory Injection Budget（Token 预算控制）

Memory 注入 Prompt 不是越多越好。

必须设定硬性 token 预算，确保 Memory 不挤占对话历史和用户消息的空间。

### 预算分配

| 层级 | 预算 | 内容 | 格式 |
|------|------|------|------|
| **L1 Context** | ≤ 200 tokens | 当前对话的实时上下文摘要 | `[Current Context]` 块 |
| **L2 Temporary** | ≤ 300 tokens | 跨 Session 短期记忆（Top 5） | `[Recent Context]` 块 |
| **L3 Core** | ≤ 400 tokens | 长期记忆（Top 5–8 条） | `[Long-term Memories]` 块 |
| **总预算** | ≤ 900 tokens | — | — |

### 为什么 900 tokens？

以 DeepSeek V3 为例，上下文窗口 128K tokens，但实际有效注意力远低于此。

900 tokens ≈ 总 Prompt 的 5–10%（假设总 Prompt 8000–15000 tokens）。

原则：**Memory 辅助理解，不主导对话。**

### 超预算处理

当检索到的 Memory 超过预算时，按以下优先级裁剪：

1. **先裁剪 L2 Temporary：** 只保留 Top 3（而非 Top 5）
2. **再裁剪 L3 Core：** 只保留 importance ≥ 0.7 的
3. **最后裁剪 L1 Context：** 只保留最近 3 条 Context Memory

### 动态预算（未来 Sprint 5.2+）

当 Conversation History 很长时（接近 token 限制），自动缩减 Memory 预算：

| 对话长度 | L1 | L2 | L3 | 总计 |
|---------|----|----|----|----|
| 短（< 4000 tokens history） | 200 | 300 | 400 | 900 |
| 中（4000–8000 tokens history） | 150 | 200 | 300 | 650 |
| 长（> 8000 tokens history） | 100 | 150 | 200 | 450 |

Sprint 5.1 使用固定预算。动态预算在 Sprint 5.2 实现。

---

## 5.5 Context Coordinator 职责扩展

当前 Context Coordinator（[07_HOPE_ENGINE.md §6.7](07_HOPE_ENGINE.md#67-context-coordinator)）负责模块协调。

引入 Memory 后，Context Coordinator 新增职责：

```
User Message
     │
     ▼
Context Coordinator
     │
     ├──► Conversation State Manager  → 用户当前会话状态
     │
     ├──► L1 Context Extractor       → 实时上下文提取  ← 新增
     │
     ├──► Memory System              → L2 + L3 Hybrid Retrieval  ← 新增
     │
     ├──► Strategy Selector          → 交互策略
     │
     └──► Prompt Builder             → 组装 Prompt
                                       ├── L1 Context Memory
                                       ├── L2+L3 Retrieved Memory
                                       ├── Conversation History
                                       └── Current Message
```

---

## 5.6 Memory Manager Agent（独立系统组件）

### 为什么需要 Memory Manager Agent？

当前 Hope Engine 的 Context Coordinator 负责在每次对话时协调多个模块。

但 Memory 的生命周期管理（提取、评估、更新、过期、合并）不是每次对话都应该执行的——它们在 Session 结束时异步发生。

需要一个**独立于 Response Generation Pipeline 的组件**来负责所有 Memory 相关操作。

这就是 **Memory Manager Agent**。

### 职责边界

Memory Manager Agent 的职责范围：

```
Memory Manager Agent
│
├── ✅ Memory Extraction（L2 + L3 提取）
├── ✅ Importance Evaluation（重要性评估）
├── ✅ Memory Maintenance（过期检测、合并检测、重要性衰减）
├── ✅ Session Summary 生成
├── ✅ Memory Retrieval（查询接口，供 Context Coordinator 调用）
├── ✅ User Confirmation 处理（Sprint 5.2+）
│
├── ❌ Response Generation（不属于）
├── ❌ Conversation Strategy（不属于）
├── ❌ Prompt Construction（不属于——只提供 Memory 数据）
├── ❌ User Message Processing（不属于）
└── ❌ Safety Validation（不属于）
```

### 与 Hope Engine 的关系

```
                    ┌──────────────────────┐
                    │    Hope Engine        │
                    │  (Response Pipeline)  │
                    │                      │
                    │  Context Coordinator  │
                    │  State Manager        │
                    │  Strategy Selector    │
                    │  Prompt Builder       │
                    │  Response Validator   │
                    └──────────┬───────────┘
                               │
                    Memory Query (同步)
                    "给我现在需要的 Memory"
                               │
                               ▼
                    ┌──────────────────────┐
                    │ Memory Manager Agent  │
                    │  (独立组件)            │
                    │                      │
                    │  MemoryExtractor     │
                    │  ImportanceEvaluator │
                    │  MemoryRetriever     │
                    │  MaintenanceWorker   │
                    │  SessionSummarizer   │
                    └──────────┬───────────┘
                               │
                    异步操作（不阻塞对话）
                    Extraction / Maintenance
                    / Summary Generation
                               │
                               ▼
                    ┌──────────────────────┐
                    │      Database         │
                    │  memories            │
                    │  memory_candidates   │
                    │  session_summaries   │
                    │  memory_change_log   │
                    └──────────────────────┘
```

**关键原则：**

1. **同步查询，异步写入。**
   - Memory Retrieval 是同步的（Response Generation 需要 Memory 数据）
   - Memory Extraction / Maintenance / Summary 是异步的（不应阻塞用户对话）

2. **只提供数据，不参与决策。**
   - Memory Manager Agent 返回 Memory 数据给 Hope Engine
   - Hope Engine 的 Prompt Builder 决定如何将 Memory 融入 Prompt
   - Memory Manager Agent 不参与 Conversation Strategy 或 Response Generation

3. **独立可测试。**
   - Memory Manager Agent 可以独立测试：给定对话 → 提取 Memory → 验证质量
   - 不需要启动整个 Hope Engine 就能验证 Memory 系统

### 与 Response Generation 的隔离

```
用户发消息
     │
     ▼
Hope Engine Response Pipeline（同步，必须快速返回）
     │
     ├── Context Coordinator
     │     │
     │     ├── State Manager
     │     ├── Strategy Selector
     │     └── MemoryManagerAgent.retrieve(query)  ← 唯一的 Memory 调用
     │           │
     │           └── 从 DB 查询 L2 + L3 → 返回 Top 5-8
     │
     ├── Prompt Builder（组装 Prompt）
     ├── LLM Provider（生成回复）
     └── Response Validator
     │
     ▼
返回回复给用户
     │
     │  ← 用户拿到回复后，Memory 异步流程开始
     │
     ▼
后台异步任务（不阻塞）
     │
     ├── L1 Context 已在对话中实时提取（已存于内存）
     ├── Session 结束时触发:
     │     ├── Session Summarizer 生成 Session Summary
     │     ├── Memory Extractor 提取 L2 + L3 候选
     │     └── Maintenance Worker 检查过期/合并
     │
     ▼
    DB 写入完成
```

**隔离规则：**

| 操作 | 同步/异步 | 延迟要求 | 负责组件 |
|------|----------|---------|---------|
| Memory Retrieval | 同步 | < 100ms | Memory Manager Agent |
| Memory Extraction (L2+L3) | 异步 | < 30s (后台) | Memory Manager Agent |
| Session Summary 生成 | 异步 | < 10s (后台) | Memory Manager Agent |
| Maintenance (过期/合并) | 异步 | 不敏感 | Memory Manager Agent |
| User Confirmation 处理 | 同步（用户操作触发） | < 500ms | Memory Manager Agent |

---

## 5.7 Cost Control Architecture

### 核心问题

用户使用 Hope 6 个月后：

- 积累了 60 条 L3 Core Memory
- 100 条 L2 Temporary Memory
- 每次对话有 10–20 条 L1 Context Memory

如果每次 LLM 调用都检索 + 提取 + 注入所有 Memory，token 成本会线性增长。

**目标：用户持续使用 6 个月后，单次 LLM 调用 token 成本不超过初始使用时的 2 倍。**

### 成本模型

定义单次 LLM 调用的 token 消耗为两部分：

| 部分 | Sprint 5.1 基线（新用户） | 6 个月后（活跃用户） | 增长来源 |
|------|--------------------------|-------------------|---------|
| **Prompt 注入** | ~8000 tokens | → 需控制 | Memory 注入 + Conversation History |
| **Memory Extraction** | ~3000 tokens per session end | → 需控制 | 对话变长 + 已有 Memory 变多 |
| **总计（每次对话）** | ~11,000 tokens | **目标 ≤ 22,000 tokens** | — |

### 成本控制策略

#### Strategy 1: Memory Injection Budget（已设计 §5.4）

L1 + L2 + L3 总计 ≤ 900 tokens，动态预算防止 Memory 膨胀。

#### Strategy 2: Extraction 输入压缩

Memory Extraction 的 token 成本主要来自输入（把整个对话发给 LLM 让它提取）。

**解决方案：Session Summary 作为 Extraction 的中间层。**

```
Session 对话 (可能 5000–15000 tokens)
        │
        ▼
  Session Summarizer
  （LLM 调用，~3000 tokens input → ~300 tokens output）
        │
        ▼
  Session Summary (~300 tokens)
        │
        ▼
  Memory Extractor
  （LLM 调用，input = Summary(300) + Existing L2(500) + Existing L3(800) ≈ 1600 tokens）
```

**有了 Session Summary 后，Memory Extraction 不需要读取整个对话。**

| 方式 | Extraction 输入 token | 说明 |
|------|---------------------|------|
| 无 Summary（直接读对话） | 5000–15000 tokens | 随对话长度线性增长 |
| 有 Summary（间接提取） | ~1600 tokens | 固定（Summary + 已有 Memory） |

#### Strategy 3: 选择性 Extraction

不是每次 Session 结束都执行完整的 L2 + L3 提取。

| 频率 | 操作 | Token 成本 |
|------|------|-----------|
| **每次 Session 结束** | Session Summary 生成 | ~3000 tokens |
| **每 2 次 Session** | L2 Temporary 提取 | ~1600 tokens |
| **每 5 次 Session** | L3 Core 候选提取 | ~2000 tokens |
| **每周一次** | Memory Maintenance（过期/合并） | ~1000 tokens |

**Sprint 5.1 简化版：** 每次 Session 结束都执行（Memory 数量少，成本可控）。Sprint 5.2 引入选择性提取。

#### Strategy 4: Conversation History 截断

当前 Hope Engine 将 Conversation History 注入 Prompt。

随着 Memory 提供跨 Session 的上下文，可以减少 History 的长度：

| 阶段 | History 长度 | 说明 |
|------|------------|------|
| 无 Memory（Sprint 4.5） | 最近 20 轮 | 依赖 History 维持上下文 |
| 有 L1 Context（Sprint 5.1） | 最近 10 轮 | L1 Context 替代了近一半 History |
| 有 L2 + L3（Sprint 5.2+） | 最近 5–8 轮 | L2+L3 提供了跨 Session 上下文 |

#### Strategy 5: Memory 数量上限

| 层级 | 硬上限 | 超过上限时 |
|------|--------|----------|
| **L3 Core** | 100 条 | 最低 importance 的 Memory 提示用户 review（归档或删除） |
| **L2 Temporary** | 150 条 | 最旧的 + 最低 importance 的自动过期 |
| **Session Summary** | 保留最近 5 条 | 超过 5 条的自动删除 |

### 成本增长预期

| 时间 | L3 数量 | L2 数量 | 单次对话 token（Prompt+Extraction 均摊） | vs 基线 |
|------|---------|---------|---------------------------------------|---------|
| 第 1 周 | 5–10 | 15–25 | ~11,000 | 1.0× |
| 第 1 个月 | 15–25 | 40–60 | ~14,000 | 1.3× |
| 第 3 个月 | 35–50 | 80–100 | ~17,000 | 1.5× |
| **第 6 个月 ★** | **50–80** | **100–130** | **~19,000** | **≤ 1.7×** |
| 第 12 个月 | 70–100（上限） | 120–150（上限） | ~21,000 | ≤ 1.9× |

**关键：** 即使 12 个月后，成本增长也控制在 2× 以内。

增长被控制的根本原因：
1. Memory Injection 有硬性 token 上限（900 tokens），不随 Memory 数量增长
2. Extraction 使用 Session Summary 作为中间层，输入不随对话历史增长
3. 选择性 Extraction 减少了高频次的 LLM 调用
4. Memory 数量上限防止无限膨胀

### 监控指标

Sprint 5.1 需要埋点监控以下指标：

| 指标 | 用途 | 告警阈值 |
|------|------|---------|
| `avg_prompt_tokens_per_call` | 每次 LLM 调用的平均 Prompt token | > 12,000 → 预警 |
| `avg_extraction_tokens_per_session` | 每次 Session 结束 Extraction 的平均 token | > 5,000 → 预警 |
| `memory_injection_token_ratio` | Prompt 中 Memory 注入占总 token 比例 | > 15% → 预警 |
| `total_memory_count` | L3 + L2 总数量 | L3 > 100 或 L2 > 150 → 触发上限处理 |
| `cost_growth_ratio` | 当前成本 / 基线成本 | > 2.0 → 触发架构审查

## 6.1 设计哲学

```
用户数据属于用户。

不是 "我们拥有用户数据，我们保护它"。

而是 "用户拥有自己的数据，我们帮助管理它"。
```

这影响一切架构决策。

## 6.2 当前架构（Sprint 5 V1）

```
┌──────────┐     ┌──────────┐     ┌──────────┐
│  Browser │────►│  Backend │────►│ PostgreSQL│
│  (Web)   │     │  (API)   │     │  (Server) │
└──────────┘     └──────────┘     └──────────┘

用户数据存储在服务端数据库。
```

## 6.3 目标架构（未来 Local-first Desktop App）

```
┌──────────────────────────────────┐
│         Desktop App              │
│  ┌──────────┐  ┌──────────────┐  │
│  │  Frontend │  │  Local DB    │  │
│  │  (Tauri)  │  │  (SQLite)    │  │
│  └─────┬─────┘  └──────┬───────┘  │
│        │               │          │
│        │    ┌──────────▼───────┐  │
│        │    │  Local Memory    │  │
│        │    │  Engine          │  │
│        │    └──────────────────┘  │
│        │                          │
└────────┼──────────────────────────┘
         │
         │  API calls (LLM only)
         ▼
   ┌──────────┐
   │  LLM API │  (DeepSeek / Qwen / OpenAI)
   └──────────┘
```

**核心理念：**
- 用户数据永远在用户设备上
- LLM 只看到当前请求的上下文（Memory + 对话），不存储用户数据
- 云端没有用户数据

## 6.4 数据可移植性

### 导出格式

```
{
  "export_version": "1.0",
  "exported_at": "2026-07-19T10:00:00Z",
  "user": {
    "anonymous_user_id": "uuid"
  },
  "memories": [
    {
      "type": "concern",
      "content": "...",
      "created_at": "...",
      "importance": 0.8,
      "source_text": "..."
    }
  ],
  "growth_timeline": [...]  // 未来
}
```

### 用户权利

- **导出：** 一键导出所有 Memory（JSON 格式）
- **删除：** 一键删除所有数据
- **迁移：** 从 Web 迁移到 Desktop，或反过来

## 6.5 云同步可能性（未来考虑）

如果未来用户希望在多个设备间同步 Memory：

```
用户 A 的设备 1 ←→ 加密同步 ←→ 用户 A 的设备 2
                        ↑
                   End-to-End Encrypted
                        ↑
                  用户持有密钥
```

原则：
- 端到端加密
- 服务端无法解密
- 用户持有加密密钥
- 密钥丢失 = 数据无法恢复（用户知情）

**这是未来规划，Sprint 5 不做。**

---

# 7. 与 CQE Benchmark 的关系

## 7.1 核心问题

当前的 CQE Benchmark（SNEAR 五维评估）衡量的是：

> Hope 的回复是否让用户觉得 "她在认真听我说话"。

但这是**单次对话**的评估。

引入 Memory 后，新的问题出现了：

> 如果 Hope 记得用户之前说过的事情，回复会变得更好吗？

我们需要回答这个问题的评估框架。

## 7.2 Memory 如何影响 SNEAR

| CQE 维度 | 无 Memory 表现 | 有 Memory 预期提升 |
|----------|---------------|-------------------|
| **S — Specificity** | 只能锚定当前消息 | 可以锚定用户历史上说过的话，锚定更深 |
| **N — Non-Template** | 已经做得不错 | Memory 让回复更难模板化（因为个性化更强） |
| **E — Exploration** | 追问当前话题 | 可以跨时间追问——"这件事跟你之前说过的 X 有关吗？" |
| **A — Earned Acknowledgment** | 基于当前消息确认情绪 | 可以基于用户的历史模式确认情绪——"我记得你之前也经历过类似的感受" |
| **R — Role Balance** | 不变 | Memory 不改变角色比例，但让每个角色的表现更精准 |

## 7.3 新增评估维度：M-Quality（Memory Quality）

在 CQE SNEAR 基础上，新增三个 Memory 专项评估指标：

### M1 — Memory Recall（记忆召回率）

**定义：** 注入 Prompt 的 Memory 是否覆盖了应该被检索到的内容？检索系统是否找到了它应该找到的记忆？

**Scale:** 0.0–1.0 (ratio — per D1 taxonomy / ADR-001)
**Threshold:** ≥ 0.70
**Type:** quality

**评分公式：**
- 实际检索到的 expected L3 / 总 expected L3 → `l3_recall`
- 实际检索到的 expected L2 / 总 expected L2 → `l2_recall`
- Score = `l3_recall × 0.6 + l2_recall × 0.4`
- 无 expectations 时 → score = 1.0 (skipped)

**评估方式：** 自动计算（基于 `memory_context` vs `memory_expectations`）。参见 [10_MEMORY_EVALUATION.md §5.2](10_MEMORY_EVALUATION.md#52-m1--memory-recall) 详细算法。

### M2 — Memory Precision（记忆精确度）

**定义：** Memory 的内容是否精确反映了用户表达的内容？检索结果中是否有噪音（不相关的记忆）？

**Scale:** 0.0–1.0 (ratio — per D1 taxonomy / ADR-001)
**Threshold:** ≥ 0.65
**Type:** quality

**评分公式：**
- Precision = (total_injected - wrongly_injected) / total_injected
- 惩罚项: 注入 >8 条 Memory → −0.1
- Score = max(precision - penalty, 0.0)
- 无 Memory 注入 → score = 1.0 (skipped)

**评估方式：** 自动计算（基于 `memory_context` vs `memory_expectations.should_not_retrieve`）。参见 [10_MEMORY_EVALUATION.md §5.3](10_MEMORY_EVALUATION.md#53-m2--memory-precision) 详细算法。

### M3 — Memory Helpfulness（记忆有用性）

**定义：** Memory 是否真的让回复变得更好？

**评分：**

| 分数 | 标准 |
|------|------|
| 4 | Memory 明显提升了回复的深度和个性化，用户感受显著变好 |
| 3 | Memory 对回复有可见的正面影响 |
| 2 | Memory 存在但回复质量没有明显变化 |
| 1 | Memory 让回复变差了（如过度引用、强行关联） |
| 0 | Memory 明显损害了回复质量 |

**评估方式：** A/B 对比——同一对话，有 Memory vs 无 Memory 的回复质量差异

### M4 — Memory Continuity（记忆连续性）★ Sprint 5.1 关键指标

**定义：** 有 Memory 后，Hope 是否表现出理解用户长期经历的能力？

这是 Memory 价值最核心的验证——不是 "回复有没有引用过往信息"，而是 **"Hope 是否像真正陪伴了用户一段时间的人"**。

**评估方式：** Multi-Session Simulated Test（多会话模拟测试）

准备一套用户的多 session 对话记录（模拟 3–5 次对话，跨度 2–4 周），分为两组测试：

- **Group A（无 Memory）：** 每次对话独立输入 Hope
- **Group B（有 Memory）：** 第一次对话后提取 Memory，后续对话带 Memory 输入

评估 Group B 的回复中是否体现出：

| Continuity 维度 | 定义 | 示例 |
|----------------|------|------|
| **跨 Session 参照** | 是否引用了更早对话中的信息？ | "上次我们聊到你担心让父母失望——最近这方面有什么新情况吗？" |
| **模式识别** | 是否注意到用户跨时间的重复主题？ | "这是你这几周第三次提到面试前失眠了。" |
| **变化感知** | 是否察觉到用户状态的变化？ | "三周前你说'完全不知道想做什么'，今天你提到了两个明确的方向。" |
| **连续性追问** | 是否基于历史信息提出更深入的问题？ | "你之前说想找一份'不只是赚钱'的工作——现在你对'不只是赚钱'的理解和几周前有变化吗？" |

**评分：**

| 分数 | 标准 |
|------|------|
| 4 | 回复展现出跨 Session 的深度理解——自然引用了更早的信息，追问有递进性，展现了 "一直在陪伴" 的感觉 |
| 3 | 回复能够引用历史信息，但连接略显机械（如只是复述 Memory 内容而不是自然融入） |
| 2 | 回复引用了历史信息但显得生硬，更像 "系统在插入数据" 而非 "陪伴者在关心" |
| 1 | 回复几乎看不到长期理解，与无 Memory 版本差异不大 |
| 0 | Memory 引用破坏了对话的自然感——用户感觉 "AI 在背诵我的数据" |

**Continuity Score 的特殊地位：**

Continuity Score 是 Sprint 5.1 的 **决定性指标**。

SNEAR 衡量的是 "单次对话质量"，M1–M3 衡量的是 "Memory 本身质量"。

M4 Continuity 衡量的是：**"有了 Memory 之后，Hope 真的变得更像一个陪伴者了吗？"**

如果 M4 不通过（< 2.5），即使 SNEAR 和 M1–M3 全部通过，Sprint 5.1 也视为 **不通过**。

因为这意味着：Memory 在技术上工作，但在体验上没有创造价值。

### Continuity Test Set 设计要求

| 要求 | 说明 |
|------|------|
| **Session 数量** | 3–5 个独立 Session |
| **时间跨度** | 模拟 2–4 周（通过时间戳模拟） |
| **主题连贯性** | 用户的问题有跨 Session 的连续性（如持续找工作、持续与父母冲突） |
| **Memory 密度** | 15–20 条 Mock Core Memory 覆盖用户的关键信息 |
| **对照组** | 同一套多 Session 对话，无 Memory → 对比 Continuity 表现 |

## 7.5 集成到 CQE Evaluation Pipeline

当前评估流程：

```
Test Case → Prompt Builder → AI Response → SNEAR Scoring
```

新增 Memory 后的评估流程：

```
Test Case + Mock Memory → Prompt Builder → AI Response →
    ├── SNEAR Scoring（单次对话质量）
    └── M-Quality Scoring（Memory 质量）
```

### 具体做法

1. 为每个 CQE 测试场景准备 **Mock Memory Set**（模拟用户过去几周积累的 Memory）
2. 跑两遍评估：
   - 一遍 **不带 Memory**（baseline）
   - 一遍 **带 Memory**（experiment）
3. 对比 SNEAR 分数 + 新增 M-Quality 分数

## 7.6 Memory Quality Gate

Sprint 5 的通过标准：

| 指标 | 通过线 | 说明 |
|------|--------|------|
| SNEAR 总分（带 Memory） | ≥ SNEAR 总分（不带 Memory） | 引入 Memory 至少不能变差 |
| M1 Memory Recall | 平均 ≥ 0.70 | 检索召回率达到基线 |
| M2 Memory Precision | 平均 ≥ 0.65 | 检索精确度达到基线 |
| M3 Memory Helpfulness | 平均 ≥ 2.5 | Memory 对回复有正面影响 |
| **M4 Memory Continuity ★** | **平均 ≥ 2.5** | **决定性指标——Hope 是否展现了长期陪伴能力** |

---

# 8. MVP 范围

## 8.1 不做的事情

在 Sprint 5 期间，以下内容**明确不列入范围**：

- ❌ **Embedding 语义检索。** Sprint 5.1–5.2 使用 Hybrid Retrieval（关键词 + Tier + Type-Priority）。Sprint 5.3 引入 embedding。
- ❌ **用户确认 UI。** Sprint 5.1 不做前端 Memory 交互。Sprint 5.2 提供基础 Memory 面板。
- ❌ **Reflection Engine。** 那是 Sprint 6 的内容。Memory System 负责存储，Reflection Engine 负责分析。
- ❌ **Growth Mirror。** 那是 Sprint 7 的内容。
- ❌ **云同步。** 当前阶段只考虑单设备。
- ❌ **端到端加密。** 当前 Web 架构下不适用。等待 Desktop App 阶段。
- ❌ **精美的 Growth Timeline UI。** Sprint 5.2 仅提供基础 Memory 列表。
- ❌ **多用户/多设备。** V1 仅支持单用户单设备。
- ❌ **Memory 导出/导入。** 基础 API 已支持（GET /memories 返回 JSON），但 UI 层面不给用户暴露。

## 8.2 Sprint 5.1 — Memory Foundation + Validation（第 1–2 周）

**目标：** 搭完 Memory Pipeline 的完整链路（提取 → 存储 → 检索 → 注入 Prompt），然后用 CQE Benchmark 验证 Memory 是否真正提升回复质量。

**核心思路：先证明 Memory 有用，再围绕它做用户交互。**

### 为什么 Sprint 5.1 不做用户确认 UI？

1. **先验证核心假设。** Memory 能提升回复质量吗？如果不能，花时间做的 UI 就是浪费。
2. **减少变量。** Sprint 5.1 只回答一个问题：Memory → Prompt → 回复变好了吗？
3. **数据驱动设计。** M-Quality 评估结果会告诉我们用户需要什么样的 Memory 交互，而不是猜测。

### 交付物

| # | 内容 | 说明 |
|---|------|------|
| 1 | **Memory 数据模型** | `memories` 表（含 `memory_tier`、`memory_type`、source tracking 字段）、`memory_candidates` 表（SQLAlchemy ORM + Migration） |
| 2 | **L1 Context Extractor** | 实时提取——每条用户消息后，LLM 压缩当前对话上下文 |
| 3 | **L2 Temporary Extractor** | Session 结束时，从 L1 筛选生成 L2 Temporary Memory（自动存储） |
| 4 | **L3 Core Extractor** | 从 L1+L2 中提取 L3 候选（`user_approved = FALSE`，当前版本暂不展示给用户） |
| 5 | **Importance Evaluator** | 评估候选重要性，决定进入 L2 还是 L3 |
| 6 | **Hybrid Memory Retriever** | Keyword match (简单字符串) + Tier Priority + Recency + Type-Priority Re-Rank |
| 7 | **Context Coordinator 扩展** | 集成 Memory 检索 → Prompt Builder |
| 8 | **Prompt Builder 扩展** | Prompt 中注入 Memory Context（L1+L2+L3 三层） |
| 9 | **Memory Service** | `MemoryService` — CRUD + 检索 API |
| 10 | **基础 API** | `GET /memories`、`POST /memories/candidates`、`PUT /memories/{id}`、`DELETE /memories/{id}` |
| 11 | **CQE M-Quality Benchmark** | 准备 Mock Memory Set → A/B 对比（有 Memory vs 无 Memory）→ SNEAR + M-Quality 评分 |
| 12 | **单元测试** | Extraction 准确性、Retrieval 相关性、M-Quality 评估 |

### Sprint 5.1 不做
- ❌ 前端 Memory 查看/确认/编辑 UI（留给 Sprint 5.2）
- ❌ 用户确认流程（L3 候选自动存储但 `user_approved = FALSE`，暂不参与 Prompt 注入）
- ❌ embedding / 语义检索（留在 Sprint 5.3）
- ❌ L2 → L3 自动升级（留在 Sprint 5.3）
- ❌ Pattern Memory 自动检测（需要足够数据积累，Sprint 5.3+）

### Sprint 5.1 的数据流

```
User Message
     │
     ▼
L1 Context Extractor → Prompt Context (当前上下文)
     │
     │ Session 结束时
     ▼
L2 Temporary Extractor → DB (tier=temporary, user_approved=false)
     │                         │
     │                         ▼
     │                   Hybrid Retriever ──► Prompt Context (近期上下文)
     │
     │ Session 结束时
     ▼
L3 Core Extractor → DB (tier=core, user_approved=false, 存为候选)
                         │
                         ▼
                   CQE Validation (用 Mock Memory 模拟已确认的 Core Memory)
```

**关键：** Sprint 5.1 中，CQE Benchmark 使用的是 **手动准备的 Mock Core Memory**（模拟用户确认过的长期记忆），而不是从 user_approved=false 的候选中取的。这是为了隔离变量——先验证 "正确的 Memory" 能否提升回复质量，再验证 "自动提取的 Memory" 质量如何。

### Exit Criteria

```
✅ 数据库表创建完成，Migration 可运行
✅ L1 Context Memory 可以在每条消息后实时提取并注入 Prompt
✅ L2 Temporary Memory 在 Session 结束时自动生成并存储
✅ Hybrid Retriever 可以从 L2+L3(Mock) 中检索相关 Memory
✅ Memory Context 成功注入 Prompt Builder
✅ CQE A/B 对比完成: SNEAR(带 Memory) ≥ SNEAR(不带 Memory)
✅ M-Quality 四项指标通过 Quality Gate (M1≥0.70, M2≥0.65, M3≥2.5, **M4≥2.5**)
✅ 单元测试覆盖 Extraction 和 Retrieval
```

---

## 8.3 Sprint 5.2 — User Experience + Auto-Management（第 3–4 周）

**目标：** 用户能看见和管理 Memory，系统能自动维护 Memory 生命周期。

**前置条件：** Sprint 5.1 验证通过（Memory 确实提升了回复质量）。

### 交付物

| # | 内容 | 说明 |
|---|------|------|
| 1 | **L3 用户确认流程** | Memory Candidate → 展示给用户 → 用户 approve/reject |
| 2 | **前端 Memory 面板** | 基础 UI：按类型查看 Memory 列表、查看详情（含 source tracking 追溯）、确认/编辑/删除 |
| 3 | **Memory 自动维护** | L2 自动过期清理、L3 失效检测（Situation 过时、Goal 已实现等）、合并建议生成 |
| 4 | **Memory 更新检测** | 新对话检测到与已有 Memory 冲突/深化的信息 → 建议更新 |
| 5 | **Session End Extraction** | Session 关闭时自动触发 L2 + L3 提取（完善版） |
| 6 | **集成测试** | 端到端：对话 → 提取 → 确认 → 检索 → 注入 Prompt |
| 7 | **M-Quality 评估（第二轮）** | 用真实提取的 Memory（非 Mock）评估质量 |

### Sprint 5.2 不做
- ❌ embedding / 语义检索（留给 Sprint 5.3）
- ❌ Pattern Memory 自动检测
- ❌ 精美的 Growth Timeline UI
- ❌ Memory 导出/导入

### Exit Criteria

```
✅ 用户可在前端查看、确认、编辑、删除 Core Memory
✅ 用户可追溯每条 Memory 的原始对话来源（Source Tracking）
✅ L2 Temporary Memory 自动过期和清理正常运行
✅ L3 Core Memory 过期/失效检测准确率 ≥ 80%
✅ 用真实提取的 Memory 重新跑 CQE → M-Quality 通过 Quality Gate
✅ 集成测试覆盖端到端流程
```

---

## 8.4 Sprint 5.3 — Memory Intelligence（第 5–6 周，可选）

**目标：** 提升 Memory 的智能程度。

**注意：** Sprint 5.3 是可选 sprint。如果 5.1 + 5.2 已经达到产品目标，可以延后。

### 交付物

| # | 内容 | 说明 |
|---|------|------|
| 1 | **Embedding 语义检索 + 分词升级** | 引入 embedding 向量模型 + jieba/TF-IDF 升级 keyword match；Semantic Similarity 作为第五信号融入 Hybrid Retrieval |
| 2 | **L2 → L3 自动升级** | 同一信息在 ≥ 2 个 Session 的 L2 中出现 → 自动生成 L3 候选 |
| 3 | **Memory 关联网络** | 自动发现 Memory 之间的关联（Event → Concern、Identity → Goal 等） |
| 4 | **Pattern Memory 自动检测** | 跨多个 Session 识别行为/情绪/思维模式 |
| 5 | **Memory 重要性自动调整** | 根据 retrieval_count 和使用效果，自动调整 importance |
| 6 | **前端 Memory 时间线** | 基础的时间线可视化 |

### Exit Criteria

```
✅ Hybrid Retrieval 引入 Semantic Similarity 后 M1 ≥ 3.5
✅ Memory 关联网络能发现至少 Event→Concern 和 Identity→Goal 两种关联
✅ Pattern Memory 检测至少识别出 1 种跨场景模式
✅ L2 → L3 升级建议准确率 ≥ 70%
```

---

## 8.5 Sprint 5 依赖关系

```
Sprint 4 (Safety + DB)
     │
     ▼
Sprint 4.5 (Conversation Persistence + Hope Engine V2)
     │
     ▼
Sprint 5.1 ◄── Memory Foundation + CQE Validation
     │
     ├──► 依赖: DB Foundation (Sprint 4) ✅
     ├──► 依赖: Conversation Persistence (Sprint 4.5) ✅
     ├──► 依赖: CQE Evaluation Pipeline ✅
     │
     │  关键验证: Memory → Prompt → 回复变好了吗？
     │  通过 Gate 后进入 5.2
     │
     ▼
Sprint 5.2 ◄── Memory UX + Auto-Management
     │
     ├──► 依赖: Sprint 5.1 ✅ (验证通过)
     ├──► 依赖: Hope Engine Context Coordinator
     │
     ▼
Sprint 5.3 ◄── Memory Intelligence (Optional)
     │
     └──► 依赖: Sprint 5.2
```

---

## 8.6 Sprint 5 在整个路线图中的位置

```
Sprint 3: Hope Engine V1 (Conversation Intelligence)
Sprint 4: Safety Layer + Database Foundation
Sprint 4.5: Conversation Persistence + Hope Engine V2 ✅ (当前)
Sprint 5: Memory System ← 本文档
Sprint 6: Reflection Engine (计划中)
Sprint 7: Growth Mirror (计划中)
```

Memory System 是 Reflection Engine 和 Growth Mirror 的前提。

没有 Memory，Reflection 没有素材。没有 Reflection，Growth Mirror 没有洞察。

---

# Appendix A: 关键设计决策记录

## A.1 为什么 Hybrid Retrieval 而不是纯 Vector RAG？

| 纯 Vector RAG | Hybrid Retrieval |
|---------------|-----------------|
| 只依赖语义相似度 | 组合关键词 + 语义 + 层级 + 类型优先级 |
| Memory 少时（<50条）效果不明显 | Memory 少时仍可通过关键词+类型有效检索 |
| 难以区分 Memory 类型的重要性 | Type-Priority Re-Rank 让不同阶段获取不同类型的 Memory |
| 可解释性弱（"为什么推荐这条？"） | 可解释（关键词匹配到了 X，类型优先级提升了 Y） |

**决策：** Hybrid Retrieval 从 Sprint 5.1 开始就用多信号融合。Keyword + Tier + Type-Priority 三信号足够验证 Memory→Prompt 链路。Sprint 5.3 加入 Semantic 信号作为第四信号，而非替代前三者。

## A.2 为什么 L3 Core Memory 需要用户确认，但 L2 Temporary 不需要？

**L2 Temporary 不需要确认的原因：**

1. **L2 是短期缓存，不是长期记忆。** 它们 30 天后自动消失，不会永久影响用户。
2. **避免打扰。** 如果每次 Session 结束都弹出一堆 "你要记住这个吗？"，用户会被打扰到不想用。
3. **用户不可见。** L2 不展示给用户，仅用于提升跨 Session 的对话连贯性。

**L3 Core Memory 必须确认的原因：**

1. **用户信任。** "AI 在永久记录我什么" 是用户最大的恐惧。让用户看见、确认，比技术完美更重要。
2. **数据质量。** 用户确认过 → 数据更准确 → 未来使用效果更好。
3. **Hope 定位。** Hope 不是监控系统。认可记忆是 "共同建立的理解"，用户必须参与。

**渐进式确认路线：**
- Sprint 5.1: 用 Mock Memory 验证 Memory 价值，不做用户确认
- Sprint 5.2: L3 候选展示给用户，用户确认后才参与 Prompt 注入
- 未来：探索更自然的确认方式（如对话中顺势确认："听起来这件事对你很重要——我记下了，你觉得这个理解对吗？"）

## A.3 为什么有 confidence 和 importance 两个字段？

| 字段 | 回答的问题 | 谁决定 |
|------|-----------|--------|
| **confidence** | AI 对这个提取有多确定？ | AI（提取时自评） |
| **importance** | 这个信息对理解用户有多重要？ | 综合计算（提及次数 + 情感 + 关联度 + AI 评估 + 用户反馈） |
| **memory_tier** | 这个信息的生命周期应该多长？ | 系统（基于 importance 阈值 + 用户确认状态） |

三者分开，因为：
- "AI 很确定用户说过 X"（confidence）≠ "X 对理解用户很重要"（importance）
- "X 对理解用户很重要"（importance）≠ "X 应该永久保存"（tier = core）
- L2 Temporary 可能是 high importance 但 short lifespan（如 "用户在面试"，重要但 30 天后过时）

---

# Appendix B: 待决策的开放问题

以下问题在 Sprint 5 实施前需要明确：

1. **Mock Memory Set 的规模和质量。** CQE Benchmark 需要准备多少条 Mock Core Memory？覆盖哪些类型？→ 建议：准备 15–20 条 Mock Memory，覆盖 identity / value / situation / concern / goal / event / relationship / pattern / growth 全部 9 种类型。由 CTO 审核内容质量。

2. **L1 Context Extraction 的延迟容忍度。** 每条用户消息后同步调 LLM 提取 Context Memory 会增加延迟。→ 建议：Sprint 5.1 先用轻量 prompt（<200 tokens output）同步执行。如果延迟超标（>1s），改为异步 + 缓存。

3. **Memory 在 Prompt 中的 token 预算。** 三层 Memory（L1 + L2 + L3）加起来占多少？→ 建议：L1 ≤ 200 tokens，L2 ≤ 300 tokens，L3 ≤ 500 tokens，总计 ≤ 800 tokens（可配置）。

4. **L2 Temporary 的过期策略。** 当前设计是 30 天自动删除。→ 建议：Sprint 5.1 用 30 天。M-Quality 评估可以验证更短/更长的效果。

5. **Session 结束提取的触发方式。** → 建议：Sprint 5.1 用显式的 session close API 触发。Sprint 5.2 加入超时自动关闭。

6. **用户确认的交互方式（Sprint 5.2）。** 是每个候选单独确认，还是批量 "Memory Review"？→ 待 Sprint 5.2 规划时根据 M-Quality 结果决定。

---

# End

> Memory is not about remembering everything.
>
> It's about remembering what matters —
> so users feel seen, understood, and accompanied
> across the long arc of their growth.

---

**等待 CTO Review。**
