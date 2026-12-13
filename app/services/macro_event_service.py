"""Transactional outbox relay to Dapr pub/sub (Kafka-backed in the platform)."""
import asyncio
import logging
from datetime import UTC, datetime, timedelta

import httpx
from sqlalchemy import select

from app.core.config import Settings
from app.core.database import get_session_factory
from app.models.macro_score import OutboxEvent

logger = logging.getLogger(__name__)


async def publish_one(session_factory, client: httpx.AsyncClient, settings: Settings) -> bool:
    async with session_factory() as session:
        async with session.begin():
            result = await session.execute(
                select(OutboxEvent)
                .where(OutboxEvent.status == "pending", OutboxEvent.next_attempt_at <= datetime.now(UTC))
                .order_by(OutboxEvent.id)
                .limit(1)
                .with_for_update(skip_locked=True)
            )
            event = result.scalar_one_or_none()
            if event is None:
                return False
            try:
                if settings.events_backend == "dapr":
                    url = f"http://{settings.dapr_host}:{settings.dapr_http_port}/v1.0/publish/{settings.pubsub_name}/{event.topic}"
                    response = await client.post(url, json=event.payload, timeout=10)
                    response.raise_for_status()
                else:
                    logger.info("Domain event (log backend): %s", event.payload)
                event.status = "published"
                event.published_at = datetime.now(UTC)
                event.last_error = None
            except Exception as exc:
                event.attempts += 1
                event.next_attempt_at = datetime.now(UTC) + timedelta(seconds=min(2 ** event.attempts, 300))
                event.last_error = str(exc)[:4000]
                logger.exception("Outbox publish failed for event %s", event.event_id)
                # Keep pending for retry; do not silently discard after a retry count.
                return False
    return True


async def run_relay(settings: Settings) -> None:
    factory = get_session_factory()
    async with httpx.AsyncClient() as client:
        while True:
            published = await publish_one(factory, client, settings)
            if not published:
                await asyncio.sleep(settings.outbox_poll_seconds)
