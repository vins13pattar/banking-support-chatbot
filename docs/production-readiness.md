# Production-readiness checklist

The repository is a locally verified reference platform. It is not production-ready until every
applicable external gate below has current evidence.

## Verified locally

- [x] Credential-free deterministic demo completes with one injected timeout and one safe replan.
- [x] 40 backend tests pass, including restart, replay, response-loss, injection, approval, budget,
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

## Identity, authorization, and data

- [ ] Replace mock authentication with a customer IdP and phishing-resistant workforce IdP.
- [ ] Enforce server-side RBAC/ABAC, tenant scope, maker-checker separation, session revocation, and
  re-authentication for high-risk actions.
- [ ] Classify data; prohibit PAN/CVV/PIN/OTP storage; implement masking, field encryption, KMS,
  secrets management, backup encryption, and key rotation.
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
- [ ] Remove Docker development credentials and `latest` images; use signed, pinned images and
  least-privilege non-root workloads.
- [ ] Add SAST/container/IaC/SBOM/signing/provenance gates and resolve all accepted vulnerabilities
  through a time-bounded exception process.
- [ ] Complete independent threat-model review, penetration test, dependency-license review, and
  incident-response tabletop.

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
- [ ] Confirm a model remains advisory: policy, identity, approval, idempotency, and execution stay
  deterministic.

## UX and operations

- [ ] Complete keyboard/screen-reader/WCAG testing and responsive/device coverage.
- [ ] Add authenticated reviewer identity, queue ownership, dual-control conflict rules, reason
  codes, and escalation handoff.
- [ ] Run user research with customers, fraud operations, disputes, accessibility, legal, and
  compliance teams.
- [ ] Validate deployed public routes and complete a recorded end-to-end acceptance run against a
  provider sandbox.
