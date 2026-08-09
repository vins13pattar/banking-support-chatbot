"""Short-lived signed identity context sent from the BFF to private LangGraph."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
from datetime import UTC, datetime, timedelta

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from src.security.principal import Principal, Role


class InternalContextError(ValueError):
    """Signed BFF context validation failed."""


class DelegatedIdentity(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    subject: str = Field(min_length=2, max_length=200)
    tenant_id: str = Field(min_length=2, max_length=120)
    customer_id: str | None = Field(default=None, min_length=2, max_length=120)
    roles: frozenset[Role] = Field(min_length=1)
    assurance: str | None = Field(default=None, max_length=120)
    session_id: str = Field(min_length=8, max_length=200)
    authenticated_at: datetime | None = None
    issued_at: datetime
    expires_at: datetime
    nonce: str = Field(min_length=16, max_length=120)


def _encode(payload: bytes) -> str:
    return base64.urlsafe_b64encode(payload).rstrip(b"=").decode("ascii")


def _decode(payload: str) -> bytes:
    padding = "=" * (-len(payload) % 4)
    return base64.urlsafe_b64decode(payload + padding)


def sign_internal_context(
    principal: Principal,
    *,
    secret: str,
    ttl_seconds: int,
    now: datetime | None = None,
) -> tuple[str, str]:
    if len(secret) < 32:
        raise InternalContextError("BFF context signing secret is not configured")
    if not 10 <= ttl_seconds <= 120:
        raise InternalContextError("BFF context TTL is outside the allowed range")
    issued_at = now or datetime.now(UTC)
    delegated = DelegatedIdentity(
        subject=principal.subject,
        tenant_id=principal.tenant_id,
        customer_id=principal.customer_id,
        roles=principal.roles,
        assurance=principal.assurance,
        session_id=principal.session_id,
        authenticated_at=principal.authenticated_at,
        issued_at=issued_at,
        expires_at=issued_at + timedelta(seconds=ttl_seconds),
        nonce=secrets.token_urlsafe(18),
    )
    body = json.dumps(
        delegated.model_dump(mode="json"),
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    encoded = _encode(body)
    signature = hmac.new(secret.encode(), encoded.encode(), hashlib.sha256).hexdigest()
    return encoded, signature


def verify_internal_context(
    encoded: str,
    signature: str,
    *,
    secret: str,
    now: datetime | None = None,
    max_ttl_seconds: int = 120,
    clock_skew_seconds: int = 5,
) -> DelegatedIdentity:
    if len(secret) < 32 or len(encoded) > 8_192 or len(signature) != 64:
        raise InternalContextError("internal execution context is invalid")
    expected = hmac.new(secret.encode(), encoded.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, signature):
        raise InternalContextError("internal execution context is invalid")
    try:
        delegated = DelegatedIdentity.model_validate_json(_decode(encoded))
    except (ValueError, ValidationError) as exc:
        raise InternalContextError("internal execution context is invalid") from exc
    current = now or datetime.now(UTC)
    if delegated.issued_at > current + timedelta(seconds=clock_skew_seconds):
        raise InternalContextError("internal execution context is not yet valid")
    if delegated.expires_at <= current - timedelta(seconds=clock_skew_seconds):
        raise InternalContextError("internal execution context has expired")
    if (delegated.expires_at - delegated.issued_at).total_seconds() > max_ttl_seconds:
        raise InternalContextError("internal execution context TTL is invalid")
    return delegated
