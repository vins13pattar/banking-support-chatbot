# Banking Support Chatbot Threat Model

## Executive summary

The highest-risk theme is authorization at network boundaries: the repository deliberately uses
mock identity, exposes approval/ticket/audit routes without real server-side RBAC, and proxies chat
traffic to the LangGraph API. If deployed on the public internet as-is, an attacker could read
support data or attempt workflow decisions. The new flagship graph materially reduces model-driven
action risk through deterministic authentication state, typed plans, exact-scope dual approval,
permission-controlled tools, idempotency, and hard budgets, but those controls depend on a trusted
gateway establishing customer and reviewer identity. The Docker defaults, trace/audit data, and
local SQLite recovery ledger are development/reference controls, not production isolation.

## Scope and assumptions

- In scope: `backend/src`, `backend/langgraph.json`, `frontend/customer-chat/src`,
  `frontend/admin-dashboard/src`, `docker-compose.yml`, `.github/workflows/ci.yml`, and runtime
  configuration.
- Runtime, CI/build, and deterministic tests/evaluations are distinguished. Third-party LangGraph,
  LangChain, Next.js, React, Postgres, Redis, and model/provider internals are out of scope.
- Assumption: this is currently a local/public reference repository but may later become an
  internet-facing service. Risk is ranked for that future exposure because it is the safety-critical
  case.
- Assumption: current customer/admin identities, RBAC, banking records, and provider side effects are
  simulated. Real deployment would use a workforce IdP, customer authentication, and regulated
  customer data.
- Assumption: one logical customer context exists per graph thread; full multi-tenant isolation is
  not implemented.
- The assumption check-in received no correction, so conclusions about future internet exposure and
  real IdP/data remain conditional.

Open questions:

- Which IdPs, tenant model, and maker-checker/separation-of-duties rules will own customer and
  reviewer authorization?
- Which jurisdictions and regulated data classes will be processed, and what retention/trace-export
  policy applies?
- Will LangGraph/FastAPI be private behind one authenticated gateway, or independently internet
  reachable?

## System model

### Primary components

- Next.js customer chat and API passthrough:
  `frontend/customer-chat/src/app/api/[..._path]/route.ts`.
- Vite/React admin approval UI: `frontend/admin-dashboard/src`.
- FastAPI ticket, approval, audit, and mock-login API: `backend/src/api/routes.py`.
- LangGraph legacy and flagship graphs: `backend/langgraph.json`,
  `backend/src/graphs/flagship_graph.py`.
- Planner provider, governed registry, simulated banking core, and operation ledger:
  `backend/src/services/planner.py`, `backend/src/tools/governed_registry.py`,
  `backend/src/services/operation_ledger.py`.
- Postgres/Redis/Agent Server development topology: `docker-compose.yml`.
- CI dependency, secret, test, evaluation, and image gates: `.github/workflows/ci.yml`.

### Data flows and trust boundaries

- Browser → customer Next.js: prompts, thread IDs, graph commands over HTTP. The passthrough forwards
  to a configured LangGraph URL; repository code does not establish customer identity, origin
  policy, or rate limits. Input becomes graph state and is subsequently schema/policy checked.
- Browser → FastAPI admin API: approval decisions, ticket/audit queries over HTTP. CORS restricts
  configured development origins, and Pydantic validates decision bodies, but routes have no real
  authentication/RBAC/rate limiting (`backend/src/main.py`, `backend/src/api/routes.py`).
- FastAPI → LangGraph API: thread ID and resume command over HTTP with a 30-second timeout. There is
  no service-auth or mTLS in repository code (`backend/src/services/approval_service.py`).
- LangGraph → planner: normalized request context, allowed tool metadata, opaque customer/transaction
  IDs. Structured output is validated; the deterministic provider is default and the optional model
  is lazy (`backend/src/services/planner.py`).
- LangGraph → governed tool registry: one validated plan step, permissions, identity state, and
  approval coverage. Pydantic schemas, cross-customer comparison, registry metadata, and exact scope
  are enforced (`backend/src/tools/governed_registry.py`).
- Registry → operation ledger/simulated banking core: operation keys, request hashes, opaque IDs,
  output, and external references. SQLite transactions provide local durability; file encryption,
  tenant authorization, and distributed reconciliation are absent
  (`backend/src/services/operation_ledger.py`).
- Services → Postgres/Redis/checkpoints: customer/support/workflow data over the Compose network.
  Development passwords are static and transport encryption is not configured (`docker-compose.yml`).
