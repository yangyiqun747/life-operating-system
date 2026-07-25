"""Sprint 5.2 PR-5 — Candidate Management API tests (§16.6).

Verifies the candidate lifecycle endpoints against the 12-case test
matrix defined in the frozen spec:

  List / detail:
    1.  GET /memory/candidates returns pending_review candidates
    2.  Empty candidate list → valid empty response
    3.  status=rejected filter returns only rejected candidates
    4.  GET /memory/candidates/{id} returns full detail
    5.  GET /memory/candidates/{id} 404 for nonexistent ID

  Approve / reject:
    6.  Approve → Memory created with user_approved=true
    7.  Approve → candidate status changes to 'approved'
    8.  Approve a non-pending candidate → 409 conflict
    9.  Approve with edited_content → memory uses edited content
    10. Reject → candidate status becomes 'rejected'
    11. Reject nonexistent candidate → 404

  Retrieval:
    12. Approved memory appears in the next retrieval (active + user_approved)

Per architecture §3.2: candidates are produced by the extraction
pipeline and expire after 7 days. The user approves/rejects via the
Memory Panel; approved candidates become active L3 Core Memories.

Candidates are created directly via MemoryService (there is no public
POST /candidates endpoint — they are an internal extraction artifact).
"""

import pytest

from services.memory_service import memory_service


# ── Helpers ─────────────────────────────────────────────────────────


async def _create_candidate(user_id, **overrides):
    """Create a pending_review candidate directly via the service.

    Returns the candidate ID.
    """
    payload = {
        "user_id": user_id,
        "proposed_content": "用户持续担心让父母失望",
        "proposed_type": "concern",
        "proposed_tier": "core",
        "source_text": "我每次想到我爸对我的期待",
        "reason": "跨会话反复出现的深层关切",
        "importance": 0.78,
        "confidence": 0.72,
    }
    payload.update(overrides)
    return await memory_service.create_candidate(**payload)


# ── List / Detail ──────────────────────────────────────────────────


