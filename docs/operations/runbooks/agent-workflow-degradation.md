# Runbook: agent workflow degradation

## Trigger

Use this runbook for falling task completion, rising provider errors, approval queue delay, retry
storms, reconciliation lag, or any duplicate external effect. Authorization bypass follows the
security incident process and also disables side effects.

## Immediate containment

1. Declare an incident, record the start time, affected release, environment, and correlation IDs.
2. Set candidate planner traffic to 0%. If planning remains suspect, select the deterministic
   reference planner for its supported scope and escalate all other requests.
3. Disable the affected provider capability in the governed registry or route it to manual review.
   Do not retry an ambiguous side effect outside the operation-ledger and reconciliation path.
4. Preserve audit, ledger, provider, and deployment evidence. Never paste sensitive request content
   into chat or tickets.
5. For a duplicate external effect, freeze every side-effecting release and notify fraud operations,
   security, compliance, and the provider owner.

## Diagnose

- Compare release, planner policy version, prompt hash, model, release lane, and fallback reason.
- Split failures into timeout, temporary, permanent, incomplete response, response lost, policy
  denied, and idempotency conflict.
- Check the oldest in-progress and externally-succeeded ledger entries before considering replay.
- Confirm that approval actor, role, plan revision, scoped steps, expiry, and customer/tenant subject
  agree.
- Compare provider status by operation key and external reference. Provider state is authoritative
  for reconciliation, not an absent client response.

## Recover

Resume automatically only when the ledger and authoritative provider agree on a safe next action.
Route ambiguous or conflicting records to a maker-checker recovery queue. Roll back the application
release if errors correlate with the release; otherwise keep the affected provider capability
disabled while unaffected read-only paths continue.

## Verify and close

- Completion and provider success return within objective for 30 minutes.
- Reconciliation lag and queue depth return below warning thresholds.
- No duplicate side effects occurred, or every affected customer and operation is accounted for.
- A deterministic replay test and the versioned evaluation suite pass on the remediation.
- Incident command records root cause, customer impact, evidence retention, follow-up owners, and
  deadlines before closure.
