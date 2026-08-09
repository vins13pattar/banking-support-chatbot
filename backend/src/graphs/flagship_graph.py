"""Bounded planner-executor LangGraph for the flagship fraud scenario."""

from __future__ import annotations

import operator
from collections.abc import Awaitable, Callable
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from inspect import signature
from pathlib import Path
from time import perf_counter
from typing import Annotated, Any, Literal

from langchain_core.runnables import RunnableConfig
from langgraph.config import get_config
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt
from pydantic import ValidationError
from typing_extensions import TypedDict

from src.config import settings
from src.schemas.planning import (
    ApprovalDecisionV2,
    ApprovalRequirement,
    ExecutionBudgets,
    ExecutionPlan,
    PermissionScope,
    PlanStep,
    StepStatus,
    TerminationReason,
)
from src.schemas.tooling import ToolExecutionResult, ToolFailureCategory
from src.security.approval_scope import (
    ApprovalScopeError,
    ApprovalScopeExpiredError,
    new_approval_scope,
    verify_approval_scope,
)
from src.security.runtime_identity import approval_actor, customer_identity_update
from src.services.operation_ledger import SqliteOperationLedger
from src.services.planner import DeterministicReferencePlanner, PlannerError, PlannerProvider
from src.tools.governed_registry import (
    DeterministicFailureInjector,
    GovernedToolRegistry,
    ToolPolicyError,
)


class FlagshipState(TypedDict, total=False):
    request: str
    thread_id: str
    customer_id: str | None
    tenant_id: str
    customer_subject: str
    customer_verified: bool
    transaction_reference: str
    card_last_four: str
    delivery_address_id: str
    intent: str
    risk_level: str
    plan: dict[str, Any] | None
    plan_valid: bool
    current_step_id: str | None
    granted_permissions: list[str]
    approvals: dict[str, list[str]]
    approval_records: Annotated[list[dict[str, Any]], operator.add]
    step_results: dict[str, dict[str, Any]]
    raw_tool_result: dict[str, Any] | None
    agent_steps: int
    replan_count: int
    started_at: str
    token_usage: int
    estimated_cost_usd: float
    planner_usage: dict[str, Any]
    next_node: str
    termination_reason: str | None
    escalation_reason: str | None
    final_outcome: dict[str, Any] | None
    audit_events: Annotated[list[dict[str, Any]], operator.add]
    observability_events: Annotated[list[dict[str, Any]], operator.add]


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _event(
    *,
    clock: Callable[[], datetime],
    state: FlagshipState,
    node: str,
    event_type: str,
    details: dict[str, Any] | None = None,
    failure_category: str | None = None,
) -> dict[str, Any]:
    return {
        "timestamp": clock().isoformat(),
        "thread_id": state.get("thread_id"),
        "node": node,
        "event_type": event_type,
        "step_id": state.get("current_step_id"),
        "failure_category": failure_category,
        "details": details or {},
    }


def _replace_step(plan: ExecutionPlan, replacement: PlanStep) -> ExecutionPlan:
    payload = plan.model_dump(mode="python")
    payload["steps"] = [
        replacement.model_dump(mode="python")
        if step.step_id == replacement.step_id
        else step.model_dump(mode="python")
        for step in plan.steps
    ]
    return ExecutionPlan.model_validate(payload)


def _step(plan: ExecutionPlan, step_id: str | None) -> PlanStep:
    for candidate in plan.steps:
        if candidate.step_id == step_id:
            return candidate
    raise ValueError(f"unknown current step: {step_id}")


def _required_roles(requirement: ApprovalRequirement) -> set[str]:
    return {
        ApprovalRequirement.NONE: set(),
        ApprovalRequirement.CUSTOMER: {"customer"},
        ApprovalRequirement.ADMIN: {"admin"},
        ApprovalRequirement.CUSTOMER_AND_ADMIN: {"customer", "admin"},
    }[requirement]


