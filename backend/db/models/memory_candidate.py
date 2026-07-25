"""Memory Candidate model — pending L3 candidates (§4.3)."""

from sqlalchemy import (
    Column, DateTime, Float, ForeignKey, String, Text, JSON, func,
)
from sqlalchemy.sql import expression

from db.base import Base


class MemoryCandidate(Base):
    __tablename__ = "memory_candidates"

    id = Column(String, primary_key=True)
    user_id = Column(String, ForeignKey("users.id"), nullable=False)
    session_id = Column(String, nullable=True)

    # ── Candidate content ────────────────────────────────────────
    proposed_content = Column(Text, nullable=False)
    proposed_type = Column(String(32), nullable=False)
    proposed_tier = Column(
        String(16), nullable=False, server_default="core",
    )
    source_text = Column(Text, nullable=True)
    reason = Column(Text, nullable=True)
    # AI explanation for why this candidate was generated

    # ── Quality ──────────────────────────────────────────────────
    importance = Column(Float, nullable=False, server_default=expression.text("0.5"))
    confidence = Column(Float, nullable=False, server_default=expression.text("0.5"))

    # ── Status ───────────────────────────────────────────────────
    status = Column(
        String(16), nullable=False, server_default="pending_review",
    )
    # pending_review / auto_stored / approved / rejected / expired

    # ── Link to created memory ───────────────────────────────────
    created_memory_id = Column(String, ForeignKey("memories.id"), nullable=True)

    # ── Safety metadata (§7.3, §9.6) ────────────────────────────
    # Stores safety classification results, e.g.:
    #   {"safety_flag": true, "safety_category": "self_harm"}
    # FLAGGED candidates are stored with safety_flag=true and never
    # auto-injected — only referenced when the user explicitly
    # brings up the topic.
    extra_metadata = Column(JSON, nullable=True, server_default="{}")

    # ── Timestamps ───────────────────────────────────────────────
    created_at = Column(
        DateTime(timezone=True), nullable=False, server_default=func.now(),
    )
    decided_at = Column(DateTime(timezone=True), nullable=True)
    expires_at = Column(
        DateTime(timezone=True), nullable=False,
        server_default=expression.text("(datetime('now', '+7 days'))"),
    )
