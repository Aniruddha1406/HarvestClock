"""FastAPI router for Smart Winter Irrigation."""
from __future__ import annotations

import json
from datetime import date
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from ..database.errors import NotFound
from ..database.factory import get_repository
from ..database.repository import FarmRepository
from .coefficients import (
    CropKey,
    GrowthStage,
    IrrigationMethod,
    SoilType,
    serialize_reference,
)
from .engine import (
    IrrigationLogEntry,
    IrrigationPlotConfig,
    build_plot_schedule,
    calculate_crop_water,
)
from .weather_adapter import IrrigationWeatherService

router = APIRouter(prefix="/api/irrigation", tags=["irrigation"], include_in_schema=False)

_weather_service = IrrigationWeatherService()


def set_irrigation_weather_service(service: IrrigationWeatherService) -> None:
    global _weather_service
    _weather_service = service


class CalculateWaterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    crop_key: CropKey
    growth_stage: GrowthStage
    soil_type: SoilType
    irrigation_method: IrrigationMethod
    acreage: float = Field(gt=0, le=10000)
    et0_mm: float = Field(ge=0, le=20)
    rain_mm: float = Field(default=0.0, ge=0, le=300)
    sensor_moisture_pct: float | None = Field(default=None, ge=0, le=100)
    days_since_last_watered: int | None = Field(default=None, ge=0, le=60)
    initial_moisture_pct: float = Field(default=72.0, ge=0, le=100)
    energy_cost_inr_per_1000l: float | None = Field(default=None, ge=0, le=500)


class CreatePlotRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    crop_key: CropKey
    crop_label: str | None = Field(default=None, max_length=60)
    acreage: float = Field(gt=0, le=10000)
    soil_type: SoilType = "loam"
    growth_stage: GrowthStage = "mid_season"
    irrigation_method: IrrigationMethod = "drip"
    sensor_moisture_pct: float | None = Field(default=None, ge=0, le=100)
    days_since_last_watered: int | None = Field(default=None, ge=0, le=60)
    initial_moisture_pct: float = Field(default=72.0, ge=0, le=100)
    baseline_method: IrrigationMethod = "flood"
    baseline_interval_days: int = Field(default=4, ge=1, le=30)
    baseline_depth_mm: float = Field(default=45.0, gt=0, le=200)
    energy_cost_inr_per_1000l: float | None = Field(default=None, ge=0, le=500)


class RecordLogRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    plot_id: str
    day: date
    planned_litres: float = Field(ge=0)
    actual_litres: float = Field(ge=0)
    notes: str = Field(default="", max_length=300)


def _list_plots(repo: FarmRepository, farm_id: str) -> list[IrrigationPlotConfig]:
    rows = repo.store.list("irrigation_plot", farm_id)
    return [IrrigationPlotConfig.model_validate_json(payload) for _, _, payload in rows]


def _list_logs(repo: FarmRepository, farm_id: str) -> list[IrrigationLogEntry]:
    rows = repo.store.list("irrigation_log", farm_id)
    entries = [IrrigationLogEntry.model_validate_json(payload) for _, _, payload in rows]
    entries.sort(key=lambda e: e.day, reverse=True)
    return entries


def _default_plots_from_farm(repo: FarmRepository, farm_id: str) -> list[IrrigationPlotConfig]:
    """Generate transparent starter plot suggestions from existing farm crops without persisting them."""
    farm = repo.get_farm(farm_id)
    name_to_key: dict[str, CropKey] = {
        "wheat": "wheat",
        "mustard": "mustard",
        "peas": "peas",
        "green peas": "peas",
        "potato": "potato",
        "cauliflower": "cauliflower",
        "spinach": "spinach",
    }
    suggestions: list[IrrigationPlotConfig] = []
    for crop in farm.crops:
        key = name_to_key.get(crop.name.strip().lower())
        if key is None:
            continue
        suggestions.append(
            IrrigationPlotConfig(
                id=f"suggested-{crop.id}",
                farm_id=farm.id,
                crop_key=key,
                crop_label=crop.name,
                acreage=1.0,
                soil_type="loam",
                growth_stage="mid_season",
                irrigation_method="drip",
                initial_moisture_pct=65.0,
                baseline_method="flood",
                baseline_interval_days=4,
                baseline_depth_mm=40.0,
            )
        )
    return suggestions


@router.get("/reference")
def get_reference() -> dict:
    return serialize_reference()


@router.get("/weather")
def get_irrigation_weather(
    latitude: float = 22.9,
    longitude: float = 88.39,
    timezone: str = "Asia/Kolkata",
) -> dict:
    if not (-90 <= latitude <= 90) or not (-180 <= longitude <= 180):
        raise HTTPException(422, "Invalid latitude or longitude.")
    return _weather_service.get_forecast(
        latitude=latitude,
        longitude=longitude,
        timezone_name=timezone,
    ).model_dump(mode="json")


