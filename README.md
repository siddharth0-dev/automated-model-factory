# Automated Model Factory

Automated Model Factory is a project-scoped platform for managing dataset lineage,
pipeline runs, artifacts, and model promotion. It includes a FastAPI control plane,
a React/TypeScript workspace, and background worker and scheduler services.

## Run locally

1. Copy `.env.example` to `.env` and replace placeholder values.
2. Run `docker compose up --build`.
3. Open the workspace at `http://127.0.0.1:13000`.
4. Open the API explorer at `http://127.0.0.1:18000/docs`.

Database migrations run explicitly:

```powershell
docker compose run --rm migrate
```

## Local development

```powershell
uv sync --dev
uv run uvicorn amf.app:app --reload
uv run pytest
uv run ruff check .
```

Run the frontend separately while developing:

```powershell
Set-Location .\frontend
npm install
npm run dev
```

The Vite server runs at `http://127.0.0.1:5173` and proxies `/api` requests to
the local API. The Compose frontend is served at `http://127.0.0.1:13000`.

The workspace provides organization/project setup, dataset and version
registration, pipeline authoring and execution, run monitoring and retry or
cancellation, artifact upload/download, model registry lifecycle, and policy
configuration. The initial local identity defaults to `local-user`; change it
from the identity settings button in the left navigation footer.

## Phase 2 API

The development identity adapter requires `X-Actor-Subject` on mutating and protected API calls.
This is intentionally not a production authentication implementation.

## Phase 3 API

Pipeline and run operations are available under `/v1/projects/{project_id}`:

- `POST /pipelines`
- `POST /runs`
- `GET /runs/{run_id}`
- `POST /runs/{run_id}/cancel`
- `POST /runs/{run_id}/retry`
- `POST /runs/{run_id}/attempts/{attempt_id}/heartbeat`
- `POST /runs/{run_id}/attempts/{attempt_id}/succeed`
- `POST /runs/{run_id}/attempts/{attempt_id}/fail`
- `POST /runs/{run_id}/attempts/{attempt_id}/cancel`
- `POST /runs/{run_id}/attempts/{attempt_id}/timeout`

Mutating run operations require `X-Actor-Subject`. Run submission requires
`X-Idempotency-Key`. Run events are written transactionally to `outbox_events`
and published to Redis by the API outbox publisher.

## Phase 4 execution and artifacts

The worker is started with the `worker` Compose profile:

```powershell
docker compose --profile worker up --build
```

Workers execute pipeline step commands in isolated temporary directories,
stream step output to local artifact storage, verify SHA-256 checksums, and
update run and attempt state. No Docker socket or host execution access is
mounted into the worker container.

## Phase 6 production hardening

- Set `AMF_AUTH_MODE=production`, `AMF_API_BEARER_TOKEN`, and
  `AMF_API_BEARER_SUBJECT` outside development.
- Request rate limiting is disabled in development; other environments use
  `AMF_RATE_LIMIT_PER_MINUTE` (120 requests per process by default).
- Set strong `POSTGRES_PASSWORD` and `REDIS_PASSWORD` values.
- Use `scripts/backup.ps1` and `scripts/restore.ps1` for PostgreSQL backup/restore.
- Restore only with `-MaintenanceConfirmed` after stopping writes and verifying the target backup.
- Apply migrations explicitly with `docker compose run --rm migrate`.
- Production identity-provider/OIDC integration remains an external deployment
  prerequisite; the bearer adapter is a baseline mechanism, not a full identity
  federation implementation.

Run a local HTTP load probe and create/restore a database backup:

```powershell
powershell.exe -ExecutionPolicy Bypass -File .\scripts\load-test.ps1
powershell.exe -ExecutionPolicy Bypass -File .\scripts\backup.ps1
```

## Phase 7 scale-out controls

The dedicated scheduler recovers expired worker leases. It retries an attempt
automatically up to three attempts, then marks the run timed out.

Start the worker fleet and lease scheduler together:

```powershell
docker compose --profile worker up --build
```

For a worker-only fleet with the scheduler profile:

```powershell
docker compose --profile scale up --build
docker compose up -d --scale worker=3
```

The `/health/scale` endpoint reports queue depth, run status counts, stale lease
count, and pending outbox count for autoscaling decisions.

## Phase 8 operations

- Initial SLO and error-budget targets: [docs/SLO.md](docs/SLO.md)
- Database, queue, worker, storage, and identity runbooks:
  [docs/RUNBOOKS.md](docs/RUNBOOKS.md)
- Dependency and production change review:
  [docs/CHANGE_MANAGEMENT.md](docs/CHANGE_MANAGEMENT.md)
