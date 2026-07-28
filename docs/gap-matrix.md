# Baseline gap matrix

This matrix records the repository state observed before the reference-platform work and the
implemented delta.

| Area | Baseline | Implemented delta | Remaining boundary |
|---|---|---|---|
| Orchestration | Supervisor routing and single proposed action | Explicit typed planner-executor loop with verification, replanning, escalation, and hard termination | Legacy graph remains for comparison |
| Planning | No plan contract | Versioned `ExecutionPlan` and `PlanStep` schemas with ordered dependencies | Optional live-model planner not provider-tested |
| Tool governance | Domain tools exposed through agents | Central registry with schemas, versions, permissions, risk, approval, timeout/retry, idempotency, audit metadata | Real provider permissions and service accounts |
| HITL | One generic approval interrupt | Plan/revision-bound, actor-scoped, expiring customer and admin decisions with editable approved arguments | Real identity, signatures, RBAC, separation-of-duties policy |
| Persistence | LangGraph/Postgres thread state | Separate durable operation ledger and restart/replay tests | Production ledger database and reconciliation worker |
| Failure handling | Mostly happy path | Typed failure taxonomy, bounded retry/replan, response-lost recovery, safe escalation | Provider-specific error mapping and circuit breakers |
| Evaluation | Focused routing/HITL tests | 100 versioned scenarios, executable metrics, thresholds, JSON/Markdown reports | Live model/provider regression suite and human grading |
| Observability | Optional LangSmith tracing | Structured audit/state/tool events, node/model/tool latency, tokens, cost, termination | Export backend, dashboards, alerting, retention controls |
| Security | Mock authentication and compliance routing | Deterministic auth/tool gates, cross-customer denial, prompt-injection tests, dependency/secret scans, threat model | Real IdP/RBAC, rate limiting, secrets/KMS, pen test |
| UX | Generic interrupt and compact admin action | Exact plan/effect approval experiences for customer and operator | Full accessibility/device/usability study |
| CI | No root workflow | Backend, both UIs, evaluation, Docker, dependency review, Dependabot, Gitleaks | Hosted CI run evidence after push |
| Documentation | Prototype README | Architecture, policies, memory, evaluation, threat model, ADRs, release/readiness/demo guides | Operator runbooks for a chosen deployment |
