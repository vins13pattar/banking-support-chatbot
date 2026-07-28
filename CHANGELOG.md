# Changelog

## Unreleased

### Added

- Deterministic planner release profiles with prompt fingerprints, stable canary routing, and
  immediate credential-free fallback on bounded provider failures.
- A concurrent 200-run reliability experiment covering timeout recovery, response loss after an
  effect, approval-interrupt restart, and duplicate replay.
- Proposed SLOs, a degradation runbook, disaster-recovery design, and incident-tabletop package.
- A source-backed security hardening portfolio comparing identity/authorization and provider
  consistency boundaries without prematurely selecting a production architecture.

### Changed

- CI now runs the concurrent reliability smoke gate and type-checks its implementation.
- Production-readiness evidence distinguishes locally complete controls from hosted/provider gates.

## [0.2.0] - 2026-07-28

### Added

- Bounded typed flagship planner-executor graph.
- Governed tool registry and durable idempotency/recovery ledger.
- Customer and admin plan-level approval experiences.
- Structured audit/observability output and deterministic demo artifact.
- 100-scenario evaluation dataset, metrics, thresholds, and reports.
- Failure, restart, prompt-injection, policy, approval, and budget tests.
- Root CI, dependency review, Dependabot, secret scan, Docker validation, threat model, ADRs, and
  production-readiness documentation.

### Changed

- Model construction is lazy, so credential-free tests and evaluation do not require OpenAI.
- LangSmith tracing defaults off and remains optional.
- Python sources are consistently Ruff-formatted.
- Frontend dependencies were patched and the admin router dependency removed.

### Security

- Added deterministic customer/permission/approval enforcement, cross-customer argument denial,
  exact-scope approvals, schema validation, dependency audits, and threat analysis.
