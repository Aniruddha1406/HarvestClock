"""Integration tests for FastAPI weather, market, optimize, and simulate endpoints."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from backend.app.api.runtime import set_market_provider, set_weather_service
from backend.app.intelligence.market import AgmarknetConfig, AgmarknetMarketProvider
from backend.app.intelligence.state import now_ist
from backend.app.intelligence.weather import OpenMeteoConfig, WeatherProviderError, WeatherService
from backend.app.main import app


pytestmark = pytest.mark.usefixtures("internal_repository_http")


@pytest.fixture()
def client():
    with TestClient(app) as test_client:
        yield test_client
    set_weather_service(None)
    set_market_provider(None)


def _create_live_farm(client: TestClient, *, with_crops: bool = True) -> tuple[str, list[dict]]:
    farm_resp = client.post(
        "/api/v1/farms",
        json={
            "name": "Nadia Live Farm",
            "state": "West Bengal",
            "district": "Nadia",
            "latitude": 23.4,
            "longitude": 88.5,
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
    assert farm_resp.status_code == 201
    farm_id = farm_resp.json()["id"]
    crops: list[dict] = []
    if with_crops:
        today = now_ist().date()
        for name, qty in [("Tomato", 400), ("Potato", 600)]:
            crop_resp = client.post(
                f"/api/v1/farms/{farm_id}/crops",
                json={
                    "name": name,
                    "quantity_kg": qty,
                    "window_start": today.isoformat(),
                    "window_end": (today + timedelta(days=5)).isoformat(),
                    "kg_per_worker_day": 150,
                    "source": "live",
                },
            )
            assert crop_resp.status_code == 201
            crops.append(crop_resp.json())
    return farm_id, crops


def _open_meteo_payload(start: date, days: int = 3) -> dict:
    dates = [(start + timedelta(days=i)).isoformat() for i in range(days)]
    return {
        "daily": {
            "time": dates,
            "temperature_2m_min": [2.0 if i == 0 else 11.0 for i in range(days)],
            "temperature_2m_max": [18.0 for _ in range(days)],
            "precipitation_sum": [0.0 for _ in range(days)],
            "precipitation_probability_max": [10 for _ in range(days)],
            "wind_speed_10m_max": [4.0 for _ in range(days)],
            "wind_gusts_10m_max": [8.0 for _ in range(days)],
            "sunshine_duration": [21600.0 for _ in range(days)],
            "daylight_duration": [39600.0 for _ in range(days)],
            "weather_code": [1 for _ in range(days)],
        }
    }


def test_weather_live_success_and_no_synthetic_fallback(client: TestClient):
    farm_id, _ = _create_live_farm(client, with_crops=False)
    today = now_ist().date()

    def ok_http_get(url, params, timeout):
        assert "open-meteo.com" in url
        return 200, _open_meteo_payload(today, days=3)

    set_weather_service(
        WeatherService(
            OpenMeteoConfig(max_retries=0, cache_ttl_seconds=0),
            http_get=ok_http_get,
        )
    )
    res = client.get(f"/api/v1/weather/{farm_id}")
    assert res.status_code == 200
    body = res.json()
    assert body["farm_id"] == farm_id
    assert body["source"] == "live"
    assert len(body["days"]) == 3
    assert body["days"][0]["min_temp_c"] == 2.0
    assert body["days"][0]["frost_risk_pct"] >= 40
    assert res.headers["X-HarvestClock-Source"] == "live"
    assert res.headers["X-HarvestClock-Provider"] == "open-meteo"
    assert res.headers["X-HarvestClock-Freshness"] == "fresh"
    assert "X-HarvestClock-Fetched-At" in res.headers

    # Provider timeout / failure must NOT fall back to synthetic demo data in live mode.
    def failing_http_get(url, params, timeout):
        raise WeatherProviderError("Open-Meteo request timed out", retryable=True)

    set_weather_service(
        WeatherService(
            OpenMeteoConfig(max_retries=0, cache_ttl_seconds=0),
            http_get=failing_http_get,
        )
    )
    fail_res = client.get(f"/api/v1/weather/{farm_id}")
    assert fail_res.status_code == 503
    assert "Weather provider unavailable" in fail_res.json()["detail"]

    # Invalid provider payload must also return 503, never synthetic fallback.
    set_weather_service(
        WeatherService(
            OpenMeteoConfig(max_retries=0, cache_ttl_seconds=0),
            http_get=lambda u, p, t: (200, {"unexpected": "shape"}),
        )
    )
    invalid_res = client.get(f"/api/v1/weather/{farm_id}")
    assert invalid_res.status_code == 503


def test_markets_live_success_missing_key_and_no_synthetic_fallback(client: TestClient, monkeypatch):
    farm_id, crops = _create_live_farm(client, with_crops=True)
    tomato_id = next(c["id"] for c in crops if c["name"] == "Tomato")
    today = now_ist().date()
    yesterday = today - timedelta(days=1)

    # Missing API key must return 503 and never silently substitute demo prices.
    monkeypatch.delenv("DATA_GOV_IN_API_KEY", raising=False)
    monkeypatch.delenv("AGMARKNET_API_KEY", raising=False)
    set_market_provider(None)
    missing_key_res = client.get(f"/api/v1/markets/{farm_id}")
    assert missing_key_res.status_code == 503
    assert "credentials" in missing_key_res.json()["detail"].lower()

    # Live AGMARKNET success with partial missing crop (Potato missing) and unit conversion (INR/quintal -> paise/kg).
    def ok_market_get(url, params, timeout):
        assert params["api-key"] == "test-key"
        return 200, {
            "records": [
                {
                    "state": "West Bengal",
                    "district": "Nadia",
                    "market": "Krishnagar",
                    "commodity": "Tomato",
                    "arrival_date": yesterday.strftime("%d/%m/%Y"),
                    "min_price": "2200",
                    "max_price": "2800",
                    "modal_price": "2500",
                }
            ]
        }

    set_market_provider(
        AgmarknetMarketProvider(
            AgmarknetConfig(api_key="test-key", max_retries=0, cache_ttl_seconds=0),
            http_get=ok_market_get,
        )
    )
    res = client.get(f"/api/v1/markets/{farm_id}")
    assert res.status_code == 200
    body = res.json()
    assert body["farm_id"] == farm_id
    assert len(body["markets"]) == 1
    assert body["markets"][0]["source"] == "live"
    assert body["markets"][0]["quotes"][0]["crop_id"] == tomato_id
    assert body["markets"][0]["quotes"][0]["price_paise_per_kg"] == 2500
    assert body["markets"][0]["quotes"][0]["day"] == yesterday.isoformat()
    assert res.headers["X-HarvestClock-Source"] == "live"
    assert res.headers["X-HarvestClock-Provider"] == "agmarknet"
    assert res.headers["X-HarvestClock-Observation-Date"] == yesterday.isoformat()
    assert "X-HarvestClock-Missing-Crops" in res.headers

    # Zero market observations must return 503, never demo fallback.
    set_market_provider(
        AgmarknetMarketProvider(
            AgmarknetConfig(api_key="test-key", max_retries=0, cache_ttl_seconds=0),
            http_get=lambda u, p, t: (200, {"records": []}),
        )
    )
    empty_res = client.get(f"/api/v1/markets/{farm_id}")
    assert empty_res.status_code == 503


def test_invalid_farm_id_returns_404_and_422(client: TestClient):
    assert client.get("/api/v1/weather/nonexistent-farm-99").status_code == 404
    assert client.get("/api/v1/markets/nonexistent-farm-99").status_code == 404
    assert client.get("/api/v1/weather/invalid$id!").status_code == 422
    assert client.get("/api/v1/markets/invalid$id!").status_code == 422


def test_demo_feeds_can_load_concurrently(client: TestClient):
    def read_feed(endpoint):
        response = client.get(f"/api/v1/{endpoint}/wb-01")
        assert response.status_code == 200
        assert response.headers["X-HarvestClock-Source"] == "demo"

    with ThreadPoolExecutor(max_workers=8) as workers:
        list(workers.map(read_feed, ("weather", "markets") * 12))


def test_location_weather_for_demo_farm_uses_coordinates(client: TestClient):
    farm = client.get("/api/v1/farms/wb-01").json()
    today = now_ist().date()

    def provider(url, params, timeout):
        assert params["latitude"] == farm["latitude"]
        assert params["longitude"] == farm["longitude"]
        return 200, _open_meteo_payload(today)

    set_weather_service(WeatherService(OpenMeteoConfig(max_retries=0), http_get=provider))
    response = client.get("/api/v1/weather/wb-01?location_live=true")
    assert response.status_code == 200
    assert response.json()["source"] == "live"
    assert response.json()["as_of"] == today.isoformat()
    assert response.headers["X-HarvestClock-Provider"] == "open-meteo"


def test_optimize_and_simulate_live_and_missing_inputs(client: TestClient):
    farm_id, crops = _create_live_farm(client, with_crops=True)
    tomato_id = next(c["id"] for c in crops if c["name"] == "Tomato")
    today = now_ist().date()
    tomorrow = today + timedelta(days=1)

    # Missing live market data -> clear 422 validation response.
    set_market_provider(
        AgmarknetMarketProvider(
            AgmarknetConfig(api_key=None, max_retries=0, cache_ttl_seconds=0),
        )
    )
    missing_opt = client.post(
        "/api/v1/optimize",
        json={"farm_id": farm_id, "as_of": today.isoformat(), "through": tomorrow.isoformat()},
    )
    assert missing_opt.status_code == 422
    assert "market" in missing_opt.json()["detail"].lower()

    # Provide live weather and live market observations on today and tomorrow.
    set_weather_service(
        WeatherService(
            OpenMeteoConfig(max_retries=0, cache_ttl_seconds=0),
            http_get=lambda u, p, t: (200, _open_meteo_payload(today, days=3)),
        )
    )
    set_market_provider(
        AgmarknetMarketProvider(
            AgmarknetConfig(api_key="test-key", max_retries=0, cache_ttl_seconds=0),
            http_get=lambda u, p, t: (
                200,
                {
                    "records": [
                        {
                            "state": "West Bengal",
                            "district": "Nadia",
                            "market": "Krishnagar",
                            "commodity": "Tomato",
                            "arrival_date": today.strftime("%d/%m/%Y"),
                            "modal_price": "2800",
                        },
                        {
                            "state": "West Bengal",
                            "district": "Nadia",
                            "market": "Krishnagar",
                            "commodity": "Tomato",
                            "arrival_date": tomorrow.strftime("%d/%m/%Y"),
                            "modal_price": "3100",
                        },
                    ]
                },
            ),
        )
    )

    opt_res = client.post(
        "/api/v1/optimize",
        json={"farm_id": farm_id, "as_of": today.isoformat(), "through": tomorrow.isoformat()},
    )
    assert opt_res.status_code == 200
    opt_body = opt_res.json()
    assert opt_body["plan"]["farm_id"] == farm_id
    assert opt_body["plan"]["source"] == "live"
    assert len(opt_body["plan"]["allocations"]) >= 1
    assert opt_body["explanation"]["generator"] == "rules"

    sim_res = client.post(
        "/api/v1/simulate",
        json={
            "farm_id": farm_id,
            "crop_id": tomato_id,
            "market_id": "nadia-krishnagar",
            "as_of": today.isoformat(),
            "compare_day": tomorrow.isoformat(),
        },
    )
    assert sim_res.status_code == 200
    sim_body = sim_res.json()
    assert sim_body["source"] == "live"
    assert sim_body["wait"]["net_paise"] > sim_body["harvest_now"]["net_paise"]

    # A missing later quote still permits the same-day strategy.
    bad_sim = client.post(
        "/api/v1/simulate",
        json={
            "farm_id": farm_id,
            "crop_id": tomato_id,
            "market_id": "nadia-krishnagar",
            "as_of": today.isoformat(),
            "compare_day": (tomorrow + timedelta(days=2)).isoformat(),
        },
    )
    assert bad_sim.status_code == 200
    assert bad_sim.json()["harvest_now"]["status"] == "feasible"
    assert bad_sim.json()["wait"]["status"] == "infeasible"
    assert "No market quote" in bad_sim.json()["wait"]["reason"]
    assert bad_sim.json()["store"]["status"] == "infeasible"


def test_demo_simulation_independent_strategies(client: TestClient):
    from backend.app.database.factory import get_repository
    from backend.app.database.seed import restore_demo

    restore_demo(get_repository())
    body = {"farm_id": "wb-01", "market_id": "m0", "as_of": "2026-12-20", "compare_day": "2026-12-21"}
    potato = client.post("/api/v1/simulate", json={**body, "crop_id": "potato"})
    assert potato.status_code == 200
    assert all(potato.json()[key]["status"] == "infeasible" for key in ("harvest_now", "wait", "store"))
    assert "2000 kg" in potato.json()["harvest_now"]["reason"]
    assert "800 kg" in potato.json()["store"]["reason"]

    strawberry = client.post("/api/v1/simulate", json={**body, "crop_id": "strawberry"})
    assert strawberry.status_code == 200
    assert all(strawberry.json()[key]["status"] == "feasible" for key in ("harvest_now", "wait", "store"))

    mixed = client.post("/api/v1/simulate", json={**body, "crop_id": "strawberry", "compare_day": "2026-12-24"})
    assert mixed.status_code == 200
    assert mixed.json()["harvest_now"]["status"] == "feasible"
    assert "outside" in mixed.json()["wait"]["reason"]


def test_assistant_chat_returns_grounded_guidance(client: TestClient):
    farm_id, _ = _create_live_farm(client, with_crops=True)
    for candidate in ("wb-01", farm_id):
        response = client.post("/api/v1/assistant/chat", json={
            "farm_id": candidate, "message": "How should I handle composting and frost?", "language": "en",
        })
        assert response.status_code == 200
        body = response.json()
        assert body["summary"]
        assert body["reasons"]
        assert body["generator"] in {"rules", "bedrock"}

    adv = client.get(f"/api/v1/advisories/{farm_id}")
    assert adv.status_code == 200
    assert adv.json()["farm_id"] == farm_id
    assert isinstance(adv.json()["advisories"], list)

def _seed_live_providers(today: date, tomorrow: date) -> None:
    set_weather_service(
        WeatherService(
            OpenMeteoConfig(max_retries=0, cache_ttl_seconds=0),
            http_get=lambda u, p, t: (200, _open_meteo_payload(today, days=3)),
        )
    )
    set_market_provider(
        AgmarknetMarketProvider(
            AgmarknetConfig(api_key="test-key", max_retries=0, cache_ttl_seconds=0),
            http_get=lambda u, p, t: (
                200,
                {
                    "records": [
                        {
                            "state": "West Bengal",
                            "district": "Nadia",
                            "market": "Krishnagar",
                            "commodity": "Tomato",
                            "arrival_date": today.strftime("%d/%m/%Y"),
                            "modal_price": "2800",
                        },
                        {
                            "state": "West Bengal",
                            "district": "Nadia",
                            "market": "Krishnagar",
                            "commodity": "Tomato",
                            "arrival_date": tomorrow.strftime("%d/%m/%Y"),
                            "modal_price": "3200",
                        },
                        {
                            "state": "West Bengal",
                            "district": "Nadia",
                            "market": "Krishnagar",
                            "commodity": "Potato",
                            "arrival_date": today.strftime("%d/%m/%Y"),
                            "modal_price": "2100",
                        },
                        {
                            "state": "West Bengal",
                            "district": "Nadia",
                            "market": "Krishnagar",
                            "commodity": "Potato",
                            "arrival_date": tomorrow.strftime("%d/%m/%Y"),
                            "modal_price": "2300",
                        },
                    ]
                },
            ),
        )
    )


def test_plan_persistence_approval_and_simulation_isolation(client: TestClient):
    farm_id, crops = _create_live_farm(client, with_crops=True)
    tomato_id = next(c["id"] for c in crops if c["name"] == "Tomato")
    today = now_ist().date()
    tomorrow = today + timedelta(days=1)
    _seed_live_providers(today, tomorrow)

    opt_res = client.post(
        "/api/v1/optimize",
        json={"farm_id": farm_id, "as_of": today.isoformat(), "through": tomorrow.isoformat()},
    )
    assert opt_res.status_code == 200
    plan = opt_res.json()["plan"]
    plan_id = plan["id"]
    assert plan["status"] == "draft"
    assert any(a["revenue_paise"] > 0 and a["net_paise"] == a["revenue_paise"] - a["cost_paise"] for a in plan["allocations"])

    fetched = client.get(f"/api/v1/plans/{plan_id}")
    assert fetched.status_code == 200
    assert fetched.json() == plan

    wrong_farm = client.post(f"/api/v1/plans/{plan_id}/approve", json={"farm_id": "wb-01"})
    assert wrong_farm.status_code == 409
    assert client.post("/api/v1/plans/missing-plan/approve", json={"farm_id": farm_id}).status_code == 404
    assert client.get("/api/v1/plans/missing-plan").status_code == 404

    approved = client.post(f"/api/v1/plans/{plan_id}/approve", json={"farm_id": farm_id})
    assert approved.status_code == 200
    approved_plan = approved.json()
    assert approved_plan["status"] == "approved"
    assert client.get(f"/api/v1/plans/{plan_id}").json() == approved_plan

    # Simulation with overrides must reflect overrides and NEVER overwrite the approved plan.
    base_sim = client.post(
        "/api/v1/simulate",
        json={
            "farm_id": farm_id,
            "crop_id": tomato_id,
            "market_id": "nadia-krishnagar",
            "as_of": today.isoformat(),
            "compare_day": tomorrow.isoformat(),
        },
    )
    assert base_sim.status_code == 200

    override_sim = client.post(
        "/api/v1/simulate",
        json={
            "farm_id": farm_id,
            "crop_id": tomato_id,
            "market_id": "nadia-krishnagar",
            "as_of": today.isoformat(),
            "compare_day": tomorrow.isoformat(),
            "expected_price_paise_per_kg": 4500,
            "transportation_cost_paise_per_kg": 50,
            "storage_cost_paise_per_kg_night": 25,
            "weather_loss_pct": 10,
            "labour_availability": 5,
        },
    )
    assert override_sim.status_code == 200
    assert override_sim.json()["wait"]["net_paise"] != base_sim.json()["wait"]["net_paise"]

    # Approved plan remains untouched.
    still_approved = client.get(f"/api/v1/plans/{plan_id}")
    assert still_approved.status_code == 200
    assert still_approved.json() == approved_plan

    # Subsequent optimize creates a new draft plan without overwriting the approved one.
    second_opt = client.post(
        "/api/v1/optimize",
        json={"farm_id": farm_id, "as_of": today.isoformat(), "through": tomorrow.isoformat()},
    )
    assert second_opt.status_code == 200
    assert second_opt.json()["plan"]["id"] != plan_id
    assert client.get(f"/api/v1/plans/{plan_id}").json()["status"] == "approved"


def test_demo_routes_and_replan_flow(client: TestClient):
    assert client.get("/api/v1/weather/wb-01").status_code == 200
    assert client.get("/api/v1/markets/wb-01").status_code == 200
    plan_res = client.get("/api/v1/plans/plan-1")
    assert plan_res.status_code == 200
    assert plan_res.json()["farm_id"] == "wb-01"

    farm_id, _ = _create_live_farm(client, with_crops=True)
    today = now_ist().date()
    tomorrow = today + timedelta(days=1)
    _seed_live_providers(today, tomorrow)

    opt_res = client.post(
        "/api/v1/optimize",
        json={"farm_id": farm_id, "as_of": today.isoformat(), "through": tomorrow.isoformat()},
    )
    assert opt_res.status_code == 200
    plan_id = opt_res.json()["plan"]["id"]

    replan_res = client.post(
        "/api/v1/crisis/replan",
        json={
            "farm_id": farm_id,
            "plan_id": plan_id,
            "as_of": today.isoformat(),
            "through": tomorrow.isoformat(),
            "event": {
                "kind": "worker_shortage",
                "day": today.isoformat(),
                "affected_crop_ids": [],
                "unavailable_pct": 50,
            },
        },
    )
    assert replan_res.status_code == 200
    new_plan = replan_res.json()["plan"]
    assert new_plan["id"] != plan_id
    assert client.get(f"/api/v1/plans/{new_plan['id']}").status_code == 200



def test_multiple_plan_generation_listing_retrieval_and_ownership(client: TestClient):
    from backend.app.database.factory import reset_repository

    farm_id, _ = _create_live_farm(client, with_crops=True)
    today = now_ist().date()
    tomorrow = today + timedelta(days=1)
    _seed_live_providers(today, tomorrow)

    # Generate two independent plans for the same farm
    first_res = client.post(
        "/api/v1/optimize",
        json={"farm_id": farm_id, "as_of": today.isoformat(), "through": tomorrow.isoformat()},
    )
    assert first_res.status_code == 200
    first_plan_id = first_res.json()["plan"]["id"]

    second_res = client.post(
        "/api/v1/optimize",
        json={"farm_id": farm_id, "as_of": today.isoformat(), "through": tomorrow.isoformat()},
    )
    assert second_res.status_code == 200
    second_plan_id = second_res.json()["plan"]["id"]
    assert first_plan_id != second_plan_id

    # Approve only the first plan; second plan remains draft
    approve_res = client.post(f"/api/v1/plans/{first_plan_id}/approve", json={"farm_id": farm_id})
    assert approve_res.status_code == 200
    assert approve_res.json()["status"] == "approved"

    # List plans newest first via /api/plans and /api/v1/plans
    list_res = client.get(f"/api/plans?farm_id={farm_id}")
    assert list_res.status_code == 200
    v1_list_res = client.get(f"/api/v1/plans?farm_id={farm_id}")
    assert v1_list_res.status_code == 200
    assert list_res.json() == v1_list_res.json()

    plans = list_res.json()["plans"]
    assert [p["plan_id"] for p in plans] == [second_plan_id, first_plan_id]
    assert plans[0]["status"] == "draft"
    assert plans[1]["status"] == "approved"
    assert plans[0]["crop_count"] == 2
    assert plans[0]["operating_budget_paise"] == 2000000
    assert plans[0]["created_at"]
    assert len(plans[0]["crops"]) == 2
    assert plans[0]["explanation"]["summary"]

    # Ownership validation
    assert client.get(f"/api/plans/{first_plan_id}?farm_id=wb-01").status_code == 409
    assert client.get(f"/api/v1/plans/{first_plan_id}?farm_id=wb-01").status_code == 409
    assert client.get("/api/plans?farm_id=missing-farm-404").status_code == 404

    # Simulate backend restart by resetting repository singleton and retrieving persisted plan
    reset_repository()
    detail_res = client.get(f"/api/plans/{first_plan_id}?farm_id={farm_id}")
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert detail["plan_id"] == first_plan_id
    assert detail["status"] == "approved"
    assert detail["plan"]["id"] == first_plan_id
    assert detail["resources"]["workers"] == 6


def test_demo_history_separation_and_duplicate_plan_detection(client: TestClient):
    from backend.app.database.factory import reset_repository

    # Seeded demo farm (wb-01) must NOT pollute personal saved plan history with default demo plan-1
    demo_list = client.get("/api/plans?farm_id=wb-01")
    assert demo_list.status_code == 200
    assert demo_list.json()["plans"] == []
    # Seeded demo plan-1 itself remains directly retrievable by ID
    assert client.get("/api/v1/plans/plan-1").status_code == 200

    # New live farm starts with empty personal history
    farm_id, crops = _create_live_farm(client, with_crops=True)
    tomato_id = next(c["id"] for c in crops if c["name"] == "Tomato")
    today = now_ist().date()
    tomorrow = today + timedelta(days=1)
    _seed_live_providers(today, tomorrow)

    assert client.get(f"/api/plans?farm_id={farm_id}").json()["plans"] == []

    # Generate first plan via /api/plans/generate
    gen1 = client.post(
        "/api/plans/generate",
        json={
            "farm_id": farm_id,
            "as_of": today.isoformat(),
            "through": tomorrow.isoformat(),
            "strategy": "best_winter",
        },
    )
    assert gen1.status_code == 200
    body1 = gen1.json()
    assert body1["duplicate"] is False
    plan1_id = body1["saved_plan"]["plan_id"]
    assert body1["saved_plan"]["name"] == "Best Winter Plan"

    # Generating an identical plan detects the duplicate instead of creating a misleading copy
    gen_dup = client.post(
        "/api/plans/generate",
        json={
            "farm_id": farm_id,
            "as_of": today.isoformat(),
            "through": tomorrow.isoformat(),
            "strategy": "best_winter",
        },
    )
    assert gen_dup.status_code == 200
    dup_body = gen_dup.json()
    assert dup_body["duplicate"] is True
    assert dup_body["existing_plan"]["plan_id"] == plan1_id
    assert len(client.get(f"/api/plans?farm_id={farm_id}").json()["plans"]) == 1

    # Generating a genuinely different plan (subset crop + custom name) preserves both
    gen2 = client.post(
        "/api/plans/generate",
        json={
            "farm_id": farm_id,
            "as_of": today.isoformat(),
            "through": tomorrow.isoformat(),
            "name": "Tomato Only Strategy",
            "strategy": "low_budget",
            "crop_ids": [tomato_id],
            "workers": 3,
            "operating_budget_paise": 1000000,
        },
    )
    assert gen2.status_code == 200
    body2 = gen2.json()
    assert body2["duplicate"] is False
    plan2_id = body2["saved_plan"]["plan_id"]
    assert plan2_id != plan1_id
    assert body2["saved_plan"]["crop_count"] == 1
    assert body2["saved_plan"]["operating_budget_paise"] == 1000000

    # Approve plan1 and verify persistence across repository reset
    assert client.post(f"/api/v1/plans/{plan1_id}/approve", json={"farm_id": farm_id}).status_code == 200
    reset_repository()

    history = client.get(f"/api/plans?farm_id={farm_id}").json()["plans"]
    assert [p["plan_id"] for p in history] == [plan2_id, plan1_id]
    assert history[0]["status"] == "draft"
    assert history[1]["status"] == "approved"
