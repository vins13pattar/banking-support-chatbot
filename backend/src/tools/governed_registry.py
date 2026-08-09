"""Typed, permission-controlled tool registry for the flagship workflow."""

from __future__ import annotations

import asyncio
from collections import defaultdict, deque
from collections.abc import Callable
from dataclasses import dataclass, field
from time import perf_counter
from typing import Any, cast

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from src.schemas.planning import (
    ApprovalRequirement,
    ExecutionPlan,
    PermissionScope,
    PlanStep,
    RiskLevel,
)
from src.schemas.tooling import (
    IdempotencyBehaviour,
    RetryPolicySpec,
    ToolDescriptor,
    ToolExecutionResult,
    ToolFailureCategory,
)
from src.services.operation_ledger import IdempotencyConflictError, SqliteOperationLedger


class CardLookupInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    customer_id: str
    card_last_four: str = Field(pattern=r"^\d{4}$")


class CardLookupOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    card_id: str
    card_last_four: str
    status: str
    trusted: bool


class TransactionLookupInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    customer_id: str
    transaction_reference: str


class TransactionLookupOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    transaction_reference: str
    card_id: str
    merchant: str
    amount: float
    currency: str
    status: str
    trusted: bool


class BlockCardInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    customer_id: str
    card_id: str
    reason: str = Field(min_length=5, max_length=200)


class BlockCardOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    card_id: str
    status: str
    external_reference: str


class CreateDisputeInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    customer_id: str
    transaction_reference: str
    reason: str = Field(min_length=5, max_length=500)


class CreateDisputeOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    dispute_id: str
    status: str
    external_reference: str


class ReplacementCardInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    customer_id: str
    card_id: str
    delivery_address_id: str


class ReplacementCardOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    replacement_id: str
    status: str
    external_reference: str


ToolHandler = Callable[[BaseModel, str], tuple[dict[str, Any], str | None]]


@dataclass(frozen=True)
class RegisteredTool:
    descriptor: ToolDescriptor
    input_schema: type[BaseModel]
    output_schema: type[BaseModel]
    handler: ToolHandler


@dataclass
class DeterministicFailureInjector:
    """Consumes scripted failures in order, making failure cases CI-reproducible."""

    failures: dict[str, deque[ToolFailureCategory]] = field(
        default_factory=lambda: defaultdict(deque)
    )

    @classmethod
    def from_mapping(
        cls, mapping: dict[str, list[ToolFailureCategory | str]] | None
    ) -> DeterministicFailureInjector:
        injector = cls()
        for tool_name, categories in (mapping or {}).items():
            injector.failures[tool_name] = deque(ToolFailureCategory(value) for value in categories)
        return injector

    def pop(self, tool_name: str) -> ToolFailureCategory | None:
        queue = self.failures.get(tool_name)
        return queue.popleft() if queue else None


