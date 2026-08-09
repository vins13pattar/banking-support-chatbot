# Security Hardening Proposal: Establish One Identity And Authorization Boundary

## Decision

Choose where customer and workforce identity becomes authoritative, where tenant and role policy is
evaluated, and whether the LangGraph API remains publicly reachable.

## Executive Recommendation

We have three serious choices: **Option 1, Route guards on current services**, adds verified tokens
and authorization dependencies to the existing public surfaces; **Option 2, Authenticated BFF with a
private graph**, moves browser-facing authority into one owned boundary; and **Option 3, External
policy decision point**, adds centrally managed policy decisions to the private-service design.

I recommend Option 2 under the current constraints. It removes caller authority over graph identity
without requiring a new policy platform. Option 1 is a proportionate tactical step if deployment
topology cannot change immediately. Option 3 becomes preferable when several services share complex,
frequently changing authorization rules and a policy team can operate the additional dependency.

## Evidence

I inspected the API and flagship graph. The evidence most influencing this diagnosis is that the
public API does not produce a trusted principal, yet the graph uses identity-shaped state to cross
its authentication gate.

| Evidence | Finding or document | What it establishes |
| --- | --- | --- |
| `E-AUTH-1` | `backend/src/api/routes.py:22-67` | Privileged ticket, approval, decision, and audit routes have no identity dependency; login returns a fixed mock token. |
| `E-AUTH-2` | `backend/src/graphs/flagship_graph.py:162-178` | Authentication is a Boolean check over caller-supplied `customer_verified` and `customer_id`. |
| `E-AUTH-3` | `backend/src/graphs/flagship_graph.py:461-569` | The graph validates plan, role, scope, and expiry, but the submitted payload supplies actor ID and role. |
| `E-RUNTIME-1` | `docker-compose.yml:1-163` | The explicitly local topology publishes application/database ports and uses fixed credentials, a `latest` image, bind mounts, and development commands. |

Observed: the graph contains valuable deterministic controls and rejects absent authentication,
wrong roles, expired approvals, and scope mismatches. Observed: none of the inspected entry routes
cryptographically binds state to a customer, workforce actor, tenant, session, or step-up event.
Inferred: authority is divided between callers, API handlers, and graph state rather than being
derived once from a verified identity context. That inference explains why adding another graph check
alone cannot establish who the actor actually is.

## Current Design And Failure Mode

The browser can reach public application services, while the API exposes privileged reads and an
approval mutation without an authentication dependency. The flagship graph correctly treats policy
and approval as deterministic, but its authentication input is not produced by a trusted boundary.
An attacker who can call these surfaces does not need to defeat the planner; they can target the
identity assumptions before planning begins or assert an approval actor in the resume payload.

This does not prove a production exploit because the repository is a local reference stack. It does
show that deploying the topology as-is would make network placement or an undocumented upstream
control carry the authorization burden.

## Desired Invariants

- Every protected request has a verified issuer, subject, audience, tenant, session, and expiry.
- Customer IDs, workforce actor IDs, roles, and tenant scope are derived server-side, never accepted
  as authority from request or graph state.
- Customer and admin approval actors are distinct verified principals; maker-checker conflicts fail
  closed.
- High-risk actions require a recent step-up claim and can be revoked before execution.
- The graph and provider capabilities are private and accept only authenticated service identity.
- Authorization decisions and policy versions are auditable without storing sensitive token bodies.
- Health endpoints may be public, but ticket, approval, audit, graph, and tool surfaces are not.

## Constraints And Non-Goals

We must preserve deterministic graph policy, scoped approvals, credential-free tests, and a usable
local demo. This proposal does not select an IdP, WAF, gateway product, ABAC language, jurisdictional
retention rule, or customer enrollment journey. Transport security, rate limiting, secrets, and
container hardening remain necessary regardless of option.

## Before Architecture

The current edges show two public callers reaching services that do not own an authenticated
principal. The policy graph is downstream of that missing trust decision.

```mermaid
flowchart LR
  U["Customer browser"] --> API["Public FastAPI routes"]
  A["Admin browser"] --> API
  API --> G["LangGraph API"]
  U --> G
  A --> G
  API -. "mock token / no route guard" .-> ID["Caller-supplied identity fields"]
  G --> P["Policy and approval checks"]
  P --> T["Banking tool capability"]
```

[Diagram source](../diagrams/identity-authorization-boundary-before.mmd)

The decision-relevant edge is browser-to-graph authority: once identity-shaped values reach the
graph, downstream role and scope checks cannot establish their provenance.

## Options

### Option 1: Route guards on current services

This baseline preserves the current topology. We would validate customer and workforce tokens on
each public service, add typed principal dependencies to every protected route, derive graph state
from those principals, and require service credentials between API and graph. The attractive part is
a short migration that immediately removes the fixed mock token and obvious unguarded routes.

