"""Support ticket model."""

import uuid
from datetime import UTC, datetime

from sqlmodel import Field, SQLModel


class SupportTicket(SQLModel, table=True):
    """Customer support ticket created by agents or escalation."""

    __tablename__ = "support_tickets"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    tenant_id: str = Field(default="legacy", index=True, max_length=120)
    # Nullable: a customer can request escalation (e.g. after repeated
    # authentication failures, per PRD §7.7) before ever being verified,
    # so there may be no customer record to link yet.
    customer_id: uuid.UUID | None = Field(default=None, index=True, foreign_key="customers.id")
    thread_id: str = Field(index=True, max_length=100)
    category: str = Field(max_length=50)  # dispute, card_issue, escalation, general
    description: str = Field(default="")
    priority: str = Field(default="medium", max_length=20)  # low, medium, high, critical
    status: str = Field(default="open", max_length=20)  # open, in_progress, resolved, closed
    assigned_to: str = Field(default="", max_length=100)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
