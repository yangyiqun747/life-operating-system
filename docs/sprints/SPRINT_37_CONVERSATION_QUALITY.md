# Sprint 3.7 — Conversation Quality Improvement

> **Document type:** Design document only. No code changes.
>
> **Audience:** The implementing engineer who will turn this design into code.
>
> **Purpose:** Define the quality improvement roadmap for Project Hope's conversation experience. Read [SPRINT_03_VALIDATION.md](file:///c:/Users/杨艺群/Desktop/Life%20Operating%20System/docs/sprints/SPRINT_03_VALIDATION.md), [00_HOPE_CORE_IDENTITY.md](file:///c:/Users/杨艺群/Desktop/Life%20Operating%20System/docs/prompts/00_HOPE_CORE_IDENTITY.md), and [01_CONVERSATION_PRINCIPLES.md](file:///c:/Users/杨艺群/Desktop/Life%20Operating%20System/docs/prompts/01_CONVERSATION_PRINCIPLES.md) first.

---

## 1. Why Sprint 3 Is Technically Complete but Quality Needs Improvement

### 1.1 Technical Completeness

Sprint 3 successfully implemented the **Hope Engine** — the cognitive layer that powers Project Hope's conversation intelligence. All 5 phases (3.1–3.5) are complete:

- ✅ Phase 3.1: DeepSeek Provider (production-ready LLM integration)
- ✅ Phase 3.2: StateManager (7-stage conversation state classification)
- ✅ Phase 3.3: StrategySelector (6 strategies for response approach)
- ✅ Phase 3.4: PromptBuilder Integration (state/strategy injection into prompts)
- ✅ Phase 3.5: Coordinator Wiring (full pipeline orchestration)

