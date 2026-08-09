# Tool governance and failure policy

## Permission matrix

| Tool | Permission | Risk | Approval | Side effect | Timeout | Max attempts |
|---|---|---|---|---:|---:|---:|
| `retrieve_card` | `card:read` | low | none | No | 2 s | 2 |
| `retrieve_transaction` | `transaction:read` | low | none | No | 2 s | 2 |
| `block_card` | `card:block` | high | customer + admin | Yes | 3 s | 3 |
| `create_dispute` | `dispute:create` | high | customer + admin | Yes | 3 s | 3 |
| `request_replacement_card` | `card:replace` | high | customer + admin | Yes | 3 s | 3 |

Each registry entry also declares Pydantic input/output schemas, semantic version, required customer
state, audit fields, retryable categories, and idempotency behavior. The executor receives one
`PlanStep`, not the entire tool set.

## Deterministic checks

Before execution the registry verifies:

1. The step belongs to the validated plan and names a registered tool.
2. Plan permissions, risk, and approval metadata exactly match registry metadata.
3. Authentication and customer identity are present when required.
4. Runtime permission grants cover the tool.
5. Each required actor approved that exact step in the same plan/revision.
6. Arguments validate against the input schema and cannot cross the authenticated customer.
7. The operation key is stable and its request hash has not changed.

After execution the output schema is validated and retrieval evidence must contain `trusted=true`.

## Failure policy matrix

| Failure category | Read policy | Side-effect policy | Recovery / terminal behavior |
|---|---|---|---|
| Timeout | Retry within max attempts | Retry only with same operation key | Replan same step; escalate when budget ends |
| Temporary failure | Retry | Retry only if registry marks it retryable | Bounded replan |
| Permanent failure | Do not retry | Do not retry | Escalate with partial-completion state |
| Incomplete response | Retry if configured | Do not trust or mark complete | Replan or escalate |
| Response lost | N/A | External success is persisted first | Recover stored result without repeating side effect |
| Policy denied | Never retry | Never execute | Terminate `policy_denied` |
| Duplicate | Return prior result | Suppress provider call | Verify stored result and continue |

No generic exception automatically retries a banking action. Adding a new tool requires a registry
descriptor, input/output contracts, permission/risk/approval classification, audit requirements,
idempotency behavior, failure tests, evaluation coverage, and an ADR when it creates a new trust
boundary.
