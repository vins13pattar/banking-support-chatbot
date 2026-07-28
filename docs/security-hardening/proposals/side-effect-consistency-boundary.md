# Security Hardening Proposal: Make Side-Effect Consistency A Shared Production Service

## Decision

Choose which component owns durable operation identity, provider ambiguity, reconciliation, and
operator recovery when card, dispute, and replacement providers replace the simulated banking core.

## Executive Recommendation

The options are **Option 1, Managed transactional ledger**, which ports the current idempotency state
to a shared database; **Option 2, Ledger plus outbox reconciliation**, which adds active provider
status resolution and maker-checker recovery; and **Option 3, Durable workflow platform**, which moves
long-running provider orchestration into a dedicated workflow history.

I recommend Option 2 for real providers. Option 1 is the safest first migration and may be sufficient
for a limited sandbox if every provider has strong idempotency and query-by-key. Option 3 becomes
preferable when the organization already operates a durable workflow platform or the product expands
into many long-lived compensated processes.

## Evidence

| Evidence | Finding or document | What it establishes |
| --- | --- | --- |
| `E-LEDGER-1` | `backend/src/services/operation_ledger.py:40-194` | The reference ledger stores request hash, attempt, result, external reference, status, and recovery state in local SQLite. |
| `E-LEDGER-2` | `backend/src/graphs/flagship_graph.py:952-963` | The server graph constructs that ledger at `.runtime/flagship-operation-ledger.sqlite3`. |

Observed: the current ledger has sound local invariants—unique operation keys, canonical request
hashes, explicit external-success state, and replay suppression. Observed: its storage and recovery
are local to a runtime filesystem, with no queue, lease, reconciliation worker, dead-letter state, or
operator mutation path. Inferred: once replicas and real providers exist, consistency ownership
would be split between runtime instances and whatever manual provider investigation occurs outside
the system.

## Current Design And Failure Mode

A graph runtime writes an operation attempt, calls a simulated provider, and records success or
failure. Recovery occurs when the workflow is retried and consults the same file. This works in the
reference tests because one SQLite file survives the tested restart boundary.

In production, a pod may be replaced, two replicas may race, a provider may accept an operation but
lose the response, or a regional database failure may separate workflow checkpoints from provider
truth. Without shared leases and active reconciliation, ambiguity persists until a customer or
operator retries. Retrying outside the ledger can duplicate an effect; never retrying can leave a
card unblocked.

## Desired Invariants

- One globally unique operation key binds one canonical customer, tenant, tool, request, and provider.
- A changed request cannot reuse an operation key.
- Provider submission and local outbox/recovery intent are committed through an explicit protocol.
- Ambiguous outcomes are reconciled against authoritative provider state before retry.
- Only one leased worker may advance a recovery item; leases expire safely.
- Provider external references are unique where contracts allow and searchable by operators.
- Manual repair requires maker-checker approval, a reason code, and immutable before/after evidence.
- Queue age, attempts, reconciliation lag, and terminal exceptions are observable and bounded.

## Constraints And Non-Goals

We preserve graph-level planning, approval, and tool policy. We do not assume distributed transactions
with bank providers, invent compensation for irreversible actions, or select a cloud database,
queue, workflow product, or provider contract. The credential-free SQLite implementation remains
useful for tests and demos.

## Before Architecture

```mermaid
flowchart LR
  G["LangGraph runtime"] --> L["Local SQLite ledger"]
  G --> T["Simulated provider tool"]
  L -. "runtime filesystem" .-> R["Recovery on next request"]
  T --> L
```

[Diagram source](../diagrams/side-effect-consistency-boundary-before.mmd)

The key limitation is not SQLite syntax; it is that runtime-local persistence and request-driven
recovery own an outcome that will span replicas, provider systems, and operator shifts.

## Options

### Option 1: Managed transactional ledger

This incremental option implements the existing ledger interface on managed PostgreSQL or an
equivalent transactional store. A unique constraint on operation key and request hash, row-level
locking or compare-and-set transitions, external-reference uniqueness, encrypted backups, and
tenant-aware access give all replicas one consistency record.

Its strongest case is migration safety: the graph and governed registry can keep their contracts,
while process loss no longer loses the ledger. The concern is passive recovery. Ambiguous records are
still noticed mainly by retries or operator queries. We would add indexes and an operator read view,
but not an independent recovery engine. Connection pools, transactions, and indexes add resource
cost; benchmark concurrency and lock wait under response-loss/retry storms before acceptance.

