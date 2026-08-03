"""Restricted-data boundary tests."""

from __future__ import annotations

import json

import pytest
from fastapi import HTTPException

from src.security.data_protection import (
    RestrictedDataError,
    assert_storage_safe,
    enforce_graph_body_policy,
    redact_sensitive_data,
    redact_text,
)


def test_graph_body_rejects_full_pan_and_authentication_fields() -> None:
    for payload in (
        {"input": {"messages": [{"content": "My card is 4111 1111 1111 1111"}]}},
        {"input": {"otp": "123456"}},
        {"config": {"access_token": "secret"}},
    ):
        with pytest.raises(HTTPException) as exc:
            enforce_graph_body_policy(json.dumps(payload).encode(), "application/json")
        assert exc.value.status_code == 422


def test_graph_body_allows_masked_identifiers_and_ordinary_support_text() -> None:
    body = json.dumps(
        {"input": {"messages": [{"content": "Please block card ending 1111"}]}}
    ).encode()
    assert enforce_graph_body_policy(body, "application/json; charset=utf-8") == body


def test_storage_policy_rejects_nested_restricted_keys() -> None:
    with pytest.raises(RestrictedDataError, match="proposed_payload.payment.cvv"):
        assert_storage_safe(
            {"payment": {"cvv": "123"}},
            path="proposed_payload",
        )


def test_redaction_masks_restricted_and_personal_data_recursively() -> None:
    redacted = redact_sensitive_data(
        {
            "authorization": "Bearer secret-token-value",
            "note": "Email me at user@example.com about 4111-1111-1111-1111",
            "nested": [{"otp": "654321"}],
        }
    )
    assert redacted["authorization"] == "[REDACTED]"
    assert redacted["nested"][0]["otp"] == "[REDACTED]"
    assert "user@example.com" not in redacted["note"]
    assert "4111-1111-1111-1111" not in redacted["note"]
    assert "LAST4:1111" in redacted["note"]


def test_ticket_text_redacts_contact_and_pan_but_keeps_case_context() -> None:
    value = redact_text("Call +91 98765 43210 about card 4111111111111111 after 5pm")
    assert value == ("Call [REDACTED_PHONE] about card [REDACTED_PAN_LAST4:1111] after 5pm")
