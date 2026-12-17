# Progress

Foundation snapshot Â· 17 December 2026

| Agent | Status | Next checkpoint |
| --- | --- | --- |
| A0 | Foundation complete | Review P0 integrations against v1 |
| A1 | Reference-led visual redesign complete. Shared contour artwork added to landing, onboarding and workspace backgrounds. Typecheck, lint and production build passed. Earlier 6 browser scenarios passed. | A2 digital-twin/calendar wrappers ready. A3 API adapter, area and inventory integration pending. Crop weather risk remains unassessed. See frontend/README.md. |
| A2 | Interactive `FarmDigitalTwin` implemented in `frontend/src/features/farm/` with schematic SVG plot map, 6 demo crops + arbitrary API crops, status legend, Framer Motion transitions, simulated risk badges, loading/empty states, and fixture loader (`demo.ts`). Reusable 7/14-day harvest calendar and Recharts capacity/net views implemented from shared API types and frozen fixtures. Typecheck/build passed; farm module has 4 unit/SSR tests. | A1 can mount `FarmDigitalTwin` in `FarmTwinSlot` and `HarvestCalendar` in the calendar integration slot, passing the latest optimizer result, farm, markets and weather. |
| A3 | Farm, crop, resource, market, plan and simulation persistence is live on SQLite. DynamoDB uses the same repository. Optimizer and intelligence routes stay 501 until A4 and A5 register. Pytest: 27 passed. Swagger checked locally. | A4 and A5 register their ports. DynamoDB table must exist with pk/sk string keys before AWS deployment. |
| A4 | Reference outputs ready | Test constraints and simulation arithmetic |
| A5 | Weather, market, LangGraph state, and Bedrock foundation implemented in `backend/app/intelligence/`. Verified 16 mocked unit tests (`unittest`) covering Open-Meteo, AGMARKNET, winter scenarios, caching, failures, and grounded fallback. | Build full LangGraph workflow; wire to A3 endpoints and A4 outputs once ready. Add `httpx`/`boto3`/`langgraph` pins with A3 if live/AWS adapters are enabled in runtime container. |
| A3 | Health live locally, other routes stubbed | Implement repository and farm CRUD |
| A4 | Daily CP-SAT optimizer and independent lot simulator verified. Six optimizer tests passed. Demo full-harvest optimum is INR 166,000 net. | Add dated crisis overrides and agree on allocation attribution with A0/A3. Assumptions and results in backend/app/optimizer/README.md. |
| A5 | Synthetic inputs ready | Implement adapters and evidence-based explanations |
| A6 | Local SQLite Docker image, Compose, CI, and AWS templates are ready. No cloud resources were created. | Human approval before any Beanstalk, Amplify, DynamoDB, S3, or Bedrock setup. |

The rows describe repository readiness. No agent implementation work is running. No P0 feature is signed off. P1 remains parked.

Verified 20 Pytest cases, TypeScript contract drift check, production frontend build, one Playwright smoke test with Edge and Compose configuration parsing. Docker services were not started. No cloud resources were deployed. HTTPX warns about the test client's deprecated app shortcut. Revisit the compatible FastAPI, Starlette and HTTPX pins together before production.

When updating your row include status, verification and blockers. Record integration decisions below the table.

A3: `HARVESTCLOCK_REPOSITORY=sqlite` is the local default. `dynamodb` reads `HARVESTCLOCK_TABLE`, region and `DYNAMODB_ENDPOINT_URL` from the environment and never from source. New farms and crops get UUID ids. The seeded Hooghly farm keeps fixture ids (`wb-01`, crop ids, `plan-1`). A4 calls `register_optimizer` and A5 calls `register_intelligence` in `backend/app/api/integrations.py`. The API stores their plans and simulations. It does not solve or explain them.

A6: Local Compose and the API image stay on SQLite. Cloud templates live in `infra/aws/` and are not applied. CI does not receive AWS credentials.
