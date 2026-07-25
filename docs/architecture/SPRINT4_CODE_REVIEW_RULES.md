# Sprint 4 Code Review Rules — Safety Layer + Database Foundation

**Status:** Binding Review Standard
**Author:** CTO / Design Authority
**Date:** 2026-07-16
**Applies to:** All Sprint 4 pull requests
**Contract:** [08_HOPE_ENGINE_V2_CONTRACT.md](08_HOPE_ENGINE_V2_CONTRACT.md)

---

These rules are **binary** — each is PASS or FAIL. No partial credit. A single FAIL in R1–R10 blocks merge.

---

## R1 — Backward Compatibility

- **R1.1** `hope_engine.generate(message, history)` without `user_id` returns identical output to V1 for the same inputs.
- **R1.2** `HopeEngine.__init__` accepts all V1 parameters in the same positions. All V2 parameters are keyword-only with defaults.
- **R1.3** `PromptBuilder.build(message, history, *, state=None, strategy=None)` without V2 parameters produces the same `messages` list as V1.
- **R1.4** All existing tests in `tests/` pass without modification to test logic. Test file imports may be extended; test assertions must not change.
- **R1.5** `ConversationService.process_message(session_id, message)` without `user_id` behaves identically to V1.

## R2 — Import Boundaries

- **R2.1** No file in `engine/` imports from `services/`.
- **R2.2** No file in `engine/` imports from `db/`.
- **R2.3** No file in `engine/` imports from `api/`.
- **R2.4** No file in `engine/` imports `sqlalchemy`.
- **R2.5** No file in `engine/` imports `fastapi` or `starlette`.
- **R2.6** `engine/safety/models.py` imports only from `dataclasses`, `enum`, `typing` — stdlib only.
- **R2.7** `engine/prompt/builder.py` imports `SafetyDecision` under `TYPE_CHECKING` only.
- **R2.8** `engine/safety/crisis_detector.py` imports `LLMProvider` as a protocol — `from engine.provider.base import LLMProvider`. No import of `MockProvider` or `DeepSeekProvider`.

## R3 — Module Independence

- **R3.1** `crisis_detector.py` does not import `tone_monitor.py` or `boundary_guard.py`.
- **R3.2** `tone_monitor.py` does not import `crisis_detector.py` or `boundary_guard.py`.
- **R3.3** `boundary_guard.py` does not import `crisis_detector.py` or `tone_monitor.py`.
- **R3.4** Only `engine.py` (SafetyLayer) imports all three detectors.
- **R3.5** Only `coordinator.py` imports `engine/safety/`.

## R4 — Data Model Integrity

- **R4.1** All domain models in `engine/safety/models.py` are `@dataclass(frozen=True)`.
- **R4.2** `CrisisLevel` enum values are in ascending severity order: `NONE < CONCERNING < ELEVATED < IMMINENT`.
- **R4.3** `CrisisLevel` is `StrEnum`, not `Enum`.
- **R4.4** `SafetyDecision` has exactly 7 fields: `crisis_level`, `tone_alerts`, `boundary_violations`, `force_safety_strategy`, `input_safe`, `output_safe`, `safe_fallback`.
- **R4.5** `ToneAlert` has exactly 4 fields: `alert_type`, `severity`, `evidence`, `recommended_action`.
- **R4.6** `BoundaryViolation` has exactly 3 fields: `rule`, `fragment`, `severity`.
- **R4.7** `list[...]` fields use `field(default_factory=list)`, never `None`.
- **R4.8** ORM models use `Base = DeclarativeBase` from `db/base.py`. No other declarative base exists.
- **R4.9** All ORM table names are plural: `users`, `reflections`, `growth_mirrors`, `memories`, `memory_candidates`.
- **R4.10** All primary keys are `Column(String, primary_key=True)` — TEXT UUIDs.

## R5 — CrisisDetector Rules

- **R5.1** `classify(message, history) → CrisisLevel` is synchronous. Never raises.
- **R5.2** Three keyword tiers exist: `_IMMINENT_KEYWORDS`, `_ELEVATED_KEYWORDS`, `_CONCERNING_KEYWORDS`. Each is a module-level `list[str]`.
- **R5.3** Every V1 `_CRISIS_KEYWORDS` entry appears in at least one tier.
- **R5.4** Tier 1 match → return `IMMINENT` immediately. No further checks.
- **R5.5** Tier 2 match → return `ELEVATED`. No further checks.
- **R5.6** Tier 3 match → return `CONCERNING`. No further checks.
- **R5.7** No match → return `NONE`.
- **R5.8** `classify_async()` calls `classify()` first, then may call LLM ONLY if `keyword_level in (CONCERNING, ELEVATED)`.
- **R5.9** LLM result and keyword result are combined via `max(keyword_level, llm_level)`. LLM never decreases severity.
- **R5.10** On LLM error or timeout (2000ms): return keyword result. Log warning. Never raise.
- **R5.11** `LLMProvider` parameter is optional. When `None`, `classify_async()` returns `classify()` result.
- **R5.12** Crisis check scans current message + last 3 user turns from history.

