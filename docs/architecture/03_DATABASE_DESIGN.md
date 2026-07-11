# Database Design

## Project Hope V1

## Store Stories, Not Just Data

---

# 1. Database Philosophy

Project Hope 的数据库不是普通用户数据存储系统。

它保存的是：

用户成长过程中的重要信息。

---

核心原则：

## Privacy First

用户拥有自己的数据。

---

## Meaning Over Quantity

保存意义。

不是保存全部。

---

## User Control

用户可以：

* 查看。
* 修改。
* 删除。

---

# 2. Database Choice

V1:

PostgreSQL。

---

推荐：

Supabase PostgreSQL。

---

原因：

* 免费额度。
* 快速开发。
* 支持未来扩展。

---

# 3. Core Data Model

整体：

```text
User

|

├── Conversations

|

├── Memories

|

├── Reflections

|

├── Growth Mirrors

|

└── Feedback
```

---

# 4. User Table

## users

保存用户基础信息。

---

字段：

```text
id

email(optional)

nickname

created_at

last_active_at
```

---

注意：

V1 支持匿名用户。

---

# 5. Conversation Table

## conversations

保存对话记录。

---

用途：

支持：

* 当前交流。
* 生成 Reflection。
* 生成 Growth Mirror。

---

字段：

```text
id

user_id

session_id

message_role

message_content

created_at
```

---

role:

```text
user

assistant
```

---

# 6. Memory Table

## memories

核心表。

---

保存：

Meaningful Memory。

---

字段：

```text
id

user_id

memory_type

content

importance

created_at

approved_by_user
```

---

memory_type:

例如：

```text
life_event

value

pattern

goal

growth_change
```

---

# 7. Memory Consent Flow

Memory 创建：

必须经过用户确认。

---

流程：

```text
Conversation

↓

Memory Candidate

↓

User Approval

↓

Memory Storage
```

---

字段：

```text
approved_by_user
```

必须存在。

---

# 8. Reflection Table

## reflections

保存 AI 反思内容。

---

字段：

```text
id

user_id

content

source_conversation

created_at
```

---

用途：

帮助用户查看：

过去的理解变化。

---

# 9. Growth Mirror Table

## growth_mirrors

核心价值输出。

---

保存：

Growth Letter。

Growth Map。

---

字段：

```text
id

user_id

letter_content

map_content

created_at

version
```

---

支持：

未来：

版本变化。

---

# 10. Feedback Table

## feedback

用于 Demo 验证。

---

字段：

```text
id

user_id

rating

comment

created_at
```

---

用途：

收集：

真实用户反馈。

---

# 11. Future Expansion

未来增加：

## Vector Memory

用于：

语义检索。

---

例如：

用户多年后问：

"为什么我一直害怕失败？"

AI 可以寻找：

过去相关经历。

---

# 12. Data Privacy

必须支持：

用户：

删除账号。

删除 Memory。

导出数据。

---

# Final Database Principle

Project Hope 数据库不是：

用户行为数据库。

而是：

用户成长档案。

---

> We store memories to help people understand themselves, not to understand people for our own purpose.

中文：

> 我们保存记忆，是为了帮助人理解自己，而不是为了利用用户理解用户。
