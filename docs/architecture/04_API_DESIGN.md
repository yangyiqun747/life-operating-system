# API Design

## Project Hope V1

## Connecting Conversation, Reflection and Growth

---

# 1. API Philosophy

Project Hope API 设计原则：

## Simple First

V1 不追求大量接口。

---

## Clear Responsibility

每个 API 只负责一个核心能力。

---

## Future Expandable

未来支持：

* Mobile App。
* More AI Models。
* More User Features。

---

# 2. API Architecture

整体：

```text
Frontend

↓

API Gateway

↓

Backend Services

↓

AI Layer

↓

Database
```

---

# 3. API Base Structure

推荐：

REST API。

---

基础：

```text
/api/v1/
```

---

结构：

```text
/api/v1

├── auth

├── conversation

├── reflection

├── growth

├── memory

└── feedback
```

---

# 4. Conversation API

## POST /conversation/start

作用：

创建一次新的交流。

---

Request:

```json
{
 "entry_type": "confusion"
}
```

---

entry_type:

```text
confusion

reflection

self_discovery

open_chat
```

---

Response:

```json
{
 "session_id": "xxx",
 "message": "欢迎来到 Project Hope..."
}
```

---

# 5. Chat API

## POST /conversation/message

核心接口。

---

作用：

发送用户消息。

---

Request:

```json
{
 "session_id": "xxx",
 "message": "我最近不知道未来怎么办"
}
```

---

Backend:

执行：

```text
Receive Message

↓

Load Context

↓

Retrieve Memory

↓

Hope Core Agent

↓

LLM

↓

Save Conversation

↓

Return Response
```

---

Response:

```json
{
 "reply": "...",
 "mode": "reflection"
}
```

---

# 6. Reflection API

## POST /reflection/generate

作用：

生成反思内容。

---

Request:

```json
{
 "session_id":"xxx"
}
```

---

Response:

```json
{
 "reflection":
 "我注意到..."
}
```

---

# 7. Growth Mirror API

## POST /growth/generate

作用：

生成成长镜像。

---

Request:

```json
{
"user_id":"xxx",
"session_id":"xxx"
}
```

---

Response:

```json
{
"letter":"...",
"map":"..."
}
```

---

# 8. Memory API

## POST /memory/candidate

AI 提出记忆候选。

---

Request:

```json
{
"content":"重要经历",
"type":"life_event"
}
```

---

Response:

```json
{
"need_confirmation":true
}
```

---

# Memory Approval

## POST /memory/approve

用户确认保存。

---

Request:

```json
{
"memory_id":"xxx",
"approved":true
}
```

---

保存：

用户同意后的 Memory。

---

# 9. Feedback API

## POST /feedback

用于 Demo 数据收集。

---

Request:

```json
{
"rating":5,
"comment":"感觉被理解了"
}
```

---

保存：

用户体验反馈。

---

# 10. User API

## GET /user/profile

获取用户信息。

---

## GET /user/growth

获取成长空间。

---

返回：

* Growth Mirror。
* Reflection。
* Memory。

---

# 11. Error Handling

统一格式：

```json
{
"success":false,
"error":{
 "code":"xxx",
 "message":"xxx"
}
}
```

---

# 12. Authentication Strategy

V1:

支持：

Anonymous User。

---

请求携带：

```text
guest_token
```

---

未来：

升级：

User Account。

---

# 13. API Security

必须：

* Rate Limit。
* Token 控制。
* 用户数据隔离。

---

特别：

AI API 调用。

防止：

恶意消耗。

---

# 14. AI Service Internal API

内部：

```text
Agent Service

↓

LLM Adapter

↓

Provider
```

---

例如：

```python
generate_response()

generate_reflection()

generate_growth_mirror()

extract_memory()
```

---

# 15. Future Extension

未来支持：

## Mobile App

复用 API。

---

## Multi Model

切换：

* DeepSeek。
* Qwen。
* OpenAI。

---

## Personal Growth OS

扩展：

更多人生模块。

---

# Final API Principle

Project Hope API:

> Simple enough for a student founder to build, powerful enough to grow into a long-term product.

中文：

> 简单到学生创业者可以实现，同时拥有成长为长期产品的能力。
