# Architecture and integration boundaries

## Current foundation

Vite serves a React and Tailwind fixture preview. FastAPI serves Swagger at /docs and the v1 contract at /openapi.json. GET /api/v1/health checks process liveness. Other routes validate inputs and return 501. No persistence or external services are connected.

Pydantic v2 models in backend/app/models/v1.py and explicit routes in backend/app/api/v1.py define the wire format. Export the OpenAPI 3.1 snapshot, then derive frontend/src/types/api.ts. Use components["schemas"]["Farm"] for DTOs and operations["optimize"] for the full operation. Keep operation IDs stable because fixtures use them. Add compatible changes within v1 after approval. Breaking changes require a new version prefix and migration plan.

## Planned P0 flow

- A1 owns the typed HTTP client, navigation, error states and shared shadcn/ui primitives. Explicit fixture mode reads local JSON. Never silently replace failed live calls with synthetic values. A2 renders SVG, Framer Motion interactions and Recharts views from the same state.
- A3 routes load farm snapshots through a repository. Start with an in-memory adapter, then DynamoDB with farm partition keys and distinct crop, resource and plan records. Approval conditionally updates a draft for its owning farm. Repeating approval returns the approved plan. Replanning creates a new ID and preserves the prior plan.
- A5 normalizes Open-Meteo and AGMARKNET/data.gov.in or labelled demo observations. A4 receives frozen inputs and no network clients. OR-Tools CP-SAT should maximize total sale proceeds less operating and storage costs, inside inclusive windows and horizon. Constrain harvest by workers, sales by truck and market demand, nightly inventory by storage and expenditure by budget. Split lots in whole kg. Report infeasibility explicitly.
- A5 uses LangGraph to assemble evidence and request a Bedrock explanation. Validate against AIExplanation, keep numerical results authoritative and fall back to deterministic reasons. Explanations must inherit demo disclosure.
- Future AWS target is Amplify for UI, Elastic Beanstalk with Docker for API, DynamoDB for records and S3 for dated input snapshots. EventBridge schedules Lambda refreshes. CloudWatch captures latency, provider failures and solver status. A6 gates GitHub Actions on build, schema drift, Pytest and Playwright. No resources provisioned.

## Wire conventions

All paths below /api/v1 use JSON. IDs are opaque. Dates are ISO YYYY-MM-DD in Asia/Kolkata. Use integer kilograms and integer INR paise, 100 paise per rupee. Convert for display only. Net may be negative. Remaining money fields are nonnegative. Keep arithmetic within the JavaScript safe integer range.

Farm creation starts empty. PUT replaces a crop or the complete resource bundle including storage. DELETE crop returns the remaining farm. Creation of farms and crops returns 201. Other successes return 200. Use 422 for input validation, 404 for missing entities and 409 for conflicting state or infeasible constraints. Clients should handle FastAPI detail errors.

Planning includes both endpoints of the date range. A sale after harvest occupies storage for the intervening nights. Simulation compares the entire selected lot independently. Now sells today, wait harvests and sells on compare_day, store harvests today and sells on compare_day. Crisis events last one local day. Empty affected_crop_ids means farm-wide. unavailable_pct reduces workers, truck or storage capacity, or harvestable quantity for weather events. Round remaining capacity down. Demo provenance applies to the entire enclosing response or its tagged children. Resource data inherits farm provenance.
