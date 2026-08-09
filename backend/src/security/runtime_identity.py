"""Read the authenticated principal injected by LangGraph custom auth."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from typing import Any

from langchain_core.runnables import RunnableConfig

from src.config import settings
from src.security.principal import Role, is_fresh_step_up


def graph_auth_user(config: RunnableConfig | None) -> Mapping[str, Any]:
    configurable = (config or {}).get("configurable") or {}
    candidate = configurable.get("langgraph_auth_user")
    return candidate if isinstance(candidate, Mapping) else {}


def graph_roles(config: RunnableConfig | None) -> frozenset[str]:
    user = graph_auth_user(config)
    values = user.get("roles") or user.get("permissions") or ()
    if isinstance(values, str):
        values = [values]
    return frozenset(str(value) for value in values)


def runtime_has_fresh_step_up(user: Mapping[str, Any]) -> bool:
    authenticated_at_raw = user.get("authenticated_at")
    try:
        authenticated_at = (
            authenticated_at_raw
            if isinstance(authenticated_at_raw, datetime)
            else datetime.fromisoformat(str(authenticated_at_raw).replace("Z", "+00:00"))
        )
    except (TypeError, ValueError):
        return False
    return is_fresh_step_up(
        str(user.get("assurance", "")),
        authenticated_at,
        accepted_values=settings.workforce_step_up_values,
        max_age_seconds=settings.workforce_step_up_max_age_seconds,
        clock_skew_seconds=settings.oidc_clock_skew_seconds,
    )


def customer_identity_update(config: RunnableConfig | None) -> dict[str, Any]:
    """Return authoritative customer state for every authenticated run.

    An absent auth user is retained only for credential-free local harnesses;
    the private Agent Server rejects such requests before graph execution. An
    authenticated non-customer principal must explicitly clear any customer
    identity supplied in graph state so workforce runs cannot self-assert it.
    """

    user = graph_auth_user(config)
    if not user:
        return {}
    if Role.CUSTOMER.value not in graph_roles(config):
        tenant_id = str(user.get("tenant_id", ""))
        return {
            "customer_id": None,
            "customer_verified": False,
            **({"tenant_id": tenant_id} if tenant_id else {}),
        }
    customer_id = user.get("customer_id")
    authenticated_tenant_id = user.get("tenant_id")
    if not customer_id or not authenticated_tenant_id:
        return {"customer_id": None, "customer_verified": False}
    return {
        "customer_id": str(customer_id),
        "customer_verified": True,
        "tenant_id": str(authenticated_tenant_id),
        "customer_subject": str(user.get("identity", "")),
    }


def workforce_reviewer(config: RunnableConfig | None) -> tuple[str, str, frozenset[str]] | None:
    user = graph_auth_user(config)
    roles = graph_roles(config)
    if not roles & {Role.FRAUD_ANALYST.value, Role.ADMIN.value}:
        return None
    reviewer_id = str(user.get("identity", ""))
    tenant_id = str(user.get("tenant_id", ""))
    if not reviewer_id or not tenant_id or not runtime_has_fresh_step_up(user):
        return None
    return reviewer_id, tenant_id, roles


def approval_actor(
    config: RunnableConfig | None,
    *,
    expected_role: str,
    tenant_id: str,
    customer_id: str | None,
) -> tuple[str, str] | None:
    """Bind a flagship approval role to authenticated graph runtime identity."""

    user = graph_auth_user(config)
    roles = graph_roles(config)
    actor_id = str(user.get("identity", ""))
    actor_tenant = str(user.get("tenant_id", ""))
    if not actor_id or actor_tenant != tenant_id:
        return None
    if expected_role == "customer":
        if Role.CUSTOMER.value not in roles:
            return None
        runtime_customer_id = str(user.get("customer_id", ""))
        if not customer_id or runtime_customer_id != customer_id:
            return None
        return actor_id, Role.CUSTOMER.value
    if expected_role == "admin":
        if Role.ADMIN.value not in roles or not runtime_has_fresh_step_up(user):
            return None
        return actor_id, Role.ADMIN.value
    return None