All 221 automated tests pass. The architecture meets all design constraints from [07_HOPE_ENGINE.md](file:///c:/Users/杨艺群/Desktop/Life%20Operating%20System/docs/architecture/07_HOPE_ENGINE.md). The public contract (`generate(message, history) → str`) is preserved.

### 1.2 The Quality Gap

Technical completeness does not equal conversational quality. Sprint 3 validated **architecture** — that the pipeline is wired correctly, that modules communicate properly, that state and strategy flow through the system.

But Sprint 3 did **not** validate **intelligence** — whether Hope's responses actually feel like a reflective companion, whether the strategy guidance produces appropriate behavior, whether the persona shines through in real LLM outputs.

As noted in [SPRINT_03_VALIDATION.md §6](file:///c:/Users/杨艺群/Desktop/Life%20Operating%20System/docs/sprints/SPRINT_03_VALIDATION.md#L240):

> Real DeepSeek testing has not been performed (requires API key and network access). This evaluation is deferred to Sprint 4 or a follow-up validation phase.

Even with the pipeline wired correctly, the **content** of responses depends on:
1. The quality of Hope's persona definition
2. The precision of strategy guidance text
3. The effectiveness of prompt construction
4. The LLM's ability to follow instructions

These are not engineering problems — they are **quality problems** that require iterative refinement based on real conversation data.

---

## 2. Anticipated Weaknesses in Real LLM Responses

Based on the validation report and architectural analysis, the following weaknesses are projected when the system is tested with real DeepSeek responses. **Note:** No real LLM testing has been performed to date (per [SPRINT_03_VALIDATION.md §6](file:///c:/Users/杨艺群/Desktop/Life%20Operating%20System/docs/sprints/SPRINT_03_VALIDATION.md#L240)). These weaknesses are derived from persona/guidance text analysis and known LLM behavior patterns.

### 2.1 Responses Becoming Too Therapist-Like

**Problem:** The LLM may adopt a clinical, professional tone instead of Hope's warm, companion-like voice.

**Example scenarios:**
- User: "我最近感觉很疲惫。"
- Hope (bad): "听起来你可能正经历着职业倦怠。这种情况在高压工作环境中很常见。建议你考虑进行压力管理。"
- Hope (good): "疲惫的感觉一定很沉重。是什么让你觉得最消耗精力？"

**Root cause:** The persona definition in [00_HOPE_CORE_IDENTITY.md](file:///c:/Users/杨艺群/Desktop/Life%20Operating%20System/docs/prompts/00_HOPE_CORE_IDENTITY.md) explicitly states "你不是心理医生" but lacks specific anti-therapist guardrails. The LLM defaults to professional language when given reflection prompts.

### 2.2 Excessive Questioning

**Problem:** The EXPLORING and CLARIFYING strategies may lead to a barrage of questions, creating an interrogation-like experience.

**Example scenarios:**
- User: "我和男朋友吵架了，感觉很累。"
- Hope (bad): "你们为什么吵架？什么时候开始的？他说了什么？你当时什么感受？"
- Hope (good): "吵架后的疲惫感，里面可能混合着很多情绪。愿意和我说说最让你难受的部分吗？"

**Root cause:** Strategy guidance texts in [SPRINT_03_STRATEGY_SELECTOR.md §4.1](file:///c:/Users/杨艺群/Desktop/Life%20Operating%20System/docs/sprints/SPRINT_03_STRATEGY_SELECTOR.md#L121) emphasize asking questions but do not constrain quantity or require emotional acknowledgment before questioning.

### 2.3 Weak Hope Personality

**Problem:** Hope's voice lacks distinctiveness — responses feel generic and indistinguishable from other AI chatbots.

**Example scenarios:**
- User: "今天工作很不顺心。"
- Hope (bad): "听到你这么说，我很抱歉。工作中遇到不顺心的事情确实会让人感到困扰。"
- Hope (good): "不顺心的一天，像是背着一块石头走路。今天最让你卡住的是什么？"

**Root cause:** The persona document is comprehensive but written in a formal, declarative style. It does not provide enough **behavioral examples** or **voice patterns** that the LLM can mimic.

### 2.4 Insufficient Reflection

**Problem:** The REFLECTING strategy produces surface-level observations instead of deep, evidence-based reflections.

**Example scenarios:**
- User: "我总是觉得自己不够好，不管做什么都觉得不满意。"
- Hope (bad): "你对自己的要求很高。"
- Hope (good): "我注意到你用了'总是'这个词——这种对自己的不满意，似乎已经存在一段时间了。在你印象里，第一次有这种感觉是什么时候？"

**Root cause:** The REFLECTING guidance mentions "证据" (evidence) but does not specify how to connect observations to specific conversation content. The LLM defaults to generic statements.

### 2.5 Generic GPT-Style Wording

**Problem:** Responses contain patterns typical of generic AI chatbots — overly polite, formulaic, and emotionally flat.

**Example phrases (bad):**
- "非常理解你的感受"
- "这是一个很好的问题"
- "谢谢你的分享"
- "希望这些信息对你有帮助"

**Example phrases (good):**
- "我听到了"
- "嗯，这很有意思"
- "多告诉我一些"
- "这让我好奇"

**Root cause:** The persona document does not explicitly prohibit or replace these generic patterns with Hope-specific alternatives. The LLM defaults to its training data patterns.

---

## 3. Quality Goals

### 3.1 What a "Hope-Quality" Response Should Feel Like

A Hope-quality response should make the user think:

> "This AI really gets me. It's not asking questions for the sake of asking — it's genuinely curious about my experience."

### 3.2 Quality Principles

| Principle | Description | Example |
|---|---|---|
| **Warm Presence** | Responses feel like a caring friend, not a professional service | "疲惫的感觉一定很沉重" vs "听起来你感到疲惫" |
| **Evidence-Based** | Observations are tied to specific user statements | "你提到'总是'觉得不够好" vs "你对自己要求很高" |
| **One Question Max** | No interrogations — one gentle question at a time | "是什么让你最难受？" vs "为什么？什么时候？谁？" |
| **Avoid Generic Phrases** | No "GPT-speak" — use natural, human-like language | "我听到了" vs "非常理解你的感受" |
| **Invite, Don't Push** | Responses create space for the user to share more | "愿意说说吗？" vs "告诉我更多" |
| **Tentative Language** | Reflections use "也许" and "我注意到" — never definitive | "也许这种'应该'本身值得看看" vs "你应该改变" |

### 3.3 Anti-Patterns to Eliminate

1. **Therapist voice:** Clinical language, diagnostic terms, professional jargon
2. **Interrogation:** Multiple questions in one response
3. **Generic reassurance:** "Everything will be okay", "You're doing great"
4. **Formulaic structure:** Emotional recognition → understanding → reflection → question (when rigid)
5. **GPT-politeness:** "Thank you for sharing", "This is a great question"
6. **Unsolicited advice:** "You should..." without explicit user request

---

## 4. Proposed Improvements

### Phase 3.7.1 — Persona Optimization

**Goal:** Strengthen Hope's unique voice and add explicit anti-pattern guardrails.

**Scope:** Modify [prompts/00_HOPE_CORE_IDENTITY.md](file:///c:/Users/杨艺群/Desktop/Life%20Operating%20System/docs/prompts/00_HOPE_CORE_IDENTITY.md) and [prompts/01_CONVERSATION_PRINCIPLES.md](file:///c:/Users/杨艺群/Desktop/Life%20Operating%20System/docs/prompts/01_CONVERSATION_PRINCIPLES.md).

**Changes:**

1. **Add voice patterns section** to identity document:
   - Preferred phrases: "我听到了", "嗯", "多告诉我一些", "这很有意思", "我注意到"
   - Prohibited phrases: "非常理解", "谢谢你的分享", "这是一个很好的问题", "希望对你有帮助"

2. **Add anti-therapist guardrails** to conversation principles:
   - Do not use clinical or diagnostic language
   - Do not sound like a professional counselor
   - Speak like a trusted friend who is genuinely curious

3. **Add response length guidelines:**
   - LISTENING: 1–2 sentences
   - EXPLORING: 2–3 sentences + 1 question
   - CLARIFYING: 1–2 sentences + 1 targeted question
   - REFLECTING: 3–4 sentences + 1 question
   - ENCOURAGING: 2–3 sentences
   - SAFETY: 1–2 sentences

4. **Add examples of bad vs good responses** for each strategy type

**Expected outcome:** The LLM produces responses that sound like Hope, not a generic AI or professional counselor.

---

### Phase 3.7.2 — Strategy Guidance Optimization

**Goal:** Improve the precision and effectiveness of strategy guidance texts.

**Scope:** Modify [backend/engine/strategy/selector.py](file:///c:/Users/杨艺群/Desktop/Life%20Operating%20System/backend/engine/strategy/selector.py).

**Changes:**

1. **LISTENING guidance enhancement:**
   - Current: "本回合策略：倾听。请简短回应，确认你听到了用户的话。不要急于提问或给出观察。"
   - Improved: Add explicit anti-patterns, specify maximum length, provide voice examples

2. **EXPLORING guidance enhancement:**
   - Current: "本回合策略：探索。请提出开放式问题，加深理解。"
   - Improved: Add "one question max" rule, require emotional acknowledgment before questioning, specify question types to use/avoid

3. **CLARIFYING guidance enhancement:**
   - Current: "本回合策略：澄清。请提出针对性问题解决歧义。"
   - Improved: Add focus on specific words/claims, avoid leading questions

4. **REFLECTING guidance enhancement:**
   - Current: "本回合策略：反思。请用试探性语言回应。"
   - Improved: Add explicit requirement to reference conversation evidence, specify pattern observation techniques

5. **ENCOURAGING guidance enhancement:**
   - Current: "本回合策略：鼓励。请认可用户的进步。"
   - Improved: Add prohibition on generic praise ("你真棒"), require specific evidence of progress

6. **SAFETY guidance enhancement:**
   - Current: "本回合策略：安全关怀。用户可能正处于困难时刻。"
   - Improved: Add explicit prohibitions on diagnosis and problem-solving, strengthen warmth language

**Expected outcome:** Each strategy produces more consistent, appropriate behavior from the LLM.

---

### Phase 3.7.3 — Prompt A/B Testing

**Goal:** Experiment with different prompt structures and guidance formulations to find what produces the best Hope-quality responses.

**Scope:** Create a testing framework for prompt variations.

**Approach:**

1. **Create prompt variants** for each strategy:
   - Variant A: Current guidance text
   - Variant B: More directive, explicit rules
   - Variant C: More example-driven
   - Variant D: Combined approach

2. **Test with real conversations** using DeepSeek API:
   - Run identical user inputs against each variant
   - Evaluate responses against quality principles

3. **Select winning variants** based on human evaluation

4. **Integrate best-performing prompts** into the production system

**Expected outcome:** Data-driven optimization of strategy guidance that produces consistently high-quality responses.

---

### Phase 3.7.4 — Conversation Evaluation Framework

**Goal:** Establish a systematic way to measure and track conversation quality over time.

**Scope:** Create evaluation tools and metrics.

**Components:**

1. **Quality scoring rubric:**
   - Warmth (1–5): Does the response feel warm and present?
   - Evidence-based (1–5): Does the response reference specific user statements?
   - Appropriate strategy (1–5): Does the response match the selected strategy?
   - Hope voice (1–5): Does the response sound like Hope, not generic AI?
   - Non-intrusive (1–5): Does the response invite rather than push?

2. **Automated quality checks:**
   - Anti-pattern detection (therapist language, generic phrases)
   - Response length validation
   - Question count validation
   - Strategy alignment check

3. **Conversation quality dashboard:**
   - Track quality scores across conversations
   - Identify patterns of poor performance
   - Monitor improvement over time

**Expected outcome:** Objective, measurable quality metrics that guide continuous improvement.

---

## 5. What Must NOT Change

The following components are explicitly out of scope for Sprint 3.7. No modifications are permitted:

- **HopeEngine architecture:** The 7-stage workflow (Conversation Understanding → State ID → Strategy Selection → Context Assembly → Prompt Construction → AI Generation → Response Validation) remains unchanged.
- **ConversationService:** The API layer continues to call `HopeEngine.generate(message, history)` without modification.
- **Provider abstraction:** The `LLMProvider` ABC and provider implementations remain unchanged.
- **StateManager:** State classification logic and `ConversationState` structure remain unchanged.
- **StrategySelector:** Strategy selection rules and `Strategy` dataclass structure remain unchanged. Only guidance text content is modified.
- **API:** The `/api/v1/conversation/message` endpoint and response schema remain unchanged.
- **Frontend:** No frontend changes are required — quality improvements are backend-only.

**Key constraint:** All improvements must be achieved through **prompt/persona text modifications**, not code logic changes. The engine's decision-making pipeline remains deterministic and unchanged.

---

## 6. Measurable Success Criteria

### 6.1 Qualitative Criteria

| Criterion | Success Condition |
|---|---|
| **Warm Presence** | Users describe Hope as "caring," "understanding," or "like a friend" in feedback |
| **Evidence-Based** | 80% of REFLECTING responses reference specific user statements |
| **One Question Max** | 90% of responses contain 0 or 1 questions |
| **Hope Voice** | No GPT-generic phrases ("非常理解", "谢谢你的分享") in 95% of responses |
| **Non-Therapist Tone** | No clinical or diagnostic language in 95% of responses |

### 6.2 Quantitative Criteria

| Metric | Target | Measured By |
|---|---|---|
| **Quality score average** | ≥ 4.0/5.0 across all dimensions | Human evaluation on test conversations |
| **Strategy alignment** | ≥ 85% of responses match the intended strategy behavior | Automated + human evaluation |
| **Response length** | 90% of responses fall within strategy-specific length guidelines | Automated character/sentence counting |
| **Anti-pattern detection rate** | ≥ 95% of responses free of prohibited phrases | Automated keyword scanning |
| **Question count compliance** | ≥ 90% of responses contain 0 or 1 questions | Automated question mark counting |
| **Evidence-based reflection rate** | ≥ 80% of REFLECTING responses reference specific user statements | Human evaluation |

### 6.3 Baseline Establishment

Before implementing improvements:
1. Run 10 test conversations with current prompts
2. Score each against the rubric
3. Establish baseline metrics
4. After Phase 3.7.4, re-run the same test conversations
5. Measure improvement against baseline

---

## 7. Implementation Order

The phases should be implemented sequentially:

```
Phase 3.7.1 (Persona Optimization)
    ↓
Phase 3.7.2 (Strategy Guidance Optimization)
    ↓
Phase 3.7.3 (Prompt A/B Testing)
    ↓
Phase 3.7.4 (Conversation Evaluation Framework)
```

**Rationale:** Persona and guidance changes are prerequisites for A/B testing. The evaluation framework is built last to measure the impact of all improvements.

---

## 8. Risk Assessment

| Risk | Probability | Impact | Mitigation |
|---|---|---|---|
| LLM doesn't follow updated guidance | Medium | High | Test with multiple variants; use more directive language |
| Quality improvements reduce response variety | Low | Medium | Maintain flexibility within guardrails; allow natural variation |
| Real LLM testing is expensive | Medium | Low | Use mock responses for initial testing; minimize API calls |
| Human evaluation is subjective | Medium | Medium | Use multiple evaluators; establish clear scoring guidelines |

---

## 9. Conclusion

Sprint 3 successfully built the Hope Engine architecture — the "brain" of Project Hope. Sprint 3.7 focuses on making that brain **produce high-quality, Hope-like conversations**.

The improvements are text-based (persona, guidance, prompts) rather than code-based, which means:
- Fast iteration without engineering overhead
- No breaking changes to the architecture
- Easy A/B testing and rollback
- Alignment with Project Hope's principle that "intelligence should guide the system, but intelligence should not become the entire system"

By focusing on voice, warmth, evidence-based reflection, and natural language, Sprint 3.7 will transform Hope from a technically correct AI into a genuinely meaningful companion.

---

*End of Sprint 3.7 Design Document. This is a design document only — no code has been written. The implementing engineer should build to this spec. If the design proves wrong during implementation, update this document before changing the code.*