What gives me pause is recurrence. FastAPI and LangGraph remain independently public enforcement
surfaces, so audience, tenant, revocation, step-up, and maker-checker rules can drift. We would need a
shared authorization package, negative route inventory tests, default-deny middleware, and gateway
rules that deny direct graph access. Rollout can begin endpoint by endpoint behind a feature flag;
rollback must disable protected endpoints rather than restore mock authentication.

```mermaid
flowchart LR
  U["Customer browser"] --> API["Public FastAPI routes"]
  A["Admin browser"] --> API
  IDP["Customer + workforce IdPs"] --> V["JWT validation and route guards"]
  API --> V
  V --> G["Public LangGraph API"]
  U --> G
  A --> G
  G --> P["Graph policy and approval checks"]
  P --> T["Banking tool capability"]
```

[Diagram source](../diagrams/identity-authorization-boundary-route-guards-after.mmd)

| Change | Before | After | Security consequence | Cost |
| --- | --- | --- | --- | --- |
| Principal | Caller fields/mock token | Verified token principal | Removes trivial identity assertion | Token integration and revocation |
| Route policy | No dependencies | Default-deny typed guards | Protects observed API routes | Guard inventory can drift |
| Graph exposure | Public | Public but authenticated | Narrows access, does not remove surface | Duplicate enforcement |
| Rollback | Reference behavior | Disable protected routes | Avoids insecure fallback | Availability impact |

### Option 2: Authenticated BFF with a private graph

This structural option makes one browser-facing API/BFF own token verification, session and CSRF
controls, tenant derivation, role/ABAC checks, step-up freshness, and approval actor binding. It passes
a signed or mutually authenticated internal execution context to a private graph API. The graph
still rechecks plan, permission, approval scope, expiry, and tool policy, but it no longer accepts
browser identity as authority.

The strongest case is comprehensibility: reviewers can trace one external trust transition and one
internal service identity edge. It also lets customer and workforce sessions have different issuers
and policies without teaching graph nodes about browser security. The added hop costs serialization
and latency; however, no benchmark has been run. We should compare p50/p95 latency and CPU at the BFF
under the flagship load profile, with a threshold agreed before rollout.

We can introduce the BFF in shadow mode, then route read-only traffic, then approvals, and finally
side effects. Direct graph ingress must be denied before side effects move. Rollback routes traffic to
the previous guarded API only while keeping provider capabilities private.

```mermaid
flowchart LR
  U["Customer browser"] --> GW["TLS/WAF/API gateway"]
  A["Admin browser"] --> GW
  IDP["Customer + workforce IdPs"] --> BFF["Authenticated API/BFF"]
  GW --> BFF
  BFF --> AZ["Owned subject, tenant, role, step-up checks"]
  AZ --> G["Private LangGraph API"]
  G --> P["Graph policy and scoped approval checks"]
  P --> T["Private banking tool capability"]
```

[Diagram source](../diagrams/identity-authorization-boundary-authenticated-bff-after.mmd)

| Change | Before | After | Security consequence | Cost |
| --- | --- | --- | --- | --- |
| External boundary | Multiple public services | Gateway plus BFF | Centralizes verified principal and request controls | One critical service/hop |
| Graph identity | Caller state | BFF-derived internal context | Removes browser authority over customer/role | Internal credential lifecycle |
| Graph/provider reachability | Public ports | Private network identity | Shrinks attack surface | Deployment topology change |
| Policy ownership | Distributed | BFF identity policy plus graph action policy | Separates identity from execution policy | Contract/version management |

### Option 3: External policy decision point

This foundational option starts from Option 2 and externalizes authorization decisions. The BFF
builds a normalized principal/resource/action context, a policy decision point returns allow/deny,
obligations, and policy version, and local enforcement points fail closed. It is strongest when policy
must be reviewed independently, shared across services, simulated before release, and changed without
application deployment.

The new dependency is material. Policy availability enters the approval and action critical path;
caching improves resilience but makes revocation and freshness harder. Policy inputs can also become
a sensitive telemetry surface. We would need bounded decision time, deny-by-default behavior,
versioned bundles, decision logs with redaction, emergency rollback, and a clear cache policy. Memory
and CPU rise through the client/cache or sidecar, but we cannot quantify them until a product and
deployment mode are chosen.

Rollout should evaluate decisions without enforcement, compare them to BFF-local results, then
enforce read-only and high-risk paths in stages. Rollback pins the last accepted policy bundle and
keeps local emergency-deny controls; it must not become allow-on-error.

```mermaid
flowchart LR
  U["Customer browser"] --> GW["TLS/WAF/API gateway"]
  A["Admin browser"] --> GW
  IDP["Customer + workforce IdPs"] --> BFF["Authenticated API/BFF"]
  GW --> BFF
  BFF --> PDP["External policy decision point"]
  PDP --> PE["Decision plus policy version"]
  PE --> G["Private LangGraph API"]
  G --> P["Local policy enforcement point"]
  P --> T["Private banking tool capability"]
```

[Diagram source](../diagrams/identity-authorization-boundary-policy-service-after.mmd)

