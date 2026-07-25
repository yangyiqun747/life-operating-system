"""Memory model — L2 Temporary + L3 Core Memory (§4.1)."""

from sqlalchemy import (
    Boolean, Column, DateTime, Float, ForeignKey, Integer, String, Text, LargeBinary,
    JSON, func,
)
from sqlalchemy.sql import expression

from db.base import Base


class Memory(Base):
    __tablename__ = "memories"

    # ── Primary key ──────────────────────────────────────────────
    id = Column(String, primary_key=True)

    # ── Ownership ────────────────────────────────────────────────
    user_id = Column(String, ForeignKey("users.id"), nullable=False)

    # ── Classification ───────────────────────────────────────────
    memory_type = Column(String(32), nullable=False)
    # identity / value / situation / concern / goal / event /
    # relationship / pattern / growth

    memory_tier = Column(
        String(16), nullable=False, server_default="core",
    )
    # temporary: L2 short-term (auto-managed, user-invisible)
    # core:      L3 long-term (user-managed, user-visible)

    # ── Content ──────────────────────────────────────────────────
    content = Column(Text, nullable=False)
    source_text = Column(Text, nullable=True)

    # ── Quality ──────────────────────────────────────────────────
    importance = Column(Float, nullable=False, server_default=expression.text("0.5"))
    confidence = Column(Float, nullable=False, server_default=expression.text("0.5"))

    # ── Lifecycle status (§4.1, §3.4-§3.7) ──────────────────────
    status = Column(
        String(16), nullable=False, server_default="active",
    )
    # active / expired / archived / superseded / rejected

    # ── User control ─────────────────────────────────────────────
    user_approved = Column(
        Boolean, nullable=False, server_default=expression.false(),
    )
    user_edited = Column(
        Boolean, nullable=False, server_default=expression.false(),
    )

    # ── Version chain ────────────────────────────────────────────
    previous_version_id = Column(String, ForeignKey("memories.id"), nullable=True)
    merged_from = Column(JSON, nullable=True)

    # ── Source Tracking (§4.1) ───────────────────────────────────
    source_session_ids = Column(JSON, nullable=True, server_default="[]")
    source_message_ids = Column(JSON, nullable=True, server_default="[]")
    source_context = Column(Text, nullable=True)
    source_tier = Column(
        String(16), nullable=True, server_default="conversation",
    )
    # conversation / temporary_upgrade / user_created / reflection

    # ── Expiry (L2 only) ─────────────────────────────────────────
    expires_at = Column(DateTime(timezone=True), nullable=True)

    # ── Usage statistics ─────────────────────────────────────────
    retrieval_count = Column(
        Integer, nullable=False, server_default=expression.text("0"),
    )
    last_retrieved_at = Column(DateTime(timezone=True), nullable=True)

    # ── Timestamps ───────────────────────────────────────────────
    created_at = Column(
        DateTime(timezone=True), nullable=False, server_default=func.now(),
    )
    updated_at = Column(
        DateTime(timezone=True), nullable=False, server_default=func.now(),
    )
    deleted_at = Column(DateTime(timezone=True), nullable=True)

    # ── Future extension ─────────────────────────────────────────
    embedding = Column(LargeBinary, nullable=True)  # VECTOR(1536) in PostgreSQL
    extra_metadata = Column(JSON, nullable=True, server_default="{}")
