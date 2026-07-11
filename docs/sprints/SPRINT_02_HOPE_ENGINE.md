# Sprint 2 — Hope Engine Foundation

## Goal

Build the foundation of the Hope Engine.

The objective of this sprint is **not** to integrate a real LLM.

Instead, establish the architecture that will allow any AI provider (Mock, DeepSeek, OpenAI, Claude, Qwen, etc.) to be plugged in later without changing business logic.

---

## User Value

No visible product changes are expected.

This sprint focuses on improving the internal architecture to support future capabilities safely and maintainably.

---

## Scope

Implement the Hope Engine foundation.

Create the following modules:

* HopeEngine
* PersonaManager
* PromptBuilder
* ResponseValidator
* Provider Interface
* Mock Provider

The ConversationService should no longer generate responses directly.

Instead, it should call:

HopeEngine.generate()

The Hope Engine should then delegate response generation to the configured provider.

---

## Architecture

ConversationService

↓

HopeEngine

↓

Provider Interface

↓

MockProvider

The frontend must remain unchanged.

The API must remain unchanged.

Only the backend architecture changes.

---

## Requirements

### HopeEngine

Responsible for:

* orchestrating the conversation flow
* loading persona
* building prompts
* calling providers
* validating responses

---

### Provider Interface

Define a common interface for all future AI providers.

Example providers:

* MockProvider
* DeepSeekProvider
* OpenAIProvider

The rest of the system must never depend on a specific provider.

---

### MockProvider

Return deterministic mock responses.

The goal is to validate architecture.

Do not call any external API.

---

### PersonaManager

Load the Hope identity from runtime prompt files.

Do not hardcode the persona inside Python code.

---

### PromptBuilder

Prepare the complete prompt sent to providers.

Initially:

System Prompt

*

Conversation History

*

Current User Message

---

### ResponseValidator

Validate responses before returning them.

The validator should be easy to extend later for:

* safety
* tone
* formatting
* future constitutional checks

---

## Constraints

Do not integrate DeepSeek.

Do not integrate SQLite.

Do not implement Reflection.

Do not implement Memory.

Do not implement Growth Mirror.

Those belong to later sprints.

---

## Deliverables

* Hope Engine architecture
* Provider abstraction
* Mock Provider
* Prompt loading
* Prompt building
* Response validation
* Updated ConversationService

---

## Definition of Done

The conversation flow becomes:

Frontend

↓

Conversation API

↓

ConversationService

↓

HopeEngine

↓

MockProvider

↓

HopeEngine

↓

ConversationService

↓

Frontend

The application should behave exactly the same from the user's perspective.

Only the internal architecture should change.

---

Stop after completing Sprint 2.

Provide:

* files created
* architecture explanation
* sequence diagram
* future DeepSeek integration plan

Wait for review before Sprint 3.
