"""Measure the credential-free cryptographic hot path of the identity boundary."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from statistics import median, quantiles
from time import perf_counter
from types import SimpleNamespace
from typing import Any

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

from src.security.internal_context import sign_internal_context, verify_internal_context
from src.security.oidc import OIDCJWTVerifier

ITERATIONS = 1_000
SIGNING_SECRET = "benchmark-context-secret-at-least-32-characters"


class StaticKeyClient:
    def __init__(self, public_key: Any) -> None:
        self.public_key = public_key

    def get_signing_key_from_jwt(self, _token: str) -> SimpleNamespace:
        return SimpleNamespace(key=self.public_key)


def measure(operation: Callable[[], Any]) -> dict[str, float]:
    samples = []
    for _ in range(ITERATIONS):
        started = perf_counter()
        operation()
        samples.append((perf_counter() - started) * 1_000)
    percentile_95 = quantiles(samples, n=100, method="inclusive")[94]
    return {
        "iterations": ITERATIONS,
        "p50_ms": round(median(samples), 4),
        "p95_ms": round(percentile_95, 4),
        "max_ms": round(max(samples), 4),
    }


def main() -> None:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    now = datetime.now(UTC)
    token = jwt.encode(
        {
            "iss": "https://issuer.example",
            "aud": "banking-bff",
            "sub": "benchmark-customer",
            "jti": "benchmark-token-id",
            "sid": "benchmark-session-id",
            "iat": now,
            "exp": now + timedelta(minutes=5),
            "auth_time": int(now.timestamp()),
            "roles": ["customer"],
            "tenant_id": "benchmark-bank",
            "customer_id": "11111111-1111-1111-1111-111111111111",
            "acr": "aal2",
        },
        private_key,
        algorithm="RS256",
    )
    verifier = OIDCJWTVerifier(
        jwks_url="https://issuer.example/jwks",
        issuer="https://issuer.example",
        audience="banking-bff",
        algorithms=["RS256"],
        roles_claim="roles",
        tenant_claim="tenant_id",
        customer_id_claim="customer_id",
        assurance_claim="acr",
        session_id_claim="sid",
        authentication_time_claim="auth_time",
        jwks_client=StaticKeyClient(private_key.public_key()),  # type: ignore[arg-type]
    )
    principal = verifier._verify_sync(token)

    def delegated_context() -> None:
        encoded, signature = sign_internal_context(
            principal,
            secret=SIGNING_SECRET,
            ttl_seconds=60,
        )
        verify_internal_context(encoded, signature, secret=SIGNING_SECRET)

    print(
        json.dumps(
            {
                "scope": "local warm-key cryptographic hot path; excludes network and proxy I/O",
                "jwt_verification": measure(lambda: verifier._verify_sync(token)),
                "delegated_context_sign_and_verify": measure(delegated_context),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
