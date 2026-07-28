# Disaster recovery design

This is a recovery design and test contract. It is not evidence that a hosted restore has passed.

## Proposed recovery objectives

| Data or service | RPO | RTO | Recovery source |
| --- | ---: | ---: | --- |
| Operation ledger and external references | 0 for committed records | 30 minutes | Synchronous managed database plus encrypted backups |
| Approval and workflow checkpoints | 5 minutes | 60 minutes | Managed checkpoint database and point-in-time recovery |
| Audit evidence | 0 for accepted events | 60 minutes | Immutable replicated audit backend |
| Application configuration | Repository revision | 30 minutes | Signed image, deployment manifests, secrets manager |
| Analytics and non-critical metrics | 24 hours | 24 hours | Telemetry retention/export |

## Recovery order

1. Contain side effects and preserve provider evidence.
2. Restore identity, policy configuration, secrets access, and revocation data.
3. Restore the operation ledger and audit backend before workflow checkpoints.
4. Reconcile every `in_progress` and `external_succeeded` operation with its provider.
5. Restore approval queues without silently carrying forward expired decisions.
6. Enable read-only traffic, then deterministic supported workflows, then provider side effects.
7. Reintroduce model canaries only after deterministic acceptance and reconciliation complete.

## Required restore exercise

Quarterly, restore encrypted backups into an isolated account, verify checksums and access controls,
reconcile a seeded mix of completed, response-lost, and in-progress operations, and execute the
flagship scenario through approval and replay. Record actual RPO/RTO, unresolved records, operator
steps, and evidence links. A paper walkthrough does not satisfy the restore gate.

## Open production inputs

The managed database, region topology, backup product, KMS ownership, provider reconciliation APIs,
incident commander, and regulatory retention rules must be selected before this design becomes an
executable hosted runbook.
