# Approval operations

The admin approval queue is an authenticated deterministic control, not a model capability.

## Local workflow

1. A compliance node creates one idempotent pending record in the `fraud_review` queue.
2. A step-up fraud analyst or administrator claims the item. The database row is locked while claim
   ownership is checked, and a different reviewer receives `409 Conflict`.
3. The requester cannot claim or decide the same item. This is the local maker-checker rule.
4. The assigned reviewer records a bounded reason code and an audit comment. Approval and rejection
   codes cannot be interchanged.
5. `specialist_review_required` requires one explicit destination: fraud operations, disputes,
   security, or customer support. The approval record is closed as `escalated` with the durable
   handoff queue.
6. The graph is resumed before the decision row is closed. If resume fails, the claimed item stays
   pending and can be retried without losing the interrupted workflow.

Every lookup and update is tenant scoped, reviewer identity comes from verified OIDC claims, and
decision endpoints require recent step-up assurance. The UI cannot enable a decision until the
current reviewer owns the claim and supplies a compatible reason plus comment.

## Evidence boundary

The repository proves queue ownership, collision handling, maker-checker rejection, reason-schema
validation, escalation persistence, reviewer binding, and UI disclosure locally. Workforce IdP
acceptance, staff/queue directory integration, service-level escalation routing, and production
operations staffing remain external gates.
