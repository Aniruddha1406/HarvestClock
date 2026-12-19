# Progress

Foundation snapshot Â· 17 December 2026

| Agent | Status | Next checkpoint |
| --- | --- | --- |
| A0 | Prompt 14 integration follow-up wired independent simulation outcomes, startup registration, backend farm edits, stale calendar review, and crisis draft approval. | Assistant chat still needs farm-evidence retrieval and a conversational workflow. Live AGMARKNET verification requires configured credentials. |
| A1 | Landing farm preview loads demonstration fixtures independently of workspace mode. Winter Crisis UI, simulator route, dashboard entry, API client, and plan approval integration implemented. | Verify simulation contract overrides and detailed per-strategy outputs; complete AI Assistant LangGraph integration. |
| A2 | Interactive `FarmDigitalTwin` and reusable 7/14-day harvest calendar are mounted. The calendar uses shared optimizer result, farm, markets and weather types with frozen demo responses; custom edits show an explicit no-plan state. Farm twin includes six demo crops, plot status, loading/empty states and fixture support. Typecheck/build passed; farm module has four unit/SSR tests. | Connect new backend optimizer results to the frontend service when the optimizer API is available. |
| A3 | Integrated CP-SAT optimizer, decision simulator, Open-Meteo weather adapter, AGMARKNET market intelligence, and plan persistence/approval into FastAPI (`POST /optimize`, `POST /simulate`, `POST /crisis/replan`, `GET /weather/{farm_id}`, `GET /markets/{farm_id}`, `GET /plans/{id}`, `POST /plans/{id}/approve`) using `run_in_threadpool` for non-blocking execution; replaced fixture-backed frontend services in `frontend/src/services/api.ts` with real API calls. Verified 71 pytest cases + frontend typecheck/lint/build. | Assistant chat endpoint (`/api/v1/assistant/chat`) remains stubbed pending LangGraph workflow wiring. |
| A1 | Simulator route, dashboard entry, explicit API client, input controls, three cards and net-return chart implemented. Typecheck and lint passed. | Simulation contract needs override inputs and detailed per-strategy outputs. Registered backend adapter and local farm synchronization are pending. See frontend/src/features/simulation/README.md. |
| A2 | Interactive `FarmDigitalTwin` implemented in `frontend/src/features/farm/` with schematic SVG plot map, 6 demo crops + arbitrary API crops, status legend, Framer Motion transitions, simulated risk badges, loading/empty states, fixture loader (`demo.ts`), and integration docs (`README.md`). Verified `typecheck`, `lint`, `build`, and 4 module unit/SSR tests (`plot-state.test.ts`). | Mount `FarmDigitalTwin` in A1 `FarmTwinSlot`; implement harvest calendar (`frontend/src/features/calendar/`) and charts (`frontend/src/components/charts/`). |
| A3 | Farm, crop, resource, market, plan and simulation persistence is live on SQLite. DynamoDB uses the same repository. Simulation now registers the A4 adapter at API startup and persists assumption-specific requests. Demo simulations return the seeded result for matching requests, and live/simulate missing quotes return 422. | Wire live intelligence registration and retain a response shape for rich infeasible comparisons. DynamoDB table must exist with pk/sk string keys before AWS deployment. |
| A5 | Weather, market, LangGraph state, and Bedrock foundation implemented in `backend/app/intelligence/`. Verified 16 mocked unit tests (`unittest`) covering Open-Meteo, AGMARKNET, winter scenarios, caching, failures, and grounded fallback. | Build full LangGraph workflow; wire to A3 endpoints and A4 outputs once ready. Add `httpx`/`boto3`/`langgraph` pins with A3 if live/AWS adapters are enabled in runtime container. |
| A3 | Health live locally, other routes stubbed | Implement repository and farm CRUD |
| A4 | Added in-memory Winter Crisis replanning for eight configurable one-day events, actual opening inventory and same-scenario comparison. | The v1 crisis route still uses its earlier adapter. Its contract lacks actual inventory, completed activities and the comparison response. |
| A5 | `MarketReport.compare` ranks feasible full-lot sales in integer paise using dated quotes, remaining truck capacity, demand, and scenario costs. Overrides leave the normalized `MarketReport.markets` optimizer input intact. | Connect a comparison endpoint and UI through the API and contract owners when needed. |
| A6 | Local SQLite Docker image, Compose, CI, and AWS templates are ready. No cloud resources were created. | Human approval before any Beanstalk, Amplify, DynamoDB, S3, or Bedrock setup. |

The rows describe repository readiness. No agent implementation work is running. No P0 feature is signed off. P1 remains parked.

