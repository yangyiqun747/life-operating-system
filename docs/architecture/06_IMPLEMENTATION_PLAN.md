# Implementation Plan

## Project Hope V1

## From Documentation to Working Software

---

# 1. Overall Development Strategy

## The Strategy

Project Hope V1 follows five core engineering principles:

```
MVP First → Vertical Slice → Simple Before Complex → Low Cost → Easy to Maintain
```

## What This Means in Practice

**MVP First.**
We build the smallest version that delivers the core emotional value: a user can enter, talk to Hope, receive a reflection, and see a Growth Mirror. Everything else — accounts, complex memory, timelines — comes later.

**Vertical Slice Development.**
We do not build all backend, then all frontend, then connect them. Instead, we build one complete user journey at a time. The first slice: Landing → Conversation → Growth Mirror. Each slice is a working product.

**Simple Before Complex.**
One server. One database. One AI model. Add complexity only when the current solution actually breaks.

**Low Cost.**
Target: under ¥100/month total infrastructure during development and demo phase. Free tiers are real constraints, not temporary — we stay within them until we have users.

**Easy to Maintain.**
A student founder must be able to read, understand, and modify every part of the system. No magic. No black boxes. No infrastructure that requires a specialist.

## Why This Strategy Fits

A student founder has three constraints:
1. **Time** — working part-time, not full-time. Every hour spent on DevOps is an hour not spent on the product.
2. **Money** — no funding. Cloud bills come from personal savings.
3. **Knowledge** — learning engineering while building. The system must be understandable, not just functional.

This strategy optimizes for all three: build less, spend less, keep it readable.

---

# 2. Development Phases

## Phase 0: Foundation

| Item | Detail |
|------|--------|
| **Goal** | Establish the development environment and project skeleton |
| **User value** | None yet — this is infrastructure |
| **Duration** | 2-3 days |

### Features
- Project scaffolding for frontend and backend
- Development environment configuration
- Git initialization
- Basic README with setup instructions

### Frontend Work
- Initialize Next.js project with TypeScript
- Configure Tailwind CSS
- Create empty page structure
- Set up project-level ESLint and Prettier

### Backend Work
- Initialize FastAPI project
- Set up Python virtual environment
- Create basic project structure (`api/`, `engine/`, `models/`, `db/`)
- Configure CORS for local development

### AI Work
- None — AI integration starts in Phase 2

### Database Work
- Choose database (see Section 7)
- Create initial schema files
- Set up database connection module

### Deliverables
- Running frontend at `localhost:3000`
- Running backend at `localhost:8000`
- Health check endpoint returns 200
- Project can be cloned and started with documented steps

### Exit Criteria
- [ ] `npm run dev` starts the frontend
- [ ] `uvicorn main:app --reload` starts the backend
- [ ] Frontend can call backend health endpoint
- [ ] README contains setup instructions that work on a fresh machine

---

## Phase 1: First Conversation Loop (Sprint 1)

| Item | Detail |
|------|--------|
| **Goal** | Build the complete conversation pipeline with mock responses |
| **User value** | "I can talk to Hope" |
| **Duration** | 3-5 days |

### Features
- Landing page flows directly into chat
- Chat interface with message bubbles (user / Hope)
- Message input and send
- Backend receives messages and returns mock Hope responses
- Conversation history maintained in session
- No LLM integration yet — mock responses only

### Frontend Work
- Landing page with core message + "开始" button
- Chat interface:
  - Message bubbles (user right-aligned, Hope left-aligned)
  - Text input with send button
  - Loading/typing indicator during backend call
  - Auto-scroll to latest message
  - Clean, minimal design
- Mobile-optimized input area

### Backend Work
- `POST /api/v1/conversation/message` — receive message, return mock Hope response
- `POST /api/v1/session` — create a new conversation session
- Mock response engine: returns warm, reflective Hope-style responses
- Session-based conversation context (in-memory store)

### AI Work
- None — mock responses simulate Hope's tone without real LLM
- Architecture is designed to swap mock → LLM adapter in Sprint 2

### Database Work
- In-memory conversation store (no database yet — keep it simple)

### Deliverables
- Complete conversation loop: enter → type → send → receive response → display
- Mock responses feel like Hope (warm, reflective)
- Architecture ready for LLM integration in Sprint 2

### Exit Criteria
- [ ] User can type a message and receive a Hope-style response
- [ ] Conversation history persists within a session
- [ ] Chat UI is clean and mobile-friendly
- [ ] All code paths are wired through services (ready for Hope Engine)
- [ ] Landing page → chat transition is smooth

---

## Phase 2: Hope Conversation

| Item | Detail |
|------|--------|
| **Goal** | Enable meaningful AI conversation |
| **User value** | "I feel heard and understood" |
| **Duration** | 7-10 days |

This is the largest and most critical phase.

### Features
- Chat interface with streaming responses
- Hope Core Agent with full identity prompt
- Conversation state machine (Listening → Understanding → Reflection → Exploration → Action)
- Session-based conversation context
- Basic safety checks

### Frontend Work
- Chat interface:
  - Message bubbles (user / Hope)
  - Streaming text display (character-by-character or chunk-by-chunk)
  - Typing indicator during AI processing
  - Auto-scroll to latest message
  - Clean, minimal design — no unnecessary UI elements
- Entry type passes to conversation as initial context
- Mobile-optimized input area

### Backend Work
- `POST /api/v1/conversation/message` — send message, receive streaming response
- `GET /api/v1/conversation/{session_id}/history` — load conversation history
- Session context management:
  - Load recent messages (last N turns)
  - Load relevant memories (if any)
  - Prepare prompt context

### AI Work — **Hope Engine (Core)**

This is where the Hope Engine takes shape. See Section 5 for full design.

Components to build:

**1. Hope Core Agent (`engine/core_agent.py`)**
- Loads the Hope identity prompt from `prompts/00_HOPE_CORE_IDENTITY.md`
- Maintains consistent personality across all conversations
- Routes to appropriate conversation mode based on user state

**2. Conversation Manager (`engine/conversation.py`)**
- Implements the L-E-A-R-N framework (Listen, Explore, Acknowledge, Reflect, Next Step)
- Tracks conversation state
- Decides when to shift modes

