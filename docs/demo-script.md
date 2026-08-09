# Five-minute demo and reviewer walkthrough

## Setup

```bash
cd backend
python -m venv .venv
.venv/bin/pip install -e ".[dev]"
cd ..
make demo
```

## Talk track

1. **Problem and boundary (30 seconds).** This is a reference implementation for one high-risk,
   multi-action banking support request. Identity and banking providers are simulated.
2. **Typed plan (45 seconds).** Open `backend/src/schemas/planning.py` and show the plan goal,
   ordered dependencies, exact tool/arguments, risk, permissions, approval policy, expected result,
   and stable operation key.
3. **Bounded graph (60 seconds).** Open `docs/architecture.md`. Emphasize that the model proposes a
   plan while deterministic nodes authenticate, validate policy, collect approval, expose one tool,
   verify results, and enforce budgets.
4. **Human control (45 seconds).** Show the customer/admin approval screenshot. Both actors see the
   same plan revision and exact side effects; approvals are scoped, editable only within approved
   steps, and expire.
5. **Failure and recovery (60 seconds).** Run `make demo`. The replacement call times out once,
   replans with the same idempotency key, and succeeds. Explain response-lost recovery and restart
   tests.
6. **Evidence (45 seconds).** Open `backend/evaluations/reports/latest.md`: 100 scenarios, all hard
   gates pass, zero unauthorized calls and duplicate effects. Show CI and the readiness checklist.
7. **Honest close (15 seconds).** The reference is locally verified; real IdP, provider, regulated
   data, hosted reliability, and operational acceptance remain external production gates.

## Expected terminal evidence

```text
Approving customer scope for 3 planned side effects.
Approving admin scope for 3 planned side effects.
Termination: completed
Completed steps: retrieve_card, retrieve_transaction, block_card, create_dispute, request_replacement
Replans: 1
Side effects: 3
Audit report: artifacts/flagship-audit-report.json
```

## Validation commands

```bash
make test
make eval
docker compose config --quiet
docker compose build langgraph-api
```

The demo is deterministic and requires no OpenAI or LangSmith credentials.

## Browser evidence

- `docs/assets/admin-plan-approval.png`: desktop plan overview.
- `docs/assets/admin-plan-scope.png`: exact actions, permissions, reviewer note, and decision controls.
- `docs/assets/admin-plan-mobile.png`: responsive single-column plan review.

Browser acceptance used a deterministic local API fixture, exercised the approval POST, verified the
desktop and 390×844 layouts through accessible DOM state, and observed no console warnings/errors.
