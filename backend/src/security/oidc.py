"""Provider-neutral OIDC JWT verification using an issuer JWKS."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from typing import Any

import jwt
from jwt import PyJWKClient
from pydantic import ValidationError

from src.security.principal import Principal, Role


class AuthenticationError(ValueError):
    """A public-safe authentication failure."""


class OIDCJWTVerifier:
    """Verify an access token and map its claims into a typed principal."""

    def __init__(
        self,
        *,
        jwks_url: str,
        issuer: str,
        audience: str,
        algorithms: list[str],
        roles_claim: str,
        tenant_claim: str,
        customer_id_claim: str,
        assurance_claim: str,
        session_id_claim: str,
        authentication_time_claim: str,
        leeway_seconds: int = 30,
        jwks_client: PyJWKClient | None = None,
    ) -> None:
        if not jwks_url or not issuer or not audience:
            raise AuthenticationError("OIDC verifier is not configured")
        if not algorithms or any(value.startswith("HS") or value == "none" for value in algorithms):
            raise AuthenticationError("OIDC algorithm allowlist is unsafe")
        self.jwks_client = jwks_client or PyJWKClient(jwks_url, cache_keys=True)
        self.issuer = issuer
        self.audience = audience
        self.algorithms = algorithms
        self.roles_claim = roles_claim
        self.tenant_claim = tenant_claim
        self.customer_id_claim = customer_id_claim
        self.assurance_claim = assurance_claim
        self.session_id_claim = session_id_claim
        self.authentication_time_claim = authentication_time_claim
        self.leeway_seconds = leeway_seconds

    def _verify_sync(self, token: str) -> Principal:
        try:
            signing_key = self.jwks_client.get_signing_key_from_jwt(token)
            claims = jwt.decode(
                token,
                signing_key.key,
                algorithms=self.algorithms,
                audience=self.audience,
                issuer=self.issuer,
                leeway=self.leeway_seconds,
                options={
                    "require": [
                        "exp",
                        "iat",
                        "iss",
                        "aud",
                        "sub",
                        "jti",
                        self.session_id_claim,
                        self.roles_claim,
                        self.tenant_claim,
                    ]
                },
            )
            roles_raw = claims[self.roles_claim]
            if isinstance(roles_raw, str):
                roles_raw = [roles_raw]
            if not isinstance(roles_raw, list) or not roles_raw:
                raise AuthenticationError("token roles claim is invalid")
            roles = frozenset(Role(str(value)) for value in roles_raw)
            customer_id = claims.get(self.customer_id_claim)
            if Role.CUSTOMER in roles and not customer_id:
                raise AuthenticationError("customer token is missing its internal customer ID")
            authenticated_at_raw = claims.get(self.authentication_time_claim)
            authenticated_at = (
                datetime.fromtimestamp(int(authenticated_at_raw), tz=UTC)
                if authenticated_at_raw is not None
                else None
            )
            return Principal(
                subject=str(claims["sub"]),
                tenant_id=str(claims[self.tenant_claim]),
                customer_id=str(customer_id) if customer_id is not None else None,
                roles=roles,
                assurance=(
                    str(claims[self.assurance_claim])
                    if claims.get(self.assurance_claim) is not None
                    else None
                ),
                token_id=str(claims["jti"]),
                session_id=str(claims[self.session_id_claim]),
                issued_at=datetime.fromtimestamp(int(claims["iat"]), tz=UTC),
                expires_at=datetime.fromtimestamp(int(claims["exp"]), tz=UTC),
                authenticated_at=authenticated_at,
            )
        except AuthenticationError:
            raise
        except (jwt.PyJWTError, KeyError, TypeError, ValueError, ValidationError) as exc:
            raise AuthenticationError("access token is invalid") from exc

    async def verify(self, token: str) -> Principal:
        if not token or len(token) > 16_384:
            raise AuthenticationError("access token is invalid")
        return await asyncio.to_thread(self._verify_sync, token)


def claims_for_audit(principal: Principal) -> dict[str, Any]:
    """Return non-secret identity fields safe for structured authorization logs."""

    return {
        "subject": principal.subject,
        "tenant_id": principal.tenant_id,
        "customer_id": principal.customer_id,
        "roles": sorted(role.value for role in principal.roles),
        "assurance": principal.assurance,
        "token_id": principal.token_id,
        "session_id": principal.session_id,
    }
