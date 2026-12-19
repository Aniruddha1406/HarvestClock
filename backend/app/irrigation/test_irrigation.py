"""Tests for Smart Winter Irrigation coefficients, weather adapter, soil-water balance, and API."""
from __future__ import annotations

from datetime import date, timedelta

from fastapi.testclient import TestClient

from backend.app.irrigation.coefficients import (
    CROP_PROFILES,
    crop_water_mm,
    effective_rainfall_mm,
    gross_irrigation_mm,
    mm_to_litres,
)
from backend.app.irrigation.engine import IrrigationPlotConfig, build_plot_schedule, calculate_crop_water
from backend.app.irrigation.router import set_irrigation_weather_service
from backend.app.irrigation.weather_adapter import IrrigationWeatherService
from backend.app.main import app


def _mock_open_meteo_response(start: date) -> tuple[int, dict]:
    days = [(start + timedelta(days=i)).isoformat() for i in range(7)]
    return 200, {
        "daily": {
            "time": days,
            "temperature_2m_min": [6.5, 1.5, 7.0, 6.0, 4.0, 5.5, 7.2],
            "temperature_2m_max": [19.0, 15.5, 18.0, 19.5, 17.0, 18.5, 20.0],
            "relative_humidity_2m_mean": [70.0, 78.0, 88.0, 75.0, 72.0, 68.0, 65.0],
            "precipitation_sum": [0.0, 0.0, 12.0, 1.0, 0.0, 0.0, 0.0],
            "wind_speed_10m_max": [7.0, 6.0, 11.0, 8.0, 7.5, 8.0, 9.0],
            "shortwave_radiation_sum": [12.5, 11.8, 7.2, 11.0, 12.0, 12.6, 13.0],
            "et0_fao_evapotranspiration": [2.2, 1.8, 1.2, 2.0, 2.1, 2.3, 2.4],
        }
    }


def test_fao56_water_math():
    assert set(CROP_PROFILES.keys()) == {"wheat", "mustard", "peas", "potato", "cauliflower", "spinach"}
    assert crop_water_mm(2.0, 1.15) == 2.3
    assert effective_rainfall_mm(1.5) == 0.0
    assert effective_rainfall_mm(10.0) == 8.0
    assert effective_rainfall_mm(35.0) == 26.0
    assert gross_irrigation_mm(9.0, 0.90) == 10.0
    assert round(mm_to_litres(1.0, 1.0)) == 4047


def test_calculator_distinguishes_sensor_vs_estimated_moisture():
    est = calculate_crop_water(
        crop_key="potato",
        growth_stage="mid_season",
        soil_type="loam",
        irrigation_method="drip",
        acreage=1.0,
        et0_mm=2.5,
        rain_mm=0.0,
        sensor_moisture_pct=None,
        initial_moisture_pct=45.0,
    )
    assert est["moisture_source"] == "estimated"
    assert est["irrigation_needed_now"] is True

    sensor = calculate_crop_water(
        crop_key="potato",
        growth_stage="mid_season",
        soil_type="loam",
        irrigation_method="drip",
        acreage=1.0,
        et0_mm=2.5,
        rain_mm=0.0,
        sensor_moisture_pct=92.0,
    )
    assert sensor["moisture_source"] == "actual_sensor"
    assert sensor["irrigation_needed_now"] is False
    assert sensor["recommended_irrigation_litres"] == 0.0


def test_weather_adapter_live_and_sample_fallback():
    today = date(2026, 12, 20)
    live_svc = IrrigationWeatherService(
        http_get=lambda u, p, t: _mock_open_meteo_response(today),
        cache_ttl_seconds=0,
    )
    live = live_svc.get_forecast(latitude=22.9, longitude=88.39, start_date=today)
    assert live.source == "live"
    assert live.is_fallback is False
    assert len(live.days) == 7
    assert live.days[0].et0_source == "open_meteo_penman_monteith"

    offline_svc = IrrigationWeatherService(
        http_get=lambda u, p, t: (_ for _ in ()).throw(RuntimeError("network down")),
        cache_ttl_seconds=0,
    )
    sample = offline_svc.get_forecast(latitude=22.9, longitude=88.39, start_date=today)
    assert sample.source == "sample"
    assert sample.is_fallback is True
    assert sample.notice is not None


def test_schedule_rain_skip_frost_advisory_and_savings():
    today = date(2026, 12, 20)
    svc = IrrigationWeatherService(
        http_get=lambda u, p, t: _mock_open_meteo_response(today),
        cache_ttl_seconds=0,
    )
    weather = svc.get_forecast(latitude=22.9, longitude=88.39, start_date=today)
    plot = IrrigationPlotConfig(
        id="p-potato",
        farm_id="wb-01",
        crop_key="potato",
        crop_label="Potato",
        acreage=1.0,
        soil_type="sandy_loam",
        growth_stage="mid_season",
        irrigation_method="drip",
        initial_moisture_pct=55.0,
        baseline_method="flood",
        baseline_interval_days=4,
        baseline_depth_mm=45.0,
    )
    schedule, advisories, alerts, savings = build_plot_schedule(plot, weather.days, [], today)
    assert len(schedule) == 7
    assert any(d.action == "skip_rain" for d in schedule)
    assert any(a.severity == "frost_watch" for a in advisories)
    assert any(al.kind == "frost_watch" for al in alerts)
    assert savings.baseline_litres_7d > 0
    assert savings.litres_saved_7d > 0


