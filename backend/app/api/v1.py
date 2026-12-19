from datetime import date, datetime, timedelta, timezone
import hashlib
import json
import math
import uuid

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field

from ..database.errors import Conflict, NotFound
from .auth import authorized_repository
from ..database.repository import FarmRepository
from ..intelligence.advisory import FarmAdvisoriesResponse
from ..intelligence.market import MarketDataError
from ..intelligence.weather import WeatherProviderError
from ..models import v1 as dto
from . import waste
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


@pending.get("/farms", include_in_schema=False)
def list_farms(repo: FarmRepository = Depends(authorized_repository)) -> list[dto.Farm]:
    return repo.list_owned_farms()


@pending.post("/farms", operation_id="create_farm", status_code=201)
def create_farm(body: dto.FarmInput, repo: FarmRepository = Depends(authorized_repository)) -> dto.Farm:
    return _call(lambda: repo.create_farm(body))


@pending.get("/farms/{id}", operation_id="get_farm")
def get_farm(id: dto.Id, repo: FarmRepository = Depends(authorized_repository)) -> dto.Farm:
    return _call(lambda: repo.get_farm(id))


@pending.post("/farms/{id}/crops", operation_id="add_crop", status_code=201)
def add_crop(id: dto.Id, body: dto.CropInput, repo: FarmRepository = Depends(authorized_repository)) -> dto.Crop:
    return _call(lambda: repo.add_crop(id, body))


@pending.put("/farms/{id}/crops/{crop_id}", operation_id="replace_crop")
def replace_crop(
    id: dto.Id,
    crop_id: dto.Id,
    body: dto.CropInput,
    repo: FarmRepository = Depends(authorized_repository),
) -> dto.Crop:
    return _call(lambda: repo.replace_crop(id, crop_id, body))


@pending.delete("/farms/{id}/crops/{crop_id}", operation_id="delete_crop")
def delete_crop(id: dto.Id, crop_id: dto.Id, repo: FarmRepository = Depends(authorized_repository)) -> dto.Farm:
    return _call(lambda: repo.delete_crop(id, crop_id))


@pending.get("/farms/{id}/resources", operation_id="get_resources")
def get_resources(id: dto.Id, repo: FarmRepository = Depends(authorized_repository)) -> dto.Resource:
    return _call(lambda: repo.get_resources(id))


@pending.put("/farms/{id}/resources", operation_id="replace_resources")
def replace_resources(
    id: dto.Id,
    body: dto.Resource,
    repo: FarmRepository = Depends(authorized_repository),
) -> dto.Resource:
    return _call(lambda: repo.replace_resources(id, body))


