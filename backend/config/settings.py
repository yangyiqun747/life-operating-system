"""
Project Hope - Application Settings

Central configuration loaded from environment variables.
All settings have sensible defaults for local development.
"""

import os
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    # Application
    APP_NAME: str = "Project Hope"
    APP_VERSION: str = "0.1.0"
    DEBUG: bool = True

    # Server
    HOST: str = "0.0.0.0"
    PORT: int = 8000

    # CORS - Frontend origin
    FRONTEND_URL: str = "http://localhost:3000"

    # Database
    # SQLite for development. Change to PostgreSQL URL for production.
    DATABASE_URL: str = "sqlite+aiosqlite:///./hope_dev.db"

    # LLM Provider
    # Which AI provider to use. Options: deepseek, openai, qwen
    LLM_PROVIDER: str = "deepseek"
    LLM_MODEL: str = "deepseek-chat"
    LLM_API_KEY: str = ""
    LLM_BASE_URL: str = "https://api.deepseek.com/v1"

    # Limits
    MAX_CONVERSATION_HISTORY: int = 20
    MAX_RESPONSE_TOKENS: int = 1024

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


# Single instance for the whole application
settings = Settings()