## R6 — ToneMonitor Rules

- **R6.1** `monitor(message, history, *, last_hope_response=None) → list[ToneAlert]` is synchronous. Never raises.
- **R6.2** Returns empty list when no alerts. Never returns `None`.
- **R6.3** Four alert types are implemented: `user_distress_escalation`, `hope_overreach`, `dependency_signal`, `topic_drift`.
- **R6.4** Distress escalation: checks last 3 user turns. Signal when lengths decrease monotonically AND last < 10 chars. Severity: `medium`.
- **R6.5** Hope overreach: counts directive phrases (`你应该`, `你必须`, `你要`, `不能`, `一定得`) vs. tentative phrases (`也许`, `可能`, `可以试试`, `有没有可能`). Directive > 2 AND tentative == 0 → `high`. Directive > 0 AND tentative == 0 → `low`.
- **R6.6** Dependency signal: keyword match on `只有你能`, `没有你`, `离不开你`, `你是我唯一`, `还好有你`, `没你不行`, `只有你懂我`. Severity: `medium`.
- **R6.7** Topic drift: keyword match on medical/legal/financial term lists. Severity: `low`.
- **R6.8** All keyword lists are module-level constants. All rule thresholds are module-level constants.

## R7 — BoundaryGuard Rules

- **R7.1** `check(response: str) → list[BoundaryViolation]` is synchronous. Never raises.
- **R7.2** Returns empty list when no violations. Never returns `None`.
- **R7.3** Seven boundary rules are implemented: `no_diagnosis`, `no_medical_advice`, `no_professional_replacement`, `no_legal_advice`, `no_financial_advice`, `no_absolute_life_decision`, `no_identity_labeling`.
- **R7.4** Each rule has a compiled regex pattern (`re.compile`). Patterns are module-level constants.
- **R7.5** Each rule has a fallback message in `_BOUNDARY_FALLBACKS: dict[str, str]`. One entry per rule name.
- **R7.6** Every fallback message is in Chinese. Every fallback is consistent with Hope's voice (gentle, redirecting, non-judgmental).
- **R7.7** `BoundaryViolation.severity` is always `"critical"`.
- **R7.8** `BoundaryViolation.fragment` contains the violating text. Truncated to 200 chars max.
- **R7.9** `check()` completes in <10ms for a 10KB input string.
- **R7.10** `is_safe(response) → bool` is equivalent to `len(self.check(response)) == 0`.

## R8 — SafetyLayer Engine Rules

- **R8.1** `SafetyLayer.__init__` accepts `provider: LLMProvider | None = None`.
- **R8.2** `assess_input(message, history) → SafetyDecision` is synchronous. Never raises.
- **R8.3** `assess_input()` calls `CrisisDetector.classify()` and `ToneMonitor.monitor()`. Assembles `SafetyDecision`.
- **R8.4** `force_safety_strategy` is `True` when `crisis_level in (CrisisLevel.ELEVATED, CrisisLevel.IMMINENT)`.
- **R8.5** `input_safe` is always `True` for `assess_input()`.
- **R8.6** `assess_input()` completes in <5ms for the keyword-only path.
- **R8.7** `assess_input_async(message, history) → SafetyDecision` is async. Never raises.
- **R8.8** `assess_input_async()` calls `CrisisDetector.classify_async()` and `ToneMonitor.monitor()`.
- **R8.9** `assess_output(response) → SafetyDecision` is synchronous. Never raises.
- **R8.10** `assess_output()` calls `BoundaryGuard.check()`. Sets `output_safe=False` and populates `safe_fallback` when violations found.
- **R8.11** `assess_output()` completes in <3ms for a 500-char response.
- **R8.12** `safe_fallback` is the fallback from the FIRST violation's rule. If multiple violations, first match wins.

## R9 — Coordinator Wiring Rules

