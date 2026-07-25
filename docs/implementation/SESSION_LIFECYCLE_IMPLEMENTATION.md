# Session Lifecycle Implementation — Complete

## Overview

Implemented a stable Session Lifecycle for the Project Hope frontend,
replacing the previous bug-prone approach with a proper state machine
that handles all edge cases gracefully.

---

## Files Modified

### 1. [frontend/src/lib/api.ts](file:///c:/Users/杨艺群/Desktop/Life%20Operating%20System/frontend/src/lib/api.ts)
- **Added**: `ApiError` class with HTTP status code
- **Purpose**: Distinguish 404 (not found) from 500 (server error)
- **Change**: `apiFetch` now throws `ApiError` instead of generic `Error`

### 2. [frontend/src/app/chat/page.tsx](file:///c:/Users/杨艺群/Desktop/Life%20Operating%20System/frontend/src/app/chat/page.tsx)
- **Fixed**: Hydration issue — `useSearchParams()` returning null during SSR no longer triggers redirect
- **Added**: `mounted` state to distinguish SSR from real render
- **Behavior**: Only redirects to landing when `mounted && !sessionId`

### 3. [frontend/src/components/chat/ChatContainer.tsx](file:///c:/Users/杨艺群/Desktop/Life%20Operating%20System/frontend/src/components/chat/ChatContainer.tsx)
- **Added**: History loading on mount via `getHistory(sessionId)`
- **Added**: 4 lifecycle states: `loading`, `ready`, `not_found`, `error`
- **Added**: 404 handling with "对话未找到" friendly message
- **Added**: "开始新的对话" button for explicit New Chat
- **Fixed**: Never auto-creates session when session_id exists

---

## Files Created

### 4. [frontend/vitest.config.ts](file:///c:/Users/杨艺群/Desktop/Life%20Operating%20System/frontend/vitest.config.ts)
- Vitest configuration with jsdom environment

### 5. [frontend/vitest.setup.ts](file:///c:/Users/杨艺群/Desktop/Life%20Operating%20System/frontend/vitest.setup.ts)
- Test setup with next/navigation mocks

### 6. [frontend/src/components/chat/__tests__/ChatContainer.test.tsx](file:///c:/Users/杨艺群/Desktop/Life%20Operating%20System/frontend/src/components/chat/__tests__/ChatContainer.test.tsx)
- **15 tests** covering all 5 runtime scenarios

### 7. [frontend/src/app/chat/__tests__/page.test.tsx](file:///c:/Users/杨艺群/Desktop/Life%20Operating%20System/frontend/src/app/chat/__tests__/page.test.tsx)
- **5 tests** covering hydration and redirect logic

---

## Session Lifecycle State Machine

```
                    ┌─────────────┐
                    │   Mounted?  │
                    └──────┬──────┘
                           │
              ┌────────────┼────────────┐
              │ No         │ Yes        │
              ▼            ▼            │
        ┌──────────┐  ┌──────────┐     │
        │ Loading  │  │ Check    │     │
        │ (wait)   │  │ session  │     │
        └──────────┘  └────┬─────┘     │
                           │           │
              ┌────────────┼────────────┐
              │ null       │ exists     │
              ▼            ▼            │
        ┌──────────┐  ┌──────────┐     │
        │Redirect  │  │ GET      │     │
        │to "/"    │  │ /history │     │
        └──────────┘  └────┬─────┘     │
                           │           │
           ┌───────────────┼───────────────┐
           │               │               │
           ▼               ▼               ▼
     ┌──────────┐    ┌──────────┐    ┌──────────┐
     │ Loading  │    │ Ready    │    │ Error    │
     │ State    │    │ (render  │    │ State    │
     └──────────┘    │ history) │    └──────────┘
                     └──────────┘
                           │
                    ┌──────┴──────┐
                    │ 404?        │
                    ▼             │
              ┌──────────┐        │
              │Not Found │        │
              │"对话未找到"│        │
              └────┬─────┘        │
                   │              │
                   ▼              │
              ┌──────────┐        │
              │"开始新的  │        │
              │ 对话"按钮 │        │
              └──────────┘        │
```

---

## Test Coverage

### ChatContainer Tests (15 tests)

| Scenario | Test | Verification |
|----------|------|--------------|
| **1. Refresh** | load history on mount | ✅ GET /history called |
| | never create session | ✅ createSession NOT called |
| **2. Restart** | reload after remount | ✅ getHistory called twice |
| | loading state | ✅ Shows loading indicator |
| **3. Reopen** | restore full conversation | ✅ All messages rendered |
| | send after restore | ✅ sendMessage works |
| **4. Invalid** | 404 shows "对话未找到" | ✅ Friendly error shown |
| | no auto-replacement | ✅ createSession NOT called |
| | "开始新的对话" button | ✅ Button present |
| | 500 shows error state | ✅ "无法加载对话" shown |
| **5. New Chat** | create + navigate | ✅ createSession + router.push |
| | loading on button | ✅ "连接中..." shown |
| **Edge** | empty history | ✅ Welcome message |
| | network error | ✅ Error state |
| | sessionId change | ✅ History reloads |

### Chat Page Tests (5 tests)

| Test | Verification |
|------|--------------|
| No redirect during SSR | ✅ mockReplace not called |
| Loading → ChatContainer | ✅ session_id passed |
| Redirect when no session | ✅ mockReplace("/") called |
| Never createSession | ✅ No push/replace |
| "Redirecting..." shown | ✅ Correct state |

---

## How to Run

### Install Dependencies
```bash
cd frontend
npm install
```

### Run Tests
```bash
npm test
```

### Run Dev Server
```bash
npm run dev
```

---

## Expected Behavior Summary

| Scenario | Before | After |
|----------|--------|-------|
| URL has session_id + refresh | Redirects to landing, creates new session | Loads history, keeps session |
| Backend restart | Loses all context | Reloads history from DB |
| Browser reopen | Empty chat | Full history restored |
| Invalid session_id | Silent failure or new session | "对话未找到" + New Chat button |
| New Chat | Only from landing page | Available from 404 state |
| Hydration (SSR) | False redirect to "/" | Waits for mount, then checks |
