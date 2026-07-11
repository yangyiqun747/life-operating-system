"""Quick end-to-end API check for Sprint 2 behavior preservation.

Run from backend/ while the server is running on :8000.
Verifies that keyword routing works through the full API stack.
"""

import sys
from pathlib import Path

# Ensure backend/ is on sys.path when run as a standalone script.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import httpx

from engine.provider.mock import (
    FALLBACK_RESPONSES,
    KEYWORD_RESPONSES,
)

BASE = "http://127.0.0.1:8000/api/v1"

# trust_env=False: ignore any system proxy settings so localhost works.
CLIENT = httpx.Client(trust_env=False, timeout=10)


def main() -> None:
    # 1. Create session
    r = CLIENT.post(f"{BASE}/conversation/session", json={})
    r.raise_for_status()
    sid = r.json()["session_id"]
    print(f"Session: {sid}")

    # 2. First turn (greeting) -> should be a fallback (first turn rule)
    r = CLIENT.post(
        f"{BASE}/conversation/message",
        json={"session_id": sid, "message": "你好"},
    )
    r.raise_for_status()
    reply1 = r.json()["reply"]
    print(f"Turn 1 (greeting, first turn -> fallback):")
    print(f"  {reply1}")
    assert reply1 in FALLBACK_RESPONSES, f"First turn should be a fallback, got: {reply1}"

    # 3. Second turn with "mang mang" keyword -> Direction/Confusion category
    r = CLIENT.post(
        f"{BASE}/conversation/message",
        json={"session_id": sid, "message": "我很迷茫，不知道未来怎么办"},
    )
    r.raise_for_status()
    reply2 = r.json()["reply"]
    print(f"Turn 2 (mang mang keyword -> Direction category):")
    print(f"  {reply2}")
    assert reply2 in KEYWORD_RESPONSES[0][1], f"Turn 2 should be Direction category, got: {reply2}"

    # 4. Third turn with anxiety keyword -> Pressure/Anxiety category
    r = CLIENT.post(
        f"{BASE}/conversation/message",
        json={"session_id": sid, "message": "最近压力很大，感觉很累"},
    )
    r.raise_for_status()
    reply3 = r.json()["reply"]
    print(f"Turn 3 (ya li / lei keyword -> Pressure category):")
    print(f"  {reply3}")
    assert reply3 in KEYWORD_RESPONSES[1][1], f"Turn 3 should be Pressure category, got: {reply3}"

    # 5. Verify history
    r = CLIENT.get(f"{BASE}/conversation/{sid}/history")
    r.raise_for_status()
    history = r.json()["messages"]
    print(f"\nHistory: {len(history)} messages stored")
    assert len(history) == 6, f"Expected 6 messages (3 user + 3 assistant), got {len(history)}"

    print("\n=== ALL ASSERTIONS PASSED ===")
    print("Keyword routing through the full API stack works correctly.")
    print("User-facing behavior is preserved after the Sprint 2 refactor.")


if __name__ == "__main__":
    main()
