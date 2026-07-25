"""
Project Hope - API Router

Aggregates all route modules into a single router.
Each feature gets its own route file as the project grows.
"""

from fastapi import APIRouter

from api.health import router as health_router
from api.conversation import router as conversation_router
from api.memory import router as memory_router
from api.settings import settings_router
from api.eval import router as eval_router

# Main API router — prefix all routes with /api/v1
api_router = APIRouter(prefix="/api/v1")

# Register route modules
api_router.include_router(health_router)
api_router.include_router(conversation_router)
api_router.include_router(memory_router)
# Settings router is registered separately at /settings so memory
# settings live at /api/v1/settings/memory (NOT /api/v1/memory/settings).
# This keeps the settings namespace reusable for future non-memory settings.
api_router.include_router(settings_router)
api_router.include_router(eval_router)

# Future route registrations (Sprint 5.2+):
# api_router.include_router(reflection_router)
# api_router.include_router(growth_router)
# api_router.include_router(feedback_router)
