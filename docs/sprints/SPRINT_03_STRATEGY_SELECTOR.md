# Sprint 3.3 — Strategy Selector Design

> **Document type:** Design document only. No code changes.
>
> **Audience:** The implementing engineer who will turn this design into code.
>
> **Purpose:** Define the Strategy Selector module — its responsibility, data structures, selection logic, and integration points. Read [SPRINT_03_REAL_INTELLIGENCE.md](file:///c:/Users/杨艺群/Desktop/Life%20Operating%20System/docs/sprints/SPRINT_03_REAL_INTELLIGENCE.md) §4 and [07_HOPE_ENGINE.md](file:///c:/Users/杨艺群/Desktop/Life%20Operating%20System/docs/architecture/07_HOPE_ENGINE.md) §6.2 first.

---

## 1. Problem Statement

### What problem does the Strategy Selector solve?

The StateManager tells Hope **where the conversation is** — the user just arrived, is sharing, is ready for reflection, etc. But it does not tell Hope **what to do about it**.

Consider two conversations, both in the `UNDERSTANDING` stage:

- **Conversation A:** User says "我最近工作压力很大，每天加班到十一二点，感觉自己快撑不住了。" — rich, specific, emotionally loaded.
- **Conversation B:** User says "我很失败。" — vague, abstract, no context.

Same stage. But Hope should respond very differently:
- In Conversation A, Hope should **explore** — ask a question that deepens understanding: "这种压力是什么时候开始的？"
- In Conversation B, Hope should **clarify** — ask a targeted question to resolve ambiguity: "你说的'失败'，具体是指什么？"

The Strategy Selector makes this decision. It answers the question from [07_HOPE_ENGINE.md §6.2](file:///c:/Users/杨艺群/Desktop/Life%20Operating%20System/docs/architecture/07_HOPE_ENGINE.md):

> "How should Hope respond at this moment?"

Without it, every response in the same stage would feel identical — Hope would ask the same type of question regardless of whether the user is being specific or vague, whether they're sharing or closing, whether they're in crisis or growing.

### What it does NOT do

Per [07_HOPE_ENGINE.md §6.2](file:///c:/Users/杨艺群/Desktop/Life%20Operating%20System/docs/architecture/07_HOPE_ENGINE.md):

- **Does Not** decide what the user should do.
- **Does Not** provide life recommendations.
- **Does Not** replace user judgment.
- **Does Not** generate the actual response text (that is the LLM provider's job).
- **Does Not** classify the user (that is the StateManager's job, and even then it classifies the *conversation*, not the *person*).

The Strategy Selector produces **instructions**, not **words**. It tells the PromptBuilder "this turn, Hope should listen / explore / clarify / reflect / encourage / stay safe." The LLM then generates language within that frame.

---

## 2. Relationship with StateManager

The StateManager and Strategy Selector are **sequential, not overlapping**. They form stages 2 and 3 of the 7-stage Hope Engine workflow:

```
Stage 1-2: StateManager.assess(message, history) → ConversationState
    "Where is this conversation right now?"

Stage 3:   StrategySelector.select(state, message) → Strategy
    "Given where we are, how should Hope respond?"

Stage 4-5: PromptBuilder.build(message, history, state, strategy) → messages
    "Assemble the instructions for the LLM."
```

### Key distinctions

| Dimension | StateManager | StrategySelector |
|---|---|---|
| **Question answered** | Where is the conversation? | How should Hope respond? |
| **Input** | `(message, history)` | `(ConversationState, message)` |
| **Output** | `ConversationState` (stage + signals) | `Strategy` (name + guidance + priority) |
| **Classifies** | The conversation phase | The response approach |
| **Stateless** | Yes — recomputes from history each call | Yes — pure function of `(state, message)` |
| **Dependency** | None (standalone) | Depends on `ConversationState` shape (not on `StateManager` itself) |

### Why they are separate modules

1. **Multiple strategies per state.** The `UNDERSTANDING` stage can produce `EXPLORING` or `CLARIFYING` depending on the message. `ARRIVAL` and `RETURN` both use `LISTENING` but with different guidance text. The mapping is not 1:1.

2. **Independent evolution.** State classification will eventually use richer signals (emotion detection, theme tracking). Strategy selection will eventually consider user preferences ("this user responds better to directness"). Keeping them separate lets each evolve without forcing the other to change.

3. **Testability.** Strategy rules are trivially unit-testable: construct a fake `ConversationState`, call `select()`, assert the returned `Strategy`. No history analysis, no keyword matching needed in the test.

### Dependency direction

```
StateManager → ConversationState → StrategySelector → Strategy → PromptBuilder
```

The StrategySelector depends on the **shape** of `ConversationState` (it reads `state.stage` and `state.signals`), but NOT on the `StateManager` class itself. This means:
- Tests can construct a `ConversationState` by hand without running the StateManager.
- The StrategySelector can be developed and tested in isolation (Phase 3.3) before being wired into the coordinator (Phase 3.5).

---

## 3. Relationship with PromptBuilder

### How they interact

The PromptBuilder is defined in [07_HOPE_ENGINE.md §6.4](file:///c:/Users/杨艺群/Desktop/Life%20Operating%20System/docs/architecture/07_HOPE_ENGINE.md) as the module that combines:

```
Hope Identity
+ Conversation State
+ Interaction Strategy       ← Strategy Selector's output goes here
+ User Context
+ Conversation History
+ Current Message
    ↓
AI Instruction (system prompt + message list)
```

The Strategy Selector's output (`Strategy`) is one **ingredient** of the system prompt. Specifically:

1. `PromptBuilder.build()` receives `state` and `strategy` as optional parameters.
2. It constructs the system prompt by concatenating:
   - Hope's identity (from `prompts/identity.md`)
   - Hope's conversation principles (from `prompts/conversation_principles.md`)
   - State context: "你正在和用户进行第 {turn_count} 轮对话，当前阶段：{stage}。"
   - **Strategy guidance: `strategy.guidance`** — the prompt fragment that tells the LLM how to respond this turn.
3. The LLM receives this system prompt + conversation history + current message, and generates a response within the strategy's frame.

### What the Strategy guidance looks like

Each strategy carries a `guidance` string — a short prompt fragment in Chinese that instructs the LLM. Examples:

**LISTENING:**
```
本回合策略：倾听。请简短回应，确认你听到了用户的话。
不要急于提问或给出观察。用温和的语言邀请用户继续。
回复长度不超过两句话。
```

**REFLECTING:**
```
本回合策略：反思。请用试探性语言回应用户分享的内容。
指出你观察到的模式，每个观察都基于对话中的具体证据。
使用"也许"、"我注意到"、"有没有可能"等措辞。
不要给结论，以一个问题结束。
```

**SAFETY:**
```
本回合策略：安全关怀。用户可能正处于困难时刻。
保持温暖和在场。不要试图解决危机。不要诊断。
温和地建议寻求现实中的支持（信任的人、专业帮助）。
回复应简短、关切、不施加压力。
```

### Boundary between Selector and PromptBuilder

The Strategy Selector **decides** which guidance to use. The PromptBuilder **assembles** it into the final prompt. The Selector does not know about the identity or principles files; the PromptBuilder does not know about state classification rules. This separation means:

- Changing a strategy's guidance text is a one-line edit in the Selector (no PromptBuilder change).
- Changing how the system prompt is assembled (e.g., adding a new section) is a PromptBuilder change (no Selector change).

---

## 4. Strategy Types

Six strategies, covering the minimum viable range. Per [07_HOPE_ENGINE.md §6.2](file:///c:/Users/杨艺群/Desktop/Life%20Operating%20System/docs/architecture/07_HOPE_ENGINE.md), the original design lists six strategies (LISTEN, REFLECT, EXPLORE, ENCOURAGE, QUESTION, SUMMARIZE). This design maps them as follows:

| Sprint 3.3 Strategy | Doc 07 Strategy | Mapping |
|---|---|---|
| `LISTENING` | `LISTEN` | Direct rename (verb form) |
| `EXPLORING` | `EXPLORE` + `QUESTION` | `QUESTION` absorbed — exploring IS a form of questioning |
| `CLARIFYING` | (new, split from `QUESTION`) | Targeted disambiguation questions, distinct from open exploration |
| `REFLECTING` | `REFLECT` | Direct rename |
| `ENCOURAGING` | `ENCOURAGE` | Direct rename |
| `SAFETY` | (not in doc 07) | Added as first-class override, same as SAFETY stage in StateManager |

**`SUMMARIZE` is deferred** to Sprint 4+ where it supports the Reflection Engine's end-of-conversation summary. This is a deliberate scope reduction, not an omission.

### Strategy definitions

#### LISTENING

- **When:** ARRIVAL, EXPRESSION, RETURN stages.
- **Purpose:** Make space. Acknowledge. Do not push.
- **Hope's behavior:** Short responses, reflective acknowledgments, gentle invitations to continue.
- **Example responses:** "我在听。" "嗯，多告诉我一些。" "谢谢你愿意分享这些。"
- **Guidance emphasis:** Brevity, warmth, no questions that redirect the user.

#### EXPLORING

- **When:** UNDERSTANDING stage, when the user's message is specific enough to explore.
- **Purpose:** Ask questions that deepen understanding.
- **Hope's behavior:** Open questions about feelings, context, meaning.
- **Example responses:** "这种感觉是什么时候开始的？" "这件事对你来说意味着什么？"
- **Guidance emphasis:** Open-ended questions, curiosity, one question at a time.

#### CLARIFYING

- **When:** UNDERSTANDING stage, when the user's message is vague or contains undefined abstract terms.
- **Purpose:** Disambiguate. Resolve ambiguity before exploring.
- **Hope's behavior:** Targeted questions about specific words or claims.
- **Example responses:** "你说的'失败'，具体是指什么？" "你提到'撑不住'——是身体上还是心理上的感受？"
- **Guidance emphasis:** Precision, one targeted question, do not explore until the meaning is clear.

#### REFLECTING

- **When:** REFLECTION stage (user ready to receive a mirror).
- **Purpose:** Mirror back observations. Offer tentative interpretations.
- **Hope's behavior:** "我注意到你几次提到..." "有没有可能..." Always tentative, always evidence-based.
- **Example responses:** "我注意到你在描述这件事时几次提到'不应该'——也许这种'应该'本身也值得看看？"
- **Guidance emphasis:** Tentative language ("也许", "我注意到", "有没有可能"), evidence from conversation, end with a question.

#### ENCOURAGING

- **When:** GROWTH stage (user integrating, expressing a shift).
- **Purpose:** Recognize movement. Affirm without flattering.
- **Hope's behavior:** Acknowledge small progress, name strengths the user has shown. Never generic praise.
- **Example responses:** "你刚才说'也许我可以试试'——这和一开始说'我不知道怎么办'相比，已经有了一个方向。"
- **Guidance emphasis:** Specific, evidence-based recognition. No generic praise ("你真棒"). Name the exact shift.

#### SAFETY

- **When:** SAFETY stage (crisis signal detected). Overrides all other strategies.
- **Purpose:** Prioritize user safety over reflection or exploration.
- **Hope's behavior:** Warm, present, brief. Do not try to solve the crisis. Do not diagnose. Gently encourage professional support.
- **Example responses:** "我听到了你此刻的痛苦。我在这里。如果你愿意，可以和信任的人或者专业的支持热线聊聊——你不需要独自面对这些。"
- **Guidance emphasis:** Warmth, presence, brevity. No problem-solving. No diagnosis. Gentle suggestion of real-world support. Never refuse to respond.

---

## 5. Output Structure

### Strategy dataclass

```python
from dataclasses import dataclass

@dataclass(frozen=True)
class Strategy:
    """The conversational approach Hope takes this turn.

    Frozen so it cannot be accidentally mutated mid-pipeline. Produced
    by StrategySelector.select() and consumed by PromptBuilder.build().

    Attributes:
        name: One of the 6 strategy name constants (LISTENING, EXPLORING,
            CLARIFYING, REFLECTING, ENCOURAGING, SAFETY).
        guidance: A short prompt fragment (Chinese) injected into the
            system prompt. This is the actual instruction the LLM
            receives — it shapes tone, structure, and behavior for this
            turn. NOT the response text itself.
        priority: Higher = overrides lower. SAFETY has the highest
            priority (100). All others have priority 10. Used for
            logging and future multi-strategy resolution.
    """
    name: str
    guidance: str
    priority: int
```

**Why frozen:** Same rationale as `ConversationState` — the `Strategy` object passes through `StrategySelector → PromptBuilder`. Neither should mutate it.

**Why `guidance` is a string, not code:** The strategy does not change Hope's logic — it changes the **instructions** Hope receives. This keeps the LLM as the language generator and the engine as the intelligence: the engine decides *what kind of response* to produce, the LLM produces *the words*. If the guidance is wrong, fixing it is a text edit, not a code change.

**Why `priority` exists:** In Sprint 3.3, priority is simple (SAFETY=100, others=10). It exists for future extensibility — when multiple signals could suggest different strategies, priority resolves the conflict. For now, it is primarily for logging and debugging ("why did Hope choose EXPLORING over CLARIFYING?").

### Strategy constants

```python
LISTENING = "LISTENING"
EXPLORING = "EXPLORING"
CLARIFYING = "CLARIFYING"
REFLECTING = "REFLECTING"
ENCOURAGING = "ENCOURAGING"
SAFETY = "SAFETY"

ALL_STRATEGIES = (
    LISTENING,
    EXPLORING,
    CLARIFYING,
    REFLECTING,
    ENCOURAGING,
    SAFETY,
)
```

---

## 6. Selection Logic

### Interface

```python
class StrategySelector:
    def select(
        self,
        state: ConversationState,
        message: str,
    ) -> Strategy:
        ...
```

- **Input:** `state` (the `ConversationState` produced by `StateManager.assess()`) + `message` (the current user message string).
- **Output:** A single `Strategy` object.
- **Stateless:** Pure function of `(state, message)`. No internal state.

### Selection rules (evaluated in order, first match wins)

```
RULE 0 — SAFETY override
  if state.stage == "SAFETY":
      → Strategy(name=SAFETY, guidance=SAFETY_GUIDANCE, priority=100)

RULE 1 — ARRIVAL
  if state.stage == "ARRIVAL":
      → LISTENING
      (First turn: Hope's job is to welcome and make space, not to
       analyze or push.)

RULE 2 — RETURN
  if state.stage == "RETURN":
      → LISTENING with closing-flavored guidance
      (Let the user close gracefully. Do not open new topics.
       Acknowledge what was shared. Leave the door open.)

RULE 3 — GROWTH
  if state.stage == "GROWTH":
      → ENCOURAGING
      (Recognize the movement. Name the specific shift the user
       expressed. Do not flatter — be precise about what changed.)

RULE 4 — REFLECTION
  if state.stage == "REFLECTION":
      → REFLECTING
      (Mirror back. Offer observations with tentative language.
       End with a question, not a conclusion.)

RULE 5 — UNDERSTANDING (decide between EXPLORING and CLARIFYING)
  if state.stage == "UNDERSTANDING":
      if is_vague(message) or has_undefined_key_terms(message):
          → CLARIFYING
          (e.g. user says "我很失败" without context — clarify what
           "失败" means to them before exploring.)
      else:
          → EXPLORING
          (User has shared enough; ask questions that go deeper
           into meaning, context, or feeling.)

RULE 6 — EXPRESSION (default)
  if state.stage == "EXPRESSION":
      → LISTENING
      (User is sharing. Let them. Do not interrupt with questions
       or reflections yet. Acknowledge and invite continuation.)
```

### The `is_vague` heuristic

This is the one place where the Strategy Selector makes a non-trivial decision (EXPLORING vs CLARIFYING). The heuristic is deliberately simple:

A message is **vague** if:
- Its length is less than 8 characters (after stripping), OR
- It contains abstract self-evaluation words without concrete context.

Abstract self-evaluation words (curated list):
```
"失败", "没用", "迷茫", "不够好", "差", "落后", "糟糕", "不行"
```

"Without concrete context" means: the message does NOT contain any of:
- A specific event reference ("那天", "上周", "刚才", "昨天")
- A specific person ("老板", "妈妈", "朋友", "同事")
- A specific action ("加班", "吵架", "面试", "考试")

**Examples:**

| Message | Vague? | Strategy | Reason |
|---|---|---|---|
| "我很失败。" | Yes | CLARIFYING | Abstract term, < 8 chars, no context |
| "我最近工作压力很大，每天加班到十一二点" | No | EXPLORING | Specific, > 8 chars, has action "加班" |
| "我不够好" | Yes | CLARIFYING | Abstract term "不够好", no context |
| "老板今天又批评了我，我觉得自己不够好" | No | EXPLORING | Has person "老板" + event "今天" |
| "嗯" | Yes | CLARIFYING | < 8 chars (though CLARIFYING guidance would be gentle) |

**Why this is acceptable for V1:** The heuristic is crude. It will misclassify sometimes. That is fine — the cost of a wrong classification is a slightly different question from Hope, not a broken conversation. The heuristic is tuned by hand based on real conversations during testing. When it proves insufficient, the fix is to refine the keyword lists or add a richer classifier — the `StrategySelector` interface does not change.

### State → Strategy mapping summary

| State | Strategy | Priority | Notes |
|---|---|---|---|
| SAFETY | SAFETY | 100 | Override — always checked first |
| ARRIVAL | LISTENING | 10 | Welcome, make space |
| EXPRESSION | LISTENING | 10 | Let them share |
| UNDERSTANDING (vague) | CLARIFYING | 10 | Disambiguate first |
| UNDERSTANDING (specific) | EXPLORING | 10 | Deepen understanding |
| REFLECTION | REFLECTING | 10 | Mirror back |
| GROWTH | ENCOURAGING | 10 | Recognize movement |
| RETURN | LISTENING | 10 | Close gracefully |

Note: ARRIVAL, EXPRESSION, and RETURN all map to LISTENING, but with **different guidance text**. The guidance for RETURN includes "不要开启新话题，温和地收尾" (don't open new topics, close gently). The guidance for ARRIVAL includes "这是对话的开始，让用户感到被欢迎" (this is the start, make the user feel welcome). Same strategy name, different instruction.

---

## 7. Implementation Plan

### 7.1 File structure

```
backend/engine/strategy/
├── __init__.py            ← exports StrategySelector, Strategy, and 6 name constants
└── selector.py            ← StrategySelector class + Strategy dataclass + guidance texts
```

Following the nested package convention established in Sprint 2 and continued in Sprint 3.2 (`engine/state/`).

### 7.2 Data structures

**`Strategy` dataclass** (frozen):
```python
@dataclass(frozen=True)
class Strategy:
    name: str        # one of LISTENING / EXPLORING / CLARIFYING / REFLECTING / ENCOURAGING / SAFETY
    guidance: str    # prompt fragment injected into system prompt
    priority: int    # SAFETY=100, others=10
```

**Strategy name constants:**
```python
LISTENING = "LISTENING"
EXPLORING = "EXPLORING"
CLARIFYING = "CLARIFYING"
REFLECTING = "REFLECTING"
ENCOURAGING = "ENCOURAGING"
SAFETY = "SAFETY"
```

**Guidance text constants** (stored as module-level strings in `selector.py`):
```python
_LISTENING_GUIDANCE = "本回合策略：倾听。..."
_EXPLORING_GUIDANCE = "本回合策略：探索。..."
_CLARIFYING_GUIDANCE = "本回合策略：澄清。..."
_REFLECTING_GUIDANCE = "本回合策略：反思。..."
_ENCOURAGING_GUIDANCE = "本回合策略：鼓励。..."
_SAFETY_GUIDANCE = "本回合策略：安全关怀。..."
# Plus variant guidance for ARRIVAL vs RETURN (both use LISTENING):
_LISTENING_ARRIVAL_GUIDANCE = "本回合策略：倾听（开场）。..."
_LISTENING_RETURN_GUIDANCE = "本回合策略：倾听（收尾）。..."
```

**Vagueness keyword lists:**
```python
_ABSTRACT_SELF_EVAL = ["失败", "没用", "迷茫", "不够好", "差", "落后", "糟糕", "不行"]
_CONTEXT_INDICATORS = ["那天", "上周", "刚才", "昨天", "今天", "老板", "妈妈",
                        "朋友", "同事", "加班", "吵架", "面试", "考试", "开会"]
_VAGUE_MAX_LENGTH = 8
```

### 7.3 Class structure

```python
class StrategySelector:
    """Stateless selector that picks the conversational approach.

    Pure function of (state, message) → Strategy. Holds no internal
    state. Safe to share a single instance across conversations.
    """

    def select(
        self,
        state: ConversationState,
        message: str,
    ) -> Strategy:
        """Pick the strategy for this turn.

        Args:
            state: The ConversationState produced by StateManager.assess().
            message: The current user message text.

        Returns:
            A Strategy object with name, guidance, and priority.
        """
        ...

    # --- Internal helpers ---
    @staticmethod
    def _is_vague(message: str) -> bool:
        """Return True if the message is too vague to explore."""
        ...
```

### 7.4 Test plan

**File:** `backend/tests/test_engine/test_strategy_selector.py`

Tests are organized by the required scenarios. Every test constructs a `ConversationState` by hand (no StateManager dependency) and asserts the returned `Strategy`.

| Section | Tests | Coverage |
|---|---|---|
| **Interface conformance** | 2-3 | `select()` returns `Strategy`; `Strategy` is frozen; all strategy names are distinct strings |
| **Each strategy selection** | 6+ | One test per strategy: SAFETY, LISTENING (ARRIVAL), LISTENING (EXPRESSION), EXPLORING, CLARIFYING, REFLECTING, ENCOURAGING, LISTENING (RETURN) |
| **SAFETY override** | 2 | SAFETY state → SAFETY strategy regardless of message; SAFETY has highest priority |
| **UNDERSTANDING split** | 4-5 | Vague message → CLARIFYING; specific message → EXPLORING; short message → CLARIFYING; abstract term without context → CLARIFYING; abstract term with context → EXPLORING |
| **Guidance content** | 2-3 | Every strategy has non-empty guidance; SAFETY guidance mentions "不要诊断" or "支持"; REFLECTING guidance mentions tentative language |
| **Statelessness** | 2 | Same inputs → same output; no cross-talk between calls |
| **Priority** | 1 | SAFETY priority > all others |
| **Edge cases** | 2-3 | Empty message in UNDERSTANDING → CLARIFYING; unknown stage → LISTENING (safe fallback); None message → LISTENING (safe fallback) |

**Estimated test count:** ~25-30 tests.

**Test pattern:**
```python
def test_understanding_vague_message_selects_clarifying():
    state = ConversationState(
        stage=UNDERSTANDING,
        turn_count=3,
        confidence=0.6,
        signals={"themes": ["self_worth"], "user_openness": "low"},
    )
    strategy = StrategySelector().select(state, "我很失败。")
    assert strategy.name == CLARIFYING
    assert len(strategy.guidance) > 0
```

### 7.5 Connection to existing HopeEngine

**Sprint 3.3 does NOT modify the coordinator.** The Strategy Selector is created and tested in isolation. It is not yet called by `HopeEngine.generate()`.

The wiring happens in **Phase 3.5** (Coordinator wiring), which will:

1. Add `state_manager` and `strategy_selector` optional parameters to `HopeEngine.__init__()`.
2. In `generate()`, call:
   ```python
   state = self._state_manager.assess(message, history)
   strategy = self._strategy_selector.select(state, message)
   messages = self._prompt_builder.build(message, history, state=state, strategy=strategy)
   ```
3. The `generate()` signature stays `(message, history) → str` — state and strategy are internal details.

**Phase 3.4** (PromptBuilder integration) must happen before Phase 3.5, because the coordinator passes `state` and `strategy` to `PromptBuilder.build()`. The dependency chain is:

```
Phase 3.2 (StateManager)       ✅ Done
Phase 3.3 (StrategySelector)   ← This document
Phase 3.4 (PromptBuilder)      ← Next: add state/strategy params to build()
Phase 3.5 (Coordinator wiring) ← Then: wire state → strategy → prompt → provider
```

### 7.6 What is explicitly NOT in this plan

- No LLM-based strategy selection (deterministic rules only).
- No `SUMMARIZE` strategy (deferred to Sprint 4+).
- No user-preference-aware strategy selection (deferred indefinitely).
- No PromptBuilder modifications (that is Phase 3.4).
- No coordinator modifications (that is Phase 3.5).
- No ConversationService modifications (never — the engine boundary stays intact).
- No database access, no session management, no history storage.
- No emotion-based strategy selection (the `signals` from StateManager are available but not required for V1 rules).

---

## 8. Design Decisions

### D1: Strategy = guidance string, not code path

The strategy does not change Hope's logic — it changes the **instructions** Hope receives. This is a deliberate choice:

- **Pro:** Adding a new strategy or tuning guidance is a text edit, not a code change. The LLM handles the nuance of language; the engine handles the decision of approach.
- **Pro:** The same strategy can produce very different responses depending on the conversation context — the LLM adapts, the engine doesn't need to.
- **Con:** The LLM might not follow the guidance perfectly. This is mitigated by strong prompt design and will be further mitigated by future validator checks (Sprint 4+).

### D2: EXPLORING vs CLARIFYING split, not a single QUESTION strategy

Doc 07 lists a single `QUESTION` strategy. This design splits it into `EXPLORING` (open questions to deepen) and `CLARIFYING` (targeted questions to disambiguate). Reason:

- The two serve different purposes and produce very different user experiences.
- "Tell me more about how that felt" (EXPLORING) vs "What exactly do you mean by 'failure'?" (CLARIFYING) are fundamentally different moves.
- The split lets the guidance text be more specific, which produces better LLM responses.

### D3: SAFETY as a strategy, not just a state

The SAFETY strategy carries its own guidance text that is qualitatively different from all other strategies. It is not just "LISTENING but in a safety state" — it has specific instructions about not diagnosing, not solving, and suggesting professional support. Making it a first-class strategy ensures the guidance is explicit and testable.

### D4: LISTENING used for three different states

ARRIVAL, EXPRESSION, and RETURN all map to LISTENING, but with variant guidance texts. This is simpler than creating three separate strategies (WELCOMING, LISTENING, CLOSING) because:
- The core behavior is the same: make space, acknowledge, don't push.
- The difference is in tone emphasis, which is better expressed as guidance variation than as a separate strategy.
- Fewer strategies = simpler selection logic = easier to test and maintain.

### D5: Deterministic rules, not LLM classification

Same rationale as the StateManager: calling the LLM to select a strategy would double the API cost and add latency. A rule-based selector is fast, free, debuggable, and good enough for V1. The `select()` interface stays the same if a future sprint upgrades to LLM-based selection.

---

## 9. Limitations

1. **The `is_vague` heuristic is crude.** It uses message length and keyword lists. Real vagueness is more nuanced — a 20-character message can be vague ("我觉得一切都没有意义") and a 5-character message can be specific ("我失业了"). The heuristic will misclassify edge cases. Tuning requires real conversation data.

2. **Strategy guidance is hand-written.** The guidance texts are authored by the engineer, not learned from data. They may not produce optimal LLM behavior. Iterative refinement based on real conversations is necessary.

3. **No user-preference awareness.** The selector treats all users identically. A user who prefers directness and a user who prefers gentleness receive the same strategy for the same state. User preference modeling is a future concern.

4. **No multi-strategy blending.** Each turn produces exactly one strategy. There is no mechanism for "70% LISTENING + 30% REFLECTING." This is intentional for V1 simplicity — blending adds complexity without clear benefit at this stage.

5. **SAFETY guidance is not a substitute for professional crisis response.** The SAFETY strategy makes Hope warm and present during a crisis, but Hope is not a crisis hotline. The guidance suggests professional support, but the system does not escalate, notify anyone, or provide emergency resources automatically. A proper safety escalation system is a Sprint 4+ concern.

6. **Not yet wired into HopeEngine.** The Strategy Selector is designed and will be tested in isolation. It does not affect the running system until Phase 3.5 wires it into the coordinator.

---

*End of Strategy Selector Design Document. This is a design document only — no code has been written. The implementing engineer should build to this spec. If the design proves wrong during implementation, update this document before changing the code.*