class TestCandidateList:
    """GET /memory/candidates — list + filter (§4.2)."""

    async def test_list_candidates_pending(self, api_client, api_user):
        """GET /candidates returns pending_review candidates by default."""
        await _create_candidate(api_user, proposed_content="候选 1")
        await _create_candidate(api_user, proposed_content="候选 2")
        resp = await api_client.get(
            "/api/v1/memory/candidates",
            params={"user_id": api_user},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] >= 2
        assert data["pending_count"] >= 2
        contents = [c["proposed_content"] for c in data["candidates"]]
        assert "候选 1" in contents
        assert "候选 2" in contents
        # All returned candidates are pending_review (default filter).
        assert all(c["status"] == "pending_review" for c in data["candidates"])

    async def test_list_candidates_empty(self, api_client, api_user):
        """A user with no candidates gets an empty (but valid) response."""
        resp = await api_client.get(
            "/api/v1/memory/candidates",
            params={"user_id": api_user},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["candidates"] == []
        assert data["total"] == 0
        assert data["pending_count"] == 0

    async def test_list_candidates_filter_by_status(self, api_client, api_user):
        """status=rejected returns only rejected candidates."""
        cid_pending = await _create_candidate(api_user, proposed_content="待确认")
        cid_to_reject = await _create_candidate(api_user, proposed_content="将被拒绝")
        # Reject one candidate.
        await memory_service.reject_candidate(cid_to_reject)

        # Default (pending_review) — only the pending one shows up.
        pending_resp = await api_client.get(
            "/api/v1/memory/candidates",
            params={"user_id": api_user, "status": "pending_review"},
        )
        pending_contents = [
            c["proposed_content"] for c in pending_resp.json()["candidates"]
        ]
        assert "待确认" in pending_contents
        assert "将被拒绝" not in pending_contents

        # status=rejected — only the rejected one shows up.
        rejected_resp = await api_client.get(
            "/api/v1/memory/candidates",
            params={"user_id": api_user, "status": "rejected"},
        )
        rejected_contents = [
            c["proposed_content"] for c in rejected_resp.json()["candidates"]
        ]
        assert "将被拒绝" in rejected_contents
        assert "待确认" not in rejected_contents


class TestCandidateDetail:
    """GET /memory/candidates/{id} — single candidate detail (§4.2)."""

    async def test_get_candidate_detail(self, api_client, api_user):
        """GET /candidates/{id} returns the full candidate detail."""
        cid = await _create_candidate(
            api_user,
            proposed_content="详情测试候选",
            reason="重要性高，跨会话出现",
            importance=0.9,
        )
        resp = await api_client.get(f"/api/v1/memory/candidates/{cid}")
        assert resp.status_code == 200
        cand = resp.json()
        assert cand["id"] == cid
        assert cand["user_id"] == api_user
        assert cand["proposed_content"] == "详情测试候选"
        assert cand["reason"] == "重要性高，跨会话出现"
        assert cand["importance"] == 0.9
        assert cand["status"] == "pending_review"
        assert cand["proposed_type"] == "concern"
        assert cand["proposed_tier"] == "core"
        # safety_flag field is always present (default False).
        assert "safety_flag" in cand
        assert cand["safety_flag"] is False

    async def test_get_candidate_not_found(self, api_client):
        """GET /candidates/{id} with a nonexistent ID returns 404."""
        resp = await api_client.get("/api/v1/memory/candidates/nonexistent-id")
        assert resp.status_code == 404
        assert resp.json()["detail"] == "Candidate not found"


# ── Approve / Reject ───────────────────────────────────────────────


class TestCandidateApprove:
    """POST /memory/candidates/{id}/approve (§4.2, AC-2)."""

    async def test_approve_candidate_creates_memory(self, api_client, api_user):
        """Approve → a new Memory is created with user_approved=true."""
        cid = await _create_candidate(api_user, proposed_content="将被确认的候选")
        resp = await api_client.post(
            f"/api/v1/memory/candidates/{cid}/approve",
            json={"user_id": api_user},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "approved"
        assert data["candidate_id"] == cid
        memory_id = data["memory_id"]
        assert memory_id

        # Verify the memory was created with the right fields.
        mem_resp = await api_client.get(f"/api/v1/memory/{memory_id}")
        mem = mem_resp.json()
        assert mem["content"] == "将被确认的候选"
        assert mem["user_approved"] is True
        assert mem["memory_tier"] == "core"
        assert mem["status"] == "active"

    async def test_approve_candidate_status_changes(self, api_client, api_user):
        """After approval, the candidate's status becomes 'approved'."""
        cid = await _create_candidate(api_user, proposed_content="状态变更测试")
        await api_client.post(
            f"/api/v1/memory/candidates/{cid}/approve",
            json={"user_id": api_user},
        )
        # Fetch the candidate again — status should now be 'approved'.
        resp = await api_client.get(f"/api/v1/memory/candidates/{cid}")
        assert resp.json()["status"] == "approved"

    async def test_approve_already_processed(self, api_client, api_user):
        """Approving a non-pending candidate → 409 conflict."""
        cid = await _create_candidate(api_user, proposed_content="已确认候选")
        # First approve succeeds.
        await api_client.post(
            f"/api/v1/memory/candidates/{cid}/approve",
            json={"user_id": api_user},
        )
        # Second approve → 409 (candidate is no longer pending_review).
        resp = await api_client.post(
            f"/api/v1/memory/candidates/{cid}/approve",
            json={"user_id": api_user},
        )
        assert resp.status_code == 409

    async def test_approve_with_edited_content(self, api_client, api_user):
        """edited_content → the new memory uses the user-modified content."""
        cid = await _create_candidate(
            api_user, proposed_content="原始提取内容"
        )
        resp = await api_client.post(
            f"/api/v1/memory/candidates/{cid}/approve",
            json={
                "user_id": api_user,
                "edited_content": "用户编辑后的内容",
            },
        )
        memory_id = resp.json()["memory_id"]
        mem_resp = await api_client.get(f"/api/v1/memory/{memory_id}")
        mem = mem_resp.json()
        assert mem["content"] == "用户编辑后的内容"
        assert mem["user_edited"] is True
        assert mem["user_approved"] is True

    async def test_approve_flagged_candidate_preserves_safety_metadata(self, api_client, api_user):
        """Approving a FLAGGED candidate preserves safety metadata in the memory."""
        cid = await _create_candidate(
            api_user,
            proposed_content="含有安全标记的内容",
            extra_metadata={"safety_flag": True, "safety_category": "self_harm"},
        )
        resp = await api_client.post(
            f"/api/v1/memory/candidates/{cid}/approve",
            json={"user_id": api_user},
        )
        assert resp.status_code == 200
        memory_id = resp.json()["memory_id"]

        mem_resp = await api_client.get(f"/api/v1/memory/{memory_id}")
        mem = mem_resp.json()
        assert mem["extra_metadata"] is not None
        assert mem["extra_metadata"].get("safety_flag") is True
        assert mem["extra_metadata"].get("safety_category") == "self_harm"


class TestCandidateReject:
    """POST /memory/candidates/{id}/reject (§4.2, AC-2)."""

    async def test_reject_candidate(self, api_client, api_user):
        """Reject → candidate status becomes 'rejected'."""
        cid = await _create_candidate(api_user, proposed_content="将被拒绝的候选")
        resp = await api_client.post(
            f"/api/v1/memory/candidates/{cid}/reject",
            json={"user_id": api_user},
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "rejected"
        assert resp.json()["candidate_id"] == cid
        # Verify the candidate's status in the DB.
        detail = await api_client.get(f"/api/v1/memory/candidates/{cid}")
        assert detail.json()["status"] == "rejected"

    async def test_reject_candidate_not_found(self, api_client, api_user):
        """Rejecting a nonexistent candidate → 404."""
        resp = await api_client.post(
            "/api/v1/memory/candidates/nonexistent-id/reject",
            json={"user_id": api_user},
        )
        assert resp.status_code == 404
        assert resp.json()["detail"] == "Candidate not found"


# ── Retrieval integration ──────────────────────────────────────────


class TestApprovedCandidateRetrieval:
    """Approved candidates appear in subsequent retrieval (AC-2, AC-12)."""

    async def test_approved_memory_included_in_retrieval(
        self, api_client, api_user
    ):
        """An approved candidate becomes an active memory that appears in
        list_memories (the retrieval surface used by the Memory Panel)."""
        cid = await _create_candidate(
            api_user,
            proposed_content="确认后应可被检索到的记忆",
            proposed_type="goal",
            importance=0.85,
        )
        await api_client.post(
            f"/api/v1/memory/candidates/{cid}/approve",
            json={"user_id": api_user},
        )

        # List the user's memories — the approved candidate should appear.
        resp = await api_client.get(
            "/api/v1/memory",
            params={"user_id": api_user, "tier": "core"},
        )
        contents = [m["content"] for m in resp.json()["memories"]]
        assert "确认后应可被检索到的记忆" in contents

        # The approved memory has user_approved=true (§3.2 — only
        # user-approved L3 memories participate in retrieval).
        approved_mem = next(
            m for m in resp.json()["memories"]
            if m["content"] == "确认后应可被检索到的记忆"
        )
        assert approved_mem["user_approved"] is True
        assert approved_mem["status"] == "active"
