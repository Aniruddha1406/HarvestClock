# HarvestClock infrastructure

Local development uses SQLite and does not call AWS. Cloud files in `infra/aws/` are templates. Applying them creates billable resources and needs a separate approval.

## Local

From the repository root, with Docker installed:

```powershell
docker compose config --quiet
docker compose up
```

The API listens on http://127.0.0.1:8000 and the Vite app on http://127.0.0.1:5173. Compose sets `HARVESTCLOCK_REPOSITORY=sqlite`. Copy `.env.example` to `.env` only when you want to override those defaults. Do not put access keys in `.env`.

A production API image, still on SQLite unless the environment says otherwise:

```powershell
docker build -f infra/backend.Dockerfile -t harvestclock-api:local .
docker run --rm -p 127.0.0.1:8001:8000 harvestclock-api:local
```

Health check: http://127.0.0.1:8001/api/v1/health

The frontend production build is `npm run build` in `frontend/`, or:

```powershell
docker build -f infra/frontend.Dockerfile -t harvestclock-web:local .
```

`docker compose --profile build build web-build` uses that same Dockerfile. It does not start with a normal `docker compose up`.

## Continuous integration

`.github/workflows/ci.yml` runs Pytest on Python 3.12, frontend lint, typecheck, contract check and production build, then the backend Docker build. The workflow has no AWS credentials.

## Cloud shape

| Service | Intended use | Template |
| --- | --- | --- |
| Elastic Beanstalk | FastAPI container | `infra/backend.Dockerfile` |
| Amplify | React static site | `infra/aws/amplify.yml` |
| DynamoDB | Farm records, keys `pk` and `sk` | `infra/aws/dynamodb-table.json` |
| S3 | Dated datasets and reports in `harvestclock-data` | runtime policy |
| CloudWatch | Log group `/harvestclock/api` | runtime policy |
| Bedrock | Optional explanations with `amazon.nova-lite-v1:0` | off unless `HARVESTCLOCK_BEDROCK_ENABLED=true` |

Region target is `ap-south-1`. Bedrock model access is a separate account setting. If Nova Lite is not enabled there, explanations stay on the deterministic fallback and the API health check still works.

Instance role template: `infra/aws/iam/api-runtime.json`. Human deploy role template: `infra/aws/iam/deploy.json`. The deploy template allows the Elastic Beanstalk discovery calls AWS still requires on `*`. It does not grant `iam:*`, account administration, or a blanket S3 delete.

## Day 1 health deploy

Run these only after a person approves the account, region, and spend. They create a load-balanced environment.

```powershell
aws sts get-caller-identity --region ap-south-1
$stage = Join-Path $env:TEMP "harvestclock-api-src"
if (Test-Path $stage) { Remove-Item $stage -Recurse -Force }
New-Item -ItemType Directory -Path $stage | Out-Null
Copy-Item infra\backend.Dockerfile (Join-Path $stage "Dockerfile")
Copy-Item .dockerignore $stage
Copy-Item backend $stage\backend -Recurse
New-Item -ItemType Directory -Path $stage\contracts | Out-Null
Copy-Item contracts\fixtures $stage\contracts\fixtures -Recurse
Set-Location $stage
eb init harvestclock-api --platform docker --region ap-south-1
eb create harvestclock-api-dev --single
eb status
```

Open the environment URL from `eb status` and request `/api/v1/health`. Expect `{"status":"ok","version":"v1"}`.

`--single` avoids a second load balancer when the platform allows a single instance. Set the environment to `HARVESTCLOCK_REPOSITORY=sqlite` for this first check so DynamoDB is not required. Stop it with `eb terminate harvestclock-api-dev` when the demo is finished.

Attach `harvestclock-api-runtime` to the instance profile before switching `HARVESTCLOCK_REPOSITORY` to `dynamodb`. Create the table first:

```powershell
aws dynamodb create-table --cli-input-json file://infra/aws/dynamodb-table.json --region ap-south-1
aws s3 mb s3://harvestclock-data --region ap-south-1
aws logs create-log-group --log-group-name /harvestclock/api --region ap-south-1
```

Amplify: create the app in the console, set the build spec to `infra/aws/amplify.yml`, and set `VITE_API_BASE_URL` to the Beanstalk origin. Add the Amplify frontend origin to the API's `CORS_ORIGINS`. Configure signing and cookie settings using the [authentication setup](../docs/AUTHENTICATION.md).

## Cost and blockers

- A running Beanstalk instance is the main cost, on the order of a small Linux instance for as long as it stays up. Terminate the environment after the demo.
- DynamoDB on-demand, S3, and CloudWatch logs stay small for the fixture farm. Bedrock charges per invocation only when it is enabled.
- A NAT gateway is not part of this setup. Do not add one for the demo.
- This workspace had no approved cloud deploy. CI and the local image do not need credentials.
- The runtime role names a fixed table, bucket, log group, and model. Rename those ARNs if the account uses different names.
- The first Beanstalk create can still fail closed if the account cannot pass the service roles. That is a permissions check, not a reason to grant administrator access.
