"""Run non-mutating acceptance checks against a selected hosted deployment."""

from __future__ import annotations

import os

from src.acceptance.hosted import (
    AcceptanceConfigurationError,
    HostedAcceptanceConfig,
    run_hosted_acceptance,
    write_report,
)


def main() -> int:
    try:
        report = run_hosted_acceptance(HostedAcceptanceConfig.from_environment())
    except AcceptanceConfigurationError as exc:
        print(f"Hosted acceptance configuration error: {exc}")
        return 2
    write_report(report, os.getenv("ACCEPTANCE_OUTPUT_PATH") or None)
    return 0 if report["status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
