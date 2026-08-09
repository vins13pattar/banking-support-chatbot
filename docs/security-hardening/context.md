# Hardening analysis context

Source root: `/Users/vinod/Projects/MicroDegree/banking-support-chatbot`

Target revision: `3126c39c7e1ab9bcc34d5a9845696051c52b9d6b`

The evidence collection contains these repository files:

| Evidence | Source | Observed fact |
| --- | --- | --- |
| `E-AUTH-1` | `backend/src/api/routes.py:22-67` | Tickets, approvals, decisions, and audit routes have no identity dependency; login returns a fixed mock token. |
| `E-AUTH-2` | `backend/src/graphs/flagship_graph.py:162-178` | The graph trusts caller-supplied `customer_verified` and `customer_id` state. |
| `E-AUTH-3` | `backend/src/graphs/flagship_graph.py:461-569` | Plan/role/scope/expiry are checked, but actor identity is supplied in the decision payload. |
| `E-LEDGER-1` | `backend/src/services/operation_ledger.py:40-194` | A local SQLite ledger owns idempotency and recovery state. |
| `E-LEDGER-2` | `backend/src/graphs/flagship_graph.py:952-963` | The server entrypoint creates a filesystem SQLite ledger inside the runtime. |
| `E-RUNTIME-1` | `docker-compose.yml:1-163` | The development topology exposes service/database ports, fixed credentials, a `latest` image, bind-mounted source, and reload/dev commands. |

Collection SHA-256:
`c8de4988c456c43cb07848bf59122993e5ae19e6e4597a7346083ef8c6afe5cd`

This is source-derived design evidence, not a completed penetration test or proof of exploitability.
The review deliberately avoids selecting an identity provider, cloud, policy engine, or managed
database without product and operational constraints.
