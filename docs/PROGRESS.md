# Progress

Foundation snapshot · 17 December 2026

| Agent | Status | Next checkpoint |
| --- | --- | --- |
| A0 | Foundation complete | Review P0 integrations against v1 |
| A1 | Visual redesign complete. Typecheck, lint, production build and 6 browser scenarios passed. Landing, dashboard, crops and onboarding inspected at desktop, tablet and mobile sizes. | A2 digital-twin/calendar wrappers ready. A3 API adapter, area and inventory integration pending. Crop weather risk remains unassessed. See frontend/README.md. |
| A2 | Fixtures ready | Link SVG plots to dated calendar rows |
| A3 | Health live locally, other routes stubbed | Implement repository and farm CRUD |
| A4 | Reference outputs ready | Test constraints and simulation arithmetic |
| A5 | Weather, market, LangGraph state, and Bedrock foundation implemented in `backend/app/intelligence/`. Verified 16 mocked unit tests (`unittest`) covering Open-Meteo, AGMARKNET, winter scenarios, caching, failures, and grounded fallback. | Build full LangGraph workflow; wire to A3 endpoints and A4 outputs once ready. Add `httpx`/`boto3`/`langgraph` pins with A3 if live/AWS adapters are enabled in runtime container. |
| A6 | Local smoke checks ready | Expand CI and walkthrough coverage |

The rows describe repository readiness. No agent implementation work is running. No P0 feature is signed off. P1 remains parked.

Verified 20 Pytest cases, TypeScript contract drift check, production frontend build, one Playwright smoke test with Edge and Compose configuration parsing. Docker services were not started. No cloud resources were deployed. HTTPX warns about the test client's deprecated app shortcut. Revisit the compatible FastAPI, Starlette and HTTPX pins together before production.

When updating your row include status, verification and blockers. Record integration decisions below the table.
