# HarvestClock

*Every crop has a window. Every harvest has a price.*

WinterHacks · Built for Winter, Runs on AWS.

This foundation includes a West Bengal fixture preview, a working health route and 15 contract stubs. The example plans are hand-authored demo data. No AWS account, keys or live feeds are required.

Start with [agent rules](AGENTS.md), [product](docs/PRODUCT.md), [architecture](docs/ARCHITECTURE.md), [tasks](docs/TASKS.md) and [progress](docs/PROGRESS.md). Shared artifacts include [OpenAPI](contracts/openapi.yaml), [demo fixtures](contracts/fixtures/README.md), [Pydantic](backend/app/models/v1.py) and [TypeScript](frontend/src/types/api.ts).

For private farm accounts, see [authentication setup and legacy farm migration](docs/AUTHENTICATION.md).

## Local setup

Use Python 3.12 and Node 22 with npm. Run PowerShell commands from the repository root. On Unix use .venv/bin/python, npm and npx. The example environment lists optional settings. Compose reads a root .env automatically. For native runs set variables in your shell.

Terminal one

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r tests/requirements.txt
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --reload
```

Terminal two

```powershell
Set-Location frontend
npm.cmd ci
npm.cmd run dev
```

Open [farm preview](http://localhost:5173), [Swagger](http://localhost:8000/docs) or [health](http://localhost:8000/api/v1/health). The preview reads the checked-in farm even when the API is offline.

For local Docker development run `docker compose up` from the root. Both services install dependencies on startup. Stop with `docker compose down`.

## Verification

```powershell
.\.venv\Scripts\python.exe -m pytest -q
docker compose config --quiet
Set-Location frontend
npm.cmd run contracts -- --check
npm.cmd run build
npx.cmd playwright install chromium
npm.cmd run e2e
```

Playwright starts Vite automatically or reuses port 5173. With installed Edge, skip the Chromium download and set `$env:PW_CHANNEL='msedge'` before the test.

## Approved contract updates

After A0 review, edit the models and routes together. From root run

```powershell
.\.venv\Scripts\python.exe -m contracts.export
Set-Location frontend
npm.cmd run contracts
```

Update affected fixtures, rerun verification and review generated diffs. Replace the corresponding 501 test expectation as each operation goes live. No cloud provisioning is part of this setup.