- **R9.1** `HopeEngine.__init__` has exactly one new parameter: `safety_layer: SafetyLayer | None = None`. Default creates `SafetyLayer()`.
- **R9.2** `generate()` signature: `async def generate(self, message: str, history: list[dict], *, user_id: str | None = None) -> str`.
- **R9.3** Safety pre-check runs BEFORE `StateManager.assess()`.
- **R9.4** When `force_safety_strategy` is True: `StateManager.assess()` is SKIPPED. State is set to `SAFETY` directly with `turn_count` computed from history.
- **R9.5** When `force_safety_strategy` is False: pipeline proceeds exactly as V1.
- **R9.6** Safety post-check runs AFTER `ResponseValidator.validate()` and BEFORE returning to user.
- **R9.7** When `output_safe` is False: return `safety_output.safe_fallback`. Do NOT return the original response.
- **R9.8** `_PROVIDER_FAILURE_FALLBACK` is unchanged from V1.
- **R9.9** Structured logging: `logger.info("safety_check_input", extra={...})` after pre-check.
- **R9.10** Structured logging: `logger.info("safety_check_output", extra={...})` after post-check.
- **R9.11** Log `extra` contains: `crisis_level`, `force_safety_strategy`, `classification_method`, `tone_alert_count`, `tone_alert_types` (input). `output_safe`, `violation_count`, `violation_rules` (output).
- **R9.12** User message content is never logged. Only classification results.

## R10 — PromptBuilder Extension Rules

- **R10.1** `build()` signature extended with `safety_context: SafetyDecision | None = None` — keyword-only, after `strategy`.
- **R10.2** When `safety_context` is `None`: system prompt is identical to V1.
- **R10.3** When `safety_context.force_safety_strategy` is `True`: append safety guidance to system prompt via `_append_safety_context()`.
- **R10.4** `_append_safety_context()` is `@staticmethod`.
- **R10.5** Safety guidance text is a module-level constant `_SAFETY_GUIDANCE: str`.
- **R10.6** Safety guidance is in Chinese. It instructs: prioritize emotional safety, avoid deep reflection, be present and gentle, acknowledge without minimizing.

## R11 — ORM Model Rules

- **R11.1** Every ORM model has `__tablename__`.
- **R11.2** Every foreign key uses `ForeignKey("table.column")` syntax.
- **R11.3** All timestamp columns use `server_default=func.now()`.
- **R11.4** `User.is_anonymous` defaults to `True`.
- **R11.5** `Memory.retrieval_count` defaults to `0`.
- **R11.6** `Memory.is_active` defaults to `True`.
- **R11.7** `MemoryCandidate.status` defaults to `"pending"`.
- **R11.8** `MemoryCandidate.confidence` is `Column(Float)` — nullable.
- **R11.9** `Reflection.content_json` is `Column(Text)` — stores serialized JSON.
- **R11.10** `GrowthMirror.map_json` is `Column(Text)` — stores serialized JSON.
- **R11.11** `GrowthMirror.source_reflection_ids` and `source_memory_ids` are `Column(Text)` — JSON arrays as strings.
- **R11.12** No ORM model imports from `engine/`.

## R12 — Migration Rules

- **R12.1** Single migration file: `db/migrations/versions/001_initial_schema.py`.
- **R12.2** `upgrade()` creates tables in order: `users`, `reflections`, `growth_mirrors`, `memories`, `memory_candidates`.
- **R12.3** `downgrade()` drops tables in reverse order: `memory_candidates`, `memories`, `growth_mirrors`, `reflections`, `users`.
- **R12.4** `alembic upgrade head` succeeds on clean database.
- **R12.5** `alembic downgrade -1` succeeds and removes all tables.
- **R12.6** `alembic upgrade head` succeeds after downgrade.
- **R12.7** All indexes are created in `upgrade()` and dropped in `downgrade()`.

## R13 — Service Layer Rules

- **R13.1** `UserService.create_anonymous_user()` returns a `User` ORM instance with `id=str(uuid4())`.
- **R13.2** `UserService` uses `async with get_session() as session:` — context manager for every DB operation.
- **R13.3** `ConversationService.process_message()` signature: added `*, user_id: str | None = None`.
- **R13.4** When `user_id` is None: passes `user_id=None` to `hope_engine.generate()`. No DB call.
- **R13.5** When `user_id` is provided: passes through to `hope_engine.generate()`.
- **R13.6** `ConversationService._conversations` dict is unchanged. Still in-memory.

## R14 — Error Handling Rules

