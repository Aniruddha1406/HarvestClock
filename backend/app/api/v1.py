from fastapi import APIRouter, HTTPException

from ..models import v1 as dto

router = APIRouter(prefix="/api/v1")


@router.get("/health", operation_id="health")
def health() -> dto.Health:
    return dto.Health(status="ok", version="v1")


pending = APIRouter(responses={
    404: {"description": "Unknown entity"},
    409: {"description": "Conflicting state or infeasible request"},
    501: {"description": "Foundation stub"},
})


@pending.post("/farms", operation_id="create_farm", status_code=201)
def create_farm(body: dto.FarmInput) -> dto.Farm:
    raise HTTPException(501, "Contract only")


@pending.get("/farms/{id}", operation_id="get_farm")
def get_farm(id: dto.Id) -> dto.Farm:
    raise HTTPException(501, "Contract only")


@pending.post("/farms/{id}/crops", operation_id="add_crop", status_code=201)
def add_crop(id: dto.Id, body: dto.CropInput) -> dto.Crop:
    raise HTTPException(501, "Contract only")


@pending.put("/farms/{id}/crops/{crop_id}", operation_id="replace_crop")
def replace_crop(id: dto.Id, crop_id: dto.Id, body: dto.CropInput) -> dto.Crop:
    raise HTTPException(501, "Contract only")


@pending.delete("/farms/{id}/crops/{crop_id}", operation_id="delete_crop")
def delete_crop(id: dto.Id, crop_id: dto.Id) -> dto.Farm:
    raise HTTPException(501, "Contract only")


@pending.get("/farms/{id}/resources", operation_id="get_resources")
def get_resources(id: dto.Id) -> dto.Resource:
    raise HTTPException(501, "Contract only")


@pending.put("/farms/{id}/resources", operation_id="replace_resources")
def replace_resources(id: dto.Id, body: dto.Resource) -> dto.Resource:
    raise HTTPException(501, "Contract only")


@pending.get("/weather/{farm_id}", operation_id="get_weather")
def get_weather(farm_id: dto.Id) -> dto.WeatherForecast:
    raise HTTPException(501, "Contract only")


@pending.get("/markets/{farm_id}", operation_id="get_markets")
def get_markets(farm_id: dto.Id) -> dto.Markets:
    raise HTTPException(501, "Contract only")


@pending.post("/optimize", operation_id="optimize")
def optimize(body: dto.OptimizeRequest) -> dto.OptimizationResult:
    raise HTTPException(501, "Contract only")


@pending.post("/simulate", operation_id="simulate")
def simulate(body: dto.SimulateRequest) -> dto.Simulation:
    raise HTTPException(501, "Contract only")


@pending.post("/crisis/replan", operation_id="replan")
def replan(body: dto.ReplanRequest) -> dto.OptimizationResult:
    raise HTTPException(501, "Contract only")


@pending.get("/plans/{id}", operation_id="get_plan")
def get_plan(id: dto.Id) -> dto.HarvestPlan:
    raise HTTPException(501, "Contract only")


@pending.post("/plans/{id}/approve", operation_id="approve_plan")
def approve_plan(id: dto.Id, body: dto.Approval) -> dto.HarvestPlan:
    raise HTTPException(501, "Contract only")


@pending.post("/assistant/chat", operation_id="chat")
def chat(body: dto.ChatRequest) -> dto.AIExplanation:
    raise HTTPException(501, "Contract only")


router.include_router(pending)