**3. Prompt Builder (`engine/prompt_builder.py`)**
- Assembles the final prompt from:
  - System identity prompt
  - Conversation context (recent messages)
  - Memory context (relevant memories)
  - Current mode guidance
  - User message

**4. LLM Adapter (`engine/llm_adapter.py`)**
- Abstract interface for LLM providers
- Initial implementation: DeepSeek adapter
- Handles streaming response

**5. Safety Layer (`engine/safety.py`)**
- Detects crisis signals (self-harm, severe distress)
- Routes to safe responses when needed
- Does NOT diagnose or provide medical advice

### Database Work
- `conversations` table: `id`, `session_id`, `role`, `content`, `created_at`
- Simple message storage — not full chat archive, but sufficient for context window

### Deliverables
- User can have a conversation with Hope
- Hope responds with the correct personality (warm, reflective, not directive)
- Responses stream in real-time
- Conversation context is maintained within a session

### Exit Criteria
- [ ] User sends a message and receives a streaming response
- [ ] Hope's responses follow the identity constitution:
  - Does NOT give direct commands ("你应该...")
  - DOES use exploratory language ("也许...", "我注意到...")
  - Does NOT label the user's personality
- [ ] Conversation maintains context for at least 10 turns
- [ ] Stream response time < 3 seconds for first token
- [ ] Safety layer detects and handles crisis keywords
- [ ] Tested with at least 5 different conversation scenarios

---

## Phase 3: Reflection & Growth Mirror

| Item | Detail |
|------|--------|
| **Goal** | Transform conversation into self-understanding |
| **User value** | "I see myself more clearly now" |
| **Duration** | 7-10 days |

This is the core value delivery of V1. Without this, Hope is just a chatbot.

### Features
- Reflection generation from conversation history
- Growth Letter (一封写给用户的成长信)
- Growth Map (interactive visualization)
- User confirmation/modification of reflections
- Growth Mirror save and display

### Frontend Work
- Reflection preview component:
  - Gentle presentation of AI observations
  - "Reflection Bubble" design from the design system
  - User can confirm, modify, or dismiss each observation
- Growth Letter page:
  - Beautiful, letter-like presentation
  - Warm typography
  - Feels like receiving a handwritten reflection, not a report
- Growth Map page:
  - Interactive exploration of:
    - My Story
    - My Values
    - My Patterns
    - My Growth
    - My Next Question
  - "Growth Card" components from design system
- Transition animation: conversation → reflection → growth mirror

### Backend Work
- `POST /api/v1/reflection/generate` — generate reflection from session
- `POST /api/v1/growth/generate` — generate Growth Mirror
- `GET /api/v1/growth/{user_id}` — retrieve saved Growth Mirror

### AI Work — **Hope Engine (Extended)**

New components:

**1. Reflection Engine (`engine/reflection_engine.py`)**
- Input: conversation history
- Process:
  1. Extract themes from conversation
  2. Identify patterns across messages
  3. Generate tentative observations
  4. Format as reflection output (Observation → Possible Meaning → Question)
- Output: list of reflection items with evidence
- Rules:
  - Uses tentative language ("也许", "我注意到", "有没有可能")
  - Based on evidence from conversation, not assumptions
  - Does NOT use personality labels
  - Each reflection includes a gentle follow-up question

**2. Growth Mirror Generator (`engine/growth_mirror.py`)**
- Input: conversation history + reflections + any existing memories
- Output: Growth Letter + Growth Map
- Growth Letter:
  - Written in warm, reflective tone
  - Addresses the user's story, values, and growth
  - Reads like a companion's reflection, not an analyst's report
- Growth Map:
  - Structured into five sections:
    - My Story — key experiences shared
    - My Values — what seems important to the user
    - My Patterns — recurring themes observed
    - My Growth — changes noticed (even small ones)
    - My Next Question — a question to carry forward

**3. Memory Candidate Generator (`engine/memory_candidate.py`)**
- After reflection, identifies items worth remembering:
  - Life events with long-term significance
  - Core values expressed by the user
  - Behavioral patterns
  - Goals mentioned
  - Observable growth changes
- Format: `{type, content, reason_important}`
- Does NOT auto-save — presents candidates to user for approval

### Database Work
- `reflections` table: `id`, `session_id`, `user_id`, `content`, `source_conversation`, `created_at`
- `growth_mirrors` table: `id`, `user_id`, `letter_content`, `map_content`, `version`, `created_at`
- `memories` table: `id`, `user_id`, `memory_type`, `content`, `importance`, `approved_by_user`, `created_at`

### Deliverables
- User completes a conversation and sees reflections
- User receives a Growth Letter
- User can explore the Growth Map
- Memory candidates are suggested (not auto-saved)
- The full journey works: enter → talk → reflect → see growth mirror

### Exit Criteria
- [ ] Reflection generates within 10 seconds of conversation end
- [ ] Growth Mirror generates within 15 seconds
- [ ] Reflections are evidence-based (not generic platitudes)
- [ ] Growth Letter feels personal and specific to the conversation
- [ ] Growth Map has all five sections populated
- [ ] Memory candidates are reasonable and user-confirmable
- [ ] User can modify/delete reflections and growth mirror content
- [ ] Tested with a complete user journey from start to Growth Mirror

---

## Phase 4: Feedback & Iteration

| Item | Detail |
|------|--------|
| **Goal** | Collect user feedback and prepare for real users |
| **User value** | Users can shape the product |
| **Duration** | 3-5 days |

### Features
- End-of-experience feedback form
- Simple rating (emotional value, not feature satisfaction)
- Open comment field
- Basic usage statistics

### Frontend Work
- Feedback component:
  - Simple, non-intrusive
  - Questions focused on emotional value:
    - "你感觉被理解了吗？"
    - "你对自己有新的认识吗？"
    - "你愿意再次回来吗？"
  - Open text field for anything they want to share
- Thank you page after feedback

### Backend Work
- `POST /api/v1/feedback` — submit feedback
- Basic rate limiting

### Database Work
- `feedback` table: `id`, `session_id`, `user_id`, `emotional_value_rating`, `insight_rating`, `return_intention`, `comment`, `created_at`

### Deliverables
- Complete user journey with feedback collection
- Ready for demo to real users

### Exit Criteria
- [ ] Feedback form appears after Growth Mirror
- [ ] Feedback is saved to database
- [ ] Complete journey works end-to-end: Landing → Conversation → Mirror → Feedback
- [ ] At least 3 team members have completed the full journey

