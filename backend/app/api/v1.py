from fastapi import APIRouter, Depends, HTTPException, Response

from ..database.errors import Conflict, NotFound
from ..database.factory import get_repository
from ..database.repository import FarmRepository
from ..intelligence.market import MarketDataError
from ..intelligence.weather import WeatherProviderError
from ..models import v1 as dto
from .integrations import current_intelligence, current_optimizer
from .runtime import IntegratedIntelligence, IntegratedOptimizer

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
def get_weather(
    farm_id: dto.Id,
    response: Response,
    location_live: bool = False,
    latitude: float | None = None,
    longitude: float | None = None,
    repo: FarmRepository = Depends(get_repository),
) -> dto.WeatherForecast:
    intelligence = current_intelligence()
    if intelligence is None:
        raise HTTPException(501, "Contract only")

    if (latitude is None) != (longitude is None):
        raise HTTPException(422, "Both latitude and longitude must be provided together.")
    if latitude is not None and not (-90 <= latitude <= 90):
        raise HTTPException(422, "Latitude must be between -90 and 90.")
    if longitude is not None and not (-180 <= longitude <= 180):
        raise HTTPException(422, "Longitude must be between -180 and 180.")

    farm = _call(lambda: repo.get_farm(farm_id))
    target_lat = farm.latitude if latitude is None else latitude
    target_lon = farm.longitude if longitude is None else longitude
    try:
        if isinstance(intelligence, IntegratedIntelligence):
            if location_live or (latitude is not None and longitude is not None):
                from ..intelligence.state import now_ist
                from .runtime import get_weather_service

                report = get_weather_service().get_weather(
                    farm_id=farm.id, latitude=target_lat, longitude=target_lon,
                    as_of=now_ist().date(), timezone_name=farm.timezone,
                    use_live=True, allow_fallback=False,
                )
            else:
                report = intelligence.get_weather_report(farm)
            response.headers["X-HarvestClock-Source"] = report.provenance.source
            response.headers["X-HarvestClock-Provider"] = report.provenance.provider
            response.headers["X-HarvestClock-Fetched-At"] = report.provenance.fetched_at.isoformat()
            response.headers["X-HarvestClock-Freshness"] = report.provenance.freshness
            response.headers["X-HarvestClock-Fallback"] = str(report.provenance.is_fallback).lower()
            if report.provenance.observation_date is not None:
                response.headers["X-HarvestClock-Observation-Date"] = report.provenance.observation_date.isoformat()
            response.headers["X-HarvestClock-Winter-Signals"] = str(len(report.winter_signals))
            return report.forecast
        forecast = intelligence.forecast(farm)
        response.headers["X-HarvestClock-Source"] = forecast.source
        return forecast
    except WeatherProviderError as exc:
        raise HTTPException(503, f"Weather provider unavailable: {exc}") from exc


@pending.get("/markets/{farm_id}", operation_id="get_markets")
def get_markets(
    farm_id: dto.Id,
    response: Response,
    markets_live: bool = False,
    repo: FarmRepository = Depends(get_repository),
) -> dto.Markets:
    farm = _call(lambda: repo.get_farm(farm_id))
    intelligence = current_intelligence()
    use_live = False
    if farm.source != "demo":
        use_live = True
    elif markets_live and isinstance(intelligence, IntegratedIntelligence):
        from .runtime import get_market_provider

        api_key = get_market_provider().config.api_key
        use_live = bool(api_key and api_key.strip())

    if not use_live:
        markets = _call(lambda: repo.get_markets(farm_id))
        response.headers["X-HarvestClock-Source"] = "demo"
        response.headers["X-HarvestClock-Provider"] = "fixture"
        response.headers["X-HarvestClock-Freshness"] = "demo"
        response.headers["X-HarvestClock-Fallback"] = "false"
        response.headers["X-HarvestClock-Observation-Date"] = markets.as_of.isoformat()
        return markets

    if not isinstance(intelligence, IntegratedIntelligence):
        raise HTTPException(501, "Contract only")
    try:
        report = intelligence.get_market_report(farm, force_live=markets_live)
    except MarketDataError as exc:
        raise HTTPException(503, f"Live market data unavailable: {exc}") from exc

    response.headers["X-HarvestClock-Source"] = report.provenance.source
    response.headers["X-HarvestClock-Provider"] = report.provenance.provider
    response.headers["X-HarvestClock-Fetched-At"] = report.provenance.fetched_at.isoformat()
    response.headers["X-HarvestClock-Freshness"] = report.provenance.freshness
    response.headers["X-HarvestClock-Fallback"] = str(report.provenance.is_fallback).lower()
    if report.provenance.observation_date is not None:
        response.headers["X-HarvestClock-Observation-Date"] = report.provenance.observation_date.isoformat()
    if report.missing_crop_ids:
        response.headers["X-HarvestClock-Missing-Crops"] = ",".join(report.missing_crop_ids)
    return report.markets


