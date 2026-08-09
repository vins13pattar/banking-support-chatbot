# Production-readiness checklist

The repository is a locally verified reference platform. It is not production-ready until every
applicable external gate below has current evidence.

## Verified locally

- [x] Credential-free deterministic demo completes with one injected timeout and one safe replan.
- [x] 73 backend tests pass, including restart, replay, response-loss, injection, approval, budget,
  planner-release, deterministic-fallback, and concurrent reliability cases.
- [x] Ruff, focused mypy, and Python dependency audit pass.
- [x] Admin lint/test/build and production dependency audit pass.
- [x] Customer format/test/build and production dependency audit pass.
- [x] 100-scenario evaluation passes all hard quality gates.
- [x] 200-run concurrent local reliability experiment passes timeout, response-loss, approval
  restart, and duplicate-replay safety gates.
- [x] Planner release controls pin the policy prompt fingerprint, support deterministic canary
  routing, and immediately fall back on bounded provider failures.
- [x] Proposed SLOs, degradation response, disaster recovery, and incident-tabletop facilitator
  material are documented with explicit hosted acceptance boundaries.
- [x] Docker Compose configuration and LangGraph API image build pass.
- [x] CI, dependency review, Dependabot, and secret scanning are defined.
- [x] Provider-neutral OIDC verification, role/step-up dependencies, tenant-scoped operational
  records, reviewer binding, an authenticated fixed-upstream BFF, signed delegated graph context,
  private Compose graph ingress, and default-deny LangGraph authorization are implemented and
  credential-free tested.
- [x] OIDC session identifiers and authentication time are carried through the signed private-graph
  context; privileged API and graph paths reject stale step-up assurance under a bounded policy.
- [x] A credential-safe, non-mutating hosted acceptance runner turns selected-provider claim mapping,
  authorization, and direct-graph ingress requirements into a repeatable external evidence artifact.
- [x] Bearer-mode browser connections are fixed to deployment configuration; graph mutation and
  resume actions use a default-deny role/assurance matrix; flagship approval identity, object scope,
  and expiry are bound by a dedicated signed token; mandatory audit failures stop sensitive work.
- [x] Local Compose requires generated database/admin credentials, binds optional published tools to
  loopback, and does not publish the LangGraph checkpoint database.
- [x] The warm-key identity cryptographic hot path is locally measured; hosted proxy/JWKS/load
  performance remains an external gate.
- [x] Restricted payment/authentication fields are classified and rejected before graph or approval
  persistence; audit and ticket text is recursively redacted and masked identifiers remain usable.
- [x] Approval operations require exclusive same-tenant queue claims, enforce maker-checker conflict
  rules, validate decision reason codes, and persist explicit escalation-queue handoffs.
- [x] Adversarial planner tests prove model-proposed tools, arguments, permissions, risk, and approval
  metadata remain subordinate to deterministic policy and produce no unauthorized side effect.
- [x] Customer and admin Chromium runs pass automated WCAG A/AA, keyboard-focus, and horizontal-
  overflow checks at desktop and mobile viewports (four local browser runs).
- [x] All Compose and Dockerfile base images are digest pinned; the private graph workload runs as a
  fixed non-root UID with a read-only filesystem, dropped capabilities, and no-new-privileges.
- [x] The reference SQLite operation ledger is explicitly disabled for production graph startup;
  production remains blocked until a managed transactional implementation is selected and tested.
- [x] A pinned CodeQL/SBOM/license/IaC/container-scan/provenance workflow is defined. Local image and
  IaC scans pass the high/critical threshold under nine owned upstream exceptions expiring
  2026-09-01; medium/low findings are not represented as resolved.

## Identity, authorization, and data

- [ ] Connect approved customer and phishing-resistant workforce IdPs to the implemented
  provider-neutral OIDC contract; validate issuer/audience/claim mappings and token refresh.
- [ ] Validate session revocation propagation and maker-checker separation with the selected
  providers. Local session correlation plus role, assurance, step-up freshness, tenant, and reviewer
  enforcement is implemented.
- [ ] Confirm the hosted LangGraph product/license supports custom auth and deny all direct public
  graph ingress in the deployed network.
- [x] Classify data and locally prohibit PAN/CVV/PIN/OTP/credential persistence with deterministic
  rejection and redaction tests.
- [ ] Implement field encryption, KMS/workload secrets, backup encryption, and key rotation in the
  selected hosted platform.
- [ ] Complete privacy/retention/legal review for each jurisdiction and implement export/deletion/
  legal-hold workflows.

## Provider and consistency controls

- [ ] Integrate bank card, dispute, customer, and delivery providers through sandbox and contract
  tests.
- [ ] Replace SQLite with a managed transactional ledger, reconciliation queue, dead-letter handling,
  external-reference uniqueness, and operator recovery console.
- [ ] Define provider timeouts, rate limits, circuit breakers, retry budgets, and compensation/manual
  repair procedures.
- [ ] Validate delivery-address ownership and step-up requirements with authoritative services.

## Runtime security

- [ ] Place APIs behind TLS, WAF/API gateway, origin/CSRF controls, request/body limits, rate limits,
  bot protection, and abuse monitoring.
- [x] Pin runtime images by digest and use a least-privilege non-root, read-only graph workload.
  Static development credentials and broad database host publication have been removed.
- [ ] Sign and verify published release images in the selected registry and automate digest renewal.
- [x] Add SAST/container/IaC/SBOM/license/provenance gates and a machine-checked, time-bounded
  vulnerability exception process. Hosted workflow acceptance remains separate evidence.
- [x] Complete a reproducible local dependency-license policy review.
- [ ] Complete independent threat-model review, penetration test, and incident-response tabletop.

## Reliability and observability

- [ ] Export structured events to an access-controlled audit/telemetry backend with redaction,
  immutability, retention, alerting, and correlation IDs.
- [ ] Define SLOs for approval latency, task completion, provider errors, duplicates, reconciliation
  lag, queue depth, and escalation; obtain production owners and hosted measurement acceptance.
- [ ] Load/soak/chaos test restart, regional failure, provider latency, retry storms, and partial
  completion in the hosted topology. Local fault-injected concurrency evidence is complete.
- [ ] Establish dashboards, paging, runbooks, on-call ownership, disaster recovery, RPO/RTO, and
  restore testing.

## AI release gates

- [ ] Evaluate the selected model/provider on representative, adversarial, multilingual, and
  regulated-domain datasets with nonzero token/cost tracking.
- [ ] Select and pin the production model version, execute a hosted canary, and monitor drift.
  Versioned prompt fingerprints, deterministic canary routing, and immediate fallback are implemented.
- [ ] Approve trace/export data handling and prohibit sensitive prompt retention by vendors.
- [x] Confirm locally that a model remains advisory: policy, identity, approval, idempotency, and
  execution stay deterministic, including adversarial metadata-downgrade tests.

## UX and operations

- [x] Run automated WCAG A/AA, keyboard-focus, and responsive overflow checks in Chromium for both
  interfaces at desktop and mobile viewports.
- [ ] Complete manual screen-reader testing and real browser/device coverage with accessibility
  reviewers.
- [x] Add exclusive queue ownership, maker-checker conflict rules, required reason codes, and a
  durable local escalation handoff. Authenticated reviewer identity and tenant binding are enforced.
- [ ] Run user research with customers, fraud operations, disputes, accessibility, legal, and
  compliance teams.
- [ ] Validate deployed public routes and complete a recorded end-to-end acceptance run against a
  provider sandbox. Run `make acceptance-hosted` for the non-mutating identity/network slice and
  retain the external report with the deployment revision.
