"""
Memory API routes — Sprint 5.2 PR-5 (§4, §5).

Endpoints (15 total):
  Memory CRUD + lifecycle:
    POST   /memory                              [PR-1]
    GET    /memory                              [PR-1, modified: sort/order/pagination]
    GET    /memory/{id}                         [PR-1, modified: +version_chain/+source_chain]
    PUT    /memory/{id}                         [PR-5: NEW]
    DELETE /memory/{id}?hard=true               [PR-5: modified: +hard delete]
    POST   /memory/{id}/restore                 [PR-5: NEW]
    POST   /memory/{id}/archive                 [PR-5: NEW]
    POST   /memory/{id}/unarchive               [PR-5: NEW]
    GET    /memory/{id}/history                 [PR-5: NEW — version chain]
    GET    /memory/{id}/sources                 [PR-5: NEW — source trace]

  Candidate management:
    GET    /memory/candidates                   [PR-5: NEW]
    GET    /memory/candidates/{id}              [PR-5: NEW]
    POST   /memory/candidates/{id}/approve      [PR-5: NEW]
    POST   /memory/candidates/{id}/reject       [PR-5: NEW]

  Export:
    GET    /memory/export                       [PR-5: NEW]

Ownership verification (§5.5): all endpoints that modify data verify
that the requesting user_id matches the resource owner.
"""

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Header, HTTPException, Query, Response
from pydantic import BaseModel

from services.memory_service import memory_service

router = APIRouter(prefix="/memory", tags=["memory"])


# ── Request models (§5.3) ───────────────────────────────────────


class CreateMemoryRequest(BaseModel):
    """Request to create a memory."""

    user_id: str
    content: str
    memory_type: str
    memory_tier: str = "core"
    importance: float = 0.5
    confidence: float = 0.5
    source_text: Optional[str] = None
    source_tier: str = "conversation"
    user_approved: bool = False


class UpdateMemoryRequest(BaseModel):
    """Request to edit a memory (§5.3)."""

    user_id: str
    content: str | None = None
    importance: float | None = None
    confidence: float | None = None


class RestoreMemoryRequest(BaseModel):
    user_id: str


class ArchiveMemoryRequest(BaseModel):
    user_id: str


class ApproveCandidateRequest(BaseModel):
    user_id: str
    edited_content: str | None = None


class RejectCandidateRequest(BaseModel):
    user_id: str


class SettingsUpdateRequest(BaseModel):
    user_id: str
    memory_enabled: bool


# ── Helpers ─────────────────────────────────────────────────────


HARD_DELETE_CONFIRM_TOKEN = "permanently-delete-memory"


