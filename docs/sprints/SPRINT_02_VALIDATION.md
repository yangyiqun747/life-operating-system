# Sprint 02 Validation Report

## Overview

Sprint 02 focused on refactoring the backend intelligence layer into the Hope Engine architecture without changing the user-facing experience.

The goal was not to add new product features, but to verify that the cognitive pipeline (PersonaManager → PromptBuilder → Provider → ResponseValidator) could replace the inline mock logic in `ConversationService` while preserving Sprint 01's response behavior exactly.

---

# Test Result

Status:

PASS ✅

Date:

2026-07-11

---

# 1. Test Environment

## Platform

```
OS:         Windows (win32)
Python:     3.13.9
pytest:     8.3.4
asyncio:    pytest-asyncio 0.25.2 (auto mode)
HTTP client: httpx 0.28.1
Web framework: FastAPI 0.115.6 + uvicorn 0.34.0
```

## Configuration

```
LLM_PROVIDER:          mock
PROMPTS_DIR:           <project_root>/prompts
MAX_CONVERSATION_HISTORY: 20
MAX_RESPONSE_TOKENS:   1024
```

## Test Discovery

```
testpaths:   backend/tests
asyncio_mode: auto
conftest:    backend/conftest.py (sys.path setup)
             backend/tests/conftest.py (shared fixtures)
```

## Components Under Test

```
backend/engine/
├── coordinator.py          (HopeEngine orchestrator)
├── persona/manager.py      (PersonaManager)
├── prompt/builder.py       (PromptBuilder)
├── provider/base.py        (LLMProvider ABC)
├── provider/mock.py        (MockProvider)
└── validator/response.py   (ResponseValidator)

backend/services/conversation_service.py  (refactored to delegate to HopeEngine)
prompts/identity.md                       (runtime persona)
prompts/conversation_principles.md        (runtime L-E-A-R-N guide)
```

---

# 2. Test Scenarios

## Scenario A — Unit Tests (Engine Internals)

Five test modules exercising each engine component in isolation:

| Module | Tests | Focus |
|---|---|---|
| `test_persona_manager.py` | 8 | Loading identity/principles, caching, reload, missing-file errors |
| `test_prompt_builder.py` | 11 | Message-list shape, history ordering, truncation, defensive filtering |
| `test_mock_provider.py` | 14 | Sprint 1 behavior parity, all 5 keyword categories, fallback rule |
| `test_response_validator.py` | 17 | Valid/invalid responses, length bounds, leaked-meta detection, immutability |
| `test_hope_engine.py` | 10 | Full pipeline, provider-failure fallback, history immutability, injection |

## Scenario B — Behavior Preservation (Sprint 1 Parity)

Verifies that the refactored MockProvider produces responses from the same keyword/fallback sets as the original inline logic:

- First user turn → `FALLBACK_RESPONSES`
- Subsequent turns with direction/anxiety/self-doubt/growth/greeting keywords → matching `KEYWORD_RESPONSES` category
- No keyword match → `FALLBACK_RESPONSES`
- First matching category wins on keyword overlap

## Scenario C — End-to-End API Flow

Standalone script (`verify_api_e2e.py`) drives the full stack:

```
POST /api/v1/conversation/session       → create session
POST /api/v1/conversation/message       → 3 turns (greeting, direction keyword, anxiety keyword)
GET  /api/v1/conversation/{id}/history  → verify 6 stored messages
```

Assertions confirm keyword routing works through the API layer, not just in unit tests.

## Scenario D — Failure Handling

Verifies the engine never leaves the user without a reply:

- Provider raises `ProviderError` → safe fallback returned
- Provider returns empty string → safe fallback returned
- Provider returns too-short response → safe fallback returned (not the garbage)
- Provider returns too-long response → truncated (salvageable)

---

# 3. Results

## Unit Test Run

```
============================= test session starts =============================
platform win32 -- Python 3.13.9, pytest-8.3.4, pluggy-1.5.0
plugins: anyio-4.10.0, asyncio-0.25.2
asyncio: mode=Mode.AUTO
collected 60 items

tests/test_engine/test_hope_engine.py ..........                                              [ 16%]
tests/test_engine/test_mock_provider.py ..............                                        [ 41%]
tests/test_engine/test_persona_manager.py ........                                            [ 55%]
tests/test_engine/test_prompt_builder.py ...........                                          [ 73%]
tests/test_engine/test_response_validator.py .................                                [100%]

======================== 60 passed, 1 warning in 3.77s ========================
```

**Summary:** 60 passed, 0 failed, 0 errors, 0 skipped. 1 deprecation warning (pre-existing Pydantic V2 `class Config` usage, unrelated to Sprint 2 changes).

## End-to-End API Verification

```
Session: b18eec92-abf3-4520-8338-43e06107bb27
Turn 1 (greeting, first turn -> fallback):
  我听到了你的表达。你能再多说一点吗？我很想更好地理解你现在的感受。
Turn 2 (mang mang keyword -> Direction category):
  也许我们可以先不急着找答案。你可以先说说，在你心里，一个理想的方向应该包含什么？
Turn 3 (ya li / lei keyword -> Pressure category):
  压力有时是一个信号，它在告诉我们某些事情可能超过了当前的承受范围。你觉得当下最让你喘不过气的是什么？

History: 6 messages stored

=== ALL ASSERTIONS PASSED ===
```

**Summary:** All 5 assertions passed. Keyword routing through the full API stack works correctly. User-facing behavior is preserved after the Sprint 2 refactor.

---

# 4. Passed Items

## 4.1 Architecture Refactor