def test_irrigation_api_end_to_end():
    from backend.app.api.auth import authorized_repository
    from backend.app.database.factory import get_repository

    today = date(2026, 12, 20)
    set_irrigation_weather_service(
        IrrigationWeatherService(
            http_get=lambda u, p, t: _mock_open_meteo_response(today),
            cache_ttl_seconds=0,
        )
    )
    app.dependency_overrides[authorized_repository] = get_repository
    try:
        with TestClient(app) as client:
            ref = client.get("/api/irrigation/reference")
            assert ref.status_code == 200
            assert len(ref.json()["crops"]) == 6

            calc = client.post(
                "/api/irrigation/calculate",
                json={
                    "crop_key": "wheat",
                    "growth_stage": "mid_season",
                    "soil_type": "loam",
                    "irrigation_method": "sprinkler",
                    "acreage": 2.0,
                    "et0_mm": 2.4,
                    "rain_mm": 0.0,
                    "initial_moisture_pct": 50.0,
                },
            )
            assert calc.status_code == 200
            assert calc.json()["etc_mm_per_day"] == 2.76

            farm_res = client.post(
                "/api/v1/farms",
                json={
                    "name": "Irrigation Test Farm",
                    "state": "West Bengal",
                    "district": "Hooghly",
                    "latitude": 22.9,
                    "longitude": 88.39,
                    "timezone": "Asia/Kolkata",
                    "currency": "INR",
                    "resources": {
                        "workers": 6,
                        "truck_kg_per_day": 1000,
                        "storage": {"capacity_kg": 500, "cost_paise_per_kg_day": 100},
                        "operating_budget_paise": 2000000,
                    },
                    "source": "live",
                },
            )
            assert farm_res.status_code == 201
            farm_id = farm_res.json()["id"]

            plot_res = client.post(
                f"/api/irrigation/plots/{farm_id}",
                json={
                    "crop_key": "cauliflower",
                    "acreage": 1.2,
                    "soil_type": "loam",
                    "growth_stage": "mid_season",
                    "irrigation_method": "drip",
                    "initial_moisture_pct": 45.0,
                },
            )
            assert plot_res.status_code == 201
            plot_id = plot_res.json()["id"]

            dash_res = client.get(f"/api/irrigation/dashboard/{farm_id}")
            assert dash_res.status_code == 200
            dash = dash_res.json()
            assert dash["summary"]["plot_count"] == 1
            assert dash["weather"]["source"] == "live"
            assert len(dash["schedule"]) == 7

            log_res = client.post(
                f"/api/irrigation/logs/{farm_id}",
                json={
                    "plot_id": plot_id,
                    "day": today.isoformat(),
                    "planned_litres": 25000.0,
                    "actual_litres": 21500.0,
                    "notes": "Completed morning drip cycle.",
                },
            )
            assert log_res.status_code == 201

            logs_list = client.get(f"/api/irrigation/logs/{farm_id}")
            assert logs_list.status_code == 200
            assert logs_list.json()["crop_totals_litres"]["Cauliflower"] == 21500.0

            del_res = client.delete(f"/api/irrigation/plots/{farm_id}/{plot_id}")
            assert del_res.status_code == 200
    finally:
        app.dependency_overrides.pop(authorized_repository, None)


def test_sensor_5pct_consistency_and_safe_single_day_dose_cap():
    today = date(2026, 12, 20)
    svc = IrrigationWeatherService(
        http_get=lambda u, p, t: _mock_open_meteo_response(today),
        cache_ttl_seconds=0,
    )
    weather = svc.get_forecast(latitude=22.9, longitude=88.39, start_date=today)
    first = weather.days[0]

    # Calculator and 7-day calendar Day 0 must match for 1.45 acres wheat/loam/drip at 5% sensor moisture.
    calc = calculate_crop_water(
        crop_key="wheat",
        growth_stage="mid_season",
        soil_type="loam",
        irrigation_method="drip",
        acreage=1.45,
        et0_mm=first.et0_mm,
        rain_mm=first.rain_mm,
        sensor_moisture_pct=5.0,
    )
    plot = IrrigationPlotConfig(
        id="p-wheat-dry",
        farm_id="wb-01",
        crop_key="wheat",
        crop_label="Wheat",
        acreage=1.45,
        soil_type="loam",
        growth_stage="mid_season",
        irrigation_method="drip",
        sensor_moisture_pct=5.0,
    )
    schedule, _, _, _ = build_plot_schedule(plot, weather.days, [], today)
    day0 = schedule[0]

    # Day 0 must show 5% BEFORE watering (matching sensor input), NOT 100%.
    assert calc["moisture_pct"] == 5.0
    assert day0.moisture_before_pct == 5.0
    assert day0.estimated_moisture_pct == 5.0
    assert day0.moisture_after_pct < 100.0
    assert day0.moisture_after_pct == calc["moisture_after_pct"]

    # Safe single-day dose cap prevents dumping 8,24,328 L on 1.45 acres at once.
    assert calc["net_irrigation_mm"] == 35.0
    assert calc["staged_followup"] is True
    assert day0.staged_followup is True
    assert day0.recommended_litres == calc["recommended_irrigation_litres"]
    assert day0.recommended_litres < 250000.0


def test_days_since_last_watered_estimates_moisture():
    res = calculate_crop_water(
        crop_key="mustard",
        growth_stage="mid_season",
        soil_type="loam",
        irrigation_method="drip",
        acreage=1.0,
        et0_mm=2.2,
        rain_mm=0.0,
        days_since_last_watered=6,
    )
    assert res["moisture_source"] == "estimated"
    assert 10.0 <= res["moisture_pct"] < 100.0
