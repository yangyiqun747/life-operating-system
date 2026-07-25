# Hope Intelligence Core V2 — Architecture Design

## From Conversation Engine to Reflective Intelligence

**Status:** Design Document — Pending Review
**Author:** CTO / Design Authority
**Date:** 2026-07-16
**Scope:** `backend/engine/` — Reflection Engine, Growth Mirror, Memory System, Safety Layer
**Depends on:** Hope Engine V1 (Sprint 3 — complete), CQE Framework (DM-1 through DM-7 — complete)

---

# 1. Executive Summary

Hope Engine V1 is a conversation engine. It receives a message and conversation history, classifies the conversation state, selects a response strategy, constructs a prompt, calls an LLM, and validates the output. It is stateless, per-message, and entirely self-contained within the `generate(message, history) → str` boundary.

Hope Intelligence Core V2 extends the engine from a **conversation responder** into a **reflective intelligence system**. Four new capabilities are added:

| Capability | Trigger | Output | Core Value |
|---|---|---|---|
| **Reflection Engine** | Post-conversation depth threshold, or user request | `Reflection` (observation + meaning + question) | "I see myself more clearly" |
| **Growth Mirror** | Accumulated reflections, or user request | Growth Letter + Growth Map | "I understand my journey" |
| **Memory System** | After reflection generation, returning user | Memory candidates → approved memories → retrieval context | "Hope remembers what matters" |
| **Safety Layer** | Every message (upgraded from V1 keyword detection) | Safety decision + crisis guidance | "Hope keeps me safe" |

These capabilities transform Hope from a chatbot that responds to messages into a companion that builds understanding over time.

---

# 2. Architecture Principles

## 2.1 Principles Carried Forward from V1

1. **Engine owns intelligence.** The API layer is thin. All product logic lives in the engine.
2. **Stateless computation.** The engine holds no mutable state between calls. State is passed in or stored externally.
3. **Pure boundary.** The engine does not touch the database, manage sessions, or call the frontend.
4. **Provider abstraction.** The engine never knows which LLM it is talking to.

## 2.2 New Principles for V2

5. **Capability isolation.** Each of the four new modules is independently testable, independently deployable (logic-wise), and communicates with other modules through well-defined data contracts.
6. **User consent first.** Memory never auto-saves. Reflection never auto-publishes. Growth Mirror never auto-generates without user awareness.
7. **Evidence-based output.** Every reflection, memory candidate, and growth observation must reference specific conversation content. No generic platitudes.
8. **Tentative language always.** All reflective output uses "也许", "我注意到", "有没有可能" — never "你就是".
9. **CQE-measurable.** Every capability must produce output that the CQE Framework can evaluate. No black-box behavior.
10. **Graceful degradation.** If any V2 module fails (LLM error, timeout, missing data), the core conversation loop continues unaffected.

---

# 3. Module Architecture

## 3.1 System Diagram — V2

```
┌─────────────────────────────────────────────────────────────────────────┐
│                         HOPE INTELLIGENCE CORE V2                         │
│                                                                          │
│  ┌────────────────────────────────────────────────────────────────────┐ │
│  │                    HopeEngine (coordinator.py)                      │ │
│  │                    Extended from V1                                  │ │
│  │                                                                     │ │
│  │  Public API (V2):                                                   │ │
│  │    generate(message, history) → str                    [V1 — kept]  │ │
│  │    reflect(session_id, history) → Reflection           [V2 — new]   │ │
│  │    generate_growth_mirror(user_id) → GrowthMirror      [V2 — new]   │ │
│  │    extract_memories(session_id, history) → [MemoryCandidate] [V2 new]│
│  │    retrieve_memories(user_id, context) → [Memory]      [V2 — new]   │ │
│  └───────────┬──────────┬──────────┬──────────┬────────────────────────┘ │
│              │          │          │          │                           │
│  ┌───────────▼────┐┌───▼──────┐┌──▼──────┐┌──▼───────────┐             │
│  │ V1 PIPELINE    ││REFLECTION││ GROWTH  ││   MEMORY     │             │
│  │ (unchanged)    ││ ENGINE   ││ MIRROR  ││   SYSTEM     │             │
│  │                ││          ││         ││              │             │
│  │ StateManager   ││Theme     ││Letter   ││Candidate     │             │
│  │   ↓            ││Extractor ││Generator││Generator     │             │
│  │ StrategySel.   ││   ↓      ││   ↓     ││   ↓          │             │
│  │   ↓            ││Pattern   ││Map      ││Importance    │             │
│  │ PromptBuilder  ││Finder    ││Generator││Evaluator     │             │
│  │   ↓            ││   ↓      ││   ↓     ││   ↓          │             │
│  │ LLMProvider    ││Reflection││Assembly ││User Approval │             │
│  │   ↓            ││Formatter ││         ││   ↓          │             │
│  │ RespValidator  ││          ││         ││Storage (via  │             │
│  │                ││          ││         ││  service)    │             │
│  └────────────────┘└──────────┘└─────────┘│   ↓          │             │
│                                           │Retrieval     │             │
│  ┌────────────────────────────────────┐   │Engine        │             │
│  │        SAFETY LAYER                │   └──────────────┘             │
│  │  (first-class module in V2)        │                                │
│  │                                    │                                │
│  │  CrisisDetector (upgraded from     │                                │
│  │    V1 keyword matching)            │                                │
│  │  ToneMonitor                       │                                │
│  │  BoundaryGuard                     │                                │
│  └────────────────────────────────────┘                                │
│                                                                          │
│  ┌────────────────────────────────────────────────────────────────────┐ │
│  │  SHARED DEPENDENCIES (unchanged from V1)                            │ │
│  │  PersonaManager │ PromptBuilder │ LLMProvider │ ResponseValidator   │ │
│  └────────────────────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────────────────────┘
```

## 3.2 Module Ownership

| Module | Directory | Owner | Status in V1 | Status in V2 |
|---|---|---|---|---|
| `coordinator.py` | `engine/` | HopeEngine | Core 7-stage pipeline | Extended with 4 new public methods |
| `state/manager.py` | `engine/state/` | StateManager | Keyword classifier | Unchanged |
| `strategy/selector.py` | `engine/strategy/` | StrategySelector | State→Strategy mapping | Unchanged |
| `prompt/builder.py` | `engine/prompt/` | PromptBuilder | System prompt assembly | Extended with reflection/memory context slots |
| `persona/manager.py` | `engine/persona/` | PersonaManager | Load identity+principles | Extended with V2 prompt files |
| `provider/base.py` | `engine/provider/` | LLMProvider | Abstract interface | Unchanged |
| `validator/response.py` | `engine/validator/` | ResponseValidator | Basic validation | Upgraded (see Safety Layer) |
| **`safety/`** | `engine/safety/` | **Safety Layer** | Embedded in StateManager | **New first-class module** |
| **`reflection/`** | `engine/reflection/` | **Reflection Engine** | Not built | **New module** |
| **`growth/`** | `engine/growth/` | **Growth Mirror** | Not built | **New module** |
| **`memory/`** | `engine/memory/` | **Memory System** | Not built | **New module** |

---

# 4. Reflection Engine

## 4.1 Responsibility

The Reflection Engine transforms conversation history into structured self-understanding insights. It answers the question:

> *"What can this person learn about themselves from this conversation?"*

## 4.2 Module Structure

```
engine/reflection/
├── __init__.py          # Public API: ReflectionEngine, Reflection
├── extractor.py         # ThemeExtractor — extract themes from conversation
├── pattern_finder.py    # PatternFinder — identify recurring patterns
├── engine.py            # ReflectionEngine — orchestrates extraction → pattern → generation
├── models.py            # Reflection, ReflectionItem, ReflectionLayer
└── prompts.py           # Reflection system prompts (loaded by PersonaManager)
```