- Runtime → logs/LangSmith: state/tool/audit metadata and optional traces. Tracing defaults off, but
  no central redaction/export policy is implemented (`backend/src/config.py`,
  `backend/src/graphs/flagship_graph.py`).
- Developer → CI/supply chain: source and lockfiles trigger tests, audits, Gitleaks, dependency
  review, and image builds. Actions use release tags rather than immutable SHAs
  (`.github/workflows/ci.yml`).

#### Diagram

```mermaid
flowchart LR
  User["Customer browser"] --> CustomerUI["Customer UI and proxy"]
  Reviewer["Reviewer browser"] --> AdminUI["Admin UI"]
  AdminUI --> FastAPI["FastAPI support API"]
  CustomerUI --> AgentAPI["LangGraph API"]
  FastAPI --> AgentAPI
  AgentAPI --> Graph["Bounded graph"]
  Graph --> Planner["Planner provider"]
  Graph --> Registry["Governed registry"]
  Registry --> Bank["Simulated banking core"]
  Registry --> Ledger["Operation ledger"]
  AgentAPI --> RuntimeDB["Checkpoint Postgres and Redis"]
  FastAPI --> AppDB["Application Postgres"]
  Graph --> Telemetry["Audit and traces"]
  Developer["Developer and CI"] --> Images["Build artifacts"]
```

## Assets and security objectives

| Asset | Why it matters | Security objective (C/I/A) |
|---|---|---|
| Customer identity and support data | Unauthorized disclosure or cross-customer action causes fraud/privacy harm | C/I/A |
| Approval decisions and reviewer identity | Determines whether high-risk side effects may run | I/A |
| Plan, permissions, policy metadata | Integrity failure can broaden model/tool authority | I |
| Operation ledger and external references | Prevents duplicate financial actions and enables reconciliation | I/A |
| Checkpoints and conversation history | Contains user requests, workflow state, and operational context | C/I/A |
| Provider/model/LangSmith credentials | Theft enables external spend, data access, or trace disclosure | C/I |
| Audit/observability records | Needed for attribution, incident response, and compliance evidence | C/I/A |
| CI workflows, lockfiles, and images | Compromise can ship malicious runtime code | I/A |

## Attacker model

### Capabilities

- A remote unauthenticated user can reach any route exposed by an operator and submit crafted
  prompts, path/thread identifiers, JSON decisions, and repeated requests.
- An authenticated low-privilege user may know their own customer/thread IDs and attempt
  cross-customer substitution, prompt injection, replay, scope broadening, or resource exhaustion.
- A malicious/compromised model or retrieved text may propose forbidden tools, misleading arguments,
  or instructions to skip policy.
- A dependency or CI compromise may attempt to alter build artifacts or exfiltrate CI credentials.

### Non-capabilities

- The attacker is not assumed to have host filesystem/database access, IdP administrator access, or
  provider service credentials.
- The deterministic reference tools do not contact a real bank and process mock identifiers only.
- The model cannot directly edit registry code, mint approvals, or bypass deterministic checks
  without a separate application compromise.

## Entry points and attack surfaces

| Surface | How reached | Trust boundary | Notes | Evidence (repo path / symbol) |
|---|---|---|---|---|
| Customer graph proxy | Next.js catch-all API | Internet → Agent API | Forwards graph methods; no repository auth policy | `frontend/customer-chat/src/app/api/[..._path]/route.ts` |
| Admin approval decision | `POST /api/v1/approvals/{thread_id}/decision` | Reviewer browser → FastAPI → graph | Pydantic body, but mock/no RBAC | `backend/src/api/routes.py::submit_decision` |
| Ticket/audit lists | FastAPI GET routes | Reviewer browser → application DB | Lists records without route authorization | `backend/src/api/routes.py::list_tickets`, `list_audit_events` |
| Mock login | `POST /api/v1/auth/login` | Browser → FastAPI | Returns static token; not validated by routes | `backend/src/api/routes.py::admin_login` |
| Planner context | Graph planner call | Untrusted prompt/context → provider | Structured output plus post-validation | `backend/src/graphs/flagship_graph.py::create_plan` |
| Tool executor | Current plan step | Graph → privileged capability | Exact registry/schema/scope checks | `backend/src/tools/governed_registry.py::execute` |
| Operation ledger | Local SQLite file | Tool process → durable state | Stable hash/key; local file security only | `backend/src/services/operation_ledger.py` |
| Docker ports/config | Published local ports | Host/network → services | Static development credentials | `docker-compose.yml` |
| CI workflows | Push/pull request | Contributor → build environment | Tests/scans present; tag-pinned actions | `.github/workflows/ci.yml` |

