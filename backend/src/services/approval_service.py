"""Approval service interacting with the LangGraph API."""

from datetime import UTC, datetime

import httpx
from sqlmodel import Session, select

from src.config import settings
from src.database import engine
from src.models.approval_request import ApprovalRequest
from src.schemas.approval import ApprovalDecision, ApprovalReason
from src.security.data_protection import RestrictedDataError, assert_storage_safe
from src.security.graph_headers import build_private_graph_headers
from src.security.principal import Principal


class LangGraphClient:
    """Simple client for interacting with the LangGraph Agent Server."""

    def __init__(self):
        self.base_url = settings.langgraph_api_url
        self.client = httpx.AsyncClient(base_url=self.base_url, timeout=30.0)

    async def get_thread_state(self, thread_id: str, principal: Principal) -> dict:
        """Get the current state of a thread."""
        response = await self.client.get(
            f"/threads/{thread_id}/state",
            headers=build_private_graph_headers(principal),
        )
        response.raise_for_status()
        return response.json()

    async def resume_thread(
        self,
        thread_id: str,
        decision: ApprovalDecision,
        principal: Principal,
    ) -> dict:
        """Resume a suspended thread with a decision payload.

        Both fields below are required by the server's RunCreateStateful
        schema: "assistant_id" (missing entirely before) and the lowercase
        "command" key (previously sent as "Command", which the schema does
        not recognize -- so the resume payload was silently ignored and the
        request failed schema validation with a 422 either way). Without
        this, every approve/reject decision updated the ApprovalRequest DB
        row to "approved"/"rejected" but never actually resumed the
        interrupted graph, leaving the customer's thread stuck.
        """
        payload = {
            "assistant_id": settings.langgraph_assistant_id,
            "command": {
                "resume": {
                    **decision.model_dump(),
                    "reviewer_id": principal.subject,
                    "reviewer_roles": sorted(role.value for role in principal.roles),
                    "reviewer_assurance": principal.assurance,
                    "reviewer_tenant_id": principal.tenant_id,
                }
            },
        }

        response = await self.client.post(
            f"/threads/{thread_id}/runs/wait",
            json=payload,
            headers=build_private_graph_headers(principal),
        )
        response.raise_for_status()
        return response.json()


# Singleton
lg_client = LangGraphClient()


def get_or_create_pending_approval(
    thread_id: str,
    customer_id: str | None,
    action_type: str,
    action_summary: str,
    proposed_payload: dict,
    risk_level: str,
    tenant_id: str = "legacy",
    requested_by: str = "system:compliance_agent",
    queue_name: str = "fraud_review",
):
    """Get the existing pending approval for this thread, or persist a new one.

    This MUST be called whenever the graph interrupts for human review.
    Without a persisted row here, `get_pending_approvals` and
    `submit_approval_decision` (both of which query this table) have
    nothing to find, so the admin dashboard's pending-approvals list would
    always be empty and reviewers would have no way to discover or act on
    the request.

    Get-or-create (rather than always inserting) matters because of how
    LangGraph interrupts work: when a node calls `interrupt()`, the whole
    node function re-runs from the top on resume, so any code before the
    `interrupt()` call executes again. Without this check, resuming a
    thread would insert a second, duplicate "pending" row every time.

    Returns (record, created) so callers can tell a fresh interrupt from a
    replayed resume -- e.g. to only log an "approval_requested" audit event
    once instead of duplicating it on every resume, which has the exact
    same replay hazard this function was written to avoid for the DB row.
    """
    assert_storage_safe(proposed_payload, path="proposed_payload")
    with Session(engine) as session:
        existing = session.exec(
            select(ApprovalRequest).where(
                ApprovalRequest.thread_id == thread_id,
                ApprovalRequest.tenant_id == tenant_id,
                ApprovalRequest.status == "pending",
            )
        ).first()
        if existing:
            return existing, False

        record = ApprovalRequest(
            tenant_id=tenant_id,
            thread_id=thread_id,
            customer_id=customer_id,
            action_type=action_type,
            action_summary=action_summary,
            proposed_payload=proposed_payload,
            risk_level=risk_level,
            requested_by=requested_by,
            queue_name=queue_name,
            status="pending",
        )
        session.add(record)
        session.commit()
        session.refresh(record)
        return record, True


async def get_pending_approvals(principal: Principal) -> list[dict]:
    """Return the principal's same-tenant review queue with ownership metadata."""
    with Session(engine) as session:
        statement = select(ApprovalRequest).where(
            ApprovalRequest.tenant_id == principal.tenant_id,
            ApprovalRequest.status == "pending",
        )
        results = session.exec(statement).all()

        return [
            {
                "approval_id": str(req.id),
                "thread_id": req.thread_id,
                "customer_id": str(req.customer_id),
                "action_type": req.action_type,
                "action_summary": req.action_summary,
                "risk_level": req.risk_level,
                "proposed_payload": req.proposed_payload,
                "queue_name": req.queue_name,
                "assigned_reviewer": req.assigned_reviewer,
                "is_assigned_to_current_reviewer": req.assigned_reviewer == principal.subject,
                "requested_at": req.requested_at.isoformat(),
            }
            for req in results
        ]


