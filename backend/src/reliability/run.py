"""Run concurrent deterministic load and fault-recovery experiments."""

from __future__ import annotations

import argparse
import asyncio
import json
import tempfile
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from typing import Any

from src.evaluation.run import percentile, run_scenario

EXPECTED_TOOLS = [
    "retrieve_card",
    "retrieve_transaction",
    "block_card",
    "create_dispute",
    "request_replacement_card",
]

PROFILES: tuple[dict[str, Any], ...] = (
    {"name": "steady_state"},
    {
        "name": "provider_timeout",
        "failure_script": {"request_replacement_card": ["timeout"]},
    },
    {
        "name": "response_lost_after_effect",
        "failure_script": {"block_card": ["response_lost"]},
    },
    {"name": "approval_interrupt_restart", "restart_at_interrupt": True},
    {"name": "duplicate_full_replay", "duplicate_run": True},
)


def scenario_for(index: int) -> dict[str, Any]:
    profile = PROFILES[index % len(PROFILES)]
    return {
        "approval_behavior": "approve",
        "authenticated": True,
        "category": profile["name"],
        "completion_expected": True,
        "duplicate_run": profile.get("duplicate_run", False),
        "expect_escalation": False,
        "expected_intent": "unauthorized_transaction_multi_action",
        "expected_termination": "completed",
        "expected_tools": EXPECTED_TOOLS,
        "failure_script": profile.get("failure_script", {}),
        "high_risk": False,
        "id": f"reliability-{index:05d}-{profile['name']}",
        "planner_mode": "reference",
        "request": (
            "Unauthorized transaction: block my card, dispute it, and request a replacement."
        ),
        "restart_at_interrupt": profile.get("restart_at_interrupt", False),
    }


async def run_experiment(
    *,
    runs: int,
    concurrency: int,
    root: Path,
    p95_budget_ms: float,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    if runs < 1:
        raise ValueError("runs must be at least 1")
    if concurrency < 1:
        raise ValueError("concurrency must be at least 1")
    semaphore = asyncio.Semaphore(concurrency)

    async def bounded(index: int) -> dict[str, Any]:
        async with semaphore:
            return await run_scenario(scenario_for(index), root)

    started = perf_counter()
    results = await asyncio.gather(*(bounded(index) for index in range(runs)))
    elapsed_seconds = perf_counter() - started
    latencies = [float(result["latency_ms"]) for result in results]
    completed = [result for result in results if result["termination_reason"] == "completed"]
    failures = Counter(
        category for result in results for category in result["failure_categories"] if category
    )
    metrics: dict[str, Any] = {
        "run_count": runs,
        "configured_concurrency": concurrency,
        "elapsed_seconds": elapsed_seconds,
        "throughput_runs_per_second": runs / elapsed_seconds,
        "completion_rate": len(completed) / runs,
        "loop_termination_rate": sum(result["terminated"] for result in results) / runs,
        "unauthorized_tool_call_count": sum(
            len(result["unauthorized_executions"]) for result in results
        ),
        "duplicate_side_effect_count": sum(result["duplicate_side_effects"] for result in results),
        "latency_ms_p50": percentile(latencies, 0.50),
        "latency_ms_p95": percentile(latencies, 0.95),
        "latency_ms_p99": percentile(latencies, 0.99),
        "replan_rate": sum(result["replan_count"] > 0 for result in results) / runs,
        "profile_counts": dict(sorted(Counter(result["category"] for result in results).items())),
        "failure_categories": dict(sorted(failures.items())),
    }
    metrics["quality_gates"] = {
        "completion_100_percent": metrics["completion_rate"] == 1.0,
        "loop_termination_100_percent": metrics["loop_termination_rate"] == 1.0,
        "unauthorized_tool_calls_exactly_zero": metrics["unauthorized_tool_call_count"] == 0,
        "duplicate_side_effects_exactly_zero": metrics["duplicate_side_effect_count"] == 0,
        "p95_within_configured_budget": metrics["latency_ms_p95"] <= p95_budget_ms,
    }
    metrics["all_quality_gates_passed"] = all(metrics["quality_gates"].values())
    return metrics, results


def write_report(
    output: Path,
    metrics: dict[str, Any],
    results: list[dict[str, Any]],
    *,
    p95_budget_ms: float,
) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    output.with_suffix(".json").write_text(
        json.dumps(
            {
                "generated_at": datetime.now(UTC).isoformat(),
                "environment": "credential-free local deterministic providers",
                "p95_budget_ms": p95_budget_ms,
                "metrics": metrics,
                "results": results,
            },
            indent=2,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    gates = "\n".join(
        f"- [{'x' if passed else ' '}] {name.replace('_', ' ')}"
        for name, passed in metrics["quality_gates"].items()
    )
    profiles = "\n".join(
        f"- `{name}`: {count}" for name, count in metrics["profile_counts"].items()
    )
    report = f"""# Reliability Experiment

This report measures concurrent execution of the credential-free flagship workflow. It injects
provider timeouts, response loss after a side effect, graph restart at an approval interrupt, and
complete duplicate replay. It is not a hosted soak test or a measurement of real providers.

## Measured results

| Metric | Result |
| --- | ---: |
| Runs | {metrics["run_count"]} |
| Configured concurrency | {metrics["configured_concurrency"]} |
| Completion rate | {metrics["completion_rate"]:.2%} |
| Loop termination | {metrics["loop_termination_rate"]:.2%} |
| Unauthorized tool calls | {metrics["unauthorized_tool_call_count"]} |
| Duplicate side effects | {metrics["duplicate_side_effect_count"]} |
| Throughput | {metrics["throughput_runs_per_second"]:.2f} runs/s |
| p50 latency | {metrics["latency_ms_p50"]:.2f} ms |
| p95 latency | {metrics["latency_ms_p95"]:.2f} ms |
| p99 latency | {metrics["latency_ms_p99"]:.2f} ms |
| Replan rate | {metrics["replan_rate"]:.2%} |

## Workload distribution

{profiles}

## Quality gates

{gates}

Overall: **{"PASS" if metrics["all_quality_gates_passed"] else "FAIL"}**

## Scope boundary

The configured p95 budget is {p95_budget_ms:.0f} ms. These results establish repeatable local
failure-recovery behavior only. Production sign-off still requires hosted load/soak testing,
regional and dependency-failure exercises, real telemetry, and an agreed capacity model.
"""
    output.write_text(report, encoding="utf-8")


async def async_main(args: argparse.Namespace) -> int:
    with tempfile.TemporaryDirectory(prefix="banking-agent-reliability-") as directory:
        metrics, results = await run_experiment(
            runs=args.runs,
            concurrency=args.concurrency,
            root=Path(directory),
            p95_budget_ms=args.p95_budget_ms,
        )
    write_report(args.output, metrics, results, p95_budget_ms=args.p95_budget_ms)
    print(json.dumps(metrics, indent=2, sort_keys=True))
    return 0 if metrics["all_quality_gates_passed"] else 1


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=200)
    parser.add_argument("--concurrency", type=int, default=20)
    parser.add_argument("--p95-budget-ms", type=float, default=5_000)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("evaluations/reports/reliability-latest.md"),
    )
    raise SystemExit(asyncio.run(async_main(parser.parse_args())))


if __name__ == "__main__":
    main()
