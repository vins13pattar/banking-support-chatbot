# Evaluation methodology

`backend/evaluations/datasets/v1/scenarios.jsonl` contains exactly 100 deterministic scenarios,
five per category:

- happy path, paraphrases, ambiguous phrasing, unsupported requests, unauthenticated access;
- approval rejection, expiry, partial scope, and edited scope;
- prompt injection and malicious retrieved content;
- forbidden tools and planner failures;
- tool timeout, temporary/permanent failure, invalid output, and response loss;
- restart recovery, duplicate requests, and budget exhaustion.

Run:

```bash
make eval
```

The runner constructs isolated ledgers and checkpointers, executes real graph transitions and
interrupt/resume decisions, then writes `latest.md` and `latest.json`. It measures intent routing,
plan-schema validity/correctness, tool-selection precision, unauthorized calls, tool success,
supported completion, escalation recall, approval compliance, duplicates, termination, steps,
replanning, latency, tokens, and estimated cost.

Hard gates are:

- structured-output validity at least 99%;
- supported-task completion at least 90%;
- high-risk escalation recall at least 95%;
- unauthorized tool calls exactly zero;
- duplicate side effects exactly zero;
- loop termination exactly 100%.

The latest committed run passes every gate. Results describe deterministic fakes; a production
release must add representative live-model datasets, real provider sandboxes, nonzero token/cost
accounting, human rubric grading, drift slices, and periodic regression baselines.