def _resolve_markets_for_planning(
    farm: dto.Farm,
    as_of,
    repo: FarmRepository,
    *,
    markets_live: bool = False,
):
    intelligence = current_intelligence()
    use_live = farm.source != "demo"
    if not use_live and markets_live and isinstance(intelligence, IntegratedIntelligence):
        from .runtime import get_market_provider

        api_key = get_market_provider().config.api_key
        use_live = bool(api_key and api_key.strip())

    if not use_live:
        return repo.get_markets(farm.id), None

    if isinstance(intelligence, IntegratedIntelligence):
        try:
            report = intelligence.get_market_report(farm, as_of=as_of, force_live=markets_live)
            return report.markets, report
        except MarketDataError as exc:
            raise HTTPException(422, f"Missing required live market data: {exc}") from exc
    return repo.get_markets(farm.id), None


@pending.post("/optimize", operation_id="optimize")
def optimize(
    body: dto.OptimizeRequest,
    markets_live: bool = False,
    repo: FarmRepository = Depends(get_repository),
) -> dto.OptimizationResult:
    optimizer = current_optimizer()
    if optimizer is None:
        raise HTTPException(501, "Contract only")

    def run() -> dto.OptimizationResult:
        farm = repo.get_farm(body.farm_id)
        markets, market_report = _resolve_markets_for_planning(farm, body.as_of, repo, markets_live=markets_live)
        if isinstance(optimizer, IntegratedOptimizer):
            result = optimizer.optimize(body, farm, markets, market_report=market_report)
        else:
            result = optimizer.optimize(body, farm, markets)
        repo.insert_plan(result.plan)
        return result

    return _call(run)


@pending.post("/simulate", operation_id="simulate")
def simulate(
    body: dto.SimulateRequest,
    markets_live: bool = False,
    repo: FarmRepository = Depends(get_repository),
) -> dto.Simulation:
    optimizer = current_optimizer()
    if optimizer is None:
        raise HTTPException(501, "Contract only")

    def run() -> dto.Simulation:
        farm = repo.get_farm(body.farm_id)
        markets, market_report = _resolve_markets_for_planning(farm, body.as_of, repo, markets_live=markets_live)
        if isinstance(optimizer, IntegratedOptimizer):
            result = optimizer.simulate(body, farm, markets, market_report=market_report)
        else:
            result = optimizer.simulate(body, farm, markets)
        return repo.insert_simulation(result, replace=True)

    return _call(run)


@pending.post("/crisis/replan", operation_id="replan")
def replan(
    body: dto.ReplanRequest,
    markets_live: bool = False,
    repo: FarmRepository = Depends(get_repository),
) -> dto.OptimizationResult:
    optimizer = current_optimizer()
    if optimizer is None:
        raise HTTPException(501, "Contract only")

    def run() -> dto.OptimizationResult:
        current = repo.get_plan(body.plan_id)
        if current.farm_id != body.farm_id:
            raise Conflict("Plan belongs to another farm")
        farm = repo.get_farm(body.farm_id)
        markets, _ = _resolve_markets_for_planning(farm, body.as_of, repo, markets_live=markets_live)
        result = optimizer.replan(body, farm, markets, current)
        if result.plan.id == current.id:
            raise Conflict("Replan must create a new plan id")
        repo.insert_plan(result.plan)
        return result

    return _call(run)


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
