# Hosted identity and network acceptance

`make acceptance-hosted` runs a non-mutating black-box check against a selected HTTPS deployment.
It converts the production OIDC and private-ingress requirements into repeatable evidence without
claiming that a provider or deployment has been validated in advance.

## Required inputs

Supply short-lived tokens through the process environment, never command-line arguments or files in
the repository:

```bash
export ACCEPTANCE_BFF_URL=https://support.example.com
export ACCEPTANCE_GRAPH_PROBE_URL=https://graph.example.com
export ACCEPTANCE_CUSTOMER_TOKEN='short-lived customer access token'
export ACCEPTANCE_WORKFORCE_STEP_UP_TOKEN='short-lived admin or auditor access token'
export ACCEPTANCE_STALE_WORKFORCE_TOKEN='token whose auth_time is outside policy'
export ACCEPTANCE_OUTPUT_PATH=/secure/evidence/hosted-acceptance.json
make acceptance-hosted
```

The customer token must carry the configured issuer, audience, role, tenant, customer, session
identifier, and time claims. The workforce token must also carry an accepted assurance value and an
`auth_time` no older than `WORKFORCE_STEP_UP_MAX_AGE_SECONDS`. Claim names remain configurable for
the selected providers.

`ACCEPTANCE_GRAPH_PROBE_URL` is the external address that would reach the graph if ingress were
accidentally exposed. The check passes only when the address is unreachable or returns 401, 403, or
404 for an unauthenticated `/info` request. A public 2xx response fails the run.

## Checks and safety boundary

The runner verifies:

- public BFF health;
- missing and invalid bearer rejection;
- customer OIDC mapping plus the authenticated BFF-to-private-graph hop;
- customer denial at the workforce audit boundary;
- workforce role and fresh step-up enforcement through a read-only audit request;
- stale-step-up denial; and
- direct graph ingress denial from the runner's network location.

It performs no valid mutation, approval, card, dispute, delivery, or other banking side effect. The
JSON report records check names, HTTP status codes, and pass/fail reasons only; bearer tokens and
response bodies are never written. Store any output in an access-controlled evidence location.

## Evidence limitations

A passing run is evidence only for the supplied tokens, runner network location, deployment
revision, and time. Repeat it after identity, gateway, network-policy, or graph-hosting changes.
Provider revocation propagation, browser refresh behavior, phishing-resistant enrollment, regional
network paths, and penetration testing remain separate production evidence.
