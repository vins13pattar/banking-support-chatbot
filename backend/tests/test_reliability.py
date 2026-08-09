"""Smoke coverage for the concurrent resilience experiment."""

from pathlib import Path

import pytest

from src.reliability.run import run_experiment


@pytest.mark.asyncio
async def test_all_fault_profiles_complete_without_duplicate_effects(tmp_path: Path):
    metrics, results = await run_experiment(
        runs=5,
        concurrency=5,
        root=tmp_path,
        p95_budget_ms=5_000,
    )

    assert len(results) == 5
    assert metrics["profile_counts"] == {
        "approval_interrupt_restart": 1,
        "duplicate_full_replay": 1,
        "provider_timeout": 1,
        "response_lost_after_effect": 1,
        "steady_state": 1,
    }
    assert metrics["all_quality_gates_passed"] is True