Status:

PASS ✅

- `ConversationService` no longer contains mock response logic.
- All mock data migrated verbatim to `engine/provider/mock.py`.
- `ConversationService` delegates to `hope_engine.generate(message, prior_history)`.
- Hope Engine boundary contract holds: receives `(message, history)`, returns `str`, never touches DB/sessions/history storage.

## 4.2 Component Isolation

Status:

PASS ✅

- `PersonaManager` loads persona files from disk with caching and reload support.
- `PromptBuilder` assembles the correct message list (system + history + current) with truncation.
- `LLMProvider` abstract interface is implemented by `MockProvider`.
- `ResponseValidator` catches empty, too-short, too-long, and leaked-meta responses.
- `HopeEngine` orchestrates all four and handles provider failures gracefully.

## 4.3 Behavior Preservation

Status:

PASS ✅

- First-turn fallback rule preserved (verified by `test_first_message_returns_a_fallback`).
- All 5 keyword categories match correctly (verified by parametrized `test_keyword_matching_on_subsequent_turn`).
- First-matching-category-wins rule preserved (verified by `test_first_keyword_category_wins_on_overlap`).
- All mock response strings pass validation (verified by `test_all_mock_responses_pass_validation`).

## 4.4 Failure Resilience

Status:

PASS ✅

- Provider `ProviderError` → safe fallback returned.
- Empty provider response → safe fallback returned.
- Too-short provider response → safe fallback returned (not the garbage text).
- Too-long provider response → truncated and returned (salvageable).
- HopeEngine never mutates the caller's `history` argument (verified by `test_generate_does_not_mutate_history`).

## 4.5 API Contract Unchanged

Status:

PASS ✅

- `POST /api/v1/conversation/session` — unchanged shape.
- `POST /api/v1/conversation/message` — unchanged request/response.
- `GET /api/v1/conversation/{session_id}/history` — unchanged shape.
- `GET /api/v1/health` — unchanged.
- Frontend requires no changes.

## 4.6 Test Coverage

Status:

PASS ✅

- 60 tests across 5 test modules.
- 100% pass rate.
- Async tests run automatically via `asyncio_mode = auto`.
- Shared fixtures (`prompts_dir`, `tmp_prompts_dir`, `fake_persona_manager`) enable both real-file and isolated-temp-dir testing.

---

# 5. Observed Limitations

The following limitations are **known and intentional** — they are Sprint 2 scope boundaries, not defects.

## Architectural

- **No real LLM.** Only `MockProvider` is shipped. DeepSeek/OpenAI/Qwen providers are not wired.
- **No Conversation State Manager.** Stages 1–2 of the 7-stage workflow (Conversation Understanding, State ID) are deferred to Sprint 3.
- **No Strategy Selector.** Stage 3 (Strategy Selection) is deferred to Sprint 3. No LEARN-state-based prompt variation exists.
- **No streaming.** `generate()` returns the full response at once.

## Data & Persistence

- **No database.** Conversations and sessions live in-memory. Server restart loses all state.
- **No Memory System.** Hope cannot remember facts across conversations.
- **No Reflection Engine or Growth Mirror.** Not implemented (depend on persistence).

## Validation & Safety

- **Minimal response validation.** Only length, emptiness, and leaked-meta-prefix checks. No refusal detection, PII scrubbing, tone classification, or crisis-content safety classifier.
- **No authentication.** Anyone who can reach the server can create sessions.
- **No rate limiting.**

## Environment

- **1 deprecation warning** from Pydantic V2 (`class Config` in `settings.py`). Pre-existing from Sprint 1; not a Sprint 2 concern but should be migrated to `ConfigDict` before Pydantic V3.
- **pytest-asyncio fixture loop scope warning.** Harmless future-deprecation notice. Can be silenced by setting `asyncio_default_fixture_loop_scope = "function"` in `pytest.ini`.
- **PowerShell encoding.** Chinese characters sent via `Invoke-RestMethod` arrive corrupted at the backend. The Python `httpx` client (with `trust_env=False`) works correctly. This is a terminal limitation, not a code issue.

---

# 6. Conclusion

## Sprint 02 Validation

Status:

PASS ✅

Sprint 02 successfully validated the Hope Engine architecture refactor.

The cognitive pipeline (PersonaManager → PromptBuilder → Provider → ResponseValidator) now owns all conversation intelligence, while `ConversationService` retains session and history ownership. The boundary contract between the two is clean and enforced by tests.

**Critical achievement:** User-facing behavior is identical to Sprint 1. The same mock responses are produced via the same keyword/fallback selection rule — verified by 14 behavior-parity tests and a full end-to-end API script.

## Architectural Meaning

```
Sprint 01 validated:    Frontend → API → ConversationService → mock responses
Sprint 02 validated:    Frontend → API → ConversationService → HopeEngine → pipeline
```

The system is now architecturally ready for Sprint 3:
- A real LLM provider can be added as a single new file implementing `LLMProvider`.
- Conversation State Manager and Strategy Selector can be slotted into the orchestrator without touching the service layer.
- No rewrite of existing components is required.

## Next Sprint Direction

Sprint 03 will likely include:

- DeepSeek provider integration (`engine/provider/deepseek.py`).
- Conversation State Manager (`engine/state/manager.py`).
- Strategy Selector (`engine/strategy/selector.py`).

**Key reference for Sprint 3:** [docs/sprints/SPRINT_02_CONTEXT_SUMMARY.md](SPRINT_02_CONTEXT_SUMMARY.md) — read before touching `backend/engine/`.

---

# End of Validation Report
