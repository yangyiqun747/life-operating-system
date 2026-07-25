"""Sprint 5.2 PR-5 — Memory Export API tests (§16.5).

Verifies the GET /api/v1/memory/export endpoint against the 8-case
test matrix defined in the frozen spec:

  1. JSON export has required fields (memories, candidates, stats)
  2. JSON export includes pending candidates
  3. JSON export includes stats block
  4. Markdown export is valid (headers + structure)
  5. Markdown export has per-type headers (### 身份认同 · 重要性: …)
  6. Empty user → valid empty export
  7. tier=core filter excludes L2 temporary memories
  8. Markdown export sets Content-Disposition: attachment header

Per architecture §6 (Export): default export tier = core. L2 temporary
memories are exported only when explicitly requested (tier=all).

Uses httpx.AsyncClient with ASGITransport so the FastAPI app runs
in-process against the patched in-memory SQLite session factory.
"""

import pytest

from services.memory_service import memory_service


# ── Helpers ─────────────────────────────────────────────────────────


async def _create_memory_via_api(api_client, user_id, **overrides):
    """Create a memory via POST /memory and return the response body."""
    payload = {
        "user_id": user_id,
        "content": "测试记忆内容",
        "memory_type": "concern",
        "memory_tier": "core",
        "importance": 0.7,
        "confidence": 0.8,
    }
    payload.update(overrides)
    resp = await api_client.post("/api/v1/memory", json=payload)
    assert resp.status_code == 200, resp.text
    return resp.json()


async def _create_candidate_direct(user_id, **overrides):
    """Create a candidate directly via the service (no public API to
    create candidates — they are produced by the extraction pipeline).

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


# ── JSON export ─────────────────────────────────────────────────────


class TestExportJson:
    """GET /memory/export?format=json — JSON export structure (§4.3)."""

    async def test_export_json_has_required_fields(self, api_client, api_user):
        """JSON export contains memories, candidates, stats, export_date,
        user_id, and format fields (§4.3)."""
        await _create_memory_via_api(api_client, api_user, memory_type="concern")
        resp = await api_client.get(
            "/api/v1/memory/export",
            params={"user_id": api_user, "format": "json"},
        )
        assert resp.status_code == 200
        data = resp.json()
        # Required top-level fields per §4.3 spec.
        assert "export_date" in data
        assert data["user_id"] == api_user
        assert data["format"] == "json"
        assert "memories" in data
        assert "candidates" in data
        assert "stats" in data
        assert isinstance(data["memories"], list)
        assert isinstance(data["candidates"], list)
        assert isinstance(data["stats"], dict)

    async def test_export_json_includes_candidates(self, api_client, api_user):
        """Pending candidates appear in the export's candidates list."""
        await _create_candidate_direct(api_user, proposed_content="候选 A")
        await _create_candidate_direct(api_user, proposed_content="候选 B")
        resp = await api_client.get(
            "/api/v1/memory/export",
            params={"user_id": api_user, "format": "json"},
        )
        data = resp.json()
        contents = [c["proposed_content"] for c in data["candidates"]]
        assert "候选 A" in contents
        assert "候选 B" in contents

    async def test_export_json_includes_stats(self, api_client, api_user):
        """Stats block reports total_memories, active_core, pending_candidates."""
        await _create_memory_via_api(api_client, api_user, memory_type="goal")
        await _create_candidate_direct(api_user, proposed_content="待确认候选")
        resp = await api_client.get(
            "/api/v1/memory/export",
            params={"user_id": api_user, "format": "json"},
        )
        stats = resp.json()["stats"]
        assert "total_memories" in stats
        assert "active_core" in stats
        assert "pending_candidates" in stats
        assert stats["total_memories"] >= 1
        assert stats["active_core"] >= 1
        assert stats["pending_candidates"] >= 1


# ── Markdown export ─────────────────────────────────────────────────


