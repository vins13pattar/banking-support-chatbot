"""add tenant scope to operational records

Revision ID: 8e7a1b2c3d4e
Revises: f5b5cf38a6d2
Create Date: 2026-07-28
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "8e7a1b2c3d4e"
down_revision: str | None = "f5b5cf38a6d2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    for table in ("approval_requests", "support_tickets", "audit_events"):
        op.add_column(
            table,
            sa.Column("tenant_id", sa.String(length=120), server_default="legacy", nullable=False),
        )
        op.create_index(f"ix_{table}_tenant_id", table, ["tenant_id"], unique=False)
        op.alter_column(table, "tenant_id", server_default=None)


def downgrade() -> None:
    for table in ("audit_events", "support_tickets", "approval_requests"):
        op.drop_index(f"ix_{table}_tenant_id", table_name=table)
        op.drop_column(table, "tenant_id")
