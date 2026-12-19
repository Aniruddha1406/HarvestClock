import json
from collections import Counter
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from backend.app.database.factory import get_repository
from backend.app.database.seed import restore_demo
from backend.app.main import app
from backend.app.models import v1

ROOT = Path(__file__).resolve().parents[1] / "contracts"
SPEC = app.openapi()
CLIENT = TestClient(app)


pytestmark = pytest.mark.usefixtures("internal_repository_http")


@pytest.fixture(autouse=True)
def start_app():
    with CLIENT:
        yield


def fixture(name, part="response"):
    return json.loads((ROOT / "fixtures" / f"{name}.{part}.json").read_text(encoding="utf-8"))


def test_openapi_is_current():
    assert yaml.safe_load((ROOT / "openapi.yaml").read_text(encoding="utf-8")) == SPEC


def validate(payload, entity):
    schema = entity["content"]["application/json"]["schema"]
    model = getattr(v1, schema["$ref"].split("/")[-1])
    assert model.model_validate_json(json.dumps(payload), strict=True).model_dump(mode="json") == payload


@pytest.mark.parametrize("path,method,op", [
    (path, method, op) for path, methods in SPEC["paths"].items() for method, op in methods.items()
], ids=lambda value: value["operationId"] if isinstance(value, dict) else value)
def test_operation(path, method, op):
    name = op["operationId"]
    body = None
    if "requestBody" in op:
        body = fixture(name, "request")
        validate(body, op["requestBody"])
    response = fixture(name)
    validate(response, next(v for k, v in op["responses"].items() if k.startswith("2")))
    restore_demo(get_repository())
    url = path.format(id="plan-1" if "/plans/" in path else "wb-01", farm_id="wb-01", crop_id="potato")
    result = CLIENT.request(method, url, json=body)
    exact = {
        "health", "get_farm", "get_resources", "replace_resources", "replace_crop",
        "delete_crop", "get_weather", "get_markets", "get_plan", "approve_plan",
    }
    if name in exact:
        assert result.status_code == 200 and result.json() == response
    elif name in {"optimize", "simulate", "replan", "chat"}:
        assert result.status_code == 200
        validate(result.json(), next(v for k, v in op["responses"].items() if k.startswith("2")))
    elif name == "create_farm":
        assert result.status_code == 201
        created = result.json()
        assert created["crops"] == [] and created["name"] == body["name"]
        assert created["id"] != response["id"]
    elif name == "add_crop":
        assert result.status_code == 409
    else:
        assert result.status_code == 501


@pytest.mark.parametrize("operation", ["optimize", "replan"])
def test_demo_schedule(operation):
    farm = fixture("get_farm")
    crops = {c["id"]: c for c in farm["crops"]}
    resources = farm["resources"]
    markets = fixture("get_markets")["markets"]
    assert len(markets) == 3 and all(m["source"] == "demo" for m in markets)
    quotes = {(m["id"], q["crop_id"], q["day"]): q for m in markets for q in m["quotes"]}
    plan = fixture(operation)["plan"]
    assert plan["farm_id"] == farm["id"] and plan["source"] == "demo"
    harvested, shipped, workers, sold = Counter(), Counter(), Counter(), Counter()
    for row in plan["allocations"]:
        cid, day, qty = row["crop_id"], row["harvest_day"], row["quantity_kg"]
        crop = crops[cid]
        assert crop["window_start"] <= day <= crop["window_end"]
        assert day == row["sale_day"]  # Both demo schedules avoid overnight storage.
        assert qty <= row["workers"] * crop["kg_per_worker_day"]
        harvested[cid] += qty
        shipped[day] += qty
        workers[day] += row["workers"]
        key = row["market_id"], cid, day
        sold[key] += qty
        assert sold[key] <= quotes[key]["demand_kg"]
        assert row["revenue_paise"] == qty * quotes[key]["price_paise_per_kg"]
    assert harvested == {k: c["quantity_kg"] for k, c in crops.items()}
    assert sum(harvested.values()) == 4900
    assert max(shipped.values()) <= resources["truck_kg_per_day"]
    assert max(workers.values()) <= resources["workers"]
    if operation == "replan":
        event = fixture("replan", "request")["event"]
        assert workers[event["day"]] <= resources["workers"] * (100 - event["unavailable_pct"]) // 100
    for key, total in plan["totals"].items():
        assert total == sum(a[key] for a in plan["allocations"])
    assert plan["totals"]["cost_paise"] <= resources["operating_budget_paise"]


def test_replan_applies_crisis_on_event_day_and_preserves_original_plan():
    repo = get_repository()
    restore_demo(repo)
    request = fixture("replan", "request")
    current = repo.get_plan(request["plan_id"])
    farm = repo.get_farm(request["farm_id"])

    result = CLIENT.post("/api/v1/crisis/replan", json=request)

    assert result.status_code == 200
    revised = result.json()["plan"]
    assert revised["id"] != current.id
    assert repo.get_plan(current.id) == current
    event = request["event"]
    event_workers = sum(
        row["workers"] for row in revised["allocations"]
        if row["harvest_day"] == event["day"]
    )
    remaining_workers = farm.resources.workers * (100 - event["unavailable_pct"]) // 100
    assert event_workers <= remaining_workers
    assert any(row["harvest_day"] != event["day"] for row in revised["allocations"])


def test_reject_invalid_window_and_fractional_budget():
    assert CLIENT.post("/api/v1/farms/wb-01/crops", json={
        **fixture("add_crop", "request"), "window_end": "2026-12-01"
    }).status_code == 422
    assert CLIENT.put("/api/v1/farms/wb-01/resources", json={
        **fixture("get_resources"), "operating_budget_paise": 10.5
    }).status_code == 422
