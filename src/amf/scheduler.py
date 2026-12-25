import asyncio
import logging
from datetime import UTC, datetime

from sqlalchemy import select

from amf.config import get_settings
from amf.database import SessionFactory
from amf.models import OutboxEvent, Run, RunAttempt
from amf.run_service import create_attempt_steps

logger = logging.getLogger("amf.scheduler")


def recovery_action(attempt_number: int, max_attempts: int = 3) -> str:
    return "retry" if attempt_number < max_attempts else "timed_out"


async def recover_expired_attempts(max_attempts: int = 3) -> int:
    now = datetime.now(UTC)
    recovered = 0

    async with SessionFactory() as session:
        result = await session.execute(
            select(RunAttempt)
            .where(
                RunAttempt.status == "running",
                RunAttempt.lease_until.is_not(None),
                RunAttempt.lease_until <= now,
            )
            .order_by(RunAttempt.lease_until)
            .limit(100)
            .with_for_update(skip_locked=True)
        )
        attempts = result.scalars().all()

        for attempt in attempts:
            run = await session.get(Run, attempt.run_id)
            if not run or run.status in {"succeeded", "cancelled", "timed_out"}:
                continue

            if run.status == "cancel_requested":
                attempt.status = "cancelled"
                attempt.finished_at = now
                run.status = "cancelled"
                run.finished_at = now
                session.add(
                    OutboxEvent(
                        aggregate_type="run",
                        aggregate_id=run.id,
                        event_type="run.cancelled",
                        payload_json={"run_id": str(run.id), "reason": "lease_expired"},
                    )
                )
                recovered += 1
                continue

            action = recovery_action(attempt.attempt_number, max_attempts)
            attempt.status = "timed_out"
            attempt.finished_at = now
            attempt.error_code = "LEASE_EXPIRED"
            attempt.error_message = "Worker lease expired before a heartbeat"

            if action == "retry":
                next_attempt = RunAttempt(
                    run_id=run.id,
                    attempt_number=attempt.attempt_number + 1,
                    status="leased",
                )
                session.add(next_attempt)
                await session.flush()
                await create_attempt_steps(session, run=run, attempt=next_attempt)
                run.status = "queued"
                run.finished_at = None
                session.add(
                    OutboxEvent(
                        aggregate_type="run",
                        aggregate_id=run.id,
                        event_type="run.retry",
                        payload_json={
                            "run_id": str(run.id),
                            "attempt_id": str(next_attempt.id),
                            "reason": "lease_expired",
                            "snapshot": run.snapshot_json,
                        },
                    )
                )
            else:
                run.status = "timed_out"
                run.finished_at = now
                session.add(
                    OutboxEvent(
                        aggregate_type="run",
                        aggregate_id=run.id,
                        event_type="run.timed_out",
                        payload_json={
                            "run_id": str(run.id),
                            "attempt_id": str(attempt.id),
                            "reason": "lease_expired",
                        },
                    )
                )

            recovered += 1

        await session.commit()

    return recovered


async def main() -> None:
    settings = get_settings()
    interval_seconds = getattr(settings, "scheduler_interval_seconds", 5)
    logger.info("scheduler_started", extra={"interval_seconds": interval_seconds})
    try:
        while True:
            recovered = await recover_expired_attempts()
            if recovered:
                logger.info("expired_attempts_recovered", recovered=recovered)
            await asyncio.sleep(interval_seconds)
    except asyncio.CancelledError:
        logger.info("scheduler_stopped")
        raise


if __name__ == "__main__":
    asyncio.run(main())
