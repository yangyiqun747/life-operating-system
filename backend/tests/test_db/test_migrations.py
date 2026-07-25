import pytest
from sqlalchemy import text


@pytest.mark.asyncio
async def test_upgrade_creates_all_tables(db_session):
    tables = [
        "users",
        "reflections",
        "growth_mirrors",
        "memories",
        "memory_candidates",
    ]
    for table in tables:
        result = await db_session.execute(
            text(f"SELECT name FROM sqlite_master WHERE type='table' AND name='{table}'")
        )
        assert result.scalar() == table


@pytest.mark.asyncio
async def test_users_table_columns(db_session):
    result = await db_session.execute(
        text("PRAGMA table_info(users)")
    )
    columns = [row[1] for row in result.fetchall()]
    expected_columns = ["id", "is_anonymous", "created_at", "updated_at"]
    for col in expected_columns:
        assert col in columns


@pytest.mark.asyncio
async def test_reflections_table_columns(db_session):
    result = await db_session.execute(
        text("PRAGMA table_info(reflections)")
    )
    columns = [row[1] for row in result.fetchall()]
    expected_columns = ["id", "user_id", "session_id", "content_json", "generated_at", "created_at"]
    for col in expected_columns:
        assert col in columns


@pytest.mark.asyncio
async def test_memories_table_columns(db_session):
    result = await db_session.execute(
        text("PRAGMA table_info(memories)")
    )
    columns = [row[1] for row in result.fetchall()]
    expected_columns = [
        "id", "user_id", "memory_type", "memory_tier", "content", "source_text",
        "importance", "confidence", "status", "user_approved", "user_edited",
        "previous_version_id", "merged_from", "source_session_ids", "source_message_ids",
        "source_context", "source_tier", "expires_at", "retrieval_count", "last_retrieved_at",
        "created_at", "updated_at", "deleted_at", "embedding", "extra_metadata"
    ]
    for col in expected_columns:
        assert col in columns


@pytest.mark.asyncio
async def test_memory_candidates_table_columns(db_session):
    result = await db_session.execute(
        text("PRAGMA table_info(memory_candidates)")
    )
    columns = [row[1] for row in result.fetchall()]
    expected_columns = [
        "id", "user_id", "session_id", "proposed_content", "proposed_type",
        "proposed_tier", "source_text", "reason", "importance", "confidence",
        "status", "created_memory_id", "created_at", "decided_at", "expires_at"
    ]
    for col in expected_columns:
        assert col in columns


@pytest.mark.asyncio
async def test_growth_mirrors_table_columns(db_session):
    result = await db_session.execute(
        text("PRAGMA table_info(growth_mirrors)")
    )
    columns = [row[1] for row in result.fetchall()]
    expected_columns = [
        "id", "user_id", "version", "letter_content", "letter_tone",
        "letter_key_themes", "map_json", "source_reflection_ids", "source_memory_ids",
        "previous_version_id", "generated_at", "created_at"
    ]
    for col in expected_columns:
        assert col in columns