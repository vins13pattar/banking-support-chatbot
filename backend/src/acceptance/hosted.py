"""Non-mutating hosted acceptance checks for identity and private graph ingress."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal
from urllib.parse import urlparse

import httpx


class AcceptanceConfigurationError(ValueError):
    """Required hosted acceptance configuration is absent or unsafe."""


@dataclass(frozen=True)
class HostedAcceptanceConfig:
    bff_url: str
    graph_probe_url: str
    customer_token: str
    workforce_step_up_token: str
    stale_workforce_token: str
    timeout_seconds: float = 15.0

    @classmethod
    def from_environment(cls) -> HostedAcceptanceConfig:
        values = {
            "ACCEPTANCE_BFF_URL": os.getenv("ACCEPTANCE_BFF_URL", "").strip(),
            "ACCEPTANCE_GRAPH_PROBE_URL": os.getenv("ACCEPTANCE_GRAPH_PROBE_URL", "").strip(),
            "ACCEPTANCE_CUSTOMER_TOKEN": os.getenv("ACCEPTANCE_CUSTOMER_TOKEN", "").strip(),
            "ACCEPTANCE_WORKFORCE_STEP_UP_TOKEN": os.getenv(
                "ACCEPTANCE_WORKFORCE_STEP_UP_TOKEN", ""
            ).strip(),
            "ACCEPTANCE_STALE_WORKFORCE_TOKEN": os.getenv(
                "ACCEPTANCE_STALE_WORKFORCE_TOKEN", ""
            ).strip(),
        }
        missing = sorted(name for name, value in values.items() if not value)
        if missing:
            raise AcceptanceConfigurationError(
                f"missing hosted acceptance configuration: {', '.join(missing)}"
            )
        return cls(
            bff_url=values["ACCEPTANCE_BFF_URL"],
            graph_probe_url=values["ACCEPTANCE_GRAPH_PROBE_URL"],
            customer_token=values["ACCEPTANCE_CUSTOMER_TOKEN"],
            workforce_step_up_token=values["ACCEPTANCE_WORKFORCE_STEP_UP_TOKEN"],
            stale_workforce_token=values["ACCEPTANCE_STALE_WORKFORCE_TOKEN"],
            timeout_seconds=_timeout_from_environment(),
        )

    def validate(self) -> None:
        for name, value in {
            "ACCEPTANCE_BFF_URL": self.bff_url,
            "ACCEPTANCE_GRAPH_PROBE_URL": self.graph_probe_url,
        }.items():
            parsed = urlparse(value)
            if (
                parsed.scheme != "https"
                or not parsed.netloc
                or parsed.username
                or parsed.password
                or parsed.path not in {"", "/"}
                or parsed.params
                or parsed.query
                or parsed.fragment
            ):
                raise AcceptanceConfigurationError(
                    f"{name} must be an HTTPS origin without userinfo, path, query, or fragment"
                )
        if not 1 <= self.timeout_seconds <= 60:
            raise AcceptanceConfigurationError(
                "ACCEPTANCE_TIMEOUT_SECONDS must be between 1 and 60"
            )


@dataclass(frozen=True)
class AcceptanceCheck:
    name: str
    status: Literal["pass", "fail"]
    reason: str
    http_status: int | None = None


def _timeout_from_environment() -> float:
    raw = os.getenv("ACCEPTANCE_TIMEOUT_SECONDS", "15")
    try:
        return float(raw)
    except ValueError as exc:
        raise AcceptanceConfigurationError(
            "ACCEPTANCE_TIMEOUT_SECONDS must be a number between 1 and 60"
        ) from exc


def _request_check(
    client: httpx.Client,
    *,
    name: str,
    method: str,
    url: str,
    expected_status: int,
    token: str | None = None,
) -> AcceptanceCheck:
    headers = {"Authorization": f"Bearer {token}"} if token else None
    try:
        response = client.request(method, url, headers=headers)
    except httpx.HTTPError as exc:
        return AcceptanceCheck(name, "fail", f"request failed: {type(exc).__name__}")
    if response.status_code != expected_status:
        return AcceptanceCheck(
            name,
            "fail",
            f"expected HTTP {expected_status}, received HTTP {response.status_code}",
            response.status_code,
        )
    return AcceptanceCheck(name, "pass", f"received HTTP {expected_status}", response.status_code)


def _private_graph_check(client: httpx.Client, graph_probe_url: str) -> AcceptanceCheck:
    url = f"{graph_probe_url.rstrip('/')}/info"
    try:
        response = client.get(url)
    except httpx.TransportError as exc:
        return AcceptanceCheck(
            "direct_graph_ingress_denied",
            "pass",
            f"external connection unavailable: {type(exc).__name__}",
        )
    if response.status_code in {401, 403, 404}:
        return AcceptanceCheck(
            "direct_graph_ingress_denied",
            "pass",
            f"received HTTP {response.status_code}",
            response.status_code,
        )
    return AcceptanceCheck(
        "direct_graph_ingress_denied",
        "fail",
        f"expected an unreachable endpoint or HTTP 401/403/404, received HTTP {response.status_code}",
        response.status_code,
    )


def run_hosted_acceptance(
    config: HostedAcceptanceConfig,
    *,
    transport: httpx.BaseTransport | None = None,
) -> dict[str, object]:
    """Run non-mutating external checks without recording bearer credentials."""

    config.validate()
    bff = config.bff_url.rstrip("/")
    with httpx.Client(
        timeout=config.timeout_seconds,
        follow_redirects=False,
        transport=transport,
    ) as client:
        checks = [
            _request_check(
                client,
                name="public_health",
                method="GET",
                url=f"{bff}/api/v1/health",
                expected_status=200,
            ),
            _request_check(
                client,
                name="bff_rejects_missing_bearer",
                method="GET",
                url=f"{bff}/api/v1/agent/info",
                expected_status=401,
            ),
            _request_check(
                client,
                name="bff_rejects_invalid_bearer",
                method="GET",
                url=f"{bff}/api/v1/agent/info",
                expected_status=401,
                token="invalid-production-acceptance-probe",
            ),
            _request_check(
                client,
                name="customer_oidc_mapping_and_private_graph_hop",
                method="GET",
                url=f"{bff}/api/v1/agent/info",
                expected_status=200,
                token=config.customer_token,
            ),
            _request_check(
                client,
                name="customer_denied_workforce_audit",
                method="GET",
                url=f"{bff}/api/v1/audit?limit=1",
                expected_status=403,
                token=config.customer_token,
            ),
            _request_check(
                client,
                name="workforce_role_and_fresh_step_up",
                method="GET",
                url=f"{bff}/api/v1/audit?limit=1",
                expected_status=200,
                token=config.workforce_step_up_token,
            ),
            _private_graph_check(client, config.graph_probe_url),
        ]
        checks.append(
            _request_check(
                client,
                name="stale_workforce_step_up_denied",
                method="GET",
                url=f"{bff}/api/v1/audit?limit=1",
                expected_status=403,
                token=config.stale_workforce_token,
            )
        )
    required_failures = [check.name for check in checks if check.status == "fail"]
    return {
        "classification": "hosted external acceptance evidence",
        "generated_at": datetime.now(UTC).isoformat(),
        "status": "fail" if required_failures else "pass",
        "failed_checks": required_failures,
        "checks": [asdict(check) for check in checks],
    }


def write_report(report: dict[str, object], output_path: str | Path | None) -> None:
    encoded = json.dumps(report, indent=2, sort_keys=True)
    if output_path is None:
        print(encoded)
        return
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"{encoded}\n", encoding="utf-8")