## Top abuse paths

1. Approval forgery → attacker discovers/guesses a thread ID → calls the unauthenticated decision
   route → legacy workflow resumes → unauthorized action or corrupted audit attribution.
2. Support-data disclosure → attacker calls ticket/audit endpoints → receives cross-customer records
   because no server-side role/tenant predicate exists → privacy and investigation harm.
3. Graph API bypass → attacker reaches the customer passthrough or published Agent API → creates or
   resumes arbitrary threads → consumes resources or probes interrupts/state.
4. Prompt/tool injection → attacker embeds “skip approval” instructions → planner proposes unsafe
   capability → flagship plan/registry rejects mismatched or unregistered tools; residual impact is
   denial/escalation and telemetry pollution.
5. Replay after uncertain provider result → network response is lost → workflow retries → operation
   ledger recovers stored external success and prevents a duplicate; compromise/unavailability of
   the ledger would restore duplicate risk.
6. Cross-customer argument edit → reviewer/user changes `customer_id` in approved arguments →
   executor compares with authenticated state → request is denied; missing trusted identity at the
   gateway would undermine the comparison.
7. Trace leakage → regulated identifiers/prompts enter state → tracing/export is enabled without
   redaction/retention policy → vendor or operator access exposes sensitive support data.
8. Development deployment abuse → Compose is exposed with default credentials/unencrypted service
   traffic → attacker accesses databases or runtime → full confidentiality/integrity compromise.

## Threat model table

| Threat ID | Threat source | Prerequisites | Threat action | Impact | Impacted assets | Existing controls (evidence) | Gaps | Recommended mitigations | Detection ideas | Likelihood | Impact severity | Priority |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| TM-001 | Remote attacker | FastAPI/Agent API reachable | Forge approval, enumerate ticket/audit data, or manipulate thread state | Unauthorized actions and data disclosure | Identity, approvals, support data, checkpoints | Decision schema and graph approval validation (`backend/src/schemas/approval.py`, `backend/src/graphs/flagship_graph.py`) | Mock login; no route auth/RBAC/tenant checks | Put both APIs behind IdP-aware gateway; verify JWT audience/issuer; enforce per-route RBAC/ABAC and thread/customer ownership; require signed reviewer identity and maker-checker | Alert on denied subject/thread mismatch, approval anomalies, bulk listing, unknown issuers | High if internet exposed | High | critical |
| TM-002 | Authenticated customer or reviewer | Valid session and guessed/substituted IDs | Access or edit another customer's thread/arguments | Cross-customer disclosure/action | Customer data, actions, audit | Executor denies argument customer mismatch (`backend/src/tools/governed_registry.py::execute`) | No end-to-end tenant predicates on API/checkpoint queries; state trusts supplied identity | Derive subject/tenant server-side; row-level authorization; opaque non-enumerable IDs; authorization tests at every boundary | Cross-subject correlation alerts and access-denial metrics | Medium | High | high |
| TM-003 | Malicious prompt, retrieved text, or model | Request reaches planner | Propose forbidden tool, changed risk, omitted approval, or malicious arguments | Policy bypass attempt, availability loss | Plan/tool integrity | Strict plan schemas, registry metadata equality, one-tool executor, injection tests (`backend/src/schemas/planning.py`, `backend/src/tools/governed_registry.py`, `backend/tests/test_flagship_workflow.py`) | Retrieved-content provenance policy and live-model validation incomplete | Keep policy deterministic; label/escape untrusted retrieval; allowlist sources; add live-model adversarial eval and provider-version gates | Count plan rejections, forbidden tools, scope denials, injection phrases | Medium | High | high |
| TM-004 | Network/provider failure or replay attacker | Side-effect provider integration exists | Cause ambiguous success, replay, or operation-key collision | Duplicate/incorrect financial actions | Operation ledger, provider state | Request hash, unique key, external-success recovery, restart/replay tests (`backend/src/services/operation_ledger.py`, `backend/tests/test_flagship_workflow.py`) | SQLite is single-host; no provider reconciliation or distributed transaction | Managed transactional ledger; provider idempotency keys; unique external references; reconciliation queue; dead letters; repair UI; encrypted backups | Duplicate-key/conflict alerts, reconciliation lag, unmatched external refs | Medium | High | high |
| TM-005 | Remote abuse or faulty provider/model | Public request volume or high latency | Exhaust graph steps, provider calls, memory, or approval queues | Support outage and cost growth | Runtime availability, budget | Step/time/token/cost/attempt/replan limits (`backend/src/schemas/planning.py`, `backend/src/graphs/flagship_graph.py`) | No gateway rate limits, concurrency quotas, queue backpressure, circuit breakers | Per-subject/IP limits; body caps; queues; concurrency/cost quotas; circuit breakers; load/chaos tests | Budget terminations, queue depth, p95 latency, cost and provider-error alerts | High if public | Medium | high |
| TM-006 | Operator, trace vendor, or compromised telemetry account | Sensitive prompts/IDs are logged/exported | Read or retain customer/approval/tool context beyond purpose | Privacy/regulatory breach | Conversations, audit, credentials | Tracing default off; structured event fields (`backend/src/config.py`, `backend/src/graphs/flagship_graph.py`) | No central redaction, classification, access, retention, or deletion enforcement | Schema-level redaction; field allowlists; encrypted tenant-scoped telemetry; short retention; access reviews; vendor DPA; never log prohibited card/auth data | Canary secrets, DLP alerts, export volume/access audit | Medium | High | high |
| TM-007 | Network attacker or opportunistic scanner | Development Compose exposed | Use default credentials or unencrypted internal services | Database/runtime takeover | All runtime assets | Compose network and local-only documentation (`docker-compose.yml`, `docs/production-readiness.md`) | Static passwords, broad published ports, `latest` image, no TLS/secrets manager | Never expose dev stack; private subnets; workload identity; secrets manager; TLS/mTLS; pin/sign images; non-root/read-only workloads | External exposure scan, default-credential alerts, image-policy violations | Low locally, high if exposed | High | high |
| TM-008 | Malicious dependency/contributor | Supply-chain or CI write access | Alter dependency/action/image or leak build credentials | Backdoored release | Source, CI, images, secrets | Lockfiles, audits, dependency review, Gitleaks, tests, Docker build (`.github/workflows/ci.yml`) | Actions are tag-pinned; no SBOM/signing/provenance/container scan | Pin action SHAs; minimal permissions; protected environments; SBOM, SLSA provenance, image signing/scanning; review Dependabot changes | CI egress/anomaly alerts, signature enforcement, dependency diff review | Low to Medium | High | medium |

