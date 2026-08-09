"""Credential-free acceptance tests for the authenticated BFF boundary."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import HTTPException
from pydantic import SecretStr

from src.api.agent_proxy import (
    authorize_graph_request,
    safe_browser_headers,
    validate_graph_path,
)
from src.config import Settings, settings
from src.security.approval_scope import (
    ApprovalScopeError,
    new_approval_scope,
    verify_approval_scope,
)
from src.security.dependencies import require_roles
from src.security.graph_headers import build_private_graph_headers
from src.security.internal_context import (
    InternalContextError,
    sign_internal_context,
    verify_internal_context,
)
from src.security.langgraph_auth import authenticate_bff_request, resource_scope
from src.security.oidc import AuthenticationError, OIDCJWTVerifier
from src.security.principal import Principal, Role
from src.security.runtime_identity import customer_identity_update, workforce_reviewer

SERVICE_TOKEN = "service-token-that-is-at-least-32-characters"
SIGNING_SECRET = "context-secret-that-is-at-least-32-characters"


class StaticKeyClient:
    def __init__(self, public_key: Any) -> None:
        self.public_key = public_key

    def get_signing_key_from_jwt(self, _token: str) -> SimpleNamespace:
        return SimpleNamespace(key=self.public_key)


class AuthUser(dict[str, Any]):
    @property
    def identity(self) -> str:
        return str(self["identity"])

    @property
    def permissions(self) -> list[str]:
        return list(self["permissions"])


def principal(
    *,
    roles: frozenset[Role] | None = None,
    assurance: str | None = "aal2",
    authenticated_at: datetime | None = None,
) -> Principal:
    now = datetime.now(UTC)
    return Principal(
        subject="customer-subject",
        tenant_id="bank-a",
        customer_id="11111111-1111-1111-1111-111111111111",
        roles=roles or frozenset({Role.CUSTOMER}),
        assurance=assurance,
        token_id="token-id-1",
        session_id="session-id-1",
        issued_at=now,
        expires_at=now + timedelta(minutes=5),
        authenticated_at=authenticated_at or now,
    )


def verifier(public_key: Any) -> OIDCJWTVerifier:
    return OIDCJWTVerifier(
        jwks_url="https://issuer.example/.well-known/jwks.json",
        issuer="https://issuer.example",
        audience="banking-bff",
        algorithms=["RS256"],
        roles_claim="roles",
        tenant_claim="tenant_id",
        customer_id_claim="customer_id",
        assurance_claim="acr",
        session_id_claim="sid",
        authentication_time_claim="auth_time",
        jwks_client=StaticKeyClient(public_key),  # type: ignore[arg-type]
    )


@pytest.mark.asyncio
async def test_oidc_verifier_derives_customer_identity_and_rejects_wrong_audience() -> None:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    now = datetime.now(UTC)
    claims = {
        "iss": "https://issuer.example",
        "aud": "banking-bff",
        "sub": "customer-subject",
        "jti": "token-id-1",
        "sid": "session-id-1",
        "iat": now,
        "exp": now + timedelta(minutes=5),
        "auth_time": int(now.timestamp()),
        "roles": ["customer"],
        "tenant_id": "bank-a",
        "customer_id": "11111111-1111-1111-1111-111111111111",
        "acr": "aal2",
    }
    token = jwt.encode(claims, private_key, algorithm="RS256")
    verified = await verifier(private_key.public_key()).verify(token)
    assert verified.customer_id == claims["customer_id"]
    assert verified.session_id == claims["sid"]
    assert verified.roles == frozenset({Role.CUSTOMER})

    wrong_audience = jwt.encode(
        {**claims, "aud": "another-service"},
        private_key,
        algorithm="RS256",
    )
    with pytest.raises(AuthenticationError):
        await verifier(private_key.public_key()).verify(wrong_audience)


@pytest.mark.asyncio
async def test_customer_oidc_token_requires_internal_customer_id() -> None:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    now = datetime.now(UTC)
    token = jwt.encode(
        {
            "iss": "https://issuer.example",
            "aud": "banking-bff",
            "sub": "customer-subject",
            "jti": "token-id-1",
            "sid": "session-id-1",
            "iat": now,
            "exp": now + timedelta(minutes=5),
            "auth_time": int(now.timestamp()),
            "roles": ["customer"],
            "tenant_id": "bank-a",
        },
        private_key,
        algorithm="RS256",
    )
    with pytest.raises(AuthenticationError):
        await verifier(private_key.public_key()).verify(token)


def test_signed_context_round_trip_rejects_tampering() -> None:
    encoded, signature = sign_internal_context(
        principal(),
        secret=SIGNING_SECRET,
        ttl_seconds=60,
    )
    delegated = verify_internal_context(encoded, signature, secret=SIGNING_SECRET)
    assert delegated.tenant_id == "bank-a"
    assert delegated.customer_id == principal().customer_id
    assert delegated.session_id == principal().session_id

    with pytest.raises(InternalContextError):
        verify_internal_context(f"{encoded}x", signature, secret=SIGNING_SECRET)

    expired_at = datetime.now(UTC) - timedelta(minutes=2)
    expired, expired_signature = sign_internal_context(
        principal(),
        secret=SIGNING_SECRET,
        ttl_seconds=60,
        now=expired_at,
    )
    with pytest.raises(InternalContextError):
        verify_internal_context(expired, expired_signature, secret=SIGNING_SECRET)


def test_approval_scope_binds_thread_tenant_customer_and_expiry() -> None:
    now = datetime.now(UTC)
    token = new_approval_scope(
        plan_id="plan-1",
        plan_revision=1,
        thread_id="thread-1",
        tenant_id="bank-a",
        customer_id="customer-1",
        actor_role="admin",
        eligible_step_ids={"block-card"},
        issued_at=now,
        expires_at=now + timedelta(minutes=10),
        secret=SIGNING_SECRET,
    )
    scope = verify_approval_scope(token, secret=SIGNING_SECRET, now=now)
    assert scope.thread_id == "thread-1"
    assert scope.tenant_id == "bank-a"
    assert scope.customer_id == "customer-1"
    with pytest.raises(ApprovalScopeError):
        verify_approval_scope(f"{token}x", secret=SIGNING_SECRET, now=now)


def test_private_graph_requires_service_token_and_signed_context(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "bff_service_token", SecretStr(SERVICE_TOKEN))
    monkeypatch.setattr(settings, "bff_context_signing_secret", SecretStr(SIGNING_SECRET))
    headers = build_private_graph_headers(principal())

    user = authenticate_bff_request(
        headers["Authorization"],
        {key.encode(): value.encode() for key, value in headers.items() if key != "Authorization"},
    )
    assert user["tenant_id"] == "bank-a"
    assert user["permissions"] == ["customer"]

    with pytest.raises(Exception):
        authenticate_bff_request("Bearer wrong", {})


def test_graph_resources_are_tenant_and_owner_scoped() -> None:
    customer = AuthUser(
        identity="customer-subject",
        tenant_id="bank-a",
        permissions=["customer"],
    )
    metadata_value: dict[str, Any] = {"metadata": {"graph_id": "banking_support"}}
    assert resource_scope(customer, metadata_value) == {
        "tenant_id": "bank-a",
        "owner": "customer-subject",
    }
    assert metadata_value["metadata"]["tenant_id"] == "bank-a"

    reviewer = AuthUser(
        identity="reviewer-subject",
        tenant_id="bank-a",
        permissions=["fraud_analyst"],
    )
    assert resource_scope(reviewer, {}) == {"tenant_id": "bank-a"}


def test_graph_path_allowlist_blocks_privileged_and_traversal_routes() -> None:
    assert validate_graph_path("threads/search", "POST") == "threads/search"
    assert validate_graph_path("assistants/search", "POST") == "assistants/search"
    for path, method in [
        ("store/items", "POST"),
        ("crons", "GET"),
        ("assistants", "POST"),
        ("threads/../store", "GET"),
    ]:
        with pytest.raises(HTTPException) as exc:
            validate_graph_path(path, method)
        assert exc.value.status_code == 404


def test_proxy_strips_browser_credentials_and_cookies() -> None:
    assert safe_browser_headers(
        {
            "Authorization": "Bearer browser-token",
            "Cookie": "session=secret",
            "X-Api-Key": "browser-api-key",
            "Content-Type": "application/json",
            "Accept": "text/event-stream",
            "Last-Event-ID": "event-2",
        }
    ) == {
        "Content-Type": "application/json",
        "Accept": "text/event-stream",
        "Last-Event-ID": "event-2",
    }


def test_graph_mutations_require_step_up_admin() -> None:
    with pytest.raises(HTTPException) as customer_denied:
        authorize_graph_request("threads/thread-1", "DELETE", principal())
    assert customer_denied.value.status_code == 403

    weak_admin = principal(roles=frozenset({Role.ADMIN}), assurance="aal1")
    with pytest.raises(HTTPException) as weak_denied:
        authorize_graph_request("threads/thread-1", "PATCH", weak_admin)
    assert weak_denied.value.status_code == 403

    strong_admin = principal(roles=frozenset({Role.ADMIN}), assurance="aal2")
    authorize_graph_request("threads/thread-1", "PATCH", strong_admin)
    authorize_graph_request("threads/thread-1", "DELETE", strong_admin)

    stale_admin = principal(
        roles=frozenset({Role.ADMIN}),
        assurance="aal2",
        authenticated_at=datetime.now(UTC) - timedelta(hours=1),
    )
    with pytest.raises(HTTPException):
        authorize_graph_request("threads/thread-1", "DELETE", stale_admin)


def test_workforce_run_resume_requires_step_up_reviewer_role() -> None:
    support = principal(roles=frozenset({Role.SUPPORT_AGENT}), assurance="aal2")
    with pytest.raises(HTTPException):
        authorize_graph_request("runs/wait", "POST", support)

    weak_reviewer = principal(roles=frozenset({Role.FRAUD_ANALYST}), assurance="aal1")
    with pytest.raises(HTTPException):
        authorize_graph_request("runs/wait", "POST", weak_reviewer)

    strong_reviewer = principal(roles=frozenset({Role.FRAUD_ANALYST}), assurance="aal2")
    authorize_graph_request("runs/wait", "POST", strong_reviewer)


@pytest.mark.asyncio
async def test_role_and_step_up_dependencies_fail_closed() -> None:
    approval_dependency = require_roles(Role.FRAUD_ANALYST, Role.ADMIN, require_step_up=True)
    with pytest.raises(HTTPException) as wrong_role:
        await approval_dependency(principal())
    assert wrong_role.value.status_code == 403

    with pytest.raises(HTTPException) as weak_assurance:
        await approval_dependency(
            principal(roles=frozenset({Role.FRAUD_ANALYST}), assurance="aal1")
        )
    assert weak_assurance.value.status_code == 403

    reviewer = principal(roles=frozenset({Role.FRAUD_ANALYST}), assurance="aal2")
    assert await approval_dependency(reviewer) is reviewer

    stale_reviewer = principal(
        roles=frozenset({Role.FRAUD_ANALYST}),
        assurance="aal2",
        authenticated_at=datetime.now(UTC) - timedelta(hours=1),
    )
    with pytest.raises(HTTPException) as stale_assurance:
        await approval_dependency(stale_reviewer)
    assert stale_assurance.value.status_code == 403


def test_runtime_identity_overrides_customer_claims_and_binds_reviewer() -> None:
    customer_config = {
        "configurable": {
            "langgraph_auth_user": {
                "identity": "customer-subject",
                "tenant_id": "bank-a",
                "customer_id": "11111111-1111-1111-1111-111111111111",
                "roles": ["customer"],
            }
        }
    }
    assert customer_identity_update(customer_config)["customer_verified"] is True

    reviewer_config = {
        "configurable": {
            "langgraph_auth_user": {
                "identity": "reviewer-subject",
                "tenant_id": "bank-a",
                "roles": ["fraud_analyst"],
                "assurance": "aal2",
                "authenticated_at": datetime.now(UTC).isoformat(),
            }
        }
    }
    assert workforce_reviewer(reviewer_config) == (
        "reviewer-subject",
        "bank-a",
        frozenset({"fraud_analyst"}),
    )
    assert workforce_reviewer(customer_config) is None

    weak_reviewer_config = {
        "configurable": {
            "langgraph_auth_user": {
                "identity": "reviewer-subject",
                "tenant_id": "bank-a",
                "roles": ["fraud_analyst"],
                "assurance": "aal1",
                "authenticated_at": datetime.now(UTC).isoformat(),
            }
        }
    }
    assert workforce_reviewer(weak_reviewer_config) is None
    assert customer_identity_update(reviewer_config) == {
        "customer_id": None,
        "customer_verified": False,
        "tenant_id": "bank-a",
    }


def test_production_settings_fail_closed_without_identity_configuration() -> None:
    errors = Settings(app_environment="production").production_security_errors()
    assert {
        "OIDC_JWKS_URL",
        "OIDC_ISSUER",
        "OIDC_AUDIENCE",
        "BFF_SERVICE_TOKEN",
        "BFF_CONTEXT_SIGNING_SECRET",
        "FLAGSHIP_APPROVAL_SIGNING_SECRET",
        "DATABASE_URL",
    }.issubset(errors)


def test_production_settings_reject_placeholders_and_local_origins() -> None:
    configured = Settings(
        app_environment="production",
        oidc_jwks_url="https://identity.example/jwks",
        oidc_issuer="https://identity.example/",
        oidc_audience="banking-bff",
        bff_service_token=SecretStr("replace-with-a-service-secret-over-32-chars"),
        bff_context_signing_secret=SecretStr("replace-with-a-context-secret-over-32-chars"),
        cors_origins=["http://localhost:3000"],
    )
    errors = configured.production_security_errors()
    assert "BFF_SERVICE_TOKEN" in errors
    assert "BFF_CONTEXT_SIGNING_SECRET" in errors
    assert "CORS_ORIGINS" in errors


def test_oidc_algorithm_configuration_rejects_symmetric_keys() -> None:
    with pytest.raises(AuthenticationError):
        OIDCJWTVerifier(
            jwks_url="https://identity.example/jwks",
            issuer="https://identity.example/",
            audience="banking-bff",
            algorithms=["HS256"],
            roles_claim="roles",
            tenant_claim="tenant_id",
            customer_id_claim="customer_id",
            assurance_claim="acr",
            session_id_claim="sid",
            authentication_time_claim="auth_time",
        )
