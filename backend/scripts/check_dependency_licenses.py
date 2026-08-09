"""Fail CI when installed dependencies have unknown or prohibited licenses."""

from __future__ import annotations

import argparse
import json
import re
from importlib.metadata import PackageMetadata, distributions
from pathlib import Path

PROHIBITED = re.compile(r"\b(AGPL|SSPL|BUSL|BUSINESS SOURCE|COMMONS CLAUSE)\b", re.IGNORECASE)
GPL = re.compile(r"\bGPL(?:V?\d|[-+])", re.IGNORECASE)
PERMISSIVE_MARKERS = {
    "0BSD",
    "Apache",
    "BSD",
    "CC0-1.0",
    "ISC",
    "MIT",
    "MPL-2.0",
    "Mozilla Public License",
    "PSF",
    "Python Software Foundation",
}
REVIEWED_PACKAGE_EXCEPTIONS = {
    "langgraph-api": {"Elastic-2.0"},
    "langgraph-runtime-inmem": {"Elastic-2.0"},
    "psycopg": {"LGPL-3.0-only"},
    "psycopg-binary": {"LGPL-3.0-only"},
    "psycopg-pool": {"LGPL-3.0-only"},
}
REVIEWED_NPM_EXCEPTIONS = {
    "format": "MIT",  # Package metadata omits it; upstream repository includes an MIT license.
}


def _metadata_licenses(metadata: PackageMetadata) -> set[str]:
    values = {
        str(metadata.get("License-Expression") or "").strip(),
        str(metadata.get("License") or "").strip(),
    }
    values.update(
        value.removeprefix("License :: OSI Approved :: ").strip()
        for value in metadata.get_all("Classifier", [])
        if value.startswith("License ::")
    )
    return {value for value in values if value}


def _has_reviewed_license(name: str, licenses: set[str]) -> bool:
    joined = " | ".join(licenses)
    if PROHIBITED.search(joined):
        return False
    if GPL.search(joined) and "MIT" not in joined and "LGPL" not in joined:
        return False
    if any(marker.lower() in joined.lower() for marker in PERMISSIVE_MARKERS):
        return True
    if name in REVIEWED_PACKAGE_EXCEPTIONS:
        return any(
            accepted.lower() in joined.lower() for accepted in REVIEWED_PACKAGE_EXCEPTIONS[name]
        )
    return "permission is hereby granted" in joined.lower()


def check_python_environment() -> list[str]:
    failures: list[str] = []
    for distribution in distributions():
        name = str(distribution.metadata.get("Name") or "").lower()
        if not name or name == "banking-support-chatbot":
            continue
        licenses = _metadata_licenses(distribution.metadata)
        if not licenses:
            failures.append(f"python:{name}: missing license metadata")
        elif not _has_reviewed_license(name, licenses):
            failures.append(f"python:{name}: unapproved license metadata {sorted(licenses)!r}")
    return failures


def check_package_lock(path: Path) -> list[str]:
    document = json.loads(path.read_text(encoding="utf-8"))
    failures: list[str] = []
    for package_path, package in document.get("packages", {}).items():
        if not package_path:
            continue
        name = package_path.rsplit("node_modules/", maxsplit=1)[-1]
        license_value = str(package.get("license") or REVIEWED_NPM_EXCEPTIONS.get(name, ""))
        if not license_value:
            failures.append(f"npm:{name}: missing license metadata in {path}")
            continue
        if PROHIBITED.search(license_value) or (
            GPL.search(license_value) and "LGPL" not in license_value
        ):
            failures.append(f"npm:{name}: prohibited license {license_value!r} in {path}")
    return failures


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("package_locks", nargs="*", type=Path)
    args = parser.parse_args()
    failures = check_python_environment()
    for package_lock in args.package_locks:
        failures.extend(check_package_lock(package_lock))
    if failures:
        print("Dependency license review failed:")
        for failure in sorted(failures):
            print(f"- {failure}")
        return 1
    print("dependency-license-review=pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