def _today_str() -> str:
    """UTC date in YYYY-MM-DD form — used for export filenames."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _memory_type_cn(memory_type: str) -> str:
    """Map canonical memory type to Chinese display label (§7.2)."""
    return _MEMORY_TYPE_CN.get(memory_type, memory_type)


_MEMORY_TYPE_CN: dict[str, str] = {
    "identity": "身份认同",
    "value": "价值观",
    "situation": "处境",
    "concern": "关切",
    "goal": "目标",
    "event": "经历",
    "relationship": "关系",
    "pattern": "模式",
    "growth": "成长",
}


def _format_export_markdown(data: dict, user_id: str) -> str:
    """Format export data as readable Markdown (§7.2)."""
    lines = [
        f"# Hope Memories — {_today_str()}",
        "",
        "## L3 Core Memories",
        "",
    ]

    core_memories = [m for m in data["memories"] if m.get("memory_tier") == "core"]
    if core_memories:
        for memory in core_memories:
            type_cn = _memory_type_cn(memory.get("memory_type", ""))
            importance = memory.get("importance", 0.0)
            lines.append(f"### {type_cn} · 重要性: {importance:.2f}")
            lines.append(memory.get("content", ""))
            lines.append("")
            if memory.get("source_session_ids"):
                lines.append(
                    f"**来源:** {', '.join(memory['source_session_ids'])}"
                )
            lines.append(f"**状态:** {memory.get('status', '')}")
            edited = "用户编辑过" if memory.get("user_edited") else "原始版本"
            lines.append(f"**版本:** {edited}")
            lines.append("")
    else:
        lines.append("*暂无Core Memory*")
        lines.append("")

    lines.append("## 待确认的候选记忆")
    lines.append("")
    if data.get("candidates"):
        for candidate in data["candidates"]:
            lines.append(
                f"- [{candidate.get('proposed_type', '')}] "
                f"{candidate.get('proposed_content', '')}"
            )
            if candidate.get("reason"):
                lines.append(f"  *原因: {candidate['reason']}*")
        lines.append("")
    else:
        lines.append("*暂无待确认候选*")
        lines.append("")

    lines.append("## 统计")
    lines.append("")
    stats = data.get("stats", {})
    lines.append(f"- 活跃Core: {stats.get('active_core', 0)}")
    lines.append(f"- 待确认: {stats.get('pending_candidates', 0)}")

    return "\n".join(lines)


# ── Memory CRUD ─────────────────────────────────────────────────


@router.post("")
async def create_memory(request: CreateMemoryRequest):
    """Create a new memory.

    Per AC-3: a user-created memory (no source_text/source_session_ids)
    is stored with source_tier="user_created" and user_approved=true.
    """
    source_tier = request.source_tier
    user_approved = request.user_approved
    if source_tier == "conversation" and not request.source_text:
        # User-created memories are marked user_created and auto-approved.
        source_tier = "user_created"
        user_approved = True

    memory_id = await memory_service.create_memory(
        user_id=request.user_id,
        content=request.content,
        memory_type=request.memory_type,
        memory_tier=request.memory_tier,
        importance=request.importance,
        confidence=request.confidence,
        source_text=request.source_text,
        source_tier=source_tier,
        user_approved=user_approved,
    )
    return {"memory_id": memory_id}


@router.get("")
async def list_memories(
    user_id: str = Query(..., description="User ID"),
    tier: str | None = Query(None, description="Filter by tier"),
    memory_type: str | None = Query(None, description="Filter by type"),
    status: str | None = Query(None, description="Filter by status"),
    sort: str = Query("importance", description="Sort field"),
    order: str = Query("desc", description="Sort order"),
    limit: int = Query(50, ge=1, le=200, description="Max results"),
    offset: int = Query(0, ge=0, description="Pagination offset"),
):
    """List memories for a user with filters, sorting, and pagination (§4.1)."""
    memories = await memory_service.list_memories(
        user_id,
        tier=tier,
        memory_type=memory_type,
        status=status,
        limit=limit,
        offset=offset,
    )

    # Sort (importance default; created/updated supported).
    sort_key = {
        "importance": "importance",
        "created": "created_at",
        "updated": "updated_at",
    }.get(sort, "importance")
    reverse = order == "desc"
    memories.sort(key=lambda m: m.get(sort_key) or "", reverse=reverse)

    return {
        "memories": memories,
        "total": len(memories),
        "limit": limit,
        "offset": offset,
    }


@router.get("/export")
async def export_memories(
    user_id: str = Query(..., description="User ID"),
    format: str = Query("json", description="json | markdown"),
    tier: str = Query("core", description="core | temporary | all"),
):
    """Export all memories for a user as JSON or Markdown (§4.3, §7).

    Default tier='core' — L2 temporary memories are user-invisible per
    architecture §4.3 and are only exported when explicitly requested
    via tier=all or tier=temporary.
    """
    data = await memory_service.export_memories(user_id, tier=tier)

    if format == "markdown":
        markdown_content = _format_export_markdown(data, user_id)
        return Response(
            content=markdown_content,
            media_type="text/markdown",
            headers={
                "Content-Disposition": (
                    f'attachment; filename="hope-memories-{_today_str()}.md"'
                ),
            },
        )

    return {
        "export_date": datetime.now(timezone.utc).isoformat(),
        "user_id": user_id,
        "format": "json",
        "memories": data["memories"],
        "candidates": data["candidates"],
        "stats": data["stats"],
    }


@router.get("/candidates")
async def list_candidates(
    user_id: str = Query(..., description="User ID"),
    status: str = Query("pending_review", description="Candidate status filter"),
    limit: int = Query(20, ge=1, le=100, description="Max results"),
    offset: int = Query(0, ge=0, description="Pagination offset"),
):
    """List pending candidates awaiting user review (§4.2)."""
    candidates = await memory_service.list_candidates(
        user_id, status=status, limit=limit, offset=offset,
    )
    pending_count = await memory_service.get_candidates_count(user_id)
    return {
        "candidates": candidates,
        "total": len(candidates),
        "pending_count": pending_count,
    }


@router.get("/candidates/{candidate_id}")
async def get_candidate(candidate_id: str):
    """Get a single candidate by ID (§4.2)."""
    candidate = await memory_service.get_candidate(candidate_id)
    if candidate is None:
        raise HTTPException(status_code=404, detail="Candidate not found")
    return candidate


@router.post("/candidates/{candidate_id}/approve")
async def approve_candidate(
    candidate_id: str, request: ApproveCandidateRequest,
):
    """Approve a candidate → creates active L3 Core Memory (§4.2).

    If ``edited_content`` is provided, the new memory uses the
    user-modified content (Edit+Approve workflow).
    """
    candidate = await memory_service.get_candidate(candidate_id)
    if candidate is None:
        raise HTTPException(status_code=404, detail="Candidate not found")
    if candidate["user_id"] != request.user_id:
        # Ownership check — don't leak existence to non-owners.
        raise HTTPException(status_code=404, detail="Candidate not found")
    if candidate["status"] != "pending_review":
        raise HTTPException(
            status_code=409,
            detail="Candidate is not in pending_review status",
        )

    try:
        memory_id = await memory_service.approve_candidate(
            candidate_id, edited_content=request.edited_content,
        )
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))

    if memory_id is None:
        raise HTTPException(status_code=404, detail="Candidate not found")

    return {
        "status": "approved",
        "candidate_id": candidate_id,
        "memory_id": memory_id,
    }


@router.post("/candidates/{candidate_id}/reject")
async def reject_candidate(
    candidate_id: str, request: RejectCandidateRequest,
):
    """Reject a candidate → will not be re-proposed (§4.2)."""
    candidate = await memory_service.get_candidate(candidate_id)
    if candidate is None:
        raise HTTPException(status_code=404, detail="Candidate not found")
    if candidate["user_id"] != request.user_id:
        raise HTTPException(status_code=404, detail="Candidate not found")

    rejected = await memory_service.reject_candidate(candidate_id)
    if not rejected:
        raise HTTPException(
            status_code=409,
            detail="Candidate is not in pending_review status",
        )
    return {"status": "rejected", "candidate_id": candidate_id}


@router.get("/{memory_id}")
async def get_memory(memory_id: str):
    """Get a single memory by ID with full detail (§4.1).

    Response includes version_chain (change log) and source_chain
    (source trace) for transparency.
    """
    memory = await memory_service.get_memory(memory_id)
    if memory is None:
        raise HTTPException(status_code=404, detail="Memory not found")

    # Attach version chain + source chain (§4.1).
    try:
        change_log = await memory_service.get_change_log(memory_id)
        memory["version_chain"] = [
            {
                "memory_id": entry.get("memory_id"),
                "change_type": entry.get("change_type"),
                "changed_at": entry.get("changed_at"),
                "changed_by": entry.get("changed_by"),
                "changed_fields": entry.get("new_value") or {},
            }
            for entry in change_log
        ]
    except Exception:
        memory["version_chain"] = []

    try:
        source_chain = await memory_service.get_source_chain(memory_id)
        memory["source_chain"] = source_chain or {}
    except Exception:
        memory["source_chain"] = {}

    return memory


@router.put("/{memory_id}")
async def update_memory(memory_id: str, request: UpdateMemoryRequest):
    """Edit a memory. Creates new version (old → superseded) (§4.1).

    Per architecture §2.8, edit = new version, not in-place modification.
    """
    existing = await memory_service.get_memory(memory_id)
    if existing is None or existing["user_id"] != request.user_id:
        raise HTTPException(status_code=404, detail="Memory not found")
    if existing["status"] == "superseded":
        raise HTTPException(
            status_code=409, detail="Memory is superseded — cannot edit",
        )

    try:
        new_memory_id = await memory_service.update_memory(
            memory_id,
            content=request.content,
            importance=request.importance,
            confidence=request.confidence,
            user_id=request.user_id,
        )
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))

    if new_memory_id is None:
        raise HTTPException(status_code=404, detail="Memory not found")

    return {
        "memory_id": new_memory_id,
        "previous_version_id": memory_id,
        "status": "active",
    }


@router.delete("/{memory_id}")
async def delete_memory(
    memory_id: str,
    user_id: str = Query(..., description="Owner verification"),
    hard: bool = Query(False, description="Permanent deletion"),
    x_confirm_delete: str | None = Header(default=None, alias="X-Confirm-Delete"),
):
    """Delete a memory (soft delete by default, hard with confirmation) (§4.1).

    Hard delete requires the memory to already be soft-deleted AND the
    ``X-Confirm-Delete: permanently-delete-memory`` header as a safety gate.
    """
    if hard:
        # Safety gate: confirmation header required (§4.1).
        if x_confirm_delete != HARD_DELETE_CONFIRM_TOKEN:
            raise HTTPException(
                status_code=400,
                detail="X-Confirm-Delete header required for hard delete",
            )
        try:
            # hard_delete_memory verifies ownership via user_id and
            # does its own lookup (memory is soft-deleted, so the
            # standard get_memory filter would hide it).
            deleted = await memory_service.hard_delete_memory(
                memory_id, user_id=user_id,
            )
        except ValueError as e:
            # "Must soft-delete before hard-delete" or "Memory not found"
            detail = str(e)
            status = 404 if "not found" in detail.lower() else 400
            raise HTTPException(status_code=status, detail=detail)
        if not deleted:
            raise HTTPException(status_code=404, detail="Memory not found")
        return {"status": "permanently_deleted", "memory_id": memory_id}

    existing = await memory_service.get_memory(memory_id)
    if existing is None or existing["user_id"] != user_id:
        raise HTTPException(status_code=404, detail="Memory not found")

    deleted = await memory_service.delete_memory(memory_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Memory not found")

    return {
        "status": "deleted",
        "memory_id": memory_id,
        "deleted_at": existing.get("updated_at"),
    }


@router.post("/{memory_id}/restore")
async def restore_memory(memory_id: str, request: RestoreMemoryRequest):
    """Restore a memory from soft delete (§4.1)."""
    existing = await memory_service.get_memory(memory_id, include_deleted=True)
    if existing is None or existing["user_id"] != request.user_id:
        raise HTTPException(status_code=404, detail="Memory not found")

    restored = await memory_service.restore_memory(memory_id)
    if not restored:
        raise HTTPException(
            status_code=404, detail="Memory not found or not deleted",
        )
    return {"status": "restored", "memory_id": memory_id}


@router.post("/{memory_id}/archive")
async def archive_memory(memory_id: str, request: ArchiveMemoryRequest):
    """Archive an active memory (§4.1)."""
    existing = await memory_service.get_memory(memory_id)
    if existing is None or existing["user_id"] != request.user_id:
        raise HTTPException(status_code=404, detail="Memory not found")

    try:
        archived = await memory_service.archive_memory(memory_id)
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))
    if not archived:
        raise HTTPException(status_code=404, detail="Memory not found")
    return {"status": "archived", "memory_id": memory_id}


@router.post("/{memory_id}/unarchive")
async def unarchive_memory(memory_id: str, request: ArchiveMemoryRequest):
    """Restore an archived memory to active (§4.1)."""
    existing = await memory_service.get_memory(memory_id)
    if existing is None or existing["user_id"] != request.user_id:
        raise HTTPException(status_code=404, detail="Memory not found")

    unarchived = await memory_service.unarchive_memory(memory_id)
    if not unarchived:
        raise HTTPException(
            status_code=404, detail="Memory not found or not archived",
        )
    return {"status": "active", "memory_id": memory_id}


@router.get("/{memory_id}/history")
async def get_memory_history(memory_id: str):
    """Version chain — all previous versions of this memory (§4.1)."""
    change_log = await memory_service.get_change_log(memory_id)
    versions = [
        {
            "memory_id": entry.get("memory_id"),
            "content": (entry.get("new_value") or {}).get("content"),
            "status": "superseded" if entry.get("change_type") == "superseded" else "active",
            "change_type": entry.get("change_type"),
            "changed_at": entry.get("changed_at"),
            "changed_fields": entry.get("new_value") or {},
        }
        for entry in change_log
    ]
    return {"memory_id": memory_id, "versions": versions}


@router.get("/{memory_id}/sources")
async def get_memory_sources(memory_id: str):
    """Source trace — where this memory came from (§4.1, §2.7)."""
    sources = await memory_service.get_source_chain(memory_id)
    if sources is None:
        raise HTTPException(status_code=404, detail="Memory not found")
    return sources
