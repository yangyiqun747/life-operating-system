# Life Operating System

## Project Hope

> A reflective AI companion that helps people understand themselves and gradually become better versions of themselves.

---

# Overview

Life Operating System is an AI-powered personal growth companion.

It is designed to accompany people through uncertainty, reflection, and self-improvement.

The goal is not to provide instant answers.

The goal is to help people better understand themselves.

---

# Why Project Hope Exists

Many people live in a fast-changing world full of:

* Pressure.
* Comparison.
* Uncertainty.
* Anxiety about the future.

Sometimes people do not need another tool that tells them what to do.

They need a space where they can:

* Express themselves.
* Organize their thoughts.
* Understand their experiences.
* Discover their own direction.

Project Hope exists to provide that space.

---

# Product Vision

Project Hope aims to become:

> A companion that stays when people are trying to understand themselves.

---

# Core Philosophy

## Understand Before Helping

The first responsibility is understanding the user.

---

## Reflection Before Direction

Help users discover themselves before suggesting paths.

---

## User Owns Their Journey

AI provides perspectives.

Users make decisions.

---

## Small Growth Matters

Meaningful change comes from continuous small improvements.

---

# Core Capabilities

## 1. AI Companion

A warm and reflective AI conversation experience.

---

## 2. Reflection Engine

Helps users discover:

* Emotional patterns.
* Personal values.
* Important experiences.
* Growth opportunities.

---

## 3. Memory System

Creates a long-term understanding of the user.

Principle:

AI suggests → User decides → System stores.

---

## 4. Growth Mirror

Transforms conversations into personal growth reflections.

Helps users see:

* Their story.
* Their values.
* Their changes.
* Their next questions.

---

# Current Stage

Project Hope is currently in the V1 prototype stage.

The first goal:

Build a simple experience that allows real users to interact with the AI companion and provide feedback.

---

# Development Principles

This project follows:

* Simple before complex.
* User value before technology.
* Privacy before data collection.
* Sustainable growth before fast expansion.

---

# Documentation

Important documents:

```text
docs/

├── foundation/

Product philosophy and vision.

├── product/

User experience and feature design.

├── architecture/

Technical architecture.

├── prompts/

AI personality and behavior.

└── claude_code/

Development instructions.
```

---

# Technology Philosophy

Project Hope prefers:

* Low-cost solutions.
* Open-source technologies.
* Simple architecture.
* Easy maintenance.

The goal is to build a meaningful product with limited resources.

---

# Long-Term Vision

Project Hope hopes to become more than an AI application.

It hopes to become:

A personal operating system for human growth.

A place where people can understand themselves, reflect on their journey, and continue becoming better.

---

# Development Setup

## Prerequisites

- **Python 3.11+** — for the backend
- **Node.js 20+** — for the frontend
- **npm** — comes with Node.js

## Quick Start

### 1. Clone and navigate

```bash
cd "Life Operating System"
```

### 2. Backend

```bash
cd backend

# Create virtual environment (recommended)
python -m venv venv
source venv/Scripts/activate  # Windows
# source venv/bin/activate     # macOS/Linux

# Install dependencies
pip install -r requirements.txt

# Copy environment config
cp .env.example .env

# Start the backend
python -m uvicorn main:app --reload --port 8000
```

Backend runs at **http://localhost:8000**

Verify: `curl http://localhost:8000/api/v1/health`

### 3. Frontend

```bash
cd frontend

# Install dependencies
npm install

# Copy environment config
cp .env.local.example .env.local

# Start the frontend
npm run dev
```

Frontend runs at **http://localhost:3000**

Open your browser to see the welcome page. The "System Status" widget confirms the frontend can reach the backend.

## Project Structure

```text
Life Operating System/
├── docs/                # Product + technical documentation
├── prompts/             # AI prompt files (loaded by Hope Engine)
├── frontend/            # Next.js application (user interface)
├── backend/             # FastAPI application (API + Hope Engine)
│   ├── api/             # Route handlers
│   ├── engine/          # Hope Engine (AI orchestration)
│   ├── models/          # Data models
│   ├── db/              # Database layer
│   ├── services/        # Business logic
│   └── config/          # Configuration
└── tests/               # Test suite
```

## Current Sprint

**Sprint 6.0 — Product Readiness** 🚧

### Completed Sprints

**Sprint 0 — Foundation** ✅
- Project structure, backend, frontend, connectivity

**Sprint 1–4 — Core Features** ✅
- AI conversation, reflection engine, memory system, growth mirror

**Sprint 5.x — Memory Pipeline** ✅
- Memory storage, retrieval engine, Hope Engine integration, user controls, CQE validation

**Sprint 5.3 — Repository Cleanup** ✅
- Documentation reorganization, broken link fixes

### Sprint 6.0 Focus
- Product readiness audit
- Bug fixes
- Demo preparation
- User testing preparation

---

# Status

🚧 Sprint 6.0 — Product Readiness Phase

---

# Founder Note

Project Hope started from a simple belief:

Everyone has moments when they feel uncertain, overwhelmed, or lost.

A small amount of understanding and support can sometimes change the direction of someone's life.

This project hopes to provide that support.

---

# License

To be decided.

---
