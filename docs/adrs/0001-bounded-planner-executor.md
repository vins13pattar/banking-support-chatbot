# ADR 0001: Use an explicit bounded planner-executor graph

- Status: Accepted
- Date: 2026-07-28

## Context

High-risk support can require several dependent reads and side effects. A free-running model/tool
loop is difficult to authorize, terminate, recover, and audit.

## Decision

Use named LangGraph nodes for analysis, authentication, risk, planning, validation, selection,
policy, approval, execution, observation, verification, replanning, escalation, and completion.
Enforce step, time, token, cost, attempt, and revision budgets in deterministic code.

## Consequences

Control flow is inspectable and testable, with explicit termination reasons. Adding new workflow
shapes requires graph/policy work instead of relying on prompt changes.