---

## Phase 5: Memory & Return

| Item | Detail |
|------|--------|
| **Goal** | Enable users to return and continue their journey |
| **User value** | "Hope remembers what matters about me" |
| **Duration** | 5-7 days |

### Features
- Optional account creation (after experiencing value)
- Memory approval flow (AI suggests → User decides → System stores)
- Returning user experience (context from previous conversations)
- Basic personal space

### Frontend Work
- Account creation prompt (after Growth Mirror, not before)
- Memory approval UI:
  - Show memory candidate
  - Explain why it seems important
  - User approves, edits, or dismisses
- Personal space page:
  - Saved Growth Mirrors
  - Approved memories
  - Simple, journal-like layout
- Returning user welcome (references past conversations)

### Backend Work
- Simple authentication (email + password, or magic link)
- `POST /api/v1/memory/candidate` — AI proposes memory
- `POST /api/v1/memory/approve` — user approves/edits/dismisses
- `GET /api/v1/user/growth` — user's growth space data

### AI Work — **Hope Engine (Extended)**

**Memory Retrieval (`engine/memory_retrieval.py`)**
- When user returns, retrieve relevant memories for context
- Insert into conversation prompt as "What Hope remembers about this user"
- Only retrieves user-approved memories

### Database Work
- User account fields added to `users` table
- Memory approval flow fully implemented

### Deliverables
- Users can create accounts and return
- Memory system works with user consent
- Returning users get personalized experience

### Exit Criteria
- [ ] Account creation flow works (post-experience, not pre-experience)
- [ ] Memory approval flow: AI suggests → User decides → System stores
- [ ] Returning user gets context-aware welcome
- [ ] Users can view, edit, and delete their memories
- [ ] Users can delete their account and all data

---

## Future Phases (Post-V1)

These are documented for context but NOT scheduled for implementation:

- **Phase 6: Public Beta** — release to small group, collect real feedback
- **Phase 7: Enhanced Memory** — vector search, richer retrieval
- **Phase 8: Growth Timeline** — visualize changes over months
- **Phase 9: Multi-Provider AI** — user-selectable AI models
- **Phase 10: Mobile PWA** — progressive web app for mobile experience

---

# 3. Project Structure

```
Life Operating System/
│
├── README.md                          # Project overview + setup instructions
├── .gitignore                         # Git ignore rules
├── .env.example                       # Environment variable template
│
├── docs/                              # All project documentation
│   ├── foundation/                    # Product philosophy (WHY)
│   │   ├── 00_COMPANY_THESIS.md
│   │   ├── 01_USER_THESIS.md
│   │   ├── 02_PRODUCT_PHILOSOPHY.md
│   │   ├── 03_AI_CONSTITUTION.md
│   │   └── 04_USER_JOURNEY.md
│   │
│   ├── product/                       # Product design (WHAT)
│   │   ├── 01_MVP_SCOPE.md
│   │   ├── 02_CORE_FEATURES.md
│   │   ├── 03_USER_FLOW.md
│   │   └── 04_DESIGN_SYSTEM.md
│   │
│   ├── architecture/                  # Technical design (HOW)
│   │   ├── 00_SYSTEM_OVERVIEW.md
│   │   ├── 01_TECH_STACK.md
│   │   ├── 02_AI_ARCHITECTURE.md
│   │   ├── 03_DATABASE_DESIGN.md
│   │   ├── 04_API_DESIGN.md
│   │   ├── 05_DEVELOPMENT_ROADMAP.md
│   │   └── 06_IMPLEMENTATION_PLAN.md  ← This document
│   │
│   ├── prompts/                       # AI personality (WHO Hope is)
│   │   ├── 00_HOPE_CORE_IDENTITY.md
│   │   ├── 01_CONVERSATION_PRINCIPLES.md
│   │   ├── 02_REFLECTION_ENGINE.md
│   │   ├── 03_MEMORY_SYSTEM.md
│   │   └── 04_GROWTH_MIRROR.md
│   │
│   └── claude_code/                   # AI engineering partner instructions
│       ├── 00_PROJECT_CONTEXT.md
│       ├── 01_BUILD_INSTRUCTIONS.md
│       ├── 02_DEVELOPMENT_RULES.md
│       └── 03_FIRST_TASK.md
│
├── prompts/                           # Prompt files loaded by Hope Engine at runtime
│   ├── identity.md                    # Hope's core identity (loaded from docs/prompts/)
│   ├── conversation_modes/            # Mode-specific guidance
│   │   ├── listening.md
│   │   ├── reflection.md
│   │   ├── exploration.md
│   │   └── action.md
│   ├── reflection.md                  # Reflection generation prompt
│   ├── growth_mirror.md              # Growth Mirror generation prompt
│   ├── memory_extraction.md          # Memory candidate extraction prompt
│   └── safety.md                     # Safety check prompt
│
├── frontend/                          # Next.js application
│   ├── package.json
│   ├── tsconfig.json
│   ├── tailwind.config.ts
│   ├── next.config.js
│   ├── .env.local.example
│   │
│   ├── public/                        # Static assets
│   │   ├── favicon.ico
│   │   └── images/
│   │
│   └── src/
│       ├── app/                       # Next.js App Router pages
│       │   ├── layout.tsx             # Root layout
│       │   ├── page.tsx               # Landing page
│       │   ├── welcome/
│       │   │   └── page.tsx           # Welcome space
│       │   ├── chat/
│       │   │   └── page.tsx           # Conversation page
│       │   ├── reflection/
│       │   │   └── page.tsx           # Reflection preview
│       │   ├── growth/
│       │   │   └── page.tsx           # Growth Mirror
│       │   └── space/
│       │       └── page.tsx           # Personal space (Phase 5)
│       │
│       ├── components/                # Reusable UI components
│       │   ├── ui/                    # Base UI primitives
│       │   │   ├── Button.tsx
│       │   │   ├── Card.tsx
│       │   │   ├── Input.tsx
│       │   │   └── Typography.tsx
│       │   ├── chat/                  # Chat-specific components
│       │   │   ├── ChatContainer.tsx
│       │   │   ├── MessageBubble.tsx
│       │   │   ├── ChatInput.tsx
│       │   │   └── TypingIndicator.tsx
│       │   ├── growth/               # Growth Mirror components
│       │   │   ├── GrowthLetter.tsx
│       │   │   ├── GrowthMap.tsx
│       │   │   ├── GrowthCard.tsx
│       │   │   └── ReflectionBubble.tsx
│       │   └── layout/               # Layout components
│       │       ├── Header.tsx
│       │       ├── Navigation.tsx
│       │       └── Footer.tsx
│       │
│       ├── lib/                       # Frontend utilities
│       │   ├── api.ts                 # API client
│       │   ├── session.ts             # Session management
│       │   └── types.ts               # TypeScript type definitions
│       │
│       └── styles/                    # Global styles
│           └── globals.css            # Tailwind imports + custom CSS
│
├── backend/                           # FastAPI application
│   ├── requirements.txt               # Python dependencies
│   ├── .env.example                   # Environment variable template
│   │
│   ├── main.py                        # FastAPI application entry point
│   │
│   ├── api/                           # API route handlers
│   │   ├── __init__.py
│   │   ├── router.py                  # Main API router
│   │   ├── conversation.py            # Conversation endpoints
│   │   ├── reflection.py              # Reflection endpoints
│   │   ├── growth.py                  # Growth Mirror endpoints
│   │   ├── memory.py                  # Memory endpoints
│   │   ├── feedback.py                # Feedback endpoints
│   │   └── user.py                    # User/profile endpoints
│   │
│   ├── engine/                        # Hope Engine — THE CORE
│   │   ├── __init__.py
│   │   ├── core_agent.py              # Hope Core Agent (personality + routing)
│   │   ├── conversation.py            # Conversation state machine (L-E-A-R-N)
│   │   ├── prompt_builder.py          # Assembles prompts from components
│   │   ├── reflection_engine.py       # Reflection generation logic
│   │   ├── growth_mirror.py           # Growth Mirror generation logic
│   │   ├── memory_candidate.py        # Memory extraction from conversations
│   │   ├── memory_retrieval.py        # Relevant memory retrieval
│   │   ├── safety.py                  # Safety checks and crisis detection
│   │   └── llm_adapter.py             # LLM provider abstraction layer
│   │
│   ├── models/                        # Data models (Pydantic + SQLAlchemy)
│   │   ├── __init__.py
│   │   ├── user.py
│   │   ├── session.py
│   │   ├── conversation.py
│   │   ├── memory.py
│   │   ├── reflection.py
│   │   ├── growth_mirror.py
│   │   └── feedback.py
│   │
│   ├── db/                            # Database layer
│   │   ├── __init__.py
│   │   ├── database.py                # Connection + session management
│   │   └── migrations/                # Database migrations
│   │
│   ├── services/                      # Business logic services
│   │   ├── __init__.py
│   │   ├── session_service.py
│   │   ├── conversation_service.py
│   │   ├── memory_service.py
│   │   └── user_service.py
│   │
│   └── config/                        # Configuration
│       ├── __init__.py
│       ├── settings.py                # Environment-based settings
│       └── logging.py                 # Logging configuration
│
├── database/                          # Database schema + migration files
│   ├── schema.sql                     # Reference schema (SQL)
│   └── migrations/                    # Versioned migration files
│
└── tests/                             # Test suite
    ├── test_engine/                   # Hope Engine tests
    │   ├── test_core_agent.py
    │   ├── test_conversation.py
    │   ├── test_reflection.py
    │   ├── test_growth_mirror.py
    │   └── test_safety.py
    ├── test_api/                      # API endpoint tests
    │   ├── test_conversation.py
    │   ├── test_reflection.py
    │   └── test_growth.py
    └── test_e2e/                      # End-to-end journey tests
        └── test_user_journey.py
```

