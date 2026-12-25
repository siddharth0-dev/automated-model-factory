# Change and Operations Review

## Change review

Every production change must record:

- owner and intended service/window;
- affected API, database, queue, worker, or storage components;
- migration and rollback procedure;
- SLO impact and dashboard or probe to verify;
- security and dependency review;
- backup or snapshot taken before a migration.

Architecture changes require an architecture decision record. Schema changes require
forward migration tests and a rollback decision.

## Dependency schedule

- Critical security updates: patch within the normal incident window.
- Python and container base updates: monthly review.
- Major framework or PostgreSQL upgrades: staged test, migration rehearsal,
  rollback plan, and explicit approval.
- Worker runtime changes: compatibility smoke test across supported operating targets.

## Continuous review

Monthly operations review covers:

- SLO and error-budget status;
- queue depth and worker utilization trends;
- database backup and restore evidence;
- failed or repeated runs;
- artifact growth and retention;
- critical vulnerabilities and unowned risk exceptions;
- architecture decisions, migrations, and deployment changes.
