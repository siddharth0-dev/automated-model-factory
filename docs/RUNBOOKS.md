# Operations Runbooks

## API unavailable

1. Check `/health/live` and `/health/ready`.
2. Inspect API container logs with correlation IDs.
3. Check PostgreSQL and Redis health.
4. Restart only the API service after confirming the dependencies are healthy.
5. Record start time, recovery time, root cause, and affected run IDs.

Escalate if `/health/ready` remains degraded for 10 minutes or if database
connections are exhausted.

## PostgreSQL unavailable or corrupted

1. Stop API and worker writes.
2. Confirm whether PostgreSQL is down or only unreachable.
3. Restore from the newest verified backup only after recording the incident.
4. Run Alembic migrations and compare the migration revision with the application.
5. Run `/health/ready`, a migration smoke check, and a read/write smoke test.
6. Restart API and workers and monitor stale leases and queue depth.

Use [backup.ps1](../scripts/backup.ps1) and
[restore.ps1](../scripts/restore.ps1). A restore is not complete until application
smoke tests pass.

## Redis unavailable

1. Confirm queue and health failures using `/health/ready`.
2. Stop worker churn and prevent unnecessary run retries.
3. Restore Redis or restart it after checking persistence and password configuration.
4. Verify that the outbox publisher republishes pending events.
5. Confirm queue depth and run state transition without losing a terminal state.

The PostgreSQL outbox remains the recovery authority for run events.

## Worker outage or stale leases

1. Inspect `/health/scale` for queue depth and stale lease count.
2. Check worker logs for crash, cancellation, storage, or command failures.
3. Scale worker replicas only after database and Redis capacity are healthy.
4. Confirm the scheduler profile is running.
5. Verify that retries do not pass the configured three-attempt limit.

Do not manually mark worker attempts terminal unless the evidence supports it.

## Queue growth

1. Compare queue depth, queue age, worker replicas, and database saturation.
2. Increase workers gradually while watching API latency and CPU/memory limits.
3. Investigate long-running steps and repeated retries.
4. Stop or cancel runs only through the versioned API.
5. Reassess worker limits if queue depth remains above target for 15 minutes.

## Artifact storage failure

1. Confirm the shared artifact volume is mounted and writable.
2. Check checksum verification and artifact upload/download responses.
3. Stop workers from starting new artifact-heavy runs if storage is full.
4. Restore storage capacity, then verify one download and its SHA-256 checksum.
5. Reconcile artifact records against successful terminal runs.

## Identity or authorization incident

1. Disable production access or rotate the bearer token if the current mechanism is in use.
2. Record affected actor subjects and project IDs.
3. Review audit events and cross-project denial outcomes.
4. Restore access only after the credential and authorization policy are verified.
5. Schedule OIDC or managed identity integration for a production deployment.

## Migration failure

1. Stop migrations and application writes.
2. Capture migration output and the database revision.
3. Roll forward only if the migration is safely resumable.
4. Restore a verified pre-migration backup if data integrity is uncertain.
5. Run forward migration and application smoke tests in a staging environment.
6. Document owner, expiry, and rollback status in the change record.