## Directory Responsibilities

| Directory | Responsibility |
|-----------|---------------|
| `docs/` | All product and technical documentation. The source of truth. |
| `prompts/` | Runtime prompt files. Separated from docs so they can be loaded without parsing documentation markdown. Version controlled. |
| `frontend/` | User interface. Knows nothing about AI logic. Communicates only through the API. |
| `backend/api/` | HTTP layer. Thin route handlers. Delegates all intelligence to the engine. |
| `backend/engine/` | **The Hope Engine.** Contains all AI orchestration, prompt construction, reflection logic, and safety. The product's intelligence lives here. |
| `backend/models/` | Data structures. Pydantic for API validation, SQLAlchemy for database. |
| `backend/db/` | Database connection and migrations. The only layer that touches the database directly. |
| `backend/services/` | Business logic that spans multiple models. Orchestrates engine + database. |
| `backend/config/` | Environment-based configuration. No hardcoded values. |
| `database/` | Reference SQL schemas and migration history. |
| `tests/` | Test suite organized by layer: engine, API, end-to-end. |

---

# 4. Module Dependency

## System Architecture Diagram

```
┌─────────────────────────────────────────────────────────────┐
│                        FRONTEND                              │
│                    (Next.js + Tailwind)                       │
│                                                              │
│  Landing │ Welcome │ Chat │ Reflection │ Growth Mirror        │
└──────────────────────────┬──────────────────────────────────┘
                           │
                           │ HTTP REST API
                           │ (JSON + Server-Sent Events for streaming)
                           ▼
┌──────────────────────────────────────────────────────────────┐
│                     BACKEND API LAYER                         │
│                       (FastAPI)                               │
│                                                               │
│  /conversation  │  /reflection  │  /growth  │  /memory        │
└──────────────────────────┬───────────────────────────────────┘
                           │
                           │ Function calls (not HTTP)
                           ▼
┌──────────────────────────────────────────────────────────────┐
│                      HOPE ENGINE                              │
│                  (The product's brain)                         │
│                                                               │
│  ┌───────────────────────────────────────────────────────┐   │
│  │                  Hope Core Agent                       │   │
│  │         (Personality + State + Routing)                │   │
│  └──────────┬────────────────────────────────┬───────────┘   │
│             │                                │                │
│             ▼                                ▼                │
│  ┌──────────────────────┐    ┌──────────────────────────┐    │
│  │  Conversation Engine  │    │    Prompt Builder         │    │
│  │  (L-E-A-R-N state    │    │  (Assembles system +     │    │
│  │   machine)           │    │   context + mode + msg)  │    │
│  └──────────────────────┘    └───────────┬──────────────┘    │
│                                          │                    │
│  ┌──────────────────────┐               │                    │
│  │  Reflection Engine    │               │                    │
│  │  (Theme extraction +  │               │                    │
│  │   pattern finding)    │               │                    │
│  └──────────────────────┘               │                    │
│                                          │                    │
│  ┌──────────────────────┐               │                    │
│  │  Growth Mirror Gen    │               │                    │
│  │  (Letter + Map        │               │                    │
│  │   generation)         │               │                    │
│  └──────────────────────┘               │                    │
│                                          │                    │
│  ┌──────────────────────┐               │                    │
│  │  Memory System        │               │                    │
│  │  (Candidate gen +     │               │                    │
│  │   retrieval)          │               │                    │
│  └──────────────────────┘               │                    │
│                                          │                    │
│  ┌──────────────────────┐               │                    │
│  │  Safety Layer         │               │                    │
│  │  (Crisis detection +  │               │                    │
│  │   response routing)   │               │                    │
│  └──────────────────────┘               │                    │
└─────────────────────────────────────────┼────────────────────┘
                                          │
                                          │ Function call
                                          ▼
┌──────────────────────────────────────────────────────────────┐
│                      LLM ADAPTER                              │
│                  (Provider abstraction)                        │
│                                                               │
│  ┌────────────────┐  ┌────────────┐  ┌────────────────┐      │
│  │  DeepSeek      │  │  OpenAI     │  │  Qwen / Other   │      │
│  │  Adapter       │  │  Adapter    │  │  Adapter        │      │
│  └────────┬───────┘  └──────┬─────┘  └───────┬────────┘      │
│           │                 │                 │                │
└───────────┼─────────────────┼─────────────────┼────────────────┘
            │                 │                 │
            ▼                 ▼                 ▼
    ┌──────────────┐  ┌──────────────┐  ┌──────────────┐
    │  DeepSeek    │  │   OpenAI     │  │  Qwen API    │
    │  API         │  │   API        │  │              │
    └──────────────┘  └──────────────┘  └──────────────┘


┌──────────────────────────────────────────────────────────────┐
│                       DATABASE                                │
│                  (SQLite → PostgreSQL)                        │
│                                                               │
│  users │ sessions │ conversations │ memories │ reflections   │
│  growth_mirrors │ feedback                                    │
└──────────────────────────────────────────────────────────────┘
```

