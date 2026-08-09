"""Focused regressions for the reportable standard-scan findings."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from pydantic import ValidationError

from src.agents.action_executor import action_executor_node
from src.agents.customer_consent import customer_consent_node
from src.schemas.approval import ApprovalDecision
from src.security.principal import Principal, Role
from src.services import approval_service
from src.services.audit_service import AuditPersistenceError, log_audit_event
from src.tools.card_tools import get_customer_cards_tool_for


def runtime_config(*, role: str, assurance: str = "aal2") -> dict:
    user = {
        "identity": "customer-subject" if role == "customer" else "reviewer-subject",
        "tenant_id": "bank-a",
        "roles": [role],
        "assurance": assurance,
        "authenticated_at": datetime.now(UTC).isoformat(),
    }
    if role == "customer":
        user["customer_id"] = "customer-demo"
    return {"configurable": {"langgraph_auth_user": user}}


def reviewer_principal() -> Principal:
    now = datetime.now(UTC)
    return Principal(
        subject="reviewer-subject",
        tenant_id="bank-a",
        roles=frozenset({Role.FRAUD_ANALYST}),
        assurance="aal2",
        token_id="reviewer-token",
        session_id="reviewer-session",
        issued_at=now,
        expires_at=now + timedelta(minutes=5),
        authenticated_at=now,
    )


def test_audit_persistence_failure_is_not_swallowed(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail_session(_engine):
        raise RuntimeError("database unavailable")

    monkeypatch.setattr("src.services.audit_service.Session", fail_session)
    with pytest.raises(AuditPersistenceError):
        log_audit_event("thread", "system", "actor", "sensitive_event", {}, "bank-a")


@pytest.mark.asyncio
async def test_sensitive_action_stops_before_effect_when_audit_is_unavailable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail_audit(**_kwargs):
        raise AuditPersistenceError("audit unavailable")

    create_ticket = AsyncMock()
    monkeypatch.setattr("src.agents.action_executor.log_audit_event", fail_audit)
    monkeypatch.setattr("src.agents.action_executor.create_support_ticket", create_ticket)
    with pytest.raises(AuditPersistenceError):
        await action_executor_node(
            {
                "thread_id": "thread-1",
                "tenant_id": "bank-a",
                "customer_id": "customer-demo",
                "proposed_action": {
                    "action_type": "CREATE_DISPUTE",
                    "payload": {"dispute_details": "unauthorized"},
                },
            }
        )
    create_ticket.assert_not_called()


def test_card_lookup_is_closed_over_authenticated_customer() -> None:
    tool = get_customer_cards_tool_for("customer-demo")
    assert "customer_id" not in tool.args
    result = tool.invoke({})
    assert all(card["card_id"].startswith("card-customer") for card in result["cards"])


@pytest.mark.asyncio
async def test_customer_consent_rejects_workforce_resume(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "src.agents.customer_consent.interrupt",
        lambda _payload: {"decisions": [{"type": "approve"}]},
    )
    monkeypatch.setattr("src.agents.customer_consent.log_audit_event", lambda **_kwargs: None)
    state = {
        "thread_id": "thread-1",
        "tenant_id": "bank-a",
        "customer_id": "customer-demo",
        "proposed_action": {
            "action_type": "BLOCK_CARD",
            "summary": "Block card",
            "payload": {"card_id": "card-1"},
        },
    }
    with pytest.raises(PermissionError):
        await customer_consent_node(state, runtime_config(role="fraud_analyst"))

    result = await customer_consent_node(state, runtime_config(role="customer"))
    assert result["active_agent"] == "compliance"


@pytest.mark.asyncio
async def test_missing_pending_approval_never_resumes_graph(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class EmptySession:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def exec(self, _statement):
            return SimpleNamespace(first=lambda: None)

    monkeypatch.setattr(approval_service, "Session", lambda _engine: EmptySession())
    resume = AsyncMock()
    monkeypatch.setattr(approval_service.lg_client, "resume_thread", resume)
    decision = ApprovalDecision(
        approved=True,
        reviewer_comment="Verified request",
        reason_code="customer_request_verified",
    )
    result = await approval_service.submit_approval_decision(
        "unbound-thread",
        decision,  # type: ignore[arg-type]
        reviewer_principal(),
    )
    assert result["http_status"] == 404
    resume.assert_not_awaited()


@pytest.mark.asyncio
async def test_bound_pending_approval_resumes_and_records_reviewer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pending = SimpleNamespace(
        id="approval-1",
        status="pending",
        reviewer=None,
        reviewer_comment=None,
        reviewed_at=None,
    )

    class PendingSession:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def exec(self, _statement):
            return SimpleNamespace(first=lambda: pending)

        def add(self, _record):
            return None

        def commit(self):
            return None

    monkeypatch.setattr(approval_service, "Session", lambda _engine: PendingSession())
    resume = AsyncMock(return_value={"run_id": "run-1"})
    monkeypatch.setattr(approval_service.lg_client, "resume_thread", resume)
    decision = SimpleNamespace(
        approved=True,
        modified_action=None,
        reviewer_comment="reviewed",
        reason_code=SimpleNamespace(value="customer_request_verified"),
        escalation_queue=None,
        model_dump=lambda: {
            "approved": True,
            "modified_action": None,
            "reviewer_comment": "reviewed",
            "reason_code": "customer_request_verified",
            "escalation_queue": None,
        },
    )
    pending.requested_by = "system:compliance_agent"
    pending.assigned_reviewer = "reviewer-subject"
    pending.reason_code = ""
    pending.escalation_queue = ""
    result = await approval_service.submit_approval_decision(
        "thread-1",
        decision,  # type: ignore[arg-type]
        reviewer_principal(),
    )
    assert result["status"] == "success"
    assert pending.status == "approved"
    assert pending.reviewer == "reviewer-subject"
    resume.assert_awaited_once()


@pytest.mark.asyncio
async def test_approval_claim_enforces_exclusive_owner_and_maker_checker(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pending = SimpleNamespace(
        id="approval-1",
        thread_id="thread-1",
        queue_name="fraud_review",
        requested_by="system:compliance_agent",
        assigned_reviewer="",
        claimed_at=None,
    )

    class PendingSession:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def exec(self, _statement):
            return SimpleNamespace(first=lambda: pending)

        def add(self, _record):
            return None

        def commit(self):
            return None

    monkeypatch.setattr(approval_service, "Session", lambda _engine: PendingSession())
    result = await approval_service.claim_pending_approval("thread-1", reviewer_principal())
    assert result["status"] == "success"
    assert pending.assigned_reviewer == "reviewer-subject"
    assert pending.claimed_at is not None

    pending.assigned_reviewer = "other-reviewer"
    conflict = await approval_service.claim_pending_approval("thread-1", reviewer_principal())
    assert conflict["http_status"] == 409

    pending.assigned_reviewer = ""
    pending.requested_by = "reviewer-subject"
    maker_conflict = await approval_service.claim_pending_approval("thread-1", reviewer_principal())
    assert maker_conflict["http_status"] == 409


def test_approval_reason_codes_and_escalation_handoff_are_fail_closed() -> None:
    valid = ApprovalDecision(
        approved=False,
        reviewer_comment="Needs specialist review",
        reason_code="specialist_review_required",
        escalation_queue="security",
    )
    assert valid.escalation_queue == "security"

    with pytest.raises(ValidationError):
        ApprovalDecision(
            approved=True,
            reviewer_comment="Reviewed",
            reason_code="fraud_risk_confirmed",
        )
    with pytest.raises(ValidationError):
        ApprovalDecision(
            approved=False,
            reviewer_comment="Needs specialist review",
            reason_code="specialist_review_required",
        )


@pytest.mark.asyncio
async def test_modified_approval_rejects_restricted_data_before_resume(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    resume = AsyncMock()
    monkeypatch.setattr(approval_service.lg_client, "resume_thread", resume)
    decision = ApprovalDecision(
        approved=True,
        reviewer_comment="Verified request",
        reason_code="customer_request_verified",
        modified_action={"cvv": "123"},
    )
    result = await approval_service.submit_approval_decision(
        "thread-1", decision, reviewer_principal()
    )
    assert result["http_status"] == 422
    resume.assert_not_awaited()
