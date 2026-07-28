# Security Hardening Review: Banking Support Reference Platform

## Evidence Basis

I inspected the API, flagship graph, operation ledger, and local deployment topology at revision
`3126c39`. The strongest evidence is direct: privileged API routes do not consume an authenticated
principal, the graph accepts identity-shaped state from its caller, and the production entrypoint
uses a process-local SQLite ledger. These are appropriate reference-platform shortcuts, but they put
production authority on trust boundaries that are not independently verifiable.

## Constraints

We need to preserve the credential-free demo, deterministic policy and approval behavior, and the
current frontend contracts where practical. No production IdP, cloud platform, managed database,
provider SLA, latency budget, or recovery staffing model has been selected. Therefore all
performance and resource effects below are source-derived or hypothetical, not benchmark claims.

## Opportunity Portfolio

| Opportunity | Evidence | Options | Recommendation | Proposal |
| --- | --- | --- | --- | --- |
| Establish one identity and authorization boundary | Unauthenticated privileged routes and caller-asserted graph identity (`E-AUTH-1` to `E-AUTH-3`) | Route guards; authenticated BFF/private graph; external policy decision point | Authenticated BFF/private graph under current constraints | [Identity and authorization boundary](proposals/identity-authorization-boundary.md) |
| Make side-effect consistency a shared production service | Runtime-local ledger and no reconciliation worker (`E-LEDGER-1`, `E-LEDGER-2`) | Managed ledger; ledger plus outbox/reconciler; workflow platform | Ledger plus outbox/reconciler for real providers | [Side-effect consistency boundary](proposals/side-effect-consistency-boundary.md) |

## Recommendation Summary

For identity, I recommend that we put an authenticated API/BFF in front of private graph and provider
interfaces. It gives us one place to derive customer, workforce, tenant, session, and step-up claims
and prevents the browser from asserting graph identity. Local route guards are a useful tactical
protection, but they leave multiple public enforcement surfaces. An external policy decision point
becomes preferable when policy ownership, auditability, and multi-service reuse justify its
operational cost.

For consistency, I recommend a managed transactional ledger with an outbox-driven reconciliation
worker and maker-checker recovery queue. A managed ledger alone is the fastest safe migration, but
real provider ambiguity eventually needs active reconciliation and operator ownership. A durable
workflow product should win only if the organization already operates one or needs broader
long-running orchestration than this bounded flagship flow.

## Next Decisions

Select one option for each opportunity before implementation planning. We also need the intended IdP
and token shape, tenant model, deployment platform, provider idempotency/reconciliation contracts,
RPO/RTO, and operational ownership. The runtime-development exposure in `docker-compose.yml` should
remain explicitly local until the chosen production boundary is implemented.
