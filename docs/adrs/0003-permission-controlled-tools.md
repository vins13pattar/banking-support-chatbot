# ADR 0003: Centralize tool governance

- Status: Accepted
- Date: 2026-07-28

## Context

Tool decorators alone do not encode runtime customer scope, risk, approval, retry, idempotency, or
audit requirements.

## Decision

Register each capability with input/output types, version, permission, risk, approval, timeout,
retryable failures, idempotency, and audit fields. Expose only the capability named by the current
validated step and recheck all metadata at execution.

## Consequences

Models cannot invent or broaden capabilities. Registration is more deliberate and must be extended
for every provider tool.
