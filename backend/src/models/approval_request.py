"""Approval request model."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import JSON
from sqlmodel import Column, Field, SQLModel


class ApprovalRequest(SQLModel, table=True):
    """HITL approval request for sensitive actions."""

    __tablename__ = "approval_requests"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    tenant_id: str = Field(default="legacy", index=True, max_length=120)
    thread_id: str = Field(index=True, max_length=100)
    customer_id: uuid.UUID = Field(foreign_key="customers.id")
    action_type: str = Field(max_length=50)  # CREATE_DISPUTE, BLOCK_CARD, REPLACE_CARD, etc.
    action_summary: str = Field(default="", max_length=500)
    proposed_payload: dict = Field(default_factory=dict, sa_column=Column(JSON))
    risk_level: str = Field(max_length=20)  # low, medium, high, critical
    queue_name: str = Field(default="fraud_review", index=True, max_length=80)
    requested_by: str = Field(default="system:compliance_agent", max_length=200)
    assigned_reviewer: str = Field(default="", index=True, max_length=200)
    claimed_at: datetime | None = Field(default=None)
    status: str = Field(default="pending", max_length=20)
    reviewer: str = Field(default="", max_length=100)
    reviewer_comment: str = Field(default="")
    reason_code: str = Field(default="", max_length=80)
    escalation_queue: str = Field(default="", max_length=80)
    requested_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    reviewed_at: datetime | None = Field(default=None)
