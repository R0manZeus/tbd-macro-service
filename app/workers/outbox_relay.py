"""Dedicated process for reliable Dapr event publication."""

import asyncio

from app.core.config import get_settings
from app.core.database import init_engine
from app.core.logging_config import configure_logging
from app.services.macro_event_service import run_relay


async def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    init_engine(settings.database_url)
    await run_relay(settings)


if __name__ == "__main__":
    asyncio.run(main())
