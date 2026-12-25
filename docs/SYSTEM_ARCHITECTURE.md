# System Architecture

## Architectural Style

Use a **modular monolith as the initial control plane**, backed by a PostgreSQL database, Redis-compatible queue, object storage, and isolated workers. The modular boundaries must be explicit even when deployed in one process, allowing later extraction of queue, scheduler, and registry services.

```text
                         +----------------------+
                         | Web/UI or API client |
                         +----------+-----------+
                                    |
                                    v
+------------------------------------------------------------------+
| API Gateway / HTTP API                                            |
| Authn/Authz | Request Validation | Idempotency | OpenAPI          |
|                                                                  |
| Modules: Project | Dataset | Pipeline | Run | Artifact |         |
|          Model Registry | Policy | Audit | Notification          |
+---------------------------+----------------------+---------------+
                            |                      |
                            v                      v
                   +----------------+     +----------------+
                   | PostgreSQL     |     | Queue Broker   |
                   | metadata/state |     | Redis initial  |
                   +----------------+     +-------+--------+
                                                   |
                                                   v
                                      +-------------------------+
                                      | Worker Fleet            |
                                      | job claim/checkpoint/   |
                                      | heartbeat/artifact upload
                                      +-----------+-------------+
                                                  |
                                                  v
                                      +-------------------------+
                                      | Object Storage (S3 API) |
                                      | logs, datasets, bundles |
                                      +-------------------------+
                                                  |
                                                  v
                                      +-------------------------+
                                      | Optional registries:    |
                                      | container/ML/secret     |
                                      +-------------------------+
```

## Core Components

### API and control plane

The API owns metadata, state transitions, authorization, idempotency, and auditability. It must not execute training code inline.

### Project module

Owns workspaces or tenants, membership, configuration, quotas, and lifecycle state.

### Dataset module

Owns dataset declarations and versions. Raw data is external to or referenced from object storage; the database stores immutable metadata and checksums.

### Pipeline module

Stores declarative pipeline definitions and validated parameters. Definitions are versioned and immutable after a run starts.

### Run module

Owns run state and transitions. A run is a durable aggregate with a DAG of steps, lease/heartbeat semantics, checkpoints, retries, cancellation, and terminal state.

### Artifact module

Registers output manifests and object references. Upload credentials are short-lived and scoped by purpose.

### Model registry module

Owns model versions, signatures, dependency manifests, approval state, promotion, and release targets.

### Policy module

Evaluates admission and promotion policies. Policy decisions must be versioned and auditable.

### Audit module

Appends security-sensitive and lifecycle events. Audit data must be append-oriented and exportable.

### Worker runtime

Workers claim jobs atomically, verify payload integrity, execute only from immutable inputs, stream logs, persist checkpoints, and report terminal status. Workers must never be granted direct database write access except if explicitly isolated by service boundary.

## State and Data Flows

### Submission

1. Client authenticates and selects a project.
2. API validates pipeline, datasets, parameters, quotas, and policy.
3. API creates an immutable run snapshot and a run aggregate.
4. API enqueues an initial job with an idempotency key and payload checksum.
5. Worker claims the job and records a heartbeat.
6. Worker downloads approved inputs and executes steps.
7. Worker uploads logs/checkpoints/artifacts and sends a signed status event.
8. API validates transitions and records audit lineage.
9. Terminal run triggers configured evaluation and notification policies.

### Cancellation

Cancellation is a requested state, not immediate trust that remote work stopped. Workers receive cancellation, return the best known status, and become stale if they do not stop by the lease deadline.

### Retry

Retries create a new attempt with a deterministic attempt number and preserve prior attempt evidence. Automatic retries must have bounded limits and backoff.

## Module Dependencies

```text
API
├── AuthN/AuthZ
├── Project
├── Dataset
│   └── Artifact
├── Pipeline
├── Run
│   ├── Queue Adapter
│   ├── Artifact
│   ├── Policy
│   └── Dataset
├── Model Registry
│   ├── Artifact
│   └── Policy
├── Audit
└── Notification
```

Allowed dependencies:

- Domain modules may depend on shared kernel types and infrastructure interfaces.
- Domain modules must not import HTTP framework internals.
- Workers depend on queue and artifact interfaces, not API route implementations.
- Database migrations are owned by the service and run explicitly.

## API and Integration Contracts

- Versioned REST or RPC contract with machine-readable OpenAPI or equivalent.
- Correlation and idempotency headers on mutating requests.
- Cursor pagination for unbounded collections.
- Problem-detail error responses and stable error codes.
- Webhooks or event outbox for asynchronous external integrations.
- Event payloads include schema version, tenant/project ID, aggregate ID, event ID, timestamp, and payload checksum.
- No raw credentials or full secrets in API responses or events.

## Execution Isolation

Each run executes in an isolated container or VM. The baseline must provide:

- read-only execution definitions;
- least-privilege object-storage grants;
- network defaults denying unintended outbound access;
- resource limits;
- non-root user;
- temporary workspace cleanup;
- egress allowlists if external access is required;
- malware and secret scanning for uploaded artifacts at later phases.

## Docker Compose Infrastructure

Initial development stack:

```yaml
services:
  api:
  worker:
  postgres:
  redis:
  minio:
  minio-init:
  otel-collector: # optional after API/logging baseline
  prometheus: # optional development profile
  grafana: # optional development profile
```

Minimum compose requirements:

- named volumes for PostgreSQL and MinIO data;
- health checks for API, database, queue, and storage;
- API and worker profiles;
- environment variable names documented in `.env.example`;
- no default credentials in source or default ports exposed beyond the host;
- migration job/command run explicitly, never implicitly after every container start;
- `docker compose config` and smoke startup in CI.

## Scalability Baseline

- PostgreSQL is the consistency boundary for metadata.
- Queue depth, worker utilization, and run age are primary autoscaling signals.
- Object storage absorbs large data rather than database columns.
- Worker concurrency is separate from API concurrency.
- Large payloads use pre-signed uploads/downloads.
- No synchronous worker polling in the API.
- Database-heavy list/report endpoints require indexes and cursor pagination.
- High-volume event consumption must be outbox-based rather than direct cross-service writes.

## Security Baseline

- Short-lived access tokens and optional OIDC integration.
- Project-scoped role authorization and deny-by-default permissions.
- Secret manager abstraction; no `.env` secret values in source.
- Signed, non-reusable or short-lived artifact URLs.
- Encryption at rest and in transit.
- Audit all identity, policy, secret, registry, and run lifecycle changes.
- Container image allowlisting, pinned digest, SBOM, and vulnerability scan before production.