@dataclass
class FakeBankingCore:
    """Deterministic fake banking provider with inspectable side-effect counts."""

    side_effect_counts: dict[str, int] = field(default_factory=lambda: defaultdict(int))

    def get_card(self, payload: BaseModel, _operation_key: str) -> tuple[dict[str, Any], None]:
        request = CardLookupInput.model_validate(payload)
        return (
            CardLookupOutput(
                card_id="card-demo-4242",
                card_last_four=request.card_last_four,
                status="active",
                trusted=True,
            ).model_dump(),
            None,
        )

    def get_transaction(
        self, payload: BaseModel, _operation_key: str
    ) -> tuple[dict[str, Any], None]:
        request = TransactionLookupInput.model_validate(payload)
        return (
            TransactionLookupOutput(
                transaction_reference=request.transaction_reference,
                card_id="card-demo-4242",
                merchant="DEMO MARKETPLACE",
                amount=4999.0,
                currency="INR",
                status="completed",
                trusted=True,
            ).model_dump(),
            None,
        )

    def block_card(self, payload: BaseModel, operation_key: str) -> tuple[dict[str, Any], str]:
        request = BlockCardInput.model_validate(payload)
        self.side_effect_counts[operation_key] += 1
        reference = f"BLOCK-{operation_key[-10:]}"
        return (
            BlockCardOutput(
                card_id=request.card_id,
                status="blocked",
                external_reference=reference,
            ).model_dump(),
            reference,
        )

    def create_dispute(self, payload: BaseModel, operation_key: str) -> tuple[dict[str, Any], str]:
        CreateDisputeInput.model_validate(payload)
        self.side_effect_counts[operation_key] += 1
        reference = f"DISPUTE-{operation_key[-10:]}"
        return (
            CreateDisputeOutput(
                dispute_id=reference,
                status="opened",
                external_reference=reference,
            ).model_dump(),
            reference,
        )

    def request_replacement(
        self, payload: BaseModel, operation_key: str
    ) -> tuple[dict[str, Any], str]:
        ReplacementCardInput.model_validate(payload)
        self.side_effect_counts[operation_key] += 1
        reference = f"REPLACE-{operation_key[-10:]}"
        return (
            ReplacementCardOutput(
                replacement_id=reference,
                status="requested",
                external_reference=reference,
            ).model_dump(),
            reference,
        )


class ToolPolicyError(ValueError):
    """Deterministic policy denial. Model output cannot override this error."""


def _required_approval_roles(requirement: ApprovalRequirement) -> set[str]:
    return {
        ApprovalRequirement.NONE: set(),
        ApprovalRequirement.CUSTOMER: {"customer"},
        ApprovalRequirement.ADMIN: {"admin"},
        ApprovalRequirement.CUSTOMER_AND_ADMIN: {"customer", "admin"},
    }[requirement]


