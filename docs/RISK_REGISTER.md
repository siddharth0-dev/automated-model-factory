# Technical Risk Register

| ID | Risk | Likelihood | Impact | Severity | Early indicator | Mitigation / owner |
|---|---|---|---|---|---|---|
| R-01 | Master specification is unavailable or incomplete, causing incorrect contracts and rework | High | High | Critical | Requirements, scale targets, or schemas remain unresolved | Record one authoritative requirement set before Phase 1. Owner: Product/Principal Engineer |
| R-02 | Weak run state machine permits duplicate execution or stale worker overwrite | Medium | High | Critical | State transitions lack validation or CAS/lease tests | Central transition service, attempt leases, compare-and-set, adversarial tests. Owner: Run lead |
| R-03 | Queue and broker behavior cause lost or duplicated jobs | Medium | High | Critical | At-most-once assumptions; no crash recovery test | Outbox transaction, idempotency, at-least-once semantics, retries. Owner: Platform lead |
| R-04 | Artifact storage becomes the database bottleneck | High | High | High | Large binary values or presigned URL use underrepresented | Object storage only; metadata + checksum in DB. Owner: Platform lead |
| R-05 | Worker container escapes or reads unintended secrets/network resources | Medium | High | Critical | Broad Docker socket mounts or host networking | Isolated containers/VMs, non-root, least privilege, network policy. Owner: Security lead |
| R-06 | Cross-project authorization is inconsistent | Medium | High | Critical | Manual checks in controllers; roles not centralized | Authorization policy boundary, negative tests, audit. Owner: Security lead |
| R-07 | Database schema couples every module and blocks scaling | Medium | Medium | High | Circular foreign keys or cross-module table writes | Module ownership, public interfaces, migration contracts. Owner: Principal Engineer |
| R-08 | PostgreSQL becomes a serial bottleneck | Low initially / High later | High | High | Connection saturation or slow unindexed list endpoints | Pooling, cursor pagination, partitioning/archives, read replicas only after correctness |
| R-09 | Object artifacts and audit lineage drift | Medium | High | High | Artifact exists without checksum or referenced run | Write manifest atomically, verify before terminal success, immutable references |
| R-10 | Secrets leak into logs, env, images, or events | Medium | High | Critical | Secrets appear in OpenAPI/examples/CI output | Secret manager, redaction, pre-commit scan, CI secret scan |
| R-11 | Supply-chain dependencies or worker images are compromised | Medium | High | High | Unpinned images/packages or missing SBOM | Lockfiles, digests, SBOM, vulnerability and provenance checks |
| R-12 | No recovery plan for database or object storage | Medium | High | Critical | Restore never tested | Document RPO/RTO, scheduled backups, restore drills |
| R-13 | Observability lacks correlation across API, queue, worker, and storage | Medium | Medium | High | Incidents require log guessing | Trace context, correlation ID, run/attempt/step labels |
| R-14 | Local environment differs from production | High | Medium | High | Compose-only behavior; environment-specific scripts | Compose profiles, CI smoke tests, infra parity, supported runtime matrix |
| R-15 | Framework choice is too generic or ML-incompatible | Medium | High | High | Pipeline cannot use required runtimes or GPU resources | Require language/framework spike after use cases are known |
| R-16 | API contract changes break clients or workers | Medium | Medium | Medium | No schema version or compatibility tests | Versioned contracts, deprecation policy, consumer tests |
| R-17 | Queue depth or workers scale on the wrong signal | Medium | Medium | High | Autoscaling based on CPU while queue age grows | Queue age/depth and worker utilization; overload tests |
| R-18 | Data retention violates user or regulatory obligations | Medium | High | High | One deletion mechanism for all data classes | Data classification and separate retention/deletion policy |
| R-19 | Operationally expensive multi-service split begins too early | Medium | Medium | Medium | Independent services created without measured need | Modular monolith first; extract only measured bottlenecks |
| R-20 | Cost/gpu usage is uncontrolled | Medium | High | High | Runs have no resource quota or cancellation limit | Quotas, budgets, lease/max-runtime, cost labels |

## Security Risks

- Identity-provider and external auth integration is unresolved.
- Multi-tenancy isolation must be enforced by database query scoping and authorization, not UI hiding.
- Artifact URLs must be scoped and expire.
- Worker egress and host mounts require strict baseline policies.
- Audit log mutation and log injection require controls.
- Dependency, container, source, and artifact scanning are mandatory production gates.

## Scalability Risks

- Unbounded run history can overload list endpoints and backups.
- Log and checkpoint streaming can create hot object keys or network saturation.
- Polling worker status through synchronous HTTP can amplify thundering herds.
- Direct service-to-service database writes will make extraction and ownership harder.
- Excessive worker concurrency can starve API/database/queue resources.

## Risk Acceptance Rule

No Critical risk may be left unowned or unmitigated at a phase gate. Any temporary exception requires a named owner, expiry date, compensating control, and signed review.
