from fastapi import APIRouter, Depends, HTTPException

from ..database.errors import Conflict, NotFound
from ..database.factory import get_repository
from ..database.repository import FarmRepository
from ..models import v1 as dto
from .integrations import current_intelligence, current_optimizer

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
def get_weather(farm_id: dto.Id, repo: FarmRepository = Depends(get_repository)) -> dto.WeatherForecast:
    intelligence = current_intelligence()
    if intelligence is None:
        raise HTTPException(501, "Contract only")

    def forecast() -> dto.WeatherForecast:
        return intelligence.forecast(repo.get_farm(farm_id))

    return _call(forecast)


@pending.get("/markets/{farm_id}", operation_id="get_markets")
def get_markets(farm_id: dto.Id, repo: FarmRepository = Depends(get_repository)) -> dto.Markets:
    return _call(lambda: repo.get_markets(farm_id))


@pending.post("/optimize", operation_id="optimize")
def optimize(body: dto.OptimizeRequest, repo: FarmRepository = Depends(get_repository)) -> dto.OptimizationResult:
    optimizer = current_optimizer()
    if optimizer is None:
        raise HTTPException(501, "Contract only")

    def run() -> dto.OptimizationResult:
        farm = repo.get_farm(body.farm_id)
        markets = repo.get_markets(body.farm_id)
        result = optimizer.optimize(body, farm, markets)
        repo.insert_plan(result.plan)
        return result

    return _call(run)


@pending.post("/simulate", operation_id="simulate")
def simulate(body: dto.SimulateRequest, repo: FarmRepository = Depends(get_repository)) -> dto.Simulation:
    optimizer = current_optimizer()
    if optimizer is None:
        raise HTTPException(501, "Contract only")

    def run() -> dto.Simulation:
        farm = repo.get_farm(body.farm_id)
        markets = repo.get_markets(body.farm_id)
        result = optimizer.simulate(body, farm, markets)
        return repo.insert_simulation(result)

    return _call(run)


@pending.post("/crisis/replan", operation_id="replan")
def replan(body: dto.ReplanRequest, repo: FarmRepository = Depends(get_repository)) -> dto.OptimizationResult:
    optimizer = current_optimizer()
    if optimizer is None:
        raise HTTPException(501, "Contract only")

    def run() -> dto.OptimizationResult:
        current = repo.get_plan(body.plan_id)
        if current.farm_id != body.farm_id:
            raise Conflict("Plan belongs to another farm")
        farm = repo.get_farm(body.farm_id)
        markets = repo.get_markets(body.farm_id)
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