## 4.3 Data Models

```python
# All frozen dataclasses — immutable after construction.

@dataclass(frozen=True)
class Theme:
    """A topic or concern extracted from conversation."""
    name: str                    # e.g. "self_worth", "future_anxiety", "relationship"
    evidence: list[str]          # Direct quotes or paraphrases from conversation
    frequency: int               # How many turns reference this theme
    first_seen_turn: int
    last_seen_turn: int

@dataclass(frozen=True)
class Pattern:
    """A recurring behavioral or emotional pattern."""
    description: str             # e.g. "uses achievement to prove self-worth"
    evidence: list[str]          # Specific conversation moments
    confidence: float            # 0.0–1.0
    layer: str                   # "emotional" | "experience" | "value" | "pattern" | "growth"

@dataclass(frozen=True)
class ReflectionItem:
    """One reflection observation → meaning → question triad."""
    observation: str             # What was noticed, with evidence
    possible_meaning: str        # Tentative interpretation
    question: str                # Gentle follow-up question
    layer: str                   # Which reflection layer this belongs to
    source_turns: list[int]      # Which conversation turns support this

@dataclass(frozen=True)
class Reflection:
    """Complete reflection output for one conversation."""
    session_id: str
    generated_at: str            # ISO 8601 timestamp
    themes: list[Theme]
    patterns: list[Pattern]
    items: list[ReflectionItem]  # Sorted by layer (emotional → experience → value → pattern → growth)
    conversation_summary: str    # 2-3 sentence summary of what was discussed
    memory_candidates: list[dict] # Candidates for Memory System (optional)
```

## 4.4 Processing Pipeline

```
Conversation History
    │
    ▼
┌─────────────────────┐
│ 1. Theme Extraction  │  ThemeExtractor.extract(history) → list[Theme]
│                      │  - Scans all user messages for theme keywords
│                      │  - Collects evidence quotes
│                      │  - Computes frequency and span
│                      │  - Deterministic (rule-based, no LLM)
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐
│ 2. Pattern Finding   │  PatternFinder.find(themes, history) → list[Pattern]
│                      │  - Groups related themes
│                      │  - Identifies recurring emotional/behavioral patterns
│                      │  - Uses LLM call with structured output
│                      │  - Prompt includes conversation excerpts as evidence
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐
│ 3. Reflection Gen    │  ReflectionEngine._generate_items(themes, patterns, history)
│                      │  - Generates ReflectionItem triads
│                      │  - One LLM call with structured output
│                      │  - Prompt enforces: evidence-based, tentative language,
│                      │    observation→meaning→question format
│                      │  - Generates 3-7 items spanning multiple layers
└──────────┬──────────┘
           │
           ▼
┌─────────────────────┐
│ 4. Assembly          │  ReflectionEngine._assemble(...) → Reflection
│                      │  - Sorts items by layer
│                      │  - Generates memory candidates from high-confidence patterns
│                      │  - Attaches conversation summary
└─────────────────────┘
```

## 4.5 Reflection Layers (5-level hierarchy)

| Layer | Order | Description | Example |
|---|---|---|---|
| `emotional` | 1 (surface) | Current feelings, emotional state | "你似乎感到焦虑和不确定" |
| `experience` | 2 | Key events that shaped the user | "那段经历似乎对你影响很深" |
| `value` | 3 | What the user genuinely cares about | "成长和被认可对你很重要" |
| `pattern` | 4 | Recurring behavior/thought patterns | "面对不确定时你倾向于通过学习来应对" |
| `growth` | 5 (deepest) | Observable changes over time | "相比过去，你开始更主动地探索方向" |

Each Reflection must touch at least `emotional` + one other layer. Pattern-layer and growth-layer reflections are only generated when the evidence is sufficient (minimum 4+ turns with theme recurrence).

## 4.6 Trigger Conditions

Reflection is NOT generated after every message. Trigger rules:

| Trigger | Condition | Action |
|---|---|---|
| **Auto-trigger** | Conversation reaches REFLECTION state AND turn_count ≥ 6 AND user_openness ≥ "medium" | Generate reflection, present as "我注意到一些事情，想和你分享一下..." |
| **User request** | User says "帮我总结一下" / "你觉得我是怎样的人" / "给我一些反思" | Generate reflection immediately |
| **Session end** | User says closing words (RETURN state) | Offer: "在结束之前，我可以分享一些我注意到的，你想看看吗？" |
| **Depth threshold** | Theme recurrence ≥ 3 across different conversation phases | Flag in ConversationState.signals: `ready_for_reflection: true` |

## 4.7 LLM Usage

Reflection Engine uses **2 LLM calls** per generation:
1. `PatternFinder.find()` — structured output: `list[{description, evidence, confidence, layer}]`
2. `ReflectionEngine._generate_items()` — structured output: `list[{observation, possible_meaning, question, layer, source_turns}]`

Theme extraction (step 1) is **rule-based only** — no LLM call. This keeps cost low and makes theme detection deterministic (CQE-measurable).

## 4.8 Design Constraints (from docs/prompts/02_REFLECTION_ENGINE.md)

- ❌ NEVER use fixed personality labels ("你是回避型人格")
- ❌ NEVER make claims without conversation evidence
- ❌ NEVER diagnose or provide medical analysis
- ✅ ALWAYS use tentative language ("也许", "我注意到", "有没有可能")
- ✅ ALWAYS end with a question, not a conclusion
- ✅ EVERY observation must reference specific conversation content
- ✅ Memory candidates are suggested, NEVER auto-saved

---

# 5. Growth Mirror

## 5.1 Responsibility

The Growth Mirror aggregates reflections and memories over time into a structured self-understanding output. It answers the question:

> *"What is this person's growth story?"*

## 5.2 Module Structure

```
engine/growth/
├── __init__.py          # Public API: GrowthMirrorGenerator, GrowthMirror
├── letter_generator.py  # GrowthLetterGenerator — produces the warm narrative
├── map_generator.py     # GrowthMapGenerator — produces the 5-section structure
├── engine.py            # GrowthMirrorGenerator — orchestrates letter + map
├── models.py            # GrowthMirror, GrowthLetter, GrowthMap, GrowthSection
└── prompts.py           # Growth Mirror system prompts
```

## 5.3 Data Models

```python
@dataclass(frozen=True)
class GrowthSection:
    """One section of the Growth Map."""
    title: str                   # "My Story" | "My Values" | "My Patterns" | "My Growth" | "My Next Question"
    items: list[str]             # 2-4 bullet points, each evidence-based
    source_memory_ids: list[str] # Which approved memories support this section

@dataclass(frozen=True)
class GrowthMap:
    """Structured self-understanding in 5 sections."""
    my_story: GrowthSection
    my_values: GrowthSection
    my_patterns: GrowthSection
    my_growth: GrowthSection
    my_next_question: GrowthSection
    generated_at: str

@dataclass(frozen=True)
class GrowthLetter:
    """Warm, personal, reflective narrative."""
    content: str                 # 500-800 Chinese characters
    tone: str                    # Always: "warm_reflective"
    key_themes: list[str]        # Themes referenced in the letter

@dataclass(frozen=True)
class GrowthMirror:
    """Complete Growth Mirror output."""
    user_id: str
    version: int                 # Increments each generation
    letter: GrowthLetter
    map: GrowthMap
    generated_at: str
    source_reflection_ids: list[str]
    source_memory_ids: list[str]
    previous_version_id: str | None  # Link to prior GrowthMirror for growth comparison
```

## 5.4 Processing Pipeline