## Module Interaction Rules

1. **Frontend never talks to LLM.** All LLM communication goes through Backend → Hope Engine → LLM Adapter.

2. **API layer has no intelligence.** Route handlers validate input, call services, format output. They never construct prompts or contain AI logic.

3. **Hope Engine contains all product intelligence.** The engine decides what mode the conversation is in, builds the right prompt, generates reflections, extracts memories, and produces the Growth Mirror. The LLM is just the language model — the engine is the product.

4. **LLM Adapter is a pure translation layer.** It converts the engine's prompt into the provider's API format and converts the response back into a standard format. It contains zero product logic.

5. **Services orchestrate engine + database.** When a conversation message arrives, the conversation service:
   - Calls the engine to build the prompt
   - Calls the LLM adapter to get the response
   - Saves the message to the database
   - Returns the response to the API layer

6. **Database is accessed only through models/services.** The engine never touches the database directly. This keeps the engine testable and the database replaceable.

---

# 5. Hope Engine Design

## Core Principle

> The Hope Engine contains the product. The LLM only generates language.

This separation is critical. If we embed product logic in frontend code or scatter it across API routes, the system becomes impossible to maintain, test, or extend.

## Architecture

```
                    ┌──────────────────────┐
                    │   Hope Core Agent     │
                    │                      │
                    │  • Identity           │
                    │  • State assessment   │
                    │  • Mode routing       │
                    └──────────┬───────────┘
                               │
            ┌──────────────────┼──────────────────┐
            │                  │                  │
            ▼                  ▼                  ▼
   ┌──────────────┐  ┌──────────────┐  ┌──────────────┐
   │ Conversation │  │  Reflection  │  │   Growth     │
   │ Engine       │  │  Engine      │  │   Mirror     │
   │              │  │              │  │   Generator  │
   │ L-E-A-R-N    │  │ Themes →     │  │              │
   │ State Machine│  │ Patterns →   │  │ Letter +     │
   │              │  │ Observations │  │ Map output   │
   └──────┬───────┘  └──────┬───────┘  └──────┬───────┘
          │                 │                 │
          └─────────────────┼─────────────────┘
                            │
                            ▼
                   ┌──────────────┐
                   │   Prompt     │
                   │   Builder    │
                   │              │
                   │ Identity +   │
                   │ Context +    │
                   │ Mode + Msg   │
                   └──────┬───────┘
                          │
                          ▼
                   ┌──────────────┐
                   │  LLM Adapter │
                   └──────────────┘
```

## Component Specifications

### Hope Core Agent (`engine/core_agent.py`)

```
Responsibilities:
  - Load and maintain Hope's identity prompt
  - Assess user's emotional state from conversation
  - Determine conversation mode (Listening/Reflection/Exploration/Action)
  - Route to appropriate capability module
  - Maintain consistent personality across all interactions

Input:
  - Current message
  - Conversation history (last N turns)
  - User memory context
  - Current conversation state

Output:
  - Selected mode
  - Prepared context for prompt builder
  - Any state transitions

Rules:
  - Starts in Listening mode for new conversations
  - Transitions to Reflection after detecting repeated themes
  - Transitions to Exploration when user expresses readiness
  - Transitions to Action when user wants next steps
  - Never forces a mode transition against user signals
```

### Conversation Engine (`engine/conversation.py`)

```
Responsibilities:
  - Implement the L-E-A-R-N conversation framework
  - Track conversation state
  - Determine when conversation is deep enough for reflection
  - Manage turn-taking and context window

L-E-A-R-N States:
  LISTENING  — User is expressing. AI acknowledges and encourages.
  EXPLORING  — AI asks questions to understand deeper.
  ACKNOWLEDGING — AI reflects back understanding.
  REFLECTING — AI offers observations and pattern recognition.
  NEXT_STEP  — AI suggests small, concrete next actions.

State Transitions:
  New conversation → LISTENING
  User shares extensively → EXPLORING
  Theme becomes clear → ACKNOWLEDGING
  Multiple themes identified → REFLECTING
  User ready to act → NEXT_STEP
  User returns to sharing → LISTENING (always possible)
```

