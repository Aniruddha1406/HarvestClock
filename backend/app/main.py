import os
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .api.v1 import router
from .database.factory import get_repository
from .observability import configure_logging, log_event
from .api.runtime import register_default_integrations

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
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins(),
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Content-Type"],
    expose_headers=[
        "X-HarvestClock-Source", "X-HarvestClock-Provider", "X-HarvestClock-Fetched-At",
        "X-HarvestClock-Freshness", "X-HarvestClock-Observation-Date", "X-HarvestClock-Fallback",
        "X-HarvestClock-Missing-Crops", "X-HarvestClock-Winter-Signals",
    ],
)
app.include_router(router)

_generate_openapi = app.openapi


def openapi():
    if app.openapi_schema:
        return app.openapi_schema
    schema = _generate_openapi()
    _match_frozen_literals(schema)
    return schema


app.openapi = openapi
