"""
Health check endpoint.

Used to verify that the backend server is running and healthy.
The frontend calls this endpoint to confirm connectivity.
"""

from fastapi import APIRouter

router = APIRouter(tags=["health"])


@router.get("/health")
async def health_check():
    """
    Simple health check.

    Returns the server status.
    No authentication required.
    No database connection required (for now).
    """
    return {
        "status": "ok",
        "app": "Project Hope",
        "version": "0.1.0",
    }
