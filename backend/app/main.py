import os
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from .api.auth import authorized_repository, router as auth_router
from .api.v1 import (
    CarryoverRequest,
    GeneratePlanRequest,
    carryover_plan,
    generate_plan,
    get_plan_detail,
    list_plans,
    router,
)
from .database.factory import get_repository
from .database.repository import FarmRepository
from .models import v1 as dto
from .observability import configure_logging, log_event
from .api.runtime import register_default_integrations
from .irrigation.router import router as irrigation_router

load_dotenv(Path(__file__).resolve().parents[2] / ".env", override=False)


def cors_origins() -> list[str]:
    raw = os.getenv("CORS_ORIGINS", "").strip()
    if raw:
        return [origin.strip() for origin in raw.split(",") if origin.strip()]
    frontend_origin = os.getenv("FRONTEND_ORIGIN", "").strip()
    if frontend_origin:
        return [frontend_origin]
    return ["http://localhost:5173", "http://127.0.0.1:5173"]


@asynccontextmanager
async def lifespan(_app: FastAPI):
    configure_logging()
    get_repository()
    register_default_integrations()
    log_event("api.ready", version="v1")
    yield


def _match_frozen_literals(node: object) -> None:
    """Normalize Literal schemas across Pydantic 2.7 (CI) and 2.12+ (local)."""
    if isinstance(node, dict):
        if "const" in node:
            node.pop("type", None)
            if node.get("enum") == [node["const"]]:
                node.pop("enum", None)
        for value in node.values():
            _match_frozen_literals(value)
    elif isinstance(node, list):
        for item in node:
            _match_frozen_literals(item)


configure_logging()
app = FastAPI(
    title="HarvestClock",
    version="1.0.0",
    description="Asia/Kolkata calendar dates, whole kg and integer INR paise. Only health is implemented.",
    separate_input_output_schemas=False,
    lifespan=lifespan,
)
origins = cors_origins()
if "*" in origins:
    raise RuntimeError("CORS_ORIGINS must list explicit origins.")
app.state.auth_origins = frozenset(origins)
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Content-Type", "Authorization", "X-HarvestClock-CSRF"],
    expose_headers=[
        "X-HarvestClock-Source", "X-HarvestClock-Provider", "X-HarvestClock-Fetched-At",
        "X-HarvestClock-Freshness", "X-HarvestClock-Observation-Date", "X-HarvestClock-Fallback",
        "X-HarvestClock-Missing-Crops", "X-HarvestClock-Winter-Signals",
    ],
)
@app.middleware("http")
async def private_api_cache(request: Request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/api/") and request.url.path != "/api/v1/health":
        response.headers["Cache-Control"] = "no-store"
    return response


app.include_router(router)
app.include_router(auth_router)

plans_alias_router = APIRouter(prefix="/api", include_in_schema=False)


@plans_alias_router.post("/plans/generate")
def alias_generate_plan(
    body: GeneratePlanRequest,
    markets_live: bool = False,
    repo: FarmRepository = Depends(authorized_repository),
) -> dict:
    return generate_plan(body=body, markets_live=markets_live, repo=repo)


@plans_alias_router.get("/plans")
def alias_list_plans(farm_id: dto.Id, repo: FarmRepository = Depends(authorized_repository)) -> dict:
    return list_plans(farm_id=farm_id, repo=repo)


@plans_alias_router.get("/plans/{plan_id}")
def alias_get_plan(
    plan_id: dto.Id,
    farm_id: dto.Id | None = None,
    repo: FarmRepository = Depends(authorized_repository),
) -> dict:
    return get_plan_detail(id=plan_id, farm_id=farm_id, repo=repo)


@plans_alias_router.post("/plans/{plan_id}/carryover")
def alias_carryover_plan(
    plan_id: dto.Id,
    body: CarryoverRequest,
    markets_live: bool = False,
    repo: FarmRepository = Depends(authorized_repository),
) -> dict:
    return carryover_plan(id=plan_id, body=body, markets_live=markets_live, repo=repo)


app.include_router(plans_alias_router)
app.include_router(irrigation_router)

_generate_openapi = app.openapi


def openapi():
    if app.openapi_schema:
        return app.openapi_schema
    schema = _generate_openapi()
    _match_frozen_literals(schema)
    return schema


app.openapi = openapi
