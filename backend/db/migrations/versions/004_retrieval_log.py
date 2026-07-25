"""Memory Retrieval Log — Sprint 5.2 PR-1

Create the memory_retrieval_log table for tracking memory retrieval events (§5.5).

Revision: 004_retrieval_log
Create Date: 2026-07-23
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "004_retrieval_log"
down_revision: Union[str, None] = "003_memory_system"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "memory_retrieval_log",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("session_id", sa.String(), nullable=False),
        sa.Column("user_id", sa.String(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("message_id", sa.String(), nullable=True),
        sa.Column("query_text", sa.String(500), nullable=True),
        sa.Column("l3_retrieved_all", sa.JSON(), nullable=True, server_default="[]"),
        sa.Column("l2_retrieved_all", sa.JSON(), nullable=True, server_default="[]"),
        sa.Column("l3_injected", sa.JSON(), nullable=True, server_default="[]"),
        sa.Column("l2_injected", sa.JSON(), nullable=True, server_default="[]"),
        sa.Column("l1_context", sa.JSON(), nullable=True, server_default="[]"),
        sa.Column("total_tokens_used", sa.Integer(), nullable=True),
        sa.Column("retrieval_stage", sa.String(16), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
    )

    op.create_index("idx_mrl_user_id", "memory_retrieval_log", ["user_id"])
    op.create_index("idx_mrl_session_id", "memory_retrieval_log", ["session_id"])
    op.create_index("idx_mrl_created_at", "memory_retrieval_log", ["created_at"])


def downgrade() -> None:
    op.drop_table("memory_retrieval_log")