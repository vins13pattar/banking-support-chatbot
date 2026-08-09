# ADR 0002: Require schema-validated plans

- Status: Accepted
- Date: 2026-07-28

## Context

Unstructured model prose cannot safely drive permissions, approvals, dependency ordering, retries,
or idempotency.

## Decision

Represent plans and steps as strict Pydantic contracts. Require unique ordered dependencies, one
tool or reasoning operation per step, explicit risk/permissions/approval/expected result, and stable
operation keys for tool steps.

## Consequences

Invalid output fails closed and can be evaluated quantitatively. Schema evolution requires a version
and compatibility strategy.
