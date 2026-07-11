"""
Project Hope - API Router

Aggregates all route modules into a single router.
Each feature gets its own route file as the project grows.
"""

from fastapi import APIRouter

from api.health import router as health_router
from api.conversation import router as conversation_router

# Main API router — prefix all routes with /api/v1
api_router = APIRouter(prefix="/api/v1")

# Register route modules
api_router.include_router(health_router)
api_router.include_router(conversation_router)

# Future route registrations (Sprint 2+):
# api_router.include_router(reflection_router)
# api_router.include_router(growth_router)
# api_router.include_router(memory_router)
# api_router.include_router(feedback_router)
