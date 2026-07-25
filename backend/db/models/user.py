from sqlalchemy import Boolean, Column, String, func
from sqlalchemy.sql import expression

from db.base import Base


class User(Base):
    __tablename__ = "users"

    id = Column(String, primary_key=True)
    is_anonymous = Column(Boolean, server_default=expression.true(), nullable=False)
    created_at = Column(String, server_default=func.now(), nullable=False)
    updated_at = Column(String, server_default=func.now(), nullable=False)