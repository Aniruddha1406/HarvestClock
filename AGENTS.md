# HarvestClock contributor agreement

Read the relevant documentation and contracts before starting. Begin with README.md, docs/PRODUCT.md, docs/ARCHITECTURE.md, docs/TASKS.md, docs/PROGRESS.md and contracts/openapi.yaml.

## Ownership

| Agent | Responsibility | Assigned paths |
| --- | --- | --- |
| A0 | Architecture, contracts and integration | root documentation, docs/, contracts/, backend/app/models/, frontend/src/types/ |
| A1 | Pages, navigation and shared UI | frontend/ tooling and dependencies, src/main.tsx, src/index.css, src/components/, src/pages/, src/hooks/, src/services/, src/features/{simulation,markets,crisis}/ under frontend/ |
| A2 | Farm visualization, calendar and charts | frontend/src/features/{farm,calendar}/ and frontend/src/components/charts/ |
| A3 | APIs, persistence and database | backend/app/{api,database}/, backend/app/main.py, backend/requirements.txt |
| A4 | Optimization, simulation and crisis algorithm | backend/app/optimizer/ |
| A5 | Weather, markets, LangGraph and Bedrock | backend/app/intelligence/ and datasets/ |
| A6 | Infrastructure, deployment and QA | infra/, tests/, frontend/e2e/, frontend/playwright.config.ts, docker-compose.yml, .env.example, .github/workflows/ |

Specific subdirectories override broader assignments. Each agent may edit their own row in docs/PROGRESS.md and add tests within their module. Coordinate central dependency changes with A1 or A3. Route shared API signature edits through A0 and A3.

## Mandatory rules

- Work only within assigned directories and files.
- Inspect existing code before writing.
- Do not regenerate working implementations.
- Do not change shared contracts without approval from A0 and the project lead. Regenerate derived files only after approval.
- Never commit credentials.
- Never misrepresent demo data as live data.
- Run relevant tests before claiming completion.
- Report changed files, tests and known blockers.
- Update the assigned task status in docs/PROGRESS.md.
- Keep final responses concise.
- Keep P1 and stretch work parked until every P0 acceptance gate passes. No cloud deployment during foundation work.