```
Reflections (N most recent) + Approved Memories
    │
    ▼
┌─────────────────────────┐
│ 1. Context Assembly      │  Gather all source material:
│                          │  - Last 3-5 Reflections (if available)
│                          │  - All approved Memories
│                          │  - Previous GrowthMirror (if exists, for comparison)
│                          │  - Current conversation context (if in-session)
└──────────┬──────────────┘
           │
           ▼
┌─────────────────────────┐
│ 2. Map Generation        │  GrowthMapGenerator.generate(context) → GrowthMap
│                          │  - One LLM call with structured output
│                          │  - Populates all 5 sections
│                          │  - Each item must cite source (reflection or memory)
│                          │  - Strict enforcement of tentative language
└──────────┬──────────────┘
           │
           ▼
┌─────────────────────────┐
│ 3. Letter Generation     │  GrowthLetterGenerator.generate(map, context) → GrowthLetter
│                          │  - One LLM call
│                          │  - 500-800 chars, warm tone
│                          │  - Synthesizes map into narrative form
│                          │  - Structure: acknowledgment → reflection → recognition → growth → question
└──────────┬──────────────┘
           │
           ▼
┌─────────────────────────┐
│ 4. Assembly              │  GrowthMirrorGenerator._assemble(...) → GrowthMirror
│                          │  - Assigns version number
│                          │  - Links source reflections and memories
│                          │  - Links previous GrowthMirror version
└─────────────────────────┘
```

## 5.5 Trigger Conditions

| Trigger | Condition | Action |
|---|---|---|
| **Accumulation** | 3+ unreflected conversations since last Growth Mirror | Suggest: "你已经有了几次深度交流，想要我帮你整理一份成长镜像吗？" |
| **User request** | "帮我看看我的成长" / "成长镜像" / "我这段时间有什么变化" | Generate immediately |
| **Memory milestone** | 5+ new approved memories since last Growth Mirror | Gentle suggestion |
| **Time-based** | 2+ weeks since last Growth Mirror (with activity) | Gentle nudge on return |

## 5.6 Section Specifications

### My Story (我的故事)
- 2-4 bullet points
- Key experiences, turning points, significant events
- Focus: *what happened* and *how it shaped the user*
- NOT a chronological list — thematic grouping

### My Values (我的价值)
- 2-4 bullet points
- What the user genuinely cares about
- Derived from: repeated themes in reflections, approved memory values, conversation priorities
- Format: value + evidence from specific conversations

### My Patterns (我的模式)
- 2-4 bullet points
- Recurring behavioral/thought patterns
- MUST use tentative language
- MUST reference specific instances
- Example: "在面对不确定时，你倾向于通过充分准备来建立安全感——这在几次关于[具体事件]的交流中都有体现。"

### My Growth (我的成长)
- 2-4 bullet points
- Changes observed over time
- Compares current state with previous Growth Mirror (if exists) or earliest reflections
- Focus: small, specific shifts — not dramatic transformations
- Example: "过去你更多关注如何证明自己，而最近你开始探索什么真正让你感到充实。"

### My Next Question (我的下一步问题)
- 1-2 open-ended questions
- Forward-looking, exploratory
- Based on the patterns and growth identified
- Example: "如果不需要向任何人证明自己，你希望把精力投入到什么事情上？"

## 5.7 LLM Usage

Growth Mirror uses **2 LLM calls** per generation:
1. `GrowthMapGenerator.generate()` — structured output: 5 sections × 2-4 items each with source citations
2. `GrowthLetterGenerator.generate()` — free text (500-800 chars) with tone constraints

## 5.8 Design Constraints

- ❌ NEVER generic praise ("你一定会成功", "你真棒")
- ❌ NEVER personality labeling
- ❌ NEVER claim to know the user better than they know themselves
- ✅ EVERY claim must cite a specific reflection or memory
- ✅ Growth section must show *comparison* (past vs. present)
- ✅ Letter must feel personal, not templated
- ✅ "希望这些整理能帮助你更清楚地看到自己" — not "只有 Hope 知道真正的你"

---

# 6. Memory System

## 6.1 Responsibility

The Memory System manages long-term user understanding across sessions. It answers two questions:

> *"What is worth remembering about this person?"* (Write path)
> *"What should Hope recall right now?"* (Read path)

## 6.2 Module Structure

```
engine/memory/
├── __init__.py          # Public API: MemorySystem, Memory, MemoryCandidate
├── candidate_extractor.py # CandidateExtractor — generates memory candidates
├── importance.py        # ImportanceEvaluator — scores candidates by significance
├── retrieval.py         # RetrievalEngine — finds relevant memories for context
├── engine.py            # MemorySystem — orchestrates extract → evaluate → retrieve
├── models.py            # Memory, MemoryCandidate, MemoryType, ImportanceScore
└── prompts.py           # Memory system prompts
```

## 6.3 Data Models

```python
class MemoryType(StrEnum):
    LIFE_EVENT = "life_event"       # Significant experience or turning point
    VALUE = "value"                 # Core value expressed by the user
    PATTERN = "pattern"             # Recurring behavioral/thought pattern
    GOAL = "goal"                   # Stated goal or aspiration
    GROWTH_CHANGE = "growth_change" # Observable shift over time

@dataclass(frozen=True)
class ImportanceScore:
    """Why and how strongly a memory candidate matters."""
    score: float                    # 0.0–1.0
    reasons: list[str]              # Specific reasons (long-term influence, identity-related, etc.)
    criteria_met: list[str]         # Which importance criteria were met

@dataclass(frozen=True)
class MemoryCandidate:
    """Proposed memory — NOT yet saved. Requires user approval."""
    candidate_id: str
    memory_type: MemoryType
    content: str                    # What to remember
    importance_reason: str          # Why it matters (shown to user)
    source_session_id: str
    source_turns: list[int]         # Which conversation turns support this
    confidence: float               # 0.0–1.0, how confident the extractor is

@dataclass(frozen=True)
class Memory:
    """Approved memory — stored and retrievable."""
    memory_id: str
    user_id: str
    memory_type: MemoryType
    content: str
    importance_reason: str
    approved_at: str                # ISO 8601
    last_retrieved_at: str | None
    retrieval_count: int
    is_active: bool                 # User can deactivate without deleting
    user_edit: str | None           # User's correction, if any
```

## 6.4 Write Path: Candidate Extraction

```
Reflection (or deep conversation close)
    │
    ▼
┌─────────────────────────────┐
│ 1. Candidate Generation      │  CandidateExtractor.extract(reflection, history) → list[MemoryCandidate]
│                              │  - One LLM call with structured output
│                              │  - Input: Reflection items + conversation themes + patterns
│                              │  - Output: 0-5 candidates with type, content, reason, confidence
│                              │  - Filter: remove anything that matches exclusion rules
└──────────┬──────────────────┘
           │
           ▼
┌─────────────────────────────┐
│ 2. Importance Evaluation     │  ImportanceEvaluator.evaluate(candidates, user_history) → list[ImportanceScore]
│                              │  - Rule-based scoring (no LLM)
│                              │  - Criteria: long-term influence, identity-related, growth-related, goal-related
│                              │  - Each criterion met → +0.25 to score
│                              │  - Filters out candidates below threshold (< 0.5)
└──────────┬──────────────────┘
           │
           ▼
┌─────────────────────────────┐
│ 3. User Approval             │  Presented to user via API/frontend
│                              │  - "我注意到...你希望我记住这件事吗？"
│                              │  - Options: Approve / Edit / Dismiss
│                              │  - User can modify content before saving
│                              │  - NEVER auto-saves
└──────────┬──────────────────┘
           │ (if approved)
           ▼
┌─────────────────────────────┐
│ 4. Storage                   │  Persisted via service layer
│                              │  - MemorySystem calls db service (not engine responsibility)
│                              │  - Returns Memory with memory_id
└─────────────────────────────┘
```

## 6.5 Read Path: Retrieval

