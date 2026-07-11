# Tech Stack

## Project Hope V1

## Low Cost, Scalable, Developer Friendly

---

# 1. Technology Philosophy

Project Hope V1 的技术选择遵循：

## Build Lean, Learn Fast

中文：

轻量开发，快速验证。

---

当前阶段目标：

不是建立大型商业系统。

而是：

验证用户是否愿意通过 Project Hope 理解自己。

---

技术原则：

## 1. Low Cost First

优先：

* 免费资源。
* 开源工具。
* 学生可承担方案。

---

## 2. Simple Architecture

避免：

* 过度工程。
* 复杂基础设施。
* 不必要服务。

---

## 3. Future Ready

当前简单。

未来可扩展。

---

# 2. Development Environment

## Primary Environment

Windows + VS Code

用于：

* 产品开发。
* 文档管理。
* Claude Code 使用。

---

## Runtime Environment

Linux VM

用于：

* Backend。
* Docker。
* Database。
* Linux 测试。

---

结构：

```text
Windows Host

↓

VS Code + Claude Code

↓

Linux VM

↓

Development Services
```

---

# 3. Frontend Stack

## Framework

Next.js

---

原因：

* 开发速度快。
* React 生态成熟。
* 适合 AI 产品。
* 支持未来扩展。

---

## UI

React

*

Tailwind CSS

---

目标：

快速实现：

* Landing Page。
* Conversation UI。
* Growth Mirror。

---

# 4. Backend Stack

## Framework

FastAPI

---

原因：

* Python AI 生态优秀。
* 适合 LLM API。
* 开发效率高。

---

职责：

* API。
* 用户管理。
* AI 调度。
* 数据处理。

---

# 5. Database

## V1

PostgreSQL。

---

推荐：

Supabase。

---

原因：

提供：

* PostgreSQL。
* Authentication。
* Storage。
* 免费额度。

---

保存：

* User。
* Conversation metadata。
* Memory。
* Growth Mirror。
* Feedback。

---

# 6. AI Stack

## Architecture

Provider Independent.

---

结构：

```text
Hope Core Agent

↓

LLM Adapter

↓

Model Provider
```

---

支持：

* DeepSeek。
* Qwen。
* OpenAI。
* Other Models。

---

原则：

不绑定单一模型。

---

# 7. AI Cost Strategy

## Demo Stage

平台提供 API。

---

目标：

降低用户进入门槛。

---

限制：

需要：

* Token 控制。
* 请求限制。
* 使用统计。

---

未来：

Hybrid Model。

---

包括：

Free:

基础体验。

---

Hope Plus:

高级能力。

---

Developer Mode:

用户自己的 API Key。

---

# 8. Authentication

V1:

Anonymous First。

---

流程：

```text
Visitor

↓

Experience

↓

Optional Account

```

---

原因：

减少第一次使用阻力。

---

# 9. Deployment

## Frontend

推荐：

Vercel。

---

## Backend

初期：

简单 Docker 部署。

---

## Database

Supabase。

---

整体：

```text
User

↓

Frontend

↓

Backend

↓

Database

↓

LLM API
```

---

# 10. Project Structure

推荐：

```text
Life Operating System/

├── docs/

├── frontend/

├── backend/

├── database/

├── docker/

└── README.md
```

---

# 11. Development Workflow

Claude Code 工作模式：

---

Claude Code 作为：

Senior AI Engineer。

---

执行：

1. 阅读 docs。

2. 理解产品目标。

3. 实现当前阶段。

4. 汇报修改。

5. 等待确认。

---

禁止：

未经确认：

* 大规模架构改变。
* 引入复杂技术。

---

# 12. V1 Development Priority

顺序：

## Phase 1

Landing Page

---

## Phase 2

Conversation Engine

---

## Phase 3

Growth Mirror

---

## Phase 4

Feedback System

---

## Phase 5

User Memory

---

# Final Statement

Project Hope V1 技术目标：

> Use the simplest technology stack to validate the deepest human value.

中文：

> 用最简单的技术，验证最重要的人性价值。
