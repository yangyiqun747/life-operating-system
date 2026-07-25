"""Session Summary model — Session Context Lifecycle (§3.8)."""

from sqlalchemy import Column, DateTime, ForeignKey, String, Text, JSON, func

from db.base import Base


class SessionSummary(Base):
    __tablename__ = "session_summaries"

    id = Column(String, primary_key=True)
    session_id = Column(String, ForeignKey("sessions.id"), nullable=False)
    user_id = Column(String, ForeignKey("users.id"), nullable=False)

    summary_text = Column(Text, nullable=False)
    key_topics = Column(JSON, nullable=True, server_default="[]")
    emotional_arc = Column(Text, nullable=True)
    decisions_mentioned = Column(JSON, nullable=True, server_default="[]")
    unresolved_questions = Column(JSON, nullable=True, server_default="[]")
    continuity_hooks = Column(JSON, nullable=True, server_default="[]")

    # Which future session consumed this summary (one-time use)
    used_in_session_id = Column(String, nullable=True)

    expires_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(
        DateTime(timezone=True), nullable=False, server_default=func.now(),
    )
