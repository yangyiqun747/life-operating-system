# System Overview

## Project Hope V1 Technical Architecture

## Build Simple Now, Grow Smart Later

---

# 1. Purpose

本文档定义 Project Hope V1 的整体技术架构。

目标：

建立一个简单、可靠、可扩展的 AI 陪伴系统。

---

Project Hope 不追求：

最复杂的 AI 架构。

而追求：

最快验证用户价值。

---

# 2. Architecture Principle

## Build Simple Now, Grow Smart Later

V1:

保持简单。

未来：

支持扩展。

---

核心原则：

## User Value First

技术服务用户价值。

---

## Privacy By Design

用户成长数据必须受到保护。

---

## Own The Core

掌握：

* AI 逻辑。
* Memory 系统。
* 用户理解模型。

---

# 3. High Level Architecture

```text
User

↓

Frontend Layer

↓

Backend API Layer

↓

Hope Core Agent

↓

AI Capability Modules

↓

LLM Provider

↓

Database
```

---

# 4. Frontend Layer

## Responsibility

负责用户体验。

包括：

* 聊天界面。
* Growth Mirror。
* Personal Space。
* 用户设置。

---

V1:

Web First。

未来：

扩展 Mobile App。

---

原则：

API First。

---

# 5. Backend Layer

## Responsibility

系统核心。

负责：

* 用户管理。
* 对话管理。
* AI 调度。
* Memory。
* 数据安全。

---

推荐：

FastAPI。

---

结构：

```text
backend/

api/

agent/

memory/

database/

services/

config/
```

---

# 6. Hope Core Agent

## One Soul, Multiple Capabilities

Project Hope 使用：

Hybrid AI Architecture。

---

结构：

```text
User

↓

Hope Core Agent

↓

Memory Module

Reflection Module

Growth Mirror Module

↓

LLM
```

---

Core Agent 负责：

* 理解上下文。
* 判断用户状态。
* 选择能力模块。
* 保持 AI 人格。

---

# 7. LLM Provider Strategy

## Provider Abstraction Layer

Project Hope 不绑定单一模型。

---

结构：

```text
Hope AI

↓

LLM Adapter

↓

Qwen

DeepSeek

OpenAI

Other Models
```

---

目标：

未来可以：

* 替换模型。
* 比较效果。
* 优化成本。

---

# 8. API Cost Strategy

采用：

Hybrid Model。

---

## Early Stage

平台提供 API。

降低用户进入门槛。

---

## Public Beta

限制免费额度。

控制成本。

---

## Long Term

支持：

Free:

基础体验。

---

Hope Plus:

高级模型和更多能力。

---

Developer Mode:

用户自己的 API Key。

---

# 9. Memory Architecture

Memory 不保存全部聊天。

---

保存：

Meaningful Memory。

---

流程：

```text
Conversation

↓

Memory Extraction

↓

Importance Evaluation

↓

Storage

↓

Future Retrieval
```

---

保存：

* Life Events。
* Values。
* Patterns。
* Goals。
* Growth Changes。

---

# 10. Data Layer

V1:

PostgreSQL。

---

保存：

* User。
* Conversation Metadata。
* Memory。
* Reflection。
* Growth Mirror。

---

未来：

增加：

Vector Database。

---

# 11. Authentication Strategy

Anonymous First。

---

流程：

```text
Guest User

↓

Experience

↓

Create Account

↓

Permanent Profile
```

---

目标：

降低第一次使用门槛。

---

# 12. Deployment Strategy

V1:

简单部署。

---

Frontend:

Web Hosting。

---

Backend:

Docker Service。

---

Database:

Managed PostgreSQL。

---

LLM:

External API。

---

# 13. Security Principles

必须：

* 用户可删除数据。
* 用户控制记忆。
* 不出售数据。
* 默认不用于模型训练。

---

# 14. Final Architecture Statement

Project Hope V1:

> A simple but scalable AI companion system that helps people understand themselves through conversation, reflection, and growth memory.

---

中文：

> 一个通过交流、反思和成长记忆帮助人理解自己的 AI 陪伴系统。
