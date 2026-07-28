# ADR 0004: Bind HITL decisions to exact scope

- Status: Accepted
- Date: 2026-07-28

## Context

A generic approve/reject flag can be replayed, over-broadened, or applied after a plan changes.

## Decision

Bind decisions to actor role/identity, plan ID/revision, expiry, approved step IDs, exact optional
argument edits, and reviewer comment. Require customer and admin coverage for each high-risk action.

## Consequences

Reviewers see meaningful consequences and stale/wrong-scope decisions fail closed. Real deployment
still needs signed identity, server-side RBAC, and maker-checker policy.
