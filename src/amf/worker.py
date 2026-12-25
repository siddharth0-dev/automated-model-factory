import asyncio
import json
import logging
import os
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import redis.asyncio as redis
from sqlalchemy import select

from amf.config import get_settings
from amf.database import SessionFactory
from amf.models import Artifact, Run, RunAttempt, RunStep
from amf.run_service import transition_run
from amf.storage import ArtifactStorage

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger("amf.worker")


async def claim_event(client: redis.Redis) -> dict | None:
    result = await client.brpop("amf:run-events", timeout=5)
    if not result:
        return None
    _, raw = result
    return json.loads(raw)


def execute_step(step: dict, workspace: str, timeout_seconds: int) -> tuple[int, str]:
    command = step.get("command")
    if isinstance(command, list):
        argv = [str(part) for part in command]
    elif isinstance(command, str) and command.strip():
        argv = command.split()
    else:
        argv = [sys.executable, "-c", "print('AMF step completed')"]

    env = os.environ.copy()
    env["AMF_WORKSPACE"] = workspace
    process = subprocess.run(
        argv,
        cwd=workspace,
        env=env,
        capture_output=True,
        text=True,
        timeout=timeout_seconds,
        check=False,
    )
    output = process.stdout + process.stderr
    return process.returncode, output[-1000000:]


