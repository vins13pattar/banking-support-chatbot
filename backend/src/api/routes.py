"""FastAPI routes for the custom backend."""

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from src.database import get_db
from src.models.audit_event import AuditEvent
from src.models.support_ticket import SupportTicket
from src.schemas.approval import ApprovalDecision
from src.security.data_protection import redact_sensitive_data
from src.security.dependencies import (
    ApprovalPrincipal,
    AuditPrincipal,
    ReviewerPrincipal,
    SupportPrincipal,
)
from src.services.approval_service import (
    claim_pending_approval,
    get_pending_approvals,
    submit_approval_decision,
)
from src.services.ticket_service import get_ticket_status

router = APIRouter()


@router.get("/health")
def health_check():
    """Health check endpoint."""
    return {"status": "healthy", "service": "banking-chatbot-api"}


@router.get("/tickets")
def list_tickets(principal: SupportPrincipal, db: Session = Depends(get_db)):
    """List all support tickets (for Admin Dashboard)."""
    statement = (
        select(SupportTicket)
        .where(SupportTicket.tenant_id == principal.tenant_id)
        .order_by(SupportTicket.created_at.desc())
    )
    tickets = db.exec(statement).all()
    return {"tickets": tickets}


@router.get("/tickets/{ticket_id}")
def get_ticket(ticket_id: str, principal: SupportPrincipal):
    """Get details of a specific ticket."""
    try:
        status = get_ticket_status(ticket_id, principal.tenant_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Ticket not found") from exc
    if not status:
        raise HTTPException(status_code=404, detail="Ticket not found")
    return status


@router.get("/approvals/pending")
async def list_pending_approvals(principal: ReviewerPrincipal):
    """Get all pending approval requests."""
    approvals = await get_pending_approvals(principal)
    return {"approvals": approvals}


@router.post("/approvals/{thread_id}/claim")
async def claim_approval(thread_id: str, principal: ApprovalPrincipal):
    """Claim a same-tenant approval for exclusive review."""
    result = await claim_pending_approval(thread_id, principal)
    if result["status"] == "error":
        raise HTTPException(status_code=result.get("http_status", 500), detail=result["message"])
    return result


@router.post("/approvals/{thread_id}/decision")
async def submit_decision(
    thread_id: str,
    decision: ApprovalDecision,
    principal: ApprovalPrincipal,
):
    """Submit an approval decision and resume the workflow."""
    result = await submit_approval_decision(thread_id, decision, principal)
    if result["status"] == "error":
        raise HTTPException(status_code=result.get("http_status", 500), detail=result["message"])
    return result


@router.get("/audit")
def list_audit_events(
    principal: AuditPrincipal,
    db: Session = Depends(get_db),
    limit: int = 50,
):
    """List recent audit events."""
    statement = (
        select(AuditEvent)
        .where(AuditEvent.tenant_id == principal.tenant_id)
        .order_by(AuditEvent.created_at.desc())
        .limit(min(max(limit, 1), 200))
    )
    events = db.exec(statement).all()
    return {
        "events": [
            {
                "id": str(event.id),
                "tenant_id": event.tenant_id,
                "thread_id": event.thread_id,
                "actor_type": event.actor_type,
                "actor_id": event.actor_id,
                "event_type": event.event_type,
                "event_payload": redact_sensitive_data(event.event_payload),
                "created_at": event.created_at,
            }
            for event in events
        ]
    }
