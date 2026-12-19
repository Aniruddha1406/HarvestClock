<div align="center">

<img src="docs/assets/ritusarthi-logo.jpg" alt="RituSarthi logo" width="120" />

# RituSarthi.

### *A season of change. A harvest of possibilities.*

*Every crop has a window. Every harvest has a price. (HarvestClock engine)*

[![React 19](https://img.shields.io/badge/React-19-61DAFB?style=for-the-badge&logo=react&logoColor=white)](https://react.dev/)
[![TypeScript](https://img.shields.io/badge/TypeScript-5.8-3178C6?style=for-the-badge&logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-Python_3.12-009688?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![OR-Tools](https://img.shields.io/badge/Google_OR--Tools-CP--SAT-4285F4?style=for-the-badge&logo=google&logoColor=white)](https://developers.google.com/optimization)
[![AWS Bedrock](https://img.shields.io/badge/AWS_Bedrock-Mantle-FF9900?style=for-the-badge&logo=amazon-aws&logoColor=white)](https://aws.amazon.com/bedrock/)
[![AWS Amplify](https://img.shields.io/badge/AWS_Amplify-SPA-FF9900?style=for-the-badge&logo=awsamplify&logoColor=white)](https://aws.amazon.com/amplify/)
[![Tailwind CSS](https://img.shields.io/badge/Tailwind_CSS-4-06B6D4?style=for-the-badge&logo=tailwindcss&logoColor=white)](https://tailwindcss.com/)
[![SQLite](https://img.shields.io/badge/SQLite%20%2F%20DynamoDB-Storage-003B57?style=for-the-badge&logo=sqlite&logoColor=white)](https://www.sqlite.org/)

**Team ClaudeNChill · WinterHacks 2026 · Built for Winter, Runs on AWS**

*Your land. Your season. Your next right move.*

[Features](#-key-features) · [Architecture](#-system-architecture) · [Setup Guide](#-getting-started) · [API Reference](#-api-reference) · [PRD](docs/PRD.md)

</div>

---

## 📋 Table of Contents

- [Overview](#-overview)
- [The Problem](#-the-problem)
- [Our Solution](#-our-solution)
- [Key Features](#-key-features)
- [System Architecture](#-system-architecture)
- [Optimization & Intelligence Engine](#-optimization--intelligence-engine)
- [Tech Stack](#-tech-stack)
- [Project Structure](#-project-structure)
- [Getting Started](#-getting-started)
- [Environment Variables](#-environment-variables)
- [API Reference](#-api-reference)
- [Pages & Routes](#-pages--routes)
- [How to Use](#-how-to-use)
- [Verification & Testing](#-verification--testing)
- [Approved Contract Updates](#-approved-contract-updates)
- [Why RituSarthi?](#-why-ritusarthi)
- [Team & Documentation](#-team--documentation)

---

## 🌐 Overview

Built by **Team ClaudeNChill** for **WinterHacks 2026**, **RituSarthi** (powered by the **HarvestClock** optimization core) is a full-stack Indian winter agriculture decision-support platform.

It brings together **integer constraint optimization (Google OR-Tools CP-SAT)**, **live weather forecasts (Open-Meteo)**, **regional mandi prices (AGMARKNET / data.gov.in)**, **Smart Winter Irrigation**, **Waste-to-Value composting & split planning**, **private farm accounts**, and **grounded AI advisories (Amazon Bedrock Mantle)** inside one calm, responsive winter workspace.

Every schedule respects real-world precision: **Asia/Kolkata (`IST`) calendar dates**, **whole kilograms (`kg`)**, and **integer INR paise** — with explicit provenance labels separating **live feeds** from **demo fixtures**.

> **💡 Try it offline:** Click **Explore Demo Farm** for an instant West Bengal demonstration preview (`wb-01`) with **no AWS account, API keys, or live feeds required**. Enable Open-Meteo, AGMARKNET, and Bedrock Mantle optionally via `.env`.

---

## 🚨 The Problem

| Challenge | Real-World Impact on Winter Growers |
| --- | --- |
| ❄️ **Winter weather shocks** | Frost, cold waves, dense fog, and reduced daylight damage sensitive crops and compress harvest windows |
| 📉 **Volatile mandi prices** | Selling on the wrong day or wrong market erodes net returns after transport and cold-storage costs |
| 👷 **Shared resource bottlenecks** | Workers, daily truck capacity, cold storage, and operating budgets collide across overlapping Rabi crops |
| 🚨 **Manual crisis replanning** | A sudden worker shortage, truck breakdown, or frost forces guesswork across the entire schedule |
| 💧 **Unscheduled winter irrigation** | Over- or under-watering wastes water and increases root and fungal stress during colder nights |
| ♻️ **Unused crop residue & unsafe spraying** | Healthy residue is wasted while spraying near harvest or before rain risks wash-off and unsafe residues |

---

## 💡 Our Solution

```text
┌──────────────────────────────────────────────────────────────────────┐
│                             RITUSARTHI.                              │
├────────────────────┬────────────────────┬────────────────────────────┤
│  ⚙️ OPTIMIZE       │  🌦️ SENSE & GUIDE  │   🌱 GROW SUSTAINABLY      │
│                    │                    │                            │
│ • OR-Tools CP-SAT  │ • Open-Meteo live  │ • Smart Winter Irrigation  │
│   multi-crop plan  │   winter forecasts │   (ETc & moisture balance) │
│ • Synced Decision  │ • AGMARKNET live   │ • Waste-to-Value compost   │
│   Simulator        │   mandi prices     │   guide & split planner    │
│ • Two-pass Winter  │ • Bedrock Mantle   │ • Private farm accounts    │
│   Crisis replanner │   AI Assistant     │   & multi-farm workspace   │
└────────────────────┴────────────────────┴────────────────────────────┘
```

---

## ✨ Key Features

| Module | What It Does |
| --- | --- |
| **🔐 Private Farm Accounts & Auth** | Register, sign in, refresh sessions, sign out, and manage multiple private farms (`HttpOnly` cookies + Bearer tokens + origin checks). See [AUTHENTICATION.md](docs/AUTHENTICATION.md). |
| **🏡 RituSarthi Winter Landing** | Redesigned winter homepage highlighting Rabi crops (*Mustard, Wheat, Potato, Peas, Cauliflower, Spinach*), seasonal checklist, and one-click **Explore Demo Farm** or **Set Up Your Farm**. |
| **📊 Command Centre Dashboard** | Net returns snapshot, operating budget, **Winter Watch** forecast with selectable locations, interactive **Farm Digital Twin**, and automatic **Today's Farm Advisories**. |
| **🌾 My Farm Management** | Add/edit crop lots (quantity, harvest window, worker productivity) and resources (workers, truck capacity, cold storage, budget), plus **Extend windows (+14d)** for testing. |
| **📅 Harvest Calendar & Saved Plans** | 7- and 14-day schedule grid with worker/truck/storage charts, compact saved-plans table, search/sort, compare up to 3 plans side-by-side, daily harvest **carryover**, and **Delete** with inline confirmation. |
| **🎛️ Synced Harvest Simulator** | Automatically synced with your active Harvest Calendar plan — load any scheduled lot with one click and compare **Harvest Now**, **Wait**, and **Harvest & Store** with custom overrides. |
| **🏪 Live Markets (AGMARKNET)** | Regional mandi quotes from `data.gov.in` / AGMARKNET with automatic `district → state → national` broadening when a district has no records, plus transparent demo fallback. |
| **❄️ Winter Crisis Replanning** | Model one-day disruptions (**Worker shortage**, **Truck loss**, **Cold storage outage**, **Frost**, **Heavy rain**), compare **Original under disruption vs. Revised** returns and loss avoided, preserving the source plan's exact crops and resources. Draft replans stay hidden from Saved Plans until **approved**. |
| **💧 Smart Winter Irrigation** | Single-day ETc & soil-moisture calculator, plot management, irrigation cycle logs, and a 7-day Open-Meteo-powered irrigation calendar. |
| **♻️ Waste-to-Value** | Interactive crop-residue **Compost Guide** and **Waste Split Planner** to turn healthy winter crop residues into next-season value while flagging pathogen-prone vines. |
| **🛡️ Proactive Advisories & AI Assistant** | Automatic frost, rain spray-hold, Pre-Harvest Interval (PHI), pollinator-safety, and composting cards — plus a grounded **AI Assistant** (English / हिन्दी / বাংলা) powered by **Amazon Bedrock Mantle** with safe deterministic fallback. |

---

## 🏗 System Architecture

```mermaid
flowchart TB
    UI["React 19 + TypeScript + Vite\nTailwind CSS 4 · Recharts · Framer Motion\n(AWS Amplify SPA)"]
    API["FastAPI Backend (v1)\nAuth · Farms · Plans · Advisories · Irrigation"]
    LLM["AWS Bedrock Mantle\n(openai.gpt-oss-20b · Central AI Layer\nFallback: Rules / Mock)"]
    OPT["Google OR-Tools CP-SAT\nHarvest Optimizer · Simulator · Crisis Replan"]
    INT["Intelligence Layer\nOpen-Meteo · AGMARKNET · Advisory Rules"]
    IRR["Smart Winter Irrigation\nETc & Soil Moisture Engine"]
    WASTE["Waste-to-Value\nCompost Guide & Split Planner"]
    DB["Repository Layer\nSQLite (local) / DynamoDB (AWS)"]

    UI -->|REST / JSON| API
    API --> OPT
    API --> INT
    API --> IRR
    API --> WASTE
    API --> DB
    API -->|"AI Assistant Q&A"| LLM
    OPT -->|"Plan explanations"| LLM
    INT -->|"Advisory synthesis"| LLM
    IRR -.->|"Context & tips"| LLM
    WASTE -.->|"Residue guidance"| LLM

    classDef bedrock fill:#ff9900,stroke:#232f3e,stroke-width:3px,color:#111111,font-weight:bold
    class LLM bedrock
```

---

## ⚙️ Optimization & Intelligence Engine

- **Multi-Crop CP-SAT Scheduler (`backend/app/optimizer/scheduler.py`)** — Solves daily harvests, worker allocations, batch-aged cold storage inventory, truck dispatch limits, demand caps, and operating budgets in exact integer `kg` and `paise`.
- **Two-Pass Crisis Replanning (`backend/app/optimizer/crisis.py`)** — Pass 1 executes as much of the original plan as possible under the disruption; Pass 2 re-optimizes remaining crops and capacity to calculate exact **estimated loss avoided**.
- **Smart Winter Irrigation (`backend/app/irrigation/engine.py`)** — Calculates crop evapotranspiration (`ETc = Kc × ET0`), effective rainfall, soil-moisture balance, and safe single-day doses across drip, sprinkler, and furrow methods.
- **Market & Weather Resilience (`backend/app/intelligence/`)** — TTL caching, retries with backoff, `district → state → national` AGMARKNET broadening, winter hazard detection (`frost`, `cold_wave`, `dense_fog`, `reduced_daylight`), and strict provenance headers.
- **Safety-First AI (`backend/app/intelligence/advisory.py`, `providers.py`)** — Hard agronomy rules govern PHI windows, rain spray-holds, pollinator safety, and compost pathogen warnings; **Bedrock Mantle** selects and renders grounded explanations without inventing pesticide dosages or unverified prices.

---

## 🧰 Tech Stack

| Layer | Technologies |
| --- | --- |
| **Frontend** | React 19, TypeScript 5.8, Vite 6, React Router 7, Tailwind CSS 4, Framer Motion, Recharts, Lucide Icons |
| **Backend** | Python 3.12, FastAPI, Pydantic v2, Uvicorn, HTTPX, python-dotenv |
| **Optimization** | Google OR-Tools (CP-SAT solver) |
| **AI & Data Feeds** | Amazon Bedrock Mantle (optional), LangGraph workflow, Open-Meteo API, AGMARKNET (`data.gov.in`) |
| **Persistence & Auth** | SQLite (local default), Amazon DynamoDB (cloud adapter), cookie + Bearer session auth |
| **Infra & QA** | Docker Compose, AWS Amplify Gen 3 (`spa_fallback`), Pytest, Playwright, ESLint, `openapi-typescript` |

---

## 📁 Project Structure

```text
HarvestClock/
├── backend/
│   ├── app/
│   │   ├── api/            # v1 routes, auth, runtime wiring, optimizer adapter & allocations
│   │   ├── database/       # Repository layer (SQLite & DynamoDB) and demo seed loader
│   │   ├── intelligence/   # Open-Meteo weather, AGMARKNET markets, advisories, Bedrock Mantle & workflow
│   │   ├── irrigation/     # Smart Winter Irrigation engine, weather adapter, router & tests
│   │   ├── models/         # Shared Pydantic v1 DTO contracts
│   │   ├── optimizer/      # OR-Tools CP-SAT scheduler, simulator, crisis replanner & tests
│   │   └── main.py         # App entrypoint, CORS & mounted routers
│   └── requirements.txt
├── frontend/
│   ├── public/images/      # RituSarthi logo & winter crop photography
│   ├── src/
│   │   ├── components/     # Brand, shared cards, forms, visuals & charts
│   │   ├── features/       # calendar, crisis, farm, irrigation, markets, simulation
│   │   ├── pages/          # Landing, Onboarding, Account, Dashboard, Farm, Markets, Simulator, Waste, Assistant
│   │   ├── services/       # Typed API client & weather locations
│   │   ├── types/          # Generated TypeScript OpenAPI types (api.ts)
│   │   └── main.tsx        # Routing, auth context & synced workspace state
│   └── package.json
├── contracts/              # Frozen OpenAPI spec, exporter & demo fixtures
├── docs/                   # PRD, PRODUCT, ARCHITECTURE, AUTHENTICATION, BEDROCK_SETUP, TASKS, PROGRESS
├── infra/                  # AWS deployment templates
├── tests/                  # Integration, auth, waste, contract & E2E tests
├── docker-compose.yml
└── .env.example
```

---

## 🚀 Getting Started

Use **Python 3.12** and **Node 22** with `npm`. Run PowerShell commands from the repository root (on Unix use `.venv/bin/python`, `npm`, and `npx`).

### Option A — Local Development (Native)

**Terminal 1 — Backend**

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r tests/requirements.txt
# Optional: enable Amazon Bedrock Mantle (requires OPENAI_API_KEY in .env)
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
- **RituSarthi App:** http://localhost:5173
- **Swagger API Docs:** http://127.0.0.1:8000/docs
- **Health Check:** http://127.0.0.1:8000/api/v1/health

*(If port `8000` is busy, pass `--port 8001` to Uvicorn and set `$env:VITE_API_BASE_URL="http://127.0.0.1:8001"` before `npm.cmd run dev`.)*

### Option B — Docker Compose

```powershell
docker compose up
```

Stop with `docker compose down`.

---

## 🔑 Environment Variables

Copy `.env.example` to `.env` to configure optional live integrations. **Never commit credentials.**

| Variable | Default / Example | Purpose |
| --- | --- | --- |
| `VITE_API_BASE_URL` | `http://localhost:8000` | Backend base URL used by the frontend |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Allowed browser origins for CORS & auth CSRF check |
| `HARVESTCLOCK_REPOSITORY` | `sqlite` | Repository backend (`sqlite` or `dynamodb`) |
| `HARVESTCLOCK_SQLITE_PATH` | `data/harvestclock.sqlite` | Local SQLite database file path |
| `DATA_GOV_IN_API_KEY` / `AGMARKNET_API_KEY` | *(empty)* | Enables live AGMARKNET mandi observations |
| `AGMARKNET_RESOURCE_ID` | `9ef84268-d588-465a-a308-a864a43d0070` | `data.gov.in` resource identifier |
| `LLM_PROVIDER` | `mock` | Explanation provider: `mock`, `bedrock`, or `mantle` |
| `OPENAI_BASE_URL` | `https://bedrock-mantle.<region>.api.aws/v1` | Bedrock Mantle OpenAI-compatible endpoint |
| `OPENAI_API_KEY` | *(empty)* | API key for Bedrock Mantle |
| `BEDROCK_MODEL_ID` | `openai.gpt-oss-20b` | Model ID for Bedrock / Mantle |
| `AWS_REGION` | *(empty)* | AWS region (e.g., `ap-southeast-2` or `ap-south-1`) |

See [BEDROCK_SETUP.md](docs/BEDROCK_SETUP.md) and [AUTHENTICATION.md](docs/AUTHENTICATION.md) for detailed configuration.

---

## 📡 API Reference

### Authentication (`/api/v1/auth`)
| Method | Endpoint | Description |
| --- | --- | --- |
| `POST` | `/api/v1/auth/register` | Create a user account |
| `POST` | `/api/v1/auth/login` | Sign in and issue session cookie + token |
| `POST` | `/api/v1/auth/refresh` | Refresh access token |
| `POST` | `/api/v1/auth/logout` | End session |
| `GET` | `/api/v1/auth/me` | Get current signed-in user |

### Core, Planning & Advisories (`/api/v1`)
| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/api/v1/health` | Service health check |
| `GET / POST` | `/api/v1/farms` | List or create farms |
| `GET` | `/api/v1/farms/{id}` | Fetch farm details |
| `POST / PUT / DELETE` | `/api/v1/farms/{id}/crops[/{crop_id}]` | Add, update, or remove crop lots |
| `GET / PUT` | `/api/v1/farms/{id}/resources` | Read or update workers, trucks, storage & budget |
| `GET` | `/api/v1/weather/{farm_id}` | Forecast & winter signals (`?latitude=&longitude=`) |
| `GET` | `/api/v1/markets/{farm_id}` | AGMARKNET / demo market quotes (`?markets_live=true`) |
| `POST` | `/api/v1/optimize` | Generate a CP-SAT harvest plan |
| `POST` | `/api/v1/simulate` | Simulate Harvest Now / Wait / Harvest & Store |
| `POST` | `/api/v1/crisis/replan` | Model a one-day disruption against a plan's exact crops & resources |
| `POST` | `/api/v1/plans/generate` | Generate a custom named plan with selected crops |
| `GET` | `/api/v1/plans` | List saved farmer plans (approved crisis replans included) |
| `GET / DELETE` | `/api/v1/plans/{id}` | Fetch or delete a saved plan |
| `GET` | `/api/v1/plans/{id}/detail` | Fetch full plan record with snapshot & metadata |
| `POST` | `/api/v1/plans/{id}/approve` | Approve a draft or crisis-replanned schedule |
| `POST` | `/api/v1/plans/{id}/carryover` | Record actual harvest & reschedule remaining kg |
| `GET` | `/api/v1/advisories/{farm_id}` | Proactive weather, PHI, spray-safety & composting advisories |
| `POST` | `/api/v1/assistant/chat` | Grounded AI Assistant Q&A (Bedrock Mantle / rules fallback) |

### Smart Winter Irrigation (`/api/irrigation`)
| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/api/irrigation/reference` | Reference crops, soils, growth stages & methods |
| `GET` | `/api/irrigation/weather` | ET₀ / rainfall forecast for irrigation |
| `POST` | `/api/irrigation/calculate` | Single-day ETc & safe irrigation dose calculation |
| `GET / POST / DELETE` | `/api/irrigation/plots/{farm_id}[/{plot_id}]` | Manage irrigated farm plots |
| `GET / POST` | `/api/irrigation/logs/{farm_id}` | View & log completed irrigation cycles |
| `GET` | `/api/irrigation/dashboard/{farm_id}` | Combined 7-day irrigation dashboard & weather |

---

## 🗺 Pages & Routes

| Route | Page | Purpose |
| --- | --- | --- |
| `/` | Landing | RituSarthi winter homepage & demo launcher |
| `/onboarding` | Onboarding | 4-step farm setup (location, crops, resources, review) |
| `/login` · `/register` · `/farms` | Account & Farms | Sign in, register, and switch between private farms |
| `/app/dashboard` | Dashboard | Net returns, Winter Watch, Farm Digital Twin & Today's Advisories |
| `/app/farm` | My Farm | Manage crops, windows (`+14d` test helper) & daily resources |
| `/app/calendar` | Harvest Calendar | Generate, search, compare, approve, carryover & delete plans |
| `/app/simulator` | Simulator | Compare harvest strategies synced to the active plan |
| `/app/markets` | Markets | Regional AGMARKNET / demo mandi prices & demand |
| `/app/irrigation` | Smart Irrigation | ETc calculator, plots, 7-day schedule & logs |
| `/app/crisis` | Winter Crisis | One-day disruption replanning & loss-avoided comparison |
| `/app/waste` | Waste-to-Value | Compost guide & crop-residue split planner |
| `/app/assistant` | AI Assistant | Grounded farm Q&A powered by Bedrock Mantle |

---

## 🧭 How to Use

1. **Explore or Sign In** — Launch **Explore Demo Farm** for an instant West Bengal preview (`wb-01`), or **Sign in** and open your private farm workspace.
2. **Configure Your Farm** — Add winter crop lots, quantities, harvest windows, workers, truck capacity, cold storage, and operating budget.
3. **Check Weather & Advisories** — On the **Dashboard**, use **Winter Watch** (with selectable locations) and **Today's farm advisories** for frost, rain spray-hold, PHI, and composting guidance.
4. **Generate & Manage Plans** — Open **Harvest Calendar** to create named plans, compare up to 3 plans, record daily carryover, or delete old plans.
5. **Test in Simulator & Winter Crisis** — Open **Simulator** to test any lot from your active plan, and **Winter Crisis** to simulate frost, rain, or capacity shortages. Only **approved** crisis replans are saved to your plan list.
6. **Plan Water & Residue Reuse** — Use **Smart Irrigation** for 7-day watering schedules and **Waste-to-Value** for composting splits.
7. **Ask the AI Assistant** — Chat in **English**, **हिन्दी**, or **বাংলা** for advice grounded directly in your farm data.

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

After A0 review, edit the Pydantic models and FastAPI routes together. From the repository root run:

```powershell
.\.venv\Scripts\python.exe -m contracts.export
Set-Location frontend
npm.cmd run contracts
```

Update affected fixtures, rerun verification, and review generated diffs.

---

## 💡 Why RituSarthi?

| Traditional Farm Planning | RituSarthi |
| --- | --- |
| Guess when to harvest & which mandi pays best | Integer-optimal CP-SAT schedule across crops, days & markets |
| React manually when frost or shortages hit | Two-pass Winter Crisis replanning with exact loss-avoided ₹ comparison |
| Disconnected what-if calculators | Simulator, Calendar & Winter Crisis synced to one active plan |
| Generic weather widgets | Actionable frost, fog, rain, PHI & pollinator advisories tied to your crops |
| Static watering routines | Live Open-Meteo ETc & soil-moisture 7-day irrigation calendar |
| Waste leftover crop residue | Tailored Compost Guide & Waste Split Planner with blight safety |
| Unverified chatbot guesses | Grounded Bedrock Mantle answers with strict agronomy guardrails |

---

## 🤝 Team & Documentation

**Team ClaudeNChill** · Built for **WinterHacks 2026**

- [Solution Document / PRD (`docs/PRD.md`)](docs/PRD.md)
- [Product Spec (`docs/PRODUCT.md`)](docs/PRODUCT.md)
- [Architecture (`docs/ARCHITECTURE.md`)](docs/ARCHITECTURE.md)
- [Authentication (`docs/AUTHENTICATION.md`)](docs/AUTHENTICATION.md)
- [Bedrock Setup (`docs/BEDROCK_SETUP.md`)](docs/BEDROCK_SETUP.md)
- [Contributor Rules (`AGENTS.md`)](AGENTS.md) · [Tasks (`docs/TASKS.md`)](docs/TASKS.md) · [Progress (`docs/PROGRESS.md`)](docs/PROGRESS.md)
- [OpenAPI Spec (`contracts/openapi.yaml`)](contracts/openapi.yaml) · [Fixtures (`contracts/fixtures/README.md`)](contracts/fixtures/README.md)

<div align="center">

**RituSarthi.** · *A season of change. A harvest of possibilities.*

Built with ❤️ by **Team ClaudeNChill** · WinterHacks 2026

</div>