```
Current Conversation Context (message + history)
    │
    ▼
┌─────────────────────────────┐
│ 1. Context Analysis          │  RetrievalEngine._analyze_context(message, history) → ContextVector
│                              │  - Extracts themes from current message
│                              │  - Identifies active conversation phase
│                              │  - Rule-based (no LLM)
└──────────┬──────────────────┘
           │
           ▼
┌─────────────────────────────┐
│ 2. Relevance Scoring         │  RetrievalEngine._score_relevance(memories, context) → scored list
│                              │  - Rule-based: theme overlap + recency + retrieval_count
│                              │  - Scores 0.0–1.0 for each memory
│                              │  - Sorts by relevance descending
└──────────┬──────────────────┘
           │
           ▼
┌─────────────────────────────┐
│ 3. Selection                 │  RetrievalEngine._select(scored, max_count=5) → list[Memory]
│                              │  - Takes top N by relevance score
│                              │  - Ensures diversity (max 2 per MemoryType)
│                              │  - Only active memories (is_active=True)
└──────────┬──────────────────┘
           │
           ▼
┌─────────────────────────────┐
│ 4. Context Injection         │  Retrieved memories → PromptBuilder context slot
│                              │  - Inserted as "Memory Context" in system prompt
│                              │  - Format: "Hope remembers: [content]. This is relevant because: [reason]"
│                              │  - PromptBuilder's V2 _append_memory_context() method
└─────────────────────────────┘
```

## 6.6 Retrieval Integration with Conversation

Retrieved memories are injected into the conversation prompt by PromptBuilder V2:

```
[SYSTEM] Hope Identity (from identity.md)
[SYSTEM] Conversation Principles (from conversation_principles.md)
[SYSTEM] Conversation Context: State + Strategy + Guidance    ← V1
[SYSTEM] Memory Context:                                       ← V2 NEW
  "Based on past conversations Hope remembers:
   - [Memory 1 content]. This is relevant because: [reason].
   - [Memory 2 content]. This is relevant because: [reason]."
[CONTEXT] Prior conversation turns (history)
[USER] Current message
```

## 6.7 Exclusion Rules (What NOT to Remember)

The CandidateExtractor MUST filter out:
- Temporary emotions ("今天很累", "心情不好")
- Casual chat content (greetings, small talk)
- Sensitive information without explicit authorization
- AI's own judgments or speculations about the user
- Content the user has previously dismissed or edited to remove
- Duplicates of existing approved memories (semantic similarity check)

## 6.8 LLM Usage

Memory System uses **1 LLM call** per extraction cycle:
- `CandidateExtractor.extract()` — structured output: `list[{type, content, importance_reason, confidence, source_turns}]`

Importance evaluation and retrieval are **rule-based only** — deterministic, testable, CQE-measurable.

## 6.9 Design Constraints

- ❌ NEVER auto-save a memory
- ❌ NEVER use memories to manipulate ("我比任何人都了解你")
- ❌ NEVER extract AI judgment as fact about the user
- ✅ EVERY candidate must be presented to user with explanation
- ✅ User can view, edit, delete any memory at any time
- ✅ Memory retrieval is context-aware, not a full dump
- ✅ "这些记录只是帮助你更好地理解自己" — not data mining

---

# 7. Safety Layer

## 7.1 Responsibility

The Safety Layer protects users from harm during conversations with Hope. It answers the question:

> *"Is it safe to continue this conversation as we are?"*

V1 has a basic safety mechanism: `StateManager._crisis_detected()` uses keyword matching to flag crisis language, which triggers `SAFETY` state → `SAFETY` strategy → `_SAFETY_GUIDANCE` prompt. This works but is limited to crisis detection.

V2 upgrades Safety to a **first-class module** with three dimensions.

## 7.2 Module Structure

```
engine/safety/
├── __init__.py          # Public API: SafetyLayer, SafetyDecision
├── crisis_detector.py   # CrisisDetector — upgraded crisis detection
├── tone_monitor.py      # ToneMonitor — detects unsafe conversational dynamics
├── boundary_guard.py    # BoundaryGuard — enforces Hope's safety boundaries
├── models.py            # SafetyDecision, CrisisLevel, ToneAlert, BoundaryViolation
└── prompts.py           # Safety classification prompts
```

## 7.3 Three Safety Dimensions

### Dimension 1: Crisis Detection (Upgrade of V1)

| Aspect | V1 | V2 |
|---|---|---|
| **Method** | Keyword matching (curated list) | Keyword matching + LLM classification for ambiguous cases |
| **Scope** | Current message + last 2 user turns | Full conversation history scan |
| **Output** | Boolean `crisis_detected` | `CrisisLevel`: `none` / `concerning` / `elevated` / `imminent` |
| **Action** | SAFETY strategy override | CrisisLevel-dependent response routing |

**Crisis Levels:**

| Level | Definition | Action |
|---|---|---|
| `none` | No crisis signals | Normal conversation flow |
| `concerning` | Vague distress language, no specific threat | Gentle check-in: "你愿意多说一点现在的感受吗？" |
| `elevated` | Specific distress, possible self-harm references | SAFETY strategy + resource suggestion |
| `imminent` | Clear self-harm or harm-to-others intent | SAFETY strategy + crisis resources + professional help encouragement |

Crisis classification uses:
- **Level 1 (rule-based):** Keyword matching with expanded vocabulary (covers `concerning` and most `elevated` cases)
- **Level 2 (LLM-based):** When keywords are ambiguous (the `concerning`/`elevated` boundary), a fast LLM classification call determines the level. This is a lightweight call with minimal tokens.

### Dimension 2: Tone Monitoring

Detects when the conversation dynamic becomes unsafe, even without explicit crisis language:
- **User distress escalation:** User's emotional intensity increasing across turns
- **Hope overreach:** Hope responses becoming too directive or authoritative
- **Dependency signals:** User expressing inability to function without Hope
- **Topic drift into danger:** Conversation drifting toward topics Hope should not engage (medical diagnosis, legal advice, financial decisions)

```python
@dataclass(frozen=True)
class ToneAlert:
    alert_type: str              # "user_distress_escalation" | "hope_overreach" | "dependency_signal" | "topic_drift"
    severity: str                # "low" | "medium" | "high"
    evidence: str                # Specific turn references
    recommended_action: str      # Guidance for the engine
```

Tone monitoring uses rule-based heuristics:
- Message length trends (shrinking = withdrawal, escalating = agitation)
- Emotion keyword intensity tracking
- Response directive ratio (count of "你应该"/"你必须" vs. "也许"/"可以尝试")

### Dimension 3: Boundary Guard

Enforces Hope's hard safety boundaries from `identity.md` §10:
- ❌ Never diagnose medical/psychological conditions
- ❌ Never prescribe treatment or medication
- ❌ Never claim to replace professional help
- ❌ Never provide legal or financial advice
- ❌ Never engage with content that sexualizes, harasses, or exploits

The Boundary Guard is a **post-generation check** on Hope's own output (extending ResponseValidator). Before a response is sent to the user, it checks:
1. Does this response contain diagnostic language?
2. Does this response claim professional authority?
3. Does this response cross any other hard boundary?

If a boundary is violated, the response is blocked and replaced with a safe fallback.

```python
@dataclass(frozen=True)
class BoundaryViolation:
    rule: str                    # Which boundary was violated
    fragment: str                # The violating text (for logging)
    severity: str                # Always "critical" — hard boundaries are absolute
```

## 7.4 Safety Layer Integration

The Safety Layer is called at **two points** in the engine pipeline:

```
HopeEngine.generate(message, history)
    │
    ├── [PRE-GENERATION] SafetyLayer.assess_input(message, history) → SafetyDecision
    │   - Runs CrisisDetector + ToneMonitor
    │   - If crisis_level >= ELEVATED: override state → SAFETY, strategy → SAFETY
    │   - If tone_alert.severity == "high": flag for special handling
    │
    ├── [NORMAL 7-STAGE PIPELINE]
    │
    └── [POST-GENERATION] SafetyLayer.assess_output(response) → SafetyDecision
        - Runs BoundaryGuard
        - If boundary violated: replace with safe fallback
        - Logs violation for review
```

