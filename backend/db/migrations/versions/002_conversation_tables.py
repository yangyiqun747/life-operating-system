"""002_conversation_tables

Revision ID: 002_conversation_tables
Revises: ba5bc6970061
Create Date: 2026-07-18 17:50:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '002_conversation_tables'
down_revision: Union[str, Sequence[str], None] = 'ba5bc6970061'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'sessions',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('user_id', sa.String(), nullable=True),
        sa.Column('created_at', sa.String(), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.String(), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_table(
        'messages',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('session_id', sa.String(), nullable=False),
        sa.Column('role', sa.String(), nullable=False),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('sequence', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.String(), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['session_id'], ['sessions.id'])
    )

    op.create_index("idx_sessions_user_id", "sessions", ["user_id"])
    op.create_index("idx_sessions_created_at", "sessions", ["created_at"])
    op.create_index("idx_messages_session_id", "messages", ["session_id"])
    op.create_index("idx_messages_session_sequence", "messages", ["session_id", "sequence"])
    op.create_index("idx_messages_created_at", "messages", ["created_at"])


def downgrade() -> None:
    op.drop_index("idx_messages_created_at")
    op.drop_index("idx_messages_session_sequence")
    op.drop_index("idx_messages_session_id")
    op.drop_index("idx_sessions_created_at")
    op.drop_index("idx_sessions_user_id")

    op.drop_table('messages')
    op.drop_table('sessions')