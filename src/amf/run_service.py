from datetime import UTC, datetime, timedelta
from hashlib import sha256
from json import dumps
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from amf.models import (
    AuditEvent,
    OutboxEvent,
    PipelineDefinition,
    Run,
    RunAttempt,
    RunStep,
)
from amf.run_state import transition_allowed

TERMINAL_RUN_STATES = {"succeeded", "failed", "cancelled", "timed_out"}


def canonical_json(value: dict) -> str:
    return dumps(value, sort_keys=True, separators=(",", ":"))


async def get_run(session: AsyncSession, project_id: UUID, run_id: UUID) -> Run | None:
    result = await session.execute(
        select(Run).where(Run.project_id == project_id, Run.id == run_id)
    )
    return result.scalar_one_or_none()


async def create_attempt_steps(
    session: AsyncSession,
    *,
    run: Run,
    attempt: RunAttempt,
) -> None:
    pipeline_snapshot = run.snapshot_json.get("pipeline", {})
    for sequence, step in enumerate(pipeline_snapshot.get("steps", [])):
        session.add(
            RunStep(
                run_id=run.id,
                attempt_id=attempt.id,
                step_key=str(step.get("key", f"step-{sequence}")),
                step_type=str(step.get("type", "unknown")),
                status="pending",
                sequence=sequence,
            )
        )
    await session.flush()


async def submit_run(
    session: AsyncSession,
    *,
    project_id: UUID,
    initiated_by: UUID,
    pipeline: PipelineDefinition,
    parameters: dict,
    idempotency_key: str,
) -> tuple[Run, bool]:
    parameter_bytes = canonical_json(parameters).encode()
    parameter_sha256 = sha256(parameter_bytes).hexdigest()
    existing = await session.execute(
        select(Run).where(
            Run.project_id == project_id,
            Run.idempotency_key == idempotency_key,
        )
    )
    run = existing.scalar_one_or_none()
    if run:
        existing_pipeline_sha256 = run.snapshot_json.get("pipeline_sha256")
        if (
            run.pipeline_definition_id != pipeline.id
            or existing_pipeline_sha256 != pipeline.definition_sha256
            or run.parameter_sha256 != parameter_sha256
        ):
            raise HTTPException(
                status_code=409,
                detail="Idempotency key reused with different run parameters or pipeline",
            )
        return run, True

    snapshot = {
        "pipeline_id": str(pipeline.id),
        "pipeline_sha256": pipeline.definition_sha256,
        "pipeline": pipeline.definition_json,
        "parameters": parameters,
    }
    run = Run(
        project_id=project_id,
        pipeline_definition_id=pipeline.id,
        initiated_by=initiated_by,
        status="queued",
        idempotency_key=idempotency_key,
        parameter_json=parameters,
        parameter_sha256=parameter_sha256,
        snapshot_json=snapshot,
        queue_job_id=uuid4(),
    )
    session.add(run)
    await session.flush()

    attempt = RunAttempt(run_id=run.id, attempt_number=1, status="leased")
    session.add(attempt)
    await session.flush()

    await create_attempt_steps(session, run=run, attempt=attempt)

    session.add(
        OutboxEvent(
            aggregate_type="run",
            aggregate_id=run.id,
            event_type="run.submitted",
            payload_json={
                "run_id": str(run.id),
                "attempt_id": str(attempt.id),
                "queue_job_id": str(run.queue_job_id),
                "snapshot": snapshot,
            },
        )
    )
    return run, False


async def transition_run(
    session: AsyncSession,
    *,
    run: Run,
    target: str,
    correlation_id: str,
) -> Run:
    if not transition_allowed(run.status, target):
        raise HTTPException(
            status_code=409,
            detail=f"Run transition {run.status}->{target} is not allowed",
        )
    previous = run.status
    run.status = target
    if target in TERMINAL_RUN_STATES:
        run.finished_at = datetime.now(UTC)
    session.add(
        AuditEvent(
            organization_id=None,
            project_id=run.project_id,
            actor_id=run.initiated_by,
            action="run.transition",
            resource_type="run",
            resource_id=str(run.id),
            outcome="success",
            correlation_id=correlation_id,
            payload_json={"from": previous, "to": target},
        )
    )
    session.add(
        OutboxEvent(
            aggregate_type="run",
            aggregate_id=run.id,
            event_type=f"run.{target}",
            payload_json={"run_id": str(run.id), "from": previous, "to": target},
        )
    )
    await session.flush()
    return run


async def lease_attempt(
    session: AsyncSession,
    *,
    run_id: UUID,
    worker_id: str,
    lease_seconds: int,
) -> RunAttempt | None:
    result = await session.execute(
        select(RunAttempt)
        .where(RunAttempt.run_id == run_id)
        .order_by(RunAttempt.attempt_number.desc())
        .limit(1)
    )
    attempt = result.scalar_one_or_none()
    if not attempt or attempt.status not in {"leased", "running"}:
        return None

    now = datetime.now(UTC)
    if attempt.status == "leased" or attempt.lease_until is None or attempt.lease_until <= now:
        attempt.status = "running"
        attempt.worker_id = worker_id
        attempt.started_at = attempt.started_at or now
        attempt.heartbeat_at = now
        attempt.lease_until = now + timedelta(seconds=lease_seconds)
        await session.flush()
        return attempt
    return None
