# Implementation Roadmap

## Roadmap Principles

1. No implementation starts until the authoritative specification is supplied and reviewed.
2. Each phase ends in deployable, observable, and tested capability.
3. Security and test infrastructure are prerequisites, not follow-up work.
4. Each phase has an explicit entry criterion, exit criterion, and acceptance test.
5. Scope changes require updating this roadmap and the architecture decisions.

## Phase 0 - Architecture and Baseline (Current)

**Goal:** Establish a technically critical, implementation-ready plan.

**Entry criteria:** Request to begin project.

**Work:**
- Inspect workspace and dependencies.
- Identify architecture, modules, data model, risks, security boundaries, and infrastructure.
- Create the six requested documents.

**Exit criteria:**
- Deliverables exist and are internally consistent.
- Specification gaps are explicit.
- Initial Docker Compose shape is approved or rejected with reasons.

**Acceptance criteria:**
- The overview identifies missing functionality rather than inventing it.
- Architecture has control plane, queue, workers, storage, and observability boundaries.
- Database design includes identities, projects, datasets, pipelines, runs, artifacts, models, policies, and audit.
- Risk register assigns severity, likelihood, mitigation, owner, and trigger.
- Roadmap has phases, entry/exit criteria, and measurable acceptance tests.
- No application code is created.

## Phase 1 - Foundations

**Goal:** Create a secure, reproducible development baseline.

**Expected work:** repository structure, package/environment config, API skeleton, database migrations, structured logging, health checks, compose stack, CI, test fixtures.

**Acceptance criteria:**
- Clean checkout starts the documented compose stack with no secret in source.
- Database migrations run forward and can be applied to an empty database.
- API liveness/readiness endpoints report actual dependencies.
- CI runs formatting, lint, unit tests, build, and compose configuration.
- Structured logs include request/correlation IDs.
- OpenAPI or equivalent contract is generated and tested.
- Secret handling has no hard-coded credential in source or default compose values.

**Exit gate:** All Phase 1 acceptance tests pass in a clean environment.

## Phase 2 - Identity, Projects, and Data Registration

**Goal:** Establish tenant boundaries and immutable dataset/definition metadata.

**Expected work:** authentication abstraction, authorization policy, organization/project CRUD, dataset version registration, checksum validation, audit events.

**Acceptance criteria:**
- Users cannot access resources outside their authorized project.
- Every mutating operation records actor, resource, correlation ID, and outcome.
- Dataset versions are immutable.
- Invalid checksum or manifest is rejected.
- Idempotent project and dataset operations do not duplicate records.
- Authorization tests cover positive, negative, cross-project, inactive-user, and admin cases.

**Exit gate:** Security tests pass and data lineage references are inspectable.

**Phase 2 implementation status:** Implemented as a baseline with a development
identity adapter (`X-Actor-Subject`), organization/project memberships, project-scoped
dataset registration, immutable dataset versions, correlation-aware audit events,
role checks, and duplicate rejection. Production identity-provider integration remains
deferred to the approved security requirements.

## Phase 3 - Run Control Plane

**Goal:** Submit, track, cancel, retry, and report pipeline runs.

**Expected work:** pipeline validation, run aggregate, attempts, steps, queue adapter, worker lease/heartbeat protocol, outbox, idempotency.

**Acceptance criteria:**
- Duplicate submission with the same key does not create duplicate runs within the configured window.
- Valid state transitions only; stale workers cannot change newer attempts.
- Worker lease expiry produces timeout/orphan handling.
- Cancellation reaches workers and has a bounded terminal outcome.
- Retry creates an immutable attempt and preserves prior evidence.
- Crash recovery does not lose terminal state or outbox events.
- Queue and worker can be stopped/restarted without corrupting metadata.

**Exit gate:** Chaos tests cover API restart, worker restart, and broker restart.

**Phase 3 implementation status:** Implemented with pipeline definitions, durable
run aggregates and attempts, worker heartbeat/lease handling, success/failure,
cancellation, timeout, bounded retries, idempotent submission, state-transition
enforcement, audit events, and Redis outbox publication. Live smoke tests and
database migration verification are complete.

## Phase 4 - Execution and Artifact Pipeline

**Goal:** Execute real containerized workloads and collect artifacts safely.

