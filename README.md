<div align="center">

# 🌱 HarvestClock

### *Every crop has a window. Every harvest has a price.*

[![React 19](https://img.shields.io/badge/React-19-61DAFB?style=for-the-badge&logo=react&logoColor=white)](https://react.dev/)
[![TypeScript](https://img.shields.io/badge/TypeScript-5.8-3178C6?style=for-the-badge&logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-Python_3.12-009688?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![OR-Tools](https://img.shields.io/badge/Google_OR--Tools-CP--SAT-4285F4?style=for-the-badge&logo=google&logoColor=white)](https://developers.google.com/optimization)
[![AWS Bedrock](https://img.shields.io/badge/AWS_Bedrock-Mantle-FF9900?style=for-the-badge&logo=amazon-aws&logoColor=white)](https://aws.amazon.com/bedrock/)
[![Tailwind CSS](https://img.shields.io/badge/Tailwind_CSS-4-06B6D4?style=for-the-badge&logo=tailwindcss&logoColor=white)](https://tailwindcss.com/)
[![SQLite](https://img.shields.io/badge/SQLite%20%2F%20DynamoDB-Storage-003B57?style=for-the-badge&logo=sqlite&logoColor=white)](https://www.sqlite.org/)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?style=for-the-badge&logo=docker&logoColor=white)](https://www.docker.com/)

**Team ClaudeNChill · WinterHacks · Built for Winter, Runs on AWS**

*Constraint-aware winter harvest planning, live mandi intelligence, crisis replanning, smart irrigation, and AI-grounded farm advisories.*

[Architecture](#-system-architecture) · [Features](#-key-features) · [Setup Guide](#-getting-started) · [API Reference](#-api-reference) · [Docs](docs/ARCHITECTURE.md)

</div>

---

## 📋 Table of Contents

- [Overview](#-overview)
- [The Problem](#-the-problem)
- [Our Solution](#-our-solution)
- [System Architecture](#-system-architecture)
- [Key Features](#-key-features)
- [Optimization & Intelligence Engine](#-optimization--intelligence-engine)
- [Tech Stack](#-tech-stack)
- [Project Structure](#-project-structure)
- [Getting Started](#-getting-started)
- [Environment Variables](#-environment-variables)
- [API Reference](#-api-reference)
- [Pages & Routes](#-pages--routes)
- [How to Use (Step-by-Step)](#-how-to-use-step-by-step)
- [Verification & Testing](#-verification--testing)
- [Approved Contract Updates](#-approved-contract-updates)
- [Why HarvestClock?](#-why-harvestclock)
- [Documentation & Team](#-documentation--team)

---

## 🌐 Overview

Built by **Team ClaudeNChill** for **WinterHacks**, **HarvestClock** is a full-stack winter farm planning and decision-support platform. It combines **integer constraint optimization (Google OR-Tools CP-SAT)**, **live weather forecasts (Open-Meteo)**, **regional mandi prices (AGMARKNET / data.gov.in)**, **Smart Winter Irrigation**, **Waste-to-Value composting guidance**, and **grounded AI advisories (Amazon Bedrock Mantle)** inside one responsive workspace.

Every number in HarvestClock respects real-world precision: **Asia/Kolkata (`IST`) calendar dates**, **whole kilograms (`kg`)**, and **integer INR paise** — with explicit provenance labels distinguishing **live feeds** from **demo fixtures**.

> **💡 Key Note:** You can explore the West Bengal demonstration preview (`wb-01`) offline with **no AWS account, API keys, or live feeds required**. Enable Open-Meteo, AGMARKNET, and Bedrock Mantle optionally via `.env`.

---

## 🚨 The Problem

<div align="center">

| Problem | Impact |
| --- | --- |
| ❄️ **Winter weather shocks** | Frost, cold waves, dense fog, and reduced daylight shrink harvest windows and damage sensitive crops |
| 📉 **Volatile mandi prices** | Selling on the wrong day or wrong market erodes net returns after transport and storage costs |
| 👷 **Tight farm resources** | Workers, daily truck capacity, cold storage, and operating budgets must be balanced across overlapping crops |
| 🚨 **Manual crisis replanning** | A sudden worker shortage, truck breakdown, or frost event forces guesswork across the whole schedule |
| 💧 **Unscheduled winter irrigation** | Over- or under-watering wastes water and risks root/fungal stress during colder months |
| 🌿 **Unused crop residue & unsafe spraying** | Healthy residue gets wasted while spraying near harvest or before rain causes wash-off and residue risks |

</div>

---

## 💡 Our Solution

HarvestClock unifies farm operations around **three integrated pillars**:

```
┌──────────────────────────────────────────────────────────────────────┐
│                           HARVESTCLOCK                               │
├────────────────────┬────────────────────┬────────────────────────────┤
│  ⚙️ OPTIMIZER      │  🌦️ INTELLIGENCE   │   🌱 FARM READINESS        │
│                    │                    │                            │
│ • OR-Tools CP-SAT  │ • Open-Meteo live  │ • Smart Winter Irrigation  │
│ • Multi-crop daily │   weather & alerts │ • Waste-to-Value compost   │
│   scheduling       │ • AGMARKNET live   │   & split planner          │
│ • Decision         │   mandi prices     │ • Proactive weather, PHI   │
│   Simulator        │ • Bedrock Mantle   │   & spray-safety alerts    │
│ • Winter Crisis    │   grounded Q&A     │ • Interactive Farm Digital │
│   replanning       │   (EN / HI / BN)   │   Twin & Harvest Calendar  │
└────────────────────┴────────────────────┴────────────────────────────┘
```

---

## 🏗 System Architecture

```mermaid
flowchart LR
    UI["React 19 + TypeScript + Vite\n(Tailwind CSS 4 · Recharts · Framer Motion)"]
    API["FastAPI Backend (v1)\nAuth · Farms · Plans · Advisories"]
    OPT["Google OR-Tools CP-SAT\nOptimizer · Simulator · Crisis Replan"]
    INT["Intelligence Layer\nOpen-Meteo · AGMARKNET · Advisory Rules"]
    LLM["AWS Bedrock Mantle\n(Optional · Fallback to Rules/Mock)"]
    IRR["Smart Winter Irrigation\nETc & Soil Moisture Engine"]
    DB["Repository Layer\nSQLite (local) / DynamoDB (AWS)"]

    UI -->|REST / JSON| API
    API --> OPT
    API --> INT
    API --> IRR
    API --> DB
    INT --> LLM
```

---

## ✨ Key Features

- **📊 Command Centre Dashboard** — Live net returns snapshot, operating budget, **Winter Watch** forecast with selectable locations, interactive **Farm Digital Twin**, and proactive **Today's Farm Advisories**.
- **🌾 My Farm Management** — Create and edit crop lots (quantities, harvest windows, worker productivity) and farm resources (workers, truck capacity, cold storage, operating budget), plus quick **Extend windows (+14d)** for testing.
- **📅 Harvest Calendar & Saved Plans** — 7- and 14-day schedule grid with daily worker, truck, and storage charts; generate named plans, search/sort/compare up to 3 plans side-by-side, record daily harvest carryover, and delete saved plans with inline confirmation.
- **🎛️ Harvest Simulator** — Compare **Harvest Now**, **Wait**, and **Harvest & Store** strategies side-by-side with overrides for quantity, price, labour, storage cost, and weather loss — synced with the active Harvest Calendar plan.
- **🏪 Live Markets (AGMARKNET)** — Displays regional mandi quotes from `data.gov.in` / AGMARKNET (with automatic district → state → national broadening when a district has no records) and transparent fallback to labelled demo fixtures.
- **❄️ Winter Crisis Replanning** — Model one-day disruptions (**Worker shortage**, **Truck loss**, **Cold storage outage**, **Frost**, **Heavy rain**), compare **Original vs. Revised** schedules and estimated loss avoided, and save the revised plan to your history only once **approved**.
- **💧 Smart Winter Irrigation** — Crop- and soil-aware ETc & soil moisture calculator, 7-day irrigation calendar powered by Open-Meteo weather, plot management, and irrigation logs.
- **♻️ Waste-to-Value** — Composting guide and split planner turning healthy crop residues into next-season value.
- **🛡️ Proactive Advisories & Grounded AI Assistant** — Automatic weather-prep, Pre-Harvest Interval (PHI), pollinator-safety, and composting advisories, plus a multilingual (**English / हिन्दी / বাংলা**) **AI Assistant** powered by **Amazon Bedrock Mantle** (with deterministic rules fallback).
- **🔐 Private Farm Accounts** — Optional authentication, registration, session management, and per-user farm isolation (see [AUTHENTICATION.md](docs/AUTHENTICATION.md)).

---

## ⚙️ Optimization & Intelligence Engine

1. **CP-SAT Scheduler (`backend/app/optimizer/`)**
   - Models daily harvest quantities, worker assignments, overnight cold storage batches, truck dispatch limits, market demand caps, and operating budgets in **exact integer kg and paise**.
   - Supports baseline-vs-disrupted crisis comparison (`crisis.py`), strategy simulation (`simulator.py`), and profit accounting (`profit.py`).

2. **Weather & Winter Hazards (`backend/app/intelligence/weather.py`)**
   - Fetches Open-Meteo forecasts with caching and detects `frost`, `cold_wave`, `dense_fog`, and `reduced_daylight` hazard signals.

3. **Market Intelligence (`backend/app/intelligence/market.py`)**
   - Parses AGMARKNET / `data.gov.in` arrival rates from INR/quintal to integer paise/kg, tracks provenance and freshness, and broadens empty district lookups to state/national scope.

4. **Advisory & Bedrock Mantle (`backend/app/intelligence/advisory.py`, `providers.py`)**
   - Deterministic agronomy rules enforce safe guardrails (never inventing pesticide dosages or unverified prices).
   - **Amazon Bedrock Mantle** (`openai.gpt-oss-20b` via OpenAI-compatible endpoint) selects verified plan explanations and answers farmer questions in EN/HI/BN when configured.

---

## 🧰 Tech Stack

| Layer | Technologies |
| --- | --- |
| **Frontend** | React 19, TypeScript 5.8, Vite 6, React Router 7, Tailwind CSS 4, Framer Motion, Recharts, Lucide Icons |
| **Backend** | Python 3.12, FastAPI, Pydantic v2, Uvicorn, HTTPX, python-dotenv |
| **Optimization** | Google OR-Tools (CP-SAT solver) |
| **AI & Data** | Amazon Bedrock Mantle (optional), LangGraph workflow, Open-Meteo API, AGMARKNET (`data.gov.in`) |
| **Storage** | SQLite (default local), Amazon DynamoDB (optional cloud adapter) |
| **Testing & QA** | Pytest, Playwright (E2E), ESLint, `openapi-typescript`, Docker Compose |

---

## 📁 Project Structure

```text
HarvestClock/
├── backend/
│   ├── app/
│   │   ├── api/            # FastAPI routes (v1, auth, runtime wiring, optimizer adapter)
│   │   ├── database/       # Repository layer (SQLite & DynamoDB), seed loader
│   │   ├── intelligence/   # Weather, AGMARKNET markets, advisories, Bedrock Mantle & workflow
│   │   ├── irrigation/     # Smart Winter Irrigation engine, weather adapter, routes & tests
│   │   ├── models/         # Shared Pydantic v1 DTO contracts
│   │   ├── optimizer/      # OR-Tools CP-SAT scheduler, simulator, crisis replanner & tests
│   │   └── main.py         # App entrypoint, CORS & router registration
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── components/     # Shared UI, forms, visuals & charts
│   │   ├── features/       # calendar, crisis, farm, irrigation, markets, simulation
│   │   ├── pages/          # Landing, Onboarding, Dashboard, Farm, Markets, Simulator, Waste, Assistant, Account
│   │   ├── services/       # Typed API client & demo fixture loader
│   │   ├── types/          # Generated TypeScript OpenAPI types (api.ts)
│   │   └── main.tsx        # App router & shared workspace state
│   └── package.json
├── contracts/
│   ├── openapi.yaml        # Frozen OpenAPI specification
│   ├── export.py           # OpenAPI exporter
│   └── fixtures/           # Demo farm, weather, markets, plan & simulation fixtures
├── docs/                   # PRODUCT, ARCHITECTURE, AUTHENTICATION, BEDROCK_SETUP, TASKS, PROGRESS
├── infra/                  # AWS templates & local infrastructure config
├── tests/                  # Integration, auth, waste & contract tests
├── docker-compose.yml
└── .env.example
```

---

## 🚀 Getting Started

Use **Python 3.12** and **Node 22** with `npm`. Run PowerShell commands from the repository root (on Unix use `.venv/bin/python`, `npm`, and `npx`).

### Option A — Native Local Development

**Terminal 1 — Backend**

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r tests/requirements.txt
# Optional: enable Bedrock Mantle (requires OPENAI_API_KEY in .env)
$env:LLM_PROVIDER="mantle"
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```

**Terminal 2 — Frontend**

```powershell
Set-Location frontend
npm.cmd ci
npm.cmd run dev
```

Open:
- **App:** http://localhost:5173
- **Swagger Docs:** http://127.0.0.1:8000/docs
- **Health Check:** http://127.0.0.1:8000/api/v1/health

*(If port `8000` is occupied, start the backend with `--port 8001` and set `$env:VITE_API_BASE_URL="http://127.0.0.1:8001"` before `npm.cmd run dev`.)*

### Option B — Docker Compose

```powershell
docker compose up
```

Stop services with `docker compose down`.

---

## 🔑 Environment Variables

Copy `.env.example` to `.env` for optional integrations. Never commit credentials.

| Variable | Default / Example | Purpose |
| --- | --- | --- |
| `VITE_API_BASE_URL` | `http://localhost:8000` | Frontend base URL for backend API requests |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Allowed browser origins |
| `HARVESTCLOCK_REPOSITORY` | `sqlite` | Storage backend (`sqlite` or `dynamodb`) |
| `HARVESTCLOCK_SQLITE_PATH` | `data/harvestclock.sqlite` | Local SQLite database path |
| `DATA_GOV_IN_API_KEY` / `AGMARKNET_API_KEY` | *(empty)* | Enables live AGMARKNET mandi quotes |
| `AGMARKNET_RESOURCE_ID` | `9ef84268-d588-465a-a308-a864a43d0070` | data.gov.in resource ID |
| `LLM_PROVIDER` | `mock` | `mock`, `bedrock`, or `mantle` |
| `OPENAI_BASE_URL` | `https://bedrock-mantle.<region>.api.aws/v1` | Bedrock Mantle OpenAI-compatible base URL |
| `OPENAI_API_KEY` | *(empty)* | API key for Bedrock Mantle |
| `BEDROCK_MODEL_ID` | `openai.gpt-oss-20b` | Model ID used by Bedrock / Mantle |
| `AWS_REGION` | *(empty)* | AWS region (e.g. `ap-southeast-2` or `ap-south-1`) |

See [BEDROCK_SETUP.md](docs/BEDROCK_SETUP.md) for detailed Bedrock configuration.

---

## 📡 API Reference

### Core & Planning (`/api/v1`)
| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/api/v1/health` | Service health and version |
| `GET / POST` | `/api/v1/farms` | List / create farms |
| `GET` | `/api/v1/farms/{id}` | Get farm details |
| `POST / PUT / DELETE` | `/api/v1/farms/{id}/crops[/{crop_id}]` | Manage farm crop lots |
| `GET / PUT` | `/api/v1/farms/{id}/resources` | Manage workers, trucks, storage & budget |
| `GET` | `/api/v1/weather/{farm_id}` | Open-Meteo / demo forecast (supports `?latitude=&longitude=`) |
| `GET` | `/api/v1/markets/{farm_id}` | AGMARKNET / demo market quotes (`?markets_live=true`) |
| `POST` | `/api/v1/optimize` | Generate a CP-SAT harvest plan |
| `POST` | `/api/v1/simulate` | Compare Harvest Now / Wait / Harvest & Store |
| `POST` | `/api/v1/crisis/replan` | Model a one-day disruption & compare returns |
| `GET / DELETE` | `/api/v1/plans/{id}` | Retrieve or delete a saved plan |
| `POST` | `/api/v1/plans/{id}/approve` | Approve a draft or crisis-replanned schedule |
| `POST` | `/api/v1/plans/generate` | Generate a custom named plan with selected crops |
| `POST` | `/api/v1/plans/{id}/carryover` | Record actual harvest & reschedule unfinished kg |
| `GET` | `/api/v1/advisories/{farm_id}` | Proactive weather, spray-safety & composting advisories |
| `POST` | `/api/v1/assistant/chat` | Grounded multilingual farm Q&A |

### Smart Winter Irrigation (`/api/irrigation`)
| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/api/irrigation/reference` | Reference crops, soils, stages & methods |
| `GET` | `/api/irrigation/weather` | ET₀ / rain forecast for irrigation scheduling |
| `POST` | `/api/irrigation/calculate` | Single-day ETc & irrigation dose calculation |
| `GET / POST / DELETE` | `/api/irrigation/plots/{farm_id}[/{plot_id}]` | Manage irrigated plots |
| `GET / POST` | `/api/irrigation/logs/{farm_id}` | View / log completed irrigation cycles |
| `GET` | `/api/irrigation/dashboard/{farm_id}` | Combined 7-day irrigation dashboard & weather |

---

## 🗺 Pages & Routes

| Route | Page | Purpose |
| --- | --- | --- |
| `/` | Landing | Product overview & demo preview |
| `/onboarding` | Onboarding | 4-step farm setup (location, crops, resources, review) |
| `/login` · `/farms` | Account & Farms | Sign in and manage private farms |
| `/app/dashboard` | Dashboard | Net returns, Winter Watch, Farm Digital Twin & advisories |
| `/app/farm` | My Farm | Edit crops, windows (`+14d` test option) & resources |
| `/app/calendar` | Harvest Calendar | Generate, compare, approve, carryover & delete plans |
| `/app/simulator` | Simulator | Compare harvest strategies synced with the active plan |
| `/app/markets` | Markets | Regional AGMARKNET / demo prices & demand |
| `/app/irrigation` | Smart Irrigation | ETc calculator, plots, 7-day schedule & logs |
| `/app/crisis` | Winter Crisis | One-day disruption replanning & comparison |
| `/app/waste` | Waste-to-Value | Crop residue composting guide & split planner |
| `/app/assistant` | AI Assistant | Grounded multilingual chat powered by Bedrock Mantle |

---

## 🧭 How to Use (Step-by-Step)

1. **Start in Demo or Backend Mode** — Click **Open demo** for an instant West Bengal preview (`wb-01`), or **Sign in** / **Open backend workspace** to work with live data.
2. **Set Up Your Farm** — Add your crop lots, quantities, harvest windows, workers, truck capacity, cold storage, and operating budget.
3. **Review Proactive Advisories** — On the **Dashboard**, check **Winter Watch** (switch locations via the dropdown) and **Today's farm advisories** for frost, rain, spray-safety, and composting guidance.
4. **Generate & Compare Harvest Plans** — Open **Harvest Calendar**, generate a plan, inspect daily allocations, compare up to 3 saved plans, or delete unused plans.
5. **Stress-Test with Simulator & Winter Crisis** — Use **Simulator** to test any lot from your active plan, and **Winter Crisis** to simulate frost, rain, worker shortage, truck loss, or storage outages. Approve the revised plan to save it to your history.
6. **Plan Irrigation & Residue Reuse** — Use **Smart Irrigation** for a 7-day watering schedule and **Waste-to-Value** for crop-specific composting plans.
7. **Ask the AI Assistant** — Open **AI Assistant**, choose English, Hindi, or Bengali, and ask questions grounded in your farm's data.

---

## ✅ Verification & Testing

```powershell
# Backend test suite
.\.venv\Scripts\python.exe -m pytest -q

# Docker Compose config validation
docker compose config --quiet

# Frontend checks
Set-Location frontend
npm.cmd run contracts -- --check
npm.cmd run lint
npm.cmd run typecheck
npm.cmd run build

# End-to-end tests
npx.cmd playwright install chromium
npm.cmd run e2e
```

Playwright starts Vite automatically or reuses port `5173`. With Microsoft Edge installed, skip the Chromium download and set `$env:PW_CHANNEL='msedge'`.

---

## 🔁 Approved Contract Updates

After A0 review, edit the models and routes together. From the repository root run:

```powershell
.\.venv\Scripts\python.exe -m contracts.export
Set-Location frontend
npm.cmd run contracts
```

Update affected fixtures, rerun verification, and review generated diffs.

---

## 💡 Why HarvestClock?

<div align="center">

| Traditional Farm Planning | HarvestClock |
| --- | --- |
| Guess when to harvest & which mandi pays best | Integer-optimal CP-SAT schedule across crops, days & markets |
| React manually when frost or shortages hit | One-click Winter Crisis replanning with loss-avoided comparison |
| Generic weather widgets | Actionable frost, fog, rain & PHI advisories tied to your crops |
| Static water schedules | Live Open-Meteo ETc & soil-moisture 7-day irrigation calendar |
| Waste leftover crop residue | Tailored composting & pathogen-safety guidance per crop |
| Unverified chatbot guesses | Grounded Bedrock Mantle answers with strict safety guardrails |

</div>

---

## 🤝 Documentation & Team

**Team ClaudeNChill** · Built for **WinterHacks** · Start exploring the project docs:

- [Contributor Rules (`AGENTS.md`)](AGENTS.md)
- [Product Spec (`docs/PRODUCT.md`)](docs/PRODUCT.md)
- [Architecture (`docs/ARCHITECTURE.md`)](docs/ARCHITECTURE.md)
- [Authentication (`docs/AUTHENTICATION.md`)](docs/AUTHENTICATION.md)
- [Bedrock Setup (`docs/BEDROCK_SETUP.md`)](docs/BEDROCK_SETUP.md)
- [Tasks (`docs/TASKS.md`)](docs/TASKS.md) & [Progress (`docs/PROGRESS.md`)](docs/PROGRESS.md)
- [OpenAPI Spec (`contracts/openapi.yaml`)](contracts/openapi.yaml) & [Fixtures (`contracts/fixtures/README.md`)](contracts/fixtures/README.md)

<div align="center">

**🌱 HarvestClock** · *Every crop has a window. Every harvest has a price.*

Built with ❤️ by **Team ClaudeNChill**

</div>
