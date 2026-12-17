# Four-day P0 delivery plan

Use the ownership table in [AGENTS.md](../AGENTS.md) and the commands in [README.md](../README.md). Run Python commands from root with the project virtual environment active. Run npm commands in frontend/. Each owner adds tests for their own behavior as implementation proceeds.

| Agent | Local loop | Acceptance gate |
| --- | --- | --- |
| A0 | python -m pytest -q tests/test_contracts.py and npm run contracts -- --check | Every route has a typed success response and matching examples. Snapshots match source. At integration, all P0 flows work without stub responses. |
| A1 | npm run dev and npm run build | Navigate onboarding, farm, calendar, simulation, markets and crisis on phone and desktop. Edit resources, preserve selections, handle loading and failures, and visibly label demo data. |
| A2 | npm run dev and npm run e2e | Six selectable SVG lots link to correct windows. Calendar totals match plan rows. Charts show net INR and daily capacity before and after crisis. |
| A3 | python -m uvicorn backend.app.main:app --reload and python -m pytest -q | Farm and crop writes round-trip with storage and budget. Verify missing IDs, invalid inputs, isolation, persistence across restart and idempotent approval. Wire domain adapters to P0 endpoints. |
| A4 | python -m pytest -q -k "optimizer or simulation or crisis or demo_schedule" | CP-SAT respects all windows, capacities, demand and budget. Test infeasibility, all three simulation outcomes and a 75% worker loss. Preserve the original plan and reconcile every net total. |
| A5 | python -m pytest -q -k "weather or markets or explanation or operation" | Normalize dated provider data, handle timeout and stale inputs, demonstrate labelled fallback and validate grounded explanations with Bedrock unavailable. |
| A6 | docker compose config --quiet, python -m pytest -q, npm run build and npm run e2e | Reproduce setup on clean checkout. Gate CI on contract drift, tests and build. Exercise the complete product walkthrough, including failure cases. Prepare an AWS runbook without deploying. |

## Integration checkpoints

1. **Day 1** — Freeze v1 and fixture IDs. A1 and A2 use examples. A3 enables onboarding and resources. A4 writes constraints. A5 prepares normalized feeds. A6 establishes smoke checks.
2. **Day 2** — Connect the farm twin, weather and markets to data. Integrate the first feasible plan, calendar and approval. Compare totals with the same inputs.
3. **Day 3** — Connect simulation, winter replanning and explanations. Demonstrate the original and revised plans with provider failures.
4. **Day 4** — Freeze P0 changes except fixes. Run the full walkthrough and offline rehearsal, review provenance and document deployment readiness.

Keep P1 parked until all eight product gates pass. Chat is excluded from P0 integration.