**Expected work:** container runner, artifact upload/download, checkpointing, log streaming, resource quotas, cancellation, sandbox policy.

**Acceptance criteria:**
- Worker runs as non-root and has declared CPU/memory limits.
- Input and output paths are isolated and cleaned.
- Artifact checksums match manifests.
- Upload credentials are scoped and short-lived.
- Logs and checkpoints are attributable to run/attempt/step.
- Failed container execution returns a stable error code.
- Network policy meets the approved default/egress configuration.

**Exit gate:** Repeated end-to-end run tests pass on supported operating targets.

**Phase 4 implementation status:** Implemented with a dedicated non-root worker,
isolated temporary execution workspaces, timeout handling, structured step logs,
SHA-256 artifact storage, artifact registration/list/download APIs, shared
artifact volume initialization, and migration `20261224_04`. Live smoke tests
completed successfully, including worker execution and checksum-backed download.

## Phase 5 - Evaluation and Model Registry

**Goal:** Promote only policy-compliant model versions.

**Expected work:** evaluation contracts, metrics, model signatures, approval workflow, policy engine, registry operations.

**Acceptance criteria:**
- Model artifact lineage includes code, dataset, run, parameters, and dependency versions.
- Promotion requires policy decision and authorized approval.
- Rejected, withdrawn, and retired models cannot be deployed by default.
- Policy and approval decisions are reproducible and auditable.
- Registry queries are indexed and paginated.

**Exit gate:** A candidate model can move draft-to-approved-to-retired with full lineage.

**Phase 5 implementation status:** Implemented model versions, evaluation metrics,
promotion policies, policy decisions, approval/rejection workflows, retirement,
lineage validation, and migration `20261224_05`. Live smoke tests verified both
approved promotion and blocked low-accuracy promotion.

## Phase 6 - Production Hardening

**Goal:** Meet availability, security, scaling, backup, and operability requirements.

**Expected work:** managed queue decision, autoscaling, backup/restore, migration drills, secret manager, SSO, SAST/DAST, supply chain controls, dashboards, alerts, load tests.

**Acceptance criteria:**
- Documented RPO/RTO are met by restore tests.
- Load test demonstrates the approved concurrency and throughput targets.
- p95 API latency and queue age thresholds are met.
- Worker autoscaling prevents queue growth beyond the approved target.
- Alerts are actionable and tested.
- Security findings above the agreed severity threshold have remediation or acceptance.
- Dependency and container scans run in CI.

**Exit gate:** Production readiness review and on-call handoff complete.

**Phase 6 implementation status:** Implemented baseline bearer production auth,
security headers, per-process rate limiting, Redis authentication, restart and
resource controls, database backup/restore scripts, and CI lock/build/compose
checks. Full managed identity, OIDC, external secret-manager, SLO, and load-test
threshold implementation remains a deployment prerequisite.

## Phase 7 - Optional Scale-Out

**Goal:** Extract high-load services only when measured need requires it.

**Candidates:** scheduler, worker control plane, registry, notification service, event streaming.

**Acceptance criteria:**
- Extraction preserves API contracts and data ownership.
- Cross-service failures are bounded and observable.
- No distributed transaction is introduced without an explicit data-consistency design.
- Rollback and dual-read/dual-write strategies are documented where relevant.

**Phase 7 implementation status:** Implemented a dedicated lease scheduler that
recovers expired worker leases, retries bounded attempts, publishes terminal or
retry outbox events, preserves worker identity checks, and exposes queue/lease
scaling metrics through `/health/scale`. Worker replica startup and scheduler
service isolation are available in Docker Compose.

## Phase 8 - Operations and Continuous Improvement

**Goal:** Sustain reliability and evolve safely.

**Acceptance criteria:**
- Error budgets and SLO dashboards are reviewed.
- Runbooks exist for database, queue, storage, workers, and identity outages.
- Dependency upgrade and migration schedules are active.
- Capacity, cost, and security trends are reported.
- Change review records follow architectural decision records.

**Phase 8 implementation status:** Implemented operating documents for SLO/error
budgets, incident runbooks, backup and restore recovery, worker/queue recovery,
identity incidents, migration failures, dependency schedules, and production
change review. The targets are explicit baselines requiring environment-specific
measurement and an operations owner.
