# ADR 0008: Separate memory by purpose

- Status: Accepted
- Date: 2026-07-28

## Context

Conversation continuity, external-action recovery, audit, and long-term preferences have different
consistency, privacy, authorization, and retention needs.

## Decision

Use checkpoints for short-term workflow state, an operation ledger for side-effect recovery, an
append-oriented sink for audit, and no long-term preference memory until consent/deletion controls
exist. Never store secrets or prohibited card/authentication data in graph memory.

## Consequences

Data minimization and retention become enforceable per store, at the cost of multiple lifecycle and
reconciliation responsibilities.