### Prompt Builder (`engine/prompt_builder.py`)

```
Responsibilities:
  - Assemble the complete prompt sent to the LLM
  - Combine: System Identity + Mode Guidance + Memory Context + Conversation History + User Message
  - Manage token budget (trim history if too long)
  - Format according to the target model's requirements

Prompt Structure:
  [SYSTEM] Hope Identity Prompt (from prompts/identity.md)
  [SYSTEM] Current Mode Guidance (from prompts/conversation_modes/{mode}.md)
  [SYSTEM] Memory Context (relevant approved memories)
  [CONTEXT] Conversation History (last N messages)
  [USER] Current message

Token Budget:
  - Reserve 50% for system prompts
  - Reserve 30% for conversation history
  - Reserve 20% for response
  - Trim oldest messages first when over budget
```

### Reflection Engine (`engine/reflection_engine.py`)

```
Responsibilities:
  - Analyze conversation for themes and patterns
  - Generate observation → meaning → question triads
  - Ensure observations are evidence-backed
  - Use only tentative, exploratory language

Process:
  1. Extract key themes from conversation
  2. Identify recurring patterns
  3. Formulate observations with evidence
  4. Propose possible meanings
  5. Generate gentle follow-up questions
  6. Filter out generic or unsupported observations

Output Format:
  {
    "observation": "过去几次交流中，你多次提到希望变得更优秀。",
    "possible_meaning": "成长和自我提升对你来说可能不只是目标，也是一种自我价值感的来源。",
    "question": "如果不需要向任何人证明自己，你依然希望成为怎样的人？"
  }

Rules:
  - NEVER use fixed personality labels
  - NEVER make claims without conversation evidence
  - ALWAYS use tentative language ("也许", "我注意到", "有没有可能")
  - ALWAYS end with a question, not a conclusion
```

### Growth Mirror Generator (`engine/growth_mirror.py`)

```
Responsibilities:
  - Generate the Growth Letter (warm, personal, reflective)
  - Generate the Growth Map (structured self-understanding)
  - Integrate conversation content + reflections + memories

Growth Letter Specification:
  - Tone: warm, thoughtful, humble
  - Length: 500-800 Chinese characters
  - Structure:
    1. Acknowledgment of the user's sharing
    2. Reflection on their story and themes
    3. Recognition of their values and strengths
    4. Observation of their growth (even small changes)
    5. A question to carry forward
  - Must feel personal, not templated

Growth Map Specification:
  Five sections, generated from conversation evidence:
    1. My Story — Key experiences and turning points shared
    2. My Values — What seems genuinely important to the user
    3. My Patterns — Recurring ways of thinking or responding
    4. My Growth — Changes noticed (compare past self to present)
    5. My Next Question — A meaningful question to explore next

  - Each section: 2-4 bullet points
  - Each point: specific, evidence-based, exploratory
  - Visual presentation: Growth Cards (frontend design system)
```

### Memory System (`engine/memory_candidate.py` + `engine/memory_retrieval.py`)

```
Memory Candidate Generator:

  Responsibilities:
    - Scan conversation + reflections for memory-worthy content
    - Classify by type: life_event | value | pattern | goal | growth_change
    - Generate explanation of why it's important
    - Present candidate to user (NEVER auto-save)

  Output Format:
    {
      "type": "value",
      "content": "创造有意义的东西对用户非常重要",
      "importance_reason": "用户在多次交流中表达了通过创造获得价值感的主题"
    }

  Rules:
    - Do NOT extract: temporary emotions, random chat, sensitive info, AI's own judgments
    - Only extract when: long-term influence, identity-related, growth-related, or goal-related

Memory Retrieval:

  Responsibilities:
    - When user returns, find relevant approved memories
    - Provide context to conversation without overwhelming

  Process:
    1. Receive current conversation context
    2. Search approved memories for relevance
    3. Rank by relevance and recency
    4. Return top N (max 5) as context injection
```

### Safety Layer (`engine/safety.py`)

```
Responsibilities:
  - Detect crisis signals in user messages
  - Route crisis situations to safe responses
  - NEVER diagnose or provide medical advice
  - Encourage professional help when appropriate

Detection Categories:
  - Self-harm signals
  - Severe distress
  - Crisis situations

Response Rules:
  - Stay warm and present
  - Do NOT try to "solve" the crisis
  - Encourage reaching out to real-world support
  - Suggest professional resources when appropriate
  - Log safety events for review (anonymized)

What Safety Layer Does NOT Do:
  - Diagnose mental health conditions
  - Provide therapy or treatment advice
  - Make promises about outcomes
  - Replace professional help
```

---

# 6. AI Provider Strategy

## Design Principle

> The Hope Engine should not know which LLM it is talking to.

## Adapter Interface

```python
# Conceptual interface — not implementation code

class LLMAdapter:
    """
    Abstract adapter for LLM providers.

    All provider-specific logic lives in concrete implementations.
    The Hope Engine only calls these methods.
    """

    async def generate_response(
        self,
        messages: list[dict],      # Standardized message format
        temperature: float,
        max_tokens: int,
        stream: bool
    ) -> AsyncIterator[str]:       # Yields text chunks when streaming
        ...

    async def generate_structured(
        self,
        messages: list[dict],
        output_schema: dict,        # JSON Schema for structured output
        temperature: float
    ) -> dict:                      # Validated structured response
        ...
```

## Provider Implementations

| Provider | Adapter Class | Use Case | Cost (per 1M tokens) |
|----------|--------------|----------|----------------------|
| DeepSeek | `DeepSeekAdapter` | Primary for V1 | ~¥2 input / ~¥8 output |
| Qwen (Tongyi) | `QwenAdapter` | Backup / Chinese optimization | ~¥2-4 |
| OpenAI | `OpenAIAdapter` | Future quality upgrade | ~¥15-110 |
| Claude | `ClaudeAdapter` | Future safety/reflection quality | ~¥25-110 |
| Gemini | `GeminiAdapter` | Future multi-modal | ~¥5-25 |

## V1 Strategy

