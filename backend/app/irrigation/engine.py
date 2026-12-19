"""Daily soil-water balance, 7-day smart winter irrigation scheduler, advisories, and savings."""
from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .coefficients import (
    CROP_PROFILES,
    METHOD_PROFILES,
    SOIL_PROFILES,
    CropKey,
    GrowthStage,
    IrrigationMethod,
    SoilType,
    crop_water_mm,
    effective_rainfall_mm,
    gross_irrigation_mm,
    mm_to_litres,
)
from .weather_adapter import IrrigationWeatherDay

# Practical maximum net water depth per single watering event (mm) to avoid runoff,
# deep percolation, and winter root waterlogging.
MAX_NET_DEPTH_MM_PER_EVENT: dict[IrrigationMethod, float] = {
    "drip": 35.0,
    "sprinkler": 40.0,
    "furrow": 50.0,
    "flood": 55.0,
}


def estimate_moisture_from_last_watered(
    *,
    days_since_last_watered: int,
    et0_mm: float,
    kc: float,
    taw_mm: float,
) -> float:
    """Estimate current available soil moisture % from days since last irrigation."""
    daily_use = max(0.5, crop_water_mm(et0_mm, kc))
    estimated_dep = min(taw_mm, daily_use * max(0, days_since_last_watered))
    pct = (1.0 - estimated_dep / max(1.0, taw_mm)) * 100.0
    return round(max(10.0, min(100.0, pct)), 1)


class IrrigationPlotConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    farm_id: str
    crop_key: CropKey
    crop_label: str
    acreage: float = Field(gt=0, le=10000)
    soil_type: SoilType
    growth_stage: GrowthStage
    irrigation_method: IrrigationMethod
    # Optional farmer-entered actual sensor reading (% of available water, 0–100)
    sensor_moisture_pct: float | None = Field(default=None, ge=0, le=100)
    # Optional farmer-friendly input: how many days ago the field was last watered
    days_since_last_watered: int | None = Field(default=None, ge=0, le=60)
    # Optional initial estimated moisture when neither sensor nor last-watered is provided
    initial_moisture_pct: float = Field(default=72.0, ge=0, le=100)
    # Baseline schedule assumptions used for savings comparison
    baseline_method: IrrigationMethod = "flood"
    baseline_interval_days: int = Field(default=4, ge=1, le=30)
    baseline_depth_mm: float = Field(default=45.0, gt=0, le=200)
    energy_cost_inr_per_1000l: float | None = Field(default=None, ge=0, le=500)


class IrrigationLogEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    farm_id: str
    plot_id: str
    crop_key: CropKey
    crop_label: str
    day: date
    planned_litres: float = Field(ge=0)
    actual_litres: float = Field(ge=0)
    notes: str = ""
    completed: bool = True


class IrrigationDayPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    plot_id: str
    crop_key: CropKey
    crop_label: str
    day: date
    et0_mm: float
    kc: float
    etc_mm: float
    rainfall_mm: float
    effective_rain_mm: float
    min_temp_c: float
    max_temp_c: float
    depletion_start_mm: float
    depletion_end_mm: float
    taw_mm: float
    raw_mm: float
    # moisture_before_pct is the soil moisture at the start of the day (matches sensor on Day 0).
    moisture_before_pct: float
    moisture_after_pct: float
    # Kept for backwards compatibility; equals moisture_before_pct so Day 0 matches sensor input.
    estimated_moisture_pct: float
    moisture_source: Literal["sensor_anchored", "estimated_water_balance"]
    action: Literal["irrigate_now", "irrigate_planned", "skip_rain", "monitor", "completed"]
    net_irrigation_mm: float
    gross_irrigation_mm: float
    recommended_litres: float
    estimated_cost_inr: float
    staged_followup: bool = False
    reason: str
    completed: bool = False
    actual_litres: float | None = None
    cold_advisory: str | None = None


