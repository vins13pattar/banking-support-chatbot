"""Short-lived signed scope for flagship approval interrupts."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
from datetime import UTC, datetime

from pydantic import BaseModel, ConfigDict, Field, ValidationError


class ApprovalScopeError(ValueError):
    """The approval scope token is invalid."""


class ApprovalScopeExpiredError(ApprovalScopeError):
    """The approval scope token has expired."""


class ApprovalScope(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    plan_id: str
    plan_revision: int = Field(ge=1)
    thread_id: str = Field(min_length=1, max_length=200)
    tenant_id: str = Field(min_length=2, max_length=120)
    customer_id: str = Field(min_length=2, max_length=120)
    actor_role: str = Field(pattern=r"^(customer|admin)$")
    eligible_step_ids: frozenset[str]
    issued_at: datetime
    expires_at: datetime
    nonce: str = Field(min_length=16, max_length=120)


def _encode(payload: bytes) -> str:
    return base64.urlsafe_b64encode(payload).rstrip(b"=").decode("ascii")


def _decode(payload: str) -> bytes:
    padding = "=" * (-len(payload) % 4)
    return base64.urlsafe_b64decode(payload + padding)


def sign_approval_scope(scope: ApprovalScope, *, secret: str) -> str:
    if len(secret) < 32:
        raise ApprovalScopeError("Approval signing secret is not configured")
    body = json.dumps(
        scope.model_dump(mode="json"),
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    encoded = _encode(body)
    signature = hmac.new(secret.encode(), encoded.encode(), hashlib.sha256).hexdigest()
    return f"{encoded}.{signature}"


def new_approval_scope(
    *,
    plan_id: str,
    plan_revision: int,
    thread_id: str,
    tenant_id: str,
    customer_id: str,
    actor_role: str,
    eligible_step_ids: set[str],
    issued_at: datetime,
    expires_at: datetime,
    secret: str,
) -> str:
    return sign_approval_scope(
        ApprovalScope(
            plan_id=plan_id,
            plan_revision=plan_revision,
            thread_id=thread_id,
            tenant_id=tenant_id,
            customer_id=customer_id,
            actor_role=actor_role,
            eligible_step_ids=frozenset(eligible_step_ids),
            issued_at=issued_at,
            expires_at=expires_at,
            nonce=secrets.token_urlsafe(18),
        ),
        secret=secret,
    )


def verify_approval_scope(
    token: str,
    *,
    secret: str,
    now: datetime | None = None,
    max_ttl_seconds: int = 900,
) -> ApprovalScope:
    if len(secret) < 32 or len(token) > 16_384 or token.count(".") != 1:
        raise ApprovalScopeError("Approval scope is invalid")
    encoded, signature = token.split(".", 1)
    if len(signature) != 64:
        raise ApprovalScopeError("Approval scope is invalid")
    expected = hmac.new(secret.encode(), encoded.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, signature):
        raise ApprovalScopeError("Approval scope is invalid")
    try:
        scope = ApprovalScope.model_validate_json(_decode(encoded))
    except (ValueError, ValidationError) as exc:
        raise ApprovalScopeError("Approval scope is invalid") from exc
    current = now or datetime.now(UTC)
    if scope.issued_at > current or scope.expires_at <= current:
        raise ApprovalScopeExpiredError("Approval scope has expired")
    if (scope.expires_at - scope.issued_at).total_seconds() > max_ttl_seconds:
        raise ApprovalScopeError("Approval scope TTL is invalid")
    return scope
