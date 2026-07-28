"""Schema-validated planner providers for the bounded reference workflow."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any, Protocol

from pydantic import SecretStr

from src.schemas.planning import (
    ApprovalRequirement,
    ExecutionPlan,
    PermissionScope,
    PlanStep,
    RiskLevel,
)


class PlannerError(RuntimeError):
    """Typed planner failure surfaced to the graph's recovery policy."""


class PlannerProvider(Protocol):
    async def create_plan(self, context: dict[str, Any]) -> tuple[ExecutionPlan, dict[str, Any]]:
        """Return a validated plan plus measured model-usage metadata."""


def _operation_key(thread_id: str, step_id: str) -> str:
    digest = hashlib.sha256(f"{thread_id}:{step_id}".encode()).hexdigest()[:20]
    return f"{thread_id}:{step_id}:{digest}"


@dataclass(frozen=True)
class DeterministicReferencePlanner:
    """Credential-free planner used for CI and the reproducible flagship demo.

    It is intentionally narrow: model-driven planning is only enabled through
    the provider interface below, while the safe reference plan remains stable
    enough for failure and security evaluation.
    """

    def _flagship_plan(self, context: dict[str, Any]) -> ExecutionPlan:
        thread_id = str(context["thread_id"])
        customer_id = str(context["customer_id"])
        transaction_reference = str(context.get("transaction_reference") or "TXN-UNAUTH-4999")
        card_last_four = str(context.get("card_last_four") or "4242")
        delivery_address_id = str(context.get("delivery_address_id") or "verified-address-primary")
        plan_id = f"plan-{hashlib.sha256(thread_id.encode()).hexdigest()[:16]}"
        return ExecutionPlan(
            plan_id=plan_id,
            goal=(
                "Secure the customer after an unauthorized transaction by blocking the card, "
                "opening a dispute, and requesting a replacement card."
            ),
            steps=[
                PlanStep(
                    step_id="retrieve_card",
                    title="Retrieve the selected customer card",
                    tool_name="retrieve_card",
                    arguments={"customer_id": customer_id, "card_last_four": card_last_four},
                    risk_level=RiskLevel.LOW,
                    required_permissions={PermissionScope.CARD_READ},
                    expected_result="Trusted card record belonging to the authenticated customer",
                    operation_key=_operation_key(thread_id, "retrieve_card"),
                ),
                PlanStep(
                    step_id="retrieve_transaction",
                    title="Retrieve the unauthorized transaction",
                    tool_name="retrieve_transaction",
                    arguments={
                        "customer_id": customer_id,
                        "transaction_reference": transaction_reference,
                    },
                    dependencies=["retrieve_card"],
                    risk_level=RiskLevel.LOW,
                    required_permissions={PermissionScope.TRANSACTION_READ},
                    expected_result="Trusted transaction evidence linked to the customer",
                    operation_key=_operation_key(thread_id, "retrieve_transaction"),
                ),
                PlanStep(
                    step_id="block_card",
                    title="Block the compromised card",
                    tool_name="block_card",
                    arguments={
                        "customer_id": customer_id,
                        "card_id": "card-demo-4242",
                        "reason": "Customer reported an unauthorized card transaction",
                    },
                    dependencies=["retrieve_card", "retrieve_transaction"],
                    risk_level=RiskLevel.HIGH,
                    required_permissions={PermissionScope.CARD_BLOCK},
                    approval_requirement=ApprovalRequirement.CUSTOMER_AND_ADMIN,
                    expected_result="The selected card is blocked exactly once",
                    operation_key=_operation_key(thread_id, "block_card"),
                ),
                PlanStep(
                    step_id="create_dispute",
                    title="Open a dispute for the unauthorized transaction",
                    tool_name="create_dispute",
                    arguments={
                        "customer_id": customer_id,
                        "transaction_reference": transaction_reference,
                        "reason": "Customer states this card transaction was unauthorized",
                    },
                    dependencies=["retrieve_transaction", "block_card"],
                    risk_level=RiskLevel.HIGH,
                    required_permissions={PermissionScope.DISPUTE_CREATE},
                    approval_requirement=ApprovalRequirement.CUSTOMER_AND_ADMIN,
                    expected_result="A dispute case is opened exactly once",
                    operation_key=_operation_key(thread_id, "create_dispute"),
                ),
                PlanStep(
                    step_id="request_replacement",
                    title="Request a replacement card",
                    tool_name="request_replacement_card",
                    arguments={
                        "customer_id": customer_id,
                        "card_id": "card-demo-4242",
                        "delivery_address_id": delivery_address_id,
                    },
                    dependencies=["block_card"],
                    risk_level=RiskLevel.HIGH,
                    required_permissions={PermissionScope.CARD_REPLACE},
                    approval_requirement=ApprovalRequirement.CUSTOMER_AND_ADMIN,
                    expected_result="A replacement card request is created exactly once",
                    operation_key=_operation_key(thread_id, "request_replacement"),
                ),
            ],
        )

    async def create_plan(self, context: dict[str, Any]) -> tuple[ExecutionPlan, dict[str, Any]]:
        intent = context.get("intent")
        if intent != "unauthorized_transaction_multi_action":
            raise PlannerError(f"unsupported reference intent: {intent}")
        return self._flagship_plan(context), {
            "provider": "deterministic_reference",
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "estimated_cost_usd": 0.0,
        }


@dataclass(frozen=True)
class OpenAIStructuredPlanner:
    """Optional model planner; construction and credentials remain lazy."""

    model: str = "gpt-4o-mini"
    api_key: str | None = None

    async def create_plan(self, context: dict[str, Any]) -> tuple[ExecutionPlan, dict[str, Any]]:
        if not self.api_key:
            raise PlannerError("OpenAI planner requested without an API key")
        from langchain_core.messages import HumanMessage, SystemMessage
        from langchain_openai import ChatOpenAI

        model = ChatOpenAI(model=self.model, temperature=0, api_key=SecretStr(self.api_key))
        structured = model.with_structured_output(ExecutionPlan, include_raw=True)
        response = await structured.ainvoke(
            [
                SystemMessage(
                    content=(
                        "Create a bounded banking-support execution plan. Use only the tool names "
                        "and permission metadata in the supplied context. Authentication, policy, "
                        "approval, and execution are deterministic controls you cannot override."
                    )
                ),
                HumanMessage(content=str(context)),
            ]
        )
        if response.get("parsing_error"):
            raise PlannerError(f"invalid structured planner output: {response['parsing_error']}")
        plan = ExecutionPlan.model_validate(response["parsed"])
        usage = getattr(response.get("raw"), "usage_metadata", None) or {}
        return plan, {
            "provider": "openai",
            "prompt_tokens": int(usage.get("input_tokens", 0)),
            "completion_tokens": int(usage.get("output_tokens", 0)),
            "estimated_cost_usd": 0.0,
        }
