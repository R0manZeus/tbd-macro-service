"""One-shot provider ingestion command; invoke from a Kubernetes CronJob when enabled."""

import asyncio
import logging

import httpx

from app.core.config import get_settings
from app.core.database import dispose_engine, get_session_factory, init_engine
from app.core.logging_config import configure_logging
from app.services.macro_data_service import update_macro_scores


async def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    init_engine(settings.database_url)
    async with httpx.AsyncClient(timeout=settings.provider_timeout_seconds) as client:
        result = await update_macro_scores(get_session_factory(), client, settings)
    logging.getLogger(__name__).info("Macro ingestion result: %s", result)
    await dispose_engine()
    if result["failed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    asyncio.run(main())
