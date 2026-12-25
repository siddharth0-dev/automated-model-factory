# Service-Level Objectives

The targets below are the initial operating contract. They are targets for review,
not claims that the development Compose environment has been externally validated.

| SLO | Target | Indicator | Alert and review threshold |
|---|---:|---|---|
| API availability | 99.9% monthly | Successful `/health/live` and `/health/ready` probes | Availability burn is reviewed weekly and after incidents |
| API latency | 95% of requests below 500 ms | Application metrics or load probe p95 | P95 above 500 ms for 15 minutes |
| Queue age | 95% of jobs start within 5 minutes | Run submission to worker start time | Queue age above 5 minutes for 10 minutes |
| Run reliability | 99% of submitted runs reach a terminal outcome | Submitted runs divided by terminal runs | Failure or timeout ratio above 1% weekly |
| Recovery | RPO 24 hours; RTO 4 hours | Last successful backup and measured restore time | Restore drill overdue or restore exceeds RTO |

## Error budget

- Monthly API availability budget: 43.2 minutes at 99.9%.
- A single incident consumes this budget only for the availability it would not
  otherwise have measured.
- Pause non-urgent feature work when 50% of the monthly budget is consumed.
- Hold a corrective review when 100% is consumed.

## Review cadence

- Capacity and queue review: weekly.
- SLO and error-budget review: monthly.
- Database restore drill: quarterly.
- Dependency and base-image review: weekly for critical advisories and monthly
  for routine upgrades.
- Migration review: before each schema change and after every production release.
