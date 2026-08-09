"""Credential-safe tests for the hosted acceptance runner."""

from __future__ import annotations

import httpx
import pytest

from src.acceptance.hosted import (
    AcceptanceConfigurationError,
    HostedAcceptanceConfig,
    run_hosted_acceptance,
)

CUSTOMER_TOKEN = "customer-token"
WORKFORCE_TOKEN = "workforce-token"
STALE_TOKEN = "stale-workforce-token"


def config(**overrides: object) -> HostedAcceptanceConfig:
    values: dict[str, object] = {
        "bff_url": "https://support.example",
        "graph_probe_url": "https://graph-internal.example",
        "customer_token": CUSTOMER_TOKEN,
        "workforce_step_up_token": WORKFORCE_TOKEN,
        "stale_workforce_token": STALE_TOKEN,
    }
    values.update(overrides)
    return HostedAcceptanceConfig(**values)  # type: ignore[arg-type]


def accepted_boundary(request: httpx.Request) -> httpx.Response:
    authorization = request.headers.get("Authorization")
    if request.url.host == "graph-internal.example":
        raise httpx.ConnectError("private ingress", request=request)
    if request.url.path == "/api/v1/health":
        return httpx.Response(200)
    if request.url.path == "/api/v1/agent/info":
        if authorization == f"Bearer {CUSTOMER_TOKEN}":
            return httpx.Response(200)
        return httpx.Response(401)
    if request.url.path == "/api/v1/audit":
        return httpx.Response(200 if authorization == f"Bearer {WORKFORCE_TOKEN}" else 403)
    return httpx.Response(404)


def test_hosted_acceptance_passes_without_recording_tokens() -> None:
    report = run_hosted_acceptance(
        config(),
        transport=httpx.MockTransport(accepted_boundary),
    )
    assert report["status"] == "pass"
    encoded = str(report)
    assert CUSTOMER_TOKEN not in encoded
    assert WORKFORCE_TOKEN not in encoded
    assert STALE_TOKEN not in encoded
    statuses = {check["name"]: check["status"] for check in report["checks"]}  # type: ignore[index]
    assert statuses["direct_graph_ingress_denied"] == "pass"
    assert statuses["stale_workforce_step_up_denied"] == "pass"


def test_public_graph_ingress_fails_acceptance() -> None:
    def exposed_graph(request: httpx.Request) -> httpx.Response:
        if request.url.host == "graph-internal.example":
            return httpx.Response(200)
        return accepted_boundary(request)

    report = run_hosted_acceptance(
        config(),
        transport=httpx.MockTransport(exposed_graph),
    )
    assert report["status"] == "fail"
    assert report["failed_checks"] == ["direct_graph_ingress_denied"]


def test_hosted_acceptance_requires_https_origins() -> None:
    with pytest.raises(AcceptanceConfigurationError):
        run_hosted_acceptance(config(bff_url="http://support.example"))


def test_environment_configuration_requires_stale_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ACCEPTANCE_BFF_URL", "https://support.example")
    monkeypatch.setenv("ACCEPTANCE_GRAPH_PROBE_URL", "https://graph-internal.example")
    monkeypatch.setenv("ACCEPTANCE_CUSTOMER_TOKEN", CUSTOMER_TOKEN)
    monkeypatch.setenv("ACCEPTANCE_WORKFORCE_STEP_UP_TOKEN", WORKFORCE_TOKEN)
    monkeypatch.delenv("ACCEPTANCE_STALE_WORKFORCE_TOKEN", raising=False)
    with pytest.raises(AcceptanceConfigurationError, match="ACCEPTANCE_STALE_WORKFORCE_TOKEN"):
        HostedAcceptanceConfig.from_environment()
