"""001_initial_schema

Revision ID: ba5bc6970061
Revises: 
Create Date: 2026-07-18 10:12:46.374075

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'ba5bc6970061'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'users',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('is_anonymous', sa.Boolean(), server_default=sa.sql.expression.true(), nullable=False),
        sa.Column('created_at', sa.String(), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.String(), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_table(
        'reflections',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('user_id', sa.String(), nullable=False),
        sa.Column('session_id', sa.String(), nullable=False),
        sa.Column('content_json', sa.Text(), nullable=False),
        sa.Column('generated_at', sa.String(), nullable=False),
        sa.Column('created_at', sa.String(), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'])
    )
    op.create_table(
        'growth_mirrors',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('user_id', sa.String(), nullable=False),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.Column('letter_content', sa.Text(), nullable=False),
        sa.Column('letter_tone', sa.String(), nullable=False),
        sa.Column('letter_key_themes', sa.Text(), nullable=False),
        sa.Column('map_json', sa.Text(), nullable=False),
        sa.Column('source_reflection_ids', sa.Text(), nullable=False),
        sa.Column('source_memory_ids', sa.Text(), nullable=False),
        sa.Column('previous_version_id', sa.String(), nullable=True),
        sa.Column('generated_at', sa.String(), nullable=False),
        sa.Column('created_at', sa.String(), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'])
    )
    op.create_table(
        'memories',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('user_id', sa.String(), nullable=False),
        sa.Column('memory_type', sa.String(), nullable=False),
        sa.Column('content', sa.String(), nullable=False),
        sa.Column('importance_reason', sa.String(), nullable=False),
        sa.Column('approved_at', sa.String(), nullable=False),
        sa.Column('last_retrieved_at', sa.String(), nullable=True),
        sa.Column('retrieval_count', sa.Integer(), server_default=sa.sql.expression.text("0"), nullable=False),
        sa.Column('is_active', sa.Boolean(), server_default=sa.sql.expression.true(), nullable=False),
        sa.Column('user_edit', sa.String(), nullable=True),
        sa.Column('created_at', sa.String(), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'])
    )
    op.create_table(
        'memory_candidates',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('user_id', sa.String(), nullable=False),
        sa.Column('memory_type', sa.String(), nullable=False),
        sa.Column('content', sa.String(), nullable=False),
        sa.Column('importance_reason', sa.String(), nullable=False),
        sa.Column('source_session_id', sa.String(), nullable=False),
        sa.Column('source_turns', sa.String(), nullable=False),
        sa.Column('confidence', sa.Float(), nullable=True),
        sa.Column('status', sa.String(), server_default=sa.sql.expression.literal("pending"), nullable=False),
        sa.Column('approved_memory_id', sa.String(), nullable=True),
        sa.Column('created_at', sa.String(), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'])
    )

    op.create_index("idx_reflections_user_id", "reflections", ["user_id"])
    op.create_index("idx_reflections_session_id", "reflections", ["session_id"])
    op.create_index("idx_reflections_created_at", "reflections", ["created_at"])
    op.create_index("idx_growth_mirrors_user_id", "growth_mirrors", ["user_id"])
    op.create_index("idx_growth_mirrors_version", "growth_mirrors", ["user_id", "version"])
    op.create_index("idx_memories_user_id", "memories", ["user_id"])
    op.create_index("idx_memories_type", "memories", ["user_id", "memory_type"])
    op.create_index("idx_memories_active", "memories", ["user_id", "is_active"])
    op.create_index("idx_memory_candidates_user_id", "memory_candidates", ["user_id"])
    op.create_index("idx_memory_candidates_status", "memory_candidates", ["status"])


def downgrade() -> None:
    op.drop_index("idx_memory_candidates_status")
    op.drop_index("idx_memory_candidates_user_id")
    op.drop_index("idx_memories_active")
    op.drop_index("idx_memories_type")
    op.drop_index("idx_memories_user_id")
    op.drop_index("idx_growth_mirrors_version")
    op.drop_index("idx_growth_mirrors_user_id")
    op.drop_index("idx_reflections_created_at")
    op.drop_index("idx_reflections_session_id")
    op.drop_index("idx_reflections_user_id")

    op.drop_table('memory_candidates')
    op.drop_table('memories')
    op.drop_table('growth_mirrors')
    op.drop_table('reflections')
    op.drop_table('users')