class ColdWeatherAdvisory(BaseModel):
    model_config = ConfigDict(extra="forbid")

    plot_id: str
    crop_label: str
    day: date
    severity: Literal["frost_watch", "cold_wave", "rainfall_shift"]
    min_temp_c: float
    rain_mm: float
    message: str


class IrrigationAlert(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["upcoming", "rain_change", "missed", "frost_watch"]
    severity: Literal["info", "warning", "high"]
    plot_id: str
    crop_label: str
    day: date
    message: str


class SavingsComparison(BaseModel):
    model_config = ConfigDict(extra="forbid")

    baseline_litres_7d: float
    optimized_litres_7d: float
    litres_saved_7d: float
    savings_pct: float
    baseline_cost_inr_7d: float
    optimized_cost_inr_7d: float
    cost_saved_inr_7d: float
    baseline_assumption: str


def calculate_crop_water(
    *,
    crop_key: CropKey,
    growth_stage: GrowthStage,
    soil_type: SoilType,
    irrigation_method: IrrigationMethod,
    acreage: float,
    et0_mm: float,
    rain_mm: float = 0.0,
    sensor_moisture_pct: float | None = None,
    days_since_last_watered: int | None = None,
    initial_moisture_pct: float = 72.0,
    energy_cost_inr_per_1000l: float | None = None,
) -> dict:
    crop = CROP_PROFILES[crop_key]
    soil = SOIL_PROFILES[soil_type]
    method = METHOD_PROFILES[irrigation_method]

    kc = crop.kc[growth_stage]
    zr = crop.root_depth_m[growth_stage]
    taw_mm = round(soil.available_water_mm_per_m * zr, 2)
    raw_mm = round(taw_mm * crop.depletion_fraction, 2)
    etc_mm = crop_water_mm(et0_mm, kc)
    eff_rain = effective_rainfall_mm(rain_mm)

    if sensor_moisture_pct is not None:
        moisture_pct = round(sensor_moisture_pct, 1)
        moisture_source = "actual_sensor"
    elif days_since_last_watered is not None:
        moisture_pct = estimate_moisture_from_last_watered(
            days_since_last_watered=days_since_last_watered,
            et0_mm=et0_mm,
            kc=kc,
            taw_mm=taw_mm,
        )
        moisture_source = "estimated"
    else:
        moisture_pct = round(initial_moisture_pct, 1)
        moisture_source = "estimated"

    depletion_mm = round(taw_mm * (1.0 - moisture_pct / 100.0), 2)
    projected_depletion = max(0.0, min(taw_mm, round(depletion_mm + etc_mm - eff_rain, 2)))
    max_dose = MAX_NET_DEPTH_MM_PER_EVENT[irrigation_method]

    staged_followup = False
    if projected_depletion >= raw_mm:
        net_need_mm = round(min(projected_depletion, max_dose), 2)
        staged_followup = projected_depletion > max_dose
    else:
        net_need_mm = 0.0

    gross_need_mm = gross_irrigation_mm(net_need_mm, method.efficiency)
    remaining_dep = max(0.0, round(projected_depletion - net_need_mm, 2))
    moisture_after_pct = round(max(0.0, min(100.0, (1.0 - remaining_dep / max(1.0, taw_mm)) * 100.0)), 1)

    daily_etc_litres = mm_to_litres(etc_mm, acreage)
    gross_litres = mm_to_litres(gross_need_mm, acreage)
    cost_rate = energy_cost_inr_per_1000l if energy_cost_inr_per_1000l is not None else method.energy_cost_inr_per_1000l
    est_cost_inr = round((gross_litres / 1000.0) * cost_rate, 2)

    if net_need_mm > 0 and staged_followup:
        simple_recommendation = (
            f"Water your field today with a safe dose (~{round(gross_litres):,} L) — your soil is very dry, "
            "so split watering over the next couple of days to avoid runoff and waterlogging."
        )
    elif net_need_mm > 0:
        simple_recommendation = (
            f"Water your field today with about {round(gross_litres):,} L to bring soil moisture back to a healthy level."
        )
    elif eff_rain >= 3.0 and eff_rain >= etc_mm:
        simple_recommendation = "No watering needed today — expected rainfall will keep the soil moist."
    else:
        simple_recommendation = "No watering needed today — your soil still has enough moisture."

    return {
        "crop": crop.name,
        "crop_key": crop.key,
        "growth_stage": growth_stage,
        "soil_type": soil.name,
        "irrigation_method": method.name,
        "efficiency_pct": int(round(method.efficiency * 100)),
        "acreage": acreage,
        "et0_mm_per_day": round(et0_mm, 2),
        "kc": kc,
        "etc_mm_per_day": etc_mm,
        "rainfall_mm": round(rain_mm, 2),
        "effective_rainfall_mm": eff_rain,
        "root_depth_m": zr,
        "taw_mm": taw_mm,
        "raw_mm": raw_mm,
        "max_single_dose_mm": max_dose,
        "current_depletion_mm": depletion_mm,
        "projected_depletion_mm": projected_depletion,
        "moisture_pct": moisture_pct,
        "moisture_after_pct": moisture_after_pct,
        "moisture_source": moisture_source,
        "irrigation_needed_now": net_need_mm > 0,
        "staged_followup": staged_followup,
        "simple_recommendation": simple_recommendation,
        "net_irrigation_mm": net_need_mm,
        "gross_irrigation_mm": gross_need_mm,
        "daily_crop_water_litres": daily_etc_litres,
        "recommended_irrigation_litres": gross_litres,
        "energy_cost_inr_per_1000l": cost_rate,
        "estimated_cost_inr": est_cost_inr,
        "formula": (
            f"Crop water use = {et0_mm:.2f} × {kc:.2f} = {etc_mm:.2f} mm/day; "
            f"Single watering capped at {max_dose:.0f} mm net ({method.name}, {int(method.efficiency * 100)}% eff.)."
        ),
        "cold_advisory": crop.cold_advisory,
        "assumption_note": (
            "Uses standard winter crop reference numbers and local weather estimates. "
            + (
                "Current moisture uses your entered sensor reading."
                if moisture_source == "actual_sensor"
                else "Current moisture is an estimate, not a live sensor reading."
            )
        ),
    }


def build_plot_schedule(
    plot: IrrigationPlotConfig,
    weather_days: list[IrrigationWeatherDay],
    logs: list[IrrigationLogEntry],
    today: date,
) -> tuple[list[IrrigationDayPlan], list[ColdWeatherAdvisory], list[IrrigationAlert], SavingsComparison]:
    crop = CROP_PROFILES[plot.crop_key]
    soil = SOIL_PROFILES[plot.soil_type]
    method = METHOD_PROFILES[plot.irrigation_method]
    baseline_method = METHOD_PROFILES[plot.baseline_method]

    kc = crop.kc[plot.growth_stage]
    zr = crop.root_depth_m[plot.growth_stage]
    taw_mm = round(soil.available_water_mm_per_m * zr, 2)
    raw_mm = round(taw_mm * crop.depletion_fraction, 2)
    max_dose = MAX_NET_DEPTH_MM_PER_EVENT[plot.irrigation_method]

    cost_rate = (
        plot.energy_cost_inr_per_1000l
        if plot.energy_cost_inr_per_1000l is not None
        else method.energy_cost_inr_per_1000l
    )
    baseline_rate = (
        plot.energy_cost_inr_per_1000l
        if plot.energy_cost_inr_per_1000l is not None
        else baseline_method.energy_cost_inr_per_1000l
    )

    log_by_day = {entry.day: entry for entry in logs if entry.plot_id == plot.id}
    first_et0 = weather_days[0].et0_mm if weather_days else 2.0
    if plot.sensor_moisture_pct is not None:
        start_pct = round(plot.sensor_moisture_pct, 1)
        moisture_source: Literal["sensor_anchored", "estimated_water_balance"] = "sensor_anchored"
    elif plot.days_since_last_watered is not None:
        start_pct = estimate_moisture_from_last_watered(
            days_since_last_watered=plot.days_since_last_watered,
            et0_mm=first_et0,
            kc=kc,
            taw_mm=taw_mm,
        )
        moisture_source = "estimated_water_balance"
    else:
        start_pct = round(plot.initial_moisture_pct, 1)
        moisture_source = "estimated_water_balance"

    depletion = round(taw_mm * (1.0 - start_pct / 100.0), 2)

    schedule: list[IrrigationDayPlan] = []
    advisories: list[ColdWeatherAdvisory] = []
    alerts: list[IrrigationAlert] = []
    optimized_litres_total = 0.0
    optimized_cost_total = 0.0

    for idx, w in enumerate(weather_days):
        dep_start = depletion
        moisture_before_pct = round(max(0.0, min(100.0, (1.0 - dep_start / max(1.0, taw_mm)) * 100.0)), 1)
        etc_mm = crop_water_mm(w.et0_mm, kc)
        eff_rain = effective_rainfall_mm(w.rain_mm)
        next_dep = max(0.0, min(taw_mm, round(dep_start + etc_mm - eff_rain, 2)))
        log_entry = log_by_day.get(w.day)

        cold_note: str | None = None
        if w.min_temp_c <= crop.frost_threshold_c:
            cold_note = crop.cold_advisory
            advisories.append(
                ColdWeatherAdvisory(
                    plot_id=plot.id,
                    crop_label=plot.crop_label,
                    day=w.day,
                    severity="frost_watch",
                    min_temp_c=w.min_temp_c,
                    rain_mm=w.rain_mm,
                    message=(
                        f"{plot.crop_label}: night temperature may drop to {w.min_temp_c:.1f}°C "
                        f"(frost watch below {crop.frost_threshold_c:.1f}°C). {crop.cold_advisory}"
                    ),
                )
            )
            alerts.append(
                IrrigationAlert(
                    kind="frost_watch",
                    severity="high" if crop.frost_sensitive else "warning",
                    plot_id=plot.id,
                    crop_label=plot.crop_label,
                    day=w.day,
                    message=f"Frost watch ({w.min_temp_c:.1f}°C) for {plot.crop_label} on {w.day.isoformat()}.",
                )
            )
        elif w.min_temp_c <= crop.cold_wave_threshold_c:
            cold_note = (
                f"Cool night ({w.min_temp_c:.1f}°C): avoid late-evening overhead watering and check soil moisture "
                "before delaying critical crop-stage irrigation."
            )
            advisories.append(
                ColdWeatherAdvisory(
                    plot_id=plot.id,
                    crop_label=plot.crop_label,
                    day=w.day,
                    severity="cold_wave",
                    min_temp_c=w.min_temp_c,
                    rain_mm=w.rain_mm,
                    message=f"{plot.crop_label}: {cold_note}",
                )
            )

        if log_entry and log_entry.completed:
            applied_mm = log_entry.actual_litres / max(1.0, plot.acreage * 4046.856)
            net_applied = applied_mm * method.efficiency
            depletion = max(0.0, round(next_dep - net_applied, 2))
            moisture_after_pct = round(max(0.0, min(100.0, (1.0 - depletion / max(1.0, taw_mm)) * 100.0)), 1)
            cost_inr = round((log_entry.actual_litres / 1000.0) * cost_rate, 2)
            optimized_litres_total += log_entry.actual_litres
            optimized_cost_total += cost_inr
            schedule.append(
                IrrigationDayPlan(
                    plot_id=plot.id,
                    crop_key=plot.crop_key,
                    crop_label=plot.crop_label,
                    day=w.day,
                    et0_mm=w.et0_mm,
                    kc=kc,
                    etc_mm=etc_mm,
                    rainfall_mm=w.rain_mm,
                    effective_rain_mm=eff_rain,
                    min_temp_c=w.min_temp_c,
                    max_temp_c=w.max_temp_c,
                    depletion_start_mm=dep_start,
                    depletion_end_mm=depletion,
                    taw_mm=taw_mm,
                    raw_mm=raw_mm,
                    moisture_before_pct=moisture_before_pct,
                    moisture_after_pct=moisture_after_pct,
                    estimated_moisture_pct=moisture_before_pct,
                    moisture_source=moisture_source,
                    action="completed",
                    net_irrigation_mm=round(net_applied, 2),
                    gross_irrigation_mm=round(applied_mm, 2),
                    recommended_litres=round(log_entry.planned_litres, 1),
                    estimated_cost_inr=cost_inr,
                    staged_followup=False,
                    reason=f"Done — you recorded {log_entry.actual_litres:,.0f} L watered.",
                    completed=True,
                    actual_litres=log_entry.actual_litres,
                    cold_advisory=cold_note,
                )
            )
            continue

        # Decide whether to irrigate based on soil moisture vs refill threshold and rainfall
        next_day_rain = effective_rainfall_mm(weather_days[idx + 1].rain_mm) if idx + 1 < len(weather_days) else 0.0
        net_irr = 0.0
        gross_irr = 0.0
        rec_litres = 0.0
        cost_inr = 0.0
        staged_followup = False
        action: Literal["irrigate_now", "irrigate_planned", "skip_rain", "monitor", "completed"] = "monitor"

        if eff_rain >= etc_mm and eff_rain >= 3.0 and next_dep < taw_mm * 0.85:
            action = "skip_rain"
            reason = f"Wait for rainfall — about {w.rain_mm:.1f} mm rain is expected, enough to cover today's crop need."
            depletion = next_dep
            advisories.append(
                ColdWeatherAdvisory(
                    plot_id=plot.id,
                    crop_label=plot.crop_label,
                    day=w.day,
                    severity="rainfall_shift",
                    min_temp_c=w.min_temp_c,
                    rain_mm=w.rain_mm,
                    message=f"{plot.crop_label}: expected rain ({w.rain_mm:.1f} mm) reduces or skips watering.",
                )
            )
            alerts.append(
                IrrigationAlert(
                    kind="rain_change",
                    severity="info",
                    plot_id=plot.id,
                    crop_label=plot.crop_label,
                    day=w.day,
                    message=f"Rain expected for {plot.crop_label} on {w.day.isoformat()} — watering skipped.",
                )
            )
        elif next_dep >= raw_mm:
            if next_day_rain >= raw_mm * 0.5 and next_dep < taw_mm * 0.85:
                action = "skip_rain"
                reason = "Wait for rainfall — rain expected tomorrow should help refill the soil naturally."
                depletion = next_dep
                alerts.append(
                    IrrigationAlert(
                        kind="rain_change",
                        severity="info",
                        plot_id=plot.id,
                        crop_label=plot.crop_label,
                        day=w.day,
                        message=f"Delayed {plot.crop_label} watering because rain is forecast tomorrow.",
                    )
                )
            else:
                net_irr = round(min(next_dep, max_dose), 2)
                staged_followup = next_dep > max_dose
                gross_irr = gross_irrigation_mm(net_irr, method.efficiency)
                rec_litres = mm_to_litres(gross_irr, plot.acreage)
                cost_inr = round((rec_litres / 1000.0) * cost_rate, 2)
                depletion = max(0.0, round(next_dep - net_irr, 2))
                action = "irrigate_now" if w.day <= today else "irrigate_planned"
                if staged_followup:
                    reason = (
                        f"Water your field {'today' if w.day == today else 'on this day'} with a safe dose "
                        f"(~{rec_litres:,.0f} L). Your soil is very dry, so the remaining moisture will be topped up next."
                    )
                else:
                    reason = (
                        f"Water your field {'today' if w.day == today else 'on this day'} — "
                        f"soil is getting dry ({moisture_before_pct:.0f}% moisture). Apply ~{rec_litres:,.0f} L via {method.name.lower()}."
                    )
                if w.day < today:
                    alerts.append(
                        IrrigationAlert(
                            kind="missed",
                            severity="high",
                            plot_id=plot.id,
                            crop_label=plot.crop_label,
                            day=w.day,
                            message=f"Missed watering for {plot.crop_label} on {w.day.isoformat()} (~{rec_litres:,.0f} L).",
                        )
                    )
                else:
                    alerts.append(
                        IrrigationAlert(
                            kind="upcoming",
                            severity="warning" if w.day == today else "info",
                            plot_id=plot.id,
                            crop_label=plot.crop_label,
                            day=w.day,
                            message=f"{'Water today' if w.day == today else 'Upcoming watering'}: {plot.crop_label} needs ~{rec_litres:,.0f} L on {w.day.isoformat()}.",
                        )
                    )
        else:
            depletion = next_dep
            reason = f"No watering needed — soil has enough moisture ({moisture_before_pct:.0f}%). Check your soil again tomorrow."

        moisture_after_pct = round(max(0.0, min(100.0, (1.0 - depletion / max(1.0, taw_mm)) * 100.0)), 1)
        optimized_litres_total += rec_litres
        optimized_cost_total += cost_inr

        schedule.append(
            IrrigationDayPlan(
                plot_id=plot.id,
                crop_key=plot.crop_key,
                crop_label=plot.crop_label,
                day=w.day,
                et0_mm=w.et0_mm,
                kc=kc,
                etc_mm=etc_mm,
                rainfall_mm=w.rain_mm,
                effective_rain_mm=eff_rain,
                min_temp_c=w.min_temp_c,
                max_temp_c=w.max_temp_c,
                depletion_start_mm=dep_start,
                depletion_end_mm=depletion,
                taw_mm=taw_mm,
                raw_mm=raw_mm,
                moisture_before_pct=moisture_before_pct,
                moisture_after_pct=moisture_after_pct,
                estimated_moisture_pct=moisture_before_pct,
                moisture_source=moisture_source,
                action=action,
                net_irrigation_mm=net_irr,
                gross_irrigation_mm=gross_irr,
                recommended_litres=rec_litres,
                estimated_cost_inr=cost_inr,
                staged_followup=staged_followup,
                reason=reason,
                completed=False,
                actual_litres=None,
                cold_advisory=cold_note,
            )
        )

    # Compare against farmer's baseline fixed-interval schedule over 7 days
    baseline_events = max(1, (len(weather_days) + plot.baseline_interval_days - 1) // plot.baseline_interval_days)
    baseline_gross_mm = gross_irrigation_mm(plot.baseline_depth_mm, baseline_method.efficiency)
    baseline_litres_total = round(mm_to_litres(baseline_gross_mm, plot.acreage) * baseline_events, 1)
    baseline_cost_total = round((baseline_litres_total / 1000.0) * baseline_rate, 2)
    litres_saved = round(baseline_litres_total - optimized_litres_total, 1)
    savings_pct = round((litres_saved / baseline_litres_total) * 100.0, 1) if baseline_litres_total > 0 else 0.0
    cost_saved = round(baseline_cost_total - optimized_cost_total, 2)

    savings = SavingsComparison(
        baseline_litres_7d=baseline_litres_total,
        optimized_litres_7d=round(optimized_litres_total, 1),
        litres_saved_7d=litres_saved,
        savings_pct=savings_pct,
        baseline_cost_inr_7d=baseline_cost_total,
        optimized_cost_inr_7d=round(optimized_cost_total, 2),
        cost_saved_inr_7d=cost_saved,
        baseline_assumption=(
            f"Compared against {baseline_events} fixed {baseline_method.name.lower()} watering(s) of "
            f"{plot.baseline_depth_mm:.0f} mm every {plot.baseline_interval_days} day(s) "
            f"(₹{baseline_rate:.2f} per 1,000 L)."
        ),
    )

    return schedule, advisories, alerts, savings
