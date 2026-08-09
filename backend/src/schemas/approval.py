"""Approval schemas for API and State."""

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ApprovalReason(StrEnum):
    """Auditable reason codes for an operations approval decision."""

    CUSTOMER_REQUEST_VERIFIED = "customer_request_verified"
    POLICY_EXCEPTION_APPROVED = "policy_exception_approved"
    FRAUD_RISK_CONFIRMED = "fraud_risk_confirmed"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"
    POLICY_EXCEPTION_DENIED = "policy_exception_denied"
    CUSTOMER_REQUEST_UNVERIFIED = "customer_request_unverified"
    SPECIALIST_REVIEW_REQUIRED = "specialist_review_required"


class EscalationQueue(StrEnum):
    """Locally owned queues that can accept an approval handoff."""

    FRAUD_OPERATIONS = "fraud_operations"
    DISPUTES = "disputes"
    SECURITY = "security"
    CUSTOMER_SUPPORT = "customer_support"


class ApprovalRequestSchema(BaseModel):
    """Schema for presenting an approval request via API."""

    approval_id: str
    thread_id: str
    customer_id: str
    action_type: str
    action_summary: str
    risk_level: str
    proposed_payload: dict[str, Any]


class ApprovalDecision(BaseModel):
    """Decision submitted by a human reviewer via API."""

    model_config = ConfigDict(extra="forbid")

    approved: bool = Field(..., description="True if approved, False if rejected or modified.")
    reviewer_comment: str = Field(
        min_length=3,
        max_length=500,
        description="Required audit note explaining the decision.",
    )
    reason_code: ApprovalReason
    escalation_queue: EscalationQueue | None = None
    modified_action: dict[str, Any] | None = Field(
        default=None,
        description="Optional modified action payload if the reviewer chose to modify instead of purely approve/reject.",
    )

    @model_validator(mode="after")
    def validate_reason_and_handoff(self) -> "ApprovalDecision":
        approved_reasons = {
            ApprovalReason.CUSTOMER_REQUEST_VERIFIED,
            ApprovalReason.POLICY_EXCEPTION_APPROVED,
        }
        if self.approved and self.reason_code not in approved_reasons:
            raise ValueError("approved decisions require an approval reason code")
        if not self.approved and self.reason_code in approved_reasons:
            raise ValueError("rejected decisions require a rejection or escalation reason code")
        is_escalation = self.reason_code == ApprovalReason.SPECIALIST_REVIEW_REQUIRED
        if is_escalation != (self.escalation_queue is not None):
            raise ValueError("specialist_review_required must name exactly one escalation queue")
        return self