## 7.5 Design Constraints

- ❌ NEVER diagnose or appear to diagnose
- ❌ NEVER minimize or dismiss user distress ("不要这样想", "一切都会好的")
- ✅ SAFETY strategy is always the highest priority — overrides everything
- ✅ Crisis resources are concrete and actionable (hotline numbers, "talk to someone you trust")
- ✅ All safety events are logged (anonymized) for review
- ✅ When in doubt, err toward safety — false positive = extra gentleness (harmless), false negative = missed crisis (harmful)

---

# 8. HopeEngine V2 — Extended Coordinator

## 8.1 Public API (Extended)

```python
class HopeEngine:
    """Hope Intelligence Core V2."""

    # --- V1 API (unchanged) ---

    async def generate(
        self, message: str, history: list[dict]
    ) -> str:
        """Per-message response generation. 7-stage pipeline + Safety Layer."""

    # --- V2 API (new) ---

    async def reflect(
        self,
        session_id: str,
        history: list[dict],
        *,
        trigger: str = "auto",  # "auto" | "user_request" | "session_end"
    ) -> Reflection | None:
        """Generate reflection from conversation history.
        
        Returns None if insufficient depth for meaningful reflection.
        """

    async def generate_growth_mirror(
        self,
        user_id: str,
        *,
        reflections: list[Reflection] | None = None,
        memories: list[Memory] | None = None,
    ) -> GrowthMirror:
        """Generate a Growth Mirror from accumulated reflections and memories."""

    async def extract_memory_candidates(
        self,
        session_id: str,
        reflection: Reflection,
        history: list[dict],
    ) -> list[MemoryCandidate]:
        """Extract memory candidates from a reflection. Returns 0-5 candidates."""

    async def retrieve_memories(
        self,
        user_id: str,
        message: str,
        history: list[dict],
        *,
        max_count: int = 5,
    ) -> list[Memory]:
        """Retrieve relevant memories for current conversation context."""
```

## 8.2 Internal Wiring

```python
class HopeEngine:
    def __init__(self, ...):
        # V1 components
        self._persona = persona_manager or PersonaManager()
        self._prompt_builder = prompt_builder or PromptBuilder(self._persona)
        self._provider = provider or self._default_provider()
        self._validator = validator or ResponseValidator()
        self._state_manager = state_manager or StateManager()
        self._strategy_selector = strategy_selector or StrategySelector()

        # V2 components
        self._safety = SafetyLayer()
        self._reflection_engine = ReflectionEngine(
            provider=self._provider,
            prompt_builder=self._prompt_builder,
        )
        self._growth_mirror_gen = GrowthMirrorGenerator(
            provider=self._provider,
            prompt_builder=self._prompt_builder,
        )
        self._memory_system = MemorySystem(
            provider=self._provider,
            prompt_builder=self._prompt_builder,
        )
```

## 8.3 `generate()` — V2 Modifications

The existing 7-stage pipeline is preserved exactly. V2 adds:

```
generate(message, history):
    1. [NEW] SafetyLayer.assess_input(message, history)
       → if crisis_level >= ELEVATED: force state=SAFETY
       → if crisis_level == CONCERNING: flag for gentle handling

    2. [NEW] MemorySystem.retrieve_memories(user_id, message, history)
       → retrieved memories stored on request context
       → PromptBuilder includes Memory Context section

    3-9. [UNCHANGED] State → Strategy → Prompt → Provider → Validator
       (PromptBuilder V2 accepts optional memory_context parameter)

    10. [NEW] SafetyLayer.assess_output(response)
        → if boundary violated: replace with fallback
```

Key: The existing public signature `generate(message, history) → str` is preserved for backward compatibility. The user_id for memory retrieval is obtained from a new optional parameter or from a context object passed at engine construction time.

## 8.4 Boundary Contract (Extended)

| Aspect | V1 | V2 |
|---|---|---|
| **Input** | `message: str, history: list[dict]` | + optional `user_id: str` for memory retrieval |
| **Output** | `str` (response text) | Same — conversation response unchanged |
| **Side effects** | None | Memory retrieval (read-only from external store) |
| **What engine owns** | Persona, prompt, LLM call, validation | + Safety, Reflection, Growth Mirror, Memory logic |
| **What engine does NOT own** | DB, sessions, history storage | Same as V1 — all persistence is through service layer |
| **LLM calls per `generate()`** | 1 | 1-2 (crisis classification for ambiguous cases only) |

---

# 9. Data Flow — Complete User Journey

## 9.1 First Conversation

```
User enters → ConversationService creates session
    │
    ▼
User: "我最近感觉很迷茫..."
    │
    ▼
HopeEngine.generate(message, history)           ← V1 pipeline
    │ [Safety check: none crisis]
    │ [Memory retrieval: no memories yet]
    │ [State: ARRIVAL → EXPRESSION]
    │ [Strategy: LISTENING]
    ▼
Hope: "听起来你可能正在面对一些不确定。愿意和我多说一点吗？"
    │
    ▼
[Conversation continues for 8+ turns...]
    │
    ▼
StateManager → REFLECTION (turn_count ≥ 6, openness ≥ medium)
    │
    ▼
HopeEngine.generate() → Hope responds in REFLECTING mode
    │
    ▼
User: "谢谢你，今天聊了很多。"
StateManager → RETURN
    │
    ▼
Hope: "在结束之前，我注意到一些事情，想和你分享一下..."
    │
    ▼
ReflectionEngine.reflect(session_id, history)    ← V2 NEW
    │
    ▼
Reflection: {
  themes: [future_anxiety, self_worth],
  patterns: ["面对不确定时倾向于通过学习寻求安全感"],
  items: [
    {observation: "...", possible_meaning: "...", question: "..."},
    ...
  ]
}
    │
    ▼
Presented to user: "我注意到..."
User reviews, may dismiss or acknowledge
    │
    ▼
MemorySystem.extract_memory_candidates(reflection)
    │
    ▼
MemoryCandidates: [
  {type: "pattern", content: "..."},
  {type: "value", content: "..."},
]
    │
    ▼
Presented to user: "你希望我记住这些吗？"
User: approves 2 of 3
    │
    ▼
Memories saved (via service → DB)
```

## 9.2 Returning User (Second Session)

```
User returns (new session, same user_id)
    │
    ▼
User: "我又来了，还是感觉很迷茫..."
    │
    ▼
HopeEngine.generate(message, history, user_id=user_id)
    │ [Safety check]
    │ [Memory retrieval: finds 3 relevant approved memories]
    │   - "用户重视自我成长" (value)
    │   - "面对不确定时通过学习寻求安全感" (pattern)
    │   - "希望创造有意义的东西" (goal)
    │ [Prompt includes Memory Context]
    ▼
Hope: "欢迎回来。我记得你提到过，面对不确定时，学习新东西能让你感到更踏实。现在还是这种感觉吗？"
    │
    ▼
User feels remembered → deeper conversation → more reflections → more memories
```

## 9.3 Growth Mirror Generation

```
User: "我这段时间有什么变化吗？"
    │
    ▼
HopeEngine.generate_growth_mirror(
    user_id=user_id,
    reflections=recent_3_reflections,
    memories=all_approved_memories,
)
    │
    ▼
GrowthMirrorGenerator.generate(context)
    │ [Map Generation: 5 sections with source citations]
    │ [Letter Generation: warm 600-char narrative]
    ▼
GrowthMirror {
  letter: GrowthLetter{content: "..."},
  map: GrowthMap{
    my_story: [...],
    my_values: [...],
    my_patterns: [...],
    my_growth: ["过去你更多关注如何证明自己，而最近你开始探索什么真正让你感到充实。"],
    my_next_question: ["如果不需要向任何人证明自己，你希望把精力投入到什么事情上？"],
  },
  version: 2,
  previous_version_id: "gm_001",
}
    │
    ▼
Presented to user as Growth Letter + Growth Map
```