Rollout can dual-write non-authoritatively, compare records, stop side effects, backfill, switch
reads, and then re-enable. Rollback must preserve the managed ledger as the authority for operations
already issued; falling back to local files would fork history.

```mermaid
flowchart LR
  G["LangGraph runtime"] --> L["Managed transactional ledger"]
  G --> T["Provider adapter"]
  T --> P["Bank provider"]
  P --> T
  T --> L
  O["Operator query"] --> L
```

[Diagram source](../diagrams/side-effect-consistency-boundary-managed-ledger-after.mmd)

| Change | Before | After | Security consequence | Cost |
| --- | --- | --- | --- | --- |
| Persistence | Runtime file | Shared managed database | Prevents per-replica operation history | Database dependency |
| Concurrency | SQLite immediate transaction | Unique constraints and locked transitions | Makes replay/race control global | Lock/pool tuning |
| Recovery | Next request | Query/manual inspection | Better visibility, still passive | Operator procedure |
| Rollback | Replace local file | Preserve shared authority | Avoids split-brain history | One-way authority cutover |

### Option 2: Ledger plus outbox reconciliation

This structural option adds an outbox/recovery item in the same transaction as every state
transition. A leased worker queries provider status by idempotency key or external reference,
classifies confirmed success, safe retry, permanent failure, and ambiguity, then advances the ledger
or creates a maker-checker recovery task. Provider webhooks enter through an inbox with signature
verification and deduplication and are reconciled rather than trusted as the sole truth.

The attractive part is bounded ambiguity: recovery no longer waits for a customer retry, and
operators get a queue with explicit authority. It also creates backpressure and dead-letter
semantics. What gives me pause is operational complexity—worker leases, poison messages, provider
rate limits, queue age, and manual overrides become production responsibilities. Queue and history
retention add storage; batching and polling add provider load. We must measure these with provider
sandboxes and a retry-storm profile.

We can roll out the worker in observe-only mode, reconcile historical sandbox records, enable one
provider capability, then expand. Rollback pauses workers while keeping ledger writes and manual
reconciliation active; it never discards queued items.

```mermaid
flowchart LR
  G["LangGraph runtime"] --> L["Managed ledger + outbox"]
  W["Reconciliation worker"] --> L
  W --> P["Bank provider status API"]
  P --> W
  W --> Q["Maker-checker recovery queue"]
  O["Operations console"] --> Q
  O --> L
```

[Diagram source](../diagrams/side-effect-consistency-boundary-reconciler-after.mmd)

| Change | Before | After | Security consequence | Cost |
| --- | --- | --- | --- | --- |
| Recovery trigger | Request replay | Durable outbox worker | Bounds ambiguous-operation lifetime | Worker/queue operations |
| Provider truth | Immediate response | Status API plus verified inbox | Handles lost/late responses | Provider contract and rate use |
| Manual repair | None | Maker-checker queue | Controls high-risk overrides | Console, staffing, audit |
| Backpressure | Graph retry budget | Leases, retry schedule, dead letter | Contains retry storms | Queue tuning and alerts |

### Option 3: Durable workflow platform

This foundational option keeps LangGraph as the advisory planning boundary but hands each approved
side-effect sequence to a durable workflow engine. The engine owns event history, activities,
timeouts, retries, signals, timers, and human recovery tasks; provider activities still use explicit
operation keys and a domain ledger.

This option is compelling if workflows expand to days-long disputes, delivery coordination,
compensation, and cross-team ownership. Durable histories make restart mechanics explicit and reduce
custom worker code. They do not eliminate provider idempotency, reconciliation, or domain audit
requirements. A workflow engine becomes another privileged control plane, adds workers and retained
history, and requires deterministic workflow-code discipline. Migration is highest because approval
signals, graph checkpoints, and ledger transitions need versioned contracts.

Begin with one side-effect workflow in shadow/sandbox mode and prove replay across worker and regional
failure. Rollback stops starting new workflows while allowing existing histories to drain or move to
manual recovery; deleting histories is not rollback.

```mermaid
flowchart LR
  G["LangGraph planning boundary"] --> W["Durable workflow platform"]
  W --> L["Workflow history and operation ledger"]
  W --> P["Bank provider adapters"]
  P --> W
  W --> Q["Human recovery task"]
  O["Operations console"] --> Q
```

[Diagram source](../diagrams/side-effect-consistency-boundary-workflow-platform-after.mmd)

| Change | Before | After | Security consequence | Cost |
| --- | --- | --- | --- | --- |
| Orchestration | Graph/checkpoint loop | Durable workflow history | Strong restart semantics | New control plane/workers |
| Retry/timers | Application policy | Workflow activities/policies | Central bounded execution | Determinism/version rules |
| Human recovery | Graph interrupt | Durable signal/task | Long-lived ownership | UI and workflow integration |
| Migration | Interface port | Split planning/execution architecture | Narrows execution authority | Highest contract change |