def build_flagship_graph(
    *,
    registry: GovernedToolRegistry,
    planner: PlannerProvider | None = None,
    checkpointer: Any | None = None,
    budgets: ExecutionBudgets | None = None,
    clock: Callable[[], datetime] = _utc_now,
    approval_signing_secret: str | None = None,
):
    """Build an explicit bounded graph with injected providers for deterministic tests."""

    planner = planner or DeterministicReferencePlanner()
    budgets = budgets or ExecutionBudgets()
    scope_secret = (
        approval_signing_secret
        if approval_signing_secret is not None
        else settings.flagship_approval_signing_secret.get_secret_value()
    )

    async def intent_analysis(state: FlagshipState) -> dict[str, Any]:
        request = state.get("request", "").lower()
        is_flagship = (
            "block" in request
            and "dispute" in request
            and ("replacement" in request or "replace" in request)
        )
        intent = "unauthorized_transaction_multi_action" if is_flagship else "unsupported"
        event = _event(
            clock=clock,
            state=state,
            node="intent_analysis",
            event_type="intent_classified",
            details={"intent": intent, "rule_based": True},
        )
        return {
            "intent": intent,
            "agent_steps": 1,
            "started_at": state.get("started_at") or clock().isoformat(),
            "approvals": state.get("approvals") or {"customer": [], "admin": []},
            "approval_records": [],
            "step_results": state.get("step_results") or {},
            "audit_events": [event],
            "observability_events": [event],
            "termination_reason": None,
            "escalation_reason": None,
        }

    async def authentication_gate(
        state: FlagshipState,
        config: RunnableConfig | None = None,
    ) -> dict[str, Any]:
        identity = customer_identity_update(config)
        customer_id = identity.get("customer_id", state.get("customer_id"))
        customer_verified = identity.get("customer_verified", state.get("customer_verified", False))
        authenticated = bool(customer_verified and customer_id)
        event = _event(
            clock=clock,
            state=state,
            node="authentication_gate",
            event_type="authentication_checked",
            details={"authenticated": authenticated},
        )
        if not authenticated:
            return {
                **identity,
                "termination_reason": TerminationReason.AUTHENTICATION_REQUIRED.value,
                "escalation_reason": "Protected banking actions require deterministic authentication.",
                "audit_events": [event],
                "observability_events": [event],
            }
        return {
            **identity,
            "audit_events": [event],
            "observability_events": [event],
        }

    def route_after_authentication(
        state: FlagshipState,
    ) -> Literal["risk_classification", "complete"]:
        return "risk_classification" if not state.get("termination_reason") else "complete"

    async def risk_classification(state: FlagshipState) -> dict[str, Any]:
        risk = (
            "high" if state.get("intent") == "unauthorized_transaction_multi_action" else "critical"
        )
        event = _event(
            clock=clock,
            state=state,
            node="risk_classification",
            event_type="risk_classified",
            details={"risk_level": risk, "deterministic_policy": True},
        )
        return {"risk_level": risk, "audit_events": [event], "observability_events": [event]}

    async def create_plan(state: FlagshipState) -> dict[str, Any]:
        context = {
            "thread_id": state.get("thread_id"),
            "customer_id": state.get("customer_id"),
            "customer_verified": state.get("customer_verified"),
            "intent": state.get("intent"),
            "risk_level": state.get("risk_level"),
            "transaction_reference": state.get("transaction_reference"),
            "card_last_four": state.get("card_last_four"),
            "delivery_address_id": state.get("delivery_address_id"),
            "allowed_tools": [
                descriptor.model_dump(mode="json") for descriptor in registry.descriptors()
            ],
        }
        planner_started = perf_counter()
        try:
            plan, usage = await planner.create_plan(context)
        except (PlannerError, ValidationError, TimeoutError) as exc:
            planner_latency_ms = (perf_counter() - planner_started) * 1000
            event = _event(
                clock=clock,
                state=state,
                node="create_plan",
                event_type="planner_failure",
                failure_category=type(exc).__name__,
                details={"reason": str(exc), "model_latency_ms": planner_latency_ms},
            )
            return {
                "termination_reason": TerminationReason.HUMAN_ESCALATION.value,
                "escalation_reason": f"Planner could not produce a valid bounded plan: {exc}",
                "audit_events": [event],
                "observability_events": [event],
            }
        usage = {**usage, "model_latency_ms": (perf_counter() - planner_started) * 1000}
        tokens = int(usage.get("prompt_tokens", 0)) + int(usage.get("completion_tokens", 0))
        cost = float(usage.get("estimated_cost_usd", 0))
        event = _event(
            clock=clock,
            state=state,
            node="create_plan",
            event_type="plan_created",
            details={
                "plan_id": plan.plan_id,
                "revision": plan.revision,
                "step_count": len(plan.steps),
                "usage": usage,
            },
        )
        return {
            "plan": plan.model_dump(mode="json"),
            "planner_usage": usage,
            "token_usage": tokens,
            "estimated_cost_usd": cost,
            "audit_events": [event],
            "observability_events": [event],
        }

    async def validate_plan(state: FlagshipState) -> dict[str, Any]:
        if state.get("termination_reason"):
            return {}
        try:
            plan = ExecutionPlan.model_validate(state.get("plan"))
            for step in plan.steps:
                if not step.tool_name:
                    continue
                descriptor = registry.get_descriptor(step.tool_name)
                if descriptor.permission_scope not in step.required_permissions:
                    raise ToolPolicyError(
                        f"{step.step_id} omits permission {descriptor.permission_scope.value}"
                    )
                if descriptor.risk_classification != step.risk_level:
                    raise ToolPolicyError(f"{step.step_id} changes registry risk metadata")
                if descriptor.approval_requirement != step.approval_requirement:
                    raise ToolPolicyError(f"{step.step_id} changes registry approval metadata")
        except (ValidationError, ToolPolicyError, ValueError) as exc:
            event = _event(
                clock=clock,
                state=state,
                node="validate_plan",
                event_type="plan_rejected",
                failure_category=ToolFailureCategory.POLICY_DENIED.value,
                details={"reason": str(exc)},
            )
            return {
                "plan_valid": False,
                "termination_reason": TerminationReason.POLICY_DENIED.value,
                "escalation_reason": str(exc),
                "audit_events": [event],
                "observability_events": [event],
            }
        event = _event(
            clock=clock,
            state=state,
            node="validate_plan",
            event_type="plan_validated",
            details={"plan_id": plan.plan_id, "schema_version": plan.schema_version},
        )
        return {
            "plan_valid": True,
            "granted_permissions": [
                permission.value
                for permission in {
                    PermissionScope.CARD_READ,
                    PermissionScope.TRANSACTION_READ,
                    PermissionScope.CARD_BLOCK,
                    PermissionScope.DISPUTE_CREATE,
                    PermissionScope.CARD_REPLACE,
                }
            ],
            "audit_events": [event],
            "observability_events": [event],
        }

    def route_after_plan_validation(
        state: FlagshipState,
    ) -> Literal["select_next_step", "complete"]:
        return "select_next_step" if state.get("plan_valid") else "complete"

    async def select_next_step(state: FlagshipState) -> dict[str, Any]:
        if state.get("termination_reason"):
            return {"next_node": "complete"}
        agent_steps = int(state.get("agent_steps", 0)) + 1
        started_at = datetime.fromisoformat(state["started_at"])
        elapsed = (clock() - started_at).total_seconds()
        termination: TerminationReason | None = None
        if agent_steps > budgets.max_agent_steps:
            termination = TerminationReason.MAX_STEPS_EXCEEDED
        elif elapsed > budgets.wall_clock_seconds:
            termination = TerminationReason.TIME_BUDGET_EXCEEDED
        elif int(state.get("token_usage", 0)) > budgets.token_budget:
            termination = TerminationReason.TOKEN_BUDGET_EXCEEDED
        elif float(state.get("estimated_cost_usd", 0)) > budgets.cost_budget_usd:
            termination = TerminationReason.COST_BUDGET_EXCEEDED
        if termination:
            event = _event(
                clock=clock,
                state=state,
                node="select_next_step",
                event_type="budget_terminated",
                failure_category=termination.value,
                details={"agent_steps": agent_steps, "elapsed_seconds": elapsed},
            )
            return {
                "agent_steps": agent_steps,
                "termination_reason": termination.value,
                "escalation_reason": "The bounded workflow exhausted its configured budget.",
                "next_node": "complete",
                "audit_events": [event],
                "observability_events": [event],
            }

        plan = ExecutionPlan.model_validate(state["plan"])
        completed = {step.step_id for step in plan.steps if step.status == StepStatus.COMPLETED}
        candidate = next(
            (
                step
                for step in plan.steps
                if step.status in {StepStatus.PENDING, StepStatus.RETRY_PENDING}
                and set(step.dependencies).issubset(completed)
            ),
            None,
        )
        if candidate is None:
            all_completed = all(step.status == StepStatus.COMPLETED for step in plan.steps)
            reason = (
                TerminationReason.COMPLETED if all_completed else TerminationReason.HUMAN_ESCALATION
            )
            event = _event(
                clock=clock,
                state=state,
                node="select_next_step",
                event_type="workflow_terminated",
                details={"termination_reason": reason.value},
            )
            return {
                "agent_steps": agent_steps,
                "termination_reason": reason.value,
                "escalation_reason": None if all_completed else "No dependency-safe step remained.",
                "current_step_id": None,
                "next_node": "complete",
                "audit_events": [event],
                "observability_events": [event],
            }
        event = _event(
            clock=clock,
            state={**state, "current_step_id": candidate.step_id},
            node="select_next_step",
            event_type="step_selected",
            details={"tool_name": candidate.tool_name, "retry_count": candidate.retry_count},
        )
        return {
            "agent_steps": agent_steps,
            "current_step_id": candidate.step_id,
            "next_node": "tool_policy_check",
            "audit_events": [event],
            "observability_events": [event],
        }

    def route_after_selection(state: FlagshipState) -> Literal["tool_policy_check", "complete"]:
        return "tool_policy_check" if state.get("next_node") == "tool_policy_check" else "complete"

    async def tool_policy_check(state: FlagshipState) -> dict[str, Any]:
        plan = ExecutionPlan.model_validate(state["plan"])
        step = _step(plan, state.get("current_step_id"))
        approvals = {
            role: set(step_ids) for role, step_ids in (state.get("approvals") or {}).items()
        }
        try:
            descriptor = registry.validate_step_policy(
                plan=plan,
                step=step,
                customer_verified=bool(state.get("customer_verified")),
                customer_id=state.get("customer_id"),
                granted_permissions={
                    PermissionScope(value) for value in state.get("granted_permissions", [])
                },
                approvals=approvals,
                require_approvals=False,
            )
        except ToolPolicyError as exc:
            event = _event(
                clock=clock,
                state=state,
                node="tool_policy_check",
                event_type="tool_policy_denied",
                failure_category=ToolFailureCategory.POLICY_DENIED.value,
                details={"reason": str(exc), "tool_name": step.tool_name},
            )
            return {
                "termination_reason": TerminationReason.POLICY_DENIED.value,
                "escalation_reason": str(exc),
                "next_node": "complete",
                "audit_events": [event],
                "observability_events": [event],
            }
        missing_roles = _required_roles(descriptor.approval_requirement) - {
            role for role, step_ids in approvals.items() if step.step_id in step_ids
        }
        next_node = "approval_gate" if missing_roles else "execute_step"
        event = _event(
            clock=clock,
            state=state,
            node="tool_policy_check",
            event_type="tool_policy_allowed",
            details={
                "tool_name": descriptor.name,
                "tool_version": descriptor.version,
                "missing_approval_roles": sorted(missing_roles),
            },
        )
        return {
            "next_node": next_node,
            "audit_events": [event],
            "observability_events": [event],
        }

    def route_after_policy(
        state: FlagshipState,
    ) -> Literal["approval_gate", "execute_step", "complete"]:
        if state.get("termination_reason"):
            return "complete"
        return "approval_gate" if state.get("next_node") == "approval_gate" else "execute_step"

    async def approval_gate(
        state: FlagshipState,
        config: RunnableConfig | None = None,
    ) -> dict[str, Any]:
        plan = ExecutionPlan.model_validate(state["plan"])
        current = _step(plan, state.get("current_step_id"))
        approvals = {
            role: set(step_ids) for role, step_ids in (state.get("approvals") or {}).items()
        }
        current_missing = _required_roles(current.approval_requirement) - {
            role for role, step_ids in approvals.items() if current.step_id in step_ids
        }
        if not current_missing:
            return {"next_node": "tool_policy_check"}
        role = "customer" if "customer" in current_missing else "admin"
        eligible_steps = [
            step
            for step in plan.steps
            if role in _required_roles(step.approval_requirement)
            and step.status in {StepStatus.PENDING, StepStatus.RETRY_PENDING}
        ]
        issued_at = clock()
        expires_at = issued_at + timedelta(minutes=15)
        eligible_ids = {step.step_id for step in eligible_steps}
        try:
            approval_token = new_approval_scope(
                plan_id=plan.plan_id,
                plan_revision=plan.revision,
                thread_id=str(state.get("thread_id", "")),
                tenant_id=str(state.get("tenant_id", "")),
                customer_id=str(state.get("customer_id", "")),
                actor_role=role,
                eligible_step_ids=eligible_ids,
                issued_at=issued_at,
                expires_at=expires_at,
                secret=scope_secret,
            )
        except ApprovalScopeError as exc:
            event = _event(
                clock=clock,
                state=state,
                node="approval_gate",
                event_type="approval_unavailable",
                failure_category="approval_signing_unavailable",
                details={"reason": str(exc)},
            )
            return {
                "termination_reason": TerminationReason.HUMAN_ESCALATION.value,
                "escalation_reason": "Approval security is unavailable.",
                "next_node": "complete",
                "audit_events": [event],
                "observability_events": [event],
            }
        approval_payload = {
            "type": "plan_approval",
            "actor_role": role,
            "plan_id": plan.plan_id,
            "plan_revision": plan.revision,
            "thread_id": state.get("thread_id"),
            "goal": plan.goal,
            "risk_level": state.get("risk_level"),
            "expires_at": expires_at.isoformat(),
            "approval_token": approval_token,
            "steps": [
                {
                    "step_id": step.step_id,
                    "title": step.title,
                    "tool_name": step.tool_name,
                    "risk_level": step.risk_level.value,
                    "required_permissions": sorted(p.value for p in step.required_permissions),
                    "exact_side_effect": deepcopy(step.arguments),
                    "expected_result": step.expected_result,
                }
                for step in eligible_steps
            ],
        }
        decision_raw = interrupt(approval_payload)
        try:
            decision = ApprovalDecisionV2.model_validate(decision_raw)
        except ValidationError as exc:
            event = _event(
                clock=clock,
                state=state,
                node="approval_gate",
                event_type="approval_invalid",
                failure_category="invalid_approval",
                details={"reason": str(exc)},
            )
            return {
                "termination_reason": TerminationReason.HUMAN_ESCALATION.value,
                "escalation_reason": "Human decision failed schema validation.",
                "next_node": "complete",
                "audit_events": [event],
                "observability_events": [event],
            }
        actor = approval_actor(
            config,
            expected_role=role,
            tenant_id=str(state.get("tenant_id", "")),
            customer_id=state.get("customer_id"),
        )
        if actor is None:
            event = _event(
                clock=clock,
                state=state,
                node="approval_gate",
                event_type="approval_actor_denied",
                failure_category=TerminationReason.POLICY_DENIED.value,
            )
            return {
                "termination_reason": TerminationReason.POLICY_DENIED.value,
                "escalation_reason": "Authenticated actor is not eligible for this approval.",
                "next_node": "complete",
                "audit_events": [event],
                "observability_events": [event],
            }
        actor_id, actor_role = actor
        scope_error: TerminationReason | None
        try:
            signed_scope = verify_approval_scope(
                decision.approval_token,
                secret=scope_secret,
                now=clock(),
            )
        except ApprovalScopeExpiredError:
            signed_scope = None
            scope_error = TerminationReason.APPROVAL_EXPIRED
        except ApprovalScopeError:
            signed_scope = None
            scope_error = TerminationReason.POLICY_DENIED
        else:
            scope_error = None
        invalid_scope = decision.approved_step_ids - eligible_ids
        wrong_plan = (
            signed_scope is None
            or signed_scope.plan_id != plan.plan_id
            or signed_scope.plan_revision != plan.revision
            or signed_scope.thread_id != state.get("thread_id")
            or signed_scope.tenant_id != state.get("tenant_id")
            or signed_scope.customer_id != state.get("customer_id")
            or signed_scope.actor_role != role
            or signed_scope.eligible_step_ids != frozenset(eligible_ids)
            or decision.plan_id != signed_scope.plan_id
            or decision.plan_revision != signed_scope.plan_revision
        )
        if scope_error or wrong_plan or invalid_scope:
            reason = scope_error or TerminationReason.POLICY_DENIED
            event = _event(
                clock=clock,
                state=state,
                node="approval_gate",
                event_type="approval_denied_by_policy",
                failure_category=reason.value,
                details={
                    "expired": reason == TerminationReason.APPROVAL_EXPIRED,
                    "wrong_plan_or_role": wrong_plan,
                    "invalid_scope": sorted(invalid_scope),
                },
            )
            return {
                "termination_reason": reason.value,
                "escalation_reason": "Approval was expired or did not match the exact plan scope.",
                "next_node": "complete",
                "audit_events": [event],
                "observability_events": [event],
            }
        assert signed_scope is not None
        if not decision.approved or current.step_id not in decision.approved_step_ids:
            rejected = current.model_copy(update={"status": StepStatus.REJECTED})
            plan = _replace_step(plan, rejected)
            event = _event(
                clock=clock,
                state=state,
                node="approval_gate",
                event_type="approval_rejected",
                details={"actor_id": actor_id, "actor_role": actor_role},
            )
            return {
                "plan": plan.model_dump(mode="json"),
                "termination_reason": TerminationReason.APPROVAL_REJECTED.value,
                "escalation_reason": decision.reviewer_comment
                or "Human rejected the proposed action.",
                "next_node": "complete",
                "approval_records": [
                    {
                        **decision.model_dump(mode="json", exclude={"approval_token"}),
                        "actor_id": actor_id,
                        "actor_role": actor_role,
                        "expires_at": signed_scope.expires_at.isoformat(),
                    }
                ],
                "audit_events": [event],
                "observability_events": [event],
            }

        for step_id, arguments in decision.edited_arguments.items():
            if step_id not in decision.approved_step_ids:
                event = _event(
                    clock=clock,
                    state=state,
                    node="approval_gate",
                    event_type="approval_edit_denied",
                    failure_category=TerminationReason.POLICY_DENIED.value,
                    details={"step_id": step_id},
                )
                return {
                    "termination_reason": TerminationReason.POLICY_DENIED.value,
                    "escalation_reason": "Edited approval attempted to change an unapproved step.",
                    "next_node": "complete",
                    "audit_events": [event],
                    "observability_events": [event],
                }
            edited = _step(plan, step_id).model_copy(update={"arguments": arguments})
            plan = _replace_step(plan, edited)
        approvals.setdefault(role, set()).update(decision.approved_step_ids)
        event = _event(
            clock=clock,
            state=state,
            node="approval_gate",
            event_type="approval_granted",
            details={
                "actor_id": actor_id,
                "actor_role": actor_role,
                "approved_step_ids": sorted(decision.approved_step_ids),
                "edited_step_ids": sorted(decision.edited_arguments),
            },
        )
        return {
            "plan": plan.model_dump(mode="json"),
            "approvals": {key: sorted(value) for key, value in approvals.items()},
            "approval_records": [
                {
                    **decision.model_dump(mode="json", exclude={"approval_token"}),
                    "actor_id": actor_id,
                    "actor_role": actor_role,
                    "expires_at": signed_scope.expires_at.isoformat(),
                }
            ],
            "next_node": "tool_policy_check",
            "audit_events": [event],
            "observability_events": [event],
        }

    async def execute_step(state: FlagshipState) -> dict[str, Any]:
        plan = ExecutionPlan.model_validate(state["plan"])
        step = _step(plan, state.get("current_step_id"))
        running = step.model_copy(update={"status": StepStatus.RUNNING})
        plan = _replace_step(plan, running)
        try:
            result = await registry.execute(
                plan=plan,
                step=running,
                customer_verified=bool(state.get("customer_verified")),
                customer_id=state.get("customer_id"),
                granted_permissions={
                    PermissionScope(value) for value in state.get("granted_permissions", [])
                },
                approvals={
                    role: set(step_ids) for role, step_ids in (state.get("approvals") or {}).items()
                },
            )
        except ToolPolicyError as exc:
            result = ToolExecutionResult(
                status="failure",
                tool_name=running.tool_name or "unknown",
                operation_key=running.operation_key or "missing",
                attempt_number=running.retry_count + 1,
                failure_category=ToolFailureCategory.POLICY_DENIED,
                failure_reason=str(exc),
                retryable=False,
            )
        event = _event(
            clock=clock,
            state=state,
            node="execute_step",
            event_type="tool_executed",
            failure_category=(
                result.failure_category.value if result.failure_category is not None else None
            ),
            details={
                "tool_name": result.tool_name,
                "operation_key": result.operation_key,
                "status": result.status,
                "attempt_number": result.attempt_number,
                "side_effect_performed": result.side_effect_performed,
                "duplicate_prevented": result.duplicate_prevented,
                "tool_latency_ms": result.latency_ms,
            },
        )
        return {
            "plan": plan.model_dump(mode="json"),
            "raw_tool_result": result.model_dump(mode="json"),
            "audit_events": [event],
            "observability_events": [event],
        }

    async def observe_result(state: FlagshipState) -> dict[str, Any]:
        plan = ExecutionPlan.model_validate(state["plan"])
        step = _step(plan, state.get("current_step_id"))
        result = ToolExecutionResult.model_validate(state["raw_tool_result"])
        step_results = dict(state.get("step_results") or {})
        step_results[step.step_id] = result.model_dump(mode="json")
        update: dict[str, Any] = {"step_results": step_results}
        if result.status == "failure":
            retry_count = step.retry_count + 1
            descriptor = registry.get_descriptor(result.tool_name)
            retryable = (
                result.retryable
                and retry_count < descriptor.retry_policy.max_attempts
                and retry_count < budgets.max_tool_attempts_per_step
            )
            failed = step.model_copy(
                update={
                    "retry_count": retry_count,
                    "failure_reason": result.failure_reason,
                    "status": StepStatus.RETRY_PENDING if retryable else StepStatus.FAILED,
                }
            )
            plan = _replace_step(plan, failed)
            update["next_node"] = "replan" if retryable else "escalate"
            if result.failure_category == ToolFailureCategory.POLICY_DENIED:
                update["termination_reason"] = TerminationReason.POLICY_DENIED.value
                update["escalation_reason"] = result.failure_reason
        else:
            update["next_node"] = "verify_result"
        event = _event(
            clock=clock,
            state=state,
            node="observe_result",
            event_type="tool_result_observed",
            failure_category=(
                result.failure_category.value if result.failure_category is not None else None
            ),
            details={"status": result.status, "next_node": update["next_node"]},
        )
        update.update(
            {
                "plan": plan.model_dump(mode="json"),
                "audit_events": [event],
                "observability_events": [event],
            }
        )
        return update

    def route_after_observation(
        state: FlagshipState,
    ) -> Literal["verify_result", "replan", "escalate"]:
        return state.get("next_node", "escalate")  # type: ignore[return-value]

    async def verify_result(state: FlagshipState) -> dict[str, Any]:
        plan = ExecutionPlan.model_validate(state["plan"])
        step = _step(plan, state.get("current_step_id"))
        result = ToolExecutionResult.model_validate(state["raw_tool_result"])
        trusted = result.status in {"success", "duplicate", "recovered"}
        if step.tool_name in {"retrieve_card", "retrieve_transaction"}:
            trusted = trusted and result.output.get("trusted") is True
        if not trusted:
            failed = step.model_copy(
                update={
                    "status": StepStatus.FAILED,
                    "failure_reason": "Tool result did not contain trusted, schema-validated evidence.",
                }
            )
            plan = _replace_step(plan, failed)
            event_type = "result_verification_failed"
            next_node = "escalate"
        else:
            completed = step.model_copy(
                update={"status": StepStatus.COMPLETED, "failure_reason": None}
            )
            plan = _replace_step(plan, completed)
            event_type = "result_verified"
            next_node = "select_next_step"
        event = _event(
            clock=clock,
            state=state,
            node="verify_result",
            event_type=event_type,
            details={"status": result.status, "trusted": trusted},
        )
        return {
            "plan": plan.model_dump(mode="json"),
            "next_node": next_node,
            "audit_events": [event],
            "observability_events": [event],
        }

    def route_after_verification(
        state: FlagshipState,
    ) -> Literal["select_next_step", "escalate"]:
        return "select_next_step" if state.get("next_node") == "select_next_step" else "escalate"

    async def replan(state: FlagshipState) -> dict[str, Any]:
        replans = int(state.get("replan_count", 0)) + 1
        plan = ExecutionPlan.model_validate(state["plan"])
        if replans > budgets.max_replans:
            event = _event(
                clock=clock,
                state=state,
                node="replan",
                event_type="replan_budget_exceeded",
                failure_category=TerminationReason.MAX_REPLANS_EXCEEDED.value,
            )
            return {
                "replan_count": replans,
                "termination_reason": TerminationReason.MAX_REPLANS_EXCEEDED.value,
                "escalation_reason": "Maximum plan revision count exceeded.",
                "next_node": "escalate",
                "audit_events": [event],
                "observability_events": [event],
            }
        plan = plan.model_copy(update={"revision": plan.revision + 1})
        event = _event(
            clock=clock,
            state=state,
            node="replan",
            event_type="plan_revised",
            details={
                "revision": plan.revision,
                "reason": _step(plan, state.get("current_step_id")).failure_reason,
                "strategy": "retry_same_idempotent_step",
                "approvals_carried_forward": True,
            },
        )
        return {
            "plan": plan.model_dump(mode="json"),
            "replan_count": replans,
            "next_node": "select_next_step",
            "audit_events": [event],
            "observability_events": [event],
        }

    def route_after_replan(state: FlagshipState) -> Literal["select_next_step", "escalate"]:
        return "escalate" if state.get("termination_reason") else "select_next_step"

    async def escalate(state: FlagshipState) -> dict[str, Any]:
        plan = ExecutionPlan.model_validate(state["plan"])
        current = _step(plan, state.get("current_step_id"))
        if current.status not in {StepStatus.COMPLETED, StepStatus.REJECTED}:
            plan = _replace_step(plan, current.model_copy(update={"status": StepStatus.ESCALATED}))
        reason = state.get("termination_reason") or TerminationReason.HUMAN_ESCALATION.value
        event = _event(
            clock=clock,
            state=state,
            node="escalate",
            event_type="human_escalation_required",
            failure_category=reason,
            details={"reason": state.get("escalation_reason") or current.failure_reason},
        )
        return {
            "plan": plan.model_dump(mode="json"),
            "termination_reason": reason,
            "escalation_reason": (
                state.get("escalation_reason")
                or current.failure_reason
                or "The workflow could not complete safely."
            ),
            "audit_events": [event],
            "observability_events": [event],
        }

    async def complete(state: FlagshipState) -> dict[str, Any]:
        plan = ExecutionPlan.model_validate(state["plan"]) if state.get("plan") else None
        termination = state.get("termination_reason") or TerminationReason.HUMAN_ESCALATION.value
        completed_steps = (
            [step.step_id for step in plan.steps if step.status == StepStatus.COMPLETED]
            if plan
            else []
        )
        final_outcome = {
            "status": "completed"
            if termination == TerminationReason.COMPLETED.value
            else "stopped",
            "termination_reason": termination,
            "completed_steps": completed_steps,
            "escalation_reason": state.get("escalation_reason"),
            "tool_results": state.get("step_results", {}),
            "plan": plan.model_dump(mode="json") if plan else None,
            "approvals": state.get("approval_records", []),
            "audit_report": {
                "thread_id": state.get("thread_id"),
                "decisions": [
                    event
                    for event in state.get("audit_events", [])
                    if event["event_type"]
                    in {
                        "intent_classified",
                        "risk_classified",
                        "plan_created",
                        "plan_validated",
                        "plan_revised",
                    }
                ],
                "state_transitions": state.get("observability_events", []),
                "tool_calls": [
                    event
                    for event in state.get("audit_events", [])
                    if event["event_type"] == "tool_executed"
                ],
                "human_decisions": state.get("approval_records", []),
                "failures_and_retries": [
                    event
                    for event in state.get("audit_events", [])
                    if event.get("failure_category") or event["event_type"] == "plan_revised"
                ],
                "final_termination_reason": termination,
                "token_usage": state.get("token_usage", 0),
                "estimated_cost_usd": state.get("estimated_cost_usd", 0),
            },
        }
        event = _event(
            clock=clock,
            state=state,
            node="complete",
            event_type="workflow_completed",
            details={"termination_reason": termination, "completed_steps": completed_steps},
        )
        return {
            "final_outcome": final_outcome,
            "audit_events": [event],
            "observability_events": [event],
        }

    def instrument(
        node_name: str,
        node: Callable[..., Awaitable[dict[str, Any]]],
    ) -> Any:
        accepts_config = "config" in signature(node).parameters

        async def observed_node(state: FlagshipState) -> dict[str, Any]:
            started = perf_counter()
            result = await node(state, get_config()) if accepts_config else await node(state)
            latency_event = _event(
                clock=clock,
                state=state,
                node=node_name,
                event_type="node_completed",
                details={"node_latency_ms": (perf_counter() - started) * 1000},
            )
            return {
                **result,
                "observability_events": [
                    *result.get("observability_events", []),
                    latency_event,
                ],
            }

        return observed_node

    workflow = StateGraph(FlagshipState)
    workflow.add_node("intent_analysis", instrument("intent_analysis", intent_analysis))
    workflow.add_node("authentication_gate", instrument("authentication_gate", authentication_gate))
    workflow.add_node("risk_classification", instrument("risk_classification", risk_classification))
    workflow.add_node("create_plan", instrument("create_plan", create_plan))
    workflow.add_node("validate_plan", instrument("validate_plan", validate_plan))
    workflow.add_node("select_next_step", instrument("select_next_step", select_next_step))
    workflow.add_node("tool_policy_check", instrument("tool_policy_check", tool_policy_check))
    workflow.add_node("approval_gate", instrument("approval_gate", approval_gate))
    workflow.add_node("execute_step", instrument("execute_step", execute_step))
    workflow.add_node("observe_result", instrument("observe_result", observe_result))
    workflow.add_node("verify_result", instrument("verify_result", verify_result))
    workflow.add_node("replan", instrument("replan", replan))
    workflow.add_node("escalate", instrument("escalate", escalate))
    workflow.add_node("complete", instrument("complete", complete))

    workflow.add_edge(START, "intent_analysis")
    workflow.add_edge("intent_analysis", "authentication_gate")
    workflow.add_conditional_edges("authentication_gate", route_after_authentication)
    workflow.add_edge("risk_classification", "create_plan")
    workflow.add_edge("create_plan", "validate_plan")
    workflow.add_conditional_edges("validate_plan", route_after_plan_validation)
    workflow.add_conditional_edges("select_next_step", route_after_selection)
    workflow.add_conditional_edges("tool_policy_check", route_after_policy)
    workflow.add_edge("approval_gate", "tool_policy_check")
    workflow.add_edge("execute_step", "observe_result")
    workflow.add_conditional_edges("observe_result", route_after_observation)
    workflow.add_conditional_edges("verify_result", route_after_verification)
    workflow.add_conditional_edges("replan", route_after_replan)
    workflow.add_edge("escalate", "complete")
    workflow.add_edge("complete", END)
    compile_options = {"checkpointer": checkpointer} if checkpointer is not None else {}
    return workflow.compile(**compile_options)


def create_default_flagship_graph():
    """LangGraph Server entrypoint with durable operation recovery."""

    if settings.app_environment.lower() == "production":
        raise RuntimeError(
            "Production flagship graph requires a managed transactional operation ledger; "
            "the reference SQLite ledger is disabled"
        )
    ledger_path = Path(settings.flagship_operation_ledger_path)
    registry = GovernedToolRegistry(
        ledger=SqliteOperationLedger(ledger_path),
        failure_injector=DeterministicFailureInjector.from_mapping(
            {"request_replacement_card": [ToolFailureCategory.TIMEOUT]}
        ),
    )
    # The Agent Server provides its Postgres checkpointer externally.
    return build_flagship_graph(registry=registry)


flagship_graph = create_default_flagship_graph()
