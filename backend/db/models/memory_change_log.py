"""Memory Change Log model — audit trail (§4.4)."""

from sqlalchemy import Column, DateTime, ForeignKey, String, JSON, func

from db.base import Base


class MemoryChangeLog(Base):
    __tablename__ = "memory_change_log"

    id = Column(String, primary_key=True)
    memory_id = Column(String, ForeignKey("memories.id"), nullable=False)
    user_id = Column(String, ForeignKey("users.id"), nullable=False)

    change_type = Column(String(32), nullable=False)
    # created / updated / superseded / status_changed /
    # user_edited / deleted / importance_changed / tier_changed

    old_value = Column(JSON, nullable=True)
    new_value = Column(JSON, nullable=True)

    changed_by = Column(String(16), nullable=False, server_default="system")
    # system / user

    changed_at = Column(
        DateTime(timezone=True), nullable=False, server_default=func.now(),
    )