## Comparison

| Dimension | Option 1: Managed ledger | Option 2: Outbox/reconciler | Option 3: Workflow platform |
| --- | --- | --- | --- |
| Security | Global uniqueness and state authority | Adds controlled recovery and maker-checker repair | Adds isolated execution authority; platform compromise matters |
| Performance | Database transaction and locking per attempt | Adds asynchronous polling/webhook processing | Adds workflow/activity persistence per transition |
| Memory | Connection pools and indexes | Queue/lease state and retained recovery items | Workers, caches, and workflow histories |
| Reliability | Survives process/replica loss; recovery passive | Active reconciliation, backpressure, dead letters | Strong long-running replay; larger failure domain |
| Operability | Managed DB and query procedures | DB, worker, queue, provider alerts, console | Workflow control plane, workers, versioning, console |
| Migration | Lowest; interface-compatible | Moderate; additive after ledger | Highest; execution boundary redesign |

These effects are unmeasured. Use the local 200-run profile as a functional baseline, then repeat
against the candidate managed topology with provider sandbox latency, rate limits, worker loss,
database failover, and queue saturation.

## Recommendation

I recommend Option 2 for production provider integration. The current code already models
`external_succeeded` and response loss, so active reconciliation is the natural owner for that state.
It also creates the operator boundary required to handle cases automation cannot prove safe.

Option 1 should win for the first sandbox milestone if providers support strong idempotency and
query-by-key and launch scope is deliberately narrow. Option 3 should win when durable workflow
operations already exist organizationally or long-running compensated workflows become central to
the roadmap.

## Evidence Coverage And Residual Risk

| Evidence | Option 1 | Option 2 | Option 3 | Residual risk |
| --- | --- | --- | --- | --- |
| `E-LEDGER-1` — local SQLite ledger | Addresses shared durability and concurrency | Addresses plus active recovery | Replaces runtime ownership but retains domain ledger need | Database/schema or key-design defects |
| `E-LEDGER-2` — runtime-local ledger construction | Addresses through injected managed implementation | Addresses through ledger and worker services | Addresses through workflow execution boundary | Deployment misconfiguration can select local mode |

No option can guarantee exactly-once effects if a provider neither accepts idempotency keys nor
supports authoritative lookup. Such capabilities must be disabled or require a provider-specific
manual protocol. Insider misuse, provider compromise, incorrect customer/address binding, and
disaster-region corruption also remain.

## Migration And Rollout

First define a database-agnostic ledger protocol and forbid the SQLite implementation outside test
and explicit demo environments. Add tenant/customer fields, state-transition preconditions, unique
external references, timestamps, leases, and append-only history. Dual-record sandbox operations and
compare them before switching authority. For Option 2, introduce outbox/inbox schemas, observe-only
reconciliation, then one provider at a time. Preserve provider idempotency keys across every release
and never bulk-replay unresolved rows.

## Validation Plan

- Race identical and conflicting operation keys across replicas and database failover.
- Inject timeout before send, timeout after provider success, response loss, late webhook, duplicate
  webhook, worker death, expired lease, poison record, provider rate limit, and retry storm.
- Prove zero duplicate external effects using authoritative provider records, not only local counts.
- Restore backups into isolation and reconcile seeded in-progress/external-success records within
  proposed RPO/RTO.
- Verify operator least privilege, maker-checker separation, reason codes, immutable history, and
  session revocation.
- Measure p50/p95 transaction time, lock wait, pool saturation, queue age, provider request rate,
  worker throughput, storage growth, and recovery time against agreed thresholds.

## Implementation Work Packages

- Ledger protocol, production-mode guard, managed schema, migrations, and invariants.
- Provider adapter contracts for idempotency, status lookup, timeout, rate limit, and external refs.
- Transactional outbox, verified inbox, worker leases, retry/dead-letter policy, and reconciliation.
- Authenticated recovery API/console with maker-checker approval and reason codes.
- Metrics, immutable audit export, alerts, runbook, backup/restore, rollout, and rollback.

## Open Questions

- Which providers accept client idempotency keys and authoritative query-by-key?
- What operations are reversible, compensable, or manual-only?
- Which managed database/queue and regional topology meet the proposed RPO/RTO?
- How long may an ambiguous card block, dispute, or replacement remain unresolved?
- Who staffs recovery and has authority to override or compensate provider state?
