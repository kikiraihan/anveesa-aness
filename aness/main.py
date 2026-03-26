"""FastAPI application entry point."""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from aness.api import admin, chat, kb
from aness.config import get_settings
from aness.db.session import get_engine


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan — startup and shutdown logic."""
    settings = get_settings()

    # Initialize DB engine (validates connection pool on startup)
    engine = get_engine()

    # Initialize Cognee if enabled
    if settings.cognee.enabled:
        try:
            from aness.memory.cognee_client import _init_cognee
            _init_cognee(settings)
        except Exception as e:
            print(f"[startup] Cognee init warning: {e}")

    yield

    # Cleanup
    await engine.dispose()


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title="Anveesa Aness",
        description="Agentic RAG framework — Markdown knowledge bases + Cognee graph memory",
        version="0.1.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(kb.router)
    app.include_router(chat.router)
    app.include_router(admin.router)

    return app


app = create_app()