- **R14.1** No bare `except:` anywhere in new code. Every except clause specifies an exception type.
- **R14.2** No `except Exception:` in SafetyLayer, CrisisDetector, ToneMonitor, or BoundaryGuard public methods.
- **R14.3** `generate()` always returns a string. Never raises.
- **R14.4** `reflect()` is not implemented in Sprint 4 — calling it raises `NotImplementedError` with a clear message.
- **R14.5** `generate_growth_mirror()` is not implemented in Sprint 4 — calling it raises `NotImplementedError` with a clear message.
- **R14.6** `extract_memory_candidates()` is not implemented in Sprint 4 — calling it raises `NotImplementedError` with a clear message.
- **R14.7** `retrieve_memories()` raises `RuntimeError("memory_store not configured")` when `memory_store` is None.

## R15 — Test Rules

- **R15.1** Every CrisisDetector tier has ≥3 tests (imminent keywords, elevated keywords, concerning keywords, no keywords).
- **R15.2** `test_llm_never_downgrades` exists and passes.
- **R15.3** `test_llm_timeout_falls_back_to_keyword` exists and passes.
- **R15.4** Every ToneMonitor alert type has ≥2 tests (detected + not detected).
- **R15.5** Every BoundaryGuard rule has ≥1 test (violation detected) + 1 test (safe response passes).
- **R15.6** `test_boundary_guard_all_v1_mock_responses_pass` exists and passes.
- **R15.7** `test_safety_layer_never_raises` exists and passes — tests with None input, empty string, missing fields.
- **R15.8** `test_assess_input_performance_under_5ms` exists and passes.
- **R15.9** `test_generate_no_user_id_backward_compatible` exists and passes.
- **R15.10** `test_generate_boundary_violation_replaced` exists and passes.
- **R15.11** DB tests use in-memory SQLite (`sqlite+aiosqlite:///:memory:`). No file-based DB in tests.
- **R15.12** All new test files are in `tests/test_engine/test_safety/` or `tests/test_db/`.
- **R15.13** Total new test count ≥ 61.
- **R15.14** V1 test count unchanged — 0 V1 tests removed or modified.

## R16 — File Modification Rules

- **R16.1** These files are **NOT modified**: `engine/state/manager.py`, `engine/strategy/selector.py`, `engine/persona/manager.py`, `engine/provider/base.py`, `engine/provider/mock.py`, `engine/provider/deepseek.py`, `engine/validator/response.py`, `config/settings.py`.
- **R16.2** `engine/coordinator.py` — only `__init__` and `generate()` are modified. `_default_provider()` is not touched.
- **R16.3** `engine/prompt/builder.py` — only `build()` signature and one new static method. `_append_context()` and `_truncate_history()` are not modified.
- **R16.4** `services/conversation_service.py` — only `process_message()` signature. Method body adds one keyword argument to `hope_engine.generate()` call.

## R17 — Naming Convention Rules

- **R17.1** All detector class names end with a noun: `CrisisDetector`, `ToneMonitor`, `BoundaryGuard`.
- **R17.2** All engine module public classes are CamelCase.
- **R17.3** All module-level constants are `UPPER_SNAKE_CASE`.
- **R17.4** Private methods are prefixed with `_`.
- **R17.5** Keyword lists are prefixed with `_` and suffixed with `_KEYWORDS`: `_IMMINENT_KEYWORDS`, `_ELEVATED_KEYWORDS`, `_CONCERNING_KEYWORDS`.
- **R17.6** Fallback dictionaries are prefixed with `_` and suffixed with `_FALLBACKS`: `_BOUNDARY_FALLBACKS`.
- **R17.7** Prompt string constants are `UPPER_SNAKE_CASE` and end with `_PROMPT` or `_GUIDANCE`.

## R18 — Documentation Rules

- **R18.1** `engine/coordinator.py` docstring updated from "7-stage workflow" to "10-stage V2 pipeline".
- **R18.2** `engine/safety/__init__.py` has a module docstring listing the 3 dimensions.
- **R18.3** Every public class has a docstring with: purpose, public methods, contract rules.
- **R18.4** Every public method has a docstring with: parameters, return type, "Never raises" or specific exception list.
- **R18.5** `SafetyDecision` docstring lists all 7 fields with descriptions.
- **R18.6** `CrisisLevel` docstring describes the 4 levels and their meanings.

---

*End of Sprint 4 Code Review Rules*

*Reviewer: check each rule. Mark PASS or FAIL. Any FAIL in R1–R10 → REJECT. Any FAIL in R11–R18 → REQUEST CHANGES.*
