"""
Project Hope — Backend Application Entry Point

A reflective AI companion that helps people understand themselves.

This is the FastAPI application. It serves the API that the frontend
communicates with. All AI logic lives in the engine/ module.
"""

import logging
from logging.handlers import TimedRotatingFileHandler

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.router import api_router
from config.settings import settings


class SafetyLogFormatter(logging.Formatter):
    SAFETY_KEYS = ['crisis_level', 'force_safety_strategy', 'tone_alert_count',
                   'tone_alert_types', 'output_safe', 'violation_count',
                   'violation_rules', 'replaced']

    def format(self, record):
        message = super().format(record)
        extra_parts = []
        for key in self.SAFETY_KEYS:
            if key in record.__dict__:
                value = record.__dict__[key]
                if isinstance(value, list):
                    value = ','.join(str(v) for v in value)
                elif value is True:
                    value = 'true'
                elif value is False:
                    value = 'false'
                extra_parts.append(f"{key}={value}")
        if extra_parts:
            message += ' ' + ' '.join(extra_parts)
        return message


def configure_logging():
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.INFO)

    formatter = SafetyLogFormatter(
        fmt='%(asctime)s %(levelname)s %(name)s %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )

    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(formatter)

    file_handler = TimedRotatingFileHandler(
        'logs/hope.log',
        when='midnight',
        backupCount=7,
        encoding='utf-8'
    )
    file_handler.setLevel(logging.INFO)
    file_handler.setFormatter(formatter)

    root_logger.addHandler(console_handler)
    root_logger.addHandler(file_handler)


configure_logging()

# Create the FastAPI application
app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="A reflective AI companion for personal growth.",
)

# CORS — Allow the frontend to call the API
# In development, the frontend runs on localhost:3000
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.FRONTEND_URL],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register API routes
app.include_router(api_router)


@app.get("/")
async def root():
    """Root endpoint — redirects to API docs for convenience."""
    return {
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "docs": "/docs",
        "health": "/api/v1/health",
    }
