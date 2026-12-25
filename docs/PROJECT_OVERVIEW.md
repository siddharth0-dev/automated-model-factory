# Automated Model Factory - Project Overview

## Purpose

Automated Model Factory is intended to be a platform for reproducible model development workflows: define a training/evaluation request, provision execution resources, run pipeline steps, collect artifacts and metrics, validate results against policies, and publish approved models. The exact model domains, algorithms, external integrations, scale targets, and operational requirements were not present in the workspace or conversation at the start of this assignment.

## Phase 0 Status

**Workspace inspection result:** the workspace at `D:\Projects\Automated Model Factory` contains no project files or directories.

**Specification result:** no complete project master specification was available as a file or readable prompt content. The architecture and roadmap in this Phase 0 package are therefore a baseline proposal, not a claim of validated project requirements. Nothing in this package establishes unsupported behavior as final.

## Baseline Goals

- Make model training and evaluation runs reproducible.
- Separate API control-plane operations from data-plane execution.
- Record lineage between datasets, code revisions, parameters, runs, artifacts, and releases.
- Provide idempotent job submission and at-least-once worker execution.
- Keep secrets out of source, logs, database records, and container images.
- Support local development and containerized deployment from the first implementation phase.
- Preserve a migration path from a modular monolith to independently deployable services.

## Non-goals for Phase 0

- No application code or framework selection implementation.
- No deployment to a cloud provider.
- No GPU or Kubernetes provisioning.
- No model training algorithms.
- No claim that a UI, API contract, or workflow engine is already implemented.

## Toolchain Inventory

| Tool | Installed/Observed |
|---|---|
| Git | 2.56.1.windows.1 |
| Node.js | v26.13.1 |
| npm | 11.20.0 |
| Python | CPython 3.15 and 3.14 available; no project environment selected |
| uv | 0.13.7 |
| Docker | 29.10.1 |
| Docker Compose | v5.8.1 |

No project manifest, lockfile, test configuration, CI workflow, source file, or dependency inventory exists. The repository is not a Git repository yet.

## Recommended Baseline Stack

- API: Python (FastAPI) or Node.js (NestJS). Python is preferred only if the ML pipeline is Python-native and is not a confirmed requirement.
- Primary database: PostgreSQL.
- Job transport: Redis for development and a broker abstraction that can later move to RabbitMQ or Kafka.
- Object storage: MinIO for local development, compatible with S3 in production.
- Worker runtime: containerized, with a queue consumer and an isolated workspace.
- Observability: OpenTelemetry-compatible traces/metrics and structured JSON logs.
- Infrastructure: Docker Compose for local Phase 0/1 development.

These are Phase 0 recommendations and must be confirmed in ADRs after requirements are known.

## Phase 0 Findings

1. The project has no implementation surface, so there is no completed functionality to assess.
2. The repository root must be initialized and a baseline branch strategy agreed upon.
3. The master specification is mandatory before API contracts, database constraints, security roles, and acceptance thresholds can be finalized.
4. Scale targets, availability targets, data sensitivity, supported model formats, and deployment environment remain unknown.
5. Security and scalability controls must be designed in rather than retrofitted.

## Immediate Decisions Required

Before Phase 1 implementation:

- Confirm the canonical project specification and its authoritative version.
- Approve the baseline language and framework.
- Define the minimum supported run types and pipeline semantics.
- Define identity provider, authorization model, and tenant boundary.
- Specify data and artifact size, retention, concurrency, and latency requirements.
- Choose the target runtime: local-only, single VM, Kubernetes, or managed cloud services.
- Agree on public API compatibility and versioning rules.