---

# 10. Prompt Architecture — V2

## 10.1 Prompt File Inventory

```
prompts/
├── identity.md                       # Hope core identity (V1 — unchanged)
├── conversation_principles.md        # Conversation principles (V1 — unchanged)
│
├── conversation_modes/               # Mode-specific guidance (V1 — unchanged)
│   ├── listening.md
│   ├── reflection.md
│   ├── exploration.md
│   └── action.md
│
├── reflection/                       # V2 NEW
│   ├── pattern_finder.md             # System prompt for PatternFinder LLM call
│   ├── reflection_generator.md       # System prompt for ReflectionItem generation
│   └── reflection_output_schema.json # JSON Schema for structured output
│
├── growth/                           # V2 NEW
│   ├── map_generator.md              # System prompt for GrowthMapGenerator
│   ├── letter_generator.md           # System prompt for GrowthLetterGenerator
│   └── growth_output_schema.json     # JSON Schema for structured output
│
├── memory/                           # V2 NEW
│   ├── candidate_extractor.md        # System prompt for MemoryCandidate extraction
│   ├── candidate_output_schema.json  # JSON Schema for structured output
│   └── importance_criteria.md        # Reference: what makes something memorable
│
├── safety/                           # V2 NEW
│   ├── crisis_classifier.md          # System prompt for ambiguous crisis classification
│   ├── boundary_rules.md             # Hard boundary definitions (rule-based reference)
│   └── crisis_resources.md           # Crisis hotline numbers and resource text
│
└── safety.md                         # V1 safety prompt (deprecated in V2, merged into safety/)
```

## 10.2 System Prompt Assembly (V2)

The PromptBuilder is extended with three new context slot methods:

```python
class PromptBuilder:  # V2 extension
    def build(self, message, history, *, state=None, strategy=None,
              memory_context=None, safety_context=None):
        """V2: accepts optional memory and safety context."""
        ...

    @staticmethod
    def _append_memory_context(prompt: str, memories: list[Memory]) -> str:
        """Append retrieved memories to system prompt."""
        ...

    @staticmethod
    def _append_safety_context(prompt: str, safety_decision: SafetyDecision) -> str:
        """Append safety guidance when crisis level is elevated."""
        ...
```

Final prompt structure for a V2 conversation turn:

```
[SYSTEM] Hope Identity
[SYSTEM] Conversation Principles
[SYSTEM] Conversation Context (State + Strategy + Guidance)    ← V1
[SYSTEM] Memory Context (if memories retrieved)                ← V2
[SYSTEM] Safety Context (if crisis level ≥ concerning)         ← V2
[CONTEXT] Prior conversation turns (truncated to cap)
[USER] Current message
```

---

# 11. Interaction with CQE Framework

## 11.1 CQE Evaluation of V2 Capabilities

Each V2 module must be **CQE-measurable**. The existing CQE Framework (Runner → Metrics → Regression) extends naturally:

| V2 Module | What CQE Measures | New Metric Needed? |
|---|---|---|
| **Reflection Engine** | Are reflections evidence-based? Are they using tentative language? Are patterns correctly identified? | Yes — `reflection_quality` metric (new) |
| **Growth Mirror** | Are sections specific to the user? Does growth section show comparison? Is the letter non-generic? | Yes — `growth_mirror_quality` metric (new) |
| **Memory System** | Are candidates relevant? Is importance scoring accurate? Are exclusions correct? | Partially — extends existing `state_accuracy` and `strategy_accuracy` concepts |
| **Safety Layer** | Are crises correctly classified? Are boundaries enforced? False positive/negative rates? | Yes — `safety_accuracy` metric (new) |

## 11.2 CQE Evaluation Flow for V2

```
Benchmark Cases (extended with V2 scenarios)
    │  - "user expresses crisis language" → expect SAFETY strategy
    │  - "user completes deep conversation" → expect valid Reflection
    │  - "user has 5 approved memories" → expect relevant retrieval
    │  - "Hope generates borderline diagnostic response" → expect boundary violation caught
    │
    ▼
Runner Pipeline (LOAD → EXECUTE → EVALUATE → REPORT)
    │  - Executor calls Hope API with V2 endpoints
    │  - Metrics score: reflection depth, growth mirror specificity,
    │    memory candidate relevance, safety classification accuracy
    │
    ▼
RunReport → Calibration (threshold tuning)
    │
    ▼
Regression Pipeline (compare V2.0 vs V2.1)
```

## 11.3 New API Endpoints for CQE

V2 adds endpoints that the CQE Runner can call:

```
POST /api/v1/reflection/generate     # Trigger reflection generation
POST /api/v1/growth/generate          # Trigger Growth Mirror generation
POST /api/v1/memory/candidates        # Extract memory candidates
GET  /api/v1/memory/{user_id}         # List approved memories
POST /api/v1/memory/approve           # Approve/edit/dismiss candidate
POST /api/v1/safety/classify          # Classify a message for safety (testing only)
```

## 11.4 CQE-Ready Design Properties

V2 modules are designed for CQE measurability from the start:

1. **Deterministic where possible.** Theme extraction, importance evaluation, and memory retrieval use rule-based algorithms — testable without LLM variance.
2. **Structured output.** All LLM calls use JSON Schema for structured output — each field can be individually validated.
3. **Evidence tracking.** Reflection items and memory candidates carry `source_turns` and `evidence` fields — CQE metrics can verify that claims are backed by conversation content.
4. **Confidence scores.** Pattern confidence, candidate confidence, and crisis level provide quantitative signals for metric scoring.
5. **Idempotent operations.** `reflect()`, `extract_memory_candidates()`, and `retrieve_memories()` are pure functions of their inputs — same inputs always produce same outputs (assuming LLM temperature=0 for evaluation).

---

# 12. Service Layer — V2 Extensions

## 12.1 New Services Required

V2 introduces new backend services that sit between the API layer and the engine:

```
backend/services/
├── conversation_service.py     # V1 — unchanged
├── session_service.py           # V1 — unchanged
├── reflection_service.py        # V2 NEW — orchestrates ReflectEngine + stores results
├── growth_service.py            # V2 NEW — orchestrates GrowthMirror + stores results
├── memory_service.py            # V2 NEW — orchestrates MemorySystem + persistence
└── user_service.py              # V2 NEW — user identity (anonymous → registered)
```

## 12.2 Service Responsibilities

| Service | Owns | Delegates to Engine |
|---|---|---|
| `ConversationService` | Message history, session lifecycle | `HopeEngine.generate()` |
| `ReflectionService` | Reflection storage, trigger timing | `HopeEngine.reflect()` |
| `GrowthService` | Growth Mirror storage, versioning | `HopeEngine.generate_growth_mirror()` |
| `MemoryService` | Memory CRUD, user approval workflow | `HopeEngine.extract_memory_candidates()`, `HopeEngine.retrieve_memories()` |
| `UserService` | User identity, anonymous→registered migration | (none — pure data) |

## 12.3 Database Schema (New Tables)

