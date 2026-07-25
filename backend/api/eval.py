"""
Evaluation API routes — M2 Memory Evaluation.

Separate from normal /memory API. Only used by CQE.

Endpoints:
  POST  /eval/memory/seed           — create seed memory for evaluation
  DELETE /eval/memory/seed/{user_id} — cleanup all seed memories for a user

Security:
  ENABLE_EVAL_API=False: return 403
  ENABLE_EVAL_API=True: require X-Eval-API-Key header
  user_id must match: eval-user-*
"""

from typing import Optional

from fastapi import APIRouter, HTTPException, Header
from pydantic import BaseModel

from config.settings import settings
from services.memory_service import memory_service

router = APIRouter(prefix="/eval/memory", tags=["evaluation"])


_USER_ID_PREFIX = "eval-user-"


def _validate_eval_api_enabled() -> None:
    if not getattr(settings, "ENABLE_EVAL_API", False):
        raise HTTPException(status_code=403, detail="Evaluation API is disabled")


def _validate_api_key(eval_api_key: str = Header(None, alias="X-Eval-API-Key")) -> None:
    expected_key = getattr(settings, "EVAL_API_KEY", "")
    if not expected_key or eval_api_key != expected_key:
        raise HTTPException(status_code=403, detail="Invalid or missing X-Eval-API-Key")


def _validate_user_id(user_id: str) -> None:
    if not user_id.startswith(_USER_ID_PREFIX):
        raise HTTPException(
            status_code=400,
            detail=f"user_id must start with '{_USER_ID_PREFIX}'"
        )


class CreateSeedMemoryRequest(BaseModel):
    """Request to create a seed memory for evaluation."""
    user_id: str
    content: str
    memory_type: str
    memory_tier: str = "core"
    importance: float = 0.5
    confidence: float = 0.5
    source_text: Optional[str] = None
    source_tier: str = "conversation"
    user_approved: bool = False


@router.post("/seed")
async def create_seed_memory(
    request: CreateSeedMemoryRequest,
    eval_api_key: str = Header(None, alias="X-Eval-API-Key"),
):
    """Create a seed memory for evaluation.

    Security:
      - ENABLE_EVAL_API must be True
      - X-Eval-API-Key header must match
      - user_id must start with 'eval-user-'
    """
    _validate_eval_api_enabled()
    _validate_api_key(eval_api_key)
    _validate_user_id(request.user_id)

    memory_id = await memory_service.create_memory(
        user_id=request.user_id,
        content=request.content,
        memory_type=request.memory_type,
        memory_tier=request.memory_tier,
        importance=request.importance,
        confidence=request.confidence,
        source_text=request.source_text,
        source_tier=request.source_tier,
        user_approved=request.user_approved,
    )
    return {"memory_id": memory_id}


@router.delete("/seed/{user_id}")
async def cleanup_seed_memories(
    user_id: str,
    eval_api_key: str = Header(None, alias="X-Eval-API-Key"),
):
    """Cleanup all seed memories for a user.

    Security:
      - ENABLE_EVAL_API must be True
      - X-Eval-API-Key header must match
      - user_id must start with 'eval-user-'
    """
    _validate_eval_api_enabled()
    _validate_api_key(eval_api_key)
    _validate_user_id(user_id)

    memories = await memory_service.get_memories(user_id)
    deleted_count = 0
    for memory in memories:
        memory_id = memory.get("id")
        if memory_id:
            try:
                await memory_service.delete_memory(memory_id, hard=True)
                deleted_count += 1
            except Exception:
                pass

    return {"status": "cleanup_complete", "deleted_count": deleted_count}
