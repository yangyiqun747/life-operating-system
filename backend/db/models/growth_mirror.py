from sqlalchemy import Column, ForeignKey, Integer, String, Text, func

from db.base import Base


class GrowthMirror(Base):
    __tablename__ = "growth_mirrors"

    id = Column(String, primary_key=True)
    user_id = Column(String, ForeignKey("users.id"), nullable=False)
    version = Column(Integer, nullable=False)
    letter_content = Column(Text, nullable=False)
    letter_tone = Column(String, nullable=False)
    letter_key_themes = Column(Text, nullable=False)
    map_json = Column(Text, nullable=False)
    source_reflection_ids = Column(Text, nullable=False)
    source_memory_ids = Column(Text, nullable=False)
    previous_version_id = Column(String, nullable=True)
    generated_at = Column(String, nullable=False)
    created_at = Column(String, server_default=func.now(), nullable=False)