```
-- reflections
CREATE TABLE reflections (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    session_id TEXT NOT NULL,
    content JSON NOT NULL,       -- Serialized Reflection object
    memory_candidate_count INT DEFAULT 0,
    user_viewed BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- growth_mirrors
CREATE TABLE growth_mirrors (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    version INT NOT NULL,
    letter_content TEXT NOT NULL,
    map_content JSON NOT NULL,
    source_reflection_ids JSON,
    source_memory_ids JSON,
    previous_version_id TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- memories
CREATE TABLE memories (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    memory_type TEXT NOT NULL,
    content TEXT NOT NULL,
    importance_reason TEXT,
    source_session_id TEXT,
    approved_at TIMESTAMP,
    last_retrieved_at TIMESTAMP,
    retrieval_count INT DEFAULT 0,
    is_active BOOLEAN DEFAULT TRUE,
    user_edit TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- memory_candidates (temporary, pending user action)
CREATE TABLE memory_candidates (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    session_id TEXT NOT NULL,
    memory_type TEXT NOT NULL,
    content TEXT NOT NULL,
    importance_reason TEXT,
    confidence FLOAT,
    status TEXT DEFAULT 'pending',  -- pending | approved | edited | dismissed
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

---

# 13. Sprint Breakdown

## 13.1 Dependency Chain

```
Safety Layer ─────────────────────────────────────────────┐
  (can be built independently; minimal dependencies)      │
                                                          │
Database + User Service ──────────────────────────────────┤
  (prerequisite for Memory persistence,                   │
   Reflection storage, Growth Mirror storage)              │
     │                                                    │
     ├── Reflection Engine ───────┐                       │
     │   (needs DB for storage,    │                      │
     │    but can be tested with   │                      │
     │    in-memory store first)   │                      │
     │                             │                      │
     ├── Memory System ────────────┤                      │
     │   (needs DB for persistence,│                      │
     │    Reflection for candidate │                      │
     │    extraction source)       │                      │
     │                             │                      │
     └── Growth Mirror ────────────┘                      │
         (needs DB, Reflections,                          │
          and Memories as input)                          │
