"""Typed principals derived from verified OIDC tokens."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Role(StrEnum):
    CUSTOMER = "customer"
    SUPPORT_AGENT = "support_agent"
    FRAUD_ANALYST = "fraud_analyst"
    ADMIN = "admin"
    AUDITOR = "auditor"


WORKFORCE_ROLES = {
    Role.SUPPORT_AGENT,
    Role.FRAUD_ANALYST,
    Role.ADMIN,
    Role.AUDITOR,
}


def is_fresh_step_up(
    assurance: str | None,
    authenticated_at: datetime | None,
    *,
    accepted_values: list[str],
    max_age_seconds: int,
    now: datetime | None = None,
    clock_skew_seconds: int = 30,
) -> bool:
    """Return whether assurance is strong and tied to a recent authentication event."""

    if assurance not in accepted_values or authenticated_at is None:
        return False
    if authenticated_at.tzinfo is None:
        return False
    current = now or datetime.now(UTC)
    age = current - authenticated_at.astimezone(UTC)
    return -timedelta(seconds=clock_skew_seconds) <= age <= timedelta(seconds=max_age_seconds)


class Principal(BaseModel):
    """Authorization context produced only after cryptographic verification."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    subject: str = Field(min_length=2, max_length=200)
    tenant_id: str = Field(min_length=2, max_length=120)
    customer_id: str | None = Field(default=None, min_length=2, max_length=120)
    roles: frozenset[Role] = Field(min_length=1)
    assurance: str | None = Field(default=None, max_length=120)
    token_id: str = Field(min_length=8, max_length=200)
    session_id: str = Field(min_length=8, max_length=200)
    issued_at: datetime
    expires_at: datetime
    authenticated_at: datetime | None = None

    @field_validator("subject", "tenant_id", "token_id", "session_id")
    @classmethod
    def reject_control_characters(cls, value: str) -> str:
        if any(ord(character) < 32 for character in value):
            raise ValueError("identity values cannot contain control characters")
        return value

    @property
    def is_workforce(self) -> bool:
        return bool(self.roles & WORKFORCE_ROLES)

    def has_fresh_step_up(
        self,
        *,
        accepted_values: list[str],
        max_age_seconds: int,
        now: datetime | None = None,
        clock_skew_seconds: int = 30,
    ) -> bool:
        return is_fresh_step_up(
            self.assurance,
            self.authenticated_at,
            accepted_values=accepted_values,
            max_age_seconds=max_age_seconds,
            now=now,
            clock_skew_seconds=clock_skew_seconds,
        )
