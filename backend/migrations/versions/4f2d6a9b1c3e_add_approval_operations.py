"""add approval queue ownership and decision metadata

Revision ID: 4f2d6a9b1c3e
Revises: 8e7a1b2c3d4e
Create Date: 2026-08-02
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "4f2d6a9b1c3e"
down_revision: str | None = "8e7a1b2c3d4e"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "approval_requests",
        sa.Column(
            "queue_name", sa.String(length=80), server_default="fraud_review", nullable=False
        ),
    )
    op.add_column(
        "approval_requests",
        sa.Column(
            "requested_by",
            sa.String(length=200),
            server_default="system:compliance_agent",
            nullable=False,
        ),
    )
    op.add_column(
        "approval_requests",
        sa.Column("assigned_reviewer", sa.String(length=200), server_default="", nullable=False),
    )
    op.add_column("approval_requests", sa.Column("claimed_at", sa.DateTime(), nullable=True))
    op.add_column(
        "approval_requests",
        sa.Column("reason_code", sa.String(length=80), server_default="", nullable=False),
    )
    op.add_column(
        "approval_requests",
        sa.Column("escalation_queue", sa.String(length=80), server_default="", nullable=False),
    )
    op.create_index(
        "ix_approval_requests_queue_name", "approval_requests", ["queue_name"], unique=False
    )
    op.create_index(
        "ix_approval_requests_assigned_reviewer",
        "approval_requests",
        ["assigned_reviewer"],
        unique=False,
    )
    for column in (
        "queue_name",
        "requested_by",
        "assigned_reviewer",
        "reason_code",
        "escalation_queue",
    ):
        op.alter_column("approval_requests", column, server_default=None)


def downgrade() -> None:
    op.drop_index("ix_approval_requests_assigned_reviewer", table_name="approval_requests")
    op.drop_index("ix_approval_requests_queue_name", table_name="approval_requests")
    for column in (
        "escalation_queue",
        "reason_code",
        "claimed_at",
        "assigned_reviewer",
        "requested_by",
        "queue_name",
    ):
        op.drop_column("approval_requests", column)
