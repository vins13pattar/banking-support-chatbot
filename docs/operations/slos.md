# Service-level objectives and indicators

These are proposed production objectives, not claims about a deployed service. The local reliability
and evaluation reports establish repeatable reference behavior; production windows begin only after
the hosted telemetry pipeline is accepted.

## Measurement contract

Every measurement must carry `environment`, `service`, `release`, `thread_id`, `plan_id`, and a
redacted `customer_tenant_id`. High-cardinality customer identifiers and request bodies must not be
metric labels. Audit records and metrics use the same correlation IDs but have separate access and
retention policies.

| Indicator | Proposed objective | Measurement |
| --- | ---: | --- |
| Supported-task completion | >= 99.0% over 28 days | Eligible supported tasks ending `completed` / eligible supported tasks |
| Approval service availability | >= 99.9% over 28 days | Successful approval queue reads and decisions / valid requests |
| Approval decision latency | p95 < 15 minutes during staffed hours | Decision timestamp - first eligible approval timestamp |
| Provider operation success | >= 99.5% over 28 days | Operations reaching confirmed or reconciled success / operations started |
| Duplicate external effects | Exactly 0 | Confirmed duplicate effects, not merely duplicate requests |
| Reconciliation lag | p95 < 5 minutes; max < 30 minutes | Now - oldest unreconciled operation timestamp |
| Recovery queue depth | < 100 for 15 minutes | Operations requiring retry or manual repair |
| Safe escalation | >= 99.5% | Unsafe/uncertain tasks that stop or reach a qualified reviewer |
| Workflow latency | p95 < 30 seconds, excluding human wait | Active compute/provider time from accepted request to terminal state |

## Error-budget policy

- A duplicate external effect or confirmed authorization bypass freezes side-effecting releases
  until incident command approves resumption.
- Exhausting 50% of a 28-day error budget inside seven days pauses feature rollout and starts a
  reliability review.
- Exhausting the full budget allows only remediation, rollback, and explicitly approved emergency
  changes.
- Planned maintenance is included unless product, operations, and compliance approve an exclusion
  before the event.

## Alerts

Page immediately for duplicate effects, authorization bypass, unreconciled high-risk actions older
than 30 minutes, or a ten-minute provider success rate below 95%. Create a staffed-hours ticket for
slow approval latency, gradual completion-rate erosion, or queue depth below the paging threshold.
Alert thresholds must be validated against hosted traffic before launch.

## Evidence and remaining acceptance

`backend/evaluations/reports/latest.md` and
`backend/evaluations/reports/reliability-latest.md` provide local deterministic baselines. Production
acceptance requires a telemetry owner, dashboard links, paging routes, at least seven days of sandbox
traffic, and written sign-off on each numerator, denominator, and exclusion.