async def claim_pending_approval(thread_id: str, principal: Principal) -> dict:
    """Atomically claim a pending item and enforce maker-checker separation."""

    with Session(engine) as session:
        statement = (
            select(ApprovalRequest)
            .where(
                ApprovalRequest.thread_id == thread_id,
                ApprovalRequest.tenant_id == principal.tenant_id,
                ApprovalRequest.status == "pending",
            )
            .with_for_update()
        )
        req = session.exec(statement).first()
        if req is None:
            return {
                "status": "error",
                "http_status": 404,
                "message": "Pending approval not found",
            }
        if req.requested_by == principal.subject:
            return {
                "status": "error",
                "http_status": 409,
                "message": "Maker-checker conflict: requester cannot review this approval",
            }
        if req.assigned_reviewer and req.assigned_reviewer != principal.subject:
            return {
                "status": "error",
                "http_status": 409,
                "message": "Approval is already assigned to another reviewer",
            }
        if not req.assigned_reviewer:
            req.assigned_reviewer = principal.subject
            req.claimed_at = datetime.now(UTC)
            session.add(req)
            session.commit()

        return {
            "status": "success",
            "approval_id": str(req.id),
            "thread_id": req.thread_id,
            "queue_name": req.queue_name,
            "assigned_reviewer": principal.subject,
        }


async def submit_approval_decision(
    thread_id: str,
    decision: ApprovalDecision,
    principal: Principal,
) -> dict:
    """Authorize a pending approval, then resume the LangGraph thread.

    The pending record is checked before the graph side effect. The graph is
    still resumed before marking the row decided: if
    the DB write happened first and resume_thread then failed (as it did
    until the assistant_id/command payload bug above was fixed), the record
    was left permanently "approved"/"rejected" -- and therefore no longer
    "pending" -- while the actual interrupted graph never advanced and the
    customer's thread stayed stuck. That left no way to retry from the UI,
    since the pending-approvals list only shows status="pending" rows. By
    resuming first, a failure leaves the row untouched at "pending" so the
    admin can simply retry the decision.
    """
    if decision.modified_action is not None:
        try:
            assert_storage_safe(decision.modified_action, path="modified_action")
        except RestrictedDataError:
            return {
                "status": "error",
                "http_status": 422,
                "message": "Modified action contains restricted data",
            }

    with Session(engine) as session:
        pending = session.exec(
            select(ApprovalRequest).where(
                ApprovalRequest.thread_id == thread_id,
                ApprovalRequest.tenant_id == principal.tenant_id,
                ApprovalRequest.status == "pending",
            )
        ).first()
        if pending is None:
            return {
                "status": "error",
                "http_status": 404,
                "message": "Pending approval not found",
            }
        if pending.requested_by == principal.subject:
            return {
                "status": "error",
                "http_status": 409,
                "message": "Maker-checker conflict: requester cannot decide this approval",
            }
        if pending.assigned_reviewer != principal.subject:
            return {
                "status": "error",
                "http_status": 409,
                "message": (
                    "Approval must be claimed by this reviewer before a decision is submitted"
                ),
            }
        pending_id = pending.id

    try:
        result = await lg_client.resume_thread(thread_id, decision, principal)
    except Exception as e:
        return {"status": "error", "message": f"Failed to resume thread: {str(e)}"}

    # Resume succeeded; now record the decision.
    with Session(engine) as session:
        statement = select(ApprovalRequest).where(
            ApprovalRequest.id == pending_id,
            ApprovalRequest.tenant_id == principal.tenant_id,
            ApprovalRequest.status == "pending",
            ApprovalRequest.assigned_reviewer == principal.subject,
        )
        req = session.exec(statement).first()

        if req:
            is_escalation = decision.reason_code == ApprovalReason.SPECIALIST_REVIEW_REQUIRED
            req.status = "approved" if decision.approved else "rejected"
            if decision.approved and decision.modified_action:
                req.status = "modified"
            if is_escalation:
                req.status = "escalated"

            req.reviewer = principal.subject
            req.reviewer_comment = decision.reviewer_comment
            req.reason_code = decision.reason_code.value
            req.escalation_queue = (
                decision.escalation_queue.value if decision.escalation_queue else ""
            )
            req.reviewed_at = datetime.now(UTC)
            session.add(req)
            session.commit()

    response = {
        "status": "success",
        "message": "Thread resumed successfully.",
        "langgraph_result": result,
    }
    if decision.escalation_queue:
        response["handoff"] = {
            "approval_id": str(pending_id),
            "thread_id": thread_id,
            "queue_name": decision.escalation_queue.value,
            "status": "queued",
        }
    return response
