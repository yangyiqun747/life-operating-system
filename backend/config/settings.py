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

    # ── Memory System (Sprint 5) ──────────────────────────────────

    # Memory system toggle (§7.5)
    # When False: all extraction stops, all injection stops.
    # Existing data is preserved — no deletion on disable.
    MEMORY_ENABLED: bool = True

    # Memory Injection Budget (§5.4)
    # Hard token caps for each memory tier injected into the prompt.
    MEMORY_INJECTION_BUDGET_L1: int = 200   # Current session context
    MEMORY_INJECTION_BUDGET_L2: int = 300   # Recent cross-session
    MEMORY_INJECTION_BUDGET_L3: int = 400   # Long-term core
    MEMORY_INJECTION_BUDGET_TOTAL: int = 900

    # L2 Temporary Memory auto-expiry (days)
    MEMORY_L2_EXPIRY_DAYS: int = 30

    # Quantity caps (§5.7 Strategy 5)
    MEMORY_L3_MAX_COUNT: int = 100
    MEMORY_L2_MAX_COUNT: int = 150

    # Selective extraction frequency (§5.7 Strategy 3)
    # How often L2 / L3 extraction runs (every N sessions).
    MEMORY_EXTRACTION_L2_FREQUENCY: int = 1
    MEMORY_EXTRACTION_L3_FREQUENCY: int = 5

    # Session Summary: max tokens + retention
    SESSION_SUMMARY_MAX_TOKENS: int = 500
    SESSION_SUMMARY_RETENTION_COUNT: int = 5
    SESSION_SUMMARY_MAX_AGE_DAYS: int = 7

    # ── Evaluation API (M2) ───────────────────────────────────────

    # Enable evaluation API endpoints
    ENABLE_EVAL_API: bool = False

    # API key for evaluation API authentication
    EVAL_API_KEY: str = ""

    # Close session polling parameters
    EVAL_CLOSE_SESSION_POLL_INTERVAL_MS: int = 1000
    EVAL_CLOSE_SESSION_MAX_POLLS: int = 15

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


# Single instance for the whole application
settings = Settings()
