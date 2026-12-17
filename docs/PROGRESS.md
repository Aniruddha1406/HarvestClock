# Progress

Foundation snapshot Â· 17 December 2026

| Agent | Status | Next checkpoint |
| --- | --- | --- |
| A0 | Foundation complete | Review P0 integrations against v1 |
| A1 | Reference-led visual redesign complete; simulator route, dashboard entry, explicit API client, controls, three strategy cards and net-return chart implemented. Typecheck/lint/build passed; earlier six browser scenarios passed. | Simulation contract needs override inputs and detailed per-strategy outputs. Registered backend adapter and local farm synchronization are pending. See frontend/README.md and frontend/src/features/simulation/README.md. |
| A2 | Interactive `FarmDigitalTwin` and reusable 7/14-day harvest calendar are mounted. The calendar uses shared optimizer result, farm, markets and weather types with frozen demo responses; custom edits show an explicit no-plan state. Farm twin includes six demo crops, plot status, loading/empty states and fixture support. Typecheck/build passed; farm module has four unit/SSR tests. | Connect new backend optimizer results to the frontend service when the optimizer API is available. |
| A3 | Integrated CP-SAT optimizer, decision simulator, Open-Meteo weather adapter, AGMARKNET market intelligence, and plan persistence/approval into FastAPI (`POST /optimize`, `POST /simulate`, `POST /crisis/replan`, `GET /weather/{farm_id}`, `GET /markets/{farm_id}`, `GET /plans/{id}`, `POST /plans/{id}/approve`) using `run_in_threadpool` for non-blocking execution; replaced fixture-backed frontend services in `frontend/src/services/api.ts` with real API calls. Verified 71 pytest cases + frontend typecheck/lint/build. | Assistant chat endpoint (`/api/v1/assistant/chat`) remains stubbed pending LangGraph workflow wiring. |
| A1 | Simulator route, dashboard entry, explicit API client, input controls, three cards and net-return chart implemented. Typecheck and lint passed. | Simulation contract needs override inputs and detailed per-strategy outputs. Registered backend adapter and local farm synchronization are pending. See frontend/src/features/simulation/README.md. |
| A2 | Interactive `FarmDigitalTwin` implemented in `frontend/src/features/farm/` with schematic SVG plot map, 6 demo crops + arbitrary API crops, status legend, Framer Motion transitions, simulated risk badges, loading/empty states, fixture loader (`demo.ts`), and integration docs (`README.md`). Verified `typecheck`, `lint`, `build`, and 4 module unit/SSR tests (`plot-state.test.ts`). | Mount `FarmDigitalTwin` in A1 `FarmTwinSlot`; implement harvest calendar (`frontend/src/features/calendar/`) and charts (`frontend/src/components/charts/`). |
| A3 | Farm, crop, resource, market, plan and simulation persistence is live on SQLite. DynamoDB uses the same repository. Simulation now registers the A4 adapter at API startup and persists assumption-specific requests. Demo simulations return the seeded result for matching requests, and live/simulate missing quotes return 422. | Wire live intelligence registration and retain a response shape for rich infeasible comparisons. DynamoDB table must exist with pk/sk string keys before AWS deployment. |
| A5 | Weather, market, LangGraph state, and Bedrock foundation implemented in `backend/app/intelligence/`. Verified 16 mocked unit tests (`unittest`) covering Open-Meteo, AGMARKNET, winter scenarios, caching, failures, and grounded fallback. | Build full LangGraph workflow; wire to A3 endpoints and A4 outputs once ready. Add `httpx`/`boto3`/`langgraph` pins with A3 if live/AWS adapters are enabled in runtime container. |
| A3 | Health live locally, other routes stubbed | Implement repository and farm CRUD |
| A4 | Whole-farm decision simulation, batch inventory and independent schedule replay implemented. Replan now applies worker, truck, storage and weather crisis limits on the event day and creates a new plan; simulation validates crop, market and quote availability before solving. 68 pytest cases pass. | API integration needs a representation for infeasible simulation alternatives. |
| A5 | Synthetic inputs ready | Implement adapters and evidence-based explanations |
| A6 | Local SQLite Docker image, Compose, CI, and AWS templates are ready. No cloud resources were created. | Human approval before any Beanstalk, Amplify, DynamoDB, S3, or Bedrock setup. |

The rows describe repository readiness. No agent implementation work is running. No P0 feature is signed off. P1 remains parked.

Verified 20 Pytest cases, TypeScript contract drift check, production frontend build, one Playwright smoke test with Edge and Compose configuration parsing. Docker services were not started. No cloud resources were deployed. HTTPX warns about the test client's deprecated app shortcut. Revisit the compatible FastAPI, Starlette and HTTPX pins together before production.

When updating your row include status, verification and blockers. Record integration decisions below the table.

A3: `HARVESTCLOCK_REPOSITORY=sqlite` is the local default. `dynamodb` reads `HARVESTCLOCK_TABLE`, region and `DYNAMODB_ENDPOINT_URL` from the environment and never from source. New farms and crops get UUID ids. The seeded Hooghly farm keeps fixture ids (`wb-01`, crop ids, `plan-1`). A4 calls `register_optimizer` and A5 calls `register_intelligence` in `backend/app/api/integrations.py`. The API stores their plans and simulations. It does not solve or explain them.

A6: Local Compose and the API image stay on SQLite. Cloud templates live in `infra/aws/` and are not applied. CI does not receive AWS credentials.