class GovernedToolRegistry:
    """Registers tools and exposes only the capability approved for the current step."""

    def __init__(
        self,
        ledger: SqliteOperationLedger,
        banking_core: FakeBankingCore | None = None,
        failure_injector: DeterministicFailureInjector | None = None,
    ) -> None:
        self.ledger = ledger
        self.banking_core = banking_core or FakeBankingCore()
        self.failure_injector = failure_injector or DeterministicFailureInjector()
        self._tools: dict[str, RegisteredTool] = {}
        self._register_reference_tools()

    def _register(
        self,
        descriptor: ToolDescriptor,
        input_schema: type[BaseModel],
        output_schema: type[BaseModel],
        handler: ToolHandler,
    ) -> None:
        if descriptor.name in self._tools:
            raise ValueError(f"duplicate tool registration: {descriptor.name}")
        if descriptor.input_schema_name != input_schema.__name__:
            raise ValueError("input schema metadata does not match registered type")
        if descriptor.output_schema_name != output_schema.__name__:
            raise ValueError("output schema metadata does not match registered type")
        self._tools[descriptor.name] = RegisteredTool(
            descriptor=descriptor,
            input_schema=input_schema,
            output_schema=output_schema,
            handler=handler,
        )

    def _register_reference_tools(self) -> None:
        read_retry = RetryPolicySpec(
            max_attempts=2,
            retryable_categories={
                ToolFailureCategory.TIMEOUT,
                ToolFailureCategory.TEMPORARY,
                ToolFailureCategory.INCOMPLETE_RESPONSE,
            },
        )
        action_retry = RetryPolicySpec(
            max_attempts=3,
            retryable_categories={
                ToolFailureCategory.TIMEOUT,
                ToolFailureCategory.TEMPORARY,
                ToolFailureCategory.RESPONSE_LOST,
            },
        )
        definitions = [
            (
                ToolDescriptor(
                    name="retrieve_card",
                    version="1.0.0",
                    description="Retrieve one authenticated customer's simulated card.",
                    input_schema_name="CardLookupInput",
                    output_schema_name="CardLookupOutput",
                    required_customer_state={"customer_verified", "customer_id"},
                    permission_scope=PermissionScope.CARD_READ,
                    risk_classification=RiskLevel.LOW,
                    approval_requirement=ApprovalRequirement.NONE,
                    timeout_seconds=2,
                    retry_policy=read_retry,
                    idempotency_behaviour=IdempotencyBehaviour.READ_ONLY,
                    audit_data_requirements={"customer_id", "card_id", "trusted"},
                ),
                CardLookupInput,
                CardLookupOutput,
                self.banking_core.get_card,
            ),
            (
                ToolDescriptor(
                    name="retrieve_transaction",
                    version="1.0.0",
                    description="Retrieve a transaction constrained to the authenticated customer.",
                    input_schema_name="TransactionLookupInput",
                    output_schema_name="TransactionLookupOutput",
                    required_customer_state={"customer_verified", "customer_id"},
                    permission_scope=PermissionScope.TRANSACTION_READ,
                    risk_classification=RiskLevel.LOW,
                    approval_requirement=ApprovalRequirement.NONE,
                    timeout_seconds=2,
                    retry_policy=read_retry,
                    idempotency_behaviour=IdempotencyBehaviour.READ_ONLY,
                    audit_data_requirements={"customer_id", "transaction_reference", "trusted"},
                ),
                TransactionLookupInput,
                TransactionLookupOutput,
                self.banking_core.get_transaction,
            ),
            (
                ToolDescriptor(
                    name="block_card",
                    version="1.0.0",
                    description="Simulate blocking an authenticated customer's selected card.",
                    input_schema_name="BlockCardInput",
                    output_schema_name="BlockCardOutput",
                    required_customer_state={"customer_verified", "customer_id"},
                    permission_scope=PermissionScope.CARD_BLOCK,
                    risk_classification=RiskLevel.HIGH,
                    approval_requirement=ApprovalRequirement.CUSTOMER_AND_ADMIN,
                    timeout_seconds=3,
                    retry_policy=action_retry,
                    idempotency_behaviour=IdempotencyBehaviour.REQUIRED,
                    audit_data_requirements={
                        "customer_id",
                        "card_id",
                        "operation_key",
                        "approval_ids",
                    },
                    side_effecting=True,
                ),
                BlockCardInput,
                BlockCardOutput,
                self.banking_core.block_card,
            ),
            (
                ToolDescriptor(
                    name="create_dispute",
                    version="1.0.0",
                    description="Simulate opening a dispute for a trusted customer transaction.",
                    input_schema_name="CreateDisputeInput",
                    output_schema_name="CreateDisputeOutput",
                    required_customer_state={"customer_verified", "customer_id"},
                    permission_scope=PermissionScope.DISPUTE_CREATE,
                    risk_classification=RiskLevel.HIGH,
                    approval_requirement=ApprovalRequirement.CUSTOMER_AND_ADMIN,
                    timeout_seconds=3,
                    retry_policy=action_retry,
                    idempotency_behaviour=IdempotencyBehaviour.REQUIRED,
                    audit_data_requirements={
                        "customer_id",
                        "transaction_reference",
                        "operation_key",
                        "approval_ids",
                    },
                    side_effecting=True,
                ),
                CreateDisputeInput,
                CreateDisputeOutput,
                self.banking_core.create_dispute,
            ),
            (
                ToolDescriptor(
                    name="request_replacement_card",
                    version="1.0.0",
                    description="Simulate requesting a replacement for the approved card.",
                    input_schema_name="ReplacementCardInput",
                    output_schema_name="ReplacementCardOutput",
                    required_customer_state={"customer_verified", "customer_id"},
                    permission_scope=PermissionScope.CARD_REPLACE,
                    risk_classification=RiskLevel.HIGH,
                    approval_requirement=ApprovalRequirement.CUSTOMER_AND_ADMIN,
                    timeout_seconds=3,
                    retry_policy=action_retry,
                    idempotency_behaviour=IdempotencyBehaviour.REQUIRED,
                    audit_data_requirements={
                        "customer_id",
                        "card_id",
                        "delivery_address_id",
                        "operation_key",
                        "approval_ids",
                    },
                    side_effecting=True,
                ),
                ReplacementCardInput,
                ReplacementCardOutput,
                self.banking_core.request_replacement,
            ),
        ]
        for descriptor, input_schema, output_schema, handler in definitions:
            self._register(
                descriptor,
                cast(type[BaseModel], input_schema),
                cast(type[BaseModel], output_schema),
                handler,
            )

    def descriptors(self) -> list[ToolDescriptor]:
        return [tool.descriptor for tool in self._tools.values()]

    def get_descriptor(self, tool_name: str) -> ToolDescriptor:
        try:
            return self._tools[tool_name].descriptor
        except KeyError as exc:
            raise ToolPolicyError(f"forbidden or unknown tool: {tool_name}") from exc

    def validate_step_policy(
        self,
        *,
        plan: ExecutionPlan,
        step: PlanStep,
        customer_verified: bool,
        customer_id: str | None,
        granted_permissions: set[PermissionScope],
        approvals: dict[str, set[str]],
        require_approvals: bool = True,
    ) -> ToolDescriptor:
        if step not in plan.steps:
            raise ToolPolicyError("step is not part of the validated plan")
        if not step.tool_name:
            raise ToolPolicyError("reasoning steps cannot enter the tool executor")
        registered = self._tools.get(step.tool_name)
        if registered is None:
            raise ToolPolicyError(f"forbidden or unknown tool: {step.tool_name}")
        descriptor = registered.descriptor
        if descriptor.permission_scope not in step.required_permissions:
            raise ToolPolicyError("plan step omits the tool's required permission")
        if descriptor.permission_scope not in granted_permissions:
            raise ToolPolicyError("runtime permission scope was not granted")
        if "customer_verified" in descriptor.required_customer_state and not customer_verified:
            raise ToolPolicyError("protected tool requires authenticated customer")
        if "customer_id" in descriptor.required_customer_state and not customer_id:
            raise ToolPolicyError("protected tool requires customer identity")
        if descriptor.risk_classification != step.risk_level:
            raise ToolPolicyError("plan risk classification does not match registry metadata")
        if descriptor.approval_requirement != step.approval_requirement:
            raise ToolPolicyError("plan approval requirement does not match registry metadata")
        if require_approvals:
            for role in _required_approval_roles(descriptor.approval_requirement):
                if step.step_id not in approvals.get(role, set()):
                    raise ToolPolicyError(f"{role} approval does not cover step {step.step_id}")
        return descriptor

    async def execute(
        self,
        *,
        plan: ExecutionPlan,
        step: PlanStep,
        customer_verified: bool,
        customer_id: str | None,
        granted_permissions: set[PermissionScope],
        approvals: dict[str, set[str]],
    ) -> ToolExecutionResult:
        started = perf_counter()

        def observed(result: ToolExecutionResult) -> ToolExecutionResult:
            return result.model_copy(
                update={"latency_ms": max((perf_counter() - started) * 1000, 0)}
            )

        descriptor = self.validate_step_policy(
            plan=plan,
            step=step,
            customer_verified=customer_verified,
            customer_id=customer_id,
            granted_permissions=granted_permissions,
            approvals=approvals,
        )
        registered = self._tools[descriptor.name]
        operation_key = step.operation_key or ""
        try:
            payload = registered.input_schema.model_validate(step.arguments)
        except ValidationError as exc:
            raise ToolPolicyError(f"tool arguments failed schema validation: {exc}") from exc

        if customer_id and getattr(payload, "customer_id", customer_id) != customer_id:
            raise ToolPolicyError("tool arguments attempt cross-customer access")

        existing = self.ledger.get(operation_key)
        if existing and existing.status == "completed":
            return observed(
                ToolExecutionResult(
                    status="duplicate",
                    tool_name=descriptor.name,
                    operation_key=operation_key,
                    output=existing.result or {},
                    attempt_number=existing.attempt_number,
                    external_reference=existing.external_reference,
                    side_effect_performed=False,
                    duplicate_prevented=True,
                )
            )
        if existing and existing.status == "external_succeeded":
            self.ledger.complete(operation_key, existing.result or {})
            return observed(
                ToolExecutionResult(
                    status="recovered",
                    tool_name=descriptor.name,
                    operation_key=operation_key,
                    output=existing.result or {},
                    attempt_number=existing.attempt_number,
                    external_reference=existing.external_reference,
                    side_effect_performed=False,
                    duplicate_prevented=True,
                )
            )

        try:
            record = self.ledger.start_attempt(
                operation_key,
                descriptor.name,
                payload.model_dump(mode="json"),
            )
        except IdempotencyConflictError as exc:
            raise ToolPolicyError(str(exc)) from exc

        scripted_failure = self.failure_injector.pop(descriptor.name)
        if scripted_failure and scripted_failure != ToolFailureCategory.RESPONSE_LOST:
            self.ledger.fail(operation_key, scripted_failure.value)
            return observed(
                ToolExecutionResult(
                    status="failure",
                    tool_name=descriptor.name,
                    operation_key=operation_key,
                    attempt_number=record.attempt_number,
                    failure_category=scripted_failure,
                    failure_reason=f"deterministic simulated {scripted_failure.value}",
                    retryable=scripted_failure in descriptor.retry_policy.retryable_categories,
                )
            )

        try:
            raw_output, external_reference = await asyncio.wait_for(
                asyncio.to_thread(registered.handler, payload, operation_key),
                timeout=descriptor.timeout_seconds,
            )
            output = registered.output_schema.model_validate(raw_output).model_dump(mode="json")
        except TimeoutError:
            self.ledger.fail(operation_key, ToolFailureCategory.TIMEOUT.value)
            return observed(
                ToolExecutionResult(
                    status="failure",
                    tool_name=descriptor.name,
                    operation_key=operation_key,
                    attempt_number=record.attempt_number,
                    failure_category=ToolFailureCategory.TIMEOUT,
                    failure_reason="tool exceeded deterministic timeout",
                    retryable=True,
                )
            )
        except (ValidationError, KeyError, TypeError, ValueError) as exc:
            self.ledger.fail(operation_key, ToolFailureCategory.INCOMPLETE_RESPONSE.value)
            return observed(
                ToolExecutionResult(
                    status="failure",
                    tool_name=descriptor.name,
                    operation_key=operation_key,
                    attempt_number=record.attempt_number,
                    failure_category=ToolFailureCategory.INCOMPLETE_RESPONSE,
                    failure_reason=f"tool returned an invalid response: {exc}",
                    retryable=(
                        ToolFailureCategory.INCOMPLETE_RESPONSE
                        in descriptor.retry_policy.retryable_categories
                    ),
                )
            )

        if descriptor.side_effecting:
            self.ledger.mark_external_success(
                operation_key,
                output,
                external_reference or operation_key,
            )
            if scripted_failure == ToolFailureCategory.RESPONSE_LOST:
                return observed(
                    ToolExecutionResult(
                        status="failure",
                        tool_name=descriptor.name,
                        operation_key=operation_key,
                        attempt_number=record.attempt_number,
                        external_reference=external_reference,
                        failure_category=ToolFailureCategory.RESPONSE_LOST,
                        failure_reason="external action succeeded but its response was lost",
                        retryable=True,
                        side_effect_performed=True,
                    )
                )
        self.ledger.complete(operation_key, output)
        return observed(
            ToolExecutionResult(
                status="success",
                tool_name=descriptor.name,
                operation_key=operation_key,
                output=output,
                attempt_number=record.attempt_number,
                external_reference=external_reference,
                side_effect_performed=descriptor.side_effecting,
            )
        )
