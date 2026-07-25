"""Memory Retrieval Log model — retrieval tracking (§5.5)."""

from sqlalchemy import Column, DateTime, ForeignKey, String, JSON, Integer, func

from db.base import Base


class MemoryRetrievalLog(Base):
    __tablename__ = "memory_retrieval_log"

    id = Column(String, primary_key=True)
    session_id = Column(String, nullable=False)
    user_id = Column(String, ForeignKey("users.id"), nullable=False)
    message_id = Column(String, nullable=True)
    query_text = Column(String(500), nullable=True)
    l3_retrieved_all = Column(JSON, nullable=True, server_default="[]")
    l2_retrieved_all = Column(JSON, nullable=True, server_default="[]")
    l3_injected = Column(JSON, nullable=True, server_default="[]")
    l2_injected = Column(JSON, nullable=True, server_default="[]")
    l1_context = Column(JSON, nullable=True, server_default="[]")
    total_tokens_used = Column(Integer, nullable=True)
    retrieval_stage = Column(String(16), nullable=True)
    created_at = Column(
        DateTime(timezone=True), nullable=False, server_default=func.now(),
    )