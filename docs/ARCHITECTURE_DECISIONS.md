# Architecture Decisions

## ADR-001 - PostgreSQL as the Metadata Store

**Status:** Proposed

**Decision:** Use PostgreSQL for transactional metadata, run state, lineage, authorization data, audit indexes, and the transactional outbox.

**Why:** It provides referential integrity and state-transition consistency for a new system. Object data is not stored in it.

**Consequences:** Requires schema migrations, connection pooling, backup/restore testing, and partition/archive planning.

**Revisit when:** A clearly measured, PostgreSQL-specific scalability or availability requirement cannot be satisfied or a managed data service is mandated.

## ADR-002 - Modular Monolith Control Plane

**Status:** Proposed

**Decision:** Implement an initial modular monolith rather than a microservice mesh.

**Why:** The project has no implemented modules or measured distributed-service load. Modules keep deployment simple while preserving service boundaries.

**Consequences:** Module extraction later requires repository/service ownership and potentially data migration.

**Revisit when:** Independent scaling, deployment, ownership, or failure isolation is demonstrated or requested in the specification.

## ADR-003 - Isolated Worker Execution

**Status:** Proposed

**Decision:** Run workloads in separate containers or VMs rather than inside the API process.

**Why:** Training workloads require resource isolation, cancellation, and controlled dependencies.

**Consequences:** Requires queue semantics, artifact transfer, leases, heartbeat, logs, and cleanup.

**Revisit when:** The runtime is known to require serverless jobs, a cluster scheduler, or external managed execution.

## ADR-004 - Redis Queue for Development, Broker Abstraction for Production

**Status:** Proposed

**Decision:** Start with Redis for local queue and cache development behind a broker interface.

**Why:** Redis is lightweight for compose and sufficient for baseline implementation validation.

**Consequences:** Redis is not a final durability choice. Production queue selection is a Phase 6 decision; no API or worker code may assume Redis-specific primitives.

**Revisit when:** Durability, replay, ordering, or throughput targets are approved.

## ADR-005 - S3-compatible Object Storage

**Status:** Proposed

**Decision:** Use an S3-compatible API, MinIO locally and a managed/compatible backend in production.

**Why:** Datasets and artifacts do not belong in a relational database.

**Consequences:** Requires checksum manifests and explicit object lifecycle/retention.

**Revisit when:** The specification mandates another storage protocol or managed registry.

## ADR-006 - At-least-once Job Delivery

**Status:** Proposed

**Decision:** Jobs are delivered at least once. Consumers must be idempotent and run attempts must have durable identities.

**Why:** Crash recovery is more important than exactly-once assumptions.

**Consequences:** Duplicate delivery and stale lease handling are first-class test cases.

**Revisit when:** The queue/worker runtime provides stronger semantics and the state machine remains compatible.

## ADR-007 - Transactional Outbox

**Status:** Proposed

**Decision:** State changes that emit asynchronous events first write an outbox record in the same database transaction.

**Why:** Direct queue publish after commit can lose events during crash windows.

**Consequences:** Requires outbox publisher and duplicate-event handling.

**Revisit when:** An approved event broker provides a native transactional integration.

## ADR-008 - Canonical API Contract

**Status:** Proposed

**Decision:** Generate a versioned machine-readable contract and validate API behavior against it.

**Why:** It documents identity, data, and run state contracts before implementation and supports client/workflow automation.

**Consequences:** Contract and compatibility tests are CI gates.

**Revisit when:** An RPC or event-first contract is confirmed as the primary interface.

## ADR-009 - Audit and Model Lineage as First-class Data

**Status:** Proposed

**Decision:** Store append-oriented audit events and immutable run/artifact/model lineage.

**Why:** Model reproducibility and security require evidence of who changed or approved what.

**Consequences:** Retention and partition strategy are required; audit rows cannot be casually deleted.

**Revisit when:** Compliance requirements define stricter standards.

## Deferred Decisions

- Python/FastAPI versus Node.js/NestJS.
- Identity provider and multi-tenant role model.
- Kubernetes versus VM/managed batch scheduling.
- GPU/multi-node execution semantics.
- Production queue: RabbitMQ, managed Redis, Kafka, or cloud-native.
- Event schema authority and compatibility policy.
- Exact RPO, RTO, SLO, retention, and throughput targets.
- UI framework and deployment model.
