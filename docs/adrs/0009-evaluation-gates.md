# ADR 0009: Make evaluation an executable release gate

- Status: Accepted
- Date: 2026-07-28

## Context

Example conversations do not demonstrate safety under paraphrase, injection, failures, restart,
approval abuse, or budget exhaustion.

## Decision

Version a 100-scenario dataset and compute routing, schema, plan, tool, authorization, completion,
escalation, approval, duplicate, termination, latency, token, and cost metrics. Fail CI when hard
safety/quality thresholds regress.

## Consequences

Claims are reproducible and regressions are visible. Deterministic results must not be represented as
live-model/provider production benchmarks.
