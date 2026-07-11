"""
Project Hope — Backend Application Entry Point

A reflective AI companion that helps people understand themselves.

This is the FastAPI application. It serves the API that the frontend
communicates with. All AI logic lives in the engine/ module.
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.router import api_router
from config.settings import settings

# Create the FastAPI application
app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="A reflective AI companion for personal growth.",
)

# CORS — Allow the frontend to call the API
# In development, the frontend runs on localhost:3000
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.FRONTEND_URL],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register API routes
app.include_router(api_router)


@app.get("/")
async def root():
    """Root endpoint — redirects to API docs for convenience."""
    return {
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "docs": "/docs",
        "health": "/api/v1/health",
    }