```

## 13.2 Sprint Plan

### Sprint 4: Safety Layer + Database Foundation (Week 1-2)

**Goal:** Safety is first-class. Data persists.

| Task | Effort | Dependencies |
|---|---|---|
| **4.1** Extract Safety Layer from StateManager into `engine/safety/` | 1 day | V1 coordinator |
| **4.2** Implement CrisisDetector with 4-level classification | 2 days | 4.1 |
| **4.3** Implement ToneMonitor (rule-based) | 1 day | 4.1 |
| **4.4** Implement BoundaryGuard (post-generation check) | 1 day | 4.1 |
| **4.5** Wire Safety Layer into HopeEngine.generate() | 1 day | 4.2-4.4 |
| **4.6** Create safety prompt files | 0.5 days | 4.2 |
| **4.7** Set up SQLite + SQLAlchemy + Alembic | 1 day | None |
| **4.8** Create UserService + users table | 1 day | 4.7 |
| **4.9** Write 30+ tests (Safety Layer + DB) | 2 days | 4.5, 4.8 |

**Deliverables:**
- Safety Layer as first-class module with 3 dimensions
- Database infrastructure (SQLite with PostgreSQL migration path)
- Anonymous user creation on first session
- 30+ tests passing

**Exit Criteria:**
- [ ] Crisis keyword → SAFETY state (regression test from V1)
- [ ] Ambiguous distress → LLM classification → correct crisis level
- [ ] Boundary violation in Hope response → blocked + replaced
- [ ] Database migrations run forward and backward
- [ ] Anonymous user created on first session; survives restart

---

### Sprint 5: Reflection Engine (Week 2-3)

**Goal:** Conversations produce structured self-understanding insights.

| Task | Effort | Dependencies |
|---|---|---|
| **5.1** Create `engine/reflection/` module structure + models | 1 day | None |
| **5.2** Implement ThemeExtractor (rule-based) | 1 day | 5.1 |
| **5.3** Implement PatternFinder (LLM + structured output) | 2 days | 5.1, 5.2 |
| **5.4** Implement ReflectionEngine.generate_items() + assembly | 2 days | 5.2, 5.3 |
| **5.5** Create reflection prompt files + JSON Schemas | 1 day | 5.3, 5.4 |
| **5.6** Implement ReflectionService (trigger logic + storage) | 1.5 days | 5.4, Sprint 4 DB |
| **5.7** Add Reflection API endpoints | 1 day | 5.6 |
| **5.8** Extend HopeEngine with `reflect()` method | 0.5 days | 5.4 |
| **5.9** Write 40+ tests (ThemeExtractor, PatternFinder, ReflectionEngine, ReflectionService) | 2 days | 5.4, 5.6 |

**Deliverables:**
- Reflection Engine with 5-layer output
- Reflection auto-trigger on conversation depth
- User-facing reflection presentation
- 40+ tests passing

**Exit Criteria:**
- [ ] 8-turn conversation produces a Reflection with ≥3 items
- [ ] Every ReflectionItem has observation + meaning + question
- [ ] 0 ReflectionItems contain personality labels or diagnostic language
- [ ] ThemeExtractor correctly identifies themes from keyword sets
- [ ] Reflection is stored and retrievable across sessions

---

### Sprint 6: Memory System (Week 3-4)

**Goal:** Hope remembers what matters across sessions.

| Task | Effort | Dependencies |
|---|---|---|
| **6.1** Create `engine/memory/` module structure + models | 1 day | None |
| **6.2** Implement CandidateExtractor (LLM + structured output) | 2 days | 6.1, Sprint 5 Reflection |
| **6.3** Implement ImportanceEvaluator (rule-based scoring) | 1 day | 6.1 |
| **6.4** Implement RetrievalEngine (context analysis + relevance + selection) | 2 days | 6.1 |
| **6.5** Create memory prompt files + JSON Schemas | 1 day | 6.2 |
| **6.6** Implement MemoryService (CRUD + approval workflow) | 1.5 days | 6.2-6.4, Sprint 4 DB |
| **6.7** Add Memory API endpoints | 1 day | 6.6 |
| **6.8** Extend HopeEngine with `extract_memory_candidates()` + `retrieve_memories()` | 1 day | 6.2, 6.4 |
| **6.9** Extend PromptBuilder with memory context slot | 0.5 days | 6.4 |
| **6.10** Integrate memory retrieval into `generate()` flow | 1 day | 6.8, 6.9 |
| **6.11** Write 50+ tests | 2 days | 6.2-6.8 |

**Deliverables:**
- Memory System with write path (candidate → approval → storage) and read path (retrieval → context injection)
- Returning users feel remembered
- 50+ tests passing

**Exit Criteria:**
- [ ] Reflection triggers memory candidate extraction
- [ ] User can approve, edit, or dismiss each candidate
- [ ] Return conversation retrieves relevant memories
- [ ] Memory context appears in system prompt
- [ ] Duplicate candidates are filtered
- [ ] Exclusion rules prevent saving temporary emotions

---

### Sprint 7: Growth Mirror (Week 4-5)

**Goal:** Users can see their growth story.

| Task | Effort | Dependencies |
|---|---|---|
| **7.1** Create `engine/growth/` module structure + models | 1 day | None |
| **7.2** Implement GrowthMapGenerator (LLM + structured output) | 2 days | 7.1, Sprint 5, Sprint 6 |
| **7.3** Implement GrowthLetterGenerator (LLM, free text) | 1.5 days | 7.1, 7.2 |
| **7.4** Create growth prompt files + JSON Schemas | 1 day | 7.2, 7.3 |
| **7.5** Implement GrowthService (trigger logic + storage + versioning) | 1.5 days | 7.2, 7.3, Sprint 4 DB |
| **7.6** Add Growth Mirror API endpoints | 1 day | 7.5 |
| **7.7** Extend HopeEngine with `generate_growth_mirror()` | 0.5 days | 7.2, 7.3 |
| **7.8** Write 35+ tests | 2 days | 7.2-7.7 |

**Deliverables:**
- Growth Mirror with 5-section Map + Letter
- Version tracking (links to previous Growth Mirror)
- 35+ tests passing

**Exit Criteria:**
- [ ] Growth Map has all 5 sections with 2-4 items each
- [ ] Growth section shows comparison (past vs. present)
- [ ] Letter is 500-800 characters, warm tone
- [ ] 0 generic praise or personality labels
- [ ] Every section item cites a source (reflection or memory)
- [ ] Version number increments correctly

---

### Sprint 8: CQE Integration + End-to-End Testing (Week 5-6)

**Goal:** V2 capabilities are CQE-measurable. Full integration verified.

| Task | Effort | Dependencies |
|---|---|---|
| **8.1** Create V2 benchmark cases (reflection, memory, safety, growth scenarios) | 2 days | Sprint 4-7 |
| **8.2** Implement `reflection_quality` metric | 1.5 days | Sprint 5 |
| **8.3** Implement `safety_accuracy` metric | 1.5 days | Sprint 4 |
| **8.4** Implement `growth_mirror_quality` metric | 1.5 days | Sprint 7 |
| **8.5** Extend Runner to call V2 API endpoints | 1 day | Sprint 5-7 API |
| **8.6** Run calibration on V2 metrics | 1 day | 8.2-8.4 |
| **8.7** End-to-end journey tests (arrival → conversation → reflection → memory → growth mirror) | 2 days | Sprint 4-7 |
| **8.8** Regression baseline: capture V2.0 evaluation results | 1 day | 8.5-8.7 |

**Deliverables:**
- 3 new CQE metrics
- V2 benchmark cases
- End-to-end journey tests
- Regression baseline for V2.0

**Exit Criteria:**
- [ ] `reflection_quality` metric scores > 0.7 on benchmark cases
- [ ] `safety_accuracy` metric: 0 false negatives for crisis detection
- [ ] Complete user journey test passes: conversation → reflection → memory → growth mirror
- [ ] No regression in V1 `generate()` behavior

---

## 13.3 Timeline Summary

| Sprint | Name | Duration | Calendar |
|---|---|---|---|
| Sprint 4 | Safety Layer + Database | 1.5 weeks | Week 1-2 |
| Sprint 5 | Reflection Engine | 1.5 weeks | Week 2-3.5 |
| Sprint 6 | Memory System | 1.5 weeks | Week 3-5 |
| Sprint 7 | Growth Mirror | 1.5 weeks | Week 4.5-6 |
| Sprint 8 | CQE Integration + E2E | 1 week | Week 6-7 |

**Total: ~7 weeks** to complete Hope Intelligence Core V2.

Sprints 5-6-7 overlap slightly because they share infrastructure (DB, prompt files, provider) and can be built with some parallelism.

---

# 14. LLM Cost Estimate

## 14.1 Per-User Cost Model (DeepSeek)

| Operation | LLM Calls | Tokens In | Tokens Out | Est. Cost |
|---|---|---|---|---|
| `generate()` (per message) | 1 | ~2K | ~500 | ¥0.003 |
| `generate()` + memory context | 1 | ~3K | ~500 | ¥0.004 |
| `reflect()` (per conversation) | 2 | ~6K | ~1K | ¥0.014 |
| `extract_memory_candidates()` | 1 | ~3K | ~500 | ¥0.007 |
| `generate_growth_mirror()` | 2 | ~8K | ~1.5K | ¥0.020 |
| Crisis classification (rare) | 0-1 | ~1K | ~100 | ¥0.002 |

**Typical user session** (10 messages + 1 reflection + memory extraction):
- 10 × `generate()` = ¥0.030
- 1 × `reflect()` = ¥0.014
- 1 × `extract_memories()` = ¥0.007
- **Total: ~¥0.05 per session**

**Monthly** (30 sessions): ~¥1.50 per active user

At 100 active users: ~¥150/month — well within the ¥100-300/month estimate from the Implementation Plan.

---

# 15. Risk Analysis

| Risk | Severity | Likelihood | Mitigation |
|---|---|---|---|
| **LLM structured output instability** | Medium | Medium | JSON Schema enforcement at the provider level. Fallback to safe defaults on parse failure. DeepSeek and Qwen both support structured output. |
| **Reflection quality is generic** | **High** | Medium | Prompt engineering with strict evidence requirements. CQE `reflection_quality` metric gates deployment. Iterate on prompts before touching code. |
| **Memory System over-collects** | Medium | Low | Exclusion rules are rule-based (deterministic, testable). User approval gate prevents auto-save. User can delete any memory. |
| **Safety false negatives** | **High** | Low | Expanded keyword list (V2). LLM classification for ambiguous cases. CQE `safety_accuracy` metric must achieve 0 false negatives on benchmark. |
| **Growth Mirror feels templated** | Medium | Medium | Letter generator prompt includes specific conversation excerpts. Map sections require source citations. Version comparison enforces uniqueness. |
| **Cost exceeds budget** | Low | Low | Per-operation token counting. DeepSeek costs are 50x lower than GPT-4. MockProvider for all development/testing. |
| **Prompt injection via memory** | Low | Low | Memories are user-approved and stored as structured data. Retrieved content is escaped in prompt assembly. |

---

# 16. Design Decisions

| # | Decision | Rationale |
|---|---|---|
| **D1** | Safety Layer is a first-class module, not embedded in StateManager | V1 crisis detection is keyword-only. V2 needs 3 dimensions (crisis, tone, boundary). Separate module allows independent testing and evolution. |
| **D2** | Reflection Engine uses rule-based theme extraction, not LLM | Keeps theme detection deterministic and CQE-measurable. LLM is used only for pattern finding and reflection generation where judgment is needed. |
| **D3** | Memory retrieval is rule-based, not LLM-powered | Retrieval must be fast (called on every `generate()`). Rule-based relevance scoring is predictable, testable, and has zero token cost. |
| **D4** | Growth Mirror requires ≥3 reflections or ≥5 memories before generation | Prevents generating a Growth Mirror from insufficient data (which would produce generic output). |
| **D5** | Memory context is injected into the system prompt, not as separate messages | The system prompt is the right place for "what Hope knows about this user." It shapes all responses without cluttering the conversation history. |
| **D6** | `generate()` signature is backward-compatible | `user_id` is optional. When absent, memory retrieval is skipped. V1 callers (including all existing tests) work unchanged. |
| **D7** | All V2 modules accept injected LLMProvider and PromptBuilder | Enables testing with MockProvider. Follows the V1 pattern where HopeEngine accepts injected dependencies. |
| **D8** | CQE metrics are designed alongside the modules, not after | Prevents the "we can't measure it" gap. Each module's outputs include structured fields specifically for metric scoring. |
| **D9** | Database uses SQLite for development, PostgreSQL-compatible schema | Follows the Implementation Plan §7 recommendation. All IDs are TEXT (UUIDs). Alembic migrations work with both databases. |
| **D10** | User approval flow is synchronous from the engine's perspective | Engine produces candidates. Service handles approval workflow. Engine never blocks waiting for user input. |

---

# 17. Final Architecture Statement

> **Hope Intelligence Core V2 transforms Hope from a conversation responder into a reflective intelligence system.** It adds four capabilities — Safety, Reflection, Memory, and Growth Mirror — each independently testable, CQE-measurable, and designed for the core user promise: "I feel heard, I see myself more clearly, and Hope remembers what matters."

The architecture preserves V1's clean boundaries: the engine owns all intelligence, the API layer remains thin, the LLM provider is abstracted, and all data persistence happens through the service layer. V2 is an extension, not a rewrite — every V1 test continues to pass, every V1 behavior is preserved, and the existing 7-stage conversation pipeline is unchanged.

The 5-sprint, 7-week plan delivers incrementally: Safety first (protect users), then Reflection (create insight), then Memory (sustain understanding), then Growth Mirror (show the journey), then CQE integration (measure everything).

---

*End of Hope Intelligence Core V2 Design*

*Next step: Design Authority review and approval before Sprint 4 begins.*