@router.post("/calculate")
def calculate(body: CalculateWaterRequest) -> dict:
    return calculate_crop_water(**body.model_dump())


@router.get("/plots/{farm_id}")
def list_plots(farm_id: str, repo: FarmRepository = Depends(get_repository)) -> dict:
    try:
        repo.get_farm(farm_id)
    except NotFound as exc:
        raise HTTPException(404, str(exc)) from exc
    saved = _list_plots(repo, farm_id)
    return {
        "farm_id": farm_id,
        "plots": [p.model_dump(mode="json") for p in saved],
        "has_saved_plots": len(saved) > 0,
    }


@router.post("/plots/{farm_id}", status_code=201)
def create_plot(
    farm_id: str,
    body: CreatePlotRequest,
    repo: FarmRepository = Depends(get_repository),
) -> dict:
    try:
        repo.get_farm(farm_id)
    except NotFound as exc:
        raise HTTPException(404, str(exc)) from exc

    plot_id = f"irr-{uuid4().hex[:10]}"
    label = (body.crop_label or "").strip() or body.crop_key.capitalize()
    plot = IrrigationPlotConfig(
        id=plot_id,
        farm_id=farm_id,
        crop_key=body.crop_key,
        crop_label=label,
        acreage=body.acreage,
        soil_type=body.soil_type,
        growth_stage=body.growth_stage,
        irrigation_method=body.irrigation_method,
        sensor_moisture_pct=body.sensor_moisture_pct,
        days_since_last_watered=body.days_since_last_watered,
        initial_moisture_pct=body.initial_moisture_pct,
        baseline_method=body.baseline_method,
        baseline_interval_days=body.baseline_interval_days,
        baseline_depth_mm=body.baseline_depth_mm,
        energy_cost_inr_per_1000l=body.energy_cost_inr_per_1000l,
    )
    with repo.store.transaction():
        repo.store.put(
            "irrigation_plot",
            farm_id,
            plot.id,
            json.dumps(plot.model_dump(mode="json")),
            0,
            overwrite=False,
        )
    return plot.model_dump(mode="json")


@router.delete("/plots/{farm_id}/{plot_id}")
def delete_plot(
    farm_id: str,
    plot_id: str,
    repo: FarmRepository = Depends(get_repository),
) -> dict:
    deleted = repo.store.delete("irrigation_plot", farm_id, plot_id)
    if not deleted:
        raise HTTPException(404, f"Irrigation plot {plot_id} was not found.")
    return {"deleted": True, "plot_id": plot_id}


@router.get("/logs/{farm_id}")
def list_logs(farm_id: str, repo: FarmRepository = Depends(get_repository)) -> dict:
    logs = _list_logs(repo, farm_id)
    by_crop: dict[str, float] = {}
    for entry in logs:
        by_crop[entry.crop_label] = round(by_crop.get(entry.crop_label, 0.0) + entry.actual_litres, 1)
    return {
        "farm_id": farm_id,
        "logs": [e.model_dump(mode="json") for e in logs],
        "crop_totals_litres": by_crop,
    }


@router.post("/logs/{farm_id}", status_code=201)
def record_log(
    farm_id: str,
    body: RecordLogRequest,
    repo: FarmRepository = Depends(get_repository),
) -> dict:
    plots = {p.id: p for p in _list_plots(repo, farm_id)}
    plot = plots.get(body.plot_id)
    if plot is None:
        # Allow logging against suggested plot IDs from current farm crops as well
        suggested = {p.id: p for p in _default_plots_from_farm(repo, farm_id)}
        plot = suggested.get(body.plot_id)
    if plot is None:
        raise HTTPException(404, f"Irrigation plot {body.plot_id} was not found for farm {farm_id}.")

    log_id = f"{plot.id}-{body.day.isoformat()}"
    entry = IrrigationLogEntry(
        id=log_id,
        farm_id=farm_id,
        plot_id=plot.id,
        crop_key=plot.crop_key,
        crop_label=plot.crop_label,
        day=body.day,
        planned_litres=body.planned_litres,
        actual_litres=body.actual_litres,
        notes=body.notes.strip(),
        completed=True,
    )
    with repo.store.transaction():
        repo.store.put(
            "irrigation_log",
            farm_id,
            entry.id,
            json.dumps(entry.model_dump(mode="json")),
            0,
            overwrite=True,
        )
    return entry.model_dump(mode="json")


