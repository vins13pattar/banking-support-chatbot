# ADR 0006: Use typed failures and bounded replanning

- Status: Accepted
- Date: 2026-07-28

## Context

Blind retries can duplicate side effects; immediate failure can abandon recoverable work.

## Decision

Classify timeout, temporary, permanent, incomplete, response-lost, policy-denied, and duplicate
outcomes. Retry only registry-approved categories with the same operation key, bounded attempts and
revisions; otherwise preserve partial state and escalate.

## Consequences

Recovery behavior is testable and provider-specific policy can be added. Unknown failures default to
safe non-completion rather than execution optimism.