```
Primary:   DeepSeek (deepseek-chat)
Backup:    Qwen (qwen-turbo)
Future:    OpenAI, Claude, Gemini as needed

Selection logic (in config):
  LLM_PROVIDER=deepseek   # Set via environment variable
  LLM_MODEL=deepseek-chat

Switching:
  Change .env → restart backend → all conversations use new provider
  Zero code changes needed
```

## Why Start With DeepSeek

1. **Cost** — ~50x cheaper than GPT-4 for equivalent Chinese quality
2. **Chinese quality** — native Chinese support, good for reflective conversation
3. **API compatibility** — follows OpenAI-compatible format, easy to swap
4. **Availability** — accessible from China without VPN

## Provider-Agnostic Message Format

The Hope Engine uses a standardized message format internally:

```python
# All adapters accept this format
messages = [
    {"role": "system", "content": "Hope identity + mode guidance"},
    {"role": "system", "content": "Memory context"},
    {"role": "user", "content": "上一轮用户消息"},
    {"role": "assistant", "content": "上一轮AI回复"},
    {"role": "user", "content": "当前用户消息"},
]
```

Each adapter translates this into the provider's native format. The engine never knows the difference.

---

# 7. Database Strategy

## Comparison

| Factor | SQLite | PostgreSQL (Supabase) |
|--------|--------|----------------------|
| Setup | Zero — file on disk | Requires server or cloud account |
| Cost | Free | Free tier (500MB, then paid) |
| Maintenance | None | Managed by Supabase, or self-managed |
| Concurrency | Single-writer (fine for demo) | Full concurrent access |
| Migration path | Upgrade to PostgreSQL | Already PostgreSQL |
| Local dev | Instant, portable | Requires Docker or cloud connection |
| Auth integration | Manual | Built-in (Supabase Auth) |
| Backup | Copy a file | Managed backups |

## Recommendation: SQLite for V1 Development, PostgreSQL for Deployment

**V1 Development & Local Demo → SQLite**

Reasons:
1. Zero setup. A student developer runs `pip install aiosqlite` and the database exists.
2. Zero cost. No cloud account needed.
3. Portable. The entire database is one file. Backup = copy the file.
4. Fast enough. Single-user, single-server demo will never hit SQLite's limits.
5. Works offline. Development can happen anywhere, no internet required.

**Migration Path → PostgreSQL (Supabase)**

The key is designing the data layer so migration is trivial:

1. Use **SQLAlchemy ORM** — write models once. Switch from `sqlite://` to `postgresql://` in a config string.
2. Use **Alembic** for migrations — same migration tool works for both databases.
3. Keep SQL simple — no SQLite-specific features (no `AUTOINCREMENT` quirks, no `PRAGMA` hacks).
4. Test on PostgreSQL before beta launch.

**When to migrate:**
- Before releasing to >10 real users
- When deploying to a server (not localhost)
- When auth needs become real (Supabase Auth)

**Migration cost:** Change one connection string. Run `alembic upgrade head`. Done.

### Database Schema (SQLite/PostgreSQL Compatible)

```sql
-- users
CREATE TABLE users (
    id TEXT PRIMARY KEY,
    email TEXT UNIQUE,
    nickname TEXT,
    is_anonymous BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    last_active_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- sessions
CREATE TABLE sessions (
    id TEXT PRIMARY KEY,
    user_id TEXT REFERENCES users(id),
    entry_type TEXT,  -- confusion, reflection, self_discovery, open_chat
    status TEXT DEFAULT 'active',  -- active, completed
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- conversations
CREATE TABLE conversations (
    id TEXT PRIMARY KEY,
    session_id TEXT REFERENCES sessions(id),
    role TEXT NOT NULL,  -- user, assistant
    content TEXT NOT NULL,
    mode TEXT,  -- listening, exploring, acknowledging, reflecting, next_step
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- memories
CREATE TABLE memories (
    id TEXT PRIMARY KEY,
    user_id TEXT REFERENCES users(id),
    memory_type TEXT NOT NULL,  -- life_event, value, pattern, goal, growth_change
    content TEXT NOT NULL,
    importance_reason TEXT,
    approved_by_user BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- reflections
CREATE TABLE reflections (
    id TEXT PRIMARY KEY,
    session_id TEXT REFERENCES sessions(id),
    user_id TEXT REFERENCES users(id),
    content TEXT NOT NULL,  -- JSON: observation, possible_meaning, question
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- growth_mirrors
CREATE TABLE growth_mirrors (
    id TEXT PRIMARY KEY,
    user_id TEXT REFERENCES users(id),
    session_id TEXT REFERENCES sessions(id),
    letter_content TEXT NOT NULL,
    map_content TEXT NOT NULL,  -- JSON: my_story, my_values, my_patterns, my_growth, my_next_question
    version INTEGER DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- feedback
CREATE TABLE feedback (
    id TEXT PRIMARY KEY,
    session_id TEXT REFERENCES sessions(id),
    user_id TEXT REFERENCES users(id),
    emotional_value_rating INTEGER,
    insight_rating INTEGER,
    return_intention INTEGER,
    comment TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

All IDs are TEXT (UUIDs) — compatible with both SQLite and PostgreSQL. No auto-increment integers (which behave differently across databases).

---

# 8. Deployment Strategy

## Phase 1: Local Development (Now)

```
┌─────────────────────────────────────────┐
│           Developer's Machine            │
│                                          │
│  ┌──────────┐  ┌──────────┐             │
│  │ Next.js  │  │ FastAPI  │             │
│  │ :3000    │──│ :8000    │             │
│  └──────────┘  └─────┬────┘             │
│                      │                   │
│               ┌──────┴──────┐            │
│               │   SQLite    │            │
│               │  (file.db)  │            │
│               └─────────────┘            │
│                                          │
│               ┌─────────────┐            │
│               │  DeepSeek   │            │
│               │  API (ext)  │            │
│               └─────────────┘            │
└─────────────────────────────────────────┘

Everything runs on one machine.
Database is a local file.
AI API calls go to DeepSeek.
Cost: ¥0/month (except AI API usage).
```

## Phase 2: Demo (Share With Friends)

```
┌──────────────────────────────────────────┐
│              Vercel (Free)                │
│  ┌────────────────────────────────────┐  │
│  │        Next.js Frontend            │  │
│  └────────────────────────────────────┘  │
└──────────────────┬───────────────────────┘
                   │
                   ▼
