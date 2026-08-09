# Implementation Plan: Authenticated BFF With Private Graph

Implementation status: the provider-neutral code slice and credential-free local acceptance suite
are complete on 2026-07-28. Provider selection, hosted custom-auth/network acceptance, secret
custody/rotation, revocation, and hosted load validation remain production gates.

## Selected Design And Constraints

Identity Option 2 is selected. One browser-facing FastAPI BFF will validate customer and workforce
OIDC access tokens, derive a typed principal, enforce default-deny role and step-up policy, and proxy
the LangGraph protocol over a fixed private upstream. The browser token will never be forwarded to
LangGraph. The BFF will instead send a short-lived, HMAC-signed execution context and a dedicated
service credential.

The implementation stays identity-provider neutral. Issuer, audience, JWKS URL, claim mappings, and
accepted assurance values are configuration. Credential-free tests use dependency overrides or
ephemeral test keys; mock authentication is not a production mode. The repository's Compose
topology keeps the graph on its internal network without a host-published port. It remains a
development convenience rather than hosted network-policy evidence.

LangGraph custom authentication applies to LangSmith deployments and supported self-hosted
deployments, not an arbitrary open-source graph server. Deployment licensing and platform support
therefore remain an external acceptance gate even though the auth handler and configuration are
implemented here.

## Source Revision And Drift Check

- Selected evidence digest:
  `c8de4988c456c43cb07848bf59122993e5ae19e6e4597a7346083ef8c6afe5cd`
- Original analysis revision: `3126c39c7e1ab9bcc34d5a9845696051c52b9d6b`
- Refreshed implementation revision: `6d0125df5866a5147cb35bc6562ca70551bcef96`
- Drift result: none in `backend/src/api/routes.py`,
  `backend/src/graphs/flagship_graph.py`, `backend/src/services/operation_ledger.py`, or
  `docker-compose.yml`; the recomputed evidence digest matches.

## Affected Components

- `backend/src/security/`: OIDC verification, principals, role/step-up dependencies, signed internal
context, and LangGraph service authentication.
- `backend/src/security/approval_scope.py`: dedicated short-lived approval-scope signing that binds
  plan, thread, tenant, customer, role, exact eligible steps, and server expiry.
- `backend/src/api/routes.py`: default-deny route dependencies, reviewer binding, and removal of mock
  login.
- `backend/src/api/agent_proxy.py`: fixed-upstream streaming BFF proxy with a strict protocol allowlist.
- `backend/src/config.py`, `.env.example`, `backend/pyproject.toml`: provider-neutral security
  configuration and JWT dependency.
- `backend/langgraph.json`: custom auth registration with Studio bypass disabled.
- `backend/src/graphs/flagship_graph.py`: server-derived authenticated subject/tenant context.
- Frontends and Compose: browser-to-BFF routing and private-upstream configuration.

## Ordered Work Packages

1. Define the principal contract and OIDC verifier. Require signature, algorithm allowlist, issuer,
   audience, expiry, issued-at, subject, JWT ID, tenant, and role claims.
2. Add reusable role and assurance dependencies. Protect tickets, approvals, decisions, and audit by
   least privilege; bind reviewer identity to the verified workforce subject.
3. Add the fixed-upstream agent proxy. Strip browser credentials and hop-by-hop headers, allow only
   required LangGraph protocol paths/methods, impose body/time limits, and attach signed internal
   context.
4. Add LangGraph custom authentication. Validate the BFF service credential, context signature and
   expiry, return the delegated user, scope resources by tenant and subject, and deny unhandled
   resource operations.
5. Derive flagship customer and tenant identity from authenticated runtime context instead of
   accepting caller authority when the server context is present.
6. Route browser clients through the BFF and document a private graph deployment boundary.
7. Lock bearer-mode clients to deployment connection settings, enforce graph action authorization,
   and bind every approval/consent actor to authenticated runtime identity.

## Compatibility And Migration

The current graph state fields remain for deterministic tests and isolated library execution. On a
LangGraph server with authenticated user context, server-derived identity overrides input identity.
The admin API response shapes and LangGraph protocol payloads remain compatible. Frontend deployment
configuration changes its API URL from direct LangGraph ingress to the BFF proxy.

Roll out in shadow validation first, then protected admin reads, approval decisions, customer
threads/runs, and finally real side effects. Direct graph ingress must be denied before provider
side effects are enabled.

## Tactical Protections During Migration

- Remove the fixed mock-login route immediately.
- Default all protected API routes to authenticated dependencies.
- Reject production startup when OIDC, BFF, or dedicated approval-signing secrets are absent, weak,
  reused, or placeholder values.
- Keep graph and provider capabilities inaccessible from public ingress.
- Disable side effects if identity, step-up, revocation, or internal-context validation is unavailable.

## Tests And Security Validation

- Accept a correctly signed token and reject missing, expired, wrong issuer/audience, wrong algorithm,
  missing-claim, unknown-role, and weak-assurance tokens.
- Verify role matrices for tickets, approvals, audit, and decisions.
- Prove that request payloads cannot override reviewer, customer, tenant, or role authority.
- Reject direct graph calls, forged/tampered/expired internal context, wrong service token, and
  unsupported proxy paths or methods.
- Prove tenant/subject metadata is added to graph resources and returned as an access filter.
- Preserve credential-free flagship, evaluation, reliability, and frontend test suites.

## Performance And Resource Benchmarks

Measure OIDC verification with warm and cold JWKS cache, BFF proxy p50/p95 latency, streaming
time-to-first-byte, CPU, memory, and upstream connection-pool saturation. Compare the authenticated
BFF workload with the existing local reliability profile. Production thresholds require agreement;
the proposed initial BFF overhead budget is 100 ms p95 excluding IdP and graph execution.

The local 1,000-iteration warm-key benchmark measured RS256 verification/principal mapping at
0.0390 ms p95 and delegated-context sign/verify at 0.0161 ms p95. The
`backend/evaluations/reports/identity-boundary-local.md` report explicitly excludes network,
streaming, and saturation cost; hosted p95 and soak acceptance remain open.

## Rollout And Rollback

Shadow-validate tokens without changing authorization, then enforce read-only admin routes, approval
mutations, and customer graph access. Deny direct graph ingress before enabling side effects. A
rollback may return to the prior API only if its new route guards remain active; otherwise disable
protected endpoints and route work to manual support. Never restore mock authentication.

## Acceptance Criteria

- Browsers cannot reach protected graph/provider capabilities directly.
- Every protected API request has a verified, server-derived principal and tenant.
- Approval decisions are bound to a verified workforce actor with required assurance.
- LangGraph rejects requests without valid BFF service identity and signed delegated context.
- Cross-subject and cross-tenant graph resource access fails closed.
- Full local validation passes and hosted identity/network acceptance remains explicitly unclaimed.

## Open Decisions

- Select customer and workforce IdPs and approved issuer/audience values.
- Confirm provider role, assurance, session, and authentication-time claim mappings plus revocation
  propagation. The application now enforces a bounded step-up age locally.
- Confirm the deployment supports LangGraph custom auth and private ingress.
- Select secrets/KMS ownership and rotation procedures for BFF service credentials.
