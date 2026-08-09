# Memory and retention design

## Memory classes

| Class | Example | Store | Suggested retention | Access boundary |
|---|---|---|---|---|
| Short-term conversation | Current request and graph state | LangGraph checkpoint store | Active case plus short support window | Customer/session and support role |
| Workflow control | Plan, approvals, retries, termination | LangGraph checkpoint store | Case lifecycle plus audit hold | Service and authorized reviewers |
| Operation recovery | Request hash, attempt, external reference, result | Operation ledger | Provider reconciliation period | Tool executor and reconciliation role |
| Audit | Decisions, transitions, tool metadata, failures | Append-oriented audit sink | Policy/regulatory schedule | Security/compliance read; limited writers |
| Long-term preferences | Language or channel preference | Not implemented | Consent-based, user-revocable | Customer profile service |
| Restricted secrets | API keys, credentials, authentication factors | Never graph memory | Secret-store policy | Workload identity only |

## Data classification

| Class | Examples | Local enforcement |
|---|---|---|
| Restricted payment/authentication data | Full PAN, CVV/CVC, PIN, OTP, access/refresh tokens, API keys | Rejected at the BFF before graph checkpointing and rejected from approval persistence |
| Confidential personal data | Email, phone, date of birth, customer identifiers | Contact data is redacted from audit and ticket text; identifiers remain tenant/role scoped |
| Confidential financial data | Transaction references, amounts, merchant and card last four | Minimized to the bounded workflow purpose and excluded from unrestricted logs |
| Operational metadata | Thread, plan, step, retry, reviewer and external reference IDs | Stored for deterministic recovery and audit, with tenant and actor authorization |
| Public/reference data | Published support policy and product guidance | May be indexed without customer context |

## Rules

- Never place full PAN, CVV, PIN, passwords, OTPs, API keys, raw identity documents, or unrestricted
  model prompts in conversation memory, operation records, or traces.
- Stable `thread_id` represents a conversation/case; stable `operation_key` represents one external
  side effect. They must not be regenerated per retry.
- Minimize stored arguments to opaque IDs and masked display values.
- Redact sensitive fields before logs/traces and enforce the same policy in optional LangSmith
  exporters.
- `src.security.data_protection` enforces the restricted-field and Luhn-valid PAN policy at the BFF,
  approval, audit, and ticket persistence boundaries. Masked display values remain allowed.
- Bind every read to authenticated subject, tenant, and support-role authorization once a real IdP
  is introduced.
- Support deletion/retention jobs without deleting records still needed for an open dispute,
  reconciliation, fraud investigation, or legal hold.
- Long-term preference memory is deliberately absent until consent, correction, export, and deletion
  workflows exist.

The local SQLite ledger demonstrates recovery semantics only. A production deployment should use a
transactional managed database, encrypted backups, row/tenant authorization, immutable audit export,
reconciliation workers, and tested retention/deletion jobs.