┌──────────────────────────────────────────┐
│         Railway / Fly.io (~$5/mo)         │
│  ┌────────────────────────────────────┐  │
│  │        FastAPI Backend             │  │
│  └───────────────┬────────────────────┘  │
│                  │                        │
│          ┌───────┴────────┐               │
│          │    SQLite      │               │
│          │  (persistent   │               │
│          │   volume)      │               │
│          └────────────────┘               │
└──────────────────────────────────────────┘

Still SQLite (persistent volume on Railway).
Still DeepSeek for AI.
1-10 users.
Cost: ~$5/month + AI API usage.
```

## Phase 3: Small Beta (10-100 Users)

```
Same as Demo, but:
  - Migrate to Supabase PostgreSQL (free tier)
  - Add Supabase Auth or simple JWT auth
  - Add rate limiting
  - Add usage monitoring

Cost: $0 (Vercel free + Railway free + Supabase free)
       + AI API usage (~¥100-300/month at this scale)
```

## Phase 4: Public Launch (Future)

```
  - Upgrade Supabase as needed
  - Add monitoring and error tracking
  - Consider PWA for mobile experience
  - Multi-provider AI support

Cost: Depends on user scale. Designed to grow linearly.
```

### Why Not Docker/Containers for V1?

Docker is excellent but adds a learning curve and complexity for a student developer. For a single-service backend that runs on one machine, Docker provides no meaningful benefit over running the process directly. Docker becomes valuable when:
- Multiple services need orchestration
- Deployment environments need exact reproduction
- Team members need identical development environments

None of these apply to V1. Add Docker in Phase 3 or 4 when it solves a real problem.

---

# 9. Estimated Timeline

## Assumptions

- **One student developer** working part-time
- **~15-20 hours per week** available for development
- **Learning while building** — time includes reading docs, debugging, iterating
- **AI assistance from Claude Code** — accelerates implementation but not decision-making

## Phase Timeline

| Phase | Name | Duration | Calendar |
|-------|------|----------|----------|
| Phase 0 | Foundation | 2-3 days | Week 1 |
| Phase 1 | Brand Experience | 3-5 days | Week 1-2 |
| Phase 2 | Hope Conversation | 7-10 days | Week 2-4 |
| Phase 3 | Reflection & Growth Mirror | 7-10 days | Week 4-6 |
| Phase 4 | Feedback & Iteration | 3-5 days | Week 6-7 |
| Phase 5 | Memory & Return | 5-7 days | Week 7-8 |

**Total: ~6-8 weeks to complete V1 demo**

## Milestones

| Milestone | After | What It Means |
|-----------|-------|---------------|
| M1: Project Running | Phase 0 | Code compiles, dev environment works |
| M2: First Impression | Phase 1 | Someone can visit and feel the brand |
| M3: First Conversation | Phase 2 | Someone can talk to Hope and feel heard |
| M4: First Growth Mirror | Phase 3 | Complete journey delivers core value |
| M5: Demo Ready | Phase 4 | Can show to friends and collect feedback |
| M6: V1 Complete | Phase 5 | Users can return, memories persist |

## Demo Checkpoints

**Checkpoint A (End of Phase 1):** Show the landing page and welcome flow to 3 friends. Ask: "Does this feel like a place you'd want to enter?"

**Checkpoint B (End of Phase 2):** Have one friend complete a conversation. Ask: "Did you feel understood?"

**Checkpoint C (End of Phase 3):** Have one friend complete the full journey to Growth Mirror. Ask: "Did you learn something about yourself?"

**Checkpoint D (End of Phase 4):** Share with 5-10 friends. Collect structured feedback.

---

# 10. Risks

## Technical Risks

| Risk | Severity | Likelihood | Mitigation |
|------|----------|------------|------------|
| AI response quality inconsistent | High | High | Extensive prompt testing. Conversation test suite with 10+ scenarios. Mode-specific prompts with clear guardrails. |
| LLM API latency hurts experience | Medium | Medium | Streaming responses (show first token fast). Timeout handling. Graceful degradation if API is slow. |
| AI cost exceeds budget | Medium | Low | Token counting. Per-session budget. Use cheaper models for background tasks (memory extraction, reflection). |
| SQLite concurrency limits hit | Low | Low | Won't affect <10 users. Migration path to PostgreSQL is tested and documented. |
| Prompt injection / misuse | Medium | Medium | Safety layer with crisis detection. Input sanitization. Rate limiting on API. |

## Product Risks

| Risk | Severity | Likelihood | Mitigation |
|------|----------|------------|------------|
| Users don't feel understood | Critical | Medium | This is the #1 risk. Mitigated by: extensive prompt engineering following the identity constitution, real user testing at every checkpoint, willingness to iterate on prompts before touching code. |
| Growth Mirror feels generic | High | Medium | Reflection engine must be evidence-based. Every observation must reference specific conversation content. Test with diverse conversation scenarios. |
| Users don't return | High | High | V1 doesn't need daily active users. It needs users who feel value and would return when they need reflection. Focus on depth, not frequency. Memory system enables meaningful returns. |
| Conversation feels like a chatbot, not a companion | High | Medium | The identity prompt, mode switching, and L-E-A-R-N framework must create a distinct experience. Avoid generic "助手" feel at all costs. Test with real users early. |
| Chinese AI quality issues | Medium | Low | DeepSeek has strong Chinese performance. Backup: Qwen (native Chinese model). |
| Product scope creeps beyond MVP | Medium | Medium | This document is the scope contract. Refer back to it. Phase definitions are hard boundaries. |

## Mitigation Summary

The single most important risk mitigation:

**Test with real users after every phase.**

Do not wait until Phase 5 to show the product to anyone. The first conversation (Phase 2) should be tested with a friend immediately. If Hope doesn't feel like a companion at Phase 2, fix that before building the Growth Mirror.

---

# Final Implementation Principle

> Build the smallest version that creates the deepest emotional connection.

This plan describes the minimum viable path from zero to a working demo. Every phase, every component, every decision serves that goal.

When in doubt during implementation, ask:

**"Does this help a user feel understood?"**

If no — defer it.

If yes — build it simply.

---

*End of Implementation Plan*

*Next step: Founder review and approval before Phase 0 begins.*
