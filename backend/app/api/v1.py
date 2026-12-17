from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.concurrency import run_in_threadpool

from ..database.errors import Conflict, NotFound
from ..database.factory import get_repository
from ..database.repository import FarmRepository
from ..intelligence.market import MarketDataError
from ..intelligence.weather import WeatherProviderError
from ..models import v1 as dto
from .integrations import current_intelligence, current_optimizer
from .runtime import IntegratedIntelligence, IntegratedOptimizer, register_default_integrations

register_default_integrations()

router = APIRouter(prefix="/api/v1")


@router.get("/health", operation_id="health")
def health() -> dto.Health:
    return dto.Health(status="ok", version="v1")


pending = APIRouter(responses={
    404: {"description": "Unknown entity"},
    409: {"description": "Conflicting state or infeasible request"},
    501: {"description": "Foundation stub"},
})


def _call(action):
    try:
        return action()
    except NotFound as exc:
        raise HTTPException(404, str(exc)) from exc
    except Conflict as exc:
        raise HTTPException(409, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@pending.post("/farms", operation_id="create_farm", status_code=201)
def create_farm(body: dto.FarmInput, repo: FarmRepository = Depends(get_repository)) -> dto.Farm:
    return _call(lambda: repo.create_farm(body))


@pending.get("/farms/{id}", operation_id="get_farm")
def get_farm(id: dto.Id, repo: FarmRepository = Depends(get_repository)) -> dto.Farm:
    return _call(lambda: repo.get_farm(id))


@pending.post("/farms/{id}/crops", operation_id="add_crop", status_code=201)
def add_crop(id: dto.Id, body: dto.CropInput, repo: FarmRepository = Depends(get_repository)) -> dto.Crop:
    return _call(lambda: repo.add_crop(id, body))


@pending.put("/farms/{id}/crops/{crop_id}", operation_id="replace_crop")
def replace_crop(
    id: dto.Id,
    crop_id: dto.Id,
    body: dto.CropInput,
    repo: FarmRepository = Depends(get_repository),
) -> dto.Crop:
    return _call(lambda: repo.replace_crop(id, crop_id, body))


@pending.delete("/farms/{id}/crops/{crop_id}", operation_id="delete_crop")
def delete_crop(id: dto.Id, crop_id: dto.Id, repo: FarmRepository = Depends(get_repository)) -> dto.Farm:
    return _call(lambda: repo.delete_crop(id, crop_id))


@pending.get("/farms/{id}/resources", operation_id="get_resources")
def get_resources(id: dto.Id, repo: FarmRepository = Depends(get_repository)) -> dto.Resource:
    return _call(lambda: repo.get_resources(id))


@pending.put("/farms/{id}/resources", operation_id="replace_resources")
def replace_resources(
    id: dto.Id,
    body: dto.Resource,
    repo: FarmRepository = Depends(get_repository),
) -> dto.Resource:
    return _call(lambda: repo.replace_resources(id, body))


@pending.get("/weather/{farm_id}", operation_id="get_weather")
async def get_weather(
    farm_id: dto.Id,
    response: Response,
    repo: FarmRepository = Depends(get_repository),
) -> dto.WeatherForecast:
    intelligence = current_intelligence()
    if intelligence is None:
        raise HTTPException(501, "Contract only")

    def run() -> tuple[dto.WeatherForecast, dict[str, str]]:
        farm = repo.get_farm(farm_id)
        try:
            if isinstance(intelligence, IntegratedIntelligence):
                report = intelligence.get_weather_report(farm)
                headers = {
                    "X-HarvestClock-Source": report.provenance.source,
                    "X-HarvestClock-Provider": report.provenance.provider,
                    "X-HarvestClock-Fetched-At": report.provenance.fetched_at.isoformat(),
                    "X-HarvestClock-Freshness": report.provenance.freshness,
                    "X-HarvestClock-Winter-Signals": str(len(report.winter_signals)),
                }
                return report.forecast, headers
            forecast = intelligence.forecast(farm)
            return forecast, {"X-HarvestClock-Source": forecast.source}
        except WeatherProviderError as exc:
            raise HTTPException(503, f"Weather provider unavailable: {exc}") from exc

    forecast, headers = await run_in_threadpool(_call, run)
    for k, v in headers.items():
        response.headers[k] = v
    return forecast


@pending.get("/markets/{farm_id}", operation_id="get_markets")
async def get_markets(
    farm_id: dto.Id,
    response: Response,
    repo: FarmRepository = Depends(get_repository),
) -> dto.Markets:
    def run() -> tuple[dto.Markets, dict[str, str]]:
        farm = repo.get_farm(farm_id)
        if farm.source == "demo":
            markets = repo.get_markets(farm_id)
            return markets, {
                "X-HarvestClock-Source": "demo",
                "X-HarvestClock-Provider": "fixture",
                "X-HarvestClock-Freshness": "demo",
            }

        intelligence = current_intelligence()
        if not isinstance(intelligence, IntegratedIntelligence):
            raise HTTPException(501, "Contract only")
        try:
            report = intelligence.get_market_report(farm)
        except MarketDataError as exc:
            raise HTTPException(503, f"Live market data unavailable: {exc}") from exc

        headers = {
            "X-HarvestClock-Source": report.provenance.source,
            "X-HarvestClock-Provider": report.provenance.provider,
            "X-HarvestClock-Fetched-At": report.provenance.fetched_at.isoformat(),
            "X-HarvestClock-Freshness": report.provenance.freshness,
        }
        if report.provenance.observation_date is not None:
            headers["X-HarvestClock-Observation-Date"] = report.provenance.observation_date.isoformat()
        if report.missing_crop_ids:
            headers["X-HarvestClock-Missing-Crops"] = ",".join(report.missing_crop_ids)
        return report.markets, headers

    markets, headers = await run_in_threadpool(_call, run)
    for k, v in headers.items():
        response.headers[k] = v
    return markets


def _resolve_markets_for_planning(
    farm: dto.Farm,
    as_of,
    repo: FarmRepository,
):
    if farm.source == "demo":
        return repo.get_markets(farm.id), None

    intelligence = current_intelligence()
    if isinstance(intelligence, IntegratedIntelligence):
        try:
            report = intelligence.get_market_report(farm, as_of=as_of)
            return report.markets, report
        except MarketDataError as exc:
            try:
                return repo.get_markets(farm.id), None
            except NotFound:
                raise HTTPException(422, f"Missing required live market data: {exc}") from exc
    return repo.get_markets(farm.id), None


@pending.post("/optimize", operation_id="optimize")
async def optimize(body: dto.OptimizeRequest, repo: FarmRepository = Depends(get_repository)) -> dto.OptimizationResult:
    optimizer = current_optimizer()
    if optimizer is None:
        raise HTTPException(501, "Contract only")

    def run() -> dto.OptimizationResult:
        farm = repo.get_farm(body.farm_id)
        markets, market_report = _resolve_markets_for_planning(farm, body.as_of, repo)
        if isinstance(optimizer, IntegratedOptimizer):
            result = optimizer.optimize(body, farm, markets, market_report=market_report)
        else:
            result = optimizer.optimize(body, farm, markets)
        repo.insert_plan(result.plan)
        return result

    return await run_in_threadpool(_call, run)


@pending.post("/simulate", operation_id="simulate")
async def simulate(body: dto.SimulateRequest, repo: FarmRepository = Depends(get_repository)) -> dto.Simulation:
    optimizer = current_optimizer()
    if optimizer is None:
        raise HTTPException(501, "Contract only")

    def run() -> dto.Simulation:
        farm = repo.get_farm(body.farm_id)
        if farm.source == "demo":
            try:
                return repo.get_simulation(body)
            except NotFound:
                pass
        markets, market_report = _resolve_markets_for_planning(farm, body.as_of, repo)
        if isinstance(optimizer, IntegratedOptimizer):
            result = optimizer.simulate(body, farm, markets, market_report=market_report)
        else:
            result = optimizer.simulate(body, farm, markets)
        try:
            return repo.insert_simulation(result)
        except Conflict:
            if farm.source == "demo":
                existing = repo.get_simulation(body)
                if (
                    existing.harvest_now == result.harvest_now
                    and existing.wait == result.wait
                    and existing.store == result.store
                ):
                    return existing
            raise

    return await run_in_threadpool(_call, run)


@pending.post("/crisis/replan", operation_id="replan")
async def replan(body: dto.ReplanRequest, repo: FarmRepository = Depends(get_repository)) -> dto.OptimizationResult:
    optimizer = current_optimizer()
    if optimizer is None:
        raise HTTPException(501, "Contract only")

    def run() -> dto.OptimizationResult:
        current = repo.get_plan(body.plan_id)
        if current.farm_id != body.farm_id:
            raise Conflict("Plan belongs to another farm")
        farm = repo.get_farm(body.farm_id)
        markets, _ = _resolve_markets_for_planning(farm, body.as_of, repo)
        result = optimizer.replan(body, farm, markets, current)
        if result.plan.id == current.id:
            raise Conflict("Replan must create a new plan id")
        repo.insert_plan(result.plan)
        return result

    return await run_in_threadpool(_call, run)


@pending.get("/plans/{id}", operation_id="get_plan")
def get_plan(id: dto.Id, repo: FarmRepository = Depends(get_repository)) -> dto.HarvestPlan:
    return _call(lambda: repo.get_plan(id))


@pending.post("/plans/{id}/approve", operation_id="approve_plan")
def approve_plan(
    id: dto.Id,
    body: dto.Approval,
    repo: FarmRepository = Depends(get_repository),
) -> dto.HarvestPlan:
    return _call(lambda: repo.approve_plan(id, body.farm_id))


@pending.post("/assistant/chat", operation_id="chat")
def chat(body: dto.ChatRequest, repo: FarmRepository = Depends(get_repository)) -> dto.AIExplanation:
    intelligence = current_intelligence()
    if intelligence is None:
        raise HTTPException(501, "Contract only")
    _call(lambda: repo.get_farm(body.farm_id))
    return intelligence.explain(body.farm_id, body.message, body.language)


router.include_router(pending)
