# ADR 0005: Separate checkpointing from side-effect recovery

- Status: Accepted
- Date: 2026-07-28

## Context

Conversation checkpoints cannot prove whether an external financial action happened when a process
crashes or a response is lost.

## Decision

Use stable operation keys and request hashes in a separate durable ledger. Persist attempt state and
external success before completing graph state; recover stored successes and suppress completed
duplicates.

## Consequences

Retries/restarts can be safe and reconciliation is explicit. The local SQLite implementation must
be replaced by a managed transactional store for production.
