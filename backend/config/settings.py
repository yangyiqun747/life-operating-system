"""
Project Hope - Application Settings

Central configuration loaded from environment variables.
All settings have sensible defaults for local development.
"""

import os
from pathlib import Path

from pydantic_settings import BaseSettings


# Project root = parent of backend/ (this file is backend/config/settings.py)
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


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
    # Which AI provider to use. Options: mock, deepseek
    # "mock" (default) uses keyword-based responses — no network, no API key.
    # "deepseek" calls the real DeepSeek API (Sprint 3.1).
    LLM_PROVIDER: str = "mock"
    LLM_MODEL: str = "deepseek-chat"
    LLM_API_KEY: str = ""
    LLM_BASE_URL: str = "https://api.deepseek.com/v1"

    # DeepSeek provider tuning (Sprint 3.1)
    # Timeouts in seconds. connect is short (fail fast on network issues);
    # read is longer because LLM generation can take 5–20s.
    LLM_TIMEOUT_CONNECT: float = 5.0
    LLM_TIMEOUT_READ: float = 30.0
    # Max retry attempts on transient failures (network, 429, 5xx).
    LLM_MAX_RETRIES: int = 2
    # Default sampling temperature passed to the API.
    LLM_TEMPERATURE: float = 0.7

    # Prompts
    # Runtime persona/principles directory. Default: <project_root>/prompts
    # Override via env var PROMPTS_DIR for tests or custom deployments.
    PROMPTS_DIR: str = str(_PROJECT_ROOT / "prompts")

    # Limits
    MAX_CONVERSATION_HISTORY: int = 20
    MAX_RESPONSE_TOKENS: int = 1024

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


# Single instance for the whole application
settings = Settings()
