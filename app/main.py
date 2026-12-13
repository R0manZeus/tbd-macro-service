"""FastAPI application entry point for TradedByDesign Macro."""

from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api.routes import admin_macro, macro
from app.core import database
from app.core.config import get_settings
from app.core.logging_config import configure_logging


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    configure_logging(settings.log_level)
    database.init_engine(settings.database_url)
    app.state.settings = settings
    app.state.http_client = httpx.AsyncClient(timeout=settings.provider_timeout_seconds)
    yield
    await app.state.http_client.aclose()
    await database.dispose_engine()


app = FastAPI(
    title="TradedByDesign Macro Economics Service",
    version="1.0.0",
    description="Economic data ingestion, macro scoring and macro history ownership.",
    lifespan=lifespan,
)
app.include_router(macro.router, prefix="/api/v1")
app.include_router(admin_macro.router, prefix="/api/v1")


@app.get("/health/live", include_in_schema=False)
async def live():
    return {"status": "alive", "service": "macro"}


@app.get("/health/ready", include_in_schema=False)
async def ready():
    try:
        async with database.get_session_factory()() as session:
            await session.execute(text("SELECT 1"))
    except Exception:
        return JSONResponse({"status": "database unavailable"}, status_code=503)
    return {"status": "ready", "service": "macro"}
