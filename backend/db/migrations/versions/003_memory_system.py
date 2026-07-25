"""Memory System — Sprint 5.1

Create the four-table memory schema:
  - memories            (L2 Temporary + L3 Core, §4.1)
  - memory_candidates   (pending L3 candidates, §4.3)
  - memory_change_log   (audit trail, §4.4)
  - session_summaries   (Session Context, §3.8)

Also drops the legacy minimal memories and memory_candidates tables
created in migration 001 so they can be recreated with the full schema.

Revision: 003_memory_system
Create Date: 2026-07-19
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import sqlite

revision: str = "003_memory_system"
down_revision: Union[str, None] = "002_conversation_tables"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ── Drop legacy tables from migration 001 ──────────────────────
    op.drop_table("memory_candidates")
    op.drop_table("memories")

    # ── memories (§4.1) ────────────────────────────────────────────
    op.create_table(
        "memories",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("user_id", sa.String(), sa.ForeignKey("users.id"), nullable=False),

        # Memory classification
        sa.Column("memory_type", sa.String(32), nullable=False),
        # identity / value / situation / concern / goal / event /
        # relationship / pattern / growth

        sa.Column("memory_tier", sa.String(16), nullable=False, server_default="core"),
        # temporary: L2 short-term (auto-managed)
        # core:      L3 long-term (user-managed)

        # Content
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("source_text", sa.Text(), nullable=True),

        # Quality
        sa.Column("importance", sa.Float(), nullable=False, server_default="0.5"),
        sa.Column("confidence", sa.Float(), nullable=False, server_default="0.5"),

        # Lifecycle status
        sa.Column("status", sa.String(16), nullable=False, server_default="active"),
        # active / expired / archived / superseded / rejected

        # User control
        sa.Column("user_approved", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.Column("user_edited", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),

        # Version chain
        sa.Column("previous_version_id", sa.String(), sa.ForeignKey("memories.id"), nullable=True),
        sa.Column("merged_from", sa.JSON(), nullable=True),

        # ── Source Tracking (§4.1) ─────────────────────────────
        sa.Column("source_session_ids", sa.JSON(), nullable=True, server_default="[]"),
        sa.Column("source_message_ids", sa.JSON(), nullable=True, server_default="[]"),
        sa.Column("source_context", sa.Text(), nullable=True),
        sa.Column("source_tier", sa.String(16), nullable=True, server_default="conversation"),
        # conversation / temporary_upgrade / user_created / reflection

        # Expiry (L2 only)
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),

        # Usage statistics
        sa.Column("retrieval_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_retrieved_at", sa.DateTime(timezone=True), nullable=True),

        # Timestamps
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),

        # Future extension
        sa.Column("embedding", sa.LargeBinary(), nullable=True),  # VECTOR(1536) in PG
        sa.Column("extra_metadata", sa.JSON(), nullable=True, server_default="{}"),
    )

    # ── memory_candidates (§4.3) ──────────────────────────────────
    op.create_table(
        "memory_candidates",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("user_id", sa.String(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("session_id", sa.String(), nullable=True),

        # Candidate content
        sa.Column("proposed_content", sa.Text(), nullable=False),
        sa.Column("proposed_type", sa.String(32), nullable=False),
        sa.Column("proposed_tier", sa.String(16), nullable=False, server_default="core"),
        sa.Column("source_text", sa.Text(), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),

        # Quality
        sa.Column("importance", sa.Float(), nullable=False, server_default="0.5"),
        sa.Column("confidence", sa.Float(), nullable=False, server_default="0.5"),

        # Status
        sa.Column("status", sa.String(16), nullable=False, server_default="pending_review"),
        # pending_review / auto_stored / approved / rejected / expired

        # Link to created memory
        sa.Column("created_memory_id", sa.String(), sa.ForeignKey("memories.id"), nullable=True),

        # Timestamps
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text("(datetime('now', '+7 days'))")),
    )

    # ── memory_change_log (§4.4) ──────────────────────────────────
    op.create_table(
        "memory_change_log",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("memory_id", sa.String(), sa.ForeignKey("memories.id"), nullable=False),
        sa.Column("user_id", sa.String(), sa.ForeignKey("users.id"), nullable=False),

        sa.Column("change_type", sa.String(32), nullable=False),
        # created / updated / superseded / status_changed /
        # user_edited / deleted / importance_changed / tier_changed

        sa.Column("old_value", sa.JSON(), nullable=True),
        sa.Column("new_value", sa.JSON(), nullable=True),

        sa.Column("changed_by", sa.String(16), nullable=False, server_default="system"),
        # system / user

        sa.Column("changed_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
    )

    # ── session_summaries (§3.8) ──────────────────────────────────
    op.create_table(
        "session_summaries",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("session_id", sa.String(), sa.ForeignKey("sessions.id"), nullable=False),
        sa.Column("user_id", sa.String(), sa.ForeignKey("users.id"), nullable=False),

        sa.Column("summary_text", sa.Text(), nullable=False),
        sa.Column("key_topics", sa.JSON(), nullable=True, server_default="[]"),
        sa.Column("emotional_arc", sa.Text(), nullable=True),
        sa.Column("decisions_mentioned", sa.JSON(), nullable=True, server_default="[]"),
        sa.Column("unresolved_questions", sa.JSON(), nullable=True, server_default="[]"),
        sa.Column("continuity_hooks", sa.JSON(), nullable=True, server_default="[]"),

        # Track which future session consumed this summary
        sa.Column("used_in_session_id", sa.String(), nullable=True),

        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
    )

    # ── Indexes ───────────────────────────────────────────────────

    # memories
    op.create_index("idx_memories_user_id", "memories", ["user_id"])
    op.create_index("idx_memories_user_type", "memories", ["user_id", "memory_type"])
    op.create_index("idx_memories_user_tier", "memories", ["user_id", "memory_tier"])
    op.create_index("idx_memories_user_status", "memories", ["user_id", "status"])
    op.create_index("idx_memories_user_approved", "memories", ["user_id", "user_approved"])
    op.create_index("idx_memories_importance", "memories", ["user_id", "importance"])
    op.create_index("idx_memories_updated", "memories", ["user_id", "updated_at"])
    op.create_index("idx_memories_deleted", "memories", ["deleted_at"])

    # memory_candidates
    op.create_index("idx_mc_user_id", "memory_candidates", ["user_id"])
    op.create_index("idx_mc_status", "memory_candidates", ["status"])

    # memory_change_log
    op.create_index("idx_mcl_memory_id", "memory_change_log", ["memory_id"])
    op.create_index("idx_mcl_user_id", "memory_change_log", ["user_id"])

    # session_summaries
    op.create_index("idx_ss_session_id", "session_summaries", ["session_id"])
    op.create_index("idx_ss_user_id", "session_summaries", ["user_id"])


def downgrade() -> None:
    op.drop_table("session_summaries")
    op.drop_table("memory_change_log")
    op.drop_table("memory_candidates")
    op.drop_table("memories")

    # Recreate legacy minimal tables so migration 001 downgrade can still work
    op.create_table(
        "memories",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("user_id", sa.String(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("memory_type", sa.String(), nullable=False),
        sa.Column("content", sa.String(), nullable=False),
        sa.Column("importance_reason", sa.String(), nullable=False),
        sa.Column("approved_at", sa.String(), nullable=False),
        sa.Column("last_retrieved_at", sa.String(), nullable=True),
        sa.Column("retrieval_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("TRUE"), nullable=False),
        sa.Column("user_edit", sa.String(), nullable=True),
        sa.Column("created_at", sa.String(), server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        "memory_candidates",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("user_id", sa.String(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("memory_type", sa.String(), nullable=False),
        sa.Column("content", sa.String(), nullable=False),
        sa.Column("importance_reason", sa.String(), nullable=False),
        sa.Column("source_session_id", sa.String(), nullable=False),
        sa.Column("source_turns", sa.String(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("status", sa.String(), server_default=sa.text("'pending'"), nullable=False),
        sa.Column("approved_memory_id", sa.String(), nullable=True),
        sa.Column("created_at", sa.String(), server_default=sa.func.now(), nullable=False),
    )