class TestExportMarkdown:
    """GET /memory/export?format=markdown — Markdown format (§7.2)."""

    async def test_export_markdown_format(self, api_client, api_user):
        """Markdown export returns text/markdown with the document title."""
        await _create_memory_via_api(api_client, api_user)
        resp = await api_client.get(
            "/api/v1/memory/export",
            params={"user_id": api_user, "format": "markdown"},
        )
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("text/markdown")
        body = resp.text
        # Title + section headers per §7.2.
        assert body.startswith("# Hope Memories — ")
        assert "## L3 Core Memories" in body
        assert "## 待确认的候选记忆" in body
        assert "## 统计" in body

    async def test_export_markdown_has_type_headers(self, api_client, api_user):
        """Each core memory renders a per-type ### header (§7.2).

        Verifies that the 9 canonical type → Chinese label mapping is
        applied (e.g. 'concern' → '关切', 'goal' → '目标').
        """
        await _create_memory_via_api(
            api_client, api_user, memory_type="concern", content="担心父母失望"
        )
        await _create_memory_via_api(
            api_client, api_user, memory_type="goal", content="找到有意义的工作"
        )
        resp = await api_client.get(
            "/api/v1/memory/export",
            params={"user_id": api_user, "format": "markdown"},
        )
        body = resp.text
        # Type headers use the Chinese label from _MEMORY_TYPE_CN (§7.2).
        assert "### 关切 · 重要性:" in body
        assert "### 目标 · 重要性:" in body
        # Content appears under the header.
        assert "担心父母失望" in body
        assert "找到有意义的工作" in body

    async def test_export_content_disposition_header(self, api_client, api_user):
        """Markdown export sets Content-Disposition: attachment (§4.3)."""
        await _create_memory_via_api(api_client, api_user)
        resp = await api_client.get(
            "/api/v1/memory/export",
            params={"user_id": api_user, "format": "markdown"},
        )
        cd = resp.headers.get("content-disposition", "")
        assert cd.startswith("attachment;")
        assert "filename=" in cd
        assert cd.endswith(".md\"") or cd.endswith(".md")


# ── Edge cases ──────────────────────────────────────────────────────


class TestExportEdgeCases:
    """Export edge cases — empty user + tier filtering (§6, §4.3)."""

    async def test_export_empty_user(self, api_client, api_user):
        """A user with no memories/candidates still gets a valid export."""
        resp = await api_client.get(
            "/api/v1/memory/export",
            params={"user_id": api_user, "format": "json"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["memories"] == []
        assert data["candidates"] == []
        assert data["stats"]["total_memories"] == 0
        assert data["stats"]["active_core"] == 0
        assert data["stats"]["pending_candidates"] == 0

        # Markdown empty export renders the "*暂无Core Memory*" placeholder.
        md = await api_client.get(
            "/api/v1/memory/export",
            params={"user_id": api_user, "format": "markdown"},
        )
        assert "*暂无Core Memory*" in md.text
        assert "*暂无待确认候选*" in md.text

    async def test_export_filter_by_tier(self, api_client, api_user):
        """tier=core (default) excludes L2 temporary memories (§6, C.13).

        L2 temporary memories are user-invisible per architecture §4.3.
        They only appear in the export when tier=all is explicitly passed.
        """
        # Create one core + one temporary memory.
        await _create_memory_via_api(
            api_client, api_user, memory_tier="core", content="核心记忆"
        )
        # Temporary memory created via service (API always defaults to core).
        await memory_service.create_memory(
            user_id=api_user,
            content="临时记忆",
            memory_type="situation",
            memory_tier="temporary",
            importance=0.5,
            confidence=0.5,
        )

        # Default export (tier=core) — temporary memory excluded.
        core_resp = await api_client.get(
            "/api/v1/memory/export",
            params={"user_id": api_user, "format": "json", "tier": "core"},
        )
        core_data = core_resp.json()
        core_contents = [m["content"] for m in core_data["memories"]]
        assert "核心记忆" in core_contents
        assert "临时记忆" not in core_contents

        # tier=all — temporary memory included.
        all_resp = await api_client.get(
            "/api/v1/memory/export",
            params={"user_id": api_user, "format": "json", "tier": "all"},
        )
        all_contents = [m["content"] for m in all_resp.json()["memories"]]
        assert "核心记忆" in all_contents
        assert "临时记忆" in all_contents