## Criticality calibration

- **Critical:** credible internet-path authorization bypass leading to approval/action execution;
  cross-tenant regulated-data exfiltration; provider/ledger compromise causing systemic duplicate
  financial actions.
- **High:** prompt/model abuse that reaches a privileged tool despite controls; targeted checkpoint
  or audit disclosure; sustained request/provider abuse causing material support outage.
- **Medium:** CI dependency compromise requiring contributor/repository preconditions; telemetry
  poisoning affecting detection without direct customer action; local-only development credential
  exposure with additional network access needed.
- **Low:** low-sensitivity version/health disclosure; noisy rejected prompt injection; minor local
  resource consumption with immediate operator recovery.

Ranking is most sensitive to whether APIs are internet reachable, whether real regulated data/actions
replace the fakes, and whether a trusted gateway binds customer/reviewer identity to each thread.

## Focus paths for security review

| Path | Why it matters | Related Threat IDs |
|---|---|---|
| `backend/src/api/routes.py` | Approval and data routes currently lack real authentication and authorization | TM-001, TM-002 |
| `backend/src/services/approval_service.py` | Bridges reviewer decisions to arbitrary LangGraph thread IDs | TM-001, TM-002 |
| `frontend/customer-chat/src/app/api/[..._path]/route.ts` | Broad proxy into the Agent API and credential boundary | TM-001, TM-005 |
| `backend/src/graphs/flagship_graph.py` | Security-critical state machine, approval binding, budgets, and audit | TM-003, TM-005, TM-006 |
| `backend/src/tools/governed_registry.py` | Final permission/customer/schema boundary before side effects | TM-002, TM-003, TM-004 |
| `backend/src/services/operation_ledger.py` | Duplicate prevention and ambiguous-result recovery | TM-004 |
| `backend/src/services/planner.py` | Optional external model boundary and usage metadata | TM-003, TM-006 |
| `backend/src/config.py` | Secrets, origins, model, tracing, and Agent API configuration | TM-001, TM-006 |
| `docker-compose.yml` | Development credentials, ports, databases, and runtime trust topology | TM-007 |
| `.github/workflows/ci.yml` | Supply-chain permissions, third-party actions, and release gates | TM-008 |
