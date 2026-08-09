"""Default-deny authentication for the private LangGraph deployment."""

from __future__ import annotations

import hmac
from typing import Any, cast

from langgraph_sdk import Auth

from src.config import settings
from src.security.graph_headers import CONTEXT_HEADER, CONTEXT_SIGNATURE_HEADER
from src.security.internal_context import InternalContextError, verify_internal_context
from src.security.principal import Role

auth = Auth()


def _header(headers: dict[bytes, bytes] | dict[str, bytes], name: str) -> str:
    target = name.lower()
    for key, value in headers.items():
        decoded_key = key.decode("latin-1") if isinstance(key, bytes) else key
        if decoded_key.lower() == target:
            return value.decode("latin-1") if isinstance(value, bytes) else str(value)
    return ""


def authenticate_bff_request(
    authorization: str | None,
    headers: dict[bytes, bytes] | dict[str, bytes],
) -> dict[str, Any]:
    """Authenticate the service hop and recover its signed delegated principal."""

    configured_token = settings.bff_service_token.get_secret_value()
    presented = ""
    if authorization and authorization.startswith("Bearer "):
        presented = authorization.removeprefix("Bearer ")
    if len(configured_token) < 32 or not hmac.compare_digest(configured_token, presented):
        raise Auth.exceptions.HTTPException(status_code=401, detail="Unauthorized")
    try:
        delegated = verify_internal_context(
            _header(headers, CONTEXT_HEADER),
            _header(headers, CONTEXT_SIGNATURE_HEADER),
            secret=settings.bff_context_signing_secret.get_secret_value(),
        )
    except InternalContextError as exc:
        raise Auth.exceptions.HTTPException(status_code=401, detail="Unauthorized") from exc
    return {
        "identity": delegated.subject,
        "permissions": sorted(role.value for role in delegated.roles),
        "tenant_id": delegated.tenant_id,
        "customer_id": delegated.customer_id,
        "roles": sorted(role.value for role in delegated.roles),
        "assurance": delegated.assurance,
        "session_id": delegated.session_id,
        "authenticated_at": (
            delegated.authenticated_at.isoformat() if delegated.authenticated_at else None
        ),
        "is_authenticated": True,
    }


def resource_scope(user: Any, value: dict[str, Any]) -> dict[str, Any] | bool:
    """Scope graph resources to tenant and, for customers, to their owner identity."""

    roles = set(getattr(user, "permissions", ()) or ())
    identity = str(getattr(user, "identity", ""))
    try:
        tenant_id = str(user["tenant_id"])
    except (KeyError, TypeError):
        tenant_id = ""
    if not identity or not tenant_id:
        return False
    scope = {"tenant_id": tenant_id}
    if Role.CUSTOMER.value in roles:
        scope["owner"] = identity
    if "metadata" in value:
        metadata = value.setdefault("metadata", {})
        metadata.update(scope)
    return scope


@auth.authenticate
async def authenticate(
    authorization: str | None,
    headers: dict[bytes, bytes],
) -> Auth.types.MinimalUserDict:
    return cast(Auth.types.MinimalUserDict, authenticate_bff_request(authorization, headers))


@auth.on
async def deny_unhandled(ctx: Auth.types.AuthContext, value: Any) -> bool:
    del ctx, value
    return False


@auth.on.threads
async def scope_threads(
    ctx: Auth.types.AuthContext,
    value: dict[str, Any],
) -> dict[str, Any] | bool:
    return resource_scope(ctx.user, value)


@auth.on(resources=["runs"])
async def scope_runs(
    ctx: Auth.types.AuthContext,
    value: dict[str, Any],
) -> dict[str, Any] | bool:
    return resource_scope(ctx.user, value)


@auth.on(resources=["assistants"], actions=["read", "search"])
async def allow_assistant_reads(
    ctx: Auth.types.AuthContext,
    value: dict[str, Any],
) -> bool:
    del ctx, value
    return True
