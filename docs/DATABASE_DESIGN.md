# Database Design

## Technology and Conventions

- PostgreSQL is the baseline relational store.
- Use UUID primary keys for externally visible aggregates.
- Use `timestamptz`, `bigint` sequence counters where needed, and `jsonb` only for intentionally extensible metadata.
- Every table has `created_at`; mutable tables have `updated_at`.
- Foreign keys, check constraints, and indexes are required for invariants.
- Soft delete is avoided for high-integrity aggregates unless retention semantics require it.
- Large binary content is stored outside PostgreSQL.

## Entities

### organizations

| Column | Type | Notes |
|---|---|---|
| id | uuid | Primary key |
| name | text | Display name |
| slug | text | Unique, lower-case |
| status | enum/text | active/suspended |
| created_at | timestamptz | Required |
| updated_at | timestamptz | Required |

### users

| Column | Type | Notes |
|---|---|---|
| id | uuid | Primary key |
| external_subject | text | Unique identity-provider subject |
| email | text | Normalized; nullable if unavailable |
| status | enum/text | active/inactive |
| created_at | timestamptz | Required |
| updated_at | timestamptz | Required |

### memberships

Unique `(organization_id, user_id)`; role or role ID. Role permissions are separate or application-managed until the authorization model is confirmed.

### projects

Tenant/workspace boundary. Fields include `organization_id`, `name`, `slug`, `status`, `settings_json`, `created_by`, timestamps. Unique `(organization_id, slug)`.

### datasets

Immutable logical dataset declaration. Fields include `project_id`, `name`, `description`, `source_type`, `status`, timestamps.

### dataset_versions

One per immutable version. Fields include `dataset_id`, `version`, `manifest_object_key`, `manifest_sha256`, `size_bytes`, `record_count` nullable, `schema_json`, `status`, timestamps. Unique `(dataset_id, version)`. A checksum mismatch makes the version invalid.

### pipeline_definitions

Immutable declared workflow. Fields include `project_id`, `name`, `definition_json`, `definition_sha256`, `format_version`, `status`, timestamps. Unique `(project_id, name, definition_sha256)` or a monotonic version sequence.

### runs

Durable run aggregate. Fields include `project_id`, `pipeline_definition_id`, `initiated_by`, `status`, `idempotency_key`, `parameter_json`, `parameter_sha256`, `snapshot_json`, `queue_job_id`, `started_at`, `finished_at`, timestamps. Unique `(project_id, idempotency_key)` only for the retained submission window.

### run_attempts

Fields include `run_id`, `attempt_number`, `worker_id`, `status`, `lease_until`, `heartbeat_at`, `cancel_requested_at`, `started_at`, `finished_at`, `error_code`, `error_message`, timestamps. Unique `(run_id, attempt_number)`.

### run_steps

Fields include `run_id`, `attempt_id`, `step_key`, `step_type`, `status`, `dependency_json`, `sequence`, `started_at`, `finished_at`, `exit_code`, `metrics_json`, timestamps. Unique `(attempt_id, step_key)`.

### artifacts

Fields include `project_id`, `run_id`, `attempt_id`, `step_id` nullable, `kind`, `name`, `object_key`, `content_type`, `size_bytes`, `sha256`, `status`, timestamps. Unique `(project_id, object_key)` and index `(run_id, kind)`.

### model_versions

Fields include `project_id`, `name`, `version`, `artifact_id`, `source_run_id`, `model_format`, `signature_json`, `dependency_manifest`, `status` (draft/candidate/approved/rejected/retired), timestamps. Unique `(project_id, name, version)`.

### approvals

Fields include `model_version_id`, `requested_by`, `decided_by`, `decision`, `policy_snapshot_id`, `reason`, `created_at`, `decided_at`.

### policies

Versioned policy content. Fields include `project_id`, `scope`, `policy_key`, `policy_json`, `sha256`, `status`, timestamps.

### policy_decisions

Append-oriented fields include `project_id`, `policy_id`, `subject_type`, `subject_id`, `decision`, `reason_json`, `evidence_json`, `decided_at`.

### audit_events

Append-only fields include `project_id`, `actor_id`, `actor_type`, `action`, `resource_type`, `resource_id`, `outcome`, `correlation_id`, `payload_json`, `occurred_at`. No update/delete in application API. Partition or archive based on retention.

### notification_deliveries

Fields include `project_id`, `channel`, `template_key`, `payload_json`, `deduplication_key`, `status`, `attempt_count`, `next_attempt_at`, `delivered_at`, timestamps. Unique `(project_id, deduplication_key)`.

### outbox_events

Fields include `aggregate_type`, `aggregate_id`, `event_type`, `payload_json`, `schema_version`, `status`, `attempt_count`, `available_at`, `published_at`, timestamps. Transactionally written with aggregate state changes.

## Recommended Enumerations

- Run: `pending`, `queued`, `leased`, `running`, `succeeded`, `failed`, `cancel_requested`, `cancelled`, `timed_out`, `orphaned`.
- Attempt: `leased`, `running`, `succeeded`, `failed`, `cancelled`, `expired`.
- Artifact: `pending_upload`, `uploaded`, `verified`, `quarantined`, `deleted`.
- Model: `draft`, `candidate`, `approved`, `rejected`, `retired`.

The enum set must be updated only with explicit migration and compatibility review.

## Critical Constraints

- Use one transaction for run submission state and outbox queue event creation.
- Worker state updates use a compare-and-set/lease condition to prevent stale workers from overwriting newer attempts.
- Cancellation and terminal transitions reject invalid state changes.
- Artifact deletion does not remove immutable audit or run lineage references.
- Audit events are written from trusted server-side code only.
- Secrets are never modeled as database records. Store references and metadata only.

## Important Indexes

- `runs(project_id, status, created_at DESC)`
- `runs(project_id, pipeline_definition_id, created_at DESC)`
- `run_attempts(run_id, attempt_number)` unique
- `run_steps(run_id, status)`
- `artifacts(run_id, kind)`
- `audit_events(project_id, occurred_at DESC)`
- `outbox_events(status, available_at)`
- `(dataset_id, version)` and `(project_id, slug)` unique indexes

## Migration and Retention Policy

- Migrations are forward-only in production and use expand/migrate/contract for incompatible changes.
- Initial schema is not generated until framework and security model are selected.
- Backups include PostgreSQL and object-storage consistency procedures.
- Retention is configured per data class, not as one global policy.
- Audit retention, data deletion, and model artifact retention require separate decisions.
