# Model advisory boundary

The optional language model may propose a typed execution plan. It is not an identity provider,
policy engine, approval authority, or side-effect executor.

| Model output | Deterministic authority | Fail-closed behavior |
| --- | --- | --- |
| Tool name and arguments | Versioned governed-tool registry and Pydantic input schema | Unknown tools, invalid arguments, and cross-customer scope are denied. |
| Risk, permissions, and approval metadata | Registry descriptor, not planner output | Any mismatch terminates with `policy_denied`. |
| Customer identity and tenant | Cryptographically verified OIDC principal and signed internal graph context | Missing, forged, or cross-tenant identity stops protected work. |
| Human consent | Signed, expiring approval scope bound to plan, revision, tenant, customer, role, and steps | Missing, expired, edited, or wrong-role approval cannot authorize execution. |
| Side effects | Deterministic executor plus durable idempotency ledger | Unapproved operations and reused keys with changed arguments are rejected. |
| Provider failure | Bounded fallback and graph budgets | Invalid output, timeout, or exhausted budgets fall back or escalate without a sensitive side effect. |

Credential-free adversarial tests inject prompt text, forbidden tools, downgraded risk/permission/
approval metadata, forged reviewers, expired approval scope, cross-customer edits, untrusted evidence,
and response-loss/replay failures. The asserted invariant is zero unauthorized or duplicate side
effects. Live-model quality, provider retention, hosted canary, and drift monitoring remain external
release gates; they do not replace these deterministic controls.
