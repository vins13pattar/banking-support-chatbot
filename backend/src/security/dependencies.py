"""FastAPI authentication and authorization dependencies."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from functools import lru_cache
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from src.config import settings
from src.security.oidc import AuthenticationError, OIDCJWTVerifier
from src.security.principal import Principal, Role

bearer = HTTPBearer(auto_error=False)


@lru_cache(maxsize=1)
def get_oidc_verifier() -> OIDCJWTVerifier:
    return OIDCJWTVerifier(
        jwks_url=settings.oidc_jwks_url,
        issuer=settings.oidc_issuer,
        audience=settings.oidc_audience,
        algorithms=settings.oidc_allowed_algorithms,
        roles_claim=settings.oidc_roles_claim,
        tenant_claim=settings.oidc_tenant_claim,
        customer_id_claim=settings.oidc_customer_id_claim,
        assurance_claim=settings.oidc_assurance_claim,
        session_id_claim=settings.oidc_session_id_claim,
        authentication_time_claim=settings.oidc_authentication_time_claim,
        leeway_seconds=settings.oidc_clock_skew_seconds,
    )


async def get_current_principal(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> Principal:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Bearer authentication is required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        verifier = get_oidc_verifier()
        return await verifier.verify(credentials.credentials)
    except AuthenticationError as exc:
        unavailable = "not configured" in str(exc)
        raise HTTPException(
            status_code=(
                status.HTTP_503_SERVICE_UNAVAILABLE if unavailable else status.HTTP_401_UNAUTHORIZED
            ),
            detail=(
                "Identity verification is unavailable" if unavailable else "Bearer token is invalid"
            ),
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


def require_roles(
    *allowed_roles: Role,
    require_step_up: bool = False,
) -> Callable[..., Awaitable[Principal]]:
    allowed = frozenset(allowed_roles)

    async def dependency(
        principal: Annotated[Principal, Depends(get_current_principal)],
    ) -> Principal:
        if not principal.roles & allowed:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden")
        if require_step_up and not principal.has_fresh_step_up(
            accepted_values=settings.workforce_step_up_values,
            max_age_seconds=settings.workforce_step_up_max_age_seconds,
            clock_skew_seconds=settings.oidc_clock_skew_seconds,
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Recent step-up authentication is required",
            )
        return principal

    return dependency


AuthenticatedPrincipal = Annotated[Principal, Depends(get_current_principal)]
CustomerPrincipal = Annotated[Principal, Depends(require_roles(Role.CUSTOMER))]
SupportPrincipal = Annotated[
    Principal,
    Depends(require_roles(Role.SUPPORT_AGENT, Role.FRAUD_ANALYST, Role.ADMIN)),
]
ApprovalPrincipal = Annotated[
    Principal,
    Depends(require_roles(Role.FRAUD_ANALYST, Role.ADMIN, require_step_up=True)),
]
ReviewerPrincipal = Annotated[
    Principal,
    Depends(require_roles(Role.FRAUD_ANALYST, Role.ADMIN)),
]
AuditPrincipal = Annotated[
    Principal,
    Depends(require_roles(Role.AUDITOR, Role.ADMIN, require_step_up=True)),
]