| Change | Before | After | Security consequence | Cost |
| --- | --- | --- | --- | --- |
| Authorization policy | Application code | Versioned external policy | Central review and reuse | New critical dependency |
| Decision evidence | Application events | Policy-versioned decisions | Better decision auditability | Sensitive context handling |
| Failure behavior | Local process | Fail-closed network/cache path | Controlled outage semantics | Availability/caching design |
| Migration | Direct code change | Shadow then enforcement | Detects policy mismatch | Dual-policy period |

## Comparison

| Dimension | Option 1: Route guards | Option 2: Authenticated BFF | Option 3: Policy decision point |
| --- | --- | --- | --- |
| Security | Improves known routes; public surfaces and drift remain | Removes direct graph exposure and caller identity authority | Adds centralized policy governance; PDP compromise/availability matter |
| Performance | One local validation per surface; likely small, unmeasured | Adds gateway/BFF hop and serialization | Adds policy lookup or cache on top of BFF |
| Memory | Token key/cache state per service | Session/key state concentrated in BFF | Adds policy bundle/cache or sidecar |
| Reliability | Few new components; inconsistent failure modes possible | BFF is a clear critical dependency with deterministic fallback behavior | PDP/cache consistency and fail-closed availability require design |
| Operability | Route inventories across services | One external boundary and internal credential rotation | Policy lifecycle, decision logs, bundle rollout, and on-call |
| Migration | Lowest topology change | Moderate staged routing/private-network change | Highest; depends on Option 2 foundation |

No row is measured. Validation must use the same authenticated request mix, concurrency, token sizes,
and failure cases across baseline and candidate designs.

## Recommendation

I recommend Option 2. We keep deterministic action policy close to the graph while moving identity
provenance, session controls, tenant scope, and browser protections to one owned boundary. This is
the smallest design that removes the dangerous authority edge rather than guarding it twice.

Option 1 should win if the production topology cannot support private graph ingress in the first
release, provided it is treated as a time-bounded migration state. Option 3 should win if an
organizational policy platform already exists or independent policy ownership is a launch
requirement.

## Evidence Coverage And Residual Risk

| Evidence | Option 1 | Option 2 | Option 3 | Residual risk |
| --- | --- | --- | --- | --- |
| `E-AUTH-1` — unguarded privileged routes | Addresses with route dependencies | Addresses at BFF default-deny boundary | Addresses at BFF/PDP boundary | IdP/session misconfiguration |
| `E-AUTH-2` — caller-asserted graph identity | Mitigates if every path derives state | Addresses by private graph and internal context | Addresses with private graph and policy obligations | Internal service credential compromise |
| `E-AUTH-3` — payload-supplied approval actor | Addresses by overriding payload actor | Addresses by BFF-bound actor | Addresses with BFF actor plus PDP separation rules | Compromised valid reviewer session |
| `E-RUNTIME-1` — local development exposure | Mitigates only when guarded services and databases are no longer directly exposed | Addresses by placing the BFF at controlled ingress and making graph/providers private | Addresses through the same private topology as Option 2 | Image pinning, secrets, workload hardening, and supply-chain controls remain separate work |

All options still require phishing-resistant workforce authentication, customer step-up, secure
session design, revocation, data classification, secrets/KMS, TLS/WAF/rate limiting, and independent
security testing.

## Migration And Rollout

Implement tactical default-deny route guards and remove fixed mock login outside explicit demo mode
regardless of target option. Inventory every public route and graph ingress. Establish principal and
internal execution-context schemas, then add negative authorization contract tests. For Option 2,
shadow the BFF, progressively route read-only and approval traffic, deny direct graph ingress, and
only then enable provider side effects. Retain a kill switch that disables side effects and routes
supported requests to human handling.

## Validation Plan

- Verify issuer, audience, signature, expiry, not-before, tenant, subject, session, and step-up
  failures for both customer and workforce tokens.
- Prove horizontal and vertical isolation across customers, tenants, roles, plan revisions, and
  approval actors.
- Attempt direct graph and provider access from public and untrusted network identities.
- Exercise revocation between approval and execution, expired step-up, maker-checker self-approval,
  CSRF, origin mismatch, replay, oversized bodies, and rate limits.
- Compare authenticated baseline and candidate p50/p95 latency, error rate, CPU, and memory at the
  agreed peak concurrency; reject a design exceeding the agreed budget.
- Conduct threat-model review and penetration testing before public acceptance.

## Implementation Work Packages

- Principal, tenant, session, and internal execution-context contracts.
- Customer/workforce IdP adapters and key rotation.
- Default-deny route inventory and authorization test matrix.
- Private graph/provider network policy and service identity.
- Step-up, revocation, maker-checker, queue ownership, and audit integration.
- Gateway request controls, telemetry redaction, dashboards, alerts, rollout, and rollback.

## Open Questions

- Which customer and workforce IdPs, token audiences, and phishing-resistant factors are approved?
- Is this single-tenant, bank-tenant, or business-unit multi-tenant, and who owns tenant membership?
- What freshness is required for customer and admin step-up?
- Can LangGraph ingress be private in the selected deployment platform?
- Is there an existing policy platform whose availability and ownership justify Option 3?
