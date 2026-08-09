# ADR 0007: Keep model providers lazy and replaceable

- Status: Accepted
- Date: 2026-07-28

## Context

Import-time model construction broke keyless tests and coupled orchestration to one vendor.

## Decision

Define a planner protocol, use a deterministic default, and construct the optional OpenAI structured
planner only when explicitly selected with credentials. Keep policy outside the provider.

## Consequences

CI/demo are deterministic and provider-neutral. Live provider quality, latency, cost, privacy, and
drift remain separate release evidence.