@router.get("/dashboard/{farm_id}")
def get_dashboard(farm_id: str, repo: FarmRepository = Depends(get_repository)) -> dict:
    try:
        farm = repo.get_farm(farm_id)
    except NotFound as exc:
        raise HTTPException(404, str(exc)) from exc

    saved_plots = _list_plots(repo, farm_id)
    using_suggested_defaults = False
    if saved_plots:
        plots = saved_plots
    else:
        plots = _default_plots_from_farm(repo, farm_id)
        using_suggested_defaults = len(plots) > 0

    logs = _list_logs(repo, farm_id)
    weather = _weather_service.get_forecast(
        latitude=farm.latitude,
        longitude=farm.longitude,
        timezone_name=farm.timezone,
    )
    today = weather.days[0].day if weather.days else date.today()

    full_schedule = []
    all_advisories = []
    all_alerts = []
    total_baseline_l = 0.0
    total_optimized_l = 0.0
    total_baseline_cost = 0.0
    total_optimized_cost = 0.0
    crop_summaries = []

    for plot in plots:
        sched, advs, alrts, savings = build_plot_schedule(plot, weather.days, logs, today)
        full_schedule.extend(sched)
        all_advisories.extend(advs)
        all_alerts.extend(alrts)
        total_baseline_l += savings.baseline_litres_7d
        total_optimized_l += savings.optimized_litres_7d
        total_baseline_cost += savings.baseline_cost_inr_7d
        total_optimized_cost += savings.optimized_cost_inr_7d

        needs_attention = any(d.action in ("irrigate_now", "irrigate_planned") for d in sched[:2]) or any(
            a.severity == "high" for a in alrts
        )
        logged_l = sum(e.actual_litres for e in logs if e.plot_id == plot.id)
        crop_summaries.append(
            {
                "plot_id": plot.id,
                "crop_key": plot.crop_key,
                "crop_label": plot.crop_label,
                "acreage": plot.acreage,
                "soil_type": plot.soil_type,
                "growth_stage": plot.growth_stage,
                "irrigation_method": plot.irrigation_method,
                "latest_estimated_moisture_pct": sched[0].estimated_moisture_pct if sched else None,
                "moisture_source": sched[0].moisture_source if sched else "estimated_water_balance",
                "sensor_moisture_pct": plot.sensor_moisture_pct,
                "next_action": sched[0].action if sched else "monitor",
                "needs_attention": needs_attention,
                "water_need_7d_litres": savings.optimized_litres_7d,
                "water_consumed_litres": round(logged_l, 1),
                "savings_7d_litres": savings.litres_saved_7d,
                "savings_pct": savings.savings_pct,
                "cost_saved_7d_inr": savings.cost_saved_inr_7d,
                "estimated_cost_7d_inr": savings.optimized_cost_inr_7d,
                "baseline_assumption": savings.baseline_assumption,
            }
        )

    total_area_acres = round(sum(p.acreage for p in plots), 2)
    total_consumed_l = round(sum(e.actual_litres for e in logs), 1)
    total_saved_l = round(total_baseline_l - total_optimized_l, 1)
    total_saved_pct = round((total_saved_l / total_baseline_l) * 100.0, 1) if total_baseline_l > 0 else 0.0
    total_cost_saved = round(total_baseline_cost - total_optimized_cost, 2)

    history_by_crop: dict[str, float] = {}
    for entry in logs:
        history_by_crop[entry.crop_label] = round(history_by_crop.get(entry.crop_label, 0.0) + entry.actual_litres, 1)

    return {
        "farm_id": farm.id,
        "farm_name": farm.name,
        "using_suggested_defaults": using_suggested_defaults,
        "weather": weather.model_dump(mode="json"),
        "summary": {
            "total_area_acres": total_area_acres,
            "plot_count": len(plots),
            "crops_needing_attention": sum(1 for c in crop_summaries if c["needs_attention"]),
            "estimated_water_need_7d_litres": round(total_optimized_l, 1),
            "water_consumed_litres": total_consumed_l,
            "baseline_water_7d_litres": round(total_baseline_l, 1),
            "potential_savings_litres": total_saved_l,
            "potential_savings_pct": total_saved_pct,
            "estimated_irrigation_cost_7d_inr": round(total_optimized_cost, 2),
            "estimated_cost_saved_7d_inr": total_cost_saved,
        },
        "plots": crop_summaries,
        "schedule": [item.model_dump(mode="json") for item in sorted(full_schedule, key=lambda x: (x.day, x.crop_label))],
        "advisories": [a.model_dump(mode="json") for a in all_advisories],
        "alerts": [a.model_dump(mode="json") for a in all_alerts],
        "history": {
            "logs": [e.model_dump(mode="json") for e in logs],
            "crop_totals_litres": history_by_crop,
        },
        "assumptions_note": (
            "Soil moisture values are daily water-balance estimates unless a farmer sensor reading is provided. "
            "Water savings compare the weather-aware plan against the configured baseline flood/interval schedule. "
            + (
                "Starter plots are auto-suggested from your farm's Rabi crops (1 acre loam drip assumed) — save custom plots to personalize."
                if using_suggested_defaults
                else ""
            )
        ),
    }
