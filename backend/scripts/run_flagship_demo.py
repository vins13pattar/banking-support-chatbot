"""Run the flagship scenario without paid credentials and write its audit report."""

from __future__ import annotations

import argparse
import asyncio
import json
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from src.graphs.flagship_graph import build_flagship_graph
from src.schemas.tooling import ToolFailureCategory
from src.services.operation_ledger import SqliteOperationLedger
from src.tools.governed_registry import (
    DeterministicFailureInjector,
    GovernedToolRegistry,
)


def decision(payload: dict) -> dict:
    return {
        "approved": True,
        "actor_id": f"demo-{payload['actor_role']}",
        "actor_role": payload["actor_role"],
        "plan_id": payload["plan_id"],
        "plan_revision": payload["plan_revision"],
        "approved_step_ids": [step["step_id"] for step in payload["steps"]],
        "edited_arguments": {},
        "reviewer_comment": "Approved by the deterministic five-minute demo.",
        "expires_at": (datetime.now(UTC) + timedelta(minutes=10)).isoformat(),
    }


async def run(output: Path) -> None:
    with tempfile.TemporaryDirectory(prefix="banking-flagship-demo-") as directory:
        ledger = SqliteOperationLedger(Path(directory) / "operations.sqlite3")
        registry = GovernedToolRegistry(
            ledger,
            failure_injector=DeterministicFailureInjector.from_mapping(
                {"request_replacement_card": [ToolFailureCategory.TIMEOUT]}
            ),
        )
        graph = build_flagship_graph(registry=registry, checkpointer=InMemorySaver())
        thread_id = "five-minute-flagship-demo"
        config = {"configurable": {"thread_id": thread_id}, "recursion_limit": 100}
        result = await graph.ainvoke(
            {
                "request": (
                    "I have an unauthorized card transaction. Block my card, "
                    "dispute the transaction, and request a replacement."
                ),
                "thread_id": thread_id,
                "customer_id": "customer-demo",
                "customer_verified": True,
                "transaction_reference": "TXN-UNAUTH-4999",
                "card_last_four": "4242",
                "delivery_address_id": "verified-address-primary",
                "agent_steps": 0,
                "replan_count": 0,
                "token_usage": 0,
                "estimated_cost_usd": 0.0,
                "audit_events": [],
                "observability_events": [],
                "approval_records": [],
                "step_results": {},
            },
            config,
        )
        while result.get("__interrupt__"):
            payload = result["__interrupt__"][0].value
            print(
                f"Approving {payload['actor_role']} scope for "
                f"{len(payload['steps'])} planned side effects."
            )
            result = await graph.ainvoke(Command(resume=decision(payload)), config)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(
            json.dumps(result["final_outcome"]["audit_report"], indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        print(f"Termination: {result['final_outcome']['termination_reason']}")
        print(f"Completed steps: {', '.join(result['final_outcome']['completed_steps'])}")
        print(f"Replans: {result['replan_count']}")
        print(f"Side effects: {sum(registry.banking_core.side_effect_counts.values())}")
        print(f"Audit report: {output}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("artifacts/flagship-audit-report.json"),
    )
    asyncio.run(run(parser.parse_args().output))


if __name__ == "__main__":
    main()
