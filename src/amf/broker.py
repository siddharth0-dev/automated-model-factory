import json
from datetime import UTC, datetime

import redis.asyncio as redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from amf.config import get_settings
from amf.models import OutboxEvent


async def publish_one_pending_event(session: AsyncSession) -> bool:
    result = await session.execute(
        select(OutboxEvent)
        .where(
            OutboxEvent.status == "pending",
            OutboxEvent.available_at <= datetime.now(UTC),
        )
        .order_by(OutboxEvent.available_at)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    event = result.scalar_one_or_none()
    if not event:
        return False

    settings = get_settings()
    client = redis.from_url(settings.redis_url)
    try:
        payload = json.dumps(
            {
                "id": str(event.id),
                "aggregate_type": event.aggregate_type,
                "aggregate_id": str(event.aggregate_id),
                "event_type": event.event_type,
                "schema_version": event.schema_version,
                "payload": event.payload_json,
            },
            sort_keys=True,
        )
        await client.lpush("amf:run-events", payload)
        event.status = "published"
        event.published_at = datetime.now(UTC)
        await session.commit()
        return True
    finally:
        await client.aclose()
