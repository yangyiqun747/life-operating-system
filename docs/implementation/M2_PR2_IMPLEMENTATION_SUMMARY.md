# M2 PR-2 Implementation Summary

## Overview

This document summarizes the implementation of M2 non-blocking items approved by DM-4G.

## Items Implemented

### NB-1: asdict() Fix in ConversationService

**File**: `backend/services/conversation_service.py`

**Issue**: `RetrievalResult` (dataclass) was being passed directly to `MessageResponse` (Pydantic model), causing serialization issues.

**Fix**: Added `asdict()` conversion before passing to Pydantic model.

**Changes**:
- Added `from dataclasses import asdict` import
- Modified return statement:
  ```python
  memory_context_dict = asdict(memory_context) if memory_context else None
  return MessageResponse(reply=reply, session_id=session_id, memory_context=memory_context_dict)
  ```

**Verification**: `MessageResponse.memory_context` now receives a `dict` instead of a `RetrievalResult` dataclass instance.

---

### NB-2: Standardize memory_user_id Naming Convention

**File**: `backend/evaluation/runner/pipeline.py`

**Issue**: Generated user IDs used `eval_` prefix instead of frozen convention `eval-user-`.

**Fix**: Updated `_generate_memory_user_id()` to use `eval-user-*` pattern.

**Changes**:
```python
# Before:
return f"eval_{uuid.uuid4().hex[:8]}"

# After:
return f"eval-user-{uuid.uuid4().hex[:8]}"
```

**Verification**: Generated IDs now comply with API security validation (`eval-user-*` prefix required).

---

### NB-3: Memory Context Integration in PromptBuilder

**Status**: Already implemented (no changes needed).

**File**: `backend/engine/prompt/builder.py`

**Implementation**: `PromptBuilder.build()` accepts optional `memory_context: RetrievalResult | None` parameter and injects it into the system prompt via `_append_memory_context()`.

**Injection Order**:
1. Previous Session Summary
2. L3 Core Memory (≤400 tokens)
3. L2 Temporary Memory (≤300 tokens)
4. L1 Context Memory (≤200 tokens)

**Verification**: HopeEngine passes `memory_context` to PromptBuilder, which formats and injects memories into the system prompt.

---

## Files Changed

| File | Changes |
|------|---------|
| `backend/services/conversation_service.py` | Added `asdict()` import and conversion |
| `backend/evaluation/runner/pipeline.py` | Changed user ID generation to `eval-user-*` |

## Test Results

```
Total: 1448 passed, 15 failed (pre-existing)
Memory-related: 136 passed
Evaluation tests: 235 passed
Seeder tests: 12 passed
```

**Pre-existing failures (unrelated)**:
- 7 memory model/migration tests (schema mismatch)
- 8 session resume tests (missing database tables)

## Backward Compatibility Verification

| Scenario | Status |
|----------|--------|
| `memory_enabled=False` | ✅ Identical behavior — seeder skipped, no memory calls |
| No `memory_context` passed | ✅ MessageResponse returns `memory_context=None` |
| Existing API contracts | ✅ Unchanged |
| Frozen field names (`l1_context`, `l2_injected`, `l3_injected`) | ✅ Preserved |

## Remaining Non-Blocking Items

None — all M2 non-blocking items approved by DM-4G have been implemented.

## Compliance

- ✅ No new features
- ✅ No architecture changes
- ✅ No metric implementation
- ✅ No benchmark implementation
- ✅ No pipeline redesign
- ✅ Full backward compatibility preserved
- ✅ `memory_enabled=False` behavior unchanged