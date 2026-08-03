# Architecture

## Runtime components

```mermaid
flowchart LR
  Customer["Customer chat"] -->|OIDC bearer token| BFF["Authenticated FastAPI BFF"]
  Admin["Admin approval UI"] -->|workforce OIDC + step-up| BFF
  BFF -->|service token + signed delegated context| AgentAPI["Private LangGraph API"]
  AgentAPI --> Graph["Bounded flagship graph"]
  Graph --> Planner["Planner provider"]
  Graph --> Registry["Governed tool registry"]
  Registry --> Core["Simulated banking core"]
  Registry --> Ledger["Operation ledger"]
  AgentAPI --> Checkpoints["Thread checkpoints"]
  Graph --> Audit["Audit and observability events"]
```

The BFF verifies issuer keys, issuer, audience, time claims, subject, token ID, tenant, roles, and
the internal customer mapping. It strips browser credentials before the fixed-upstream proxy hop.
LangGraph then authenticates a dedicated service token plus a short-lived signed user context,
applies tenant/owner resource filters, and denies unhandled resource operations. Customer identity
in graph state is overwritten from this authenticated runtime context. Fraud approval resumes verify
the authenticated workforce reviewer from runtime context and require step-up assurance. Flagship
approval interrupts carry a short-lived server-signed scope that
binds the thread, tenant, customer, plan revision, role, eligible steps, and expiry; the client never
asserts actor identity or freshness.

`backend/src/graphs/flagship_graph.py` owns control flow. A planner may propose only a typed
`ExecutionPlan`; deterministic code owns authentication, permissions, plan validation, approval,
tool exposure, retry, budgets, and termination. `backend/src/tools/governed_registry.py` exposes
only the current plan step and validates identity scope, permissions, registry metadata, approvals,
arguments, output, and idempotency before or after execution.

## Flagship graph

```mermaid
flowchart TD
  Start["Request"] --> Intent["Intent analysis"]
  Intent --> Auth["Authentication gate"]
  Auth --> Risk["Risk classification"]
  Risk --> Plan["Create typed plan"]
  Plan --> Validate["Validate plan"]
  Validate --> Select["Select dependency safe step"]
  Select --> Policy["Tool policy check"]
  Policy --> Approval["Scoped approval gate"]
  Approval --> Policy
  Policy --> Execute["Execute current tool"]
  Execute --> Observe["Observe result"]
  Observe --> Verify["Verify trusted result"]
  Observe --> Replan["Bounded replan"]
  Replan --> Select
  Observe --> Escalate["Human escalation"]
  Verify --> Select
  Verify --> Escalate
  Select --> Complete["Complete and emit audit report"]
  Escalate --> Complete
```

Every cycle checks agent-step, wall-clock, token, cost, tool-attempt, and replan budgets. There is no
unbounded model-driven tool loop.

## Unauthorized-transaction sequence

```mermaid
sequenceDiagram
  participant U as Customer
  participant G as Flagship graph
  participant P as Planner
  participant A as Admin
  participant T as Tool registry
  participant L as Operation ledger
  U->>G: Report unauthorized charge and request actions
  G->>G: Authenticate and classify high risk
  G->>P: Allowed tools and trusted context
  P-->>G: Five-step typed plan
  G-->>U: Exact three-step side-effect scope
  U->>G: Scoped customer approval
  G-->>A: Same plan revision and exact effects
  A->>G: Scoped admin approval
  G->>T: Execute one current step
  T->>L: Start idempotent operation
  T-->>G: Schema-validated result
  G->>G: Verify, replan if safe, or escalate
  G-->>U: Outcome and audit summary
```

The five planned steps are `retrieve_card`, `retrieve_transaction`, `block_card`,
`create_dispute`, and `request_replacement_card`. The three side effects require both customer and
admin approval.

## Persistence and recovery

- Thread/checkpoint persistence: LangGraph checkpointer, with Agent Server/Postgres in the Docker
  architecture and `InMemorySaver` in deterministic tests.
- Business side-effect recovery: SQLite operation ledger keyed by a stable operation key. A fresh
  graph instance can replay the request without repeating a completed external action.
- External-success/response-lost state is stored before returning a retryable failure. The next
  attempt finalizes the prior result rather than invoking the provider again.
- Conversation state and operation records are intentionally separate because they have different
  durability, consistency, access, and retention requirements.

## Model boundary

The default planner is deterministic and keyless. `OpenAIStructuredPlanner` is optional and lazy,
uses structured output, and returns measured token metadata. Regardless of provider, a model cannot
authenticate a customer, grant a permission, alter tool registry metadata, approve a step, choose an
unregistered tool, or bypass a budget.
