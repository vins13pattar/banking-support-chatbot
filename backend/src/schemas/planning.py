"""Typed contracts for bounded planning, approval, and execution."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator


class RiskLevel(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class StepStatus(StrEnum):
    PENDING = "pending"
    WAITING_APPROVAL = "waiting_approval"
    RUNNING = "running"
    RETRY_PENDING = "retry_pending"
    COMPLETED = "completed"
    FAILED = "failed"
    REJECTED = "rejected"
    ESCALATED = "escalated"
    SKIPPED = "skipped"


class ApprovalRequirement(StrEnum):
    NONE = "none"
    CUSTOMER = "customer"
    ADMIN = "admin"
    CUSTOMER_AND_ADMIN = "customer_and_admin"


class PermissionScope(StrEnum):
    CARD_READ = "card:read"
    TRANSACTION_READ = "transaction:read"
    CARD_BLOCK = "card:block"
    DISPUTE_CREATE = "dispute:create"
    CARD_REPLACE = "card:replace"


class TerminationReason(StrEnum):
    COMPLETED = "completed"
    AUTHENTICATION_REQUIRED = "authentication_required"
    APPROVAL_REJECTED = "approval_rejected"
    APPROVAL_EXPIRED = "approval_expired"
    POLICY_DENIED = "policy_denied"
    EVIDENCE_NOT_FOUND = "evidence_not_found"
    PERMANENT_TOOL_FAILURE = "permanent_tool_failure"
    MAX_STEPS_EXCEEDED = "max_steps_exceeded"
    MAX_REPLANS_EXCEEDED = "max_replans_exceeded"
    TIME_BUDGET_EXCEEDED = "time_budget_exceeded"
    TOKEN_BUDGET_EXCEEDED = "token_budget_exceeded"
    COST_BUDGET_EXCEEDED = "cost_budget_exceeded"
    HUMAN_ESCALATION = "human_escalation"


class PlanStep(BaseModel):
    """One inspectable, policy-governed unit of work."""

    model_config = ConfigDict(extra="forbid")

    step_id: str = Field(pattern=r"^[a-z][a-z0-9_]{2,63}$")
    title: str = Field(min_length=3, max_length=160)
    tool_name: str | None = None
    reasoning_action: str | None = None
    arguments: dict[str, Any] = Field(default_factory=dict)
    dependencies: list[str] = Field(default_factory=list)
    risk_level: RiskLevel
    required_permissions: set[PermissionScope] = Field(default_factory=set)
    approval_requirement: ApprovalRequirement = ApprovalRequirement.NONE
    expected_result: str = Field(min_length=3, max_length=300)
    status: StepStatus = StepStatus.PENDING
    retry_count: int = Field(default=0, ge=0, le=10)
    failure_reason: str | None = Field(default=None, max_length=500)
    operation_key: str | None = Field(default=None, max_length=180)

    @model_validator(mode="after")
    def exactly_one_action(self) -> PlanStep:
        if bool(self.tool_name) == bool(self.reasoning_action):
            raise ValueError("exactly one of tool_name or reasoning_action is required")
        if self.tool_name and not self.operation_key:
            raise ValueError("tool steps require an operation_key")
        return self


class ExecutionPlan(BaseModel):
    """Schema-validated plan with ordered, acyclic dependencies."""

    model_config = ConfigDict(extra="forbid")

    schema_version: str = "1.0"
    plan_id: str = Field(pattern=r"^[a-zA-Z0-9_-]{8,120}$")
    goal: str = Field(min_length=8, max_length=500)
    revision: int = Field(default=1, ge=1, le=20)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    steps: list[PlanStep] = Field(min_length=1, max_length=25)

    @model_validator(mode="after")
    def validate_ordered_dependencies(self) -> ExecutionPlan:
        seen: set[str] = set()
        for step in self.steps:
            if step.step_id in seen:
                raise ValueError(f"duplicate step_id: {step.step_id}")
            unknown = set(step.dependencies) - seen
            if unknown:
                raise ValueError(
                    f"step {step.step_id} depends on steps that do not precede it: {sorted(unknown)}"
                )
            seen.add(step.step_id)
        return self


class ApprovalDecisionV2(BaseModel):
    """Human decision constrained to an explicit plan and step scope."""

    model_config = ConfigDict(extra="forbid")

    approved: bool
    actor_id: str = Field(min_length=2, max_length=100)
    actor_role: str = Field(pattern=r"^(customer|admin)$")
    plan_id: str
    plan_revision: int = Field(ge=1)
    approved_step_ids: set[str] = Field(default_factory=set)
    edited_arguments: dict[str, dict[str, Any]] = Field(default_factory=dict)
    reviewer_comment: str = Field(default="", max_length=500)
    expires_at: datetime
    decided_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class ExecutionBudgets(BaseModel):
    """Hard bounds used by the planner-executor loop."""

    model_config = ConfigDict(extra="forbid")

    max_agent_steps: int = Field(default=40, ge=1, le=100)
    max_replans: int = Field(default=3, ge=0, le=10)
    max_tool_attempts_per_step: int = Field(default=3, ge=1, le=10)
    wall_clock_seconds: float = Field(default=60.0, gt=0, le=600)
    token_budget: int = Field(default=8_000, ge=0, le=1_000_000)
    cost_budget_usd: float = Field(default=0.25, ge=0, le=100)
