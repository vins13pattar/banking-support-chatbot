"""Typed contracts for governed tool registration and execution."""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from src.schemas.planning import ApprovalRequirement, PermissionScope, RiskLevel


class IdempotencyBehaviour(StrEnum):
    READ_ONLY = "read_only"
    REQUIRED = "required"


class ToolFailureCategory(StrEnum):
    TIMEOUT = "timeout"
    TEMPORARY = "temporary_failure"
    PERMANENT = "permanent_failure"
    INCOMPLETE_RESPONSE = "incomplete_response"
    RESPONSE_LOST = "response_lost"
    POLICY_DENIED = "policy_denied"
    DUPLICATE = "duplicate"


class RetryPolicySpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_attempts: int = Field(default=1, ge=1, le=10)
    retryable_categories: set[ToolFailureCategory] = Field(default_factory=set)
    backoff_seconds: float = Field(default=0, ge=0, le=30)


class ToolDescriptor(BaseModel):
    """Inspectable metadata for one registered capability."""

    model_config = ConfigDict(extra="forbid", arbitrary_types_allowed=True)

    name: str = Field(pattern=r"^[a-z][a-z0-9_]{2,63}$")
    version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    description: str = Field(min_length=8, max_length=500)
    input_schema_name: str
    output_schema_name: str
    required_customer_state: set[str] = Field(default_factory=set)
    permission_scope: PermissionScope
    risk_classification: RiskLevel
    approval_requirement: ApprovalRequirement
    timeout_seconds: float = Field(gt=0, le=60)
    retry_policy: RetryPolicySpec
    idempotency_behaviour: IdempotencyBehaviour
    audit_data_requirements: set[str] = Field(default_factory=set)
    side_effecting: bool = False


class ToolExecutionResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: str = Field(pattern=r"^(success|failure|duplicate|recovered)$")
    tool_name: str
    operation_key: str
    output: dict[str, Any] = Field(default_factory=dict)
    attempt_number: int = Field(ge=0)
    external_reference: str | None = None
    failure_category: ToolFailureCategory | None = None
    failure_reason: str | None = None
    retryable: bool = False
    side_effect_performed: bool = False
    duplicate_prevented: bool = False
    latency_ms: float = Field(default=0.0, ge=0)