Verified 20 Pytest cases, TypeScript contract drift check, production frontend build, one Playwright smoke test with Edge and Compose configuration parsing. Docker services were not started. No cloud resources were deployed. HTTPX warns about the test client's deprecated app shortcut. Revisit the compatible FastAPI, Starlette and HTTPX pins together before production.

When updating your row include status, verification and blockers. Record integration decisions below the table.

A3: `HARVESTCLOCK_REPOSITORY=sqlite` is the local default. `dynamodb` reads `HARVESTCLOCK_TABLE`, region and `DYNAMODB_ENDPOINT_URL` from the environment and never from source. New farms and crops get UUID ids. The seeded Hooghly farm keeps fixture ids (`wb-01`, crop ids, `plan-1`). A4 calls `register_optimizer` and A5 calls `register_intelligence` in `backend/app/api/integrations.py`. The API stores their plans and simulations. It does not solve or explain them.

A6: Local Compose and the API image stay on SQLite. Cloud templates live in `infra/aws/` and are not applied. CI does not receive AWS credentials.

Simulation responses now include a required status on each strategy. Feasible strategies retain their flat paise totals. Infeasible strategies carry a reason and omit totals. Clients should check status before reading totals. Weather and market provenance includes source, freshness, available timestamps, and explicit fallback status.

For the backend Playwright journey, start FastAPI with a fresh SQLite path and set both `HARVESTCLOCK_E2E_BACKEND` and `VITE_API_BASE_URL` to its origin before running Playwright. These checks write test farms and change the seeded demo farm.

Integration follow-up verified 80 backend tests and 10 Edge Playwright tests, including both backend journeys and the 375px visual check. Frontend lint, type checking, contract drift check, and production build passed. The live Open-Meteo request succeeded. AGMARKNET returned 503 because credentials were unavailable.

Dashboard weather requests now use the saved farm coordinates with the location_live query parameter. Open-Meteo failures are shown explicitly. Locally edited demo farms need backend onboarding to use their own coordinates.

A5 added the local LangGraph planning workflow, SQLite approval checkpoints, mock explanations and configurable Bedrock Converse. See docs/BEDROCK_SETUP.md for the Python interface and activation steps.

A0: Regenerated `contracts/openapi.yaml` from FastAPI after weather and market live-query parameters were added. Verified the OpenAPI contract test and full backend suite: 96 tests pass.

Planning API now runs the LangGraph workflow and identifies the explanation provider. Crisis comparisons evaluate both schedules under one disruption. The backend simulator accepts explicit price, labour, storage and loss scenarios.

Winter Crisis now offers plain-language disruption choices, allows dates through crop windows, and reports when a crop has no scheduled sales. Replanning uses the saved market snapshot when available and labels forward price and demand assumptions.

A0/A1/A3/A6 added the Waste-to-Value workspace, farm-scoped journal storage and focused API coverage. The internal workspace routes leave the frozen shared contract intact. Demo journals use browser storage. Guidance is source-linked and collection examples are fictional.

Waste Journal entries now let farmers save their material condition after recording a batch. The guidance refreshes after save, and the summary separately counts discarded material.

Waste-to-Value includes source-attributed YouTube tutorials for dry leaves, garden trimmings and produce scraps when the recorded condition supports composting.
\nWaste-to-Value replaces English links with Hindi video previews for supported dry leaves and produce scraps. Videos are labelled as material-level tutorials until specific crop matches can be verified.

Waste-to-Value now shows multiple language-labelled video previews by material. Hindi, Bengali and English are represented where matching clips were found.

Waste Journal crop selection uses the active farm crop list and offers a custom material option.

The Waste Journal accepts decimal kilograms to the nearest gram and keeps totals at the same precision.

Waste Journal includes a sourced compost lifecycle, eligible unsold produce market checks, and optional grounded Bedrock summaries in Backend Mode. Collection examples were removed.

Waste Journal previews sale and compost portions and ranks eligible dated quotes by estimated net return with user-entered costs and spoilage. Manually entered residue offers remain separate from produce market observations.

The unsold-produce split planner now displays the existing compost lifecycle and video thumbnails after the farmer confirms a suitable compost portion.

Saved Waste Journal splits persist planned sale and compost quantities separately from confirmed amounts. Totals count only actuals for split batches.

Waste sale comparisons use a live-only AGMARKNET route in Backend Mode, require opt-in for demonstration quotes, and show other eligible buyer offers and exclusion reasons.

Frontend lint verification passed with zero warnings. Separated shared helpers from component exports and derived waste-market loading from request state. Typecheck and production build passed.

JWT account and private farm access implemented. See [authentication setup and legacy farm migration](AUTHENTICATION.md). Verified with the backend suite and Edge onboarding, sign-out, login, and demo journeys. Existing ownerless profiles require verified assignment, and deployed origin and cookie compatibility remain open.

Account links are visible in the landing header and the demo workspace toolbar.
