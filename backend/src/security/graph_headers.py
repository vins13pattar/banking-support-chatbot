"""Credentials sent only on the trusted BFF-to-LangGraph hop."""

from __future__ import annotations

from src.config import settings
from src.security.internal_context import InternalContextError, sign_internal_context
from src.security.principal import Principal

CONTEXT_HEADER = "X-BFF-Context"
CONTEXT_SIGNATURE_HEADER = "X-BFF-Signature"


def build_private_graph_headers(principal: Principal) -> dict[str, str]:
    """Build service authentication and a short-lived delegated user context."""

    service_token = settings.bff_service_token.get_secret_value()
    if len(service_token) < 32:
        raise InternalContextError("BFF service token is not configured")
    encoded, signature = sign_internal_context(
        principal,
        secret=settings.bff_context_signing_secret.get_secret_value(),
        ttl_seconds=settings.bff_context_ttl_seconds,
    )
    return {
        "Authorization": f"Bearer {service_token}",
        CONTEXT_HEADER: encoded,
        CONTEXT_SIGNATURE_HEADER: signature,
    }
