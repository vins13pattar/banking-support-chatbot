"""Deterministic restricted-data validation and redaction."""

from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from typing import Any

from fastapi import HTTPException, status

REDACTED = "[REDACTED]"
_KEY_NORMALIZER = re.compile(r"[^a-z0-9]")
_PROHIBITED_KEYS = {
    "accesstoken",
    "apikey",
    "approvaltoken",
    "authorization",
    "cardnumber",
    "clientsecret",
    "cookie",
    "cvc",
    "cvv",
    "fullcardnumber",
    "onetimepassword",
    "otp",
    "pan",
    "passcode",
    "password",
    "pin",
    "primaryaccountnumber",
    "privatekey",
    "refreshtoken",
    "securitycode",
}
_POSSIBLE_PAN = re.compile(r"(?<!\d)\d(?:[ -]?\d){12,18}(?!\d)")
_JWT = re.compile(r"(?<![A-Za-z0-9_-])eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}")
_BEARER = re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]{12,}")
_EMAIL = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.IGNORECASE)
_PHONE = re.compile(r"(?<!\d)\+?\d(?:[ .()-]?\d){9,14}(?!\d)")


class RestrictedDataError(ValueError):
    """A payload contains data that must never enter graph or operational storage."""


def _normalized_key(value: object) -> str:
    return _KEY_NORMALIZER.sub("", str(value).lower())


def _luhn_valid(value: str) -> bool:
    digits = [int(character) for character in value if character.isdigit()]
    if not 13 <= len(digits) <= 19 or len(set(digits)) == 1:
        return False
    checksum = 0
    parity = len(digits) % 2
    for index, digit in enumerate(digits):
        if index % 2 == parity:
            digit *= 2
            if digit > 9:
                digit -= 9
        checksum += digit
    return checksum % 10 == 0


def _contains_pan(value: str) -> bool:
    return any(_luhn_valid(match.group(0)) for match in _POSSIBLE_PAN.finditer(value))


def assert_storage_safe(value: Any, *, path: str = "payload") -> None:
    """Reject restricted keys, credentials, and valid full card numbers recursively."""

    if isinstance(value, Mapping):
        for key, item in value.items():
            item_path = f"{path}.{key}"
            if _normalized_key(key) in _PROHIBITED_KEYS:
                raise RestrictedDataError(f"restricted field at {item_path}")
            assert_storage_safe(item, path=item_path)
        return
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        for index, item in enumerate(value):
            assert_storage_safe(item, path=f"{path}[{index}]")
        return
    if isinstance(value, str):
        if _contains_pan(value):
            raise RestrictedDataError(f"full payment card number at {path}")
        if _JWT.search(value) or _BEARER.search(value):
            raise RestrictedDataError(f"credential-like value at {path}")


def redact_text(value: str, *, personal_data: bool = True) -> str:
    """Redact restricted values and optionally direct personal contact data."""

    value = _BEARER.sub("Bearer [REDACTED]", value)
    value = _JWT.sub("[REDACTED_TOKEN]", value)
    value = _POSSIBLE_PAN.sub(
        lambda match: (
            f"[REDACTED_PAN_LAST4:{''.join(filter(str.isdigit, match.group(0)))[-4:]}]"
            if _luhn_valid(match.group(0))
            else match.group(0)
        ),
        value,
    )
    if personal_data:
        value = _EMAIL.sub("[REDACTED_EMAIL]", value)
        value = _PHONE.sub("[REDACTED_PHONE]", value)
    return value


def redact_sensitive_data(value: Any) -> Any:
    """Return a JSON-compatible recursively redacted value for logs and storage."""

    if isinstance(value, Mapping):
        return {
            str(key): (
                REDACTED
                if _normalized_key(key) in _PROHIBITED_KEYS
                else redact_sensitive_data(item)
            )
            for key, item in value.items()
        }
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return [redact_sensitive_data(item) for item in value]
    if isinstance(value, str):
        return redact_text(value)
    return value


def enforce_graph_body_policy(body: bytes, content_type: str | None) -> bytes:
    """Reject restricted data before an Agent Server request can be checkpointed."""

    if not body:
        return body
    if not content_type or "application/json" not in content_type.lower():
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Graph requests with a body must use application/json",
        )
    try:
        payload = json.loads(body)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid JSON body"
        ) from exc
    try:
        assert_storage_safe(payload)
    except RestrictedDataError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Restricted financial or authentication data is not accepted",
        ) from exc
    return body