@pending.get("/weather/{farm_id}", operation_id="get_weather")
def get_weather(
    farm_id: dto.Id,
    response: Response,
    location_live: bool = False,
    latitude: float | None = None,
    longitude: float | None = None,
    repo: FarmRepository = Depends(authorized_repository),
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
    repo: FarmRepository = Depends(authorized_repository),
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


def _plan_fingerprints(
    *,
    farm: dto.Farm,
    result: dto.OptimizationResult,
    as_of: date,
    through: date,
) -> tuple[str, str]:
    input_payload = {
        "farm_id": farm.id,
        "as_of": as_of.isoformat(),
        "through": through.isoformat(),
        "crops": sorted(
            [c.model_dump(mode="json") for c in farm.crops],
            key=lambda item: str(item["id"]),
        ),
        "resources": farm.resources.model_dump(mode="json"),
    }
    output_payload = {
        "totals": result.plan.totals.model_dump(mode="json"),
        "allocations": sorted(
            [a.model_dump(mode="json") for a in result.plan.allocations],
            key=lambda item: (
                str(item["crop_id"]),
                str(item["market_id"]),
                str(item["harvest_day"]),
                str(item["sale_day"]),
                int(item["quantity_kg"]),
            ),
        ),
    }
    in_hash = hashlib.sha256(
        json.dumps(input_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    out_hash = hashlib.sha256(
        json.dumps(output_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return in_hash, out_hash


def _build_plan_record(
    *,
    farm: dto.Farm,
    result: dto.OptimizationResult,
    as_of: date,
    through: date,
    name: str,
    strategy: str = "custom",
    markets: dto.Markets | None = None,
    is_farmer_saved: bool = True,
) -> dict:
    plan = result.plan
    in_hash, out_hash = _plan_fingerprints(farm=farm, result=result, as_of=as_of, through=through)
    return {
        "plan_id": plan.id,
        "farm_id": farm.id,
        "name": name,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "as_of": as_of.isoformat(),
        "through": through.isoformat(),
        "status": plan.status,
        "source": plan.source,
        "is_farmer_saved": is_farmer_saved,
        "strategy": strategy,
        "input_fingerprint": in_hash,
        "output_fingerprint": out_hash,
        "crop_count": len(farm.crops),
        "crops": [c.model_dump(mode="json") for c in farm.crops],
        "resources": farm.resources.model_dump(mode="json"),
        "operating_budget_paise": farm.resources.operating_budget_paise,
        "totals": plan.totals.model_dump(mode="json"),
        "plan": plan.model_dump(mode="json"),
        "explanation": result.explanation.model_dump(mode="json"),
        "warnings": list(result.warnings),
        **({"market_snapshot": markets.model_dump(mode="json")} if markets is not None else {}),
    }


STRATEGY_NAMES = {
    "best_winter": "Best Winter Plan",
    "low_budget": "Low Budget Winter Plan",
    "max_profit": "Maximum Profit Plan",
    "early_harvest": "Early Harvest Strategy",
    "low_resource": "Low Resource Plan",
    "weather_safe": "Weather-Safe Plan",
    "balanced": "Balanced Harvest Plan",
}


class GeneratePlanRequest(BaseModel):
    farm_id: dto.Id
    as_of: date
    through: date
    name: str | None = Field(default=None, max_length=120)
    strategy: str = Field(default="custom", max_length=40)
    crop_ids: list[dto.Id] | None = None
    workers: int | None = Field(default=None, ge=0)
    truck_kg_per_day: int | None = Field(default=None, ge=0)
    storage_capacity_kg: int | None = Field(default=None, ge=0)
    operating_budget_paise: int | None = Field(default=None, ge=0)


class CarryoverRequest(BaseModel):
    farm_id: dto.Id
    day: date
    actual_harvest_kg: dict[str, int]
    through: date | None = None


@pending.post("/optimize", operation_id="optimize")
def optimize(
    body: dto.OptimizeRequest,
    markets_live: bool = False,
    repo: FarmRepository = Depends(authorized_repository),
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
        repo.save_plan_record(
            _build_plan_record(
                farm=farm,
                result=result,
                as_of=body.as_of,
                through=body.through,
                markets=markets,
                name=f"Harvest Plan ({body.as_of.isoformat()} to {body.through.isoformat()})",
            )
        )
        return result

    return _call(run)


@pending.post("/simulate", operation_id="simulate")
def simulate(
    body: dto.SimulateRequest,
    markets_live: bool = False,
    repo: FarmRepository = Depends(authorized_repository),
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
    repo: FarmRepository = Depends(authorized_repository),
) -> dto.OptimizationResult:
    optimizer = current_optimizer()
    if optimizer is None:
        raise HTTPException(501, "Contract only")

    def run() -> dto.OptimizationResult:
        current = repo.get_plan(body.plan_id)
        if current.farm_id != body.farm_id:
            raise Conflict("Plan belongs to another farm")
        farm = repo.get_farm(body.farm_id)
        base_record = repo.get_plan_record(current.id, farm.id)
        working_farm = farm.model_copy(deep=True)
        if base_record.get("crops"):
            working_farm.crops = [dto.Crop.model_validate(c) for c in base_record["crops"]]
        if base_record.get("resources"):
            working_farm.resources = dto.Resource.model_validate(base_record["resources"])
        snapshot = base_record.get("market_snapshot")
        if snapshot:
            markets = dto.Markets.model_validate(snapshot)
        else:
            markets, _ = _resolve_markets_for_planning(working_farm, body.as_of, repo, markets_live=markets_live)
        result = optimizer.replan(body, working_farm, markets, current)
        if not snapshot:
            result.warnings.append("The original plan has no saved market snapshot. Both schedules use the available market inputs for this run.")
        if result.plan.id == current.id:
            raise Conflict("Replan must create a new plan id")
        repo.insert_plan(result.plan)
        repo.save_plan_record(
            _build_plan_record(
                farm=working_farm,
                result=result,
                as_of=body.as_of,
                through=body.through,
                markets=markets,
                name=f"Crisis Replan ({body.event.kind.replace('_', ' ')})",
                is_farmer_saved=False,
            )
        )
        return result

    return _call(run)


@pending.post("/plans/generate", include_in_schema=False)
def generate_plan(
    body: GeneratePlanRequest,
    markets_live: bool = False,
    repo: FarmRepository = Depends(authorized_repository),
) -> dict:
    optimizer = current_optimizer()
    if optimizer is None:
        raise HTTPException(501, "Contract only")
    if body.through < body.as_of:
        raise HTTPException(422, "Reversed planning horizon: through must be on or after as_of.")

    def run() -> dict:
        base_farm = repo.get_farm(body.farm_id)
        working_farm = base_farm.model_copy(deep=True)
        if body.crop_ids is not None:
            selected_ids = set(body.crop_ids)
            working_farm.crops = [c for c in working_farm.crops if c.id in selected_ids]
            if not working_farm.crops:
                raise HTTPException(422, "Select at least one crop to generate a harvest plan.")
        if body.workers is not None:
            working_farm.resources.workers = body.workers
        if body.truck_kg_per_day is not None:
            working_farm.resources.truck_kg_per_day = body.truck_kg_per_day
        if body.storage_capacity_kg is not None:
            working_farm.resources.storage.capacity_kg = body.storage_capacity_kg
        if body.operating_budget_paise is not None:
            working_farm.resources.operating_budget_paise = body.operating_budget_paise

        opt_req = dto.OptimizeRequest(farm_id=body.farm_id, as_of=body.as_of, through=body.through)
        markets, market_report = _resolve_markets_for_planning(working_farm, body.as_of, repo, markets_live=markets_live)
        if isinstance(optimizer, IntegratedOptimizer):
            result = optimizer.optimize(opt_req, working_farm, markets, market_report=market_report)
        else:
            result = optimizer.optimize(opt_req, working_farm, markets)

        in_hash, out_hash = _plan_fingerprints(
            farm=working_farm,
            result=result,
            as_of=body.as_of,
            through=body.through,
        )
        existing = repo.find_equivalent_plan_record(body.farm_id, in_hash, out_hash)
        if existing is not None:
            return {
                "duplicate": True,
                "existing_plan": existing,
                "result": {
                    "plan": existing["plan"],
                    "explanation": existing["explanation"],
                    "warnings": existing["warnings"],
                },
                "message": (
                    f"An equivalent plan ('{existing['name']}') with identical inputs and optimizer "
                    "results already exists in your saved plans."
                ),
            }

        custom_name = (body.name or "").strip()
        if not custom_name:
            base_label = STRATEGY_NAMES.get(body.strategy, "Custom Harvest Plan")
            existing_count = len(repo.list_plan_records(body.farm_id))
            custom_name = f"{base_label} #{existing_count + 1}" if existing_count > 0 else base_label

        repo.insert_plan(result.plan)
        record = repo.save_plan_record(
            _build_plan_record(
                farm=working_farm,
                result=result,
                as_of=body.as_of,
                through=body.through,
                name=custom_name,
                markets=markets,
                strategy=body.strategy,
            )
        )
        return {
            "duplicate": False,
            "saved_plan": record,
            "result": result.model_dump(mode="json"),
        }

    return _call(run)


@pending.get("/plans", include_in_schema=False)
def list_plans(farm_id: dto.Id, repo: FarmRepository = Depends(authorized_repository)) -> dict:
    return _call(lambda: {"farm_id": farm_id, "plans": repo.list_plan_records(farm_id)})


@pending.get("/plans/{id}", operation_id="get_plan")
def get_plan(
    id: dto.Id,
    farm_id: dto.Id | None = None,
    repo: FarmRepository = Depends(authorized_repository),
) -> dto.HarvestPlan:
    def run() -> dto.HarvestPlan:
        plan = repo.get_plan(id)
        if farm_id is not None and plan.farm_id != farm_id:
            raise Conflict("Plan belongs to another farm")
        return plan

    return _call(run)


@pending.get("/plans/{id}/detail", include_in_schema=False)
def get_plan_detail(
    id: dto.Id,
    farm_id: dto.Id | None = None,
    repo: FarmRepository = Depends(authorized_repository),
) -> dict:
    return _call(lambda: repo.get_plan_record(id, farm_id=farm_id))


@pending.delete("/plans/{id}", include_in_schema=False)
def delete_plan_route(
    id: dto.Id,
    farm_id: dto.Id,
    repo: FarmRepository = Depends(authorized_repository),
) -> dict:
    return _call(lambda: repo.delete_plan(id, farm_id))


@pending.post("/plans/{id}/approve", operation_id="approve_plan")
def approve_plan(
    id: dto.Id,
    body: dto.Approval,
    repo: FarmRepository = Depends(authorized_repository),
) -> dto.HarvestPlan:
    def approve():
        plan = repo.get_plan(id)
        if plan.farm_id != body.farm_id:
            raise Conflict("Plan belongs to another farm")
        optimizer = current_optimizer()
        if isinstance(optimizer, IntegratedOptimizer):
            optimizer.resume_approval(id, plan.farm_id)
        return repo.approve_plan(id, body.farm_id)
    return _call(approve)


@pending.get("/advisories/{farm_id}", operation_id="get_advisories", include_in_schema=False)
def get_advisories(
    farm_id: dto.Id,
    latitude: float | None = None,
    longitude: float | None = None,
    repo: FarmRepository = Depends(authorized_repository),
) -> FarmAdvisoriesResponse:
    if (latitude is None) != (longitude is None):
        raise HTTPException(422, "Both latitude and longitude must be provided together.")
    if latitude is not None and not (-90 <= latitude <= 90):
        raise HTTPException(422, "Latitude must be between -90 and 90.")
    if longitude is not None and not (-180 <= longitude <= 180):
        raise HTTPException(422, "Longitude must be between -180 and 180.")
    intelligence = current_intelligence()
    if not isinstance(intelligence, IntegratedIntelligence):
        raise HTTPException(501, "Contract only")
    farm = _call(lambda: repo.get_farm(farm_id))
    return intelligence.get_advisories(farm, latitude=latitude, longitude=longitude)


@pending.post("/plans/{id}/carryover", include_in_schema=False)
def carryover_plan(
    id: dto.Id,
    body: CarryoverRequest,
    markets_live: bool = False,
    repo: FarmRepository = Depends(authorized_repository),
) -> dict:
    optimizer = current_optimizer()
    if optimizer is None:
        raise HTTPException(501, "Contract only")

    def run() -> dict:
        current = repo.get_plan(id)
        if current.farm_id != body.farm_id:
            raise Conflict("Plan belongs to another farm")
        farm = repo.get_farm(body.farm_id)
        try:
            saved_rec = repo.get_plan_record(id, farm_id=body.farm_id)
            base_crops = [dto.Crop.model_validate(c) for c in saved_rec["crops"]]
            base_resources = dto.Resource.model_validate(saved_rec["resources"])
            base_as_of = date.fromisoformat(saved_rec["as_of"])
            base_through = date.fromisoformat(saved_rec["through"])
            base_name = str(saved_rec["name"])
            base_strategy = str(saved_rec.get("strategy") or "custom")
        except NotFound:
            base_crops = list(farm.crops)
            base_resources = farm.resources
            base_as_of = min((a.harvest_day for a in current.allocations), default=body.day)
            base_through = max((a.sale_day for a in current.allocations), default=body.day)
            base_name = f"Plan {id[:8]}"
            base_strategy = "custom"

        working_farm = farm.model_copy(deep=True)
        working_farm.crops = base_crops
        working_farm.resources = base_resources
        crops_by_id = {c.id: c for c in base_crops}

        next_day = body.day + timedelta(days=1)
        horizon_through = max(
            body.through or base_through,
            max((c.window_end for c in base_crops), default=next_day),
        )
        if next_day > horizon_through:
            raise HTTPException(422, f"No remaining days after {body.day.isoformat()} to reschedule harvest.")

        kept_allocs: list[dto.Allocation] = [
            a for a in current.allocations if a.harvest_day < body.day
        ]
        day_allocs_by_crop: dict[str, list[dto.Allocation]] = {}
        for a in current.allocations:
            if a.harvest_day == body.day:
                day_allocs_by_crop.setdefault(a.crop_id, []).append(a)

        shortfall_notes: list[str] = []
        for cid, allocs in day_allocs_by_crop.items():
            planned_day_kg = sum(a.quantity_kg for a in allocs)
            actual_day_kg = max(0, min(planned_day_kg, int(body.actual_harvest_kg.get(cid, planned_day_kg))))
            if actual_day_kg < planned_day_kg:
                cname = crops_by_id[cid].name if cid in crops_by_id else cid
                shortfall_notes.append(f"{cname}: {planned_day_kg - actual_day_kg} kg uncompleted on {body.day.isoformat()}")
            remaining_actual = actual_day_kg
            rate = crops_by_id[cid].kg_per_worker_day if cid in crops_by_id else 1
            for a in allocs:
                if remaining_actual <= 0:
                    break
                take = min(remaining_actual, a.quantity_kg)
                if take == a.quantity_kg:
                    kept_allocs.append(a)
                else:
                    rev = (a.revenue_paise * take) // a.quantity_kg
                    cost = (a.cost_paise * take) // a.quantity_kg
                    workers_needed = max(1, min(a.workers, math.ceil(take / max(1, rate))))
                    kept_allocs.append(
                        a.model_copy(
                            update={
                                "quantity_kg": take,
                                "workers": workers_needed,
                                "revenue_paise": rev,
                                "cost_paise": cost,
                                "net_paise": rev - cost,
                            }
                        )
                    )
                remaining_actual -= take

        completed_by_crop: dict[str, int] = {}
        for a in kept_allocs:
            completed_by_crop[a.crop_id] = completed_by_crop.get(a.crop_id, 0) + a.quantity_kg

        remaining_crops: list[dto.Crop] = []
        rescheduled_kg: dict[str, int] = {}
        carry_warnings: list[str] = []
        for crop in base_crops:
            rem = crop.quantity_kg - completed_by_crop.get(crop.id, 0)
            if rem <= 0:
                continue
            if crop.window_end < next_day:
                carry_warnings.append(
                    f"{crop.name}: {rem} kg remaining could not be rescheduled because its harvest window ended on {crop.window_end.isoformat()}."
                )
                continue
            rescheduled_kg[crop.id] = rem
            remaining_crops.append(
                crop.model_copy(
                    update={
                        "quantity_kg": rem,
                        "window_start": max(crop.window_start, next_day),
                    }
                )
            )

        future_allocs: list[dto.Allocation] = []
        future_explanation: dto.AIExplanation | None = None
        if remaining_crops:
            spent_cost_paise = sum(a.cost_paise for a in kept_allocs)
            remaining_resources = base_resources.model_copy(
                update={
                    "operating_budget_paise": max(0, base_resources.operating_budget_paise - spent_cost_paise)
                }
            )
            daily_limits: dict[date, dict[str, int]] = {}
            horizon_days = (horizon_through - next_day).days + 1
            for offset in range(max(0, horizon_days)):
                cur_day = next_day + timedelta(days=offset)
                used_storage = sum(
                    a.quantity_kg
                    for a in kept_allocs
                    if a.harvest_day <= cur_day < a.sale_day
                )
                used_truck = sum(
                    a.quantity_kg
                    for a in kept_allocs
                    if a.sale_day == cur_day
                )
                if used_storage > 0 or used_truck > 0:
                    daily_limits[cur_day] = {
                        "storage_capacity_kg": max(0, base_resources.storage.capacity_kg - used_storage),
                        "truck_kg_per_day": max(0, base_resources.truck_kg_per_day - used_truck),
                    }

            rem_farm = working_farm.model_copy(
                update={"crops": remaining_crops, "resources": remaining_resources}
            )
            rem_req = dto.OptimizeRequest(farm_id=body.farm_id, as_of=next_day, through=horizon_through)
            market_as_of = base_as_of if rem_farm.source == "demo" else min(base_as_of, date.today())
            markets, market_report = _resolve_markets_for_planning(
                rem_farm, market_as_of, repo, markets_live=markets_live
            )
            if isinstance(optimizer, IntegratedOptimizer):
                markets, projected_extra = optimizer._project_live_markets(rem_farm, markets, rem_req)
                if projected_extra:
                    carry_warnings.append(
                        "Latest observed market rates were extended across remaining harvest window days for rescheduling."
                    )
                future_res = optimizer.optimize(
                    rem_req,
                    rem_farm,
                    markets,
                    market_report=market_report,
                    daily_resource_limits=daily_limits or None,
                )
            else:
                future_res = optimizer.optimize(rem_req, rem_farm, markets)
            future_allocs = list(future_res.plan.allocations)
            future_explanation = future_res.explanation
            carry_warnings.extend(future_res.warnings)

        scheduled_future_by_crop: dict[str, int] = {}
        for a in future_allocs:
            scheduled_future_by_crop[a.crop_id] = scheduled_future_by_crop.get(a.crop_id, 0) + a.quantity_kg

        actual_rescheduled_kg: dict[str, int] = {}
        for crop in remaining_crops:
            moved = scheduled_future_by_crop.get(crop.id, 0)
            if moved > 0:
                actual_rescheduled_kg[crop.id] = moved
            unscheduled = crop.quantity_kg - moved
            if unscheduled > 0:
                carry_warnings.append(
                    f"{crop.name}: {unscheduled} kg could not fit in remaining labour, transport, budget, or market demand through {crop.window_end.isoformat()}."
                )

        merged_allocs = sorted(
            kept_allocs + future_allocs,
            key=lambda a: (a.harvest_day, a.sale_day, a.crop_id, a.market_id),
        )
        total_rev = sum(a.revenue_paise for a in merged_allocs)
        total_cost = sum(a.cost_paise for a in merged_allocs)
        new_plan = dto.HarvestPlan(
            id=str(uuid.uuid4()),
            farm_id=body.farm_id,
            status="draft",
            allocations=merged_allocs,
            totals=dto.Returns(
                revenue_paise=total_rev,
                cost_paise=total_cost,
                net_paise=total_rev - total_cost,
            ),
            source=current.source,
        )
        reasons = list(shortfall_notes) or [f"Logged end-of-day harvest progress on {body.day.isoformat()}."]
        if actual_rescheduled_kg:
            summary_items = [
                f"{crops_by_id[cid].name if cid in crops_by_id else cid} ({kg} kg)"
                for cid, kg in actual_rescheduled_kg.items()
            ]
            reasons.append(f"Rescheduled remaining harvest from {next_day.isoformat()} onward: {', '.join(summary_items)}.")
        if future_explanation and future_explanation.reasons:
            reasons.extend(future_explanation.reasons[:2])

        explanation = dto.AIExplanation(
            summary=(
                f"Carryover plan after {body.day.isoformat()}: completed harvests preserved and remaining quantities "
                f"rescheduled across {next_day.isoformat()}–{horizon_through.isoformat()}."
            ),
            reasons=reasons,
            assumptions=future_explanation.assumptions if future_explanation else [],
            generator=future_explanation.generator if future_explanation else "rules",
        )
        result = dto.OptimizationResult(plan=new_plan, explanation=explanation, warnings=carry_warnings)
        repo.insert_plan(new_plan)
        record = repo.save_plan_record(
            _build_plan_record(
                farm=working_farm,
                result=result,
                as_of=base_as_of,
                through=horizon_through,
                name=f"{base_name} (Rescheduled after {body.day.isoformat()})",
                strategy=base_strategy,
            )
        )
        return {
            "saved_plan": record,
            "result": result.model_dump(mode="json"),
            "rescheduled_kg": actual_rescheduled_kg,
        }

    return _call(run)


@pending.post("/assistant/chat", operation_id="chat")
def chat(body: dto.ChatRequest, repo: FarmRepository = Depends(authorized_repository)) -> dto.AIExplanation:
    intelligence = current_intelligence()
    if intelligence is None:
        raise HTTPException(501, "Contract only")
    farm = _call(lambda: repo.get_farm(body.farm_id))
    if isinstance(intelligence, IntegratedIntelligence):
        return intelligence.chat_with_farm(farm, body.message, body.language)
    return intelligence.explain(body.farm_id, body.message, body.language)


router.include_router(pending)
router.include_router(waste.router)
