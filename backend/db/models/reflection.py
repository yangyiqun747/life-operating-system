from sqlalchemy import Column, ForeignKey, String, Text, func

from db.base import Base


class Reflection(Base):
    __tablename__ = "reflections"

    id = Column(String, primary_key=True)
    user_id = Column(String, ForeignKey("users.id"), nullable=False)
    session_id = Column(String, nullable=False)
    content_json = Column(Text, nullable=False)
    generated_at = Column(String, nullable=False)
    created_at = Column(String, server_default=func.now(), nullable=False)