"""
Settings API routes — Sprint 5.2 PR-5 (§4.4, §8).

Endpoints:
  GET  /api/v1/settings/memory   — read current memory settings
  PUT  /api/v1/settings/memory   — toggle MEMORY_ENABLED on/off

Per architecture §2.8, the memory toggle endpoint lives under the
top-level ``/settings`` namespace — NOT nested under ``/memory``.
This allows future non-memory settings (notification, privacy, etc.)
to use the same namespace.

The toggle is a runtime setting (§7.5, Appendix C.5): when False,
all extraction stops and all injection stops. Existing data is
preserved — no deletion on disable.
"""

from fastapi import APIRouter, HTTPException, Query

from config.settings import settings
from services.memory_service import memory_service

# SettingsUpdateRequest lives in api/memory.py to keep all PR-5 request
# models in one place; import it here to avoid duplication.
from api.memory import SettingsUpdateRequest

settings_router = APIRouter(prefix="/settings", tags=["settings"])


@settings_router.get("/memory")
async def get_memory_settings(user_id: str = Query(..., description="User ID")):
    """Read current memory settings (§4.4).

    Returns the runtime toggle, injection budgets, lifetime caps,
    extraction frequencies, and live stats (core count + pending
    candidates) for the requesting user.
    """
    counts = await memory_service.count_by_tier(user_id)
    pending = await memory_service.get_candidates_count(user_id)

    return {
        "memory_enabled": settings.MEMORY_ENABLED,
        "injection_budget": {
            "l1": settings.MEMORY_INJECTION_BUDGET_L1,
            "l2": settings.MEMORY_INJECTION_BUDGET_L2,
            "l3": settings.MEMORY_INJECTION_BUDGET_L3,
            "total": settings.MEMORY_INJECTION_BUDGET_TOTAL,
        },
        "limits": {
            "l2_expiry_days": settings.MEMORY_L2_EXPIRY_DAYS,
            "l3_max_count": settings.MEMORY_L3_MAX_COUNT,
            "l2_max_count": settings.MEMORY_L2_MAX_COUNT,
        },
        "extraction": {
            "l2_frequency": settings.MEMORY_EXTRACTION_L2_FREQUENCY,
            "l3_frequency": settings.MEMORY_EXTRACTION_L3_FREQUENCY,
        },
        "stats": {
            "core_count": counts.get("core", 0),
            "pending_candidates": pending,
        },
    }


@settings_router.put("/memory")
async def update_memory_settings(request: SettingsUpdateRequest):
    """Toggle memory system on/off (§4.4, §7.5).

    When disabled: all extraction stops, all injection stops. Existing
    data is preserved — no deletion on disable. Re-enabling resumes
    extraction and injection immediately (§14.4).
    """
    previous = settings.MEMORY_ENABLED
    settings.MEMORY_ENABLED = request.memory_enabled

    if not settings.MEMORY_ENABLED:
        message = (
            "Memory system disabled. Existing data preserved. "
            "Extraction and injection stopped."
        )
    else:
        message = "Memory system enabled."

    return {
        "memory_enabled": settings.MEMORY_ENABLED,
        "previous_state": previous,
        "message": message,
    }
