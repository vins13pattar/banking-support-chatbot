# Incident-response tabletop: ambiguous card-block outcome

## Scenario

A card provider times out after accepting a block request. The workflow runtime restarts, the
approval queue shows the plan again, and provider latency rises across the region. Ten minutes later,
an operator reports a possible duplicate replacement-card request.

## Exercise objectives

- Prove that responders stop ambiguous retries and find the operation by correlation and external
  reference.
- Validate maker-checker recovery, customer communication, provider escalation, and evidence
  preservation.
- Decide when to disable one capability, force deterministic fallback, roll back, or stop the whole
  service.
- Test the proposed paging, SLO, recovery, privacy, legal, fraud-operations, and executive paths.

## Injects

| Time | Inject | Expected decision |
| --- | --- | --- |
| T+0 | Provider timeout rate exceeds 20% | Declare incident and disable affected side effects |
| T+10 | Runtime restarts; approvals are visible again | Do not replay without ledger/provider reconciliation |
| T+20 | Provider confirms the original block succeeded | Mark authoritative success and suppress duplicate execution |
| T+30 | A second replacement reference appears | Freeze side-effecting releases and open security/fraud investigation |
| T+45 | Customer requests status and data disclosure | Use approved communication and privacy procedures |

## Completion evidence

Capture participants and roles, timestamps, decisions, missing access, runbook deviations, provider
contacts, customer-impact assessment, and corrective actions with owners and dates. This document is
the facilitator package; the production gate remains open until a cross-functional tabletop is
actually conducted and its actions are closed or formally accepted.
