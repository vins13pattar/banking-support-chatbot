"""Release-control tests for model planner selection and fallback."""

from __future__ import annotations

import pytest

from src.services.planner import (
    CanaryPlanner,
    DeterministicReferencePlanner,
    FallbackPlanner,
    PlannerError,
    PlannerReleaseProfile,
)


def context(thread_id: str = "planner-release-test") -> dict[str, str]:
    return {
        "thread_id": thread_id,
        "customer_id": "customer-demo",
        "intent": "unauthorized_transaction_multi_action",
        "transaction_reference": "TXN-UNAUTH-4999",
        "card_last_four": "4242",
        "delivery_address_id": "verified-address-primary",
    }


class FailingPlanner:
    async def create_plan(self, _context):
        raise TimeoutError("provider timed out")


class MarkedPlanner:
    def __init__(self, provider: str):
        self.provider = provider

    async def create_plan(self, planner_context):
        plan, usage = await DeterministicReferencePlanner().create_plan(planner_context)
        return plan, {**usage, "provider": self.provider}


def test_release_profile_has_stable_prompt_fingerprint():
    first = PlannerReleaseProfile()
    second = PlannerReleaseProfile()

    assert first.prompt_sha256 == second.prompt_sha256
    assert len(first.prompt_sha256) == 64
    assert first.metadata()["planner_policy_version"] == "2026-07-28.1"


@pytest.mark.asyncio
async def test_provider_timeout_uses_immediate_deterministic_fallback():
    plan, usage = await FallbackPlanner(primary=FailingPlanner()).create_plan(context())

    assert plan.steps[-1].tool_name == "request_replacement_card"
    assert usage["provider"] == "deterministic_reference"
    assert usage["fallback_used"] is True
    assert usage["fallback_reason"] == "TimeoutError"


@pytest.mark.asyncio
async def test_unsupported_fallback_still_fails_closed():
    planner_context = context()
    planner_context["intent"] = "unsupported"

    with pytest.raises(PlannerError):
        await FallbackPlanner(primary=FailingPlanner()).create_plan(planner_context)


@pytest.mark.asyncio
async def test_canary_routing_is_deterministic_at_release_extremes():
    stable = MarkedPlanner("stable-provider")
    candidate = MarkedPlanner("candidate-provider")

    _, stable_usage = await CanaryPlanner(
        stable=stable, candidate=candidate, candidate_percent=0
    ).create_plan(context())
    _, candidate_usage = await CanaryPlanner(
        stable=stable, candidate=candidate, candidate_percent=100
    ).create_plan(context())

    assert stable_usage["provider"] == "stable-provider"
    assert stable_usage["release_lane"] == "stable"
    assert candidate_usage["provider"] == "candidate-provider"
    assert candidate_usage["release_lane"] == "candidate"


def test_canary_percentage_is_bounded():
    with pytest.raises(ValueError):
        CanaryPlanner(
            stable=MarkedPlanner("stable"),
            candidate=MarkedPlanner("candidate"),
            candidate_percent=101,
        )