async def process_event(event: dict) -> None:
    if event.get("event_type") not in {"run.submitted", "run.retry"}:
        return

    run_id = event["aggregate_id"]
    payload = event["payload"]
    attempt_id = payload.get("attempt_id")
    snapshot = payload.get("snapshot", {})
    worker_id = f"worker-{uuid4()}"
    storage = ArtifactStorage()

    async with SessionFactory() as session:
        run_result = await session.execute(select(Run).where(Run.id == run_id))
        run = run_result.scalar_one_or_none()
        if not run:
            logger.warning("worker_unknown_run", run_id=run_id)
            return
        attempt_result = await session.execute(
            select(RunAttempt).where(RunAttempt.id == attempt_id)
        )
        attempt = attempt_result.scalar_one_or_none()
        if not attempt:
            logger.warning("worker_unknown_attempt", attempt_id=attempt_id)
            return

        now = datetime.now(UTC)
        if attempt.status != "leased":
            logger.warning("worker_attempt_not_leaseable", attempt_id=attempt_id)
            return
        if run.status == "cancel_requested":
            attempt.status = "cancelled"
            attempt.finished_at = now
            await transition_run(
                session,
                run=run,
                target="cancelled",
                correlation_id="",
            )
            await session.commit()
            return
        if run.status != "queued":
            logger.warning("worker_run_not_queued", run_id=run_id, status=run.status)
            return
        attempt.status = "running"
        attempt.worker_id = worker_id
        attempt.started_at = now
        attempt.heartbeat_at = now
        attempt.lease_until = now + timedelta(seconds=300)
        run.started_at = now
        await transition_run(session, run=run, target="leased", correlation_id="")
        await transition_run(session, run=run, target="running", correlation_id="")

        steps_result = await session.execute(
            select(RunStep).where(RunStep.attempt_id == attempt.id).order_by(RunStep.sequence)
        )
        steps = steps_result.scalars().all()
        await session.commit()

    from tempfile import TemporaryDirectory

    try:
        with TemporaryDirectory(prefix="amf-run-") as workspace:
            failed = False
            for step in steps:
                definition = snapshot.get("pipeline", {}).get("steps", [])
                matching = next(
                    (item for item in definition if item.get("key") == step.step_key),
                    {},
                )
                timeout = int(matching.get("timeout_seconds", 300))
                async with SessionFactory() as session:
                    stored_step = await session.get(RunStep, step.id)
                    active_attempt = await session.get(RunAttempt, attempt.id)
                    active_run = await session.get(Run, run_id)
                    if (
                        not active_attempt
                        or active_attempt.status != "running"
                        or active_attempt.worker_id != worker_id
                    ):
                        return
                    if active_run and active_run.status == "cancel_requested":
                        active_attempt.status = "cancelled"
                        active_attempt.finished_at = datetime.now(UTC)
                        await transition_run(
                            session,
                            run=active_run,
                            target="cancelled",
                            correlation_id="",
                        )
                        await session.commit()
                        return
                    stored_step.status = "running"
                    stored_step.started_at = datetime.now(UTC)
                    active_attempt.heartbeat_at = datetime.now(UTC)
                    active_attempt.lease_until = datetime.now(UTC) + timedelta(seconds=300)
                    await session.commit()

                try:
                    exit_code, output = await asyncio.to_thread(
                        execute_step,
                        matching,
                        workspace,
                        timeout,
                    )
                except subprocess.TimeoutExpired:
                    exit_code, output = 124, "Step timed out"

                log_key = (
                    f"projects/{run.project_id}/runs/{run.id}/attempts/"
                    f"{attempt.id}/{step.step_key}.log"
                )
                log_result = storage.put(log_key, output.encode("utf-8", errors="replace"))
                async with SessionFactory() as session:
                    stored_step = await session.get(RunStep, step.id)
                    stored_step.status = "succeeded" if exit_code == 0 else "failed"
                    stored_step.finished_at = datetime.now(UTC)
                    stored_step.exit_code = exit_code
                    stored_step.log_object_key = log_result["object_key"]
                    active_attempt = await session.get(RunAttempt, attempt.id)
                    active_run = await session.get(Run, run_id)
                    if (
                        not active_attempt
                        or active_attempt.status != "running"
                        or active_attempt.worker_id != worker_id
                    ):
                        await session.rollback()
                        return
                    if active_run and active_run.status == "cancel_requested":
                        active_attempt.status = "cancelled"
                        active_attempt.finished_at = datetime.now(UTC)
                        await transition_run(
                            session,
                            run=active_run,
                            target="cancelled",
                            correlation_id="",
                        )
                        await session.commit()
                        return
                    active_attempt.heartbeat_at = datetime.now(UTC)
                    active_attempt.lease_until = datetime.now(UTC) + timedelta(seconds=300)
                    session.add(
                        Artifact(
                            project_id=run.project_id,
                            run_id=run.id,
                            attempt_id=attempt.id,
                            step_id=stored_step.id,
                            kind="log",
                            name=f"{step.step_key}.log",
                            object_key=log_result["object_key"],
                            content_type="text/plain",
                            size_bytes=log_result["size_bytes"],
                            sha256=log_result["sha256"],
                            status="verified",
                            verified_at=datetime.now(UTC),
                        )
                    )
                    await session.commit()
                if exit_code != 0:
                    failed = True
                    break

            async with SessionFactory() as session:
                run_result = await session.execute(select(Run).where(Run.id == run_id))
                terminal_run = run_result.scalar_one()
                attempt_result = await session.execute(
                    select(RunAttempt).where(RunAttempt.id == attempt_id)
                )
                terminal_attempt = attempt_result.scalar_one()
                if (
                    terminal_attempt.status != "running"
                    or terminal_attempt.worker_id != worker_id
                ):
                    await session.rollback()
                    return
                if terminal_run.status == "cancel_requested":
                    terminal_attempt.status = "cancelled"
                    terminal_attempt.finished_at = datetime.now(UTC)
                    await transition_run(
                        session,
                        run=terminal_run,
                        target="cancelled",
                        correlation_id="",
                    )
                else:
                    target = "failed" if failed else "succeeded"
                    terminal_attempt.status = target
                    terminal_attempt.finished_at = datetime.now(UTC)
                    await transition_run(
                        session,
                        run=terminal_run,
                        target=target,
                        correlation_id="",
                    )
                await session.commit()
    except Exception as exc:
        async with SessionFactory() as session:
            run_result = await session.execute(select(Run).where(Run.id == run_id))
            terminal_run = run_result.scalar_one_or_none()
            attempt_result = await session.execute(
                select(RunAttempt).where(RunAttempt.id == attempt_id)
            )
            terminal_attempt = attempt_result.scalar_one_or_none()
            if terminal_run:
                if (
                    terminal_attempt
                    and (
                        terminal_attempt.status != "running"
                        or terminal_attempt.worker_id != worker_id
                    )
                ):
                    await session.rollback()
                    return
            if terminal_attempt:
                terminal_attempt.status = (
                    "cancelled"
                    if terminal_run and terminal_run.status == "cancel_requested"
                    else "failed"
                )
                terminal_attempt.finished_at = datetime.now(UTC)
                if terminal_run.status != "cancel_requested":
                    terminal_attempt.error_code = "WORKER_EXECUTION_ERROR"
                    terminal_attempt.error_message = str(exc)
            if terminal_run:
                target = "cancelled" if terminal_run.status == "cancel_requested" else "failed"
                await transition_run(
                    session,
                    run=terminal_run,
                    target=target,
                    correlation_id="",
                )
            await session.commit()


async def main() -> None:
    settings = get_settings()
    client = redis.from_url(settings.redis_url)
    logger.info("worker_started")
    try:
        while True:
            event = await claim_event(client)
            if event:
                await process_event(event)
    finally:
        await client.aclose()


if __name__ == "__main__":
    asyncio.run(main())
