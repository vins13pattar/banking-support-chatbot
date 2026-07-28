# Changelog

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
